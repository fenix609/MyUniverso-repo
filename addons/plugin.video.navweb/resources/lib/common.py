# -*- coding: utf-8 -*-
import os, json, re, sys
from urllib.parse import urlencode, urlparse
import xbmc, xbmcaddon, xbmcvfs, xbmcgui

ADDON = xbmcaddon.Addon()
ID = ADDON.getAddonInfo('id')
NAME = ADDON.getAddonInfo('name')
PROFILE = xbmcvfs.translatePath(ADDON.getAddonInfo('profile'))
PATH = xbmcvfs.translatePath(ADDON.getAddonInfo('path'))
CH_DIR = os.path.join(PROFILE, 'channels')
TMP_DIR = os.path.join(PROFILE, 'tmp')
ICON = os.path.join(PATH, 'icon.png')
FANART = os.path.join(PATH, 'fanart.jpg')

for _d in (PROFILE, CH_DIR, TMP_DIR):
    try:
        os.makedirs(_d, exist_ok=True)
    except Exception:
        pass


def log(msg):
    xbmc.log('[navweb] %s' % msg, xbmc.LOGINFO)


def notify(msg, ms=4000):
    xbmcgui.Dialog().notification(NAME, msg, ICON, ms)


def setting(k, d=''):
    try:
        v = ADDON.getSetting(k)
        return v if v != '' else d
    except Exception:
        return d


def getb(k):
    return setting(k) == 'true'


def geti(k, d=0):
    try:
        return int(float(setting(k, d)))
    except Exception:
        return d


def build_url(**kw):
    return '%s?%s' % (sys.argv[0], urlencode({k: v for k, v in kw.items() if v is not None}))


def read_json(path, default):
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, data):
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=1)
    except Exception as e:
        log('write_json error %s' % e)


def host_of(url):
    h = urlparse(url).netloc.lower().split(':')[0]
    return h[4:] if h.startswith('www.') else h


def brand_of(url):
    parts = host_of(url).split('.')
    return parts[-2] if len(parts) >= 2 else parts[0]


def norm_url(u):
    u = (u or '').strip()
    if not u:
        return ''
    # Solo aceptamos HTTP(S). Corrige errores habituales de escritura como htps://.
    u = re.sub(r'^htps://', 'https://', u, flags=re.I)
    u = re.sub(r'^htt://', 'http://', u, flags=re.I)
    if not re.match(r'^https?://', u, re.I):
        u = 'https://' + re.sub(r'^[a-z][a-z0-9+.-]*://', '', u, flags=re.I)
    return u


# ---------------- canales (un .json por canal en el perfil) ----------------
def list_channels():
    out = []
    try:
        for f in sorted(os.listdir(CH_DIR)):
            if f.endswith('.json'):
                d = read_json(os.path.join(CH_DIR, f), None)
                if d and d.get('id'):
                    out.append(d)
    except Exception:
        pass
    return out


def get_channel(cid):
    return read_json(os.path.join(CH_DIR, '%s.json' % cid), None)


def save_channel(ch):
    write_json(os.path.join(CH_DIR, '%s.json' % ch['id']), ch)


def delete_channel(cid):
    try:
        os.remove(os.path.join(CH_DIR, '%s.json' % cid))
    except Exception:
        pass


def new_channel(url, name=None):
    url = norm_url(url)
    p = urlparse(url)
    root = '%s://%s/' % (p.scheme, p.netloc)
    base = re.sub(r'[^a-z0-9]', '', brand_of(url)) or 'canal'
    cid, n = base, 1
    while get_channel(cid):
        n += 1
        cid = '%s%d' % (base, n)
    ch = {'id': cid, 'name': name or brand_of(url).capitalize(), 'url': root,
          'alt_domains': [], 'proxy_mode': 'auto', 'proxies': []}
    save_channel(ch)
    return ch


def seed():
    # Migración segura: también añade Pornhub a perfiles ya existentes.
    if not list_channels():
        new_channel('https://dontorrent.bargains/', 'DonTorrent')
    if not any(host_of(c.get('url', '')) == 'es.pornhub.com' for c in list_channels()):
        new_channel('https://es.pornhub.com/', 'Pornhub')
    flag = os.path.join(PROFILE, 'seeded')
    if not os.path.exists(flag):
        try:
            open(flag, 'w').write('1')
        except Exception:
            pass
