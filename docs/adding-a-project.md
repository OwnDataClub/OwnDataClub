# Adding a project

A project needs three things: an entry in the list, a page and a screenshot.

1. Add an entry to `assets/js/projects.js`. Copy an existing entry and change each field:
   - `slug`: the folder name, in lower case, such as `vpn-bypass`.
   - `runs`: where it runs, from `Docker`, `macOS` and `Browser`. The home page filters on it.
   - `accent`: the project's colour, as a hex value. Pick one that differs from the colours already in the list.
   - `tagline` and `summary`: one line and one or two sentences, true to the project's README.
   - `image`: the screenshot path, `assets/img/projects/<slug>.jpg`. Leave it out only for a `tier: 'more'` entry.
   - `repo`, `docs` and `site`: the links. Set `site` to `null` when there is no hosted instance.
2. Copy `templates/project.html` to `projects/<slug>/index.html` and replace every `{{FIELD}}`. Take each feature, requirement and command from the project's own README.
3. Save a screenshot as `assets/img/projects/<slug>.jpg`, 1400 px wide. On macOS: `sips -s format jpeg -s formatOptions 82 --resampleWidth 1400 shot.png --out assets/img/projects/<slug>.jpg`.
4. Add a link to the new page in the `<noscript>` list of `index.html` and of `projects/index.html`. Visitors without JavaScript see that list.
5. Add translations for the new English strings to each catalog in `i18n/<lang>.json`. Run `python3 .github/scripts/build-site.py --extract-keys` to list all translatable strings; keep inline placeholders (`<a1>...</a1>`, `<code1/>`, `<b>...</b>`) intact and leave brand names, repository names, URLs and commands untranslated. Translate descriptive labels such as “Music library tools” consistently across the project page, cards and lists for visitors without JavaScript.
6. Run `python3 .github/scripts/build-site.py && python3 .github/scripts/check-site.py _site`. It fails when the list and the pages do not match, when a link or image is missing, when a placeholder is left in the page, when a `<noscript>` list misses a project, or when any language catalog in `i18n/` misses a translation.

The home page and the project index read the list, so they show the new project with no other change.

## The member badge

Every repository that belongs to the club shows the member badge in its README, in the row with its other badges:

[![Member of OwnDataClub](https://owndata.club/assets/badge/member.svg)](https://owndata.club/projects/)

```markdown
[![Member of OwnDataClub](https://owndata.club/assets/badge/member.svg)](https://owndata.club/projects/<slug>/)
```

Replace `<slug>` with the slug of the page that lists the repository, such as `duplicacy` or `awesome-lists`. In an HTML badge row, use the same image and link:

```html
<a href="https://owndata.club/projects/<slug>/"><img src="https://owndata.club/assets/badge/member.svg" alt="Member of OwnDataClub"></a>
```

The badge is `assets/badge/member.svg`: 20 px high like a Shields badge, black, with the club mark. GitHub shows it through its image proxy, so a change to the file can take a few hours to show on README pages.

## Ecosystem pages and the two tiers

`tier` in `assets/js/projects.js` decides where a project shows. Leave it out for a full product: it gets a large card in the top grid. Set `tier: 'more'` for the smaller projects: they get a small card in the "...and more" section and need no screenshot. For such a page, leave `image` out of the entry and delete the whole `<figure class="p-shot">` block from the copied template, or `check-site.py` reports a missing image.

A page can cover a group of repositories, such as the Duplicacy tools. List each repository in the page's "Repositories" section with one line on what it does, taken from its README.
