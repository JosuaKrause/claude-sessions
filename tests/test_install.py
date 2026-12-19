import subprocess

from conftest import REPO, Home


def test_install_links_everything_and_keeps_a_different_old_file(home: Home) -> None:
    old = home.bin / "claude-maintenance"
    old.unlink()
    old.write_text("something else")
    for _ in range(2):
        subprocess.run([REPO / "install.sh"], env=home.env, check=True, capture_output=True)
    assert (home.bin / "claude-maintenance.before-claude-sessions").read_text() == "something else"
    units = home.path / ".config/systemd/user"
    for pattern, target in (("bin/*", home.bin), ("systemd/*.service", units)):
        for f in REPO.glob(pattern):
            assert (target / f.name).resolve() == f
    assert home.calls("enable") == []  # whether sessions start by themselves stays as it was
