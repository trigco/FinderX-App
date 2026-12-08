#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
FinderX  -  Advanced Network Recon & CDN Hunter
================================================
Scanner · Provider CIDRs · Response Checker · CDN Finder · Reverse IP
Port Scanner · IP/Domain WHOIS · DNS Lookup · Subdomain Finder

Requires : Python 3.8+ and `requests` (pip install requests); XLSX import optionally uses `openpyxl`
Run      : python finderx.py            (add --help for flags)

Use it only on hosts and networks you own or are allowed to test.
"""
import os
import sqlite3
import sys
import re
import json
import csv
import time
import math
import hashlib
import base64
import ssl
import urllib.parse
import socket
import subprocess
import random
import shutil
import atexit
import string
import bisect
import struct
import itertools
import threading
import tempfile
import ipaddress
import unicodedata
from html import unescape
from collections import deque, Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse, urljoin

try:
    import requests
    from requests.adapters import HTTPAdapter
    import urllib3
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
except ImportError:  # pragma: no cover
    print("FinderX needs the 'requests' package:   pip install requests")
    sys.exit(1)

__version__ = "6.0.39"
APP = "FinderX"

# ──────────────────────────────────────────────────────────────────────────────
#  1.  TERMINAL / THEME LAYER
# ──────────────────────────────────────────────────────────────────────────────
IS_TTY = sys.stdout.isatty()


def _detect_color():
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("FINDERX_COLOR") == "1":
        return True
    return IS_TTY


COLOR = _detect_color()
if os.name == "nt":          # enable ANSI on Windows 10+
    os.system("")


def _c(code):
    return code if COLOR else ""


def F(n):
    return _c("\033[38;5;%dm" % n)


RST = _c("\033[0m")
BOLD = _c("\033[1m")
DIM = _c("\033[2m")
# A small, deliberate palette — each colour has exactly ONE meaning everywhere
# in the app, so the person can learn it once instead of guessing per screen.
CY, BL, VI, PK = F(51), F(39), F(141), F(213)
GR, YL, RD, OR = F(84), F(221), F(203), F(208)
MU, DK, WH, TL = F(245), F(239), F(255), F(86)
# Semantic roles (use these, not raw colours, wherever possible):
C_HIT = F(46)     # bright green: matched / target found
C_REDIRECT = OR   # orange: 301/307/308 redirect — informational, not a match
C_302 = F(196)    # bright red: 302 redirect (requested as a distinct signal)
C_OTHER = F(226)  # bright yellow: a live response that didn't match the rule set
C_ERROR = RD      # red-orange: 5xx / connection error
C_DEAD = F(244)   # readable grey: timeout / no response
C_SSL = VI        # SSL/TLS handshake problem
GRAD = [51, 39]   # banner/brand gradient — kept to two related blues, not a rainbow

_ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def strip_ansi(s):
    return _ANSI.sub("", s)


def _cw(ch):
    if unicodedata.combining(ch) or ch in "\u200b\u200d\ufe0f":
        return 0
    return 2 if unicodedata.east_asian_width(ch) in ("W", "F") else 1


def dlen(s):
    """Display width of a string (ANSI-aware, wide-char aware)."""
    return sum(_cw(c) for c in strip_ansi(s))


def ansi_clip(s, n, ell="…"):
    """Clip a coloured string to n display columns."""
    if dlen(s) <= n:
        return s
    out, wd, limit = [], 0, max(0, n - (1 if ell else 0))
    for tok in re.split(r"(\x1b\[[0-9;?]*[A-Za-z])", s):
        if tok.startswith("\x1b"):
            out.append(tok)
            continue
        for ch in tok:
            k = _cw(ch)
            if wd + k > limit:
                return "".join(out) + ell + RST
            out.append(ch)
            wd += k
    return "".join(out)


def pad(s, n, align="l"):
    extra = n - dlen(s)
    if extra <= 0:
        return s
    if align == "r":
        return " " * extra + s
    if align == "c":
        return " " * (extra // 2) + s + " " * (extra - extra // 2)
    return s + " " * extra


def center(s, W):
    return " " * max(0, (W - dlen(s)) // 2) + s


def cols():
    return shutil.get_terminal_size((80, 24)).columns


def rows():
    return shutil.get_terminal_size((80, 24)).lines


def auto_feed_n(reserve=12, min_n=0, max_n=60):
    """
    How many live-feed rows fit the current terminal, instead of a fixed
    count. `reserve` is roughly how many lines the rest of a scan dashboard
    uses (banner/title, rule, pause banner slot, progress bar, 2 stat lines,
    speed sparkline, providers line, "live feed" rule, bottom rule, legend
    line) — whatever's left goes to the feed, clamped so it never overflows
    a short phone screen or runs away unbounded on a huge monitor.
    """
    try:
        h = rows()
    except Exception:
        h = 24
    # A minimum feed size must never force the dashboard outside a short
    # terminal. The caller can show an empty feed when the frame is small.
    return max(min_n, min(max_n, h - reserve))


def UW():
    """
    Usable width: adapts to the terminal (phone → desktop).
    Many mobile SSH/terminal apps report a stale or wrong column count
    (especially after a pinch-zoom, which usually doesn't send SIGWINCH),
    which used to make lines wrap unexpectedly and corrupt the live-redraw
    math. If the person has set Settings → Force display width, honour it
    unconditionally so they can lock a width that actually fits their screen.
    """
    try:
        forced = int(CFG.get("force_width") or 0)
    except Exception:
        forced = 0
    # Keep one column clear of the terminal edge: writing into the final
    # column can trigger an implicit wrap (and, on some terminals, a scroll).
    # A saved width is a preference, not permission to exceed the real frame.
    physical = max(1, cols() - 1)
    if forced >= 20:
        return min(forced, physical)
    return min(100, physical)


def w(s):
    sys.stdout.write(s)


def flush():
    try:
        sys.stdout.flush()
    except Exception:
        pass


def clear():
    if IS_TTY:
        w("\033[2J\033[3J\033[H")
        flush()


_LAST_FRAME_ROWS = 0


def full_redraw(lines, W=None):
    """Update the live dashboard in place without clearing/flashing the screen."""
    global _LAST_FRAME_ROWS
    W = W or UW()
    if not IS_TTY:
        # Repeated multi-line output is unreadable in pipes and log files.
        return
    max_rows = max(1, rows() - 1)  # avoid scrolling at the bottom edge
    out = [ansi_clip(str(line), W) for line in lines[:max_rows]]
    frame_rows = min(max_rows, max(_LAST_FRAME_ROWS, len(out)))
    out.extend([""] * (frame_rows - len(out)))
    # Home + erase each row before writing it. UW() reserves a column so none
    # of these lines wrap; cursor motion therefore stays deterministic.
    w("\033[H")
    for i, line in enumerate(out):
        w("\033[2K" + line)
        if i + 1 < len(out):
            w("\n")
    _LAST_FRAME_ROWS = len(out)
    flush()


def hide_cursor():
    if IS_TTY:
        w("\033[?25l")
        flush()


def show_cursor():
    if IS_TTY:
        w("\033[?25h")
        flush()


atexit.register(show_cursor)


def gradient(text, pal=GRAD, offset=0.0):
    if not COLOR:
        return text
    n = max(1, len(text) - 1)
    out = []
    for i, ch in enumerate(text):
        if ch == " ":
            out.append(ch)
            continue
        k = int((((i / n) + offset) % 1.0) * (len(pal) - 1) + 0.5)
        out.append(F(pal[k]) + ch)
    return "".join(out) + RST


# ---- small formatters -------------------------------------------------------
def fmt_dur(sec):
    sec = int(max(0, sec))
    if sec >= 86400:
        return "%dd %dh" % (sec // 86400, (sec % 86400) // 3600)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return ("%d:%02d:%02d" % (h, m, s)) if h else ("%02d:%02d" % (m, s))


def fmt_num(n):
    try:
        return "{:,}".format(int(n))
    except Exception:
        return str(n)


def fmt_big(n):
    n = float(n)
    for unit in ("", "K", "M", "B"):
        if abs(n) < 1000:
            return ("%.0f%s" % (n, unit)) if unit == "" or n >= 100 else ("%.1f%s" % (n, unit))
        n /= 1000.0
    return "%.1fT" % n


_EIGHTHS = " ▏▎▍▌▋▊▉█"
_SPARK = "▁▂▃▄▅▆▇█"


def pbar(frac, width, color=None):
    """Solid single-colour progress bar — a rainbow gradient here added noise
    without adding information, so the fill is now one deliberate colour."""
    color = color or CY
    frac = min(1.0, max(0.0, frac))
    width = max(4, width)
    total8 = int(frac * width * 8)
    full, rem = divmod(total8, 8)
    cells = []
    for i in range(width):
        if i < full:
            cells.append("█")
        elif i == full and rem:
            cells.append(_EIGHTHS[rem])
        else:
            cells.append(None)
    body = "".join(c for c in cells if c)
    track = "░" * (width - len(body))
    return color + body + RST + DK + track + RST


def spark(vals, width, color=None):
    """Single-colour sparkline (speed-over-time graph)."""
    color = color or TL
    vals = list(vals)[-width:]
    if not vals:
        return ""
    mx = max(vals) or 1
    return color + "".join(_SPARK[min(7, int(v / mx * 7.999))] for v in vals) + RST


def rule(label="", W=None, color=None, lab=None):
    W = W or UW()
    color = color if color is not None else DK
    lab = lab if lab is not None else CY
    if label:
        left = "%s──%s %s%s%s%s " % (color, RST, lab, BOLD, label, RST)
        return left + color + "─" * max(0, W - dlen(left)) + RST
    return color + "─" * W + RST


def box(lines, title="", W=None, color=None, tcolor=None, px=1):
    """Rounded box. Returns list of lines."""
    W = W or UW()
    color = color if color is not None else DK
    tcolor = tcolor if tcolor is not None else CY
    inner = W - 2
    if title:
        t = " %s%s%s%s%s " % (tcolor, BOLD, title, RST, color)
        top = color + "╭─" + t + "─" * max(0, inner - 1 - dlen(t)) + "╮" + RST
    else:
        top = color + "╭" + "─" * inner + "╮" + RST
    out = [top]
    for ln in lines:
        ln = ansi_clip(ln, inner - 2 * px)
        out.append(color + "│" + RST + " " * px + pad(ln, inner - 2 * px) + " " * px + color + "│" + RST)
    out.append(color + "╰" + "─" * inner + "╯" + RST)
    return out


def side_by_side(left, right, lw, gap=2):
    n = max(len(left), len(right))
    out = []
    for i in range(n):
        a = left[i] if i < len(left) else ""
        b = right[i] if i < len(right) else ""
        out.append(pad(ansi_clip(a, lw), lw) + " " * gap + b)
    return out


def kv(label, value, lw=11):
    return "%s%s%s %s" % (MU, pad(label, lw), RST, value)


def ok(m):
    print(" %s✔%s %s" % (GR, RST, m))


def bad(m):
    print(" %s✖%s %s" % (RD, RST, m))


def warn(m):
    print(" %s!%s %s" % (YL, RST, m))


def note(m):
    print(" %s◆%s %s%s%s" % (CY, RST, MU, m, RST))


def anim_on():
    return bool(CFG.get("animations")) and COLOR and IS_TTY


def nap(t):
    if anim_on():
        time.sleep(t)


# ---- Spinner ------------------------------------------------------------------
class Spinner:
    FR = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"

    def __init__(self, msg="", color=None):
        self.msg = msg
        self.color = color or CY
        self._stop = threading.Event()
        self._t = None
        self.live = IS_TTY and COLOR

    def __enter__(self):
        if self.live:
            hide_cursor()
            self._t = threading.Thread(target=self._run, daemon=True)
            self._t.start()
        else:
            print("  … " + strip_ansi(self.msg))
        return self

    def _run(self):
        i = 0
        while not self._stop.is_set():
            w("\r\033[K  %s%s%s %s" % (self.color, self.FR[i % len(self.FR)], RST,
                                       ansi_clip(self.msg, UW() - 6)))
            flush()
            i += 1
            time.sleep(0.08)

    def update(self, msg):
        self.msg = msg

    def __exit__(self, *a):
        self._stop.set()
        if self._t:
            self._t.join(0.4)
        if self.live:
            w("\r\033[K")
            show_cursor()
            flush()
        return False


# ---- Live task board ----------------------------------------------------------
def run_board(tasks, describe=None, workers=8, title="", on_result=None,
              compact=True, progress_fn=None):
    """
    Terminal-safe concurrent task runner.

    The old multi-row live board assumed every rendered row occupied exactly
    one physical terminal line. On Android terminals, wrapped Unicode/ANSI
    lines can occupy 2+ lines, so cursor-up-by-N corrupts the screen. The
    default renderer is now a single-line progress display.
    """
    labels = [l for l, _ in tasks]
    results = OrderedDict()
    lock = threading.Lock()
    sem = threading.Semaphore(max(1, int(workers)))
    started = {}

    def work(lbl, fn):
        with sem:
            t0 = time.time()
            with lock:
                started[lbl] = t0
            try:
                res = fn()
                okk, er = True, ""
            except Exception as e:
                res, okk = None, False
                er = (str(e).splitlines() or [e.__class__.__name__])[0][:90]

            entry = {
                "ok": okk,
                "res": res,
                "err": er,
                "secs": time.time() - t0,
            }

            if on_result:
                try:
                    on_result(lbl, entry)
                except Exception as e:
                    entry["save_error"] = str(e)[:100]

            with lock:
                results[lbl] = entry

    for label, fn in tasks:
        threading.Thread(
            target=work,
            args=(label, fn),
            daemon=True,
        ).start()

    n = len(labels)
    if n == 0:
        return OrderedDict()

    live = IS_TTY and COLOR
    started_at = time.monotonic()
    frames = "▰▰▰▰▰▰▰▰"

    # Always use the compact board for potentially large discovery jobs.
    # It never assumes a fixed number of physical terminal rows.
    try:
        if live:
            hide_cursor()

        while True:
            with lock:
                done = len(results)
                running = max(0, min(n, len(started) - done))

            if progress_fn:
                try:
                    detail = progress_fn(done, n)
                except Exception:
                    detail = "%d/%d complete" % (done, n)
            else:
                detail = "%d/%d complete · %d active" % (done, n, running)

            elapsed = time.monotonic() - started_at
            pct = int((done / float(n)) * 100)

            # One physical line only.
            bar_width = max(8, min(16, UW() // 5))
            filled = int((done / float(n)) * bar_width)
            bar = "█" * filled + "░" * (bar_width - filled)
            pulse = frames[int(elapsed * 4) % len(frames)]
            line = (
                " %s%s%s %s%s%s %s%d%%%s  %s  %s%.1fs%s"
                % (
                    CY, bar, RST, MU, pulse, RST,
                    GR if done == n else CY, pct, RST,
                    ansi_clip(detail, max(10, UW() - bar_width - 30)),
                    MU, elapsed, RST,
                )
            )

            if live:
                w("\r\033[2K" + ansi_clip(line, UW()))
                flush()
            else:
                # Non-TTY: don't spam every task. Print periodic milestones.
                if done == n:
                    print(strip_ansi(line))

            if done >= n:
                break

            time.sleep(0.12)

    except KeyboardInterrupt:
        if live:
            w("\r\033[2K")
            show_cursor()
            flush()
        print()
        raise Back()
    finally:
        if live:
            w("\r\033[2K")
            flush()
            show_cursor()

    return OrderedDict(
        (label, results[label])
        for label in labels
        if label in results
    )


# ---- prompts -------------------------------------------------------------------
class Back(Exception):
    """Raised to jump back to the previous menu."""


def _rl(s):
    return _ANSI.sub(lambda m: "\x01" + m.group(0) + "\x02", s)


def prompt(label=""):
    try:
        return input(_rl("%s╰─%s%s➤%s %s" % (MU, RST, CY, RST, label))).strip()
    except (KeyboardInterrupt, EOFError):
        print()
        raise Back()


def ask(label, hint="", default=None, allow_empty=False):
    line = "\n %s?%s %s%s%s" % (YL, RST, WH, label, RST)
    if hint:
        line += " %s%s%s" % (MU, hint, RST)
    if default not in (None, ""):
        line += " %s[%s]%s" % (MU, default, RST)
    print(line)
    v = prompt()
    if not v:
        if default is not None:
            return str(default)
        if allow_empty:
            return ""
        raise Back()
    return v


def choose(title, options, default=None, back=True):
    """options: list of (key, label, description)."""
    print("\n %s?%s %s%s%s" % (YL, RST, WH, title, RST))
    kl = max(len(str(k)) for k, _, _ in options)
    for k, l, d in options:
        print("   %s[%s]%s %s%s%s%s" % (CY, pad(str(k), kl), RST, WH, l, RST,
                                       ("  %s%s%s" % (MU, d, RST)) if d else ""))
    if back:
        print("   %s[0] Back%s" % (MU, RST))
    keys = {str(k).lower(): str(k) for k, _, _ in options}
    while True:
        v = prompt().lower()
        if v == "" and default is not None:
            return str(default)
        if back and v in ("0", "b", "back", ""):
            raise Back()
        if v in keys:
            return keys[v]
        bad("Invalid choice.")


def confirm(label, default=False):
    print("\n %s?%s %s%s%s %s(%s)%s" % (YL, RST, WH, label, RST, MU, "Y/n" if default else "y/N", RST))
    v = prompt().lower()
    if not v:
        return default
    return v in ("y", "yes", "1", "true", "h", "ha")


def pause(msg="Press ENTER to return…"):
    try:
        input(_rl("\n %s%s%s " % (MU, msg, RST)))
    except (KeyboardInterrupt, EOFError):
        print()


# ---- generic table renderer ------------------------------------------------------
def render_table(columns, rows_, W=None):
    """Responsive table renderer that tolerates narrow terminals and short rows."""
    W = max(12, int(W or UW()))
    if not columns:
        return []

    normalized = []
    width = len(columns)
    for row in rows_ or []:
        row = list(row)
        row.extend([""] * max(0, width - len(row)))
        normalized.append([
            str(x) if x is not None else "" for x in row[:width]
        ])

    widths = []
    for i, c in enumerate(columns):
        values = [str(c.get("h", ""))]
        values.extend(r[i] for r in normalized)
        wmax = max((dlen(v) for v in values), default=1)
        widths.append(max(1, min(int(c.get("max", 40)), wmax)))

    keep, total = [], 0
    for i in sorted(range(width), key=lambda k: columns[k].get("prio", 5)):
        gap = 2 if keep else 0
        need = widths[i] + gap
        if total + need <= max(1, W - 2) or not keep:
            keep.append(i)
            total += need
    keep.sort()

    available = max(1, W - 2 - 2 * (len(keep) - 1))
    current = sum(widths[i] for i in keep)
    if current > available:
        remaining = current - available
        for i in sorted(keep, key=lambda k: widths[k], reverse=True):
            if remaining <= 0:
                break
            reducible = max(0, widths[i] - 4)
            delta = min(reducible, remaining)
            widths[i] -= delta
            remaining -= delta

    lines = []
    hdr = "  ".join(
        pad(str(columns[i].get("h", "")), widths[i],
            columns[i].get("align", "l"))
        for i in keep
    )
    lines.append(" %s%s%s" % (MU, ansi_clip(hdr, W - 2), RST))
    lines.append(" %s%s%s" % (DK, "─" * min(W - 2, dlen(hdr)), RST))

    for row in normalized:
        cells = []
        for i in keep:
            txt = ansi_clip(row[i], widths[i])
            col = columns[i].get("color")
            if callable(col):
                col = col(row[i])
            cells.append(
                "%s%s%s" % (
                    col or "",
                    pad(txt, widths[i], columns[i].get("align", "l")),
                    RST if col else "",
                )
            )
        lines.append(" " + "  ".join(cells))
    return lines


def paint_table_rows(lines, row_colors, header_lines=2):
    """Apply bold semantic colour to complete table rows, leaving headers intact."""
    for index, color in enumerate(row_colors or []):
        line_index = int(header_lines) + index
        if line_index >= len(lines):
            break
        if color:
            lines[line_index] = BOLD + color + strip_ansi(lines[line_index]) + RST
    return lines


def print_columns(items, W=None, indent=2):
    """Print many short strings in a responsive grid."""
    W = W or UW()
    if not items:
        return
    cw_ = min(max(dlen(i) for i in items) + 2, W - indent)
    per = max(1, (W - indent) // cw_)
    for i in range(0, len(items), per):
        print(" " * indent + "".join(pad(x, cw_) for x in items[i:i + per]).rstrip())


def pager(lines, per_page=None, header=None):
    """Simple interactive pager for long outputs."""
    if per_page is None:
        per_page = max(8, rows() - 8)
    if len(lines) <= per_page or not IS_TTY:
        for l in lines:
            print(l)
        return
    pos = 0
    while pos < len(lines):
        if header:
            for h in header:
                print(h)
        for l in lines[pos:pos + per_page]:
            print(l)
        pos += per_page
        if pos >= len(lines):
            break
        left = len(lines) - pos
        try:
            a = input(_rl("\n %s── %d more · ENTER next · q stop ──%s " % (MU, left, RST))).strip().lower()
        except (KeyboardInterrupt, EOFError):
            print()
            break
        if a in ("q", "x", "0"):
            break

# ──────────────────────────────────────────────────────────────────────────────
#  2.  CONFIG · STORAGE · HISTORY
# ──────────────────────────────────────────────────────────────────────────────
try:
    BASE_DIR = Path(__file__).resolve().parent
except NameError:  # pragma: no cover
    BASE_DIR = Path.cwd()
DATA_DIR = BASE_DIR / "finderx_data"
RESULT_DIR = DATA_DIR / "results"
CONFIG_FILE = DATA_DIR / "config.json"
HISTORY_FILE = DATA_DIR / "history.json"
RANGES_FILE = DATA_DIR / "ranges_cache.json"
EXTERNAL_PROVIDER_DB = DATA_DIR / "external_provider_cidrs.sqlite3"
CUSTOM_NETWORK_FILE = DATA_DIR / "custom_networks.json"
CHECKPOINT_DIR = DATA_DIR / "checkpoints"
SCAN_DB_FILE = DATA_DIR / "scans.db"

# Worker threads can finish simultaneously, so persistence is serialized and
# JSON files are replaced atomically instead of being rewritten in-place.
_PERSIST_LOCK = threading.RLock()


def _atomic_write_text(path, payload, encoding="utf-8"):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with _PERSIST_LOCK:
        tmp.write_text(payload, encoding=encoding)
        os.replace(str(tmp), str(path))


def _atomic_write_json(path, value, *, indent=2):
    _atomic_write_text(
        path,
        json.dumps(value, indent=indent, ensure_ascii=False),
    )

LEGACY_HITS = "active_ips.txt"
LEGACY_SUBS = "subdomains.txt"

UA_DEFAULT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
              "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")

# The exact status-code set the person wants treated as "target found": a plain
# response from a live, addressable vhost. 302 is deliberately NOT in this list —
# it's shown in red as a redirect but never silently counted as a match.
DEFAULT_HIT_CODES = [200, 301, 303, 401, 402, 403, 404, 407, 421]  # 301 intentionally retained

DEFAULTS = {
    "threads": 0,            # 0 = auto
    "timeout": 5.0,
    "retries": 0,            # bulk scans: retries disabled by default to avoid retry storms
    "method": "GET",
    "user_agent": UA_DEFAULT,
    "host_header": "",
    "rules": "official",     # official | 2xx | live | custom
    "custom_codes": list(DEFAULT_HIT_CODES),
    "ssl_err_hit": False,     # bare-IP SSL/SNI errors are shown (violet) but not auto-counted as
                              # "found" — use a reverse-host (Settings → Host header, or when a
                              # scan offers it) to get the real status instead of a cert mismatch
    "show_all": True,
    "animations": True,
    "export": "txt",         # txt | json | csv | all
    "legacy_files": True,
    "port_timeout": 1.0,
    "force_width": 0,        # 0 = auto-detect; set e.g. 36/40 if your terminal misreports its size
    "live_save": True,       # append every hit to disk the instant it's found
    "auto_pause_offline": False, # never stop a scan just because targets timeout; manual pause remains available
    "_config_version": 4,
}


class Config(dict):
    def __init__(self):
        super().__init__(DEFAULTS)
        try:
            if CONFIG_FILE.exists():
                data = json.loads(CONFIG_FILE.read_text("utf-8"))
                self.update({k: v for k, v in data.items() if k in DEFAULTS})
                # Earlier defaults left scans running while the device was
                # offline. Enable the improved multi-endpoint watchdog once.
                if int(data.get("_config_version", 0) or 0) < 4:
                    self["auto_pause_offline"] = True
                self["_config_version"] = 4
        except Exception:
            pass

    def save(self):
        try:
            _atomic_write_json(CONFIG_FILE, dict(self), indent=2)
        except Exception:
            pass


CFG = Config()


def _normalize_config():
    """Repair stale or invalid settings before any scan starts."""
    try:
        CFG["threads"] = max(0, min(500, int(CFG.get("threads", 0))))
        CFG["timeout"] = max(0.5, min(60.0, float(CFG.get("timeout", 5.0))))
        CFG["retries"] = max(0, min(3, int(CFG.get("retries", 1))))
        CFG["port_timeout"] = max(0.1, min(30.0, float(CFG.get("port_timeout", 1.0))))
        CFG["force_width"] = max(0, min(500, int(CFG.get("force_width", 0))))

        CFG["method"] = str(CFG.get("method", "GET")).upper()
        if CFG["method"] not in {"GET", "HEAD"}:
            CFG["method"] = "GET"

        CFG["export"] = str(CFG.get("export", "txt")).lower()
        if CFG["export"] not in {"txt", "json", "csv", "all"}:
            CFG["export"] = "txt"

        valid_codes = []
        for code in CFG.get("custom_codes") or DEFAULT_HIT_CODES:
            try:
                code = int(code)
                if 100 <= code <= 599:
                    valid_codes.append(code)
            except (TypeError, ValueError):
                continue
        CFG["custom_codes"] = sorted(set(valid_codes)) or list(DEFAULT_HIT_CODES)
    except Exception:
        CFG.clear()
        CFG.update(DEFAULTS)


_normalize_config()


def ensure_dirs():
    try:
        RESULT_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        pass


def stamp():
    return time.strftime("%Y%m%d_%H%M%S")


def safe_name(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:48].strip("_") or "target"


def result_path(prefix, target, ext, custom_name=None):
    ensure_dirs()
    now = datetime.now().strftime("%Y%m%d_%H%M%S_%f")[:-3]
    if custom_name:
        stem = safe_name(Path(str(custom_name)).stem)
        return RESULT_DIR / ("%s.%s" % (stem, str(ext).lstrip(".")))
    return RESULT_DIR / (
        "%s_%s_%s.%s" % (
            safe_name(prefix), safe_name(target), now, str(ext).lstrip("."),
        )
    )


def load_history():
    try:
        return json.loads(HISTORY_FILE.read_text("utf-8"))
    except Exception:
        return []


def _checkpoint_path(key):
    return CHECKPOINT_DIR / (safe_name(key) + ".ckpt.json")


def _scan_db():
    """Open the local, offline SQLite checkpoint database."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(SCAN_DB_FILE), timeout=10)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("""
        CREATE TABLE IF NOT EXISTS scan_checkpoints (
            scan_key TEXT PRIMARY KEY,
            done INTEGER NOT NULL DEFAULT 0,
            total INTEGER NOT NULL DEFAULT 0,
            saved_at TEXT NOT NULL,
            version INTEGER NOT NULL DEFAULT 3,
            extra_json TEXT NOT NULL DEFAULT '{}'
        )
    """)
    conn.commit()
    return conn


def save_checkpoint(key, done, total, extra=None):
    """Persist a safe completed-prefix checkpoint to SQLite and legacy JSON."""
    if not key:
        return
    payload = {
        "version": 3,
        "done": max(0, int(done)),
        "total": max(0, int(total)),
        "time": time.strftime("%Y-%m-%d %H:%M:%S"),
        "extra": extra or {},
    }
    try:
        with _PERSIST_LOCK:
            conn = _scan_db()
            try:
                conn.execute("""
                    INSERT INTO scan_checkpoints
                    (scan_key, done, total, saved_at, version, extra_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(scan_key) DO UPDATE SET
                        done=excluded.done,
                        total=excluded.total,
                        saved_at=excluded.saved_at,
                        version=excluded.version,
                        extra_json=excluded.extra_json
                """, (
                    str(key), payload["done"], payload["total"], payload["time"],
                    payload["version"], json.dumps(payload["extra"], ensure_ascii=False),
                ))
                conn.commit()
            finally:
                conn.close()
        # JSON mirror keeps compatibility with older FinderX builds.
        _atomic_write_json(_checkpoint_path(key), payload, indent=2)
    except Exception:
        pass


def load_checkpoint(key):
    if not key:
        return None
    try:
        with _PERSIST_LOCK:
            conn = _scan_db()
            try:
                row = conn.execute(
                    "SELECT done,total,saved_at,version,extra_json "
                    "FROM scan_checkpoints WHERE scan_key=?",
                    (str(key),),
                ).fetchone()
            finally:
                conn.close()
        if row:
            try:
                extra = json.loads(row[4] or "{}")
            except Exception:
                extra = {}
            return {
                "version": int(row[3]), "done": int(row[0]),
                "total": int(row[1]), "time": row[2], "extra": extra,
            }
    except Exception:
        pass
    # Migrate JSON-only checkpoints created by older versions.
    try:
        pth = _checkpoint_path(key)
        if pth.exists():
            data = json.loads(pth.read_text("utf-8"))
            if data.get("version") == 2:
                save_checkpoint(key, data.get("done", 0), data.get("total", 0),
                                data.get("extra") or {})
                return load_checkpoint(key)
            return data
    except Exception:
        pass
    return None


def clear_checkpoint(key):
    if not key:
        return
    try:
        with _PERSIST_LOCK:
            conn = _scan_db()
            try:
                conn.execute("DELETE FROM scan_checkpoints WHERE scan_key=?", (str(key),))
                conn.commit()
            finally:
                conn.close()
    except Exception:
        pass
    try:
        pth = _checkpoint_path(key)
        if pth.exists():
            pth.unlink()
    except Exception:
        pass


def list_scan_checkpoints():
    """Return locally saved scan checkpoints without network access."""
    try:
        with _PERSIST_LOCK:
            conn = _scan_db()
            try:
                rows = conn.execute("""
                    SELECT scan_key,done,total,saved_at,version,extra_json
                    FROM scan_checkpoints ORDER BY saved_at DESC
                """).fetchall()
            finally:
                conn.close()
        out = []
        for key, done, total, saved_at, version, extra_json in rows:
            try:
                extra = json.loads(extra_json or "{}")
            except Exception:
                extra = {}
            out.append({
                "key": key, "done": int(done), "total": int(total),
                "time": saved_at, "version": int(version), "extra": extra,
            })
        return out
    except Exception:
        return []


def _serialize_target_set(target_set):
    """Compact, JSON-safe representation of lazy scan targets for direct resume."""
    segments = []
    for seg in getattr(target_set, "segs", []):
        kind = getattr(seg, "kind", "")
        item = {"kind": kind, "label": str(getattr(seg, "label", "") or "")}
        if kind == "range":
            item.update({"lo": int(seg.lo), "hi": int(seg.hi)})
        elif kind == "wild":
            item.update({"octets": [list(map(int, octet)) for octet in seg.octets]})
        elif kind == "list":
            # Avoid repeatedly storing huge imported target lists in SQLite.
            # Very large list scans can still resume from the original scan tool.
            if len(seg.items) > 50000:
                return None
            item.update({"items": [str(x) for x in seg.items]})
        else:
            return None
        segments.append(item)
    return {"segments": segments} if segments else None


def _deserialize_target_set(spec):
    if not isinstance(spec, dict):
        return None
    segments = []
    for item in spec.get("segments", []):
        if not isinstance(item, dict):
            return None
        kind, label = item.get("kind"), str(item.get("label", "") or "")
        if kind == "range":
            segments.append(RangeSeg(int(item["lo"]), int(item["hi"]), label))
        elif kind == "wild":
            segments.append(WildSeg([list(map(int, octet)) for octet in item["octets"]], label))
        elif kind == "list":
            segments.append(ListSeg([str(x) for x in item["items"]], label))
        else:
            return None
    return TargetSet(segments) if segments else None


def tool_saved_scans():
    """View/manage offline checkpoints; restart the same scan input to resume."""
    mini_header("Saved Scans", "offline SQLite checkpoints")
    items = list_scan_checkpoints()
    if not items:
        note("No saved checkpoints yet. Large scans autosave progress while running.")
        pause()
        return

    rows = []
    for i, item in enumerate(items, 1):
        pct = int(100 * item["done"] / max(1, item["total"]))
        title = item.get("extra", {}).get("title") or item["key"]
        rows.append([
            str(i), title, "%s / %s" % (
                fmt_num(item["done"]), fmt_num(item["total"])
            ), "%d%%" % pct, item["time"],
        ])
    for line in render_table([
        {"h": "#", "max": 4, "prio": 1},
        {"h": "Scan", "max": 34, "prio": 1},
        {"h": "Progress", "max": 22, "prio": 2},
        {"h": "%", "max": 6, "prio": 1},
        {"h": "Saved at", "max": 19, "prio": 3},
    ], rows):
        print(line)

    note("Choose “Resume a saved scan” and enter its number to continue directly from the saved checkpoint.")
    note("New checkpoints store target + endpoint settings. Older checkpoints can still be resumed from the original scan tool.")
    note("If the request count differs, FinderX will warn instead of silently pretending the old checkpoint was resumed.")
    choice = choose("Saved scan actions", [
        ("1", "Resume a saved scan", "continue from its saved checkpoint"),
        ("2", "Keep checkpoints", "return to menu"),
        ("3", "Delete one checkpoint", "exported result files remain untouched"),
        ("4", "Clear all checkpoints", "does not delete exports"),
    ], default="1")
    if choice == "1":
        raw = ask("Checkpoint number to resume")
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            item = items[int(raw) - 1]
            extra = item.get("extra") or {}
            spec = extra.get("resume_spec") if isinstance(extra, dict) else None
            target_set = _deserialize_target_set((spec or {}).get("targets")) if isinstance(spec, dict) else None
            endpoints = (spec or {}).get("endpoints", []) if isinstance(spec, dict) else []
            if target_set and endpoints and isinstance(endpoints, list):
                try:
                    endpoints = [(str(x[0]), int(x[1])) for x in endpoints if isinstance(x, (list, tuple)) and len(x) == 2]
                    if not endpoints:
                        raise ValueError("no saved endpoints")
                    _run_generic_scan(
                        target_set, endpoints,
                        str(extra.get("title") or item["key"]),
                        str(extra.get("subtitle") or "resumed saved scan"),
                        bool(spec.get("is_domain_mode", True)),
                        host_header=spec.get("host_header"),
                        checkpoint_key=item["key"],
                    )
                except Exception as exc:
                    bad("Could not resume saved scan: %s" % str(exc)[:140])
            else:
                warn("This checkpoint was created by an older FinderX version and has no direct-resume details.")
                note("Open the original scan tool and repeat the same target/settings to resume it.")
        else:
            bad("Invalid checkpoint number.")
    elif choice == "3":
        raw = ask("Checkpoint number")
        if raw.isdigit() and 1 <= int(raw) <= len(items):
            clear_checkpoint(items[int(raw) - 1]["key"])
            ok("Checkpoint removed.")
        else:
            bad("Invalid checkpoint number.")
    elif choice == "4":
        if confirm("Delete all saved scan checkpoints?", default=False):
            for item in items:
                clear_checkpoint(item["key"])
            ok("All checkpoints removed; exported results were kept.")
    pause()


def add_history(tool, target, info=""):
    try:
        with _PERSIST_LOCK:
            h = load_history()
            h.insert(0, {
                "tool": str(tool),
                "target": str(target),
                "info": str(info),
                "time": time.strftime("%Y-%m-%d %H:%M"),
            })
            _atomic_write_json(HISTORY_FILE, h[:50], indent=1)
    except Exception:
        pass


# ──────────────────────────────────────────────────────────────────────────────
#  3.  BANNER
# ──────────────────────────────────────────────────────────────────────────────
_GLYPH = {
    "F": ["███████╗", "██╔════╝", "█████╗  ", "██╔══╝  ", "██║     ", "╚═╝     "],
    "I": ["██╗", "██║", "██║", "██║", "██║", "╚═╝"],
    "N": ["███╗   ██╗", "████╗  ██║", "██╔██╗ ██║", "██║╚██╗██║", "██║ ╚████║", "╚═╝  ╚═══╝"],
    "D": ["██████╗ ", "██╔══██╗", "██║  ██║", "██║  ██║", "██████╔╝", "╚═════╝ "],
    "E": ["███████╗", "██╔════╝", "█████╗  ", "██╔══╝  ", "███████╗", "╚══════╝"],
    "R": ["██████╗ ", "██╔══██╗", "██████╔╝", "██╔══██╗", "██║  ██║", "╚═╝  ╚═╝"],
    "X": ["██╗  ██╗", "╚██╗██╔╝", " ╚███╔╝ ", " ██╔██╗ ", "██╔╝ ██╗", "╚═╝  ╚═╝"],
}
_SMALL = {
    "F": ["╔═╗", "╠╣ ", "╚  "], "I": ["╦", "║", "╩"], "N": ["╔╗╔", "║║║", "╝╚╝"],
    "D": ["╔╦╗", " ║║", "═╩╝"], "E": ["╔═╗", "║╣ ", "╚═╝"], "R": ["╦═╗", "╠╦╝", "╩╚═"],
    "X": ["═╗ ╦", "╔╩╦╝", "╩ ╚═"],
}


def _compose(glyphs, word):
    return ["".join(glyphs[ch][r] for ch in word) for r in range(len(glyphs[word[0]]))]


BANNER_FULL = _compose(_GLYPH, "FINDERX")
BANNER_SMALL = _compose(_SMALL, "FINDERX")
_X_FULL = len(_GLYPH["X"][0])
_X_SMALL = len(_SMALL["X"][0])


def _paint_banner(lines, x_w, shift=0.0):
    """Gradient on FINDER, solid hot-pink pulse on the X."""
    width = max(dlen(l) for l in lines)
    body = width - x_w
    out = []
    for r, ln in enumerate(lines):
        s = []
        for i, ch in enumerate(ln):
            if ch == " ":
                s.append(" ")
                continue
            if i >= body:
                s.append(F(213 if (r % 2 == 0) else 207) + BOLD + ch)
            else:
                k = (i / max(1, body)) * (len(GRAD) - 5) + r * 0.45 + shift * 3
                s.append(F(GRAD[int(min(len(GRAD) - 3, max(0, k)))]) + ch)
        out.append("".join(s) + RST)
    return out


def banner_lines(W=None, shift=0.0):
    W = W or UW()
    if W >= 56:
        raw, xw = BANNER_FULL, _X_FULL
    elif W >= 24:
        raw, xw = BANNER_SMALL, _X_SMALL
    else:
        return [center(gradient("▐ FinderX ▌"), W)]
    lines = _paint_banner(raw, xw, shift) if COLOR else raw
    return [center(l, W) for l in lines]


def tagline(W=None):
    W = W or UW()
    t1 = "%sAdvanced Network Recon Suite%s" % (WH, RST)
    badge = "%s v%s %s" % (BOLD, __version__, RST)
    if W >= 60:
        t2 = "%sScanner  ◆  CDN Finder  ◆  Recon  ◆  Ports  ◆  DNS  ◆  WHOIS%s" % (MU, RST)
    elif W >= 40:
        t2 = "%sScanner ◆ CDN ◆ Recon ◆ Ports ◆ DNS%s" % (MU, RST)
    else:
        t2 = ""
    out = [center(t1 + "  " + (F(207) + "[" + RST + gradient(badge.strip()) + F(207) + "]" + RST), W)]
    if t2:
        out.append(center(t2, W))
    return out


def credit_lines(W=None):
    """Compact, readable project credits for the main banner."""
    W = W or UW()
    dev_label = "Developer"
    channel_label = "Channel"
    dev_url = "t.me/mominulbio"
    channel_url = "t.me/FinderX_Pro"

    if W < 38:
        rows = [
            "%s◆ %s%s %s%s" % (F(213), dev_label, RST, WH, dev_url),
            "%s◆ %s%s %s%s" % (F(45), channel_label, RST, WH, channel_url),
        ]
    else:
        rows = [
            "%s✦ %s%s  %s%s%s" % (F(213), BOLD, dev_label, CY, dev_url, RST),
            "%s✦ %s%s  %s%s%s" % (F(45), BOLD, channel_label, CY, channel_url, RST),
        ]
    return [center(row, W) for row in rows]


def show_banner(animated=False):
    W = UW()
    print()
    if animated and anim_on():
        for i in range(7):
            w("\\033[%dA" % (len(banner_lines(W)) if i else 0) if i else "")
            for l in banner_lines(W, shift=i * 0.08):
                w("\\033[K" + l + "\\n")
            flush()
            time.sleep(0.045)
    else:
        for l in banner_lines(W):
            print(l)
    for l in tagline(W):
        print(l)
    print(center(rule("PROJECT CREDITS", W=W, lab=F(213)), W))
    for l in credit_lines(W):
        print(l)
    print()


def mini_header(title, sub=""):
    """Compact header used inside every tool screen."""
    clear()
    W = UW()
    print()
    print(" %s%s%s %s%s" % (gradient("FinderX"), RST, DK + "›" + RST, WH + BOLD + title + RST,
                           ("  " + MU + sub + RST) if (sub and W > 60) else ""))
    print(rule(W=W))


# ──────────────────────────────────────────────────────────────────────────────
#  4.  PROVIDER DATA  (built-in baselines + live sync)
# ──────────────────────────────────────────────────────────────────────────────
CLOUDFLARE_V4 = [
    "173.245.48.0/20", "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "141.101.64.0/18",
    "108.162.192.0/18", "190.93.240.0/20", "188.114.96.0/20", "197.234.240.0/22", "198.41.128.0/17",
    "162.158.0.0/15", "104.16.0.0/13", "104.24.0.0/14", "172.64.0.0/13", "131.0.72.0/22",
]
CLOUDFLARE_V6 = ["2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32",
                 "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32"]
CLOUDFRONT_V4 = [
    "13.32.0.0/15", "13.35.0.0/16", "13.224.0.0/14", "13.249.0.0/16", "18.64.0.0/14", "18.154.0.0/15",
    "18.160.0.0/15", "18.164.0.0/15", "18.172.0.0/15", "18.238.0.0/15", "3.160.0.0/14", "52.46.0.0/18",
    "52.84.0.0/15", "52.124.0.0/14", "52.222.128.0/17", "54.182.0.0/16", "54.192.0.0/16", "54.230.0.0/16",
    "54.239.128.0/18", "54.240.128.0/18", "64.252.64.0/18", "70.132.0.0/18", "99.77.128.0/18",
    "99.84.0.0/16", "99.86.0.0/16", "108.138.0.0/15", "130.176.0.0/16", "143.204.0.0/16",
    "144.220.0.0/16", "204.246.164.0/22", "204.246.168.0/22", "204.246.174.0/23", "204.246.176.0/20",
    "205.251.192.0/19", "216.137.32.0/19",
]
GOOGLE_V4 = [
    "8.8.4.0/24", "8.8.8.0/24", "8.34.208.0/20", "8.35.192.0/20", "23.236.48.0/20", "23.251.128.0/19",
    "35.190.0.0/17", "35.191.0.0/16", "64.233.160.0/19", "66.102.0.0/20", "66.249.64.0/19",
    "70.32.128.0/19", "72.14.192.0/18", "74.125.0.0/16", "104.132.0.0/14", "108.177.0.0/17",
    "130.211.0.0/16", "142.250.0.0/15", "172.217.0.0/16", "172.253.0.0/16", "173.194.0.0/16",
    "192.178.0.0/15", "199.192.112.0/22", "199.223.232.0/21", "207.223.160.0/20", "209.85.128.0/17",
    "216.58.192.0/19", "216.239.32.0/19",
]
AKAMAI_V4 = [
    "2.16.0.0/13", "23.0.0.0/12", "23.32.0.0/11", "23.64.0.0/14", "23.72.0.0/13", "72.246.0.0/15",
    "88.221.0.0/16", "92.122.0.0/15", "95.100.0.0/15", "96.6.0.0/15", "96.16.0.0/15", "104.64.0.0/10",
    "118.214.0.0/15", "173.222.0.0/15", "184.24.0.0/13", "184.50.0.0/15", "184.84.0.0/14",
]
FASTLY_V4 = [
    "23.235.32.0/20", "43.249.72.0/22", "103.244.50.0/24", "103.245.222.0/23", "103.245.224.0/24",
    "104.156.80.0/20", "140.248.64.0/18", "140.248.128.0/17", "146.75.0.0/17", "151.101.0.0/16",
    "157.52.64.0/18", "167.82.0.0/17", "167.82.128.0/20", "167.82.160.0/20", "167.82.224.0/20",
    "172.111.64.0/18", "185.31.16.0/22", "199.27.72.0/21", "199.232.0.0/16",
]
FASTLY_V6 = ["2a04:4e40::/32", "2a04:4e42::/32"]

PROVIDERS = OrderedDict([
    ("cloudflare", {"name": "Cloudflare", "color": OR, "v4": list(CLOUDFLARE_V4), "v6": list(CLOUDFLARE_V6),
                    "source": "built-in", "synced": "",
                    "http_ports": [80, 8080, 8880, 2052, 2082, 2086, 2095],
                    "https_ports": [443, 2053, 2083, 2087, 2096, 8443]}),
    ("cloudfront", {"name": "CloudFront", "color": F(214), "v4": list(CLOUDFRONT_V4), "v6": [],
                    "source": "built-in", "synced": ""}),
    ("fastly", {"name": "Fastly", "color": F(196), "v4": list(FASTLY_V4), "v6": list(FASTLY_V6),
                 "source": "official Fastly public IP list", "synced": ""}),
    ("azure_frontdoor", {"name": "Azure Front Door", "color": BL, "v4": [], "v6": [],
                          "source": "sync required (Microsoft Service Tags)", "synced": ""}),
    ("google", {"name": "Google", "color": BL, "v4": list(GOOGLE_V4), "v6": [],
                "source": "built-in", "synced": ""}),
    ("akamai", {"name": "Akamai", "color": F(45), "v4": list(AKAMAI_V4), "v6": [],
                "source": "built-in (ASN-based)", "synced": ""}),
    ("imperva", {"name": "Imperva", "color": PK, "v4": [], "v6": [],
                  "source": "RIPEstat BGP supplement (sync required)", "synced": ""}),
    ("cdn77", {"name": "CDN77", "color": CY, "v4": [], "v6": [],
                "source": "RIPEstat BGP supplement (sync required)", "synced": ""}),
    ("gcore", {"name": "Gcore", "color": BL, "v4": [], "v6": [],
                "source": "RIPEstat BGP supplement (sync required)", "synced": ""}),
])


PROVIDER_BASELINES = {
    key: {"v4": tuple(info.get("v4", ())), "v6": tuple(info.get("v6", ()))}
    for key, info in PROVIDERS.items()
}


def _normalized_provider_cidrs(values, version):
    out = set()
    for raw in values or ():
        try:
            net = ipaddress.ip_network(str(raw), strict=False)
            if net.version == version and net.is_global:
                out.add(str(net))
        except (ValueError, TypeError):
            continue
    return sorted(out, key=lambda x: (int(ipaddress.ip_network(x).network_address),
                                     ipaddress.ip_network(x).prefixlen))


def _merge_provider_ranges(key, v4=(), v6=()):
    """Keep built-in/current cached CIDRs and union in fresh provider feeds."""
    info = PROVIDERS[key]
    base = PROVIDER_BASELINES.get(key, {"v4": (), "v6": ()})
    info["v4"] = _normalized_provider_cidrs(
        list(base.get("v4", ())) + list(info.get("v4", ())) + list(v4 or ()), 4)
    info["v6"] = _normalized_provider_cidrs(
        list(base.get("v6", ())) + list(info.get("v6", ())) + list(v6 or ()), 6)


def _load_range_cache():
    try:
        data = json.loads(RANGES_FILE.read_text("utf-8"))
        for k, v in data.items():
            if k in PROVIDERS and isinstance(v, dict):
                _merge_provider_ranges(k, v.get("v4", ()), v.get("v6", ()))
                PROVIDERS[k]["source"] = v.get("source", PROVIDERS[k]["source"])
                PROVIDERS[k]["synced"] = v.get("synced", PROVIDERS[k]["synced"])
    except Exception:
        pass


def save_range_cache():
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        RANGES_FILE.write_text(json.dumps({k: {"v4": p["v4"], "v6": p["v6"], "synced": p["synced"],
                                                "source": p["source"]}
                                           for k, p in PROVIDERS.items() if p.get("synced")}), "utf-8")
    except Exception:
        pass


class RangeIndex:
    """O(log n) IP → provider lookup built from the CIDR lists."""

    def __init__(self):
        self.v4 = {}
        self.v6 = {}
        self.rebuild()

    def rebuild(self):
        self.v4, self.v6 = {}, {}
        for key, p in PROVIDERS.items():
            nets = []
            for c in p["v4"]:
                try:
                    nets.append(ipaddress.ip_network(c, strict=False))
                except ValueError:
                    pass
            nets = sorted(ipaddress.collapse_addresses(nets), key=lambda n: int(n.network_address))
            self.v4[key] = ([int(n.network_address) for n in nets], [int(n.broadcast_address) for n in nets], nets)
            n6 = []
            for c in p["v6"]:
                try:
                    n6.append(ipaddress.ip_network(c, strict=False))
                except ValueError:
                    pass
            self.v6[key] = n6

    def lookup(self, ip):
        """Returns provider key or None."""
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            return None
        if a.version == 4:
            v = int(a)
            for key, (starts, ends, _) in self.v4.items():
                i = bisect.bisect_right(starts, v) - 1
                if i >= 0 and v <= ends[i]:
                    return key
        else:
            for key, nets in self.v6.items():
                for n in nets:
                    if a in n:
                        return key
        lookup_fn = globals().get("_provider_db_lookup")
        if lookup_fn:
            try:
                matches = lookup_fn(str(a))
                if matches:
                    slug = matches[0][0]
                    ext_key = "ext_" + slug
                    if ext_key not in PROVIDERS:
                        try:
                            meta = next((r for r in _provider_db_list() if r[0] == slug), None)
                        except Exception:
                            meta = None
                        if meta:
                            PROVIDERS[ext_key] = {
                                "name": meta[1], "color": CY, "v4": [], "v6": [],
                                "source": "external provider DB", "synced": meta[4] or ""
                            }
                            PROVIDER_BASELINES[ext_key] = {"v4": (), "v6": ()}
                    return ext_key
            except Exception:
                pass
        return None

    def count(self, key):
        return sum(n.num_addresses for n in self.v4[key][2])

    def networks(self, key):
        return self.v4[key][2]


_load_range_cache()
RANGES = RangeIndex()


def prov_name(key):
    if key in PROVIDERS:
        return PROVIDERS[key]["name"]
    if str(key).startswith("cdn:"):
        slug = str(key)[4:]
        return {"aws_elb": "AWS ELB", "edgio_edgecast": "Edgio", "f5_bigip": "F5 BigIP",
                "ddos_guard": "DDoS-Guard", "bunnycdn": "BunnyCDN", "cdn77": "CDN77"}.get(
                    slug, slug.replace("_", " ").title())
    return "Generic"


def prov_color(key):
    if key in PROVIDERS:
        return PROVIDERS[key]["color"]
    colors = {"fastly": F(196), "azure": BL, "imperva": PK, "sucuri": OR,
              "bunnycdn": GR, "keycdn": CY, "netlify": GR, "vercel": WH,
              "edgio_edgecast": F(214), "ddos_guard": RD, "cdn77": CY,
              "gcore": BL, "stackpath": PK, "aws_elb": OR, "f5_bigip": YL}
    name = str(key)[4:] if str(key).startswith("cdn:") else ""
    return colors.get(name, MU)


def prov_tag(key):
    """Coloured, single-width provider tag."""
    if key and (key in PROVIDERS or str(key).startswith("cdn:")):
        return "%s●%s %s" % (prov_color(key), RST, prov_name(key))
    return "%s○ Generic%s" % (DK, RST)


def provider_key_for_name(name):
    """Map detected CDN names to stable stats keys; keep header-only vendors countable."""
    clean = re.sub(r"[^a-z0-9]+", "", str(name or "").lower())
    aliases = {re.sub(r"[^a-z0-9]+", "", info["name"].lower()): key
               for key, info in PROVIDERS.items()}
    aliases.update({"azure": "azure_frontdoor", "azurefrontdoor": "azure_frontdoor",
                    "amazon": "cdn:aws_elb", "aws": "cdn:aws_elb", "edgioedgecast": "cdn:edgio_edgecast",
                    "f5bigip": "cdn:f5_bigip", "ddosguard": "cdn:ddos_guard", "bunnycdn": "cdn:bunnycdn"})
    if clean in aliases:
        return aliases[clean]
    return "cdn:" + (re.sub(r"[^a-z0-9]+", "_", str(name or "").lower()).strip("_") or "unknown")


# ──────────────────────────────────────────────────────────────────────────────
#  5.  SIGNATURES & TABLES
# ──────────────────────────────────────────────────────────────────────────────
# (cdn name, [(header, substring-or-None), ...])
CDN_HEADER_SIGS = [
    ("Cloudflare", [
        ("server", "cloudflare"), ("cf-ray", None), ("cf-cache-status", None),
        ("cf-request-id", None), ("nel", "cloudflare")
    ]),
    ("CloudFront", [
        ("server", "cloudfront"), ("x-amz-cf-id", None), ("x-amz-cf-pop", None),
        ("via", "cloudfront"), ("x-cache", "cloudfront")
    ]),
    ("Akamai", [
        ("server", "akamaighost"), ("server", "akamai"), ("x-akamai-request-id", None),
        ("x-akamai-transformed", None), ("akamai-grn", None), ("x-check-cacheable", None),
        ("x-akamai-session-info", None)
    ]),
    ("Google", [
        ("server", "gws"), ("server", "gse"), ("server", "esf"), ("server", "gfe"),
        ("server", "google frontend"), ("x-goog-generation", None), ("via", "google")
    ]),
    ("Fastly", [
        ("x-fastly-request-id", None), ("fastly-debug-digest", None),
        ("x-served-by", "cache-"), ("x-cache", "hit"), ("x-cache-hits", None),
        ("via", "varnish")
    ]),
    ("Azure", [
        ("x-azure-ref", None), ("x-msedge-ref", None), ("x-ms-request-id", None),
        ("x-azure-origin-group", None)
    ]),
    ("Imperva", [
        ("x-iinfo", None), ("x-cdn", "imperva"), ("set-cookie", "visid_incap"),
        ("set-cookie", "incap_ses")
    ]),
    ("Sucuri", [
        ("x-sucuri-id", None), ("x-sucuri-cache", None), ("server", "sucuri")
    ]),
    ("BunnyCDN", [
        ("server", "bunnycdn"), ("cdn-pullzone", None), ("cdn-requestid", None),
        ("cdn-cache", None)
    ]),
    ("KeyCDN", [
        ("server", "keycdn"), ("x-edge-location", None)
    ]),
    ("Netlify", [
        ("server", "netlify"), ("x-nf-request-id", None), ("x-nf-request-id", None)
    ]),
    ("Vercel", [
        ("server", "vercel"), ("x-vercel-id", None), ("x-vercel-cache", None)
    ]),
    ("DDoS-Guard", [
        ("server", "ddos-guard"), ("x-ddos-guard", None)
    ]),
    ("StackPath", [
        ("x-hw", None), ("server", "stackpath"), ("x-sp-cache", None)
    ]),
    ("Edgio/Edgecast", [
        ("x-ec-cache", None), ("x-ec-check-cacheable", None),
        ("server", "edgecast"), ("server", "edgio")
    ]),
    ("F5 BigIP", [
        ("server", "bigip"), ("set-cookie", "bigipserver")
    ]),
    ("AWS ELB", [
        ("server", "awselb"), ("x-amzn-trace-id", None)
    ]),
    ("Gcore", [
        ("server", "gcore"), ("x-gcore-cache", None), ("x-gcore-request-id", None)
    ]),
]
ORIGIN_SERVERS = [("nginx", "Nginx"), ("apache", "Apache"), ("litespeed", "LiteSpeed"), ("microsoft-iis", "IIS"),
                  ("openresty", "OpenResty"), ("caddy", "Caddy"), ("gunicorn", "Gunicorn"), ("tengine", "Tengine"),
                  ("envoy", "Envoy"), ("haproxy", "HAProxy"), ("varnish", "Varnish")]

CNAME_SIGS = {
    "Cloudflare": [
        "cloudflare.net", "cloudflare.com", "cdn.cloudflare.net", "cf-ipfs.com",
    ],
    "CloudFront": ["cloudfront.net"],
    "Akamai": [
        "akamai.net", "akamaihd.net", "akamaiedge.net", "edgekey.net",
        "edgesuite.net", "akamaized.net",
    ],
    "Fastly": ["fastly.net", "global.ssl.fastly.net", "fastlylb.net"],
    "Google": [
        "googleusercontent.com", "googlehosted.com", "gvt1.com",
        "googleweblight.com",
    ],
    "Azure": [
        "azurefd.net", "azureedge.net", "trafficmanager.net",
        "azurewebsites.net",
    ],
    "BunnyCDN": ["bunnycdn.com", "b-cdn.net", "bunny.net"],
    "KeyCDN": ["keycdn.com"],
    "Imperva": ["incapdns.net", "impervadns.net"],
    "Sucuri": ["sucuri.net", "sucuridns.com"],
    "StackPath": ["stackpathcdn.com", "hwcdn.net"],
    "Edgio/Edgecast": [
        "edgecastcdn.net", "edgekey.net", "llnwd.net",
    ],
    "Gcore": ["gcore.com", "gcdn.co"],
    "CDN77": ["cdn77.org"],
    "QUIC.cloud": ["quic.cloud"],
    "DDoS-Guard": ["ddos-guard.net"],
    "Netlify": ["netlify.app", "netlify.com"],
    "Vercel": ["vercel-dns.com", "vercel.app"],
}
ASN_HINTS = [("CLOUDFLARE", "Cloudflare"), ("AKAMAI", "Akamai"), ("FASTLY", "Fastly"), ("GOOGLE", "Google"),
             ("MICROSOFT", "Azure"), ("INCAPSULA", "Imperva"), ("IMPERVA", "Imperva"), ("STACKPATH", "StackPath"),
             ("EDGECAST", "Edgio/Edgecast"), ("EDGIO", "Edgio/Edgecast"), ("DDOS-GUARD", "DDoS-Guard"),
             ("SUCURI", "Sucuri"), ("BUNNY", "BunnyCDN"), ("AMAZON", "AWS")]

SERVICES = {
    7: "echo", 9: "discard", 13: "daytime", 21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 26: "smtp-alt",
    37: "time", 53: "dns", 79: "finger", 80: "http", 81: "http-alt", 88: "kerberos", 106: "pop3pw", 110: "pop3",
    111: "rpcbind", 113: "ident", 119: "nntp", 135: "msrpc", 139: "netbios", 143: "imap", 144: "news",
    179: "bgp", 199: "smux", 389: "ldap", 427: "svrloc", 443: "https", 444: "snpp", 445: "smb", 465: "smtps",
    513: "rlogin", 514: "syslog", 515: "printer", 543: "klogin", 544: "kshell", 548: "afp", 554: "rtsp",
    587: "submission", 591: "http-alt", 631: "ipp", 646: "ldp", 873: "rsync", 990: "ftps", 993: "imaps",
    995: "pop3s", 1025: "msrpc", 1080: "socks", 1194: "openvpn", 1433: "mssql", 1521: "oracle", 1720: "h323",
    1723: "pptp", 1755: "wms", 1900: "upnp", 2000: "cisco-sccp", 2049: "nfs", 2052: "cf-http", 2053: "cf-https",
    2082: "cpanel", 2083: "cpanel-ssl", 2086: "whm", 2087: "whm-ssl", 2095: "webmail", 2096: "webmail-ssl",
    2121: "ftp-alt", 3000: "dev-http", 3128: "squid", 3306: "mysql", 3389: "rdp", 3986: "mapper",
    4443: "https-alt", 4899: "radmin", 5000: "upnp/flask", 5060: "sip", 5222: "xmpp", 5357: "wsdapi",
    5432: "postgres", 5631: "pcanywhere", 5666: "nrpe", 5800: "vnc-http", 5900: "vnc", 5984: "couchdb",
    6000: "x11", 6379: "redis", 6443: "k8s-api", 7001: "weblogic", 7070: "realserver", 8000: "http-alt",
    8008: "http-alt", 8009: "ajp13", 8080: "http-proxy", 8081: "http-alt", 8088: "http-alt", 8443: "https-alt",
    8880: "cf-http-alt", 8888: "http-alt", 9000: "sonar/php-fpm", 9090: "web-admin", 9100: "jetdirect",
    9200: "elasticsearch", 9300: "es-transport", 9443: "https-alt", 9999: "abyss", 10000: "webmin",
    11211: "memcached", 27017: "mongodb", 32768: "filenet",
}
PORTS_TOP25 = [21, 22, 23, 25, 53, 80, 110, 111, 135, 139, 143, 443, 445, 993, 995, 1723, 3306, 3389,
               5432, 5900, 6379, 8000, 8080, 8443, 8888]
PORTS_TOP100 = [7, 9, 13, 21, 22, 23, 25, 26, 37, 53, 79, 80, 81, 88, 106, 110, 111, 113, 119, 135, 139, 143,
                144, 179, 199, 389, 427, 443, 444, 445, 465, 513, 514, 515, 543, 544, 548, 554, 587, 631, 646,
                873, 990, 993, 995, 1025, 1026, 1027, 1028, 1029, 1110, 1433, 1720, 1723, 1755, 1900, 2000,
                2001, 2049, 2121, 2717, 3000, 3128, 3306, 3389, 3986, 4899, 5000, 5009, 5051, 5060, 5101,
                5190, 5357, 5432, 5631, 5666, 5800, 5900, 6000, 6001, 6646, 7070, 8000, 8008, 8009, 8080,
                8081, 8443, 8888, 9100, 9999, 10000, 32768, 49152, 49153, 49154]
PORTS_WEB = [80, 81, 443, 591, 2052, 2053, 2082, 2083, 2086, 2087, 2095, 2096, 3000, 4443, 5000, 8000, 8008,
             8080, 8081, 8088, 8443, 8880, 8888, 9000, 9090, 9443]
CF_HTTP_PORTS = [80, 8080, 8880, 2052, 2082, 2086, 2095]
CF_HTTPS_PORTS = [443, 2053, 2083, 2087, 2096, 8443]
HTTPS_PORTS = {443, 8443, 2053, 2083, 2087, 2096, 4443, 9443, 10443}
TLS_PORTS = HTTPS_PORTS | {465, 636, 993, 995, 990, 5223}
HTTP_PORTS = {80, 81, 591, 2052, 2082, 2086, 2095, 3000, 5000, 8000, 8008, 8080, 8081, 8088, 8880, 8888, 9000, 9090}

SUB_WORDS = """www mail ftp localhost webmail smtp pop pop3 imap ns ns1 ns2 ns3 ns4 mx mx1 mx2 admin administrator blog dev
test staging stage stg beta alpha demo api api2 apis app apps m mobile wap shop store portal support help docs doc wiki
forum forums community news media static assets img images image cdn cdn1 cdn2 files file download downloads upload
uploads video videos stream live vpn remote secure ssl login signin sso auth oauth accounts account my user users
dashboard panel cpanel whm webdisk autodiscover autoconfig direct direct-connect origin host server server1 web web1
www1 www2 www3 old new backup bak db database sql mysql mssql oracle mongo redis cache search elastic kibana grafana
prometheus jenkins git gitlab github svn ci cd build deploy jira confluence bitbucket nexus registry docker k8s kube
cluster node internal intranet extranet corp office exchange owa crm erp hr finance billing pay payment payments
checkout cart order orders invoice partner partners affiliate client clients customer customers student students edu
lms moodle mail2 email newsletter mailer smtp2 relay gateway gw proxy lb lb1 edge cloud aws azure gcp s3 storage
bucket monitor status health metrics logs log syslog sentry analytics stats tracking track ads ad adserver marketing
promo events event calendar careers jobs press investors about contact feedback survey forms form sandbox uat qa
preprod pre prod production release v1 v2 v3 ws socket chat bot sftp ssh rdp vps dns dns1 dns2 whois time ntp tv
radio music games game play bd in us uk eu asia sg de fr zoom meet teams voip sip pbx tickets ticket helpdesk
remote2 vpn2 gateway2 mx3 imap2 pop2 secure2 portal2 app2 dev2 test2 stage2 old2 new2 api3 cdn3 static2 media2""".split()

ADVANCED_SUB_WORDS = """acme accounts account activation ad admin-api admin-dev admin-test admin-stage admin-uat
ads analytics api-admin api-auth api-b2b api-billing api-callback api-client api-console api-dev api-docs api-internal
api-mobile api-new api-old api-private api-public api-stage api-staging api-test api-v1 api-v2 api-uat api-web api2-dev
app-dev app-stage app-staging app-test app-uat app1 app3 app4 auth-dev auth-stage auth-test auth-uat authn authz
autodiscover-old backup1 backup2 backup-dev backup-prod backup-test balance batch billing-dev billing-stage billing-test
bi bitbucket-dev board booking broker cache-dev cache2 calendar campaign careers-dev cdn-dev cdn-test central cert
chat-dev checkout-dev ci-dev ci-stage client-dev client-stage cloud-dev cloud-test cms-dev cms-stage cms-test code
community-dev config-dev connect console-dev console-test contact-dev content core cron dashboard-dev data-dev data-test
db-dev db-stage db-test db1 db2 debug demo1 demo2 deploy-dev deploy-stage design dev-api dev-app dev-portal dev-web
dev01 dev02 dev03 dev04 dev05 dev6 dev7 dev8 dev9 devops-dev directory discover docs-dev docs-old download-dev edge
email-dev email-stage email-test employee employees employment engine events-dev exchange-dev ext external-api extranet-dev
faq files-dev finance-dev frontend ftp-dev gateway-dev git-dev gitlab-dev go grafana-dev graphql grpc guest help-dev
helpdesk-dev hr-dev id identity idp image-dev images-dev infra integration internal-api internal-dev internal-test intranet-dev
inventory invoice-dev invoicing iot jobs-dev json jupyter k8s-dev key keys ldap-dev legacy license link links live-api
log logs-dev login-dev login2 logout mail-dev mail-stage mail-test manage management marketing-dev marketplace media-dev
member members message messages metrics-dev mobile-api mobile-dev monitor-dev monitoring mta mta-sts myaccount myportal
net network new-api newapp news-dev noc node1 node2 oauth-dev office-dev old-api oldapp online openapi order-dev orders-dev
origin-dev partners-dev payment-dev payment-stage payment-test paytest people personal pgsql phpmyadmin ping platform-dev
portal-dev portal-stage portal-test portal-uat post postgresql preprod preview preview-dev preview2 private-api product
profile profiles project projects promo proxy-dev public-api qa-api qa-app qa-portal qa-web qa1 qa2 qa3 qa4 qa5 qa6 qa7
qa8 qa9 rabbitmq radius read replica reports-dev reseller resources restapi review rpc s3-dev sales-dev sandbox-dev
scanner search-dev secure-dev secure-mail self-service server-dev server2 server3 service services-dev shared shop-dev
signup site-dev site-stage site-test smtp-dev smtp-stage software sql-dev ssh-dev stage-api stage-app stage-portal stage-web
stage01 stage02 stage03 stage04 stage05 stage2-api staging-api staging-app staging-portal staging-web staging01 staging02
staging03 staging04 staging05 static-dev status-dev storage-dev store-dev stream-dev support-dev survey system systems
team teams telemetry temp test-api test-app test-portal test-web test01 test02 test03 test04 test05 test06 test07 test08
test09 test10 test2-api test2-app test3 uat-api uat-app uat-portal uat-web uat01 uat02 uat03 uat04 uat05 uat2
upload-dev user users-dev v1-api v1-dev v2-api v2-dev v3-api validate vendor vendors video-dev vpn-dev waf web-api
web-dev web-stage web-staging web-test web-uat web1-dev web2-dev web3 web4 webhook webhooks webmail-dev webservice
website-dev whoami wifi worker ws-dev www-api www-dev www-stage www-test www-uat www4 www5 www6 www7 www8 www9
accounting archive assets-dev auth-api auth-service availability api-beta beta-api beta-app beta-portal beta-test business
callback captcha catalog catalog-dev center certificate change check checker client-api collector commerce communications company
compliance contactus control cp crm-dev customer customers-dev data-api datapipeline delivery dev-api2 developer developers
directory-api discoverer document documents download2 education elasticsearch email-smtp enterprise fileshare forms frontend-dev
ftp2 health healthcheck help-center home identity-dev image-server info information insight insights intranet2 inventory-dev
issue issues knowledge lab landing legal library logs-api map maps messaging mobile2 my myaccount-dev myprofile network-dev
notification notifications ops operations oracle-api payment-api payment-gateway payments-api policy pricing print profile-dev
public-api2 release releases remote-api reporting request reset resources-api risk route router service-api services-api settings
signin sign-in signout sign-out sso-dev statistics subscription subscriptions sync sys sysadmin task tasks tax test-server
tracking transaction transactions translate update updates upload2 user-api useradmin vault verification verify viewer vpn-api
webhook-dev webhooks-dev webserver webservices workflow workflows""".split()

# ──────────────────────────────────────────────────────────────────────────────
#  6.  NETWORK HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def is_ip(s):
    try:
        ipaddress.ip_address(s.strip("[]"))
        return True
    except ValueError:
        return False


def is_ipv4(s):
    try:
        ipaddress.IPv4Address(s)
        return True
    except ValueError:
        return False


def ip2int(s):
    return struct.unpack("!I", socket.inet_aton(s))[0]


def int2ip(i):
    return socket.inet_ntoa(struct.pack("!I", i))


_HOST_RE = re.compile(r"^(?=.{1,253}$)([A-Za-z0-9_]([A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?\.)+[A-Za-z0-9-]{2,63}$")


def clean_host(s):
    """Strip scheme / path / port / wildcard prefix from user input."""
    s = s.strip().strip("'\"")
    s = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", "", s)
    s = s.split("/")[0].split("?")[0].split("#")[0]
    if "@" in s:
        s = s.split("@")[-1]
    if s.startswith("["):
        s = s[1:].split("]")[0]
    elif s.count(":") == 1:
        s = s.split(":")[0]
    s = s.lstrip("*.").strip(".")
    return s.lower()


def is_domain(s):
    return bool(_HOST_RE.match(s))


def build_url(host, scheme, port, path=""):
    h = "[%s]" % host if (":" in host and not host.startswith("[")) else host
    default = (scheme == "http" and port == 80) or (scheme == "https" and port == 443)
    return "%s://%s%s%s" % (scheme, h, "" if default else ":%d" % port, path)


def new_session(pool=64):
    s = requests.Session()
    # A network scanner must reach each target directly. requests otherwise
    # honors HTTP_PROXY/HTTPS_PROXY environment variables, which can route
    # every raw-IP probe through an unrelated proxy and create false timeouts.
    s.trust_env = False
    ad = HTTPAdapter(pool_connections=pool, pool_maxsize=pool, max_retries=0)
    s.mount("http://", ad)
    s.mount("https://", ad)
    return s


class ThreadLocalSessions:
    """One requests.Session per worker thread.

    Each worker performs one request at a time, so a one-connection pool avoids
    multiplying idle connection-pool capacity by the worker count.
    """
    def __init__(self, pool=1):
        self.pool = max(1, int(pool))
        self.local = threading.local()
        self.lock = threading.Lock()
        self.sessions = []

    def get(self):
        session = getattr(self.local, "session", None)
        if session is None:
            session = new_session(self.pool)
            self.local.session = session
            with self.lock:
                self.sessions.append(session)
        return session

    def close(self):
        with self.lock:
            sessions, self.sessions = self.sessions, []
        for session in sessions:
            try:
                session.close()
            except Exception:
                pass


# ---- name resolution (cached) --------------------------------------------------
_dns_cache = {}
_dns_lock = threading.Lock()
_DNS_LOOKUP_SLOTS = threading.BoundedSemaphore(48)


def resolve_v4(host):
    """Resolve via the OS resolver; prefer IPv4 and fall back to IPv6.

    Kept under its historical name for compatibility. IPv6-only domains are
    no longer incorrectly discarded as DNS_UNRESOLVED.
    """
    if is_ip(host):
        return str(ipaddress.ip_address(host))
    key = str(host).strip().lower().rstrip(".")
    now = time.monotonic()
    with _dns_lock:
        cached = _dns_cache.get(key)
        if cached and cached[1] > now:
            return cached[0]
    with _DNS_LOOKUP_SLOTS:
        with _dns_lock:
            cached = _dns_cache.get(key)
            if cached and cached[1] > time.monotonic():
                return cached[0]
        v4, v6 = [], []
        try:
            for family, _, _, _, sockaddr in socket.getaddrinfo(
                    key, None, socket.AF_UNSPEC, socket.SOCK_STREAM):
                address = sockaddr[0]
                bucket = v4 if family == socket.AF_INET else v6 if family == socket.AF_INET6 else None
                if bucket is not None and address not in bucket:
                    bucket.append(address)
        except (OSError, socket.gaierror):
            pass

        # Fallback only after the Android/Termux system resolver yields no
        # address. Query two independent DoH providers with short timeouts;
        # never let a public resolver failure erase a successful system answer.
        if not v4 and not v6:
            for resolver_name in ("Cloudflare", "Google"):
                for record_type in ("A", "AAAA"):
                    try:
                        answer = doh_query(key, record_type, resolver=resolver_name, timeout=2.0)
                        for record in answer.get("answers", []):
                            value = str(record.get("data", "")).strip().rstrip(".")
                            try:
                                parsed_ip = ipaddress.ip_address(value)
                            except ValueError:
                                continue
                            bucket = v4 if parsed_ip.version == 4 else v6
                            normalized = str(parsed_ip)
                            if normalized not in bucket:
                                bucket.append(normalized)
                    except Exception:
                        continue
                if v4 or v6:
                    break

        ip = (v4 or v6 or [None])[0]
        with _dns_lock:
            _dns_cache[key] = (ip, time.monotonic() + (300.0 if ip else 8.0))
        return ip


def resolve_all(host, timeout=None):
    """All A/AAAA records via system resolver → (v4 list, v6 list)."""
    v4, v6 = [], []
    try:
        for fam, _, _, _, sa in socket.getaddrinfo(host, None, 0, socket.SOCK_STREAM):
            ip = sa[0]
            if fam == socket.AF_INET and ip not in v4:
                v4.append(ip)
            elif fam == socket.AF_INET6 and ip not in v6:
                v6.append(ip)
    except Exception:
        pass
    return v4, v6


# ---- DNS-over-HTTPS (no extra dependency) ------------------------------------------
DOH = [
    ("Cloudflare", "https://cloudflare-dns.com/dns-query"),
    ("Google", "https://dns.google/resolve"),
    ("Quad9", "https://dns.quad9.net/dns-query"),
    ("AdGuard", "https://dns.adguard-dns.com/dns-query"),
    ("OpenDNS", "https://doh.opendns.com/dns-query"),
]
RTYPES = {"A": 1, "NS": 2, "CNAME": 5, "SOA": 6, "PTR": 12, "MX": 15, "TXT": 16, "AAAA": 28, "LOC": 29,
          "SRV": 33, "NAPTR": 35, "DS": 43, "SSHFP": 44, "DNSKEY": 48, "TLSA": 52,
          "OPENPGPKEY": 61, "SVCB": 64, "HTTPS": 65, "CAA": 257}
RTYPE_NAME = {v: k for k, v in RTYPES.items()}
RCODES = {0: "NOERROR", 1: "FORMERR", 2: "SERVFAIL", 3: "NXDOMAIN", 4: "NOTIMP", 5: "REFUSED"}


def doh_query(name, rtype="A", resolver=None, timeout=6):
    if resolver and str(resolver).lower().startswith("https://"):
        order = [("Custom", resolver)]
    else:
        order = [r for r in DOH if r[0] == resolver] if resolver else DOH
    last = "no resolver"
    for rname, url in order:
        try:
            t0 = time.time()
            r = requests.get(url, params={"name": name, "type": rtype}, headers={"accept": "application/dns-json"},
                             timeout=timeout)
            j = r.json()
            return {"resolver": rname, "status": j.get("Status", 0), "answers": j.get("Answer") or [],
                    "authority": j.get("Authority") or [], "ms": (time.time() - t0) * 1000, "ad": j.get("AD")}
        except Exception as e:
            last = str(e)[:80]
    return {"error": last}



def doh_trace(name, rtype="A", resolver=None, timeout=6):
    """Return a richer DoH result including answer/authority/additional metadata."""
    return doh_query(name, rtype, resolver=resolver, timeout=timeout)


def dns_record_matrix(name, resolver=None, timeout=6):
    """Query all useful public record types and retain resolver/AD/authority data."""
    output = OrderedDict()
    for rtype in ("A", "AAAA", "CNAME", "MX", "NS", "SOA", "TXT", "CAA",
                  "SRV", "HTTPS", "SVCB", "DS", "DNSKEY", "TLSA", "SSHFP", "NAPTR", "LOC", "OPENPGPKEY"):
        output[rtype] = doh_query(name, rtype, resolver=resolver, timeout=timeout)
    return output


def dnssec_summary(name, resolver=None):
    """Passive DNSSEC inspection based on DS/DNSKEY + authenticated-data bit."""
    ds = doh_query(name, "DS", resolver=resolver)
    key = doh_query(name, "DNSKEY", resolver=resolver)
    ds_answers = ds.get("answers", []) if isinstance(ds, dict) else []
    key_answers = key.get("answers", []) if isinstance(key, dict) else []
    ad = bool((ds or {}).get("ad") or (key or {}).get("ad"))
    return {
        "ds": ds_answers,
        "dnskey": key_answers,
        "ad": ad,
        "state": (
            "validated / AD" if ad else
            "DS + DNSKEY present" if ds_answers and key_answers else
            "DNSKEY present" if key_answers else
            "DS present" if ds_answers else
            "not observed"
        ),
    }


def _dns_answer_values(result, rtype):
    if not isinstance(result, dict):
        return []
    want = RTYPES.get(rtype)
    out = []
    for a in result.get("answers", []) or []:
        if a.get("type") != want:
            continue
        data = str(a.get("data", "")).strip().strip('"')
        out.append(data.rstrip(".") if rtype in ("CNAME", "NS", "PTR") else data)
    return out


def _domain_age(events):
    """Return simple registration-age metadata without assuming a date format."""
    created = events.get("registration") or events.get("created")
    expires = events.get("expiration") or events.get("expires")
    now = datetime.utcnow()
    result = {}
    for label, raw in (("created", created), ("expires", expires)):
        if not raw:
            continue
        try:
            dt = datetime.fromisoformat(str(raw).replace("Z", "+00:00")).replace(tzinfo=None)
            result[label] = {
                "date": dt.strftime("%Y-%m-%d"),
                "days_from_now": (dt - now).days,
            }
        except Exception:
            result[label] = {"date": str(raw)[:20]}
    return result


def doh_values(name, rtype="A", resolver=None, timeout=6):
    """Convenience: list of cleaned answer strings of the requested type."""
    r = doh_query(name, rtype, resolver, timeout=timeout)
    if "error" in r:
        return []
    want = RTYPES.get(rtype)
    out = []
    for a in r["answers"]:
        if a.get("type") == want:
            d = str(a.get("data", "")).strip()
            out.append(d.strip('"').rstrip(".") if rtype in ("CNAME", "NS", "PTR") else d.strip('"'))
    return out


def smart_resolve(host, timeout=6):
    """System DNS first, DoH fallback (handles ISP DNS blocking). → (v4, v6, via)."""
    if is_ip(host):
        return ([host], [], "literal") if ":" not in host else ([], [host], "literal")
    v4, v6 = resolve_all(host)
    if v4 or v6:
        return v4, v6, "system"
    a = doh_values(host, "A", timeout=timeout)
    aaaa = doh_values(host, "AAAA", timeout=timeout)
    v4 = [x for x in a if is_ipv4(x)]
    v6 = [x for x in aaaa if is_ip(x)]
    return v4, v6, "DoH" if (v4 or v6) else "none"


def cname_chain(host, maxd=6):
    chain, cur = [], host
    for _ in range(maxd):
        c = doh_values(cur, "CNAME")
        if not c:
            break
        chain.append(c[0])
        cur = c[0]
    return chain


def ptr_lookup(ip):
    try:
        return socket.gethostbyaddr(ip)[0]
    except Exception:
        try:
            rev = ipaddress.ip_address(ip).reverse_pointer
            v = doh_values(rev, "PTR")
            return v[0] if v else ""
        except Exception:
            return ""


# ---- generic JSON / text fetchers ------------------------------------------------------
def http_json(url, timeout=10, headers=None, **kw):
    h = {"User-Agent": UA_DEFAULT, "Accept": "application/json"}
    if headers:
        h.update(headers)
    r = requests.get(url, headers=h, timeout=timeout, **kw)
    r.raise_for_status()
    return r.json()


def http_text(url, timeout=10, headers=None, **kw):
    h = {"User-Agent": UA_DEFAULT}
    if headers:
        h.update(headers)
    r = requests.get(url, headers=h, timeout=timeout, **kw)
    r.raise_for_status()
    return r.text


# ---- WHOIS / RDAP / ASN ----------------------------------------------------------------
def whois_raw(server, query, timeout=8):
    s = socket.create_connection((server, 43), timeout=timeout)
    try:
        s.sendall((query + "\r\n").encode())
        buf = b""
        while True:
            chunk = s.recv(4096)
            if not chunk:
                break
            buf += chunk
            if len(buf) > 200000:
                break
    finally:
        s.close()
    return buf.decode("utf-8", "ignore")


def whois_domain_raw(domain):
    iana = whois_raw("whois.iana.org", domain.split(".")[-1])
    m = re.search(r"^(?:refer|whois):\s*(\S+)", iana, re.M | re.I)
    if not m:
        raise RuntimeError("no WHOIS server for this TLD")
    server = m.group(1)
    raw = whois_raw(server, domain)
    m2 = re.search(r"Registrar WHOIS Server:\s*(\S+)", raw, re.I)
    if m2 and m2.group(1).lower() not in (server.lower(), "not.defined"):
        try:
            raw += "\n\n# ---- registrar: %s ----\n" % m2.group(1) + whois_raw(m2.group(1), domain)
        except Exception:
            pass
    return server, raw


def _vcard(ent):
    out = {}
    try:
        for item in ent.get("vcardArray", [None, []])[1]:
            out.setdefault(item[0], item[3] if len(item) > 3 else "")
    except Exception:
        pass
    return out


def rdap_parse(j):
    d = {"name": j.get("name") or j.get("ldhName") or "", "handle": j.get("handle", ""),
         "type": j.get("type", ""), "country": j.get("country", ""),
         "status": ", ".join(j.get("status", []) or []),
         "range": "", "events": {}, "orgs": [], "abuse": "", "ns": [],
         "registrar": "", "dnssec": j.get("secureDNS") or {}}
    if j.get("startAddress"):
        d["range"] = "%s - %s" % (j.get("startAddress"), j.get("endAddress", ""))
    cidrs = []
    for c in j.get("cidr0_cidrs", []) or []:
        p = c.get("v4prefix") or c.get("v6prefix")
        if p:
            cidrs.append("%s/%s" % (p, c.get("length")))
    d["cidr"] = ", ".join(cidrs)
    for e in j.get("events", []) or []:
        d["events"][e.get("eventAction", "")] = (e.get("eventDate", "") or "")[:10]
    for ent in j.get("entities", []) or []:
        roles = ent.get("roles", [])
        vc = _vcard(ent)
        nm = vc.get("fn") or vc.get("org") or ent.get("handle", "")
        if "registrar" in roles and nm:
            d["registrar"] = nm
        elif nm and "abuse" not in roles:
            d["orgs"].append("%s (%s)" % (nm, "/".join(roles)) if roles else nm)
        for sub in ent.get("entities", []) or []:
            if "abuse" in sub.get("roles", []):
                d["abuse"] = _vcard(sub).get("email", "") or d["abuse"]
        if "abuse" in roles and not d["abuse"]:
            d["abuse"] = vc.get("email", "")
    for ns in j.get("nameservers", []) or []:
        if ns.get("ldhName"):
            d["ns"].append(ns["ldhName"].lower())
    return d


def rdap_lookup(kind, q):
    """kind: 'ip' | 'domain'. Uses the rdap.org bootstrap (redirects to the right registry)."""
    return rdap_parse(http_json("https://rdap.org/%s/%s" % (kind, q), timeout=12,
                                headers={"Accept": "application/rdap+json"}, allow_redirects=True))


def asn_lookup(ip):
    """RIPEstat prefix overview → dict(asn, holder, prefix)."""
    j = http_json("https://stat.ripe.net/data/prefix-overview/data.json?resource=%s" % ip, timeout=10)
    d = j.get("data", {})
    a = (d.get("asns") or [{}])[0]
    return {"asn": a.get("asn", ""), "holder": a.get("holder", ""), "prefix": d.get("resource", ""),
            "announced": d.get("announced")}


def geo_lookup(ip):
    try:
        j = http_json("https://ipwho.is/%s" % ip, timeout=8)
        if j.get("success"):
            c = j.get("connection", {}) or {}
            return {"country": j.get("country", ""), "cc": j.get("country_code", ""), "region": j.get("region", ""),
                    "city": j.get("city", ""), "tz": (j.get("timezone") or {}).get("id", ""),
                    "lat": j.get("latitude"), "lon": j.get("longitude"), "isp": c.get("isp", ""),
                    "org": c.get("org", ""), "asn": c.get("asn", ""), "type": j.get("type", "")}
    except Exception:
        pass
    j = http_json("http://ip-api.com/json/%s?fields=status,country,countryCode,regionName,city,timezone,lat,lon,isp,org,as,hosting"
                  % ip, timeout=8)
    if j.get("status") != "success":
        raise RuntimeError("geo lookup failed")
    return {"country": j.get("country", ""), "cc": j.get("countryCode", ""), "region": j.get("regionName", ""),
            "city": j.get("city", ""), "tz": j.get("timezone", ""), "lat": j.get("lat"), "lon": j.get("lon"),
            "isp": j.get("isp", ""), "org": j.get("org", ""), "asn": j.get("as", ""),
            "type": "hosting" if j.get("hosting") else ""}


# ──────────────────────────────────────────────────────────────────────────────
#  7.  CDN / SERVER DETECTION
# ──────────────────────────────────────────────────────────────────────────────

_CUSTOM_RULE_CACHE = {"mtime": None, "rules": []}
_CUSTOM_RULE_LOCK = threading.RLock()
_ASN_MEMO = {}
_ASN_MEMO_LOCK = threading.RLock()
_ASN_LOOKUP_COUNT = 0
_ASN_LOOKUP_COUNT_LOCK = threading.Lock()


def _load_custom_network_rules():
    try:
        mtime = CUSTOM_NETWORK_FILE.stat().st_mtime
    except OSError:
        return []
    with _CUSTOM_RULE_LOCK:
        if _CUSTOM_RULE_CACHE["mtime"] == mtime:
            return list(_CUSTOM_RULE_CACHE["rules"])
        try:
            raw = json.loads(CUSTOM_NETWORK_FILE.read_text("utf-8"))
            rules = raw if isinstance(raw, list) else raw.get("rules", [])
            rules = [r for r in rules if isinstance(r, dict) and r.get("name")]
        except Exception:
            rules = []
        _CUSTOM_RULE_CACHE.update({"mtime": mtime, "rules": rules})
        return list(rules)


def _match_custom_network(ip=None, host=None, headers=None, asn_holder=""):
    h = {str(k).lower(): str(v).lower() for k, v in (headers or {}).items()}
    hosts = [str(host or "").lower().strip(".")]
    for rule in _load_custom_network_rules():
        name = str(rule.get("name", "")).strip()
        evidence = []
        suffixes = [str(x).lower().strip(".") for x in rule.get("domains", []) if x]
        if any(x and any(x == suf or x.endswith("." + suf) for suf in suffixes) for x in hosts):
            evidence.append("hostname")
        if ip:
            try:
                addr = ipaddress.ip_address(str(ip))
                for cidr in rule.get("cidrs", []) or []:
                    try:
                        if addr in ipaddress.ip_network(str(cidr), strict=False):
                            evidence.append("CIDR")
                            break
                    except ValueError:
                        pass
            except ValueError:
                pass
        for key, value in (rule.get("headers") or {}).items():
            value_found = h.get(str(key).lower(), "")
            if value_found and (not value or str(value).lower() in value_found):
                evidence.append("header:" + str(key))
        if asn_holder and any(str(x).lower() in asn_holder.lower()
                              for x in (rule.get("asn") or []) if x):
            evidence.append("ASN")
        if evidence:
            return name, evidence
    return None, []


def _asn_cached(ip, timeout=3.0):
    global _ASN_LOOKUP_COUNT
    if not ip or not is_ipv4(ip):
        return {}
    now = time.time()
    with _ASN_MEMO_LOCK:
        item = _ASN_MEMO.get(ip)
        if item and now - item[0] < 86400:
            return dict(item[1])
    with _ASN_LOOKUP_COUNT_LOCK:
        if _ASN_LOOKUP_COUNT >= 24:
            return {}
        _ASN_LOOKUP_COUNT += 1
    try:
        data = http_json("https://stat.ripe.net/data/prefix-overview/data.json?resource=%s" % ip,
                         timeout=timeout).get("data", {})
        entry = (data.get("asns") or [{}])[0] or {}
        result = {"asn": str(entry.get("asn", "") or ""),
                  "holder": str(entry.get("holder", "") or ""),
                  "prefix": str(data.get("resource", "") or "")}
    except Exception:
        result = {}
    with _ASN_MEMO_LOCK:
        _ASN_MEMO[ip] = (now, result)
    return dict(result)


def _asn_vendor(holder):
    upper = str(holder or "").upper()
    for needle, vendor in ASN_HINTS:
        if needle in upper:
            return vendor
    return ""


def tool_custom_network_rules():
    mini_header("Custom CDN / Provider Rules", "local signatures · hostname · CIDR · headers · ASN")
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    rules = _load_custom_network_rules()
    for i, rule in enumerate(rules, 1):
        print(" %s%d%s %s · domains %d · CIDRs %d · headers %d · ASN %d" % (
            CY, i, RST, rule.get("name", "Unnamed"),
            len(rule.get("domains", []) or []), len(rule.get("cidrs", []) or []),
            len(rule.get("headers", {}) or {}), len(rule.get("asn", []) or [])
        ))
    choice = choose("Custom rules", [
        ("1", "Add provider/CDN signature", "e.g. Xenon Host / Pipra CDN"),
        ("2", "Remove signature", "select by number"),
        ("3", "Show rules file path", "local JSON"),
    ], default="1")
    if choice == "3":
        note("Rules file: %s" % CUSTOM_NETWORK_FILE)
        pause()
        return
    if choice == "2":
        if not rules:
            warn("No custom signatures configured.")
            pause()
            return
        try:
            n = int(ask("Rule number")) - 1
            removed = rules.pop(n)
            _atomic_write_json(CUSTOM_NETWORK_FILE, {"rules": rules})
            _CUSTOM_RULE_CACHE["mtime"] = None
            ok("Removed %s" % removed.get("name", "rule"))
        except Exception:
            bad("Invalid rule number.")
        pause()
        return
    name = ask("Provider/CDN name").strip()
    if not name:
        bad("Name is required.")
        pause()
        return
    domains = [x.lower().strip(".") for x in re.split(r"[,| ]+", ask("Domain/CNAME suffixes (optional)")) if x.strip()]
    cidrs_in = [x.strip() for x in re.split(r"[,| ]+", ask("CIDRs (optional)")) if x.strip()]
    asn = [x.strip() for x in re.split(r"[,| ]+", ask("ASN holder keywords (optional)")) if x.strip()]
    headers = {}
    for item in ask("Header signatures key=value (optional; comma-separated)").split(","):
        if "=" in item:
            key, value = item.split("=", 1)
            if key.strip():
                headers[key.strip().lower()] = value.strip()
    cidrs = []
    for item in cidrs_in:
        try:
            cidrs.append(str(ipaddress.ip_network(item, strict=False)))
        except ValueError:
            warn("Ignored invalid CIDR: %s" % item)
    rules.append({"name": name, "domains": domains, "cidrs": cidrs,
                  "asn": asn, "headers": headers})
    _atomic_write_json(CUSTOM_NETWORK_FILE, {"rules": rules})
    _CUSTOM_RULE_CACHE["mtime"] = None
    ok("Saved %s. At least one real signature is needed for matching." % name)
    pause()


def detect_cdn(headers, ip=None, host=None):
    """
    Fast CDN fingerprinting for normal scanner paths.

    Returns the strongest vendor, evidence, origin-server hint and IP-range
    provider. Header evidence is weighted rather than treating every matching
    header equally, which prevents generic headers such as `Via: varnish`
    from overpowering a stronger vendor-specific fingerprint.
    """
    raw = dict(headers or {})
    h = {str(k).lower(): str(v).lower() for k, v in raw.items()}
    server = next((str(v) for k, v in raw.items()
                   if str(k).strip().lower() == "server" and v is not None), "")
    scores = Counter()
    evidence = {}

    strong_headers = {
        "cf-ray", "x-amz-cf-id", "x-amz-cf-pop", "x-fastly-request-id",
        "x-akamai-request-id", "x-azure-ref", "x-msedge-ref", "x-iinfo",
        "x-nf-request-id", "x-vercel-id", "cdn-pullzone", "cdn-requestid",
        "x-sucuri-id", "x-gcore-request-id"
    }

    for name, sigs in CDN_HEADER_SIGS:
        vendor_ev = []
        for key, sub in sigs:
            value = h.get(key)
            if value is None:
                continue
            if sub is not None and sub not in value:
                continue
            weight = 4 if key in strong_headers else 2
            if key == "server":
                weight = 3
            scores[name] += weight
            vendor_ev.append(key if sub is None else "%s~%s" % (key, sub))
        if vendor_ev:
            evidence[name] = vendor_ev

    # Cache semantics provide useful secondary evidence.
    xcache = h.get("x-cache", "")
    if xcache:
        for vendor in ("CloudFront", "Fastly"):
            if vendor in scores:
                scores[vendor] += 1
    if "cf-cache-status" in h and "Cloudflare" in scores:
        scores["Cloudflare"] += 1

    # IP ownership/provider attribution is NOT CDN evidence. A Google-owned IP
    # may host a customer origin, and an Akamai/CloudFront edge may front an
    # origin hosted by another provider. Keep these dimensions independent.
    prov = RANGES.lookup(ip) if ip else None

    custom_name, custom_evidence = _match_custom_network(ip=None, host=host, headers=raw)
    # Only hostname/header signatures can identify a CDN here. CIDR-only and
    # ASN-only custom rules belong to provider attribution, not CDN detection.
    custom_evidence = [x for x in custom_evidence if x == "hostname" or x.startswith("header:")]
    if custom_name and custom_evidence:
        scores[custom_name] += 12
        evidence.setdefault(custom_name, []).extend(custom_evidence)

    best = scores.most_common(1)[0][0] if scores else None
    best_score = scores.get(best, 0) if best else 0

    origin = ""
    sl = str(server).lower()
    for k, nm in ORIGIN_SERVERS:
        if k in sl:
            origin = nm
            break

    label = best or origin or (str(server)[:14] if server else "Not detected")
    ev = evidence.get(best, [])
    return {
        "cdn": best,
        "server": str(server),
        "origin": origin,
        "evidence": ev,
        "label": label,
        "prov": prov,
        "score": best_score,
        "scores": dict(scores),
    }


def _tls_fingerprint(host, ip, timeout=6):
    """Collect certificate metadata using the real hostname as TLS SNI."""
    if not host or not ip:
        return {}
    try:
        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        raw = socket.create_connection((ip, 443), timeout=timeout)
        raw.settimeout(timeout)
        with ctx.wrap_socket(raw, server_hostname=host) as ss:
            cert = ss.getpeercert()
            cipher = ss.cipher()
            subject = dict(x[0] for x in cert.get("subject", ()))
            issuer = dict(x[0] for x in cert.get("issuer", ()))
            sans = [
                value for typ, value in cert.get("subjectAltName", ())
                if typ == "DNS"
            ]
            return {
                "subject": subject.get("commonName", ""),
                "issuer": issuer.get("commonName", ""),
                "sans": sans[:30],
                "cipher": cipher[0] if cipher else "",
                "version": ss.version() or "",
            }
    except Exception:
        return {}


def _cdn_dns_match(chain):
    """Return all vendors whose public CNAME suffix appears in the chain."""
    hits = []
    for cname in chain or []:
        cl = str(cname).lower().rstrip(".")
        for name, suffixes in CNAME_SIGS.items():
            if any(cl == suffix or cl.endswith("." + suffix) for suffix in suffixes):
                if name not in hits:
                    hits.append(name)
    return hits


def _cdn_tls_match(tls):
    """Conservative certificate hints; these are supporting signals only."""
    if not tls:
        return []
    blob = " ".join([
        str(tls.get("issuer", "")),
        str(tls.get("subject", "")),
        " ".join(tls.get("sans", [])),
    ]).lower()
    hints = []
    for needle, vendor in [
        ("cloudflare", "Cloudflare"),
        ("amazon", "CloudFront"),
        ("akama", "Akamai"),
        ("fastly", "Fastly"),
        ("google", "Google"),
        ("microsoft", "Azure"),
        ("imperva", "Imperva"),
        ("sucuri", "Sucuri"),
        ("bunny", "BunnyCDN"),
        ("gcore", "Gcore"),
    ]:
        if needle in blob and vendor not in hints:
            hints.append(vendor)
    return hints


def _cdn_confidence(votes):
    """Map weighted evidence into a human-readable confidence level."""
    if not votes:
        return 0, "none"
    score = votes.most_common(1)[0][1]
    if score >= 10:
        return min(99, 70 + score * 2), "high"
    if score >= 6:
        return min(89, 50 + score * 3), "medium"
    return min(59, 25 + score * 4), "low"


# ──────────────────────────────────────────────────────────────────────────────
#  8.  TARGET PARSING  (lazy – handles /8 ranges without eating RAM)
# ──────────────────────────────────────────────────────────────────────────────
class RangeSeg:
    """Contiguous IPv4 integer range."""
    kind = "range"

    def __init__(self, lo, hi, label=""):
        self.lo, self.hi, self.label = lo, hi, label
        self.count = hi - lo + 1

    def nth(self, i):
        return int2ip(self.lo + i)

    def __iter__(self):
        for v in range(self.lo, self.hi + 1):
            yield int2ip(v)


class WildSeg:
    """Per-octet ranges, e.g. 13.x.176.x or 104.16-31.x.1"""
    kind = "wild"

    def __init__(self, octets, label=""):
        self.octets = octets
        self.label = label
        self.count = 1
        for o in octets:
            self.count *= len(o)

    def nth(self, i):
        parts = []
        for o in reversed(self.octets):
            i, r = divmod(i, len(o))
            parts.append(o[r])
        return ".".join(str(x) for x in reversed(parts))

    def __iter__(self):
        for combo in itertools.product(*self.octets):
            yield "%d.%d.%d.%d" % combo


class ListSeg:
    kind = "list"

    def __init__(self, items, label=""):
        self.items, self.label = items, label
        self.count = len(items)

    def nth(self, i):
        return self.items[i]

    def __iter__(self):
        return iter(self.items)


class TargetSet:
    def __init__(self, segs):
        self.segs = [s for s in segs if s.count > 0]
        self.cum, t = [], 0
        for s in self.segs:
            t += s.count
            self.cum.append(t)
        self.count = t

    def __iter__(self):
        for s in self.segs:
            for x in s:
                yield x

    def nth(self, i):
        k = bisect.bisect_right(self.cum, i)
        base = self.cum[k - 1] if k else 0
        return self.segs[k].nth(i - base)

    def sample(self, n):
        n = min(n, self.count)
        for i in random.sample(range(self.count), n):
            yield self.nth(i)

    def describe(self):
        if len(self.segs) == 1 and self.segs[0].label:
            return self.segs[0].label
        labs = [s.label for s in self.segs if s.label]
        if labs:
            return labs[0] + (" +%d more" % (len(labs) - 1) if len(labs) > 1 else "")
        return "%d target(s)" % self.count

    def is_single_ip(self):
        return self.count == 1 and self.segs[0].kind == "range"


#  Accept a single 'x', or any run of them ('xx', 'xxx' — a common way people
#  type "wildcard this whole octet"), plus '*', case-insensitively, as a
#  full-range wildcard octet. Previously only a lone 'x' matched, so something
#  like "13.xxx.176.67" silently fell through to being parsed as a literal
#  (bogus) hostname instead of a 256-address wildcard pattern.
_OCT = r"(?:\d{1,3}(?:-\d{1,3})?|\d[xX]{1,2}|\d{2}[xX]|[xX]{1,3}|\*)"
_WILD_RE = re.compile(r"^%s(?:\.%s){3}$" % (_OCT, _OCT))


def _is_wild_token(tok):
    return tok == "*" or (tok != "" and all(c in "xX" for c in tok))


def _octet_values(tok):
    if _is_wild_token(tok):
        return list(range(256))
    m = re.fullmatch(r"(\d{1,2})([xX]+)", tok)
    if m and len(m.group(1)) + len(m.group(2)) <= 3:
        step = 10 ** len(m.group(2))
        lo = int(m.group(1)) * step
        if lo > 255:
            raise ValueError("bad octet pattern " + tok)
        return list(range(lo, min(255, lo + step - 1) + 1))
    if "-" in tok:
        a, b = (int(x) for x in tok.split("-"))
        if a > b or b > 255:
            raise ValueError("bad octet range " + tok)
        return list(range(a, b + 1))
    v = int(tok)
    if v > 255:
        raise ValueError("octet > 255")
    return [v]


def cidr_seg(net):
    if net.prefixlen >= 31:
        lo, hi = int(net.network_address), int(net.broadcast_address)
    else:
        lo, hi = int(net.network_address) + 1, int(net.broadcast_address) - 1
    return RangeSeg(lo, hi, str(net))


def parse_token(tok):
    """One user token → segment. Raises ValueError."""
    t = tok.strip().strip(",;")
    if not t:
        raise ValueError("empty")
    t = re.sub(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", "", t).split("/")[0] if ("://" in t) else t
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}/\d{1,2}$", t):
        return cidr_seg(ipaddress.IPv4Network(t, strict=False))
    m = re.match(r"^(\d{1,3}(?:\.\d{1,3}){3})-(\d{1,3}(?:\.\d{1,3}){3})$", t)
    if m:
        a, b = ip2int(str(ipaddress.IPv4Address(m.group(1)))), ip2int(str(ipaddress.IPv4Address(m.group(2))))
        if a > b:
            a, b = b, a
        return RangeSeg(a, b, t)
    if _WILD_RE.match(t):
        parts = t.split(".")
        if all(re.fullmatch(r"\d{1,3}", p) for p in parts):
            ip = str(ipaddress.IPv4Address(t))
            return RangeSeg(ip2int(ip), ip2int(ip), ip)
        return WildSeg([_octet_values(p) for p in parts], t)
    if is_ipv4(t):
        v = ip2int(t)
        return RangeSeg(v, v, t)
    h = clean_host(t)
    if is_ip(h) or is_domain(h) or h == "localhost":
        return ListSeg([h], h)
    raise ValueError("unrecognised target: " + tok)


def parse_targets(text):
    """Comma / space / newline separated tokens → (TargetSet, [errors])."""
    segs, errs, domains = [], [], []
    for tok in re.split(r"[\s,;]+", text.strip()):
        if not tok or tok.startswith("#"):
            continue
        try:
            s = parse_token(tok)
            if s.kind == "list":
                domains.extend(s.items)
            else:
                segs.append(s)
        except (ValueError, ipaddress.AddressValueError, ipaddress.NetmaskValueError) as e:
            errs.append(str(e))
    if domains:
        segs.append(ListSeg(domains, domains[0] if len(domains) == 1 else "%d domains" % len(domains)))
    return TargetSet(segs), errs


_FILE_URL_RE = re.compile(r"(?i)\b(?:https?://|wss?://)[^\s\"'<>]+")
_FILE_CANDIDATE_RE = re.compile(
    r"(?<![A-Za-z0-9_])(?:"
    r"(?:\d{1,3}\.){3}\d{1,3}/\d{1,2}|"
    r"(?:\d{1,3}\.){3}\d{1,3}-(?:\d{1,3}\.){3}\d{1,3}|"
    r"(?:\d{1,3}|\d{1,2}[xX]{1,2}|[xX*]{1,3})\.(?:\d{1,3}|\d{1,2}[xX]{1,2}|[xX*]{1,3})\.(?:\d{1,3}|\d{1,2}[xX]{1,2}|[xX*]{1,3})\.(?:\d{1,3}|\d{1,2}[xX]{1,2}|[xX*]{1,3})|"
    r"(?:\d{1,3}\.){3}\d{1,3}|"
    r"\[[0-9A-Fa-f:.]+\]|"
    r"(?:[A-Fa-f0-9]{0,4}:){2,}[A-Fa-f0-9:.]+|"
    r"(?:[A-Za-z0-9_](?:[A-Za-z0-9_-]{0,61}[A-Za-z0-9_])?\.)+[A-Za-z0-9-]{2,63}"
    r")(?![A-Za-z0-9_])"
)


def _file_values_to_targets(values, count_unmatched=False):
    """Extract IP specifications and domains from strings/cells in any container."""
    ip_tokens, domain_tokens = [], []
    seen_ip, seen_domains = set(), set()
    unmatched = 0

    def accept(raw, track_unmatched=False):
        nonlocal unmatched
        text = str(raw).strip().strip(" \t\r\n\"'`<>(){}[]")
        if not text or text.startswith("#"):
            return 0
        found = []
        # Most large imports are one domain/IP per line. Validate that common
        # shape directly instead of running URL + candidate regexes on every row.
        if not any(ch.isspace() for ch in text) and "://" not in text and not any(ch in text for ch in "<>{}"):
            simple = text.strip(".,;:!?)\"'`")
            if simple:
                # Fast path for the dominant large-import case: one IPv4 per line.
                # Validate octets without constructing ipaddress objects twice.
                if re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", simple):
                    octets = simple.split(".")
                    if all(len(part) <= 3 and int(part) <= 255 for part in octets):
                        canonical = ".".join(str(int(part)) for part in octets)
                        found.append((canonical, ListSeg([canonical], canonical)))
                else:
                    try:
                        found.append((simple, parse_token(simple)))
                    except Exception:
                        pass
        if not found:
            for match in _FILE_URL_RE.finditer(text):
                url = match.group(0).rstrip(".,;:!?)\"")
                try:
                    host = urlparse(url).hostname
                except Exception:
                    host = None
                if host:
                    found.append((host, None))
            no_urls = _FILE_URL_RE.sub(" ", text)
            for match in _FILE_CANDIDATE_RE.finditer(no_urls):
                candidate = match.group(0).strip(".,;:!?)\"'`")
                if candidate:
                    found.append((candidate, None))
        accepted = 0
        for candidate, seg in found:
            try:
                if seg is None:
                    seg = parse_token(candidate)
            except Exception:
                continue
            if seg.kind == "list":
                value = seg.items[0]
                if is_ip(value):
                    canonical = str(ipaddress.ip_address(value))
                    if canonical not in seen_ip:
                        seen_ip.add(canonical)
                        ip_tokens.append(canonical)
                        accepted += 1
                else:
                    value = clean_host(value).lower()
                    if value and value not in seen_domains:
                        seen_domains.add(value)
                        domain_tokens.append(value)
                        accepted += 1
            else:
                canonical = seg.label or candidate
                if seg.kind == "range" and "/" in canonical:
                    try:
                        canonical = str(ipaddress.ip_network(canonical, strict=False))
                    except ValueError:
                        pass
                key = (seg.kind, canonical.lower())
                if key not in seen_ip:
                    seen_ip.add(key)
                    ip_tokens.append(canonical)
                    accepted += 1
        if not accepted and track_unmatched:
            unmatched += 1
        return accepted

    def walk(value, track_unmatched=False):
        if isinstance(value, dict):
            for child in value.values():
                walk(child, False)
        elif isinstance(value, (list, tuple, set)):
            for child in value:
                walk(child, False)
        elif isinstance(value, str):
            accept(value, track_unmatched)

    for value in values:
        walk(value, count_unmatched)

    ip_segments, literal_ips, domains = [], [], list(domain_tokens)
    for token in ip_tokens:
        # Keep plain IPv4 literals in one compact ListSeg instead of allocating
        # a RangeSeg object per address (critical for million-row imports).
        if re.fullmatch(r"(?:\d{1,3}\.){3}\d{1,3}", token):
            literal_ips.append(token)
            continue
        try:
            ip_segments.append(parse_token(token))
        except Exception:
            continue
    if literal_ips:
        ip_segments.insert(0, ListSeg(literal_ips, "%d imported IPs" % len(literal_ips)))
    ip_targets = TargetSet(ip_segments)
    domain_targets = TargetSet([ListSeg(domains, "%d domains" % len(domains))] if domains else [])
    for seg in ip_targets.segs + domain_targets.segs:
        seg.label = ""
    return ip_targets, domain_targets, ip_tokens, domains, unmatched


def _file_target_summary(values, records, structured=False, count_unmatched=False):
    ip_ts, domain_ts, ips, domains, unmatched = _file_values_to_targets(
        values, count_unmatched=count_unmatched)
    return {"ip_targets": ip_ts, "domain_targets": domain_ts, "ip_tokens": ips,
            "domains": domains, "unmatched": unmatched, "records": records,
            "structured": structured}


def extract_file_targets(path):
    """Read JSON/JSONL, CSV/TSV, XLSX, or text-like files and split IPs/domains."""
    path = Path(path).expanduser()
    suffix = path.suffix.lower()
    if suffix in (".xls", ".ods"):
        raise ValueError("This spreadsheet format is not supported; save it as XLSX, CSV, or TSV")
    if suffix in (".xlsx", ".xlsm"):
        try:
            import openpyxl
        except ImportError as exc:
            raise ValueError("XLSX import needs openpyxl; save the sheet as CSV/TSV instead") from exc
        book = openpyxl.load_workbook(str(path), read_only=True, data_only=True)
        record_count = [0]

        def spreadsheet_values():
            for sheet in book.worksheets:
                for row in sheet.iter_rows(values_only=True):
                    nonempty = [v for v in row if v is not None and str(v).strip()]
                    if nonempty:
                        record_count[0] += 1
                        yield nonempty
        try:
            summary = _file_target_summary(spreadsheet_values(), 0, structured=True)
        finally:
            book.close()
        summary["records"] = record_count[0]
        return summary

    if suffix in (".jsonl", ".ndjson"):
        record_count = [0]

        def jsonl_values():
            with path.open("r", encoding="utf-8-sig", errors="replace") as source:
                for raw in source:
                    line = raw.strip()
                    if not line or line.startswith("#"):
                        continue
                    record_count[0] += 1
                    try:
                        yield json.loads(line)
                    except Exception:
                        yield line
        summary = _file_target_summary(jsonl_values(), 0, structured=True)
        summary["records"] = record_count[0]
        return summary

    if suffix in (".csv", ".tsv"):
        record_count = [0]

        def tabular_values():
            with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as source:
                sample = source.read(8192)
                source.seek(0)
                delimiter = "\t" if suffix == ".tsv" else ","
                try:
                    dialect = csv.Sniffer().sniff(sample, delimiters=",\t;")
                    delimiter = dialect.delimiter
                except Exception:
                    pass
                for row in csv.reader(source, delimiter=delimiter):
                    if not any(str(cell).strip() for cell in row if cell is not None):
                        continue
                    record_count[0] += 1
                    yield row
        summary = _file_target_summary(tabular_values(), 0, structured=True)
        summary["records"] = record_count[0]
        return summary

    if suffix not in (".json", ".jsonc"):
        # Stream plain text, XML, HTML, YAML, logs, and unknown text exports.
        line_count = [0]

        def text_values():
            with path.open("r", encoding="utf-8-sig", errors="replace") as source:
                for raw in source:
                    line_count[0] += 1
                    yield raw
        summary = _file_target_summary(text_values(), 0, structured=False, count_unmatched=True)
        summary["records"] = line_count[0]
        return summary

    if suffix in (".json", ".jsonc"):
        def json_values_stream():
            decoder = json.JSONDecoder()
            with path.open("r", encoding="utf-8-sig", errors="replace") as fh:
                buf, pos, started, eof = "", 0, False, False
                while True:
                    if not eof and len(buf) - pos < 65536:
                        chunk = fh.read(65536)
                        if chunk:
                            buf = buf[pos:] + chunk
                            pos = 0
                        else:
                            eof = True
                    while pos < len(buf) and buf[pos].isspace():
                        pos += 1
                    if not started:
                        if pos >= len(buf):
                            if eof: return
                            continue
                        if buf[pos] != "[":
                            # Object-root JSON: preserve compatibility. These are
                            # normally small; array files use the streaming path.
                            remainder = buf[pos:] + fh.read()
                            try:
                                yield json.loads(remainder)
                            except Exception:
                                for line in remainder.splitlines():
                                    line = line.strip()
                                    if line:
                                        try: yield json.loads(line)
                                        except Exception: yield line
                            return
                        started = True
                        pos += 1
                    while True:
                        while pos < len(buf) and (buf[pos].isspace() or buf[pos] == ","):
                            pos += 1
                        if pos < len(buf) and buf[pos] == "]":
                            return
                        if pos >= len(buf):
                            if eof: return
                            break
                        try:
                            item, end = decoder.raw_decode(buf, pos)
                        except json.JSONDecodeError:
                            if eof:
                                tail = buf[pos:].strip()
                                if tail:
                                    try: yield json.loads(tail)
                                    except Exception: yield tail
                                return
                            buf = buf[pos:]
                            pos = 0
                            chunk = fh.read(65536)
                            if chunk:
                                buf += chunk
                            else:
                                eof = True
                            continue
                        yield item
                        pos = end
                        if pos > 131072:
                            buf = buf[pos:]
                            pos = 0
                        break

        count = [0]
        def counted_json_values():
            for item in json_values_stream():
                count[0] += 1
                yield item
        summary = _file_target_summary(counted_json_values(), 0, structured=True)
        summary["records"] = count[0]
        return summary

    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError:
        raise
    records = max(0, len(text.splitlines()))
    # A .json file without a JSON object/array root (for example a quoted host)
    # can still be handled by the ordinary target extractor.
    return _file_target_summary(text.splitlines(), records, structured=False, count_unmatched=True)


def parse_file_targets(path, target_kind="all", return_summary=False):
    """Backward-compatible file parser; target_kind may be all, ip, or domain."""
    summary = extract_file_targets(path)
    ip_ts, domain_ts = summary["ip_targets"], summary["domain_targets"]
    if target_kind == "ip":
        ts = ip_ts
    elif target_kind == "domain":
        ts = domain_ts
    elif target_kind == "all":
        ts = TargetSet(list(ip_ts.segs) + list(domain_ts.segs))
    else:
        raise ValueError("target_kind must be all, ip, or domain")
    if return_summary:
        summary["targets"] = ts
        summary["bad_lines"] = summary["unmatched"]
        return summary
    return ts, summary["unmatched"], summary["records"]


def expand_ip(ip, prefix):
    return TargetSet([cidr_seg(ipaddress.IPv4Network("%s/%d" % (ip, prefix), strict=False))])


def provider_targets(keys, selected_networks=None):
    """Build targets from each provider's full list or a selected CIDR subset."""
    if selected_networks is None:
        raw_nets = [raw for k in keys for raw in PROVIDERS[k].get("v4", [])]
    else:
        raw_nets = []
        for k in keys:
            raw_nets.extend(selected_networks.get(k, []))
    segments = []
    for raw in raw_nets:
        try:
            net = ipaddress.ip_network(str(raw), strict=False)
            if net.version == 4:
                seg = cidr_seg(net)
                if seg.count:
                    segments.append(seg)
        except ValueError:
            continue
    # Merge only the usable-address intervals. Collapsing CIDRs first would
    # accidentally include network/broadcast addresses at adjacent boundaries.
    segments.sort(key=lambda seg: (seg.lo, seg.hi))
    merged = []
    for seg in segments:
        if merged and seg.lo <= merged[-1].hi + 1:
            merged[-1].hi = max(merged[-1].hi, seg.hi)
            merged[-1].count = merged[-1].hi - merged[-1].lo + 1
        else:
            merged.append(RangeSeg(seg.lo, seg.hi, seg.label))
    return TargetSet(merged)


# ---- endpoint (scheme, port) selection ----------------------------------------------------
def parse_ports(spec, scheme_default=None):
    """'80,8080,https:8443,2000-2010'  →  list of (scheme, port).  Raises ValueError."""
    out, seen = [], set()
    for part in re.split(r"[,\s]+", spec.strip()):
        if not part:
            continue
        scheme = None
        if ":" in part:
            scheme, part = part.split(":", 1)
            scheme = scheme.lower()
            if scheme == "ping":
                out.append(("ping", 0))
                continue
            if scheme in ("dns", "doh", "dot"):
                out.append((scheme, {"dns": 53, "doh": 443, "dot": 853}[scheme]))
                continue
            if scheme not in ("http", "https", "wss", "udp"):
                raise ValueError("scheme must be one of: http, https, wss, udp, ping, dns, doh, dot")
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
        else:
            a = b = int(part)
        if not (1 <= a <= b <= 65535):
            raise ValueError("port out of range: " + part)
        if b - a > 2000:
            raise ValueError("range too large (max 2000 ports)")
        for p in range(a, b + 1):
            sc = scheme or scheme_default or ("https" if p in HTTPS_PORTS else "http")
            if (sc, p) not in seen:
                seen.add((sc, p))
                out.append((sc, p))
    if not out:
        raise ValueError("no ports")
    return out


def parse_plain_ports(spec):
    """For the port scanner: '22,80,1000-2000' → sorted list of ints."""
    ports = set()
    for part in re.split(r"[,\s]+", spec.strip()):
        if not part:
            continue
        if "-" in part:
            a, b = (int(x) for x in part.split("-", 1))
        else:
            a = b = int(part)
        if not (1 <= a <= b <= 65535):
            raise ValueError("port out of range: " + part)
        ports.update(range(a, b + 1))
    if not ports:
        raise ValueError("no ports")
    return sorted(ports)


def _custom_port_picker(protocols):
    """Pick ALL ports or a user-selected comma/range list for the protocols."""
    labels = {
        "http": "HTTP",
        "https": "HTTPS",
        "wss": "WSS",
        "ws": "WS",
        "udp": "UDP",
    }
    names = " + ".join(labels.get(p, p.upper()) for p in protocols)
    mode = choose("Custom port mode", [
        ("1", "ALL", "scan every port 1–65535"),
        ("2", "PICK", "comma list / ranges, e.g. 53,80,443,8000-8010"),
    ], default="2")

    if mode == "1":
        total = 65535 * len(protocols)
        warn("%s ALL = %s endpoint probes." % (names, fmt_num(total)))
        if total > 5000 and not confirm("Start the full 1–65535 port scan?", default=False):
            raise Back()
        return [(proto, port) for proto in protocols for port in range(1, 65536)]

    while True:
        spec = ask(
            "Ports",
            "comma list · ranges (e.g. 53,80,443,8000-8010)"
        )
        try:
            ports = parse_plain_ports(spec)
            if len(ports) > 5000 and not confirm(
                "%s selected: %s probes. Continue?" % (names, fmt_num(len(ports) * len(protocols))),
                default=False,
            ):
                continue
            return [(proto, port) for proto in protocols for port in ports]
        except ValueError as e:
            bad(str(e))


def _ping_host(host, timeout=None):
    """Send one ICMP echo request using the platform ping utility.

    This deliberately reports ICMP as unavailable when Android/Termux does not
    expose a usable ping binary or permission; it never treats TCP reachability
    as an ICMP reply.
    """
    import shutil
    import subprocess

    timeout = max(1, min(10, int(float(timeout or CFG.get("timeout", 3.0)))))
    binary = shutil.which("ping")
    if not binary:
        return {"state": "UNAVAILABLE", "error": "ping utility not found"}

    commands = [
        [binary, "-c", "1", "-W", str(timeout), str(host)],
        [binary, "-c", "1", "-w", str(timeout), str(host)],
    ]
    last_error = "ICMP request failed"
    for command in commands:
        try:
            proc = subprocess.run(
                command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                text=True, errors="replace", timeout=timeout + 2,
                check=False,
            )
            output = proc.stdout or ""
            if proc.returncode == 0:
                match = re.search(r"time[=<]\\s*([0-9.]+)\\s*ms", output, re.I)
                return {"state": "REPLY",
                        "elapsed_ms": float(match.group(1)) if match else None,
                        "output": output[-500:]}
            low = output.lower()
            last_error = (output.strip().splitlines()[-1][:160]
                          if output.strip() else "ICMP request timed out")
            if any(x in low for x in ("unknown option", "invalid option", "usage:")):
                continue
            if any(x in low for x in ("operation not permitted", "permission denied",
                                      "socket:")):
                return {"state": "UNAVAILABLE", "error": last_error}
            if any(x in low for x in ("100% packet loss", "100% loss", "timed out",
                                      "unreachable", "no answer")):
                return {"state": "NO_REPLY", "error": last_error}
            return {"state": "NO_REPLY", "error": last_error}
        except subprocess.TimeoutExpired:
            return {"state": "NO_REPLY", "error": "ICMP command timed out"}
        except OSError as exc:
            last_error = str(exc)[:160]
    return {"state": "UNAVAILABLE", "error": last_error}


def endpoint_menu():
    """Protocol + port picker. Returns (scheme, port) tuples."""
    c = choose("Protocol & ports", [
        ("1", "HTTP", "default port 80"),
        ("2", "HTTPS", "default port 443"),
        ("3", "HTTP + HTTPS", "80 & 443"),
        ("4", "WSS", "WebSocket over TLS · default 443"),
        ("5", "WS", "plain WebSocket · default 80"),
        ("6", "HTTP + HTTPS + WSS", "80 + 443"),
        ("7", "HTTP + WSS", "80 + WSS/443"),
        ("8", "Custom protocol mix", "pick any combination including WS"),
        ("9", "UDP", "connection/reply availability test"),
        ("10", "WSS + UDP", "check both protocols"),
        ("11", "Custom ports", "ALL or PICK · HTTP/HTTPS/WSS/WS/UDP"),
        ("12", "Cloudflare proxy ports", "7 HTTP + 6 HTTPS"),
        ("13", "Ping", "ICMP echo · no TCP port"),
        ("14", "Ping + HTTP + HTTPS", "ICMP + ports 80 & 443"),
        ("15", "Ping + all web protocols", "ICMP + HTTP/HTTPS/WSS/WS"),
        ("16", "DNS", "UDP DNS check · domain A/AAAA · IP PTR"),
        ("17", "DNS + DoH + DoT", "all three DNS transports"),
        ("18", "Ping + DNS", "ICMP + UDP DNS check"),
        ("19", "Ping + DNS + DoH + DoT", "ICMP + all DNS transports"),
    ], default="3")

    simple = {
        "1": [("http", 80)],
        "2": [("https", 443)],
        "3": [("http", 80), ("https", 443)],
        "4": [("wss", 443)],
        "5": [("ws", 80)],
        "6": [("http", 80), ("https", 443), ("wss", 443)],
        "7": [("http", 80), ("wss", 443)],
        "9": [("udp", 53)],
        "10": [("wss", 443), ("udp", 53)],
        "12": [("http", p) for p in CF_HTTP_PORTS] + [("https", p) for p in CF_HTTPS_PORTS],
        "13": [("ping", 0)],
        "14": [("ping", 0), ("http", 80), ("https", 443)],
        "15": [("ping", 0), ("http", 80), ("https", 443), ("wss", 443), ("ws", 80)],
        "16": [("dns", 53)],
        "17": [("dns", 53), ("doh", 443), ("dot", 853)],
        "18": [("ping", 0), ("dns", 53)],
        "19": [("ping", 0), ("dns", 53), ("doh", 443), ("dot", 853)],
    }
    if c in simple:
        return simple[c]

    protocols = choose("Custom protocol mix", [
        ("1", "HTTP", ""),
        ("2", "HTTPS", ""),
        ("3", "WSS", "TLS WebSocket"),
        ("4", "WS", "plain WebSocket"),
        ("5", "UDP", ""),
        ("6", "HTTP + HTTPS", ""),
        ("7", "HTTP + WSS", ""),
        ("8", "HTTP + HTTPS + WSS", ""),
        ("9", "HTTP + HTTPS + WSS + WS", ""),
        ("10", "WSS + WS", ""),
        ("11", "All protocols", "HTTP/HTTPS/WSS/WS/UDP"),
        ("12", "Ping + all protocols", "ICMP + HTTP/HTTPS/WSS/WS/UDP"),
        ("13", "Ping only", "ICMP echo · no port selection"),
        ("14", "Ping + HTTP + HTTPS", "ICMP + ports 80 & 443"),
        ("15", "DNS only", "UDP DNS check · no port selection"),
        ("16", "DoH only", "DNS over HTTPS · no port selection"),
        ("17", "DoT only", "DNS over TLS · no port selection"),
        ("18", "DNS + DoH + DoT", "all three DNS transports"),
        ("19", "All protocols + DNS", "HTTP/HTTPS/WSS/WS/UDP + DNS/DoH/DoT"),
        ("20", "Ping + DNS + DoH + DoT", "ICMP + all DNS transports"),
    ], default="8")
    proto_map = {
        "1": ["http"], "2": ["https"], "3": ["wss"], "4": ["ws"], "5": ["udp"],
        "6": ["http", "https"], "7": ["http", "wss"],
        "8": ["http", "https", "wss"],
        "9": ["http", "https", "wss", "ws"],
        "10": ["wss", "ws"],
        "11": ["http", "https", "wss", "ws", "udp"],
        "12": ["ping", "http", "https", "wss", "ws", "udp"],
        "13": ["ping"],
        "14": ["ping", "http", "https"],
        "15": ["dns"],
        "16": ["doh"],
        "17": ["dot"],
        "18": ["dns", "doh", "dot"],
        "19": ["http", "https", "wss", "ws", "udp", "dns", "doh", "dot"],
        "20": ["ping", "dns", "doh", "dot"],
    }
    selected = proto_map[protocols]
    port_protocols = [p for p in selected if p != "ping" and p not in _DNS_SCAN_SCHEMES]
    endpoints = _custom_port_picker(port_protocols) if port_protocols else []
    if "ping" in selected:
        endpoints.insert(0, ("ping", 0))
    for sc in _DNS_SCAN_SCHEMES:
        if sc in selected:
            endpoints.append((sc, _DNS_SCAN_PORT[sc]))
    return endpoints

# ──────────────────────────────────────────────────────────────────────────────
#  9.  EXPORT HELPERS
# ──────────────────────────────────────────────────────────────────────────────
def export_rows(rows_, fields, target, prefix, fmt=None, custom_name=None):
    # An explicit filename extension wins over the global default.
    if custom_name:
        requested_ext = Path(str(custom_name)).suffix.lower().lstrip(".")
        if requested_ext in {"txt", "json", "csv"}:
            fmt = requested_ext
    fmt = fmt or CFG["export"]
    paths = []
    if fmt in ("txt", "all"):
        p = result_path(prefix, target, "txt", custom_name)
        with open(p, "w", encoding="utf-8") as f:
            f.write("FINDERX SCAN RESULTS\n")
            f.write("=" * 78 + "\n")
            f.write("Target : %s\n" % str(target))
            f.write("Records: %s\n" % fmt_num(len(rows_)))
            f.write("Created: %s\n" % datetime.now().astimezone().isoformat(timespec="seconds"))
            f.write("=" * 78 + "\n\n")
            for index, r in enumerate(rows_, 1):
                f.write("[%04d] %s://%s:%s\n" % (
                    index, r.get("scheme", "—"), r.get("host", "—"), r.get("port", "—")))
                for key in fields:
                    value = r.get(key, "")
                    if value is None or value == "" or value == []:
                        continue
                    if isinstance(value, (dict, list)):
                        value = json.dumps(value, ensure_ascii=False, default=str)
                    f.write("  %-20s : %s\n" % (key.replace("_", " ").title(), value))
                f.write("-" * 78 + "\n")
        paths.append(p)
    if fmt in ("json", "all"):
        p = result_path(prefix, target, "json", custom_name)
        payload = {
            "tool": "FinderX",
            "format_version": 1,
            "generated_at": datetime.now().astimezone().isoformat(timespec="seconds"),
            "target": str(target),
            "total_results": len(rows_),
            "fields": list(fields),
            "results": rows_,
        }
        p.write_text(json.dumps(payload, indent=2, ensure_ascii=False, default=str) + "\n", "utf-8")
        paths.append(p)
    if fmt in ("csv", "all"):
        p = result_path(prefix, target, "csv", custom_name)
        with open(p, "w", newline="", encoding="utf-8") as f:
            wtr = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
            wtr.writeheader()
            wtr.writerows(rows_)
        paths.append(p)
    return paths


def write_legacy(lines, path):
    if not CFG.get("legacy_files"):
        return
    try:
        with open(path, "a", encoding="utf-8") as f:
            for l in lines:
                f.write(l + "\n")
    except Exception:
        pass


class LiveSaver:
    """
    Thread-safe incremental writer: appends each hit to disk the instant it's
    found, instead of only at the very end of the scan. If the scan is
    interrupted, killed, loses power, or the person just stops it, whatever
    was found up to that point is already safely on disk.
    """

    def __init__(self, path, header=None):
        self.path = Path(path)
        self.jsonl_path = self.path.with_suffix(".jsonl")
        self.lock = threading.Lock()
        self.count = 0
        self.error = ""
        self.fh = open(self.path, "a", encoding="utf-8")
        self.json_fh = open(self.jsonl_path, "a", encoding="utf-8")
        if header:
            self.fh.write(header.rstrip("\n") + "\n")
            self.fh.flush()

    def write(self, line):
        with self.lock:
            try:
                self.fh.write(line.rstrip("\n") + "\n")
                self.fh.flush()
                self.count += 1
                return True
            except Exception as e:
                self.error = "%s: %s" % (e.__class__.__name__, str(e)[:120])
                return False

    def write_record(self, record, line=None):
        """Persist a result immediately as text and one valid JSONL object."""
        with self.lock:
            try:
                self.fh.write((line or json.dumps(record, ensure_ascii=False, default=str)).rstrip("\n") + "\n")
                self.json_fh.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
                self.fh.flush()
                self.json_fh.flush()
                self.count += 1
                return True
            except Exception as e:
                self.error = "%s: %s" % (e.__class__.__name__, str(e)[:120])
                return False

    def close(self):
        try:
            self.fh.close()
        except Exception:
            pass
        try:
            self.json_fh.close()
        except Exception:
            pass


# ──────────────────────────────────────────────────────────────────────────────
#  10.  CORE SCAN ENGINE
# ──────────────────────────────────────────────────────────────────────────────
# "official" is ONE flat set of status codes that count as "target found",
# applied the same way to every host regardless of provider. This used to be
# keyed per-provider and, for any IP outside the known CDN CIDR lists, that
# table accidentally included 302 — so a plain redirect was silently saved as
# a match. "provider_strict" keeps the old CDN-specific behaviour available
# for anyone who explicitly wants it, but it is no longer the default.
CODE_RULES = {
    "official": set(DEFAULT_HIT_CODES),
    "provider_strict": {
        "cloudflare": {200, 301, 303, 403},
        "cloudfront": {200, 401, 403, 407, 421},
        None: set(DEFAULT_HIT_CODES),
    },
    "2xx": set(range(200, 300)),
    "live": set(range(100, 600)) - {0},
}
REDIRECT_CODES = (301, 302, 307, 308)


def rule_codes(provider):
    mode = CFG["rules"]
    if mode == "custom":
        return set(CFG.get("custom_codes") or DEFAULT_HIT_CODES)
    table = CODE_RULES.get(mode, CODE_RULES["official"])
    if isinstance(table, dict):
        return table.get(provider, table.get(None, set(DEFAULT_HIT_CODES)))
    return table


def auto_threads(n):
    try:
        t = int(CFG.get("threads") or 0)
    except (TypeError, ValueError):
        t = 0
    if t:
        return max(1, min(500, t))
    if n <= 10:
        return min(n, 8)
    if n <= 500:
        return 40
    if n <= 5000:
        return 100
    if n <= 50000:
        return 200
    return 300


class ScanStats:
    def __init__(self, total, title, threads, subtitle="", target_total=None,
                 endpoints_per_target=1, resume_skip=0):
        self.total = total
        self.target_total = max(0, int(target_total if target_total is not None else total))
        self.endpoints_per_target = max(1, int(endpoints_per_target or 1))
        self.targets_processed = max(0, int(resume_skip)) // self.endpoints_per_target
        self.targets_seen = set()
        self._targets_overflow = False
        self._resume_partial_target = bool(int(resume_skip) % self.endpoints_per_target)
        self._first_new_target = True
        self.requests_completed = max(0, int(resume_skip))
        self.retries = 0
        self.title = title
        self.subtitle = subtitle
        self.threads = threads
        self.active_workers = 0
        self.done = 0
        self.prefix_done = 0
        self.completed_indices = set()
        self.network_evidence = 0
        self.hits = 0
        self.errors = 0
        self.redirects = 0
        self.other = 0
        self.start = time.time()
        self.lock = threading.Lock()
        self.feed = deque(maxlen=200)
        self.hit_feed = deque(maxlen=1000)
        self.by_provider = Counter()
        self.by_code = Counter()
        self.history = deque(maxlen=120)
        self.current_rate = 0.0
        self._rate_last_time = time.monotonic()
        self._rate_last_done = 0
        self._stop = threading.Event()
        self._last_done = 0
        # Where a redirect pointed to, and how many times — used to spot the
        # "every single probe redirects to the same unrelated host" pattern,
        # which almost always means an ISP/DPI box is intercepting the
        # requests rather than the real targets responding.
        self.redirect_targets = Counter()
        # A few sample (host, ip) pairs per *non-matching* HTTP code, so codes
        # that aren't in the active rule set (404 under a custom rule, 500,
        # 502, 504, 521, ...) are still visible in the final summary instead
        # of only flashing past in the live feed.
        self.other_samples = {}
        self.paused = False
        self.pause_reason = ""

    def bump(self, kind, line=None, provider=None, code=None):
        with self.lock:
            self.done += 1
            if kind == "hit":
                self.hits += 1
            elif kind == "redirect":
                self.redirects += 1
            elif kind == "error":
                self.errors += 1
            else:
                self.other += 1
            has_network_evidence = kind in ("hit", "redirect")
            try:
                has_network_evidence = has_network_evidence or 100 <= int(code) <= 599
            except (TypeError, ValueError):
                pass
            if has_network_evidence:
                self.network_evidence += 1
            if provider:
                self.by_provider[provider] += 1
            if code:
                self.by_code[str(code)] += 1
            if line:
                self.feed.appendleft(line)
                if kind == "hit":
                    self.hit_feed.appendleft(line)

    def record_target(self, host, index):
        """Count distinct targets separately from per-protocol endpoint requests."""
        key = str(host)
        with self.lock:
            if not self._targets_overflow:
                if key in self.targets_seen:
                    return
                self.targets_seen.add(key)
                if len(self.targets_seen) > 250000:
                    # Giant sweep: exact host tracking would grow RAM until
                    # the OS kills the app. Count approximately from here;
                    # targets_processed is still capped at target_total.
                    self.targets_seen.clear()
                    self._targets_overflow = True
            if self._resume_partial_target and self._first_new_target:
                self._first_new_target = False
                return
            self._first_new_target = False
            self.targets_processed = min(self.target_total, self.targets_processed + 1)

    def add_retries(self, count):
        try:
            n = max(0, int(count))
        except (TypeError, ValueError):
            n = 0
        if n:
            with self.lock:
                self.retries += n

    def mark_index_complete(self, index, retryable=False):
        """Advance across every completed attempt, including timeout/error results.

        Checkpoints represent work attempted, not only successful HTTP responses.
        This prevents one early timeout from pinning the saved prefix at zero.
        """
        with self.lock:
            if index < self.prefix_done:
                return
            self.completed_indices.add(index)
            while self.prefix_done in self.completed_indices:
                self.completed_indices.remove(self.prefix_done)
                self.prefix_done += 1

    def note_redirect_target(self, loc):
        if not loc:
            return
        try:
            h = urlparse(loc).hostname or loc
        except Exception:
            h = loc
        with self.lock:
            self.redirect_targets[h.lower()] += 1

    def note_other_sample(self, code, host, ip):
        with self.lock:
            lst = self.other_samples.setdefault(str(code), [])
            if len(lst) < 4:
                lst.append("%s (%s)" % (host, ip) if ip and ip != host else host)

    def snapshot_rate(self):
        now = time.monotonic()
        with self.lock:
            cur = self.done
            elapsed = now - self._rate_last_time
            if elapsed >= 0.15:
                instantaneous = max(0.0, (cur - self._rate_last_done) / elapsed)
                # Short EWMA follows throughput without a long lag after bursts.
                alpha = 1.0 - math.exp(-elapsed / 1.8)
                self.current_rate += alpha * (instantaneous - self.current_rate)
                self.history.append(self.current_rate)
                self._rate_last_time = now
                self._rate_last_done = cur
            self._last_done = cur
            return cur


def _code_color(code):
    s = str(code)
    if s in ("SSL",):
        return C_SSL
    if s in ("0", "ERR", "TIMEOUT", ""):
        return C_DEAD
    try:
        n = int(s)
    except Exception:
        return MU
    if n == 302:
        return C_302
    codes = rule_codes(None)
    if n in REDIRECT_CODES and n not in codes:
        return C_REDIRECT
    if n in codes:
        return C_HIT
    if 500 <= n < 600:
        return C_ERROR
    return C_OTHER


def kind_color(kind, code=None):
    if str(code) == "302":
        return C_302
    if kind == "hit":
        return C_HIT
    if kind == "redirect":
        return C_302 if str(code) == "302" else C_REDIRECT
    if kind == "other":
        return C_OTHER
    if kind == "error":
        return C_SSL if code == "SSL" else C_DEAD
    return MU


_FILTER_BRANDS = [
    ("Robi", ("robi", "robi.com.bd")), ("Grameenphone", ("grameenphone", "gphone")),
    ("Banglalink", ("banglalink", "bl.com.bd")), ("Teletalk", ("teletalk",)),
    ("Airtel", ("airtel",)), ("BTCL", ("btcl",)),
]


def _short_redirect_label(location):
    """Turn long redirect URLs into concise mobile labels without losing operator context."""
    if not location:
        return ""
    raw = str(location).strip()
    try:
        parsed = urlparse(raw if "://" in raw else "//" + raw)
        host = (parsed.hostname or "").lower().strip(".")
    except Exception:
        host = ""
    search = (host + " " + raw.lower())
    tokens = set(re.split(r"[^a-z0-9]+", search))
    brand = None
    for label, aliases in _FILTER_BRANDS:
        if any(alias in host for alias in aliases) or any(alias in tokens for alias in aliases):
            brand = label
            break
    filtered = any(marker in search for marker in ("filter", "ncnd", "blocked", "parental"))
    if filtered:
        return "Filter by " + brand if brand else "Filtered"
    if not host:
        return ansi_clip(raw, 24)
    labels = host.split(".")
    short_host = ".".join(labels[-2:]) if len(labels) >= 2 else host
    return short_host


def scan_feed_line(scheme, host, code, color, provider_tag="", location="", port=None):
    """Render a stable fixed-column row: protocol, host, status, redirect, provider."""
    W = max(20, UW())
    compact = W < 48
    medium = W < 80
    port_suffix = "" if (scheme.lower() == "http" and port in (None, 80)) or \
                         (scheme.lower() == "https" and port in (None, 443)) else ":%s" % port
    protocol = ("H" if scheme.lower() == "http" else "S") if compact else scheme.upper()
    if compact:
        prefix = " %s%s%s%s " % (color, protocol, port_suffix, RST)
    elif medium:
        prefix = " %s%s%s%s%s " % (color, protocol.ljust(5), port_suffix, RST, "")
    else:
        prefix = " %s╰─➤%s %s%s%s%s " % (color, RST, color, protocol.ljust(5), port_suffix, RST)
    display_code = str(code)
    display_code = {"connect timeout": "timeout", "read timeout": "timeout",
                    "connect/read timeout": "timeout", "connection refused/reset": "refused",
                    "ssl handshake failed / mismatch": "SSL", "nxdomain / no a record": "DNS"}.get(
                        display_code.lower(), display_code)
    status_col = 9
    host_col = max(15, min(32, int(W * (0.30 if medium else 0.34))))
    provider_col = max(8, min(19, int(W * (0.21 if medium else 0.22))))
    # Fixed columns keep status, redirect and provider aligned. An empty provider
    # still reserves its field so rows do not drift when host lengths vary.
    separators = 3
    available = max(0, W - dlen(prefix) - host_col - status_col - provider_col - separators)
    location_col = min(24, available)
    if location_col < 8:
        location_col = 0

    def field(value, width):
        if width <= 0:
            return ""
        value = ansi_clip(str(value), width)
        return value + (" " * max(0, width - dlen(value)))

    status_text = "%s[%s]%s" % (_code_color(display_code), display_code, RST)
    location_text = ("→ " + _short_redirect_label(location)) if location else ""
    result = prefix + field(host, host_col) + " " + field(status_text, status_col)
    if location_col:
        result += " " + field(location_text, location_col)
    provider_text = strip_ansi(provider_tag).strip(" ●○") if provider_tag else ""
    # Keep the canonical provider label; field() clips only when the terminal
    # genuinely has no room. Do not replace it with ambiguous abbreviations.
    result += " " + field(provider_text, provider_col)
    # Colour the complete result row, not only its status cell. Keep 302
    # visually distinct even if a custom rule set classifies it as a hit.
    code_key = str(display_code).strip().upper()
    if code_key in ("302", "302 FOUND"):
        row_color = C_302
    elif code_key in ("301", "301 MOVED PERMANENTLY", "307", "308"):
        row_color = C_REDIRECT
    else:
        row_color = color or C_OTHER
    result = BOLD + row_color + strip_ansi(result) + RST
    return ansi_clip(result, W)


LEGEND = (" %sHIT%s matched   %s302%s red   %sREDIRECT%s 301/307/308   %sOTHER%s live, unmatched   "
         "%sERROR%s/timeout" % (C_HIT, RST, C_302, RST, C_REDIRECT, RST, C_OTHER, RST, C_DEAD, RST))


def render_dashboard(stats, extra_lines=None, feed_n=None, W=None):
    W = W or UW()
    max_rows = max(1, rows() - 1)
    elapsed = time.time() - stats.start
    with stats.lock:
        done = stats.done
        hits, redirects, errors, other = stats.hits, stats.redirects, stats.errors, stats.other
        active_workers = stats.active_workers
        current_rate = stats.current_rate
        feed_snapshot = list(stats.feed)
        provider_counts = stats.by_provider.most_common(8)
        history = list(stats.history)
        paused, pause_reason = stats.paused, stats.pause_reason
    total = max(1, stats.total)
    frac = min(1.0, done / total)
    # Use only the live interval rate. Never divide the resumed cumulative
    # checkpoint count by this process's short uptime (causes 2,000/s spikes).
    rate = current_rate if current_rate > 0.05 else 0.0
    eta = (total - done) / rate if rate > 0.5 else None

    head = " %s%s%s %s%s" % (gradient("FinderX"), RST, DK + "›" + RST, WH + BOLD + stats.title + RST,
                            ("  " + MU + stats.subtitle + RST) if stats.subtitle else "")
    prefix = [head, rule(W=W)]
    if max_rows >= 9:
        prefix.append(" %s%s⏸  PAUSED%s — %s" % (YL, BOLD, RST, pause_reason or "press ENTER in the menu")
                      if paused else "")
    bw = max(4, W - 20)
    prefix.append(" %s %s%6.1f%%%s" % (pbar(frac, bw), BOLD, frac * 100, RST))
    line1 = "%s%s/%s req%s   %shosts %s/%s%s   %sfound %s%s   %sredirect %s%s   %serr %s%s" % (
        WH, fmt_num(done), fmt_num(total), RST,
        CY, fmt_num(stats.targets_processed), fmt_num(stats.target_total), RST,
        C_HIT, fmt_num(hits), RST,
        C_REDIRECT, fmt_num(redirects), RST, C_ERROR, fmt_num(errors), RST)
    line2 = "%s%d/%d thr%s  %sother %s%s  %sretry %s%s  %s%.0f/s now%s  %sETA %s%s" % (
        MU, active_workers, stats.threads, RST, C_OTHER, fmt_num(other), RST,
        YL, fmt_num(stats.retries), RST, CY, rate, RST, MU,
        fmt_dur(eta) if eta is not None else "--:--", RST)
    prefix.extend((" " + line1, " " + line2))
    if max_rows >= 11:
        prefix.append(" %sspeed/s%s %s" % (MU, RST, spark(history, min(50, max(1, W - 14)))))
    if max_rows >= 12:
        provider_prefix = " Prov:" if W < 48 else " Providers:"
        budget = max(1, W - dlen(provider_prefix))
        shown = []
        used = 0
        for idx, (p, n) in enumerate(provider_counts):
            name = ansi_clip(prov_name(p), 12)
            entry = "%s%s %s%s%s" % (prov_color(p), name, fmt_num(n), RST, "")
            width = dlen(name) + 1 + dlen(fmt_num(n))
            sep = 2 if shown else 0
            remaining = len(provider_counts) - idx - 1
            reserve = (2 + dlen("+%d more" % remaining)) if remaining else 0
            if used + sep + width + reserve > budget:
                break
            shown.append(entry)
            used += sep + width
        top = ", ".join(shown)
        remaining = len(provider_counts) - len(shown)
        if remaining:
            suffix = "+%d more" % remaining
            if top and used + 2 + dlen(suffix) <= budget:
                top += "  %s%s%s" % (MU, suffix, RST)
            elif not top and budget >= 1:
                top = "%s+%d%s" % (MU, remaining, RST)
        prefix.append("%s%s%s%s" % (MU, provider_prefix, RST, (" " + top) if top else " —"))
    extras = list(extra_lines or [])
    legend = (LEGEND if W >= 96 else
              " %sCtrl+C%s pause/view  %sHIT%s found  %s302%s red  %sREDIRECT%s 3xx  %sOTHER%s  %sERROR%s timeout" %
              (MU, RST, C_HIT, RST, C_302, RST, C_REDIRECT, RST, C_OTHER, RST, C_DEAD, RST))
    footer = [rule("live feed", W=W), rule(W=W, color=DK),
              legend]
    room = max(0, max_rows - len(prefix) - len(extras) - len(footer))
    if len(extras) > max(0, max_rows - len(prefix) - len(footer)):
        extras = extras[:max(0, max_rows - len(prefix) - len(footer))]
        room = max(0, max_rows - len(prefix) - len(extras) - len(footer))
    feed_n = room if feed_n is None else min(room, max(0, int(feed_n)))
    out = prefix + extras + footer[:1]
    out.extend(feed_snapshot[:feed_n])
    out.extend([""] * max(0, feed_n - len(feed_snapshot)))
    out.extend(footer[1:])
    return [ansi_clip(line, W) for line in out[:max_rows]]


# ---- connectivity watchdog -----------------------------------------------------
WATCHDOG_INTERVAL = 5.0
WATCHDOG_OFFLINE_GRACE = 120.0
WATCHDOG_FAILURES = 8


def _net_alive(timeout=3.0):
    """
    Conservative internet check.

    Important: a scan full of target timeouts is NOT evidence that the phone is
    offline.  This function therefore tests independent infrastructure only.
    One successful DNS lookup, TCP connect, or HTTPS response is enough to
    declare the network alive.
    """
    import concurrent.futures as cf

    endpoints = (
        ("https://www.google.com/generate_204", {"Accept": "*/*"}),
        ("https://connectivitycheck.gstatic.com/generate_204", {"Accept": "*/*"}),
        ("https://www.cloudflare.com/cdn-cgi/trace", {"Accept": "text/plain"}),
        ("https://www.microsoft.com/", {"Accept": "text/html,*/*;q=0.8"}),
    )

    def https_canary(item):
        url, extra = item
        session = requests.Session()
        session.trust_env = False
        response = None
        try:
            response = session.get(
                url,
                headers=dict(extra, **{"User-Agent": UA_DEFAULT}),
                timeout=(timeout, timeout),
                allow_redirects=False,
                stream=True,
            )
            # Any valid HTTP response means DNS + TCP + TLS + HTTP worked.
            return 100 <= int(response.status_code) <= 599
        except requests.exceptions.SSLError:
            # DNS/TCP succeeded and only certificate validation failed.
            return True
        except Exception:
            return False
        finally:
            if response is not None:
                try:
                    response.close()
                except Exception:
                    pass
            session.close()

    def dns_canary():
        try:
            infos = socket.getaddrinfo(
                "www.google.com", 443,
                type=socket.SOCK_STREAM,
            )
            return bool(infos)
        except Exception:
            return False

    # Fast independent DNS signal first.
    if dns_canary():
        return True

    pool = cf.ThreadPoolExecutor(max_workers=len(endpoints))
    futures = [pool.submit(https_canary, endpoint) for endpoint in endpoints]
    try:
        for future in cf.as_completed(futures, timeout=max(0.5, timeout + 0.5)):
            try:
                if future.result():
                    return True
            except Exception:
                continue
    except (cf.TimeoutError, OSError):
        pass
    finally:
        for future in futures:
            future.cancel()
        pool.shutdown(wait=False)
    return False


def _pause_menu(stats):
    """Shown on Ctrl+C; can resume, inspect current hits, or stop the scan."""
    show_cursor()
    print()
    print(" %s%s⏸  Scan paused%s — %s/%s requests · %s/%s targets." %
         (YL, BOLD, RST, fmt_num(stats.done), fmt_num(stats.total),
          fmt_num(stats.targets_processed), fmt_num(stats.target_total)))
    print(" %s[Enter/r]%s resume    %s[v]%s view found    %s[s]%s stop & save    %s[q]%s stop & discard" %
         (CY, RST, CY, RST, CY, RST, CY, RST))
    try:
        c = input(" ➤ ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        c = "s"
    hide_cursor()
    if c in ("v", "view", "results"):
        return "view"
    if c in ("s", "save", "stop"):
        return "save"
    if c in ("q", "quit", "discard"):
        return "quit"
    return "resume"


def _show_live_hits(stats, title):
    """Show a consistent snapshot of hits while the scan is paused."""
    mode = "records"
    if title.startswith("Port Scan"):
        with _PORT_HITS_LOCK:
            snapshot = list(_PORT_HITS)
        mode = "ports"
    elif title.startswith("UDP Scan"):
        with _UDP_PORT_HITS_LOCK:
            snapshot = list(_UDP_PORT_HITS)
        mode = "udp_ports"
    elif title.startswith("Brute-forcing"):
        with _BRUTE_HITS_LOCK:
            snapshot = list(_BRUTE_HITS)
        mode = "names"
    elif title.startswith("Live Probe"):
        with stats.lock:
            snapshot = list(stats.hit_feed)
        mode = "lines"
    else:
        with _HITS_LOCK:
            snapshot = list(_HITS)
    clear()
    mini_header("Live Found Results", title)
    print()
    ok("%s found result(s) so far · scan is paused" % fmt_num(len(snapshot)))
    if not snapshot:
        warn("No matches yet. Resume the scan and check again later.")
    elif mode == "ports":
        rows_ = [[str(r.get("port", "")), r.get("service", ""), str(r.get("banner", ""))]
                 for r in snapshot]
        pager(render_table([{"h": "Port", "max": 8}, {"h": "Service", "max": 18},
                            {"h": "Banner", "max": 60}], rows_), per_page=max(8, rows() - 8))
    elif mode == "udp_ports":
        rows_ = [[str(r.get("port", "")), r.get("service", ""),
                  r.get("state", "REPLY"), "%.0fms" % float(r.get("ms", 0))]
                 for r in snapshot]
        pager(render_table([
            {"h": "Port", "max": 8}, {"h": "Service", "max": 18},
            {"h": "State", "max": 20}, {"h": "Latency", "max": 10},
        ], rows_), per_page=max(8, rows() - 8))
    elif mode == "names":
        pager(["  " + name for name in snapshot], per_page=max(8, rows() - 8))
    elif mode == "lines":
        pager(snapshot, per_page=max(8, rows() - 8))
    else:
        rows_ = [[r.get("scheme", "").upper(), r.get("host", ""), r.get("ip", ""),
                  str(r.get("code", ""))]
                 for r in snapshot]
        lines = render_table([
            {"h": "Proto", "max": 6, "prio": 4},
            {"h": "Host", "max": 28, "prio": 2},
            {"h": "IP", "max": 15, "prio": 3},
            {"h": "TLS / Result", "max": 22, "prio": 1},
        ], rows_)
        # render_table keeps its headers neutral; colour each complete data row.
        row_colors = [
            C_302 if str(record.get("code", "")).strip().upper() in ("302", "302 FOUND")
            else C_HIT
            for record in snapshot
        ]
        paint_table_rows(lines, row_colors)
        for record in snapshot:
            # HTTP status is already in the table; only append genuinely useful
            # TLS metadata so the viewer does not print duplicate bare status rows.
            if record.get("tls_state") == "HANDSHAKED":
                detail = "   %s · CERT %s" % (
                    record.get("tls_version") or "TLS HANDSHAKED",
                    record.get("cert_status") or "UNKNOWN"
                )
                if record.get("http_code"):
                    detail += " · HTTP %s" % record.get("http_code")
                if record.get("cert_subject"):
                    detail += " · %s" % record.get("cert_subject")
                lines.append(detail)
        pager(lines, per_page=max(8, rows() - 8))
        with _TLS_ERRORS_LOCK:
            tls_errors = list(_TLS_ERRORS)
        if tls_errors:
            print()
            print(rule("TLS HANDSHAKE FAILURES (%d) — no HTTP status received" % len(tls_errors),
                       W=UW(), lab=C_SSL))
            error_rows = [[r.get("host", ""), r.get("ip", ""), str(r.get("port", "")),
                           r.get("error", "TLS error")] for r in tls_errors[-300:]]
            error_lines = render_table([
                {"h": "Host", "max": 28, "prio": 1},
                {"h": "IP", "max": 15, "prio": 2},
                {"h": "Port", "max": 6, "prio": 3},
                {"h": "TLS error", "max": 34, "prio": 1},
            ], error_rows)
            for idx in range(2, len(error_lines)):
                error_lines[idx] = BOLD + C_SSL + strip_ansi(error_lines[idx]) + RST
            pager(error_lines, per_page=max(8, rows() - 8))
    pause("Press ENTER to return to the paused scan menu…")


class _TaskStats:
    """Per-target stats adapter: one and only one completion per work item."""
    def __init__(self, parent, item, index):
        self.parent = parent
        self.item = item
        self.index = index
        self.completed = False

    def bump(self, kind, line=None, provider=None, code=None):
        if self.completed:
            raise RuntimeError("scan worker reported the same target more than once")
        self.completed = True
        try:
            host = self.item[0] if isinstance(self.item, (tuple, list)) else self.item
            self.parent.record_target(host, self.index)
        except Exception:
            pass
        self.parent.bump(kind, line, provider, code)
        with self.parent.lock:
            self.parent.requests_completed += 1
        self.parent.mark_index_complete(self.index)

    def add_retries(self, count):
        self.parent.add_retries(count)

    def finish_error(self, message):
        if not self.completed:
            label = str(self.item).replace("\n", " ")[:72]
            self.bump("error", " %s✖%s %s — %s" % (C_ERROR, RST, label, message[:100]))

    def __getattr__(self, name):
        return getattr(self.parent, name)


def run_scan(targets_iter, total, worker_fn, title, subtitle="", threads=None, feed_n=None, extra_lines_fn=None,
            checkpoint_key=None, resume_skip=0, target_total=None, endpoints_per_target=1,
            checkpoint_extra=None, max_threads=None):
    """
    targets_iter : iterable of items
    worker_fn(item, stats) : does the work & calls stats.bump(...)

    Handles three kinds of interruption gracefully:
      • Ctrl+C          -> pause menu (resume / stop & save / stop & discard)
      • internet drop   -> auto-pauses itself, auto-resumes once back online
      • scan completes  -> normal return

    checkpoint_key, if given, saves a contiguous completed-attempt prefix.
    Out-of-order work is retried on resume; completed timeout/error attempts count
    as attempted so an early timeout cannot freeze progress at zero.
    """
    try:
        threads = int(threads or auto_threads(total))
    except (TypeError, ValueError):
        threads = auto_threads(total)
    threads = max(1, min(500, threads))
    if max_threads is not None:
        try:
            threads = min(threads, max(1, int(max_threads)))
        except (TypeError, ValueError):
            pass
    resume_skip = max(0, min(int(resume_skip or 0), max(0, total)))
    stats = ScanStats(
        total, title, threads, subtitle,
        target_total=target_total,
        endpoints_per_target=endpoints_per_target,
        resume_skip=resume_skip,
    )
    stats.done = resume_skip
    stats.prefix_done = resume_skip
    stats._last_done = resume_skip
    stats._rate_last_done = resume_skip
    stats._rate_last_time = time.monotonic()
    stats.current_rate = 0.0
    stats.history.clear()
    clear()
    hide_cursor()
    q_done = threading.Event()
    pause_evt = threading.Event()
    pause_evt.set()
    stop_evt = threading.Event()  # "really stop" — separate from a pause, which is meant to end
    watchdog_stop = threading.Event()
    auto_paused = threading.Event()  # distinguishes a watchdog pause from a manual one
    manual_paused = threading.Event()

    base_iter = iter(targets_iter)
    if resume_skip:
        base_iter = itertools.islice(base_iter, resume_skip, None)
    next_index = resume_skip

    def consume():
        # q_done MUST be set no matter what happens in here, or the render
        # loop above spins forever waiting for a signal that will never come
        # (e.g. if a worker raises something unusual, or submit() itself
        # fails) — so the whole body is wrapped in try/finally rather than
        # trusting every inner path to reach the final q_done.set() call.
        try:
            import concurrent.futures as cf
            ex = cf.ThreadPoolExecutor(max_workers=threads, thread_name_prefix="FinderX-Scan")
            futs = set()

            def run_item(index, item):
                task_stats = _TaskStats(stats, item, index)
                with stats.lock:
                    stats.active_workers += 1
                try:
                    try:
                        worker_fn(item, task_stats)
                    except Exception as e:
                        task_stats.finish_error("worker error: %s: %s" % (e.__class__.__name__, str(e)))
                    finally:
                        task_stats.finish_error("worker returned without recording a result")
                finally:
                    with stats.lock:
                        stats.active_workers = max(0, stats.active_workers - 1)

            def nxt():
                nonlocal next_index
                while not pause_evt.wait(timeout=0.2):
                    if stop_evt.is_set():
                        raise StopIteration
                if stop_evt.is_set():
                    raise StopIteration
                item = next(base_iter)
                index = next_index
                next_index += 1
                return index, item

            try:
                for _ in range(threads * 2):
                    index, item = nxt()
                    futs.add(ex.submit(run_item, index, item))
            except StopIteration:
                pass

            while futs:
                if stop_evt.is_set():
                    for future in list(futs):
                        if future.cancel():
                            futs.discard(future)
                    if not futs:
                        break
                done_set, pending = cf.wait(
                    futs, timeout=0.2, return_when="FIRST_COMPLETED"
                )
                futs = set(pending)
                for future in done_set:
                    try:
                        future.result()
                    except BaseException:
                        pass
                if stop_evt.is_set():
                    continue
                for _ in range(len(done_set)):
                    try:
                        index, item = nxt()
                        futs.add(ex.submit(run_item, index, item))
                    except StopIteration:
                        break
            ex.shutdown(wait=True, cancel_futures=True)
        except Exception:
            try:
                ex.shutdown(wait=False, cancel_futures=True)
            except Exception:
                pass
            raise

        finally:
            q_done.set()

    def watchdog():
        misses = 0
        offline_since = None

        def resume_if_needed():
            if auto_paused.is_set() and not manual_paused.is_set():
                auto_paused.clear()
                with stats.lock:
                    stats.paused = False
                    stats.pause_reason = ""
                pause_evt.set()

        while not watchdog_stop.is_set():
            if watchdog_stop.wait(WATCHDOG_INTERVAL):
                return
            if q_done.is_set():
                return
            if not CFG.get("auto_pause_offline", False):
                continue
            if manual_paused.is_set():
                continue

            # Critical rule: target timeouts do not participate in this
            # decision. Only independent network checks can pause the scan.
            alive = _net_alive(timeout=3.0)
            now = time.monotonic()

            if alive:
                misses = 0
                offline_since = None
                resume_if_needed()
                continue

            misses += 1
            if offline_since is None:
                offline_since = now

            # Very conservative: require both repeated failures and a long
            # continuous outage before touching the scan queue.
            if (
                misses >= WATCHDOG_FAILURES
                and offline_since is not None
                and now - offline_since >= WATCHDOG_OFFLINE_GRACE
                and not auto_paused.is_set()
                and not manual_paused.is_set()
            ):
                auto_paused.set()
                with stats.lock:
                    stats.paused = True
                    stats.pause_reason = "independent network checks failed for 120s"
                pause_evt.clear()

    threading.Thread(target=consume, daemon=True).start()
    threading.Thread(target=watchdog, daemon=True).start()

    interrupted = False
    saved_checkpoint = False
    last_plain_status = time.monotonic()
    last_plain_snapshot = None
    last_checkpoint_save = time.monotonic()
    last_checkpoint_done = -1
    checkpoint_interval = 10.0

    def render_frame(force=False):
        nonlocal last_plain_status, last_plain_snapshot
        extra = extra_lines_fn(stats) if extra_lines_fn else None
        if IS_TTY:
            full_redraw(render_dashboard(stats, extra, feed_n))
            return
        # In pipes/logs, a live multi-line redraw cannot be erased and would
        # flood the output. Emit a compact progress record at a low rate.
        now = time.monotonic()
        if force or now - last_plain_status >= 2.0:
            with stats.lock:
                done_now, hits_now = stats.done, stats.hits
            snapshot = (done_now, hits_now)
            if snapshot != last_plain_snapshot:
                print("Scan %s: %s/%s done, %s hit(s)" %
                      (title, fmt_num(done_now), fmt_num(total), fmt_num(hits_now)))
                last_plain_snapshot = snapshot
            last_plain_status = now

    try:
        while not q_done.is_set():
            render_frame()
            stats.snapshot_rate()
            # Save only the contiguous completed prefix. Out-of-order in-flight
            # work is retried after restart rather than accidentally skipped.
            now_checkpoint = time.monotonic()
            if checkpoint_key and now_checkpoint - last_checkpoint_save >= checkpoint_interval:
                with stats.lock:
                    checkpoint_done = int(stats.prefix_done)
                if checkpoint_done != last_checkpoint_done:
                    save_checkpoint(
                        checkpoint_key, checkpoint_done, total,
                        extra=dict({"title": str(title), "subtitle": str(subtitle)}, **(checkpoint_extra or {}))
                    )
                    last_checkpoint_done = checkpoint_done
                last_checkpoint_save = now_checkpoint
            time.sleep(0.30)
        render_frame(force=True)
    except KeyboardInterrupt:
        while True:
            manual_paused.set()
            stats.paused = True
            stats.pause_reason = "paused by you"
            pause_evt.clear()
            choice = _pause_menu(stats)
            if choice == "view":
                _show_live_hits(stats, title)
                continue
            elif choice == "resume":
                manual_paused.clear()
                auto_paused.clear()
                stats.paused = False
                stats.pause_reason = ""
                pause_evt.set()
                hide_cursor()
                try:
                    while not q_done.is_set():
                        render_frame()
                        stats.snapshot_rate()
                        time.sleep(0.30)
                    render_frame(force=True)
                    break
                except KeyboardInterrupt:
                    continue
            elif choice == "save":
                manual_paused.clear()
                interrupted = True
                if checkpoint_key:
                    saved_checkpoint = True
                break
            else:
                manual_paused.clear()
                interrupted = True
                if checkpoint_key:
                    clear_checkpoint(checkpoint_key)
                break
    finally:
        # Tell the worker-feeder it's done for good (not just paused) and
        # wake it up if it's currently blocked waiting on a pause, so the
        # executor can actually shut down instead of idling forever.
        stop_evt.set()
        pause_evt.set()
        watchdog_stop.set()
        # Finish already-submitted work before checkpointing or closing live
        # savers; otherwise late worker results could be lost or miscounted.
        q_done.wait()
        show_cursor()
    if saved_checkpoint:
        save_checkpoint(checkpoint_key, stats.prefix_done, total,
                        extra=dict({"title": str(title), "subtitle": str(subtitle)}, **(checkpoint_extra or {})))
        ok("Safe resume point saved at %s / %s — unfinished items will be retried." %
           (fmt_num(stats.prefix_done), fmt_num(total)))
    elif interrupted:
        warn("Scan stopped — showing partial results.")
    elif checkpoint_key:
        clear_checkpoint(checkpoint_key)
    return stats, interrupted


# ---- manual SNI-correct HTTPS probe ---------------------------------------------
def _decode_tls_certificate(der_bytes):
    """Decode a peer leaf certificate using the OpenSSL decoder bundled with CPython."""
    if not der_bytes:
        return {}
    pem = ssl.DER_cert_to_PEM_cert(der_bytes)
    path = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", suffix=".pem", delete=False) as fh:
            fh.write(pem)
            path = fh.name
        return ssl._ssl._test_decode_cert(path)
    except Exception:
        return {}
    finally:
        if path:
            try:
                os.unlink(path)
            except OSError:
                pass


def _tls_certificate_summary(cert):
    subject = dict(x[0] for x in cert.get("subject", ()) if x)
    issuer = dict(x[0] for x in cert.get("issuer", ()) if x)
    sans = [value for typ, value in cert.get("subjectAltName", ()) if typ == "DNS"]
    not_after = cert.get("notAfter", "")
    not_before = cert.get("notBefore", "")
    expired = False
    not_yet_valid = False
    try:
        now = time.time()
        expired = bool(not_after and now > ssl.cert_time_to_seconds(not_after))
        not_yet_valid = bool(not_before and now < ssl.cert_time_to_seconds(not_before))
    except Exception:
        pass
    return {
        "subject": subject.get("commonName", ""),
        "issuer": issuer.get("commonName", ""),
        "sans": sans[:20],
        "not_before": not_before,
        "not_after": not_after,
        "expired": expired,
        "not_yet_valid": not_yet_valid,
    }


def _raw_http_request(ip, port, scheme, sni_host, host_header, method="GET",
                      timeout=5.0, user_agent=None):
    """Connect to an exact IP, negotiate TLS with optional SNI, then read HTTP headers."""
    url_host = sni_host or ip
    if ":" in str(url_host) and is_ip(url_host):
        url_host = "[%s]" % url_host
    res = {
        "ok": False, "code": 0, "headers": {}, "elapsed_ms": 0.0,
        "location": "", "error": "", "ssl_error": False, "ip": ip,
        "url": "%s://%s:%d" % (scheme, url_host, port),
        "tls_handshake": False, "tls_version": "", "tls_cipher": "",
        "tcp_connected": False, "client_hello_sent": False,
        "server_hello_received": False, "certificate_received": False,
        "http_request_sent": False, "http_response_received": False,
        "transport_reset": False, "tls_alert": "",
        "cert_verified": None, "cert_status": "N/A", "certificate": {},
    }
    t0 = time.perf_counter()
    raw = sock = None
    phase = "tcp_connect"
    try:
        raw = socket.create_connection((ip, int(port)), timeout=timeout)
        res["tcp_connected"] = True
        raw.settimeout(timeout)

        if scheme == "https":
            phase = "tls_handshake"
            # A domain target MUST use that domain as SNI. An IP-only target
            # deliberately sends no SNI; the server will select its default vhost.
            server_name = sni_host if (sni_host and not is_ip(sni_host)) else None
            if server_name:
                # TLS SNI is a DNS hostname, never a URL/port. IDNA-normalize
                # international names and remove a terminal root dot.
                server_name = str(server_name).strip().rstrip(".")
                try:
                    server_name = server_name.encode("idna").decode("ascii").lower()
                except (UnicodeError, AttributeError):
                    res["error"] = "INVALID_SNI_HOSTNAME"
                    return res
                if not server_name or any(ch in server_name for ch in "/:@?#[]"):
                    res["error"] = "INVALID_SNI_HOSTNAME"
                    return res
            res["tls_sni"] = server_name or ""
            res["tls_identity_mode"] = "DOMAIN_SNI" if server_name else "IP_DEFAULT_VHOST_NO_SNI"
            verified_ctx = ssl.create_default_context()
            if not server_name:
                # Validate the certificate chain, but hostname validation is
                # inapplicable because no hostname was supplied by the target.
                verified_ctx.check_hostname = False
            try:
                try:
                    verified_ctx.set_alpn_protocols(["http/1.1"])
                except Exception:
                    pass
                # wrap_socket performs the TLS ClientHello/handshake.
                # Mark intent before entering the blocking handshake; only
                # server_hello_received/certificate_received are set after success.
                res["client_hello_sent"] = True
                sock = verified_ctx.wrap_socket(raw, server_hostname=server_name)
                raw = None
                if server_name:
                    res["cert_verified"] = True
                    res["cert_status"] = "VALID"
                else:
                    # Chain trust was checked by CERT_REQUIRED; hostname was not.
                    res["cert_verified"] = None
                    res["cert_status"] = "CHAIN_VALID_NAME_NOT_CHECKED"
            except ssl.SSLCertVerificationError as verify_error:
                # TLS can still be negotiated with an invalid/untrusted leaf.
                # Reconnect without verification for diagnostics, never to claim
                # that the certificate is valid.
                verify_code = getattr(verify_error, "verify_code", None)
                verify_text = str(verify_error).lower()
                if verify_code == 62 or "hostname mismatch" in verify_text or "ip address mismatch" in verify_text:
                    res["cert_status"] = "CERT_NAME_MISMATCH"
                elif verify_code == 10 or "expired" in verify_text:
                    res["cert_status"] = "CERT_EXPIRED"
                elif "not yet valid" in verify_text:
                    res["cert_status"] = "CERT_NOT_YET_VALID"
                else:
                    res["cert_status"] = "CERT_UNTRUSTED_OR_INVALID"
                res["cert_verified"] = False
                res["cert_error"] = str(verify_error)[:160]
                try:
                    raw.close()
                except Exception:
                    pass
                raw = socket.create_connection((ip, int(port)), timeout=timeout)
                res["tcp_connected"] = True
                raw.settimeout(timeout)
                unverified_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                unverified_ctx.check_hostname = False
                unverified_ctx.verify_mode = ssl.CERT_NONE
                try:
                    unverified_ctx.set_alpn_protocols(["http/1.1"])
                except Exception:
                    pass
                res["client_hello_sent"] = True
                sock = unverified_ctx.wrap_socket(raw, server_hostname=server_name)
                raw = None
            except ssl.SSLError as tls_error:
                detail = str(tls_error)
                reason = str(getattr(tls_error, "reason", "") or "").upper()
                # EOF/SYSCALL during negotiation commonly means the peer or
                # network reset the TCP stream; it is not proof of bad TLS.
                transport_markers = ("EOF", "SYSCALL", "UNEXPECTED_EOF", "CONNECTION_RESET")
                if any(token in reason or token in detail.upper() for token in transport_markers):
                    res["transport_reset"] = True
                    res["error"] = ("connection reset during TLS negotiation: %s" % detail)[:150]
                else:
                    res["ssl_error"] = True
                    res["tls_alert"] = reason or "TLS_NEGOTIATION_ERROR"
                    res["error"] = ("TLS handshake failed: %s" % detail)[:150]
                return res

            res["tls_handshake"] = True
            res["server_hello_received"] = True
            res["tls_version"] = sock.version() or "TLS"
            cipher = sock.cipher()
            res["tls_cipher"] = cipher[0] if cipher else ""
            peer_der = sock.getpeercert(binary_form=True)
            res["certificate_received"] = bool(peer_der)
            cert = sock.getpeercert() or {}
            if not cert and peer_der:
                cert = _decode_tls_certificate(peer_der)
            res["certificate"] = _tls_certificate_summary(cert)
            if res["certificate"].get("expired"):
                res["cert_status"] = "CERT_EXPIRED"
            elif res["certificate"].get("not_yet_valid"):
                res["cert_status"] = "CERT_NOT_YET_VALID"
            elif res["cert_verified"] is False:
                # Preserve the precise verification reason assigned above.
                res["cert_status"] = res.get("cert_status") or "CERT_UNTRUSTED_OR_INVALID"
            elif res["cert_verified"] is True:
                res["cert_status"] = "VALID"
            elif res.get("tls_identity_mode") == "IP_DEFAULT_VHOST_NO_SNI":
                res["cert_status"] = "CHAIN_VALID_NAME_NOT_CHECKED"
            else:
                res["cert_status"] = "UNVERIFIED"
        else:
            sock = raw
            raw = None

        phase = "http_write"
        sock.settimeout(timeout)
        request_host = host_header or sni_host or ip
        if ":" in str(request_host) and is_ip(request_host):
            request_host = "[%s]" % request_host
        request = (
            "%s / HTTP/1.1\r\nHost: %s\r\nUser-Agent: %s\r\n"
            "Accept: */*\r\nConnection: close\r\n\r\n"
        ) % (method, request_host, user_agent or CFG["user_agent"])
        sock.sendall(request.encode("ascii", "ignore"))
        res["http_request_sent"] = True

        phase = "http_read"
        buf = b""
        while b"\r\n\r\n" not in buf and len(buf) < 65536:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
        head = buf.split(b"\r\n\r\n", 1)[0]
        lines = head.decode("iso-8859-1", "ignore").split("\r\n")
        if lines and lines[0]:
            match = re.match(r"HTTP/\d\.\d\s+(\d{3})", lines[0])
            if match:
                res["code"] = int(match.group(1))
                headers = {}
                for line in lines[1:]:
                    if ":" in line:
                        key, value = line.split(":", 1)
                        headers[key.strip()] = value.strip()
                res["headers"] = headers
                res["location"] = next(
                    (value for key, value in headers.items() if key.lower() == "location"), ""
                )
                res["ok"] = True
                res["http_response_received"] = True
            elif not res["tls_handshake"]:
                res["error"] = "malformed HTTP response"
        elif not res["tls_handshake"]:
            res["error"] = "empty response"
        else:
            res["error"] = "TLS established; no HTTP response"
        return res
    except socket.timeout:
        if phase == "tcp_connect":
            res["error"] = "TCP_CONNECT_TIMEOUT"
        elif phase == "tls_handshake":
            res["error"] = "TLS_HANDSHAKE_TIMEOUT"
        elif phase == "http_write":
            res["error"] = "HTTP_WRITE_TIMEOUT"
        else:
            res["error"] = "HTTP_READ_TIMEOUT"
        return res
    except ConnectionRefusedError:
        res["error"] = "connection refused"
        return res
    except ssl.SSLError as exc:
        detail = str(exc)
        reason = str(getattr(exc, "reason", "") or "").upper()
        upper_detail = detail.upper()
        transport_markers = ("EOF", "SYSCALL", "UNEXPECTED_EOF", "CONNECTION_RESET",
                             "CONNECTION ABORTED", "BROKEN PIPE")
        if any(token in reason or token in upper_detail for token in transport_markers):
            res["transport_reset"] = True
            res["ssl_error"] = False
            res["error"] = ("CONNECTION_RESET_DURING_%s: %s" % (phase.upper(), detail))[:150]
        else:
            res["ssl_error"] = not res["tls_handshake"]
            if res["tls_handshake"]:
                res["error"] = ("TLS_RECORD_ERROR_DURING_%s: %s" % (phase.upper(), detail))[:150]
            else:
                res["error"] = ("TLS_HANDSHAKE_FAILED: %s" % detail)[:150]
        return res
    except OSError as exc:
        if getattr(exc, "errno", None) in (104, 54, 10054):
            res["transport_reset"] = True
            res["error"] = ("connection reset: %s" % exc)[:150]
        else:
            res["error"] = str(exc)[:150]
        return res
    except Exception as exc:
        res["error"] = str(exc)[:150]
        return res
    finally:
        res["elapsed_ms"] = (time.perf_counter() - t0) * 1000.0
        for connection in (sock, raw):
            try:
                if connection:
                    connection.close()
            except Exception:
                pass


# ---- WSS / UDP probes ---------------------------------------------------------------
def _probe_wss_endpoint(host, port, resolved_ip=None, timeout=None,
                        host_header=None, user_agent=None, tls=True):
    """Perform a minimal RFC6455 WebSocket handshake (TLS for WSS, plain TCP for WS)."""
    timeout = max(0.5, min(30.0, float(timeout or CFG.get("timeout", 5.0))))
    ip = resolved_ip or (host if is_ip(host) else resolve_v4(host))
    if not ip:
        return {"ok": False, "code": "NXDOMAIN", "error": "no A record",
                "elapsed_ms": 0.0, "protocol": "wss", "port": port,
                "headers": {}, "ip": ""}

    sni = host_header or (host if not is_ip(host) else None)
    hh = host_header or host
    key = base64.b64encode(os.urandom(16)).decode("ascii")
    request = (
        "GET / HTTP/1.1\r\n"
        "Host: %s\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        "Sec-WebSocket-Key: %s\r\n"
        "Sec-WebSocket-Version: 13\r\n"
        "User-Agent: %s\r\n"
        "Accept: */*\r\n\r\n"
    ) % (hh, key, user_agent or CFG.get("user_agent", UA_DEFAULT))

    raw = None
    sock = None
    t0 = time.perf_counter()
    result = {
        "ok": False, "code": 0, "headers": {}, "location": "",
        "error": "", "ssl_error": False, "ip": ip,
        "elapsed_ms": 0.0, "protocol": "wss" if tls else "ws", "port": port,
        "websocket": False,
    }
    try:
        raw = socket.create_connection((ip, int(port)), timeout=timeout)
        raw.settimeout(timeout)
        if tls:
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            sock = ctx.wrap_socket(raw, server_hostname=sni)
        else:
            sock = raw
        sock.sendall(request.encode("ascii", "ignore"))

        buf = b""
        while b"\r\n\r\n" not in buf and len(buf) < 65536:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk

        head = buf.split(b"\r\n\r\n", 1)[0]
        lines = head.decode("iso-8859-1", "ignore").split("\r\n")
        if not lines or not lines[0]:
            result["error"] = "empty response"
            return result

        m = re.match(r"HTTP/\d\.\d\s+(\d{3})", lines[0])
        if not m:
            result["error"] = "malformed response"
            return result
        result["code"] = int(m.group(1))
        hdrs = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                hdrs[k.strip()] = v.strip()
        result["headers"] = hdrs
        result["location"] = next((v for k, v in hdrs.items()
                                    if k.lower() == "location"), "")
        upgrade = hdrs.get("Upgrade", "").lower()
        connection = hdrs.get("Connection", "").lower()
        accept = hdrs.get("Sec-WebSocket-Accept", "")
        expected = base64.b64encode(
            hashlib.sha1((key + "258EAFA5-E914-47DA-95CA-C5AB0DC85B11").encode("ascii")).digest()
        ).decode("ascii")

        result["websocket"] = (
            result["code"] == 101 and
            upgrade == "websocket" and
            "upgrade" in connection and
            accept == expected
        )
        result["ok"] = True
        if result["websocket"]:
            result["state"] = "WSS OPEN"
        elif result["code"] == 426:
            result["state"] = "UPGRADE REQUIRED"
        else:
            result["state"] = "TLS HTTP RESPONSE"
        return result
    except ssl.SSLError as e:
        detail = str(e)
        reason = str(getattr(e, "reason", "") or "").upper()
        if any(x in reason or x in detail.upper() for x in ("EOF", "SYSCALL", "UNEXPECTED_EOF", "CONNECTION_RESET")):
            result["transport_reset"] = True
            result["error"] = "CONNECTION_RESET_DURING_TLS: %s" % detail[:70]
        else:
            result["ssl_error"] = True
            result["error"] = "TLS_HANDSHAKE_FAILED: %s" % detail[:70]
        return result
    except socket.timeout:
        result["error"] = "TLS_OR_HTTP_TIMEOUT"
        return result
    except ConnectionRefusedError:
        result["error"] = "connection refused"
        return result
    except OSError as e:
        result["error"] = str(e)[:90]
        return result
    finally:
        result["elapsed_ms"] = (time.perf_counter() - t0) * 1000.0
        try:
            (sock or raw).close()
        except Exception:
            pass


def _probe_udp_endpoint(host, port, resolved_ip=None, timeout=None):
    """
    Minimal UDP availability probe.

    REPLY means the target answered. REFUSED/UNREACHABLE means the local
    stack received a negative signal. NO-RESPONSE is intentionally not called
    OPEN because a UDP service may legitimately stay silent.
    """
    timeout = max(0.3, min(10.0, float(timeout or CFG.get("timeout", 5.0))))
    ip = resolved_ip or (host if is_ip(host) else resolve_v4(host))
    result = {
        "ok": False, "code": "NO-RESPONSE", "state": "NO-RESPONSE",
        "error": "", "elapsed_ms": 0.0, "protocol": "udp",
        "port": int(port), "ip": ip or "", "headers": {},
    }
    if not ip:
        result["code"] = result["state"] = "NO-DNS"
        result["error"] = "no A record"
        return result

    family = socket.AF_INET6 if ":" in str(ip) else socket.AF_INET
    address = (ip, int(port), 0, 0) if family == socket.AF_INET6 else (ip, int(port))
    sock = socket.socket(family, socket.SOCK_DGRAM)
    t0 = time.perf_counter()
    try:
        sock.settimeout(timeout)
        sock.connect(address)
        # Empty datagram is deliberately protocol-neutral. It avoids sending
        # application credentials/data and works as a generic reachability hint.
        sock.send(b"")
        try:
            data = sock.recv(4096)
            result["ok"] = True
            result["state"] = "REPLY"
            result["code"] = "REPLY"
            result["bytes"] = len(data)
        except socket.timeout:
            result["state"] = "NO-RESPONSE"
            result["code"] = "NO-RESPONSE"
        return result
    except ConnectionRefusedError:
        result["state"] = "UNREACHABLE"
        result["code"] = "UNREACHABLE"
        result["error"] = "ICMP port unreachable / connection refused"
        return result
    except OSError as e:
        msg = str(e)[:90]
        low = msg.lower()
        if "refused" in low or "unreachable" in low:
            result["state"] = "UNREACHABLE"
            result["code"] = "UNREACHABLE"
        else:
            result["state"] = "ERROR"
            result["code"] = "ERROR"
        result["error"] = msg
        return result
    finally:
        result["elapsed_ms"] = (time.perf_counter() - t0) * 1000.0
        sock.close()


# ---- the HTTP probe used by every scanner --------------------------------------------
def probe_endpoint(session, host, scheme, port, resolved_ip=None, method=None, follow_loc=True,
                   timeout=None, host_header=None, user_agent=None, retries=None):
    """Retry transient transport failures; HTTP responses (including 429) are final."""
    if retries is None:
        try:
            retries = max(0, min(3, int(CFG.get("retries", 1))))
        except (TypeError, ValueError):
            retries = 0
    else:
        try:
            retries = max(0, min(3, int(retries)))
        except (TypeError, ValueError):
            retries = 0
    try:
        base_timeout = float(timeout if timeout is not None else CFG.get("timeout", 5.0))
    except (TypeError, ValueError):
        base_timeout = 5.0
    base_timeout = max(0.5, min(60.0, base_timeout))
    result = None
    for attempt in range(retries + 1):
        # Keep retry latency bounded. Increasing each retry's timeout by 75%
        # made timeout-heavy CIDR sweeps crawl; retry with the same configured
        # timeout instead, preserving the retry without an expanding wait.
        attempt_timeout = base_timeout
        result = _probe_endpoint_once(session, host, scheme, port, resolved_ip, method,
                                      follow_loc, attempt_timeout, host_header, user_agent)
        result["attempts"] = attempt + 1
        if result.get("ok") or result.get("ssl_error") or result.get("transport_reset") or attempt >= retries:
            return result
        # Retry is permitted only after TCP connect succeeded (reachable port),
        # and only for explicit temporary service errors. Never retry reset,
        # timeout, DNS failure, refused port, TLS negotiation failure, or HTTP status.
        error_text = str(result.get("error", "")).lower()
        retryable = bool(result.get("tcp_connected")) and any(token in error_text for token in (
            "temporarily unavailable", "try again later", "service temporarily unavailable"
        ))
        if not retryable:
            return result
        time.sleep(min(0.15, 0.04 * (2 ** attempt)))
    return result


def _probe_endpoint_once(session, host, scheme, port, resolved_ip=None, method=None, follow_loc=True,
                         timeout=None, host_header=None, user_agent=None):
    """
    Performs one HTTP(S) request. Returns dict with:
    ok, code, headers, elapsed_ms, location, error, ssl_error, ip
    """
    hh = host_header or CFG.get("host_header")
    ip_literal = resolved_ip or (host if is_ip(host) else None)
    if scheme == "https":
        target_ip = ip_literal or resolve_v4(host)
        if not target_ip:
            return {"ok": False, "code": 0, "headers": {}, "elapsed_ms": 0,
                    "location": "", "error": "DNS resolution failed", "ssl_error": False,
                    "ip": "", "tls_handshake": False}
        if is_ip(host):
            tls_name = hh if (hh and not is_ip(hh)) else None
            http_host = hh or host
        else:
            tls_name = host
            http_host = hh or host
        return _raw_http_request(
            target_ip, port, scheme, tls_name or target_ip, http_host,
            method or CFG["method"],
            timeout if timeout is not None else CFG["timeout"], user_agent
        )
    if ip_literal and is_ip(ip_literal):
        # Pin every HTTP target (domain OR literal IP) to the exact address
        # resolved by _scan_worker. Keep the original domain in Host so shared
        # hosting/CDN virtual hosts are tested correctly. Raw sockets bypass
        # environment proxy settings and prevent a second DNS lookup.
        request_host = hh or (str(host) if not is_ip(host) else str(host))
        return _raw_http_request(ip_literal, port, scheme, request_host, request_host,
                                 method or CFG["method"],
                                 timeout if timeout is not None else CFG["timeout"], user_agent)
    url = build_url(host, scheme, port)
    hdrs = {"User-Agent": user_agent or CFG["user_agent"], "Accept": "*/*", "Connection": "close"}
    if hh:
        hdrs["Host"] = hh
    t0 = time.perf_counter()
    res = {
        "ok": False, "code": 0, "headers": {}, "elapsed_ms": 0,
        "location": "", "error": "", "ssl_error": False,
        "ip": resolved_ip, "url": url, "method": method or CFG["method"],
        "dns_ms": None, "connect_ms": None, "tls_ms": None,
        "ttfb_ms": None, "download_ms": None,
    }
    dns_start = time.perf_counter()
    if resolved_ip:
        res["dns_ms"] = 0.0
    else:
        try:
            socket.getaddrinfo(host, port, socket.AF_UNSPEC, socket.SOCK_STREAM)
            res["dns_ms"] = (time.perf_counter() - dns_start) * 1000.0
        except Exception:
            res["dns_ms"] = None
    try:
        request_start = time.perf_counter()
        r = session.request(
            method or CFG["method"], url, headers=hdrs,
            timeout=timeout if timeout is not None else CFG["timeout"],
            verify=False, allow_redirects=False, stream=True,
        )
        response_time = time.perf_counter()
        res["ok"] = True
        res["code"] = r.status_code
        res["headers"] = dict(r.headers)
        res["location"] = r.headers.get("Location", "")
        res["ttfb_ms"] = (response_time - request_start) * 1000.0

        # urllib3 exposes connection timing inconsistently across versions,
        # so only record it when the object provides a stable value.
        try:
            conn = getattr(getattr(r, "raw", None), "_connection", None)
            if conn is not None and getattr(conn, "sock", None) is not None:
                res["connect_ms"] = res["ttfb_ms"]
        except Exception:
            pass

        try:
            cl = r.headers.get("Content-Length")
            if cl is not None:
                res["content_length"] = int(cl)
        except Exception:
            pass
        finally:
            r.close()
    except requests.exceptions.SSLError:
        res["ssl_error"] = True
        res["error"] = "SSL handshake failed / mismatch"
    except requests.exceptions.ConnectTimeout:
        res["error"] = "connect timeout"
    except requests.exceptions.ReadTimeout:
        res["error"] = "read timeout"
    except requests.exceptions.ConnectionError as e:
        es = str(e)
        low = es.lower()
        if "ssl" in low or "certificate" in low or "handshake" in low:
            res["ssl_error"] = True
            res["error"] = "SSL/TLS error"
        elif "timeout" in low or "timed out" in low:
            res["error"] = "connect timeout" if "connect" in low else "read timeout"
        else:
            res["error"] = "connection refused/reset"
    except Exception as e:
        res["error"] = str(e)[:90]
    res["elapsed_ms"] = (time.perf_counter() - t0) * 1000.0
    if res.get("ttfb_ms") is not None:
        res["download_ms"] = max(
            0.0,
            res["elapsed_ms"] - float(res["ttfb_ms"])
        )
    return res


def classify(res, provider):
    """ok/hit/redirect/error/other classification against the configured rule set."""
    if res.get("ssl_error"):
        return "error", "TLS_HANDSHAKE_FAILED"
    if not res["ok"]:
        return "error", "ERR"
    code = res["code"]
    # 301 is a positive live response and counts as a hit (green).
    # 302 is recorded as a redirect only: it is not a found target by itself.
    # A followed redirect destination can be evaluated separately by its own
    # final HTTP/TLS result; the original 302 must remain a redirect.
    if code == 301:
        return "hit", code
    if code == 302:
        return "redirect", code
    if CFG["rules"] == "live":
        # "Any live response" mode: literally anything that answered counts.
        return "hit", code
    codes = rule_codes(provider)
    if code in REDIRECT_CODES and code not in codes:
        return "redirect", code
    if code in codes:
        return "hit", code
    return "other", code

# ──────────────────────────────────────────────────────────────────────────────
#  11.  TOOL — NETWORK SCANNER  (IP / CIDR / range / wildcard / file / provider)
# ──────────────────────────────────────────────────────────────────────────────
_DNS_SCAN_SCHEMES = ("dns", "doh", "dot")
_DNS_SCAN_TRANSPORT = {"dns": "udp", "doh": "doh", "dot": "dot"}
_DNS_SCAN_PORT = {"dns": 53, "doh": 443, "dot": 853}


def _scan_worker_dns(host, scheme, stats, live=None):
    """Scanner DNS check: domains -> A/AAAA answers, IPs -> PTR hostname.

    Runs over UDP DNS (scheme dns), DoH (doh) or DoT (dot) using the connected
    resolver for UDP and the configured public resolvers for DoH/DoT. A reply
    with answer values is a hit; NXDOMAIN / empty answers / other rcodes are
    recorded as distinct non-hit states, never merged into a generic failure.
    """
    transport = _DNS_SCAN_TRANSPORT[scheme]
    port = _DNS_SCAN_PORT[scheme]
    timeout = CFG.get("timeout", 5.0)
    host_is_ip = is_ip(host)
    if host_is_ip and scheme == "dns":
        # The target itself is the server under test: any DNS reply on its
        # UDP/53 means an active DNS server (same idea as Resolver Pro's
        # custom-resolver check), not a PTR lookup via another resolver.
        res = _dns_server_probe(host, timeout=min(float(timeout), 2.5))
        provider = RANGES.lookup(host)
        ms = res.get("ms")
        ms_r = round(ms, 1) if isinstance(ms, (int, float)) else None
        if "error" in res:
            err = str(res["error"]).lower()
            code = "DNS_TIMEOUT" if ("timeout" in err or "timed out" in err) else "DNS_ERROR"
            stats.bump("error", scan_feed_line(scheme, host, code.replace("_", " "), C_DEAD,
                                               port=53), provider, code)
            return
        status = res.get("status", "NOERROR")
        values = list(res.get("values") or [])
        label = values[0] if values else ("ACTIVE " + status)
        if ms:
            label += " %.0f ms" % ms
        row = {
            "host": host, "ip": host, "scheme": scheme, "port": port,
            "code": "DNS_ACTIVE", "state": status,
            "provider": prov_name(provider) if provider else "",
            "ip_provider": prov_name(provider) if provider else "",
            "cdn": "", "server": "; ".join(values[:6]),
            "dns_resolver": host,
            "elapsed_ms": ms_r,
        }
        with _HITS_LOCK:
            _HITS.append(row)
        stats.bump("hit", scan_feed_line(scheme, host, label, GR,
                                         prov_tag(provider) if provider else "",
                                         port=53), provider, "DNS_ACTIVE")
        if live:
            live.write_record(row, "%s://%s [%s]" % (scheme, host, "DNS_ACTIVE"))
        return
    if host_is_ip:
        try:
            qname, qtype = _ptr_name(host), "PTR"
        except ValueError:
            stats.bump("error", scan_feed_line(scheme, host, "BAD IP", C_DEAD), None, "DNS_BAD_IP")
            return
    else:
        qname, qtype = clean_host(host), "A"
    res = dns_test_query(qname, qtype, transport, timeout=timeout)
    values = list(res.get("values") or [])
    if not host_is_ip and res.get("status") == "NOERROR" and "error" not in res:
        res6 = dns_test_query(qname, "AAAA", transport, timeout=timeout)
        values += [v for v in (res6.get("values") or []) if v not in values]
    ip = host if host_is_ip else (values[0] if values else "")
    provider = RANGES.lookup(ip) if ip else None
    ms = res.get("ms")
    ms_r = round(ms, 1) if isinstance(ms, (int, float)) else None
    feed_port = port if scheme == "dns" else None
    if "error" in res:
        err = str(res["error"]).lower()
        code = "DNS_TIMEOUT" if ("timeout" in err or "timed out" in err) else "DNS_ERROR"
        stats.bump("error", scan_feed_line(scheme, host, code.replace("_", " "), C_DEAD,
                                           port=feed_port), provider, code)
        return
    status = res.get("status", "NOERROR")
    if values:
        code = "PTR" if qtype == "PTR" else "DNS_RESOLVED"
        shown = values[0] if qtype == "PTR" else ", ".join(values[:3])
        label = shown + ((" %.0f ms" % ms) if ms else "")
        row = {
            "host": host, "ip": ip or "", "scheme": scheme, "port": port,
            "code": code, "state": status,
            "provider": prov_name(provider) if provider else "",
            "ip_provider": prov_name(provider) if provider else "",
            "cdn": "", "server": "; ".join(values[:6]),
            "dns_resolver": res.get("resolver", ""),
            "elapsed_ms": ms_r,
        }
        with _HITS_LOCK:
            _HITS.append(row)
        stats.bump("hit", scan_feed_line(scheme, host, label, GR,
                                         prov_tag(provider) if provider else "",
                                         port=feed_port), provider, code)
        if live:
            live.write_record(row, "%s://%s [%s]" % (scheme, host, code))
    elif status == "NXDOMAIN":
        stats.bump("other", scan_feed_line(scheme, host, "NXDOMAIN", YL, port=feed_port),
                   provider, "DNS_NXDOMAIN")
    elif status == "NOERROR":
        code = "PTR_MISSING" if qtype == "PTR" else "DNS_NO_ANSWER"
        stats.bump("other", scan_feed_line(scheme, host, code.replace("_", " "), YL,
                                           port=feed_port), provider, code)
    else:
        code = "DNS_" + status
        stats.bump("other", scan_feed_line(scheme, host, status, YL, port=feed_port),
                   provider, code)


def _scan_worker(item, stats, session, is_domain_mode, live=None, host_header=None):
    host, scheme, port = item
    if scheme in _DNS_SCAN_SCHEMES:
        _scan_worker_dns(host, scheme, stats, live)
        return
    ip = None
    if is_domain_mode:
        if is_ip(host):
            ip = host
        else:
            ip = resolve_v4(host)
            if ip is None:
                # A failed A lookup is not necessarily NXDOMAIN (SERVFAIL,
                # timeout, blocked resolver, or AAAA-only host are possible).
                line = scan_feed_line(scheme, host, "DNS unresolved", C_DEAD, port=port)
                stats.bump("error", line, code="DNS_UNRESOLVED")
                return
    else:
        ip = host

    provider = RANGES.lookup(ip)

    # ICMP ping is independent from TCP/UDP port checks.
    if scheme == "ping":
        res = _ping_host(ip or host, timeout=CFG.get("timeout", 3.0))
        state = res.get("state", "NO_REPLY")
        if state == "REPLY":
            latency = res.get("elapsed_ms")
            label = "REPLY" + ((" %.1f ms" % latency) if latency is not None else "")
            row = {
                "host": host, "ip": ip or "", "scheme": "ping", "port": None,
                "code": "ICMP_REPLY", "state": state,
                "provider": prov_name(provider) if provider else "",
                "ip_provider": prov_name(provider) if provider else "",
                "cdn": "", "server": "",
                "elapsed_ms": round(latency, 1) if latency is not None else None,
            }
            with _HITS_LOCK:
                _HITS.append(row)
            stats.bump("hit", scan_feed_line("ping", host, label, GR,
                                             prov_tag(provider) if provider else ""), provider, "ICMP_REPLY")
            if live:
                live.write_record(row, "ping://%s [ICMP_REPLY]" % host)
        elif state == "UNAVAILABLE":
            stats.bump("error", scan_feed_line("ping", host, "UNAVAILABLE", C_DEAD),
                       provider, "PING_UNAVAILABLE")
        else:
            stats.bump("error", scan_feed_line("ping", host, "NO_REPLY", C_DEAD),
                       provider, "PING_NO_REPLY")
        return

    # UDP is not an HTTP status scan. Keep its state explicit.
    if scheme == "udp":
        res = _probe_udp_endpoint(host, port, resolved_ip=ip)
        state = res.get("state", "ERROR")
        if state == "REPLY":
            col = GR
            stats.bump("hit", scan_feed_line("udp", host, "REPLY", col, port=port), provider, "REPLY")
            row = {
                "host": host, "ip": ip or "", "scheme": "udp", "port": port,
                "code": "REPLY", "state": state, "provider": prov_name(provider) if provider else "",
                "elapsed_ms": round(res.get("elapsed_ms", 0), 1),
            }
            with _HITS_LOCK:
                _HITS.append(row)
            if live:
                live.write_record(row, "udp://%s:%s [%s]" % (host, port, state))
        elif state == "UNREACHABLE":
            stats.bump("error", scan_feed_line("udp", host, state, C_DEAD, port=port), provider, state)
        else:
            stats.note_other_sample(state, host, ip)
            stats.bump("other", scan_feed_line("udp", host, state, YL, port=port), provider, state)
        return

    # Domains always use their own hostname as SNI. Literal IPs are tested
    # without guessed SNI; only an explicit per-scan override can supply one.
    explicit_host = host_header if is_ip(host) else None
    if scheme in ("wss", "ws"):
        res = _probe_wss_endpoint(
            host, port, resolved_ip=ip, timeout=CFG.get("timeout", 5.0),
            host_header=explicit_host, tls=(scheme == "wss")
        )
    else:
        res = probe_endpoint(
            session, host, scheme, port, resolved_ip=ip,
            host_header=explicit_host
        )
        stats.add_retries(max(0, int(res.get("attempts", 1)) - 1))
    if scheme == "https":
        if res.get("ok"):
            # Preserve the real HTTP status (301/302/403/200...) after TLS.
            kind, code = classify(res, provider)
        elif res.get("tls_handshake"):
            # TLS is proven, but no HTTP status arrived. Do not fabricate 200
            # or count a bare handshake as a website hit.
            kind, code = "other", "TLS_HANDSHAKED_NO_HTTP"
        else:
            kind, code = "error", (res.get("error") or "TLS/transport error")
    elif scheme in ("wss", "ws"):
        if res.get("websocket"):
            kind, code = "hit", 101
        elif res.get("ok"):
            # A 301/302 from a WebSocket endpoint is still an HTTP redirect,
            # not an unmatched/OTHER response and never a successful upgrade.
            kind, code = classify(res, provider)
        else:
            kind, code = "error", (res.get("error") or "TLS/transport error")
    else:
        kind, code = classify(res, provider)
    cdn_info = detect_cdn(res.get("headers", {}), ip, host=host) if res.get("ok") else {"cdn": None, "label": ""}

    display_provider = provider
    ptag = prov_tag(display_provider) if display_provider else ""
    col = kind_color(kind, code)
    # A completed TLS handshake is positive transport evidence. Keep the full
    # HTTPS feed row green even when the server closes before returning HTTP.
    if scheme == "https" and res.get("tls_handshake"):
        col = GR
    loc = res.get("location", "")
    line = scan_feed_line(scheme, host, code, col, ptag, loc, port)

    row = {
        "host": host, "ip": ip or "", "scheme": scheme, "port": port,
        "code": code,
        "provider": prov_name(display_provider) if display_provider else "",
        "ip_provider": prov_name(provider) if provider else "",
        "location": res.get("location", ""),
        "elapsed_ms": round(res.get("elapsed_ms", 0), 1),
        "host_mode": ("IP Host header (default vhost)" if is_ip(host) and not explicit_host
                      else ("Explicit Host override" if is_ip(host) else "Domain Host header")),
        "tls_sni": res.get("tls_sni", ""),
        "tls_identity_mode": res.get("tls_identity_mode", "N/A"),
        "sni_mode": ("DOMAIN_SNI" if (scheme == "https" and not is_ip(host)) else
                     ("IP_NO_SNI_DEFAULT_VHOST" if scheme == "https" else "NOT_APPLICABLE")),
    }
    if scheme == "https":
        row.update({
            "tls_state": "HANDSHAKED" if res.get("tls_handshake") else
                         ("RESET_DURING_TLS" if res.get("transport_reset") else
                          ("TLS_FAILED" if res.get("ssl_error") else "NOT_ESTABLISHED")),
            "tls_version": res.get("tls_version", ""),
            "tls_cipher": res.get("tls_cipher", ""),
            "cert_status": res.get("cert_status", "NOT_RECEIVED"),
            "cert_verified": res.get("cert_verified"),
            "client_hello_sent": res.get("client_hello_sent", False),
            "server_hello_received": res.get("server_hello_received", False),
            "certificate_received": res.get("certificate_received", False),
            "http_request_sent": res.get("http_request_sent", False),
            "http_response_received": res.get("http_response_received", False),
            "tls_alert": res.get("tls_alert", ""),
        })
    if res.get("tls_handshake"):
        cert_info = res.get("certificate") or {}
        row.update({
            "tls_state": "HANDSHAKED",
            "tls_version": res.get("tls_version", ""),
            "tls_cipher": res.get("tls_cipher", ""),
            "cert_status": res.get("cert_status", "UNVERIFIED"),
            "cert_verified": res.get("cert_verified"),
            "cert_subject": cert_info.get("subject", ""),
            "cert_issuer": cert_info.get("issuer", ""),
            "cert_not_after": cert_info.get("not_after", ""),
            "cert_sans": cert_info.get("sans", []),
            "http_code": res.get("code", 0),
        })

    row["cdn"] = cdn_info.get("cdn") or ""
    row["cdn_evidence"] = cdn_info.get("evidence", [])
    row["server"] = cdn_info.get("server", "")
    if kind == "hit":
        with _HITS_LOCK:
            _HITS.append(row)
        stats.bump("hit", line, display_provider, code)
        if live:
            live.write_record(row, "%s://%s:%s [%s] %s%s" % (
                scheme, host, port, code,
                ("-> " + res["location"]) if res.get("location") else "",
                (" {CDN:%s}" % cdn_info["cdn"]) if cdn_info.get("cdn") else ""))
    elif kind == "redirect":
        stats.note_redirect_target(res.get("location", ""))
        stats.bump("redirect", line, display_provider, code)
    elif kind == "error":
        error_label = res.get("error") or "transport error"
        if res.get("ssl_error"):
            error_label = "TLS negotiation failed · no HTTP status (%s)" % error_label
            tls_error_row = {
                "host": host, "ip": ip or "", "scheme": scheme, "port": port,
                "code": "TLS_ERROR", "error": res.get("error", ""),
                "provider": prov_name(display_provider) if display_provider else "",
                "cdn": cdn_info.get("label", ""),
            }
            with _TLS_ERRORS_LOCK:
                _TLS_ERRORS.append(tls_error_row)
        err_line = scan_feed_line(
            scheme, host, error_label, C_SSL if res.get("ssl_error") else C_DEAD,
            ptag, port=port
        )
        stats.bump("error", err_line, display_provider, res.get("error") or "SSL error")
    else:
        stats.note_other_sample(code, host, ip)
        stats.bump("other", line, display_provider, code)


_HITS = []
_HITS_LOCK = threading.Lock()
_TLS_ERRORS = []
_TLS_ERRORS_LOCK = threading.Lock()


def ask_host_header_override():
    """
    Offers a per-scan reverse-host override: present a real domain as the TLS
    SNI / HTTP Host while still connecting to each scanned IP directly.
    Without this, HTTPS probes of raw CDN IPs commonly fail with a
    certificate-mismatch error (the bare IP isn't a valid SNI for most edge
    servers) even on IPs that would answer perfectly for the right domain —
    which is also why this can look like "random IPs keep timing out/erroring".
    """
    note("Tip: probing raw IPs over HTTPS with no Host/SNI set often causes a cert-")
    note("mismatch error even on working edges. Set your target domain below to fix that.")
    if confirm("Set a reverse-host (target domain) for this scan?", default=False):
        d = clean_host(ask("Domain to present as Host / SNI", "(e.g. example.com)"))
        return d or None
    return None


def _maybe_resume(checkpoint_key, total):
    """Returns resume_skip (0 if not resuming / no checkpoint)."""
    if not checkpoint_key:
        return 0
    ck = load_checkpoint(checkpoint_key)
    if not ck or "done" not in ck:
        return 0
    if int(ck.get("total", -1)) != int(total):
        warn("A saved checkpoint exists, but this scan now has a different request count (%s saved vs %s current)." %
             (fmt_num(ck.get("total", 0)), fmt_num(total)))
        warn("FinderX will start from the beginning rather than risk skipping targets. Keep the original scan settings to resume it.")
        return 0
    if ck.get("version") not in (2, 3):
        warn("This checkpoint is from an older version and may not identify completed targets safely.")
        warn("Restarting from the beginning to avoid skipping any target.")
        clear_checkpoint(checkpoint_key)
        return 0
    try:
        done = max(0, min(int(ck.get("done", 0)), total))
    except (TypeError, ValueError):
        warn("Saved checkpoint is malformed; restarting from the beginning to avoid skipping targets.")
        clear_checkpoint(checkpoint_key)
        return 0
    if confirm("A safe checkpoint exists for this scan (%s / %s completed prefix, saved %s). Resume?" %
              (fmt_num(done), fmt_num(total), ck.get("time", "")), default=True):
        note("Resuming from the contiguous completed prefix; remaining/out-of-order items may be rechecked.")
        return done
    clear_checkpoint(checkpoint_key)
    return 0


def _run_generic_scan(target_set, endpoints, title, subtitle, is_domain_mode, host_header=None, checkpoint_key=None, large_confirmed=False):
    global _HITS
    total = target_set.count * len(endpoints)
    if total == 0:
        warn("Nothing to scan.")
        pause()
        return
    if total > 2_000_000 and not large_confirmed:
        if not confirm("Large scan: %s endpoint checks. Continue?" % fmt_num(total)):
            return

    resume_skip = _maybe_resume(checkpoint_key, total)
    if resume_skip == 0:
        _HITS = []
        with _TLS_ERRORS_LOCK:
            _TLS_ERRORS.clear()
    sessions = ThreadLocalSessions(pool=1)

    live = None
    if CFG.get("live_save", True):
        p = result_path("live", title, "txt")
        live = LiveSaver(str(p), header="# FinderX live hits — %s — started %s" %
                        (title, time.strftime("%Y-%m-%d %H:%M:%S")))
        note("Live-saving every hit immediately → %s and %s" % (p.name, live.jsonl_path.name))

    def gen():
        for host in target_set:
            for scheme, port in endpoints:
                yield (host, scheme, port)

    try:
        resume_spec = {
            "targets": _serialize_target_set(target_set),
            "endpoints": [[str(scheme), int(port)] for scheme, port in endpoints],
            "is_domain_mode": bool(is_domain_mode),
            "host_header": host_header,
        }
        checkpoint_extra = {"resume_spec": resume_spec}
        stats, interrupted = run_scan(
            gen(), total,
            lambda itm, st: _scan_worker(itm, st, sessions.get(), is_domain_mode, live, host_header),
            title, subtitle, checkpoint_key=checkpoint_key, resume_skip=resume_skip,
            target_total=target_set.count, endpoints_per_target=len(endpoints),
            checkpoint_extra=checkpoint_extra,
            max_threads=(None if int(CFG.get("threads") or 0) > 0 else 100))
    finally:
        sessions.close()
    live_status = None
    if live:
        live_status = (live.count, live.path.name, live.jsonl_path.name, live.error)
        live.close()
    _show_scan_summary(stats, title)
    if live_status:
        note("%d hit(s) autosaved → %s and %s" % live_status[:3])
        if live_status[3]:
            warn("Autosave error: %s" % live_status[3])


def _print_infra_summary(items):
    """Compact grouped CDN/server/provider summary; every hit remains in exports."""
    groups = {}
    for hit in items:
        key = (
            str(hit.get("cdn") or "Not Found"),
            str(hit.get("server") or "Not Disclosed"),
            str(hit.get("provider") or "Unknown"),
        )
        entry = groups.setdefault(key, {"count": 0, "hosts": []})
        entry["count"] += 1
        host = str(hit.get("host") or hit.get("ip") or "—")
        if len(entry["hosts"]) < 3 and host not in entry["hosts"]:
            entry["hosts"].append(host)
    if not groups:
        return
    print("   " + BOLD + CY + "INFRASTRUCTURE SUMMARY" + RST)
    rows = []
    for (cdn, server, provider), data in sorted(
            groups.items(), key=lambda item: (-item[1]["count"], item[0])):
        rows.append([
            str(data["count"]),
            cdn,
            server,
            provider,
            ", ".join(data["hosts"]),
        ])
    columns = [
        {"h": "Qty", "max": 6, "prio": 1, "align": "r"},
        {"h": "CDN", "max": 24, "prio": 1},
        {"h": "Server", "max": 28, "prio": 1},
        {"h": "Provider", "max": 24, "prio": 2},
        {"h": "Sample hosts (max 3)", "max": 42, "prio": 3},
    ]
    for line in render_table(columns, rows):
        print("   " + BOLD + line + RST)


def _show_scan_summary(stats, title):
    clear()
    mini_header(title, "scan summary")
    print()
    elapsed = time.time() - stats.start
    pending = max(0, stats.total - stats.done)
    for l in box([
        kv("Targets processed", fmt_num(min(stats.targets_processed, stats.target_total)) +
           " / " + fmt_num(stats.target_total)),
        kv("Requests completed", fmt_num(stats.done) + " / " + fmt_num(stats.total)),
        kv("Pending requests", fmt_num(pending)),
        kv("Retries (this run)", fmt_num(stats.retries)),
        kv("Duration", fmt_dur(elapsed)),
        kv("Hits", "%s%s%s" % (C_HIT, fmt_num(stats.hits), RST)),
        kv("Redirects", "%s%s%s" % (C_REDIRECT, fmt_num(stats.redirects), RST)),
        kv("Errors", "%s%s%s" % (C_ERROR, fmt_num(stats.errors), RST)),
        kv("Other (live, unmatched)", "%s%s%s" % (C_OTHER, fmt_num(stats.other), RST)),
    ], title="Overview", color=CY):
        print(l)

    if stats.redirects >= 20 and stats.redirect_targets:
        top_host, top_n = stats.redirect_targets.most_common(1)[0]
        share = top_n / max(1, stats.redirects)
        if share >= 0.6:
            print()
            for l in box([
                "%s%d%%%s of all redirects (%s of %s) point to the SAME host:" %
                (YL, int(share * 100), RST, fmt_num(top_n), fmt_num(stats.redirects)),
                "  %s%s%s" % (WH, top_host, RST),
                "This usually means your network/ISP is intercepting the requests",
                "(a filter/DPI box), not that these hosts really redirect there.",
                "Try a different network or a VPN for more meaningful results.",
            ], title="Possible network interception", color=YL):
                print(l)

    # Protocol-specific availability summary.
    proto_rows = []
    for h in _HITS:
        if h.get("scheme") in ("wss", "udp", "dns", "doh", "dot"):
            proto_rows.append([
                h.get("scheme", "").upper(), h.get("host", ""),
                str(h.get("port", "")), str(h.get("code", "")),
                str(h.get("elapsed_ms", "—")), h.get("provider", "") or "—",
            ])
    if proto_rows:
        print()
        print(rule("WSS / UDP / DNS RESPONDING", W=UW(), lab=GR))
        proto_lines = render_table([
            {"h":"Proto","max":7,"prio":1},
            {"h":"Host","max":32,"prio":1},
            {"h":"Port","max":7,"prio":1,"align":"r"},
            {"h":"State","max":16,"prio":1},
            {"h":"ms","max":8,"prio":2,"align":"r"},
            {"h":"Provider","max":16,"prio":3},
        ], proto_rows[:300])
        for l in paint_table_rows(proto_lines, [C_HIT] * min(300, len(proto_rows))):
            print(l)

    if stats.by_code:
        print()
        rows_ = [[c, str(n)] for c, n in stats.by_code.most_common(20)]
        for l in render_table([{"h": "Code", "max": 24, "color": _code_color},
                              {"h": "Count", "max": 8, "align": "r"}], rows_):
            print(l)

    ok_hits = [h for h in _HITS if str(h["code"]) == "200"]
    other_hits = [h for h in _HITS if str(h["code"]) != "200"]

    if ok_hits:
        print()
        print(rule("200 OK — live & working (%d)" % len(ok_hits), W=UW(), lab=C_HIT))
        rows_ = [[h["scheme"].upper(), h["host"], h.get("ip", "")]
                 for h in ok_hits[:300]]
        ok_lines = render_table([
            {"h": "Proto", "max": 6, "prio": 1},
            {"h": "Host", "max": 34, "prio": 1},
            {"h": "IP", "max": 15, "prio": 1},
        ], rows_)
        for l in paint_table_rows(ok_lines, [C_HIT] * len(rows_)):
            print(l)
        _print_infra_summary(ok_hits)
        if len(ok_hits) > 300:
            note("… %d more in the exported file." % (len(ok_hits) - 300))

    if other_hits:
        print()
        print(rule("other matched codes — with IP · provider (%d)" % len(other_hits), W=UW(), lab=YL))
        rows_ = [[h["scheme"].upper(), h["host"], h.get("ip", ""), str(h["code"])]
                 for h in other_hits[:300]]
        other_lines = render_table([
            {"h": "Proto", "max": 6, "prio": 1},
            {"h": "Host", "max": 30, "prio": 1},
            {"h": "IP", "max": 15, "prio": 1},
            {"h": "Code", "max": 8, "prio": 1, "color": _code_color},
        ], rows_)
        other_colors = [
            C_302 if str(h.get("code", "")).strip().upper() in ("302", "302 FOUND") else C_HIT
            for h in other_hits[:300]
        ]
        for l in paint_table_rows(other_lines, other_colors):
            print(l)
        _print_infra_summary(other_hits)
        if len(other_hits) > 300:
            note("… %d more in the exported file." % (len(other_hits) - 300))

    tls_successes = [h for h in _HITS if h.get("tls_state") == "HANDSHAKED"]
    if tls_successes:
        print()
        print(rule("TLS HANDSHAKED (%d)" % len(tls_successes), W=UW(), lab=CY))
        tls_rows = [[h.get("host", ""), h.get("ip", ""), h.get("tls_version", ""),
                     h.get("cert_status", "—"), str(h.get("http_code", "—"))]
                    for h in tls_successes[:300]]
        tls_lines = render_table([
            {"h": "Host", "max": 27, "prio": 1},
            {"h": "IP", "max": 15, "prio": 2},
            {"h": "TLS", "max": 12, "prio": 1},
            {"h": "Cert", "max": 12, "prio": 2},
            {"h": "HTTP", "max": 6, "prio": 3},
        ], tls_rows)
        for line in paint_table_rows(tls_lines, [C_HIT] * len(tls_rows)):
            print(line)
        if len(tls_successes) > 300:
            note("… %d more TLS handshakes are included in the export." % (len(tls_successes) - 300))

    with _TLS_ERRORS_LOCK:
        tls_failures = list(_TLS_ERRORS)
    if tls_failures:
        print()
        print(rule("TLS HANDSHAKE FAILURES (%d) — no HTTP status" % len(tls_failures),
                   W=UW(), lab=C_SSL))
        tls_error_rows = [[r.get("host", ""), r.get("ip", ""), str(r.get("port", "")),
                           r.get("error", "TLS error")] for r in tls_failures[:300]]
        tls_error_lines = render_table([
            {"h": "Host", "max": 27, "prio": 1},
            {"h": "IP", "max": 15, "prio": 2},
            {"h": "Port", "max": 6, "prio": 3},
            {"h": "TLS error", "max": 30, "prio": 1},
        ], tls_error_rows)
        for line in paint_table_rows(tls_error_lines, [C_SSL] * len(tls_error_rows)):
            print(line)
        if len(tls_failures) > 300:
            note("… %d more TLS failures are included in the error log." % (len(tls_failures) - 300))

    if stats.other_samples:
        print()
        print(rule("other live responses (not in your match rules)", W=UW(), lab=C_OTHER))
        note("These hosts responded, but their code isn't in the active rule set — add it in")
        note("Settings → rule set → custom codes if you want it counted as a match too.")
        items = sorted(stats.other_samples.items(), key=lambda kv: -stats.by_code.get(kv[0], 0))[:12]
        rows_ = [[c, str(stats.by_code.get(c, 0)), ", ".join(samples[:3])] for c, samples in items]
        other_live_lines = render_table([{"h": "Code", "max": 24, "color": _code_color}, {"h": "Count", "max": 7, "align": "r"},
                                         {"h": "Sample hosts", "max": 50}], rows_)
        for l in paint_table_rows(other_live_lines, [C_OTHER] * len(rows_)):
            print(l)

    if not _HITS:
        print()
        warn("No targets matched the active rule set (" + CFG["rules"] + ").")
    else:
        print()
        if confirm("Export all %d matched target(s)?" % len(_HITS), default=True):
            export_name = ask("Export filename (without extension; blank = automatic)", "finderx_results").strip()
            export_fields = [
                "scheme", "host", "ip", "port", "code", "http_code", "tls_state",
                "tls_version", "tls_cipher", "cert_status", "cert_subject",
                "cert_issuer", "cert_not_after", "host_mode", "server", "cdn",
                "provider", "ip_provider", "location", "dns_resolver", "elapsed_ms",
            ]
            paths = export_rows(_HITS, export_fields, title, "scan",
                                custom_name=export_name or None)
            with _TLS_ERRORS_LOCK:
                tls_error_export = list(_TLS_ERRORS)
            if tls_error_export:
                error_fields = ["scheme", "host", "ip", "port", "code", "error", "provider", "cdn"]
                error_paths = export_rows(
                    tls_error_export, error_fields, title, "tls_errors",
                    custom_name=(export_name + "_tls_errors") if export_name else None
                )
                note("TLS error details saved separately: %s" % ", ".join(p.name for p in error_paths))
            write_legacy(["%s://%s:%s - %s [%s]" % (h["scheme"], h["host"], h["port"], h["code"],
                                                   h.get("cdn", h.get("provider", ""))) for h in _HITS],
                        LEGACY_HITS)
            for p in paths:
                ok("Saved → %s" % p)
    pause()


def tool_scan_single():
    mini_header("Scan Single IP / Host / CIDR")
    note("Accepts: 1.2.3.4 · 1.2.3.0/24 · 1.2.3.1-1.2.3.50 · domain.com")
    raw = ask("Target")
    host = raw.strip()
    is_dom = False
    if "/" not in host and "-" not in host and not is_ipv4(clean_host(host)):
        h = clean_host(host)
        if is_domain(h):
            is_dom = True
            host = h
    if not is_dom and is_ipv4(host) and "/" not in host:
        c = choose("Single IP detected — expand to a block?", [
            ("1", "Just this IP", "1 host"),
            ("2", "/24", "254 hosts"),
            ("3", "/22", "1022 hosts"),
            ("4", "/20", "4094 hosts"),
            ("5", "/16", "~65k hosts"),
        ], default="1")
        pref = {"1": 32, "2": 24, "3": 22, "4": 20, "5": 16}[c]
        ts = expand_ip(host, pref) if pref != 32 else TargetSet([RangeSeg(ip2int(host), ip2int(host), host)])
        target_desc = "%s/%d" % (host, pref) if pref != 32 else host
    elif is_dom:
        ts = TargetSet([ListSeg([host], host)])
        target_desc = host
    else:
        ts, errs = parse_targets(host)
        if errs:
            for e in errs[:5]:
                bad(e)
        if ts.count == 0:
            bad("No valid targets.")
            pause()
            return
        target_desc = ts.describe()

    endpoints = endpoint_menu()
    hh = None
    if not is_dom and any(str(scheme).lower() == "https" for scheme, _ in endpoints):
        note("For IP/CIDR HTTPS scans, a real domain as SNI/Host can turn virtual-host TLS failures into real HTTP status responses.")
        hh = ask_host_header_override()
    add_history("Scan", target_desc, "%d endpoints" % len(endpoints))
    note("%s target(s) × %d endpoint(s) = %s total" % (fmt_num(ts.count), len(endpoints), fmt_num(ts.count * len(endpoints))))
    if not confirm("Start scan?", default=True):
        return
    endpoint_sig = ",".join("%s:%s" % (scheme, port) for scheme, port in endpoints)
    endpoint_digest = hashlib.sha1(endpoint_sig.encode("utf-8")).hexdigest()[:10]
    _run_generic_scan(
        ts, endpoints, "Scan · " + target_desc, "%d hosts" % ts.count,
        is_domain_mode=is_dom, host_header=hh,
        checkpoint_key="single:" + target_desc + ":" + endpoint_digest
    )



IMPORT_HISTORY_FILE = DATA_DIR / "import_history.json"
_IMPORT_HISTORY_LIMIT = 40


def _load_import_history():
    try:
        data = json.loads(IMPORT_HISTORY_FILE.read_text("utf-8"))
        paths = data.get("paths", []) if isinstance(data, dict) else data
        out, seen = [], set()
        for raw in paths or []:
            try:
                path = str(Path(str(raw)).expanduser().resolve())
            except Exception:
                continue
            if path not in seen:
                seen.add(path)
                out.append(path)
        return out[:_IMPORT_HISTORY_LIMIT]
    except Exception:
        return []


def _remember_import_paths(paths):
    existing = _load_import_history()
    merged = []
    for raw in list(paths) + existing:
        try:
            path = str(Path(str(raw)).expanduser().resolve())
        except Exception:
            continue
        if path not in merged and Path(path).is_file():
            merged.append(path)
    _atomic_write_json(IMPORT_HISTORY_FILE, {"paths": merged[:_IMPORT_HISTORY_LIMIT],
                                             "updated": time.strftime("%Y-%m-%d %H:%M:%S")})



_IMPORT_EXTENSIONS = {".txt", ".log", ".xml", ".html", ".htm", ".yaml", ".yml",
                     ".json", ".jsonl", ".csv", ".tsv", ".xlsx"}
_IMPORT_ROOTS = [
    Path.cwd(), Path.home(), Path.home() / "storage" / "downloads",
    Path("/sdcard/Download"), Path("/sdcard/Downloads"),
    Path("/storage/emulated/0/Download"), Path("/storage/emulated/0/Downloads"),
]


def _smart_import_roots():
    roots, seen = [], set()
    for root in _IMPORT_ROOTS:
        try:
            if root.is_dir() and str(root.resolve()) not in seen:
                seen.add(str(root.resolve()))
                roots.append(root)
        except OSError:
            pass
    return roots


def _smart_find_imports(query, limit=100):
    q = str(query).strip().strip("'\"")
    if not q:
        return []
    direct = Path(q).expanduser()
    if direct.is_file():
        return [direct]
    if direct.is_dir():
        return sorted((x for x in direct.iterdir()
                       if x.is_file() and x.suffix.lower() in _IMPORT_EXTENSIONS),
                      key=lambda x: x.name.lower())
    qlow = q.lower()
    ext = qlow if qlow.startswith(".") else "." + qlow
    ext_query = ext in _IMPORT_EXTENSIONS
    stem, wanted_ext = "", ""
    if "," in q:
        bits = [x.strip() for x in q.split(",", 1)]
        stem, wanted_ext = bits[0].lower(), bits[1].lower()
        if wanted_ext and not wanted_ext.startswith("."):
            wanted_ext = "." + wanted_ext
    found, seen, visited = [], set(), 0
    matched_folders = []
    for root in _smart_import_roots():
        try:
            for current, dirs, names in os.walk(str(root)):
                depth = len(Path(current).relative_to(root).parts)
                dirs[:] = dirs[:60] if depth < 2 else []
                for dirname in list(dirs):
                    if dirname.lower() == qlow:
                        matched_folders.append(Path(current) / dirname)
                for name in names:
                    visited += 1
                    if visited > 10000:
                        break
                    path = Path(current) / name
                    low = name.lower()
                    match = (
                        (ext_query and path.suffix.lower() == ext) or
                        (stem and wanted_ext and stem in path.stem.lower() and path.suffix.lower() == wanted_ext) or
                        (low == qlow and path.suffix.lower() in _IMPORT_EXTENSIONS) or
                        (low.startswith(qlow) and path.suffix.lower() in _IMPORT_EXTENSIONS)
                    )
                    if match:
                        key = str(path.resolve())
                        if key not in seen:
                            seen.add(key)
                            found.append(path)
                if visited > 10000:
                    break
        except (OSError, ValueError):
            continue
    for folder in matched_folders:
        try:
            for child in folder.iterdir():
                if child.is_file() and child.suffix.lower() in _IMPORT_EXTENSIONS:
                    key = str(child.resolve())
                    if key not in seen:
                        seen.add(key)
                        found.append(child)
        except OSError:
            pass
    return sorted(found, key=lambda x: (x.name.lower(), str(x)))[:limit]


def _choose_import_paths():
    history = _load_import_history()
    options = [
        ("1", "Smart import", "a.txt · json · bd,json · folder name"),
        ("2", "Enter full path(s)", "separate paths with |"),
    ]
    if history:
        options.append(("3", "Choose from import history", "%d saved path(s)" % len(history)))
    choice = choose("Import source", options, default="1")
    if choice == "1":
        raw = ask("File / extension / folder (separate with |)", "a.txt | bd,json | myfolder")
        selected = []
        for token in [x.strip() for x in raw.split("|") if x.strip()]:
            matches = _smart_find_imports(token)
            if not matches:
                warn("No file match: %s" % token)
                continue
            if len(matches) == 1:
                selected.extend(matches)
                ok("Found: %s" % matches[0])
                continue
            print()
            note("Matches for %s:" % token)
            for n, path in enumerate(matches[:40], 1):
                print("  %s[%d]%s %s" % (CY, n, RST, path))
            pick = ask("Select numbers or 'all'", "all")
            if pick.lower() == "all":
                selected.extend(matches)
            else:
                try:
                    for part in pick.split(","):
                        n = int(part.strip())
                        if 1 <= n <= len(matches):
                            selected.append(matches[n-1])
                except ValueError:
                    warn("Invalid selection; skipped this query.")
        out, seen = [], set()
        for path in selected:
            key = str(path.resolve())
            if key not in seen:
                seen.add(key)
                out.append(path)
        return out
    if choice == "2":
        raw = ask("File path(s)", "/sdcard/Download/a.txt | /sdcard/Download/b.json")
        return [Path(x.strip().strip("'\"")).expanduser()
                for x in raw.split("|") if x.strip()]
    rows = [(Path(x).name, x) for x in history if Path(x).is_file()]
    if not rows:
        warn("No saved import paths still exist.")
        return []
    for n, (name, path) in enumerate(rows, 1):
        print("  %s[%d]%s %s — %s" % (CY, n, RST, name, path))
    try:
        indexes = [int(x.strip()) for x in ask("History number(s)", "1").split(",")]
        if not indexes or any(n < 1 or n > len(rows) for n in indexes):
            raise ValueError
        return [Path(rows[n-1][1]) for n in indexes]
    except ValueError:
        bad("Invalid history selection.")
        return []



def _build_imported_domain_ip_map(domains, workers=None):
    """Resolve imported domains with the existing OS resolver and retain domain→IP pairs."""
    seen_domains = set()
    unique = []
    for raw_domain in domains:
        domain = clean_host(str(raw_domain))
        if domain and is_domain(domain) and domain not in seen_domains:
            seen_domains.add(domain)
            unique.append(domain)
    if not unique:
        return []
    try:
        import concurrent.futures as cf
        configured = int(workers if workers is not None else CFG.get("threads", 32) or 32)
        max_workers = max(1, min(64, max(configured, 32), len(unique)))
        with cf.ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="fx-domain-map") as pool:
            resolved = list(pool.map(resolve_all, unique))
    except Exception:
        resolved = [resolve_all(domain) for domain in unique]
    rows = []
    for domain, answer in zip(unique, resolved):
        try:
            v4, v6 = answer
        except Exception:
            v4, v6 = [], []
        addresses = list(dict.fromkeys(list(v4 or []) + list(v6 or [])))
        if addresses:
            for address in addresses:
                rows.append({"domain": domain, "ip": address,
                             "record_type": "AAAA" if ":" in str(address) else "A",
                             "status": "RESOLVED"})
        else:
            rows.append({"domain": domain, "ip": "", "record_type": "",
                         "status": "NO A/AAAA RECORD"})
    return rows


def _export_imported_domain_ip_map(rows, source_label="import"):
    """Write a simple CSV mapping without changing the selected scan targets."""
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = safe_name(source_label or "import")
    out = Path(DATA_DIR) / ("domain_ip_map_%s_%s.csv" % (safe, stamp))
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as fh:
        writer = csv.DictWriter(fh, fieldnames=["domain", "ip", "record_type", "status"])
        writer.writeheader()
        writer.writerows(rows)
    return out


def tool_scan_file():
    mini_header("Import Targets From Files")
    note("Supports multiple TXT/log/XML/HTML/YAML/JSON/JSONL/CSV/TSV/XLSX files.")
    note("Use | between paths, or pick previously used files from Import History.")
    paths = _choose_import_paths()
    if not paths:
        pause()
        return

    valid_paths = []
    for path in paths:
        if not path.is_file():
            bad("File not found: %s" % path)
        elif str(path.resolve()) not in [str(p.resolve()) for p in valid_paths]:
            valid_paths.append(path)
    if not valid_paths:
        pause()
        return

    parsed_files = []
    all_ip_segs, all_domain_segs = [], []
    total_records = total_unmatched = 0
    errors = []
    for path in valid_paths:
        try:
            with Spinner("Reading %s …" % path.name):
                parsed = extract_file_targets(path)
            parsed_files.append((path, parsed))
            all_ip_segs.extend(parsed["ip_targets"].segs)
            all_domain_segs.extend(parsed["domain_targets"].segs)
            total_records += int(parsed.get("records", 0))
            total_unmatched += int(parsed.get("unmatched", 0))
        except Exception as exc:
            errors.append("%s: %s" % (path.name, str(exc)[:120]))
            bad("Could not read %s: %s" % (path.name, str(exc)[:120]))

    if not parsed_files:
        pause()
        return
    _remember_import_paths([str(path.resolve()) for path, _ in parsed_files])

    ip_ts = TargetSet(all_ip_segs)
    domain_ts = TargetSet(all_domain_segs)
    available = []
    if ip_ts.count:
        available.append(("ip", "IP addresses only", "%s IP/CIDR/range target(s)" % fmt_num(ip_ts.count)))
    if domain_ts.count:
        available.append(("domain", "Domains only", "%s domain(s)" % fmt_num(domain_ts.count)))
    if ip_ts.count and domain_ts.count:
        available.append(("both", "IPs + domains", "combine all imported target types"))
    if not available:
        bad("No usable IPs or domains found in the selected files.")
        pause()
        return

    print()
    ok("Imported %d file(s): %s" % (len(parsed_files), ", ".join(p.name for p, _ in parsed_files)))
    ok("Extracted %s IP target(s), %s domain(s), from %s record/line(s)." %
       (fmt_num(ip_ts.count), fmt_num(domain_ts.count), fmt_num(total_records)))
    if total_unmatched:
        note("Ignored unmatched values/lines: %s" % fmt_num(total_unmatched))
    if errors:
        note("%d file(s) failed to parse; the usable files will still be available." % len(errors))

    # Domain-only imports previously went straight to HTTP/HTTPS scanning. Offer
    # an explicit DNS mapping step so every imported hostname can be paired with
    # its resolved A/AAAA address and exported for later IP-based workflows.
    if domain_ts.count and confirm("Resolve all imported domains to IP addresses now? (Large lists can take time)", default=False):
        domain_list = list(domain_ts)
        note("Resolving %s unique domain(s) using the existing System DNS resolver..." % fmt_num(len(domain_list)))
        with Spinner("Building domain → IP mapping …"):
            mapping_rows = _build_imported_domain_ip_map(domain_list)
        resolved_domains = len(set(r["domain"] for r in mapping_rows if r.get("ip")))
        mapped_ips = sum(1 for r in mapping_rows if r.get("ip"))
        map_path = _export_imported_domain_ip_map(
            mapping_rows, "+".join(path.stem for path, _ in parsed_files)
        )
        ok("Domain mapping: %s/%s domains resolved · %s IP record(s)." %
           (fmt_num(resolved_domains), fmt_num(len(domain_list)), fmt_num(mapped_ips)))
        note("Mapping CSV saved → %s" % map_path)
        if mapping_rows:
            preview = [[r["domain"], r["ip"] or "—", r["record_type"] or "—", r["status"]]
                       for r in mapping_rows[:12]]
            for line in render_table([
                {"h": "Domain", "max": 30, "prio": 1},
                {"h": "IP address", "max": 40, "prio": 1},
                {"h": "Type", "max": 8, "prio": 2},
                {"h": "Status", "max": 18, "prio": 2},
            ], preview):
                print(line)
            if len(mapping_rows) > 12:
                note("… %s more mapping row(s) are in the CSV." % fmt_num(len(mapping_rows) - 12))

    # Add a separate scan mode for the IP addresses discovered from imported
    # domains. Keep domains as the normal HTTP/HTTPS target mode.
    resolved_ip_values = list(dict.fromkeys(
        r["ip"] for r in mapping_rows if r.get("ip")
    )) if domain_ts.count and "mapping_rows" in locals() else []
    resolved_ip_ts = TargetSet([ListSeg(resolved_ip_values, "%d resolved IPs" % len(resolved_ip_values))]) if resolved_ip_values else TargetSet([])
    if resolved_ip_ts.count:
        available.append(("resolved_ip", "Resolved IPs from domains", "%s unique IP(s) discovered by DNS" % fmt_num(resolved_ip_ts.count)))

    if len(available) == 1:
        target_kind = available[0][0]
        note("Only %s targets were found; selecting them automatically." % target_kind)
    else:
        options = [(str(i + 1), label, desc) for i, (_, label, desc) in enumerate(available)]
        default = str(next(i + 1 for i, item in enumerate(available) if item[0] == "both"))
        selection = choose("Which targets should be scanned?", options, default=default)
        target_kind = available[int(selection) - 1][0]

    if target_kind == "ip":
        ts, selected_desc = ip_ts, "IPs only"
    elif target_kind == "domain":
        ts, selected_desc = domain_ts, "domains only"
    elif target_kind == "resolved_ip":
        ts, selected_desc = resolved_ip_ts, "resolved IPs from imported domains"
    else:
        ts, selected_desc = TargetSet(list(ip_ts.segs) + list(domain_ts.segs)), "IPs + domains"
    if ts.count == 0:
        bad("The selected target type is empty.")
        pause()
        return

    note("Selected: %s · %s target(s)" % (selected_desc, fmt_num(ts.count)))
    endpoints = endpoint_menu()
    hh = None
    wants_tls = any(str(scheme).lower() in ("https", "wss") for scheme, _ in endpoints)
    if wants_tls:
        if target_kind == "resolved_ip":
            note("Resolved-IP mode: connects directly to discovered IPs. Optional Host/SNI override applies to all IPs; without it, the server default virtual host may respond.")
            hh = ask_host_header_override()
        elif ip_ts.count and not domain_ts.count:
            note("IP-only import: optional explicit SNI/Host can be supplied; no automatic reverse mapping is performed.")
            hh = ask_host_header_override()
        else:
            note("Fast SNI mode: each domain uses its own hostname; IPs in mixed imports use no guessed SNI.")
    elif all(scheme == "ping" for scheme, _ in endpoints):
        note("Ping mode: ICMP echo only; no TCP/UDP port or HTTP request is used.")
    else:
        note("Selected protocols include non-TLS checks; HTTPS/WSS use SNI where applicable.")
    total = ts.count * len(endpoints)
    note("Total endpoint requests: %s" % fmt_num(total))
    if total > 300000 and not confirm("Large scan (%s). Continue?" % fmt_num(total)):
        return

    file_names = "+".join(path.name for path, _ in parsed_files)
    add_history("Scan (files)", file_names, "%d files · %s · %s targets" %
                (len(parsed_files), selected_desc, fmt_num(ts.count)))
    note("Press Ctrl+C for pause/resume; hits are saved immediately as they are found.")

    identity_parts = []
    for path, _ in parsed_files:
        try:
            st = path.stat()
            identity_parts.append("%s|%s|%s" % (path.resolve(), st.st_size, st.st_mtime_ns))
        except OSError:
            identity_parts.append(str(path))
    identity = "\n".join(identity_parts) + "|" + target_kind
    digest = hashlib.sha1(identity.encode("utf-8", "replace")).hexdigest()[:12]
    endpoint_sig = ",".join("%s:%s" % (scheme, port) for scheme, port in endpoints)
    endpoint_digest = hashlib.sha1(endpoint_sig.encode("utf-8")).hexdigest()[:10]
    _run_generic_scan(
        ts, endpoints, "Files · %d imported · %s" % (len(parsed_files), selected_desc),
        "%s targets" % fmt_num(ts.count), is_domain_mode=True, host_header=hh,
        checkpoint_key="files:%s:%s:%s" % (safe_name(file_names), digest, endpoint_digest),
        large_confirmed=(total > 300_000)
    )

def tool_scan_wildcard():
    mini_header("Wildcard IP Range Scan")
    note("Use x/xx/xxx/* for any octet, partials like 1xx / 2xx, or ranges: 104.16-31.x.1 · 104.42.1xx.2xx · 45.xxx.xxx.xxx")
    while True:
        pat = ask("Pattern")
        try:
            seg = parse_token(pat)
        except ValueError as e:
            bad(str(e))
            if not confirm("Try a different pattern?", default=True):
                return
            continue
        if seg.kind == "list":
            bad("That looks like a plain hostname, not a wildcard IP pattern (e.g. 13.x.176.67).")
            if not confirm("Try again?", default=True):
                return
            continue
        if seg.count > 5_000_000:
            bad("Pattern expands to %s addresses — too large (max 5,000,000)." % fmt_num(seg.count))
            if not confirm("Try a narrower pattern?", default=True):
                return
            continue
        break
    ts = TargetSet([seg])
    ok("Pattern expands to %s address(es)." % fmt_num(ts.count))
    hh = ask_host_header_override()
    endpoints = endpoint_menu()
    total = ts.count * len(endpoints)
    if total > 1_000_000 and not confirm("That's %s endpoint checks. Continue?" % fmt_num(total)):
        return
    add_history("Scan (wildcard)", pat, "%s IPs" % fmt_num(ts.count))
    _run_generic_scan(ts, endpoints, "Wildcard · " + pat, "%s IPs" % fmt_num(ts.count), is_domain_mode=False,
                      host_header=hh, checkpoint_key="wildcard:" + pat)


def _provider_cidr_entries(keys):
    """Return exact, uncollapsed IPv4 CIDRs in merged provider database order."""
    out, seen = [], set()
    for key in keys:
        for raw in PROVIDERS[key].get("v4", []):
            try:
                net = ipaddress.ip_network(str(raw), strict=False)
                if net.version != 4:
                    continue
                cidr = str(net)
            except ValueError:
                continue
            pair = (key, cidr)
            if pair not in seen:
                seen.add(pair)
                out.append(pair)
    return out


def _parse_cidr_pick(value, count, limit=2):
    """Parse 1-based comma/space/range indexes, limiting manual picks to 1–2."""
    indexes = []
    for part in re.split(r"[,\s]+", str(value).strip()):
        if not part:
            continue
        if "-" in part:
            lo_s, hi_s = part.split("-", 1)
            if not lo_s.isdigit() or not hi_s.isdigit():
                raise ValueError("Use indexes such as 1 or 1,2")
            lo, hi = int(lo_s), int(hi_s)
            if lo > hi:
                raise ValueError("Index ranges must go from low to high")
            indexes.extend(range(lo, hi + 1))
        elif part.isdigit():
            indexes.append(int(part))
        else:
            raise ValueError("Use indexes such as 1 or 1,2")
    indexes = list(dict.fromkeys(indexes))
    if not indexes or any(i < 1 or i > count for i in indexes):
        raise ValueError("Choose a listed CIDR number from 1 to %d" % count)
    if len(indexes) > limit:
        raise ValueError("Choose at most %d CIDRs at a time" % limit)
    return indexes


def tool_scan_provider():
    mini_header("Scan Provider CIDR Ranges")
    # Do not expand/sort hundreds of thousands of addresses just to render
    # the provider picker. Exact target counts are calculated only after selection.
    keys = list(PROVIDERS.keys())
    external_rows = [r for r in _provider_db_list() if int(r[2] or 0) > 0]
    external_only = [r for r in external_rows
                     if not (("ext_" + r[0]) in PROVIDERS and
                             PROVIDERS["ext_" + r[0]].get("v4"))]
    opts = [(str(i + 1), PROVIDERS[k]["name"], "%s IPv4 CIDRs · %s" %
            (fmt_num(len(PROVIDERS[k].get("v4", []))),
             PROVIDERS[k].get("source", "built-in")))
            for i, k in enumerate(keys)]
    for row in external_only:
        opts.append((str(len(opts) + 1), row[1], "%s IPv4 CIDRs · external DB" % fmt_num(row[2])))
    all_index = len(opts)
    opts.append((str(all_index + 1), "All providers combined", ""))
    c = choose("Provider", opts)
    idx = int(c) - 1
    if idx < len(keys):
        chosen = [keys[idx]]
    elif idx < all_index:
        row = external_only[idx - len(keys)]
        slug, name = row[0], row[1]
        key = "ext_" + slug
        v4 = _provider_db_cidrs(slug, 4)
        v6 = _provider_db_cidrs(slug, 6)
        PROVIDERS[key] = {"name": name, "color": CY, "v4": v4, "v6": v6,
                          "source": "external provider DB", "synced": row[4] or ""}
        PROVIDER_BASELINES[key] = {"v4": tuple(v4), "v6": tuple(v6)}
        RANGES.rebuild()
        keys.append(key)
        chosen = [key]
    else:
        chosen = keys
    entries = _provider_cidr_entries(chosen)
    if not entries:
        warn("No IPv4 CIDRs are available yet; run Sync Provider CIDRs to populate/update this provider.")
        pause()
        return

    scope = choose("CIDR selection", [
        ("all", "Scan all listed CIDRs", "%d ranges · %s IPs" %
         (len(entries), fmt_num(provider_targets(chosen, {
             key: [cidr for k, cidr in entries if k == key] for key in chosen
         }).count))),
        ("pick", "Select one or two CIDRs", "show exact range and scan-host count"),
    ], default="pick", back=True)

    if scope == "all":
        selected_entries = entries
    else:
        cidr_rows = []
        for i, (key, cidr) in enumerate(entries, 1):
            net = ipaddress.ip_network(cidr)
            count = cidr_seg(net).count
            cidr_rows.append([str(i), prov_name(key), cidr, fmt_num(count)])
        print()
        note("Merged CIDR list (%d ranges); exact CIDR and usable scan-IP count:" % len(entries))
        table = render_table([
            {"h": "#", "max": 4, "prio": 2},
            {"h": "Provider", "max": 14, "prio": 3},
            {"h": "Exact CIDR", "max": 20, "prio": 1},
            {"h": "Scan IPs", "max": 10, "prio": 4, "align": "r"},
        ], cidr_rows)
        pager(table, per_page=max(8, rows() - 8))
        while True:
            raw_pick = ask("CIDR number(s)", "enter one number or two comma-separated numbers")
            try:
                picked_indexes = _parse_cidr_pick(raw_pick, len(entries), limit=2)
                selected_entries = [entries[i - 1] for i in picked_indexes]
                break
            except ValueError as exc:
                bad(str(exc))

    selected_networks = {}
    for key, cidr in selected_entries:
        selected_networks.setdefault(key, []).append(cidr)
    ts = provider_targets(chosen, selected_networks)
    if ts.count <= 0:
        warn("The selected CIDR(s) contain no scan addresses.")
        pause()
        return

    label = "+".join(prov_name(k) for k in chosen)
    selected_labels = ["%s:%s" % (prov_name(k), cidr) for k, cidr in selected_entries]
    selection_label = ", ".join(selected_labels) if scope == "pick" else "%d listed CIDRs" % len(entries)
    note("Selected range(s): %s" % selection_label)
    ok("%s scan IP(s) across %s." % (fmt_num(ts.count), ", ".join(prov_name(k) for k in chosen)))
    note("Bare-IP CDN scans may time out or show shared-edge behavior; use a reverse-host for vhost checks.")
    hh = ask_host_header_override()
    endpoints = endpoint_menu()
    total = ts.count * len(endpoints)
    if total > 300000 and not confirm("Large scan (%s endpoints). Continue?" % fmt_num(total)):
        return
    add_history("Scan (provider)", selection_label, "%s IPs" % fmt_num(ts.count))
    exact_key = "\n".join("%s:%s" % pair for pair in selected_entries)
    digest = hashlib.sha1(exact_key.encode("utf-8")).hexdigest()[:12]
    if scope == "pick":
        cidr_title = ", ".join(cidr for _, cidr in selected_entries)
        title = "CIDR · " + cidr_title
        subtitle = "%s · %s scan IPs" % (label, fmt_num(ts.count))
    else:
        title = "Provider CIDRs · %s" % label
        subtitle = "%s IPs · %d ranges" % (fmt_num(ts.count), len(entries))
    _run_generic_scan(ts, endpoints, title, subtitle,
                      is_domain_mode=False, host_header=hh,
                      checkpoint_key="provider:%s:%s" % (safe_name(label), digest))


def tool_sync_ranges():
    mini_header("Sync Provider CIDRs")
    note("Merges built-in + official provider feeds + RIPEstat BGP supplements; sync never replaces baseline ranges.")
    note("BGP supplements are observed routes, not provider allowlists; they may include shared/withdrawn edge ranges.")
    if not confirm("Fetch latest official and supplemental ranges now? (needs internet)", default=True):
        return

    sync_warnings = {}

    def ripestat_ranges(asn, expected_holder):
        """Fetch recently observed, globally routable prefixes after checking the ASN holder."""
        params = {"resource": "AS%d" % asn, "sourceapp": "FinderX"}
        overview = http_json("https://stat.ripe.net/data/as-overview/data.json", timeout=15, params=params)
        if overview.get("status") != "ok":
            raise RuntimeError("RIPEstat ASN lookup failed")
        holder = str((overview.get("data") or {}).get("holder", ""))
        holder_key = re.sub(r"[^a-z0-9]", "", holder.lower())
        expected_key = re.sub(r"[^a-z0-9]", "", expected_holder.lower())
        if expected_key not in holder_key:
            raise RuntimeError("AS%d holder changed (got %s)" % (asn, holder or "unknown"))
        query = dict(params, min_peers_seeing=10)
        feed = http_json("https://stat.ripe.net/data/announced-prefixes/data.json", timeout=20, params=query)
        if feed.get("status") != "ok":
            raise RuntimeError("RIPEstat announced-prefixes request failed")
        now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
        v4, v6 = [], []
        for row in (feed.get("data") or {}).get("prefixes", []):
            timelines = row.get("timelines") or []
            if not timelines:
                continue
            # RIPEstat's default window is two weeks. Keep only prefixes with
            # a last-seen observation within 48 hours to avoid withdrawn routes.
            if timelines:
                recent = False
                for timeline in timelines:
                    end = timeline.get("endtime")
                    if not end:
                        recent = True
                        break
                    try:
                        seen = datetime.strptime(str(end)[:19], "%Y-%m-%dT%H:%M:%S")
                        if (now_utc - seen).total_seconds() <= 48 * 3600:
                            recent = True
                            break
                    except ValueError:
                        continue
                if not recent:
                    continue
            try:
                net = ipaddress.ip_network(str(row.get("prefix", "")), strict=False)
            except ValueError:
                continue
            if not net.is_global:
                continue
            (v4 if net.version == 4 else v6).append(str(net))
        return v4, v6

    def fetch_bgp(asn_pairs):
        v4, v6, used, errors = [], [], [], []
        for asn, holder in asn_pairs:
            try:
                a4, a6 = ripestat_ranges(asn, holder)
                v4.extend(a4)
                v6.extend(a6)
                used.append("AS%d" % asn)
            except Exception as exc:
                errors.append("AS%d: %s" % (asn, str(exc)[:90]))
        return v4, v6, used, errors

    def mark_synced(key, source):
        PROVIDERS[key]["source"] = source
        PROVIDERS[key]["synced"] = time.strftime("%Y-%m-%d %H:%M")

    def sync_cf():
        v4 = [x for x in http_text("https://www.cloudflare.com/ips-v4", timeout=12).split() if "/" in x]
        v6 = [x for x in http_text("https://www.cloudflare.com/ips-v6", timeout=12).split() if "/" in x]
        if not v4:
            raise RuntimeError("Cloudflare official feed was empty")
        b4, b6, used, errors = fetch_bgp([(13335, "Cloudflare")])
        _merge_provider_ranges("cloudflare", v4 + b4, v6 + b6)
        mark_synced("cloudflare", "merged: Cloudflare official + RIPEstat BGP " + ",".join(used))
        if errors:
            sync_warnings["Cloudflare"] = "; ".join(errors)
        return len(PROVIDERS["cloudflare"]["v4"]) + len(PROVIDERS["cloudflare"]["v6"])

    def sync_cf_front():
        j = http_json("https://ip-ranges.amazonaws.com/ip-ranges.json", timeout=18)
        v4 = [p["ip_prefix"] for p in j.get("prefixes", [])
              if p.get("service") == "CLOUDFRONT" and p.get("region") == "GLOBAL"]
        v6 = [p["ipv6_prefix"] for p in j.get("ipv6_prefixes", [])
              if p.get("service") == "CLOUDFRONT" and p.get("region") == "GLOBAL"]
        if not v4:
            raise RuntimeError("AWS CLOUDFRONT/GLOBAL feed was empty")
        _merge_provider_ranges("cloudfront", v4, v6)
        mark_synced("cloudfront", "merged: AWS CloudFront GLOBAL official feed")
        return len(PROVIDERS["cloudfront"]["v4"]) + len(PROVIDERS["cloudfront"]["v6"])

    def sync_google():
        j = http_json("https://www.gstatic.com/ipranges/goog.json", timeout=15)
        v4 = [p["ipv4Prefix"] for p in j.get("prefixes", []) if "ipv4Prefix" in p]
        v6 = [p["ipv6Prefix"] for p in j.get("prefixes", []) if "ipv6Prefix" in p]
        if not v4:
            raise RuntimeError("Google official feed was empty")
        _merge_provider_ranges("google", v4, v6)
        mark_synced("google", "merged: Google official feed")
        return len(PROVIDERS["google"]["v4"]) + len(PROVIDERS["google"]["v6"])

    def sync_fastly():
        j = http_json("https://api.fastly.com/public-ip-list", timeout=18)
        v4 = [x for x in j.get("addresses", []) if "/" in str(x)]
        v6 = [x for x in j.get("ipv6_addresses", []) if "/" in str(x)]
        if not v4:
            raise RuntimeError("Fastly official public-ip-list feed was empty")
        for cidr in v4:
            ipaddress.IPv4Network(cidr, strict=False)
        for cidr in v6:
            ipaddress.IPv6Network(cidr, strict=False)
        b4, b6, used, errors = fetch_bgp([(54113, "Fastly")])
        _merge_provider_ranges("fastly", v4 + b4, v6 + b6)
        mark_synced("fastly", "merged: Fastly official + RIPEstat BGP " + ",".join(used))
        if errors:
            sync_warnings["Fastly"] = "; ".join(errors)
        return len(PROVIDERS["fastly"]["v4"]) + len(PROVIDERS["fastly"]["v6"])

    def sync_bgp_provider(key, pairs, label):
        v4, v6, used, errors = fetch_bgp(pairs)
        if not (v4 or v6):
            raise RuntimeError("No recent global prefixes were returned by RIPEstat")
        _merge_provider_ranges(key, v4, v6)
        mark_synced(key, "RIPEstat BGP supplement " + ",".join(used))
        if errors:
            sync_warnings[label] = "; ".join(errors)
        return len(v4) + len(v6)

    def sync_akamai():
        return sync_bgp_provider("akamai", [(20940, "Akamai"), (16625, "Akamai"),
                                             (21342, "Akamai")], "Akamai")

    def sync_imperva():
        return sync_bgp_provider("imperva", [(19551, "Incapsula")], "Imperva")

    def sync_cdn77():
        return sync_bgp_provider("cdn77", [(60068, "CDN77")], "CDN77")

    def sync_gcore():
        return sync_bgp_provider("gcore", [(199524, "G-Core")], "Gcore")

    def sync_azure_frontdoor():
        # Microsoft's current Public Service Tags file is dated; resolve its
        # latest link dynamically and select only the Azure Front Door tag.
        page = unescape(http_text("https://www.microsoft.com/en-us/download/confirmation.aspx?id=56519",
                                  timeout=18))
        matches = re.findall(r"(https?://download\.microsoft\.com/download/[^\"'<>\s]*"
                             r"ServiceTags_Public_(\d{8})\.json)", page, re.I)
        if not matches:
            raise RuntimeError("Microsoft Download Center did not expose a dated Service Tags JSON link")
        download_url, feed_date = max(matches, key=lambda item: item[1])
        data = http_json(download_url, timeout=30)
        if data.get("cloud") != "Public":
            raise RuntimeError("Unexpected Microsoft cloud feed")
        tag = next((item for item in data.get("values", [])
                    if item.get("name") == "AzureFrontDoor.Frontend"), None)
        if not tag:
            raise RuntimeError("AzureFrontDoor.Frontend tag missing in Microsoft feed")
        raw = (tag.get("properties") or {}).get("addressPrefixes", [])
        v4 = []
        for cidr in raw:
            try:
                network = ipaddress.ip_network(str(cidr), strict=False)
                if network.version == 4:
                    v4.append(str(network))
            except ValueError:
                continue
        if not v4:
            raise RuntimeError("No valid IPv4 Azure Front Door frontend ranges in feed")
        _merge_provider_ranges("azure_frontdoor", v4, [])
        mark_synced("azure_frontdoor", "Microsoft Service Tags " + feed_date)
        return len(PROVIDERS["azure_frontdoor"]["v4"])

    tasks = [("Cloudflare", sync_cf), ("CloudFront", sync_cf_front), ("Google", sync_google),
             ("Fastly", sync_fastly), ("Akamai (BGP)", sync_akamai), ("Imperva (BGP)", sync_imperva),
             ("CDN77 (BGP)", sync_cdn77), ("Gcore (BGP)", sync_gcore),
             ("Azure Front Door", sync_azure_frontdoor)]
    results = run_board(tasks, describe=lambda label, count: "%s prefixes" % fmt_num(count), workers=5,
                        title="Fetching official + supplemental ranges…")
    RANGES.rebuild()
    save_range_cache()
    print()
    for name, result in results.items():
        if result["ok"]:
            ok("%s synced · %s CIDRs." % (name, fmt_num(result["res"])))
        else:
            warn("%s sync failed (%s) — keeping current/built-in CIDRs." % (name, result["err"]))
    for name, message in sync_warnings.items():
        warn("%s supplemental feed partially unavailable: %s" % (name, message))
    note("Provider selector and database counts are rebuilt immediately after sync; previous and built-in ranges are retained.")
    pause()

# ──────────────────────────────────────────────────────────────────────────────
#  12.  TOOL — RESPONSE CHECKER & CDN FINDER
# ──────────────────────────────────────────────────────────────────────────────
_RESP_HEADER_ORDER = ["Server", "Date", "Content-Type", "Content-Length", "Connection", "Location",
                      "Cache-Control", "X-Powered-By", "Set-Cookie", "CF-RAY", "CF-Cache-Status",
                      "X-Amz-Cf-Id", "X-Amz-Cf-Pop", "X-Served-By", "Via", "Strict-Transport-Security",
                      "Content-Security-Policy", "X-Frame-Options", "ETag", "Vary"]


def _one_shot_check(host, scheme, port, session):
    ip = resolve_v4(host) if not is_ipv4(host) else host
    res = probe_endpoint(session, host, scheme, port, resolved_ip=ip, timeout=max(8.0, CFG["timeout"]))
    return ip, res


def tool_response_checker():
    """Detailed passive HTTP/HTTPS response comparison with separate panels."""
    mini_header(
        "Response Analyzer Pro",
        "HTTP ↔ HTTPS · headers · timing · redirect · TLS · cache",
    )

    host = clean_host(ask("Domain or IP"))
    if not host:
        return

    add_history("Response Analyzer Pro", host)
    session = new_session(6)

    # Keep the default UX exactly as two independent HTTP/HTTPS boxes.
    endpoints = [("http", 80), ("https", 443)]
    if confirm("Add custom ports?", default=False):
        endpoints.extend(endpoint_menu())

    results = []
    for scheme, port in endpoints:
        with Spinner("Checking %s://%s:%d …" % (scheme, host, port)):
            _, res = _one_shot_check(host, scheme, port, session)
        res = dict(res or {})
        res["scheme"], res["port"] = scheme, port
        results.append(res)

    def _panel(r):
        scheme = r["scheme"].upper()
        if r.get("ok"):
            code = int(r.get("code") or 0)
            c = _code_color(code)
            headers = r.get("headers") or {}
            lh = {str(k).lower(): str(v) for k, v in headers.items()}
            server = lh.get("server", "hidden / absent")
            ctype = lh.get("content-type", "unknown")
            cache = (
                lh.get("cf-cache-status") or lh.get("x-cache") or
                lh.get("x-cache-status") or "none"
            )
            location = r.get("location") or lh.get("location", "—")
            body = r.get("content_length") or lh.get("content-length") or r.get("body_size") or 0
            try:
                body = int(body)
            except Exception:
                body = 0

            lines = [
                kv("Endpoint", "%s://%s:%d" % (r["scheme"], host, r["port"])),
                kv("Status", "%s%d%s %s" % (c, code, RST, _status_phrase(code) or "Response")),
                kv("Latency", "%.1f ms" % float(r.get("elapsed_ms", 0))),
                kv("Content", ctype[:58]),
                kv("Body", "%s bytes" % fmt_num(body)),
                kv("Server", server[:58]),
                kv("Cache", str(cache)[:45]),
                kv("Redirect", str(location)[:90]),
            ]
            timing = []
            for key in ("dns_ms", "connect_ms", "tls_ms", "ttfb_ms", "download_ms"):
                if isinstance(r.get(key), (int, float)):
                    timing.append("%s %.1fms" % (key.replace("_ms", "").upper(), r[key]))
            if timing:
                lines.append(kv("Timing", " · ".join(timing)[:100]))
            return box(lines, title="%s RESPONSE" % scheme, color=CY if scheme == "HTTPS" else VI)

        if r.get("ssl_error"):
            return box([
                kv("Endpoint", "%s://%s:%d" % (r["scheme"], host, r["port"])),
                kv("Result", "TLS / certificate error"),
                kv("Error", str(r.get("error") or "handshake failed")[:100]),
            ], title="%s RESPONSE" % scheme, color=RD)

        return box([
            kv("Endpoint", "%s://%s:%d" % (r["scheme"], host, r["port"])),
            kv("Result", "No HTTP response"),
            kv("Error", str(r.get("error") or "connection failed")[:100]),
        ], title="%s RESPONSE" % scheme, color=DK)

    print()
    for r in results:
        for line in _panel(r):
            print(line)
        print()

    # Deep fingerprint only from successful responses.
    for r in results:
        if not r.get("ok"):
            continue
        headers = r.get("headers") or {}
        lh = {str(k).lower(): str(v) for k, v in headers.items()}
        ip = resolve_v4(host) if not is_ip(host) else host
        info = detect_cdn(headers, ip)

        security = [
            label for key, label in {
                "strict-transport-security": "HSTS",
                "content-security-policy": "CSP",
                "x-content-type-options": "X-Content-Type-Options",
                "x-frame-options": "X-Frame-Options",
                "referrer-policy": "Referrer-Policy",
                "permissions-policy": "Permissions-Policy",
            }.items() if key in lh
        ]

        hidden=_extract_resource_hosts(
            "", "https://%s/" % host, host, headers=headers
        )
        if hidden:
            print()
            print(" %sHeader-discovered dependencies%s" % (MU+BOLD,RST))
            hidden_rows=[
                [dep,", ".join(sorted(meta.get("sources",[]))[:3])]
                for dep,meta in list(hidden.items())[:80]
            ]
            for line in render_table(
                [{"h":"Host","max":55,"prio":1},
                 {"h":"Source","max":32,"prio":2}],
                hidden_rows
            ):
                print(line)

        interesting = []
        for key in (
            "server", "date", "cache-control", "etag", "age", "vary",
            "via", "x-cache", "cf-ray", "cf-cache-status",
            "x-amz-cf-pop", "x-served-by", "x-request-id",
            "x-powered-by", "alt-svc", "content-type", "content-encoding",
        ):
            if key in lh:
                interesting.append([key, lh[key][:130]])

        print()
        print(" %s%s fingerprint%s" % (BOLD, r["scheme"].upper(), RST))
        fp = [
            ["CDN", info.get("cdn") or "not identified", "score %s" % info.get("score", 0)],
            ["Web server", info.get("origin") or lh.get("server", "hidden"), "HTTP fingerprint"],
            ["Security", "%d common headers" % len(security), ", ".join(security[:5]) or "none observed"],
            ["Protocol", "HTTPS" if r["scheme"] == "https" else "HTTP", "endpoint"],
        ]
        for line in render_table(
            [{"h": "Signal", "max": 16, "prio": 1},
             {"h": "Value", "max": 28, "prio": 2},
             {"h": "Detail", "max": 55, "prio": 3}], fp
        ):
            print(line)

        if interesting:
            print(" %sSelected headers%s" % (MU + BOLD, RST))
            for line in render_table(
                [{"h": "Header", "max": 25, "prio": 1},
                 {"h": "Value", "max": 90, "prio": 2}], interesting
            ):
                print(line)

        if r["scheme"] == "https":
            ip = resolve_v4(host) if not is_ip(host) else host
            tls = _tls_fingerprint(host, ip) if ip else {}
            if tls:
                print()
                for line in box([
                    kv("Protocol", tls.get("version") or "unknown"),
                    kv("Cipher", tls.get("cipher") or "unknown"),
                    kv("Issuer", tls.get("issuer") or "unknown"),
                    kv("Subject", tls.get("subject") or "unknown"),
                    kv("SAN count", len(tls.get("sans", []))),
                ], title="TLS DETAILS", color=BL):
                    print(line)

    pause()


def _status_phrase(code):
    m = {200: "OK", 201: "Created", 204: "No Content", 301: "Moved Permanently", 302: "Found",
        303: "See Other", 304: "Not Modified", 307: "Temporary Redirect", 308: "Permanent Redirect",
        400: "Bad Request", 401: "Unauthorized", 403: "Forbidden", 404: "Not Found", 405: "Method Not Allowed",
        407: "Proxy Auth Required", 421: "Misdirected Request", 429: "Too Many Requests",
        500: "Internal Server Error", 502: "Bad Gateway", 503: "Service Unavailable", 504: "Gateway Timeout"}
    return m.get(code, "")



# ──────────────────────────────────────────────────────────────────────────────
#  CDN / CONTENT DELIVERY GRAPH
# ──────────────────────────────────────────────────────────────────────────────

_CDN_RESOURCE_ATTRS = (
    "src", "href", "action", "poster", "data-src", "data-href",
    "data-url", "data-srcset", "srcset", "imagesrcset",
)

_RESOURCE_URL_RE = re.compile(
    r"""(?:(?:https?:)?//[A-Za-z0-9._~%!$&'()*+,;=:@/-]+)""",
    re.I,
)


def _canonical_delivery_host(host):
    """
    Convert wildcard CSP/source expressions into a clean representative
    hostname.  '*.fb.com' becomes 'fb.com' instead of being displayed as
    though '*.fb.com' were a literal DNS hostname.
    """
    h = str(host or "").strip().lower()
    h = h.rstrip(".")
    h = re.sub(r"^\*\.+", "", h)
    h = re.sub(r"^\*\.", "", h)
    return h


def _is_public_delivery_host(host):
    """Reject wildcard artifacts, localhost and private/link-local targets."""
    h = _canonical_delivery_host(host)
    if not h or h in {"localhost", "local", "broadcasthost"}:
        return False
    try:
        ip = ipaddress.ip_address(h)
        return bool(ip.is_global)
    except ValueError:
        pass
    if h.endswith((".local", ".localhost", ".invalid", ".test")):
        return False
    return bool("." in h and len(h) <= 253)


def _status_table_color(value):
    """Color HTTP/HTTPS result cells without changing their text."""
    v = str(value or "").upper().strip()
    if v == "—":
        return DK
    if v == "TLS!":
        return YL
    try:
        return _code_color(int(v))
    except Exception:
        return MU


def _registrable_hint(host):
    """Cheap same-site grouping without requiring an external PSL package."""
    parts = str(host).lower().strip(".").split(".")
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def _extract_resource_hosts(html_text, base_url, root_host, headers=None):
    """Discover public dependency/delivery hosts from HTML and HTTP metadata."""
    hosts = OrderedDict()
    root_host = str(root_host).lower().rstrip(".")

    def add_url(raw, source="html"):
        raw = unescape(str(raw or "")).strip().strip("\"'")
        if not raw or raw.startswith(("data:", "blob:", "javascript:", "#")):
            return
        if raw.startswith("//"):
            raw = "https:" + raw
        # CSP source expressions may begin with *.
        raw = raw.lstrip("*.")
        try:
            absolute = urllib.parse.urljoin(base_url, raw)
            parsed = urllib.parse.urlsplit(absolute)
            host = _canonical_delivery_host(parsed.hostname or "")
            if not host or host == root_host:
                return
            if not _is_public_delivery_host(host):
                return
            entry = hosts.setdefault(host, {"sources": set(), "schemes": set()})
            entry["sources"].add(source)
            if parsed.scheme:
                entry["schemes"].add(parsed.scheme)
        except Exception:
            pass

    # HTML resource attributes.
    for tag in re.finditer(
        r"<(?:script|link|img|video|audio|source|iframe|embed|object|form|track)\b[^>]*>",
        html_text or "", re.I | re.S
    ):
        chunk = tag.group(0)
        for attr in _CDN_RESOURCE_ATTRS:
            for m in re.finditer(
                r"\b%s\s*=\s*[\"']([^\"']+)" % re.escape(attr),
                chunk, re.I
            ):
                value = m.group(1)
                if attr in ("srcset", "data-srcset", "imagesrcset"):
                    for candidate in value.split(","):
                        add_url(candidate.strip().split()[0], "html:%s" % attr)
                else:
                    add_url(value, "html:%s" % attr)

    # CSS url(...) and explicit absolute URLs.
    for m in re.finditer(r"url\(\s*[\"']?([^\"')]+)", html_text or "", re.I):
        add_url(m.group(1), "css")

    for m in _RESOURCE_URL_RE.finditer(html_text or ""):
        add_url(m.group(0), "html:url")

    # Header metadata is where many "hidden" dependencies live.
    for key, value in (headers or {}).items():
        lk = str(key).lower()
        value = str(value or "")
        if lk in {
            "content-security-policy",
            "content-security-policy-report-only",
            "report-to",
            "nel",
            "link",
            "location",
        }:
            for m in re.finditer(
                r"(?:https?:)?//(?:\*\.)?[A-Za-z0-9._-]+(?::\d+)?(?:[/?#][^\s,;\"']*)?",
                value, re.I
            ):
                add_url(m.group(0), "header:%s" % lk)

            if lk.startswith("content-security-policy"):
                # CSP also contains bare source hosts: *.example.com
                for m in re.finditer(
                    r"(?<![@\w])(?:\*\.)?[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+){1,}",
                    value, re.I
                ):
                    token=m.group(0).strip(".")
                    if token.lower() not in {
                        "self", "none", "unsafe-inline", "unsafe-eval",
                        "strict-dynamic", "report-sample"
                    }:
                        add_url("https://" + token, "header:csp-host")

    return hosts


def _fetch_delivery_document(host, session, timeout=12):
    """Fetch the public landing page and preserve headers/redirect chain."""
    url="https://%s/" % host
    t0=time.perf_counter()
    try:
        r=session.get(
            url,
            headers={
                "User-Agent": CFG.get("user_agent", UA_DEFAULT),
                "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.7",
                "Accept-Encoding": "gzip, deflate",
                "Connection": "close",
            },
            timeout=timeout,
            verify=False,
            allow_redirects=True,
        )
        elapsed=(time.perf_counter()-t0)*1000.0
        ctype=r.headers.get("Content-Type","")
        body=r.text if ("text/html" in ctype.lower() or not ctype) else ""
        return {
            "ok":True, "status":r.status_code, "url":r.url,
            "headers":dict(r.headers), "html":body[:3_000_000],
            "elapsed_ms":elapsed,
            "redirects":len(getattr(r,"history",[]) or []),
            "history":[
                {"status":h.status_code,"url":h.url,
                 "location":h.headers.get("Location","")}
                for h in (getattr(r,"history",[]) or [])
            ],
            "error":"",
        }
    except Exception as exc:
        return {
            "ok":False, "status":0, "url":url, "headers":{}, "html":"",
            "elapsed_ms":(time.perf_counter()-t0)*1000.0,
            "error":str(exc)[:140],
        }


def _probe_delivery_host(host, session, sources=None):
    """Probe both HTTP and HTTPS and fingerprint the delivery network."""
    sources=sorted(set(sources or []))
    ip=resolve_v4(host) if not is_ip(host) else host
    chain=cname_chain(host) if not is_ip(host) else []
    votes=Counter()
    http_rows=[]

    for scheme,port in (("http",80),("https",443)):
        try:
            _,result=_one_shot_check(host,scheme,port,session)
        except Exception as exc:
            result={"ok":False,"error":str(exc)[:100]}
        result=dict(result or {})
        result["scheme"],result["port"]=scheme,port
        http_rows.append(result)
        if result.get("ok"):
            info=detect_cdn(result.get("headers",{}),ip,host=host)
            if info.get("cdn"):
                votes[info["cdn"]]+=max(1,int(info.get("score",0)))

    for vendor in _cdn_dns_match(list(chain) + [host]):
        votes[vendor]+=6

    prov=RANGES.lookup(ip) if ip else None
    provider=prov_name(prov) if prov else ""
    asn_info = _asn_cached(ip) if ip else {}
    asn_holder = asn_info.get("holder", "")
    asn_vendor = _asn_vendor(asn_holder)
    if provider:
        votes[provider] += 5
    elif asn_vendor:
        votes[asn_vendor] += 4
    custom_name, custom_evidence = _match_custom_network(
        ip=ip, host=host, headers={}, asn_holder=asn_holder
    )
    if not custom_name:
        for cname in chain:
            custom_name, custom_evidence = _match_custom_network(
                ip=ip, host=cname, headers={}, asn_holder=asn_holder
            )
            if custom_name:
                break
    if custom_name:
        votes[custom_name] += 12

    cdn=votes.most_common(1)[0][0] if votes else None
    confidence,level=_cdn_confidence(votes)
    return {
        "host":host,"ip":ip or "","cname":chain,"cdn":cdn,
        "confidence":confidence,"confidence_level":level,
        "provider":provider or asn_holder,"asn":asn_info.get("asn", ""),
        "asn_holder":asn_holder,"asn_prefix":asn_info.get("prefix", ""),
        "custom_evidence":custom_evidence if custom_name else [],
        "votes":dict(votes),"sources":sources,"http":http_rows,
    }


def _delivery_role(host, root):
    """Classify discovered hostnames by common delivery roles."""
    h = host.lower()
    if h == root:
        return "origin / primary"
    patterns = [
        (("fonts.", "font.", "fonts-static.", "fonts-g."), "fonts"),
        (("static.", "static-", "assets.", "asset.", "cdn.", "media."), "static/assets"),
        (("img.", "images.", "image.", "i."), "images"),
        (("video.", "videos.", "player.", "media."), "video/media"),
        (("api.", "graphql.", "graph."), "API"),
        (("analytics.", "metrics.", "stats.", "telemetry."), "analytics"),
        (("ads.", "ad.", "doubleclick.", "googlesyndication."), "ads"),
        (("auth.", "login.", "accounts."), "auth"),
    ]
    for prefixes, role in patterns:
        if any(h.startswith(prefix) or (prefix.rstrip(".") in h) for prefix in prefixes):
            return role
    return "dependency"


def _collect_content_delivery_graph(root, session):
    """Build a bounded passive dependency/content-delivery graph."""
    # Accept either a normal Session (legacy callers) or a thread-local session pool.
    session_pool = session if isinstance(session, ThreadLocalSessions) else None
    landing_session = session_pool.get() if session_pool else session
    doc=_fetch_delivery_document(root,landing_session)
    if not doc.get("ok"):
        return doc,[]

    base=doc.get("url") or ("https://%s/" % root)
    discovered=_extract_resource_hosts(
        doc.get("html",""),base,root,headers=doc.get("headers",{})
    )

    for cname in cname_chain(root):
        cname = _canonical_delivery_host(cname)
        if not _is_public_delivery_host(cname):
            continue
        e=discovered.setdefault(cname,{"sources":set(),"schemes":{"https"}})
        e["sources"].add("root:cname")

    hosts=list(discovered.keys())[:180]
    tasks=[
        (host,lambda host=host,meta=meta:
            _probe_delivery_host(host,session_pool.get() if session_pool else session,
                                 meta.get("sources",set())))
        for host,meta in ((h,discovered[h]) for h in hosts)
    ]
    results=[]
    if tasks:
        board=run_board(
            tasks,
            describe=lambda label,result:
                "%s · %s" % (
                    result.get("cdn") or result.get("provider") or "unknown",
                    result.get("confidence_level","—")
                ),
            workers=min(12,len(tasks)),
            title="Mapping content-delivery hosts …",
        )
        for host in hosts:
            r=(board.get(host) or {}).get("res")
            if isinstance(r,dict):
                r["role"]=_delivery_role(host,root)
                results.append(r)
    return doc,results


def tool_cdn_finder():
    """
    Content Delivery Map.

    The tool starts from a public landing page, extracts referenced delivery
    hostnames, then passively fingerprints each host over DNS/HTTP/HTTPS.
    """
    mini_header(
        "CDN / Content Delivery Map",
        "HTML resources · DNS · HTTP · HTTPS · stable progress · CDN",
    )

    root = clean_host(ask("Domain"))
    if not root:
        return

    add_history("Content Delivery Map", root)
    # Keep one requests.Session per worker. requests.Session is not thread-safe;
    # the graph mapper probes many hosts concurrently.
    sessions = ThreadLocalSessions(pool=1)

    print()
    try:
        with Spinner("Fetching public landing document …"):
            document, graph = _collect_content_delivery_graph(root, sessions)
    finally:
        sessions.close()

    if not document.get("ok"):
        direct_session = new_session(3)
        try:
            direct = _probe_delivery_host(root, direct_session, {"direct-input"})
        finally:
            direct_session.close()
        cname_hits = _cdn_dns_match(list(direct.get("cname", [])) + [root])
        if direct.get("cdn") or cname_hits or is_ip(root):
            warn("Landing-page fetch failed; switching to direct CDN/host fingerprint.")
            note("Host: %s" % root)
            note("IP: %s" % (direct.get("ip") or "—"))
            note("CNAME: %s" % (" → ".join(direct.get("cname", [])) or "—"))
            note("CDN: %s · confidence %s%% (%s)" % (
                direct.get("cdn") or (cname_hits[0] if cname_hits else "Unconfirmed"),
                direct.get("confidence", 0), direct.get("confidence_level", "none")
            ))
            note("ASN: %s · %s" % (
                ("AS" + direct.get("asn", "")) if direct.get("asn") else "Unknown",
                direct.get("asn_holder") or direct.get("provider") or "Unknown"
            ))
            for result in direct.get("http", []):
                status = result.get("code") if result.get("ok") else result.get("error", "no response")
                print("  %s:%s → %s" % (result.get("scheme", "").upper(), result.get("port"), status))
        else:
            bad("Could not fetch the public landing page: %s" % document.get("error", "unknown error"))
            note("A CDN edge hostname may not host a public landing page. Use its parent website domain or add a custom signature.")
        pause()
        return

    discovered_count = len(graph)
    note("Landing page: %s → HTTP %s" % (
        document.get("url", "—"),
        document.get("status", "—"),
    ))
    note("Discovered delivery/dependency hosts: %d" % discovered_count)

    # Root/origin row first. The discovery pool was closed above; use a short-lived
    # dedicated session so this path cannot reference an undefined/stale session.
    root_session = new_session(4)
    try:
        root_probe = _probe_delivery_host(root, root_session, {"landing:root"})
    finally:
        root_session.close()
    root_probe["role"] = "origin / primary"
    graph.insert(0, root_probe)

    print()
    print(rule("CONTENT DELIVERY MAP", W=UW(), lab=CY))

    rows = []
    for item in graph:
        http = next(
            (r for r in item.get("http", [])
             if r.get("scheme") == "http"),
            {},
        )
        https = next(
            (r for r in item.get("http", [])
             if r.get("scheme") == "https"),
            {},
        )

        def status_value(r):
            if r.get("ok"):
                return str(r.get("code", "—"))
            if r.get("ssl_error"):
                return "TLS!"
            return "—"

        rows.append([
            item["host"],
            item.get("role", "dependency"),
            status_value(http),
            status_value(https),
            item.get("cdn") or "—",
            ((("AS" + item.get("asn", "")) + " " + item.get("asn_holder", "")) if item.get("asn") else item.get("provider")) or "—",
            "%d%%" % int(item.get("confidence", 0)),
            ", ".join(item.get("sources", [])[:2]) or "discovered",
        ])

    # Sort by role, then hostname: primary → assets → API → auth → etc.
    role_order = {
        "origin / primary": 0,
        "static/assets": 1,
        "fonts": 2,
        "images": 3,
        "video/media": 4,
        "API": 5,
        "auth": 6,
        "analytics": 7,
        "ads": 8,
        "dependency": 9,
    }
    rows.sort(key=lambda r: (role_order.get(r[1], 99), r[0]))

    W = UW()

    if W < 62:
        columns = [
            {"h": "Host", "max": 31, "prio": 1},
            {"h": "Role", "max": 12, "prio": 2},
            {"h": "HTTP", "max": 7, "prio": 1, "align": "r",
             "color": lambda v: _status_table_color(v)},
            {"h": "HTTPS", "max": 7, "prio": 1, "align": "r",
             "color": lambda v: _status_table_color(v)},
            {"h": "CDN", "max": 16, "prio": 2},
        ]
        visible_rows = [r[:5] for r in rows]
    elif W < 88:
        columns = [
            {"h": "Host", "max": 34, "prio": 1},
            {"h": "Role", "max": 14, "prio": 2},
            {"h": "HTTP", "max": 7, "prio": 1, "align": "r",
             "color": lambda v: _status_table_color(v)},
            {"h": "HTTPS", "max": 7, "prio": 1, "align": "r",
             "color": lambda v: _status_table_color(v)},
            {"h": "CDN", "max": 17, "prio": 2},
            {"h": "Network", "max": 17, "prio": 3},
        ]
        visible_rows = [r[:6] for r in rows]
    else:
        columns = [
            {"h": "Host", "max": 38, "prio": 1},
            {"h": "Role", "max": 16, "prio": 2},
            {"h": "HTTP", "max": 7, "prio": 1, "align": "r",
             "color": lambda v: _status_table_color(v)},
            {"h": "HTTPS", "max": 7, "prio": 1, "align": "r",
             "color": lambda v: _status_table_color(v)},
            {"h": "CDN", "max": 19, "prio": 2},
            {"h": "Network", "max": 19, "prio": 3},
            {"h": "Conf.", "max": 8, "prio": 3, "align": "r"},
            {"h": "Found via", "max": 22, "prio": 4},
        ]
        visible_rows = rows

    for line in render_table(columns, visible_rows, W=W):
        print(line)

    if W < 62:
        note("Mobile view: Network/confidence/source details are available in the host detail view.")

    # CNAME infrastructure details.
    print()
    cname_rows = []
    for item in graph:
        if item.get("cname"):
            cname_rows.append([
                item["host"],
                " → ".join(item["cname"][:5]),
                item.get("cdn") or "—",
            ])

    if cname_rows:
        print(rule("DELIVERY CNAME CHAIN", W=UW(), lab=VI))
        for line in render_table(
            [
                {"h": "Host", "max": 42, "prio": 1},
                {"h": "CNAME chain", "max": 78, "prio": 2},
                {"h": "Fingerprint", "max": 20, "prio": 3},
            ],
            cname_rows,
        ):
            print(line)

    # Compact role summary instead of giant wrapped comma-separated lines.
    grouped = OrderedDict()
    for item in graph:
        grouped.setdefault(
            item.get("role", "dependency"),
            []
        ).append(item["host"])

    print()
    print(rule("DELIVERY ROLES", W=UW(), lab=VI))
    for role, hosts in grouped.items():
        shown = len(hosts)
        label = "%s%s%s" % (BOLD, role, RST)
        print(
            " %s %-16s %s%d host%s%s" %
            (
                VI,
                label,
                MU,
                shown,
                "" if shown == 1 else "s",
                RST,
            )
        )

    # Explicitly explain why a network owner is not presented as CDN proof.
    print()
    note(
        "Network/provider ≠ CDN. CDN labels require delivery fingerprints "
        "(DNS/headers/range evidence); unresolved dependencies remain separate."
    )

    pause()


# ──────────────────────────────────────────────────────────────────────────────
#  13.  TOOL — REVERSE IP / DOMAIN LOOKUP
# ──────────────────────────────────────────────────────────────────────────────
def _reverse_ip_hackertarget(ip):
    txt = http_text("https://api.hackertarget.com/reverseiplookup/?q=%s" % ip, timeout=12)
    if "error" in txt.lower() or "API count exceeded" in txt:
        raise RuntimeError(txt.strip()[:80])
    return [l.strip() for l in txt.splitlines() if l.strip() and is_domain(l.strip())]


def tool_reverse_lookup():
    mini_header("Reverse IP / Domain Lookup")
    note("IP → domains sharing that host  ·  Domain → resolves then reverses its IP")
    raw = clean_host(ask("IP address or domain"))
    if not raw:
        return
    add_history("Reverse Lookup", raw)
    ip = raw if is_ip(raw) else resolve_v4(raw)
    if not ip:
        bad("Could not resolve '%s' to an IP." % raw)
        pause()
        return
    if not is_ip(raw):
        ok("%s → %s" % (raw, ip))

    ptr = ""
    with Spinner("PTR lookup…"):
        try:
            ptr = ptr_lookup(ip)
        except Exception:
            pass
    prov = RANGES.lookup(ip)
    asn = None
    try:
        with Spinner("ASN lookup…"):
            asn = asn_lookup(ip)
    except Exception:
        pass

    lines = [kv("IP", ip)]
    if ptr:
        lines.append(kv("PTR (rDNS)", ptr))
    if prov:
        lines.append(kv("Provider", prov_tag(prov)))
    if asn and asn.get("holder"):
        lines.append(kv("ASN", "AS%s — %s" % (asn.get("asn", "?"), asn["holder"][:45])))
    for l in box(lines, title="Host Info", color=CY):
        print(l)

    print()
    domains = []
    try:
        with Spinner("Querying reverse-IP database (hackertarget.com)…"):
            domains = _reverse_ip_hackertarget(ip)
    except Exception as e:
        warn("Reverse lookup service unavailable: %s" % str(e)[:80])

    if prov:
        note("This IP belongs to %s's shared edge network — reverse results mostly reflect the CDN, "
           "not distinct origins." % prov_name(prov))

    if not domains:
        warn("No other domains found on this IP (or the free lookup quota was hit).")
        pause()
        return

    ok("%d domain(s) found sharing this IP." % len(domains))
    print()
    print_columns(["%s%s%s" % (WH, d, RST) for d in domains[:200]])
    if len(domains) > 200:
        note("… %d more (full list in export)." % (len(domains) - 200))
    if confirm("Export full list?", default=True):
        rows_ = [{"domain": d, "ip": ip} for d in domains]
        paths = export_rows(rows_, ["domain", "ip"], raw, "reverseip")
        for p in paths:
            ok("Saved → %s" % p)
    pause()

# ──────────────────────────────────────────────────────────────────────────────
#  14.  TOOL — PORT SCANNER
# ──────────────────────────────────────────────────────────────────────────────
def _tcp_probe(ip, port, timeout, grab_banner=False):
    t0 = time.time()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        s.settimeout(timeout)
        rc = s.connect_ex((ip, port))
        ms = (time.time() - t0) * 1000
        banner = ""
        if rc == 0 and grab_banner:
            try:
                s.settimeout(min(1.2, timeout))
                if port in (80, 8080, 8000, 8888, 8008, 591, 2052, 2082, 2086, 2095):
                    s.sendall(b"HEAD / HTTP/1.0\r\nHost: %s\r\n\r\n" % ip.encode())
                banner = s.recv(160).decode("utf-8", "ignore").strip().split("\n")[0][:60]
            except Exception:
                pass
        s.close()
        return rc == 0, ms, banner
    except Exception:
        return False, (time.time() - t0) * 1000, ""


def _port_worker(item, stats, ip, timeout, grab_banner, live=None):
    port = item
    openp, ms, banner = _tcp_probe(ip, port, timeout, grab_banner)
    svc = SERVICES.get(port, "")
    if openp:
        line = " %s╰─➤%s %s%-5d%s open   %s%-16s%s %s%5.0fms%s  %s" % (
            C_HIT, RST, C_HIT, port, RST, WH, svc or "?", RST, MU, ms, RST, (DIM + banner + RST) if banner else "")
        stats.bump("hit", line, None, port)
        row = {"port": port, "service": svc, "ms": round(ms, 1), "banner": banner}
        with _PORT_HITS_LOCK:
            _PORT_HITS.append(row)
        if live:
            live.write_record(row, "%s/tcp open %s %s" % (port, svc or "?", banner or ""))
    else:
        stats.bump("other", None)


_PORT_HITS = []
_PORT_HITS_LOCK = threading.Lock()



_UDP_PORT_HITS = []
_UDP_PORT_HITS_LOCK = threading.Lock()


def _udp_port_worker(item, stats, ip, timeout, live=None):
    """Conservative UDP probe: REPLY is confirmed; silence is open|filtered, not open."""
    port = int(item)
    if port == 53:
        try:
            result = _dns_udp_query(ip, name="example.com", qtype="A", timeout=timeout)
            state = "REPLY" if result.get("status") in ("NOERROR", "NXDOMAIN", "REFUSED", "SERVFAIL") else "OPEN|FILTERED"
            elapsed = float(result.get("ms", 0))
        except Exception as exc:
            msg = str(exc).lower()
            state = "CLOSED" if "refused" in msg or "unreachable" in msg else "OPEN|FILTERED"
            elapsed = 0.0
    else:
        result = _probe_udp_endpoint(ip, port, resolved_ip=ip, timeout=timeout)
        state = result.get("state", "ERROR")
        elapsed = float(result.get("elapsed_ms", 0.0))

    if state == "REPLY":
        row = {"port": port, "service": SERVICES.get(port, ""), "state": state,
               "ms": round(elapsed, 1)}
        with _UDP_PORT_HITS_LOCK:
            _UDP_PORT_HITS.append(row)
        if live:
            live.write_record(row, "%d/udp open (confirmed reply)" % port)
        stats.bump("hit", " %s╰─➤%s %s/udp confirmed reply · %.0fms" %
                   (C_HIT, RST, port, elapsed), None, port)
    elif state == "UNREACHABLE":
        stats.bump("error", None)
    else:
        # UDP silence cannot distinguish an open silent service from packet filtering.
        stats.bump("other", None)


def _run_udp_port_scan(ip, target_label, ports=None, timeout=0.6):
    """Run a UDP port sweep against one explicitly selected resolver/host."""
    global _UDP_PORT_HITS
    ports = list(ports if ports is not None else range(1, 65536))
    if not ports:
        warn("No UDP ports selected.")
        return
    if not confirm("UDP scan sends probes to %s. Continue only if you own/administer it or have permission. Scan %s ports?" %
                   (ip, fmt_num(len(ports))), default=False):
        return

    _UDP_PORT_HITS = []
    add_history("UDP Port Scan", target_label, "%d UDP ports" % len(ports))
    timeout = max(0.25, min(2.0, float(timeout)))
    threads = min(256, max(32, auto_threads(len(ports))))
    live = None
    if CFG.get("live_save", True) and len(ports) > 100:
        path = result_path("live_udp_ports", target_label, "txt")
        live = LiveSaver(str(path), header="# FinderX UDP scan — %s (%s) — %s" %
                         (target_label, ip, time.strftime("%Y-%m-%d %H:%M:%S")))
        note("Live-saving confirmed UDP replies → %s" % path.name)

    stats, interrupted = run_scan(
        iter(ports), len(ports),
        lambda item, st: _udp_port_worker(item, st, ip, timeout, live),
        "UDP Scan · " + target_label,
        "%s · %s UDP probes · %.0fms timeout" % (ip, fmt_num(len(ports)), timeout * 1000),
        threads=threads,
    )
    live_status = None
    if live:
        live_status = (live.count, live.path.name, live.error)
        live.close()

    clear()
    mini_header("UDP Port Scan Results", target_label)
    print()
    for line in box([
        kv("Target", "%s (%s)" % (target_label, ip)),
        kv("Protocol", "UDP"),
        kv("Scanned", fmt_num(len(ports))),
        kv("Confirmed replies", "%s%d%s" % (C_HIT, len(_UDP_PORT_HITS), RST)),
        kv("Duration", fmt_dur(time.time() - stats.start)),
        kv("No reply", "Open|Filtered (not confirmed open)"),
    ], title="Summary", color=CY):
        print(line)

    if _UDP_PORT_HITS:
        _UDP_PORT_HITS.sort(key=lambda row: row["port"])
        rows = [[str(row["port"]), row["service"] or "—", row["state"],
                 "%.0fms" % row["ms"]] for row in _UDP_PORT_HITS]
        for line in render_table([
            {"h": "Port", "max": 7, "prio": 1},
            {"h": "Service", "max": 18, "prio": 2},
            {"h": "State", "max": 20, "prio": 3},
            {"h": "Latency", "max": 10, "prio": 4},
        ], rows):
            print(line)
        if confirm("Export confirmed UDP replies?", default=True):
            paths = export_rows(_UDP_PORT_HITS, ["port", "service", "state", "ms"],
                                target_label, "udp_ports")
            for path in paths:
                ok("Saved → %s" % path)
    else:
        warn("No UDP replies were confirmed. Silent UDP services may still be open|filtered.")

    if live_status:
        note("%d confirmed reply/replies autosaved → %s" % live_status[:2])
        if live_status[2]:
            warn("Autosave error: %s" % live_status[2])
    pause()


def _port_scan_target():
    """Choose the active connected DNS resolver or a custom host/IP."""
    servers = [(ip, source) for ip, source in _system_dns_servers() if is_ipv4(ip)]
    if servers:
        selected = choose("Scan target", [
            ("1", "Connected DNS", "use detected Android/Termux resolver"),
            ("2", "Custom host / IP", "enter a host or IPv4 address"),
        ], default="1")
        if selected == "1":
            if len(servers) == 1:
                ip, source = servers[0]
            else:
                opts = [(str(i + 1), "%s · %s" % (ip, source), ip)
                        for i, (ip, source) in enumerate(servers)]
                pick = choose("Select connected DNS", opts, default="1")
                try:
                    ip, source = servers[int(pick) - 1]
                except (ValueError, IndexError):
                    ip, source = servers[0]
            note("Using detected DNS target %s (%s)." % (ip, source))
            return ip, "Connected DNS"
        raw = clean_host(ask("Target host or IP"))
    else:
        warn("No connected DNS IPv4 detected; enter a custom target.")
        raw = clean_host(ask("Target host or IP"))
    if not raw:
        return None, None
    ip = raw if is_ipv4(raw) else resolve_v4(raw)
    if not ip:
        bad("Could not resolve '%s'." % raw)
        return None, None
    if raw != ip:
        ok("%s → %s" % (raw, ip))
    return ip, raw


def _port_set_picker():
    choice = choose("Port set", [
        ("1", "Top 25", "fast common services"),
        ("2", "Top 100", "well-known service ports"),
        ("3", "Web ports", "HTTP/HTTPS and alternate web ports"),
        ("4", "Full range", "1–65535 (slow)"),
        ("5", "Custom", "e.g. 22,53,80,443,8000-8100"),
    ], default="1")
    if choice == "1":
        return list(PORTS_TOP25)
    if choice == "2":
        return list(PORTS_TOP100)
    if choice == "3":
        return list(PORTS_WEB)
    if choice == "4":
        return list(range(1, 65536)) if confirm(
            "Full range = 65,535 ports. Continue?", default=False
        ) else []
    while True:
        try:
            return parse_plain_ports(ask("Ports", "comma list / ranges"))
        except ValueError as exc:
            bad(str(exc))


def tool_port_scanner():
    global _PORT_HITS
    mini_header("Advanced Port Scanner")
    ip, host = _port_scan_target()
    if not ip:
        return

    protocol = choose("Transport protocol", [
        ("1", "TCP", "standard connect scan"),
        ("2", "UDP", "datagram probe · silence = open|filtered"),
    ], default="1")
    ports = _port_set_picker()
    if not ports:
        return

    if protocol == "2":
        _run_udp_port_scan(
            ip, host, ports=ports,
            timeout=min(0.8, float(CFG.get("port_timeout", 1.0)))
        )
        return

    banner = confirm("Grab service banners on open ports? (slower)", default=True)
    timeout = CFG.get("port_timeout", 1.0)
    _PORT_HITS = []
    add_history("Port Scan", host, "%d TCP ports" % len(ports))
    threads = auto_threads(len(ports))
    live = None
    if CFG.get("live_save", True) and len(ports) > 100:
        path = result_path("live_ports", host, "txt")
        live = LiveSaver(str(path), header="# FinderX live open ports — %s (%s) — started %s" %
                         (host, ip, time.strftime("%Y-%m-%d %H:%M:%S")))
        note("Live-saving each open port immediately → %s and %s" %
             (path.name, live.jsonl_path.name))
    ckpt = "ports:%s:%d" % (host, len(ports)) if len(ports) > 2000 else None
    resume_skip = _maybe_resume(ckpt, len(ports)) if ckpt else 0
    stats, interrupted = run_scan(
        iter(ports), len(ports),
        lambda item, st: _port_worker(item, st, ip, timeout, banner, live),
        "Port Scan · " + host,
        "%d TCP ports @ %sms timeout" % (len(ports), int(timeout * 1000)),
        threads=threads, checkpoint_key=ckpt, resume_skip=resume_skip
    )
    live_status = None
    if live:
        live_status = (live.count, live.path.name, live.jsonl_path.name, live.error)
        live.close()
    clear()
    mini_header("Port Scan Results", host)
    print()
    for line in box([
        kv("Target", "%s (%s)" % (host, ip)),
        kv("Protocol", "TCP"),
        kv("Scanned", fmt_num(len(ports))),
        kv("Open", "%s%d%s" % (C_HIT, len(_PORT_HITS), RST)),
        kv("Duration", fmt_dur(time.time() - stats.start)),
    ], title="Summary", color=CY):
        print(line)
    if _PORT_HITS:
        print()
        _PORT_HITS.sort(key=lambda row: row["port"])
        rows_ = [[str(row["port"]), row["service"] or "—",
                  "%.0fms" % row["ms"], row["banner"] or ""] for row in _PORT_HITS]
        for line in render_table([
            {"h": "Port", "max": 6, "prio": 1},
            {"h": "Service", "max": 16, "prio": 2},
            {"h": "Latency", "max": 9, "prio": 3},
            {"h": "Banner", "max": 50, "prio": 4},
        ], rows_):
            print(line)
        if confirm("\\nExport open-port list?", default=True):
            paths = export_rows(_PORT_HITS, ["port", "service", "ms", "banner"], host, "ports")
            for path in paths:
                ok("Saved → %s" % path)
    else:
        warn("No open TCP ports found in the scanned set.")
    if live_status:
        note("%d open port(s) autosaved → %s and %s" % live_status[:3])
        if live_status[3]:
            warn("Autosave error: %s" % live_status[3])
    pause()


#  15.  TOOL — DNS LOOKUP  (advanced, multi-record, DoH)
# ──────────────────────────────────────────────────────────────────────────────
DNS_ALL_TYPES = ["A", "AAAA", "CNAME", "MX", "TXT", "NS", "SOA", "CAA", "SRV",
                 "HTTPS", "SVCB", "DS", "DNSKEY", "TLSA", "SSHFP", "NAPTR", "LOC", "OPENPGPKEY"]


def tool_dns_lookup():
    """Full passive DNS record intelligence using multiple DoH resolvers."""
    mini_header(
        "DNS Lookup Pro",
        "A/AAAA · CNAME · MX · NS · SOA · TXT · CAA · SRV · HTTPS · DNSSEC",
    )
    host = clean_host(ask("Domain name"))
    if not host:
        return

    add_history("DNS Lookup Pro", host)
    resolver = choose(
        "Resolver",
        [
            ("1", "Cloudflare", "1.1.1.1"),
            ("2", "Google", "8.8.8.8"),
            ("3", "Quad9", "9.9.9.9"),
            ("4", "AdGuard", "94.140.14.14"),
            ("5", "OpenDNS", "208.67.222.222"),
            ("6", "Compare all", "multi-resolver consistency"),
        ],
        default="6",
    )
    rmap = {
        "1": "Cloudflare",
        "2": "Google",
        "3": "Quad9",
        "4": "AdGuard",
        "5": "OpenDNS",
        "6": None,
    }
    selected = rmap[resolver]

    matrix = dns_record_matrix(host, selected)
    print()

    # Resolver health and consistency.
    for name, label in (("Cloudflare", "Cloudflare"), ("Google", "Google")):
        a = doh_query(host, "A", name)
        aaaa = doh_query(host, "AAAA", name)
        print(" %s%s%s  A:%d · AAAA:%d · %s%.0fms%s" % (
            MU, label, RST,
            len(a.get("answers", [])) if isinstance(a, dict) else 0,
            len(aaaa.get("answers", [])) if isinstance(aaaa, dict) else 0,
            CY,
            float(a.get("ms", 0)) if isinstance(a, dict) else 0,
            RST,
        ))

    if selected is None:
        snapshots = {}
        for provider in ("Cloudflare", "Google", "Quad9", "AdGuard", "OpenDNS"):
            rr = doh_query(host, "A", provider)
            snapshots[provider] = set(_dns_answer_values(rr, "A"))
        unique = {tuple(sorted(v)) for v in snapshots.values()}
        if len(unique) > 1:
            warn("Public resolvers disagree on A records — geo-DNS / split-horizon or propagation differences may be present.")
        else:
            ok("Public A-record view is consistent across tested resolvers.")

    # CNAME chain and CDN clues.
    chain = cname_chain(host)
    if chain:
        print()
        for line in box([
            kv("Chain length", len(chain)),
            kv("Path", " → ".join([host] + chain)[:170]),
            kv("CDN hint", ", ".join(_cdn_dns_match(chain)) or "none"),
        ], title="CNAME CHAIN", color=VI):
            print(line)

    # Records.
    print()
    any_rec = False
    for rtype, result in matrix.items():
        if not result or result.get("error"):
            continue
        answers = _dns_answer_values(result, rtype)
        if not answers:
            continue
        any_rec = True
        rows = []
        for answer in answers[:80]:
            rows.append([answer, "AD" if result.get("ad") else "—"])
        print(rule("%s · %d answer(s)" % (rtype, len(answers)), W=UW(), lab=CY))
        for line in render_table(
            [{"h": "Value", "max": 86, "prio": 1},
             {"h": "DNSSEC", "max": 9, "prio": 2}],
            rows
        ):
            print(line)

    # Authority section is especially useful for NXDOMAIN / delegation failures.
    authority = []
    for rtype, result in matrix.items():
        for a in (result or {}).get("authority", []) or []:
            authority.append([
                rtype,
                str(a.get("name", host)),
                str(a.get("data", ""))[:100],
            ])
    if authority:
        print()
        for line in render_table(
            [{"h": "Query", "max": 10, "prio": 1},
             {"h": "Authority", "max": 28, "prio": 2},
             {"h": "Data", "max": 70, "prio": 3}],
            authority[:40]
        ):
            print(line)

    sec = dnssec_summary(host, selected)
    print()
    for line in box([
        kv("State", sec["state"]),
        kv("DS records", len(sec["ds"])),
        kv("DNSKEY records", len(sec["dnskey"])),
        kv("Authenticated", "yes" if sec["ad"] else "not observed"),
    ], title="DNSSEC", color=GR if sec["ad"] else DK):
        print(line)

    if not any_rec:
        warn("No answer records observed. Check the domain, resolver status, and authority response.")

    pause()


# ──────────────────────────────────────────────────────────────────────────────
#  DNS RESOLVER DIAGNOSTICS  (separate from DNS record lookup/archive)
# ──────────────────────────────────────────────────────────────────────────────
DNS_PUBLIC_RESOLVERS = [
    ("Cloudflare", ("1.1.1.1", "1.0.0.1")),
    ("Google Public DNS", ("8.8.8.8", "8.8.4.4")),
    ("Quad9 Secure", ("9.9.9.9", "149.112.112.112")),
    ("OpenDNS", ("208.67.222.222", "208.67.220.220")),
    ("AdGuard DNS", ("94.140.14.14", "94.140.15.15")),
    ("CleanBrowsing Security", ("185.228.168.9", "185.228.169.9")),
    ("Control D Unfiltered", ("76.76.2.0", "76.76.10.0")),
    ("DNS0 EU", ("193.110.81.0", "185.253.5.0")),
    ("Mullvad DNS", ("194.242.2.2", "2a07:e340::2")),
    ("Verisign Public DNS", ("64.6.64.6", "64.6.65.6")),
    ("Neustar UltraDNS", ("156.154.70.1", "156.154.71.1")),
    ("Comodo Secure DNS", ("8.26.56.26", "8.20.247.20")),
    ("Level3 Public DNS", ("4.2.2.1", "4.2.2.2")),
]
_DNS_PROVIDER_BY_IP = {ip: name for name, addresses in DNS_PUBLIC_RESOLVERS for ip in addresses}
_DNS_WIRE_TYPES = {"A": 1, "AAAA": 28}



# ---- Optional native Android network bridge ----------------------------------
# Companion APK writes this JSON while its foreground service is running.
# Python/Termux remains standalone when the bridge is missing or stale.
def _network_bridge_paths():
    paths = []
    candidates = [
        os.environ.get("FINDERX_NETWORK_BRIDGE", ""),
        "/sdcard/Download/FinderX/network_bridge.json",
        "/storage/emulated/0/Download/FinderX/network_bridge.json",
        str(Path.home() / "storage" / "downloads" / "FinderX" / "network_bridge.json"),
    ]
    for raw in candidates:
        if raw:
            item = Path(raw).expanduser()
            if item not in paths:
                paths.append(item)
    return paths


def _read_native_network_bridge(max_age=45):
    for path in _network_bridge_paths():
        try:
            if not path.is_file():
                continue
            data = json.loads(path.read_text("utf-8", errors="ignore"))
            stamp = float(data.get("timestamp", 0) or 0)
            if stamp and time.time() - stamp > max_age:
                continue
            def valid_ips(values, allow_loopback=False):
                result = []
                for value in values or []:
                    try:
                        ip = ipaddress.ip_address(str(value).strip())
                        if ip.is_unspecified or (ip.is_loopback and not allow_loopback):
                            continue
                        result.append(str(ip))
                    except ValueError:
                        continue
                return list(dict.fromkeys(result))
            return {
                "dns_servers": valid_ips(data.get("dns_servers")),
                "local_ips": valid_ips(data.get("local_ips")),
                "gateway_ips": valid_ips(data.get("gateway_ips")),
                "interface": str(data.get("interface") or ""),
                "network_type": str(data.get("network_type") or ""),
                "transports": list(data.get("transports") or []),
                "timestamp": stamp,
                "source": str(path),
            }
        except Exception:
            continue
    return {}


def _system_dns_servers_uncached():
    """Return active resolver IPs; native Android bridge takes priority."""
    found = OrderedDict()
    native = _read_native_network_bridge()

    def add(raw, source):
        raw = str(raw).strip().strip("[](),;\"'")
        try:
            address = str(ipaddress.ip_address(raw))
        except ValueError:
            return
        found.setdefault(address, source)

    for address in native.get("dns_servers", []):
        add(address, "Android ConnectivityManager (native bridge)")

    getprop = shutil.which("getprop")
    if getprop:
        # Query common legacy keys first.
        for key in ("net.dns1", "net.dns2", "net.dns3", "net.dns4"):
            try:
                result = subprocess.run([getprop, key], stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, universal_newlines=True, timeout=1.0)
                add(result.stdout.strip(), "Android " + key)
            except Exception:
                pass
        # Modern Android/OEM builds often use per-interface DHCP properties.
        try:
            result = subprocess.run([getprop], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                    universal_newlines=True, timeout=2.0)
            for line in (result.stdout or "").splitlines():
                match = re.match(r"\s*\[([^]]*dns[1-4])\]\s*:\s*\[([^]]*)\]", line, re.I)
                if match and match.group(2).strip():
                    add(match.group(2), "Android " + match.group(1))
                # Also accept DHCP properties such as dhcp.wlan0.dns1 and
                # vendor interface variants (rmnet*, wlan*, eth*).
                dhcp = re.match(r"\s*\[([^]]*(?:dhcp\.)?[^]]*dns[1-4])\]\s*:\s*\[([^]]*)\]", line, re.I)
                if dhcp and dhcp.group(2).strip():
                    add(dhcp.group(2), "Android " + dhcp.group(1))
        except Exception:
            pass

    # Android's active LinkProperties normally prints DnsAddresses on this service dump.
    for service in ("connectivity", "netd", "wifi"):
        dumpsys = shutil.which("dumpsys")
        if not dumpsys:
            break
        try:
            result = subprocess.run([dumpsys, service], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, universal_newlines=True, timeout=3.0)
            output = result.stdout or ""
            for line in output.splitlines():
                if re.search(r"(?i)\b(dnsaddresses|dns\s*servers?|dnsservers|dns\s*addresses)\b", line):
                    candidates = re.findall(
                        r"(?<![0-9A-Fa-f:.])(?:\d{1,3}\.){3}\d{1,3}|"
                        r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{1,4}:){2,}[0-9A-Fa-f:]{0,4}",
                        line
                    )
                    for candidate in candidates:
                        add(candidate, "Android active " + service)
        except Exception:
            pass

    # Private DNS may be configured by hostname; report its resolved endpoint as a hint,
    # clearly labelled rather than pretending it is the literal network resolver IP.
    settings = shutil.which("settings")
    if settings:
        try:
            mode = subprocess.run([settings, "get", "global", "private_dns_mode"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  universal_newlines=True, timeout=2.0).stdout.strip()
            spec = subprocess.run([settings, "get", "global", "private_dns_specifier"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                  universal_newlines=True, timeout=2.0).stdout.strip()
            if spec and spec.lower() not in ("null", "none"):
                try:
                    infos = socket.getaddrinfo(spec, 853, 0, socket.SOCK_STREAM)
                    for item in infos:
                        add(item[4][0], "Private DNS endpoint (%s)" % (mode or "configured"))
                except Exception:
                    pass
        except Exception:
            pass

    resolvectl = shutil.which("resolvectl")
    if resolvectl:
        try:
            result = subprocess.run([resolvectl, "dns"], stdout=subprocess.PIPE,
                                    stderr=subprocess.DEVNULL, universal_newlines=True, timeout=2.0)
            candidates = re.findall(
                r"(?<![0-9A-Fa-f:.])(?:\d{1,3}\.){3}\d{1,3}|"
                r"(?<![0-9A-Fa-f:])(?:[0-9A-Fa-f]{1,4}:){2,}[0-9A-Fa-f:]{0,4}",
                result.stdout or ""
            )
            for candidate in candidates:
                add(candidate, "systemd-resolved upstream")
        except Exception:
            pass

    try:
        for line in Path("/etc/resolv.conf").read_text("utf-8", errors="ignore").splitlines():
            match = re.match(r"\s*nameserver\s+(\S+)", line)
            if match:
                add(match.group(1), "/etc/resolv.conf")
    except Exception:
        pass

    # If Android hides DHCP DNS, discover the active default gateway. Many home/mobile
    # routers proxy DNS, but this is only a candidate until a DNS query succeeds.
    if not found:
        ip_cmd = shutil.which("ip")
        if ip_cmd:
            for args in (["route", "show", "default"], ["-4", "route", "show", "default"]):
                try:
                    result = subprocess.run([ip_cmd] + args, stdout=subprocess.PIPE,
                                            stderr=subprocess.DEVNULL, universal_newlines=True, timeout=2.0)
                    for line in (result.stdout or "").splitlines():
                        match = re.search(r"\\bdefault\\s+via\\s+(\\d{1,3}(?:\\.\\d{1,3}){3})", line)
                        if match:
                            add(match.group(1), "Default gateway · DNS candidate (verify)")
                except Exception:
                    pass
                if found:
                    break

        # Android/Termux may lack the ip utility; parse the IPv4 route table.
        if not found:
            try:
                for line in Path("/proc/net/route").read_text("utf-8", errors="ignore").splitlines()[1:]:
                    fields = line.split()
                    if len(fields) >= 3 and fields[1] == "00000000":
                        gateway_hex = int(fields[2], 16)
                        gateway = socket.inet_ntoa(struct.pack("<I", gateway_hex))
                        if gateway != "0.0.0.0":
                            add(gateway, "Default gateway · DNS candidate (verify)")
            except Exception:
                pass

    return [(address, source) for address, source in found.items()]


_DNS_SERVERS_CACHE = {"at": 0.0, "value": None}
_DNS_SERVERS_LOCK = threading.Lock()


def _system_dns_servers():
    """TTL-cached resolver detection (30s, 5s when nothing is visible).

    Detection shells out to getprop/settings/ip several times; calling it per
    scan query spawned a subprocess storm that made DNS scans crawl. The
    connected resolver rarely changes mid-scan, so a short cache is safe.
    """
    now = time.monotonic()
    cached = _DNS_SERVERS_CACHE["value"]
    if cached is not None:
        ttl = 30.0 if cached else 5.0
        if now - _DNS_SERVERS_CACHE["at"] < ttl:
            return list(cached)
    with _DNS_SERVERS_LOCK:
        now = time.monotonic()
        cached = _DNS_SERVERS_CACHE["value"]
        if cached is not None:
            ttl = 30.0 if cached else 5.0
            if now - _DNS_SERVERS_CACHE["at"] < ttl:
                return list(cached)
        value = _system_dns_servers_uncached()
        _DNS_SERVERS_CACHE["at"] = now
        _DNS_SERVERS_CACHE["value"] = list(value)
        return list(value)


def _dns_server_label(address):
    if address in _DNS_PROVIDER_BY_IP:
        return _DNS_PROVIDER_BY_IP[address]
    try:
        ip = ipaddress.ip_address(address)
        if ip.is_loopback:
            return "Local DNS stub (upstream hidden)"
        if ip.is_private or ip.is_link_local:
            return "ISP / router DNS"
    except ValueError:
        pass
    # Reverse DNS can reveal a resolver hostname/brand, but not every ISP publishes PTR records.
    try:
        hostname = socket.gethostbyaddr(address)[0].rstrip(".")
        if hostname and hostname != address:
            return "Connected DNS · " + hostname[:52]
    except Exception:
        pass
    return "Connected DNS (unlisted)"


def _dns_udp_query(server, name="example.com", qtype="A", timeout=2.0):
    """Send one small DNS/UDP query and return response code/latency (no third-party DNS library)."""
    address = str(ipaddress.ip_address(server))
    qtype_code = _DNS_WIRE_TYPES.get(qtype.upper())
    if not qtype_code:
        raise ValueError("DNS test type must be A or AAAA")
    labels = clean_host(name).rstrip(".").encode("idna").split(b".")
    if not labels or any(not label or len(label) > 63 for label in labels):
        raise ValueError("invalid DNS name")
    qname = b"".join(bytes((len(label),)) + label for label in labels) + b"\x00"
    query_id = random.randint(0, 65535)
    packet = struct.pack("!HHHHHH", query_id, 0x0100, 1, 0, 0, 0) + qname + struct.pack("!HH", qtype_code, 1)
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    destination = (address, 53, 0, 0) if family == socket.AF_INET6 else (address, 53)
    sock = socket.socket(family, socket.SOCK_DGRAM)
    start = time.monotonic()
    try:
        sock.settimeout(max(0.2, float(timeout)))
        sock.sendto(packet, destination)
        reply, _ = sock.recvfrom(4096)
        if len(reply) < 12:
            raise OSError("short DNS reply")
        response_id, flags, _qd, answer_count, _ns, _ar = struct.unpack("!HHHHHH", reply[:12])
        if response_id != query_id or not (flags & 0x8000):
            raise OSError("invalid DNS response")
        rcode = flags & 0x000F
        return {"status": RCODES.get(rcode, "RCODE%d" % rcode), "answers": answer_count,
                "ms": (time.monotonic() - start) * 1000}
    finally:
        sock.close()


def _dns_os_resolver_query(name="example.com", qtype="A"):
    """Measure the device's active OS resolver path (VPN/Private DNS included)."""
    family = socket.AF_INET if qtype.upper() == "A" else socket.AF_INET6
    start = time.monotonic()
    answers = socket.getaddrinfo(name, None, family, socket.SOCK_DGRAM)
    values = list(dict.fromkeys(item[4][0] for item in answers))
    if not values:
        raise OSError("OS resolver returned no addresses")
    return {"status": "NOERROR", "answers": len(values),
            "ms": (time.monotonic() - start) * 1000, "values": values}




# ---- DNS Test transports (UDP wire / DoH / DoT) --------------------------------
# Added 6.0.36: one query API for the scanner's DNS check and DNS Resolver Pro's
# DNS Test. Every transport returns the same shape:
# {status, rcode, values, ms, resolver} or {error, ms, resolver}.
_DNS_TEST_TYPES = {"A": 1, "AAAA": 28, "PTR": 12, "CNAME": 5}
_DOT_RESOLVERS = [
    ("Cloudflare", "1.1.1.1", "cloudflare-dns.com"),
    ("Google", "8.8.8.8", "dns.google"),
    ("Quad9", "9.9.9.9", "dns.quad9.net"),
]


def _dns_build_query(name, qtype_code, query_id=None):
    labels = clean_host(name).rstrip(".").encode("idna").split(b".")
    if not labels or any(not label or len(label) > 63 for label in labels):
        raise ValueError("invalid DNS name")
    qname = b"".join(bytes((len(label),)) + label for label in labels) + b"\x00"
    qid = random.randint(0, 65535) if query_id is None else query_id
    packet = struct.pack("!HHHHHH", qid, 0x0100, 1, 0, 0, 0) + qname + struct.pack("!HH", qtype_code, 1)
    return qid, packet


def _dns_read_name(packet, offset):
    labels, jumped, end, hops = [], False, None, 0
    while True:
        if offset < 0 or offset >= len(packet):
            raise OSError("bad name offset")
        length = packet[offset]
        if length == 0:
            if not jumped:
                end = offset + 1
            break
        if length & 0xC0 == 0xC0:
            if offset + 1 >= len(packet):
                raise OSError("bad compression pointer")
            ptr = ((length & 0x3F) << 8) | packet[offset + 1]
            if not jumped:
                end = offset + 2
            jumped = True
            offset = ptr
            hops += 1
            if hops > 20:
                raise OSError("name pointer loop")
            continue
        offset += 1
        labels.append(packet[offset:offset + length].decode("utf-8", "replace"))
        offset += length
    return ".".join(labels), end


def _dns_parse_answers(packet, query_id):
    if len(packet) < 12:
        raise OSError("short DNS reply")
    rid, flags, qd, an, _ns, _ar = struct.unpack("!HHHHHH", packet[:12])
    if rid != query_id or not (flags & 0x8000):
        raise OSError("invalid DNS response")
    rcode = flags & 0x000F
    offset = 12
    for _ in range(qd):
        _, offset = _dns_read_name(packet, offset)
        offset += 4
    values = []
    for _ in range(an):
        _, offset = _dns_read_name(packet, offset)
        if offset + 10 > len(packet):
            break
        rtype, _rclass, _ttl, rdlen = struct.unpack("!HHIH", packet[offset:offset + 10])
        offset += 10
        rdata_off = offset
        rdata = packet[offset:offset + rdlen]
        offset += rdlen
        try:
            if rtype == 1 and rdlen == 4:
                values.append(socket.inet_ntop(socket.AF_INET, rdata))
            elif rtype == 28 and rdlen == 16:
                values.append(socket.inet_ntop(socket.AF_INET6, rdata))
            elif rtype in (5, 12):
                v, _ = _dns_read_name(packet, rdata_off)
                values.append(v.rstrip("."))
        except (OSError, ValueError):
            continue
    return rcode, values


def _dns_wire_udp_query(server, name, qtype="A", timeout=3.0, port=53):
    """UDP wire query with parsed answer values (A/AAAA/PTR/CNAME)."""
    qtype_code = _DNS_TEST_TYPES.get(qtype.upper())
    if not qtype_code:
        raise ValueError("unsupported DNS test type: %s" % qtype)
    address = str(ipaddress.ip_address(server))
    qid, packet = _dns_build_query(name, qtype_code)
    family = socket.AF_INET6 if ":" in address else socket.AF_INET
    destination = (address, int(port), 0, 0) if family == socket.AF_INET6 else (address, int(port))
    sock = socket.socket(family, socket.SOCK_DGRAM)
    start = time.monotonic()
    try:
        sock.settimeout(max(0.2, float(timeout)))
        sock.sendto(packet, destination)
        reply, _ = sock.recvfrom(4096)
        rcode, values = _dns_parse_answers(reply, qid)
        return {"status": RCODES.get(rcode, "RCODE%d" % rcode), "rcode": rcode,
                "values": values, "ms": (time.monotonic() - start) * 1000,
                "resolver": address}
    finally:
        sock.close()


def _recv_exact(sock, count):
    buf = b""
    while len(buf) < count:
        chunk = sock.recv(count - len(buf))
        if not chunk:
            raise OSError("connection closed early")
        buf += chunk
    return buf


def _dns_dot_query(name, qtype="A", server_ip="1.1.1.1", server_host="cloudflare-dns.com",
                   port=853, timeout=4.0):
    """DNS-over-TLS query (RFC 7858): 2-byte length framing over TLS on port 853."""
    qtype_code = _DNS_TEST_TYPES.get(qtype.upper())
    if not qtype_code:
        raise ValueError("unsupported DNS test type: %s" % qtype)
    qid, packet = _dns_build_query(name, qtype_code)
    start = time.monotonic()
    ctx = ssl.create_default_context()
    with socket.create_connection((server_ip, int(port)), timeout=max(0.5, float(timeout))) as raw:
        with ctx.wrap_socket(raw, server_hostname=server_host) as tls:
            tls.settimeout(max(0.5, float(timeout)))
            tls.sendall(struct.pack("!H", len(packet)) + packet)
            (mlen,) = struct.unpack("!H", _recv_exact(tls, 2))
            reply = _recv_exact(tls, mlen)
    rcode, values = _dns_parse_answers(reply, qid)
    return {"status": RCODES.get(rcode, "RCODE%d" % rcode), "rcode": rcode,
            "values": values, "ms": (time.monotonic() - start) * 1000,
            "resolver": server_host}


def dns_test_query(name, qtype="A", transport="udp", timeout=4.0,
                   resolver_ip=None, doh_resolver=None,
                   dot_ip=None, dot_host=None, dot_port=853):
    """One DNS test query over UDP, DoH or DoT with a unified result shape."""
    qtype = qtype.upper()
    start = time.monotonic()
    try:
        if transport == "doh":
            res = doh_query(name, qtype, resolver=doh_resolver, timeout=timeout)
            if "error" in res:
                return {"error": str(res["error"]), "ms": (time.monotonic() - start) * 1000,
                        "resolver": res.get("resolver") or "DoH"}
            rcode = int(res.get("status", 0))
            return {"status": RCODES.get(rcode, "RCODE%d" % rcode), "rcode": rcode,
                    "values": _dns_answer_values(res, qtype),
                    "ms": res.get("ms", (time.monotonic() - start) * 1000),
                    "resolver": res.get("resolver") or "DoH"}
        if transport == "dot":
            ip = dot_ip or _DOT_RESOLVERS[0][1]
            host = dot_host or next((h for _n, i, h in _DOT_RESOLVERS if i == ip), _DOT_RESOLVERS[0][2])
            return _dns_dot_query(name, qtype, server_ip=ip, server_host=host,
                                  port=dot_port, timeout=timeout)
        # UDP: explicit resolver if given, else the connected DNS, else OS resolver.
        if resolver_ip:
            return _dns_wire_udp_query(resolver_ip, name, qtype, timeout=timeout)
        servers = _system_dns_servers()
        if servers:
            return _dns_wire_udp_query(servers[0][0], name, qtype, timeout=timeout)
        if qtype in ("A", "AAAA"):
            res = _dns_os_resolver_query(name, qtype)
            return {"status": res["status"], "rcode": 0, "values": res.get("values", []),
                    "ms": res["ms"], "resolver": "system"}
        if qtype == "PTR":
            ip = _ptr_to_ip(name)
            if ip:
                try:
                    host = socket.gethostbyaddr(ip)[0]
                    return {"status": "NOERROR", "rcode": 0, "values": [host],
                            "ms": (time.monotonic() - start) * 1000, "resolver": "system"}
                except (socket.herror, socket.gaierror, OSError):
                    return {"status": "NXDOMAIN", "rcode": 3, "values": [],
                            "ms": (time.monotonic() - start) * 1000, "resolver": "system"}
        return {"status": "NOERROR", "rcode": 0, "values": [],
                "ms": (time.monotonic() - start) * 1000, "resolver": "system"}
    except socket.timeout:
        return {"error": "timeout", "ms": (time.monotonic() - start) * 1000,
                "resolver": resolver_ip or dot_host or ("DoH" if transport == "doh" else "system")}
    except Exception as exc:
        return {"error": str(exc)[:120], "ms": (time.monotonic() - start) * 1000,
                "resolver": resolver_ip or dot_host or ("DoH" if transport == "doh" else "system")}


def _ptr_name(ip):
    return ipaddress.ip_address(ip).reverse_pointer


def _ptr_to_ip(name):
    """Inverse of _ptr_name: recover the IP from an in-addr/ip6.arpa name."""
    n = str(name).rstrip(".").lower()
    try:
        if n.endswith(".in-addr.arpa"):
            parts = n[:-len(".in-addr.arpa")].split(".")
            return str(ipaddress.IPv4Address(".".join(reversed(parts))))
        if n.endswith(".ip6.arpa"):
            nibbles = n[:-len(".ip6.arpa")].split(".")
            return str(ipaddress.IPv6Address("".join(reversed(nibbles))))
    except ValueError:
        return None
    return None


def _dns_server_probe(ip, timeout=3.0):
    """Ask the target itself whether it is an active DNS server (UDP/53).

    Sends a PTR query for the target's own reverse name, then an A query for
    example.com. ANY valid DNS reply (NOERROR, NXDOMAIN, REFUSED, SERVFAIL)
    proves a DNS server is answering on that IP; the reply's PTR value, when
    present, is the target's hostname. Returns the unified result shape.
    """
    start = time.monotonic()
    results = {}

    def _run(key, qname, qtype):
        try:
            results[key] = _dns_wire_udp_query(ip, qname, qtype, timeout=timeout)
        except Exception as exc:
            results[key] = {"error": str(exc)[:120]}

    threads = [
        threading.Thread(target=_run, args=("ptr", _ptr_name(ip), "PTR"), daemon=True),
        threading.Thread(target=_run, args=("a", "example.com", "A"), daemon=True),
    ]
    for t in threads:
        t.start()
    deadline = start + max(0.2, float(timeout)) + 0.5
    while time.monotonic() < deadline:
        ptr = results.get("ptr")
        a = results.get("a")
        if ptr and "error" not in ptr:
            break
        if ptr and "error" in ptr and a and "error" not in a:
            break
        if len(results) == 2:
            break
        time.sleep(0.02)
    for key in ("ptr", "a"):
        res = results.get(key)
        if res and "error" not in res:
            res["resolver"] = ip
            return res
    last_error = (results.get("ptr") or {}).get("error") \
        or (results.get("a") or {}).get("error") or "no reply"
    return {"error": last_error, "ms": (time.monotonic() - start) * 1000,
            "resolver": ip}
def _run_dns_tests(rows, title):
    tasks = [("%s · %s" % (name, address),
              (lambda address=address: _dns_os_resolver_query()
               if address == "__SYSTEM__" else _dns_udp_query(address, timeout=2.0)))
             for name, address in rows]
    board = run_board(tasks,
                      describe=lambda label, result: ("%s · %.0fms" % (result.get("status", "reply"), result.get("ms", 0))
                                                      if isinstance(result, dict) else "reply"),
                      workers=min(8, max(1, len(tasks))), title=title)
    output = []
    for name, address in rows:
        key = "%s · %s" % (name, address)
        result = (board.get(key) or {}).get("res") or {}
        if "error" in result or not result:
            message = str(result.get("error") or (board.get(key) or {}).get("err") or "no reply")
            status = "TIMEOUT" if "timed out" in message.lower() or "timeout" in message.lower() else "FAILED"
            latency = "—"
            col = C_DEAD if status == "TIMEOUT" else C_ERROR
        else:
            status = result.get("status", "reply")
            latency = "%.0f ms" % result.get("ms", 0)
            col = C_HIT if status == "NOERROR" else C_OTHER
        shown_address = "Hidden (OS resolver)" if address == "__SYSTEM__" else address
        output.append([name, shown_address, "%s%s%s" % (col, status, RST), latency])
    print()
    note("A DNS reply (including NXDOMAIN, REFUSED or SERVFAIL) means the resolver is reachable; it may filter/block the name.")
    for line in render_table([{"h": "Resolver", "max": 27, "prio": 1}, {"h": "DNS IP", "max": 18, "prio": 2},
                              {"h": "Reply", "max": 16, "prio": 3}, {"h": "Latency", "max": 9, "prio": 4}], output):
        print(line)


def _load_dns_list_file(path):
    """Read a user-supplied DNS list; accepts one IP/hostname per line and comments."""
    entries, seen = [], set()
    file_path = Path(path).expanduser()
    if not file_path.is_file():
        raise ValueError("DNS list file not found: %s" % file_path)
    for line_no, raw in enumerate(file_path.read_text("utf-8", errors="ignore").splitlines(), 1):
        value = raw.split("#", 1)[0].split(";", 1)[0].strip()
        if not value:
            continue
        value = value.split()[0].strip()
        if value.startswith("[") and "]" in value:
            value = value[1:value.index("]")]
        elif value.count(":") == 1 and re.match(r"^.+:\\d+$", value):
            value = value.rsplit(":", 1)[0]
        try:
            candidates = [str(ipaddress.ip_address(value))]
        except ValueError:
            try:
                v4, v6 = resolve_all(clean_host(value))
                candidates = list(dict.fromkeys(v4 + v6))
            except Exception:
                candidates = []
        for address in candidates:
            if address not in seen:
                seen.add(address)
                entries.append(("File DNS #%d" % line_no, address))
    if not entries:
        raise ValueError("No valid DNS IPs found in that file.")
    return entries


def _dns_test_tool():
    """DNS Test: query one IP or domain over UDP DNS / DoH / DoT."""
    raw = ask("IP or domain to test")
    if not raw.strip():
        return
    target = raw.strip()
    target_is_ip = is_ip(target)
    if target_is_ip:
        try:
            qname, qtypes = _ptr_name(target), ["PTR"]
        except ValueError:
            bad("Enter a valid IPv4 or IPv6 address.")
            return
    else:
        qname, qtypes = clean_host(target), ["A", "AAAA"]
    if not qname:
        bad("Enter a valid IP or domain.")
        return
    transport = choose("DNS test transport", [
        ("1", "UDP DNS", "connected resolver or a custom resolver IP"),
        ("2", "DoH", "DNS over HTTPS · public provider or custom endpoint"),
        ("3", "DoT", "DNS over TLS · port 853"),
        ("4", "All transports", "UDP + DoH + DoT side by side"),
    ], default="4")
    kwargs = {}
    if transport in ("1", "4"):
        custom = ask("Custom UDP resolver IP (blank = connected DNS)", "", allow_empty=True)
        if custom.strip():
            try:
                kwargs["resolver_ip"] = str(ipaddress.ip_address(custom.strip().strip("[]")))
            except ValueError:
                bad("That resolver is not a valid IP address.")
                return
    if transport in ("2", "4"):
        doh_choice = choose("DoH provider", [
            (str(i + 1), name, url) for i, (name, url) in enumerate(DOH)
        ] + [(str(len(DOH) + 1), "Custom endpoint", "full https://…/dns-query URL")],
            default="1")
        if doh_choice == str(len(DOH) + 1):
            url = ask("Custom DoH endpoint URL")
            if not url.strip().lower().startswith("https://"):
                bad("DoH endpoint must be an https:// URL.")
                return
            kwargs["doh_resolver"] = url.strip()
        else:
            kwargs["doh_resolver"] = DOH[int(doh_choice) - 1][0]
    if transport in ("3", "4"):
        dot_choice = choose("DoT resolver", [
            (str(i + 1), name, "%s · %s" % (ip, host))
            for i, (name, ip, host) in enumerate(_DOT_RESOLVERS)
        ] + [(str(len(_DOT_RESOLVERS) + 1), "Custom DoT host", "hostname · optional IP · port")],
            default="1")
        if dot_choice == str(len(_DOT_RESOLVERS) + 1):
            host = clean_host(ask("DoT hostname (e.g. dns.example.com)"))
            if not host:
                bad("Enter a DoT hostname.")
                return
            ip_raw = ask("DoT server IP (blank = resolve the hostname)", "", allow_empty=True)
            port_raw = ask("DoT port", "853", allow_empty=True)
            try:
                port = int(port_raw.strip() or "853")
                if not (1 <= port <= 65535):
                    raise ValueError
            except ValueError:
                bad("Enter a valid port.")
                return
            if ip_raw.strip():
                try:
                    kwargs["dot_ip"] = str(ipaddress.ip_address(ip_raw.strip().strip("[]")))
                except ValueError:
                    bad("That server IP is not valid.")
                    return
            else:
                v4, _v6 = resolve_all(host)
                if not v4:
                    bad("Could not resolve that DoT hostname.")
                    return
                kwargs["dot_ip"] = v4[0]
            kwargs["dot_host"] = host
            kwargs["dot_port"] = port
        else:
            _name, ip, host = _DOT_RESOLVERS[int(dot_choice) - 1]
            kwargs["dot_ip"], kwargs["dot_host"] = ip, host
    selected = {"1": ["udp"], "2": ["doh"], "3": ["dot"],
                "4": ["udp", "doh", "dot"]}[transport]
    add_history("DNS Test", target)
    rows = []
    for trans in selected:
        for qtype in qtypes:
            label = {"udp": "UDP DNS", "doh": "DoH", "dot": "DoT"}[trans]
            with Spinner("Querying %s · %s …" % (label, qtype)):
                res = dns_test_query(qname, qtype, trans, timeout=6.0, **kwargs)
            if "error" in res:
                rows.append([label, res.get("resolver", "—"), qtype,
                             "%s%s%s" % (C_DEAD, str(res["error"])[:40], RST), "—", ""])
            else:
                status = res.get("status", "")
                col = C_HIT if res.get("values") else (YL if status == "NOERROR" else C_OTHER)
                rows.append([label, res.get("resolver", "—"), qtype,
                             "%s%s%s" % (col, status, RST),
                             "%.0f ms" % res["ms"] if isinstance(res.get("ms"), (int, float)) else "—",
                             ", ".join((res.get("values") or [])[:4])])
    print()
    for line in render_table(
        [{"h": "Transport", "max": 10, "prio": 1},
         {"h": "Resolver", "max": 22, "prio": 2},
         {"h": "Type", "max": 6, "prio": 1},
         {"h": "Status", "max": 14, "prio": 1},
         {"h": "Latency", "max": 9, "prio": 3},
         {"h": "Answers", "max": 46, "prio": 2}],
        rows
    ):
        print(line)
    note("NOERROR with no answers = the name exists but has no such record; "
         "NXDOMAIN = the name does not exist at that resolver.")


def _wildcard_dns_tool():
    """Wildcard DNS test: random subdomains that should not exist."""
    domain = clean_host(ask("Domain to test for wildcard DNS", "example.com"))
    if not domain:
        return
    transport = choose("Wildcard test transport", [
        ("1", "UDP DNS", "connected resolver"),
        ("2", "DoH", "DNS over HTTPS"),
        ("3", "DoT", "DNS over TLS · port 853"),
    ], default="2")
    trans = {"1": "udp", "2": "doh", "3": "dot"}[transport]
    add_history("Wildcard DNS", domain)
    labels = ["fx" + "".join(random.choices("abcdefghijklmnopqrstuvwxyz0123456789", k=10))
              for _ in range(3)]
    rows, hit_sets = [], []
    for label in labels:
        fqdn = "%s.%s" % (label, domain)
        with Spinner("Querying %s …" % fqdn):
            res = dns_test_query(fqdn, "A", trans, timeout=6.0)
        if "error" in res:
            rows.append([fqdn, "%s%s%s" % (C_DEAD, str(res["error"])[:30], RST), "—"])
            continue
        values = res.get("values") or []
        if values:
            hit_sets.append(set(values))
        col = C_HIT if values else (YL if res.get("status") == "NOERROR" else C_OTHER)
        rows.append([fqdn, "%s%s%s" % (col, res.get("status", ""), RST),
                     ", ".join(values[:4]) or "—"])
    print()
    for line in render_table(
        [{"h": "Random subdomain", "max": 44, "prio": 1},
         {"h": "Status", "max": 14, "prio": 1},
         {"h": "Answers", "max": 40, "prio": 2}],
        rows
    ):
        print(line)
    print()
    if len(hit_sets) >= 2 and all(s == hit_sets[0] for s in hit_sets):
        warn("WILDCARD DNS DETECTED: every random subdomain resolves to %s. "
             "Any subdomain of %s will appear to exist — verify a name exists "
             "before trusting it in scan results." % (", ".join(sorted(hit_sets[0])[:4]), domain))
    elif hit_sets:
        note("Some random subdomains resolved but to different answers — not a "
             "classic wildcard; the zone may use per-name parking or round-robin.")
    else:
        note("No wildcard: random subdomains do not resolve on %s." % domain)


def tool_dns_resolvers():
    """Advanced resolver diagnostics: reachability, latency, consistency and DNSSEC."""
    mini_header(
        "DNS Resolver Pro",
        "system · public · custom · latency · consistency · DNSSEC",
    )

    servers = _system_dns_servers()
    rows = []

    print(rule("Detected DNS", W=UW(), lab=CY))
    native_network = _read_native_network_bridge()
    if native_network:
        if native_network.get("local_ips"):
            note("Local IP: %s" % ", ".join(native_network["local_ips"][:4]))
        if native_network.get("network_type"):
            note("Active network: %s%s" % (
                native_network["network_type"],
                (" · " + native_network.get("interface", "")) if native_network.get("interface") else ""
            ))
        if native_network.get("gateway_ips"):
            note("Gateway: %s" % ", ".join(native_network["gateway_ips"][:3]))
    else:
        note("Native Android bridge: not connected · Python fallback detection active.")
    if servers:
        for address, source in servers:
            rows.append([
                address,
                _dns_server_label(address),
                source,
            ])
    else:
        note("No DNS IP is currently visible. Start the FinderX Network Bridge companion and keep its service running; shell fallback detection is also enabled.")

    if rows:
        for line in render_table(
            [{"h": "DNS", "max": 18, "prio": 1},
             {"h": "Provider", "max": 28, "prio": 2},
             {"h": "Source", "max": 36, "prio": 3}],
            rows
        ):
            print(line)

    choice = choose("Resolver diagnostics", [
        ("1", "Benchmark connected DNS", "multiple queries · latency · packet result"),
        ("2", "Benchmark public DNS", "%d configured providers" % len(DNS_PUBLIC_RESOLVERS)),
        ("3", "Inspect custom resolver", "IP or hostname"),
        ("4", "Compare public answers", "A/AAAA consistency across providers"),
        ("5", "Scan DNS list file", "load .txt list · same result table"),
        ("6", "UDP scan connected DNS", "all UDP ports · default detected resolver IP"),
        ("7", "DNS Test", "IP or domain · UDP / DoH / DoT · custom resolver"),
        ("8", "Wildcard DNS Test", "random subdomains · wildcard detection"),
    ], back=True)

    if choice == "1":
        test_rows = [
            (_dns_server_label(address) + " · " + source, address)
            for address, source in servers
        ]
        if not test_rows:
            # Android Private DNS/VPN DNS can hide upstream IPs while OS resolution works.
            test_rows = [("Connected DNS (OS default)", "__SYSTEM__")]
        _run_dns_tests(test_rows, "Benchmarking connected DNS…")

    elif choice == "2":
        test_rows = [
            (name, address)
            for name, addresses in DNS_PUBLIC_RESOLVERS
            for address in addresses
        ]
        _run_dns_tests(test_rows, "Benchmarking public DNS…")

    elif choice == "3":
        raw = ask("Custom resolver IP or hostname")
        try:
            try:
                addresses = [str(ipaddress.ip_address(raw.strip("[] ")))]
            except ValueError:
                v4, v6 = resolve_all(clean_host(raw))
                addresses = list(dict.fromkeys(v4 + v6))
            if not addresses:
                raise ValueError("Could not resolve that resolver.")
            _run_dns_tests(
                [("Custom DNS", address) for address in addresses],
                "Testing custom DNS…"
            )
        except ValueError as exc:
            bad(str(exc))

    elif choice == "5":
        path = ask("DNS list file path", "~/storage/downloads/dns.txt")
        try:
            test_rows = _load_dns_list_file(path)
            note("Loaded %d unique DNS resolver address(es)." % len(test_rows))
            _run_dns_tests(test_rows, "Scanning DNS list file…")
        except (OSError, ValueError) as exc:
            bad(str(exc))

    elif choice == "6":
        if servers:
            target_ip = servers[0][0]
            target_label = "Connected DNS"
            if len(servers) > 1:
                options = [(str(index + 1), "%s · %s" % (_dns_server_label(address), address), source)
                           for index, (address, source) in enumerate(servers)]
                selected = choose("Select connected DNS target", options, default="1")
                try:
                    target_ip, source = servers[int(selected) - 1]
                except (ValueError, IndexError):
                    target_ip, source = servers[0]
                target_label = "Connected DNS"
            source_text = next((source for address, source in servers if address == target_ip), "")
            if "candidate" in source_text.lower():
                note("Target %s is the default gateway, not a confirmed DNS server; DNS reply verification is recommended." % target_ip)
            else:
                note("Default UDP target: %s (%s)" % (target_ip, _dns_server_label(target_ip)))
            _run_udp_port_scan(target_ip, target_label, ports=range(1, 65536),
                               timeout=min(0.8, float(CFG.get("port_timeout", 1.0))))
        else:
            warn("Android did not expose a connected DNS IP. No target will be guessed.")
            custom = ask("Enter your own DNS/server IP to scan (blank to cancel)", "")
            if custom.strip():
                try:
                    target_ip = str(ipaddress.ip_address(custom.strip().strip("[]")))
                    _run_udp_port_scan(target_ip, "Custom DNS", ports=range(1, 65536),
                                       timeout=min(0.8, float(CFG.get("port_timeout", 1.0))))
                except ValueError:
                    bad("Enter a valid IPv4 or IPv6 address.")

    elif choice == "4":
        name = clean_host(ask("Domain to compare", "example.com"))
        if name:
            compare = []
            providers = ["Cloudflare", "Google", "Quad9", "AdGuard", "OpenDNS"]
            for provider in providers:
                with Spinner("Querying %s …" % provider):
                    a = doh_query(name, "A", provider)
                values = _dns_answer_values(a, "A")
                compare.append([
                    provider,
                    ", ".join(values[:6]) or "—",
                    "%.0f ms" % float(a.get("ms", 0))
                    if isinstance(a, dict) and a.get("ms") else "—",
                    "yes" if isinstance(a, dict) and a.get("ad") else "no",
                ])
            for line in render_table(
                [{"h": "Provider", "max": 28, "prio": 1},
                 {"h": "A answers", "max": 55, "prio": 2},
                 {"h": "Latency", "max": 12, "prio": 3},
                 {"h": "AD", "max": 6, "prio": 4}],
                compare
            ):
                print(line)


    elif choice == "7":
        _dns_test_tool()

    elif choice == "8":
        _wildcard_dns_tool()
    pause()


# ──────────────────────────────────────────────────────────────────────────────
#  16.  TOOL — WHOIS  (IP + domain, RDAP-first with raw-WHOIS fallback)
# ──────────────────────────────────────────────────────────────────────────────
def tool_whois():
    mini_header("WHOIS Lookup", "IP & domain · RDAP")
    raw = clean_host(ask("Domain or IP address"))
    if not raw:
        return
    add_history("WHOIS", raw)
    print()
    if is_ip(raw):
        _whois_ip(raw)
    else:
        _whois_domain(raw)

        # Passive DNS delegation / DNSSEC context makes domain WHOIS much
        # more useful than a registration-only dump.
        print()
        try:
            v4, v6, via = smart_resolve(raw)
            chain = cname_chain(raw)
            sec = dnssec_summary(raw)
            for line in box([
                kv("A", ", ".join(v4[:8]) or "—"),
                kv("AAAA", ", ".join(v6[:6]) or "—"),
                kv("CNAME", " → ".join(chain[:6]) if chain else "—"),
                kv("DNS path", via),
                kv("DNSSEC", sec["state"]),
            ], title="CURRENT DNS / DELEGATION", color=VI):
                print(line)
        except Exception as exc:
            note("DNS context unavailable: %s" % str(exc)[:90])
    pause()


def _whois_ip(ip):
    d = None
    with Spinner("RDAP lookup for %s…" % ip):
        try:
            d = rdap_lookup("ip", ip)
        except Exception as e:
            err = str(e)[:90]
    if not d:
        bad("RDAP lookup failed: %s" % (err if 'err' in dir() else "unknown error"))
        return
    prov = RANGES.lookup(ip)
    lines = [kv("IP", ip)]
    if prov:
        lines.append(kv("Known as", prov_tag(prov)))
    if d.get("range"):
        lines.append(kv("Range", d["range"]))
    if d.get("cidr"):
        lines.append(kv("CIDR", d["cidr"]))
    if d.get("name"):
        lines.append(kv("Network", d["name"]))
    if d.get("country"):
        lines.append(kv("Country", d["country"]))
    for l in box(lines, title="Network (RDAP)", color=CY):
        print(l)
    if d.get("orgs"):
        print()
        print(" %sOrganisations%s" % (MU + BOLD, RST))
        for o in d["orgs"][:6]:
            print("   • " + o)
    if d.get("abuse"):
        print()
        print(" %sAbuse contact:%s %s" % (YL, RST, d["abuse"]))
    if d.get("events"):
        print()
        print(" %sEvents%s" % (MU + BOLD, RST))
        for k, v in d["events"].items():
            print("   %-12s %s" % (k, v))
    asn = None
    try:
        with Spinner("ASN / BGP routing info…"):
            asn = asn_lookup(ip)
    except Exception:
        pass
    if asn and asn.get("holder"):
        print()
        for l in box([kv("ASN", "AS%s" % asn.get("asn", "?")), kv("Holder", asn["holder"]),
                     kv("Announced", "yes" if asn.get("announced") else "no")], title="Routing (RIPEstat)", color=TL):
            print(l)
    geo = None
    try:
        with Spinner("Geolocation…"):
            geo = geo_lookup(ip)
    except Exception:
        pass
    if geo:
        print()
        for l in box([kv("City", geo.get("city") or "—"), kv("Country", "%s (%s)" % (geo.get("country"), geo.get("cc"))),
                     kv("ISP/Org", geo.get("isp") or geo.get("org") or "—")], title="Geolocation (approx.)", color=TL):
            print(l)


def _whois_domain(domain):
    root = domain
    parts = domain.split(".")
    if len(parts) > 2:
        note("Using registrable root domain for WHOIS: will try full name, fallback to apex if needed.")
    d = None
    try:
        with Spinner("RDAP lookup for %s…" % domain):
            d = rdap_lookup("domain", domain)
    except Exception:
        d = None

    if d and (d.get("registrar") or d.get("events") or d.get("ns")):
        lines = [kv("Domain", d.get("name") or domain)]
        if d.get("registrar"):
            lines.append(kv("Registrar", d["registrar"]))
        if d.get("status"):
            lines.append(kv("Status", d["status"][:70]))
        if d.get("dnssec"):
            sd = d["dnssec"]
            lines.append(kv(
                "DNSSEC",
                "signed" if sd.get("delegationSigned") or sd.get("zoneSigned") else "not marked signed"
            ))
        for l in box(lines, title="Registration (RDAP)", color=CY):
            print(l)
        if d.get("events"):
            print()
            print(" %sDates%s" % (MU + BOLD, RST))
            for k, v in d["events"].items():
                print("   %-14s %s" % (k, v))
        if d.get("ns"):
            print()
            print(" %sNameservers%s" % (MU + BOLD, RST))
            ns_rows = []
            for n in d["ns"][:12]:
                nips4, nips6 = resolve_all(n)
                ns_rows.append([
                    n,
                    ", ".join(nips4[:3] + nips6[:2]) or "unresolved",
                ])
            for line in render_table(
                [{"h": "Nameserver", "max": 38, "prio": 1},
                 {"h": "Address", "max": 55, "prio": 2}],
                ns_rows,
            ):
                print(line)
        if d.get("orgs"):
            print()
            print(" %sContacts%s" % (MU + BOLD, RST))
            for o in d["orgs"][:6]:
                print("   • " + o)
    else:
        warn("RDAP had no registration data — falling back to raw WHOIS (whois.iana.org referral chain).")
        try:
            with Spinner("Raw WHOIS query…"):
                server, txt = whois_domain_raw(domain)
        except Exception as e:
            bad("WHOIS lookup failed: %s" % str(e)[:100])
            return
        ok("Responded by %s" % server)
        important = {}
        for pat, key in [(r"Registrar:\s*(.+)", "Registrar"), (r"Creation Date:\s*(.+)", "Created"),
                        (r"Registry Expiry Date:\s*(.+)", "Expires"),
                        (r"Updated Date:\s*(.+)", "Updated"), (r"Domain Status:\s*(\S+)", "Status")]:
            m = re.search(pat, txt, re.I)
            if m:
                important.setdefault(key, []).append(m.group(1).strip())
        if important:
            print()
            for l in box([kv(k, "; ".join(v[:2])) for k, v in important.items()], title="Key fields", color=CY):
                print(l)
        print()
        print(" %sRaw record (truncated)%s" % (MU + BOLD, RST))
        body = [l for l in txt.splitlines() if l.strip() and not l.strip().startswith("%") and not l.strip().startswith("#")]
        pager(body[:120], per_page=24)

    age = _domain_age((d or {}).get("events", {}))
    if age:
        print()
        age_rows = []
        if age.get("created"):
            age_rows.append([
                "Created",
                age["created"].get("date", "unknown"),
                "%+d days" % age["created"].get("days_from_now", 0),
            ])
        if age.get("expires"):
            days = age["expires"].get("days_from_now")
            age_rows.append([
                "Expires",
                age["expires"].get("date", "unknown"),
                ("%+d days" % days) if isinstance(days, int) else "unknown",
            ])
        if age_rows:
            for line in render_table(
                [{"h": "Event", "max": 14, "prio": 1},
                 {"h": "Date", "max": 16, "prio": 2},
                 {"h": "Relative", "max": 18, "prio": 3}],
                age_rows,
            ):
                print(line)

    ip = resolve_v4(domain)
    if ip:
        print()
        prov = RANGES.lookup(ip)
        for l in box([kv("Resolves to", ip), kv("Provider", prov_tag(prov) if prov else "—")],
                     title="Current hosting", color=TL):
            print(l)

# ──────────────────────────────────────────────────────────────────────────────
#  17.  TOOL — ADVANCED SUBDOMAIN FINDER  (CT logs + passive DB + brute-force + live probe)
# ──────────────────────────────────────────────────────────────────────────────
def _subdomain_fetch(url, params=None, as_json=False, timeout=15):
    """Fetch a public passive source with small bounded retries, never bypassing 429."""
    headers = {"User-Agent": "FinderX/%s (subdomain research; respectful client)" % __version__,
               "Accept": "application/json" if as_json else "text/html,text/plain,*/*"}
    last_error = None
    for attempt in range(3):
        response = None
        try:
            response = requests.get(url, params=params, headers=headers, timeout=timeout)
            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After", "")
                try:
                    delay = float(retry_after)
                except (TypeError, ValueError):
                    delay = None
                # Retry only when the provider explicitly allows a short wait;
                # otherwise report its limit instead of hammering the endpoint.
                if delay is not None and 0 <= delay <= 3 and attempt < 2:
                    time.sleep(delay + random.uniform(0.05, 0.2))
                    continue
                raise RuntimeError("HTTP 429 rate limited; Retry-After=%s; stopped politely" %
                                   (retry_after or "unspecified"))
            if response.status_code in (500, 502, 503, 504) and attempt < 2:
                last_error = "HTTP %d" % response.status_code
                time.sleep(0.4 * (2 ** attempt) + random.uniform(0.05, 0.2))
                continue
            response.raise_for_status()
            return response.json() if as_json else response.text
        except requests.exceptions.HTTPError as e:
            code = response.status_code if response is not None else 0
            if code >= 500 and attempt < 2:
                last_error = "HTTP %d" % code
                time.sleep(0.4 * (2 ** attempt) + random.uniform(0.05, 0.2))
                continue
            raise RuntimeError("HTTP %s: %s" % (code or "error", str(e)[:120]))
        except requests.exceptions.RequestException as e:
            last_error = "%s: %s" % (e.__class__.__name__, str(e)[:100])
            if attempt >= 2:
                break
            time.sleep(0.4 * (2 ** attempt) + random.uniform(0.05, 0.2))
    raise RuntimeError(last_error or "source request failed")


def _belongs_to_domain(host, domain):
    host = str(host).strip().lower().strip(".").lstrip("*.")
    domain = str(domain).strip().lower().strip(".")
    return bool(is_domain(host) and (host == domain or host.endswith("." + domain)))


def _src_crtsh(domain):
    j = _subdomain_fetch("https://crt.sh/", params={"q": "%." + domain, "output": "json"},
                         as_json=True, timeout=25)
    out = set()
    for e in j:
        for n in str(e.get("name_value", "")).lower().split("\n"):
            n = n.strip().lstrip("*.")
            if _belongs_to_domain(n, domain):
                out.add(n)
    return out


def _src_crtsh_json_alt(domain):
    j = _subdomain_fetch("https://crt.sh/json", params={"q": "%." + domain}, as_json=True, timeout=25)
    out = set()
    for e in j:
        for n in str(e.get("name_value", "")).lower().split("\n"):
            n = n.strip().lstrip("*.")
            if _belongs_to_domain(n, domain):
                out.add(n)
    return out


def _src_hackertarget(domain):
    txt = _subdomain_fetch("https://api.hackertarget.com/hostsearch/", params={"q": domain}, timeout=15)
    if any(marker in txt.lower() for marker in ("api count exceeded", "usage limit", "rate limit", "error:")):
        raise RuntimeError(txt.strip()[:140])
    out = set()
    for line in txt.splitlines():
        if "," in line:
            h = line.split(",")[0].strip().lower()
            if _belongs_to_domain(h, domain):
                out.add(h)
    return out


def _src_alienvault(domain):
    j = _subdomain_fetch("https://otx.alienvault.com/api/v1/indicators/domain/%s/passive_dns" % domain,
                         as_json=True, timeout=15)
    out = set()
    for e in j.get("passive_dns", []):
        h = str(e.get("hostname", "")).lower().strip(".")
        if _belongs_to_domain(h, domain):
            out.add(h)
    return out


def _src_rapiddns(domain):
    txt = _subdomain_fetch("https://rapiddns.io/subdomain/%s" % domain, params={"full": "1"}, timeout=18)
    return set(m.lower().strip(".") for m in
               re.findall(r"(?:[a-z0-9_-]+\.)+%s" % re.escape(domain), txt, re.I)
               if _belongs_to_domain(m, domain))


def _src_jldc(domain):
    j = _subdomain_fetch("https://jldc.me/anondns/alldns/%s" % domain, as_json=True, timeout=15)
    if not isinstance(j, list):
        raise RuntimeError("Unexpected response format")
    return set(str(h).lower().strip(".") for h in j if _belongs_to_domain(h, domain))


def _url_host(value):
    try:
        parsed = urlparse(str(value) if "://" in str(value) else "//" + str(value))
        return (parsed.hostname or "").lower().strip(".")
    except Exception:
        return ""


def _src_urlscan(domain):
    # One anonymous public-search request per root-domain invocation (max 100
    # results); never submit/upload a scan. The API publishes anonymous quotas.
    data = _subdomain_fetch("https://urlscan.io/api/v1/search/",
                            params={"q": "domain:" + domain, "size": 100},
                            as_json=True, timeout=18)
    if not isinstance(data, dict) or not isinstance(data.get("results", []), list):
        raise RuntimeError("Unexpected public-search response")
    out = set()
    for result in data.get("results", [])[:100]:
        if not isinstance(result, dict):
            continue
        page = result.get("page") or {}
        task = result.get("task") or {}
        for value in (page.get("domain"), page.get("url"), task.get("domain"), task.get("url")):
            host = _url_host(value) if value else ""
            if _belongs_to_domain(host, domain):
                out.add(host)
    return out


def _src_wayback(domain):
    # Read archived public URLs only; one capped CDX request, no pagination.
    data = _subdomain_fetch("https://web.archive.org/cdx/search/cdx",
                            params={"url": domain + "/", "matchType": "domain", "output": "json",
                                    "fl": "original", "collapse": "urlkey", "limit": 1000},
                            as_json=True, timeout=25)
    if not isinstance(data, list):
        raise RuntimeError("Unexpected CDX response")
    out = set()
    for row in data:
        if isinstance(row, list):
            value = row[0] if row else ""
        elif isinstance(row, dict):
            value = row.get("original", "")
        else:
            value = row
        host = _url_host(value) if value else ""
        if _belongs_to_domain(host, domain):
            out.add(host)
    return out



def _src_dnsniffer(domain):
    """Fetch indexed subdomains for a root domain from DNSniffer."""
    api_key = os.environ.get("DNSNIFFER_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Set DNSNIFFER_API_KEY to enable DNSniffer subdomain search")
    headers = {"Authorization": "Bearer " + api_key, "Accept": "application/json"}
    out, cursor = set(), None
    for _page in range(20):
        params = {"limit": 1000}
        if cursor:
            params["cursor"] = cursor
        url = "https://dnsniffer.com/api/v1/domains/%s/subdomains" % urllib.parse.quote(domain, safe="")
        data = _subdomain_fetch(url, params=params, as_json=True, timeout=25)
        if not isinstance(data, dict):
            raise RuntimeError("DNSniffer returned unexpected JSON")
        for row in data.get("data", []) or []:
            if not isinstance(row, dict):
                continue
            host = _dosu_clean_host(row.get("fqdn") or row.get("name") or "")
            if host and _belongs_to_domain(host, domain):
                out.add(host)
        meta = data.get("meta") or {}
        if not isinstance(meta, dict) or not meta.get("has_more"):
            break
        next_cursor = meta.get("next_cursor")
        if not next_cursor or next_cursor == cursor:
            break
        cursor = next_cursor
    return out


def _src_rootcrawl_homepage_links(domain):
    """Extract same-domain hosts from RootCrawl's archived homepage."""
    api_key = os.environ.get("ROOTCRAWL_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("Set ROOTCRAWL_API_KEY to enable RootCrawl archive lookup")
    url = "https://rootcrawl.org/api/archive/domain/%s" % urllib.parse.quote(domain, safe="")
    headers = {"X-API-Key": api_key,
               "User-Agent": "FinderX/%s (research; https://rootcrawl.org/bot)" % __version__,
               "Accept": "text/html,application/json,*/*"}
    response = requests.get(url, params={"format": "html"}, headers=headers, timeout=12)
    if response.status_code == 404:
        return set()
    if response.status_code in (401, 403):
        raise RuntimeError("RootCrawl API key rejected; check ROOTCRAWL_API_KEY")
    if response.status_code == 429:
        raise RuntimeError("RootCrawl rate limit reached (HTTP 429)")
    response.raise_for_status()
    body = response.text[:2_000_000]
    candidates = set()
    pattern = r"(?i)(?:href|src|action)\s*=\s*[\"']([^\"']+)[\"']"
    for raw in re.findall(pattern, body):
        host = _url_host(urllib.parse.urljoin("https://" + domain + "/", raw))
        if host and _belongs_to_domain(host, domain):
            candidates.add(host)
    candidates.discard(domain)
    return candidates


SOURCES = [("crt.sh", _src_crtsh), ("HackerTarget", _src_hackertarget), ("AlienVault OTX", _src_alienvault),
          ("RapidDNS", _src_rapiddns), ("JLDC", _src_jldc), ("urlscan public search", _src_urlscan),
          ("Wayback CDX", _src_wayback)]


def load_subdomain_words(domain, extra_file="", extended=False):
    """Return standard or extended built-in candidates plus an optional custom wordlist."""
    words = {"%s.%s" % (w, domain) for w in SUB_WORDS}
    if extended:
        words.update("%s.%s" % (w, domain) for w in ADVANCED_SUB_WORDS)
    if not extra_file:
        return words
    with Path(extra_file).expanduser().open("r", encoding="utf-8", errors="replace") as fh:
        for raw in fh:
            raw = raw.split("#", 1)[0].strip().lower().rstrip(".")
            if not raw:
                continue
            for item in re.split(r"[\s,;]+", raw):
                item = item.strip().lstrip("*.")
                if not item:
                    continue
                candidate = item if "." in item else item + "." + domain
                if _belongs_to_domain(candidate, domain) and candidate != domain:
                    words.add(candidate)
    return words

_BRUTE_HITS = []
_BRUTE_HITS_LOCK = threading.Lock()


def _brute_resolve_worker(host, stats, resolver_fn, live=None):
    try:
        ip = resolver_fn(host)
        with _BRUTE_HITS_LOCK:
            _BRUTE_HITS.append(host)
        stats.bump("hit", " %s╰─➤%s %s%-32s%s %s" % (C_HIT, RST, WH, host, RST, ip), None)
        if live:
            record = {"host": host, "ip": ip, "source": "dns-wordlist"}
            live.write_record(record, "%s %s [DNS wordlist]" % (host, ip))
    except Exception as e:
        detail = ansi_clip(str(e) or "no record", 44)
        stats.bump("other", " %s╰─➤%s %s%-32s%s %s%s%s" %
                   (C_DEAD, RST, WH, host, RST, DK, detail, RST), None)


def tool_subdomain_finder():
    mini_header("Advanced Subdomain Finder", "multi-source passive discovery · expanded DNS wordlist")
    domain = clean_host(ask("Root domain", "(e.g. example.com)"))
    if not domain:
        return
    if not is_domain(domain):
        bad("Enter a valid root domain, such as example.com.")
        pause()
        return
    do_brute = confirm("Also resolve common subdomain names from a DNS wordlist?", default=True)
    extra_wordlist = ""
    brute_extended = False
    if do_brute:
        profile = choose("DNS wordlist depth", [
            ("1", "Standard", "%d common names" % len(set(SUB_WORDS))),
            ("2", "Extended", "%d unique built-in names" %
             len(set(SUB_WORDS) | set(ADVANCED_SUB_WORDS))),
        ], default="2")
        brute_extended = profile == "2"
        extra_wordlist = ask("Optional wordlist file (one prefix or in-domain hostname per line; blank = built-in)",
                             allow_empty=True, default="").strip().strip("'\"")
    do_probe = confirm("Live-probe found names over HTTP(S) afterwards?", default=True)
    add_history("Subdomain Finder", domain)

    found = {domain, "www." + domain}
    found_lock = threading.Lock()
    discovery_live = None
    if CFG.get("live_save", True):
        live_path = result_path("live_subdomains", domain, "txt")
        discovery_live = LiveSaver(str(live_path), header="# FinderX live subdomain discoveries — %s — started %s" %
                                   (domain, time.strftime("%Y-%m-%d %H:%M:%S")))
        note("Autosaving discoveries as they arrive → %s and %s" %
             (live_path.name, discovery_live.jsonl_path.name))
        for seed in sorted(found):
            discovery_live.write_record({"host": seed, "source": "seed"}, "%s [seed]" % seed)

    def on_source_result(name, result):
        if not result.get("ok") or not result.get("res"):
            return
        new_names = []
        with found_lock:
            for raw in result["res"]:
                host = str(raw).strip().lower().strip(".").lstrip("*.")
                if _belongs_to_domain(host, domain) and host not in found:
                    found.add(host)
                    new_names.append(host)
        if discovery_live:
            for host in sorted(new_names):
                discovery_live.write_record({"host": host, "source": name}, "%s [source: %s]" % (host, name))

    print()
    tasks = [(name, (lambda f=fn: f(domain))) for name, fn in SOURCES]
    def passive_progress(done_count, total_count):
        with found_lock:
            count = len(found)
        return "Passive discovery %d/%d · %s unique names" % (done_count, total_count, fmt_num(count))

    board = run_board(tasks, workers=5, title="Finding subdomains · %s …" % domain,
                      on_result=on_source_result, compact=True, progress_fn=passive_progress)
    completed = sum(1 for result in board.values() if result.get("ok"))
    failed = len(board) - completed
    print()
    ok("Passive discovery finished · %d/%d checks · %s unique names." %
       (completed, len(board), fmt_num(len(found))))
    if failed:
        warn("%d passive lookup(s) were unavailable; the DNS wordlist stage can still add names." % failed)

    if do_brute:
        global _BRUTE_HITS
        _BRUTE_HITS = []
        print()
        try:
            brute_set = load_subdomain_words(domain, extra_wordlist, extended=brute_extended)
        except OSError as e:
            warn("Could not read wordlist (%s); using built-in candidates." % str(e)[:100])
            brute_set = load_subdomain_words(domain, extended=brute_extended)
        new_brute = brute_set - found
        note("Checking %s unique DNS candidate(s); missing system-DNS answers will also use DoH fallback." %
             fmt_num(len(new_brute)))

        def resolve_item(h):
            v4, v6, via = smart_resolve(h, timeout=3.0)
            if not (v4 or v6):
                raise RuntimeError("no A/AAAA answer via system DNS or DoH")
            return v4[0] if v4 else v6[0]

        try:
            configured_threads = int(CFG.get("threads") or 0)
        except (TypeError, ValueError):
            configured_threads = 0
        brute_threads = auto_threads(len(new_brute))
        if not configured_threads:
            # Avoid overwhelming local/public recursive resolvers by default;
            # an explicit user setting still controls concurrency.
            brute_threads = min(40, brute_threads)
        stats, interrupted = run_scan(iter(sorted(new_brute)), len(new_brute),
                                      lambda h, st: _brute_resolve_worker(h, st, resolve_item, discovery_live),
                                      "Brute-forcing · " + domain, "%d candidates · %d threads" %
                                      (len(new_brute), brute_threads), threads=brute_threads)
        found |= set(_BRUTE_HITS)
        clear()
        mini_header("Subdomain Finder", domain)
        ok("DNS-resolved %d / %d candidate name(s)." % (len(_BRUTE_HITS), len(new_brute)))

    discovery_status = None
    if discovery_live:
        discovery_status = (discovery_live.count, discovery_live.path.name,
                            discovery_live.jsonl_path.name, discovery_live.error)
        discovery_live.close()

    found = sorted(x for x in found if x and is_domain(x))
    print()
    ok("%d unique subdomain(s) discovered in total." % len(found))

    if not found:
        pause()
        return

    # Always show the complete discovered list — this used to be skipped
    # whenever live-probing was on, so only the small "matched" subset was
    # ever visible and everything else silently vanished from view.
    print()
    print(rule("all discovered subdomains (%d)" % len(found), W=UW(), lab=CY))
    W = UW()
    cw_ = min(max(dlen(d) for d in found) + 2, max(10, W - 4))
    per = max(1, (W - 4) // cw_)
    grid_lines = []
    for i in range(0, len(found), per):
        chunk = found[i:i + per]
        grid_lines.append("  " + "".join(pad("%s%s%s" % (WH, d, RST), cw_) for d in chunk).rstrip())
    pager(grid_lines, per_page=max(10, rows() - 12))

    probe_rows = []
    live = None
    live_status = None
    if do_probe:
        sessions = ThreadLocalSessions(pool=1)
        endpoints = [("http", 80), ("https", 443)]
        total = len(found) * 2
        if CFG.get("live_save", True):
            p = result_path("live", domain, "txt")
            live = LiveSaver(str(p), header="# FinderX live subdomain hits — %s — started %s" %
                            (domain, time.strftime("%Y-%m-%d %H:%M:%S")))
            note("Live-saving every match as it's found → %s and %s" % (p.name, live.jsonl_path.name))

        def sub_probe_worker(item, stats):
            host, scheme, port = item
            ip = resolve_v4(host)
            if not ip:
                stats.bump("error", " %s╰─➤%s %-5s %-30s %sNXDOMAIN%s" %
                          (C_DEAD, RST, scheme.upper(), ansi_clip(host, 30), C_DEAD, RST))
                return
            res = probe_endpoint(sessions.get(), host, scheme, port, resolved_ip=ip)
            provider = RANGES.lookup(ip)
            kind, code = classify(res, provider)
            col = kind_color(kind, code)
            line = scan_feed_line(scheme, host, code, col,
                                  prov_tag(provider) if provider else "", res.get("location", ""), port)
            if kind == "hit":
                cdn = detect_cdn(res["headers"], ip)
                probe_rows.append({"host": host, "ip": ip, "scheme": scheme, "code": code,
                                 "provider": prov_name(provider) if provider else "", "cdn": cdn["label"]})
                stats.bump("hit", line, provider, code)
                if live:
                    live.write_record(probe_rows[-1], "%s://%s [%s] {%s}" %
                                      (scheme, host, code, cdn["label"]))
            elif kind == "redirect":
                stats.note_redirect_target(res.get("location", ""))
                stats.bump("redirect", line, provider, code)
            elif kind == "error":
                stats.bump("error", None, provider)
            else:
                stats.note_other_sample(code, host, ip)
                stats.bump("other", line, provider, code)

        def gen():
            for h in found:
                for s, p in endpoints:
                    yield (h, s, p)

        try:
            stats, interrupted = run_scan(gen(), total, sub_probe_worker, "Live Probe · " + domain,
                                          "%d subdomains × 2" % len(found))
        finally:
            sessions.close()
        if live:
            live_status = (live.count, live.path.name, live.jsonl_path.name, live.error)
            live.close()
        clear()
        mini_header("Subdomain Finder — Results", domain)
        print()
        for l in box([kv("Discovered", fmt_num(len(found))),
                      kv("Live & matched", "%s%d%s" % (C_HIT, len(probe_rows), RST)),
                      kv("Duration", fmt_dur(time.time() - stats.start))], title="Summary", color=CY):
            print(l)

        ok_rows = [r for r in probe_rows if str(r["code"]) == "200"]
        other_rows = [r for r in probe_rows if str(r["code"]) != "200"]
        if ok_rows:
            print()
            print(rule("200 OK (%d)" % len(ok_rows), W=UW(), lab=C_HIT))
            rows_ = [[r["scheme"].upper(), r["host"], r["ip"], r.get("cdn", "")] for r in ok_rows[:300]]
            for l in render_table([{"h": "Proto", "max": 6, "prio": 3}, {"h": "Subdomain", "max": 34, "prio": 1},
                                  {"h": "IP", "max": 15, "prio": 4}, {"h": "CDN/Server", "max": 16, "prio": 2}],
                                 rows_):
                print(l)
        if other_rows:
            print()
            print(rule("other matched codes (%d)" % len(other_rows), W=UW(), lab=YL))
            rows_ = [[r["scheme"].upper(), r["host"], r["ip"], str(r["code"]), r.get("cdn", "")]
                    for r in other_rows[:300]]
            for l in render_table([{"h": "Proto", "max": 6, "prio": 3}, {"h": "Subdomain", "max": 30, "prio": 1},
                                  {"h": "IP", "max": 15, "prio": 4},
                                  {"h": "Code", "max": 24, "prio": 2, "color": _code_color},
                                  {"h": "CDN/Server", "max": 16, "prio": 5}], rows_):
                print(l)
        if stats.other_samples:
            print()
            print(rule("other live responses (not matched)", W=UW(), lab=C_OTHER))
            items = sorted(stats.other_samples.items(), key=lambda kv: -stats.by_code.get(kv[0], 0))[:10]
            rows_ = [[c, str(stats.by_code.get(c, 0)), ", ".join(s[:3])] for c, s in items]
            for l in render_table([{"h": "Code", "max": 24, "color": _code_color}, {"h": "Count", "max": 7, "align": "r"},
                                  {"h": "Sample hosts", "max": 50}], rows_):
                print(l)

    if discovery_status:
        note("%d discovery record(s) autosaved → %s and %s" % discovery_status[:3])
        if discovery_status[3]:
            warn("Discovery autosave error: %s" % discovery_status[3])
    if live_status:
        note("%d live-probe match(es) autosaved → %s and %s" % live_status[:3])
        if live_status[3]:
            warn("Probe autosave error: %s" % live_status[3])

    print()
    if confirm("Export the full discovered list%s?" % (" + live-probe results" if probe_rows else ""), default=True):
        paths = export_rows([{"host": d} for d in found], ["host"], domain, "subdomains")
        for p in paths:
            ok("Saved (all discovered) → %s" % p)
        if probe_rows:
            paths2 = export_rows(probe_rows, ["scheme", "host", "ip", "code", "provider", "cdn"], domain,
                                "subdomains_live")
            for p in paths2:
                ok("Saved (live-probe matches) → %s" % p)
        write_legacy(sorted(found), LEGACY_SUBS)
    pause()


# ──────────────────────────────────────────────────────────────────────────────
#  18.  TOOL — DOSU GLOBAL KEYWORD DOMAIN DISCOVERY (PASSIVE SOURCES)
# ──────────────────────────────────────────────────────────────────────────────
def _dosu_clean_host(value):
    """Extract a valid hostname from a URL or hostname-like value."""
    host = _url_host(value) if "://" in str(value) or "/" in str(value) else str(value)
    host = str(host or "").strip().lower().strip(".").lstrip("*.")
    return host if is_domain(host) else ""


def _dosu_keyword_match(host, keyword):
    # Match anywhere in the hostname, including prefixes, suffixes and labels;
    # do not match URL paths or query strings.
    return bool(host and keyword.lower() in host.lower())


def _dosu_crtsh(keyword):
    """Search CT names once with an infix wildcard; CT covers cert-observed names only."""
    out = set()
    data = _subdomain_fetch("https://crt.sh/", params={"q": "%" + keyword + "%", "output": "json"},
                            as_json=True, timeout=30)
    if isinstance(data, list):
        for row in data:
            if not isinstance(row, dict):
                continue
            for raw in str(row.get("name_value", "")).splitlines():
                host = _dosu_clean_host(raw)
                if _dosu_keyword_match(host, keyword):
                    out.add(host)
    return out


def _dosu_urlscan(keyword):
    """Use one combined public-search query and bounded pagination per keyword."""
    out = set()
    errors = []
    query = "domain.keyword:/.*" + keyword + ".*/ OR page.domain.keyword:/.*" + keyword + ".*/"
    search_after = None
    for _page in range(2):
        params = {"q": query, "size": 100}
        if search_after:
            params["search_after"] = search_after
        try:
            data = _subdomain_fetch("https://urlscan.io/api/v1/search/", params=params,
                                    as_json=True, timeout=20)
            if not isinstance(data, dict):
                break
            rows = data.get("results", [])
            for row in rows:
                if not isinstance(row, dict):
                    continue
                page, task = row.get("page") or {}, row.get("task") or {}
                for val in (page.get("domain"), page.get("url"), task.get("domain"), task.get("url")):
                    host = _dosu_clean_host(val) if val else ""
                    if _dosu_keyword_match(host, keyword):
                        out.add(host)
            if not data.get("has_more") or not rows:
                break
            sort = rows[-1].get("sort") if isinstance(rows[-1], dict) else None
            if not sort:
                break
            search_after = ",".join(map(str, sort))
        except Exception as exc:
            errors.append(str(exc)[:90])
            break
    if not out and errors:
        raise RuntimeError("urlscan: " + "; ".join(errors[:2]))
    return out


def _dosu_wayback(keyword):
    """Search archived URL records; this is an archive, not a complete DNS index."""
    data = _subdomain_fetch("https://web.archive.org/cdx/search/cdx",
        params={"url": "*" + keyword + "*", "output": "json", "fl": "original",
                "collapse": "urlkey", "limit": 5000}, timeout=30)
    out = set()
    for line in str(data).splitlines():
        try:
            row = json.loads(line)
        except Exception:
            continue
        val = row[0] if isinstance(row, list) and row else (row.get("original", "") if isinstance(row, dict) else "")
        h = _dosu_clean_host(val) if val else ""
        if _dosu_keyword_match(h, keyword):
            out.add(h)
    return out


def _dosu_commoncrawl(keyword):
    """Search several recent Common Crawl indexes rather than just one snapshot."""
    indexes = _subdomain_fetch("https://index.commoncrawl.org/collinfo.json", as_json=True, timeout=15)
    if not isinstance(indexes, list) or not indexes:
        raise RuntimeError("Common Crawl index list unavailable")
    out = set()
    errors = []
    # A few recent indexes increase historical coverage while bounding request load.
    for item in indexes[:3]:
        index_id = str(item.get("id", "")) if isinstance(item, dict) else ""
        if not index_id:
            continue
        base = "https://index.commoncrawl.org/" + index_id + "-index"
        try:
            data = _subdomain_fetch(base, params={"url": "*" + keyword + "*", "output": "json",
                "filter": "status:200", "collapse": "urlkey", "showNumPages": "false"}, timeout=25)
            for line in str(data).splitlines():
                try:
                    row = json.loads(line)
                except Exception:
                    continue
                h = _dosu_clean_host(row.get("url", ""))
                if _dosu_keyword_match(h, keyword):
                    out.add(h)
                if len(out) >= 10000:
                    return out
        except Exception as exc:
            errors.append(str(exc)[:80])
        time.sleep(0.2)
    if not out and errors:
        raise RuntimeError("Common Crawl: " + "; ".join(errors[:2]))
    return out


def _dosu_otx(keyword):
    """Search OTX pulse indicators; results depend on its public index."""
    data = _subdomain_fetch("https://otx.alienvault.com/api/v1/search/pulses/",
                            params={"q": keyword, "limit": 100}, as_json=True, timeout=20)
    out = set()
    if not isinstance(data, dict):
        return out
    for pulse in data.get("results", []):
        for indicator in pulse.get("indicators", []) if isinstance(pulse, dict) else []:
            val = indicator.get("indicator", "") if isinstance(indicator, dict) else ""
            h = _dosu_clean_host(val)
            if _dosu_keyword_match(h, keyword):
                out.add(h)
    return out


def _dosu_search_engine(keyword, engine="duckduckgo"):
    """Best-effort public web search; unwrap redirect URLs before hostname extraction."""
    queries = [
        '"' + keyword + '" domain OR hostname OR subdomain',
        '"' + keyword + '" DNS OR certificate',
    ]
    out = set()
    errors = []
    host_pattern = r"(?i)(?:https?://)?(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"
    for query in queries:
        try:
            if engine == "duckduckgo":
                url = "https://html.duckduckgo.com/html/"
                page = _subdomain_fetch(url, params={"q": query, "kl": "us-en"}, timeout=20)
            else:
                url = "https://www.bing.com/search"
                page = _subdomain_fetch(url, params={"q": query, "count": 50}, timeout=20)
            decoded = unescape(str(page))
            # Search providers often wrap result URLs in redirect parameters such as
            # uddg=... or url=...; unwrap and URL-decode them before matching hosts.
            expanded = [decoded]
            hrefs = re.findall(r"(?is)href\s*=\s*[\"\']([^\"\']+)", decoded)
            for href in hrefs:
                candidate_url = href
                for _ in range(3):
                    expanded.append(candidate_url)
                    parsed = urllib.parse.urlsplit(candidate_url if "://" in candidate_url else "https://placeholder.invalid/" + candidate_url.lstrip("/"))
                    params = urllib.parse.parse_qs(parsed.query)
                    next_values = []
                    for key in ("uddg", "url", "u", "target", "r"):
                        next_values.extend(params.get(key, []))
                    if not next_values:
                        decoded_url = urllib.parse.unquote(candidate_url)
                        if decoded_url == candidate_url:
                            break
                        candidate_url = decoded_url
                    else:
                        candidate_url = urllib.parse.unquote(next_values[0])
            candidates = set()
            for chunk in expanded:
                candidates.update(re.findall(host_pattern, urllib.parse.unquote(chunk)))
            for candidate in candidates:
                h = _dosu_clean_host(candidate)
                if h and _dosu_keyword_match(h, keyword):
                    out.add(h)
            time.sleep(0.3)
        except Exception as exc:
            errors.append(str(exc)[:90])
    if not out and errors:
        raise RuntimeError(engine + ": " + "; ".join(errors[:2]))
    return out


def _dosu_duckduckgo(keyword):
    return _dosu_search_engine(keyword, "duckduckgo")


def _dosu_bing(keyword):
    return _dosu_search_engine(keyword, "bing")


def _dosu_google_result_hosts(data, keyword):
    """Extract relevant hosts from structured Google CSE items, including snippet matches."""
    out = set()
    if not isinstance(data, dict):
        return out
    term = str(keyword or "").lower()
    for item in data.get("items", []) or []:
        if not isinstance(item, dict):
            continue
        host = _dosu_clean_host(item.get("link", ""))
        if not host:
            continue
        context = (str(item.get("title", "")) + " " + str(item.get("snippet", ""))).lower()
        if _dosu_keyword_match(host, term) or (term and term in context):
            out.add(host)
    return out


def _dosu_google_cse(keyword):
    """Optional Google Custom Search JSON API source for existing API customers."""
    api_key = os.environ.get("GOOGLE_CSE_API_KEY", "").strip()
    engine_id = os.environ.get("GOOGLE_CSE_CX", "").strip()
    if not api_key or not engine_id:
        raise RuntimeError("set GOOGLE_CSE_API_KEY and GOOGLE_CSE_CX to enable optional Google CSE")
    url = "https://www.googleapis.com/customsearch/v1"
    params = {
        "key": api_key,
        "cx": engine_id,
        "q": '"%s" domain OR hostname OR subdomain OR DNS' % keyword,
        "num": 10,
    }
    response = None
    try:
        response = requests.get(url, params=params,
            headers={"User-Agent": "FinderX/%s (passive hostname research)" % __version__}, timeout=20)
        if response.status_code == 429:
            raise RuntimeError("Google CSE quota/rate limit reached (HTTP 429)")
        response.raise_for_status()
        data = response.json()
    except RuntimeError:
        raise
    except requests.exceptions.HTTPError:
        status = response.status_code if response is not None else "unknown"
        raise RuntimeError("Google CSE HTTP %s; check API access, engine ID, and quota" % status)
    except requests.exceptions.RequestException as exc:
        raise RuntimeError("Google CSE network error (%s)" % exc.__class__.__name__)
    except ValueError:
        raise RuntimeError("Google CSE returned invalid JSON")
    if isinstance(data, dict) and isinstance(data.get("error"), dict):
        message = str(data["error"].get("message", "request rejected"))[:120]
        raise RuntimeError("Google CSE: " + message)
    return _dosu_google_result_hosts(data, keyword)



def _dosu_dnsniffer(keyword):
    """Search DNSniffer's global domain and hostname indexes with pagination."""
    out = set()
    api_key = os.environ.get("DNSNIFFER_API_KEY", "").strip()
    headers = {"Accept": "application/json"}
    if api_key:
        headers["Authorization"] = "Bearer " + api_key

    endpoints = [
        ("domains", "https://dnsniffer.com/api/v1/domains",
         {"q": "*" + keyword + "*", "limit": 1000}),
    ]
    if len(keyword) >= 3:
        endpoints.append(("subdomains", "https://dnsniffer.com/api/v1/subdomains/search",
                          {"q": keyword, "limit": 1000}))

    for kind, url, base_params in endpoints:
        cursor = None
        for _page in range(5):
            params = dict(base_params)
            if cursor:
                params["cursor"] = cursor
            response = requests.get(url, params=params, headers=headers, timeout=20)
            if response.status_code == 429:
                raise RuntimeError("DNSniffer HTTP 429 rate limited; retry later")
            if response.status_code in (401, 403):
                raise RuntimeError("DNSniffer API key required/rejected; set DNSNIFFER_API_KEY")
            if response.status_code >= 500:
                raise RuntimeError("DNSniffer server HTTP %s" % response.status_code)
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError:
                raise RuntimeError("DNSniffer returned invalid JSON")
            if not isinstance(payload, dict):
                raise RuntimeError("DNSniffer returned an unexpected response")
            rows = payload.get("data", [])
            if not isinstance(rows, list):
                raise RuntimeError("DNSniffer response schema changed: expected data[]")
            for row in rows:
                if not isinstance(row, dict):
                    continue
                raw_host = (row.get("name") or row.get("fqdn") or row.get("domain") or row.get("hostname") or "")
                host = _dosu_clean_host(raw_host)
                if host and _dosu_keyword_match(host, keyword):
                    out.add(host)
            meta = payload.get("meta") or {}
            if not isinstance(meta, dict) or not meta.get("has_more"):
                break
            next_cursor = meta.get("next_cursor")
            if not next_cursor or next_cursor == cursor:
                break
            cursor = next_cursor
    return out


def _dosu_rootcrawl(keyword):
    """Use RootCrawl only for domain-shaped keywords; it is an archive, not a global keyword index."""
    if "." not in keyword or not is_domain(keyword):
        raise RuntimeError("RootCrawl accepts a domain archive lookup, not a global keyword query")
    return _src_rootcrawl_homepage_links(keyword)


def _dosu_dnsniffer_subdomains(keyword):
    """Use DNSniffer's authenticated domain subdomain endpoint when the keyword is a domain."""
    if "." not in keyword or not is_domain(keyword):
        raise RuntimeError("DNSniffer subdomain endpoint requires a root domain; use its keyword index for plain terms")
    return _src_dnsniffer(keyword)


DOSU_SOURCES = [
    ("crt.sh · Certificate Transparency", _dosu_crtsh),
    ("urlscan · hostname search", _dosu_urlscan),
    ("AlienVault OTX", _dosu_otx),
    ("DuckDuckGo · public web search", _dosu_duckduckgo),
    ("Bing · public web search (best effort)", _dosu_bing),
]


def tool_dosu():
    mini_header("DOSU · Deep Keyword Domain Finder", "v5.2.1 · passive public indexes · DNS enrichment")
    raw = ask("Keyword(s), comma-separated", "robi, grameenphone, airtel")
    # Accept comma/newline separated input, normalize, and preserve input order.
    keywords = list(dict.fromkeys(
        re.sub(r"[^a-zA-Z0-9-]", "", item.strip()).lower().strip("-")
        for item in re.split(r"[,\n;]+", raw or "")
        if item.strip()
    ))
    keywords = [k for k in keywords if len(k) >= 2]
    if not keywords:
        bad("Enter at least one keyword (2+ letters/digits), e.g. robi, airtel.")
        pause(); return
    if len(keywords) > 20:
        warn("To keep public sources responsive, one run is limited to 20 keywords. Using the first 20.")
        keywords = keywords[:20]
    search_label = ", ".join(keywords)
    file_label = "-".join(keywords[:3]) + ("-plus" if len(keywords) > 3 else "")
    add_history("Dosu", search_label, "global passive multi-keyword discovery")
    note("Keywords: %s" % search_label)
    note("Searching passive public indexes. Hostnames stay hidden while search and DNS enrichment run; the complete results appear afterward.")
    note("Other passive sources are best-effort and may be rate-limited; archived URL indexes are not complete DNS databases.")
    google_key_set = bool(os.environ.get("GOOGLE_CSE_API_KEY", "").strip())
    google_cx_set = bool(os.environ.get("GOOGLE_CSE_CX", "").strip())
    if google_key_set and google_cx_set:
        note("Optional Google Custom Search is configured; its quota and account eligibility apply.")
    else:
        note("Optional Google Custom Search needs GOOGLE_CSE_API_KEY + GOOGLE_CSE_CX; direct Google-page scraping is not used.")
    note("HTTP/HTTPS/WS/WSS/UDP scanning is offered only after discovery completes and you choose it.")
    print()
    print(rule("DNS ENRICHMENT PROFILE", W=UW(), lab=CY))
    print("  1  Fast      A + AAAA + CNAME (quick IP/provider pass)")
    print("  2  Standard  A + AAAA + CNAME + MX + NS + TXT + SOA + CAA")
    print("  3  Full      Standard + SRV + HTTPS + SVCB + DS + DNSKEY + TLSA + SSHFP + NAPTR + LOC + OPENPGPKEY")
    dns_mode = ask("Select DNS profile [1/2/3]", "2").strip()
    if dns_mode not in ("1", "2", "3"):
        dns_mode = "2"
    if dns_mode == "1":
        dns_types = ("A", "AAAA", "CNAME")
    elif dns_mode == "3":
        dns_types = ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA", "SRV", "HTTPS", "SVCB", "DS", "DNSKEY", "TLSA", "SSHFP", "NAPTR", "LOC", "OPENPGPKEY")
    else:
        dns_types = ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA")
    note("DNS profile: %s · %d record types" % ({"1":"Fast", "2":"Standard", "3":"Full"}[dns_mode], len(dns_types)))

    found, source_for, keyword_for, lock = set(), {}, {}, threading.Lock()
    tasks = []
    search_sources = list(DOSU_SOURCES)
    if google_key_set and google_cx_set:
        search_sources.append(("Google CSE", _dosu_google_cse))
    for keyword in keywords:
        for source_name, source_fn in search_sources:
            task_label = "%s · %s" % (keyword, source_name)
            tasks.append((task_label, (lambda fn=source_fn, kw=keyword: fn(kw))))

    def on_result(task_name, result):
        if not result.get("ok") or not result.get("res"):
            return
        # Task labels start with the searched keyword; keep provenance per result.
        task_keyword = task_name.split(" · ", 1)[0]
        source_label = task_name.split(" · ", 1)[1] if " · " in task_name else task_name
        with lock:
            for raw_host in result["res"]:
                host = _dosu_clean_host(raw_host)
                if not host:
                    continue
                matched = [kw for kw in keywords if _dosu_keyword_match(host, kw)]
                # Structured Google results are relevant when the keyword occurs
                # in the title/snippet, even if it is absent from the hostname.
                if not matched and source_label == "Google CSE":
                    matched = [task_keyword]
                if not matched:
                    continue
                found.add(host)
                source_for.setdefault(host, set()).add(source_label)
                keyword_for.setdefault(host, set()).update(matched)

    def progress(done, total):
        with lock:
            n = len(found)
        return "%d keyword(s) · queries %d/%d · %s candidate hostnames" % (
            len(keywords), done, total, fmt_num(n))

    board = run_board(tasks, workers=min(5, max(1, len(tasks))),
                      title="Dosu multi-keyword discovery", on_result=on_result,
                      compact=True, progress_fn=progress)
    success = sum(1 for r in board.values() if r.get("ok"))
    failed = len(board) - success
    if not found:
        warn("No matching hostnames returned. A source may be rate-limited or may not index these terms.")
        for name, res in board.items():
            if not res.get("ok"):
                note("%s: %s" % (name, str(res.get("error", "unavailable"))[:100]))
            elif not res.get("res"):
                note("%s: completed, but the public index returned no matching hostnames." % name)
        if confirm("Export source diagnostics even though no hosts were found?", default=False):
            diag = [{"source": name, "ok": bool(res.get("ok")),
                     "count": len(res.get("res", [])) if isinstance(res.get("res"), (list, set, tuple)) else 0,
                     "error": str(res.get("error", ""))[:240]} for name, res in board.items()]
            for path in export_rows(diag, ["source", "ok", "count", "error"], file_label, "dosu_diagnostics"):
                ok("Saved diagnostics → %s" % path)
        pause(); return

    hosts = sorted(found)
    note("Resolving DNS/IP and identifying provider/CDN for %s unique hostnames…" % fmt_num(len(hosts)))
    result_map = {}

    def enrich(host):
        # Query DNS record types directly through public DoH. This is deliberately
        # separate from keyword discovery: records enrich known hosts, but cannot
        # enumerate every globally existing hostname by themselves.
        record_values = {}
        # Independent DNS record queries run concurrently to reduce per-host delay.
        def query_type(rtype):
            result = doh_query(host, rtype, resolver="Cloudflare", timeout=1.8)
            values = _dns_answer_values(result, rtype)
            return rtype, list(dict.fromkeys(values)) if values else []
        # Avoid creating a large nested pool for every hostname on low-memory phones.
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, max(1, len(dns_types)))) as type_pool:
            for rtype, values in type_pool.map(query_type, dns_types):
                if values:
                    record_values[rtype] = values
        a_values = record_values.get("A", [])
        aaaa_values = record_values.get("AAAA", [])
        ip = a_values[0] if a_values else (resolve_v4(host) or (aaaa_values[0] if aaaa_values else ""))
        provider = RANGES.lookup(ip) if ip and is_ipv4(ip) else None
        # Always inspect CNAMEs, even if no A record exists; that was a blind spot
        # in the previous enrichment path and matters for CDN/provider hints.
        try:
            chain = cname_chain(host, maxd=4)
            chain_values = list(chain) if isinstance(chain, (list, tuple, set)) else ([str(chain)] if chain else [])
        except Exception:
            chain_values = []
        cname_values = list(record_values.get("CNAME", [])) + chain_values
        cname_values = list(dict.fromkeys(str(x).strip().rstrip(".") for x in cname_values if str(x).strip()))
        low = " ".join(cname_values).lower()
        cdn = ""
        for token, label in (("cloudfront.net", "CloudFront"), ("cloudflare", "Cloudflare"),
                             ("akamaiedge", "Akamai"), ("akamai", "Akamai"),
                             ("azureedge", "Azure Front Door"), ("trafficmanager", "Azure"),
                             ("fastly", "Fastly"), ("edgekey", "Akamai"), ("edgesuite", "Akamai"),
                             ("googlehosted", "Google"), ("vercel", "Vercel"), ("netlify", "Netlify")):
            if token in low:
                cdn = label
                break
        if not cdn and provider:
            cdn = prov_name(provider)
        found_types = [t for t in dns_types if record_values.get(t)]
        return {"domain": host, "ip": ip or "",
                "provider_cdn": cdn or (prov_name(provider) if provider else ""),
                "dns_types": ", ".join(found_types),
                "dns_a": "; ".join(record_values.get("A", [])),
                "dns_aaaa": "; ".join(record_values.get("AAAA", [])),
                "dns_cname": "; ".join(cname_values),
                "dns_mx": "; ".join(record_values.get("MX", [])),
                "dns_ns": "; ".join(record_values.get("NS", [])),
                "dns_txt": "; ".join(record_values.get("TXT", [])),
                "dns_soa": "; ".join(record_values.get("SOA", [])),
                "dns_caa": "; ".join(record_values.get("CAA", [])),
                "dns_srv": "; ".join(record_values.get("SRV", [])),
                "dns_https": "; ".join(record_values.get("HTTPS", [])),
                "dns_svcb": "; ".join(record_values.get("SVCB", [])),
                "dns_other": json.dumps({k:v for k,v in record_values.items() if k not in ("A","AAAA","CNAME","MX","NS","TXT","SOA","CAA","SRV","HTTPS","SVCB")}, ensure_ascii=False),
                "keywords": ", ".join(sorted(keyword_for.get(host, set()))),
                "sources": ", ".join(sorted(source_for.get(host, set())))}

    def enrich_worker(host):
        return enrich(host)

    def on_enriched(host, entry):
        if entry.get("ok") and isinstance(entry.get("res"), dict):
            with lock:
                result_map[host] = entry["res"]

    def enrich_progress(done, total):
        return "DNS enrichment %d/%d · %s candidate hostnames" % (
            done, total, fmt_num(total))

    enrich_tasks = [(host, (lambda h=host: enrich_worker(h))) for host in hosts]
    enrich_board = run_board(
        enrich_tasks,
        workers=min(32, max(8, auto_threads(len(hosts)))),
        title="DOSU DNS enrichment",
        on_result=on_enriched,
        compact=True,
        progress_fn=enrich_progress,
    )
    rows_out = [result_map[h] for h in hosts if h in result_map]
    clear()
    mini_header("DOSU · Complete Results", search_label)
    print()
    ok("Dosu finished · %s unique hostname(s) · %d/%d discovery queries answered%s." %
       (fmt_num(len(rows_out)), success, len(tasks), (" · %d unavailable" % failed) if failed else ""))
    print(rule("domain / subdomain  |  IP  |  provider / CDN  |  DNS types", W=UW(), lab=CY))
    table_rows = [[r["domain"], r["ip"] or "—", r["provider_cdn"] or "Unknown", r["dns_types"] or "—"] for r in rows_out]
    for line in render_table([{"h":"Domain / Subdomain","max":34,"prio":1},
                              {"h":"IP","max":16,"prio":2},
                              {"h":"Provider / CDN","max":18,"prio":3},
                              {"h":"DNS types","max":28,"prio":4}], table_rows):
        print(line)
    note("Keyword matches and source provenance are included in the exported files.")
    if confirm("Export Dosu results?", default=True):
        paths = export_rows(rows_out, ["domain", "ip", "provider_cdn", "dns_types", "dns_a", "dns_aaaa", "dns_cname", "dns_mx", "dns_ns", "dns_txt", "dns_soa", "dns_caa", "dns_srv", "dns_https", "dns_svcb", "dns_other", "keywords", "sources"],
                            file_label, "dosu_results")
        for path in paths:
            ok("Saved → %s" % path)
    if confirm("Open FinderX scanner for these results?", default=False):
        endpoints = endpoint_menu()
        ts = TargetSet([ListSeg(hosts, file_label)])
        note("Protocol selection uses FinderX's existing endpoint menu and current scanner rules/settings.")
        if confirm("Start scan of %s domains × %s selected endpoints?" % (fmt_num(ts.count), len(endpoints)), default=True):
            _run_generic_scan(ts, endpoints, "Dosu scan · " + file_label,
                              "%d domains · keywords: %s" % (ts.count, search_label),
                              is_domain_mode=True,
                              checkpoint_key="dosu:" + hashlib.sha1(search_label.encode("utf-8")).hexdigest()[:12] + ":" + str(len(hosts)))
    pause()


# ──────────────────────────────────────────────────────────────────────────────
#  18.  SETTINGS & HISTORY SCREENS
# ──────────────────────────────────────────────────────────────────────────────
def tool_settings():
    while True:
        mini_header("Settings")
        print()
        rows_ = [
            ["1", "Match rule set", CFG["rules"]],
            ["2", "Threads (0 auto; 1–500 custom)",
             ("auto (%d now)" % auto_threads(100000) if not CFG["threads"] else str(CFG["threads"]))],
            ["3", "Timeout (sec)", str(CFG["timeout"])],
            ["4", "HTTP method", CFG["method"]],
            ["5", "Custom User-Agent", CFG["user_agent"][:40] + "…"],
            ["6", "Custom Host header", CFG["host_header"] or "(none)"],
            ["7", "Treat SSL errors as hit", str(CFG["ssl_err_hit"]) + "  (keep off; use a reverse-host instead)"],
            ["8", "Animations", str(CFG["animations"])],
            ["9", "Export format", CFG["export"]],
            ["10", "Write legacy .txt files", str(CFG["legacy_files"])],
            ["11", "Port scan timeout (sec)", str(CFG["port_timeout"])],
            ["12", "Force display width", (str(CFG["force_width"]) if CFG["force_width"] else "auto (%d now)" % UW())],
            ["13", "Live-save hits instantly", str(CFG["live_save"])],
            ["14", "Auto-pause/resume on disconnect", str(CFG["auto_pause_offline"])],
            ["15", "Retry transient scan failures (0–3)", str(CFG["retries"])],
        ]
        for l in render_table([{"h": "#", "max": 3}, {"h": "Setting", "max": 28}, {"h": "Value", "max": 40}], rows_):
            print(l)
        note("Custom rule codes: %s" % ", ".join(str(c) for c in sorted(CFG.get("custom_codes") or [])))
        note("Choose option 2: enter 1–500 workers; custom values are passed to the scan pool. Start around 50–100 on Android and raise gradually.")
        note("Higher concurrency can trigger target/provider rate limits; HTTP 429 responses are not retried.")
        note("Speed is completed requests/sec: timeout-heavy targets occupy workers; set retries to 0 and timeout to 2–3s for a faster first-pass scan.")
        note("Offline auto-pause tests Google/Cloudflare HTTPS endpoints; after 4 failed checks over ~45s it pauses, then auto-resumes when reachable.")
        print("\n   %s[0] Back%s" % (MU, RST))
        v = prompt().strip().lower()
        if v in ("0", "b", "back", ""):
            return
        try:
            if v == "1":
                CFG["rules"] = choose("Rule set", [
                    ("official", "Official (recommended)", "200,301,303,401,402,403,404,407,421 — one set for every host"),
                    ("provider_strict", "Provider-strict", "Cloudflare/CloudFront get their own narrower official codes"),
                    ("2xx", "2xx only", "only pure success responses"),
                    ("live", "Any live response", "anything that answers (100-599) counts as a hit"),
                    ("custom", "Custom status codes", "pick your own list"),
                ], default="official", back=False)
                if CFG["rules"] == "custom":
                    codes = ask("Comma-separated status codes", "e.g. 200,301,303,401,402,403,404,407,421",
                              default=",".join(str(c) for c in DEFAULT_HIT_CODES))
                    CFG["custom_codes"] = sorted(set(int(x) for x in re.findall(r"\d+", codes))) or list(DEFAULT_HIT_CODES)
            elif v == "2":
                nthreads = int(ask("Worker threads (0 = auto, 1–500 = custom)", default=str(CFG["threads"])))
                if not 0 <= nthreads <= 500:
                    raise ValueError("threads must be between 0 and 500")
                CFG["threads"] = nthreads
            elif v == "3":
                timeout_value = float(ask("Timeout seconds (0.5–60)", default=str(CFG["timeout"])))
                if not 0.5 <= timeout_value <= 60:
                    raise ValueError("timeout must be between 0.5 and 60 seconds")
                CFG["timeout"] = timeout_value
            elif v == "4":
                CFG["method"] = choose("HTTP method", [("GET", "GET", ""), ("HEAD", "HEAD", "faster, no body")],
                                      default="GET", back=False)
            elif v == "5":
                CFG["user_agent"] = ask("User-Agent string", default=CFG["user_agent"])
            elif v == "6":
                CFG["host_header"] = ask("Host header override (blank = none)", allow_empty=True,
                                        default=CFG["host_header"])
            elif v == "7":
                CFG["ssl_err_hit"] = confirm("Count SSL errors as a hit?", default=CFG["ssl_err_hit"])
            elif v == "8":
                CFG["animations"] = confirm("Enable animations?", default=CFG["animations"])
            elif v == "9":
                CFG["export"] = choose("Export format", [("txt", "Formatted TXT", "Readable grouped result report"),
                                                        ("json", "Formatted JSON", "Structured JSON with metadata and results"),
                                                        ("csv", "CSV", ""), ("all", "TXT + JSON + CSV", "")],
                                      default="txt", back=False)
            elif v == "10":
                CFG["legacy_files"] = confirm("Also append legacy active_ips.txt / subdomains.txt?",
                                             default=CFG["legacy_files"])
            elif v == "11":
                CFG["port_timeout"] = float(ask("Port scan socket timeout (sec)", default=str(CFG["port_timeout"])))
            elif v == "12":
                note("If the screen duplicates/wraps oddly on your phone, your terminal app is")
                note("misreporting its width. Set a fixed number of columns here to lock it —")
                note("try something like 36-44 on a phone. 0 = auto-detect (default).")
                CFG["force_width"] = int(ask("Fixed width in columns (0 = auto)", default=str(CFG["force_width"])))
            elif v == "13":
                CFG["live_save"] = confirm("Save each hit to disk the instant it's found?", default=CFG["live_save"])
            elif v == "14":
                CFG["auto_pause_offline"] = confirm(
                    "Auto-pause a running scan when the internet drops, and resume once it's back?",
                    default=CFG["auto_pause_offline"])
            elif v == "15":
                retries = int(ask("Retry transient connection errors (0–3)", default=str(CFG["retries"])))
                if not 0 <= retries <= 3:
                    raise ValueError("retries must be between 0 and 3")
                CFG["retries"] = retries
            else:
                bad("Invalid option.")
                continue
            CFG.save()
            ok("Saved.")
            nap(0.2)
        except Back:
            continue
        except Exception as e:
            bad("Invalid value: %s" % e)


def tool_history():
    mini_header("Scan History")
    h = load_history()
    if not h:
        warn("No history yet.")
        pause()
        return
    print()
    rows_ = [[it["time"], it["tool"], it["target"][:38], it.get("info", "")] for it in h[:40]]
    for l in render_table([{"h": "Time", "max": 16, "prio": 1}, {"h": "Tool", "max": 16, "prio": 2},
                          {"h": "Target", "max": 38, "prio": 3}, {"h": "Info", "max": 20, "prio": 4}], rows_):
        print(l)
    pause()


def tool_provider_info():
    mini_header("Merged Provider CIDR Database")
    print()
    for key, p in PROVIDERS.items():
        synced = ("synced %s · %s" % (p["synced"], p["source"])) if p["synced"] else p["source"]
        lines = [kv("Networks (v4)", str(len(p["v4"]))), kv("Networks (v6)", str(len(p["v6"]))),
                kv("Total IPv4 addr", fmt_num(RANGES.count(key))), kv("Source", synced)]
        for l in box(lines, title=p["name"], color=p["color"]):
            print(l)
    external_rows = _provider_db_list()
    known_slugs = {k[4:] for k in PROVIDERS if k.startswith("ext_") and
                   (PROVIDERS[k].get("v4") or PROVIDERS[k].get("v6"))}
    external_only = [r for r in external_rows if r[0] not in known_slugs]
    if external_only:
        print()
        note("External provider database · %s additional providers · %s CIDR records" %
             (fmt_num(len(external_only)),
              fmt_num(sum(int(r[2] or 0) + int(r[3] or 0) for r in external_only))))
        for row in external_only:
            print("  %s · IPv4 %s · IPv6 %s · %s" %
                  (row[1], fmt_num(row[2]), fmt_num(row[3]), "ERROR" if row[5] else "OK"))
    note("External DB ranges remain indexed separately and are available to provider lookup, scan selection and CDN attribution.")
    note("BGP routes are supplemental observations, not provider allowlists; a provider may announce shared or changing edge space.")
    pause()



# ──────────────────────────────────────────────────────────────────────────────
#  18B.  EXTERNAL PROVIDER INTELLIGENCE DATABASE
# ──────────────────────────────────────────────────────────────────────────────
_PROVIDER_REPO = "https://raw.githubusercontent.com/rezmoss/cloud-provider-ip-addresses/main"
_PROVIDER_MIRRORS = [
    "https://cdn.jsdelivr.net/gh/rezmoss/cloud-provider-ip-addresses@main",
    "https://fastly.jsdelivr.net/gh/rezmoss/cloud-provider-ip-addresses@main",
]


def _provider_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(EXTERNAL_PROVIDER_DB), timeout=30)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_meta (
        slug TEXT PRIMARY KEY, name TEXT NOT NULL, ipv4_count INTEGER DEFAULT 0,
        ipv6_count INTEGER DEFAULT 0, source TEXT DEFAULT 'GitHub dataset',
        updated_at TEXT DEFAULT '', last_error TEXT DEFAULT '')""")
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_cidrs (
        slug TEXT NOT NULL, family INTEGER NOT NULL, cidr TEXT NOT NULL,
        PRIMARY KEY(slug, family, cidr))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_provider_family ON provider_cidrs(slug, family)")
    conn.execute("""CREATE TABLE IF NOT EXISTS provider_ranges_numeric (
        slug TEXT NOT NULL, family INTEGER NOT NULL, start_int TEXT NOT NULL,
        end_int TEXT NOT NULL, cidr TEXT NOT NULL,
        PRIMARY KEY(slug,family,cidr))""")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_provider_numeric_lookup ON provider_ranges_numeric(family,start_int,end_int)")
    conn.commit()
    return conn


def _provider_fetch_text(path, timeout=25):
    errors = []
    for root in [_PROVIDER_REPO] + _PROVIDER_MIRRORS:
        try:
            r = requests.get(root + "/" + path, headers={"User-Agent": UA_DEFAULT},
                             timeout=timeout, stream=True)
            r.raise_for_status()
            chunks, size = [], 0
            for chunk in r.iter_content(65536, decode_unicode=True):
                if not chunk:
                    continue
                if isinstance(chunk, bytes):
                    chunk = chunk.decode("utf-8", "replace")
                size += len(chunk)
                if size > 25 * 1024 * 1024:
                    raise ValueError("provider feed exceeds 25 MB safety limit")
                chunks.append(chunk)
            return "".join(chunks)
        except Exception as exc:
            errors.append(str(exc)[:100])
        finally:
            try:
                r.close()
            except Exception:
                pass
    raise RuntimeError("; ".join(errors) or "download failed")


def _provider_parse_feed(text, family):
    found = set()
    for raw in str(text or "").splitlines():
        raw = raw.strip().split("#", 1)[0].strip()
        if not raw:
            continue
        try:
            net = ipaddress.ip_network(raw, strict=False)
            if net.version == family and net.is_global:
                found.add(str(net))
        except ValueError:
            continue
    return sorted(found, key=lambda x: (int(ipaddress.ip_network(x).network_address),
                                         ipaddress.ip_network(x).prefixlen))


def _provider_repo_update(force=False):
    """Download provider metadata + per-provider feeds; keep old rows on failed provider."""
    summary = http_json(_PROVIDER_REPO + "/summary.json", timeout=30)
    providers = summary.get("providers") or {}
    if not providers:
        raise RuntimeError("repository summary has no provider list")
    conn = _provider_db()
    updated, unchanged, failed = [], [], []
    try:
        existing = {r[0]: r[1] for r in conn.execute(
            "SELECT slug, updated_at FROM provider_meta").fetchall()}
        stamp = str(summary.get("generated") or time.strftime("%Y-%m-%dT%H:%M:%S"))
        if not force and existing and all(existing.get(k) == stamp for k in providers):
            return {"updated": 0, "unchanged": len(providers), "failed": [], "stamp": stamp}

        from concurrent.futures import ThreadPoolExecutor, as_completed

        def fetch_provider(item):
            slug, counts = item
            v4_expected = int(counts.get("ipv4_cidrs", 0) or 0)
            v6_expected = int(counts.get("ipv6_cidrs", 0) or 0)
            v4, v6 = [], []
            if v4_expected:
                v4 = _provider_parse_feed(_provider_fetch_text(
                    "%s/%s_ips_v4.txt" % (slug, slug)), 4)
                if not v4:
                    raise RuntimeError("IPv4 feed empty")
            if v6_expected:
                v6 = _provider_parse_feed(_provider_fetch_text(
                    "%s/%s_ips_v6.txt" % (slug, slug)), 6)
                if not v6:
                    raise RuntimeError("IPv6 feed empty")
            return slug, counts, v4, v6

        results = []
        with ThreadPoolExecutor(max_workers=6, thread_name_prefix="fx-provider-db") as pool:
            futures = {pool.submit(fetch_provider, item): item[0] for item in providers.items()}
            for fut in as_completed(futures):
                slug = futures[fut]
                try:
                    results.append(fut.result())
                except Exception as exc:
                    failed.append((slug, str(exc)[:150]))

        conn.execute("BEGIN IMMEDIATE")
        for slug, counts, v4, v6 in results:
            name = slug.replace("_", " ").title()
            conn.execute("DELETE FROM provider_cidrs WHERE slug=?", (slug,))
            conn.executemany("INSERT OR IGNORE INTO provider_cidrs(slug,family,cidr) VALUES(?,?,?)",
                             [(slug, 4, x) for x in v4] + [(slug, 6, x) for x in v6])
            conn.execute("""INSERT INTO provider_meta(slug,name,ipv4_count,ipv6_count,source,updated_at,last_error)
                VALUES(?,?,?,?,?,?, '') ON CONFLICT(slug) DO UPDATE SET
                name=excluded.name, ipv4_count=excluded.ipv4_count,
                ipv6_count=excluded.ipv6_count, source=excluded.source,
                updated_at=excluded.updated_at, last_error=''""",
                         (slug, name, len(v4), len(v6), "rezmoss/cloud-provider-ip-addresses", stamp))
            updated.append(slug)
        for slug, err in failed:
            conn.execute("""INSERT INTO provider_meta(slug,name,source,last_error)
                VALUES(?,?,?,?) ON CONFLICT(slug) DO UPDATE SET last_error=excluded.last_error""",
                         (slug, slug.replace("_", " ").title(),
                          "rezmoss/cloud-provider-ip-addresses", err))
        conn.commit()
        conn.execute("DELETE FROM provider_ranges_numeric")
        conn.commit()
        global _PROVIDER_NUMERIC_INDEX_READY
        _PROVIDER_NUMERIC_INDEX_READY = False
        _PROVIDER_LOOKUP_CACHE.clear()
        return {"updated": len(updated), "unchanged": 0, "failed": failed, "stamp": stamp}
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _provider_db_list():
    conn = _provider_db()
    try:
        return conn.execute("""SELECT slug,name,ipv4_count,ipv6_count,updated_at,last_error
            FROM provider_meta ORDER BY name COLLATE NOCASE""").fetchall()
    finally:
        conn.close()


def _provider_db_cidrs(slug, family=4):
    conn = _provider_db()
    try:
        return [r[0] for r in conn.execute(
            "SELECT cidr FROM provider_cidrs WHERE slug=? AND family=? ORDER BY cidr",
            (slug, int(family))).fetchall()]
    finally:
        conn.close()


_PROVIDER_NUMERIC_INDEX_READY = False
_PROVIDER_LOOKUP_CACHE = {}


def _provider_db_ensure_numeric_index():
    global _PROVIDER_NUMERIC_INDEX_READY
    if _PROVIDER_NUMERIC_INDEX_READY:
        return
    conn = _provider_db()
    try:
        have = conn.execute("SELECT COUNT(*) FROM provider_ranges_numeric").fetchone()[0]
        source_count = conn.execute("SELECT COUNT(*) FROM provider_cidrs").fetchone()[0]
        if have != source_count:
            conn.execute("BEGIN IMMEDIATE")
            conn.execute("DELETE FROM provider_ranges_numeric")
            cur = conn.execute("SELECT slug,family,cidr FROM provider_cidrs")
            batch = []
            for slug, family, raw in cur:
                try:
                    net = ipaddress.ip_network(raw, strict=False)
                    width = 8 if family == 4 else 32
                    batch.append((slug, family, format(int(net.network_address), "0%dx" % width),
                                  format(int(net.broadcast_address), "0%dx" % width), str(net)))
                except ValueError:
                    continue
                if len(batch) >= 5000:
                    conn.executemany("INSERT OR IGNORE INTO provider_ranges_numeric VALUES(?,?,?,?,?)", batch)
                    batch.clear()
            if batch:
                conn.executemany("INSERT OR IGNORE INTO provider_ranges_numeric VALUES(?,?,?,?,?)", batch)
            conn.commit()
        _PROVIDER_NUMERIC_INDEX_READY = True
    finally:
        conn.close()


_PROVIDER_INDEX = {"fp": None, "index": None}
_PROVIDER_INDEX_LOCK = threading.Lock()


def _provider_db_fingerprint():
    try:
        st = EXTERNAL_PROVIDER_DB.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _provider_index_build():
    """Load every external provider CIDR into sorted in-memory intervals once.

    The old path opened a SQLite connection and ran SQL for every single IP
    that missed the built-in ranges — in a sweep that is one DB hit per
    target, which made scans crawl and kept the CPU/flash busy until the
    phone killed Termux. The index is rebuilt only when the DB file changes.
    """
    fp = _provider_db_fingerprint()
    if fp is None:
        return None, {}
    conn = _provider_db()
    try:
        rows = conn.execute("SELECT slug, family, cidr FROM provider_cidrs").fetchall()
    finally:
        conn.close()
    per = {4: [], 6: []}
    for slug, family, raw in rows:
        try:
            net = ipaddress.ip_network(raw, strict=False)
        except ValueError:
            continue
        if net.version != family:
            continue
        per[family].append((int(net.network_address), int(net.broadcast_address),
                            str(slug), str(net), net.prefixlen))
    index = {}
    for family, items in per.items():
        items.sort(key=lambda x: x[0])
        max_span = max((e - s for s, e, _slug, _cidr, _p in items), default=0)
        index[family] = ([i[0] for i in items], items, max_span)
    return fp, index


def _provider_index():
    if _PROVIDER_INDEX["fp"] is not None and \
            _PROVIDER_INDEX["fp"] == _provider_db_fingerprint():
        return _PROVIDER_INDEX["index"] or {}
    with _PROVIDER_INDEX_LOCK:
        fp_now = _provider_db_fingerprint()
        if _PROVIDER_INDEX["fp"] != fp_now:
            fp, index = _provider_index_build()
            _PROVIDER_INDEX["fp"] = fp
            _PROVIDER_INDEX["index"] = index
    return _PROVIDER_INDEX["index"] or {}


def _provider_db_lookup(ip_text):
    try:
        ip = ipaddress.ip_address(str(ip_text).strip())
    except ValueError:
        return []
    if _provider_db_fingerprint() is None:
        return []
    starts, items, max_span = _provider_index().get(ip.version, ([], [], 0))
    if not items:
        return []
    v = int(ip)
    i = bisect.bisect_right(starts, v) - 1
    matches = []
    steps = 0
    while i >= 0 and steps < 4096 and starts[i] >= v - max_span:
        s, e, slug, cidr, plen = items[i]
        if e >= v:
            matches.append((plen, slug, cidr))
        i -= 1
        steps += 1
    matches.sort(key=lambda m: (-m[0], m[1]))
    return [(slug, cidr) for _plen, slug, cidr in matches]



def _integrate_external_provider_db():
    """Merge the downloaded 67-provider DB into FinderX's main provider index."""
    rows = _provider_db_list()
    if not rows:
        return {"providers": 0, "cidrs": 0}
    palette = [CY, BL, OR, PK, GR, F(196), F(214), YL, F(45), F(141)]
    existing_alias = {
        "googlecloud": "google", "googleservices": "google",
        "aws_cloudfront": "cloudfront", "amazon_cloudfront": "cloudfront",
        "azure_frontdoor": "azure_frontdoor",
    }
    merged_count = 0
    for n, row in enumerate(rows):
        slug, name = row[0], row[1]
        v4 = _provider_db_cidrs(slug, 4)
        v6 = _provider_db_cidrs(slug, 6)
        if not (v4 or v6):
            continue
        key = existing_alias.get(slug, slug)
        if key not in PROVIDERS:
            key = "ext_" + slug
            if key not in PROVIDERS:
                PROVIDERS[key] = {
                    "name": name, "color": palette[n % len(palette)],
                    "v4": [], "v6": [], "source": "external provider DB",
                    "synced": ""
                }
                PROVIDER_BASELINES[key] = {"v4": (), "v6": ()}
        info = PROVIDERS[key]
        info["name"] = name if key.startswith("ext_") else info.get("name", name)
        info["v4"] = _normalized_provider_cidrs(
            list(info.get("v4", [])) + v4, 4)
        info["v6"] = _normalized_provider_cidrs(
            list(info.get("v6", [])) + v6, 6)
        info["source"] = "merged: built-in + external provider DB"
        info["synced"] = time.strftime("%Y-%m-%d %H:%M")
        merged_count += len(v4) + len(v6)
    _save_range_cache()
    RANGES.rebuild()
    return {"providers": len(rows), "cidrs": merged_count}


def tool_external_provider_db():
    mini_header("External Provider Intelligence Database")
    provider_rows = _provider_db_list()
    db_count = len(provider_rows)
    db_cidrs = sum(int(r[2] or 0) + int(r[3] or 0) for r in provider_rows)
    print()
    note("Source: rezmoss/cloud-provider-ip-addresses · CC0-1.0")
    note("Local SQLite cache · IPv4 + IPv6 · provider-specific attribution retained")
    ok("%s providers · %s cached CIDR records" % (fmt_num(db_count), fmt_num(db_cidrs)))
    action = choose("Provider database", [
        ("1", "Update all providers", "download latest summary + per-provider CIDR feeds"),
        ("2", "Browse provider database", "view provider CIDR counts and update status"),
        ("3", "IP → Provider lookup", "identify matching provider ranges"),
        ("4", "Export selected provider CIDRs", "write a TXT file for offline use"),
        ("5", "Scan one small authorized IPv4 CIDR", "hard cap 1,024 IPs · explicit authorization confirmation"),
    ])
    if action == "1":
        force = confirm("Force refresh even if repository snapshot is unchanged?", default=False)
        if not confirm("Download provider feeds from GitHub/jsDelivr? This may use significant data.", default=True):
            return
        with Spinner("Updating provider database · bounded 6 workers …"):
            result = _provider_repo_update(force=force)
        merged = _integrate_external_provider_db()
        ok("Updated %s provider(s); unchanged %s; failed %s." %
           (fmt_num(result["updated"]), fmt_num(result["unchanged"]), fmt_num(len(result["failed"]))))
        ok("Main FinderX index merged: %s providers · %s CIDR records." %
           (fmt_num(merged["providers"]), fmt_num(merged["cidrs"])))
        if result["failed"]:
            for slug, err in result["failed"][:12]:
                warn("%s: %s" % (slug, err))
            if len(result["failed"]) > 12:
                note("%s additional failures retained in update log." % fmt_num(len(result["failed"]) - 12))
        note("Snapshot: %s" % result["stamp"])
        pause()
        return
    if action == "2":
        provider_rows = _provider_db_list()
        if not provider_rows:
            warn("Database is empty. Run Update all providers first.")
            pause()
            return
        table_rows = [[r[0], r[1], fmt_num(r[2]), fmt_num(r[3]),
                       (r[4] or "not synced")[:16], ("ERROR" if r[5] else "OK")]
                      for r in provider_rows]
        pager(render_table([
            {"h": "ID", "max": 20, "prio": 1}, {"h": "Provider", "max": 20, "prio": 1},
            {"h": "IPv4", "max": 10, "prio": 2, "align": "r"},
            {"h": "IPv6", "max": 10, "prio": 2, "align": "r"},
            {"h": "Updated", "max": 16, "prio": 3}, {"h": "Status", "max": 8, "prio": 2},
        ], table_rows), per_page=max(8, rows() - 8))
        pause()
        return
    if action == "3":
        ip_text = ask("IP address", "IPv4 or IPv6")
        matches = _provider_db_lookup(ip_text)
        if not matches:
            warn("No matching provider CIDR found in the local database.")
        else:
            for slug, cidr in matches[:30]:
                ok("%s · %s" % (slug.replace("_", " ").title(), cidr))
            if len(matches) > 30:
                note("%s additional overlapping provider matches." % fmt_num(len(matches) - 30))
        pause()
        return
    if action == "4":
        provider_rows = _provider_db_list()
        if not provider_rows:
            warn("Database is empty. Run Update all providers first.")
            pause()
            return
        opts = [(str(i + 1), r[1], "%s IPv4 · %s IPv6" % (fmt_num(r[2]), fmt_num(r[3])))
                for i, r in enumerate(provider_rows)]
        idx = int(choose("Export provider", opts)) - 1
        slug = provider_rows[idx][0]
        family = choose("Address family", [("4", "IPv4", ""), ("6", "IPv6", ""), ("b", "Both", "")])
        if family == "4":
            cidrs = _provider_db_cidrs(slug, 4)
        elif family == "6":
            cidrs = _provider_db_cidrs(slug, 6)
        else:
            cidrs = _provider_db_cidrs(slug, 4) + _provider_db_cidrs(slug, 6)
        outdir = RESULT_DIR / "provider_database"
        outdir.mkdir(parents=True, exist_ok=True)
        out = outdir / (safe_name(slug) + "_cidrs.txt")
        out.write_text("\n".join(cidrs) + ("\n" if cidrs else ""), "utf-8")
        ok("Exported %s CIDRs → %s" % (fmt_num(len(cidrs)), out))
        pause()
        return
    if action == "5":
        provider_rows = _provider_db_list()
        eligible = [r for r in provider_rows if int(r[2] or 0) > 0]
        if not eligible:
            warn("No IPv4 provider ranges are available. Update the database first.")
            pause()
            return
        opts = [(str(i + 1), r[1], "%s IPv4 CIDRs" % fmt_num(r[2]))
                for i, r in enumerate(eligible)]
        slug = eligible[int(choose("Provider", opts)) - 1][0]
        cidrs = _provider_db_cidrs(slug, 4)
        page_rows = [[str(i), c, fmt_num(cidr_seg(ipaddress.ip_network(c)).count)]
                     for i, c in enumerate(cidrs, 1)]
        pager(render_table([
            {"h": "#", "max": 5, "prio": 2}, {"h": "CIDR", "max": 22, "prio": 1},
            {"h": "IPv4 hosts", "max": 12, "prio": 2, "align": "r"},
        ], page_rows), per_page=max(8, rows() - 8))
        while True:
            try:
                pick = int(ask("CIDR number", "select exactly one range"))
                if 1 <= pick <= len(cidrs):
                    break
            except ValueError:
                pass
            bad("Enter a listed CIDR number.")
        selected = cidrs[pick - 1]
        seg = cidr_seg(ipaddress.ip_network(selected))
        if seg.count <= 0 or seg.count > 1024:
            warn("Active scan blocked: %s usable IPs; per-run limit is 1,024." % fmt_num(seg.count))
            note("Use lookup/export for passive analysis of larger provider ranges.")
            pause()
            return
        if not confirm("Confirm you own or are authorized to test every IP in %s (%s hosts)?" %
                       (selected, fmt_num(seg.count)), default=False):
            return
        endpoints = endpoint_menu()
        title = "Provider DB · %s · %s" % (slug, selected)
        add_history("Provider DB scan", title, "%s IPv4 hosts" % fmt_num(seg.count))
        _run_generic_scan(TargetSet([seg]), endpoints, title, "External provider database · bounded CIDR",
                         is_domain_mode=False, host_header=ask_host_header_override(),
                         checkpoint_key="provider-db:%s:%s" % (slug, selected))



# ──────────────────────────────────────────────────────────────────────────────
#  19.  MAIN MENU
# ──────────────────────────────────────────────────────────────────────────────
MENU = [
    ("1", "Network Scanner", "IP · CIDR · range · wildcard", tool_scan_single, GR),
    ("2", "Import & Scan File", "TXT/JSON/CSV/TSV/XLSX · IP/domain filter", tool_scan_file, YL),
    ("3", "Wildcard Range Scan", "e.g. 13.x.176.x", tool_scan_wildcard, PK),
    ("4", "Provider CIDR Ranges", "official + RIPEstat BGP supplements", tool_scan_provider, OR),
    ("5", "Response Analyzer Pro", "status · headers · timing · TLS", tool_response_checker, CY),
    ("6", "CDN / Content Delivery Map", "page resources · HTTP/HTTPS · CDN · provider", tool_cdn_finder, BL),
    ("7", "Reverse IP / Domain Lookup", "co-hosted domains, PTR, ASN", tool_reverse_lookup, TL),
    ("8", "Port Scanner", "top ports · full range · banners", tool_port_scanner, RD),
    ("9", "DNS Lookup Pro", "multi-record · CNAME · authority · DNSSEC · compare", tool_dns_lookup, VI),
    ("10", "WHOIS Pro", "RDAP · registration · contacts · DNS delegation · DNSSEC", tool_whois, GR),
    ("11", "Subdomain Finder", "multi-source discovery + extended DNS wordlist", tool_subdomain_finder, PK),
    ("12", "Dosu · Deep Keyword Finder", "passive keyword search · delayed results · export + scan", tool_dosu, CY),
    ("13", "Sync Provider CIDRs", "merge official + online BGP ranges", tool_sync_ranges, OR),
    ("14", "Provider CIDR Database", "view merged ranges & counts", tool_provider_info, DK),
    ("15", "Scan History", "your last 40 lookups", tool_history, MU),
    ("16", "Settings", "rules · threads · timeout · UA", tool_settings, WH),
    ("17", "DNS Resolver Pro", "benchmark · consistency · connected/public/custom", tool_dns_resolvers, VI),
    ("18", "Saved Scans", "offline SQLite checkpoints · resume tracking", tool_saved_scans, CY),
    ("19", "Custom CDN / Provider Rules", "Xenon Host · Pipra CDN · hostname/CIDR/ASN", tool_custom_network_rules, BL),
    ("20", "External Provider Intelligence DB", "67+ providers · daily CIDRs · IP lookup · export", tool_external_provider_db, CY),
]


def _menu_screen():
    clear()
    show_banner(animated=False)
    W = UW()
    h = load_history()
    if h:
        print(rule("recent", W=W, lab=MU))
        for it in h[:3]:
            print("  %s%s%s  %s%-14s%s %s" % (DK, it["time"], RST, CY, it["tool"], RST, ansi_clip(it["target"], W - 36)))
        print()
    print(rule("main menu", W=W, lab=PK))
    two_col = W >= 70
    if two_col:
        half = (len(MENU) + 1) // 2
        left_items = MENU[:half]
        right_items = MENU[half:]
        colw = W // 2 - 1

        def fmt(item):
            k, name, desc, _, color = item
            return " %s%2s%s %s%-22s%s %s%s%s" % (color, k, RST, WH, ansi_clip(name, 22), RST, DK,
                                                  ansi_clip(desc, max(4, colw - 30)), RST)
        lefts = [fmt(i) for i in left_items]
        rights = [fmt(i) for i in right_items]
        for l in side_by_side(lefts, rights, colw):
            print(l)
    else:
        for k, name, desc, _, color in MENU:
            print(" %s%2s%s %s%s%s" % (color, k, RST, WH, name, RST))
            print("     %s%s%s" % (DK, desc, RST))
    print()
    print(rule(W=W))
    print(" %s0%s  Exit FinderX" % (RD, RST))


def main_menu():
    actions = {k: fn for k, _, _, fn, _ in MENU}
    while True:
        try:
            _menu_screen()
            choice = prompt("Select option: ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            print()
            choice = "0"
        if choice in ("0", "exit", "quit", "q"):
            clear()
            print(gradient("\n  Thanks for using FinderX. Stay safe out there.\n"))
            break
        fn = actions.get(choice)
        if not fn:
            continue
        try:
            fn()
        except Back:
            continue
        except KeyboardInterrupt:
            print()
            continue
        except Exception as e:
            bad("Unexpected error: %s" % e)
            if os.environ.get("FINDERX_DEBUG"):
                import traceback
                traceback.print_exc()
            pause()


def _selftest_redirect_classification():
    old = CFG.get("rules")
    try:
        CFG["rules"] = "custom"
        CFG["custom_codes"] = {200, 403}
        return (
            classify({"ssl_error": False, "ok": True, "code": 301}, None) == ("hit", 301)
            and classify({"ssl_error": False, "ok": True, "code": 302}, None) == ("redirect", 302)
        )
    finally:
        CFG["rules"] = old


def _selftest_tls_reset_classification():
    sample = {"ssl_error": False, "transport_reset": True, "ok": False,
              "error": "CONNECTION_RESET_DURING_TLS: unexpected eof"}
    kind, label = classify(sample, None)
    return kind == "error" and label == "ERR" and not sample["ssl_error"]


# ──────────────────────────────────────────────────────────────────────────────
#  20.  CLI ENTRYPOINT
# ──────────────────────────────────────────────────────────────────────────────
def _selftest_dns_wire_parser():
    """Synthetic wire packets: A + CNAME answers, NXDOMAIN, pointer loop."""
    try:
        qid, query = _dns_build_query("example.com", 1, query_id=0x1234)
        question = query[12:]
        header = struct.pack("!HHHHHH", qid, 0x8180, 1, 2, 0, 0)
        ans1 = struct.pack("!HHHIH", 0xC00C, 1, 1, 300, 4) + socket.inet_aton("93.184.216.34")
        ans2 = struct.pack("!HHHIH", 0xC00C, 5, 1, 300, 2) + struct.pack("!H", 0xC00C)
        rcode, values = _dns_parse_answers(header + question + ans1 + ans2, qid)
        if rcode != 0 or "93.184.216.34" not in values or "example.com" not in values:
            return False
        nx = struct.pack("!HHHHHH", qid, 0x8183, 1, 0, 0, 0) + question
        rcode2, values2 = _dns_parse_answers(nx, qid)
        if rcode2 != 3 or values2:
            return False
        off = 12
        loop_pkt = struct.pack("!HHHHHH", qid, 0x8180, 0, 1, 0, 0) \
            + struct.pack("!H", 0xC000 | off) \
            + struct.pack("!HHIH", 1, 1, 0, 4) + b"\x01\x02\x03\x04"
        try:
            _dns_parse_answers(loop_pkt, qid)
            return False
        except OSError:
            pass
        return _ptr_name("8.8.8.8") == "8.8.8.8.in-addr.arpa"
    except Exception:
        return False


def _cli_quick(args):
    """Non-interactive shortcuts: --scan, --ports, --dns, --whois, --cdn, --subs"""
    import argparse
    p = argparse.ArgumentParser(
        prog="finderx",
        add_help=True,
        description="FinderX — Advanced Network Recon Suite",
    )
    p.add_argument("--version", action="version",
                   version="%s %s" % (APP, __version__))
    p.add_argument("--self-test", action="store_true",
                   help="run local integrity checks and exit")
    p.add_argument("--scan", metavar="TARGET", help="quick scan an IP/CIDR/domain (http+https)")
    p.add_argument("--ports", metavar="HOST", help="quick top-100 port scan")
    p.add_argument("--dns", metavar="DOMAIN", help="quick DNS lookup")
    p.add_argument("--whois", metavar="TARGET", help="quick WHOIS lookup (IP or domain)")
    p.add_argument("--cdn", metavar="TARGET", help="quick CDN fingerprint")
    p.add_argument("--subs", metavar="DOMAIN", help="quick subdomain discovery (no brute-force, no probe)")
    p.add_argument("--no-color", action="store_true", help="disable ANSI colour output")
    ns = p.parse_args(args)
    global COLOR
    if ns.no_color:
        COLOR = False
    if ns.self_test:
        checks = [
            ("config", isinstance(CFG, Config)),
            ("table", bool(render_table(
                [{"h": "A"}, {"h": "B"}], [["1", "2"]], W=24
            ))),
            ("formatters", fmt_dur(65) == "01:05" and fmt_num(1234) == "1,234"),
            ("ip parser", is_ipv4("127.0.0.1") and
             not is_ipv4("999.999.999.999")),
            ("Dosu keyword matching", _dosu_keyword_match("admin.robi.facemarshal.com", "robi") and
             _dosu_keyword_match("robi.club", "robi") and not _dosu_keyword_match("example.com", "robi")),
            ("subdomain boundary validation", _belongs_to_domain("api.example.com", "example.com") and
             _belongs_to_domain("example.com", "example.com") and
             not _belongs_to_domain("notexample.com", "example.com")),
            ("Dosu Google result relevance", _dosu_google_result_hosts({"items": [
                {"link": "https://portal.example.net/login", "title": "Robi account portal", "snippet": "Official customer login"},
                {"link": "https://unrelated.example.org/", "title": "Weather forecast", "snippet": "No matching term here"},
            ]}, "robi") == {"portal.example.net"}),
            ("DNS record type coverage", all(x in RTYPES for x in ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA", "SRV", "HTTPS", "SVCB", "DS", "DNSKEY"))),
            ("port parser schemes", parse_ports("http:80,https:443,wss:8443,udp:53") == [("http", 80), ("https", 443), ("wss", 8443), ("udp", 53)]),
            ("ping endpoint parser", parse_ports("ping:0") == [("ping", 0)]),
            ("ping probe helper", callable(_ping_host)),
            ("CLI DNS record coverage", all(x in DNS_ALL_TYPES for x in ("A", "AAAA", "CNAME", "MX", "NS", "TXT", "SOA", "CAA", "SRV", "HTTPS", "SVCB", "DS", "DNSKEY"))),
            ("smart import formats", all(x in _IMPORT_EXTENSIONS for x in (".txt", ".json", ".csv", ".xlsx"))),
            ("custom provider matcher", callable(_match_custom_network)),
            ("external provider database helpers", callable(_provider_repo_update) and callable(_provider_db_lookup)),
            ("external provider CIDR parser", "203.0.113.0/24" not in _provider_parse_feed("203.0.113.0/24\\n1.1.1.0/24", 4)),
            ("CDN is not inferred from IP provider alone", detect_cdn({}, ip="8.8.8.8").get("cdn") is None),
            ("HTTP 301/302 count as live responses", _selftest_redirect_classification()),
            ("TLS reset marker is not a certificate error", _selftest_tls_reset_classification()),
            ("DNS wire parser (answers/NXDOMAIN/pointer loop)", _selftest_dns_wire_parser()),
            ("DNS endpoint parser", parse_ports("dns:53,doh:443,dot:853") == [("dns", 53), ("doh", 443), ("dot", 853)]),
            ("DNS test helpers", callable(dns_test_query) and callable(_dns_dot_query) and callable(_scan_worker_dns)),
            ("PTR name round-trip", _ptr_to_ip("8.8.8.8.in-addr.arpa") == "8.8.8.8" and _ptr_to_ip(_ptr_name("1.2.3.4")) == "1.2.3.4"),
            ("partial wildcard octets", parse_token("104.42.1xx.2xx").count == 100 * 56
             and parse_token("1x.1.1.1").count == 10 and parse_token("19x.1.1.1").nth(0) == "190.1.1.1"
             and parse_token("104.42.1xx.2xx").nth(0) == "104.42.100.200"),
        ]
        failed = [name for name, ok_ in checks if not ok_]
        for name, ok_ in checks:
            print(
                ("%s✔%s " if ok_ else "%s✖%s") %
                (GR if ok_ else RD, RST) + " " + name
            )
        return not failed
    if ns.scan:
        ts, errs = parse_targets(ns.scan)
        _run_generic_scan(ts, [("http", 80), ("https", 443)], "Quick Scan · " + ns.scan, "", is_domain_mode=True)
        return True
    if ns.ports:
        host = clean_host(ns.ports)
        ip = host if is_ipv4(host) else resolve_v4(host)
        if not ip:
            print("Could not resolve", host)
            return True
        global _PORT_HITS
        _PORT_HITS = []
        stats, _ = run_scan(iter(PORTS_TOP100), len(PORTS_TOP100),
                           lambda itm, st: _port_worker(itm, st, ip, CFG.get("port_timeout", 1.0), True),
                           "Port Scan · " + host, "", threads=auto_threads(len(PORTS_TOP100)))
        pause("Press ENTER to exit…")
        return True
    if ns.dns:
        host = clean_host(ns.dns)
        for t in DNS_ALL_TYPES:
            vals = doh_values(host, t)
            if vals:
                print(t, "->", ", ".join(vals))
        return True
    if ns.whois:
        raw = clean_host(ns.whois)
        if is_ip(raw):
            _whois_ip(raw)
        else:
            _whois_domain(raw)
        return True
    if ns.cdn:
        host = clean_host(ns.cdn)
        ip = host if is_ip(host) else resolve_v4(host)
        session = new_session(4)
        _, res = _one_shot_check(host, "https", 443, session)
        if not res["ok"]:
            _, res = _one_shot_check(host, "http", 80, session)
        d = detect_cdn(res.get("headers", {}), ip)
        print("CDN:", d["cdn"] or "none detected", " Server:", d["server"] or "-")
        return True
    if ns.subs:
        domain = clean_host(ns.subs)
        found = set([domain])
        for name, fn in SOURCES:
            try:
                found |= fn(domain)
            except Exception:
                pass
        for d in sorted(found):
            print(d)
        return True
    return False


def run():
    ensure_dirs()
    if len(sys.argv) > 1:
        if _cli_quick(sys.argv[1:]):
            return
    try:
        main_menu()
    except KeyboardInterrupt:
        print()
    finally:
        show_cursor()


if __name__ == "__main__":
    run()
