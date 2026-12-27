"""Run the worker on a schedule on this PC, as your own user:

    every 15 minutes   python -m worker.queue   the paid orders
    every 5 minutes    python -m worker.mail    the emails

    python3 -m worker.schedule            turn it on; run it again after you move the project
    python3 -m worker.schedule --remove   turn it off

Linux: two systemd timers of your user, so no root. Look at them with
`systemctl --user list-timers 'humanizer-*'`. Windows: two tasks in the Task Scheduler
(schedule.ps1). Both use the Python that runs this command, and both write to worker.log and
mail.log in ~/.humanizer. StealthWriter needs a Chrome window, so orders are worked on only
while you are signed in to the desktop. The PC must not go to sleep.
"""
import argparse
import getpass
import os
import subprocess
import sys
from pathlib import Path

from worker import ROOT, private_folder

UNITS = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "systemd" / "user"
LOGS = Path.home() / ".humanizer"
PASSES = [  # name, what for, module, log, every so many minutes, the longest run
    ("humanizer-worker", "the paid orders", "worker.queue", "worker.log", 15, "12h"),
    ("humanizer-mail", "the emails", "worker.mail", "mail.log", 5, "10min"),
]
TIMERS = [f"{name}.timer" for name, *_ in PASSES]


class ScheduleError(RuntimeError):
    """The schedule could not be changed. The message says what to do."""


def _plain(value):
    """A value that systemd takes as it stands, up to the end of the line."""
    return str(value).replace("%", "%%")


def _quoted(value):
    """One word, whatever is in it."""
    return '"' + _plain(value).replace("\\", "\\\\").replace('"', '\\"') + '"'


def units(root, python, logs, path):
    """The systemd files: name -> text."""
    files = {}
    for name, what, module, log, minutes, longest in PASSES:
        files[f"{name}.service"] = f"""# Written by python3 -m worker.schedule
[Unit]
Description=Humanizer: {what}

[Service]
Type=oneshot
WorkingDirectory={_plain(root)}
Environment={_quoted(f"PATH={path}")}
ExecStart={_quoted(python).replace("$", "$$")} -X utf8 -m {module}
StandardOutput=append:{_plain(logs / log)}
StandardError=append:{_plain(logs / log)}
UMask=0077
TimeoutStartSec={longest}
"""
        files[f"{name}.timer"] = f"""# Written by python3 -m worker.schedule
[Unit]
Description=Humanizer: {what}, every {minutes} minutes

[Timer]
OnCalendar=*:0/{minutes}
Persistent=true

[Install]
WantedBy=timers.target
"""
    return files


def _call(run, cmd):
    try:
        done = run(cmd, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise ScheduleError(f"{cmd[0]} did not run: {err}") from None
    if done.returncode:
        raise ScheduleError(f"{' '.join(cmd[:4])}: {(done.stderr or done.stdout).strip()[:300]}")
    return done.stdout


def _powershell(run, *args):
    _call(run, ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", *args])


def _system():
    if sys.platform == "win32":
        return "windows"
    if sys.platform.startswith("linux"):
        return "linux"
    raise ScheduleError("the schedule works on Linux and Windows only")


def register(run=subprocess.run):
    """Turn both passes on. Safe to run again."""
    if _system() == "windows":
        _powershell(run, "-File", str(ROOT / "worker" / "schedule.ps1"), "-Python", sys.executable)
    else:
        private_folder(LOGS)
        UNITS.mkdir(parents=True, exist_ok=True)
        for name, text in units(ROOT, sys.executable, LOGS, os.environ.get("PATH", os.defpath)).items():
            (UNITS / name).write_text(text, encoding="utf-8")
        for args in (["daemon-reload"], ["enable", *TIMERS], ["restart", *TIMERS]):
            _call(run, ["systemctl", "--user", *args])
    for _, what, _, log, minutes, _ in PASSES:
        print(f"every {minutes} minutes: {what}. Log: {LOGS / log}")
    if _system() == "linux" and not _lingers(run):
        print("After a restart nothing runs before you sign in. To send the emails before that too: loginctl enable-linger")


def _lingers(run):
    try:
        return "yes" in _call(run, ["loginctl", "show-user", getpass.getuser(), "-p", "Linger"])
    except ScheduleError:
        return False


def remove(run=subprocess.run):
    """Turn both passes off. A pass that runs now goes on to its end."""
    if _system() == "windows":
        _powershell(run, "-Command", "Unregister-ScheduledTask -TaskName HumanizerWorker, HumanizerMail -Confirm:$false")
        return
    try:
        _call(run, ["systemctl", "--user", "disable", "--now", *TIMERS])
    except ScheduleError as err:  # they were never on
        print(err)
    for name, *_ in PASSES:
        for kind in ("service", "timer"):
            (UNITS / f"{name}.{kind}").unlink(missing_ok=True)
    _call(run, ["systemctl", "--user", "daemon-reload"])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--remove", action="store_true")
    args = ap.parse_args(argv)
    try:
        remove() if args.remove else register()
    except ScheduleError as err:
        print(err)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
