"""Identifying as the Chromium build lifeline drives."""

import json
from pathlib import Path

import httpx
import pytest

from lifeline.config import Settings
from lifeline.services import fingerprint
from lifeline.services.fingerprint import (
    FALLBACK_CHROMIUM_MAJOR,
    bundled_chromium_major,
    chrome_user_agent,
    chromium_brands,
    client_hints,
    fallback_user_agent,
    languages,
    navigation_headers,
    sec_ch_ua,
    use_headers,
    user_agent_metadata,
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


LINUX_CHROMIUM = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/159.0.0.0 Safari/537.36"
)


class TestClientHints:
    def test_matches_what_chromium_159_sends(self) -> None:
        # Read from the real browser: the brand list, its made-up brand and their order.
        assert sec_ch_ua(159) == '"Chromium";v="159", "Not/A)Brand";v="8"'

    def test_varies_the_made_up_brand_with_the_version(self) -> None:
        # An even version lists it first, with characters and a version of its own.
        assert sec_ch_ua(160) == '"Not)A;Brand";v="99", "Chromium";v="160"'

    @pytest.mark.parametrize(
        ("token", "hint_platform"),
        [
            ("X11; Linux x86_64", '"Linux"'),
            ("Macintosh; Intel Mac OS X 10_15_7", '"macOS"'),
            ("Windows NT 10.0; Win64; x64", '"Windows"'),
            ("X11; CrOS x86_64 14541.0.0", '"Chrome OS"'),
            ("Linux; Android 10; K", '"Android"'),
            ("Fuchsia", '"Unknown"'),
        ],
    )
    def test_names_the_platform_the_user_agent_does(self, token: str, hint_platform: str) -> None:
        user_agent = f"Mozilla/5.0 ({token}) AppleWebKit/537.36 Chrome/159.0.0.0 Safari/537.36"

        assert dict(client_hints(user_agent))["sec-ch-ua-platform"] == hint_platform

    def test_says_whether_the_browser_is_a_phone(self) -> None:
        phone = LINUX_CHROMIUM.replace("Safari", "Mobile Safari")

        assert dict(client_hints(LINUX_CHROMIUM))["sec-ch-ua-mobile"] == "?0"
        assert dict(client_hints(phone))["sec-ch-ua-mobile"] == "?1"

    def test_sends_none_for_another_browser(self) -> None:
        firefox = "Mozilla/5.0 (X11; Linux x86_64; rv:150.0) Gecko/20100101 Firefox/150.0"

        assert client_hints(firefox) == []


class TestNavigationHeaders:
    def test_are_chromiums_in_chromiums_order(self) -> None:
        headers = navigation_headers(LINUX_CHROMIUM, "en-GB,en;q=0.9")

        assert [name for name, _ in headers] == [
            "Connection",
            "sec-ch-ua",
            "sec-ch-ua-mobile",
            "sec-ch-ua-platform",
            "Upgrade-Insecure-Requests",
            "User-Agent",
            "Accept",
            "Sec-Fetch-Site",
            "Sec-Fetch-Mode",
            "Sec-Fetch-User",
            "Sec-Fetch-Dest",
            "Accept-Encoding",
            "Accept-Language",
        ]

    def test_leave_out_an_empty_language(self) -> None:
        names = [name for name, _ in navigation_headers(LINUX_CHROMIUM, "")]

        assert "Accept-Language" not in names


class TestUseHeaders:
    async def test_sends_exactly_these_in_this_order(self) -> None:
        sent: list[str] = []

        def handler(request: httpx.Request) -> httpx.Response:
            sent.extend(request.headers.keys())
            return httpx.Response(200)

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(handler), cookies={"session": "x"}
        ) as client:
            use_headers(client, [("B-Second", "2"), ("A-First", "1")])
            await client.get("https://example.org/")

        assert sent == ["host", "b-second", "a-first", "cookie"]


class TestUserAgentMetadata:
    def test_describes_the_browser_the_user_agent_names(self) -> None:
        metadata = user_agent_metadata(chrome_user_agent(131, "Linux"))

        assert metadata is not None
        assert metadata["brands"] == [
            {"brand": brand, "version": version} for brand, version in chromium_brands(131)
        ]
        assert metadata["fullVersion"] == "131.0.0.0"
        assert metadata["platform"] == "Linux"
        assert metadata["mobile"] is False
        assert (metadata["architecture"], metadata["bitness"]) == ("x86", "64")

    def test_matches_the_header_hints(self) -> None:
        user_agent = chrome_user_agent(160, "Darwin")
        metadata = user_agent_metadata(user_agent)

        assert metadata is not None
        brands = ", ".join(f'"{b["brand"]}";v="{b["version"]}"' for b in metadata["brands"])
        assert dict(client_hints(user_agent))["sec-ch-ua"] == brands
        assert f'"{metadata["platform"]}"' == dict(client_hints(user_agent))["sec-ch-ua-platform"]

    def test_leaves_the_architecture_empty_when_the_user_agent_does_not_say(self) -> None:
        metadata = user_agent_metadata(chrome_user_agent(159, "Darwin"))

        assert metadata is not None
        assert (metadata["architecture"], metadata["bitness"]) == ("", "")

    def test_says_nothing_for_another_browser(self) -> None:
        firefox = "Mozilla/5.0 (X11; Linux x86_64; rv:150.0) Gecko/20100101 Firefox/150.0"

        assert user_agent_metadata(firefox) is None
