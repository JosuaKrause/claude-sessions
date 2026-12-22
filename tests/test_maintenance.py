import os
import subprocess
import time

import pytest
from conftest import Home, needs_jq

TIMER = ".config/systemd/user/claude-maintenance-end.timer"


def test_on_off_active_status(home: Home) -> None:
    assert home.maintenance("active").returncode == 1
    home.live()
    assert home.maintenance("status").stdout == "maintenance off\n  💤 nothing is running\n"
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
    assert first.startswith("Maintenance: ") and first.count("\n") == 1
    assert home.hook() == ""
    home.maintenance("on", "8")  # a new end time is no news
    assert home.hook() == ""
    assert home.hook("cleared").startswith("Maintenance: ")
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
    assert home.hook().startswith("Maintenance: ") and home.hook() == ""
    home.run_out()
    home.maintenance("on")
    assert home.hook().startswith("Maintenance: ") and home.hook() == ""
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
    known = home.path / ".local/state/claude-maintenance/sessions"
    long_ago = time.time() - 9 * 86400
    os.utime(known / "gone", (long_ago, long_ago))
    home.maintenance("on")
    assert [f.name for f in known.iterdir()] == ["recent"]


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


def status(home: Home) -> list[str]:
    return [line.strip() for line in home.maintenance("status").stdout.splitlines()[1:]]


@needs_jq
def test_status_shows_every_session(home: Home) -> None:
    worktree = str(home.path / "project/.claude/worktrees/x")
    home.live({"sessionId": "a"}, {"sessionId": "bbb", "cwd": worktree, "status": "busy"})
    assert status(home) == ["💤 a    idle", "🟢 bbb  working"]
    home.maintenance("on")
    assert status(home) == ["🔴 a    not told yet", "🔴 bbb  not told yet"]
    home.hook("a")
    home.hook("bbb")
    assert home.paused("bbb") == ""
    assert status(home) == ["🟡 a    told, idle, not paused yet", "🟡 bbb  paused, finishing up"]
    home.paused("a")
    home.live({"sessionId": "a"}, {"sessionId": "bbb"})
    assert status(home) == ["💤 a    paused", "💤 bbb  paused", "all that take part have paused"]
    assert home.hook("a") == ""  # a paused session isn't told again
    home.maintenance("off")
    assert home.hook("a") == OVER
    assert status(home) == ["💤 a    idle", "🟡 bbb  not told yet that it's over"]


@needs_jq
def test_wait_until_all_have_paused(home: Home) -> None:
    home.live({"sessionId": "a"})
    home.maintenance("on")
    home.hook()
    # the second look finds it paused
    home.fake("sleep", "CLAUDE_CODE_SESSION_ID=a claude-maintenance paused")
    r = home.maintenance("wait")
    assert r.returncode == 0
    first, second = r.stdout.split("maintenance on until ")[1:]
    assert first.endswith("\n  🟡 a  told, idle, not paused yet\n")
    assert second.endswith("\n  💤 a  paused\nall that take part have paused\n")
    assert r.stdout.endswith(home.maintenance("status").stdout)  # the same view


@needs_jq
def test_wait_blinks_in_a_terminal(home: Home) -> None:
    home.live({"sessionId": "a", "status": "busy"})
    home.maintenance("on")
    home.hook()
    home.fake(
        "sleep",
        """CLAUDE_CODE_SESSION_ID=a claude-maintenance paused
sed -i 's/busy/idle/' "$HOME/.local/bin/claude\"""",
    )
    ours, theirs = os.openpty()
    subprocess.run(
        [home.bin / "claude-maintenance", "wait"],
        env=home.env,
        stdout=theirs,
        check=True,
        timeout=20,
    )
    os.close(theirs)
    out = os.read(ours, 65536).decode()
    assert "  🟡 a  wrapping up" in out and "     a  wrapping up" in out
    assert "  💤 a  paused" in out and "\x01" not in out and out.endswith("\x1b[?7h\x1b[?25h")


@needs_jq
def test_wait_after_the_end_until_all_know(home: Home) -> None:
    home.live({"sessionId": "a"})
    assert home.maintenance("wait").stdout == "maintenance off\n  💤 a  idle\n"
    home.maintenance("on")
    home.hook()
    home.maintenance("off")
    home.fake("sleep", """echo '{"session_id": "a"}' | claude-maintenance hook >/dev/null""")
    r = home.maintenance("wait")
    assert r.returncode == 0
    first, second = r.stdout.split("maintenance off\n")[1:]
    assert first == "  🟡 a  not told yet that it's over\n" and second == "  💤 a  idle\n"


@needs_jq
def test_wait_after_the_end_stops_when_maintenance_starts_again(home: Home) -> None:
    home.live({"sessionId": "a"})
    home.maintenance("on")
    home.hook()
    home.maintenance("off")
    home.fake("sleep", "claude-maintenance on >/dev/null")
    r = home.maintenance("wait")
    assert (r.returncode, r.stderr) == (1, "maintenance was switched on meanwhile\n")


@needs_jq
def test_a_command_left_running_or_a_question_is_no_pause(home: Home) -> None:
    command = ["bash", "-c", "read -r x; : /shell-snapshots/"]  # as Claude Code starts them
    with subprocess.Popen(command, stdin=subprocess.PIPE) as running:
        home.live({"sessionId": "a", "pid": os.getpid()}, {"sessionId": "b", "status": "waiting"})
        assert status(home) == ["🟢 a  running a command", "🟢 b  waiting for you"]
        home.maintenance("on")
        assert status(home) == ["🔴 a  not told yet", "🔴 b  not told yet"]
        for session in ("a", "b"):
            home.hook(session)
            home.paused(session)
        assert status(home) == ["🟡 a  running a command", "🟡 b  waiting for you"]
        running.communicate(b"\n")
    assert status(home)[0] == "💤 a  paused"


@needs_jq
def test_wait_gives_up_when_maintenance_ends(home: Home) -> None:
    home.live({"sessionId": "a"})
    home.maintenance("on")
    home.fake("sleep", "claude-maintenance off")
    r = home.maintenance("wait")
    assert (r.returncode, r.stderr) == (1, "maintenance is over meanwhile\n")


@needs_jq
def test_wait_goes_on_when_the_sessions_cannot_be_listed(home: Home) -> None:
    home.maintenance("on")
    home.fake("claude", "exit 1")
    home.fake("sleep", "claude-maintenance off")
    assert home.maintenance("wait").returncode == 1


@needs_jq
def test_a_pause_counts_for_its_window_only(home: Home) -> None:
    home.live({"sessionId": "a"})
    home.maintenance("on")
    home.hook()
    home.paused()
    home.run_out()
    home.maintenance("on")
    assert status(home) == ["🔴 a  not told yet"]
    assert home.hook() != ""
    assert status(home) == ["🟡 a  told, idle, not paused yet"]


@needs_jq
def test_pausing_after_the_end_says_so(home: Home) -> None:
    home.maintenance("on")
    home.hook()
    home.maintenance("off")
    assert home.paused() == OVER and home.hook() == ""


@needs_jq
def test_old_sessions_and_those_started_by_hand_hear_nothing(home: Home) -> None:
    home.live({"sessionId": "old"}, {"sessionId": "hand", "id": "by hand", "status": "busy"})
    home.restart()
    home.maintenance("on")
    for event in ("UserPromptSubmit", "SessionStart"):
        assert home.hook("old", event, start=False) == ""
        assert home.hook("hand", event, start=False) == ""
    # an idle one isn't listed, one that works is: a restart would end its work
    assert status(home) == ["🟢 hand  working, not part of it", "all that take part have paused"]
    assert home.maintenance("wait").returncode == 0


@needs_jq
def test_a_told_session_hears_nothing_more_after_a_restart(home: Home) -> None:
    home.live({"sessionId": "a"})
    home.maintenance("on")
    home.hook()
    home.restart()
    home.maintenance("off")
    assert home.hook(start=False) == ""
    assert status(home) == ["💤 nothing is running"]


def test_log(home: Home) -> None:
    assert home.maintenance("log").stdout == "nothing yet\n"
    home.maintenance("off")
    home.maintenance("on")
    home.maintenance("on", "2")
    home.maintenance("ended")  # too early: ignored
    home.maintenance("off")
    home.maintenance("on")
    home.run_out()
    home.maintenance("ended")
    home.maintenance("ended")
    lines = [line.split("  ")[1] for line in home.maintenance("log").stdout.splitlines()]
    expected = ["on until ", "still on, now until ", "off", "on until ", "over, by time"]
    assert len(lines) == 5 and all(a.startswith(b) for a, b in zip(lines, expected, strict=True))


def sender(home: Home, answer: str) -> None:
    """Let a fake Claude list the sessions, and note and answer the call that sends the message."""
    listing = (home.bin / "claude").read_text().removeprefix("#!/bin/sh\n")
    sent = home.path / "sent"
    home.fake(
        "claude", f'if [ "$1" = -p ]; then echo "$*" >>\'{sent}\'; {answer}; exit; fi\n{listing}'
    )


def last_log(home: Home) -> str:
    return home.maintenance("log").stdout.splitlines()[-1].split("  ")[1]


def wait_for(home: Home, text: str) -> None:
    for _ in range(100):
        if text in home.maintenance("log").stdout:
            return
        time.sleep(0.05)
    raise AssertionError(home.maintenance("log").stdout)


@needs_jq
def test_on_wakes_the_sessions_that_take_part_once(home: Home) -> None:
    home.live({"sessionId": "a"}, {"sessionId": "gone", "pid": None})
    home.live({"sessionId": "a", "name": "my bot 09:36"}, {"sessionId": "hand", "id": "by hand"})
    sender(home, "echo OK")
    home.maintenance("on")
    wait_for(home, "sent a message to: my bot 09:36\n")
    sent = (home.path / "sent").read_text()
    assert "\nmy bot 09:36\nThe message is always: Maintenance was switched on: " in sent
    assert "hand" not in sent
    home.maintenance("on", "8")  # a new end time is no news
    home.maintenance("off")
    home.maintenance("wake", "on")  # switched off before the message went out
    assert (home.path / "sent").read_text() == sent


@needs_jq
@pytest.mark.parametrize("by_time", [False, True])
def test_the_end_wakes_only_the_sessions_that_were_told(home: Home, by_time: bool) -> None:
    home.live({"sessionId": "a", "name": "told"}, {"sessionId": "b", "name": "not told"})
    home.maintenance("on")
    home.hook("a")
    sender(home, "echo OK")
    if by_time:
        home.run_out()
        home.maintenance("ended")
        assert last_log(home) == "sent a message to: told"  # done when the service ends
    else:
        home.maintenance("off")
        wait_for(home, "sent a message to: told\n")
    sent = (home.path / "sent").read_text()
    assert "\ntold\nThe message is always: Maintenance is over: " in sent and "not told" not in sent
    assert home.hook("a") == OVER
    home.maintenance("wake", "over")  # it knows by now
    home.maintenance("on")
    home.hook("a")
    home.maintenance("wake", "over")  # switched on again before the message went out
    assert (home.path / "sent").read_text().count("is over: ") == 1


@needs_jq
@pytest.mark.parametrize("end", ["off", "ended"])
def test_a_failed_message_at_the_end_changes_nothing(home: Home, end: str) -> None:
    home.live({"sessionId": "a"})
    home.maintenance("on")
    home.hook()
    sender(home, "echo weekly limit; exit 1")
    if end == "ended":
        home.run_out()
    r = home.maintenance(end)
    assert r.returncode == 0 and r.stderr == ""
    wait_for(home, "they hear of it with their next prompt: weekly limit")
    assert home.maintenance("active").returncode == 1
    assert home.hook() == OVER


@needs_jq
@pytest.mark.parametrize("answer", ["echo no such session", "echo OK; exit 1", "exit 1"])
def test_a_failed_message_only_shows_in_the_log(home: Home, answer: str) -> None:
    home.live({"sessionId": "a"})
    sender(home, answer)
    r = home.maintenance("on")
    assert r.returncode == 0 and r.stderr == ""
    wait_for(home, "could not wake the sessions, they hear of it with their next prompt: ")
    assert home.maintenance("active").returncode == 0
    assert home.hook().startswith("Maintenance: ")


@needs_jq
def test_a_hanging_message_does_not_hold_up_the_switch(home: Home) -> None:
    home.live({"sessionId": "a"})
    sender(home, "sleep 4")
    start = time.monotonic()
    assert home.maintenance("on").returncode == 0  # would also wait for an open output
    assert home.maintenance("off").returncode == 0
    assert time.monotonic() - start < 3


@needs_jq
def test_waking_without_a_list_of_sessions(home: Home) -> None:
    home.maintenance("on")
    home.fake("claude", "exit 1")
    assert home.maintenance("wake", "on").returncode == 0
    assert last_log(home) == "could not wake the sessions: cannot list them"


def test_paused_is_for_claude(home: Home) -> None:
    assert home.maintenance("paused").returncode == 2


@pytest.mark.parametrize("args", ["on 0", "on x", "nope", "wake", "wake x"])
def test_refuses_bad_arguments(home: Home, args: str) -> None:
    assert home.maintenance(*args.split()).returncode == 2
