import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

NAME_FILE = Path("/data/name.txt")


class GreetingHandler(BaseHTTPRequestHandler):
    def respond(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/":
            self.respond(404, {"error": "Not found"})
            return
        try:
            name = NAME_FILE.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            name = "Unknown"
        except (OSError, UnicodeError) as error:
            self.log_error("Cannot read name file: %s", error)
            self.respond(500, {"error": "Cannot read name"})
            return
        self.respond(200, {"message": f"Hello, {name}!"})

    def do_POST(self):
        if self.path != "/":
            self.respond(404, {"error": "Not found"})
            return
        if self.headers.get_content_type() != "application/json":
            self.respond(415, {"error": "Content-Type must be application/json"})
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
            if not 0 < length <= 4096:
                raise ValueError("Invalid content length")
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self.respond(400, {"error": "Invalid JSON or content length"})
            return
        name = payload.get("name") if isinstance(payload, dict) else None
        if not isinstance(name, str) or not name.strip() or len(name.strip()) > 100:
            self.respond(400, {"error": "Provide a name of 1 to 100 characters"})
            return
        name = name.strip()
        if "\n" in name or "\r" in name:
            self.respond(400, {"error": "Name must be on one line"})
            return
        try:
            name.encode("utf-8")
        except UnicodeEncodeError:
            self.respond(400, {"error": "Name must be valid UTF-8"})
            return
        try:
            NAME_FILE.write_text(name + "\n", encoding="utf-8")
        except OSError as error:
            self.log_error("Cannot write name file: %s", error)
            self.respond(500, {"error": "Cannot write name"})
            return
        self.respond(200, {"message": f"Hello, {name}!"})


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8000), GreetingHandler).serve_forever()