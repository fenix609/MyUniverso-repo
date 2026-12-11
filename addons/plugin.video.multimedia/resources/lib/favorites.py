# -*- coding: utf-8 -*-
"""Favoritos propios: carpetas que crea el usuario y enlaces guardados dentro de ellas.

Se guardan en addon_data/plugin.video.multimedia/mis_favoritos.json con este formato:
{"folders": [{"name": "Mis pelis", "items": [{"title", "url", "thumb", "fanart", "plot", "folder"}]}]}
"""
import json
import os
from urllib.parse import urlencode

import xbmc
import xbmcgui
import xbmcplugin

from . import utils

FILE = "mis_favoritos.json"
NEW_FOLDER = "[B][+] Nueva carpeta[/B]"
BASE = "plugin://plugin.video.multimedia/"


# ---------- almacenamiento ----------
def _path():
    return os.path.join(utils.profile_dir(), FILE)


def load():
    try:
        with open(_path(), "r", encoding="utf-8") as fh:
            data = json.load(fh)
        folders = data.get("folders", [])
        if isinstance(folders, list):
            return {"folders": [f for f in folders if isinstance(f, dict) and f.get("name")]}
    except (OSError, ValueError):
        pass
    return {"folders": []}


def save(data):
    tmp = _path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=1)
    os.replace(tmp, _path())


def _refresh():
    xbmc.executebuiltin("Container.Refresh")


def _url(**kwargs):
    return "{}?{}".format(BASE, urlencode(kwargs))


def context_item(title, url, thumb="", fanart="", plot="", folder=False):
    """Entrada de menú contextual (texto, 'RunPlugin(...)') para añadir un enlace a Favoritos."""
    run = _url(action="fav_add", title=title or "", url=url or "", thumb=thumb or "",
               fanart=fanart or "", plot=(plot or "")[:300], folder="1" if folder else "0")
    return ("[B]Añadir a Mis favoritos[/B]", 'RunPlugin("{}")'.format(run))


# ---------- acciones (se lanzan con RunPlugin desde el menú contextual) ----------
def _ask_name(default=""):
    name = xbmcgui.Dialog().input("Nombre de la carpeta de favoritos", defaultt=default)
    return (name or "").strip()


def new_folder(select_after=False):
    """Crea una carpeta nueva. Devuelve su nombre, o '' si se cancela."""
    name = _ask_name()
    if not name:
        return ""
    data = load()
    if any(f["name"].lower() == name.lower() for f in data["folders"]):
        utils.notify("Ya existe una carpeta con ese nombre", error=True)
        return ""
    data["folders"].append({"name": name, "items": []})
    save(data)
    if not select_after:
        utils.notify("Carpeta creada: {}".format(name))
        _refresh()
    return name


def add(params):
    url = params.get("url", "")
    if not url:
        utils.notify("Este elemento no tiene enlace", error=True)
        return
    data = load()
    names = [f["name"] for f in data["folders"]]
    pick = xbmcgui.Dialog().select("Añadir a Mis favoritos", [NEW_FOLDER] + names)
    if pick < 0:
        return
    if pick == 0:
        name = new_folder(select_after=True)
        if not name:
            return
        data = load()
    else:
        name = names[pick - 1]
    folder = next((f for f in data["folders"] if f["name"] == name), None)
    if folder is None:
        return
    if any(it.get("url") == url for it in folder["items"]):
        utils.notify("Ya estaba en {}".format(name))
        return
    folder["items"].append({
        "title": params.get("title") or "Sin título",
        "url": url,
        "thumb": params.get("thumb", ""),
        "fanart": params.get("fanart", ""),
        "plot": params.get("plot", ""),
        "folder": params.get("folder") == "1",
    })
    save(data)
    utils.notify("Añadido a {}".format(name))


def rename_folder(name):
    data = load()
    folder = next((f for f in data["folders"] if f["name"] == name), None)
    if folder is None:
        return
    new = _ask_name(name)
    if not new or new == name:
        return
    if any(f["name"].lower() == new.lower() and f is not folder for f in data["folders"]):
        utils.notify("Ya existe una carpeta con ese nombre", error=True)
        return
    folder["name"] = new
    save(data)
    _refresh()


def delete_folder(name):
    data = load()
    folder = next((f for f in data["folders"] if f["name"] == name), None)
    if folder is None:
        return
    if not xbmcgui.Dialog().yesno("Borrar carpeta", "¿Borrar «{}» y sus {} enlaces?".format(name, len(folder["items"]))):
        return
    data["folders"].remove(folder)
    save(data)
    _refresh()


def remove_item(name, index):
    data = load()
    folder = next((f for f in data["folders"] if f["name"] == name), None)
    try:
        index = int(index)
        folder["items"].pop(index)
    except (TypeError, ValueError, IndexError, AttributeError):
        return
    save(data)
    _refresh()


def move_item(name, index):
    """Mueve un enlace a otra carpeta de favoritos."""
    data = load()
    src = next((f for f in data["folders"] if f["name"] == name), None)
    others = [f for f in data["folders"] if f is not src]
    try:
        index = int(index)
        entry = src["items"][index]
    except (TypeError, ValueError, IndexError, AttributeError):
        return
    if not others:
        utils.notify("No hay otra carpeta; crea una primero")
        return
    pick = xbmcgui.Dialog().select("Mover a", [f["name"] for f in others])
    if pick < 0:
        return
    dest = others[pick]
    if not any(it.get("url") == entry.get("url") for it in dest["items"]):
        dest["items"].append(entry)
    src["items"].pop(index)
    save(data)
    _refresh()


# ---------- listados ----------
def list_folders(handle):
    data = load()
    item = xbmcgui.ListItem(label=NEW_FOLDER)
    item.setInfo("video", {"title": NEW_FOLDER, "plot": "Crea una carpeta nueva de favoritos"})
    xbmcplugin.addDirectoryItem(handle, _url(action="fav_new"), item, False)
    for folder in data["folders"]:
        label = "{} ({})".format(folder["name"], len(folder["items"]))
        li = xbmcgui.ListItem(label=label)
        li.addContextMenuItems([
            ("Renombrar carpeta", 'RunPlugin("{}")'.format(_url(action="fav_rename", name=folder["name"]))),
            ("Borrar carpeta", 'RunPlugin("{}")'.format(_url(action="fav_delete", name=folder["name"]))),
        ])
        xbmcplugin.addDirectoryItem(handle, _url(action="favfolder", name=folder["name"]), li, True)
    xbmcplugin.setContent(handle, "files")
    xbmcplugin.endOfDirectory(handle)


def list_items(handle, name):
    data = load()
    folder = next((f for f in data["folders"] if f["name"] == name), None)
    if folder is None:
        xbmcplugin.endOfDirectory(handle, succeeded=False)
        return
    for idx, entry in enumerate(folder["items"]):
        li = xbmcgui.ListItem(label=entry.get("title", "Sin título"))
        art = {}
        if entry.get("thumb"):
            art.update(thumb=entry["thumb"], icon=entry["thumb"], poster=entry["thumb"])
        if entry.get("fanart"):
            art["fanart"] = entry["fanart"]
        elif entry.get("thumb"):
            art["fanart"] = entry["thumb"]
        if art:
            li.setArt(art)
        info = {"title": entry.get("title", "")}
        if entry.get("plot"):
            info["plot"] = entry["plot"]
        li.setInfo("video", info)
        li.addContextMenuItems([
            ("Quitar de esta carpeta", 'RunPlugin("{}")'.format(_url(action="fav_remove", name=name, index=idx))),
            ("Mover a otra carpeta", 'RunPlugin("{}")'.format(_url(action="fav_move", name=name, index=idx))),
        ])
        is_folder = bool(entry.get("folder"))
        if not is_folder:
            li.setProperty("IsPlayable", "true")
        xbmcplugin.addDirectoryItem(handle, entry.get("url", ""), li, is_folder)
    xbmcplugin.setContent(handle, "videos")
    xbmcplugin.endOfDirectory(handle)
