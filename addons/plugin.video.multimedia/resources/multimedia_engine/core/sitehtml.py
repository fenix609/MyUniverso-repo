# -*- coding: utf-8 -*-
"""
Análisis genérico de páginas web (sin dependencias de Kodi, solo librería estándar).

Detecta de forma automática en cualquier web:
  - menú principal y submenús (find_menu)
  - listados de vídeos / categorías (find_cards)
  - botón de página siguiente (find_next)
  - formulario de búsqueda (find_search)
  - fuentes de vídeo: mp4, m3u8, mpd, iframes, magnets, torrents... (find_sources)
"""

import re, base64

try:
    from html.parser import HTMLParser
    from urllib.parse import urljoin, urlparse, quote_plus
    from html import unescape
except ImportError:  # Python 2
    from HTMLParser import HTMLParser
    from urlparse import urljoin, urlparse
    from urllib import quote_plus
    unescape = HTMLParser().unescape


VOID = set(['area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input', 'link', 'meta', 'param', 'source', 'track', 'wbr'])

SKIP_ZONES = set(['nav', 'header', 'footer', 'aside', 'script', 'style', 'form', 'noscript', 'select'])

GENERIC_TITLES = set(['leer más', 'leer mas', 'read more', 'ver más', 'ver mas', 'ver', 'más', 'mas', 'more', 'play', 'ver ahora',
                      'ver online', 'siguiente', 'anterior', 'next', 'prev', 'previous', 'inicio', 'home', 'contacto', 'login',
                      'registro', 'registrarse', 'entrar', 'subir', 'top', 'comentarios', 'comments', 'dmca', 'privacidad',
                      'privacy', 'términos', 'terminos', 'aviso legal', 'cookies', 'política de privacidad'])

BAD_EXT = re.compile(r'\.(?:jpe?g|png|gif|webp|svg|ico|css|js|xml|rss|pdf|zip|rar|txt)(?:\?.*)?$', re.I)

IMG_ATTRS = ('data-src', 'data-lazy-src', 'data-original', 'data-lazy', 'data-thumb', 'data-srcset', 'srcset', 'src')

AD_HOSTS = ('doubleclick', 'googletagmanager', 'googlesyndication', 'google-analytics', 'facebook.com/plugins', 'twitter.com/widgets',
            'disqus', 'adsterra', 'popads', 'exoclick', 'juicyads', 'histats', 'recaptcha', 'about:blank')


class Node(object):
    __slots__ = ('tag', 'attrs', 'children', 'parent')

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children = []
        self.parent = parent


class _Builder(HTMLParser):
    def __init__(self):
        try: HTMLParser.__init__(self, convert_charrefs=True)
        except TypeError: HTMLParser.__init__(self)
        self.root = Node('root')
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        node = Node(tag, dict((k, (v or '')) for k, v in attrs), self.cur)
        self.cur.children.append(node)
        if tag not in VOID: self.cur = node

    def handle_startendtag(self, tag, attrs):
        node = Node(tag, dict((k, (v or '')) for k, v in attrs), self.cur)
        self.cur.children.append(node)

    def handle_endtag(self, tag):
        n = self.cur
        while n is not None and n.tag != tag: n = n.parent
        if n is not None and n.parent is not None: self.cur = n.parent

    def handle_data(self, data):
        if data and (self.cur.tag not in ('script', 'style') or 'ld+json' in self.cur.attrs.get('type', '')): self.cur.children.append(data)


def parse(html):
    b = _Builder()
    try:
        b.feed(html or '')
        b.close()
    except Exception:
        pass
    return b.root


def iter_nodes(node):
    for c in node.children:
        if isinstance(c, Node):
            yield c
            for d in iter_nodes(c): yield d


def text_of(node):
    parts = []

    def walk(n):
        for c in n.children:
            if isinstance(c, Node):
                if c.tag not in ('script', 'style'): walk(c)
            else: parts.append(c)

    walk(node)
    return re.sub(r'\s+', ' ', ' '.join(parts)).strip()


def _cls(n):
    return ((n.attrs.get('class') or '') + ' ' + (n.attrs.get('id') or '')).lower()


def _inside(n, tags):
    p = n.parent
    while p is not None:
        if p.tag in tags: return True
        p = p.parent
    return False


def _domain(url):
    d = urlparse(url).netloc.lower()
    return d[4:] if d.startswith('www.') else d


def _same_site(url, base):
    a, b = _domain(url), _domain(base)
    return a == b or a.endswith('.' + b) or b.endswith('.' + a)


def _clean_url(href, base):
    if not href: return ''
    href = unescape(href.strip())
    if href.startswith(('#', 'javascript:', 'mailto:', 'tel:', 'whatsapp:', 'data:')): return ''
    url = urljoin(base, href)
    if not url.startswith('http'): return ''
    return url.split('#')[0]


def _title_ok(t):
    t = (t or '').strip()
    return 2 <= len(t) <= 180 and t.lower() not in GENERIC_TITLES


def _thumb(img, base):
    for k in IMG_ATTRS:
        v = img.attrs.get(k, '')
        if not v or v.startswith('data:'): continue
        if k in ('srcset', 'data-srcset'): v = v.split(',')[0].strip().split(' ')[0]
        u = _clean_url(v, base)
        if u: return u
    return ''


def _first(node, tag):
    for n in iter_nodes(node):
        if n.tag == tag: return n
    return None


# ----------------------------------------------------------------------------- MENÚ
def _parse_ul(ul, base, depth=0):
    items = []
    for li in ul.children:
        if not isinstance(li, Node) or li.tag != 'li': continue

        a, sub = None, None
        stack = list(li.children)
        while stack:
            c = stack.pop(0)
            if not isinstance(c, Node): continue
            if c.tag == 'ul' or c.tag == 'ol':
                if sub is None: sub = c
                continue
            if c.tag == 'a' and a is None: a = c; continue
            stack = list(c.children) + stack

        if a is None: continue

        title = text_of(a)
        url = _clean_url(a.attrs.get('href', ''), base)
        children = _parse_ul(sub, base, depth + 1) if (sub is not None and depth < 3) else []

        if not _title_ok(title) or (not url and not children): continue
        items.append([title, url, children])

    return items


def _count_links(n, base):
    c = 0
    for a in iter_nodes(n):
        if a.tag == 'a' and _clean_url(a.attrs.get('href', ''), base) and text_of(a): c += 1
    return c


def find_menu(root, base):
    """Devuelve [[titulo, url, [hijos...]], ...] con el menú principal de la web y sus submenús."""
    cands = []
    for n in iter_nodes(root):
        if n.tag in ('nav', 'header', 'ul', 'div') and not _inside(n, ('footer', 'aside')):
            if n.tag == 'nav' or re.search(r'menu|nav', _cls(n)):
                links = _count_links(n, base)
                if 3 <= links <= 120: cands.append((n, links))

    best, best_score = None, 0
    for n, links in cands:
        has_ul = _first(n, 'ul') is not None
        score = links + (30 if n.tag == 'nav' else 0) + (20 if has_ul else 0)
        if re.search(r'main|principal|primary|header|top', _cls(n)): score += 15
        if re.search(r'footer|social|breadcrumb|pagination|widget|sidebar|mobile', _cls(n)): score -= 40
        if score > best_score: best, best_score = n, score

    if best is None: return _menu_fallback(root, base)

    menu = []
    uls = [u for u in iter_nodes(best) if u.tag == 'ul' and not _inside_ul(u, best)]
    for u in uls: menu.extend(_parse_ul(u, base))

    if not menu:  # sin listas: enlaces sueltos
        for a in iter_nodes(best):
            if a.tag != 'a': continue
            t, u = text_of(a), _clean_url(a.attrs.get('href', ''), base)
            if u and _title_ok(t): menu.append([t, u, []])

    seen, out = set(), []
    for t, u, ch in menu:  # quita duplicados (menús móvil + escritorio)
        k = (t.lower(), u)
        if k in seen: continue
        seen.add(k)
        out.append([t, u, ch])

    if len(out) < 2:
        fb = _menu_fallback(root, base)
        if len(fb) > len(out): return fb

    return out[:80]


CAT_RE = re.compile(r'/(?:categor[a-z]*|cat|genero[s]?|genre[s]?|tag[s]?|etiqueta[s]?|canal(?:es)?|channel[s]?|pornstar[s]?|actriz|actrices|actor(?:es)?|series|peliculas|movies|videos|top|mas-vistos|popular(?:es)?|new|nuevos|ultimos)(?:/|-|$|\?)', re.I)


def _menu_fallback(root, base):
    """Sin <nav>/menu: busca el grupo de enlaces de solo texto más grande, o enlaces con pinta de categoría."""
    best, best_n = None, 0
    for n in iter_nodes(root):
        if n.tag not in ('ul', 'div', 'section', 'p', 'span', 'ol', 'header'): continue
        if _inside(n, ('footer', 'script', 'style')): continue
        links = [a for a in n.children if isinstance(a, Node) and a.tag == 'a']
        if n.tag in ('ul', 'ol'):
            links = []
            for li in n.children:
                if isinstance(li, Node) and li.tag == 'li':
                    a = _first(li, 'a')
                    if a is not None: links.append(a)
        good = []
        for a in links:
            u, t = _clean_url(a.attrs.get('href', ''), base), text_of(a)
            if u and _same_site(u, base) and _title_ok(t) and len(t) <= 40 and _first(a, 'img') is None: good.append([t, u, []])
        if 4 <= len(good) <= 80 and len(good) > best_n: best, best_n = good, len(good)

    if best:
        seen, out = set(), []
        for t, u, c in best:
            if (t.lower(), u) in seen: continue
            seen.add((t.lower(), u)); out.append([t, u, c])
        return out

    # último recurso: cualquier enlace con pinta de categoría
    seen, out = set(), []
    for a in iter_nodes(root):
        if a.tag != 'a': continue
        u, t = _clean_url(a.attrs.get('href', ''), base), text_of(a)
        if u and _same_site(u, base) and CAT_RE.search(u) and _title_ok(t) and len(t) <= 40 and u not in seen:
            seen.add(u); out.append([t, u, []])
    return out[:60] if len(out) >= 3 else []


def _inside_ul(n, stop):
    p = n.parent
    while p is not None and p is not stop:
        if p.tag in ('ul', 'ol'): return True
        p = p.parent
    return False


def flatten_menu(menu):
    urls = set()
    for t, u, ch in menu:
        if u: urls.add(u.rstrip('/'))
        urls |= flatten_menu(ch)
    return urls


# ----------------------------------------------------------------------------- LISTADOS
def _card_title(a, img):
    t = (a.attrs.get('title') or '').strip()
    if _title_ok(t): return t
    for n in iter_nodes(a):
        if n.tag in ('h1', 'h2', 'h3', 'h4', 'h5', 'strong', 'b', 'span', 'p') and _title_ok(text_of(n)) and len(text_of(n)) > 3:
            if n.tag in ('h1', 'h2', 'h3', 'h4', 'h5'): return text_of(n)
    if img is not None:
        for k in ('alt', 'title'):
            t = (img.attrs.get(k) or '').strip()
            if _title_ok(t): return t
    t = text_of(a)
    if _title_ok(t): return t

    # título en un encabezado hermano dentro del mismo contenedor
    p = a.parent
    for _ in range(3):
        if p is None: break
        for n in iter_nodes(p):
            if n.tag in ('h1', 'h2', 'h3', 'h4') and _title_ok(text_of(n)): return text_of(n)
        p = p.parent
    return ''


def find_cards(root, base, exclude_urls=None):
    """Devuelve [{'title','url','thumb'}] con los elementos (vídeos/categorías) de un listado."""
    exclude = set(exclude_urls or [])
    home = (urlparse(base).scheme + '://' + urlparse(base).netloc).rstrip('/')

    def collect(use_skip, need_img):
        cards, seen = [], {}

        def consider(a):
            url = _clean_url(a.attrs.get('href', ''), base)
            if not url or BAD_EXT.search(url): return
            if not _same_site(url, base): return
            key = url.rstrip('/')
            if key == base.rstrip('/') or key == home or key in exclude: return

            img = _first(a, 'img')
            if img is None:  # la miniatura puede estar junto al enlace, en el contenedor
                p = a.parent
                for _ in range(2):
                    if p is None or p.tag in ('body', 'main', 'root', 'ul', 'ol'): break
                    imgs = [i for i in iter_nodes(p) if i.tag == 'img']
                    anchors = [x for x in iter_nodes(p) if x.tag == 'a' and _clean_url(x.attrs.get('href', ''), base)]
                    if len(imgs) == 1 and len(anchors) <= 4: img = imgs[0]; break
                    p = p.parent
            if need_img and img is None: return

            title = _card_title(a, img)
            if not title: return
            thumb = _thumb(img, base) if img is not None else ''

            if key in seen:
                c = seen[key]
                if not c['thumb'] and thumb: c['thumb'] = thumb
                if len(title) > len(c['title']) and len(title) < 120: c['title'] = title
                return

            c = {'title': title, 'url': url, 'thumb': thumb}
            seen[key] = c
            cards.append(c)

        def walk(n):
            for c in n.children:
                if not isinstance(c, Node): continue
                if use_skip and c.tag in SKIP_ZONES: continue
                if use_skip and re.search(r'\b(?:menu|navbar|sidebar|breadcrumb|footer|widget|pagination|paginacion)\b', _cls(c)): continue
                if c.tag == 'a': consider(c)
                else: walk(c)

        walk(root)
        return cards

    cards = collect(True, True)
    if len(cards) < 3: cards = collect(True, False) if len(collect(True, False)) > len(cards) else cards
    if len(cards) < 3:
        alt = collect(False, True)
        if len(alt) > len(cards): cards = alt

    if len(cards) < 3:
        extra = _jsonld_cards(root, base)
        if len(extra) > len(cards): cards = extra

    return cards[:200]


def _jsonld_cards(root, base):
    import json
    out, seen = [], set()

    def visit(o):
        if isinstance(o, list):
            for x in o: visit(x)
        elif isinstance(o, dict):
            u = o.get('url') or o.get('@id') or ''
            t = o.get('name') or o.get('headline') or ''
            if isinstance(u, str) and isinstance(t, str) and t and u.startswith('http') and _same_site(u, base) and u not in seen \
               and (o.get('@type') in ('VideoObject', 'Movie', 'TVSeries', 'TVEpisode', 'Article', 'ListItem', 'CreativeWork') or 'thumbnailUrl' in o or 'image' in o):
                th = o.get('thumbnailUrl') or o.get('image') or ''
                if isinstance(th, list): th = th[0] if th else ''
                if isinstance(th, dict): th = th.get('url', '')
                seen.add(u); out.append({'title': t.strip(), 'url': u, 'thumb': th if isinstance(th, str) else ''})
            for v in o.values():
                if isinstance(v, (list, dict)): visit(v)

    for n in iter_nodes(root):
        if n.tag == 'script' and 'ld+json' in n.attrs.get('type', ''):
            raw = ''.join(c for c in n.children if isinstance(c, str))
            try: visit(json.loads(raw))
            except Exception: pass
    return out


def describe(html, base):
    """Resumen para diagnóstico."""
    root = parse(html)
    title = ''
    for n in iter_nodes(root):
        if n.tag == 'title': title = text_of(n); break
    nodes = list(iter_nodes(root))
    m = find_menu(root, base)
    c = find_cards(root, base, flatten_menu(m))
    low = (html or '').lower()
    flags = []
    if 'just a moment' in low or 'cf-browser-verification' in low or 'challenge-platform' in low: flags.append('protección Cloudflare')
    if re.search(r'mayor de 18|mayor de edad|over 18|18\+|age verification|verificaci[oó]n de edad|enter site|entrar', low) and sum(1 for n in nodes if n.tag == 'a') < 25: flags.append('posible aviso de mayoría de edad')
    if sum(1 for n in nodes if n.tag == 'script') > 8 and sum(1 for n in nodes if n.tag == 'a') < 10: flags.append('contenido cargado por JavaScript (pocos enlaces en el HTML)')
    if 'captcha' in low: flags.append('captcha')
    return {'title': title, 'bytes': len(html or ''), 'links': sum(1 for n in nodes if n.tag == 'a'), 'imgs': sum(1 for n in nodes if n.tag == 'img'),
            'scripts': sum(1 for n in nodes if n.tag == 'script'), 'iframes': sum(1 for n in nodes if n.tag == 'iframe'),
            'menu': len(m), 'cards': len(c), 'flags': flags}


def find_next(root, html, base, current):
    # <link rel="next"> / <a rel="next">
    for n in iter_nodes(root):
        if n.tag in ('a', 'link') and 'next' in (n.attrs.get('rel') or '').lower().split():
            u = _clean_url(n.attrs.get('href', ''), base)
            if u and u != current: return u

    for n in iter_nodes(root):
        if n.tag != 'a': continue
        cls = _cls(n)
        t = text_of(n).lower().strip()
        if re.search(r'\bnext\b|siguiente|nextpostslink', cls) or t in ('siguiente', 'siguientes', 'next', '»', '›', '>', 'next »', 'siguiente »', 'next page', 'página siguiente', 'pagina siguiente', 'más', 'ver más'):
            u = _clean_url(n.attrs.get('href', ''), base)
            if u and u != current and not u.endswith('#'): return u

    m = re.search(r'/page/(\d+)/?', current)
    if m and re.search(r'/page/%d\b' % (int(m.group(1)) + 1), html):
        return re.sub(r'/page/\d+', '/page/%d' % (int(m.group(1)) + 1), current)

    return ''


def find_search(root, base):
    """Devuelve la plantilla de búsqueda con {q} ó '' si no se detecta."""
    for f in iter_nodes(root):
        if f.tag != 'form': continue
        field = None
        for i in iter_nodes(f):
            if i.tag == 'input' and (i.attrs.get('type', 'text').lower() in ('text', 'search', '')):
                nm = i.attrs.get('name', '')
                if nm and re.search(r'^(?:s|q|k|query|search|keyword|keywords|buscar|busqueda|find|term|text|story)$', nm, re.I): field = nm; break
        if not field: continue

        action = _clean_url(f.attrs.get('action', '') or base, base) or base
        method = (f.attrs.get('method') or 'get').lower()
        if method != 'get': continue

        extra = []
        for i in iter_nodes(f):
            if i.tag == 'input' and i.attrs.get('type', '').lower() == 'hidden' and i.attrs.get('name'):
                extra.append('%s=%s' % (i.attrs['name'], quote_plus(i.attrs.get('value', ''))))

        sep = '&' if '?' in action else '?'
        return action + sep + '&'.join(extra + ['%s={q}' % field])

    return ''


# ----------------------------------------------------------------------------- VÍDEOS
MEDIA_RE = re.compile(r'''(?:https?:)?//[^\s"'<>\\()]+?\.(?:m3u8|mp4|mpd|mkv|webm|m4v|mov|flv|avi)(?:\?[^\s"'<>\\()]*)?''', re.I)
MAGNET_RE = re.compile(r'''magnet:\?xt=urn:[^\s"'<>]+''', re.I)
TORRENT_RE = re.compile(r'''(?:https?:)?//[^\s"'<>\\]+?\.torrent(?:\?[^\s"'<>\\]*)?''', re.I)
ATOB_RE = re.compile(r'''atob\(\s*['"]([A-Za-z0-9+/=]{16,})['"]\s*\)''')
FILE_RE = re.compile(r'''(?:file|src|source|url|video_url|hls|stream)["']?\s*[:=]\s*["']([^"']+?\.(?:m3u8|mp4|mpd)[^"']*)["']''', re.I)


def _norm_scheme(u, base):
    if u.startswith('//'): return urlparse(base).scheme + ':' + u
    return u


def _deob(html):
    html = html.replace('\\/', '/').replace('\\u0026', '&').replace('&amp;', '&').replace('\\x2F', '/')
    extra = []
    for m in ATOB_RE.finditer(html):
        try:
            d = base64.b64decode(m.group(1) + '=' * (-len(m.group(1)) % 4)).decode('utf-8', 'ignore')
            if 'http' in d or '<iframe' in d or '.m3u8' in d or '.mp4' in d: extra.append(d)
        except Exception: pass
    return html + '\n' + '\n'.join(extra)


def find_sources(html, base):
    """
    Devuelve {'media': [urls directas], 'iframes': [urls], 'torrents': [urls magnet/.torrent]} de una página.
    """
    html = _deob(html or '')
    root = parse(html)

    media, iframes, torrents = [], [], []

    def add(lst, u):
        u = _norm_scheme(unescape(u.strip()), base)
        if u.startswith('http') or u.startswith('magnet:'):
            if u not in lst: lst.append(u)

    for n in iter_nodes(root):
        if n.tag in ('iframe', 'embed', 'frame'):
            for k in ('src', 'data-src', 'data-lazy-src', 'data-litespeed-src', 'data-url'):
                v = n.attrs.get(k, '')
                if v and not any(h in v.lower() for h in AD_HOSTS): add(iframes, _clean_url(_norm_scheme(v, base), base))
        elif n.tag in ('video', 'source'):
            for k in ('src', 'data-src'):
                v = n.attrs.get(k, '')
                if v:
                    u = _clean_url(_norm_scheme(v, base), base)
                    if u: add(media, u)
        elif n.tag == 'a':
            href = n.attrs.get('href', '')
            if href.startswith('magnet:'): add(torrents, href)
        elif n.tag in ('div', 'li', 'a', 'button', 'span', 'option'):  # botones de servidor: data-src / data-url / data-video / value
            for k in ('data-src', 'data-url', 'data-video', 'data-embed', 'data-link', 'data-player', 'data-iframe', 'value'):
                v = n.attrs.get(k, '')
                if v.startswith(('http', '//')) and not any(h in v.lower() for h in AD_HOSTS): add(iframes, _clean_url(_norm_scheme(v, base), base))

    for m in MEDIA_RE.finditer(html):
        u = _clean_url(_norm_scheme(m.group(0), base), base)
        if u: add(media, u)
    for m in FILE_RE.finditer(html):
        u = _clean_url(_norm_scheme(m.group(1), base), base)
        if u: add(media, u)
    for m in MAGNET_RE.finditer(html): add(torrents, m.group(0))
    for m in TORRENT_RE.finditer(html):
        u = _clean_url(_norm_scheme(m.group(0), base), base)
        if u: add(torrents, u)

    media = [u for u in media if not re.search(r'(?:thumb|sprite|preview|poster|trailer\.)', u, re.I)] or media

    return {'media': media, 'iframes': iframes, 'torrents': torrents}
