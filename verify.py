"""Exercise an isolated installation and temporary launchd agent."""

import json
import os
import signal
import subprocess as sp
import tempfile
import time
from pathlib import Path

from install import install

cpu = max(1, (os.cpu_count() or 1) - 3)
ram = int(sp.check_output(["sysctl", "-n", "hw.memsize"])) - 8 * 1024**3


def cli(*args, code=0):
    r = sp.run(
        [str(home / ".local/bin/macjobs"), *args],
        env=dict(os.environ, HOME=str(home)),
        capture_output=True,
        text=True,
        timeout=25,
        check=False,
    )
    assert r.returncode == code, (args, r)
    return r.stdout.strip()


def submit(cpu, *argv):
    return cli("submit", "--cpu", str(cpu), "--", *argv)


def state(i):
    return json.loads((root / f"{i}.json").read_text())["state"]


def expect(i, s):
    for _ in range(120):
        if state(i) == s:
            return
        time.sleep(0.1)
    raise AssertionError((i, state(i), s))


def concurrency():
    assert not (root / "pending/active").exists()
    os.environ["MACJOBS_TEST_PRIVATE"] = "hidden"
    a = submit(cpu - 3, "sh", "-c", "trap '' TERM; sleep 40 & echo $!; wait")
    b = submit(2, "sleep", "40")
    c = submit(2, "echo", "blocked")
    d = submit(1, "echo", "once")

    expect(b, "running")
    time.sleep(0.7)
    print(cli("list"))
    assert [state(i) for i in (a, b, c, d)] == [
        "running",
        "running",
        "queued",
        "queued",
    ]

    cli("cancel", c)
    cli("wait", c, code=130)
    expect(d, "done")

    child = cli("logs", a)
    cli("cancel", a)
    cli("wait", a, code=130)
    assert sp.run(["ps", "-p", child], stdout=sp.DEVNULL, check=False).returncode == 1
    cli("cancel", b)
    cli("wait", b, code=130)


def limits():
    cli("submit", "--mem", str(ram + 1), "--", "true", code=2)
    cli("submit", "--cpu", str(cpu + 1), "--", "true", code=2)
    holder = submit(1, "sleep", "40")
    expect(holder, "running")
    x = cli("submit", "--mem", str(ram), "--", "echo", "large")
    time.sleep(0.6)
    expect(x, "queued")
    cli("cancel", x)
    cli("wait", x, code=130)
    cli("cancel", holder)
    cli("wait", holder, code=130)


def recovery():
    y = submit(cpu, "sh", "-c", "echo once; sleep 3; exit 37")
    z = submit(1, "printf", "%s", "$HOME ; *")
    expect(y, "running")

    pid = int((root / "dispatcher").read_text())
    assert str(home / ".local/lib/macjobs/macjobs.py") in sp.check_output(
        ["ps", "-ww", "-p", str(pid), "-o", "command="], text=True
    )
    os.kill(pid, signal.SIGKILL)

    expect(z, "done")
    assert int((root / "dispatcher").read_text()) != pid
    cli("wait", y, code=37)
    assert cli("logs", y) == "once" and cli("logs", z) == "$HOME ; *"


def execution():
    q = submit(1, "sh", "-c", 'pwd; echo "${MACJOBS_TEST_PRIVATE-unset}" >&2')
    cli("wait", q)
    assert (root / f"{q}.log").stat().st_mode & 0o777 == 0o600
    assert cli("logs", q) == str(Path.cwd()) + "\nunset"
    cli("wait", submit(1, "/nonexistent/macjobs-test"), code=127)
    print("PASS", cli("list"), cli("status"), sep="\n")


if __name__ == "__main__":
    if cpu < 4 or ram < 4 * 1024**3:
        raise SystemExit("Integration tests require at least 4 pool CPUs and 4 GiB")
    domain = f"gui/{os.getuid()}"
    label = f"local.macjobs.test.{os.getpid()}"
    with tempfile.TemporaryDirectory(prefix="macjobs test ") as tmp:
        home = Path(tmp).resolve()
        root = home / ".local/state/macjobs"
        agent = install(home, label)
        sp.run(["plutil", "-lint", agent], check=True)
        sp.run(["launchctl", "bootstrap", domain, agent], check=True)
        try:
            assert root.stat().st_mode & 0o777 == 0o700
            assert "not installed" in cli("status")
            concurrency()
            limits()
            recovery()
            execution()
        finally:
            sp.run(["launchctl", "bootout", f"{domain}/{label}"], check=True)
