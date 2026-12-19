import json

import pytest
from conftest import Home, needs_jq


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


def service(home: Home, name: str) -> str:
    return (home.path / f".config/systemd/user/claude-{name}.service").read_text()


def test_add_update_remove(home: Home) -> None:
    for name in ("one", "two"):
        (home.path / name).mkdir()
    one, two = str(home.path / "one"), str(home.path / "two")
    r = home.run("claude-autostart", "add", "bot", one, """It's "5%" of $HOME\\x\nnext""")
    assert r.returncode == 0 and "bot: on, next look tomorrow" in r.stdout
    start = f'/claude-start-session bot "{one}" "It\'s \\"5%%\\" of $$HOME\\\\x\\nnext"\n'
    assert service(home, "bot").endswith(start) and "NAME" not in service(home, "bot")
    assert f'/claude-session-absent bot "{one}"\n' in service(home, "bot")
    assert home.run("claude-autostart", "add", "bot", one, "again").returncode == 2

    unit = home.path / ".config/systemd/user/claude-bot.service"
    unit.write_text(unit.read_text().replace("session bot ", "session bot-1 ") + "#mine\n")
    assert home.run("claude-autostart", "update", "bot", two, "new").returncode == 0
    assert service(home, "bot").endswith(f'/claude-start-session bot-1 "{two}" "new"\n#mine\n')

    assert home.run("claude-autostart", "remove", "bot").returncode == 0
    assert home.calls("stop") == ["stop claude-bot.timer"]
    assert "bot" not in home.run("claude-autostart").stdout and not unit.exists()
    assert home.run("claude-autostart", "add", "bot", one, "back").returncode == 0


def test_update_without_values_opens_an_editor(home: Home) -> None:
    home.run("claude-autostart", "update", "alpha")
    assert home.calls("edit") == ["edit --full claude-alpha.service"]


@pytest.mark.parametrize(
    "args",
    [
        ["add", "bad name", ".", "x"],
        ["add", "maintenance-end", ".", "x"],
        ["add", "new", "/no/such/folder", "x"],
        ["add", "new", ".", ""],
        ["add", "new", "."],
        ["update", "unknown", ".", "x"],
        ["remove", "unknown"],
        ["remove"],
    ],
)
def test_wrong_input_changes_nothing(home: Home, args: list[str]) -> None:
    units = home.path / ".config/systemd/user"
    before = sorted(units.iterdir())
    assert home.run("claude-autostart", *args).returncode == 2
    assert sorted(units.iterdir()) == before and home.calls("enable") == []


def hooks(home: Home) -> dict[str, object]:
    settings = json.loads((home.path / "bot/.claude/settings.local.json").read_text())
    return {k: [h["hooks"][0]["command"] for h in v] for k, v in settings["hooks"].items()}


@needs_jq
def test_add_puts_the_maintenance_hook_into_the_project_once(home: Home) -> None:
    folder = home.path / "bot"
    (folder / ".claude").mkdir(parents=True)
    mine = {"hooks": [{"type": "command", "command": "mine"}]}
    settings = folder / ".claude/settings.local.json"
    settings.write_text(json.dumps({"model": "x", "hooks": {"SessionStart": [mine]}}))
    home.run("claude-autostart", "add", "bot", str(folder), "go")
    hook = "[ ! -x ~/.local/bin/claude-maintenance ] || ~/.local/bin/claude-maintenance hook"
    assert hooks(home) == {"SessionStart": ["mine", hook], "UserPromptSubmit": [hook]}
    assert json.loads(settings.read_text())["model"] == "x"
    home.run("claude-autostart", "update", "bot", str(folder), "go on")
    assert hooks(home)["UserPromptSubmit"] == [hook]


@needs_jq
def test_add_leaves_unreadable_settings_alone(home: Home) -> None:
    settings = home.path / "bot/.claude/settings.local.json"
    settings.parent.mkdir(parents=True)
    settings.write_text("{ broken")
    r = home.run("claude-autostart", "add", "bot", str(home.path / "bot"), "go")
    assert r.returncode == 0 and "could not add the maintenance hook" in r.stderr
    assert settings.read_text() == "{ broken"
