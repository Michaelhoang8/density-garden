"""Loopback-only local review API; no arbitrary file or remote-URL imports."""

from __future__ import annotations

import re
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from garden.contract import ROOT, canonical, decode
from garden.service import Service

MIME = {
    ".html": "text/html",
    ".css": "text/css",
    ".js": "text/javascript",
    ".ttf": "font/ttf",
    ".json": "application/json",
    ".woff2": "font/woff2",
}
BLOOD = "/blood/"
SAME_ORIGIN = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; font-src 'self'; connect-src 'self'; worker-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
# The garden page is one closed file: its own script, fonts and cells, and no way to talk to anything.
ONE_FILE = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; font-src data:; base-uri 'none'; frame-ancestors 'none'"


class Server(ThreadingHTTPServer):
    daemon_threads = True
    block_on_close = False

    def __init__(self, address: tuple[str, int], service: Service):
        self.service = service
        self.slots = threading.BoundedSemaphore(12)
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            request.close()
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


class Handler(BaseHTTPRequestHandler):
    server: Server
    timeout = 5
    protocol_version = "HTTP/1.0"
    body_budget = 5.0

    def log_message(self, *_):
        pass

    def send(
        self,
        code: int,
        body: bytes,
        content_type: str = "application/json",
        filename: str | None = None,
    ):
        self.send_response(code)
        self.send_header(
            "Content-Type",
            content_type
            + (
                "; charset=utf-8"
                if content_type.startswith("text/")
                or content_type == "application/json"
                else ""
            ),
        )
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header(
            "Content-Security-Policy",
            ONE_FILE if urlsplit(self.path).path == BLOOD else SAME_ORIGIN,
        )
        if filename:
            self.send_header(
                "Content-Disposition", f'attachment; filename="{filename}"'
            )
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def valid_host(self) -> bool:
        hosts = self.headers.get_all("Host", [])
        return len(hosts) == 1 and hosts[0] in {
            f"127.0.0.1:{self.server.server_port}",
            f"localhost:{self.server.server_port}",
        }

    def request_body(self) -> dict:
        if not self.valid_host():
            raise ValueError("Use the exact loopback Host")
        origins = self.headers.get_all("Origin", [])
        if (
            len(origins) > 1
            or origins
            and origins[0] != "http://" + self.headers["Host"]
        ):
            raise PermissionError("Origin must match this local app")
        lengths = self.headers.get_all("Content-Length", [])
        if (
            self.headers.get_all("Transfer-Encoding", [])
            or len(lengths) != 1
            or not re.fullmatch(r"[0-9]{1,6}", lengths[0])
            or int(lengths[0]) > 50000
        ):
            raise ValueError(
                "Require one bounded Content-Length without transfer encoding"
            )
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Content-Type must be application/json")
        remaining = int(lengths[0])
        result = bytearray()
        deadline = time.monotonic() + self.body_budget
        while remaining:
            budget = deadline - time.monotonic()
            if budget <= 0:
                raise TimeoutError("Request body deadline exceeded")
            self.connection.settimeout(budget)
            chunk = self.rfile.read1(min(remaining, 8192))
            if not chunk:
                raise ValueError("Incomplete request body")
            result.extend(chunk)
            remaining -= len(chunk)
            if time.monotonic() > deadline:
                raise TimeoutError("Request body deadline exceeded")
        value = decode(bytes(result))
        if not isinstance(value, dict):
            raise ValueError("JSON object required")
        return value

    def do_GET(self):
        try:
            if not self.valid_host():
                raise ValueError("Use the exact loopback Host")
            parsed = urlsplit(self.path)
            query = (
                parse_qs(parsed.query, strict_parsing=True, keep_blank_values=True)
                if parsed.query
                else {}
            )
            if any(len(values) != 1 for values in query.values()):
                raise ValueError("Repeated query parameter")
            path = parsed.path
            service = self.server.service
            if path == "/api/meta":
                return self.send(200, canonical(service.metadata()))
            if path == "/api/genes":
                return self.send(
                    200, canonical(service.genes_search(query.get("q", [""])[0]))
                )
            match = re.fullmatch(
                r"/api/studies/([a-f0-9]{64})(?:/(gene|download))?", path
            )
            if match:
                run_id, action = match.groups()
                if action == "gene":
                    value = query.get("index", [""])[0]
                    if not re.fullmatch(r"[0-9]{1,5}", value):
                        raise ValueError("Provide a gene row index")
                    return self.send(200, canonical(service.gene(run_id, int(value))))
                return self.send(
                    200,
                    canonical(service.study(run_id)),
                    filename="density-garden-study.json"
                    if action == "download"
                    else None,
                )
            if path == "/api/job":
                with service.lock:
                    return self.send(200, canonical(service.job_view()))
            if path == "/legacy":
                self.send_response(308)
                self.send_header("Location", "/legacy/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            garden = {
                BLOOD: "index.html",
                "/blood/page/Sansita.woff2": "page/Sansita.woff2",
                "/blood/page/Hanken.woff2": "page/Hanken.woff2",
            }
            if path in garden:
                file = ROOT / "blood" / garden[path]
                return self.send(200, file.read_bytes(), MIME[file.suffix])
            legacy = {
                "/legacy/": "index.html",
                **{
                    f"/legacy/{name}": name
                    for name in ["app.js", "worker.js", "core.js", "style.css"]
                },
            }
            if path in legacy:
                file = ROOT / legacy[path]
                data = file.read_bytes()
                if path == "/legacy/":
                    data = data.replace(
                        b'href="/style.css"', b'href="/legacy/style.css"'
                    ).replace(b'src="/app.js"', b'src="/legacy/app.js"')
                    data = data.replace(
                        b"</head>",
                        b'<link rel="stylesheet" href="/legacy-theme.css"></head>',
                    )
                elif path == "/legacy/app.js":
                    data = data.replace(
                        b'new Worker("/worker.js"', b'new Worker("/legacy/worker.js"'
                    )
                return self.send(200, data, MIME[file.suffix])
            allowed = {
                "/": "index.html",
                "/main.js": "main.js",
                "/plot.js": "plot.js",
                "/style.css": "style.css",
                "/legacy-theme.css": "legacy-theme.css",
            }
            if path not in allowed:
                raise KeyError("Resource not found")
            file = ROOT / "web" / allowed[path]
            return self.send(200, file.read_bytes(), MIME[file.suffix])
        except (ValueError, UnicodeError, RecursionError) as error:
            self.send(400, canonical({"error": str(error)[:300]}))
        except KeyError as error:
            self.send(404, canonical({"error": str(error)}))
        except (BrokenPipeError, ConnectionResetError, socket.timeout):
            pass

    do_HEAD = do_GET

    def do_POST(self):
        try:
            body = self.request_body()
            path = urlsplit(self.path).path
            service = self.server.service
            if path == "/api/analyses":
                if set(body) != {"settings"}:
                    raise ValueError("Provide only settings")
                return self.send(202, canonical(service.start(body["settings"])))
            if path == "/api/cancel":
                if set(body) != {"job_id"} or not isinstance(body["job_id"], str):
                    raise ValueError("Provide a job_id")
                return self.send(200, canonical(service.cancel(body["job_id"])))
            if path == "/api/cohort":
                if set(body) != {"run_id", "indices", "gene_index"} or not isinstance(
                    body["run_id"], str
                ):
                    raise ValueError("Provide run_id, indices and gene_index")
                return self.send(
                    200,
                    service.export(body["run_id"], body["indices"], body["gene_index"]),
                    "text/csv",
                    "density-garden-cohort.csv",
                )
            raise KeyError("Endpoint not found")
        except PermissionError as error:
            self.send(403, canonical({"error": str(error)}))
        except (TimeoutError, socket.timeout) as error:
            self.send(408, canonical({"error": str(error)}))
        except (ValueError, UnicodeError, RecursionError) as error:
            self.send(400, canonical({"error": str(error)[:300]}))
        except KeyError as error:
            self.send(404, canonical({"error": str(error)}))
        except RuntimeError as error:
            self.send(409, canonical({"error": str(error)}))
        except (BrokenPipeError, ConnectionResetError):
            pass
