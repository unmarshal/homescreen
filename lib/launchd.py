"""Install a launchd user agent: the macOS counterpart of install-cron's crontab line and install-serve's systemd unit.

usage: launchd.py LABEL WHEN LOG ARG...
  WHEN is HH:MM (run daily at that time; a Mac asleep then runs it on wake) or "always" (start at login, restart
  if it stops). ARG... is the command. The agent gets HOMESCREEN_DATA and the installing shell's PATH, since
  launchd starts jobs with a bare PATH (no Homebrew, Nix or ~/.local/bin, so no Python 3.11 and no claude).

Writes ~/Library/LaunchAgents/LABEL.plist and (re)loads it in the user's GUI session.
"""
import os
import pathlib
import plistlib
import subprocess
import sys
import time

from common import DATA


def main():
    label, when, log, *argv = sys.argv[1:]
    job = {"Label": label, "ProgramArguments": argv,
           "EnvironmentVariables": {"HOMESCREEN_DATA": str(DATA), "PATH": os.environ.get("PATH", "/usr/bin:/bin")},
           "StandardOutPath": log, "StandardErrorPath": log}
    if when == "always":
        job.update(RunAtLoad=True, KeepAlive=True)
    else:
        hour, minute = (int(x) for x in when.split(":"))
        job["StartCalendarInterval"] = {"Hour": hour, "Minute": minute}
    plist = pathlib.Path.home() / "Library/LaunchAgents" / f"{label}.plist"
    plist.parent.mkdir(parents=True, exist_ok=True)
    plist.write_bytes(plistlib.dumps(job))
    domain = f"gui/{os.getuid()}"
    subprocess.run(["launchctl", "bootout", f"{domain}/{label}"], capture_output=True)  # not loaded yet is fine
    for _ in range(5):  # bootout returns before the old job is gone; bootstrap fails (5: I/O error) until it is
        r = subprocess.run(["launchctl", "bootstrap", domain, str(plist)], capture_output=True, text=True)
        if r.returncode == 0:
            print(plist)
            return
        time.sleep(1)
    sys.exit(f"launchctl bootstrap {domain} {plist}: {r.stderr.strip()}")


if __name__ == "__main__":
    main()
