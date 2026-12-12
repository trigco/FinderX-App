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
_cert_hash = ""


def _j(obj):
    return json.dumps(obj, default=str, ensure_ascii=False)


def _err(exc):
    return _j({"ok": False, "error": "%s: %s" % (type(exc).__name__, exc)})


def init(engine_path, cert_hash=""):
    """Called once by Kotlin with the absolute path of the bundled engine
    and the app's signing-certificate hash (the encrypted engine package
    is bound to it — a re-signed copy cannot load the engine)."""
    global _engine_path, _cert_hash
    _engine_path = engine_path
    _cert_hash = cert_hash or ""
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
        if path.endswith(".enc"):
            import engine_loader
            mod = engine_loader.load_module(path, _cert_hash)
        else:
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

def inspect_resolver(target):
    """Console parity: Resolver Pro -> 'Inspect custom resolver'.
    One call on any IP or hostname: is a DNS server answering there?
    Any DNS reply (even NXDOMAIN/REFUSED) means the resolver is live."""
    try:
        fx = _engine()
        raw = (target or "").strip().strip("[] ")
        if not raw:
            return _j({"ok": False, "error": "enter an IP or hostname"})
        import ipaddress as _ipmod
        try:
            addresses = [str(_ipmod.ip_address(raw))]
        except ValueError:
            v4, v6 = fx.resolve_all(fx.clean_host(raw))
            addresses = list(dict.fromkeys(list(v4) + list(v6)))
        if not addresses:
            return _j({"ok": False, "error": "could not resolve that hostname"})
        rows = []
        for address in addresses[:6]:
            res = fx._dns_udp_query(address, timeout=2.5)
            active = "error" not in res
            rows.append({
                "ip": address,
                "label": fx._dns_server_label(address),
                "active": active,
                "status": res.get("status", "") if active else "",
                "ms": res.get("ms", 0),
                "answered_by": res.get("answered_by", ""),
                "intercepted": bool(res.get("intercepted")),
                "error": "" if active else str(res.get("error", "no reply")),
            })
        return _j({"ok": True, "target": raw, "results": rows})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def engine_version():
    try:
        return _j({"ok": True, "version": _engine().__version__})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def dns_test(name, qtype="A", transport="udp", resolver_ip="", doh_url="",
             dot_ip="", dot_host=""):
    try:
        fx = _engine()
        resolver_ip = (resolver_ip or "").strip()
        doh_url = (doh_url or "").strip()
        dot_ip = (dot_ip or "").strip()
        dot_host = (dot_host or "").strip()
        if transport == "dot" and not dot_ip and dot_host:
            # Manual DoT entry gives only a hostname; the engine's DoT
            # query also needs the server IP.
            try:
                import socket as _socket
                dot_ip = _socket.gethostbyname(dot_host)
            except Exception:  # noqa: BLE001
                pass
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


# Extra DoH/DoT presets the engine's own tables do not carry. UDP and the
# core DoT list come from the engine itself (fx.DNS_PUBLIC_RESOLVERS and
# fx._DOT_RESOLVERS) so the app and the console never drift apart.
_DOH_PRESETS = [
    ("Google", "https://dns.google/dns-query"),
    ("Cloudflare", "https://cloudflare-dns.com/dns-query"),
    ("Quad9", "https://dns.quad9.net/dns-query"),
    ("AdGuard", "https://dns.adguard-dns.com/dns-query"),
    ("OpenDNS", "https://doh.opendns.com/dns-query"),
    ("Mullvad", "https://dns.mullvad.net/dns-query"),
    ("Control D", "https://freedns.controld.com/p0"),
    ("CleanBrowsing", "https://doh.cleanbrowsing.org/doh/security-filter/"),
]
_DOT_EXTRA = [
    ("AdGuard", "94.140.14.14", "dns.adguard-dns.com"),
    ("OpenDNS", "208.67.222.222", "dns.opendns.com"),
    ("NextDNS", "45.90.28.0", "dns.nextdns.io"),
    ("Mullvad", "194.242.2.2", "dns.mullvad.net"),
    ("Control D", "76.76.2.0", "p0.freedns.controld.com"),
]


def dns_presets():
    """All one-tap resolver presets: the engine's public DNS table (UDP),
    the engine's DoT table plus app extras, and the DoH list."""
    try:
        fx = _engine()
        def _short(n):
            for suffix in (" Public DNS", " Secure DNS", " Secure",
                           " Security", " Unfiltered", " DNS"):
                if n.endswith(suffix):
                    n = n[: -len(suffix)]
            return n.replace("UltraDNS", "").strip() or n

        udp = []
        for name, ips in fx.DNS_PUBLIC_RESOLVERS:
            for i, ip in enumerate(ips):
                udp.append({"name": name if i == 0 else name + " alt",
                            "short": _short(name) if i == 0 else _short(name) + " 2",
                            "ip": ip})
        dot = [{"name": n, "short": _short(n), "ip": ip, "host": h}
               for n, ip, h in fx._DOT_RESOLVERS]
        seen = {d["name"] for d in dot}
        for name, ip, host in _DOT_EXTRA:
            if name not in seen:
                dot.append({"name": name, "short": _short(name),
                            "ip": ip, "host": host})
        doh = [{"name": n, "short": _short(n), "url": u} for n, u in _DOH_PRESETS]
        return _j({"ok": True, "udp": udp, "dot": dot, "doh": doh})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def dns_test_all(name, qtype="A", transport="udp", only=""):
    """Compare-all: run the same query against every preset of one
    transport in parallel — the console Resolver Pro's default mode.
    Rows come back in preset order with status, time and first answers."""
    try:
        fx = _engine()
        presets = json.loads(dns_presets())
        transport = (transport or "udp").lower()
        wanted = {w.strip().lower() for w in (only or "").split(",") if w.strip()}
        jobs = []
        if transport == "udp":
            for p in presets["udp"]:
                if wanted:
                    # The user ticked specific chips: test exactly those
                    # (a provider's "2" chip is its real secondary IP,
                    # e.g. Google 2 = 8.8.4.4 — a distinct resolver).
                    if p["short"].lower() not in wanted:
                        continue
                elif p["name"].endswith(" alt"):
                    continue
                jobs.append((p["short"], {"resolver_ip": p["ip"]}))
        elif transport == "doh":
            for p in presets["doh"]:
                if wanted and p["short"].lower() not in wanted:
                    continue
                jobs.append((p["short"], {"doh_resolver": p["url"]}))
        elif transport == "dot":
            for p in presets["dot"]:
                if wanted and p["short"].lower() not in wanted:
                    continue
                jobs.append((p["short"], {"dot_ip": p["ip"],
                                           "dot_host": p["host"]}))
        else:
            return _j({"ok": False, "error": "unknown transport"})

        def run_one(job):
            label, kw = job
            try:
                res = fx.dns_test_query(name, qtype=qtype,
                                        transport=transport, **kw)
                res = dict(res)
                return {
                    "provider": label,
                    "resolver": res.get("resolver", ""),
                    "status": res.get("status", ""),
                    "ms": res.get("ms", 0),
                    "values": (res.get("values") or [])[:4],
                    "error": res.get("error", ""),
                    "answered_by": res.get("answered_by", ""),
                    "intercepted": bool(res.get("intercepted")),
                }
            except Exception as exc:  # noqa: BLE001
                return {"provider": label, "resolver": "", "status": "",
                        "ms": 0, "values": [], "error": str(exc)[:100]}

        with ThreadPoolExecutor(max_workers=8) as pool:
            rows = list(pool.map(run_one, jobs))
        # Interception is now measured, not guessed: the engine's wire
        # query records which IP actually answered (answered_by) and
        # flags replies whose source is not the resolver asked. The old
        # identical-answers heuristic is kept only as a weak extra hint
        # (CDN anycast domains legitimately answer identically).
        answered = [tuple(sorted(r["values"])) for r in rows
                    if r["values"] and not r["error"]]
        identical = len(answered) >= 3 and len(set(answered)) == 1
        intercepted_rows = [r for r in rows if r.get("intercepted")]
        from collections import Counter
        sources = Counter(r.get("answered_by", "") for r in intercepted_rows
                          if r.get("answered_by"))
        return _j({"ok": True, "rows": rows, "total": len(rows),
                   "identical_answers": identical,
                   "intercepted_count": len(intercepted_rows),
                   "interceptor": sources.most_common(1)[0][0] if sources else ""})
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
        conn_hdr = lh.get("connection", "").lower()
        out = {
            "ok": True, "host": host, "ip": ip, "scheme": scheme, "port": int(port),
            "code": res.get("code", 0), "elapsed_ms": res.get("elapsed_ms", 0),
            "error": res.get("error", ""), "ssl_error": bool(res.get("ssl_error")),
            "location": res.get("location") or lh.get("location", ""),
            "server": lh.get("server", ""),
            "headers": {str(k): str(v) for k, v in list(headers.items())[:40]},
            "method": (method or "").strip().upper() or str(fx.CFG.get("method", "GET")),
            # Connection + timing breakdown straight from the probe —
            # the console analyzer shows these; the app used to drop them.
            "connection": "close" if "close" in conn_hdr else "keep-alive",
            "tls_handshake": bool(res.get("tls_handshake")),
            "dns_ms": res.get("dns_ms", 0), "connect_ms": res.get("connect_ms", 0),
            "tls_ms": res.get("tls_ms", 0), "ttfb_ms": res.get("ttfb_ms", 0),
            "download_ms": res.get("download_ms", 0),
        }
        if res.get("ok"):
            try:
                info = fx.detect_cdn(headers, ip)
                if isinstance(info, dict):
                    cdn_name = info.get("cdn") or ""
                    # Standing rule: F5 BigIP is a Server, never a CDN.
                    if "bigip" in cdn_name.lower():
                        if not out["server"]:
                            out["server"] = cdn_name
                        cdn_name = ""
                    out["cdn"] = cdn_name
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


def response_deep(url):
    """Deep response scan: fetch the page, collect every resource URL it
    references (scripts, styles, images, links), probe each one and group
    the results by detected CDN — the level of the reference checker apps.
    Capped at 60 URLs so a heavy page stays a quick scan."""
    try:
        import re as _re
        from urllib.parse import urljoin, urlparse
        fx = _engine()
        raw = (url or "").strip()
        if not raw:
            return _j({"ok": False, "error": "empty URL"})
        if "://" not in raw:
            raw = "https://" + raw
        session = fx.new_session()
        started = time.time()
        resp = session.get(raw, timeout=12, allow_redirects=True,
                           headers={"Accept": "text/html,*/*"})
        page_url = resp.url or raw
        try:
            html = resp.text[:600_000]
        except Exception:  # noqa: BLE001
            html = ""
        found = [page_url]
        seen = {page_url}
        pattern = r"""(?:src|href)\s*=\s*["']([^"'#]+)["']"""
        for m in _re.finditer(pattern, html):
            full = urljoin(page_url, m.group(1).strip())
            if full.startswith(("http://", "https://")) and full not in seen:
                seen.add(full)
                found.append(full)
            if len(found) >= 60:
                break
        ip_cache = {}

        def probe(one):
            t0 = time.time()
            row = {"url": one, "code": 0, "cdn": "", "server": "",
                   "ms": 0, "error": ""}
            try:
                r = session.get(one, timeout=8, allow_redirects=False,
                                stream=True, headers={"Accept": "*/*"})
                row["code"] = r.status_code
                headers = {str(k): str(v) for k, v in r.headers.items()}
                row["server"] = headers.get("Server", "")
                host = urlparse(one).hostname or ""
                ip = ip_cache.get(host)
                if ip is None:
                    ip = host if fx.is_ip(host) else fx.resolve_v4(host)
                    ip_cache[host] = ip
                try:
                    info = fx.detect_cdn(headers, ip)
                    if isinstance(info, dict):
                        name = info.get("cdn") or ""
                        if "bigip" in name.lower():
                            if not row["server"]:
                                row["server"] = name
                            name = ""
                        row["cdn"] = name
                except Exception:  # noqa: BLE001
                    pass
                try:
                    r.close()
                except Exception:  # noqa: BLE001
                    pass
            except Exception as exc:  # noqa: BLE001
                row["error"] = str(exc)[:80]
            row["ms"] = int((time.time() - t0) * 1000)
            return row

        with ThreadPoolExecutor(max_workers=10) as pool:
            rows = list(pool.map(probe, found))
        counts = {}
        for row in rows:
            key = row["cdn"] or "Not detected"
            counts[key] = counts.get(key, 0) + 1
        return _j({"ok": True, "page": page_url, "total": len(rows),
                   "elapsed_ms": int((time.time() - started) * 1000),
                   "results": rows, "cdn_counts": counts})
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
        # Structured per-check outcomes for the app's Responses tab. The
        # engine's own feed lines are fixed-column terminal art (they
        # truncate badly on a phone), so the app records its own rows:
        # each worker marks its current item in a thread-local, and the
        # stats bump hook pairs it with the outcome kind/code.
        import collections as _collections
        self.recent = _collections.deque(maxlen=1000)
        self._local = threading.local()
        _orig_bump = self.stats.bump

        def _bump_wrap(kind, line, provider, code, _orig=_orig_bump):
            _orig(kind, line, provider, code)
            try:
                cur = getattr(self._local, "item", None)
                if cur is not None:
                    if cur in self._inflight:
                        self._inflight[cur] = True
                    self.recent.appendleft({
                        "scheme": cur[1], "host": cur[0], "port": cur[2],
                        "kind": str(kind), "code": str(code),
                        "provider": str(provider or ""),
                    })
            except Exception:  # noqa: BLE001
                pass

        self.stats.bump = _bump_wrap
        # Bounded bookkeeping: only the checks currently in flight are
        # tracked (a few hundred), never the whole scan. The first
        # version of this class materialised every check - a 10.5M-check
        # provider sweep built a 10.5M-item list plus 10.5M futures and
        # the phone killed the app before the first result.
        self._inflight = {}
        self._abandoned = False
        self.pause_flag = threading.Event()
        self.resume_spec = None
        self.executor = None
        self.started = time.time()
        self.finished = False

    def run(self):
        fx = self.fx
        endpoints = self.endpoints

        def work(item):
            while self.pause_flag.is_set() and not self.stop_flag.is_set():
                time.sleep(0.2)
            if self.stop_flag.is_set():
                return
            self._local.item = item
            try:
                fx._scan_worker(item, self.stats, self.sessions.get(), True, None, None)
            except Exception:  # noqa: BLE001 - one bad target never kills a scan
                pass

        def pair_stream():
            seen = 0
            for host in self.targets:
                for scheme, port in endpoints:
                    seen += 1
                    if seen <= self.skip_first:
                        continue
                    yield (host, scheme, port)

        self.executor = ThreadPoolExecutor(max_workers=self.threads)
        from concurrent.futures import wait, FIRST_COMPLETED
        idle_cap = max(60.0, float(fx.CFG.get("timeout", 5.0)) * 10)
        window = max(64, self.threads * 2)  # console run_scan parity
        pending = {}
        submitted = 0
        stream = pair_stream()
        stream_done = False
        try:
            while True:
                while (not stream_done and len(pending) < window
                       and not self.stop_flag.is_set()):
                    try:
                        item = next(stream)
                    except StopIteration:
                        stream_done = True
                        break
                    fut = self.executor.submit(work, item)
                    pending[fut] = item
                    self._inflight[item] = False
                    submitted += 1
                if not pending:
                    break
                done_now, _ = wait(list(pending), timeout=idle_cap,
                                   return_when=FIRST_COMPLETED)
                if not done_now:
                    if self.pause_flag.is_set():
                        continue  # paused: no progress is expected
                    # Stall watchdog: a probe can hang inside a C-level
                    # socket or DNS call Python cannot interrupt. If
                    # nothing completes for a long stretch, abandon the
                    # scan instead of spinning forever.
                    self._abandoned = True
                    self.stop_flag.set()
                    break
                for fut in done_now:
                    item = pending.pop(fut, None)
                    if item is not None and self._inflight.get(item):
                        self._inflight.pop(item, None)
                if stream_done and not pending:
                    break
        finally:
            self.executor.shutdown(wait=False)
            if self._abandoned:
                # In-flight checks the watchdog gave up on are recorded
                # one by one (bounded by the window); the never-started
                # remainder is accounted in bulk - the totals still add
                # up, without walking millions of rows.
                for item, bumped in list(self._inflight.items()):
                    if not bumped:
                        self._local.item = item
                        try:
                            self.stats.bump(
                                "error",
                                fx.scan_feed_line(item[1], item[0], "TIMEOUT",
                                                  fx.C_DEAD, port=item[2]),
                                None, "TIMEOUT")
                        except Exception:  # noqa: BLE001
                            pass
                total_pairs = self.targets.count * len(endpoints)
                accounted = self.skip_first + submitted
                remaining = total_pairs - accounted
                if remaining > 0:
                    with self.stats.lock:
                        self.stats.done += remaining
                        self.stats.errors += remaining
                    self.recent.appendleft({
                        "scheme": "", "host": "%d checks" % remaining,
                        "port": 0, "kind": "error", "code": "TIMEOUT",
                        "provider": "not run - scan stalled",
                    })
            self._inflight.clear()
            self.sessions.close()
            self.finished = True
            _save_checkpoint(self)
            try:
                fx.add_history("Network Scanner", self.label,
                               "%d hits / %d checks" % (self.stats.hits, self.stats.total))
            except Exception:  # noqa: BLE001
                pass


def _endpoints_for(protocols):
    return [_ENDPOINTS[p] for p in (protocols or ["http", "https"]) if p in _ENDPOINTS]


def _begin_scan(fx, target_set, endpoints, threads, label, skip_first=0,
                resume_spec=None):
    global _scan
    with _scan_lock:
        if _scan is not None and not _scan.finished:
            return None, "a scan is already running"
        with fx._HITS_LOCK:
            fx._HITS = []
        _scan = _NativeScan(fx, target_set, endpoints, threads, label, skip_first)
        _scan.resume_spec = resume_spec
        threading.Thread(target=_scan.run, daemon=True).start()
        return _scan, None


def scan_start(params_json, _skip=0, _spec=None):
    try:
        fx = _engine()
        params = json.loads(params_json)
        text = params.get("targets", "")
        threads = max(1, min(500, int(params.get("threads", 50))))
        endpoints = _endpoints_for(params.get("protocols"))
        if not endpoints:
            return _j({"ok": False, "error": "no protocols selected"})
        target_set, parse_errors = fx.parse_targets(text)
        if target_set.count == 0:
            return _j({"ok": False, "error": "no valid targets",
                       "parse_errors": parse_errors})
        label = text.strip().split("\n")[0][:60]
        spec = _spec or {"kind": "targets", "text": text,
                         "protocols": params.get("protocols"),
                         "threads": threads}
        scan, err = _begin_scan(fx, target_set, endpoints, threads, label,
                                skip_first=int(_skip or 0), resume_spec=spec)
        if err:
            return _j({"ok": False, "error": err})
        return _j({"ok": True, "total": scan.stats.total,
                   "targets": target_set.count, "parse_errors": parse_errors})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_start_file(path, protocols_json, threads, _skip=0, _spec=None):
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
        spec = _spec or {"kind": "file", "path": path,
                         "protocols": json.loads(protocols_json),
                         "threads": int(threads)}
        scan, err = _begin_scan(fx, target_set, endpoints,
                                max(1, min(500, int(threads))), label,
                                skip_first=int(_skip or 0), resume_spec=spec)
        if err:
            return _j({"ok": False, "error": err})
        return _j({"ok": True, "total": scan.stats.total,
                   "targets": target_set.count, "unmatched": unmatched_n})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_start_files(paths_json, protocols_json, threads, _skip=0, _spec=None):
    """Import & Scan with several files at once: parse each with the
    engine's smart parser and merge all targets into one scan."""
    try:
        fx = _engine()
        endpoints = _endpoints_for(json.loads(protocols_json))
        if not endpoints:
            return _j({"ok": False, "error": "no protocols selected"})
        paths = json.loads(paths_json)
        segs = []
        total_unmatched = 0
        used = 0
        for path in paths:
            target_set, unmatched, _records = fx.parse_file_targets(path)
            total_unmatched += unmatched if isinstance(unmatched, int) else len(unmatched or [])
            if target_set.count:
                segs.extend(target_set.segs)
                used += 1
        if not segs:
            return _j({"ok": False, "error": "no targets found in the selected files",
                       "unmatched": total_unmatched})
        merged = fx.TargetSet(segs)
        label = "%d file(s) import" % used
        spec = _spec or {"kind": "files", "paths": paths,
                         "protocols": json.loads(protocols_json),
                         "threads": int(threads)}
        scan, err = _begin_scan(fx, merged, endpoints,
                                max(1, min(500, int(threads))), label,
                                skip_first=int(_skip or 0), resume_spec=spec)
        if err:
            return _j({"ok": False, "error": err})
        return _j({"ok": True, "total": scan.stats.total,
                   "targets": merged.count, "unmatched": total_unmatched,
                   "files": used})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def provider_ranges(key):
    """One provider's CIDR list, for the per-range selection UI - the
    console has always let him scan a chosen subset of a provider's
    ranges; the app only offered whole providers until now."""
    try:
        fx = _engine()
        if key.startswith("ext:"):
            slug = key[4:]
            v4 = [str(c) for c in (fx._provider_db_cidrs(slug, 4) or [])]
            v6 = [str(c) for c in (fx._provider_db_cidrs(slug, 6) or [])]
            return _j({"ok": True, "v4": v4, "v6": v6})
        data = fx.PROVIDERS.get(key) or {}
        return _j({"ok": True,
                   "v4": [str(c) for c in (data.get("v4") or [])],
                   "v6": [str(c) for c in (data.get("v6") or [])]})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_start_providers(keys_json, protocols_json, threads, selections_json="",
                         _skip=0, _spec=None):
    """Scan provider CIDR ranges: built-in provider keys, or 'ext:<slug>'
    for providers synced into the external DB. selections_json optionally
    maps a built-in key to the exact CIDRs to scan for it (the console's
    custom subset selection); keys absent from the map scan in full."""
    try:
        fx = _engine()
        keys = json.loads(keys_json)
        endpoints = _endpoints_for(json.loads(protocols_json))
        if not endpoints:
            return _j({"ok": False, "error": "no protocols selected"})
        try:
            selections = json.loads(selections_json) if selections_json else {}
        except Exception:  # noqa: BLE001
            selections = {}
        if not isinstance(selections, dict):
            selections = {}
        builtin = [k for k in keys if not k.startswith("ext:")]
        full_keys = [k for k in builtin if k not in selections]
        sub_keys = [k for k in builtin if k in selections]
        target_sets = []
        if full_keys:
            target_sets.append(fx.provider_targets(full_keys))
        if sub_keys:
            target_sets.append(fx.provider_targets(
                sub_keys,
                {k: [str(c) for c in (selections.get(k) or [])] for k in sub_keys}))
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
        spec = _spec or {"kind": "providers", "keys": keys,
                         "protocols": json.loads(protocols_json),
                         "threads": int(threads),
                         "selections": selections}
        scan, err = _begin_scan(fx, merged, endpoints,
                                max(1, min(500, int(threads))), label,
                                skip_first=int(_skip or 0), resume_spec=spec)
        if err:
            return _j({"ok": False, "error": err})
        return _j({"ok": True, "total": scan.stats.total, "targets": merged.count})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# Pause / resume. The engine already tracks exactly how many checks are
# done; the app persists that as a checkpoint file next to the engine, so
# an interrupted scan (stopped, paused forever, app closed) can resume
# where it left off instead of starting over.
# --------------------------------------------------------------------------

def _checkpoint_file():
    base = os.path.dirname(os.path.abspath(_engine_path)) if _engine_path else "."
    return os.path.join(base, "app_scan_checkpoint.json")


def _save_checkpoint(scan):
    try:
        if not scan.resume_spec:
            return
        done = scan.skip_first + scan.stats.done
        payload = {
            "spec": scan.resume_spec,
            "label": scan.label,
            "done": done,
            "total": scan.stats.total,
            "hits": scan.stats.hits,
            "ts": int(time.time()),
        }
        tmp = _checkpoint_file() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(payload, fh)
        os.replace(tmp, _checkpoint_file())
    except Exception:  # noqa: BLE001 - a failed checkpoint never fails a scan
        pass


def scan_checkpoint():
    """Returns the resumable checkpoint, if one exists and is incomplete."""
    try:
        path = _checkpoint_file()
        if not os.path.exists(path):
            return _j({"ok": True, "available": False})
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        if _scan is not None and not _scan.finished:
            return _j({"ok": True, "available": False})
        done, total = int(data.get("done", 0)), int(data.get("total", 0))
        return _j({"ok": True, "available": 0 < done < total,
                   "done": done, "total": total,
                   "label": data.get("label", "scan"),
                   "hits": data.get("hits", 0)})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)



def scan_restart():
    """Restart the last scan from the beginning: same spec as the
    checkpoint, zero skip. Stop must never strand the user."""
    try:
        with open(_checkpoint_file(), encoding="utf-8") as fh:
            data = json.load(fh)
        spec = data["spec"]
        kind = spec.get("kind")
        if kind == "targets":
            return scan_start(json.dumps({
                "targets": spec["text"], "protocols": spec["protocols"],
                "threads": spec["threads"]}), _skip=0, _spec=spec)
        if kind == "file":
            return scan_start_file(spec["path"], json.dumps(spec["protocols"]),
                                   spec["threads"], _skip=0, _spec=spec)
        if kind == "files":
            return scan_start_files(json.dumps(spec["paths"]),
                                    json.dumps(spec["protocols"]),
                                    spec["threads"], _skip=0, _spec=spec)
        if kind == "providers":
            return scan_start_providers(
                json.dumps(spec["keys"]), json.dumps(spec["protocols"]),
                spec["threads"], _skip=0, _spec=spec,
                selections_json=json.dumps(spec.get("selections") or {}))
        return _j({"ok": False, "error": "unknown checkpoint kind"})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)

def scan_pause():
    try:
        if _scan is not None and not _scan.finished:
            _scan.pause_flag.set()
            _save_checkpoint(_scan)
        return _j({"ok": True, "paused": True})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_unpause():
    try:
        if _scan is not None:
            _scan.pause_flag.clear()
        return _j({"ok": True, "paused": False})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def scan_resume():
    """Resume the saved checkpoint: same targets/protocols, skipping the
    checks already done, with the earlier hits merged back into results."""
    try:
        fx = _engine()
        with open(_checkpoint_file(), encoding="utf-8") as fh:
            data = json.load(fh)
        spec = data["spec"]
        skip = int(data.get("done", 0))
        with fx._HITS_LOCK:
            saved_hits = list(fx._HITS)
        kind = spec.get("kind")
        if kind == "targets":
            result = scan_start(json.dumps({
                "targets": spec["text"], "protocols": spec["protocols"],
                "threads": spec["threads"]}), _skip=skip, _spec=spec)
        elif kind == "file":
            result = scan_start_file(spec["path"], json.dumps(spec["protocols"]),
                                     spec["threads"], _skip=skip, _spec=spec)
        elif kind == "files":
            result = scan_start_files(json.dumps(spec["paths"]),
                                      json.dumps(spec["protocols"]),
                                      spec["threads"], _skip=skip, _spec=spec)
        elif kind == "providers":
            result = scan_start_providers(json.dumps(spec["keys"]),
                                          json.dumps(spec["protocols"]),
                                          spec["threads"], _skip=skip, _spec=spec,
                                          selections_json=json.dumps(spec.get("selections") or {}))
        else:
            return _j({"ok": False, "error": "unknown checkpoint kind"})
        parsed = json.loads(result)
        if parsed.get("ok") and saved_hits:
            with fx._HITS_LOCK:
                fx._HITS[:] = saved_hits + list(fx._HITS)
        return result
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


def _scan_rate(scan):
    """Live scan speed in checks per second (None while paused/settling).

    Windowed over the last ~10s of poll samples, like the console's EWMA
    rate - the old cumulative done/elapsed priced engine startup and DNS
    warmup into the ETA for the whole scan."""
    try:
        st = scan.stats
        if st.done <= 0 or scan.pause_flag.is_set():
            return None
        now = time.time()
        samples = getattr(scan, "_rate_samples", None)
        if samples is None:
            samples = scan._rate_samples = [(scan.started, 0)]
        samples.append((now, st.done))
        while len(samples) > 2 and samples[0][0] < now - 10.0:
            samples.pop(0)
        t0, d0 = samples[0]
        if now - t0 < 2.0:
            return None
        return round((st.done - d0) / (now - t0), 1)
    except Exception:  # noqa: BLE001
        return None


def _eta_seconds(scan):
    """Estimated seconds left in the running scan, from the live rate.
    None until the rate settles (or while paused — the clock stretches)."""
    try:
        st = scan.stats
        done_now = scan.skip_first + st.done
        left = st.total - done_now
        if left <= 0 or st.done <= 0 or scan.pause_flag.is_set():
            return None
        rate = _scan_rate(scan)
        if not rate or rate <= 0:
            return None
        return round(left / rate)
    except Exception:  # noqa: BLE001
        return None


def scan_poll(light=0):
    """Progress snapshot. light=1 (notification service) returns counts
    only - the full payload (recent rows + hits) is JSON-serialised under
    the GIL on every poll, so polling it from two places every 700ms/3s
    stole worker CPU on low-end phones. Full poll caps recent at the
    newest 250 rows (deque still keeps 1000; recent_count is the true
    count) and no longer regex-strips a feed the UI never renders."""
    try:
        scan = _scan
        if scan is None:
            return _j({"ok": True, "running": False, "done": 0, "total": 0, "hits": []})
        fx = scan.fx
        st = scan.stats
        spec = scan.resume_spec or {}
        base = {
            "ok": True,
            "running": not scan.finished,
            "paused": bool(scan.pause_flag.is_set()) and not scan.finished,
            "stopping": scan.stop_flag.is_set() and not scan.finished,
            "done": scan.skip_first + st.done, "total": st.total,
            "hits_count": st.hits, "errors": st.errors,
            "redirects": st.redirects, "other": st.other,
            "threads": scan.threads,
            "protocols": spec.get("protocols") or [e[0] for e in scan.endpoints],
            "elapsed": round(time.time() - scan.started, 1),
            "eta_seconds": _eta_seconds(scan),
            "rate_per_sec": _scan_rate(scan),
        }
        if light:
            return _j(base)
        with fx._HITS_LOCK:
            hits = list(fx._HITS)
        base.update({
            "by_code": dict(st.by_code),
            "redirect_targets": dict(st.redirect_targets.most_common(5)),
            "portal_redirects": sum(
                count for target, count in st.redirect_targets.items()
                if any(hint in str(target).lower() for hint in
                       ("filter.ncnd", "ncnd.", "captive", "portal",
                        "wdp.", "hotspot", "splash", "blocked", "filter."))
            ),
            "portal_target": next(
                (str(t) for t, _c in st.redirect_targets.most_common(5)
                 if any(hint in str(t).lower() for hint in
                        ("filter.ncnd", "ncnd.", "captive", "portal",
                         "wdp.", "hotspot", "splash", "blocked", "filter."))),
                "",
            ),
            "recent": list(scan.recent)[:250],
            "recent_count": len(scan.recent),
            "feed": [],
            "hits": hits[-300:],
        })
        return _j(base)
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
                "role": "direct IP probe",
                "schemes": [{
                    "scheme": used_scheme,
                    "port": 443 if used_scheme == "https" else 80,
                    "code": res.get("code", 0), "ok": bool(res.get("ok")),
                    "error": str(res.get("error") or "")[:100],
                    "server": headers.get("Server", "") if isinstance(headers, dict) else "",
                    "elapsed_ms": res.get("elapsed_ms", 0),
                    "tls_handshake": bool(res.get("tls_handshake")),
                }],
            }
            if "bigip" in row["cdn"].lower():
                if not row["server"]:
                    row["server"] = row["cdn"]
                row["cdn"] = ""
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

        def slim(r):
            row = {k: r.get(k) for k in
                   ("host", "ip", "cdn", "confidence_level", "confidence",
                    "provider", "asn", "asn_holder", "cname", "role") if k in r}
            schemes = []
            for h in r.get("http") or []:
                if isinstance(h, dict):
                    hh = h.get("headers") or {}
                    schemes.append({
                        "scheme": h.get("scheme", ""), "port": h.get("port", 0),
                        "code": h.get("code", 0), "ok": bool(h.get("ok")),
                        "error": str(h.get("error") or "")[:100],
                        "server": hh.get("Server", "") if isinstance(hh, dict) else "",
                        "elapsed_ms": h.get("elapsed_ms", 0),
                        "tls_handshake": bool(h.get("tls_handshake")),
                    })
            row["schemes"] = schemes
            return row

        rows = []
        # The console puts the root/origin probe first; the graph itself
        # only returns discovered hosts, so probe the root explicitly.
        try:
            root_probe = fx._probe_delivery_host(root, session, {"landing:root"})
            if isinstance(root_probe, dict):
                root_probe["role"] = "origin / primary"
                rows.append(slim(root_probe))
        except Exception:  # noqa: BLE001
            pass
        for r in results or []:
            if isinstance(r, dict):
                rows.append(slim(r))
        out["hosts"] = _clean(rows)
        try:
            fx.add_history("CDN Finder", root, "%d hosts" % len(rows))
        except Exception:  # noqa: BLE001
            pass
        return _j(out)
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def _aggregate(fn_map, arg):
    """Run passive source functions in parallel; merge their host sets.

    Returns (hosts, by_source, errors) - errors carries a short reason
    per failed source so the UI can say why a source contributed
    nothing instead of silently showing an empty result."""
    found = set()
    by_source = {}
    errors = {}
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {pool.submit(fn, arg): name for name, fn in fn_map.items()}
        for fut in futures:
            name = futures[fut]
            try:
                values = fut.result() or set()
                hosts = {str(v).strip().lower() for v in values if v}
                by_source[name] = len(hosts)
                found |= hosts
            except Exception as exc:  # noqa: BLE001
                by_source[name] = 0
                errors[name] = str(exc)[:90]
    return sorted(found), by_source, errors


def _src_certspotter(fx, domain):
    """Extra passive source (app-only): CertSpotter certificate log API."""
    session = fx.new_session()
    resp = session.get(
        "https://api.certspotter.com/v1/issuances",
        params={"domain": domain, "include_subdomains": "true",
                "expand": "dns_names"},
        timeout=20,
    )
    hosts = set()
    for item in resp.json() or []:
        for name in item.get("dns_names") or []:
            name = str(name).strip().lower().lstrip("*.")
            if name.endswith(domain):
                hosts.add(name)
    return hosts


def _src_anubis(fx, domain):
    """Extra passive source (app-only): Anubis subdomain database."""
    session = fx.new_session()
    resp = session.get("https://jonlu.ca/anubis/subdomains/" + domain,
                       timeout=20)
    return {str(v).strip().lower() for v in (resp.json() or [])
            if str(v).strip().lower().endswith(domain)}


def subdomains(domain):
    try:
        fx = _engine()
        d = fx.clean_host(domain.strip())
        sources = {
            "crt.sh": fx._src_crtsh, "hackertarget": fx._src_hackertarget,
            "alienvault": fx._src_alienvault, "rapiddns": fx._src_rapiddns,
            "jldc": fx._src_jldc, "urlscan": fx._src_urlscan,
            "wayback": fx._src_wayback, "dnsniffer": fx._src_dnsniffer,
            "certspotter": lambda arg: _src_certspotter(fx, arg),
            "anubis": lambda arg: _src_anubis(fx, arg),
        }
        hosts, by_source, errors = _aggregate(sources, d)
        try:
            fx.add_history("Subdomain Finder", d, "%d found" % len(hosts))
        except Exception:  # noqa: BLE001
            pass
        return _j({"ok": True, "domain": d, "hosts": hosts, "by_source": by_source, "errors": errors})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def dosu(keyword):
    try:
        fx = _engine()
        kw = keyword.strip()
        # Only sources that answer a bare keyword without an API key:
        # wayback/commoncrawl need a domain, OTX/DNSniffer need auth.
        sources = {
            "crt.sh": fx._dosu_crtsh, "urlscan": fx._dosu_urlscan,
            "rapiddns": fx._dosu_rapiddns,
            "bing": fx._dosu_bing, "duckduckgo": fx._dosu_duckduckgo,
        }
        hosts, by_source, errors = _aggregate(sources, kw)
        # Phase 2 - root expansion. A keyword lives inside root domains
        # (robi.com.bd, facemarshal.com); expanding the top roots through
        # the subdomain sources finds the siblings phase 1 cannot see
        # (robi.facemarshal.com style hosts hide under their root).
        from collections import Counter
        roots = Counter()
        for host in hosts:
            root = fx._registrable_domain(host)
            if root:
                roots[root] += 1
        expand_roots = [r for r, _ in roots.most_common(10)]
        found = set(hosts)

        def expand_one(root):
            sub_sources = {
                "crt.sh": fx._src_crtsh, "hackertarget": fx._src_hackertarget,
                "rapiddns": fx._src_rapiddns, "jldc": fx._src_jldc,
                "certspotter": lambda arg: _src_certspotter(fx, arg),
                "anubis": lambda arg: _src_anubis(fx, arg),
            }
            sub_hosts, _bs, _err = _aggregate(sub_sources, root)
            # A root containing the keyword contributes all its
            # subdomains; other roots only keyword-matching hosts.
            keep = [h for h in sub_hosts if kw.lower() in root or kw.lower() in h]
            return root, keep

        # Roots expand in parallel - sequential expansion made Dosu
        # take minutes on mobile data.
        with ThreadPoolExecutor(max_workers=5) as pool:
            for root, keep in pool.map(expand_one, expand_roots):
                new_hosts = [h for h in keep if h not in found]
                found |= set(keep)
                by_source["expand " + root] = len(new_hosts)
        hosts = sorted(found)
        try:
            fx.add_history("Dosu Finder", kw, "%d found" % len(hosts))
        except Exception:  # noqa: BLE001
            pass
        return _j({"ok": True, "keyword": kw, "hosts": hosts, "by_source": by_source, "errors": errors})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def reverse_ip(ip):
    """Domains sharing one IP - big providers host many domains per
    address, so an IP result is a list, not a single name."""
    try:
        fx = _engine()
        ip = ip.strip()
        if not fx.is_ip(ip):
            return _j({"ok": False, "error": "not an IP address"})

        def hackertarget(_arg):
            import requests as _rq
            resp = _rq.get(
                "https://api.hackertarget.com/reverseiplookup/",
                params={"q": ip}, timeout=25)
            hosts = set()
            for line in resp.text.splitlines():
                host = fx.clean_host(line.strip())
                if host and "." in host and " " not in host:
                    hosts.add(host)
            return hosts

        def urlscan(_arg):
            import requests as _rq
            resp = _rq.get(
                "https://urlscan.io/api/v1/search/",
                params={"q": "ip:" + ip, "size": 100}, timeout=25)
            hosts = set()
            for row in (resp.json() or {}).get("results", []):
                domain = ((row.get("page") or {}).get("domain") or "").strip().lower()
                if domain:
                    hosts.add(domain)
            return hosts

        hosts, by_source, errors = _aggregate(
            {"hackertarget": hackertarget, "urlscan": urlscan}, ip)
        return _j({"ok": True, "ip": ip, "hosts": hosts[:1000],
                   "total": len(hosts), "by_source": by_source,
                   "errors": errors})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


_PORTAL_HINTS = ("filter.ncnd", "ncnd.", "captive", "portal", "wdp.",
                 "hotspot", "splash", "blocked", "filter.")


def response_chain(url):
    """Follow a redirect chain hop by hop - domain, status, resolved
    IP, provider and portal markers per hop, so an ISP filter portal
    in the middle of the chain is named instead of hidden."""
    try:
        import time as _time
        from urllib.parse import urljoin, urlsplit
        fx = _engine()
        current = url.strip()
        if "://" not in current:
            current = "http://" + current
        session = fx.new_session()
        hops = []
        visited = set()
        verdict = ""
        for _step in range(10):
            if current in visited:
                verdict = "loop"
                break
            visited.add(current)
            parts = urlsplit(current)
            host = fx.clean_host(parts.hostname or "")
            ip = host if fx.is_ip(host) else (fx.resolve_v4(host) or "")
            started = _time.time()
            try:
                resp = session.get(current, allow_redirects=False, timeout=12)
                code = resp.status_code
                location = resp.headers.get("Location", "")
                server = resp.headers.get("Server", "")
            except Exception as exc:  # noqa: BLE001
                hops.append({"url": current, "host": host, "ip": ip,
                             "code": 0, "error": str(exc)[:90],
                             "portal": False, "provider": "", "server": "",
                             "ms": int((_time.time() - started) * 1000)})
                verdict = "error"
                break
            provider = ""
            if ip and fx.is_ip(ip):
                key = fx.RANGES.lookup(ip)
                provider = fx.prov_name(key) if key else ""
                try:
                    ext = fx._provider_db_lookup(ip)
                    if ext:
                        provider = ext.get("name") or provider
                except Exception:  # noqa: BLE001
                    pass
            portal = any(hint in host for hint in _PORTAL_HINTS)
            hops.append({"url": current, "host": host, "ip": ip,
                         "code": code, "location": location,
                         "server": server, "provider": provider,
                         "portal": portal,
                         "ms": int((_time.time() - started) * 1000)})
            if code in (301, 302, 303, 307, 308) and location:
                current = urljoin(current, location)
                continue
            verdict = "portal" if portal else "final"
            break
        else:
            verdict = "too-many-hops"
        if any(h.get("portal") for h in hops) and verdict == "final":
            verdict = "via-portal"
        return _j({"ok": True, "hops": hops, "verdict": verdict})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


# --------------------------------------------------------------------------
# Saved scans (checkpoints) + custom rules
# --------------------------------------------------------------------------

def ranges_sync():
    """Native version of the console 'Sync Provider CIDRs' tool (menu 13).

    The console tool keeps its fetchers as closures inside an interactive
    function, so they cannot be called directly; this mirrors them using
    the engine's own top-level helpers (http_json / http_text /
    _merge_provider_ranges / save_range_cache), so merged ranges land in
    exactly the same store the console would produce."""
    try:
        import ipaddress
        import re as _re
        from datetime import datetime, timezone
        from html import unescape as _unescape

        fx = _engine()
        warnings_map = {}

        def ripestat_ranges(asn, expected_holder):
            params = {"resource": "AS%d" % asn, "sourceapp": "FinderX"}
            overview = fx.http_json(
                "https://stat.ripe.net/data/as-overview/data.json",
                timeout=15, params=params)
            if overview.get("status") != "ok":
                raise RuntimeError("RIPEstat ASN lookup failed")
            holder = str((overview.get("data") or {}).get("holder", ""))
            holder_key = _re.sub(r"[^a-z0-9]", "", holder.lower())
            expected_key = _re.sub(r"[^a-z0-9]", "", expected_holder.lower())
            if expected_key not in holder_key:
                raise RuntimeError("AS%d holder changed (got %s)"
                                   % (asn, holder or "unknown"))
            query = dict(params, min_peers_seeing=10)
            feed = fx.http_json(
                "https://stat.ripe.net/data/announced-prefixes/data.json",
                timeout=20, params=query)
            if feed.get("status") != "ok":
                raise RuntimeError("RIPEstat announced-prefixes request failed")
            now_utc = datetime.now(timezone.utc).replace(tzinfo=None)
            v4, v6 = [], []
            for row in (feed.get("data") or {}).get("prefixes", []):
                timelines = row.get("timelines") or []
                if timelines:
                    recent = False
                    for timeline in timelines:
                        end = timeline.get("endtime")
                        if not end:
                            recent = True
                            break
                        try:
                            seen = datetime.strptime(str(end)[:19],
                                                     "%Y-%m-%dT%H:%M:%S")
                            if (now_utc - seen).total_seconds() <= 48 * 3600:
                                recent = True
                                break
                        except ValueError:
                            continue
                    if not recent:
                        continue
                try:
                    net = ipaddress.ip_network(str(row.get("prefix", "")),
                                               strict=False)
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
                except Exception as exc:  # noqa: BLE001
                    errors.append("AS%d: %s" % (asn, str(exc)[:90]))
            return v4, v6, used, errors

        def mark_synced(key, source):
            fx.PROVIDERS[key]["source"] = source
            fx.PROVIDERS[key]["synced"] = time.strftime("%Y-%m-%d %H:%M")

        def sync_cf():
            v4 = [x for x in fx.http_text("https://www.cloudflare.com/ips-v4", timeout=12).split() if "/" in x]
            v6 = [x for x in fx.http_text("https://www.cloudflare.com/ips-v6", timeout=12).split() if "/" in x]
            if not v4:
                raise RuntimeError("Cloudflare official feed was empty")
            b4, b6, used, errors = fetch_bgp([(13335, "Cloudflare")])
            fx._merge_provider_ranges("cloudflare", v4 + b4, v6 + b6)
            mark_synced("cloudflare", "merged: Cloudflare official + RIPEstat BGP " + ",".join(used))
            if errors:
                warnings_map["Cloudflare"] = "; ".join(errors)
            return len(fx.PROVIDERS["cloudflare"]["v4"]) + len(fx.PROVIDERS["cloudflare"]["v6"])

        def sync_cf_front():
            j = fx.http_json("https://ip-ranges.amazonaws.com/ip-ranges.json", timeout=18)
            v4 = [p["ip_prefix"] for p in j.get("prefixes", [])
                  if p.get("service") == "CLOUDFRONT" and p.get("region") == "GLOBAL"]
            v6 = [p["ipv6_prefix"] for p in j.get("ipv6_prefixes", [])
                  if p.get("service") == "CLOUDFRONT" and p.get("region") == "GLOBAL"]
            if not v4:
                raise RuntimeError("AWS CLOUDFRONT/GLOBAL feed was empty")
            fx._merge_provider_ranges("cloudfront", v4, v6)
            mark_synced("cloudfront", "merged: AWS CloudFront GLOBAL official feed")
            return len(fx.PROVIDERS["cloudfront"]["v4"]) + len(fx.PROVIDERS["cloudfront"]["v6"])

        def sync_google():
            j = fx.http_json("https://www.gstatic.com/ipranges/goog.json", timeout=15)
            v4 = [p["ipv4Prefix"] for p in j.get("prefixes", []) if "ipv4Prefix" in p]
            v6 = [p["ipv6Prefix"] for p in j.get("prefixes", []) if "ipv6Prefix" in p]
            if not v4:
                raise RuntimeError("Google official feed was empty")
            fx._merge_provider_ranges("google", v4, v6)
            mark_synced("google", "merged: Google official feed")
            return len(fx.PROVIDERS["google"]["v4"]) + len(fx.PROVIDERS["google"]["v6"])

        def sync_fastly():
            j = fx.http_json("https://api.fastly.com/public-ip-list", timeout=18)
            v4 = [x for x in j.get("addresses", []) if "/" in str(x)]
            v6 = [x for x in j.get("ipv6_addresses", []) if "/" in str(x)]
            if not v4:
                raise RuntimeError("Fastly official public-ip-list feed was empty")
            b4, b6, used, errors = fetch_bgp([(54113, "Fastly")])
            fx._merge_provider_ranges("fastly", v4 + b4, v6 + b6)
            mark_synced("fastly", "merged: Fastly official + RIPEstat BGP " + ",".join(used))
            if errors:
                warnings_map["Fastly"] = "; ".join(errors)
            return len(fx.PROVIDERS["fastly"]["v4"]) + len(fx.PROVIDERS["fastly"]["v6"])

        def sync_bgp_provider(key, pairs, label):
            v4, v6, used, errors = fetch_bgp(pairs)
            if not (v4 or v6):
                raise RuntimeError("No recent global prefixes were returned by RIPEstat")
            fx._merge_provider_ranges(key, v4, v6)
            mark_synced(key, "RIPEstat BGP supplement " + ",".join(used))
            if errors:
                warnings_map[label] = "; ".join(errors)
            return len(v4) + len(v6)

        def sync_azure_frontdoor():
            page = _unescape(fx.http_text(
                "https://www.microsoft.com/en-us/download/confirmation.aspx?id=56519",
                timeout=18))
            matches = _re.findall(
                r"(https?://download\.microsoft\.com/download/[^\"'<>\s]*"
                r"ServiceTags_Public_(\d{8})\.json)", page, _re.I)
            if not matches:
                raise RuntimeError("Microsoft Download Center did not expose a dated Service Tags JSON link")
            download_url, feed_date = max(matches, key=lambda item: item[1])
            data = fx.http_json(download_url, timeout=30)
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
            fx._merge_provider_ranges("azure_frontdoor", v4, [])
            mark_synced("azure_frontdoor", "Microsoft Service Tags " + feed_date)
            return len(fx.PROVIDERS["azure_frontdoor"]["v4"])

        tasks = [
            ("Cloudflare", sync_cf), ("CloudFront", sync_cf_front),
            ("Google", sync_google), ("Fastly", sync_fastly),
            ("Akamai (BGP)", lambda: sync_bgp_provider(
                "akamai", [(20940, "Akamai"), (16625, "Akamai"), (21342, "Akamai")], "Akamai")),
            ("Imperva (BGP)", lambda: sync_bgp_provider(
                "imperva", [(19551, "Incapsula")], "Imperva")),
            ("CDN77 (BGP)", lambda: sync_bgp_provider(
                "cdn77", [(60068, "CDN77")], "CDN77")),
            ("Gcore (BGP)", lambda: sync_bgp_provider(
                "gcore", [(199524, "G-Core")], "Gcore")),
            ("Azure Front Door", sync_azure_frontdoor),
        ]
        results = []
        with ThreadPoolExecutor(max_workers=5) as pool:
            futures = {pool.submit(fn): name for name, fn in tasks}
            for fut in futures:
                name = futures[fut]
                try:
                    results.append({"name": name, "ok": True,
                                    "count": int(fut.result())})
                except Exception as exc:  # noqa: BLE001
                    results.append({"name": name, "ok": False,
                                    "error": str(exc)[:120]})
        fx.RANGES.rebuild()
        fx.save_range_cache()
        try:
            fx.add_history("Sync Provider CIDRs", "official + BGP",
                           "%d/%d feeds ok" % (sum(1 for r in results if r["ok"]),
                                               len(results)))
        except Exception:  # noqa: BLE001
            pass
        return _j({"ok": True, "results": results, "warnings": warnings_map})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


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


def response_compare(host):
    """HTTP vs HTTPS side-by-side, like the console Response Analyzer's
    two panels: both schemes probed independently, slim comparable rows."""
    try:
        fx = _engine()
        host = fx.clean_host(host.strip())
        ip = host if fx.is_ip(host) else fx.resolve_v4(host)
        session = fx.new_session()
        panels = []
        for scheme, port in (("http", 80), ("https", 443)):
            res = fx.probe_endpoint(
                session, host, scheme, port, resolved_ip=ip,
                timeout=max(8.0, float(fx.CFG.get("timeout", 5.0))))
            headers = res.get("headers") or {}
            lh = {str(k).lower(): str(v) for k, v in headers.items()}
            cdn_name = ""
            if res.get("ok"):
                try:
                    info = fx.detect_cdn(headers, ip)
                    if isinstance(info, dict):
                        cdn_name = info.get("cdn") or ""
                        if "bigip" in cdn_name.lower():
                            cdn_name = ""
                except Exception:  # noqa: BLE001
                    pass
            panels.append({
                "scheme": scheme, "port": port, "ok": bool(res.get("ok")),
                "code": res.get("code", 0),
                "elapsed_ms": res.get("elapsed_ms", 0),
                "error": res.get("error", ""),
                "server": lh.get("server", ""),
                "location": res.get("location") or lh.get("location", ""),
                "connection": "close" if "close" in lh.get("connection", "").lower()
                              else "keep-alive",
                "tls_handshake": bool(res.get("tls_handshake")),
                "tls_ms": res.get("tls_ms", 0),
                "ttfb_ms": res.get("ttfb_ms", 0),
                "cdn": cdn_name,
            })
        try:
            fx.add_history("Response Analyzer Pro", host, "compare http/https")
        except Exception:  # noqa: BLE001
            pass
        return _j({"ok": True, "host": host, "ip": ip, "panels": _clean(panels)})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def rules_save(rules_json):
    """Create/replace the full custom-rule list, written with the same
    atomic writer and file shape the console editor (menu 19) uses."""
    try:
        fx = _engine()
        rules = json.loads(rules_json)
        clean = []
        for r in rules:
            if not isinstance(r, dict) or not str(r.get("name", "")).strip():
                continue
            item = {"name": str(r["name"]).strip()}
            for key in ("domains", "cidrs", "asn"):
                vals = [str(v).strip() for v in (r.get(key) or []) if str(v).strip()]
                if vals:
                    item[key] = vals
            hdrs = {}
            for k, v in (r.get("headers") or {}).items():
                if str(k).strip():
                    hdrs[str(k).strip()] = str(v)
            if hdrs:
                item["headers"] = hdrs
            clean.append(item)
        fx._atomic_write_json(fx.CUSTOM_NETWORK_FILE, {"rules": clean})
        return _j({"ok": True, "rules": _clean(fx._load_custom_network_rules())})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)


def rules_list():
    try:
        fx = _engine()
        return _j({"ok": True, "rules": _clean(fx._load_custom_network_rules())})
    except Exception as exc:  # noqa: BLE001
        return _err(exc)
