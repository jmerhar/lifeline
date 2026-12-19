# Changelog

Every release of lifeline, newest first. The image is `ghcr.io/jmerhar/lifeline`, and
`docker-compose.yml` pins the release line. Versions follow semantic versioning: a release that
needs something done by whoever runs it says what under **Upgrading**. Before 1.0, a minor release
may.

## 0.2.1 — 2026-12-19

### Fixed

- A browser ping replaying a User-Agent captured by an older Chromium announces that version in
  its client hints too, rather than the version actually running.

## 0.2.0 — 2026-12-19

### Added

- A footer names the version running and, for an image built by CI, links the commit it was
  built from.
- A newly stored session, imported or saved from the login browser, is checked straight away.
- A check that fails to run at all is recorded as "check could not run", with the reason, and
  retried with the same back-off as a failed request, instead of being retried on every tick.

### Changed

- The image built from every change to the main branch is tagged `edge`, as other images built
  on jigkit are, rather than `latest`. A deployment that followed `latest` should follow `edge`
  or a release line such as `0.1`.
- The scheduler sleeps until the next site falls due, looking at least every
  `SCHEDULER_TICK_SECONDS` (five minutes by default), and refreshes the risk warnings hourly and
  prunes history daily rather than on every tick.
- Both kinds of ping identify as the Chromium build lifeline drives. The plain HTTP ping sends
  the headers Chromium sends when it opens a page, in its order and with matching client hints.
  The browser ping keeps `navigator.webdriver` false, never calls itself `HeadlessChrome`, and
  gives the page the same languages the Accept-Language header asks for.
- The API answers a request without a login with the detail `not_authenticated`.

### Fixed

- The image builds with Playwright 1.65, whose browser driver needs `libatomic1`.

### Upgrading

- `SCHEDULER_TICK_SECONDS` is lifeline's own setting, defaulting to 300 rather than 60. It is now
  the longest wait between looks for due checks rather than a fixed tick.
- `DEFAULT_USER_AGENT`, when unset, is the bundled Chromium's User-Agent rather than a fixed
  Chrome 131 one. A value set explicitly still applies.
- A browser ping's Accept-Language is written by Chromium from the configured languages, which
  can add some of its own after them, such as `en-US`. The first language, which decides what a
  site serves, is unchanged.
- A script that calls the API and reads the 401 detail should expect `not_authenticated` rather
  than `not authenticated`.

## 0.1.0 — 2026-11-03

The first versioned release. Until now the image was published only as `latest`, from every
change to the main branch.

### Added

- Keeping logged-in website sessions alive: a session captured once, by logging in through a real
  browser streamed into the page or by pasting cookies, then visited on a schedule with the
  User-Agent it was captured with, its refreshed cookies kept.
- Telling a session that has died, by the login page or by text only a logged-in or a logged-out
  page shows, and warning through Apprise before a site's inactivity deadline.
- Bitwarden inside the image's browser, and a field that sends text across to it.
- Logins kept in the database, so logging out ends the session for good rather than leaving a
  signed cookie valid until it expires.
- Every write needs the interface's header and, with an Origin, the app's own; every response
  carries security headers: no content-type sniffing, a same-origin referrer, and no framing by
  other sites.

### Upgrading

- For an installation that ran the `latest` image: everyone is logged out once, since logins
  move from a signed cookie into the database. `SECRET_KEY` still protects the stored website
  sessions and is unchanged.
- First-run setup needs no token any more; a `SETUP_TOKEN` setting is ignored and can be removed.
- `docker-compose.yml` pins the release line `ghcr.io/jmerhar/lifeline:0.1` rather than `latest`.
- The image checks its own health with `python -m jigkit.healthcheck`. A compose file that
  overrides the health check with `python -m lifeline.healthcheck` should drop the override, as
  that module is gone.
