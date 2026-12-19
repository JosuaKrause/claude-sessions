import os
import time

import pytest
from conftest import Home, needs_jq

TIMER = ".config/systemd/user/claude-maintenance-end.timer"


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


OVER = "Maintenance over: resume.\n"


@needs_jq
def test_each_session_is_told_once_at_the_start_and_once_at_the_end(home: Home) -> None:
    assert home.hook() == ""
    home.maintenance("on")
    first = home.hook()
    assert first.startswith("Maintenance until ") and first.count("\n") == 1
    assert home.hook() == ""
    home.maintenance("on", "8")  # a new end time is no news
    assert home.hook() == ""
    assert home.hook("cleared").startswith("Maintenance until ")
    home.run_out()
    assert home.hook() == OVER and home.hook() == ""
    assert home.hook("new") == ""
    home.maintenance("on")
    assert home.hook() != ""


@needs_jq
def test_a_new_window_between_two_prompts_is_told(home: Home) -> None:
    home.maintenance("on")
    assert home.hook() != ""
    home.maintenance("off")
    home.maintenance("on")
    assert home.hook().startswith("Maintenance until ") and home.hook() == ""
    home.run_out()
    home.maintenance("on")
    assert home.hook().startswith("Maintenance until ") and home.hook() == ""
    home.maintenance("off")
    assert home.hook() == OVER


@needs_jq
def test_a_window_between_two_prompts_is_no_news(home: Home) -> None:
    home.hook()
    home.maintenance("on")
    home.maintenance("off")
    assert home.hook() == ""


@needs_jq
def test_a_session_start_while_on_is_told_again(home: Home) -> None:
    home.maintenance("on")
    assert home.hook() != "" and home.hook() == ""
    assert home.hook(event="SessionStart") != "" and home.hook() == ""
    home.maintenance("off")
    assert home.hook(event="SessionStart") == OVER


@needs_jq
def test_old_markers_go_when_maintenance_starts(home: Home) -> None:
    home.maintenance("on")
    home.hook("gone")
    home.hook("recent")
    told = home.path / ".local/state/claude-maintenance/told"
    long_ago = time.time() - 9 * 86400
    os.utime(told / "gone", (long_ago, long_ago))
    home.maintenance("on")
    assert [f.name for f in told.iterdir()] == ["recent"]


@needs_jq
def test_a_project_can_add_its_own_steps(home: Home) -> None:
    steps = home.path / "project/.claude/maintenance.md"
    steps.parent.mkdir(parents=True)
    steps.write_text("Stop every agent.\n")
    home.env["CLAUDE_PROJECT_DIR"] = str(home.path / "project")
    assert home.hook() == ""
    home.maintenance("on")
    assert home.hook().endswith("\nStop every agent.\n")
    home.maintenance("off")
    assert home.hook() == OVER


@pytest.mark.parametrize("args", ["on 0", "on x", "nope"])
def test_refuses_bad_arguments(home: Home, args: str) -> None:
    assert home.maintenance(*args.split()).returncode == 2
