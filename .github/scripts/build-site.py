#!/usr/bin/env python3
"""Builds the published site into _site/ (or the folder given with --out).

- Copies the hand-written pages and assets as they are.
- Renders every post in blog/posts/*.md into blog/<slug>/index.html, with the site's header and footer.
- Writes blog/index.html (newest first) and the Atom feed blog/feed.xml.

Posts whose front matter says `draft: true` are skipped. The only dependency is
Python-Markdown, pinned in .github/scripts/requirements.txt.
"""
import argparse
import html
import re
import shutil
import sys
from datetime import date, datetime, timezone
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parents[2]
SITE_URL = 'https://owndata.club/'
PUBLISHED = ['index.html', '404.html', 'CNAME', 'about', 'assets', 'support', 'projects']
TEMPLATE = ROOT / 'templates' / 'blog.html'
REQUIRED = ('title', 'date', 'description')


def fail(msg):
    print(f'build-site: {msg}', file=sys.stderr)
    sys.exit(1)


def front_matter(path):
    """Reads the `---` block at the top of a post. Values are plain strings, or true/false."""
    text = path.read_text(encoding='utf-8')
    m = re.match(r'^---[ \t]*\r?\n(.*?)\r?\n---[ \t]*(?:\r?\n|$)(.*)$', text, re.S)
    if not m:
        fail(f'{path.relative_to(ROOT)}: the post must start with a --- front matter block')
    meta = {}
    for n, line in enumerate(m.group(1).splitlines(), 2):
        if not line.strip() or line.lstrip().startswith('#'):
            continue
        k, sep, v = line.partition(':')
        if not sep:
            fail(f'{path.relative_to(ROOT)}:{n}: expected "key: value", got {line!r}')
        v = v.strip()
        if len(v) >= 2 and v[0] == v[-1] and v[0] in '"\'':
            v = v[1:-1]
        elif v.lower() in ('true', 'false'):
            v = v.lower() == 'true'
        meta[k.strip().lower()] = v
    for k in REQUIRED:
        if not meta.get(k):
            fail(f'{path.relative_to(ROOT)}: front matter needs "{k}"')
    try:
        meta['date'] = date.fromisoformat(str(meta['date']))
    except ValueError:
        fail(f'{path.relative_to(ROOT)}: date must look like 2026-12-04')
    return meta, m.group(2)


def slug_of(path):
    return re.sub(r'^\d{4}-\d{2}-\d{2}-', '', path.stem)


def page(root, title, description, body, og_image=None):
    out = TEMPLATE.read_text(encoding='utf-8')
    values = {
        'ROOT': root,
        'TITLE': html.escape(title),
        'DESCRIPTION': html.escape(description),
        'OG_IMAGE': og_image or SITE_URL + 'assets/brand/og-1200x630.png',
        'BODY': body,
    }
    for k, v in values.items():
        out = out.replace('{{' + k + '}}', v)
    return out


def nice_date(d):
    return f'{d.day} {d.strftime("%B %Y")}'


def build(out):
    # Never delete the checkout: the output must be _site/ or a folder outside the repository.
    if out != ROOT / '_site' and (out == ROOT or ROOT.is_relative_to(out) or out.is_relative_to(ROOT)):
        fail(f'--out {out} overlaps the repository; use _site/ or a folder outside it')
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    for name in PUBLISHED:
        src = ROOT / name
        if src.is_dir():
            shutil.copytree(src, out / name)
        elif src.exists():
            shutil.copy2(src, out / name)
    (out / '.nojekyll').touch()

    blog = out / 'blog'
    blog.mkdir()
    if (ROOT / 'blog' / 'images').is_dir():
        shutil.copytree(ROOT / 'blog' / 'images', blog / 'images')

    posts = []
    seen = {}
    for path in sorted((ROOT / 'blog' / 'posts').glob('*.md')):
        meta, text = front_matter(path)
        if meta.get('draft') is True:
            print(f'skip draft {path.name}')
            continue
        slug = slug_of(path)
        if slug in seen:
            fail(f'{path.name} and {seen[slug]} give the same address /blog/{slug}/')
        seen[slug] = path.name
        posts.append((meta, slug, markdown.markdown(text, extensions=['extra', 'sane_lists'], output_format='html')))
    posts.sort(key=lambda p: (p[0]['date'], p[1]), reverse=True)

    for meta, slug, content in posts:
        cover = meta.get('cover')
        cover_html = f'<img class="post-cover" src="{html.escape(cover)}" alt="">' if cover else ''
        og = None
        if cover and not re.match(r'^[a-z]+://', cover):
            og = SITE_URL + 'blog/' + cover.removeprefix('../')
        body = (
            f'<article class="post wrap">\n<p class="post-date"><time datetime="{meta["date"]}">{nice_date(meta["date"])}</time></p>\n'
            f'<h1>{html.escape(meta["title"])}</h1>\n<p class="post-lede">{html.escape(meta["description"])}</p>\n'
            f'{cover_html}\n<div class="post-body">\n{content}\n</div>\n'
            '<p class="post-back"><a href="../">&larr; All posts</a></p>\n</article>'
        )
        d = blog / slug
        d.mkdir()
        (d / 'index.html').write_text(page('../../', meta['title'], meta['description'], body, og), encoding='utf-8')

    if posts:
        items = '\n'.join(
            f'<li><a href="{slug}/"><time datetime="{m["date"]}">{nice_date(m["date"])}</time>'
            f'<b>{html.escape(m["title"])}</b><span>{html.escape(m["description"])}</span></a></li>'
            for m, slug, _ in posts)
        listing = f'<ul class="post-list">\n{items}\n</ul>'
    else:
        listing = '<p class="post-empty">No posts yet. Join the Discord to hear when the first one is out.</p>'
    body = (
        '<section class="a-hero"><div class="wrap"><h1>Blog</h1>'
        '<p class="a-lede">Notes on self-hosting, and news from the club\'s projects. '
        'Follow it in a feed reader: <a href="feed.xml">feed.xml</a>.</p></div></section>\n'
        f'<div class="wrap">\n{listing}\n</div>'
    )
    (blog / 'index.html').write_text(page('../', 'Blog', 'Notes on self-hosting and news from the OwnDataClub projects.', body), encoding='utf-8')

    updated = (datetime.combine(posts[0][0]['date'], datetime.min.time(), timezone.utc) if posts
               else datetime(2026, 12, 4, tzinfo=timezone.utc)).isoformat()
    entries = ''.join(
        f'  <entry xml:base="{SITE_URL}blog/{slug}/">\n'
        f'    <title>{html.escape(m["title"])}</title>\n'
        f'    <link href="{SITE_URL}blog/{slug}/"/>\n'
        f'    <id>{SITE_URL}blog/{slug}/</id>\n'
        f'    <updated>{datetime.combine(m["date"], datetime.min.time(), timezone.utc).isoformat()}</updated>\n'
        f'    <summary>{html.escape(m["description"])}</summary>\n'
        f'    <content type="html">{html.escape(c)}</content>\n'
        '  </entry>\n'
        for m, slug, c in posts)
    (blog / 'feed.xml').write_text(
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<feed xmlns="http://www.w3.org/2005/Atom">\n'
        '  <title>OwnDataClub blog</title>\n'
        f'  <link href="{SITE_URL}blog/"/>\n'
        f'  <link rel="self" href="{SITE_URL}blog/feed.xml"/>\n'
        f'  <id>{SITE_URL}blog/</id>\n'
        f'  <updated>{updated}</updated>\n'
        '  <author><name>OwnDataClub</name></author>\n'
        f'{entries}</feed>\n', encoding='utf-8')
    print(f'built {out} with {len(posts)} posts')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=str(ROOT / '_site'))
    build(Path(ap.parse_args().out).resolve())
