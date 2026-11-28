"""Help > Check for Updates asks the GitHub releases API."""

import io
import json

import pytest

from gui import config
from gui import main_frame


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


@pytest.fixture
def latest_release(monkeypatch):
    def install(tag):
        def urlopen(request, timeout):
            assert request.full_url == config.links['mMassLatestRelease']
            return FakeResponse(json.dumps({'tag_name': tag}).encode())
        monkeypatch.setattr(main_frame.urllib.request, 'urlopen', urlopen)
    monkeypatch.setattr(config, 'version', '6.0.1')
    return install


def check():
    # getAvailableUpdates does not use the frame itself
    return main_frame.mainFrame.getAvailableUpdates(None)


def test_newer_release_is_reported(latest_release):
    latest_release('v6.1.0')
    assert check()
    assert config.main['updatesAvailable'] == '6.1.0'


def test_same_or_older_release_is_not_an_update(latest_release):
    for tag in ('v6.0.1', 'v6.0.0'):
        latest_release(tag)
        assert check()
        assert config.main['updatesAvailable'] == config.version


def test_unparsable_tag_fails_quietly(latest_release):
    latest_release('nightly')
    assert not check()


def test_network_error_fails_quietly(monkeypatch):
    def urlopen(request, timeout):
        raise OSError('offline')
    monkeypatch.setattr(main_frame.urllib.request, 'urlopen', urlopen)
    assert not check()


def test_version_parsing():
    assert config.parseVersion('v6.0.1') == (6, 0, 1)
    assert config.parseVersion('6.10.0') > config.parseVersion('6.9.9')
    assert config.parseVersion(config.version) is not None
    assert config.parseVersion('6.0') is None
