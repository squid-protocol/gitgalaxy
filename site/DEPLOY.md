# Deploying gitgalaxy.io

**Read this before pulling.** The server serves `/var/www/gitgalaxy/site`, a git checkout of this repo. It is hand-deployed
(no CI) and was left on an old commit for months, so a plain `git pull` ships *every* `site/` change since then,
including viewer code nobody has tested on the live box. Always diff first.

Facts about the server (verified 2026-11-20): nginx only, no Flask process (`app.py` is not live), Ubuntu 24.04,
root `/var/www/gitgalaxy/site`, galaxy data in `/var/www/gitgalaxy_data` served at `/data/` and `/museum/`.
Access: `ssh gitgalaxy-io` (key only).

## 1. Back up and look before changing

    ssh gitgalaxy-io 'cd /var/www/gitgalaxy && git fetch origin main && git diff --stat HEAD origin/main -- site | tail -20'
    ssh gitgalaxy-io 'tar czf /root/backups/site-$(date +%F).tgz -C /var/www/gitgalaxy site /etc/nginx/sites-available/gitgalaxy'

## 2. Site files

Either pull (after reading the diff above) or copy only what you reviewed:

    ssh gitgalaxy-io 'cd /var/www/gitgalaxy && git pull --ff-only origin main'

Rollback: `git checkout <old-commit> -- site` in that directory.

## 3. nginx: compression, headers, caching, blocked paths

The server config as deployed on 2026-11-21 is in `site/deploy/nginx/sites-available/gitgalaxy.conf` (a reference copy;
the Certbot lines are managed on the server). To reproduce it on a new box:

    scp site/deploy/nginx/conf.d/gitgalaxy-gzip.conf gitgalaxy-io:/etc/nginx/conf.d/
    scp site/deploy/nginx/snippets/gitgalaxy-security-headers.conf gitgalaxy-io:/etc/nginx/snippets/

Then edit `/etc/nginx/sites-available/gitgalaxy`, keeping every Certbot line, so that it matches the reference copy:

- the headers snippet is included at server level and again inside every location that sets its own `add_header`
  (nginx does not inherit `add_header` into a location that has one);
- `/data/` and `/museum/` get `gzip_static on;` and a one-day `Cache-Control`;
- these are blocked with 404 because nginx serves everything under the web root: dotfiles (except `/.well-known/`),
  `*.py`, `/deploy/`, `/blog/posts/` (blog drafts), `/DEPLOY.md` and `/tools/style_guide.html` (a dev page that loads a CDN);
- the vendored third-party folder gets a one-day `Cache-Control` and the headers snippet (`^~` keeps the `.js` rule from matching it);
- the old `/api/list_galaxies` and `/backend/` blocks are gone (they pointed at a broken link).

Test and reload with an automatic way back (a failed `-t` leaves the running config alone, so always test first):

    ssh gitgalaxy-io 'N=/etc/nginx/sites-available/gitgalaxy; cp -p $N $N.bak && cp $N.new $N && nginx -t && systemctl reload nginx || { cp -p $N.bak $N; echo reverted; }'
    curl -sI https://gitgalaxy.io/ | grep -iE 'strict-transport|x-content|x-frame|referrer|permissions|content-security'

The content-security-policy is **enforced** (since 2026-11-21) and names no external host, because three.js, tween.js and
the fonts are served from the vendor folder next to the page (its README records where each file came from). `'unsafe-inline'` remains for scripts and styles
because the viewer page is a single file with inline code. If a change ever needs a new external host, vendor the file
instead of loosening the policy; a test fails if a page loads from a CDN.
To debug a policy problem without blocking anything, temporarily rename the header to
`Content-Security-Policy-Report-Only` and watch the browser console.

Rollback: restore `/etc/nginx/sites-available/gitgalaxy.bak` (or the tarball from step 1) and reload.

## 4. Refreshed galaxy data

Built on a workstation with the engine at a recorded commit, not on the server. A bundle contains, per galaxy,
`<id>_galaxy.json`, `<id>_galaxy_llm.md`, an audit file when it is 100 MB or smaller, and a pre-compressed `.gz` twin of
each (served by `gzip_static`). It also has `manifest.json`, `PROVENANCE.json` (source repo and commit, scan date and
engine commit for every galaxy) and `SHA256SUMS`. Audits over 100 MB are left out on purpose and their manifest entry
has an empty `auditUrl`, so the viewer shows the button as unavailable instead of linking to a 404.

**Ship the viewer first (or together).** Data from the current engine needs the constellation fix (PR 8803); the old
April viewer throws when you click a star in constellation mode on it.

**Stories are not in the data.** The text and podcast links behind the viewer's Story tab live in `site/stories.json`,
keyed by manifest id. They used to sit inside each scan file, and the November 2026 refresh erased them.
After editing it, run `python site/tools/build_blog.py`: it also writes the plain story pages (`/stories/`) and `llms.txt`.

**Merge into the data directory, do not swap it.** `/var/www/gitgalaxy_data` also holds galaxies that are not in the
manifest (bun, cpython, AppFlowy, ...) which other pages may link to; replacing the directory would remove them.
Upload everything except the manifest first, check the checksums, then upload the manifest last, so visitors never see a
manifest that points at files that have not arrived. Replaced files go to a backup directory. Use `-z`: the JSON
compresses about 16x and an uncompressed upload crawls on a home connection.

    B=/path/to/bundle; D=/var/www/gitgalaxy_data
    rsync -az --partial --chown=www-data:www-data --backup --backup-dir=$D.bak-$(date +%F) --exclude manifest.json -e ssh $B/ gitgalaxy-io:$D/
    ssh gitgalaxy-io "cd $D && grep -v '  manifest.json\$' SHA256SUMS | sha256sum -c --quiet && echo checksums ok"
    rsync -a --chown=www-data:www-data --backup --backup-dir=$D.bak-$(date +%F) -e ssh $B/manifest.json gitgalaxy-io:$D/

Rollback: `cp -a $D.bak-<date>/. $D/` puts the replaced files back (the old manifest included); delete the backup only after
the new data has been live a few days. Check afterwards: `curl -s https://gitgalaxy.io/data/manifest.json | head`, then open
a galaxy and click a star in constellation mode.

The server limits new SSH connections (ufw `limit`): do not poll it with many short `ssh` calls, or it will refuse you
for a while. One connection that does several things is better.

## 5. Blog

`python site/tools/build_blog.py` regenerates `site/blog/`, `site/sitemap.xml` and `site/robots.txt` from
`site/blog/posts/*.md` and `site/blog/catalog.yml` (the categories and systems). Commit the output; the server needs no
build step. See `site/blog/posts/README.md`.

Two series are built by their own repositories and uploaded by hand: Apollo 11 (`/var/www/apollo11`) and Crystals on a GPU
(`/var/www/crystals`). nginx serves them at `/blog/apollo-11/` and `/blog/crystals/`, with this checkout supplying the two
landing pages, and redirects their old addresses `/apollo-11/` and `/crystals/`. **Order for the first deploy of this
layout:** upload both rebuilt bundles and pull the site, then install the nginx config straight away. The pages link to
the new addresses, which exist only once the config is in.

After the first deploy: submit `https://gitgalaxy.io/sitemap.xml` in Search Console (a Domain or URL-prefix property for
`https://gitgalaxy.io/`, verified by a DNS TXT record).

## 6. Search-engine verification files

`site/BingSiteAuth.xml` (Bing Webmaster Tools ownership; it holds the account ID, not a secret) and
`site/ee941f8514ba50cc6a9621169f97ba1b.txt` (the IndexNow key; the file must contain exactly its own name) live at the web
root so they survive a redeploy. They were first copied onto the server by hand on 2026-11-21, so **before the first
`git pull` that brings them in, delete the untracked copies** or git will refuse to overwrite them (the pull then restores
identical files):

    ssh gitgalaxy-io 'cd /var/www/gitgalaxy/site && rm -f BingSiteAuth.xml ee941f8514ba50cc6a9621169f97ba1b.txt'

To tell Bing (and Yandex, Seznam, Naver) about changed pages on this domain, POST them to IndexNow with `host`
`gitgalaxy.io`, that key and `keyLocation` `https://gitgalaxy.io/ee941f8514ba50cc6a9621169f97ba1b.txt`.

## 7. Launching the new docs

The docs are plain files in `site/docs/`, built by `site/tools/build_docs.py`, so a pull of the site puts them online.
Run the steps in this order. Each one is safe to stop after.

1. **Release.** `pip install gitgalaxy` must give a version that has the `gitgalaxy scan` and `gitgalaxy check` commands
   (#12084). Check in a clean environment: `python3 -m venv /tmp/gg && /tmp/gg/bin/pip install gitgalaxy && /tmp/gg/bin/gitgalaxy check --help`.
2. **Refresh the figures.** `python site/tools/docs_languages.py && python site/tools/build_docs.py && python site/tools/build_blog.py`,
   then commit.
3. **Merge, back up and pull** (sections 1 and 2). Every page's Docs link moves to `/docs/` in the same pull.
4. **nginx.** Copy the `/docs/` lines of the reference config into the live one, test and reload (section 3).
5. **Check.** `/docs/`, `/docs/languages/` (try the lookup) and `/docs/use-gitgalaxy/the-3d-view/` load;
   `/docs/pages/index.md` and `/docs/catalog.yml` give 404.
6. **Turn on the redirects.** Set `live: true` in `site/docs/redirects.yml` and merge that. The wiki is republished on
   every push to `main`: the listed pages become redirects, and the rest stay with a notice that points here.
   Open one or two old addresses to confirm.
7. **Tell the search engines.** Resubmit `https://gitgalaxy.io/sitemap.xml` in Search Console, and send the new addresses
   to IndexNow (section 6).

To undo the redirects, set `live: false` and merge. To undo the rest, use the rollback in section 2.
