# macjobs

**Slurm, but for Mac.**

Slurm is a job scheduler for Linux clusters. On a shared Linux box, instead of asking around to see who's using the machine and when they'll be done with it, I can submit a job to Slurm and let it wait its turn.

I wanted the same thing on my MacBook. The other people using up all the RAM on my MacBook are usually me, in a couple of different terminals, and a coding agent or two.

`macjobs` is a little queue they can all share. Here's how I'd ask it to start a build when there are two CPU slots and 4 GiB of memory to spare.

```console
$ macjobs submit --cpu 2 --mem 4G -- cargo build -j 2
42
$ macjobs logs 42
```

I can close the terminal I submitted 42 from. As long as I remember the number I can check up on it from any other terminal on the same Mac. If I forget the number there's `macjobs list`.

There's one queue per user. There's no Slurm involved. In particular, if you feed it a shell script with a bunch of `#SBATCH` lines at the top, those are just comments.

## Install

You'll need a Mac with more than 8 GiB of RAM. Run this from a Terminal window on the Mac, with whichever Python 3.10 or newer you intend to keep around. If you use the Python from a throwaway virtualenv you'll break the launcher when you throw it away.

```sh
git clone https://github.com/thoriqakbar0/macjobs.git
cd macjobs
python3 install.py
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.macjobs.recovery.plist"
export PATH="$HOME/.local/bin:$PATH"
macjobs status
```

Nothing to pip install. The files go in `~/.local/{bin,lib/macjobs,state/macjobs}` and `~/Library/LaunchAgents`. The installer won't overwrite an old copy. You may want that last `export` in your shell profile.

## Try it

```sh
id=$(macjobs submit -- /bin/echo "hello from the queue")
macjobs wait "$id"
macjobs logs "$id"
```

| Command | Result |
| --- | --- |
| `macjobs submit -- command args...` | A job number |
| `macjobs list` | Job numbers, states and exit codes |
| `macjobs status` | CPU slots, memory, queue length and Anagram status |
| `macjobs logs 42` | stdout and stderr so far, interleaved |
| `macjobs wait 42` | The exit status of job 42 |
| `macjobs cancel 42` | Remove 42 from the queue or stop it if it's running |

## Why are there two 2s in the Cargo example?

Suppose I have three different checkouts of the same project and I want to build all three. I can afford to run two builds at a time on my laptop, at two cores apiece. I could go round to each of the three terminals and type `cargo build -j 2`, but then who's going to tell the third one to wait?

The `-j 2` is between me and Cargo. It's the `--cpu 2` that tells macjobs how much room to leave for the other builds. I've got five slots on this machine. After the first two builds have started there's only one slot left, so the third build has to wait for one of the others to finish.

## Scheduling

| Setting | How it works |
| --- | --- |
| Order | First come, first served. A smaller job can't jump the queue. |
| Defaults | One CPU and 1 GiB per job. Give memory in bytes or use a suffix such as `512M` or `4G`. |
| CPU slots | Logical CPU count minus three, with a minimum of one slot. |
| Memory pool | Physical RAM minus 8 GiB. On a 24 GiB Mac that leaves 16 GiB. |
| Headroom | The fixed deduction includes 2 CPUs and 4 GiB for the optional Anagram worker, even without it installed. |
| Memory pressure | New jobs wait until pressure returns to normal. Running reservations plus the next request must fit in free and file-backed memory minus 1 GiB. This can count allocated memory twice. |
| Enforcement | Reservations affect start times only. A job can use more than it asks for. |

## Running commands

Jobs run unsandboxed as your user. Stick to trusted foreground commands. Each gets the submitting directory and PATH, a minimal environment and closed stdin. Arguments are literal. For a pipeline, ask for a shell.

```sh
macjobs submit -- /bin/sh -c 'git ls-files | wc -l'
```

| Question | Answer |
| --- | --- |
| Where's the output? | `~/.local/state/macjobs/42.log` for job 42. Logs and records stay until you remove them. |
| What gets saved? | Arguments and PATH stay in the record until completion. Keep secrets out of arguments and output. Send drafts directly to `anagram-local` on stdin. |
| What does cancel kill? | The process group gets SIGTERM, then SIGKILL after two seconds if needed. Detached children can escape. |
| What does wait return? | The command's exit code or 128 plus the signal number. Special cases include lost result (125), launch failure (126), missing command (127) and cancellation (130). |
| What survives a reboot? | Queued jobs resume at login. Running jobs are interrupted and never replayed. |

## Recovery and tests

The LaunchAgent restarts a crashed dispatcher. It's normal for the agent to be stopped when the queue is empty.

```sh
launchctl print "gui/$(id -u)/local.macjobs.recovery"
```

Once the queue is empty you can unload the agent with

```sh
launchctl bootout "gui/$(id -u)/local.macjobs.recovery"
```

## Contributing

- Test with [`python3 verify.py`](verify.py) on the Mac desktop (4 slots, 4 GiB pool, 3 GiB headroom). Recovery tests use a temporary home and separate LaunchAgent.
- Report bugs with a minimal reproducer and macOS/Python versions. Omit private data.

## License

[MIT](LICENSE)
