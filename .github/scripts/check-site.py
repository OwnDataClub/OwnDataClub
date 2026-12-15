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
  canonical link, and all 20 + x-default hreflang links.

Exits 1 and prints each problem when something is wrong.
"""
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import i18n

REPO = Path(__file__).resolve().parents[2]
ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else REPO / '_site'
if not (ROOT / 'index.html').exists():
    sys.exit(f'check-site: {ROOT} has no index.html. Run python3 .github/scripts/build-site.py first.')
SKIP_DIRS = {'.git', '.github', 'templates', 'node_modules', '.beads', '_site'}
EXPECTED_HREFLANGS = {bcp47 for _, bcp47, _, _ in i18n.LANGUAGES} | {'x-default'}
NON_EN_PATHS = {lp for lp, _, _, _ in i18n.NON_EN_LANGUAGES}
problems = []


class PageInspector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.refs = []
        self.html_lang = None
        self.html_dir = None
        self.canonicals = []
        self.hreflangs = set()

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
                self.hreflangs.add(a['hreflang'])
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
    missing_hl = EXPECTED_HREFLANGS - parser.hreflangs
    if missing_hl:
        problems.append(f'{rel}: missing hreflang links: {sorted(missing_hl)}')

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
        if not target_exists(page, ref):
            problems.append(f'{rel}: {key}="{ref}" points at nothing')

# Every English page must exist in every non-English language, along with projects-<lang>.js.
for lang_path, _, _, _ in i18n.NON_EN_LANGUAGES:
    if not (ROOT / 'assets' / 'js' / f'projects-{lang_path}.js').exists():
        problems.append(f'assets/js/projects-{lang_path}.js is missing')
    for rel in en_rel_pages:
        if not (ROOT / lang_path / rel).exists():
            problems.append(f'{lang_path}/{rel.as_posix()} is missing')

# Check translation catalog completeness and placeholder integrity across all languages.
required_keys = i18n.required_site_keys(ROOT, REPO)
for lang_path, _, _, _ in i18n.NON_EN_LANGUAGES:
    catalog = i18n.load_catalog(REPO, lang_path)
    if catalog is None:
        problems.append(f'i18n/{lang_path}.json is missing')
        continue
    missing = sorted(k for k in required_keys if not catalog.get(k, '').strip())
    if missing:
        sample = ', '.join(repr(k[:60]) for k in missing[:5])
        extra = f' (+{len(missing) - 5} more)' if len(missing) > 5 else ''
        problems.append(f'i18n/{lang_path}.json: {len(missing)} missing translation(s): {sample}{extra}')
    for k in required_keys:
        tr = catalog.get(k)
        if tr and i18n.placeholder_signature(k) != i18n.placeholder_signature(tr):
            problems.append(
                f'i18n/{lang_path}.json: placeholder mismatch for {k[:60]!r}: '
                f'expected {i18n.placeholder_signature(k)}, got {i18n.placeholder_signature(tr)}'
            )

# The blog index and the feed must exist.
for f in ('blog/index.html', 'blog/feed.xml'):
    if not (ROOT / f).exists():
        problems.append(f'{f} is missing: build-site.py did not write the blog')

# The project list and the project pages must match.
data = (ROOT / 'assets/js/projects.js').read_text(encoding='utf-8')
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
