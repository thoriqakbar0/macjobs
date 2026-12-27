# macjobs

**Slurm, but for Mac.**

My coding agents were using up RAM like crazy.

I’m in the slightly ridiculous position of needing a job scheduler on a machine on which, to the best of my knowledge, I’m the only user. I can ask an agent to take it easy on the memory. What I can’t very well ask it to do is keep an eye on what I’m up to in the other four terminals.

On a Linux machine shared with other people I’d submit the job to Slurm. What I like about Slurm is that even if there isn’t room to run my job there’s generally room to take my order.

I wrote a little queue called `macjobs` so I could do much the same on my MacBook. I can give each agent the following command.

```console
$ macjobs submit --cpu 2 --mem 4G -- cargo build -j 2
42
$ macjobs logs 42
```

I can close the terminal now. If I remember the number 42 I can ask after the build from any other terminal on the same Mac. If I don’t there’s `macjobs list`.

I tell macjobs how much room to allow for me (`--cpu 2 --mem 4G`). I tell Cargo how many jobs to run (`-j 2`). There’s nothing to prevent me from telling the queue one thing and Cargo another. Once I’ve been let in, I’m on my honour.

If I have five slots I can fit two of these builds in at once, memory permitting. I can submit as many more as I like. I’ll have numbers for all of them and one CPU slot I’ve no immediate use for.

There’s one queue per user. No part of Slurm is required. In particular a line beginning with `#SBATCH` in a shell script is just a comment.

## Install

You’ll need more than 8 GiB in the Mac to have anything left over after the deduction in the table below. I use whichever copy of Python 3.10 or later I’m least likely to delete. In particular if you make a temporary virtualenv for the purpose you’ll have to remember never to throw it away. The launcher goes on using that Python.

Here’s what I run in Terminal on the Mac.

```sh
git clone https://github.com/thoriqakbar0/macjobs.git
cd macjobs
python3 install.py
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.macjobs.recovery.plist"
export PATH="$HOME/.local/bin:$PATH"
macjobs status
```

I’ve nothing to install with pip. I’d put the `export` in my shell profile as well, or I’ll have to go through the business of explaining to each new terminal where I’ve put the program. The installer won’t overwrite an old copy.

| Where | What |
| --- | --- |
| `~/.local/bin` | Launcher |
| `~/.local/lib/macjobs` | Program |
| `~/.local/state/macjobs` | Queue and logs |
| `~/Library/LaunchAgents` | Recovery |

## Try it

```sh
id=$(macjobs submit -- /bin/echo "hello from the queue")
macjobs wait "$id"
macjobs logs "$id"
macjobs list
```

`wait` says nothing. It comes back when the job is over, with the job’s exit status as its own. If this is the first job I’ve ever submitted, the last two commands print

```text
hello from the queue
ID STATE CPU MEM EXIT COMMAND
1 done 1 1G 0 'echo'
```

The 0 under `EXIT` is the `echo` command’s. A job that’s still waiting its turn says `queued` and has a dash there instead.

| Command | Result |
| --- | --- |
| `macjobs submit -- command args...` | A job number |
| `macjobs list` | Job numbers, states and exit codes |
| `macjobs status` | CPU slots, memory, queue length and Anagram status |
| `macjobs logs 42` | stdout and stderr so far, interleaved |
| `macjobs wait 42` | The exit status of job 42 |
| `macjobs cancel 42` | Remove 42 from the queue or stop it if it's running |

## Scheduling

| Setting | How it works |
| --- | --- |
| Order | First come, first served. A smaller job can't jump the queue. |
| Defaults | One CPU and 1 GiB per job. Give memory in bytes or use a suffix such as `512M` or `4G`. |
| CPU slots | Logical CPU count minus three, with a minimum of one slot. |
| Memory pool | Physical RAM minus 8 GiB. On a 24 GiB Mac that leaves 16 GiB. |
| Headroom | The fixed deduction includes 2 CPUs and 4 GiB for the optional Anagram worker, even without it installed. |
| Memory pressure | New jobs wait until pressure returns to normal. Running reservations plus the next request must fit in free and file-backed memory minus 1 GiB. This can count allocated memory twice. `macjobs status` shows the free and file-backed figure, less that 1 GiB, as the live memory ceiling. |
| Enforcement | A request for more CPU slots or memory than the whole pool is refused at submission. After that, reservations affect start times only. A job can use more than it asks for. |

## Running commands

For a pipeline it’s the shell I want to put in the queue. Otherwise all I’ve done is supply Git with a couple of rather unusual arguments. There’s no shell to make anything of the vertical bar.

| What the command gets | Details |
| --- | --- |
| Permissions | Yours, unsandboxed. Only submit trusted foreground commands. |
| Directory and PATH | Inherited at submission |
| Input and environment | Closed stdin, literal arguments, minimal environment |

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

The LaunchAgent restarts a crashed dispatcher. I wouldn’t expect to find the latter running with an empty queue.

```sh
launchctl print "gui/$(id -u)/local.macjobs.recovery"
```

Once the queue is empty you can unload the agent with

```sh
launchctl bootout "gui/$(id -u)/local.macjobs.recovery"
```

## Contributing

| On the Mac desktop | [`python3 verify.py`](verify.py) |
| --- | --- |
| Assumptions | Four slots, 4 GiB pool, 3 GiB headroom |
| Recovery | Temporary home and separate LaunchAgent |
| Bug reports | Small reproducer, macOS and Python versions, no private data |

## License

[MIT](LICENSE)
