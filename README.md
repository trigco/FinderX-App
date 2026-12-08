# FinderX — Android App (Phase 1)

The FinderX network scanner (Python, Termux edition 6.0.39) packaged as a
standalone Android app. No Termux, no code files to hand out — one APK.

## How it works

- **Engine: untouched.** `app/src/main/assets/finderx.py` is the exact
  FinderX 6.0.39 source. It runs on Chaquopy (Python 3.12) inside the app.
  At first launch the Kotlin side copies it to internal storage and runs it
  with `runpy` as `__main__`.
- **Console:** the app feeds the engine a bridged stdin/stdout. stdout text
  (ANSI included) is rendered by a small VT grid (`AnsiConsole.kt`), so the
  live scan board works like in Termux. `input()` reads lines the user
  sends from the console input box.
- **Real network info:** the engine already supports a "native Android
  bridge" JSON (`FINDERX_NETWORK_BRIDGE`) and gives it top priority over
  getprop fallbacks. `NetworkBridge.kt` writes that JSON from
  ConnectivityManager (DNS servers, gateway, interface, operator) every
  15 s from the foreground service. This is what fixes
  "No DNS IP is currently visible".
- **No mid-scan kills:** the Python session runs inside `ScanService`, a
  foreground service with a persistent notification.
- **Expiry:** same as the protected Termux build — the app stops starting
  sessions after 2026-12-31 (`FinderSession.EXPIRY`).

## Layout

- `app/src/main/python/launcher.py` — stdio/env bridge into the engine
- `app/src/main/java/com/finderx/app/` — `MainActivity` (Home/Console/
  Settings), `console/`, `net/`, `python/`, `service/`

## Build

CI (`.github/workflows/build.yml`) builds per-ABI debug APKs
(arm64-v8a + armeabi-v7a) on every push. Debug builds use a fresh signing
key per CI run — uninstall the previous build before installing a new one.
