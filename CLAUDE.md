# CLAUDE.md — claude-routines

A Jekyll-published news-brief pipeline. Remote claude.ai routines research and write briefs
into `_posts/`, queue push notifications as `pending-notifications/*.json` (drained by a local
bridge → ntfy), and dedupe stories against a rolling embeddings index under `index/`.

## Purpose — test every change against it
Rafael, 2026-12-28: "the goal of this project is to prevent me from doomscrolling to keep updated, and so i don't have to
play tango with the sources. This aims to be my only contact point with news, even reddit."
- **It has an end.** No infinite scroll, no refresh bait, no unread pressure, no alert that only says there is more.
  A reader who has read what is new is told so and can leave. Time spent on the site is not a goal.
- **It can be trusted alone.** A big story that is missing sends him back to the sources. A missed major story, or a gap
  nobody mentioned, is worse than a dull edition. Say what could not be covered.
- **It does the work with the sources:** compare them, merge copies, show where they disagree, link the primary.
- **It replaces Reddit too:** what communities found or argue about belongs here when it matters, traced to its source.

## Docs — read in this order
- **`ARCHITECTURE.md`** — current verified state: components, per-routine **models** + schedules,
  data flow, data model. **Single source of truth for anything that changes.** Check it first.
- **`docs/SPIKE-*.md`** — design proposals and decisions (model tiering, writer token levers).
- **`docs/archive/`** — dated point-in-time analysis (audits, prior-art, reviews); historical, not live.

> Don't duplicate mutable facts (models, schedules) into this file — they live in
> `ARCHITECTURE.md` only. Past drift came from copies going stale.

## Editing a routine — read before any change (BOOTSTRAP-SHIM model, since 2026-06-29)
**The live triggers no longer hold the full prompt.** Each writer/evaluator trigger's
`events[0].data.message.content` is a small **bootstrap shim**: it tells the routine to `git pull` and read
its real prompt from `routines/<file>.md` in the cloned repo, then execute it, injecting the fetch-proxy
bearer wherever the file shows `${FETCH_PROXY_TOKEN}` (so the repo keeps the placeholder; the real token
lives only in the shim + the Worker secret). `routines/MANIFEST.md` documents the shim shape + each
trigger's id, cron, and full `session_context`.

**To change a routine's PROMPT (the common case): edit the repo, do NOT touch RemoteTrigger.**
- Writer prompts (`news`, `ai-ml`, `science`, `weekend`) are **generated**: edit the stream body in
  `routines/src/<slug>.md`, or a shared partial in `routines/_shared/*.md` (one edit hits all four), then
  `python3 routines/assemble.py` to regenerate `routines/<slug>.md`. `python3 routines/assemble.py check`
  is the drift guard (non-zero exit = a generated file no longer matches its sources).
- Evaluator (`routines/weekly-evaluator.md`) is **not** assembled — edit it directly. Watch is the only
  routine still NOT shimmed (full prompt inline in the trigger) — to change it you must use RemoteTrigger
  (below) and edit `routines/watch.md` to match.
- Then **commit + push** (the shim `git pull`s at fire time and reads the new file). That's the whole edit
  — no mirroring, no byte-diff, no token substitution.

**Use `RemoteTrigger update` ONLY to change a trigger's schedule (`cron_expression`), display `name`,
`session_context` (tools/model/sources), or the shim/injected-token itself.** Protocol:
1. `RemoteTrigger get <id>` first; copy the **full** `session_context` + `environment_id` (+ shim content if
   not changing it).
2. Update body: top-level `cron_expression` / `name` as needed, plus
   `{"job_config":{"ccr":{environment_id, events, session_context}}}`. Event shape:
   `{"data":{"type":"user","message":{"role":"user","content":"…"}}}`. Send the **complete**
   `session_context` — a partial clobbers omitted keys. The `update` response echoes the stored
   trigger, so it doubles as the verify. **Never add an `outcomes` key to a routine that must
   publish to main** — it silently diverts every run's push onto a fresh `claude/*` branch (this
   stranded four Evaluator reviews until 2026-07-03; see `routines/MANIFEST.md`).
3. Keep the shim **small** — full ~20 KB prompts CANNOT be inlined through the tool (the JSON body fails to
   parse / truncates around ~10–24 KB); the shim model exists precisely so trigger bodies stay tiny. Use
   ASCII-only in the shim to avoid unicode-escape issues.

`RemoteTrigger` is **main-session-only** — sub-agents can't load it. The re-GET/echo proves the value is
*stored*, not that the env *executes* it — that only shows at the next routine fire.

## Git conventions
- **Commit or push only when the user asks.** Direct commits to `main` are this repo's
  convention (the routines + bridge reconcile on `main`).
- **No Claude signature** in commit messages.
- Local/automation commits must pass `-c commit.gpgsign=false` (global `commit.gpgsign=true`
  breaks headless commits). This is a **deliberate, scoped exception** to the global GPG policy —
  routine sandboxes hold no key and headless contexts can't open pinentry; the signing mandate in
  `~/.claude/CLAUDE.md` covers Rafael's interactive commits on the Mac, not this repo's automation.

## Stable identifiers
- Repo `github.com/khalic-lab/claude-routines` (private), branch `main`. Site:
  `https://khalic-lab.github.io/claude-routines/`.
- Environment (all routines): `env_018zypSdRSdGdrZ8J5usqCWA`.
- Trigger IDs (names/targets after the 2026-06-29 redesign; IDs are stable — old streams retargeted;
  schedules live in ARCHITECTURE.md §1.1 + `routines/MANIFEST.md`, not here):
  - News (daily; ex–Morning Overview) — `trig_012KfuF2Fc8KxNRS9KT1iuYb`
  - AI/ML (Tue+Fri midday) — `trig_01QVL6eSmHTUrmnSLHrpNN9Q`
  - Science (weekly Wed; ex–Cyber+Papers, security dropped) — `trig_01YLiCr5YJ2XNh2QyPbkyzQP`
  - Weekend Deep Read (Sat) — `trig_01XKzge4DxP6wTjLwtkoYeqj`
  - Weekly Evaluator (Sun) — `trig_01F5npsKTQTLKekAZ5BczKtG`
  - Watch (topic poll) — `trig_01FgrFMfsreu597nKUXEEQMt`
  - (Markets — `trig_01GBugAS5qw88yQK3tv8kKWx` — **removed 2026-06-18**; trigger left disabled
    server-side, all market content dropped from the pipeline. Do not revive without re-adding the
    snapshot machinery in `dedup.py`.)
  - (Sports — `trig_01PfmuHXkgjhZREW6XfztZrb` — **removed 2026-12-29**; trigger left disabled server-side, old posts kept.
    Rafael wants no sport anywhere: the News prompt and the live feed leave it out too.)
- ntfy delivery is configured in the local bridge `.env` (`/usr/local/src/news-brief-ntfy-bridge/.env`).

## Layout
- Briefs: `_posts/{YYYY-MM-DD}-{slug}.md`; slugs `news`, `ai-ml`, `science`, `weekend`,
  `evaluator`. (Old `overview`/`cyber-papers` slugs retired 2026-06-29; their posts kept as archive.
  Legacy top-level `briefs/` deleted 2026-07-03 — recoverable from git history.)
  **Since 2026-07-18 the files are data-only**: `_config.yml` unpublishes all post pages (the
  homepage feed is the reading surface); only evaluator posts render a page, via a required
  `published: true` in their front matter. Do not delete `_posts/` files — homefeed/stats/evaluator
  read them.
- Site (2026-09-24): no theme. Own layouts `_layouts/{default,home,single,admin}.html`, one shared
  include `_includes/tokens.html` (palette, layer order, fonts, `window.__FB`), static
  `assets/css` (one `@layer` per file, zero `!important`) and `assets/js` (ES modules). The layout
  name `single` is pinned by `tools/publish.py`. Verify a site change locally before it reaches
  `main`: `tools/verify/build.sh` (GitHub's own Pages build in Docker) then `tools/verify/suite.mjs`
  (Playwright); see `tools/verify/README.md`. The page prints what the builder decides (`board`,
  `days`, `front`, periods) — put decisions in the builder, not in Liquid.
- Homepage feed: `_data/homefeed.json` ← `tools/build_stories_feed.py` (parses recent `_posts/`
  for story prose, overlays index `topics`/`importance` by URL; regenerated by each writer
  routine — DEDUP.md Step D).
- Notifications: `pending-notifications/{ts}-{slug}.json` → local bridge → ntfy (then deleted).
- Dedup: `tools/dedup/` (see its `DEDUP.md`); embeddings index under `index/`.
- Analytical plane (2026-07-18): `tools/plane/query.py` — SERVERLESS: the ledger is the database,
  folded in-process (search/thread/related/beats/entities/sources/stats; no DB, no service, no
  state). Read-only, optional: nothing in the publish path depends on it. Writers emit `entities`
  in DEDUP Step C for its graph. Never reintroduce a resident server here — embedded file
  (DuckDB/sqlite-vec) is the only sanctioned upgrade path. Worker twin: embed-proxy serves the
  same queries as `/plane/*` (sandbox-reachable — the env allowlist enumerates EXACT hostnames,
  so new capabilities mount on existing allowlisted workers, never new hosts); `bake.py --push`
  refreshes it via publish.py's `plane-push` step.
- Deterministic mechanical tier (2026-07-18): `tools/fetch.py` (logging curl→proxy fetch wrapper,
  log at `/tmp/fetch.log`), `tools/footer.py` (computed Coverage-footer telemetry),
  `tools/publish.py` (the single publish command — record→…→stub→commit/push for writers;
  `--slug evaluator` is stub + git tail only),
  `tools/watch/{due,fire}.py` (Watch cooldown gate + bookkeeping),
  `tools/evaluator/linkcheck.py` (dimension-C sampling). Writer prompts and DEDUP.md assume these;
  don't reintroduce hand-run publish steps into a prompt.
- Story store (2026-07-07): append-only event ledger `index/ledger/*.jsonl` + `tools/store/`
  (ids/materialize/anchor/backfill); source registry `sources/` + `tools/sources/`
  (preflight/lint/health); evaluator metrics `tools/evaluator/`; feedback fold
  `tools/feedback/fold.py` (bridge-side). Spec suite: `python3 -m unittest discover -s tools/tests`
  — run it before committing changes to any of these. Details: ARCHITECTURE.md §1.2 + the
  2026-07-07 SPIKE.
- Live feed (2026-12-29, first version, News only): `tools/local/live.py` writes and updates one entry per story every
  hour with Mistral 5 Flash; the bridge carries it to `_data/live.json`; page `/live/` (`_layouts/live.html`,
  `assets/js/live.js`, checked by `tools/verify/live.mjs`). ARCHITECTURE.md §1.3b.
- Local lane (2026-12-28; LIVE for News, models hosted on OpenRouter since 2026-12-29, alerts in `tools/health/lane.py`): `tools/local/` + `sources/feeds.yml` — hourly launchd job on the Mac that settles
  whether an RSS item is new (mechanical → local embeddings → resident model). Reads the index, writes only its own
  SQLite file outside the repo; no writer depends on it. Runbook: ARCHITECTURE.md §1.3b.
- Topic watches: `watches.yml` (user owns entries; the Watch routine writes only `last_fired`).
- Routine prompts: `routines/<slug>.md` (generated, == live) ← `routines/src/<slug>.md` + shared
  `routines/_shared/*.md`, composed by `routines/assemble.py`. Internal design docs live under
  `docs/` (proposals) and `docs/archive/` (dated). Both, plus `routines/`, are excluded from the
  published Jekyll site in `_config.yml`.
