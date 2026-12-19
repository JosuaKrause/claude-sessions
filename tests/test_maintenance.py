import os
import subprocess
import time

import pytest
from conftest import Home


def waits(p: subprocess.Popen[str]) -> None:
    with pytest.raises(subprocess.TimeoutExpired):
        p.wait(timeout=0.5)


def told(p: subprocess.Popen[str], what: str) -> str:
    """The listener said `maintenance WHAT`; return the change it asks to confirm."""
    out = p.communicate(timeout=5)[0]
    assert p.returncode == 0 and f"MAINTENANCE {what}" in out
    return out.split()[-1]


def listening(home: Home, *args: str) -> subprocess.Popen[str]:
    p = home.listen(*args)
    waits(p)
    return p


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


def test_start_and_end_are_each_told_once(home: Home) -> None:
    p = listening(home, "a")
    home.maintenance("on")
    change = told(p, "ON")
    p = listening(home, "a", change)
    home.maintenance("on", "8")  # a new end time is the same window
    waits(p)
    home.maintenance("off")
    p = listening(home, "a", told(p, "OFF"))
    next_window(home)
    told(p, "ON")


def test_running_out_is_told(home: Home) -> None:
    home.maintenance("on")
    p = listening(home, "a", told(home.listen("a"), "ON"))
    home.run_out()
    told(p, "OFF")


def test_end_during_a_restart_is_told_until_confirmed(home: Home) -> None:
    home.maintenance("on")
    listening(home, "a", told(home.listen("a"), "ON")).kill()
    home.run_out()
    told(home.listen("a"), "OFF")
    change = told(home.listen("a"), "OFF")
    listening(home, "a", change).kill()
    listening(home, "a")


def test_a_session_restarted_while_on_is_told(home: Home) -> None:
    home.maintenance("on")
    listening(home, "a", told(home.listen("a"), "ON")).kill()
    told(home.listen("a"), "ON")


def test_a_window_missed_completely_is_skipped(home: Home) -> None:
    listening(home, "a").kill()
    home.maintenance("on")
    home.run_out()
    listening(home, "a")


def test_a_new_window_is_not_taken_for_the_confirmed_one(home: Home) -> None:
    home.maintenance("on")
    change = told(home.listen("a"), "ON")
    home.run_out()
    next_window(home)
    assert told(home.listen("a", change), "ON") != change


def test_flag_file_of_the_first_version_has_no_id(home: Home) -> None:
    home.flag.touch()
    later = time.time() + 99
    os.utime(home.flag, (later, later))
    change = told(home.listen("a"), "ON")
    assert change == "on:0"
    p = listening(home, "a", change)
    home.maintenance("off")
    assert told(p, "OFF") == "off:0"


def test_sessions_are_independent_and_can_be_forgotten(home: Home) -> None:
    a, b = listening(home, "a"), listening(home, "b")
    home.maintenance("on")
    told(a, "ON")
    told(b, "ON")
    home.maintenance("forget", "b")
    status = home.maintenance("status").stdout
    assert "  a: " in status and "  b: " not in status


def test_the_newest_listener_of_a_name_wins(home: Home) -> None:
    old, new = listening(home, "a"), listening(home, "a")
    assert "replaced" in old.communicate(timeout=5)[0]
    home.maintenance("on")
    told(new, "ON")


def test_status_shows_who_has_confirmed(home: Home) -> None:
    home.maintenance("on")
    change = told(home.listen("a"), "ON")
    assert "  a: has not confirmed it yet, not listening\n" in home.maintenance("status").stdout
    p = listening(home, "a", change)
    assert "  a: has dealt with it, listening\n" in home.maintenance("status").stdout
    p.kill()
    p.wait()
    assert "  a: has dealt with it, not listening\n" in home.maintenance("status").stdout


@pytest.mark.parametrize("args", ["listen", "listen ../x", "listen a x", "on 0", "forget", "nope"])
def test_refuses_bad_arguments(home: Home, args: str) -> None:
    assert home.maintenance(*args.split()).returncode == 2
