"""FinderX app launcher.

Bridges the untouched FinderX engine (finderx.py, copied to internal
storage by the Kotlin side) to the app console:

- sys.stdout/sys.stderr -> Kotlin ConsoleBridge.write() (ANSI text)
- sys.stdin             -> Kotlin ConsoleBridge.readLine() (blocking)
- FINDERX_NETWORK_BRIDGE env -> the JSON file the Kotlin side keeps fresh
  from ConnectivityManager (the engine already gives it top priority)
- COLUMNS env            -> console width, so the engine lays out correctly

The engine file itself is never modified for the app.
"""
import os
import runpy
import sys


class _Stdout:
    encoding = "utf-8"
    errors = "replace"

    def __init__(self, bridge):
        self._bridge = bridge

    def write(self, data):
        if data:
            self._bridge.write(str(data))
        return len(data) if data else 0

    def writelines(self, lines):
        for line in lines:
            self.write(line)

    def flush(self):
        pass

    def isatty(self):
        return True

    def fileno(self):
        raise OSError("app console has no fileno")


class _Stdin:
    encoding = "utf-8"
    errors = "replace"

    def __init__(self, bridge):
        self._bridge = bridge

    def readline(self, *args):
        line = self._bridge.readLine()
        if line is None:
            return ""
        return str(line)

    def isatty(self):
        return True

    def fileno(self):
        raise OSError("app console has no fileno")


def start(bridge, script_path, bridge_json_path, columns, cert_hash=""):
    os.environ["FINDERX_NETWORK_BRIDGE"] = str(bridge_json_path)
    os.environ["COLUMNS"] = str(columns or 80)
    os.environ.setdefault("TERM", "xterm-256color")
    sys.argv = ["finderx"]
    sys.stdout = _Stdout(bridge)
    sys.stderr = _Stdout(bridge)
    sys.stdin = _Stdin(bridge)
    try:
        if str(script_path).endswith(".enc"):
            import engine_loader

            engine_loader.run_main(str(script_path), cert_hash)
        else:
            runpy.run_path(str(script_path), run_name="__main__")
    except SystemExit:
        pass
    except EOFError:
        # The user stopped the session (stdin closed). That is a normal
        # exit, not a crash - no traceback, no file paths on screen.
        pass
    except BaseException as exc:
        # Keep failures honest but clean: one short line, never the
        # internal traceback with chaquopy/asset file paths.
        try:
            bridge.write("\r\n[Engine stopped: %s]\r\n" % type(exc).__name__)
        except Exception:
            pass
    finally:
        try:
            bridge.sessionEnded()
        except Exception:
            pass


def set_columns(columns):
    os.environ["COLUMNS"] = str(columns or 80)
