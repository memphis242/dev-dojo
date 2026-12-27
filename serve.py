"""One loopback listener for the single-learner collection."""

import argparse
from http import HTTPStatus
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from dojo_platform import server, trainer
from dojo_platform.service import DojoService
from rust import dojo_server as rust

ROOT = Path(__file__).resolve().parent
DOJOS = frozenset({
    "rust", "linux-sysadmin", "networking", "containerization", "infra-as-code",
    "databases", "continuous-deployment", "distributed-infra", "ml-ops",
    "security-engineering", "deployment-operations",
})


class RustRequest(rust.DojoHandler):
    def __init__(self, request):
        # Reuse the parsed HTTP request and streams without reading a second request.
        self.__dict__.update(vars(request))


class CollectionHandler(server.DojoHandler):
    @property
    def service(self):
        return self.server.services[self.dojo]

    def do_GET(self):
        self.route()

    def do_POST(self):
        if self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin":
            self.send_client_error("Use the dojo site to submit work.", HTTPStatus.FORBIDDEN)
            return
        if self.headers.get_content_type() != "application/json":
            self.send_client_error("Send JSON.", HTTPStatus.UNSUPPORTED_MEDIA_TYPE)
            return
        try:
            length = int(self.headers.get("Content-Length", "-1"))
        except ValueError:
            length = -1
        if not 0 <= length <= server.MAX_BODY_BYTES or "Transfer-Encoding" in self.headers:
            self.send_client_error("Invalid request length. Limit requests to 256 KiB.")
            return
        self.route()

    def route(self):
        url = urlsplit(self.path)
        if self.command == "GET" and url.path in {
            "/", "/index.html", "/styles.css", "/home.js", "/mountains.svg", "/shell.js",
        }:
            self.send_asset(server.SHARED_WEB_DIR / (url.path[1:] or "index.html"))
            return
        self.dojo, slash, rest = url.path.removeprefix("/").partition("/")
        if self.dojo not in DOJOS or rest.startswith("/"):
            self.send_client_error("Unknown dojo.", HTTPStatus.NOT_FOUND)
            return
        if not slash:
            self.send_response(HTTPStatus.PERMANENT_REDIRECT)
            self.send_header("Location", f"/{self.dojo}/")
            self.end_headers()
            return
        self.path = "/" + rest + ("?" + url.query if url.query else "")
        if self.command == "POST" and rest == "api/trainer":
            try:
                self.send_json({"feedback": trainer.feedback(self.dojo, self.read_body())})
            except ValueError as error:
                self.send_client_error(error)
            except trainer.TrainerError as error:
                self.send_client_error(error, HTTPStatus.BAD_GATEWAY)
            return
        handler = RustRequest(self) if self.dojo == "rust" else super()
        if self.command == "GET":
            handler.do_GET()
        else:
            handler.do_POST()


class CollectionServer(ThreadingHTTPServer):
    def __init__(self, port):
        self.services = {slug: DojoService(ROOT / slug) for slug in DOJOS - {"rust"}}
        super().__init__(("127.0.0.1", port), CollectionHandler)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    with CollectionServer(parser.parse_args().port) as site:
        print(f"Dev Dojo at http://127.0.0.1:{site.server_port}/", flush=True)
        try:
            site.serve_forever()
        except KeyboardInterrupt:
            pass
