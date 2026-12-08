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
        # The network-bridge JSON lives next to the engine file; the console
        # launcher sets this env var, the native path must too — without it
        # the engine falls back to getprop tricks that see no DNS on Android.
        os.environ.setdefault(
            "FINDERX_NETWORK_BRIDGE",
            os.path.join(os.path.dirname(os.path.abspath(path)), "network_bridge.json"))
        spec = importlib.util.spec_from_file_location("finderx_engine", path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["finderx_engine"] = mod
        spec.loader.exec_module(mod)  # __name__ != "__main__": no menu starts
        _fx = mod
        _install_dns_fallback(mod)
        return _fx


_dns_fallback_installed = False


def _install_dns_fallback(fx):
    """On Android the OS resolver intermittently returns NODATA for real
    hosts (raw.githubusercontent.com, youtube.com, ...) depending on the
    network's DNS, while the engine's own DoH path resolves them fine.
    Every requests-based engine call (provider sync, CDN fetch, passive
    sources) relies on socket.getaddrinfo alone — so give getaddrinfo a
    DoH fallback that only fires when the OS lookup fails. Termux is
    untouched: this patch exists only inside the app process."""
    global _dns_fallback_installed
    if _dns_fallback_installed:
        return
    _dns_fallback_installed = True
    import socket as _socket
    orig = _socket.getaddrinfo
    local = threading.local()

    def patched(host, port, family=0, type=0, proto=0, flags=0):
        try:
            return orig(host, port, family, type, proto, flags)
        except (OSError, _socket.gaierror):
            if getattr(local, "busy", False) or not isinstance(host, str) or not host:
                raise
            local.busy = True
            try:
                out = []
                socktype = type or _socket.SOCK_STREAM
                if family in (0, _socket.AF_UNSPEC, _socket.AF_INET):
                    for ip in fx.doh_values(host, "A") or []:
                        out.append((_socket.AF_INET, socktype, proto, "", (ip, port or 0)))
                if family in (0, _socket.AF_UNSPEC, _socket.AF_INET6):
                    for ip in fx.doh_values(host, "AAAA") or []:
                        out.append((_socket.AF_INET6, socktype, proto, "", (ip, port or 0, 0, 0)))
                if out:
                    return out
            except Exception:  # noqa: BLE001 - fall through to the real error
                pass
            finally:
                local.busy = False
            raise

    _socket.getaddrinfo = patched


def _clean(obj):
    """Recursively make engine results JSON-safe (sets -> sorted lists)."""
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, (set, frozenset)):
        return sorted(_clean(v) for v in obj)
    if isinstance(obj, (list, tuple)):
        return [_clean(v) for v in obj]
    return obj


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

def response_check(host, scheme="https", port=0, proxy="", method=""):
    """Full-fidelity one-shot check, mirroring the console Response
    Analyzer Pro: probe + CDN fingerprint + security headers + TLS/SNI
    details + provider/ASN. Method and proxy are native extras: the
    proxy accepts any format (host:port, user:pass@host:port, full URL)."""
    try:
        fx = _engine()
        host = fx.clean_host(host.strip())
        if not port:
            port = 443 if scheme == "https" else 80
        session = fx.new_session()
        proxy = (proxy or "").strip()
        if proxy:
            if "://" not in proxy:
                proxy = "http://" + proxy
            session.proxies.update({"http": proxy, "https": proxy})
        ip = host if fx.is_ip(host) else fx.resolve_v4(host)
        res = fx.probe_endpoint(
            session, host, scheme, int(port), resolved_ip=ip,
            method=(method or "").strip().upper() or None,
            timeout=max(8.0, float(fx.CFG.get("timeout", 5.0))),
        )
        headers = res.get("headers") or {}
        lh = {str(k).lower(): str(v) for k, v in headers.items()}
        out = {
            "ok": True, "host": host, "ip": ip, "scheme": scheme, "port": int(port),
            "code": res.get("code", 0), "elapsed_ms": res.get("elapsed_ms", 0),
            "error": res.get("error", ""), "ssl_error": bool(res.get("ssl_error")),
            "location": res.get("location") or lh.get("location", ""),
            "server": lh.get("server", ""),
            "headers": {str(k): str(v) for k, v in list(headers.items())[:40]},
            "method": (method or "").strip().upper() or str(fx.CFG.get("method", "GET")),
        }
        if res.get("ok"):
            try:
                info = fx.detect_cdn(headers, ip)
                if isinstance(info, dict):
                    out["cdn"] = info.get("cdn") or ""
                    out["cdn_score"] = info.get("score", 0)
                    out["origin"] = info.get("origin") or ""
            except Exception:  # noqa: BLE001
                pass
            security = {
                "strict-transport-security": "HSTS",
                "content-security-policy": "CSP",
                "x-content-type-options": "X-Content-Type-Options",
                "x-frame-options": "X-Frame-Options",
                "referrer-policy": "Referrer-Policy",
                "permissions-policy": "Permissions-Policy",
            }
            out["security_headers"] = [label for k, label in security.items() if k in lh]
            interesting = (
                "date", "cache-control", "etag", "age", "vary", "via", "x-cache",
                "cf-ray", "cf-cache-status", "x-amz-cf-pop", "x-served-by",
                "x-request-id", "x-powered-by", "alt-svc", "content-type",
                "content-encoding", "content-length", "connection",
            )
            out["interesting"] = {k: lh[k][:160] for k in interesting if k in lh}
            key = fx.RANGES.lookup(ip) if ip and fx.is_ip(ip) else None
            out["provider"] = fx.prov_name(key) if key else ""
            try:
                ext = fx._provider_db_lookup(ip)
                if ext:
                    out["provider"] = ext.get("name") or out["provider"]
            except Exception:  # noqa: BLE001
                pass
            try:
                asn = fx.asn_lookup(ip)
                if isinstance(asn, dict) and asn:
                    out["asn"] = asn.get("asn", "")
                    out["asn_holder"] = asn.get("holder", "")
            except Exception:  # noqa: BLE001
                pass
            if scheme == "https" and ip:
                try:
                    tls = fx._tls_fingerprint(host, ip)
                    if isinstance(tls, dict) and tls:
                        tls["sni"] = host
                        out["tls"] = tls
                except Exception:  # noqa: BLE001
                    pass
        try:
            fx.add_history("Response Analyzer Pro", host,
                           "%s %s" % (out["method"], out["code"] or out["error"] or ""))
        except Exception:  # noqa: BLE001
            pass
        return _j(_clean(out))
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
    def __init__(self, fx, targets, endpoints, threads, label, skip_first=0):
        self.fx = fx
        self.targets = targets
        self.endpoints = endpoints
        self.threads = threads
        self.label = label
        self.skip_first = int(skip_first or 0)
        self.stop_flag = threading.Event()
        total = targets.count * len(endpoints)
        self.stats = fx.ScanStats(total, "Network Scanner", threads,
                                  target_total=targets.count,
                                  endpoints_per_target=len(endpoints),
                                  resume_skip=self.skip_first)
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
        if self.skip_first:
            items = items[self.skip_first:]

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


def _endpoints_for(protocols):
    return [_ENDPOINTS[p] for p in (protocols or ["http", "https"]) if p in _ENDPOINTS]


def _begin_scan(fx, target_set, endpoints, threads, label, skip_first=0):
    global _scan
    with _scan_lock:
        if _scan is not None and not _scan.finished:
            return None, "a scan is already running"
        with fx._HITS_LOCK:
            fx._HITS = []
        _scan = _NativeScan(fx, target_set, endpoints, threads, label, skip_first)
        threading.Thread(target=_scan.run, daemon=True).start()
        return _scan, None


def scan_start(params_json):
    try:
        fx = _engine()
        params = json.loads(params_json)
        text = params.get("targets", "")
        threads = max(1, min(300, int(params.get("threads", 50))))
        endpoints = _endpoints_for(params.get("protocols"))
        if not endpoints:
            return _j({"ok": False, "error": "no protocols selected"})
        target_set, parse_errors = fx.parse_targets(text)
        if target_set.count == 0:
            return _j({"ok": False, "error": "no valid targets",
                       "parse_errors": parse_errors})
        label = text.strip().split("\n")[0][:60]
        scan, err = _begin_scan(fx, target_set, endpoints, threads, label)
        if err:
            return _j({"ok": False, "error": err})
        return _j({"ok": True, "total": scan.stats.total,
                   "targets": target_set.count, "parse_errors": parse_errors})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_start_file(path, protocols_json, threads):
    """Import & Scan: parse targets out of a file with the engine's smart
    parser (TXT/JSON/CSV/XLSX...), then scan them like typed targets."""
    try:
        fx = _engine()
        endpoints = _endpoints_for(json.loads(protocols_json))
        if not endpoints:
            return _j({"ok": False, "error": "no protocols selected"})
        target_set, unmatched, _records = fx.parse_file_targets(path)
        unmatched_n = unmatched if isinstance(unmatched, int) else len(unmatched or [])
        if target_set.count == 0:
            return _j({"ok": False, "error": "no targets found in file",
                       "unmatched": unmatched_n})
        label = os.path.basename(path)[:60]
        scan, err = _begin_scan(fx, target_set, endpoints,
                                max(1, min(300, int(threads))), label)
        if err:
            return _j({"ok": False, "error": err})
        return _j({"ok": True, "total": scan.stats.total,
                   "targets": target_set.count, "unmatched": unmatched_n})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_start_providers(keys_json, protocols_json, threads):
    """Scan provider CIDR ranges: built-in provider keys, or 'ext:<slug>'
    for providers synced into the external DB."""
    try:
        fx = _engine()
        keys = json.loads(keys_json)
        endpoints = _endpoints_for(json.loads(protocols_json))
        if not endpoints:
            return _j({"ok": False, "error": "no protocols selected"})
        builtin = [k for k in keys if not k.startswith("ext:")]
        target_sets = []
        if builtin:
            target_sets.append(fx.provider_targets(builtin))
        for key in keys:
            if key.startswith("ext:"):
                cidrs = fx._provider_db_cidrs(key[4:], 4)
                if cidrs:
                    ts, _e = fx.parse_targets(",".join(str(c) for c in cidrs))
                    target_sets.append(ts)
        if not target_sets:
            return _j({"ok": False, "error": "no ranges for those providers"})
        merged = target_sets[0]
        for extra in target_sets[1:]:
            merged = fx.TargetSet(list(merged.segs) + list(extra.segs))
        if merged.count == 0:
            return _j({"ok": False, "error": "provider ranges are empty"})
        label = "Providers: " + ", ".join(keys)[:55]
        scan, err = _begin_scan(fx, merged, endpoints,
                                max(1, min(300, int(threads))), label)
        if err:
            return _j({"ok": False, "error": err})
        return _j({"ok": True, "total": scan.stats.total, "targets": merged.count})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


_SCAN_FIELDS = ["host", "ip", "scheme", "port", "code", "state",
                "provider", "ip_provider", "cdn", "server", "elapsed_ms"]


def scan_export(fmt):
    """Export the current scan hits with the engine's own exporter, so the
    file format and layout are identical to the Termux build's."""
    try:
        fx = _engine()
        with fx._HITS_LOCK:
            hits = list(fx._HITS)
        if not hits:
            return _j({"ok": False, "error": "no hits to export yet"})
        label = _scan.label if _scan is not None else "scan"
        paths = fx.export_rows(hits, _SCAN_FIELDS, label, "scan", fmt=fmt)
        return _j({"ok": True, "files": [str(p) for p in paths], "count": len(hits)})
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
            "done": scan.skip_first + st.done, "total": st.total,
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


# --------------------------------------------------------------------------
# Engine settings (menu 16) — the same CFG the .py uses, persisted by the
# engine itself, so app and Termux stay in lock-step on the same data dir.
# --------------------------------------------------------------------------

def settings_get():
    try:
        fx = _engine()
        keys = [k for k in fx.DEFAULTS if not k.startswith("_")]
        return _j({"ok": True, "settings": {k: fx.CFG.get(k) for k in keys}})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def settings_set(key, value_json):
    try:
        fx = _engine()
        if key not in fx.DEFAULTS or key.startswith("_"):
            return _j({"ok": False, "error": "unknown setting: %s" % key})
        fx.CFG[key] = json.loads(value_json)
        fx._normalize_config()
        fx.CFG.save()
        return settings_get()
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# Provider DB: sync + built-in provider list
# --------------------------------------------------------------------------

def providers_sync():
    """The engine's summary fetch only tries the primary repo
    (raw.githubusercontent.com), which some networks cannot resolve; its
    per-file fetcher already knows mirrors. Retry the whole update with
    each mirror promoted to primary before giving up."""
    try:
        fx = _engine()
        original = fx._PROVIDER_REPO
        last_exc = None
        for root in [original] + list(fx._PROVIDER_MIRRORS):
            try:
                fx._PROVIDER_REPO = root
                summary = fx._provider_repo_update(force=True)
                return _j({"ok": True, "summary": _clean(summary), "source": root})
            except Exception as exc:  # noqa: BLE001
                last_exc = exc
            finally:
                fx._PROVIDER_REPO = original
        return _err(last_exc or RuntimeError("sync failed"))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def providers_builtin():
    try:
        fx = _engine()
        items = []
        for key, data in fx.PROVIDERS.items():
            items.append({
                "key": key,
                "name": fx.prov_name(key),
                "v4": len(data.get("v4", []) or []),
                "v6": len(data.get("v6", []) or []),
            })
        items.sort(key=lambda x: x["name"].lower())
        return _j({"ok": True, "providers": items})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# Port scanner (native job, same poll pattern as the network scanner)
# --------------------------------------------------------------------------

_pscan = None
_pscan_lock = threading.Lock()


class _PortScan:
    def __init__(self, fx, ip, label, ports, udp, threads):
        self.fx = fx
        self.ip = ip
        self.label = label
        self.ports = ports
        self.udp = udp
        self.threads = threads
        self.done = 0
        self.lock = threading.Lock()
        self.stop_flag = threading.Event()
        self.finished = False
        self.started = time.time()
        self.stats = fx.ScanStats(len(ports), "Port Scan", threads) if udp else None

    def run(self):
        fx = self.fx
        timeout = float(fx.CFG.get("port_timeout", 1.0))
        if self.udp:
            with fx._UDP_PORT_HITS_LOCK:
                fx._UDP_PORT_HITS = []

            def uwork(port):
                if self.stop_flag.is_set():
                    return
                try:
                    fx._udp_port_worker(port, self.stats, self.ip, timeout, None)
                except Exception:  # noqa: BLE001
                    pass
                with self.lock:
                    self.done += 1

            with ThreadPoolExecutor(max_workers=self.threads) as pool:
                list(pool.map(uwork, self.ports))
        else:
            def work(port):
                if self.stop_flag.is_set():
                    return
                try:
                    openp, ms, banner = fx._tcp_probe(self.ip, port, timeout, True)
                    if openp:
                        row = {"port": port, "service": fx.SERVICES.get(port, ""),
                               "ms": round(ms, 1), "banner": banner, "proto": "tcp"}
                        with fx._PORT_HITS_LOCK:
                            fx._PORT_HITS.append(row)
                except Exception:  # noqa: BLE001
                    pass
                with self.lock:
                    self.done += 1

            with fx._PORT_HITS_LOCK:
                fx._PORT_HITS = []
            with ThreadPoolExecutor(max_workers=self.threads) as pool:
                list(pool.map(work, self.ports))
        self.finished = True
        try:
            hits = self.hits()
            fx.add_history("Port Scan", self.label,
                           "%d open / %d ports" % (len(hits), len(self.ports)))
        except Exception:  # noqa: BLE001
            pass

    def hits(self):
        fx = self.fx
        if self.udp:
            with fx._UDP_PORT_HITS_LOCK:
                rows = list(fx._UDP_PORT_HITS)
            return [dict(r, proto="udp") if isinstance(r, dict) else {"port": r, "proto": "udp"}
                    for r in rows]
        with fx._PORT_HITS_LOCK:
            return list(fx._PORT_HITS)


def port_scan_start(params_json):
    global _pscan
    try:
        fx = _engine()
        params = json.loads(params_json)
        raw = (params.get("target") or "").strip()
        spec = (params.get("ports") or "").strip()
        udp = bool(params.get("udp", False))
        threads = max(1, min(300, int(params.get("threads", 100))))
        if not raw or not spec:
            return _j({"ok": False, "error": "target and ports are required"})
        host = fx.clean_host(raw)
        ip = host if fx.is_ip(host) else fx.resolve_v4(host)
        if not ip:
            return _j({"ok": False, "error": "could not resolve target"})
        ports = fx.parse_plain_ports(spec)
        if not ports:
            return _j({"ok": False, "error": "no valid ports in spec"})
        with _pscan_lock:
            if _pscan is not None and not _pscan.finished:
                return _j({"ok": False, "error": "a port scan is already running"})
            _pscan = _PortScan(fx, ip, raw, ports, udp, threads)
            threading.Thread(target=_pscan.run, daemon=True).start()
        return _j({"ok": True, "total": len(ports), "ip": ip})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def port_scan_poll():
    try:
        scan = _pscan
        if scan is None:
            return _j({"ok": True, "running": False, "done": 0, "total": 0, "hits": []})
        return _j({
            "ok": True, "running": not scan.finished,
            "done": scan.done, "total": len(scan.ports),
            "elapsed": round(time.time() - scan.started, 1),
            "hits": sorted(scan.hits(), key=lambda r: r.get("port", 0)),
        })
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def port_scan_stop():
    try:
        if _pscan is not None:
            _pscan.stop_flag.set()
        return _j({"ok": True})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# Reverse lookup, CDN finder, subdomains, Dosu (aggregated passive sources)
# --------------------------------------------------------------------------

def reverse_lookup(query):
    try:
        fx = _engine()
        q = fx.clean_host(query.strip())
        ip = q if fx.is_ip(q) else fx.resolve_v4(q)
        if not ip:
            return _j({"ok": False, "error": "could not resolve query"})
        out = {"ok": True, "query": q, "ip": ip}
        try:
            out["ptr"] = fx.ptr_lookup(ip)
        except Exception:  # noqa: BLE001
            out["ptr"] = ""
        try:
            out["hosts"] = fx._reverse_ip_hackertarget(ip)
        except Exception as exc:  # noqa: BLE001
            out["hosts"] = []
            out["hosts_error"] = str(exc)[:100]
        try:
            out["asn"] = fx.asn_lookup(ip)
        except Exception:  # noqa: BLE001
            pass
        try:
            out["geo"] = fx.geo_lookup(ip)
        except Exception:  # noqa: BLE001
            pass
        return _j(_clean(out))
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def cdn_check(host):
    try:
        fx = _engine()
        root = fx.clean_host(host.strip())
        if fx.is_ip(root):
            # IP mode: no page to crawl — probe the endpoint directly and
            # fingerprint whatever answers (CDN / provider / ASN / server).
            session = fx.new_session()
            res = None
            used_scheme = "https"
            for scheme, port in (("https", 443), ("http", 80)):
                res = fx.probe_endpoint(session, root, scheme, port)
                used_scheme = scheme
                if res.get("ok"):
                    break
            res = res or {}
            headers = res.get("headers") or {}
            info = fx.detect_cdn(headers, root, host=root) if headers else {}
            _pkey = fx.RANGES.lookup(root)
            row = {
                "host": root, "ip": root,
                "cdn": info.get("cdn", "") if isinstance(info, dict) else "",
                "provider": fx.prov_name(_pkey) if _pkey else "",
                "scheme": used_scheme,
                "code": res.get("code", 0),
                "server": headers.get("Server", "") if isinstance(headers, dict) else "",
            }
            try:
                asn = fx.asn_lookup(root)
                if isinstance(asn, dict):
                    row["asn"] = asn.get("asn", "")
                    row["asn_holder"] = asn.get("holder", "")
                    if not row["provider"]:
                        row["provider"] = asn.get("holder", "")
            except Exception:  # noqa: BLE001
                pass
            if not res.get("ok"):
                row["error"] = str(res.get("error") or "no answer on 443/80")[:140]
            try:
                fx.add_history("CDN Finder", root, "IP probe")
            except Exception:  # noqa: BLE001
                pass
            return _j({"ok": True, "host": root, "doc_ok": bool(res.get("ok")),
                       "hosts": _clean([row])})
        session = fx.new_session()
        doc, results = fx._collect_content_delivery_graph(root, session)
        out = {"ok": True, "host": root, "doc_ok": bool(doc.get("ok"))}
        if not doc.get("ok"):
            out["error"] = str(doc.get("error") or "could not fetch the site")[:160]
        rows = []
        for r in results or []:
            if isinstance(r, dict):
                rows.append({k: r.get(k) for k in
                             ("host", "ip", "cdn", "confidence_level", "confidence",
                              "provider", "asn", "asn_holder", "cname") if k in r})
        out["hosts"] = _clean(rows)
        try:
            fx.add_history("CDN Finder", root, "%d hosts" % len(rows))
        except Exception:  # noqa: BLE001
            pass
        return _j(out)
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def _aggregate(fn_map, arg):
    """Run passive source functions in parallel; merge their host sets."""
    found = set()
    by_source = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(fn, arg): name for name, fn in fn_map.items()}
        for fut in futures:
            name = futures[fut]
            try:
                values = fut.result() or set()
                hosts = {str(v).strip().lower() for v in values if v}
                by_source[name] = len(hosts)
                found |= hosts
            except Exception:  # noqa: BLE001
                by_source[name] = 0
    return sorted(found), by_source


def subdomains(domain):
    try:
        fx = _engine()
        d = fx.clean_host(domain.strip())
        sources = {
            "crt.sh": fx._src_crtsh, "hackertarget": fx._src_hackertarget,
            "alienvault": fx._src_alienvault, "rapiddns": fx._src_rapiddns,
            "jldc": fx._src_jldc, "urlscan": fx._src_urlscan,
            "wayback": fx._src_wayback, "dnsniffer": fx._src_dnsniffer,
        }
        hosts, by_source = _aggregate(sources, d)
        try:
            fx.add_history("Subdomain Finder", d, "%d found" % len(hosts))
        except Exception:  # noqa: BLE001
            pass
        return _j({"ok": True, "domain": d, "hosts": hosts, "by_source": by_source})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def dosu(keyword):
    try:
        fx = _engine()
        kw = keyword.strip()
        sources = {
            "crt.sh": fx._dosu_crtsh, "urlscan": fx._dosu_urlscan,
            "wayback": fx._dosu_wayback, "commoncrawl": fx._dosu_commoncrawl,
            "otx": fx._dosu_otx, "dnsniffer": fx._dosu_dnsniffer,
        }
        hosts, by_source = _aggregate(sources, kw)
        try:
            fx.add_history("Dosu Finder", kw, "%d found" % len(hosts))
        except Exception:  # noqa: BLE001
            pass
        return _j({"ok": True, "keyword": kw, "hosts": hosts, "by_source": by_source})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# Saved scans (checkpoints) + custom rules
# --------------------------------------------------------------------------

def saved_scans():
    try:
        fx = _engine()
        items = fx.list_scan_checkpoints()
        for item in items:
            spec = (item.get("extra") or {}).get("resume_spec") or {}
            item["resumable"] = bool(spec)
            item.pop("extra", None)
        return _j({"ok": True, "scans": _clean(items)})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def saved_scan_resume(key):
    try:
        fx = _engine()
        ck = fx.load_checkpoint(key)
        if not ck:
            return _j({"ok": False, "error": "checkpoint not found"})
        spec = (ck.get("extra") or {}).get("resume_spec") or {}
        if not spec:
            return _j({"ok": False, "error": "this checkpoint has no resume data"})
        target_set = fx._deserialize_target_set(spec["targets"])
        endpoints = [(str(s), int(p)) for s, p in spec["endpoints"]]
        scan, err = _begin_scan(fx, target_set, endpoints, 50,
                                "Resume: " + str(key)[:40],
                                skip_first=int(ck.get("done", 0)))
        if err:
            return _j({"ok": False, "error": err})
        return _j({"ok": True, "total": scan.stats.total,
                   "skipped": int(ck.get("done", 0))})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def saved_scan_delete(key):
    try:
        fx = _engine()
        fx.clear_checkpoint(key)
        return _j({"ok": True})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def rules_list():
    try:
        fx = _engine()
        return _j({"ok": True, "rules": _clean(fx._load_custom_network_rules())})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)
