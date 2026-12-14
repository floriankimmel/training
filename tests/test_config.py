from pathlib import Path

import pytest

from training import config


def test_defaults_without_file(tmp_path: Path):
    config.load.cache_clear()
    assert config.get("timezone", tmp_path) == "Europe/Vienna"
    assert config.get("schedule.reminders_list", tmp_path) == "🏅 Trainingsplan"
    assert config.get("calendar.weekend_check", tmp_path) == []


def test_file_overrides_and_merges(tmp_path: Path):
    (tmp_path / "config.toml").write_text('timezone = "Europe/Berlin"\n[schedule]\nbackend = "markdown"\n')
    config.load.cache_clear()
    assert config.get("timezone", tmp_path) == "Europe/Berlin"
    assert config.get("schedule.backend", tmp_path) == "markdown"
    assert config.get("schedule.reminders_tag", tmp_path) == "training"   # default kept
    assert str(config.fit_dir(tmp_path)).startswith(str(Path.home()))


def test_unknown_key(tmp_path: Path):
    config.load.cache_clear()
    with pytest.raises(KeyError):
        config.get("nope.nothing", tmp_path)


def test_cli_prints_lists(capsys):
    assert config.main(["calendar.weekend_check"]) == 0
    assert config.main(["missing.key"]) == 1


def test_cli_lists_all_keys_and_suggests(capsys):
    assert config.main([]) == 0
    assert "data.fit_dir = " in capsys.readouterr().out
    assert config.main(["fit_folder"]) == 1
    assert "did you mean: data.fit_dir" in capsys.readouterr().err
