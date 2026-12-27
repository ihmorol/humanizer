import shutil
import subprocess
from pathlib import Path

import pytest

from worker import ROOT, schedule


class Shell:
    """Records the commands. answers: the first words of a command -> (exit code, output)."""

    def __init__(self, answers=None):
        self.answers, self.seen = answers or {}, []

    def __call__(self, cmd, **_kw):
        self.seen.append(cmd)
        for start, (code, text) in self.answers.items():
            if " ".join(cmd).startswith(start):
                return subprocess.CompletedProcess(cmd, code, stdout=text, stderr=text)
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")


@pytest.fixture
def linux(tmp_path, monkeypatch):
    monkeypatch.setattr(schedule, "UNITS", tmp_path / "units")
    monkeypatch.setattr(schedule, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(schedule.sys, "platform", "linux")
    return tmp_path


def test_every_pass_has_a_service_and_a_timer():
    files = schedule.units(Path("/srv/humanizer"), "/srv/humanizer/.venv/bin/python", Path("/home/me/.humanizer"), "/usr/bin")
    assert sorted(files) == ["humanizer-mail.service", "humanizer-mail.timer", "humanizer-worker.service", "humanizer-worker.timer"]
    worker = files["humanizer-worker.service"].splitlines()
    assert 'ExecStart="/srv/humanizer/.venv/bin/python" -X utf8 -m worker.queue' in worker
    assert "WorkingDirectory=/srv/humanizer" in worker
    assert "StandardOutput=append:/home/me/.humanizer/worker.log" in worker
    assert "StandardError=append:/home/me/.humanizer/worker.log" in worker
    assert "UMask=0077" in worker  # customer files
    assert "Type=oneshot" in worker and "TimeoutStartSec=12h" in worker
    assert "OnCalendar=*:0/15" in files["humanizer-worker.timer"]
    assert "-m worker.mail" in files["humanizer-mail.service"] and "/mail.log" in files["humanizer-mail.service"]
    assert "OnCalendar=*:0/5" in files["humanizer-mail.timer"]


def test_paths_with_spaces_and_signs_stay_whole():
    """In a unit file % and $ have a meaning, and a space ends a word."""
    files = schedule.units(Path("/srv/100% my $work"), '/srv/100% my $work/"py"', Path("/home/me/a b"), "/opt/100%/bin")
    worker = files["humanizer-worker.service"].splitlines()
    assert 'ExecStart="/srv/100%% my $$work/\\"py\\"" -X utf8 -m worker.queue' in worker
    assert "WorkingDirectory=/srv/100%% my $work" in worker
    assert "StandardOutput=append:/home/me/a b/worker.log" in worker
    assert 'Environment="PATH=/opt/100%%/bin"' in worker


@pytest.mark.skipif(not shutil.which("systemd-analyze"), reason="no systemd here")
def test_systemd_accepts_the_units(tmp_path):
    root = tmp_path / "100% my work"
    root.mkdir()
    for name, text in schedule.units(root, shutil.which("python3"), tmp_path / "a b", "/usr/bin:/bin").items():
        (tmp_path / name).write_text(text, encoding="utf-8")
    done = subprocess.run(["systemd-analyze", "--user", "verify", *map(str, tmp_path.glob("humanizer-*"))],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "humanizer-" not in done.stderr, done.stderr


def test_linux_writes_the_units_and_starts_the_timers(linux, capsys):
    sh = Shell({"loginctl": (0, "yes\n")})
    schedule.register(run=sh)
    assert len(list((linux / "units").iterdir())) == 4
    assert str(ROOT) in (linux / "units" / "humanizer-worker.service").read_text(encoding="utf-8")
    ctl = [c[2:] for c in sh.seen if c[:2] == ["systemctl", "--user"]]
    assert ctl == [["daemon-reload"], ["enable", *schedule.TIMERS], ["restart", *schedule.TIMERS]]
    out = capsys.readouterr().out
    assert "15 minutes" in out and str(linux / "logs") in out and "enable-linger" not in out


def test_it_says_how_to_keep_the_emails_going_before_a_sign_in(linux, capsys):
    schedule.register(run=Shell({"loginctl": (0, "no\n")}))
    assert "loginctl enable-linger" in capsys.readouterr().out


def test_removing_stops_the_timers_and_leaves_other_units(linux):
    schedule.register(run=Shell())
    other = linux / "units" / "backup.timer"
    other.write_text("[Timer]", encoding="utf-8")
    sh = Shell()
    schedule.remove(run=sh)
    assert [p.name for p in (linux / "units").iterdir()] == ["backup.timer"]
    assert sh.seen[0] == ["systemctl", "--user", "disable", "--now", *schedule.TIMERS]
    schedule.remove(run=Shell({"systemctl --user disable": (1, "not loaded")}))  # nothing there: fine


def test_no_systemd_is_a_clear_message(linux, capsys):
    def no_systemctl(cmd, **_kw):
        raise FileNotFoundError(cmd[0])
    with pytest.raises(schedule.ScheduleError, match="systemctl"):
        schedule.register(run=no_systemctl)
    with pytest.raises(schedule.ScheduleError, match="Failed to connect to bus"):
        schedule.register(run=Shell({"systemctl": (1, "Failed to connect to bus: No medium found")}))


def test_windows_uses_the_task_scheduler_with_this_python(monkeypatch):
    monkeypatch.setattr(schedule.sys, "platform", "win32")
    sh = Shell()
    schedule.register(run=sh)
    [cmd] = sh.seen
    assert cmd[0] == "powershell" and cmd[cmd.index("-ExecutionPolicy") + 1] == "Bypass"
    assert cmd[cmd.index("-File") + 1] == str(ROOT / "worker" / "schedule.ps1")
    assert cmd[cmd.index("-Python") + 1] == schedule.sys.executable
    sh = Shell()
    schedule.remove(run=sh)
    assert "Unregister-ScheduledTask" in " ".join(sh.seen[0])


def test_the_windows_script_takes_the_python():
    script = (ROOT / "worker" / "schedule.ps1").read_text(encoding="utf-8")
    code = [line for line in script.splitlines() if line.strip() and not line.startswith("#")]
    assert code[0].startswith("param(") and "$Python" in code[0]


def test_another_system_is_refused(monkeypatch):
    monkeypatch.setattr(schedule.sys, "platform", "darwin")
    with pytest.raises(schedule.ScheduleError, match="Linux and Windows"):
        schedule.register(run=Shell())


def test_main_reports_a_failure(monkeypatch, capsys):
    def broken(run=None):
        raise schedule.ScheduleError("no systemd here")
    monkeypatch.setattr(schedule, "register", broken)
    assert schedule.main([]) == 1
    assert "no systemd here" in capsys.readouterr().out
