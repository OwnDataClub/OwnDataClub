#!/usr/bin/env python3
"""Checks the built site without a browser.

Usage: python3 .github/scripts/check-site.py [folder]
Run it on the output of build-site.py (_site by default), because the blog and localized pages exist only there.

- Every relative href and src in every HTML page points at a file that exists.
- Every project in assets/js/projects.js has projects/<slug>/index.html and its image.
- Every project page in projects/ has an entry in projects.js.
- Pages can load the self-hosted Umami script. Other scripts, styles, fonts and images stay on the site.
- No {{PLACEHOLDER}} from the template is left in a published page.
- Every English translatable string has a non-empty translation with matching placeholders in every i18n/<lang>.json.
- Every page exists in all 20 languages with the right <html lang> (and dir="rtl" for Arabic),
  canonical link, 20 same-page language choices, and all 20 + x-default hreflang links.
- Internal links stay in the selected language and external link destinations remain unchanged.

Exits 1 and prints each problem when something is wrong.
"""
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import i18n

REPO = Path(__file__).resolve().parents[2]
ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / '_site'
if not (ROOT / 'index.html').exists():
    sys.exit(f'check-site: {ROOT} has no index.html. Run python3 .github/scripts/build-site.py first.')
SKIP_DIRS = {'.git', '.github', 'templates', 'node_modules', '.beads', '_site'}
NON_EN_PATHS = {lp for lp, _, _, _ in i18n.NON_EN_LANGUAGES}
problems = []


class PageInspector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.html_lang = None
        self.html_dir = None
        self.canonicals = []
        self.hreflangs = []
        self.languages = []
        self.in_switcher = False
        self.links = []

    def handle_endtag(self, tag):
        if tag == 'details':
            self.in_switcher = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'html':
            self.html_lang = a.get('lang')
            self.html_dir = a.get('dir')
        elif tag == 'link':
            rel = a.get('rel', '')
            if rel == 'canonical' and a.get('href'):
                self.canonicals.append(a['href'])
            elif rel == 'alternate' and a.get('hreflang') and a.get('href'):
                self.hreflangs.append((a['hreflang'], a['href']))
        elif tag == 'details' and 'lang-switch' in a.get('class', '').split():
            self.in_switcher = True
        elif tag == 'a' and a.get('href'):
            if self.in_switcher:
                self.languages.append((a.get('lang'), a.get('hreflang'), a['href'], a.get('aria-current')))
            else:
                self.links.append(a['href'])
        for key in ('href', 'src'):
            if a.get(key):
                self.refs.append((tag, key, a[key], a.get('rel', '')))


def pages():
    for p in sorted(ROOT.rglob('*.html')):
        if not SKIP_DIRS.intersection(p.relative_to(ROOT).parts):
            yield p


def target_exists(page, ref):
    path = ref.split('#')[0].split('?')[0]
    if not path:
        return True
    t = (page.parent / path).resolve()
    if path.endswith('/') or t.is_dir():
        t = t / 'index.html'
    return t.exists()


all_pages = list(pages())
en_rel_pages = []
page_links = {}

for page in all_pages:
    rel = page.relative_to(ROOT)
    parts = rel.parts
    if parts and parts[0] in NON_EN_PATHS:
        lang_path = parts[0]
        base_rel = Path(*parts[1:])
    else:
        lang_path = 'en'
        base_rel = rel
        en_rel_pages.append(rel)

    expected_bcp47, _, expected_dir = i18n.LANG_BY_PATH[lang_path]
    text = page.read_text(encoding='utf-8')
    if re.search(r'\{\{[A-Z_]+\}\}', text):
        problems.append(f'{rel}: template placeholder left in the page')

    parser = PageInspector()
    parser.feed(text)

    if parser.html_lang != expected_bcp47:
        problems.append(f'{rel}: expected <html lang="{expected_bcp47}">, got {parser.html_lang!r}')
    if expected_dir == 'rtl' and parser.html_dir != 'rtl':
        problems.append(f'{rel}: expected <html dir="rtl"> for {lang_path}')
    if expected_dir == 'ltr' and parser.html_dir == 'rtl':
        problems.append(f'{rel}: unexpected dir="rtl" for {lang_path}')

    expected_canon = i18n.canonical_url(base_rel.as_posix(), lang_path)
    if parser.canonicals != [expected_canon]:
        problems.append(f'{rel}: canonical {parser.canonicals!r} != [{expected_canon!r}]')
    targets = {code: i18n.canonical_url(base_rel.as_posix(), lp) for lp, code, _, _ in i18n.LANGUAGES}
    expected_alternates = {**targets, 'x-default': targets['en']}
    if Counter(parser.hreflangs) != Counter(expected_alternates.items()):
        problems.append(f'{rel}: missing, duplicate or incorrect hreflang links')
    actual_switch = Counter((lang, code, urljoin(expected_canon, href), current)
                            for lang, code, href, current in parser.languages)
    expected_switch = Counter((code, code, url, 'true' if code == expected_bcp47 else None)
                              for code, url in targets.items())
    if actual_switch != expected_switch:
        problems.append(f'{rel}: language switcher does not link to every version of this page')
    page_links[rel] = parser.links

    for tag, key, ref, rel_attr in parser.refs:
        if ref.startswith(('mailto:', 'tel:', 'data:', '#')):
            continue
        if re.match(r'^[a-z]+://', ref) or ref.startswith('//'):
            # Umami is hosted on a separate server that the site owner runs.
            if (tag, key, ref) == ('script', 'src', 'https://umami.geiser.cloud/script.js'):
                continue
            # Links to other sites are fine. Keep resources on this site.
            loads = tag in ('script', 'img', 'source', 'iframe') or (
                tag == 'link' and rel_attr not in ('canonical', 'alternate')
            )
            if loads and 'owndata.club/assets/brand/og-' not in ref:
                problems.append(f'{rel}: loads a resource from another server: {ref}')
            continue
        if ref.startswith('/'):
            if page.name != '404.html':
                problems.append(f'{rel}: absolute path {ref} breaks under github.io/OwnDataClub/; use a relative path')
            continue
        if tag == 'script' and re.search(r'/js/projects(?:-[a-z]+)?\.js$', ref):
            expected_js = 'projects.js' if lang_path == 'en' else f'projects-{lang_path}.js'
            if Path(ref).name != expected_js:
                problems.append(f'{rel}: expected project data from {expected_js}')
        if not target_exists(page, ref):
            problems.append(f'{rel}: {key}="{ref}" points at nothing')

# Every English page must exist in every non-English language.
for lang_path, _, _, _ in i18n.NON_EN_LANGUAGES:
    for rel in en_rel_pages:
        localized = Path(lang_path) / rel
        if localized not in page_links:
            problems.append(f'{localized} is missing')
            continue
        # Relative page links should stay inside this language. Shared files such as
        # the English Atom feed and all external URLs must keep the original target.
        local_url = i18n.canonical_url(rel.as_posix(), lang_path)
        en_url = i18n.canonical_url(rel.as_posix())
        expected_links = []
        for href in page_links[rel]:
            target = urljoin(en_url, href)
            # Only relative links are localized; an explicit absolute URL is kept as written.
            target_path = target.split('#')[0].split('?')[0][len(i18n.SITE_URL):]
            if (not href.startswith(('http://', 'https://', '//')) and target.startswith(i18n.SITE_URL)
                    and (target_path.endswith(('/', '.html')) or (ROOT / target_path).is_dir())):
                target = i18n.SITE_URL + lang_path + '/' + target[len(i18n.SITE_URL):]
            expected_links.append(target)
        actual_links = [urljoin(local_url, href) for href in page_links[localized]]
        if Counter(actual_links) != Counter(expected_links):
            problems.append(f'{localized}: links differ from the English page or leave the language')

# Check translation catalog completeness and placeholder integrity across all languages.
required_keys = i18n.required_site_keys(ROOT, REPO)
data = (ROOT / 'assets/js/projects.js').read_text(encoding='utf-8')
for lang_path, _, _, _ in i18n.NON_EN_LANGUAGES:
    catalog = i18n.load_catalog(REPO, lang_path)
    if catalog is None:
        problems.append(f'i18n/{lang_path}.json is missing')
        continue
    projects = ROOT / 'assets/js' / f'projects-{lang_path}.js'
    if not projects.is_file():
        problems.append(f'{projects.relative_to(ROOT)} is missing')
    elif projects.read_text(encoding='utf-8') != i18n.translate_projects_js(data, catalog):
        problems.append(f'{projects.relative_to(ROOT)} does not match the catalog and English project list')
    missing = sorted(k for k in required_keys if not catalog.get(k, '').strip())
    if missing:
        sample = ', '.join(repr(k[:60]) for k in missing[:5])
        extra = f' (+{len(missing) - 5} more)' if len(missing) > 5 else ''
        problems.append(f'i18n/{lang_path}.json: {len(missing)} missing translation(s): {sample}{extra}')
    for k in required_keys:
        tr = catalog.get(k)
        if tr and not i18n.valid_placeholders(k, tr):
            problems.append(
                f'i18n/{lang_path}.json: placeholder mismatch or invalid nesting for {k[:60]!r}: '
                f'expected {i18n.placeholder_signature(k)}, got {i18n.placeholder_signature(tr)}'
            )

# The blog index and the feed must exist.
for f in ('blog/index.html', 'blog/feed.xml'):
    if not (ROOT / f).exists():
        problems.append(f'{f} is missing: build-site.py did not write the blog')

# The project list and the project pages must match.
slugs = re.findall(r"slug:\s*'([a-z0-9-]+)'", data)
images = re.findall(r"image:\s*'([^']+)'", data)
if len(slugs) != len(set(slugs)):
    problems.append('assets/js/projects.js: a slug appears twice')
for slug in slugs:
    if not (ROOT / 'projects' / slug / 'index.html').exists():
        problems.append(f'assets/js/projects.js: {slug} has no projects/{slug}/index.html')
for img in images:
    if not (ROOT / img).exists():
        problems.append(f'assets/js/projects.js: image {img} does not exist')
for d in sorted((ROOT / 'projects').iterdir()):
    if d.is_dir() and d.name not in slugs:
        problems.append(f'projects/{d.name}/ has no entry in assets/js/projects.js')

# Visitors without JavaScript get a static list of the projects; keep it in step with the list.
for page, prefix in (('index.html', 'projects/'), ('projects/index.html', '')):
    m = re.search(r'<noscript>(.*?)</noscript>', (ROOT / page).read_text(encoding='utf-8'), re.S)
    listed = re.findall(r'href="' + re.escape(prefix) + r'([a-z0-9-]+)/"', m.group(1) if m else '')
    if sorted(listed) != sorted(slugs):
        problems.append(f'{page}: the <noscript> project list does not match assets/js/projects.js')

for p in problems:
    print(p)
print(f'{len(all_pages)} pages, {len(slugs)} projects, {len(problems)} problems')
sys.exit(1 if problems else 0)
