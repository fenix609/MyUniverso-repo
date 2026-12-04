# -*- coding: utf-8 -*-
import sys
from urllib.parse import parse_qsl, urlparse, urlencode, quote
import xbmc, xbmcgui, xbmcplugin
from . import common as C
from . import net, scraper, player, maintenance
from . import proxies as PX

HANDLE = int(sys.argv[1]) if len(sys.argv) > 1 else -1
D = xbmcgui.Dialog()
TAG = {'magnet': '[COLOR gold][Magnet][/COLOR] ', 'torrent': '[COLOR gold][Torrent][/COLOR] ',
       'direct': '[COLOR lime][Vídeo][/COLOR] ', 'host': '[COLOR deepskyblue][Servidor][/COLOR] ',
       'embed': '[COLOR deepskyblue][Embed][/COLOR] '}
MODES = [('auto', 'Automático (directo y, si falla, proxy)'), ('always', 'Siempre con proxy'), ('never', 'Nunca proxy')]


def item(label, url, folder=True, thumb='', playable=False, menu=None):
    li = xbmcgui.ListItem(label)
    li.setArt({'thumb': thumb or C.ICON, 'icon': thumb or C.ICON, 'fanart': C.FANART})
    if playable:
        li.setProperty('IsPlayable', 'true')
        li.setInfo('video', {'title': label})
    if menu:
        li.addContextMenuItems(menu)
    xbmcplugin.addDirectoryItem(HANDLE, url, li, folder)


def end(ok=True):
    xbmcplugin.endOfDirectory(HANDLE, succeeded=ok)


def goto(url, replace=False):
    xbmc.executebuiltin('Container.Update(%s%s)' % (url, ',replace' if replace else ''))


# ---------------- menús ----------------
def main_menu():
    C.seed()
    item('Introducir enlace', C.build_url(action='add_link'), folder=False)
    item('Mis canales', C.build_url(action='channels'))
    end()


def channels():
    for ch in C.list_channels():
        cid = ch['id']
        run = lambda a: 'RunPlugin(%s)' % C.build_url(action=a, ch=cid)
        item('[B]%s[/B]  [COLOR gray]%s[/COLOR]' % (ch['name'], C.host_of(ch['url'])),
             C.build_url(action='browse', url=ch['url'], ch=cid),
             menu=[('Actualizar dominios y proxies', run('update_channel')),
                   ('Editar web / dirección', run('edit_channel')),
                   ('Ajustes del canal', run('channel_menu')),
                   ('Eliminar canal', run('delete_channel'))])
    item('[COLOR yellow]+ Añadir canal desde un enlace[/COLOR]', C.build_url(action='add_link'), folder=False)
    item('[COLOR yellow]Proxies y ajustes[/COLOR]', C.build_url(action='proxies_menu'), folder=False)
    end()


def add_link(_p=None):
    u = D.input('Introduce la dirección de la web', type=xbmcgui.INPUT_ALPHANUM)
    u = C.norm_url(u)
    if not u:
        return end(False)
    if D.yesno(C.NAME, '¿Guardar %s como canal?\n(así podrás usar proxies y actualizar dominios)' % C.host_of(u)):
        name = D.input('Nombre del canal', defaultt=C.brand_of(u).capitalize()) or C.brand_of(u).capitalize()
        ch = C.new_channel(u, name)
        goto(C.build_url(action='browse', url=ch['url'], ch=ch['id']))
    else:
        goto(C.build_url(action='browse', url=u))
    end(False)


def browse(p):
    url, cid = p['url'], p.get('ch')
    ch = C.get_channel(cid) if cid else None
    if ch and ch.get('id', '').startswith('pornhub') and not ch.get('adult_confirmed'):
        if not D.yesno(C.NAME, 'Este canal contiene material exclusivo para adultos. ¿Confirmas que tienes 18 años o más y deseas continuar?'):
            end(False)
            return
        ch['adult_confirmed'] = True
        C.save_channel(ch)
    if ch and ch.get('id', '').startswith('pornhub') and urlparse(url).path in ('', '/'):
        pornhub_menu(ch)
        return
    if ch and ch.get('id', '').startswith('dontorrent') and urlparse(url).path in ('', '/'):
        dontorrent_menu(ch)
        return
    html, final = net.fetch(url, ch)
    if html is None:
        end(False)
        if ch:
            if D.yesno(C.NAME, 'No se pudo cargar la página.\n¿Actualizar dominios y proxies?'):
                if maintenance.update_channel(ch):
                    ch = C.get_channel(cid)
                    old, new = urlparse(url), urlparse(ch['url'])
                    nu = url.replace('%s://%s' % (old.scheme, old.netloc), '%s://%s' % (new.scheme, new.netloc), 1)
                    goto(C.build_url(action='browse', url=nu, ch=cid), True)
        else:
            if D.yesno(C.NAME, 'No se pudo cargar la página.\n¿Crear un canal con este enlace y buscar proxies/dominios?'):
                ch = C.new_channel(url)
                if maintenance.update_channel(ch):
                    goto(C.build_url(action='browse', url=ch['url'], ch=ch['id']), True)
        return
    is_root = False
    if ch:
        is_root = C.host_of(url) == C.host_of(ch['url']) and urlparse(url).path in ('', '/')
        if is_root and final and C.host_of(final) != C.host_of(ch['url']):
            maintenance.adopt(ch, final)  # el sitio redirige a un dominio nuevo
    page = scraper.parse(html, final or url)
    xbmcplugin.setContent(HANDLE, 'videos')
    # Ficha genérica: solo muestra datos publicados por la página (OpenGraph/Schema.org/texto).
    meta = page.get('metadata', {})
    if meta.get('title') or meta.get('image'):
        ficha_title = meta.get('title') or page.get('title') or 'Ficha del contenido'
        item('[B]Ficha:[/B] %s' % ficha_title, C.build_url(action='noop'), folder=False,
             thumb=meta.get('image', ''))
    for key, label in [('description', 'Sinopsis'), ('views', 'Visitas'), ('comments_count', 'Comentarios'),
                       ('rating', 'Valoración'), ('date', 'Fecha'), ('duration', 'Duración')]:
        if meta.get(key):
            value = meta[key]
            if key == 'description':
                value = value[:450]
            item('[COLOR gray]%s: %s[/COLOR]' % (label, value), C.build_url(action='noop'), folder=False)
    for comment in meta.get('comments', [])[:8]:
        item('[COLOR silver]Comentario: %s[/COLOR]' % comment[:240], C.build_url(action='noop'), folder=False)
    if is_root:
        if ch.get('id', '').startswith('dontorrent'):
            item('[COLOR orange]>> Cambiar dominio[/COLOR]', C.build_url(action='change_domain', ch=cid), folder=False)
        item('[COLOR orange]>> Si no funciona: actualizar dominios y proxies[/COLOR]',
             C.build_url(action='update_channel', ch=cid), folder=False)
        item('[COLOR orange]>> Ajustes del canal[/COLOR]', C.build_url(action='channel_menu', ch=cid), folder=False)
    if page['search']:
        s = page['search']
        item('[COLOR cyan]Buscar...[/COLOR]', C.build_url(action='search', ch=cid, base=s['action'],
                                                         param=s['param'], extra=urlencode(s['extra'])), folder=False)
    for x in page['play']:
        item(TAG.get(x['kind'], '') + x['label'],
             C.build_url(action='play', url=x['url'], kind=x['kind'], ch=cid), folder=False,
             thumb=x['thumb'], playable=True)
    for x in page['folders']:
        item(x['label'], C.build_url(action='browse', url=x['url'], ch=cid), thumb=x['thumb'])
    if page['next']:
        item('[COLOR yellow]Siguiente página >>[/COLOR]', C.build_url(action='browse', url=page['next'], ch=cid))
    if not (page['play'] or page['folders']):
        C.notify('No se encontró contenido en esta página')
    end()



def site_folder(ch, label, url):
    item(label, C.build_url(action='browse', url=url, ch=ch['id']))


def dontorrent_menu(ch):
    # Rutas de navegación públicas observadas en la web y en el canal de referencia Balandro.
    root = ch['url'].rstrip('/') + '/'
    item('[COLOR orange]>> Si no funciona: actualizar dominios y proxies[/COLOR]',
         C.build_url(action='update_channel', ch=ch['id']), folder=False)
    item('[COLOR orange]>> Cambiar dominio[/COLOR]', C.build_url(action='change_domain', ch=ch['id']), folder=False)
    # Rutas que aparecen en el registro real de navegación de este canal.
    # Evitamos inventar categorías que pueden devolver listados mezclados o vacíos.
    site_folder(ch, 'Últimos', root + 'ultimos')
    site_folder(ch, 'Películas HD', root + 'peliculas/hd')
    end()


def pornhub_menu(ch):
    # Menú de navegación del sitio; el usuario debe confirmar mayoría de edad.
    root = ch['url'].rstrip('/') + '/'
    item('[COLOR orange]>> Ajustes del canal / proxies[/COLOR]', C.build_url(action='channel_menu', ch=ch['id']), folder=False)
    entries = [
        ('Catálogo', 'video/'), ('Últimos', 'video?o=cm'),
        ('Más populares', 'video?o=mv'), ('Más valorados', 'video?o=tr'),
        ('Más candentes', 'video?o=ht'), ('En castellano', 'language/spanish'),
        ('Caseros', 'video?p=homemade&o=tr'), ('Long play', 'video?o=lg'),
        ('Por canal', 'channels?o=rk'), ('Por categoría', 'categories/'),
        ('Por estrella', 'pornstars?o=t')]
    for label, path in entries:
        site_folder(ch, label, root + path)
    item('Buscar vídeo...', C.build_url(action='site_search', ch=ch['id'], base=root + 'video/search', param='search'), folder=False)
    end()


def search(p):
    q = D.input('Buscar')
    if not q:
        return end(False)
    params = dict(parse_qsl(p.get('extra', '')))
    params[p['param']] = q
    base = p['base']
    goto(C.build_url(action='browse', url=base + ('&' if '?' in base else '?') + urlencode(params), ch=p.get('ch')))
    end(False)


def play(p):
    ch = C.get_channel(p['ch']) if p.get('ch') else None
    try:
        ok = player.play(HANDLE, p['url'], p.get('kind', 'embed'), ch)
    except Exception as e:
        C.log('play error %s' % e)
        ok = False
    if not ok:
        player._done(HANDLE)
        C.notify('No se pudo reproducir este enlace')


# ---------------- gestión de canales / proxies ----------------
def pick_channel():
    chs = C.list_channels()
    if not chs:
        C.notify('No hay canales')
        return None
    i = D.select('Elige un canal', [c['name'] for c in chs])
    return chs[i] if i >= 0 else None


def channel_menu(p):
    ch = C.get_channel(p['ch']) if p.get('ch') else pick_channel()
    if not ch:
        return end(False)
    while True:
        opts = ['Actualizar dominios y proxies', 'Modo de proxy: %s' % dict(MODES)[ch.get('proxy_mode', 'auto')],
                'Ver / borrar proxies guardados (%d)' % len(ch.get('proxies', [])), 'Añadir proxy manual (ip:puerto)',
                'Cambiar dirección del canal', 'Renombrar canal', 'Abrir ajustes del add-on']
        i = D.select('Ajustes de %s' % ch['name'], opts)
        if i < 0:
            break
        if i == 0:
            maintenance.update_channel(ch)
        elif i == 1:
            j = D.select('Modo de proxy', [m[1] for m in MODES])
            if j >= 0:
                ch['proxy_mode'] = MODES[j][0]
        elif i == 2:
            lst = ch.get('proxies', [])
            if lst:
                j = D.select('Proxies (elige uno para borrarlo)', [x['p'] for x in lst] + ['[Borrar todos]'])
                if j == len(lst):
                    ch['proxies'] = []
                elif j >= 0:
                    lst.pop(j)
        elif i == 3:
            v = D.input('Proxy en formato ip:puerto')
            if v and ':' in v:
                ch.setdefault('proxies', []).insert(0, {'p': v.strip(), 'fail': 0})
        elif i == 4:
            raw = D.input('Nueva dirección', defaultt=ch['url'])
            v = C.norm_url(raw)
            if v:
                maintenance.adopt(ch, v)
                ch = C.get_channel(ch['id']) or ch
        elif i == 5:
            v = D.input('Nombre', defaultt=ch['name'])
            if v:
                ch['name'] = v
        elif i == 6:
            C.ADDON.openSettings()
        C.save_channel(ch)
    end(False)


def edit_channel(p):
    ch = C.get_channel(p.get('ch')) if p.get('ch') else pick_channel()
    if not ch:
        end(False)
        return
    d = D
    name = d.input('Nombre del canal', defaultt=ch.get('name', ''))
    if name:
        ch['name'] = name.strip()
    raw = d.input('Dirección web', defaultt=ch.get('url', ''))
    if raw:
        url = C.norm_url(raw)
        if not urlparse(url).netloc:
            d.ok(C.NAME, 'La dirección no es válida. Usa http:// o https://')
            end(False)
            return
        maintenance.adopt(ch, url)
    else:
        C.save_channel(ch)
    xbmc.executebuiltin('Container.Refresh')
    end(False)


def proxies_menu(_p=None):
    i = D.select('Proxies y ajustes', ['Ajustes de un canal (proxy, dominios)', 'Buscar proxies para un canal',
                                      'Abrir ajustes del add-on'])
    if i == 0:
        ch = pick_channel()
        if ch:
            channel_menu({'ch': ch['id']})
            return
    elif i == 1:
        ch = pick_channel()
        if ch:
            maintenance.update_channel(ch)
    elif i == 2:
        C.ADDON.openSettings()
    end(False)


def run():
    p = dict(parse_qsl(sys.argv[2][1:])) if len(sys.argv) > 2 else {}
    a = p.get('action')
    C.log('action=%s %s' % (a, p))
    if a == 'noop':
        end(False)
    elif a == 'channels':
        channels()
    elif a == 'add_link':
        add_link()
    elif a == 'browse':
        browse(p)
    elif a == 'search':
        search(p)
    elif a == 'site_search':
        q = D.input('Buscar vídeo')
        if q:
            goto(C.build_url(action='browse', url=p['base'] + '?' + urlencode({p.get('param', 'search'): q, 'o': 'mr'}), ch=p.get('ch')))
        end(False)
    elif a == 'play':
        play(p)
    elif a == 'update_channel':
        ch = C.get_channel(p['ch'])
        if ch:
            maintenance.update_channel(ch, ask_domain=True)
        end(False)
    elif a == 'change_domain':
        ch = C.get_channel(p['ch'])
        if ch and maintenance.choose_domain(ch):
            xbmc.executebuiltin('Container.Refresh')
        end(False)
    elif a == 'channel_menu':
        channel_menu(p)
    elif a == 'edit_channel':
        edit_channel(p)
    elif a == 'delete_channel':
        ch = C.get_channel(p['ch'])
        if ch and D.yesno(C.NAME, '¿Eliminar el canal %s?' % ch['name']):
            C.delete_channel(ch['id'])
            xbmc.executebuiltin('Container.Refresh')
        end(False)
    elif a == 'proxies_menu':
        proxies_menu()
    else:
        main_menu()
