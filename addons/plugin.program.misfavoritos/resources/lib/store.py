# -*- coding: utf-8 -*-
import os, json, uuid
import xbmc
import xbmcvfs

def _path():
    root = xbmcvfs.translatePath("special://profile/addon_data/plugin.program.misfavoritos/")
    if not xbmcvfs.exists(root): xbmcvfs.mkdirs(root)
    return os.path.join(root, "library.json")

def _load():
    p = _path()
    if not xbmcvfs.exists(p): return {"folders": [], "items": []}
    try:
        f = xbmcvfs.File(p, "r"); data = f.read(); f.close()
        if isinstance(data, bytes): data = data.decode("utf-8")
        obj = json.loads(data)
        obj.setdefault("folders", []); obj.setdefault("items", [])
        return obj
    except Exception as e:
        xbmc.log("Mis Favoritos: error leyendo biblioteca: %s" % e, xbmc.LOGERROR)
        return {"folders": [], "items": []}

def _save(data):
    f = xbmcvfs.File(_path(), "w")
    f.write(json.dumps(data, ensure_ascii=False, indent=2))
    f.close()

def list_folders(): return _load()["folders"]

def create_folder(name):
    data = _load()
    fid = uuid.uuid4().hex
    data["folders"].append({"id":fid,"name":name.strip()})
    _save(data)
    return fid

def add_item(folder_id, title, url, thumb="", fanart="", plot=""):
    data = _load()
    data["items"].append({"id":uuid.uuid4().hex,"folder_id":folder_id,"title":title,
                          "url":url,"thumb":thumb,"fanart":fanart,"plot":plot})
    _save(data)

def list_items(folder_id):
    return [x for x in _load()["items"] if x.get("folder_id")==folder_id]

def get_item(item_id):
    return next((x for x in _load()["items"] if x.get("id")==item_id), None)

def delete_item(item_id):
    data = _load()
    data["items"] = [x for x in data["items"] if x.get("id") != item_id]
    _save(data)

def update_item(item_id, title, plot, thumb, fanart):
    data = _load()
    for x in data["items"]:
        if x.get("id")==item_id:
            x.update({"title":title,"plot":plot,"thumb":thumb,"fanart":fanart})
    _save(data)
