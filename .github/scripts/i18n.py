#!/usr/bin/env python3
"""Shared i18n helpers for build-site.py and check-site.py.

Single-source translation design:
- English HTML, Markdown blog posts, and assets/js/projects.js stay the single source of truth.
- Each non-English language has one catalog at i18n/<path>.json mapping normalized English segments
  (with numbered placeholders for links, code, and inline tags) to translated strings.
- build-site.py uses this module to generate /<lang>/... pages, localized projects-<lang>.js,
  canonical/hreflang links, and the no-JS <details> language switcher on every page.
- check-site.py uses the same extraction logic to fail if any English string is missing a
  translation or has mismatched placeholders in any language catalog.
"""
import html
import json
import posixpath
import re
from html.parser import HTMLParser
from pathlib import Path

SITE_URL = 'https://owndata.club/'

# (url_path, bcp47_lang, native_label, direction)
LANGUAGES = [
    ('en', 'en', 'English', 'ltr'),
    ('es', 'es', 'Español', 'ltr'),
    ('fr', 'fr', 'Français', 'ltr'),
    ('de', 'de', 'Deutsch', 'ltr'),
    ('it', 'it', 'Italiano', 'ltr'),
    ('pt', 'pt', 'Português', 'ltr'),
    ('nl', 'nl', 'Nederlands', 'ltr'),
    ('pl', 'pl', 'Polski', 'ltr'),
    ('ru', 'ru', 'Русский', 'ltr'),
    ('uk', 'uk', 'Українська', 'ltr'),
    ('tr', 'tr', 'Türkçe', 'ltr'),
    ('ar', 'ar', 'العربية', 'rtl'),
    ('hi', 'hi', 'हिन्दी', 'ltr'),
    ('bn', 'bn', 'বাংলা', 'ltr'),
    ('zh', 'zh-Hans', '简体中文', 'ltr'),
    ('ja', 'ja', '日本語', 'ltr'),
    ('ko', 'ko', '한국어', 'ltr'),
    ('id', 'id', 'Bahasa Indonesia', 'ltr'),
    ('vi', 'vi', 'Tiếng Việt', 'ltr'),
    ('th', 'th', 'ไทย', 'ltr'),
]

LANG_BY_PATH = {p: (bcp, name, d) for p, bcp, name, d in LANGUAGES}
NON_EN_LANGUAGES = [entry for entry in LANGUAGES if entry[0] != 'en']

VOID_TAGS = {
    'area', 'base', 'br', 'col', 'embed', 'hr', 'img', 'input',
    'link', 'meta', 'param', 'source', 'track', 'wbr',
}
RAW_TEXT_TAGS = {'script', 'style'}
SKIP_TRANSLATE_TAGS = {'script', 'style', 'pre', 'svg', 'noscript'}
LEAF_BLOCK_TAGS = {'title', 'h1', 'h2', 'h3', 'h4', 'p', 'li', 'dt', 'dd', 'figcaption', 'th', 'td'}
INLINE_TAGS = {'a', 'b', 'strong', 'em', 'i', 'span', 'code', 'time', 'svg', 'br'}

# Exact strings that must never be translated (brand names, project names, URLs, emails, licenses).
DO_NOT_TRANSLATE = {
    'OwnDataClub', 'GitHub', 'X', 'Discord', 'Docker', 'macOS', 'Linux', 'Windows',
    'info@owndata.club', 'cashpilot.club', 'geiserx.github.io/referrals',
    'declarenta.com', 'pumperly.com', 'lynxprompt.geiser.cloud',
    'Sergio Fernández', 'GeiserX', 'GitHub Sponsors', 'Patreon', 'Buy Me a Coffee', 'thanks.dev',
    'OwnGenome', 'OwnHealth', 'Telegram Archive', 'CashPilot', 'DeclaRenta', 'Pumperly',
    'VPN Bypass', 'LynxPrompt', 'akou', 'Biblical Atlas', 'Radares Anunciados',
    'tailscale-rs and tailscaled-rs', 'Wayback-Archive', 'Wayback-Diff', 'Way-CMS',
    'GPL-3.0-or-later', 'AGPL-3.0-or-later', 'GPL-3.0', 'MIT', 'BSD-3-Clause',
    'GPL-3.0, MIT', 'GPL-3.0-or-later, MIT', 'GPL-3.0, AGPL-3.0', 'CC0-1.0, GPL-3.0-or-later',
    'Hostinger VPS', 'Railway', 'Seeed Studio', 'feed.xml',
}

# Language switcher accessible label (English key translated in each catalog).
LANG_SWITCH_LABEL = 'Language'

MONTH_NAMES_EN = [
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
]

GLOBE_SVG = (
    '<svg class="lang-icon" viewBox="0 0 24 24" width="16" height="16" '
    'fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true" focusable="false">'
    '<circle cx="12" cy="12" r="9"/>'
    '<path d="M3 12h18M12 3a14 14 0 0 1 0 18M12 3a14 14 0 0 0 0 18"/>'
    '</svg>'
)


def is_non_translatable(text):
    """Return True if a normalized string should stay verbatim and not require a catalog entry."""
    plain = re.sub(r'<[^>]+>', '', text).strip()
    if not plain:
        return True
    if plain in DO_NOT_TRANSLATE:
        return True
    if re.fullmatch(r'[\d\s.,%+\-–—/×()]+', plain):
        return True
    # Pure repo slug / handle / domain / email (no spaces, lowercase/hyphen/dot/at)
    if ' ' not in plain and (
        plain.startswith('@')
        or '@' in plain
        or re.fullmatch(r'[a-z0-9][a-z0-9._/-]*', plain)
    ):
        # Allow single lowercase English words like "projects" if purely alphabetic
        if not re.fullmatch(r'[a-z]+', plain):
            return True
    return False


class Node:
    __slots__ = ('kind', 'tag', 'attrs', 'children', 'text', 'self_closing')

    def __init__(self, kind, tag=None, attrs=None, text='', self_closing=False):
        self.kind = kind  # 'element', 'text', 'comment', 'decl'
        self.tag = tag
        self.attrs = list(attrs) if attrs else []
        self.children = []
        self.text = text
        self.self_closing = self_closing

    def get_attr(self, name):
        for k, v in self.attrs:
            if k == name:
                return v
        return None

    def set_attr(self, name, value):
        for i, (k, _) in enumerate(self.attrs):
            if k == name:
                self.attrs[i] = (name, value)
                return
        self.attrs.append((name, value))

    def remove_attr(self, name):
        self.attrs = [(k, v) for k, v in self.attrs if k != name]


class TreeParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.root = Node('element', '__root__')
        self.stack = [self.root]

    def handle_decl(self, decl):
        self.stack[-1].children.append(Node('decl', text=f'<!{decl}>'))

    def handle_comment(self, data):
        self.stack[-1].children.append(Node('comment', text=f'<!--{data}-->'))

    def handle_starttag(self, tag, attrs):
        n = Node('element', tag, attrs)
        self.stack[-1].children.append(n)
        if tag not in VOID_TAGS:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        n = Node('element', tag, attrs, self_closing=True)
        self.stack[-1].children.append(n)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        self.stack[-1].children.append(Node('text', text=data))

    def handle_entityref(self, name):
        self.stack[-1].children.append(Node('text', text=f'&{name};'))

    def handle_charref(self, name):
        self.stack[-1].children.append(Node('text', text=f'&#{name};'))


def parse_html(text):
    p = TreeParser()
    p.feed(text)
    p.close()
    return p.root


def render_attrs(attrs):
    out = []
    for k, v in attrs:
        if v is None:
            out.append(f' {k}')
        else:
            escaped = html.escape(html.unescape(v), quote=True)
            out.append(f' {k}="{escaped}"')
    return ''.join(out)


def render_node(node):
    if node.kind == 'text':
        return node.text
    if node.kind in ('comment', 'decl'):
        return node.text
    if node.tag == '__root__':
        return ''.join(render_node(c) for c in node.children)
    attr_s = render_attrs(node.attrs)
    if node.tag in VOID_TAGS:
        return f'<{node.tag}{attr_s}>'
    if node.self_closing:
        return f'<{node.tag}{attr_s}/>'
    inner = ''.join(render_node(c) for c in node.children)
    return f'<{node.tag}{attr_s}>{inner}</{node.tag}>'


def _is_container_li(node, parent):
    """Treat repo-list, post-list, and footer nav list items as containers so inner items translate cleanly."""
    if node.tag != 'li' or parent is None:
        return False
    pclass = (parent.get_attr('class') or '').split()
    if 'repo-list' in pclass or 'post-list' in pclass:
        return True
    # Pure single-link list item like <li><a href="...">About</a></li>
    non_ws = [c for c in node.children if not (c.kind == 'text' and not c.text.strip())]
    if len(non_ws) == 1 and non_ws[0].kind == 'element' and non_ws[0].tag == 'a':
        return True
    return False


def _is_single_link_block(node):
    """If a leaf block like <dd> or <p class='post-back'> only wraps one <a>, recurse into <a>."""
    non_ws = [c for c in node.children if not (c.kind == 'text' and not c.text.strip())]
    return len(non_ws) == 1 and non_ws[0].kind == 'element' and non_ws[0].tag == 'a'


def _extract_segment(node):
    """Serialize node.children into a normalized key + placeholder map for reconstruction."""
    parts = []
    counts = {}
    placeholders = {}  # name -> ('void', raw_html) or ('wrap', tag, attrs)

    def walk(n):
        if n.kind == 'text':
            parts.append(html.unescape(n.text))
            return
        if n.kind != 'element':
            return
        if n.tag in ('code', 'svg', 'time', 'br'):
            counts[n.tag] = counts.get(n.tag, 0) + 1
            pname = f'{n.tag}{counts[n.tag]}'
            placeholders[pname] = ('void', render_node(n))
            parts.append(f'<{pname}/>')
            return
        counts[n.tag] = counts.get(n.tag, 0) + 1
        idx = counts[n.tag]
        if n.tag == 'a' or n.attrs or idx > 1:
            pname = f'{n.tag}{idx}'
        else:
            pname = n.tag
        # Ensure uniqueness if plain tag name was already used
        if pname in placeholders:
            pname = f'{n.tag}{idx}'
        placeholders[pname] = ('wrap', n.tag, n.attrs)
        parts.append(f'<{pname}>')
        for c in n.children:
            walk(c)
        parts.append(f'</{pname}>')

    for c in node.children:
        walk(c)

    raw = re.sub(r'\s+', ' ', ''.join(parts)).strip()

    # Preserve leading/trailing void SVG icons outside the translation key
    lead_svgs = []
    while True:
        m = re.match(r'^<(svg\d+)/>\s*', raw)
        if not m:
            break
        lead_svgs.append(placeholders.pop(m.group(1))[1])
        raw = raw[m.end():]
    trail_svgs = []
    while True:
        m = re.search(r'\s*<(svg\d+)/>$', raw)
        if not m:
            break
        trail_svgs.insert(0, placeholders.pop(m.group(1))[1])
        raw = raw[:m.start()]

    return raw.strip(), placeholders, ''.join(lead_svgs), ''.join(trail_svgs)


def _apply_segment(translated, placeholders, lead_html, trail_html):
    """Reconstruct HTML from a translated segment and its placeholder map."""
    token_re = re.compile(r'<(/?)([a-z]+\d*)(/?)>')
    out = [lead_html]
    pos = 0
    for m in token_re.finditer(translated):
        out.append(html.escape(translated[pos:m.start()], quote=False))
        closing, pname, self_close = m.group(1), m.group(2), m.group(3)
        info = placeholders.get(pname)
        if info is None:
            out.append(html.escape(m.group(0), quote=False))
        elif info[0] == 'void' and self_close:
            out.append(info[1])
        elif info[0] == 'wrap':
            _, tag, attrs = info
            if closing:
                out.append(f'</{tag}>')
            else:
                out.append(f'<{tag}{render_attrs(attrs)}>')
        pos = m.end()
    out.append(html.escape(translated[pos:], quote=False))
    out.append(trail_html)
    return ''.join(out)


def placeholder_signature(text):
    """Return sorted list of placeholder tokens in a segment for validation."""
    return sorted(re.findall(r'</?[a-z]+\d*/?>', text))


def walk_translatable(node, catalog=None, keys_out=None, parent=None, grandparent=None):
    """Walk DOM tree: collect keys into keys_out and/or apply translations from catalog."""
    if node.kind != 'element' or node.tag in SKIP_TRANSLATE_TAGS:
        return
    if node.tag == 'details' and 'lang-switch' in (node.get_attr('class') or '').split():
        return
    # Never translate GitHub repository names in <ul class="repo-list"><li><a>repo</a>
    if (
        node.tag == 'a'
        and parent is not None
        and parent.tag == 'li'
        and grandparent is not None
        and 'repo-list' in (grandparent.get_attr('class') or '').split()
    ):
        return
    # Recurse into <ul class="post-list"><li><a> so <time>, <b>, <span> share keys with the post.
    if (
        node.tag == 'a'
        and parent is not None
        and parent.tag == 'li'
        and grandparent is not None
        and 'post-list' in (grandparent.get_attr('class') or '').split()
    ):
        for c in node.children:
            walk_translatable(c, catalog, keys_out, node, parent)
        return

    # 1. Translatable attributes
    if node.tag == 'meta':
        name = node.get_attr('name') or node.get_attr('property') or ''
        if name in ('description', 'og:title', 'og:description'):
            val = html.unescape(node.get_attr('content') or '').strip()
            if val and not is_non_translatable(val):
                if keys_out is not None:
                    keys_out.add(val)
                if catalog is not None and val in catalog:
                    node.set_attr('content', catalog[val])
    elif node.tag == 'img':
        alt = html.unescape(node.get_attr('alt') or '').strip()
        if alt and not is_non_translatable(alt):
            if keys_out is not None:
                keys_out.add(alt)
            if catalog is not None and alt in catalog:
                node.set_attr('alt', catalog[alt])

    for attr_name in ('aria-label', 'data-label-details', 'data-label-all', 'data-label-browser'):
        val = node.get_attr(attr_name)
        if val is not None:
            val_u = html.unescape(val).strip()
            if val_u and not is_non_translatable(val_u):
                if keys_out is not None:
                    keys_out.add(val_u)
                if catalog is not None and val_u in catalog:
                    node.set_attr(attr_name, catalog[val_u])

    # 2. Leaf block elements
    if node.tag in LEAF_BLOCK_TAGS:
        if _is_container_li(node, parent) or _is_single_link_block(node):
            for c in node.children:
                walk_translatable(c, catalog, keys_out, node, parent)
            return
        seg, placeholders, lead, trail = _extract_segment(node)
        if seg and not is_non_translatable(seg):
            if keys_out is not None:
                keys_out.add(seg)
            if catalog is not None and seg in catalog:
                rebuilt = _apply_segment(catalog[seg], placeholders, lead, trail)
                node.children = parse_html(rebuilt).children
        return

    # 3. Standalone inline/div elements with direct text and no block children
    if node.tag in ('a', 'b', 'span', 'em', 'div'):
        has_block_child = any(
            c.kind == 'element' and c.tag not in INLINE_TAGS for c in node.children
        )
        has_direct_text = any(
            c.kind == 'text' and c.text.strip() for c in node.children
        )
        if not has_block_child and (node.tag != 'div' or has_direct_text):
            seg, placeholders, lead, trail = _extract_segment(node)
            if seg and not is_non_translatable(seg):
                if keys_out is not None:
                    keys_out.add(seg)
                if catalog is not None and seg in catalog:
                    rebuilt = _apply_segment(catalog[seg], placeholders, lead, trail)
                    node.children = parse_html(rebuilt).children
            return

    for c in node.children:
        walk_translatable(c, catalog, keys_out, node, parent)


def extract_projects_js_strings(js_text):
    """Extract translatable category, tagline, summary strings from assets/js/projects.js."""
    found = set()
    for field in ('category', 'tagline', 'summary'):
        for m in re.finditer(rf"{field}:\s*'((?:\\'|[^'])*)'", js_text):
            s = m.group(1).replace("\\'", "'")
            if s and not is_non_translatable(s):
                found.add(s)
    return found


def translate_projects_js(js_text, catalog):
    """Produce a localized copy of assets/js/projects.js using catalog."""
    def repl(m):
        prefix, raw_val = m.group(1), m.group(2)
        val = raw_val.replace("\\'", "'")
        tr = catalog.get(val, val)
        escaped = tr.replace('\\', '\\\\').replace("'", "\\'")
        return f"{prefix}'{escaped}'"

    out = js_text
    for field in ('category', 'tagline', 'summary'):
        out = re.sub(rf"({field}:\s*)'((?:\\'|[^'])*)'", repl, out)
    return out


def canonical_url(rel_path_posix, lang_path='en'):
    """Return canonical https://owndata.club/... URL for a page relative path."""
    p = rel_path_posix
    if p == 'index.html':
        p = ''
    elif p.endswith('/index.html'):
        p = p[:-len('index.html')]
    if lang_path == 'en':
        return SITE_URL + p
    return f'{SITE_URL}{lang_path}/{p}'


def hreflang_block(rel_path_posix, lang_path):
    """Return canonical + all 20 hreflang + x-default <link> tags."""
    lines = [f'<link rel="canonical" href="{canonical_url(rel_path_posix, lang_path)}">']
    for lp, bcp47, _, _ in LANGUAGES:
        lines.append(f'<link rel="alternate" hreflang="{bcp47}" href="{canonical_url(rel_path_posix, lp)}">')
    lines.append(f'<link rel="alternate" hreflang="x-default" href="{canonical_url(rel_path_posix, "en")}">')
    return '\n'.join(lines)


def relative_url_between(from_file_posix, to_file_posix):
    """Compute relative URL from one HTML file to another, using trailing slash for index.html."""
    from_dir = posixpath.dirname(from_file_posix) or '.'
    rel = posixpath.relpath(to_file_posix, from_dir)
    if rel == 'index.html':
        return './'
    if rel.endswith('/index.html'):
        return rel[:-len('index.html')]
    return rel


def build_lang_switcher(rel_path_posix, current_lang_path, catalog=None):
    """Build an accessible, zero-JS <details class='lang-switch'> switcher for this page."""
    cur_file = rel_path_posix if current_lang_path == 'en' else f'{current_lang_path}/{rel_path_posix}'
    _, cur_name, _ = LANG_BY_PATH[current_lang_path]
    label = (catalog.get(LANG_SWITCH_LABEL, LANG_SWITCH_LABEL) if catalog else LANG_SWITCH_LABEL)
    items = []
    for lp, bcp47, native_name, _ in LANGUAGES:
        target_file = rel_path_posix if lp == 'en' else f'{lp}/{rel_path_posix}'
        href = relative_url_between(cur_file, target_file)
        cur_attr = ' aria-current="true"' if lp == current_lang_path else ''
        items.append(
            f'<li><a href="{html.escape(href, quote=True)}" hreflang="{bcp47}" lang="{bcp47}"{cur_attr}>'
            f'{html.escape(native_name)}</a></li>'
        )
    return (
        f'<details class="lang-switch">'
        f'<summary aria-label="{html.escape(label, quote=True)}">{GLOBE_SVG}<span>{html.escape(cur_name)}</span></summary>'
        f'<ul class="lang-menu" aria-label="{html.escape(label, quote=True)}">{"".join(items)}</ul>'
        f'</details>'
    )


def rewrite_localized_urls(root, rel_path_posix, lang_path):
    """Rewrite asset URLs in a localized page (<lang>/...) to point at root shared assets."""
    page_dir = posixpath.dirname(rel_path_posix)

    def rewrite_ref(ref, is_projects_js=False):
        if not ref or ref.startswith(('#', 'mailto:', 'tel:', 'data:', '/', 'http://', 'https://', '//')):
            return ref
        # Split query/fragment
        base, sep, rest = ref.partition('#')
        suffix = sep + rest
        base, qsep, qrest = base.partition('?')
        suffix = qsep + qrest + suffix
        if not base:
            return ref
        resolved = posixpath.normpath(posixpath.join(page_dir, base))
        if is_projects_js and resolved == 'assets/js/projects.js':
            return f'../{base[:-3]}-{lang_path}.js{suffix}'
        if resolved.startswith(('assets/', 'blog/images/')) or resolved == 'blog/feed.xml':
            if resolved == 'blog/feed.xml' and page_dir == 'blog':
                return f'../../blog/feed.xml{suffix}'
            if resolved.startswith('blog/images/') and page_dir.startswith('blog/'):
                return f'../../../{resolved}{suffix}'
            return f'../{base}{suffix}'
        return ref

    def walk(n):
        if n.kind != 'element':
            return
        if n.tag == 'script':
            src = n.get_attr('src')
            if src:
                n.set_attr('src', rewrite_ref(src, is_projects_js=True))
        else:
            for attr in ('href', 'src'):
                val = n.get_attr(attr)
                if val:
                    n.set_attr(attr, rewrite_ref(val))
        for c in n.children:
            walk(c)

    walk(root)


def localize_dates(root, catalog):
    """Localize <time datetime="YYYY-MM-DD">4 December 2026</time> month names."""
    def walk(n):
        if n.kind != 'element':
            return
        if n.tag == 'time' and n.get_attr('datetime'):
            txt = ''.join(c.text for c in n.children if c.kind == 'text').strip()
            for m_en in MONTH_NAMES_EN:
                if m_en in txt and m_en in catalog:
                    new_txt = txt.replace(m_en, catalog[m_en])
                    n.children = [Node('text', text=html.escape(new_txt, quote=False))]
                    break
            return
        for c in n.children:
            walk(c)

    walk(root)


def inject_head_and_switcher(root, rel_path_posix, lang_path, catalog=None):
    """Set html lang/dir/data-asset-root, inject canonical+hreflang, and inject language switcher."""
    bcp47, _, direction = LANG_BY_PATH[lang_path]

    def find_first(n, tag, cls=None):
        if n.kind == 'element' and n.tag == tag:
            if cls is None or cls in (n.get_attr('class') or '').split():
                return n
        for c in n.children:
            res = find_first(c, tag, cls)
            if res is not None:
                return res
        return None

    html_el = find_first(root, 'html')
    if html_el is not None:
        html_el.set_attr('lang', bcp47)
        if direction == 'rtl':
            html_el.set_attr('dir', 'rtl')
        else:
            html_el.remove_attr('dir')
        if lang_path != 'en':
            data_root = html_el.get_attr('data-root')
            if data_root is not None:
                html_el.set_attr('data-asset-root', '../' + data_root)

    head_el = find_first(root, 'head')
    if head_el is not None:
        links_nodes = parse_html('\n' + hreflang_block(rel_path_posix, lang_path) + '\n').children
        head_el.children.extend(links_nodes)

    header_el = find_first(root, 'header', 'club-header')
    if header_el is not None:
        wrap_el = find_first(header_el, 'div', 'wrap')
        if wrap_el is not None:
            sw_nodes = parse_html('\n    ' + build_lang_switcher(rel_path_posix, lang_path, catalog) + '\n  ').children
            wrap_el.children.extend(sw_nodes)

    # Update 404.html home link and script for localized 404 pages
    if rel_path_posix == '404.html' and lang_path != 'en':
        def patch_404(n):
            if n.kind == 'element':
                if n.tag == 'a' and n.get_attr('id') == 'home':
                    n.set_attr('href', f'/{lang_path}/')
                elif n.tag == 'script':
                    for c in n.children:
                        if c.kind == 'text' and '/OwnDataClub/' in c.text:
                            c.text = c.text.replace(
                                "href = '/OwnDataClub/'",
                                f"href = '/OwnDataClub/{lang_path}/'",
                            )
                for c in n.children:
                    patch_404(c)
        patch_404(root)


def load_catalog(repo_root, lang_path):
    """Load i18n/<lang>.json as a dict."""
    path = Path(repo_root) / 'i18n' / f'{lang_path}.json'
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding='utf-8'))


def required_site_keys(site_dir, repo_root):
    """Extract the full set of required English keys from the English pages in site_dir + projects.js."""
    site = Path(site_dir)
    keys = set()
    keys.add(LANG_SWITCH_LABEL)
    for m in MONTH_NAMES_EN:
        keys.add(m)

    proj_js = Path(repo_root) / 'assets' / 'js' / 'projects.js'
    keys |= extract_projects_js_strings(proj_js.read_text(encoding='utf-8'))

    non_en_dirs = {lp for lp, _, _, _ in NON_EN_LANGUAGES}
    for page in sorted(site.rglob('*.html')):
        rel = page.relative_to(site)
        if rel.parts and rel.parts[0] in non_en_dirs:
            continue
        root = parse_html(page.read_text(encoding='utf-8'))
        walk_translatable(root, catalog=None, keys_out=keys)
    return keys
