"""What a request has to carry to look like a visit from the Chromium build lifeline drives.

The browser ping is that Chromium, and the plain HTTP ping stands in for it, so both identify as
the same browser: its User-Agent, and the version and platform its client hints announce. A
User-Agent that names another version, or a platform the hints contradict, is the inconsistency
bot detection looks for.
"""

import json
import platform
import re
from collections.abc import Sequence
from functools import cache
from pathlib import Path

import httpx

from ..config import Settings

#: Used only when the bundled Chromium's version cannot be read.
FALLBACK_CHROMIUM_MAJOR = 159

# The platform part of Chromium's User-Agent, which it freezes per operating system: the same
# string whatever the processor or the system's own version.
_PLATFORM_TOKENS = {
    "Linux": "X11; Linux x86_64",
    "Darwin": "Macintosh; Intel Mac OS X 10_15_7",
    "Windows": "Windows NT 10.0; Win64; x64",
}


#: What Chromium accepts when it navigates to a page.
CHROME_ACCEPT = (
    "text/html,application/xhtml+xml,application/xml;q=0.9,image/jxl,image/avif,image/webp,"
    "image/apng,*/*;q=0.8,application/signed-exchange;v=b3;q=0.7"
)
CHROME_ACCEPT_ENCODING = "gzip, deflate, br, zstd"

# Chromium lists a made-up brand beside its own in sec-ch-ua, varied by version so that sites
# cannot hard-code the list: its characters, version and position all follow from the major
# version (GetGreasedUserAgentBrandVersion in Chromium's user_agent_utils.cc).
_GREASE_CHARS = (" ", "(", ":", "-", ".", "/", ")", ";", "=", "?", "_")
_GREASE_VERSIONS = ("8", "99", "24")

# The sec-ch-ua-platform value for each platform a User-Agent can name, most specific first.
_HINT_PLATFORMS = (
    ("Windows", "Windows"),
    ("Android", "Android"),
    ("CrOS", "Chrome OS"),
    ("Macintosh", "macOS"),
    ("Linux", "Linux"),
)


def chrome_user_agent(major: int, system: str | None = None) -> str:
    """Chromium's User-Agent for version ``major`` on ``system`` (``platform.system()``'s name).

    The minor parts of the version are always zero in a User-Agent; Chromium reports them only
    through client hints a site asks for.
    """
    token = _PLATFORM_TOKENS.get(system or platform.system(), _PLATFORM_TOKENS["Linux"])
    return (
        f"Mozilla/5.0 ({token}) AppleWebKit/537.36 (KHTML, like Gecko) "
        f"Chrome/{major}.0.0.0 Safari/537.36"
    )


def _browsers_manifest() -> Path | None:
    """Playwright's list of the browser builds it drives, or None without Playwright."""
    try:
        import playwright
    except ImportError:
        return None
    return Path(playwright.__file__).parent / "driver" / "package" / "browsers.json"


@cache
def bundled_chromium_major() -> int:
    """The major version of the Chromium build Playwright installs."""
    manifest = _browsers_manifest()
    try:
        browsers = json.loads(manifest.read_text())["browsers"] if manifest else []
        version = next(b["browserVersion"] for b in browsers if b["name"] == "chromium")
        return int(version.split(".", 1)[0])
    except (OSError, ValueError, KeyError, StopIteration):
        return FALLBACK_CHROMIUM_MAJOR


def chromium_major(user_agent: str) -> int | None:
    """The Chrome major version a User-Agent names, or None for another browser."""
    match = re.search(r"\bChrome/(\d+)\.", user_agent)
    return int(match.group(1)) if match else None


def chromium_brands(major: int) -> list[tuple[str, str]]:
    """The brands, with their versions, that Chromium (not Google Chrome) lists at ``major``."""
    grease = (
        f"Not{_GREASE_CHARS[major % 11]}A{_GREASE_CHARS[(major + 1) % 11]}Brand",
        _GREASE_VERSIONS[major % 3],
    )
    chromium = ("Chromium", str(major))
    return [grease, chromium] if major % 2 == 0 else [chromium, grease]


def sec_ch_ua(major: int) -> str:
    """The sec-ch-ua header Chromium (not Google Chrome) sends at version ``major``."""
    return ", ".join(f'"{brand}";v="{version}"' for brand, version in chromium_brands(major))


def _hint_platform(user_agent: str) -> str:
    """The platform a User-Agent names, as client hints spell it."""
    return next((name for token, name in _HINT_PLATFORMS if token in user_agent), "Unknown")


def client_hints(user_agent: str) -> list[tuple[str, str]]:
    """The client hints Chromium sends with a User-Agent like this one, or none for another browser.

    Only the hints every request carries: a site has to ask for the rest.
    """
    major = chromium_major(user_agent)
    if major is None:
        return []
    return [
        ("sec-ch-ua", sec_ch_ua(major)),
        ("sec-ch-ua-mobile", "?1" if "Mobile" in user_agent else "?0"),
        ("sec-ch-ua-platform", f'"{_hint_platform(user_agent)}"'),
    ]


def user_agent_metadata(user_agent: str) -> dict[str, object] | None:
    """What a browser reporting this User-Agent says about itself in client hints, or None.

    In the shape Chromium's Emulation.setUserAgentOverride takes. The versions past the major one,
    and the platform's own version, are unknown and left at zero or empty, which is what a site
    sees for any value a browser declines to give.
    """
    major = chromium_major(user_agent)
    if major is None:
        return None
    brands = chromium_brands(major)
    return {
        "brands": [{"brand": brand, "version": version} for brand, version in brands],
        "fullVersionList": [
            {"brand": brand, "version": f"{version}.0.0.0"} for brand, version in brands
        ],
        "fullVersion": f"{major}.0.0.0",
        "platform": _hint_platform(user_agent),
        "platformVersion": "",
        "architecture": "x86" if "x86_64" in user_agent or "Win64" in user_agent else "",
        "model": "",
        "mobile": "Mobile" in user_agent,
        "bitness": "64" if "x86_64" in user_agent or "Win64" in user_agent else "",
        "wow64": False,
    }


def navigation_headers(user_agent: str, accept_language: str) -> list[tuple[str, str]]:
    """The headers Chromium sends when it opens a page typed into the address bar, in its order.

    Host comes first and Cookie last; the HTTP client adds both.
    """
    headers = [
        ("Connection", "keep-alive"),
        *client_hints(user_agent),
        ("Upgrade-Insecure-Requests", "1"),
        ("User-Agent", user_agent),
        ("Accept", CHROME_ACCEPT),
        ("Sec-Fetch-Site", "none"),
        ("Sec-Fetch-Mode", "navigate"),
        ("Sec-Fetch-User", "?1"),
        ("Sec-Fetch-Dest", "document"),
        ("Accept-Encoding", CHROME_ACCEPT_ENCODING),
    ]
    if accept_language:
        headers.append(("Accept-Language", accept_language))
    return headers


def use_headers(client: httpx.AsyncClient, headers: Sequence[tuple[str, str]]) -> None:
    """Make ``headers`` the only headers ``client`` sends of its own, in their order.

    httpx puts its defaults first whatever a client is given, and the order of headers is
    something a site can read.
    """
    for name in list(client.headers):
        del client.headers[name]
    client.headers.update(headers)


def languages(accept_language: str) -> list[str]:
    """The languages an Accept-Language value asks for, in order and without their weights."""
    tags = (part.split(";", 1)[0].strip() for part in accept_language.split(","))
    return [tag for tag in tags if tag and tag != "*"]


def fallback_user_agent(settings: Settings) -> str:
    """The User-Agent for a site with none captured: the configured one, or Chromium's own."""
    return settings.default_user_agent or chrome_user_agent(bundled_chromium_major())
