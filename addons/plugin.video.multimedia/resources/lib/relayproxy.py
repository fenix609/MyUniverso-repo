# -*- coding: utf-8 -*-
"""Relé HTTP local para reproducir vídeos cuya URL está firmada para la IP de un proxy.

Muchas webs generan enlaces de vídeo (?st=...&e=...) válidos solo para la IP que pidió la página. Si la página se
descargó a través de un proxy, Kodi (que sale con tu IP real) recibiría 403. Este relé hace la petición del vídeo
por el MISMO proxy y se la entrega a Kodi en 127.0.0.1, con Range (saltos / pausa) y las cabeceras (Referer...) de la web.

Uso: http://127.0.0.1:<puerto>/relay?u=<url>&p=<proxy>&r=<referer>&ua=<user-agent>   (todo url-encoded)
"""
import socket
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

import requests

try:
    requests.packages.urllib3.disable_warnings()
except Exception:
    pass

CHUNK = 64 * 1024
_CLIENT_GONE = (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, socket.timeout, OSError)
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "multimedia-relay"

    def log_message(self, *args):
        pass

    def _log(self, msg):
        try:
            if self.server.log: self.server.log(msg)
        except Exception:
            pass

    def _reply(self, code, headers=()):
        self.send_response(code)
        for k, v in headers: self.send_header(k, v)
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def do_HEAD(self):
        self._serve(True)

    def do_GET(self):
        self._serve(False)

    def _serve(self, head):
        parsed = urlparse(self.path)
        if parsed.path != "/relay":
            self._reply(404, [("Content-Length", "0")]); return

        q = parse_qs(parsed.query)
        url = (q.get("u") or [""])[0]
        proxy = (q.get("p") or [""])[0]
        if not url.startswith(("http://", "https://")):
            self._reply(400, [("Content-Length", "0")]); return

        headers = {"User-Agent": (q.get("ua") or [_UA])[0] or _UA}
        if (q.get("r") or [""])[0]: headers["Referer"] = q["r"][0]
        rng = self.headers.get("Range")
        if rng: headers["Range"] = rng
        elif head: headers["Range"] = "bytes=0-0"

        proxies = None
        if proxy:
            if "://" not in proxy: proxy = "http://" + proxy
            proxies = {"http": proxy, "https": proxy}

        try:
            resp = requests.get(url, headers=headers, proxies=proxies, stream=True, timeout=(12, 30), verify=False, allow_redirects=True)
        except Exception as exc:
            self._log("Relé: no se pudo conectar ({})".format(exc))
            self._reply(502, [("Content-Length", "0")]); return

        try:
            if resp.status_code >= 400:
                self._log("Relé: el servidor respondió HTTP {}".format(resp.status_code))
                self._reply(resp.status_code, [("Content-Length", "0")]); return

            out = [("Content-Type", resp.headers.get("Content-Type") or "video/mp4"), ("Accept-Ranges", "bytes")]
            cr = resp.headers.get("Content-Range")
            if head:
                total = cr.rsplit("/", 1)[1] if cr and "/" in cr else resp.headers.get("Content-Length")
                if total and str(total).isdigit(): out.append(("Content-Length", str(total)))
                self._reply(200, out); return

            if resp.headers.get("Content-Length"): out.append(("Content-Length", resp.headers["Content-Length"]))
            if cr: out.append(("Content-Range", cr))
            self._reply(resp.status_code, out)
            try:
                for chunk in resp.iter_content(CHUNK):
                    if not chunk: break
                    self.wfile.write(chunk)
            except _CLIENT_GONE:
                pass
        finally:
            resp.close()


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def make_server(port=0, log=None):
    server = _Server(("127.0.0.1", port), _Handler)
    server.log = log
    return server
