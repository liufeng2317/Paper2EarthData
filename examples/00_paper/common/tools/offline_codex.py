"""Run a command (a codex session) without network except the model API.

codex's own sandbox needs bubblewrap, which needs unprivileged user namespaces, not available on every host, its legacy
Landlock mode is incompatible with the current release, and codex ignores proxy
variables. So the whole session runs in a new network namespace
(``unshare -rn``) where the only reachable names are an allow-list:

- outside the namespace, an HTTP CONNECT proxy on a Unix socket (network namespaces do
  not separate path sockets) tunnels to allow-listed hosts only, through the host's
  proxy when one is set;
- inside, with the namespace's capabilities, loopback is brought up, the host's DNS
  server address is added to it and answered by a minimal DNS server: allow-listed names
  resolve to 127.0.0.x, every other name does not exist; on 127.0.0.x:443 a forwarder
  passes the TLS stream unchanged to the proxy (certificates are the real servers');
- the command itself runs with every capability dropped (``setpriv``), so it cannot
  change the namespace and read-only inputs stay read-only.

codex loads ``$CODEX_HOME/.env`` into its environment, and a user's may set a proxy that
would let every command codex runs reach the web; ``--codex-home`` therefore gives the
session a fresh ``CODEX_HOME``. With an API key (``CODEX_API_KEY`` or ``OPENAI_API_KEY``, the
default; from the environment or the repository's ``.env``) the session logs in with the key; without one, the fresh ``CODEX_HOME`` holds a link
to the subscription login (``auth.json``).

Every name looked up and every tunnel requested is logged.

    python offline_codex.py --log connect.log [--allow host,...] -- codex exec ...
"""
from __future__ import annotations

import argparse
import asyncio
import fcntl
import os
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

HERE = Path(__file__).resolve()
ENV_FILE = HERE.parents[4] / ".env"   # the API keys (see .env.example at the repository root)
DROP = ["setpriv", "--bounding-set=-all", "--inh-caps=-all", "--ambient-caps=-all", "--"]
ALLOW = ("chatgpt.com", "api.openai.com", "auth.openai.com")
PROXY_VARS = ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "all_proxy", "ALL_PROXY",
              "no_proxy", "NO_PROXY")


def _allowed(host: str, allow: tuple[str, ...]) -> bool:
    host = host.lower().rstrip(".")
    return any(host == a or host.endswith("." + a) for a in allow)


def _log(path: Path, kind: str, text: str) -> None:
    with path.open("a") as fh:
        fh.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')}\t{kind}\t{text}\n")


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        writer.close()


def _thread(coro_factory) -> None:
    threading.Thread(target=lambda: asyncio.run(coro_factory()), daemon=True).start()


# ------------------------------------------------------------------ outside: allow-list proxy

def serve_allowlist(sock_path: str, allow: tuple[str, ...], log: Path, upstream: str | None) -> None:
    """CONNECT proxy on a Unix socket; admitted hosts are tunnelled (through ``upstream``,
    an http://host:port proxy, when set), everything else gets 403."""
    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            head = await reader.readuntil(b"\r\n\r\n")
        except (asyncio.IncompleteReadError, asyncio.LimitOverrunError, ConnectionError):
            writer.close()
            return
        line = head.split(b"\r\n", 1)[0].decode("latin-1")
        method, target = (line.split(" ") + ["", ""])[:2]
        host, _, port = target.rpartition(":")
        ok = method == "CONNECT" and _allowed(host, allow)
        _log(log, "TUNNEL-ALLOW" if ok else "TUNNEL-DENY", target)
        if not ok:
            writer.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            await writer.drain()
            writer.close()
            return
        try:
            if upstream:
                u = urlparse(upstream)
                r2, w2 = await asyncio.open_connection(u.hostname, u.port or 80)
                w2.write(f"CONNECT {target} HTTP/1.1\r\nHost: {target}\r\n\r\n".encode())
                await w2.drain()
                reply = await r2.readuntil(b"\r\n\r\n")
                if b" 200" not in reply.split(b"\r\n", 1)[0]:
                    raise ConnectionError(reply[:80])
            else:
                r2, w2 = await asyncio.open_connection(host, int(port or 443))
        except (OSError, ConnectionError, asyncio.IncompleteReadError) as exc:
            _log(log, "TUNNEL-FAIL", f"{target} {exc}")
            writer.write(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
            await writer.drain()
            writer.close()
            return
        writer.write(b"HTTP/1.1 200 Connection established\r\n\r\n")
        await writer.drain()
        await asyncio.gather(_pipe(reader, w2), _pipe(r2, writer))

    async def main() -> None:
        server = await asyncio.start_unix_server(handle, path=sock_path)
        async with server:
            await server.serve_forever()

    _thread(main)


# ------------------------------------------------------------------ inside: lo, DNS, forwarders

SIOCGIFFLAGS, SIOCSIFFLAGS, SIOCSIFADDR, SIOCSIFNETMASK, IFF_UP = 0x8913, 0x8914, 0x8916, 0x891C, 0x1


def _ifreq_addr(name: str, ip: str) -> bytes:
    return struct.pack("16sH2s4s8s", name.encode(), socket.AF_INET, b"\x00\x00", socket.inet_aton(ip), b"\x00" * 8)


def _setup_loopback(extra: list[str]) -> None:
    """lo up; each address in ``extra`` (the host's DNS servers) as an alias lo:N."""
    with socket.socket() as s:
        flags = struct.unpack("16sH14s", fcntl.ioctl(s, SIOCGIFFLAGS, struct.pack("16sH14s", b"lo", 0, b"")))[1]
        fcntl.ioctl(s, SIOCSIFFLAGS, struct.pack("16sH14s", b"lo", flags | IFF_UP, b""))
        for n, ip in enumerate(extra):
            fcntl.ioctl(s, SIOCSIFADDR, _ifreq_addr(f"lo:{n}", ip))
            fcntl.ioctl(s, SIOCSIFNETMASK, _ifreq_addr(f"lo:{n}", "255.255.255.255"))


def _nameservers() -> list[str]:
    out = []
    for line in Path("/etc/resolv.conf").read_text().splitlines():
        parts = line.split()
        if len(parts) >= 2 and parts[0] == "nameserver" and "." in parts[1] and not parts[1].startswith("127."):
            out.append(parts[1])
    return out


class Names:
    """Allow-listed names -> 127.0.0.10, .11, ... (one forwarder each)."""

    def __init__(self, allow: tuple[str, ...], sock_path: str, log: Path):
        self.allow, self.sock, self.log, self.ip = allow, sock_path, log, {}
        self.lock = threading.Lock()

    def lookup(self, name: str) -> str | None:
        name = name.lower().rstrip(".")
        if not _allowed(name, self.allow):
            return None
        with self.lock:
            if name not in self.ip:
                ip = f"127.0.0.{10 + len(self.ip)}"
                ready = threading.Event()
                self._forwarder(ip, name, ready)
                ready.wait(5)
                self.ip[name] = ip
            return self.ip[name]

    def _forwarder(self, ip: str, name: str, ready: threading.Event) -> None:
        async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            r2, w2 = await asyncio.open_unix_connection(self.sock)
            w2.write(f"CONNECT {name}:443 HTTP/1.1\r\nHost: {name}:443\r\n\r\n".encode())
            await w2.drain()
            reply = await r2.readuntil(b"\r\n\r\n")
            if b" 200" not in reply.split(b"\r\n", 1)[0]:
                writer.close()
                return
            await asyncio.gather(_pipe(reader, w2), _pipe(r2, writer))

        async def main() -> None:
            server = await asyncio.start_server(handle, ip, 443)
            ready.set()
            async with server:
                await server.serve_forever()

        _thread(main)


def _dns_answer(query: bytes, names: Names, log: Path) -> bytes:
    """A records for allow-listed names, an empty answer for other types of them, NXDOMAIN otherwise."""
    qid, _, qd = struct.unpack("!HHH", query[:6])
    i, labels = 12, []
    while query[i]:
        labels.append(query[i + 1:i + 1 + query[i]].decode("latin-1"))
        i += query[i] + 1
    qtype = struct.unpack("!H", query[i + 1:i + 3])[0]
    question = query[12:i + 5]
    name = ".".join(labels)
    ip = names.lookup(name)
    _log(log, "DNS-ALLOW" if ip else "DNS-DENY", f"{name} type={qtype}")
    if ip is None:
        return struct.pack("!HHHHHH", qid, 0x8183, 1, 0, 0, 0) + question
    if qtype != 1:
        return struct.pack("!HHHHHH", qid, 0x8180, 1, 0, 0, 0) + question
    answer = struct.pack("!HHHIH", 0xC00C, 1, 1, 60, 4) + socket.inet_aton(ip)
    return struct.pack("!HHHHHH", qid, 0x8180, 1, 1, 0, 0) + question + answer


def _serve_dns(address: str, names: Names, log: Path) -> None:
    def udp() -> None:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.bind((address, 53))
        while True:
            data, peer = s.recvfrom(4096)
            try:
                s.sendto(_dns_answer(data, names, log), peer)
            except (IndexError, struct.error):
                pass

    def tcp() -> None:
        s = socket.socket()
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind((address, 53))
        s.listen(16)
        while True:
            c, _ = s.accept()
            try:
                n = struct.unpack("!H", c.recv(2))[0]
                reply = _dns_answer(c.recv(n), names, log)
                c.sendall(struct.pack("!H", len(reply)) + reply)
            except (OSError, IndexError, struct.error):
                pass
            finally:
                c.close()

    for target in (udp, tcp):
        threading.Thread(target=target, daemon=True).start()


def inner(sock_path: str, allow: tuple[str, ...], log: Path, argv: list[str]) -> int:
    servers = _nameservers()
    _setup_loopback(servers)
    names = Names(allow, sock_path, log)
    for address in servers:
        _serve_dns(address, names, log)
    time.sleep(0.3)
    env = {k: v for k, v in os.environ.items() if k not in PROXY_VARS}
    return subprocess.run([*DROP, *argv], env=env).returncode


def _load_env(path: Path) -> None:
    """KEY=VALUE lines of a .env file into the environment, where not set (as paper2earthdata.config.load_env: this runs as a plain script)."""
    if not path.is_file():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        line = line[len("export "):].strip() if line.startswith("export ") else line
        if "=" in line and not line.startswith("#"):
            k, v = (s.strip() for s in line.split("=", 1))
            if v.strip("'\"") and k not in os.environ:
                os.environ[k] = v.strip("'\"")


def _env_file_proxy(path: Path) -> str | None:
    """https_proxy (or HTTPS_PROXY, http_proxy) from a KEY=VALUE file; the value is never logged."""
    try:
        lines = path.read_text().splitlines()
    except OSError:
        return None
    found = {}
    for line in lines:
        line = line.strip()
        if line.startswith("export "):
            line = line[7:]
        if "=" in line and not line.startswith("#"):
            k, v = line.split("=", 1)
            found[k.strip()] = v.strip().strip("'\"")
    return next((found[k] for k in ("https_proxy", "HTTPS_PROXY", "http_proxy", "HTTP_PROXY") if found.get(k)), None)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--allow", default=",".join(ALLOW))
    ap.add_argument("--inner", metavar="SOCKET")
    ap.add_argument("--codex-home", type=Path, help="CODEX_HOME whose auth.json the session may use without an API key (its .env is never used)")
    ap.add_argument("argv", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    argv = a.argv[1:] if a.argv[:1] == ["--"] else a.argv
    allow = tuple(h.strip().lower() for h in a.allow.split(",") if h.strip())
    if a.inner:
        return inner(a.inner, allow, a.log, argv)
    _load_env(ENV_FILE)
    upstream = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    if not upstream and a.codex_home:
        # a terminal without proxy variables (a TLS handshake to the model service tunnelled directly may be
        # cut): use the proxy of the user's codex setup for the outside tunnels only; the
        # session itself still gets no proxy and no .env
        upstream = _env_file_proxy(a.codex_home / ".env")
    _log(a.log, "UPSTREAM", "proxy" if upstream else "direct")
    a.log.parent.mkdir(parents=True, exist_ok=True)
    if a.codex_home:
        # next to the log, not under /tmp (codex will not create its helper binaries there)
        home = Path(tempfile.mkdtemp(prefix="codex_home_", dir=a.log.resolve().parent))
        key = os.environ.get("CODEX_API_KEY") or os.environ.get("OPENAI_API_KEY")
        if key:     # the API key: codex exec reads CODEX_API_KEY; one key variable only
            os.environ["CODEX_API_KEY"] = key
            os.environ.pop("OPENAI_API_KEY", None)
        else:       # the subscription login
            (home / "auth.json").symlink_to((a.codex_home / "auth.json").resolve())
        os.environ["CODEX_HOME"] = str(home)
    sock = str(Path(tempfile.mkdtemp(prefix="offline_codex_")) / "proxy.sock")
    a.log.parent.mkdir(parents=True, exist_ok=True)
    serve_allowlist(sock, allow, a.log, upstream)
    while not Path(sock).exists():
        time.sleep(0.05)
    cmd = ["unshare", "-rn", sys.executable, str(HERE), "--log", str(a.log), "--allow", ",".join(allow),
           "--inner", sock, "--", *argv]
    return subprocess.run(cmd).returncode


if __name__ == "__main__":
    sys.exit(main())
