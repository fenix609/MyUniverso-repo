# -*- coding: utf-8 -*-
import sys
import xbmcgui
from resources.lib import store


def main():
    item = getattr(sys, "listitem", None)
    if item is None:
        xbmcgui.Dialog().notification("Mis Favoritos", "No se pudo leer el elemento seleccionado", xbmcgui.NOTIFICATION_WARNING)
        return
    try:
        url = item.getPath() or ""
    except Exception:
        url = ""
    if not url:
        xbmcgui.Dialog().notification("Mis Favoritos", "El addon de origen no expone una ruta reproducible", xbmcgui.NOTIFICATION_WARNING)
        return
    title = item.getLabel() or url
    try:
        art = item.getArt() or {}
    except Exception:
        art = {}
    try:
        info = item.getVideoInfoTag()
        plot = info.getPlot() or ""
    except Exception:
        plot = ""
    folders = store.list_folders()
    labels = [f.get("name", "Carpeta") for f in folders]
    labels.insert(0, "[Crear carpeta nueva]")
    choice = xbmcgui.Dialog().select("Guardar en Mis Favoritos", labels)
    if choice < 0:
        return
    if choice == 0:
        name = xbmcgui.Dialog().input("Nombre de la nueva carpeta")
        if not name or not name.strip():
            return
        folder_id = store.create_folder(name)
    else:
        folder_id = folders[choice - 1]["id"]
    store.add_item(folder_id, title, url, art.get("thumb", ""), art.get("fanart", ""), plot)
    xbmcgui.Dialog().notification("Mis Favoritos", "Enlace guardado")


if __name__ == "__main__":
    main()
