#!/usr/bin/env python3
"""
Servidor local para probar la app sin Vercel.

    python3 scripts/dev_server.py          → http://localhost:8000
    python3 scripts/dev_server.py 5000     → otro puerto

Sirve index.html / static/ y la misma función de Python que usa Vercel (api/cpm.py).
"""
import http.server
import importlib.util
import sys
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("cpm", ROOT / "api" / "cpm.py")
cpm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cpm)


class Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT), **kwargs)

    def do_POST(self):
        if self.path.split("?")[0].rstrip("/") == "/api/cpm":
            cpm.atender_post(self)
        else:
            self.send_error(404)

    def do_GET(self):
        if self.path.split("?")[0].rstrip("/") == "/api/cpm":
            return cpm.enviar_json(self, 200, {"ok": True, "service": "Ruta crítica (CPM) · local"})
        return super().do_GET()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


def main():
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    url = f"http://localhost:{port}"
    print(f"Ruta crítica corriendo en {url}  (Ctrl+C para detener)")
    try:
        webbrowser.open(url)
    except Exception:
        pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nListo.")


if __name__ == "__main__":
    main()
