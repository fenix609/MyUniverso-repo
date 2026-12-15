# -*- coding: utf-8 -*-
import sys
import urllib.parse
import xbmc
import xbmcgui
import xbmcplugin
import xbmcaddon
from resources.lib import store, downloader

ADDON = xbmcaddon.Addon()
HANDLE = int(sys.argv[1])
BASE = "plugin://plugin.program.misfavoritos/"

def params():
    raw = sys.argv[2][1:] if len(sys.argv) > 2 and sys.argv[2].startswith("?") else ""
    return dict(urllib.parse.parse_qsl(raw, keep_blank_values=True))

def url_for(**kw):
    return BASE + "?" + urllib.parse.urlencode(kw)

def folder_item(label, target, art=None, info=None, folder=True):
    li = xbmcgui.ListItem(label=label)
    art = art or {}
    li.setArt({"thumb": art.get("thumb",""), "fanart": art.get("fanart",""), "poster": art.get("thumb","")})
    if info:
        li.setInfo("video", info)
    xbmcplugin.addDirectoryItem(HANDLE, target, li, folder)

def finish(content="videos"):
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE)

def ask_text(heading, default=""):
    return xbmcgui.Dialog().input(heading, default)

def choose_folder():
    folders = store.list_folders()
    labels = [x["name"] for x in folders]
    labels.insert(0, "[Crear carpeta nueva]")
    idx = xbmcgui.Dialog().select("Guardar en carpeta", labels)
    if idx < 0: return None
    if idx == 0:
        name = ask_text("Nombre de la nueva carpeta")
        if not name: return None
        return store.create_folder(name)
    return folders[idx-1]["id"]

def add_current(p):
    u = p.get("url","")
    if not u:
        xbmcgui.Dialog().notification("Mis Favoritos","Kodi no proporcionó la URL del elemento",xbmcgui.NOTIFICATION_WARNING)
        return
    folder_id = choose_folder()
    if folder_id is None: return
    title = p.get("title") or u
    store.add_item(folder_id, title, u, p.get("thumb",""), p.get("fanart",""), "")
    xbmcgui.Dialog().notification("Mis Favoritos","Enlace guardado")

def download_current(p):
    u = p.get("url","")
    if not u:
        xbmcgui.Dialog().ok("Descargas","El addon de origen no proporcionó una URL.")
        return
    if not u.lower().startswith(("http://","https://")):
        xbmcgui.Dialog().ok("Descargas","Solo se admiten enlaces HTTP/HTTPS directos autorizados. No se resuelven enlaces internos de otros addons.")
        return
    title = p.get("title") or "video"
    dest = ADDON.getSetting("download_path")
    if not dest:
        dest = xbmcgui.Dialog().browse(3, "Selecciona la carpeta de descargas", "files")
        if not dest: return
        ADDON.setSetting("download_path", dest)
    if xbmcgui.Dialog().yesno("Descargar", "¿Descargar este archivo?\n%s" % title):
        downloader.start(u, dest, title)

def main():
    p = params()
    action = p.get("action","")
    if action == "context_add":
        add_current(p); return
    if action == "context_download":
        download_current(p); return
    if action == "folder":
        folder_id = p.get("id")
        for item in store.list_items(folder_id):
            li = xbmcgui.ListItem(label=item["title"])
            li.setArt({"thumb":item.get("thumb",""),"poster":item.get("thumb",""),"fanart":item.get("fanart","")})
            li.setInfo("video", {"title":item["title"],"plot":item.get("plot","")})
            li.addContextMenuItems([
                ("Reproducir", "PlayMedia(%s)" % item["url"]),
                ("Editar información", "RunPlugin(%s)" % url_for(action="edit",id=item["id"])),
                ("Eliminar favorito", "RunPlugin(%s)" % url_for(action="delete",id=item["id"]))
            ])
            xbmcplugin.addDirectoryItem(HANDLE, item["url"], li, False)
        finish(); return
    if action == "delete":
        store.delete_item(p.get("id"))
        xbmc.executebuiltin("Container.Refresh")
        return
    if action == "edit":
        item = store.get_item(p.get("id"))
        if item:
            title = ask_text("Título", item["title"])
            plot = ask_text("Descripción", item.get("plot",""))
            thumb = ask_text("Thumbnail (URL o ruta)", item.get("thumb",""))
            fanart = ask_text("Fanart (URL o ruta)", item.get("fanart",""))
            store.update_item(item["id"], title, plot, thumb, fanart)
            xbmc.executebuiltin("Container.Refresh")
        return
    if action == "new_folder":
        name = ask_text("Nombre de la carpeta")
        if name: store.create_folder(name)
        xbmc.executebuiltin("Container.Refresh")
        return
    if action == "downloads":
        folder = ADDON.getSetting("download_path") or "(sin configurar)"
        xbmcgui.Dialog().ok("Carpeta de descargas", folder)
        return
    if action == "settings":
        ADDON.openSettings(); return
    for f in store.list_folders():
        folder_item(f["name"], url_for(action="folder",id=f["id"]))
    folder_item("＋ Crear carpeta", url_for(action="new_folder"))
    folder_item("Descargas: ver carpeta configurada", url_for(action="downloads"))
    folder_item("Ajustes", url_for(action="settings"))
    finish("files")

if __name__ == "__main__":
    main()
