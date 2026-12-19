# macjobs

Say you have a build running in one terminal and a test suite ready to go in another. Submit both to `macjobs`. If there's room, they'll run together. Otherwise the tests wait for the build to finish. You can close either terminal and come back later for the logs.

The queue belongs to your macOS account. Terminal windows and coding agents share it whenever they use `macjobs`.

## Install

Sign in to the Mac desktop. You'll need more than 8 GiB of RAM and Python 3.10 or newer. There's nothing to install with pip. The launcher saves the path to Python, so avoid temporary virtual environments.

```sh
git clone https://github.com/thoriqakbar0/macjobs.git
cd macjobs
python3 install.py
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.macjobs.recovery.plist"
export PATH="$HOME/.local/bin:$PATH"
macjobs status
```

The installer writes to `~/.local/bin`, `~/.local/lib/macjobs`, `~/.local/state/macjobs` and `~/Library/LaunchAgents`. It stops if it finds an existing installation. If a new terminal can't find `macjobs`, add the `export` line above to your shell profile.

## Run your first job

```sh
id=$(macjobs submit -- /bin/echo "hello from the queue")
macjobs wait "$id"
macjobs logs "$id"
```

The last command prints `hello from the queue`. When you close the terminal, you lose the shell variable `id` but keep the job record. Use `macjobs list` to find the number again, then substitute it for `ID` below.

| Command | What it does |
| --- | --- |
| `macjobs submit --cpu 2 --mem 4G -- cargo build -j 2` | Queue a build from the current directory and print its ID. |
| `macjobs list` | Show job IDs, states and exit codes. |
| `macjobs status` | Show capacity, memory headroom, queue length and optional Anagram activity. |
| `macjobs logs ID` | Print combined stdout and stderr so far. |
| `macjobs wait ID` | Wait for the job and return its exit code. |
| `macjobs cancel ID` | Cancel a queued job or stop a running process group. |

## Why is my job still queued?

Check `macjobs list` first. Jobs start in order. A build waiting for 8 GiB can hold up a 512 MiB job behind it. If the build can wait, cancel it and submit it again later.

Next, run `macjobs status`. On a Mac with 8 logical CPUs and 24 GiB of RAM, the queue gets 5 CPU slots and 16 GiB. The scheduler always sets aside 3 CPUs and 8 GiB, leaving at least one slot for jobs. That allowance includes 2 CPUs and 4 GiB for the optional Anagram worker, even on Macs without it.

A free slot alone may not be enough. macOS memory pressure pauses new starts. When pressure is normal, the scheduler adds up the running jobs' reservations and the next request. That sum must fit in free plus file-backed memory, less 1 GiB. This errs on the cautious side because some reserved memory may already be in use.

**A reservation only affects the queue.** In the Cargo example, `--cpu 2` tells macjobs how many slots to book. The separate `-j 2` tells Cargo how many jobs to run. Omit both scheduler flags and you'll reserve one CPU and 1 GiB. For memory, use bytes or a suffix such as `512M` or `4G`.

## What happens to my command?

The command runs with your permissions and no sandbox. Use trusted programs that stay in the foreground and don't prompt for input. The job gets your working directory and PATH, a few basic environment variables and closed stdin.

If you want a pipe, pass it to a shell. Otherwise macjobs treats each argument literally.

```sh
macjobs submit -- /bin/sh -c 'git ls-files | wc -l'
```

Job records and logs stay in `~/.local/state/macjobs` until you remove them. The scheduler drops arguments and PATH from finished records. Keep secrets out of arguments and output. If you use the optional `anagram-local` worker, send drafts straight to its stdin so they stay out of this queue.

## Cancellation and recovery

Cancellation sends `SIGTERM` to the process group and escalates to `SIGKILL` after two seconds. A process that detaches can escape cancellation.

`wait` returns the command's exit code or 128 plus the signal number. The scheduler uses 125 for a lost result, 126 for a launch failure, 127 for a missing command and 130 for cancellation.

The LaunchAgent resumes dispatch after a dispatcher crash or at login. A reboot interrupts running commands. The scheduler never replays them. An idle agent may appear stopped.

```sh
launchctl print "gui/$(id -u)/local.macjobs.recovery"
```

To unload the agent after the queue drains, run `launchctl bootout "gui/$(id -u)/local.macjobs.recovery"`.

## Test and contribute

Run `python3 verify.py` from the checkout in a macOS desktop session. The tests need four pool CPUs, 4 GiB of pool memory and 3 GiB of live headroom. They install into a temporary home, register a separate LaunchAgent, stop the test dispatcher to exercise recovery and unload the agent afterward.

For a bug report, include the macOS and Python versions and a minimal command that reproduces the problem. Remove private paths and output. For behavior changes, include a test in `verify.py`.

## License

[MIT](LICENSE)
