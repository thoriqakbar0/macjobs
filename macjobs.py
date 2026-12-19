#!/usr/bin/env python3
"""Per-user FIFO scheduler for trusted foreground commands."""

import argparse
import contextlib
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess as sp
import sys
import time
from pathlib import Path

ROOT = Path.home() / ".local/state/macjobs"
HERE = Path(__file__).resolve()
SELF = [sys.executable, "-I", str(HERE)]
G = 1024**3
CPU = max(1, (os.cpu_count() or 1) - 3)
RAM = int(sp.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"])) - 8 * G
ACTIVE = {"queued", "starting", "running", "cancelling"}
BOOT = (
    sp.check_output(["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"]).decode().strip()
)


def available():
    stats = sp.check_output(["/usr/bin/vm_stat"], text=True)
    page = int(re.search(r"of (\d+) bytes", stats)[1])
    pages = dict(re.findall(r"^([^:\n]+):\s+(\d+)", stats, re.MULTILINE))
    reclaim = sum(int(pages[k]) for k in ("Pages free", "File-backed pages"))
    pressure = int(
        sp.check_output(
            ["/usr/sbin/sysctl", "-n", "kern.memorystatus_vm_pressure_level"]
        )
    )
    return max(0, reclaim * page - G) if pressure == 1 else 0


@contextlib.contextmanager
def lock(name, block=False):
    with (ROOT / name).open("a") as fd:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if block else fcntl.LOCK_NB))
        except BlockingIOError:
            yield None
        else:
            yield fd


def save(job):
    path = ROOT / f"{job['id']}.json"
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(job))
    tmp.replace(path)


def read(i):
    try:
        return json.loads((ROOT / f"{i}.json").read_text())
    except FileNotFoundError:
        raise SystemExit(f"Unknown job {i}") from None


def jobs():
    return [read(i) for i in sorted(int(p.stem) for p in ROOT.glob("*.json"))]


def finish(j, code):
    if j["state"] == "cancelling":
        j.update(state="cancelled", code=130)
    else:
        j.update(state="failed" if code else "done", code=code)
    j.pop("argv", None)
    j.pop("path", None)
    save(j)


def spawn(role, fd, *args):
    sp.Popen(
        [*SELF, role, str(fd.fileno()), *args],
        pass_fds=(fd.fileno(),),
        start_new_session=True,
        cwd=ROOT,
        stdin=sp.DEVNULL,
        stdout=sp.DEVNULL,
        stderr=sp.DEVNULL,
    )


def wake():
    (ROOT / "pending/active").touch(exist_ok=True)
    with lock("dispatcher") as fd:
        if fd:
            spawn("_dispatch", fd)


def supervise(i):
    # The child cannot exec until its process group is durably identified.
    with lock("queue", True), (ROOT / f"{i}.log").open("ab") as log:
        j = read(i)
        if j["state"] != "starting":
            return
        env = {
            k: os.environ[k]
            for k in ("HOME", "USER", "LOGNAME", "TMPDIR", "LANG")
            if k in os.environ
        }
        env.update(PATH=j["path"], PWD=j["cwd"])
        try:
            proc = sp.Popen(
                [*SELF, "_exec", *j["argv"]],
                cwd=j["cwd"],
                env=env,
                stdin=sp.PIPE,
                stdout=log,
                stderr=log,
                start_new_session=True,
            )
        except OSError as exc:
            log.write((str(exc) + "\n").encode())
            finish(j, 126)
            return
        j.update(state="running", pid=proc.pid, boot=BOOT, started=birth(proc.pid))
        save(j)
        proc.stdin.write(b"1")
        proc.stdin.close()
    code = proc.wait()
    with lock("queue", True):
        j = read(i)
        if j["state"] != "cancelling":
            finish(j, code if code >= 0 else 128 - code)


def birth(pid):
    return sp.run(
        ["/bin/ps", "-p", str(pid), "-o", "lstart="],
        env={"LC_ALL": "C", "TZ": "UTC"},
        stdout=sp.PIPE,
        text=True,
        check=False,
    ).stdout.strip()


def group(j, sig=0):
    if j.get("boot") != BOOT:
        return False
    # A recycled leader PID must never receive an old cancellation.
    current = birth(j["pid"])
    if current and current != j.get("started"):
        return False
    try:
        os.killpg(j["pid"], sig)
        return True
    except ProcessLookupError:
        return False


def maintain(j):
    with lock(f"{j['id']}.lock") as free:
        if j["state"] == "cancelling":
            sig = signal.SIGKILL if time.time() >= j["deadline"] else signal.SIGTERM
            if not group(j, sig) and free:
                finish(j, 130)
        elif free and j["state"] == "starting":
            j.update(state="queued")
            save(j)
        elif free and j["state"] == "running" and not group(j):
            finish(j, 125)


def remaining(active):
    held = [j for j in active if j["state"] != "queued"]
    return CPU - sum(j["cpu"] for j in held), RAM - sum(j["mem"] for j in held)


def tick():
    active = [j for j in jobs() if j["state"] in ACTIVE]
    for j in active:
        if j["state"] != "queued":
            maintain(j)
    active = [j for j in active if j["state"] in ACTIVE]
    cpu, mem = remaining(active)
    head = next((j for j in active if j["state"] == "queued"), None)
    # Count reservations even before a process has allocated its memory.
    if (
        head
        and head["cpu"] <= cpu
        and head["mem"] <= min(mem, available() - (RAM - mem))
    ):
        start(head)
    return bool(active)


def start(job):
    with lock(f"{job['id']}.lock") as fd:
        if fd:
            job.update(state="starting")
            save(job)
            spawn("_run", fd, str(job["id"]))


def dispatch(fd):
    (ROOT / "dispatcher").write_text(str(os.getpid()))
    while True:
        with lock("queue", True):
            if not tick():
                (ROOT / "pending/active").unlink(missing_ok=True)
                os.close(fd)
                return
        time.sleep(0.25)


def memory(value):
    match = re.fullmatch(r"(\d+)([KMGT]?)", value.upper())
    if not match:
        raise argparse.ArgumentTypeError("use bytes or a binary suffix like 512M or 4G")
    return int(match[1]) * 1024 ** (" KMGT".index(match[2]) if match[2] else 0)


def parser():
    p = argparse.ArgumentParser(
        description=__doc__,
        epilog="Example: macjobs submit --mem 4G --cpu 2 -- cargo build",
    )
    sub = p.add_subparsers(dest="action", required=True)
    submit = sub.add_parser("submit", help="queue a command and print its ID")
    submit.add_argument("--cpu", type=int, default=1, help="CPU slots (default 1)")
    submit.add_argument(
        "--mem", type=memory, default=G, help="memory reservation (default 1G)"
    )
    submit.add_argument("argv", nargs=argparse.REMAINDER, help="-- command [args ...]")
    sub.add_parser("list", help="show job states and exit codes")
    sub.add_parser("status", help="show capacity and Anagram activity")
    for action, desc in [
        ("wait", "return job exit code"),
        ("logs", "print combined output"),
        ("cancel", "stop a queued or running job"),
    ]:
        sub.add_parser(action, help=desc).add_argument("id", type=int)
    return p


def status(rows):
    active = [j for j in rows if j["state"] in ACTIVE]
    cpu, mem = remaining(active)
    worker = "not installed"
    tool = Path.home() / ".local/bin/anagram-local"
    if tool.is_file():
        try:
            worker = sp.check_output([tool, "--status"], text=True, timeout=3).strip()
        except (OSError, sp.SubprocessError):
            worker = "unavailable"
    print(
        f"Pool {CPU} CPU {RAM / G:g}G | unreserved {cpu} CPU {mem / G:g}G | "
        f"live memory ceiling {available() / G:.2f}G"
    )
    print(
        f"Anagram {worker} (2 CPU 4G reserved) | queued {sum(j['state'] == 'queued' for j in active)}"
    )


def submit(a, rows, p):
    argv = a.argv[1:] if a.argv[:1] == ["--"] else a.argv
    if not argv or not argv[0] or not 0 < a.cpu <= CPU or not 0 < a.mem <= RAM:
        p.error(
            f"provide a command and positive reservations up to {CPU} CPU and {RAM / G:g}G"
        )
    i = rows[-1]["id"] + 1 if rows else 1
    (ROOT / f"{i}.log").touch()
    save(
        {
            "id": i,
            "state": "queued",
            "name": Path(argv[0]).name,
            "argv": argv,
            "path": os.environ["PATH"],
            "cwd": os.getcwd(),
            "cpu": a.cpu,
            "mem": a.mem,
        }
    )
    print(i)


def listing(rows):
    print("ID STATE CPU MEM EXIT COMMAND")
    for j in rows:
        print(
            j["id"],
            j["state"],
            j["cpu"],
            f"{j['mem'] / G:g}G",
            j.get("code", "-"),
            repr(j["name"]),
        )


def cancel(j):
    j.update(state="cancelling", deadline=time.time() + 2)
    if "pid" in j:
        save(j)
        group(j, signal.SIGTERM)
    else:
        finish(j, 130)


def main():
    p = parser()
    a = p.parse_args()
    with lock("queue", True):
        rows = jobs()

        if a.action == "submit":
            submit(a, rows, p)
        elif a.action == "list":
            listing(rows)
        elif a.action == "status":
            status(rows)
        else:
            j = read(a.id)
            if a.action == "cancel" and j["state"] in {"queued", "starting", "running"}:
                cancel(j)

        if a.action == "submit" or any(j["state"] in ACTIVE for j in rows):
            wake()

    if a.action == "logs":
        with (ROOT / f"{a.id}.log").open("rb") as log:
            shutil.copyfileobj(log, sys.stdout.buffer)

    if a.action == "wait":
        while "code" not in (j := read(a.id)):
            time.sleep(0.25)
        return j["code"]


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:2] == ["_exec"]:
        if os.read(0, 1) != b"1":
            sys.exit(125)
        try:
            os.execvp(sys.argv[2], sys.argv[2:])
        except OSError as error:
            print(error, file=sys.stderr)
            sys.exit(127 if isinstance(error, FileNotFoundError) else 126)
    elif sys.argv[1:] == ["_recover"]:
        with lock("dispatcher", True) as fd:
            dispatch(os.dup(fd.fileno()))
    elif sys.argv[1:2] == ["_dispatch"]:
        dispatch(int(sys.argv[2]))
    elif sys.argv[1:2] == ["_run"]:
        supervise(int(sys.argv[3]))
    else:
        sys.exit(main())
