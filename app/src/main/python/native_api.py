"""FinderX native API bridge.

Loads the FinderX engine (finderx.py) as a module and exposes its internals
as JSON-in / JSON-out functions for the native Compose UI. The engine itself
is never modified: interactive menu flows are bypassed, the same worker /
query functions the console uses are called directly.

Every public function returns a JSON string and never raises: failures come
back as {"ok": false, "error": "..."} so the UI can show them as data.
"""

import importlib.util
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

_fx = None
_fx_lock = threading.Lock()
_engine_path = None


def _j(obj):
    return json.dumps(obj, default=str, ensure_ascii=False)


def _err(exc):
    return _j({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})


def init(engine_path):
    """Called once by Kotlin with the absolute path of the bundled engine."""
    global _engine_path
    _engine_path = engine_path
    try:
        fx = _engine()
        return _j({"ok": True, "version": getattr(fx, "__version__", "?")})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def _engine():
    global _fx
    if _fx is not None:
        return _fx
    with _fx_lock:
        if _fx is not None:
            return _fx
        path = _engine_path or os.environ.get("FINDERX_ENGINE_PATH", "")
        if not path or not os.path.exists(path):
            raise FileNotFoundError("engine file not found: %r" % path)
        spec = importlib.util.spec_from_file_location("finderx_engine", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["finderx_engine"] = mod
        spec.loader.exec_module(mod)  # __name__ != "__main__": no menu starts
        _fx = mod
        return _fx


# --------------------------------------------------------------------------
# DNS Resolver Pro (native)
# --------------------------------------------------------------------------

def dns_test(name, qtype="A", transport="udp", resolver_ip="", doh_url="",
             dot_ip="", dot_host=""):
    try:
        fx = _engine()
        res = fx.dns_test_query(
            name, qtype=qtype, transport=transport,
            resolver_ip=resolver_ip or None,
            doh_resolver=doh_url or None,
            dot_ip=dot_ip or None, dot_host=dot_host or None)
        res = dict(res)
        res["ok"] = "error" not in res
        return _j(res)
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def dns_lookup(name):
    """Full record matrix for a domain, values extracted per type."""
    try:
        fx = _engine()
        matrix = fx.dns_record_matrix(name)
        records = {}
        for rtype, res in matrix.items():
            if not isinstance(res, dict):
                continue
            values = []
            try:
                values = fx._dns_answer_values(res, rtype)
            except Exception:  # noqa: BLE001
                answers = res.get("answers") or []
                values = [str(a.get("data", a)) if isinstance(a, dict) else str(a)
                          for a in answers]
            records[rtype] = {
                "status": res.get("status"),
                "values": values,
                "ms": res.get("ms"),
                "resolver": res.get("resolver"),
            }
        extra = {}
        try:
            extra["cname_chain"] = fx.cname_chain(name)
        except Exception:  # noqa: BLE001
            pass
        try:
            extra["dnssec"] = fx.dnssec_summary(name)
        except Exception:  # noqa: BLE001
            pass
        return _j({"ok": True, "records": records, "extra": extra})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def ptr_lookup(ip):
    try:
        fx = _engine()
        return _j({"ok": True, "ip": ip, "host": fx.ptr_lookup(ip)})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# One-shot tools
# --------------------------------------------------------------------------

def response_check(host, scheme="https", port=0):
    try:
        fx = _engine()
        if not port:
            port = 443 if scheme == "https" else 80
        session = fx.new_session()
        ip, res = fx._one_shot_check(host, scheme, int(port), session)
        out = {"ok": True, "host": host, "ip": ip, "scheme": scheme, "port": int(port)}
        if isinstance(res, dict):
            for key in ("code", "state", "status", "reason", "server", "cdn",
                        "provider", "ip_provider", "location", "elapsed_ms",
                        "title", "error"):
                if key in res:
                    out[key] = res[key]
            headers = res.get("headers")
            if isinstance(headers, dict):
                out["headers"] = {str(k): str(v) for k, v in list(headers.items())[:30]}
            out.setdefault("raw_keys", sorted(str(k) for k in res.keys()))
        else:
            out["result"] = str(res)
        return _j(out)
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def whois(query):
    try:
        fx = _engine()
        q = query.strip()
        out = {"ok": True, "query": q}
        if fx.is_ip(q):
            try:
                out["rdap"] = fx.rdap_lookup("ip", q)
            except Exception as exc:  # noqa: BLE001
                out["rdap_error"] = str(exc)
            try:
                out["asn"] = fx.asn_lookup(q)
            except Exception:  # noqa: BLE001
                pass
            try:
                out["geo"] = fx.geo_lookup(q)
            except Exception:  # noqa: BLE001
                pass
            try:
                out["ptr"] = fx.ptr_lookup(q)
            except Exception:  # noqa: BLE001
                pass
        else:
            try:
                out["rdap"] = fx.rdap_lookup("domain", q)
            except Exception as exc:  # noqa: BLE001
                out["rdap_error"] = str(exc)
            try:
                out["raw"] = fx.whois_domain_raw(q)[:6000]
            except Exception:  # noqa: BLE001
                pass
        return _j(out)
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def provider_lookup(ip):
    try:
        fx = _engine()
        out = {"ok": True, "ip": ip}
        key = fx.RANGES.lookup(ip) if fx.is_ip(ip) else None
        out["builtin"] = fx.prov_name(key) if key else None
        try:
            ext = fx._provider_db_lookup(ip)
            out["external"] = ext
        except Exception:  # noqa: BLE001
            out["external"] = None
        return _j(out)
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def providers():
    try:
        fx = _engine()
        rows = fx._provider_db_list()
        items = [{"slug": r[0], "name": r[1], "ipv4": r[2], "ipv6": r[3],
                  "updated_at": r[4], "last_error": r[5]} for r in rows]
        return _j({"ok": True, "providers": items})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def history():
    try:
        fx = _engine()
        items = fx.load_history()
        return _j({"ok": True, "history": items[-200:]})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# Network Scanner (native, streaming)
# --------------------------------------------------------------------------

_ENDPOINTS = {
    "http": ("http", 80),
    "https": ("https", 443),
    "ws": ("ws", 80),
    "wss": ("wss", 443),
    "udp": ("udp", 53),
    "ping": ("ping", 0),
    "dns": ("dns", 53),
    "doh": ("doh", 0),
    "dot": ("dot", 853),
}

_scan = None
_scan_lock = threading.Lock()


class _NativeScan:
    def __init__(self, fx, targets, endpoints, threads, label):
        self.fx = fx
        self.targets = targets
        self.endpoints = endpoints
        self.threads = threads
        self.label = label
        self.stop_flag = threading.Event()
        total = targets.count * len(endpoints)
        self.stats = fx.ScanStats(total, "Network Scanner", threads,
                                  target_total=targets.count,
                                  endpoints_per_target=len(endpoints))
        self.sessions = fx.ThreadLocalSessions(pool=1)
        self.executor = None
        self.started = time.time()
        self.finished = False

    def run(self):
        fx = self.fx
        items = []
        for host in self.targets:
            for scheme, port in self.endpoints:
                items.append((host, scheme, port))

        def work(item):
            if self.stop_flag.is_set():
                return
            try:
                fx._scan_worker(item, self.stats, self.sessions.get(), True, None, None)
            except Exception:  # noqa: BLE001 - one bad target never kills a scan
                pass

        self.executor = ThreadPoolExecutor(max_workers=self.threads)
        try:
            list(self.executor.map(work, items))
        finally:
            self.executor.shutdown(wait=False)
            self.sessions.close()
            self.finished = True
            try:
                fx.add_history("Network Scanner", self.label,
                               "%d hits / %d checks" % (self.stats.hits, self.stats.total))
            except Exception:  # noqa: BLE001
                pass


def scan_start(params_json):
    global _scan
    try:
        fx = _engine()
        params = json.loads(params_json)
        text = params.get("targets", "")
        protocols = params.get("protocols") or ["http", "https"]
        threads = max(1, min(300, int(params.get("threads", 50))))
        endpoints = [_ENDPOINTS[p] for p in protocols if p in _ENDPOINTS]
        if not endpoints:
            return _j({"ok": False, "error": "no protocols selected"})
        target_set, parse_errors = fx.parse_targets(text)
        if target_set.count == 0:
            return _j({"ok": False, "error": "no valid targets",
                       "parse_errors": parse_errors})
        with _scan_lock:
            if _scan is not None and not _scan.finished:
                return _j({"ok": False, "error": "a scan is already running"})
            with fx._HITS_LOCK:
                fx._HITS = []
            label = text.strip().split("\n")[0][:60]
            _scan = _NativeScan(fx, target_set, endpoints, threads, label)
            threading.Thread(target=_scan.run, daemon=True).start()
        return _j({"ok": True, "total": _scan.stats.total,
                   "targets": target_set.count, "parse_errors": parse_errors})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_poll():
    try:
        scan = _scan
        if scan is None:
            return _j({"ok": True, "running": False, "done": 0, "total": 0, "hits": []})
        fx = scan.fx
        with fx._HITS_LOCK:
            hits = list(fx._HITS)
        st = scan.stats
        return _j({
            "ok": True,
            "running": not scan.finished,
            "stopping": scan.stop_flag.is_set() and not scan.finished,
            "done": st.done, "total": st.total,
            "hits_count": st.hits, "errors": st.errors,
            "by_code": dict(st.by_code),
            "elapsed": round(time.time() - scan.started, 1),
            "hits": hits[-300:],
        })
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_stop():
    try:
        if _scan is not None:
            _scan.stop_flag.set()
        return _j({"ok": True})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)
