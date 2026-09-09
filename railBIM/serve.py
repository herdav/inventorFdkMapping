#!/usr/bin/env python3
"""Kleiner Entwicklungsserver mit Passwortschutz.

    python serve.py           -> http://localhost:8000

Gegenueber `python -m http.server`: richtige MIME-Typen fuer .js/.glb/.wasm,
kein Caching, damit ein Reload wirklich neu laedt, und HTTP Basic Auth.
Der Browser fragt nach Name und Passwort; der Name ist beliebig, das Passwort
kommt aus RAILBIM_PASSWORD oder ist das Vorgabepasswort unten.

Auf dem Webhost uebernimmt .htaccess dieselbe Rolle; siehe README.
"""
import base64
import hmac
import http.server
import os
import socketserver
import sys

PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 8000
PASSWORD = os.environ.get("RAILBIM_PASSWORD", "railbim2026")
REALM = "railbim.net"


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".js": "text/javascript",
        ".mjs": "text/javascript",
        ".json": "application/json",
        ".glb": "model/gltf-binary",
        ".svg": "image/svg+xml",
        ".wasm": "application/wasm",
        ".ifc": "application/x-step",
        ".ids": "application/xml",
    }

    def do_GET(self):
        if self._authorised():
            super().do_GET()
        else:
            self._challenge()

    def do_HEAD(self):
        if self._authorised():
            super().do_HEAD()
        else:
            self._challenge()

    def _authorised(self):
        header = self.headers.get("Authorization", "")
        if not header.startswith("Basic "):
            return False
        try:
            _, _, password = base64.b64decode(header[6:]).decode("utf-8").partition(":")
        except (ValueError, UnicodeDecodeError):
            return False
        return hmac.compare_digest(password, PASSWORD)

    def _challenge(self):
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="%s", charset="UTF-8"' % REALM)
        self.send_header("Content-Type", "text/plain; charset=utf-8")
        self.end_headers()
        self.wfile.write("railbim.net: Anmeldung erforderlich.\n".encode("utf-8"))

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


with socketserver.TCPServer(("", PORT), Handler) as httpd:
    print(f"railbim.net lokal:  http://localhost:{PORT}   (Passwort gesetzt)")
    httpd.serve_forever()
