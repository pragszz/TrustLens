"""Load an image a caller points at (URL or base64) without letting that caller reach our network.

Used by the MCP tools that check items from outside companies (`check_content`, `check_batch`). The URL is
untrusted input, so the fetch is guarded against server-side request forgery:
  * http/https only
  * every address the host resolves to must be public (no private, loopback, link-local, CGNAT/Tailscale,
    reserved or multicast); the request then goes to the vetted address itself, so a second DNS answer
    cannot swap in an internal one (DNS rebinding)
  * no redirects, 10 s total deadline, 10 MB cap enforced while streaming
  * the bytes must open as an image with PIL; they are re-encoded to PNG before anything else reads them
"""
from __future__ import annotations

import base64
import binascii
import io
import ipaddress
import socket
import time
import uuid
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import httpx
from PIL import Image

MAX_BYTES = 10 * 1024 * 1024
TIMEOUT_S = 10.0
MAX_PIXELS = 40_000_000


class FetchRefused(ValueError):
    """The URL or the bytes behind it were refused; the message says why (safe to show the caller)."""


def _public_addresses(host: str, port: int) -> list[str]:
    try:
        infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise FetchRefused(f"cannot resolve host {host!r}") from e
    addrs = []
    for *_, sockaddr in infos:
        ip = ipaddress.ip_address(str(sockaddr[0]).split("%")[0])
        if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global or ip.is_multicast:
            raise FetchRefused(f"host {host!r} resolves to a non-public address ({ip})")
        addrs.append(str(ip))
    if not addrs:
        raise FetchRefused(f"cannot resolve host {host!r}")
    return addrs


def fetch_image_bytes(url: str) -> bytes:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise FetchRefused(f"only http/https URLs are fetched, not {parts.scheme or 'no scheme'!r}")
    host = parts.hostname
    if not host:
        raise FetchRefused("URL has no host")
    if parts.username or parts.password:
        raise FetchRefused("URLs with credentials are not fetched")
    port = parts.port or (443 if parts.scheme == "https" else 80)
    ip = _public_addresses(host, port)[0]
    # connect to the vetted address; keep the real host for the Host header, TLS SNI and certificate check
    netloc = f"[{ip}]:{port}" if ":" in ip else f"{ip}:{port}"
    pinned = urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))
    host_header = host if parts.port is None else f"{host}:{parts.port}"
    ext = {"sni_hostname": host} if parts.scheme == "https" else {}
    deadline = time.monotonic() + TIMEOUT_S
    try:
        with httpx.Client(follow_redirects=False, timeout=TIMEOUT_S, trust_env=False) as client:
            with client.stream("GET", pinned, headers={"Host": host_header, "Accept": "image/*"},
                               extensions=ext) as r:
                if r.is_redirect:
                    raise FetchRefused(f"redirects are not followed (HTTP {r.status_code})")
                if r.status_code != 200:
                    raise FetchRefused(f"image URL answered HTTP {r.status_code}")
                if int(r.headers.get("content-length") or 0) > MAX_BYTES:
                    raise FetchRefused("image is larger than 10 MB")
                buf = bytearray()
                for chunk in r.iter_bytes():
                    buf += chunk
                    if len(buf) > MAX_BYTES:
                        raise FetchRefused("image is larger than 10 MB")
                    if time.monotonic() > deadline:
                        raise FetchRefused("image download took longer than 10 s")
                return bytes(buf)
    except httpx.HTTPError as e:
        raise FetchRefused(f"could not fetch the image: {type(e).__name__}") from e


def decode_base64_image(data: str) -> bytes:
    if data.startswith("data:"):
        data = data.split(",", 1)[-1]
    if len(data) > MAX_BYTES * 4 // 3 + 16:
        raise FetchRefused("image is larger than 10 MB")
    try:
        return base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as e:
        raise FetchRefused("image_base64 is not valid base64") from e


def save_image(raw: bytes, out_dir: Path, stem: str | None = None) -> Path:
    """Check that `raw` is a real image (PIL verify + full decode), then save it as PNG."""
    try:
        Image.open(io.BytesIO(raw)).verify()
        img = Image.open(io.BytesIO(raw))
        if img.width * img.height > MAX_PIXELS:
            raise FetchRefused("image has too many pixels")
        img.load()
    except FetchRefused:
        raise
    except Exception as e:      # PIL raises many types for non-images and truncated files
        raise FetchRefused("the bytes are not an image PIL can open") from e
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{stem or uuid.uuid4().hex[:12]}.png"
    img.convert("RGB").save(path, format="PNG")
    return path


def load_image(out_dir: Path, stem: str, image_url: str | None = None,
               image_base64: str | None = None) -> Path | None:
    """Image for an external item from a URL or base64 (base64 wins if both are given); None if neither."""
    if image_base64:
        return save_image(decode_base64_image(image_base64), out_dir, stem)
    if image_url:
        return save_image(fetch_image_bytes(image_url), out_dir, stem)
    return None
