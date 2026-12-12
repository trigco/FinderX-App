# FinderX

A network-recon toolkit for Android — scanner, DNS intelligence, CDN and
provider discovery — with a fully native Material 3 interface and the
original FinderX Python engine running underneath.

**Current release: FinderX 1.6.3** (engine 6.0.54)
**Download:** https://finderx.mominul.pro — always serves the latest build
(arm64 and arm32 APKs). The app also updates itself in place.

## What it does

- **Network Scanner** — IP, CIDR, range and wildcard targets over
  HTTP/HTTPS, DNS, DoH and DoT, with Hits / Redirects / Other / Errors
  outcomes, pause/resume and checkpoint recovery.
- **Wildcard Range Scan** — partial-octet wildcards (e.g. `104.42.1xx.2xx`)
  with a seven-probe DNS battery per DNS-active host
  (A · NS · TXT · RND · DPI · EDNS · NXD) and an honest score.
- **Provider CIDR Ranges** — scan a provider's official ranges, whole or
  per-CIDR subsets, streamed so memory stays flat on huge ranges.
- **DNS tools** — resolver inspect, single lookup, multi-resolver compare
  with presets, interception detection (reply source validation) and DPI
  canary judging against dns.google's published key.
- **Response Analyzer Pro** — one-shot HTTP/HTTPS checks, redirect rules,
  TLS-handshake hits, TLS chain viewer.
- **CDN / Content Delivery finder**, Dosu, DNS Resolver Pro, Provider
  Intelligence DB, import/export (TXT/JSON/CSV/XLSX), history, custom rules.
- **Console** — the original Termux console experience as a fallback tab,
  with a custom ANSI renderer and live typing.
- **Universal installer** — installs `.apk` files and split bundles
  (`.apks` / `.xapk` / `.apkm`, including OBB placement) through its own
  premium installer screen, with real failure reasons.
- **In-app updater** — Material 3 bottom sheet with logo, verified badge
  and an icon What's-new list; background update checks post a
  notification even while the app is closed; downloads resume and are
  cached so a failed install never re-downloads.

Design language: Material 3 Expressive, matte surfaces, full-palette
themes (dynamic color on Android 12+), spring-based page motion,
staggered card entrances, docked sheet-style bottom navigation.
Layouts adapt to any screen ratio; minimum Android 8.0 (API 26).

## Architecture

- **UI:** Kotlin + Jetpack Compose + Material 3 (single activity;
  Home / Tools / Console / Settings).
- **Engine:** the FinderX Python engine (single file, stdlib + `requests`)
  runs on Chaquopy (Python 3.11) inside the app. The engine ships as an
  encrypted asset and is decrypted in memory only; the app verifies its
  own signing certificate before starting.
- **Bridge:** `app/src/main/python/native_api.py` imports the engine as a
  module and exposes JSON-in/JSON-out functions; Kotlin calls them off the
  UI thread via Chaquopy. API failures return as data, never as crashes.
  Note: Chaquopy passes arguments **positionally** — parameter order in
  bridge functions is part of the contract.
- **Sync rule:** the Termux `.py` and the app share one engine. Whenever
  the engine changes, both are updated together; they must never drift.
- **Network bridge:** `net/NetworkBridge.kt` publishes real device network
  state (DNS servers, gateway, interface, operator of the active data SIM)
  for the engine and the Home screen.
- **Per-ABI builds:** `arm64` (arm64-v8a) and `arm32` (armeabi-v7a)
  flavors. Python 3.11 is required (3.12+ dropped 32-bit).

### Key files

| Path | What |
| --- | --- |
| `app/src/main/java/com/finderx/app/MainActivity.kt` | App shell, Home, Console, Settings, update sheet, installer screen |
| `app/src/main/java/com/finderx/app/NativeScreens.kt` | Theme/palettes, Tools, Scanner and most native tool screens |
| `app/src/main/java/com/finderx/app/ToolScreens.kt` | DNS tool screens |
| `app/src/main/java/com/finderx/app/Updater.kt` | Update check, download (cache + resume), install routing, notification |
| `app/src/main/java/com/finderx/app/UpdateWorker.kt` | Background periodic update check |
| `app/src/main/java/com/finderx/app/InstallReceiver.kt` | PackageInstaller results → notification + saved outcome |
| `app/src/main/python/native_api.py` | Python bridge into the engine |
| `app/src/main/python/engine_loader.py` | Encrypted-engine loader |
| `release-notes.txt` | What's-new text shipped with the next release |

## Build and release

CI (`.github/workflows/build.yml`, workflow name **build-apk**) builds and
publishes on every push to `main`:

1. Builds per-ABI APKs (JDK 17, Gradle 8.13).
2. Signs with the project's stable release key, so every update installs
   in place over the previous one. The signing key is maintainer-held;
   losing it would break in-place updates for existing users.
3. Publishes a GitHub Release tagged `v<versionName>` containing both APKs
   and `latest.json` (versionCode, versionName, notes). The in-app updater
   and the download site read `latest.json`, so both always serve the
   newest build automatically.

Versioning is semantic and user-facing (`versionName`, e.g. `1.3.9`);
`versionCode` increments silently and is never shown in the UI.

**Release checklist** (every release, no exceptions):

1. Bump `versionCode` and `versionName` in `app/build.gradle.kts`.
2. Rewrite `release-notes.txt` — first line `What's new in FinderX X.Y.Z`,
   then one `•` bullet per change, title first (`• Title: description`).
   The updater renders these as the icon What's-new list.
3. Update this README: current release line and the changelog below.
4. Push; verify the **build-apk** run is green (a separate Pages workflow
   also runs on push — do not mistake it for the APK build) and that
   `https://finderx.mominul.pro/latest.json` shows the new version.

## Changelog

- **1.6.3** — Scanner speed parity with the .py: console-sized
  in-flight window, light progress polling (counts only for the
  notification service, capped recent rows, no unused feed), windowed
  rate/ETA instead of cumulative, engine-settings threads honoured,
  slider up to 500, HCT palette cached. Protocol pills are tonal
  Material 3 like the result pills. Protocol selection, targets and
  threads survive leaving/re-entering the scanner mid-scan (restored
  from the running scan on reattach).
- **1.6.2** — HCT colour science: tones generated from the seed
  with Material colour utilities, like Material You itself.
- **1.6.1** — Seed-based tonal colour: background, surfaces and
  borders all generate from the preset accent, Material You style.
- **1.6.0** — Material tonal background, tool top bar as a rounded
  sheet like the nav, compact counts (1k, 1.1k, 100k, 1M).
- **1.5.2** — Swipeable pager removed: tabs are plain state, so
  nothing can jump to Settings or freeze taps after Start scan.
- **1.5.1** — Nav locked while a tool page is open; nav sheet
  consumes its touches. Kills the Start scan → Settings jump.
- **1.5.0** — Material 3 Expressive pass: tonal container surfaces
  (accent breath in every surface), larger display type.
- **1.4.9** — Pager lock guard: tool pages can no longer be yanked
  to another tab by a settled-page echo (Start scan → Settings).
- **1.4.8** — Material 3 tonal pills everywhere (semantic colour at
  low alpha, no hard-coded dark fills), responsive FlowRow wrapping.
- **1.4.7** — Scan stat pills wrap via FlowRow instead of breaking.
- **1.4.6** — Provider CIDR: IPv4/IPv6/Both family chips, ranges in
  separated IPv4/IPv6 sections; Restart scan button after stop/finish.
- **1.4.5** — No-skip scanning (engine 6.0.54): dead-IP fast-fail
  removed, every host probed individually; speed from cached TLS
  contexts, phase timeouts and parallelism only.
- **1.4.4** — HTTPS speed (engine 6.0.53): cached SSL contexts with
  session resumption, dead IP:port fast-fail after 2 connect timeouts.
- **1.4.3** — Pill layout fixes (short Reset/TLS timeout labels, capped
  width, green TLS-ok pill), Responses keeps 1000 rows, Dosu roots
  expand in parallel + Google dork browser button, busy time m/h.
- **1.4.2** — Every scan result tappable: Hits and Responses both open
  a detail dashboard sheet (full response/IP/provider/CDN/server/TLS,
  tap-to-copy rows). Includes 1.4.1 portal-hit fix + scan speed.
- **1.4.1** — Portal interception verdicts: scanner banner counts
  portal redirects (IP + domain HTTP alike), Response Analyzer flags
  portal 302s with an HTTPS-retest hint.
- **1.4.0** — Dosu phase-2 root expansion + RapidDNS (engine 6.0.50,
  robi: 934 hosts in test), redirect-chain follower with ISP portal
  marking, reverse-IP domain list in Response Analyzer.
- **1.3.14** — Dosu fixed (engine 6.0.49): crt.sh label query, urlscan
  prefix search, Bing/DDG sources, per-source status chips, honest
  0-found state; wavy busy progress replaces the segmented bar.
- **1.3.13** — Update sheet instantly on Home at every launch until
  installed (cached, Later is session-only); tab swipe locked inside
  tool pages so sliders/chips never switch tabs by accident.
- **1.3.12** — Tool pages scroll under the nav sheet too (black band
  gone inside every tool, not just the main tabs).
- **1.3.11** — Edge-to-edge pages under the nav sheet (no flat black
  band), update check on every launch, full Material You dynamic palette.
- **1.3.10** — Swipeable tabs (HorizontalPager, finger-follow with depth
  easing; edge back-gesture preserved), gentler Home motion.
- **1.3.9** — Background update-check worker (notification without opening
  the app), 30-minute in-app recheck, Home fade-settle instead of slide,
  What's-new nested-scroll fix, smaller list icons.
- **1.3.8** — Soft spring page motion (directional tab drift), animated
  nav icon pop with stretching indicator, staggered Tools/Settings cards.
- **1.3.7** — Update bottom sheet + notification with one-day snooze,
  verify-ring icon What's-new list with PREMIUM mark, upgraded Settings
  updater (status pill, icon list, state-aware pill).
- **1.3.5** — Engine 6.0.48: instant DPI verdict via dns.google published
  key; borderless docked sheet navigation.
- **1.3.3** — Engine 6.0.47 DPI canary fix; premium installer screen.
- **1.3.0** — Seven-probe DNS battery with pills and FULL ACTIVE mark;
  Home operator follows the active data SIM.
- **1.2.0** — Universal installer: APK + split bundles (.apks/.xapk/.apkm)
  with OBB placement.
- **1.0.0** — Semantic versioning replaces build numbers everywhere;
  real What's-new notes in the updater.

## Notes for maintainers

- The engine is the product: never drop features, downgrade, or change
  its architecture without the owner's explicit say-so. Termux
  compatibility of the `.py` must never break.
- System DNS is primary; DoH is fallback or explicit choice. CDN, Server
  and Provider are always separate fields. No evidence means
  "Not Disclosed" — never guess.
- Some ISPs intercept port-53 DNS; results carry source-IP evidence and
  interception warnings rather than presenting fake success.
- R8/minification is intentionally off: it risks breaking the
  Chaquopy/Python bridge in ways CI cannot catch.
