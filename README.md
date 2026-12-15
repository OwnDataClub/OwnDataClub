<p align="center">
  <img src="docs/images/banner.svg" alt="OwnDataClub" width="100%">
</p>

<h1 align="center">OwnDataClub</h1>

<p align="center">
  <a href="https://github.com/OwnDataClub/OwnDataClub/actions/workflows/ci.yml"><img src="https://img.shields.io/github/actions/workflow/status/OwnDataClub/OwnDataClub/ci.yml?style=flat-square&label=CI" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/github/license/OwnDataClub/OwnDataClub?style=flat-square" alt="License"></a>
</p>

OwnDataClub is the website of owndata.club: the case for self-hosting, and a page for each project we build to keep your data on hardware you control. It is plain HTML, CSS and a little JavaScript, served by GitHub Pages. The Python build renders the blog from Markdown and generates the site in 20 languages.

## Features

- A page for each project, from one template, in the project's own colour. The full products sit at the top: OwnGenome, OwnHealth, Telegram Archive, DeclaRenta, Pumperly, LynxPrompt, akou, the Duplicacy tools and the Wayback Archive tools.
- An "...and more" section with smaller cards: CashPilot, VPN Bypass, the GenieACS tools, tailscale-rs, the ISP software, the music library tools, Biblical Atlas, Radares Anunciados, the Jellyfin tools and the awesome lists.
- A "member of OwnDataClub" badge, `assets/badge/member.svg`, for the README of every member repository.
- One list of projects in `assets/js/projects.js`, which the home page and the project index read.
- A blog with one Markdown file per post in `blog/posts/`, a localized index and a shared English Atom feed. Drafts never publish.
- Available in 20 languages (`en` at the root, plus 19 under `/<lang>/` including right-to-left Arabic), generated at build time from the English HTML and `i18n/<lang>.json` catalogs with a zero-JS language switcher.
- An about page on the initiative and the person who builds it.
- Self-hosted Umami counts pageviews without cookies. The site serves its own fonts and images.
- Dark theme, and layouts that work from a 390 px phone to a wide desktop.

## Quick start

```bash
git clone https://github.com/OwnDataClub/OwnDataClub.git && cd OwnDataClub
pip install -r .github/scripts/requirements.txt
python3 .github/scripts/build-site.py && python3 .github/scripts/check-site.py _site
python3 -m http.server -d _site 8000
```

Open http://localhost:8000. The check script confirms that the build wrote the blog and its feed, that every relative link and image exists, that each project has its page, and that the only external script is the self-hosted Umami tracker. CI runs the same check, and every push to `main` deploys the site to GitHub Pages.

## Documentation

- [Adding a project](docs/adding-a-project.md): one entry in the list, one page from the template, one screenshot
- [Writing a post](docs/writing-a-post.md): one Markdown file, from the GitHub web editor or a local clone
- [Custom domain](docs/custom-domain.md): moving the site from github.io to owndata.club
- [Brand](docs/brand.md): the logo, the colours and the fonts

Edit English pages, posts and project descriptions in the source tree. Run `python3 .github/scripts/build-site.py --extract-keys` to print the required English strings as JSON. Add translations to each catalog in `i18n/`, preserving inline placeholders and brand names. Rebuild and run the check before publishing. It checks catalog coverage, links between languages and the destinations of links on each translated page.

## License

[AGPL-3.0-or-later](LICENSE). The fonts are under the SIL Open Font License 1.1 (`assets/fonts/`). Project screenshots come from each project's own repository.
