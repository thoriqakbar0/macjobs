"""Install a fresh user-local copy and render its launchd configuration."""

import os
import plistlib
import shlex
import sys
from pathlib import Path


def install(home, label="local.macjobs.recovery"):
    if sys.platform != "darwin":
        raise SystemExit("macjobs requires macOS")
    os.umask(0o077)
    binary = home / ".local/bin/macjobs"
    source = home / ".local/lib/macjobs/macjobs.py"
    agent = home / f"Library/LaunchAgents/{label}.plist"
    state = home / ".local/state/macjobs"
    for target in (binary, source, agent, state):
        if target.exists() or target.is_symlink():
            raise SystemExit(f"Existing installation at {target}. Nothing changed.")

    for directory in (binary.parent, source.parent, agent.parent, state / "pending"):
        directory.mkdir(parents=True, exist_ok=True)
    source.write_bytes(Path(__file__).with_name("macjobs.py").read_bytes())
    command = shlex.join([sys.executable, "-I", str(source)])
    binary.write_text(f'#!/bin/sh\nexec {command} "$@"\n')
    binary.chmod(0o700)

    config = {
        "Label": label,
        "ProgramArguments": [str(binary), "_recover"],
        "QueueDirectories": [str(state / "pending")],
        "EnvironmentVariables": {"HOME": str(home)},
        "ThrottleInterval": 3,
        "AbandonProcessGroup": True,
    }
    with agent.open("xb") as output:
        plistlib.dump(config, output)
    return agent


if __name__ == "__main__":
    print(install(Path.home()))
