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
    for repo_dir, target in (("bin", home.bin), ("systemd", units)):
        for f in (REPO / repo_dir).iterdir():
            assert (target / f.name).resolve() == f
