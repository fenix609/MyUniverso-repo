# -*- coding: utf-8 -*-
"""Gestor de Servidores (canales): activar/desactivar, añadir nuevos y borrar los añadidos."""

import os, re, io, json, zipfile

import xbmc

from platformcode import config, logger, platformtools
from core import channeltools

from core.item import Item


fanart = os.path.join(config.get_runtime_path(), 'fanart.jpg')

_CATS = ('movie', 'tvshow')


def _builtin_ids():
    d = os.path.join(config.get_runtime_path(), 'channels')
    return set(f[:-5] for f in os.listdir(d) if f.endswith('.json'))


def _user_ids():
    d = config.get_user_channels_path()
    return sorted(f[:-5] for f in os.listdir(d) if f.endswith('.json'))


def mainlist(item):
    logger.info()
    itemlist = []

    item.category = 'Gestionar Servidores'

    todos = _channels()
    activos = len([c for c in todos if c['status'] != -1])

    itemlist.append(item.clone(action='list_servers', title='[B]Activar / Desactivar servidores[/B]  (%d de %d activos)' % (activos, len(todos)),
                               plot='Los desactivados no salen en menús ni en la búsqueda general. Se pueden volver a activar cuando quieras.',
                               thumbnail=config.get_thumb('settings'), fanart=fanart, text_color='yellow'))

    itemlist.append(item.clone(action='add_site', title='[B]Agregar nuevos servidores (por URL de una web)[/B]', folder=False,
                               plot='Escribe la dirección de cualquier web y se crea un servidor nuevo con sus menús, submenús, vídeos y reproducción. Si la web necesita proxies se pueden buscar y quedan guardados en ese servidor.',
                               thumbnail=config.get_thumb('search'), fanart=fanart, text_color='lime'))

    itemlist.append(item.clone(action='add_server', title='[B]Añadir servidor desde archivo (.zip / .py / .json)[/B]',
                               plot='Importa un servidor (ficheros .py y .json, o un .zip) desde tu dispositivo o desde una dirección web.',
                               thumbnail=config.get_thumb('help'), fanart=fanart, text_color='chartreuse'))

    n_user = len(_user_ids())
    itemlist.append(item.clone(action='list_user', title='[B]Servidores añadidos por mí[/B]  (%d)' % n_user,
                               plot='Aquí se pueden borrar del todo los servidores que añadiste.',
                               thumbnail=config.get_thumb('stack'), fanart=fanart, text_color='darksalmon'))

    itemlist.append(item.clone(action='all_on', title='Activar todos', folder=False, thumbnail=config.get_thumb('help'), fanart=fanart, text_color='lime'))
    itemlist.append(item.clone(action='all_off', title='Desactivar todos', folder=False, thumbnail=config.get_thumb('help'), fanart=fanart, text_color='red'))

    return itemlist


def _channels():
    lista = []
    for ch in channeltools.get_channels_list(filtros={}):
        cats = ch.get('categories', [])
        if 'adults' in cats: continue
        if not any(c in cats for c in _CATS): continue
        lista.append(ch)
    return lista


def list_servers(item):
    logger.info()
    itemlist = []

    item.category = 'Activar / Desactivar'

    for ch in _channels():
        off = ch['status'] == -1
        tag = '[COLOR red][B]OFF[/B][/COLOR]' if off else '[COLOR lime][B]ON [/B][/COLOR]'
        tipo = []
        if 'movie' in ch['categories']: tipo.append('películas')
        if 'tvshow' in ch['categories']: tipo.append('series')
        plot = ', '.join(tipo) + ('\nAñadido por el usuario' if ch['id'] in _user_ids() else '')
        itemlist.append(item.clone(action='toggle', canal=ch['id'], nuevo=(0 if off else -1), folder=False,
                                   title='%s  %s' % (tag, ch['name']), plot=plot,
                                   thumbnail=ch['thumbnail'], fanart=fanart,
                                   text_color=('gray' if off else 'white')))

    if not itemlist: platformtools.dialog_notification(config.__addon_name, 'No hay servidores', time=3000)

    return itemlist


def toggle(item):
    config.set_setting('status', item.nuevo, item.canal)
    txt = 'Activado' if item.nuevo != -1 else 'Desactivado'
    platformtools.dialog_notification(config.__addon_name, '%s: %s' % (item.canal, txt), time=1500)
    platformtools.itemlist_refresh()


def _set_all(valor):
    for ch in _channels(): config.set_setting('status', valor, ch['id'])
    platformtools.dialog_notification(config.__addon_name, 'Hecho', time=1500)
    platformtools.itemlist_refresh()


def all_on(item): _set_all(0)


def all_off(item):
    if platformtools.dialog_yesno(config.__addon_name, '¿Desactivar TODOS los servidores?', 'Después activa solo los que quieras.'): _set_all(-1)


# ---------------- añadir ----------------
_ID = re.compile(r'^[A-Za-z0-9_]{2,40}$')


def _install(files):
    """files: {nombre: bytes}. Instala parejas <id>.py + <id>.json válidas. Devuelve (ok, errores)."""
    ok, errs = [], []
    ids = set(n[:-3] for n in files if n.endswith('.py')) & set(n[:-5] for n in files if n.endswith('.json'))

    if not ids: return ok, ['No hay una pareja .py + .json con el mismo nombre']

    dest = config.get_user_channels_path()
    builtin = _builtin_ids()

    for cid in sorted(ids):
        try:
            if not _ID.match(cid): raise Exception('nombre no válido')
            if cid in builtin: raise Exception('ya existe un servidor incluido con ese nombre')

            datos = json.loads(files[cid + '.json'].decode('utf-8-sig'))
            if datos.get('id') != cid: raise Exception('el "id" del .json no coincide con el nombre')
            if not datos.get('name'): raise Exception('falta "name" en el .json')

            src = files[cid + '.py'].decode('utf-8-sig')
            compile(src, cid + '.py', 'exec')
            if 'def mainlist' not in src: raise Exception('el .py no tiene mainlist')

            datos['active'] = True
            for nombre, contenido in ((cid + '.py', src.encode('utf-8')), (cid + '.json', json.dumps(datos, ensure_ascii=False, indent=2).encode('utf-8'))):
                with io.open(os.path.join(dest, nombre), 'wb') as f: f.write(contenido)

            config.set_setting('status', 0, cid)
            ok.append(cid)
        except Exception as e:
            errs.append('%s: %s' % (cid, e))

    return ok, errs


def _files_from_zip(data):
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for info in z.infolist():
            nombre = os.path.basename(info.filename)  # se ignoran carpetas/rutas (evita escribir fuera)
            if info.is_dir() or not nombre.endswith(('.py', '.json')): continue
            if info.file_size > 2 * 1024 * 1024: continue
            files[nombre] = z.read(info)
    return files


def _read_local(path):
    with io.open(path, 'rb') as f: data = f.read()

    if path.lower().endswith('.zip'): return _files_from_zip(data)

    base, ext = os.path.splitext(path)
    otro = base + ('.json' if ext.lower() == '.py' else '.py')
    files = {os.path.basename(path): data}

    if os.path.exists(otro):
        with io.open(otro, 'rb') as f: files[os.path.basename(otro)] = f.read()

    return files


def _download(url):
    import requests
    r = requests.get(url, timeout=20, headers={'User-Agent': 'Mozilla/5.0'})
    r.raise_for_status()
    return r.content


def _read_url(url):
    url = url.strip()
    if url.lower().split('?')[0].endswith('.zip'): return _files_from_zip(_download(url))

    base, ext = os.path.splitext(url)
    if ext.lower() not in ('.py', '.json'): raise Exception('La dirección debe acabar en .zip, .py ó .json')

    files = {}
    for e in ('.py', '.json'):
        files[os.path.basename(base) + e] = _download(base + e)

    return files


def add_server(item):
    logger.info()

    msg = ('[COLOR red][B]Atención:[/B][/COLOR] un servidor es código Python que se ejecuta en tu dispositivo.',
           'Añade solo servidores de fuentes en las que confíes.', '¿Continuar?')
    if not platformtools.dialog_yesno(config.__addon_name + ' - Añadir servidor', msg[0], msg[1], msg[2]): return

    op = platformtools.dialog_select('Añadir servidor desde', ['Un archivo del dispositivo (.zip / .py / .json)', 'Una dirección web (URL)'])
    if op < 0: return

    try:
        if op == 0:
            import xbmcgui
            path = xbmcgui.Dialog().browseSingle(1, 'Elige el .zip, .py ó .json del servidor', 'files', '.zip|.py|.json', False, False, '')
            if not path: return
            files = _read_local(path)
        else:
            url = platformtools.dialog_input('', 'Dirección (.zip, .py ó .json)')
            if not url: return
            files = _read_url(url)

        ok, errs = _install(files)
    except Exception as e:
        logger.error('add_server: %s' % e)
        platformtools.dialog_ok(config.__addon_name, 'No se pudo añadir: %s' % e)
        return

    txt = ''
    if ok: txt += '[COLOR lime]Añadidos:[/COLOR] ' + ', '.join(ok) + '[CR]'
    if errs: txt += '[COLOR red]Con error:[/COLOR][CR]' + '[CR]'.join(errs)

    platformtools.dialog_textviewer(config.__addon_name + ' - Añadir servidor', txt or 'Nada que añadir')

    if ok: platformtools.itemlist_refresh()


# ---------------- borrar los añadidos ----------------
def list_user(item):
    logger.info()
    itemlist = []

    item.category = 'Servidores añadidos'

    for cid in _user_ids():
        con_prox = '  [COLOR lime](proxies guardados)[/COLOR]' if config.get_setting('proxies', cid, default='') else ''
        itemlist.append(item.clone(action='edit_user', canal=cid, folder=False, title='[B]%s[/B]%s' % (cid, con_prox), plot='Pulsa para: probar la web, cambiar dirección, configurar/quitar proxies o borrar.', fanart=fanart, thumbnail=config.get_thumb('settings')))

    if not itemlist: platformtools.dialog_notification(config.__addon_name, 'No has añadido ningún servidor', time=3000)

    return itemlist


def del_user(item):
    if not platformtools.dialog_yesno(config.__addon_name, '¿Borrar definitivamente el servidor [B]%s[/B]?' % item.canal): return

    d = config.get_user_channels_path()
    for e in ('.py', '.json', '.pyc'):
        p = os.path.join(d, item.canal + e)
        if os.path.exists(p):
            try: os.remove(p)
            except Exception: pass

    config.set_setting('status', '', item.canal)
    platformtools.dialog_notification(config.__addon_name, 'Borrado: ' + item.canal, time=2000)
    platformtools.itemlist_refresh()


# ---------------- agregar servidor por URL ----------------
def _slug(txt):
    txt = re.sub(r'^https?://', '', txt.lower()).split('/')[0]
    txt = re.sub(r'^www\.', '', txt)
    txt = re.sub(r'\.[a-z]{2,6}$', '', txt)
    txt = re.sub(r'[^a-z0-9]+', '', txt)
    return txt or 'web'


def add_site(item):
    logger.info()

    url = platformtools.dialog_input('', 'Dirección de la web (p.e. https://ejemplo.com)')
    if not url: return
    url = url.strip()
    if not re.match(r'^https?://', url): url = 'https://' + url

    from core import httptools, sitehtml, sitecrawler

    base = _slug(url)
    cid = base
    n = 1
    existentes = _builtin_ids() | set(_user_ids())
    while cid in existentes:
        n += 1
        cid = '%s%d' % (base, n)

    name = platformtools.dialog_input(base.capitalize(), 'Nombre del servidor')
    if not name: return

    # prueba: ¿abre? ¿se detectan menús y contenido?
    while True:
        try:
            host = sitehtml.urlparse(url)
            host = host.scheme + '://' + host.netloc + '/'
            if config.get_setting('proxies', cid, default=''): data = httptools.downloadpage_proxy(cid, url).data
            else: data = httptools.downloadpage(url).data
        except Exception as e:
            logger.error('add_site: %s' % e)
            data = ''

        if data and '<title>Just a moment...</title>' not in data: break

        op = platformtools.dialog_select('La web no abre desde aquí', ['Buscar proxies y reintentar', 'Crear el servidor igualmente', 'Cancelar'])
        if op == 0:
            from core import proxytools
            proxytools.configurar_proxies_canal(cid, host)
            continue
        if op == 1: data = ''; break
        return

    resumen = ''
    if data:
        root = sitehtml.parse(data)
        menu = sitehtml.find_menu(root, url)
        cards = sitehtml.find_cards(root, url, sitehtml.flatten_menu(menu))
        subs = sum(1 for m in menu if m[2])
        resumen = 'Menús detectados: %d (%d con submenú)[CR]Elementos en portada: %d[CR]' % (len(menu), subs, len(cards))
        if not menu and not cards: resumen += '[COLOR orange]No se detectó contenido; se crea igualmente (se puede ajustar luego).[/COLOR][CR]'

    if not platformtools.dialog_yesno(config.__addon_name + ' - Agregar servidor', '[B]%s[/B]  ->  %s' % (name, url), resumen + '¿Crear el servidor?'): return

    files = sitecrawler.build_files(cid, name.strip(), url)
    ok, errs = _install(files)

    if ok:
        platformtools.dialog_ok(config.__addon_name, 'Servidor [B]%s[/B] creado.' % name, 'Lo verás en Películas / Series y en Servidores añadidos por mí.', 'Si hace falta proxies: entra en el servidor > Acciones > Configurar proxies.')
        platformtools.itemlist_refresh()
    else:
        platformtools.dialog_ok(config.__addon_name, 'No se pudo crear: ' + '; '.join(errs))


def edit_user(item):
    cid = item.canal
    op = platformtools.dialog_select(cid, ['Configurar / buscar proxies', 'Quitar proxies guardados', 'Cambiar dirección de la web', 'Borrar servidor'])
    if op < 0: return

    ruta = os.path.join(config.get_user_channels_path(), cid + '.json')
    try:
        with io.open(ruta, 'rb') as f: datos = json.loads(f.read().decode('utf-8-sig'))
    except Exception: datos = {}
    start = (datos.get('site') or {}).get('start') or ''

    if op == 0:
        from core import proxytools
        proxytools.configurar_proxies_canal(cid, start)
    elif op == 1:
        config.set_setting('proxies', '', cid)
        platformtools.dialog_notification(config.__addon_name, 'Proxies quitados de ' + cid, time=2000)
    elif op == 2:
        nuevo = platformtools.dialog_input(start, 'Nueva dirección')
        if nuevo:
            if not nuevo.startswith('http'): nuevo = 'https://' + nuevo
            config.set_setting('dominio', nuevo, cid)
            platformtools.dialog_notification(config.__addon_name, 'Dirección guardada', time=2000)
    elif op == 3:
        del_user(item)

    platformtools.itemlist_refresh()


# ---------------- proxies guardados por canal (valen para cualquier canal) ----------------
def proxy_channel(item):
    cid = item.canal
    try:
        mod = __import__('channels.' + cid, fromlist=[''])
        host = getattr(mod, 'host', '') or ''
    except Exception:
        host = ''

    actuales = config.get_setting('proxies', cid, default='')
    op = platformtools.dialog_select('Proxies de ' + cid + ('  (guardados)' if actuales else ''),
                                     ['Buscar / configurar proxies', 'Ver los guardados', 'Quitar los guardados'])
    if op < 0: return

    if op == 0:
        from core import proxytools
        proxytools.configurar_proxies_canal(cid, host)
    elif op == 1:
        platformtools.dialog_textviewer(config.__addon_name + ' - ' + cid, actuales.replace(',', '[CR]') if actuales else 'Este canal no tiene proxies guardados.')
    elif op == 2:
        config.set_setting('proxies', '', cid)
        platformtools.dialog_notification(config.__addon_name, 'Proxies quitados de ' + cid, time=2000)

    platformtools.itemlist_refresh()
