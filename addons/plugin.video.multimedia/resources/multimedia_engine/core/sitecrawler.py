# -*- coding: utf-8 -*-
"""
Canal genérico para "Agregar nuevo servidor por URL".

Cada servidor creado desde Gestionar servidores genera un pequeño <id>.py que solo instancia Site(id, url) y
expone sus acciones. Toda la lógica vive aquí, así que mejorarla aquí mejora todos los servidores añadidos.

Mantenimiento (si una web deja de funcionar):
  - Cambiar dominio:  Acciones > Informar nuevo dominio
  - Proxies:          Acciones > Configurar proxies a usar (se guardan en ese servidor y se reutilizan)
  - Ajuste fino:      en el <id>.json (carpeta user_channels) se pueden poner, dentro de "site":
        "item_regex":  regex con grupos nombrados (?P<url>) (?P<title>) y opcional (?P<thumb>) para los listados
        "next_regex":  regex con un grupo para la página siguiente
        "video_regex": regex con un grupo para enlaces de vídeo propios de esa web
        "search_url":  plantilla de búsqueda con {q}, p.e. https://web.com/?s={q}
"""

import re, json, os

from platformcode import logger, config, platformtools
from core.item import Item
from core import httptools, scrapertools, servertools, sitehtml


# ~ (dentro de una clase Python deformaría config.__addon_name, por eso se lee aquí)
ADDON = getattr(config, '__addon_name', 'Servidores')


def _addon_json(cid):
    for d in (config.get_user_channels_path(), os.path.join(config.get_runtime_path(), 'channels')):
        p = os.path.join(d, cid + '.json')
        if os.path.exists(p):
            try:
                with open(p, 'rb') as f: return json.loads(f.read().decode('utf-8-sig'))
            except Exception: pass
    return {}


class Site(object):
    def __init__(self, cid, host):
        self.cid = cid
        self.start = host
        dom = config.get_setting('dominio', cid, default='')
        if dom: self.start = dom
        if not self.start.endswith('/') and self.start.count('/') <= 2: self.start += '/'
        p = sitehtml.urlparse(self.start)
        self.host = p.scheme + '://' + p.netloc + '/'
        self.cfg = _addon_json(cid).get('site', {}) or {}
        self.last = {}

    # ------------------------------------------------------------------ descarga (con proxies del canal)
    def _fetch(self, url, post, headers, proxied):
        if proxied: resp = httptools.downloadpage_proxy(self.cid, url, post=post, headers=headers)
        else: resp = httptools.downloadpage(url, post=post, headers=headers, use_proxy={}, raise_weberror=False)  # use_proxy={} = directo (sin proxies automáticos)

        data = resp.data
        if not isinstance(data, str):
            try: data = data.decode('utf-8', 'ignore')
            except Exception: data = str(data)

        code = getattr(resp, 'code', None)
        ok = bool(data) and getattr(resp, 'sucess', True) and not (isinstance(code, int) and code >= 400)
        if '<title>Just a moment...</title>' in data or '<title>Attention Required! | Cloudflare</title>' in data: ok = False
        return data, code, str(getattr(resp, 'error', '') or ''), ok

    def get(self, url, post=None, headers=None):
        """Primero directo (así las URLs de vídeo quedan ligadas a TU IP). Si falla y hay proxies guardados, se usan."""
        tiene_proxies = bool(config.get_setting('proxies', self.cid, default='')) and url.startswith(self.host)
        self.last = {'url': url, 'proxy': False, 'proxy_ip': '', 'code': None, 'error': ''}
        data = ''

        try:
            data, code, err, ok = self._fetch(url, post, headers, False)
            self.last.update(code=code, error=err)

            if not ok and tiene_proxies:
                data, code, err, ok = self._fetch(url, post, headers, True)
                self.last.update(code=code, error=err, proxy=True, proxy_ip=getattr(httptools, 'LAST_PROXY', '') or '')
        except Exception as e:
            logger.error('%s: %s' % (self.cid, e))
            self.last['error'] = str(e)
            return ''

        if '<title>Just a moment...</title>' in data or '<title>Attention Required! | Cloudflare</title>' in data:
            platformtools.dialog_notification(ADDON, '[COLOR red][B]CloudFlare[COLOR orangered] Protection[/B][/COLOR] - prueba con proxies')
            return ''

        return data

    def media_url(self, u, referer, proxy=''):
        """URL reproducible. Si la página se obtuvo por proxy, el vídeo se sirve por el relé local con ese mismo proxy."""
        ua = httptools.get_user_agent()

        if proxy and not re.search(r'\.(?:m3u8|mpd)(?:\?|$)', u, re.I):
            try:
                import xbmcgui
                port = xbmcgui.Window(10000).getProperty('multimedia.relay_proxy_port')
            except Exception: port = ''

            if port:
                from core import sitehtml as _h
                return 'http://127.0.0.1:%s/relay?u=%s&p=%s&r=%s&ua=%s' % (port, _h.quote_plus(u), _h.quote_plus(proxy), _h.quote_plus(referer), _h.quote_plus(ua))

            logger.info('Relé de proxy no disponible (reinicia Kodi una vez tras actualizar): se reproduce directo')

        return u + '|' + 'Referer=' + sitehtml.quote_plus(referer) + '&User-Agent=' + sitehtml.quote_plus(ua)

    # ------------------------------------------------------------------ menús
    def mainlist(self, item):
        logger.info()
        itemlist = []

        itemlist.append(item.clone(action='acciones', title='[B]Acciones[/B] [COLOR plum](si no hay resultados)[/COLOR]', text_color='goldenrod'))
        itemlist.append(item.clone(action='search', title='Buscar ...', search_type='all', text_color='yellow'))
        itemlist.append(item.clone(action='list_all', title='Página principal', url=self.start, text_color='deepskyblue'))

        data = self.get(self.start)
        if not data: return itemlist

        root = sitehtml.parse(data)
        menu = sitehtml.find_menu(root, self.start)

        for t, u, ch in menu:
            itemlist.append(self._menu_item(item, t, u, ch))

        if not menu:
            d = sitehtml.describe(data, self.start)
            itemlist.append(item.clone(action='diagnostico', title='[COLOR orange]No se detectó un menú[/COLOR] (la web devolvió %d bytes, %d enlaces) - pulsa para diagnóstico' % (d['bytes'], d['links']), folder=False))

        return itemlist

    def _menu_item(self, item, title, url, children):
        if children:
            return item.clone(action='submenu', title=title, url=url, children=json.dumps(children), text_color='tan')
        return item.clone(action='list_all', title=title, url=url, children='', text_color='white')

    def submenu(self, item):
        logger.info()
        itemlist = []

        try: children = json.loads(item.children) if item.children else []
        except Exception: children = []

        if item.url and item.url.rstrip('/') != self.host.rstrip('/'):
            itemlist.append(item.clone(action='list_all', title='[B]Ver todo: %s[/B]' % item.title, children='', text_color='deepskyblue'))

        for t, u, ch in children:
            itemlist.append(self._menu_item(item, t, u, ch))

        return itemlist

    # ------------------------------------------------------------------ listados
    def list_all(self, item):
        logger.info()
        itemlist = []

        url = item.url or self.start
        data = self.get(url)

        if not data:
            platformtools.dialog_notification(ADDON, '[COLOR red]No se pudo abrir la página[/COLOR]')
            return itemlist

        cards = self._cards(data, url)

        if cards:
            for c in cards:
                itemlist.append(item.clone(action=self._card_action(c['url']), title=c['title'], url=c['url'], thumbnail=c['thumb'],
                                           children='', contentType='movie', contentTitle=c['title'],
                                           folder=(self._card_action(c['url']) != 'findvideos')))

            nxt = self._next(data, url)
            if nxt: itemlist.append(item.clone(action='list_all', title='Siguientes ...', url=nxt, children='', text_color='coral'))

            return itemlist

        # sin listado: ¿es una página con vídeo?
        enlaces = self._links(data, url, deep=True, px=self.last.get('proxy_ip', ''))
        if enlaces: return enlaces

        platformtools.dialog_notification(ADDON, '[COLOR orange]No se encontró contenido en esta página[/COLOR]')
        return itemlist

    def _cards(self, data, url):
        cards = []

        rx = self.cfg.get('item_regex')
        if rx:
            try:
                for m in re.finditer(rx, data, re.DOTALL):
                    g = m.groupdict()
                    u = sitehtml._clean_url(g.get('url', ''), url)
                    t = sitehtml.unescape(re.sub(r'<.*?>', '', g.get('title', ''))).strip()
                    if u and t: cards.append({'title': t, 'url': u, 'thumb': sitehtml._clean_url(g.get('thumb', ''), url)})
            except Exception as e: logger.error('item_regex: %s' % e)

        if not cards:
            root = sitehtml.parse(data)
            menu = sitehtml.find_menu(root, self.start)
            cards = sitehtml.find_cards(root, url, exclude_urls=sitehtml.flatten_menu(menu))

        return cards

    def _next(self, data, url):
        rx = self.cfg.get('next_regex')
        if rx:
            try:
                m = re.search(rx, data, re.DOTALL)
                if m: return sitehtml._clean_url(m.group(1), url)
            except Exception as e: logger.error('next_regex: %s' % e)

        return sitehtml.find_next(sitehtml.parse(data), data, url, url)

    def _card_action(self, url):
        # direcciones que casi seguro son categorías/listados y no un vídeo
        if re.search(r'/(?:category|categoria|categorias|genero|generos|genre|genres|tag|tags|etiqueta|pais|country|year|ano|anio|letra|letter|canal|channel|search|buscar|page|series-?online|peliculas)/?(?:$|\?)', url, re.I): return 'list_all'
        return 'findvideos'

    # ------------------------------------------------------------------ vídeos
    def _links(self, data, url, deep=False, px=''):
        """Items 'play' encontrados en una página (None-safe)."""
        itemlist, vistos = [], set()

        def nuevo(u, server, **kw):
            if u in vistos: return
            vistos.add(u)
            itemlist.append(Item(channel=self.cid, action='play', title='', url=u, server=server, native_play=(server == 'directo'), **kw))

        rx = self.cfg.get('video_regex')
        if rx:
            try:
                for m in re.finditer(rx, data, re.DOTALL):
                    u = sitehtml._clean_url(m.group(1).replace('\\/', '/'), url)
                    if u: nuevo(u, servertools.get_server_from_url(u, disabled_servers=True) or 'directo')
            except Exception as e: logger.error('video_regex: %s' % e)

        # 1) hospedadores que ya conoce el motor (más de 270)
        try:
            for label, u, server in servertools.findvideos(data):
                nuevo(u, server)
        except Exception as e: logger.error(e)

        src = sitehtml.find_sources(data, url)

        # 2) vídeo directo de la propia página
        for u in src['media']:
            nuevo(self.media_url(u, url, px), 'directo', other='directo')

        # 3) torrents
        for u in src['torrents']:
            nuevo(u, 'torrent')

        # 4) iframes: conocidos → servidor; desconocidos → se abren una vez para buscar el vídeo dentro
        for u in src['iframes'][:8]:
            server = servertools.get_server_from_url(u, disabled_servers=True)
            if server:
                nuevo(u, server)
                continue

            if not deep: continue

            sub = self.get(u, headers={'Referer': url})
            if not sub: continue
            px2 = self.last.get('proxy_ip', '')

            try:
                for label, uu, ss in servertools.findvideos(sub): nuevo(uu, ss)
            except Exception: pass

            for uu in sitehtml.find_sources(sub, u)['media']:
                nuevo(self.media_url(uu, u, px2), 'directo', other='directo')

        return itemlist

    def findvideos(self, item):
        logger.info()

        data = self.get(item.url, headers={'Referer': self.host})
        px = self.last.get('proxy_ip', '')
        itemlist = self._links(data, item.url, deep=True, px=px) if data else []

        if not itemlist and data:
            # no hay vídeo: puede ser una serie / lista de episodios → se abre como listado
            if self._cards(data, item.url):
                platformtools.dialog_notification(ADDON, 'Esto es un listado, abriéndolo ...', time=1500)
                platformtools.itemlist_update(item.clone(action='list_all', folder=True), True)
                return None

        if itemlist:
            for it in itemlist:
                it.contentTitle = item.contentTitle or item.title
                it.thumbnail = item.thumbnail
                it.referer = item.url
        else:
            platformtools.dialog_notification(ADDON, '[COLOR red]No se encontró ningún vídeo en esta página[/COLOR]')

        return itemlist

    # ------------------------------------------------------------------ búsqueda
    def search(self, item, texto):
        logger.info()
        try:
            tpl = self.cfg.get('search_url') or config.get_setting('search_tpl', self.cid, default='')

            if not tpl:
                data = self.get(self.start)
                tpl = sitehtml.find_search(sitehtml.parse(data), self.start) if data else ''
                if tpl: config.set_setting('search_tpl', tpl, self.cid)

            if not tpl: tpl = self.host + '?s={q}'

            item.url = tpl.replace('{q}', sitehtml.quote_plus(texto))
            return self.list_all(item)
        except Exception:
            import sys
            for line in sys.exc_info(): logger.error('%s' % line)
            return []

    # ------------------------------------------------------------------ mantenimiento y proxies
    def acciones(self, item):
        logger.info()
        itemlist = []

        itemlist.append(item.clone(action='test_web', title='Test Web del canal [COLOR yellow][B] %s[/B][/COLOR]' % self.start, folder=False, text_color='chartreuse'))

        memo = config.get_setting('dominio', self.cid, default='')
        itemlist.append(item.clone(action='set_domain', title='[B]%s[/B]' % ('Modificar/Eliminar la dirección memorizada' if memo else 'Informar nueva dirección (si la web cambió)'),
                                   folder=False, text_color='darkorange'))

        itemlist.append(item.clone(action='diagnostico', title='[B]Diagnóstico de la web[/B] (guarda un informe para enviar)', folder=False, text_color='gold'))

        itemlist.append(item.clone(action='clear_search', title='Volver a detectar el buscador de la web', folder=False, text_color='lightskyblue'))

        itemlist.append(self.item_proxies(item))

        return itemlist

    def item_proxies(self, item):
        context = []
        if config.get_setting('proxies', self.cid, default=''):
            context.append({'title': '[COLOR red][B]Quitar los proxies del canal[/B][/COLOR]', 'channel': item.channel, 'action': 'quitar_proxies'})

        plot = 'Si la web no abre desde tu operadora/país necesitarás un proxy. Los proxies que encuentres se guardan en este servidor y se usan siempre, sin tener que buscarlos otra vez.'
        actuales = config.get_setting('proxies', self.cid, default='')
        info = '  [COLOR lime](guardados)[/COLOR]' if actuales else ''
        return item.clone(title='[B]Configurar proxies a usar[/B] ...%s' % info, action='configurar_proxies', folder=False, context=context, plot=plot, text_color='red')

    def configurar_proxies(self, item):
        from core import proxytools
        return proxytools.configurar_proxies_canal(self.cid, self.host)

    def quitar_proxies(self, item):
        from modules import submnuctext
        item.from_channel = self.cid
        submnuctext._quitar_proxies(item)
        return True

    def diagnostico(self, item):
        """Descarga la portada y guarda HTML + informe en la carpeta de datos del add-on."""
        data = self.get(self.start)
        info = dict(self.last)
        d = sitehtml.describe(data, self.start) if data else {}

        carpeta = os.path.join(config.get_data_path(), 'diagnostico')
        if not os.path.exists(carpeta): os.makedirs(carpeta)
        f_html = os.path.join(carpeta, '%s.html' % self.cid)
        f_txt = os.path.join(carpeta, '%s.txt' % self.cid)

        try:
            with open(f_html, 'wb') as f: f.write((data or '').encode('utf-8', 'ignore'))
        except Exception: pass

        lineas = ['Servidor: %s' % self.cid, 'Web: %s' % self.start, 'Proxies guardados: %s' % (config.get_setting('proxies', self.cid, default='') or 'ninguno'),
                  'Usó proxy: %s' % info.get('proxy'), 'Código HTTP: %s' % info.get('code'), 'Error: %s' % (info.get('error') or '-')]
        if d:
            lineas += ['Título de la página: %s' % d['title'], 'Tamaño: %d bytes' % d['bytes'], 'Enlaces: %d  Imágenes: %d  Scripts: %d  Iframes: %d' % (d['links'], d['imgs'], d['scripts'], d['iframes']),
                       'Menú detectado: %d entradas  Elementos detectados: %d' % (d['menu'], d['cards']),
                       'Avisos: %s' % (', '.join(d['flags']) or 'ninguno')]
            lineas.append('Primeros 600 caracteres del HTML:')
            lineas.append(re.sub(r'\s+', ' ', data[:600]))
        else:
            lineas.append('La web NO devolvió contenido.')

        txt = '\n'.join(lineas)
        try:
            with open(f_txt, 'wb') as f: f.write(txt.encode('utf-8'))
        except Exception: pass

        platformtools.dialog_textviewer(ADDON + ' - Diagnóstico', txt.replace('\n', '[CR]') + '[CR][CR]Guardado en:[CR]' + carpeta)
        return True

    def test_web(self, item):
        data = self.get(self.start)
        if not data:
            platformtools.dialog_ok(ADDON, 'La web [B]%s[/B] no responde.' % self.start, 'Prueba a configurar proxies o a informar la nueva dirección.')
            return False

        root = sitehtml.parse(data)
        menu = sitehtml.find_menu(root, self.start)
        cards = sitehtml.find_cards(root, self.start, sitehtml.flatten_menu(menu))
        proxies = config.get_setting('proxies', self.cid, default='')

        txt = 'Web: %s[CR]Respuesta: [COLOR lime]OK[/COLOR] (%d caracteres)[CR]Entradas de menú: %d[CR]Elementos en portada: %d[CR]Proxies guardados: %s' % (
              self.start, len(data), len(menu), len(cards), proxies or 'ninguno')
        platformtools.dialog_textviewer(ADDON + ' - Test Web', txt)
        return True

    def set_domain(self, item):
        nuevo = platformtools.dialog_input(config.get_setting('dominio', self.cid, default='') or self.start, 'Dirección de la web (con https://)')
        if nuevo is None: return False
        nuevo = nuevo.strip()
        if nuevo and not nuevo.startswith('http'): nuevo = 'https://' + nuevo
        config.set_setting('dominio', nuevo, self.cid)
        platformtools.dialog_notification(ADDON, 'Dirección guardada' if nuevo else 'Dirección original restaurada')
        return True

    def clear_search(self, item):
        config.set_setting('search_tpl', '', self.cid)
        platformtools.dialog_notification(ADDON, 'Buscador: se detectará de nuevo')
        return True


# ---------------------------------------------------------------------- generador del <id>.py
TEMPLATE = '''# -*- coding: utf-8 -*-
# Servidor creado desde "Agregar nuevo servidor por URL". No hace falta editarlo: la lógica está en core/sitecrawler.py
# (versión de plantilla 2: cualquier acción nueva de Site queda disponible sin regenerar este fichero)

from core import sitecrawler

host = %(host)r

_s = sitecrawler.Site(%(cid)r, host)


def mainlist(item): return _s.mainlist(item)
def search(item, texto): return _s.search(item, texto)


def __getattr__(name):
    if name.startswith('__'): raise AttributeError(name)
    return getattr(_s, name)
'''


def build_files(cid, name, url):
    """Devuelve {fichero: bytes} (.py + .json) para un servidor nuevo."""
    p = sitehtml.urlparse(url)
    host = p.scheme + '://' + p.netloc + '/'
    start = url if url.startswith('http') else host

    py = TEMPLATE % {'host': start, 'cid': cid}
    datos = {
        'id': cid,
        'name': name,
        'thumbnail': '',
        'active': True,
        'searchable': True,
        'search_types': ['all', 'movie', 'tvshow'],
        'categories': ['movie', 'tvshow'],
        'language': ['cast', 'lat', 'vose', 'vo'],
        'clusters': [],
        'notes': 'Servidor añadido por dirección web (%s). Puede requerir el uso de proxies en función del país/operadora desde el que se accede.' % host,
        'site': {'start': start}
    }

    return {cid + '.py': py.encode('utf-8'), cid + '.json': json.dumps(datos, ensure_ascii=False, indent=2).encode('utf-8')}


def upgrade_wrapper(path):
    """Regenera el .py de un servidor creado con una plantilla antigua (conserva su dirección)."""
    try:
        with open(path, 'rb') as f: src = f.read().decode('utf-8-sig')
        if 'sitecrawler' not in src or 'versión de plantilla 2' in src: return
        host = re.search(r"^host = '([^']+)'", src, re.M)
        cid = re.search(r"Site\('([^']+)'", src)
        if not host or not cid: return
        with open(path, 'wb') as f: f.write((TEMPLATE % {'host': host.group(1), 'cid': cid.group(1)}).encode('utf-8'))
        pyc = os.path.join(os.path.dirname(path), '__pycache__')
        logger.info('Servidor actualizado a la plantilla nueva: %s' % path)
    except Exception as e:
        logger.error('upgrade_wrapper: %s' % e)
