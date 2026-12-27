# macjobs

macjobs is a job queue for your Mac. It starts heavy commands when there is room for them, instead of all at once.

Put `macjobs submit --` in front of a command. You can close the terminal after that.

```sh
macjobs submit --cpu 2 --mem 4G -- cargo build -j 2
```

This asks for 2 CPUs and 4 GiB of memory.

## Install

You need a Mac with more than 8 GiB of RAM, and Python 3.10 or later. Check with `python3 --version`.

```sh
git clone https://github.com/thoriqakbar0/macjobs.git
cd macjobs
python3 install.py
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.macjobs.recovery.plist"
export PATH="$HOME/.local/bin:$PATH"
```

Add the `export` line to `~/.zshrc` too, so that new terminals can find `macjobs`.

macjobs keeps using the Python you install it with. Don't install it from a virtualenv you plan to delete.

## Try it

```sh
id=$(macjobs submit -- /bin/echo "hello from the queue")
macjobs wait "$id"
macjobs logs "$id"
macjobs list
```

If this is your first job, you see:

```text
hello from the queue
ID STATE CPU MEM EXIT COMMAND
1 done 1 1G 0 'echo'
```

`EXIT` 0 means it worked.

## Commands

| Command | What it does |
| --- | --- |
| `macjobs submit -- command` | Adds a job and prints its number |
| `macjobs list` | Shows every job |
| `macjobs logs 42` | Shows what job 42 has printed so far |
| `macjobs wait 42` | Waits for job 42 and returns its exit code |
| `macjobs cancel 42` | Stops job 42, or takes it out of the queue |
| `macjobs status` | Shows how much room is left |

To use a pipe, wrap the command in a shell:

```sh
macjobs submit -- /bin/sh -c 'git ls-files | wc -l'
```

## Before you use it

- **`--cpu` and `--mem` only decide when a job starts.** A running job can use more than it asked for. Limit the tool itself too. In the example above, `-j 2` does that for Cargo.
- **Without them, a job asks for 1 CPU and 1 GiB.**
- **Jobs run in order.** A small job can't skip ahead of a big one.
- **Keep secrets out of commands and output.** macjobs saves both on your Mac.
- **Jobs run as you, with no sandbox.** Only submit commands you trust.
- **After a restart, waiting jobs run when you log in.** Jobs that were running are not run again.

## My job is stuck on `queued`

Run `macjobs status`. Your job waits until all of these are true:

- Every job ahead of it has started.
- Enough CPUs and memory are `unreserved`.
- The `live memory ceiling` covers your job plus the jobs already running. It reads 0 when your Mac is short on memory.

To get in sooner, close some apps, or cancel the job and submit it with a smaller `--mem`.

<details>
<summary>Details</summary>

| What | Value |
| --- | --- |
| CPUs for jobs | Your Mac's logical CPUs minus 3, and at least 1 |
| Memory for jobs | Your Mac's RAM minus 8 GiB |
| Live memory ceiling | Free and file-backed memory minus 1 GiB, or 0 under memory pressure |
| Too big | `submit` refuses a job that asks for more than the CPUs or memory above |
| Anagram | An optional tool. Its 2 CPUs and 4 GiB are always set aside, even if you don't have it |
| Cancel | Sends SIGTERM, then SIGKILL after 2 seconds if needed. Detached child processes can survive |
| Special exit codes | 125 result lost, 126 couldn't start, 127 command not found, 130 cancelled, 128 plus the signal number if killed |
| What a job gets | Your current folder and `PATH`, no input, and few other environment variables |
| Jobs and logs | `~/.local/state/macjobs`, kept until you delete them |
| Program | `~/.local/lib/macjobs`, started by `~/.local/bin/macjobs` |

</details>

## Turn off recovery

A LaunchAgent restarts the queue if it crashes or your Mac restarts. To unload it, wait until the queue is empty, then run:

```sh
launchctl bootout "gui/$(id -u)/local.macjobs.recovery"
```

## Contributing

Run [`python3 verify.py`](verify.py) before you send a change. It tests a temporary copy, not your own queue. Before you run it, check `macjobs status`. You need a pool of at least 4 CPUs and 4G, and a live memory ceiling of at least 3G.

For a bug, send the smallest command that shows it, plus your macOS and Python versions. Leave out private data.

## License

[MIT](LICENSE)
