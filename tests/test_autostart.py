from conftest import Home


def test_on_and_off_for_all_or_one(home: Home) -> None:
    assert home.run("claude-autostart").stdout == "alpha: off\nbeta: off\n"
    out = home.run("claude-autostart", "on").stdout
    assert out == "alpha: on, next look tomorrow\nbeta: on, next look tomorrow\n"
    assert home.calls("enable")[0] == "enable --now claude-alpha.timer"
    out = home.run("claude-autostart", "off", "beta").stdout
    assert out == "alpha: on, next look tomorrow\nbeta: off\n"
    assert home.calls("stop") == ["stop claude-beta.timer"]
    assert home.calls("disable") == ["disable claude-beta.timer"]


def test_without_any_session(home: Home) -> None:
    for timer in (home.path / ".config/systemd/user").iterdir():
        timer.unlink()
    home.maintenance("on")  # its own timer is not a session
    out = home.run("claude-autostart").stdout
    assert out.startswith("no sessions set up yet") and "maintenance-end" not in out
    assert home.maintenance("off").returncode == 0


def test_off_twice_is_fine(home: Home) -> None:
    assert home.run("claude-autostart", "off").returncode == 0
    assert home.calls("disable") == []


def test_status_mentions_maintenance(home: Home) -> None:
    home.maintenance("on")
    assert "nothing is started before that" in home.run("claude-autostart").stdout


def test_the_end_of_maintenance_starts_only_sessions_that_are_on(home: Home) -> None:
    home.run("claude-autostart", "on", "alpha")
    home.maintenance("on")
    assert home.maintenance("off").returncode == 0
    assert home.calls("start") == ["start --no-block claude-alpha.service"]


def test_unknown_names_and_commands_change_nothing(home: Home) -> None:
    assert home.run("claude-autostart", "on", "alpha", "x").returncode == 2
    assert home.run("claude-autostart", "nope").returncode == 2
    assert home.calls("enable") == []
