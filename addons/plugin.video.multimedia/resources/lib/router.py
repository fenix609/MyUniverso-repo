# -*- coding: utf-8 -*-
import json
from urllib.parse import urlencode, parse_qsl

import xbmc
import xbmcgui
import xbmcplugin

from . import multimedia_bridge, catalog, cloudfolders, favorites, hosters, media, menu, player, probe, utils

HANDLE = -1
BASE = ""


SLIDE = False     # True mientras Kodi recorre la carpeta para una presentación: solo fotos y carpetas
COLLECT = None    # lista de pistas mientras se prepara "Reproducir toda la carpeta"


def url_for(**kwargs):
    if SLIDE and "slide" not in kwargs:
        kwargs["slide"] = "1"
    return "{}?{}".format(BASE, urlencode(kwargs))


_NO_FAV = ("nolink", "photo_error", "slideshow", "playall", "auto_test", "open_settings", "fav_", "favs", "favfolder")


def _add_dir(url, item, is_folder):
    """addDirectoryItem + 'Añadir a Mis favoritos' en el menú contextual de cada enlace."""
    try:
        if not SLIDE and COLLECT is None and not any("action={}".format(a) in url or "action={}".format(a) in url.replace("%3D", "=") for a in _NO_FAV):
            def art(key):
                try:
                    return item.getArt(key) or ""
                except Exception:
                    return ""
            plot = ""
            try:
                plot = item.getVideoInfoTag().getPlot() or ""
            except Exception:
                pass
            title = item.getLabel()
            item.addContextMenuItems([favorites.context_item(
                title, url, thumb=art("thumb") or art("icon"), fanart=art("fanart"), plot=plot, folder=is_folder)])
    except Exception as exc:  # el menú de favoritos nunca debe romper un listado
        utils.log("favoritos: {}".format(exc), error=True)
    xbmcplugin.addDirectoryItem(HANDLE, url, item, is_folder)


def _art(item, entry):
    art = media.art_of(entry)
    if art:
        item.setArt(art)


def add_folder(label, url, entry=None):
    if COLLECT is not None:
        return
    entry = entry or {}
    item = xbmcgui.ListItem(label=label)
    _art(item, entry)
    info = media.video_info(entry, label)
    if len(info) > 1:  # solo si el nodo trae información (plot, year, genre...)
        item.setInfo("video", info)
    _add_dir(url, item, True)


_IMAGE_TYPES = ("image", "photo", "foto", "imagen")
_AUDIO_TYPES = ("audio", "music", "musica", "música")
_MIME = {".png": "image/png", ".gif": "image/gif", ".webp": "image/webp", ".bmp": "image/bmp",
         ".tif": "image/tiff", ".tiff": "image/tiff", ".heic": "image/heic", ".avif": "image/avif"}


def _in_cloud(entry):
    url = (entry.get("url") or "").strip()
    return bool(media.drive_id(entry) or (entry.get("mega") or "").strip() or media.host_name(url) in ("Mega", "Google Drive"))


def _is_cloud_photo(entry):
    """Foto (type="image"/"foto") alojada en Google Drive o Mega."""
    return (entry.get("type") or "").lower() in _IMAGE_TYPES and _in_cloud(entry)


def _is_cloud_audio(entry):
    """Canción (type="audio"/"musica") alojada en Google Drive o Mega."""
    return (entry.get("type") or "").lower() in _AUDIO_TYPES and _in_cloud(entry)


def _is_photo_entry(entry):
    return _is_cloud_photo(entry) or media.item_kind(entry)[0] == "image"


def _is_audio_entry(entry):
    return (entry.get("type") or "").lower() in _AUDIO_TYPES or media.item_kind(entry)[0] == "audio"


def _photo_url(entry):
    """Dirección que Kodi puede abrir (proxy local de Drive/Mega). Lanza ResolveError si no se puede."""
    fid = media.drive_id(entry)
    if fid:
        proxy = utils.drive_proxy_base()
        return "{}/drive/{}".format(proxy, fid) if proxy else media.drive_url(fid, utils.get_setting("drive_api_key"))
    link = (entry.get("mega") or "").strip() or (entry.get("url") or "").strip()
    return hosters._mega(link)


def _add_photo(entry):
    title = entry.get("title") or entry.get("name") or "Sin título"
    item = xbmcgui.ListItem(label=title)
    _art(item, entry)
    try:
        url = _photo_url(entry)
    except hosters.ResolveError as exc:
        utils.log("Foto '{}': {}".format(title, exc), error=True)
        _add_dir(url_for(action="photo_error", msg=str(exc)), item, False)
        return
    item.setInfo("pictures", {"title": title})
    ext = media._ext(entry.get("name") or entry.get("title") or "")
    item.setMimeType(_MIME.get(ext, "image/jpeg"))  # el proxy no indica el tipo: se lo decimos a Kodi
    item.setContentLookup(False)
    if not entry.get("thumb"):
        item.setArt({"thumb": url, "icon": url})
    _add_dir(url, item, False)


def _add_cloud_audio(entry):
    title = entry.get("title") or entry.get("name") or "Sin título"
    item = xbmcgui.ListItem(label=title)
    _art(item, entry)
    item.setInfo("music", {"title": title, "artist": entry.get("artist", ""), "album": entry.get("album", "")})
    try:
        url = _photo_url(entry)
    except hosters.ResolveError as exc:
        utils.log("Canción '{}': {}".format(title, exc), error=True)
        _add_dir(url_for(action="photo_error", msg=str(exc)), item, False)
        return
    item.setProperty("IsPlayable", "true")
    _add_dir(url_for(action="play", url=url, title=title, kind="audio"), item, False)


def _collect(entry):
    """Modo 'Reproducir toda la carpeta': guarda (título, dirección) de cada canción."""
    if not _is_audio_entry(entry):
        return
    title = entry.get("title") or entry.get("name") or "Sin título"
    try:
        url = _photo_url(entry) if _in_cloud(entry) else entry.get("url", "")
    except hosters.ResolveError as exc:
        utils.log("Canción '{}': {}".format(title, exc), error=True)
        return
    if url:
        COLLECT.append((title, url))


def photo_error(msg=""):
    utils.notify((msg or "No se puede abrir el archivo")[:120], error=True)
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def _add_controls(entries, target):
    """Opciones de arriba de una carpeta: presentación automática (fotos) y reproducir todo (música)."""
    if SLIDE or COLLECT is not None:
        return
    if any(_is_photo_entry(e) for e in entries):
        for label, extra in (("[B]▶ Presentación automática[/B]", {"mode": "ordered"}),
                             ("[B]▶ Presentación aleatoria (con subcarpetas)[/B]", {"mode": "random"})):
            item = xbmcgui.ListItem(label=label)
            item.setInfo("pictures", {"title": label})
            _add_dir(url_for(action="slideshow", target=target, **extra), item, False)
    if any(_is_audio_entry(e) for e in entries):
        for label, extra in (("[B]▶ Reproducir toda la carpeta[/B]", {}),
                             ("[B]▶ Reproducir toda la carpeta en aleatorio[/B]", {"shuffle": "1"})):
            item = xbmcgui.ListItem(label=label)
            item.setInfo("music", {"title": label})
            _add_dir(url_for(action="playall", target=target, **extra), item, False)


def start_slideshow(target, mode):
    """Lanza la presentación de Kodi con las fotos de la carpeta (Kodi la recorre con slide=1)."""
    url = target + ("&" if "?" in target else "?") + "slide=1"
    if mode == "random":
        xbmc.executebuiltin('SlideShow("{}",recursive,random)'.format(url))
    else:
        xbmc.executebuiltin('SlideShow("{}",notrandom)'.format(url))
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def start_playall(target, shuffle):
    """Paso 1: se lanza en segundo plano (RunPlugin) para no bloquear la lista."""
    xbmc.executebuiltin('RunPlugin("{}")'.format(url_for(action="playall_run", target=target, shuffle=shuffle or "")))
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def run_playall(target, shuffle):
    """Paso 2: recorre la carpeta, junta las canciones y las reproduce como lista."""
    global COLLECT
    COLLECT = []
    try:
        query = target.split("?", 1)[1] if "?" in target else ""
        run([BASE, str(HANDLE), "?" + query])
        tracks = COLLECT
    finally:
        COLLECT = None
    if not tracks:
        utils.notify("No hay música reproducible en esta carpeta", error=True)
        return
    playlist = xbmc.PlayList(xbmc.PLAYLIST_MUSIC)
    playlist.clear()
    for title, url in tracks:
        playlist.add(url, player.build_listitem(url, title, "audio"))
    if shuffle:
        playlist.shuffle()
    xbmc.Player().play(playlist)
    utils.notify("Reproduciendo {} canciones".format(len(tracks)))


def add_media(entry):
    title = entry.get("title") or entry.get("name") or "Sin título"
    plot = entry.get("plot", "")
    folder = cloudfolders.folder_link(entry)
    if folder:  # el enlace es de una carpeta de Drive/Mega: se abre y se lista su contenido
        if COLLECT is None:
            add_folder(title, url_for(action="cloud", kind=folder[0], ref=folder[1]), entry)
        return
    if COLLECT is not None:
        _collect(entry)
        return
    if SLIDE and not _is_photo_entry(entry):
        return  # en la presentación solo entran fotos
    if _is_cloud_photo(entry):
        _add_photo(entry)
        return
    if _is_cloud_audio(entry):
        _add_cloud_audio(entry)
        return
    sources = media.server_sources(entry)
    if media.needs_server_picker(sources):  # Mega, TeraBox, Vidoza, Gamovideo... o varios enlaces
        item = xbmcgui.ListItem(label=title)
        _art(item, entry)
        item.setInfo("video", media.video_info(entry, title))
        item.setProperty("IsPlayable", "true")
        pairs = json.dumps([[x["name"], x["url"]] for x in sources], ensure_ascii=False)
        _add_dir(url_for(action="play_src", src=pairs, title=title), item, False)
        return
    kind, sub, yt_id = media.item_kind(entry)

    if kind == "nolink":
        item = xbmcgui.ListItem(label=title)
        _art(item, entry)
        item.setInfo("video", media.video_info(entry, title))
        item.setProperty("IsPlayable", "true")
        _add_dir(url_for(action="nolink", title=title), item, False)
        return
    if kind == "drive":
        proxy = utils.drive_proxy_base()  # con proxy local Kodi no se queda esperando a Drive al parar
        direct = media.drive_url(yt_id, utils.get_setting("drive_api_key"))
        entry = dict(entry, url="{}/drive/{}".format(proxy, yt_id) if proxy else direct)
        kind = "video"

    if kind == "youtube":
        if sub != "video":
            add_folder(title, media.youtube_url(sub, yt_id), entry)
            return
        item = xbmcgui.ListItem(label=title)
        item.setInfo("video", media.video_info(entry, title))
        _art(item, entry)
        item.setProperty("IsPlayable", "true")
        _add_dir(media.youtube_url("video", yt_id), item, False)
        return

    if kind == "torrent":
        item = xbmcgui.ListItem(label=title)
        item.setInfo("video", media.video_info(entry, title))
        _art(item, entry)
        item.setProperty("IsPlayable", "true")
        _add_dir(url_for(action="play", url=entry.get("url", ""), title=title, kind="torrent"), item, False)
        return

    url = entry.get("url", "")
    if not url and kind != "image":
        utils.log("'{}': sin dirección reproducible (revisa drive/mega/url en el XML)".format(title), error=True)
        item = xbmcgui.ListItem(label=title)
        _art(item, entry)
        item.setProperty("IsPlayable", "true")
        _add_dir(url_for(action="nolink", title=title), item, False)
        return
    if entry.get("headers"):
        url = "{}|{}".format(url, entry["headers"])

    item = xbmcgui.ListItem(label=title)
    _art(item, entry)
    if kind == "image":
        item.setInfo("pictures", {"title": title})
        if not entry.get("thumb"):
            item.setArt({"thumb": url, "icon": url})
        _add_dir(url, item, False)
        return
    if kind == "audio":
        item.setInfo("music", {"title": title, "artist": entry.get("artist", ""),
                               "album": entry.get("album", "")})
    else:
        item.setInfo("video", media.video_info(entry, title))
    item.setProperty("IsPlayable", "true")
    _add_dir(url_for(action="play", url=url, title=title, kind=kind), item, False)


# Entradas que no se muestran nunca (aunque vengan del catálogo en línea)
HIDDEN_TITLES = ("big buck bunny (mp4)",)


# ---------- menú principal y secciones ----------
def list_root():
    for sec in catalog.load_menu():
        add_folder(sec["name"], url_for(action="section", id=sec["id"]), sec)
    add_folder("Mis favoritos", url_for(action="favs"),
               {"plot": "Tus carpetas de favoritos: crea las que quieras y guarda en ellas cualquier enlace"})
    xbmcplugin.setContent(HANDLE, "files")
    xbmcplugin.endOfDirectory(HANDLE)


def open_section(section_id):
    sec = next((x for x in catalog.load_menu() if x["id"] == section_id), None)
    if sec is None:
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    pin = utils.get_setting("pin_privado")
    if sec["private"] and pin:
        typed = xbmcgui.Dialog().input("PIN", type=xbmcgui.INPUT_NUMERIC,
                                       option=xbmcgui.ALPHANUM_HIDE_INPUT)
        if typed != pin:
            if typed:
                utils.notify("PIN incorrecto", error=True)
            xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
            return
    extras = [(sub["name"], url_for(action="submenu", file=sub["file"]), sub) for sub in sec.get("submenus", [])]
    if sec["id"] == "peliculas_series" and not any(str(s.get("file", "")).startswith("multimedia:") for s in sec.get("submenus", [])):
        extras.append(("Servidores", url_for(action="submenu", file="multimedia:menu"),
                       {"plot": "Búsqueda general, películas y series de todos los servidores, y gestión de servidores"}))
    if sec["id"] == "privado":  # carpetas Fotos, Vídeos y Música (Fotos.xml, Videos.xml y Musica.xml de la carpeta Código)
        hechos = {str(s.get("file", "")) for s in sec.get("submenus", [])}
        for nombre, archivo, plot in (("Fotos", "Fotos.xml", "Fotos alojadas en Google Drive o Mega"),
                                      ("Vídeos", "Videos.xml", "Vídeos alojados en Google Drive o Mega"),
                                      ("Música", "Musica.xml", "Música alojada en Google Drive o Mega")):
            if archivo not in hechos:
                extras.append((nombre, url_for(action="submenu", file=archivo), {"plot": plot}))
        extras.append(("[B]Ajustes del PIN[/B]" if utils.get_setting("pin_privado") else "[B]Poner un PIN a esta sección[/B]",
                       url_for(action="open_settings"),
                       {"plot": "Abre los ajustes del addon, categoría Privado, para poner o cambiar el PIN."}))
    idx = catalog.find_category(catalog.load_root(), sec["catalog"])
    if idx < 0:
        if not extras:
            utils.notify("Sección sin contenido todavía")
        for name, url, entry in extras:
            add_folder(name, url, entry)
        xbmcplugin.endOfDirectory(HANDLE)
        return
    list_folder(str(idx), extras)


def list_folder(path_str, extras=()):
    for name, url, entry in extras:
        add_folder(name, url, entry)
    path = [int(p) for p in path_str.split(".") if p != ""]
    node = catalog.get_node(catalog.load_root(), path)
    for idx, cat in enumerate(node.get("categories", [])):
        add_folder(cat.get("name", "Sin nombre"), url_for(action="folder", path=".".join(map(str, path + [idx]))), cat)
    entries = []
    if node.get("m3u"):
        try:
            entries += media.parse_m3u(catalog.fetch_text(node["m3u"]))
        except Exception as exc:
            utils.log("Error cargando M3U: {}".format(exc), error=True)
            utils.notify("No se pudo cargar la lista M3U", error=True)
    entries += node.get("items", [])
    entries = [e for e in entries if (e.get("title") or e.get("name") or "").strip().lower() not in HIDDEN_TITLES]
    kinds = set()
    for entry in entries:
        kinds.add(media.item_kind(entry)[0])
        add_media(entry)
    content = {"video": "videos", "audio": "songs", "image": "images"}.get(next(iter(kinds)) if len(kinds) == 1 else "", "files")
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE)


# ---------- submenú TDT (definido en TDT.xml) ----------
def _tdt_entries(tdt):
    """Canales de la lista en línea; si falla, los canales escritos en TDT.xml."""
    entries = []
    for url in tdt.get("sources", []):
        try:
            entries = media.parse_m3u(catalog.fetch_text(url))
        except Exception as exc:
            utils.log("Lista '{}' no disponible: {}".format(url, exc))
            entries = []
        if entries:
            break
    if not entries:
        entries = list(tdt.get("channels", []))
    excluded = {media.norm(x) for x in tdt.get("exclude", [])}
    return [e for e in entries if media.norm(e.get("group") or "Otros") not in excluded]


def _parse_code_file(file, use_cache=True):
    """Devuelve ('tdt', datos) o ('lista', datos) según el tipo de archivo."""
    text = catalog.load_code_text(file)
    try:
        tag = menu.root_tag(text)
        if tag == "tdt":
            return "tdt", menu.parse_tdt(text)
        if tag == "tree":
            return "tree", menu.parse_tree(text)
        data = menu.parse_list(text)
        if use_cache:
            try:
                data = probe.apply_cache(data, probe.load_cache(utils.profile_dir()))
            except Exception as exc:
                utils.log("Caché de pruebas no disponible: {}".format(exc))
        return "lista", data
    except Exception as exc:
        utils.log("'{}' inválido: {}".format(file, exc), error=True)
        utils.notify("Error en {}: {}".format(file, exc), error=True)
        return "lista", {"groups": [], "autotest": False}


def list_servidores():
    """Carpeta 'Servidores': agrupa las entradas de multimedia."""
    for kind in multimedia_bridge.MENU_ORDER:
        add_folder(multimedia_bridge.SHORT[kind], url_for(action="submenu", file="multimedia:" + kind),
                   {"plot": multimedia_bridge.KINDS[kind][1]})
    xbmcplugin.setContent(HANDLE, "files")
    xbmcplugin.endOfDirectory(HANDLE)


def open_submenu(file):
    if file == "multimedia:menu":
        list_servidores()
        return
    if file.startswith("multimedia:"):
        multimedia_bridge.run([BASE, str(HANDLE)], kind=file.split(":", 1)[1] or "main")
        return
    kind, data = _parse_code_file(file)
    if kind == "tdt":
        list_tdt(file, data)
    elif kind == "tree":
        list_tree(file, "", data)
    else:
        list_lista(file, data)


def list_tdt(file, tdt):
    entries = _tdt_entries(tdt)
    if not entries:
        utils.notify("No se pudo cargar la lista de canales", error=True)
    counts = {}
    for entry in entries:
        group = entry.get("group") or "Otros"
        counts[group] = counts.get(group, 0) + 1
    for group in sorted(counts, key=media.group_sort_key):
        add_folder("{} ({})".format(group, counts[group]), url_for(action="tdtgroup", file=file, group=group))
    xbmcplugin.setContent(HANDLE, "files")
    xbmcplugin.endOfDirectory(HANDLE)


def list_tdt_group(file, group):
    xbmcplugin.setContent(HANDLE, "videos")
    kind, tdt = _parse_code_file(file)
    for entry in (_tdt_entries(tdt) if kind == "tdt" else []):
        if (entry.get("group") or "Otros") == group:
            add_media(entry)
    xbmcplugin.endOfDirectory(HANDLE)


# ---------- submenús genéricos (<lista>, p. ej. Prueba.xml) ----------
def _add_auto_option(file, data):
    if data.get("autotest"):
        add_folder("[ Probar todos automáticamente ]", url_for(action="auto_test", file=file))


def list_lista(file, data):
    groups = data["groups"]
    _add_auto_option(file, data)
    if len(groups) == 1:
        for entry in groups[0]["items"]:
            add_media(entry)
        xbmcplugin.setContent(HANDLE, "videos")
    else:
        for grp in groups:
            add_folder("{} ({})".format(grp["name"], len(grp["items"])),
                       url_for(action="listgroup", file=file, group=grp["name"]))
        xbmcplugin.setContent(HANDLE, "files")
    xbmcplugin.endOfDirectory(HANDLE)


def list_lista_group(file, group):
    kind, data = _parse_code_file(file)
    items = []
    if kind == "lista":
        items = next((g["items"] for g in data["groups"] if g["name"] == group), [])
    for entry in items:
        add_media(entry)
    xbmcplugin.setContent(HANDLE, "videos")
    xbmcplugin.endOfDirectory(HANDLE)


# ---------- árboles (<tree>, p. ej. Series.xml): series > temporadas > episodios ----------
_CONTENT = {"tvshow": "tvshows", "season": "seasons", "episode": "episodes"}


def list_tree(file, path_str, root=None, carried=None):
    if root is None:
        kind, root = _parse_code_file(file)
        if kind != "tree":
            root = {"folders": [], "items": []}
    path = [int(p) for p in path_str.split(".") if p != ""]
    node = root
    carried = carried or {}
    inherit = {"fanart": carried.get("fanart") or root.get("fanart", "")}
    if carried.get("tvshow"):
        inherit["tvshowtitle"] = carried["tvshow"]
    for idx in path:
        folders = node.get("folders", [])
        if idx < 0 or idx >= len(folders):
            node = {"folders": [], "items": []}
            break
        node = folders[idx]
        if node.get("fanart"):
            inherit["fanart"] = node["fanart"]
        if node.get("mediatype") == "tvshow":
            inherit["tvshowtitle"] = node.get("name", "")
        if node.get("season"):
            inherit["season"] = node["season"]

    def with_inherited(entry):
        entry = dict(entry)
        for key, value in inherit.items():
            if value and not entry.get(key):
                entry[key] = value
        return entry

    _add_controls(node.get("items", []), url_for(action="tree", file=file, path=path_str))
    for idx, folder in enumerate(node.get("folders", [])):
        if folder.get("drive_folder") or folder.get("mega_folder"):  # carpeta de Drive/Mega: se lee al abrirla
            if folder.get("drive_folder"):
                add_folder(folder.get("name", "Sin nombre"), url_for(action="cloud", kind="drive", ref=folder["drive_folder"]), with_inherited(folder))
            else:
                add_folder(folder.get("name", "Sin nombre"), url_for(action="cloud", kind="mega", ref=folder["mega_folder"]), with_inherited(folder))
            continue
        target = folder.get("file")
        carry = {k: v for k, v in (("fanart", inherit.get("fanart") if not folder.get("fanart") else folder["fanart"]),
                                   ("tvshow", inherit.get("tvshowtitle") or (folder.get("name") if folder.get("mediatype") == "tvshow" else "")))
                 if v} if (target or carried) else {}
        if target and not folder.get("folders") and not folder.get("items"):
            url = url_for(action="tree", file=target, path="", **carry)  # el contenido de esta carpeta está en otro archivo
        else:
            url = url_for(action="tree", file=file, path=".".join(map(str, path + [idx])), **carry)
        add_folder(folder.get("name", "Sin nombre"), url, with_inherited(folder))
    for entry in node.get("items", []):
        add_media(with_inherited(entry))
    if not node.get("folders") and not node.get("items"):
        nombre = node.get("name") or file
        desconocidas = sorted(set(node.get("unknown") or []))
        atributos = sorted(k for k in node if k not in ("folders", "items", "unknown", "name") and node[k])
        msg = ("Carpeta: {}\nArchivo: {} ({})\nContiene: 0 carpetas y 0 episodios\n"
               "Etiquetas que no reconozco: {}\nAtributos de la carpeta: {}").format(
            nombre, file, catalog.SOURCES.get(file, "origen desconocido"),
            ", ".join(desconocidas) or "ninguna", ", ".join(atributos) or "ninguno")
        utils.log(msg.replace("\n", " | "), error=True)
        xbmcgui.Dialog().ok("multimedia: carpeta vacía", msg)
    sin_enlace = sum(1 for e in node.get("items", []) if media.item_kind(e)[0] == "nolink")
    utils.log("{} ruta '{}': {} carpetas, {} elementos ({} sin enlace), proxy Drive: {}".format(
        file, path_str, len(node.get("folders", [])), len(node.get("items", [])), sin_enlace,
        "sí" if utils.drive_proxy_base() else "no"))
    if node.get("items"):
        if all(_is_photo_entry(e) for e in node["items"]):
            content = "images"  # carpeta solo de fotos: Kodi la muestra como galería y permite presentación
        elif all(_is_audio_entry(e) for e in node["items"]):
            content = "songs"
        else:
            content = "episodes" if any(e.get("episode") for e in node["items"]) else "videos"
    elif node.get("folders"):
        content = _CONTENT.get(node["folders"][0].get("mediatype", ""), "files")
    else:
        content = "files"
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.addSortMethod(HANDLE, xbmcplugin.SORT_METHOD_UNSORTED)
    xbmcplugin.endOfDirectory(HANDLE)


def list_cloud(kind, ref, sub=""):
    """Lista una carpeta de Google Drive o de Mega: subcarpetas, fotos, vídeos y música."""
    folders, entries = [], []
    try:
        if kind == "drive":
            for it in cloudfolders.drive_list(ref, utils.get_setting("drive_api_key")):
                if it["folder"]:
                    folders.append((it["name"], url_for(action="cloud", kind="drive", ref=it["id"])))
                    continue
                k = cloudfolders.kind_of(it["name"], it["mime"])
                if k:
                    entries.append({"title": it["name"], "drive": it["id"], "type": k})
        else:
            from . import mega
            handle, key, nodes = mega.list_folder(ref, sub or None)
            base = "https://mega.nz/folder/{}#{}".format(handle, key)
            for n in nodes:
                if n["folder"]:
                    folders.append((n["name"], url_for(action="cloud", kind="mega", ref=ref, sub=n["id"])))
                    continue
                k = cloudfolders.kind_of(n["name"])
                if k:
                    entries.append({"title": n["name"], "url": "{}/file/{}".format(base, n["id"]), "type": k})
    except ImportError:
        utils.notify("Falta el addon script.module.pycryptodome (necesario para Mega)", error=True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    except (ValueError, RuntimeError) as exc:
        utils.log("Carpeta {}: {}".format(kind, exc), error=True)
        if COLLECT is None:
            xbmcgui.Dialog().ok("multimedia", str(exc))
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    except Exception as exc:
        utils.log("Carpeta {}: {}".format(kind, exc), error=True)
        utils.notify("No se pudo leer la carpeta: {}".format(exc)[:120], error=True)
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
        return
    _add_controls(entries, url_for(action="cloud", kind=kind, ref=ref, sub=sub) if sub else url_for(action="cloud", kind=kind, ref=ref))
    for name, url in folders:
        add_folder(name, url, {})
    for entry in entries:
        add_media(entry)
    if SLIDE or (entries and all(e["type"] == "image" for e in entries)):
        content = "images"
    elif entries and all(e["type"] == "audio" for e in entries):
        content = "songs"
    else:
        content = "videos" if entries else "files"
    xbmcplugin.setContent(HANDLE, content)
    xbmcplugin.endOfDirectory(HANDLE)


def no_link(title=""):
    utils.log("'{}': sin enlace (drive, mega, terabox, vidoza, gamovideo, url... vacíos o no reconocidos)".format(title))
    utils.notify("Este vídeo todavía no tiene enlace")
    xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())


def play_sources(src_json, title=""):
    """Reproduce un vídeo con varios servidores: si hay más de uno, pregunta cuál usar."""
    try:
        pairs = json.loads(src_json)
    except ValueError:
        pairs = []
    if not pairs:
        no_link(title)
        return
    idx = 0
    if len(pairs) > 1:
        idx = xbmcgui.Dialog().select("Elige servidor", [name for name, _ in pairs])
        if idx < 0:
            xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
            return
    name, link = pairs[idx]
    utils.log("play '{}' servidor={} destino={}".format(title, name, utils.safe_url(link)))
    try:
        url, kind = hosters.resolve(link)
    except hosters.ResolveError as exc:
        utils.log("'{}' ({}): {}".format(title, name, exc), error=True)
        utils.notify("{}: {}".format(name, exc)[:120], error=True)
        xbmcplugin.setResolvedUrl(HANDLE, False, xbmcgui.ListItem())
        return
    player.resolve(HANDLE, url, title, kind)


def start_auto_test(file):
    """Lanza la prueba en segundo plano (puede durar minutos) y deja la lista como estaba."""
    xbmc.executebuiltin("RunPlugin({})".format(url_for(action="auto_run", file=file)))
    xbmcplugin.endOfDirectory(HANDLE, succeeded=False)


def run(argv, menu_url=None):
    global HANDLE, BASE
    BASE, HANDLE = argv[0], int(argv[1])
    if menu_url:
        catalog.MENU_URL = menu_url
    if len(argv) > 2 and multimedia_bridge.is_multimedia_query(argv[2]):  # URL generada por multimedia
        multimedia_bridge.run(argv, argv[2])
        return
    params = dict(parse_qsl(argv[2][1:]))
    global SLIDE
    SLIDE = bool(params.get("slide"))
    action = params.get("action")
    if action == "section":
        open_section(params.get("id", ""))
    elif action == "submenu":
        open_submenu(params.get("file", ""))
    elif action == "auto_test":
        start_auto_test(params.get("file", ""))
    elif action == "auto_run":
        from . import autotest
        autotest.run(params.get("file", ""))
    elif action == "tree":
        list_tree(params.get("file", ""), params.get("path", ""),
                  carried={"fanart": params.get("fanart", ""), "tvshow": params.get("tvshow", "")})
    elif action == "slideshow":
        start_slideshow(params.get("target", ""), params.get("mode", ""))
    elif action == "playall":
        start_playall(params.get("target", ""), params.get("shuffle", ""))
    elif action == "playall_run":
        run_playall(params.get("target", ""), params.get("shuffle", ""))
    elif action == "cloud":
        list_cloud(params.get("kind", ""), params.get("ref", ""), params.get("sub", ""))
    elif action == "open_settings":
        xbmc.executebuiltin("Addon.OpenSettings(plugin.video.multimedia)")
        xbmcplugin.endOfDirectory(HANDLE, succeeded=False)
    elif action == "photo_error":
        photo_error(params.get("msg", ""))
    elif action == "nolink":
        no_link(params.get("title", ""))
    elif action == "play_src":
        play_sources(params.get("src", ""), params.get("title", ""))
    elif action == "listgroup":
        list_lista_group(params.get("file", ""), params.get("group", ""))
    elif action == "tdtgroup":
        list_tdt_group(params.get("file", ""), params.get("group", ""))
    elif action == "folder":
        list_folder(params.get("path", ""))
    elif action == "favs":
        favorites.list_folders(HANDLE)
    elif action == "favfolder":
        favorites.list_items(HANDLE, params.get("name", ""))
    elif action == "fav_new":
        favorites.new_folder()
    elif action == "fav_add":
        favorites.add(params)
    elif action == "fav_rename":
        favorites.rename_folder(params.get("name", ""))
    elif action == "fav_delete":
        favorites.delete_folder(params.get("name", ""))
    elif action == "fav_remove":
        favorites.remove_item(params.get("name", ""), params.get("index", ""))
    elif action == "fav_move":
        favorites.move_item(params.get("name", ""), params.get("index", ""))
    elif action == "play":
        utils.log("play '{}' kind={} destino={}".format(params.get("title", ""), params.get("kind", "video"),
                                                       utils.safe_url(params.get("url", ""))))
        if not params.get("url"):
            utils.log("play '{}': llegó sin dirección".format(params.get("title", "")), error=True)
            no_link(params.get("title", ""))
            return
        player.resolve(HANDLE, params["url"], params.get("title", ""), params.get("kind", "video"))
    else:
        list_root()
