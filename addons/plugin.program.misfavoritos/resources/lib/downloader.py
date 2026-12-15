# -*- coding: utf-8 -*-
import os
import re
import urllib.parse
import urllib.request
import xbmc
import xbmcgui
import xbmcvfs


def _safe_name(name):
    name = re.sub(r'[\\/:*?"<>|]+', "_", name).strip(" .")
    return (name[:120] or "archivo")


def start(url, dest, title):
    """Descarga síncrona en el hilo de Kodi para mantener la UI segura."""
    dlg = None
    temp_path = None
    try:
        if not url.lower().startswith(("http://", "https://")):
            raise ValueError("Solo se admiten direcciones HTTP/HTTPS directas")
        if not xbmcvfs.exists(dest):
            xbmcvfs.mkdirs(dest)
        parsed_name = os.path.basename(urllib.parse.urlparse(url).path)
        ext = os.path.splitext(parsed_name)[1]
        filename = _safe_name(title)
        if ext and not os.path.splitext(filename)[1]:
            filename += ext[:12]
        target = os.path.join(dest, filename)
        if xbmcvfs.exists(target):
            stem, suffix = os.path.splitext(filename)
            n = 2
            while xbmcvfs.exists(os.path.join(dest, "%s (%d)%s" % (stem, n, suffix))):
                n += 1
            target = os.path.join(dest, "%s (%d)%s" % (stem, n, suffix))
        temp_path = target + ".part"
        request = urllib.request.Request(url, headers={"User-Agent": "Kodi Mis Favoritos/0.1.1"})
        dlg = xbmcgui.DialogProgress()
        dlg.create("Mis Favoritos", "Conectando…")
        with urllib.request.urlopen(request, timeout=30) as response:
            total = int(response.headers.get("Content-Length", "0") or 0)
            done = 0
            with open(temp_path, "wb") as output:
                while True:
                    if dlg.iscanceled():
                        raise InterruptedError("Descarga cancelada")
                    chunk = response.read(256 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
                    done += len(chunk)
                    percent = int(done * 100 / total) if total > 0 else 0
                    detail = "%s MB" % (done // 1048576)
                    dlg.update(min(percent, 99), detail)
        os.replace(temp_path, target)
        temp_path = None
        dlg.update(100, "Descarga completada")
        xbmc.sleep(500)
        xbmcgui.Dialog().notification("Mis Favoritos", "Descarga completada")
    except InterruptedError:
        xbmcgui.Dialog().notification("Mis Favoritos", "Descarga cancelada")
    except Exception as exc:
        xbmc.log("Mis Favoritos downloader: %s" % exc, xbmc.LOGERROR)
        xbmcgui.Dialog().notification("Mis Favoritos", "Error al descargar el archivo", xbmcgui.NOTIFICATION_ERROR)
    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        if dlg:
            try:
                dlg.close()
            except Exception:
                pass
