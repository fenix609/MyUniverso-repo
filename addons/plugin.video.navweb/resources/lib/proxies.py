# -*- coding: utf-8 -*-
import os, re, random, threading
from concurrent.futures import ThreadPoolExecutor, as_completed
import requests
from . import common as C
from . import net

SOURCES = [
    'https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt',
    'https://raw.githubusercontent.com/proxifly/free-proxy-list/main/proxies/protocols/http/data.txt',
    'https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt',
    'https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/https.txt',
    'https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&timeout=5000&country=all&ssl=all&anonymity=all',
]
GLOBAL = os.path.join(C.PROFILE, 'proxies.json')
BALANDRO_LIST = os.path.join(C.PATH, 'resources', 'data', 'proxies-balandro.txt')
IP_RE = re.compile(r'(\d{1,3}(?:\.\d{1,3}){3}):(\d{2,5})')


def sources():
    extra = [s.strip() for s in re.split(r'[;\n]', C.setting('proxy_lists', '')) if s.strip().startswith('http')]
    return extra + SOURCES


def collect():
    out, seen = [], set()
    # Lista incluida en el ZIP de Balandro aportado por el usuario.
    # Se usa solo como fuente de candidatos; cada proxy se comprueba antes de guardarlo.
    try:
        with open(BALANDRO_LIST, 'r', encoding='utf-8', errors='ignore') as fh:
            for ip, port in IP_RE.findall(fh.read()):
                p = '%s:%s' % (ip, port)
                if p not in seen:
                    seen.add(p)
                    out.append(p)
    except Exception as e:
        C.log('lista local Balandro: %s' % e)
    for u in sources():
        try:
            r = requests.get(u, timeout=12, headers={'User-Agent': net.UA})
            for ip, port in IP_RE.findall(r.text):
                p = '%s:%s' % (ip, port)
                if p not in seen:
                    seen.add(p)
                    out.append(p)
        except Exception as e:
            C.log('lista proxies %s: %s' % (u, e))
    random.shuffle(out)
    return out


def global_good():
    return C.read_json(GLOBAL, {}).get('good', [])


def save_global(lst):
    C.write_json(GLOBAL, {'good': lst[:60]})


def _test(proxy, urls, brand, stop):
    for u in urls:
        if stop.is_set():
            return None
        try:
            r = net.request(u, proxy, 8)
            t = net.text_of(r)
            # No exigir el nombre de marca en el HTML: muchos sitios sirven
            # contenido válido desde CDN o con títulos que no contienen el dominio.
            if r.status_code < 400 and len(t) > 300 and not net.blocked(t):
                return u
        except Exception:
            pass
    return None


def search(urls, ch=None, need=None, dp=None, maxtest=400):
    """Busca proxies que abran alguna de las urls. Devuelve [(proxy, url_ok)]."""
    need = need or C.geti('proxy_need', 5)
    brand = C.brand_of(urls[0])
    brand = brand if len(brand) >= 4 else ''
    cand, seen = [], set()
    for p in [x['p'] for x in (ch or {}).get('proxies', [])] + global_good():
        if p not in seen:
            seen.add(p)
            cand.append(p)
    if dp:
        dp.update(30, 'Descargando listas de proxies...')
    for p in collect():
        if p not in seen:
            seen.add(p)
            cand.append(p)
    cand = cand[:maxtest]
    good, stop = [], threading.Event()
    ex = ThreadPoolExecutor(max_workers=12)
    futs = {ex.submit(_test, p, urls, brand, stop): p for p in cand}
    done = 0
    try:
        for f in as_completed(futs):
            done += 1
            try:
                u = f.result()
            except Exception:
                u = None
            if u:
                good.append((futs[f], u))
            if dp:
                dp.update(30 + int(65 * done / max(1, len(futs))),
                          'Probando proxies %d/%d  -  buenos: %d' % (done, len(futs), len(good)))
                if dp.iscanceled():
                    break
            if len(good) >= need:
                break
    finally:
        stop.set()
        for f in futs:
            f.cancel()
        ex.shutdown(wait=False)
    if good:
        glob = [p for p, _ in good] + [p for p in global_good() if p not in [g for g, _ in good]]
        save_global(glob)
    return good
