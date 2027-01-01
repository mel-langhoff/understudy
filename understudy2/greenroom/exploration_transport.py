"""Bounded, read-only HTTPS transport for Exploration. No direct browser network."""
from __future__ import annotations
import http.client
import ipaddress
import ssl
import time
from urllib.parse import urlsplit, urljoin
from . import web_research as web

def check(cancel):
    if cancel.is_set():
        raise web.Stopped("Research stopped.")

def request(url, method, headers, cancel, consume, before, emit, *, important=False):
    """Use only DNS-validated addresses. Retry network errors, never denials."""
    check(cancel)
    parts = urlsplit(url)
    host = parts.hostname
    addresses = web.public_addresses(host, cancel)
    # Even when the DNS adapter is replaced, never connect to private addresses.
    if not addresses or any(not ipaddress.ip_address(a).is_global or ipaddress.ip_address(a).is_multicast for a in addresses):
        raise PermissionError("Non-public network address blocked.")
    addresses = sorted(dict.fromkeys(addresses), key=lambda a: ipaddress.ip_address(a).version)
    # Include alternate IP family if possible, not just two IPv4 addresses.
    if len(addresses) > 2:
        alternate = next((a for a in addresses if ipaddress.ip_address(a).version != ipaddress.ip_address(addresses[0]).version), addresses[1])
        addresses = [addresses[0], alternate]
    last = None
    for index, ip in enumerate(addresses):
        check(cancel)
        before()
        stage = "connect/TLS"
        if important:
            emit(f"{host}: {'retrying' if index else 'connecting'} via IPv{ipaddress.ip_address(ip).version}")
        try:
            conn = web.PinnedHTTPS(host, ip, 8 if important else 5)
            with web.interruptible(conn, cancel, 22 if important else 10):
                stage = "HTTP response"
                conn.request(method, parts.path + ("?" + parts.query if parts.query else ""), headers=headers)
                response = conn.getresponse()
                stage = "response body"
                result = consume(response)
            check(cancel)
            return result
        except (PermissionError, ssl.SSLError, web.Stopped):
            raise
        except (OSError, http.client.HTTPException) as exc:
            check(cancel)
            last = exc
            if important:
                emit(f"{host}: {stage} failed ({type(exc).__name__}).")
    raise TimeoutError(f"{host}: {stage} failed on {len(addresses)} public address(es): {type(last).__name__}") from last

class RobotsSession(web.Session):
    """Keep Session.allowed's fail-closed robots parsing; change only its HTTPS lookup."""
    def _get(self, url, search=False, robots=False):
        if not robots:
            return super()._get(url, search, robots)
        for _ in range(5):
            self.check()
            url = web.policy(url, self.mode, self.domains, search)
            def before():
                self.check()
                self.requests += 1
                if self.requests > 36:
                    raise web.Stopped("Network request budget exhausted.")
            def consume(r):
                if r.status in (301,302,303,307,308):
                    loc = r.getheader("Location")
                    if not loc:
                        raise RuntimeError("Redirect missing destination.")
                    return r.status, loc
                if r.status == 404:
                    return 404, ""
                if r.status != 200:
                    raise RuntimeError(f"HTTP {r.status}; no bypass attempted.")
                if r.getheader("Content-Type", "").split(";")[0].lower() not in ("text/html","text/plain","application/xhtml+xml"):
                    raise RuntimeError("Not a readable HTML/text document.")
                if r.getheader("Content-Encoding","identity").lower() != "identity":
                    raise RuntimeError("Unsupported response encoding.")
                buf = bytearray()
                while True:
                    self.check()
                    part = r.read(min(65536, web.MAX_BYTES + 1 - len(buf)))
                    if not part:
                        break
                    buf.extend(part)
                    if len(buf) > web.MAX_BYTES:
                        raise RuntimeError("Page exceeds size limit.")
                return 200, buf.decode("utf-8", "replace")
            status, data = request(url, "GET", {"User-Agent":web.AGENT,"Accept":"text/html,text/plain,application/xhtml+xml","Accept-Encoding":"identity","Connection":"close"}, self.cancel, consume, before, self.emit, important=True)
            if status in (301,302,303,307,308):
                url = urljoin(url, data)
                continue
            return url, data, status
        raise RuntimeError("Too many redirects.")

def fetch(self, route):
    from . import exploration as ex
    MAX_REQUESTS, MAX_TOTAL, MAX_RESOURCE = ex.MAX_REQUESTS, ex.MAX_TOTAL, ex.MAX_RESOURCE
    check(self.cancel)
    req = route.request
    if req.method not in ("GET", "HEAD"):
        raise PermissionError("Read-only GET/HEAD.")
    u = web.policy(req.url, self.mode, self.domains)
    important = req.is_navigation_request()
    if important:
        ex.allowed_target(u, self.root, self.mode, self.domains)
        if hasattr(ex, "safe_link"):
            ex.safe_link(u, self.root, self.mode, self.domains)
        elif hasattr(ex, "site_link") and not ex.site_link(u, self.root, self.mode, self.domains):
            raise PermissionError("Not a public study link.")
        if not isinstance(self.robots, RobotsSession):
            self.robots = RobotsSession(self.mode, self.domains, self.cancel, self.emit, seconds=600)
        host = urlsplit(u).hostname
        if host not in self.robots.robots:
            self.emit(f"{host}: checking robots.txt")
        self.robots.allowed(u, False)
        self.emit(f"{host}: requesting page document")
    def before():
        self.requests += 1
        if self.requests > MAX_REQUESTS or self.total >= MAX_TOTAL:
            raise RuntimeError("Site transfer budget reached.")
    req_headers = {"User-Agent":web.AGENT,"Accept":req.headers.get("accept","*/*"),"Accept-Encoding":"identity","Connection":"close"}
    origin = req.headers.get("origin")
    if origin in ("null", "https://" + urlsplit(self.root).hostname):
        req_headers["Origin"] = origin
    def consume(r):
        if r.status in (401,403,429):
            raise RuntimeError(f"HTTP {r.status}; no bypass attempted.")
        if r.status < 200 or r.status >= 400:
            raise RuntimeError(f"HTTP {r.status}")
        if "attachment" in r.getheader("Content-Disposition","").lower():
            raise RuntimeError("Downloads disabled.")
        if r.getheader("Content-Encoding","identity").lower() not in ("identity",""):
            raise RuntimeError("Unsupported encoding.")
        limit = min(MAX_RESOURCE, MAX_TOTAL-self.total)
        data = r.read(limit+1)
        if len(data)>limit:
            raise RuntimeError("Resource exceeds transfer limit.")
        strip = {"set-cookie","content-length","transfer-encoding","connection","content-encoding","alt-svc","proxy-authenticate","www-authenticate"}
        headers = {k.lower():v for k,v in r.getheaders() if k.lower() not in strip}
        return r.status, headers, data
    status, headers, data = request(u, req.method, req_headers, self.cancel, consume, before, self.emit, important=important)
    self.total += len(data)
    if important:
        self.emit(f"{urlsplit(u).hostname}: document HTTP {status} ({len(data):,} bytes)")
    route.fulfill(status=status, headers=headers, body=data)

def navigate(page, url, emit, cancel):
    """Do not make slow stylesheets/scripts a prerequisite for receiving the document."""
    check(cancel)
    response = page.goto(url, wait_until="commit", timeout=120000)
    if response is None or response.status >= 400:
        raise RuntimeError("Page did not return a readable response.")
    emit("Page document received; waiting for visible content.")
    check(cancel)
    # SPA pages may not have real content at commit; wait for DOM evidence rather
    # than scraping a blank page or requiring the full DOMContentLoaded event.
    page.wait_for_function(
        "() => document.body && (document.body.innerText.trim().length > 0 || Array.from(document.images).some(i => i.naturalWidth > 0) || document.querySelector('svg, canvas'))",
        timeout=35000,
    )
    check(cancel)
    return response
