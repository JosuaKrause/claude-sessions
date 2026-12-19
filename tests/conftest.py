import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).parent.parent


class Home:
    """A throwaway home folder with the commands linked into it, as install.sh does."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.bin = path / ".local/bin"
        self.flag = path / ".config/claude-maintenance"
        self.bin.mkdir(parents=True)
        self.flag.parent.mkdir()
        for f in (REPO / "bin").iterdir():
            (self.bin / f.name).symlink_to(f)
        # systemctl: notes every call in `systemctl.log`; a timer is on if enabled/NAME.timer exists
        self.enabled = path / "enabled"
        self.enabled.mkdir()
        self.fake(
            "systemctl",
            f"""shift; echo "$*" >> '{path}/systemctl.log'
for last; do :; done
t='{self.enabled}'/$(basename "$last")
case $1 in
  enable) touch "$t" ;; disable) rm "$t" ;; is-enabled) [ -e "$t" ] ;; show) echo tomorrow ;;
esac""",
        )
        inherited = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
        self.env = {
            **inherited,
            "HOME": str(path),
            "PATH": f"{self.bin}:{os.environ['PATH']}",
        }

    def fake(self, name: str, body: str) -> None:
        f = self.bin / name
        f.write_text(f"#!/bin/sh\n{body}\n")
        f.chmod(0o755)

    def calls(self, verb: str) -> list[str]:
        log = self.path / "systemctl.log"
        lines = log.read_text().splitlines() if log.exists() else []
        return [line for line in lines if line.startswith(verb + " ")]

    def run(self, command: str, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
        cmd = [str(self.bin / command), *args]
        return subprocess.run(
            cmd, env=self.env, input=stdin, capture_output=True, text=True, timeout=5
        )

    def maintenance(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.run("claude-maintenance", *args)

    def hook(self, session: str = "a", event: str = "UserPromptSubmit") -> str:
        stdin = json.dumps({"session_id": session, "hook_event_name": event})
        r = self.run("claude-maintenance", "hook", stdin=stdin)
        assert r.returncode == 0 and r.stderr == ""
        return r.stdout

    def run_out(self) -> None:
        """Let the maintenance window end by time."""
        past = time.time() - 5
        os.utime(self.flag, (past, past))


@pytest.fixture
def home(tmp_path: Path) -> Home:
    return Home(tmp_path)


needs_jq = pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")
