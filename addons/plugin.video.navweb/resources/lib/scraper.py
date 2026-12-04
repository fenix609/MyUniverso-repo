# -*- coding: utf-8 -*-
import re
from html import unescape
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse, parse_qs, unquote
from . import common as C

MEDIA_EXT = ('.m3u8', '.mp4', '.mkv', '.webm', '.mpd', '.avi', '.mov', '.flv', '.ts', '.m4v', '.mp3')
SKIP_EXT = ('.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg', '.ico', '.css', '.js', '.xml', '.zip',
            '.rar', '.7z', '.pdf', '.txt', '.woff', '.woff2', '.ttf', '.json')
SKIP_PATH = ('wp-login', 'wp-admin', '/feed', 'xmlrpc', 'logout', '/login', '/register', '/registro')
NEXT_TXT = {'siguiente', 'next', '»', '›', '>', '→', 'siguiente »', 'next »', 'siguiente >',
            'siguiente página', 'next page', '>>', '»»', 'más', 'ver más'}
SEARCH_NAMES = ('s', 'q', 'search', 'query', 'k', 'keyword', 'buscar', 'texto', 'term', 'busqueda', 'story')

MAGNET_RE = re.compile(r'magnet:\?xt=urn:[a-z0-9]+:[^\s"\'<>\\]+', re.I)
TORRENT_RE = re.compile(r'https?://[^\s"\'<>\\]+?\.torrent(?:\?[^\s"\'<>\\]*)?', re.I)
MEDIA_RE = re.compile(r'https?://[^\s"\'<>\\]+?\.(?:m3u8|mp4|mkv|webm|mpd)(?:\?[^\s"\'<>\\]*)?', re.I)

_resolveurl = None


def _ru():
    global _resolveurl
    if _resolveurl is None:
        try:
            import resolveurl
            _resolveurl = resolveurl
        except Exception:
            _resolveurl = False
    return _resolveurl


def resolvable(url):
    ru = _ru()
    if not ru:
        return False
    try:
        return bool(ru.HostedMediaFile(url).valid_url())
    except Exception:
        return False


class _P(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links, self.iframes, self.media, self.forms = [], [], [], []
        self.cur = None
        self.form = None
        self.skip = 0
        self.title = ''
        self._t = False

    def handle_starttag(self, tag, a):
        a = dict(a)
        if tag == 'a' and a.get('href'):
            self.cur = {'href': a['href'], 'text': '', 'img': '', 'alt': '',
                        'rel': a.get('rel') or '', 'cls': a.get('class') or '',
                        'title': a.get('title') or ''}
            # Algunos catálogos (incluido Pornhub) guardan la carátula en data-*.
            for k in ('data-thumb', 'data-thumb_url', 'data-image', 'data-poster',
                      'data-mediumthumb', 'data-mediabook', 'data-src', 'data-original'):
                if a.get(k) and not a[k].startswith('data:'):
                    self.cur['img'] = a[k]
                    break
        elif tag == 'img':
            src = ''
            for k in ('data-thumb', 'data-thumb_url', 'data-image', 'data-poster',
                      'data-mediumthumb', 'data-mediabook', 'data-src', 'data-original',
                      'data-lazy-src', 'data-lazy', 'src'):
                v = a.get(k)
                if v and not v.startswith('data:'):
                    src = v
                    break
            if self.cur is not None and not self.cur['img']:
                self.cur['img'] = src
                self.cur['alt'] = a.get('alt') or ''
        elif tag == 'iframe':
            s = a.get('src') or a.get('data-src')
            if s:
                self.iframes.append(s)
        elif tag in ('video', 'source', 'audio'):
            s = a.get('src') or a.get('data-src')
            if tag == 'video' and self.cur is not None and not self.cur['img']:
                self.cur['img'] = a.get('poster') or a.get('data-poster') or ''
            if s:
                self.media.append(s)
        elif tag == 'title':
            self._t = True
        elif tag == 'form':
            self.form = {'action': a.get('action', ''), 'method': (a.get('method') or 'get').lower(), 'inputs': []}
        elif tag == 'input' and self.form is not None:
            self.form['inputs'].append(a)
        elif tag in ('script', 'style'):
            self.skip += 1

    def handle_endtag(self, tag):
        if tag == 'a' and self.cur is not None:
            self.links.append(self.cur)
            self.cur = None
        elif tag == 'form' and self.form is not None:
            self.forms.append(self.form)
            self.form = None
        elif tag == 'title':
            self._t = False
        elif tag in ('script', 'style') and self.skip:
            self.skip -= 1

    def handle_data(self, d):
        if self.skip:
            return
        if self._t:
            self.title += d
        if self.cur is not None:
            self.cur['text'] += d


def _clean(s, n=100):
    return re.sub(r'\s+', ' ', unescape(s or '')).strip()[:n]


def classify(url, base_host):
    low = url.lower()
    if low.startswith('magnet:'):
        return 'magnet'
    path = urlparse(low).path
    if path.endswith('.torrent'):
        return 'torrent'
    if path.endswith(MEDIA_EXT):
        return 'direct'
    if re.search(r'(youtube\.com/watch|youtu\.be/|youtube\.com/embed/)', low):
        return 'host'
    h = C.host_of(url)
    if h == base_host:
        if path.endswith(SKIP_EXT) or any(x in low for x in SKIP_PATH):
            return 'skip'
        return 'folder'
    if resolvable(url):
        return 'host'
    return 'external'


def _slug(u):
    seg = [s for s in urlparse(u).path.split('/') if s]
    return unquote(seg[-1]).replace('-', ' ').replace('_', ' ') if seg else C.host_of(u)


def extract_metadata(html, base):
    """Extrae metadatos declarados por la página; nunca inventa contadores."""
    from html import unescape
    from urllib.parse import urljoin
    import json
    raw = html or ''
    out = {}
    meta = {}
    for m in re.finditer(r'<meta\b([^>]+)>', raw, re.I | re.S):
        attrs = dict((k.lower(), unescape(v)) for k, v in
                     re.findall(r'([\w:-]+)\s*=\s*["\']([^"\']*)["\']', m.group(1)))
        key = (attrs.get('property') or attrs.get('name') or attrs.get('itemprop') or '').lower()
        val = attrs.get('content') or attrs.get('value') or ''
        if key and val:
            meta[key] = val.strip()
    def first(*keys):
        for k in keys:
            if meta.get(k):
                return meta[k]
        return ''
    out['title'] = first('og:title', 'twitter:title', 'title')
    out['description'] = first('og:description', 'description', 'twitter:description')
    img = first('og:image', 'twitter:image')
    if img:
        out['image'] = urljoin(base, img)
    out['date'] = first('article:published_time', 'datepublished', 'date')
    out['duration'] = first('video:duration', 'duration')
    out['views'] = first('interactioncount', 'interaction-statistic', 'video:views')
    out['rating'] = first('ratingvalue', 'aggregate-rating', 'rating')
    out['comments_count'] = first('commentcount', 'comments')
    # Schema.org JSON-LD: VideoObject/Movie/TVEpisode y estadísticas.
    for block in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', raw, re.I | re.S):
        try:
            obj = json.loads(unescape(block).strip())
            stack = obj if isinstance(obj, list) else [obj]
            while stack:
                node = stack.pop(0)
                if isinstance(node, dict):
                    for k, dest in [('name','title'), ('description','description'), ('datePublished','date'),
                                    ('duration','duration'), ('commentCount','comments_count')]:
                        if not out.get(dest) and node.get(k):
                            out[dest] = str(node[k])
                    stats = node.get('interactionStatistic')
                    if stats and not out.get('views'):
                        for st in (stats if isinstance(stats, list) else [stats]):
                            if isinstance(st, dict) and st.get('userInteractionCount') is not None:
                                out['views'] = str(st['userInteractionCount']); break
                    rating = node.get('aggregateRating')
                    if rating and not out.get('rating') and isinstance(rating, dict) and rating.get('ratingValue') is not None:
                        out['rating'] = str(rating['ratingValue'])
                    if isinstance(node.get('@graph'), list):
                        stack.extend(node['@graph'])
                elif isinstance(node, list):
                    stack.extend(node)
        except Exception:
            pass
    # Fallback textual: labels claros, solo si aparecen expresamente en el HTML.
    plain = re.sub(r'<[^>]+>', ' ', raw)
    plain = re.sub(r'\s+', ' ', unescape(plain))
    patterns = {
        'views': r'(\d[\d.,\s]*)\s*(?:visualizaciones|visitas|reproducciones|views)',
        'comments_count': r'(\d[\d.,\s]*)\s*(?:comentarios|comments)',
        'rating': r'(?:valoraci[oó]n|rating)\s*[:：]?\s*([0-9]+(?:[.,][0-9]+)?\s*(?:/\s*10|%|estrellas)?)',
        'duration': r'(?:duraci[oó]n|duration)\s*[:：]?\s*([0-9: hms]+)',
    }
    for k, pat in patterns.items():
        if not out.get(k):
            m = re.search(pat, plain, re.I)
            if m:
                out[k] = m.group(1).strip()
    # Comentarios publicados en elementos cuyo class/id contiene "comment".
    comments = []
    for m in re.finditer(r'<(?:div|li|p|article)[^>]*(?:class|id)=["\'][^"\']*comment[^"\']*["\'][^>]*>(.*?)</(?:div|li|p|article)>', raw, re.I | re.S):
        txt = re.sub(r'<[^>]+>', ' ', m.group(1))
        txt = re.sub(r'\s+', ' ', unescape(txt)).strip()
        if len(txt) > 12 and txt not in comments:
            comments.append(txt[:300])
        if len(comments) >= 8:
            break
    if comments:
        out['comments'] = comments
    return {k:v for k,v in out.items() if v}


def parse(html, base):
    base_host = C.host_of(base)
    raw = unescape(html.replace('\\/', '/'))
    p = _P()
    try:
        p.feed(html)
        p.close()
    except Exception as e:
        C.log('parse error %s' % e)
    play, folders, seen = [], [], set()
    nxt = None
    maxn = C.geti('max_items', 300)

    def add_play(label, url, kind, thumb=''):
        k = (url if kind != 'magnet' else url.split('&')[0])
        if k in seen:
            # Si la URL apareció primero en scripts sin imagen, completa la ficha
            # cuando más adelante se encuentra el enlace de tarjeta con su miniatura.
            for old in play:
                old_key = old['url'] if old['kind'] != 'magnet' else old['url'].split('&')[0]
                if old_key == k:
                    if thumb and not old.get('thumb'):
                        old['thumb'] = thumb
                    if label and (not old.get('label') or old['label'] in ('Vídeo', 'Magnet')):
                        old['label'] = label
                    break
            return
        seen.add(k)
        play.append({'label': label, 'url': url, 'kind': kind, 'thumb': thumb})

    # 1) magnets / .torrent / vídeos directos dentro del código fuente (incluye scripts)
    for m in MAGNET_RE.findall(raw):
        dn = parse_qs(urlparse(m).query).get('dn')
        add_play(_clean(dn[0] if dn else 'Magnet', 90), m, 'magnet')
    for t in TORRENT_RE.findall(raw):
        add_play(_clean(unquote(_slug(t)), 90) or 'Torrent', t, 'torrent')
    for mu in MEDIA_RE.findall(raw):
        add_play(_clean(_slug(mu), 90) or 'Vídeo', mu, 'direct')
    for s in p.media:
        u = urljoin(base, s)
        add_play(_clean(_slug(u), 90) or 'Vídeo', u, 'direct')
    # 2) iframes / embeds
    for s in p.iframes:
        u = urljoin(base, s)
        if u.startswith('http'):
            add_play('Servidor: %s' % C.host_of(u), u, 'embed')
    # 2b) Enlaces que algunas webs publican en atributos data-* o en onclick.
    # No ejecuta JavaScript: solo reconoce URLs explícitas ya presentes en el HTML.
    for attr in ('data-href', 'data-url', 'data-link', 'data-video-url'):
        pattern = r"%s\s*=\s*([^ >]+)" % attr
        for value in re.findall(pattern, raw, re.I):
            value = value.strip(chr(34) + chr(39))
            u = urljoin(base, unescape(value).replace('\\/', '/'))
            kind = classify(u, base_host)
            if kind in ('magnet', 'torrent', 'direct', 'host'):
                add_play(_slug(u), u, kind)
            elif kind == 'folder' and u not in seen:
                seen.add(u)
                if len(folders) < maxn:
                    folders.append({'label': _slug(u), 'url': u, 'thumb': ''})
    for value in re.findall(r"(?:location\.href|window\.location)\s*=\s*([^ ;]+)", raw, re.I):
        value = value.strip(chr(34) + chr(39))
        u = urljoin(base, unescape(value))
        if C.host_of(u) == base_host and u not in seen:
            seen.add(u)
            if len(folders) < maxn:
                folders.append({'label': _slug(u), 'url': u, 'thumb': ''})

    # 3) enlaces
    seen_f = {base.split('#')[0]}
    for l in p.links:
        href = l['href'].strip()
        if not href or href.startswith(('#', 'javascript:', 'mailto:', 'tel:')):
            continue
        u = urljoin(base, href).split('#')[0]
        text = _clean(l['text']) or _clean(l['alt']) or _clean(l['title'])
        thumb = urljoin(base, l['img']) if l['img'] else ''
        rel, cls = l['rel'].lower(), l['cls'].lower()
        if nxt is None and ('next' in rel or 'next' in cls.split() or text.lower() in NEXT_TXT):
            if u not in seen_f:
                nxt = u
                continue
        kind = classify(u, base_host)
        if kind in ('magnet', 'torrent', 'direct', 'host'):
            add_play(text or _slug(u), u, kind, thumb)
        elif kind == 'folder':
            if u in seen_f:
                continue
            seen_f.add(u)
            if len(folders) < maxn:
                folders.append({'label': text or _slug(u), 'url': u, 'thumb': thumb})
        elif kind == 'external' and C.getb('show_external'):
            if u not in seen_f:
                seen_f.add(u)
                folders.append({'label': '[externo] %s' % (text or C.host_of(u)), 'url': u, 'thumb': thumb})
    # 4) buscador
    search = None
    for f in p.forms:
        for i in f['inputs']:
            if (i.get('type') or '').lower() == 'search' or (i.get('name') or '').lower() in SEARCH_NAMES:
                extra = {x['name']: x.get('value', '') for x in f['inputs']
                         if x.get('name') and x is not i and (x.get('type') or '').lower() == 'hidden'}
                search = {'action': urljoin(base, f['action'] or base), 'param': i.get('name') or 's', 'extra': extra}
                break
        if search:
            break
    return {'title': _clean(p.title, 80), 'play': play, 'folders': folders, 'next': nxt, 'search': search, 'metadata': extract_metadata(html, base)}
