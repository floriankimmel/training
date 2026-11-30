"""README stays current: every CLI command (python package + bin/training extras) is documented."""
import re
from pathlib import Path

from training.__main__ import COMMANDS

ROOT = Path(__file__).resolve().parents[1]
README = (ROOT / "README.md").read_text(encoding="utf-8")
WRAPPER = (ROOT / "bin" / "training").read_text(encoding="utf-8")


def _wrapper_extras() -> set[str]:
    return set(re.findall(r"^  ([a-z]+)\)", WRAPPER, re.M))


def test_every_command_in_readme_table():
    cmds = set(COMMANDS) | _wrapper_extras()
    assert {"setup", "check", "test"} <= cmds
    missing = sorted(c for c in cmds if f"| `training {c}` |" not in README)
    assert not missing, f"README.md command table lacks: {missing}"


def test_every_command_in_cli_help():
    usage = WRAPPER[WRAPPER.index("usage()"):WRAPPER.index("setup()")]
    missing = sorted(c for c in set(COMMANDS) | _wrapper_extras() if not re.search(rf"^  {c}\s", usage, re.M))
    assert not missing, f"bin/training usage lacks: {missing}"


def test_readme_links_resolve():
    dead = [p for p in re.findall(r"\]\(((?!https?:)[^)#]+)\)", README) if not (ROOT / p).exists()]
    assert not dead, f"README.md dead links: {dead}"
