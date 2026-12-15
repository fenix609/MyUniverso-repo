# -*- coding: utf-8 -*-
import sys
import xbmcaddon
import xbmcgui
from resources.lib import downloader


def main():
    item = getattr(sys, "listitem", None)
    if item is None:
        xbmcgui.Dialog().notification("Mis Favoritos", "No se pudo leer el elemento seleccionado", xbmcgui.NOTIFICATION_WARNING)
        return
    try:
        url = item.getPath() or ""
    except Exception:
        url = ""
    if not url.lower().startswith(("http://", "https://")):
        xbmcgui.Dialog().ok("Descargas", "Solo se admiten archivos HTTP/HTTPS directos autorizados. Los enlaces plugin:// y los flujos protegidos no se descargan.")
        return
    title = item.getLabel() or "archivo"
    addon = xbmcaddon.Addon()
    dest = addon.getSetting("download_path")
    if not dest:
        dest = xbmcgui.Dialog().browse(3, "Selecciona la carpeta de descargas", "files")
        if not dest:
            return
        addon.setSetting("download_path", dest)
    if xbmcgui.Dialog().yesno("Descargar archivo", "¿Quieres descargar este archivo?\n%s" % title):
        downloader.start(url, dest, title)


if __name__ == "__main__":
    main()
