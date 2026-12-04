# -*- coding: utf-8 -*-
import re
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor
import xbmcgui
from . import common as C
from . import net
from . import proxies as PX

DON_DOMAIN_PAGE = 'https://dontorrent.bargains/dominios'

def _root(u):
    p = urlparse(u)
    return '%s://%s/' % (p.scheme, p.netloc)


def probe(url, proxy=None, timeout=9):
    brand = C.brand_of(url)
    try:
        r = net.request(url, proxy, timeout)
        t = net.text_of(r)
        if r.status_code < 400 and len(t) > 250 and not net.blocked(t):
            # Para DonTorrent la página de dominios puede ser una página informativa.
            if brand == 'dontorrent' and ('dontorrent' not in t.lower() and 'dominio' not in t.lower()):
                return None
            return _root(r.url)
    except Exception as e:
        C.log('probe %s: %s' % (url, e))
    return None


def official_dontorrent_domain():
    """Lee solo el dominio marcado como actual en la página oficial del sitio."""
    try:
        r = net.request(DON_DOMAIN_PAGE, None, 12)
        if r.status_code >= 400:
            return None
        html = net.text_of(r)
        # La página publica el dominio actual junto a la etiqueta 'Dominio Actual'.
        m = re.search(r'(https?://dontorrent\.[a-z0-9.-]+)[^<]{0,100}Dominio\s+Actual', html, re.I)
        if not m:
            m = re.search(r'(https?://dontorrent\.[a-z0-9.-]+).{0,180}?Dominio\s+Actual', html, re.I | re.S)
        if m:
            return _root(m.group(1))
        # Si la etiqueta está antes del enlace, solo aceptamos el dominio de la URL oficial consultada.
        if 'dontorrent.bargains' in html.lower() and 'dominio actual' in html.lower():
            return 'https://dontorrent.bargains/'
    except Exception as e:
        C.log('dominio oficial DonTorrent: %s' % e)
    return None


def remote_candidates(brand):
    out = []
    u = C.setting('domain_list_url', '')
    if u.startswith('http'):
        try:
            t = net.text_of(net.request(u, None, 12))
            for m in re.findall(r'https?://[^\s\]\[\"\'<>]+', t):
                if brand in m.lower():
                    out.append(_root(m))
        except Exception as e:
            C.log('lista dominios: %s' % e)
    return out


def candidates(ch):
    cur = ch['url']
    brand = C.brand_of(cur)
    lst = [cur] + list(ch.get('alt_domains', [])) + remote_candidates(brand)
    if brand == 'dontorrent':
        official = official_dontorrent_domain()
        if official:
            lst.insert(0, official)
    out, seen = [], set()
    for u in lst:
        u = _root(u)
        if u not in seen:
            seen.add(u)
            out.append(u)
    return out


def adopt(ch, new):
    new = _root(C.norm_url(new))
    old = _root(ch.get('url', ''))
    if not new:
        return False
    if C.host_of(new) != C.host_of(old):
        alt = ch.setdefault('alt_domains', [])
        if old and old not in alt:
            alt.insert(0, old)
        if new in alt:
            alt.remove(new)
    # Guardar también si se mantiene el host: antes esa rama descartaba el cambio.
    ch['url'] = new
    C.save_channel(ch)
    return True


def choose_domain(ch):
    """Permite mantener el dominio, consultar el oficial o introducir uno manualmente."""
    d = xbmcgui.Dialog()
    opts = ['Mantener dominio actual: %s' % C.host_of(ch['url']),
            'Buscar dominio oficial (lista del canal)',
            'Introducir/cambiar dominio manualmente',
            'Cancelar']
    i = d.select('Dominio de %s' % ch['name'], opts)
    if i == 0:
        return True
    if i == 1:
        if C.brand_of(ch['url']) == 'dontorrent':
            u = official_dontorrent_domain()
        else:
            cands = candidates(ch)
            u = cands[0] if cands else None
        if not u:
            d.ok(C.NAME, 'No se pudo leer un dominio oficial. Puedes introducir uno manualmente.')
            return choose_manual(ch)
        adopt(ch, u)
        return True
    if i == 2:
        return choose_manual(ch)
    return False


def choose_manual(ch):
    d = xbmcgui.Dialog()
    value = d.input('Introduce el dominio completo', defaultt=ch['url'])
    value = C.norm_url(value)
    if not value:
        return False
    adopt(ch, value)
    return True


def update_channel(ch, ask_domain=True):
    """Comprueba el dominio, pregunta si se desea cambiarlo y prueba proxies disponibles."""
    if ask_domain and not choose_domain(ch):
        return False
    dp = xbmcgui.DialogProgress()
    dp.create(C.NAME, 'Comprobando %s...' % ch['name'])
    ok = False
    try:
        dp.update(8, 'Probando el dominio: %s' % ch['url'])
        r = probe(ch['url'])
        if r:
            adopt(ch, r)
            ok = True
        else:
            dp.update(20, 'Comprobando dominios guardados y oficiales...')
            cands = candidates(ch)
            with ThreadPoolExecutor(max_workers=8) as ex:
                res = list(ex.map(probe, cands))
            found = next((x for x in res if x), None)
            if found:
                adopt(ch, found)
                ok = True
        if not ok or ch.get('proxy_mode') == 'always':
            urls = candidates(ch)[:4]
            good = PX.search(urls, ch, dp=dp)
            if good:
                lst = ch.setdefault('proxies', [])
                for proxy, u in reversed(good):
                    lst[:] = [x for x in lst if x.get('p') != proxy]
                    lst.insert(0, {'p': proxy, 'fail': 0})
                del lst[15:]
                if not ok:
                    adopt(ch, good[0][1])
                ok = True
        C.save_channel(ch)
    finally:
        dp.close()
    if ok:
        xbmcgui.Dialog().ok(C.NAME, 'Comprobación terminada.\nDominio: %s\nProxies memorizados: %d' % (ch['url'], len(ch.get('proxies', []))))
    else:
        xbmcgui.Dialog().ok(C.NAME, 'No se pudo abrir la web con el dominio seleccionado ni con los proxies probados.\nComprueba la conexión o introduce otro dominio oficial.')
    return ok
