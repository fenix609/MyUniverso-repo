# -*- coding: utf-8 -*-
"""Puente del motor de servidores integrado en Multimedia, en resources/multimedia_engine.

multimedia usa imports absolutos (platformcode, core, modules, channels, servers...), así que
su carpeta se añade a sys.path y se ejecuta su default.py con los mismos sys.argv de Kodi.
Todas las URL que genera multimedia (plugin://plugin.video.multimedia/?<item>) vuelven a
main.py y el router las reenvía aquí.
"""
import os
import sys

ADDON_DIR = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ENGINE_DIR = os.path.join(ADDON_DIR, "resources", "multimedia_engine")

# Entradas que se pueden poner en menú.xml:  <submenu name="..." file="multimedia:movies"/>
KINDS = {
    "manage": ("Servidores · Gestionar", "Activar, desactivar y añadir servidores"),
    "search": ("Servidores · Buscar", "Escribe un título y se busca en todos los servidores de películas y series"),
    "main": ("Servidores", "Todos los servidores: películas, series, buscador, novedades..."),
    "movies": ("Servidores · Películas", "Servidores con películas"),
    "tvshows": ("Servidores · Series", "Servidores con series"),
}


# Orden y nombre corto de las entradas dentro de la carpeta "Servidores"
MENU_ORDER = ("search", "main", "movies", "tvshows")
SHORT = {"search": "Buscar", "main": "Todos los servidores", "movies": "Películas", "tvshows": "Series", "manage": "Gestionar servidores"}


def is_multimedia_query(raw):
    """True si la cadena de parámetros ('?....') la generó multimedia.

    multimedia codifica su Item en base64 y lo pone tal cual tras la '?': ese texto no lleva ningún '='
    (el relleno va escapado como %3D). El formato antiguo llevaba channel=...
    Cualquier otra cosa con '=' es nuestra (action=...) o la añade Kodi al abrir el addon desde
    Vídeos (content_type=video): en esos casos hay que mostrar el menú principal, no lanzar multimedia.
    """
    raw = (raw or "")[1:] if (raw or "").startswith("?") else (raw or "")
    if not raw:
        return False
    if "channel=" in raw:  # formato antiguo de multimedia
        return True
    return "=" not in raw
def _prepare():
    if ENGINE_DIR not in sys.path:
        sys.path.insert(0, ENGINE_DIR)
    lib = os.path.join(ENGINE_DIR, "lib")
    if lib not in sys.path:
        sys.path.append(lib)


def _query_for(kind):
    if kind in (None, "", "main"):
        return ""  # default.py abre mainmenu/mainlist
    from platformcode import config
    if str(config.get_setting("PY3")) == "":  # igual que hace default.py en la primera ejecución
        config.set_setting("PY3", True)
    from core.item import Item
    if kind == "search":  # buscador general: pide el título y busca en todos los canales (películas y series)
        return "?" + Item(channel="search", action="search", search_type="all",
                          title=KINDS[kind][0]).tourl()
    if kind == "manage":  # gestor: activar/desactivar y añadir servidores
        return "?" + Item(channel="manager", action="mainlist", title=KINDS[kind][0]).tourl()
    return "?" + Item(channel="mainmenu", action="channels", extra=kind,
                      title=KINDS[kind][0]).tourl()


def run(argv, query="", kind=None):
    """Ejecuta multimedia. query: '?<item>' ya hecho por multimedia, o kind: main/movies/tvshows."""
    _prepare()
    # sys.argv[0] debe seguir siendo plugin://plugin.video.multimedia/ ANTES de importar multimedia
    # (platformcode.config lo lee al importarse y con él construye todas las URL).
    sys.argv = [argv[0], str(argv[1]), query or ""]
    if not query:
        sys.argv[2] = _query_for(kind)
    path = os.path.join(ENGINE_DIR, "default.py")
    with open(path, "r", encoding="utf-8") as fh:
        code = compile(fh.read(), path, "exec")
    exec(code, {"__name__": "__main__", "__file__": path})  # no runpy: pisaría sys.argv[0]
