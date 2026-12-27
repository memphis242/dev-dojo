#!/usr/bin/env python3
"""Local-only HTTP adapter for the shared deployment dojo service."""

from __future__ import annotations

import argparse
import json
import mimetypes
import uuid
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from .service import DojoService


MAX_BODY_BYTES = 256 * 1024
LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
WEB_DIR = Path(__file__).resolve().parent / "web"
SHARED_WEB_DIR = Path(__file__).resolve().parent.parent / "web_shared"


def resolve_web_asset(relative: str) -> Path | None:
    """Resolve a static request against the platform web root, then the shared theme.

    Each candidate is confined to its own root so an encoded traversal segment
    cannot escape either directory.
    """
    if relative.startswith("/") or any(part in ("", ".", "..") for part in relative.split("/")):
        return None
    for root in (WEB_DIR, SHARED_WEB_DIR):
        resolved_root = root.resolve()
        candidate = (resolved_root / relative).resolve()
        try:
            candidate.relative_to(resolved_root)
        except ValueError:
            continue
        if candidate.is_file():
            return candidate
    return None


def _public(value: Any) -> Any:
    """Apply a final defense against trainer-only evidence leaving the API."""
    if isinstance(value, dict):
        return {
            key: _public(item)
            for key, item in value.items()
            if key not in {"expected_evidence", "expected_points", "private_notes"}
        }
    if isinstance(value, list):
        return [_public(item) for item in value]
    return value


class DojoHandler(BaseHTTPRequestHandler):
    server_version = "DeploymentDojo/1.0"

    @property
    def service(self) -> DojoService:
        return self.server.dojo_service  # type: ignore[attr-defined]

    def log_message(self, format_string: str, *args: object) -> None:
        return

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; img-src 'self' data:; base-uri 'none'; "
            "frame-ancestors 'none'",
        )
        super().end_headers()

    def send_json(self, value: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        encoded = json.dumps(_public(value), ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(encoded)

    def send_client_error(self, error: object, status: HTTPStatus = HTTPStatus.BAD_REQUEST) -> None:
        self.send_json({"error": str(error)}, status)

    def send_server_error(self) -> None:
        incident_id = f"local-{uuid.uuid4().hex[:10]}"
        self.send_json(
            {
                "error": "The local dojo service encountered an internal error.",
                "incident_id": incident_id,
            },
            HTTPStatus.INTERNAL_SERVER_ERROR,
        )

    def read_body(self) -> dict[str, Any]:
        if self.headers.get_content_type() != "application/json":
            raise ValueError("Content-Type must be application/json")
        raw_length = self.headers.get("Content-Length")
        if raw_length is None:
            raise ValueError("Content-Length is required")
        try:
            length = int(raw_length)
        except ValueError as error:
            raise ValueError("Content-Length must be an integer") from error
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("request body is too large")
        value = json.loads(self.rfile.read(length))
        if not isinstance(value, dict):
            raise ValueError("JSON body must be an object")
        return value

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        try:
            if parsed.path == "/api/health":
                self.send_json({"status": "ok"})
            elif parsed.path == "/api/bootstrap":
                self.send_json(self.service.bootstrap())
            elif parsed.path.startswith("/api/practice/"):
                lesson_id = unquote(parsed.path.removeprefix("/api/practice/"))
                self.send_json(self.service.practice(lesson_id))
            elif parsed.path == "/api/maintenance":
                query = parse_qs(parsed.query)
                offset = int(query.get("offset", ["0"])[0])
                limit = int(query.get("limit", ["12"])[0])
                self.send_json(self.service.maintenance_payload(offset, limit))
            elif parsed.path.startswith("/api/"):
                self.send_client_error("API route not found", HTTPStatus.NOT_FOUND)
            else:
                self.serve_static(parsed.path)
        except KeyError as error:
            self.send_client_error(error, HTTPStatus.NOT_FOUND)
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self.send_client_error(error)
        except OSError:
            self.send_server_error()
        except Exception:
            self.send_server_error()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        try:
            body = self.read_body()
            if path == "/api/submissions":
                result = self.service.create_submission(body)
                status = HTTPStatus.CREATED
            elif path == "/api/review-attempts":
                result = self.service.create_review_attempt(body)
                status = HTTPStatus.CREATED
            elif path.startswith("/api/review-attempts/") and path.endswith("/rate"):
                attempt_id = unquote(
                    path.removeprefix("/api/review-attempts/").removesuffix("/rate")
                )
                result = self.service.rate_review_attempt(attempt_id, body)
                status = HTTPStatus.OK
            elif path == "/api/maintenance":
                result = self.service.create_maintenance(body)
                status = HTTPStatus.CREATED
            else:
                self.send_client_error("API route not found", HTTPStatus.NOT_FOUND)
                return
            self.send_json(result, status)
        except KeyError as error:
            self.send_client_error(error, HTTPStatus.NOT_FOUND)
        except (ValueError, TypeError, json.JSONDecodeError) as error:
            self.send_client_error(error)
        except OSError:
            self.send_server_error()
        except Exception:
            self.send_server_error()

    def serve_static(self, request_path: str) -> None:
        relative = "index.html" if request_path == "/" else unquote(request_path.lstrip("/"))
        target = resolve_web_asset(relative)
        if target is None:
            self.send_client_error("file not found", HTTPStatus.NOT_FOUND)
            return
        self.send_asset(target)

    def send_asset(self, target: Path) -> None:
        content = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header(
            "Content-Type",
            mimetypes.guess_type(target.name)[0] or "application/octet-stream",
        )
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(content)


class DojoHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address: tuple[str, int], dojo_root: str | Path):
        if address[0] not in LOOPBACK_HOSTS:
            raise ValueError("the dojo server only accepts loopback hosts")
        self.dojo_service = DojoService(dojo_root)
        super().__init__(address, DojoHandler)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Serve a localhost deployment dojo")
    parser.add_argument("--host", default="127.0.0.1", choices=sorted(LOOPBACK_HOSTS))
    parser.add_argument("--port", type=int, default=8000)
    return parser.parse_args(argv)


def main(dojo_root: str | Path, argv: list[str] | None = None) -> None:
    arguments = parse_args(argv)
    server = DojoHTTPServer((arguments.host, arguments.port), dojo_root)
    print(
        f"Serving {Path(dojo_root).name} dojo at http://{arguments.host}:{arguments.port}",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main(Path.cwd())
