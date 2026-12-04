# -*- coding: utf-8 -*-
import os, re, hashlib
from urllib.parse import quote
import xbmc, xbmcgui, xbmcplugin
from . import common as C
from . import net
from . import scraper

ENGINES = [('Elementum', 'plugin.video.elementum'), ('Torrest', 'plugin.video.torrest'),
           ('Quasar', 'plugin.video.quasar'), ('Pulsar', 'plugin.video.pulsar')]


def _has(a):
    return xbmc.getCondVisibility('System.HasAddon("%s")' % a)


def engine():
    sel = C.setting('torrent_engine', 'Automático')
    for name, aid in ENGINES:
        if (sel == name or sel == 'Automático') and _has(aid):
            return aid
    return None


def _done(handle):
    try:
        xbmcplugin.setResolvedUrl(handle, False, xbmcgui.ListItem())
    except Exception:
        pass


def play_direct(handle, url, referer=None):
    low = url.lower().split('?')[0]
    li = xbmcgui.ListItem(path=url)
    if '|' not in url:
        h = 'User-Agent=%s' % quote(net.UA)
        if referer:
            h += '&Referer=%s' % quote(referer)
        li.setPath(url + '|' + h)
    if low.endswith('.mpd') and _has('inputstream.adaptive'):
        li.setProperty('inputstream', 'inputstream.adaptive')
        li.setProperty('inputstream.adaptive.manifest_type', 'mpd')
    xbmcplugin.setResolvedUrl(handle, True, li)


def play_torrent(handle, url, kind, ch):
    eng = engine()
    if not eng:
        _done(handle)
        xbmcgui.Dialog().ok(C.NAME, 'Para reproducir torrents necesitas instalar Elementum, Torrest o Quasar '
                                    '(o elegir el motor en Ajustes > Torrents).')
        return
    q = lambda s: quote(s, safe='')
    target, mode = url, kind
    if kind == 'torrent':  # se descarga con el proxy del canal y se pasa como fichero local
        data, _ = net.fetch(url, ch, binary=True)
        if data:
            f = os.path.join(C.TMP_DIR, hashlib.md5(url.encode()).hexdigest() + '.torrent')
            try:
                with open(f, 'wb') as fh:
                    fh.write(data)
                target, mode = f, 'path'
            except Exception:
                pass
    if eng == 'plugin.video.torrest':
        p = {'magnet': 'play_magnet?magnet=', 'torrent': 'play_url?url=', 'path': 'play_path?path='}[mode]
        pl = 'plugin://plugin.video.torrest/' + p + q(target)
    else:
        pl = 'plugin://%s/play?uri=%s' % (eng, q(target))
    _done(handle)
    xbmc.executebuiltin('PlayMedia(%s)' % pl)


def _youtube(url):
    m = re.search(r'(?:v=|youtu\.be/|/embed/)([A-Za-z0-9_-]{11})', url)
    return m.group(1) if m else None


def _try_resolve(url):
    ru = scraper._ru()
    if not ru:
        return None
    try:
        r = ru.resolve(url)
        return r if r else None
    except Exception as e:
        C.log('resolveurl %s: %s' % (url, e))
        return None


def play_page(handle, url, ch, depth=0):
    """Resuelve una URL de servidor/embed: youtube -> resolveurl -> buscar medios dentro de la página."""
    yt = _youtube(url)
    if yt and _has('plugin.video.youtube'):
        xbmcplugin.setResolvedUrl(handle, True, xbmcgui.ListItem(
            path='plugin://plugin.video.youtube/play/?video_id=%s' % yt))
        return True
    r = _try_resolve(url)
    if r:
        play_direct(handle, r, url)
        return True
    if depth >= 2:
        return False
    html, final = net.fetch(url, ch, referer=url)
    if not html:
        return False
    page = scraper.parse(html, final or url)
    opts = [x for x in page['play'] if x['kind'] in ('direct', 'magnet', 'torrent', 'host', 'embed')]
    if not opts:
        return False
    if len(opts) > 1:
        i = xbmcgui.Dialog().select('Elige una fuente', [o['label'] for o in opts])
        if i < 0:
            _done(handle)
            return True
        opts = [opts[i]]
    return play(handle, opts[0]['url'], opts[0]['kind'], ch, depth + 1)


def play(handle, url, kind, ch, depth=0):
    if kind in ('magnet', 'torrent'):
        play_torrent(handle, url, kind, ch)
        return True
    if kind == 'direct':
        play_direct(handle, url, ch.get('url') if ch else None)
        return True
    return play_page(handle, url, ch, depth)
