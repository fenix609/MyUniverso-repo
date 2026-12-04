# -*- coding: utf-8 -*-
import requests
try:
    import urllib3
    urllib3.disable_warnings()
except Exception:
    pass
from . import common as C

UA = ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
      '(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36')
BLOCK = ('just a moment', 'cf-chl', 'attention required', 'enable javascript and cookies', 'ddos-guard')


def _px(p):
    return {'http': 'http://' + p, 'https': 'http://' + p} if p else None


def request(url, proxy=None, timeout=15, headers=None):
    h = {'User-Agent': UA,
         'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
         'Accept-Language': 'es-ES,es;q=0.9,en;q=0.8'}
    if headers:
        h.update(headers)
    return requests.get(url, headers=h, proxies=_px(proxy), timeout=timeout,
                        verify=False, allow_redirects=True)


def text_of(r):
    if not r.encoding or r.encoding.lower() == 'iso-8859-1':
        r.encoding = 'utf-8'
    return r.text


def blocked(t):
    return len(t) < 6000 and any(b in t.lower() for b in BLOCK)


def _mem(ch, proxy, ok):
    """Memoriza en el canal los proxies que van bien (al frente) y descarta los que fallan."""
    if not ch or not proxy:
        return
    lst = ch.setdefault('proxies', [])
    item = next((x for x in lst if x['p'] == proxy), None)
    if ok:
        if item:
            lst.remove(item)
        else:
            item = {'p': proxy}
        item['fail'] = 0
        lst.insert(0, item)
    elif item:
        item['fail'] = item.get('fail', 0) + 1
        if item['fail'] >= 3:
            lst.remove(item)
    C.save_channel(ch)


def fetch(url, ch=None, binary=False, referer=None, max_proxies=6):
    """Devuelve (contenido, url_final) o (None, None). Directo -> proxies memorizados del canal."""
    mode = (ch or {}).get('proxy_mode', 'auto')
    timeout = C.geti('timeout', 15)
    order = []
    if mode != 'always':
        order.append(None)
    if ch and mode != 'never':
        order += [p['p'] for p in ch.get('proxies', [])][:max_proxies]
    hdr = {'Referer': referer} if referer else None
    for proxy in order:
        try:
            r = request(url, proxy, timeout if proxy is None else min(timeout, 10), hdr)
            if r.status_code >= 400:
                raise Exception('HTTP %s' % r.status_code)
            if binary:
                _mem(ch, proxy, True)
                return r.content, r.url
            t = text_of(r)
            if blocked(t):
                raise Exception('bloqueado (anti-bot)')
            _mem(ch, proxy, True)
            return t, r.url
        except Exception as e:
            C.log('fetch %s proxy=%s -> %s' % (url, proxy, e))
            _mem(ch, proxy, False)
    return None, None
