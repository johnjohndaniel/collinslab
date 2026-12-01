# collinslab

A sandbox for trying out ideas and concepts as interactive 3D experiments in the browser, live at https://collinslab.dev.

Built with [three.js](https://threejs.org) and [Vite](https://vite.dev), hosted on Cloudflare Pages.

## Run it locally

```bash
npm install
npm run dev        # opens a live-reloading preview at http://localhost:5173
```

## Publish a change

```bash
npm run deploy     # builds, then uploads dist/ to Cloudflare Pages
```

Deploying needs `CLOUDFLARE_API_TOKEN` and `CLOUDFLARE_ACCOUNT_ID` in the environment (kept in `~/.config/cloudflare.env`, never in this repo).

## Home page

`/` is public. Signed-out visitors get the copper specimen teaser (`index.html`). Signed in, `functions/index.js` serves the private home (`home/`). The home is a left-aligned listing with these rows:
- write.collinslab and `artifacts/` (every claude.ai artifact, as folder › month › title);
- `brain/` with its health;
- background sessions waiting on John, and finished sessions with results to review in the last 7 days (named as in the shaula session view);
- shaula and fir storage and file use;
- handoff health from the registry and the nightly snapshot's NUDGE lines.

`tools/status.py` collects all of it from shaula every 15 minutes (cron, lock `/tmp/collinslab-status.lock`, log `~/.local/state/collinslab/status.log`). It writes the `status` and `artifacts` rows of the D1 `kv` table only when they change. `GET /api/status` and `GET /api/artifacts` serve them. fir is read only through an already-open ssh master connection. When none is open, the page shows the last reading and its age.

```bash
python3 tools/status.py --dry-run   # print a one-line summary, write nothing
python3 tools/status.py             # collect and push now
```

The board, chats, projects, manuscripts, pulse and bookstore were removed on 2026-12-01. The bookstore lives on in branch `archive/bookstore`. A D1 export taken before the tables were dropped is kept outside git.

## Brain

`/brain/` (dashboard) and `/brain/graph/` (3D knowledge graph) show John's personal brain. They are private and reached from the "Personal brain" project. The brain VM publishes three JSON files to the private R2 bucket `brain-feed` every 15 minutes. The contract is `~/brain/docs/FEED.md` (schema 1, unknown fields ignored). The site never contacts the brain.

- `functions/api/brain/[file].js` serves `meta`, `dashboard` and `graph` through the `BRAIN_FEED` binding, read-only. The ETag is the SHA-256 of the body served. Requests pinned with `?v=<sha>` from `meta.json` are cached privately as immutable.
- `tools/brain/fetch_fixture.py` pulls the live files into the gitignored `fixtures/brain-feed/` with the read-only dev key in `~/.config/cloudflare.env`.
- `npm test` runs the gate and API tests against that fixture.

**CAUTION:** `/brain/` and `/api/brain/` must never enter `PUBLIC_PREFIX` or `PUBLIC_EXACT`. A test enforces this. Feed changes go through the brain repo, not this one.

## Add a page

1. Add the page's HTML to `build.rollupOptions.input` in `vite.config.js`.
2. Leave it private by default. For a public page, add its path to `PUBLIC_PREFIX` or `PUBLIC_EXACT` in `functions/_middleware.js` and keep its images under that prefix.

## Layout

| Path | What it is |
|---|---|
| `index.html` | Public teaser: the copper specimen |
| `home/`, `src/home.js`, `src/home.css` | Private home listing |
| `artifacts/`, `src/artifacts.js` | Private artifacts directory |
| `brain/`, `src/brain/` | Private brain dashboard and graph |
| `experiments/specimen/` | EXP 01, the copper specimen with sliders |
| `readingframe/` | Public Reading Frame pages (required by Google sign-in) |
| `functions/` | Sign-in gate, `/` split, status, artifacts and brain APIs |
| `tools/status.py`, `tools/cfd1.py` | Home data collector and D1 helper |
| `tools/brain/fetch_fixture.py` | Pulls the brain feed into `fixtures/` for tests |
| `tests/` | `npm test`: gate, caching and API tests |
