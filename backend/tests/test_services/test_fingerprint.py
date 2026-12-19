"""Identifying as the Chromium build lifeline drives."""

import json
from pathlib import Path

import pytest

from lifeline.config import Settings
from lifeline.services import fingerprint
from lifeline.services.fingerprint import (
    FALLBACK_CHROMIUM_MAJOR,
    bundled_chromium_major,
    chrome_user_agent,
    fallback_user_agent,
    languages,
)


class TestChromeUserAgent:
    @pytest.mark.parametrize(
        ("system", "token"),
        [
            ("Linux", "X11; Linux x86_64"),
            ("Darwin", "Macintosh; Intel Mac OS X 10_15_7"),
            ("Windows", "Windows NT 10.0; Win64; x64"),
            ("SunOS", "X11; Linux x86_64"),
        ],
    )
    def test_names_the_platform_the_way_chromium_does(self, system: str, token: str) -> None:
        assert chrome_user_agent(159, system) == (
            f"Mozilla/5.0 ({token}) AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/159.0.0.0 Safari/537.36"
        )

    def test_never_names_itself_headless(self) -> None:
        assert "Headless" not in chrome_user_agent(159)


class TestBundledChromium:
    @pytest.fixture(autouse=True)
    def _uncached(self) -> None:
        bundled_chromium_major.cache_clear()
        yield
        bundled_chromium_major.cache_clear()

    def test_reads_the_version_playwright_installs(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        manifest = tmp_path / "browsers.json"
        manifest.write_text(
            json.dumps(
                {
                    "browsers": [
                        {"name": "firefox", "browserVersion": "150.0"},
                        {"name": "chromium", "browserVersion": "161.0.8000.1"},
                    ]
                }
            )
        )
        monkeypatch.setattr(fingerprint, "_browsers_manifest", lambda: manifest)

        assert bundled_chromium_major() == 161

    @pytest.mark.parametrize("content", [None, "not json", '{"browsers": []}'])
    def test_falls_back_when_the_version_cannot_be_read(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, content: str | None
    ) -> None:
        manifest = tmp_path / "browsers.json"
        if content is not None:
            manifest.write_text(content)
        monkeypatch.setattr(fingerprint, "_browsers_manifest", lambda: manifest)

        assert bundled_chromium_major() == FALLBACK_CHROMIUM_MAJOR

    def test_falls_back_without_playwright(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(fingerprint, "_browsers_manifest", lambda: None)

        assert bundled_chromium_major() == FALLBACK_CHROMIUM_MAJOR

    def test_finds_the_installed_playwrights_manifest(self) -> None:
        manifest = fingerprint._browsers_manifest()

        assert manifest is not None and manifest.is_file()


class TestLanguages:
    @pytest.mark.parametrize(
        ("accept_language", "expected"),
        [
            ("en-GB,en;q=0.9", ["en-GB", "en"]),
            ("pt-PT", ["pt-PT"]),
            ("de;q=0.8, en", ["de", "en"]),
            ("fr, *;q=0.5", ["fr"]),
            ("", []),
        ],
    )
    def test_lists_the_languages_asked_for(self, accept_language: str, expected: list[str]) -> None:
        assert languages(accept_language) == expected


class TestFallbackUserAgent:
    def test_is_chromiums_own_when_none_is_configured(self, settings: Settings) -> None:
        assert fallback_user_agent(settings) == chrome_user_agent(bundled_chromium_major())

    def test_is_the_configured_one_when_set(self, settings: Settings) -> None:
        settings.default_user_agent = "Configured/1.0"

        assert fallback_user_agent(settings) == "Configured/1.0"
