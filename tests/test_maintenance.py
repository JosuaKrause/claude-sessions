import pytest
from conftest import Home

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


def test_the_hook_speaks_only_while_on(home: Home) -> None:
    def hook() -> str:
        r = home.maintenance("hook")
        assert r.returncode == 0 and r.stderr == ""
        return r.stdout

    assert hook() == ""
    home.maintenance("on")
    assert hook().startswith("Maintenance is on until") and hook().count("\n") == 1
    home.run_out()
    assert hook() == ""


def test_a_project_can_add_its_own_steps(home: Home) -> None:
    steps = home.path / "project/.claude/maintenance.md"
    steps.parent.mkdir(parents=True)
    steps.write_text("Stop every agent.\n")
    home.env["CLAUDE_PROJECT_DIR"] = str(home.path / "project")
    assert home.maintenance("hook").stdout == ""
    home.maintenance("on")
    assert home.maintenance("hook").stdout.endswith("over: resume.\nStop every agent.\n")


@pytest.mark.parametrize("args", ["on 0", "on x", "nope"])
def test_refuses_bad_arguments(home: Home, args: str) -> None:
    assert home.maintenance(*args.split()).returncode == 2
