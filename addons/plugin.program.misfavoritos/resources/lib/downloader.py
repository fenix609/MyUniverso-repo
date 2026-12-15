# -*- coding: utf-8 -*-
import os, re, threading
import urllib.request
import xbmc, xbmcgui, xbmcvfs

def _safe_name(name):
    name = re.sub(r'[\\/:*?"<>|]+', "_", name).strip(" .")
    return (name[:120] or "video")

def start(url, dest, title):
    # Downloader intentionally supports only ordinary direct HTTP(S) files.
    # It does not resolve plugin URLs, bypass authentication, DRM, or access controls.
    def worker():
        try:
            if not xbmcvfs.exists(dest): xbmcvfs.mkdirs(dest)
            filename = _safe_name(title)
            if not os.path.splitext(filename)[1]:
                filename += ".mp4"
            target = os.path.join(dest, filename)
            req = urllib.request.Request(url, headers={"User-Agent":"Kodi Mis Favoritos"})
            with urllib.request.urlopen(req, timeout=30) as response:
                total = int(response.headers.get("Content-Length", "0") or 0)
                dlg = xbmcgui.DialogProgress()
                dlg.create("Mis Favoritos", "Descargando: " + title)
                done = 0
                with open(target, "wb") as out:
                    while True:
                        if dlg.iscanceled():
                            out.close()
                            try: os.remove(target)
                            except Exception: pass
                            dlg.close()
                            return
                        chunk = response.read(256 * 1024)
                        if not chunk: break
                        out.write(chunk); done += len(chunk)
                        pct = int(done * 100 / total) if total else 0
                        dlg.update(min(pct,99), "%s MB" % (done//1048576))
                dlg.update(100, "Descarga completada")
                xbmc.sleep(700); dlg.close()
                xbmcgui.Dialog().notification("Mis Favoritos","Descarga completada")
        except Exception as e:
            xbmc.log("Mis Favoritos downloader: %s" % e, xbmc.LOGERROR)
            xbmcgui.Dialog().notification("Mis Favoritos","Error en la descarga",xbmcgui.NOTIFICATION_ERROR)
    threading.Thread(target=worker).start()
