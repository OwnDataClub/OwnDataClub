# Custom domain

The site is live at https://owndata.club/. GitHub Pages answers every `owndataclub.github.io/OwnDataClub/` URL with a 301 to the same path on owndata.club, missing pages included.

Page links and asset paths are relative, so the pages also work under a subpath such as `/OwnDataClub/`. The one exception is the language menu on the 404 pages: a 404 page is served at any depth, so its menu links start at the domain root.

## Steps, once the DNS records resolve

1. Point the apex domain at GitHub Pages with four `A` records (185.199.108.153, 185.199.109.153, 185.199.110.153 and 185.199.111.153) and, if you want IPv6, the four `AAAA` records from the GitHub Pages documentation. Add a `CNAME` record for `www` to `geiserx.github.io`.
2. Add a file named `CNAME` at the root of this repository that holds one line: `owndata.club`. The Pages workflow copies it into the published site.
3. In the repository settings, under Pages, enter `owndata.club` as the custom domain and turn on "Enforce HTTPS" once the certificate is issued.
4. Check that https://owndata.club/ and https://owndata.club/about/ answer 200.

The `og:image` tags already use https://owndata.club/assets/brand/og-1200x630.png, so link previews work once the domain is live.
