# Writing a post

Write the English post in `blog/posts/` and add its translations to the catalogs in `i18n/`. The site publishes the post when the changes reach `main`. Drafts need only the Markdown file.

## The file

Name it `YYYY-MM-DD-slug.md`, such as `2026-12-04-why-self-host.md`. The part after the date becomes the address: `https://owndata.club/blog/why-self-host/`.

Start the file with this front matter:

```markdown
---
title: Why we self-host
date: 2026-12-04
description: One or two sentences for the blog list, link previews and the feed.
cover: ../images/why-self-host.jpg
draft: true
---

The post starts here, in normal Markdown.
```

- `title`, `date` and `description` are required. The build stops with an error if one is missing.
- `cover` is optional. It shows above the post and in link previews.
- `draft: true` keeps the post off the site. Remove the line, or set it to `false`, to publish.

## Images

Put images in `blog/images/`. In the post, link them as `../images/name.jpg`. The same path works in the GitHub preview of the file and on the site. Keep images under 1400 px wide.

## From a phone or the browser

1. Open https://github.com/OwnDataClub/OwnDataClub/tree/main/blog/posts and choose **Add file**, then **Create new file**.
2. Type the file name and the post, then choose **Commit changes** and **Create a new branch** and open a pull request.
3. For a published post, add the translations described below to the same branch.
4. Merge the pull request once the checks pass. The site shows the post a minute or two later.

To upload an image, open `blog/images/` and choose **Add file**, then **Upload files**, in the same branch.

## Preview on your computer

Install the one dependency once with `pip install -r .github/scripts/requirements.txt`. Then run:

```bash
python3 .github/scripts/build-site.py && python3 -m http.server -d _site 8000
```

Open http://localhost:8000/blog/. Drafts do not show in the preview either. Set `draft: false` while you look, and set it back before you commit if the post is not ready.

## Translations

Published posts are built in all 20 languages from the English Markdown file and the JSON catalogs in `i18n/<lang>.json`. When you publish a post (`draft: false`), add translations for its title, description, headings, paragraphs and image alt text to each file in `i18n/`. Run `python3 .github/scripts/build-site.py --extract-keys` to list every translatable string, and `python3 .github/scripts/check-site.py _site` to verify no language is missing a key. Keep inline placeholders (`<a1>...</a1>`, `<code1/>`, `<strong>...</strong>`, `<em>...</em>`) unchanged. Draft posts are skipped and need no translations until published.

## What the build makes

`.github/scripts/build-site.py` runs in the Pages workflow. It copies the site into `_site/`, renders each post that is not a draft into `blog/<slug>/index.html`, writes `blog/index.html` (newest post first) and the English Atom feed `blog/feed.xml`, and generates the 19 translated versions under `_site/<lang>/` from `i18n/<lang>.json`. `check-site.py _site` then checks every link, image, hreflang tag and translation across all 20 languages.
