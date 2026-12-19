import json
import os
import subprocess
import time

import pytest
from conftest import Home, needs_jq

pytestmark = needs_jq
TIMER = ".config/systemd/user/claude-maintenance-end.timer"


def quiet(p: subprocess.Popen[str]) -> subprocess.Popen[str]:
    with pytest.raises(subprocess.TimeoutExpired):
        p.wait(timeout=0.5)
    return p


def told(p: subprocess.Popen[str], what: str) -> None:
    """The hook woke the session and said that maintenance is WHAT."""
    err = p.communicate(timeout=5)[1]
    assert p.returncode == 2 and f"Maintenance is {what}" in err


def next_window(home: Home) -> None:
    time.sleep(1.1)  # the id of a window is its start in seconds
    home.maintenance("on")


def test_on_off_active_status(home: Home) -> None:
    assert home.maintenance("active").returncode == 1
    assert home.maintenance("status").stdout == "maintenance off\n"
    home.maintenance("on", "1")
    active = home.maintenance("active")
    assert active.returncode == 0 and active.stdout.strip() in home.maintenance("status").stdout
    home.maintenance("off")
    assert home.maintenance("active").returncode == 1


def test_a_timer_starts_the_sessions_when_the_time_is_up(home: Home) -> None:
    home.maintenance("on")
    end = int(home.flag.stat().st_mtime)
    timer = (home.path / TIMER).read_text()
    assert f"OnCalendar=@{end + 1}\n" in timer and "Persistent=true" in timer
    assert home.calls("restart") == ["restart claude-maintenance-end.timer"]
    home.maintenance("on", "8")
    assert f"OnCalendar=@{end + 1}\n" not in (home.path / TIMER).read_text()
    home.maintenance("off")
    assert not (home.path / TIMER).exists()


def test_start_and_end_are_each_told_once(home: Home) -> None:
    p = quiet(home.hook("a", "SessionStart"))
    home.maintenance("on")
    told(p, "on")
    p = quiet(home.hook("a"))
    home.maintenance("on", "8")  # a new end time is the same window
    quiet(p)
    home.maintenance("off")
    told(p, "over")
    p = quiet(home.hook("a"))
    next_window(home)
    told(p, "on")


def test_running_out_is_told(home: Home) -> None:
    home.maintenance("on")
    told(home.hook("a"), "on")
    p = quiet(home.hook("a"))
    home.run_out()
    told(p, "over")


def test_the_end_while_stopped_is_told_at_the_resume(home: Home) -> None:
    home.maintenance("on")
    told(home.hook("a"), "on")
    home.run_out()
    told(home.hook("a", "SessionStart"), "over")
    quiet(home.hook("a"))


def test_a_session_start_while_on_is_told_again(home: Home) -> None:
    home.maintenance("on")
    told(home.hook("a", "SessionStart"), "on")
    quiet(home.hook("a")).kill()
    told(home.hook("a", "SessionStart"), "on")


def test_a_new_session_after_maintenance_hears_nothing(home: Home) -> None:
    home.maintenance("on")
    home.run_out()
    quiet(home.hook("new", "SessionStart"))


def test_a_window_missed_completely_is_skipped(home: Home) -> None:
    quiet(home.hook("a")).kill()
    home.maintenance("on")
    home.run_out()
    quiet(home.hook("a"))


def test_only_the_newest_hook_of_a_session_waits(home: Home) -> None:
    old, other = quiet(home.hook("a")), quiet(home.hook("b"))
    new = quiet(home.hook("a"))
    assert old.communicate(timeout=5)[1] == "" and old.returncode == 0
    home.maintenance("on")
    told(new, "on")
    told(other, "on")


def test_a_cleared_session_is_told_once_and_again_after_the_clear(home: Home) -> None:
    old = quiet(home.hook("before", process="p"))
    new = quiet(home.hook("after", "SessionStart", process="p"))
    assert old.communicate(timeout=5)[1] == "" and old.returncode == 0
    home.maintenance("on")
    told(new, "on")
    told(home.hook("cleared", "SessionStart", process="p"), "on")
    home.maintenance("off")
    told(home.hook("cleared", process="p"), "over")


def test_the_hook_belongs_to_the_process_above_its_shell(home: Home) -> None:
    cmd = ["sh", "-c", f"'{home.bin}/claude-maintenance' hook; :"]
    p = subprocess.Popen(cmd, env=home.env, stdin=subprocess.PIPE, text=True)
    home.started.append(p)
    assert p.stdin
    p.stdin.write('{"session_id": "a", "hook_event_name": "Stop"}')
    p.stdin.close()
    time.sleep(0.5)
    pid_file = home.path / f".local/state/claude-maintenance/sessions/{os.getpid()}.pid"
    assert pid_file.exists()
    pid_file.unlink()  # ends it


def test_status_lists_running_sessions_with_the_hook(home: Home) -> None:
    live = [
        {"name": "homemng", "sessionId": "a", "pid": 1, "status": "busy"},
        {"name": "nappy", "sessionId": "b", "pid": 2, "status": "idle"},
        {"name": "by hand", "sessionId": "c", "pid": 3, "status": "idle"},
    ]
    home.fake("claude", f"echo '{json.dumps(live)}'")
    quiet(home.hook("a")).kill()
    home.maintenance("on")
    told(home.hook("b"), "on")
    lines = home.maintenance("status").stdout.splitlines()[1:]
    assert lines == ["  homemng: not told yet, busy", "  nappy: told, idle"]


def test_flag_file_of_the_first_version_has_no_id(home: Home) -> None:
    home.flag.touch()
    later = time.time() + 99
    os.utime(home.flag, (later, later))
    told(home.hook("a"), "on")
    quiet(home.hook("a"))


@pytest.mark.parametrize("args", ["on 0", "on x", "listen a", "nope"])
def test_refuses_bad_arguments(home: Home, args: str) -> None:
    assert home.maintenance(*args.split()).returncode == 2
