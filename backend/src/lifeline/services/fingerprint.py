"""What a request has to carry to look like a visit from the Chromium build lifeline drives.

The browser ping is that Chromium, and the plain HTTP ping stands in for it, so both identify as
the same browser: its User-Agent, and the version and platform its client hints announce. A
User-Agent that names another version, or a platform the hints contradict, is the inconsistency
bot detection looks for.
"""

import json
import platform
from functools import cache
from pathlib import Path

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


def languages(accept_language: str) -> list[str]:
    """The languages an Accept-Language value asks for, in order and without their weights."""
    tags = (part.split(";", 1)[0].strip() for part in accept_language.split(","))
    return [tag for tag in tags if tag and tag != "*"]


def fallback_user_agent(settings: Settings) -> str:
    """The User-Agent for a site with none captured: the configured one, or Chromium's own."""
    return settings.default_user_agent or chrome_user_agent(bundled_chromium_major())
