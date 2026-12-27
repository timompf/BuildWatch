"""App im Browser ausprobieren: python app/vorschau.py [Port]. Ersetzt die Brücke, die sonst Android stellt."""
import sys
import urllib.error
import urllib.request
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

APP = Path(__file__).parent
HOSTS = set((APP / "web/netz.txt").read_text().split())


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        name = urlparse(path).path
        base = APP.parent / "buildwatch/data" if name.startswith("/schrift/") else APP / "web"
        return str(base / Path(name).name) if name != "/" else str(APP / "web")

    def do_GET(self):
        u = urlparse(self.path)
        if u.path != "/netz":
            return super().do_GET()
        url = parse_qs(u.query)["u"][0]
        if urlparse(url).scheme != "https" or urlparse(url).hostname not in HOSTS:
            return self.send_error(403)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "BuildWatch-App/1.0 (Vorschau)"}), timeout=20) as r:
                code, art, data = r.status, r.headers.get("Content-Type", ""), r.read()
        except urllib.error.HTTPError as e:
            code, art, data = e.code, "text/plain", b""
        except OSError:
            code, art, data = 504, "text/plain", b""
        self.send_response(code)
        self.send_header("Content-Type", art)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ThreadingHTTPServer(("127.0.0.1", int(sys.argv[1]) if len(sys.argv) > 1 else 8765), Handler).serve_forever()
