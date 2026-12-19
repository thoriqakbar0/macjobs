# macjobs

Queue trusted foreground commands across terminal sessions on one Mac. Jobs continue after the submitting terminal exits. This is a local scheduler with no sandbox for general commands.

## Install

Use a logged-in macOS desktop account with Python 3.10 or newer and more than 8 GiB of RAM. Run these commands from a fresh checkout using a persistent Python installation. No third-party Python dependencies are needed.

```sh
python3 install.py
launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/local.macjobs.recovery.plist"
export PATH="$HOME/.local/bin:$PATH"
macjobs status
```

The installer copies the scheduler into `~/.local/lib/macjobs`, creates a private queue and writes a launcher that uses the selected Python interpreter. It generates the launchd plist with absolute paths for the current user and refuses to overwrite an installation. The PATH change applies to this shell only.

To check recovery registration, run `launchctl print "gui/$(id -u)/local.macjobs.recovery"`. An idle agent can show as stopped. To unload it after the queue drains, run `launchctl bootout "gui/$(id -u)/local.macjobs.recovery"`.

## Run a job

```sh
id=$(macjobs submit --mem 4G --cpu 2 -- cargo build -j 2)
macjobs list
macjobs status
macjobs logs "$id"
macjobs wait "$id"
# To stop a job from another terminal, run macjobs cancel ID.
```

Submit prints a numeric ID. Jobs use the submitting directory and PATH, a minimal environment, closed input and literal arguments. Use an explicit shell for pipelines. Logs combine stdout and stderr. State and logs stay in ~/.local/state/macjobs until removed. Avoid secrets in arguments and output. Arguments and PATH are removed from completed records.

## Scheduling

Jobs default to 1 CPU and 1 GiB. The pool uses the logical CPU count minus three (minimum one) and physical RAM minus 8 GiB. This leaves room for the system and reserves 2 CPUs and 4 GiB for Anagram even when it is absent. Reservations guide scheduling only. Set thread limits in your command. Jobs start in submission order and may overlap. A blocked head holds up later jobs. Under elevated memory pressure starts pause. The total requested memory must also fit free plus file-backed pages minus 1 GiB. This conservative estimate can double-count memory already allocated. Check status or cancel a blocked job.

Cancel sends TERM to the process group and escalates to KILL after two seconds. Detached descendants can escape. Wait returns the command status, 128 plus signal, 130 for cancellation, 126 for launch failure, 127 for missing commands or 125 for a lost result. A per-user launchd agent watches the pending marker and resumes dispatch after a crash or login. Running commands are never replayed. A reboot interrupts them.

Anagram is optional and installed separately. Send drafts directly to `anagram-local` on stdin to keep them out of job records.

## Verify

Run `python3 verify.py` from the checkout in a desktop session. The tests require at least four pool CPUs, 4 GiB of pool memory and 3 GiB of live headroom. They install under a temporary home, register a unique LaunchAgent, kill the test dispatcher to check recovery and unload the test agent afterward.
