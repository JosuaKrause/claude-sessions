from conftest import REPO, Home


def test_on_and_off_for_all_or_one(home: Home) -> None:
    assert home.run("claude-autostart").stdout == "homemng: off\nnappy: off\n"
    out = home.run("claude-autostart", "on").stdout
    assert out == "homemng: on, next look tomorrow\nnappy: on, next look tomorrow\n"
    assert home.calls("enable")[0] == f"enable --now {REPO}/systemd/claude-homemng.timer"
    out = home.run("claude-autostart", "off", "nappy").stdout
    assert out == "homemng: on, next look tomorrow\nnappy: off\n"
    assert home.calls("stop") == ["stop claude-nappy.timer"]
    assert home.calls("disable") == ["disable claude-nappy.timer"]


def test_off_twice_is_fine(home: Home) -> None:
    assert home.run("claude-autostart", "off").returncode == 0
    assert home.calls("disable") == []


def test_status_mentions_maintenance(home: Home) -> None:
    home.maintenance("on")
    assert "nothing is started before that" in home.run("claude-autostart").stdout


def test_the_end_of_maintenance_starts_only_sessions_that_are_on(home: Home) -> None:
    home.run("claude-autostart", "on", "homemng")
    home.maintenance("on")
    assert home.maintenance("off").returncode == 0
    assert home.calls("start") == ["start --no-block claude-homemng.service"]


def test_unknown_names_and_commands_change_nothing(home: Home) -> None:
    assert home.run("claude-autostart", "on", "homemng", "x").returncode == 2
    assert home.run("claude-autostart", "nope").returncode == 2
    assert home.calls("enable") == []
