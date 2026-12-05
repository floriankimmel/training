import io
import json
import urllib.error
import zipfile
from datetime import date

import pytest

from training import garmin

FIT = b"\x0e\x10\x00\x00\x00\x00\x00\x00.FIT" + b"\x00" * 8   # header bytes are enough: files are not decoded


def _zip(*names: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for n in names:
            z.writestr(n, FIT if n.endswith(".fit") else b"x")
    return buf.getvalue()


class FakeApi:
    def __init__(self, activities, files, token_status=200):
        self.activities, self.files, self.token_status, self.calls = activities, files, token_status, []

    def __call__(self, method, url, headers):
        self.calls.append((method, url, headers))
        if "/token" in url:
            assert headers["Authorization"] == "ApiKey KEY"
            if self.token_status != 200:
                raise urllib.error.HTTPError(url, self.token_status, "nope", {}, None)
            return b"JWT\n"
        assert headers["Authorization"] == "Bearer JWT"
        if "/search/activities" in url:
            start = int(url.split("start=")[1].split("&")[0])
            return json.dumps([{"activityId": a} for a in self.activities[start:start + garmin.PAGE]]).encode()
        aid = int(url.rsplit("/", 1)[1])
        if aid not in self.files:
            raise urllib.error.HTTPError(url, 404, "no file", {}, None)
        return self.files[aid]


def test_pull_downloads_new_files_and_skips_known(tmp_path):
    (tmp_path / "1.fit").write_bytes(FIT)
    api = FakeApi([1, 2, 3, 4], {2: _zip("2_ACTIVITY.fit"), 3: _zip("a.fit", "b.fit", "readme.txt")})
    lines = garmin.pull(tmp_path, date(2026, 12, 1), date(2026, 12, 5), "KEY", api)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["1.fit", "2.fit", "3-1.fit", "3-2.fit", "4.nofile"]
    assert (tmp_path / "2.fit").read_bytes() == FIT
    assert any("4: no .fit file" in ln for ln in lines)
    assert not any(c[1].endswith("/activity/1") for c in api.calls)      # known id: no download
    api.calls.clear()
    assert garmin.pull(tmp_path, date(2026, 12, 1), date(2026, 12, 5), "KEY", api) == []
    assert not any("/download-service/" in c[1] for c in api.calls)       # .nofile marker: not asked again


def test_pull_pages_through_search(tmp_path, monkeypatch):
    monkeypatch.setattr(garmin, "PAGE", 2)
    api = FakeApi([1, 2, 3], {i: _zip(f"{i}.fit") for i in (1, 2, 3)})
    garmin.pull(tmp_path, date(2026, 12, 1), date(2026, 12, 5), "KEY", api)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["1.fit", "2.fit", "3.fit"]
    search = [c[1] for c in api.calls if "/search/" in c[1]]
    assert len(search) == 2 and "startDate=2026-12-01" in search[0] and "endDate=2026-12-05" in search[0]


def test_expired_key_is_a_clear_error(tmp_path):
    with pytest.raises(garmin.GarminError, match="invalid or expired"):
        garmin.pull(tmp_path, date(2026, 12, 1), date(2026, 12, 5), "KEY", FakeApi([], {}, token_status=401))


def test_api_key_env_wins(monkeypatch):
    monkeypatch.setenv("GARMIN_PERSONAL_API_KEY", " k1 ")
    assert garmin.api_key() == "k1"


def test_api_key_missing(monkeypatch, tmp_path):
    monkeypatch.delenv("GARMIN_PERSONAL_API_KEY", raising=False)
    monkeypatch.setattr(garmin, "KEY_FILE", tmp_path / "none")
    monkeypatch.setattr(garmin.config, "get", lambda k, root=None: "training-test-no-such-service")
    with pytest.raises(garmin.GarminError, match="no Personal API key"):
        garmin.api_key()
