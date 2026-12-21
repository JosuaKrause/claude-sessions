import json
import subprocess

from conftest import Home, needs_jq

pytestmark = needs_jq


def attach(home: Home, *sessions: dict[str, object]) -> subprocess.CompletedProcess[str]:
    (home.path / "sessions.json").write_text(json.dumps(sessions))
    home.fake(
        "claude", f"if [ $1 = agents ]; then cat '{home.path}/sessions.json'; else echo \"$*\"; fi"
    )
    return home.run("claude-session-attach", "alpha")


def test_opens_the_current_session_whatever_it_is_called(home: Home) -> None:
    home.run("claude-session-current", "set", "alpha", "2")
    old = {"id": "1", "name": "alpha", "pid": 1}
    assert (
        attach(home, old, {"id": "2", "name": "alpha 2026-12-19", "pid": 2}).stdout == "attach 2\n"
    )


def test_never_an_old_or_a_stopped_one(home: Home) -> None:
    old = {"id": "1", "name": "alpha", "pid": 1}
    assert attach(home, old).returncode == 1
    home.run("claude-session-current", "set", "alpha", "2")
    r = attach(home, old, {"id": "2"})
    assert r.returncode == 1 and r.stdout == "" and "isn't running" in r.stderr
    home.run("claude-session-current", "set", "alpha", "unknown")
    assert "unknown" in attach(home, old).stderr


def test_opens_in_the_folder_of_the_session(home: Home) -> None:
    home.run("claude-session-current", "set", "alpha", "2")
    folder = home.path / "my project"
    folder.mkdir()
    sessions = [{"id": "1", "pid": 1, "cwd": "/"}, {"id": "2", "pid": 2, "cwd": str(folder)}]
    (home.path / "sessions.json").write_text(json.dumps(sessions))
    home.fake("claude", '[ $1 != agents ] || exec cat "$HOME/sessions.json"; pwd')
    assert home.run("claude-session-attach", "alpha").stdout == f"{folder}\n"
    folder.rmdir()  # gone: still opens
    assert home.run("claude-session-attach", "alpha").returncode == 0


def test_ends_when_the_view_is_suspended(home: Home) -> None:
    home.run("claude-session-current", "set", "alpha", "2")
    home.fake(
        "claude",
        """[ $1 != agents ] || exec echo '[{"id": "2", "pid": 2}]'
kill -STOP $$; echo on""",
    )
    r = home.run("claude-session-attach", "alpha")  # a hang would be a timeout
    assert r.returncode == 0 and r.stdout == ""


def test_passes_on_a_failure(home: Home) -> None:
    home.run("claude-session-current", "set", "alpha", "2")
    home.fake(
        "claude", """if [ $1 = agents ]; then echo '[{"id": "2", "pid": 2}]'; else exit 3; fi"""
    )
    assert home.run("claude-session-attach", "alpha").returncode == 3


def test_needs_a_name(home: Home) -> None:
    assert home.run("claude-session-attach").returncode == 2


def test_a_session_is_current_however_many_there_are(home: Home) -> None:
    """The search ends at the first hit; the rest of the list must not make it fail then."""
    home.run("claude-session-current", "set", "a", "first")
    records = home.path / ".local/state/claude-sessions"
    other = (records / "a").read_text().replace("first", "x" * 50)
    for i in range(300):
        (records / f"b{i}").write_text(other)
    home.env["CLAUDE_JOB_DIR"] = "/jobs/first"
    assert home.run("claude-session-current").returncode == 0
    home.env["CLAUDE_JOB_DIR"] = "/jobs/old"
    assert home.run("claude-session-current").returncode == 1
