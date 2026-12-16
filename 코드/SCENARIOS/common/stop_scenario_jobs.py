#!/usr/bin/env python3
"""Stop only the named scenario Python jobs inside a dedicated Control container."""

import argparse
import os
import signal
import time
from pathlib import Path


def matching_pids(targets):
    for entry in Path("/proc").iterdir():
        if not entry.name.isdecimal():
            continue
        try:
            arguments = (entry / "cmdline").read_bytes().split(b"\0")
            if (len(arguments) > 2
                    and Path(os.fsdecode(arguments[0])).name.startswith("python")
                    and os.fsdecode(arguments[1]) in targets):
                yield int(entry.name)
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scripts", nargs="+", help="exact absolute script paths")
    args = parser.parse_args()
    targets = set(args.scripts)
    if any(not path.startswith("/tmp/") for path in targets):
        parser.error("script paths must be under /tmp")

    active = set(matching_pids(targets))
    stopped_count = len(active)
    for pid in active:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
    deadline = time.monotonic() + 5.0
    while active and time.monotonic() < deadline:
        active &= set(matching_pids(targets))
        if active:
            time.sleep(0.1)
    for pid in active:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if active:
        time.sleep(0.1)
    remaining = set(matching_pids(targets))
    if remaining:
        raise RuntimeError(f"scenario jobs still running: {sorted(remaining)}")
    print(f"stopped={stopped_count} remaining=0")


if __name__ == "__main__":
    main()
