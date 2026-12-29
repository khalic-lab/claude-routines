# News Brief Pipeline — Architecture

> **Purpose.** This is its reader's only contact point with news, Reddit included: it replaces doomscrolling and juggling
> sources. Design consequences: complete enough to be trusted alone, honest about gaps, and finite (`CLAUDE.md`, Purpose).

> Written 2026-05-25; §1 updated 2026-08-07; §3–§7 status updated 2026-06-22. §1 (current state) is
> read from live trigger configs, `bridge.sh`, the user crontab, `_config.yml`, and the site's
> own layouts/includes (`_layouts/`, `_includes/tokens.html`, since the theme drop of 2026-09-24) — not inferred. The two-plane design in §3–§7 is now **partially built**: **Phase 1 — the compose-time
> embeddings dedup (online plane)** is LIVE (`tools/dedup/dedup.py`, the `embed-proxy` Worker, the
> in-repo `index/stories/` index; calibrated 2026-05-31). **Phase 2 — the analytical plane — is
> BUILT (2026-07-18: `tools/plane/query.py`, SERVERLESS — the ledger is the database, folded
> in-process; supersedes the §5.2 pgvector sketch)**; the S3 datalake half remains unbuilt and
> optional. Most §7 open questions are now RESOLVED (marked inline).

---

## 1. Current state (verified)

### 1.1 Components & data flow

```
╔════════════════════════════ ANTHROPIC CLOUD (routines) ════════════════════════════╗
║                                                                                      ║
║  env_018zypSdRSdGdrZ8J5usqCWA   (network settings changed 2026-05-25 → Custom)        ║
║  ┌────────────────────────────────────────────────────────────────────────────┐     ║
║  │ WRITERS (claude-opus-5-6)      cron (Zurich)     output file                    │    ║
║  │  • News (CH + world, 05:30)   30 5 * * *     _posts/{d}-news.md                  │   ║
║  │  • AI/ML (+ arXiv papers)     0 12 * * 2,5   _posts/{d}-ai-ml.md                 │   ║
║  │  • Science (non-AI, weekly)   0 17 * * 3     _posts/{d}-science.md               │   ║
║  │  • Weekend Deep Read          30 9 * * 6     _posts/{d}-weekend.md              │   ║
║  │  WATCH (claude-haiku-5-5)     27 2-22/4 * * * pending-notifications/             │   ║
║  │      reads watches.yml → on match writes stub + updates last_fired              │    ║
║  │  EVALUATOR (claude-opus-5-6)  30 11 * * 0     _posts/{d}-evaluator.md           │   ║
║  │  ⮑ all triggers (except Watch) are BOOTSTRAP SHIMS → git pull + read              │   ║
║  │     routines/<slug>.md at fire time (see routines/MANIFEST.md)                    │   ║
║  │      reads last 7d of _posts → Health table + Patch proposals (human-applied)   │    ║
║  └────────────────────────────────────────────────────────────────────────────┘     ║
╚═══════════════════════════════════════╤══════════════════════════════════════════════╝
   per run: clone → git pull → WebSearch/curl/WebFetch → Write → commit → push main
                                         │
                                         ▼
            ┌─────────────────────────────────────────────────────┐
            │  GitHub: khalic-lab/claude-routines (private)         │
            │  main = single source of truth                        │
            │  _posts/*.md · pending-notifications/*.json ·         │
            │  watches.yml · feedback/*.jsonl · index/              │
            └───────┬──────────────────────────────────┬───────────┘
          Pages build│                                   │ pull --rebase / commit / push
                     ▼                                   ▼
   ┌──────────────────────────────────┐   ┌──────────────────────────────────────────────┐
   │ GitHub Pages — Jekyll             │   │ LOCAL Mac                                      │
   │  own layouts, no theme (09-24)    │   │  crontab: */10 7-22 * * *  bridge.sh (+ 4-5h)  │
   │  khalic-lab.github.io/            │   │   1 git pull --rebase                          │
   │     claude-routines               │   │   2 each pending-notifications/*.json →        │
   │  permalink /:y/:m/:d/:title/      │   │       curl -d body  $NTFY_SERVER/$NTFY_TOPIC   │
   └──────────┬────────────────────────┘   │   3 git rm drained + commit "Drained N"        │
              │ browser                     │   4 push if ahead / Pages self-heal            │
              ▼                             │  creds: store --file=git-credentials (600)     │
   ┌──────────────────────────────────┐   └───────────────────┬────────────────────────────┘
   │ assets/js modules (homepage)      │                       │ HTTP POST
   │  front card → og-proxy worker →   │                       ▼
   │  og:image into a reserved slot    │              ┌─────────────┐     ┌──────────────┐
   │  (lazy, sessionStorage cache);    │              │  ntfy.sh     │────▶│ phone (ntfy)  │
   │  assets/css = the look            │              │  topic khalic│push └──────────────┘
   └──────────┬────────────────────────┘             └─────────────┘
              ▼
   ┌──────────────────────────────────┐
   │ Cloudflare Worker (og-proxy)      │        (ntfy + the homepage feed are the ONLY
   │  fetch article HTML → og:image    │         reader surfaces since 2026-07-25 —
   │  30-day edge cache                │         the Gmail digests were removed)
   └──────────────────────────────────┘
```

> **Fixed 2026-08-07 (latest): the publish push contract — `publish.py` pushed a ref that never
> described the edition.** `git push origin main` pushed the local `main` REF, which in the
> routines' detached-HEAD sandbox is not the commit just created. Both failure directions follow
> from that one refspec: a no-op push of a stale branch exits 0, so a run could print DONE with
> nothing on origin (R1, the newsdesk review's one blocker); and — the direction that actually
> fired — the retry pushed the same stale ref, exited non-zero, and marked **8 of the 11 briefs in
> the week to 2026-08-02** as "has NOT reached origin" while they sat on `origin/main` all along.
> The commit is now pushed **by SHA to `refs/heads/main`**, and "published" is decided by what
> ORIGIN holds — read back with `ls-remote`, never from a local `origin/main` tracking ref, which a
> sandbox that never fetched can leave arbitrarily stale; an unreadable remote falls back to the
> push's own exit status instead of inventing a verdict. The conflict path is closed with it: an
> unresolved rebase leaves HEAD at the ONTO commit — origin's own tip — so pushing THAT is a no-op
> that *verifies*, i.e. reports a lost edition as DONE. `git ls-files -u` (the unmerged index is the
> load-bearing check, not the presence of `.git/rebase-merge` — it also reads correctly where `.git`
> is a file) now returns `push-failed` there. **`record_push_failure` is deleted**: the note it
> appended to the post and amended into the commit is readable only once that commit reaches origin,
> which is exactly when it has become false. **23 published briefs carried it, every one of them on
> `origin/main`** — including the 2026-08-02 review that filed the defect — and the 23 stale lines
> are stripped from `_posts/`. A push failure is an OPERATOR signal now: the log line and exit 1,
> never the brief.
>
> **Fixed 2026-08-07: the Coverage footer's third citation register.** `footer.py` shared the lint's
> bullet/heading-cite pair, so a **bold-lead PARAGRAPH** story — ai-ml's industry and new-model items,
> `**Lead sentence.** prose … ([Src](url) [via snippet])` — counted as no citation at all, and the
> computed direct-fetch/via-snippet split was blind to every paragraph-form story in the edition.
> `PARA_CITE_RE` adds that register: non-greedy, so a lead carrying inline *italics* still terminates
> at its own closing `**`, and **colon-discriminated** — a label lead (`**Why it matters:**`,
> `**Issue:**`) is prose, and the trailing colon is what tells the two apart.
>
> **Applied 2026-08-07: the Evaluator's own metrics fixes, rm-3 and rm-4** — re-proposed three weeks
> running (2026-07-19, 07-26, 08-02) before anyone applied them. **rm-3:** the off-main self-delivery
> guard compared against the LOCAL `main` ref, which `git pull --ff-only` + detached HEAD leaves
> stale, so every pulled commit read as off-main — ~14–20 phantom `commits_not_on_main` a week, in
> the one metric that exists to catch a real stranding. It compares `--not origin/main` now, with no
> fetch of its own (the fire-start already pulled) and `available:false` rather than a fall back to
> the stale ref. **rm-4:** section vitality counted items only, so anchor-free synthesis prose
> ("Cross-cutting threads", "Why it matters") was reported EMPTY. A section is empty now only with no
> items AND under `_MIN_SECTION_CHARS = 200` non-whitespace body chars: the thinnest real anchor-free
> section in the window is science 2026-07-29's "Why it matters" at 362 chars, so 200 clears every
> false positive with ~1.8× margin and still flags a one-line stub.
>
> **Added 2026-08-07: prose derivation — THE POST IS THE PROSE** (specified 2026-07-28, built today).
> `display_body`/`why` in a Step C payload are the writer RE-TYPING its own published paragraphs into
> JSON, and a hand-copy drifts: the 2026-07-28 ai-ml edition lost every double quote on the way, so
> the front page printed a "Why it matters" that opened mid-quotation looking cropped (owner report).
> `dedup.py record` now DERIVES both fields from the markdown that actually shipped, through
> `build_stories_feed.py`'s `parse_post` (loaded by fixed path on first use — only `record` needs the
> parser, and nothing else in `dedup.py` should pay for it or break on it), joined by canonical URL
> and trying **every URL the story cites**, as the feed's own join does — first-url-only left 3 of
> the 2026-08-07 AI/ML edition's 13 records unjoined, i.e. silently stuck on the hand-copy this fix
> exists to drop. The payload survives as the fallback for exactly three legitimate misses: no post
> on disk, a URL the brief never cites, and a field the brief never prints (Weekend's headline
> bullets carry no `why`, and the payload is that field's only carrier there); a parser failure is
> non-fatal and never blanks a record. `parse_post` learned the forms the briefs actually print — the
> news stream's **inline** `Why it matters:` inside the bullet paragraph (the block-level regex never
> saw it, so the why stayed glued to the body while the field came out empty), **trailing-citation
> stripping keyed on THE DATE** (an undated link inside the last sentence is load-bearing prose and
> survives; every literal writer tag must be listed or the walk half-cuts and unbalances the citation
> paren), and a new **`display_body`** key: the story's printed prose, byte-faithful, quotes included.
> Spec `tools/tests/test_prose_derivation.py`, 17/17.
>
> **Added 2026-08-07: registry 251 → 274 domains — Swiss and European primaries.** 23 scouted
> candidates, all entering as `status: candidate` so preflight surfaces them and the lifecycle
> promotes them on real citations: `snf.ch`, the admin.ch family (`admin.ch`, `bfs.admin.ch`,
> `meteoswiss.admin.ch`), `bger.ch`, `swiss-ai.org`, `cscs.ch`, `idiap.ch`, `ai.ethz.ch`, `csem.ch`,
> `eawag.ch`, `chemrxiv.org`, `blog.eleuther.ai`, `rsi.ch`, `24heures.ch`, `republik.ch`,
> `reportagen.com`, `noemamag.com`, `swissolympic.ch`, `swiss-ski.ch`, `swiss-athletics.ch`,
> `swisstennis.ch`. **`reach` is re-measured, not assumed:** four entries flipped `direct` → `proxy`
> (`science.org`, `swissinfo.ch`, `cell.com`, `journals.aps.org`). `home.cern` replaces **`cern.ch`,
> retired on HTTP 0** — Weekend's T1 fallback list is retargeted to `home.cern/news` in the same pass,
> so the prompt cannot keep naming a host the registry has buried. The `ai-ml` stream was added to
> `ethz.ch`/`epfl.ch`/`psi.ch` (they publish AI research and the desk had no institutional Swiss
> route to it), and four low-signal bootstrap domains were retired: `deepswe.datacurve.ai`,
> `hklaw.com`, `macrumors.com`, `wtvbam.com`.
>
> **Changed 2026-12-21: Opus 5.6 and Sonnet 5.6.** News, AI/ML, Science, Weekend and the Weekly
> Evaluator moved `claude-opus-5-5` → `claude-opus-5-6`; Sports moved `claude-sonnet-5-5` →
> `claude-sonnet-5-6`; Watch stays on `claude-haiku-5-5`. Only `session_context.model` changed. Prices
> are those of the 5.5 models, and `tools/usage/pricing.py` gains a row for each new ID.
>
> **Changed 2026-11-28: writer token tooling (prompts not switched yet).** About 40% of a writer
> run's list cost is context written to the 1-hour cache and 37% re-reading it every turn (News:
> $2.65 a run over 38 turns). Each usage record now carries `context_profile`: the starting prompt
> and the tokens each kind of tool call added (labels are tool names and script basenames, never
> arguments, because writer commands carry the proxy bearer). `tools/feeds.py` replaces the parsers
> writers rewrote every run: `titles` lists feed items in the stream's window (undated items kept,
> tracking parameters stripped) and `text` returns an article without its site chrome (Tagesschau,
> 2026-11-27: 3.9K characters from the first line of the story, against 8.4K of tag-stripped page
> that opened with 3,500 characters of menu). The shared prompt partial switches to it once every
> desk has had a clean run on the 2026-11-27 prompt changes.
>
> **Changed 2026-11-28: a weekly look at the rendered page.** `.github/workflows/visual-capture.yml`
> (the repo's first Actions workflow) runs `tools/verify/capture.mjs` every Sunday at 06:00 UTC:
> six JPEGs of the live homepage (phone 390px and desktop 1280px, light and dark) and a
> `capture.json` with the Pages build it shows, overflow, broken images, console errors and failed
> requests. It force-pushes them to the `visual` branch as one commit, so `main` gets no binaries
> and no Pages build. The capture is read-only (non-GET requests are aborted and listed). The
> Weekly Evaluator fetches the branch as the last, best-effort step of §D, views the images and
> reports up to three faults a reader would notice, or "capture unavailable". (The workflow file
> lands in a separate commit: pushing it needs a token with GitHub's `workflow` scope. Until it
> lands, the evaluator reports "capture unavailable".)
>
> **Changed 2026-11-28: one idle Watch record a day.** Six ticks a day made six usage commits on
> `main` (160 of November's commits), each a Pages build and a bridge pull that changed nothing.
> `transcript.watch_idle` marks a tick idle only on positive proof (`due.py` ran and printed
> `NONE DUE`; nothing searched, fetched or touched `fire.py`); `record.py --hook` keeps the day's
> first idle tick as its sample (`idle: true`) and records nothing for the others. A tick that
> fires, errors or cannot be read is always recorded. `tools/usage/fold.py` keeps measured cost
> as measured and reports the skipped ticks apart, as `estimated_idle` (the day's scheduled Watch
> fires from MANIFEST minus the Watch runs on file, each at the day's sample cost) and
> `estimated_idle_cost_usd_list` in the 7- and 30-day windows; the admin page does not show the
> estimate yet.
>
> **Changed 2026-11-28: missed-edition and stalled-bridge alerts; the bridge is in the repo.**
> `tools/bridge/bridge.sh` is now the bridge's source of truth (it lived only in
> `/usr/local/src/news-brief-ntfy-bridge/`, with three `.bak` copies as its history); cron still
> runs the installed copy there, and `tools/bridge/install.sh` installs a change (syntax check,
> diff, timestamped backup, atomic replace). Every tick after a good pull runs
> `tools/health/freshness.py`: a writer slot from `routines/MANIFEST.md` that is two hours past
> with no `_posts/{date}-{slug}.md` sends one push, classed from the usage ledger as lost (the
> evaluator's `lost_editions` rule), no-post or no-run. Six failed pulls in a row (an hour of
> ticks) send one push, and the first good pull a recovery note; 2026-10-28/29's 62-tick stall
> said nothing. Three crashes of the edition check in a row do the same. An alert counts as
> sent only when ntfy answers 200, so one lost to a 429 or a 5xx goes out on a later tick. The
> tick log no longer prints the ntfy topic. `tools/health/schedule.py` parses
> the MANIFEST cron table for both this check and `test_docs_consistency`, which holds every
> routine's model and cron in MANIFEST's blocks, the box above and both diagrams to the table.
>
> **Changed 2026-11-28: Watch on Claude Haiku 5.5.** Watch's `session_context.model` moved
> `claude-haiku-4-5` → `claude-haiku-5-5`, the current Haiku (list price $0.10 / $0.50 per MTok,
> against $1 / $5 for Haiku 4.5); a quiet tick is two requests of about 50K prompt tokens each.
> Every other routine already ran the newest model of its line (Opus 5.5; Sports on Sonnet 5.5).
> `tools/usage/pricing.py`, checked against the pricing page the same day, gains Haiku 5.5 and
> Fable 5.2, and Sonnet 5.5's cache read drops to its 0.05x rate ($0.10; the table had $0.20).
> Haiku 5.5 bills a higher row for any request whose prompt is over 100K tokens, so
> `transcript.parse` files such a request under `claude-haiku-5-5 (long prompt)`, decided per
> request; a dated snapshot id falls back to its dateless row. Records already in `index/usage`
> keep the cost they were written with.
>
> **Changed 2026-11-27: the 2026-10-04..11-22 review backlog applied, and the registry made
> self-maintaining.** Eight weekly reviews had re-proposed the same items; an audit checked each
> against live state (`proposals/*` stamped per item, with notes where applied in modified form).
> **Registry:** the dumper quotes every scalar a strict YAML parser would misread (the file now
> parses under Ruby Psych / YAML::PP); `registry.py sync` validates candidate records, keeps the
> scout's note and URL (a URL becomes a probe only when the scout fetched it), sets `last_cited`
> only for writer citations, **promotes on live index citations** (candidate → probation, ≥5 →
> established) and **auto-applies a direct → proxy reach flip** when `metrics.build_reach_drift`'s
> rule holds in both 7-day windows ending yesterday (a curl probe moves to proxy with it). The class
> rule covers public-body domain structure (gov/gob/gouv/mil/edu/ac SLDs, `.int`, cantons, courts,
> parliaments, IGOs) and every consumer reads the registry's own class first. One-time data pass:
> 101 reach flips over the 10-01..11-27 telemetry, 61 class fixes, 100 promotions, the arXiv Atom
> probe moved to `export.arxiv.org`, three dead probe URLs replaced, `bbc.co.uk` registered.
> **Publish/fetch:** the Tue/Fri News+AI/ML push race is resolved by `registry.py resolve` (3-way
> merge on parsed records) inside publish.py's retry; `fetch.py` runs curl `-g`, breaks after 3
> consecutive 429s per host for 10 min, and spaces `export.arxiv.org` calls 4 s;
> `tools/arxiv_window.py` pages the arXiv `submittedDate` range for AI/ML and the Weekend.
> **Evaluator:** new computed keys (`briefs.t1_share`, `feeds_walled`, `lint`, `weekend_revisits`,
> `continuity.lost_editions`, `feedback.reasoned` with per-event dispositions so no reasoned vote
> falls between windows); link check splits broken / blocked / unreachable; the stale-reach re-probe
> step is retired. **Crons** are stored as `CRON_TZ=Europe/Zurich`, so UTC fire times move with DST
> (the "one hour later since late October" was DST, not drift); the tables above show Zurich time.
> Owner decisions the same day: the Evaluator shim now carries the fetch-proxy token (link checks
> retry through the proxy; the scout fetches with `tools/fetch.py`), and Watch runs
> `claude-haiku-4-5` again at the same cadence (it was 17% of spend for 5 fires a quarter on Opus).
>
> **Changed 2026-10-04: one model for every routine but Sports.** News, AI/ML, Science, Weekend,
> the Weekly Evaluator and Watch now run `claude-opus-5-5`; Sports runs `claude-sonnet-5-5`. This
> retires the 2026-05-30 split by job: Watch leaves the Haiku polling tier (its quiet ticks are still
> one `due.py` call). Only `session_context.model` changed — shims, crons and sources are as they
> were, and each `RemoteTrigger update` echo was diffed against the trigger's prior GET.
> `tools/usage/pricing.py` already priced both IDs. The docs also now show Watch's live cron,
> `27 */4 * * *` (they said `0 */4`).
>
> **Changed 2026-10-01: the 2026-09-27 review applied, and its four open questions settled.**
> Prompts (repo only, shims unchanged): a shared-ethos rule against contested ideological labels
> in the writer's own voice (all five writers); AI/ML stays inside its 1500–2500-word target and
> explains in the intro past ~3000. Registry: `dw.com`, `euronews.com` reach direct → proxy.
> **Off-main guard:** the sandbox pulls into a depth-limited clone, so the pull prints "(forced
> update)" and the stale pre-pull tip read as ~20 stranded commits — `main` was never rewritten.
> In a shallow clone `build_off_main` now counts commits from before origin/main's history
> boundary in `shallow_skipped` instead of listing them; anything on a remote branch is always
> listed. **Reach drift:** no probe job ever maintained `reach:`; `metrics.py` now folds the
> writers' fetch telemetry by registry domain into `health.json → briefs.reach_drift` (recorded
> `direct`, 0 curl successes, ≥1 failure, ≥3 via proxy) and the Evaluator copies every entry into its
> registry proposal — on the 09-27 window that is 11 domains, against the 2 found by hand.
> `fetch.py` never reads `reach:` (curl first, proxy on failure), so a flip changes the preflight
> plan, not what is fetched. **Targets** are tiered by cadence: news/ai-ml keep ≥30 unique
> domains and top-5 ≤0.50; science/sports/weekend (one edition a week) get ≥10 unique domains,
> ≥3 new a month, top-5 reported without status.
>
> **Changed 2026-09-25: weekly-review apply pass — prompts, reach flips, a reading-surface check
> and a missing-story alert.** Prompts (repo only, shims unchanged): News' primary-document rule
> covers votes and government positions (an unreachable primary goes to Gaps) and rotates outlets off
> the recurring top-5; Science anchors off saturated nature.com where another registered primary
> exists; Weekend's recap cites only URLs fetched that run, states the ~50/50 paper balance (band
> 35–65%, what §H measures) and aims mid-range of 4000–8000 words. Registry: `anthropic.com`,
> `the-decoder.com`, `news.un.org`, `rts.ch` reach direct → proxy (`admin.ch` was already proxy and
> 403s through it too). **Evaluator:** `linkcheck.py` always checks the Weekend "Week in headlines"
> links on top of its 20-link sample and prints their pass rate separately (dimension C); new
> `tools/evaluator/surface.py` (read-only, no network — imports the feed builder's parser and
> `edition_parity`, never its `main()`, which writes the feed and `_data/stats.json`) reports
> per-edition post/kept/card counts, parity misses, lede-fallback WARNs, overdue desks and a stale
> feed, folded into dimension D. **Alert:** `publish.py` reads the feed step's output; any
> `WARN no body parsed` or `PARITY-FAIL` row not alerted before becomes ONE
> `pending-notifications/{ts}-alert-{slug}.json` stub (bridge schema, tag `warning`), deduped per
> problem by one state file each under `index/alerts/` (per-file so concurrent desks never
> rebase-conflict; a pending-file check cannot dedupe because the bridge deletes stubs). Non-fatal,
> never `--strict-parity`; both files ride the edition commit.
>
> **Removed 2026-12-29: the Sports beat** (owner: "remove sports", "from everywhere"). The weekly edition's trigger
> `trig_01PfmuHXkgjhZREW6XfztZrb` is disabled, not deleted. Gone: the prompt, the desk and its topic in every stream list and in
> the topics vocabulary, its RSS feed (`feeds/sports.xml`), the 10 sports feeds the lane polled and the 74 sources only that desk
> used. The News prompt and the live feed (§1.3b) leave sport out, except what is news beyond sport. The old
> `_posts/*-sports.md` and the ledger stay as history, and nothing shows them. `tools/usage/transcript.py` still knows the slug, to
> price past runs. Four writers remain, all on `claude-opus-5-6`. Older notes below describe the desk as it was.
>
> **Removed 2026-12-29: the AI editorials** (owner: "kill the éditoriales completely"). The desks
> no longer write an opinion section (Science and Sports "Why it matters", Weekend "Cross-cutting
> threads"), the builder no longer emits one (`feed.editorials`, `front.desk`, `front.desk_reserve`,
> the day count and the masthead count are gone; every board item is a story), and the page has no
> Desk's view, card, chip or jump link for one: the lead takes the full width of the front. A
> story's own one-line "Why it matters" stays. Old posts keep their sections, so the parser still
> skips them (`_is_commentary_section`), and the feedback Worker and `fold.py` still accept the old
> `ed-<stream>-<date>` vote ids. `tools/tests/test_board.py` and the browser suite's `noEditorial`
> check guard the removal. Dated notes below that mention editorials describe the page before it.
>
> **Changed 2026-09-24: the front page rewritten as day editions, and the theme dropped.** Owner
> ask: keep the look, rebuild it with semantic HTML/CSS and zones that cannot overlap, and fix
> "editorials appearing days after they were published". Plan and decisions:
> `docs/PLAN-2026-09-24-front-page-rewrite.md`; spec, mock and audits:
> `docs/design/2026-09-24-front-page/`. (1) **Layout.** `_layouts/home.html` (the 2,767-line
> monolith is gone) prints a composed FRONT (lead + three stories + the newest editorial as the
> "Desk's view"), then one `<section>` per date: an `h2 <time>` header, each desk's **period tag**
> ("Science · 17–23 Sep": the span that edition reports on), the day's stories as an index biggest
> first, "↑ On the front" pointers for lifted stories, the day's editorial last. DOM order is
> visual order and board order; no layout JS, no dense packing, no `order` on content (the phone
> control bar's thumb-zone placement is the one chrome-only use, allow-listed in
> `tools/tests/test_frontend_static.py`). Without script every text shows and no script-only
> control renders. (2) **Late editorials**, all four page-side causes fixed: day zones end the
> desktop misfiling; an editorial counts as read when ticked OR when every story of its edition is
> read (explicit un-tick wins, kept in the new local-only key `homeUnread:v1`), and the counts are
> honest (every chip shows what pressing it shows, editorials included); editorials inherit their
> edition's story beats; a resumed tab (bfcache, or visible after ≥10 min) checks `edition.json`
> and offers "New edition · Reload", never auto-reloading. (3) **Builder.** `build_stories_feed.py`
> decides and emits everything the page shows: `edition`/`period` on every board item, render
> fields (tier, `hl_dot`, `unfurl`, editorial `sid`/`topics`/`title_html`), and the `days`,
> `front`, `beats` views plus `build_stamp` (newest writer post's front-matter date).
> `ED_MIN_BOARD_INDEX` is gone with the nth-child band it served. (4) **No theme.**
> minimal-mistakes, Font Awesome (loaded twice from jsdelivr for one icon) and `main.min.js` are
> gone; the site owns `_layouts/{default,home,single,admin}.html`, `_includes/head.html`
> (own `<title>`, jekyll-seo-tag, `{% feed_meta %}`), `_includes/tokens.html` (the one shared
> include: cascade-layer order, `light-dark()` palette, Anton faces, `window.__FB`), a 404 page,
> and static `assets/css` (one `@layer` per file, zero `!important`) + `assets/js` (ES modules
> behind a build-stamped import map). `theme: null` keeps Pages' default primer theme out; the
> Gemfile is `github-pages`. The root font ladder (16/18/20/22px at 0/768/1024/1280) is kept
> byte for byte. (5) **Contract unchanged**: storage keys and shapes, read ids (now on the item as
> `data-story`), Worker payloads; no Worker change. Old bugs fixed on the way: a signed-out vote's
> sign-in nudge closed itself (B1), `ed-` ids were pushed to `/readstate` (B2, now pruned
> locally), propose kept a dead session (B4) and ignored the kill switch (B5), og images were
> requested before their referrer policy was set (B6), an untouched default could overwrite a
> roamed selection (B8). (6) **Verification**: `tools/verify/` — `build.sh` runs GitHub's own
> `jekyll-build-pages` container locally; `suite.mjs` is a Playwright suite over the built site
> (Chromium 360–1600, WebKit iPhone 15 + 1024, light/dark, seven states + no-JS + contract parity
> against a capture of the old page, with a fault-injection self-test). `tools/home_harness.py`
> (disarmed since 09-13) is deleted.
>
> **Changed 2026-09-13: measured token usage, an admin page, and the front page back on a
> scrolling document.** (1) **Usage is measured, not estimated.** `.claude/settings.json` (checked
> in) registers `Stop` + `SessionEnd` hooks that run `tools/usage/record.py --hook` inside the
> routine sandbox: the run's own Claude Code transcript is parsed (dedupe by `message.id`, max per
> usage field; sub-agent files folded), per-model input / cache-write 5m+1h / cache-read / output
> tokens, tool-call counts and cost at list price (`tools/usage/pricing.py`, cited) are appended
> as one record to `index/usage/<YYYY-MM>-<routine>.jsonl` (one file per routine per month so
> concurrent runs never rebase-conflict) and committed + pushed. `publish.py` also appends a
> `stage: "publish"` record inside the edition commit as the belt-and-braces path; `tools/usage/
> fold.py` keeps the most complete record per session. The hook is a no-op on macOS. (2) **Admin
> page `/admin/`** (`admin.html` + `_layouts/admin.html`, theme-free, passkey-gated, phone-first):
> usage tiles and tables, the source registry with Retire / Restore / Add / Set, pending and
> applied actions, pending evaluator proposals. Data flows through the feedback-sink Worker's new
> `/admin/*` routes: the bridge pushes a snapshot (`tools/admin/snapshot.py` → `PUT
> /admin/snapshot`) every tick and drains queued actions (`adm:` KV prefix) into
> `tools/admin/apply.py`, which edits `sources/registry.yml` through `registry.py`'s own
> loader/dumper, validates (`registry.validate()`), logs to `index/admin/actions.jsonl`, commits,
> pushes, then acks. Bridge wiring per `tools/admin/BRIDGE.md`. Plan and contracts:
> `docs/PLAN-2026-09-13-usage-measurement-and-admin.md`. (3) **Front page:** the 09-12 two-track
> grid shell sized itself to 100lvh on iOS (the theme's `body{min-height:100vh}` survived
> `block-size:100dvh`) and put the bottom bar under Safari's toolbar; `_layouts/home.html` is back
> on a scrolling document with the bar `position:sticky` (bottom edge below 700px, top edge above),
> the documented `viewport-fit=cover` + `env(safe-area-inset-bottom)` handling for Safari's tab
> bar, and a `?probe=1` on-device readout. `tools/home_harness.py` is disarmed for good (it never
> rendered a footer); verification is the iPhone simulator (real Mobile Safari) plus headless
> Chrome for desktop widths. Audit, designs and plan: `docs/archive/REVIEW-2026-09-13-front-page-ios.md`.
>
> **Changed 2026-08-07: the prompt layer — the discovery quota now means PRIMARY discovery.** Any
> unregistered domain satisfied it, so a first-time mainstream outlet counted as a discovery. Only a
> new **primary/institutional publisher** does now — a lab, university, research institute, journal,
> observatory, regulator, government body or ministry, court, parliament, federation, standards body,
> or the first-party site of the organization the story is about. **The test is what KIND OF BODY
> published the page, not the registry's `class:` field**, which feeds the saturation math and files
> plenty of universities and institutes as `outlet`. `[new source]` tagging is untouched (registry
> bookkeeping, every unregistered domain, outlet or not) — it is the *quota* that narrowed, and an
> honest waiver is the intended outcome when the edition surfaced no new primary. The rule lands in
> `_shared/feed-first-source-order.md` + `newsroom-ethos.md` **and** in `preflight.py`'s printed plan,
> so the plan and the rule cannot drift apart. Per stream: **news** gained a **primary-document rule**
> (when the story IS a document — a ruling, bill, regulator's decision, official report — fetch it
> from the court's/parliament's/regulator's own site and cite it alongside the outlet; the article is
> what tells you the document exists, not a substitute for it). **ai-ml**'s arXiv section must **rank
> then cut** — strongest first, never submission order — and open with a 2–4 sentence throughline;
> the ~8–12 is a ceiling, not a quota. **science** must probe **two dormant registry candidates
> before waiving** discovery and name them in the waiver reason; a `candidates_to_try` domain is
> already registered, so probing it can be neither tagged nor counted — the one path from it to a
> real discovery is landing on a newsroom SUBdomain that isn't (`ai.ethz.ch` is its own domain, not
> `ethz.ch`) — plus a Swiss/European relevance pass after drafting: write the angle into the item
> where it is real, leave the item alone where it is not, because a manufactured local hook is worse
> than none. **Evaluator:** feedback triage is completeness-first — every window `ev:"feedback"` event
> with a non-empty `reason`, selected by the EVENT's own `ts` (a vote cast this week on an older story
> still counts), gets an explicit disposition: applied / deferred / rejected. The noise filter decides
> what becomes a proposal, never what gets listed. Its manual push fallback — the one git escape hatch
> left outside `publish.py` — was still `git push origin main`, i.e. the exact defect above; it and
> both prompts' FAILED-reaction lines now say `git push origin HEAD:refs/heads/main`.
>
> Spec suite 502 → 545 (539 pass locally; the 6 failures are environment-dependent — PyYAML date
> coercion in `test_sources_registry` ×5 and `test_reconcile_lint` ×1 — and fail identically at the
> prior HEAD).

> **Changed 2026-07-25: reader-site fixes — passkeys-only writes, sessions that
> actually live, editorial votes, both-thumbs reasons, a reader-facing "How this works".**
> Diagnosed by a 4-agent workflow, applied by hand. **(1) Sessions were dying silently**, three
> ways: the 30-day rolling threshold left a dead zone (KV TTL anchors to the last PUT, so weeks
> of daily visits extended nothing and the session expired 90 days after the last ROLL, not the
> last visit); rolling fired only from /readstate + /prefs; and a just-issued token could 401 off
> an eventually-consistent KV read and get dropped seconds after login. Now: rolling is daily on
> ANY authed use (incl. /submit + /propose), a 401 opens the Sync panel with a visible
> "session expired — sign in again" nudge instead of the silent flip (roaming quietly stopping
> was the symptom), and sessions under a minute old get a grace pass. **(2) Passkeys-only:** the
> shared `WIDGET_KEY` site password, `X-Widget-Key` header and site-unlock modal are gone
> end-to-end; /submit + /propose now 401 without a session Bearer, sit behind site-origin CORS,
> pin `reader` from the session, and allowlist `story_id` (`st-`/`ed-` shapes). The propose-form
> wiring moved from custom.html into home.html beside the session helpers. Consequence, accepted:
> a WebAuthn-less browser is read-only — no password fallback. The Worker secret WIDGET_KEY can
> be deleted after the deploy is verified. **(3) Editorial cards are votable** — the vote handler
> was always card-agnostic, only the markup skipped them; their `ed-<stream>-<date>` ids resolve
> in fold.py as themselves (per-stream tallies + raw Evaluator events; deliberately never a
> ledger story node), where before the fix every editorial vote would have sat UNRESOLVED
> forever while the UI said "thanks". **(4) Reasons on both thumbs** — the entire down-only gate
> was one `=== -1` in the client; the reason box's send now resolves polarity LIVE from the
> active thumb (the memoized input's hardcoded `-1` would have mis-signed reasons after a vote
> switch), up-votes get the box without focus-steal, and the Evaluator prompt gained the
> 👍-reinforcement wording rule. **(5) Voting no longer implicitly marks read** — the implicit
> mark made the explicit ✓ toggle look broken (vote, then ✓ "un-marked" a card the reader never
> knowingly marked); ✓ and opening the headline are the only read paths now. **(6) The
> "How this works" modal was rewritten for a READER** (what is this, who writes it, what keeps
> it honest, what your clicks do) replacing the builder-narration — which had also gone stale
> (it still described the removed Gmail drafts). Known residue: the hiw SVGs still draw a
> "GMAIL DRAFT" boundary node — they need a regeneration pass. Smoke 52/52; fold suite 20/20
> incl. two new pins (ed- resolution, up-reason survival).

> **Removed 2026-07-25: the Gmail digests.** ntfy + the homepage feed are now the only
> reader surfaces. The email step is gone from News, Weekend and the Evaluator (and the vacuous
> "this routine sends no email" note from Science and Sports); no prompt mentions Gmail,
> `create_draft`, or an address any more. Two things had to move rather than just be deleted: the
> Evaluator surfaced **reader brief-proposals** (`proposals/*.jsonl`, submitted from the homepage
> form) *through* that email, so they now go into the review itself under Open questions — deleting
> the email alone would have silently dropped every reader-submitted topic; and the cold-run path's
> "do NOT create an email draft" clause is gone. `prompts.html` no longer redacts an address at
> render (all six filters were no-ops once the digests went), so `check_publish.py` will now FAIL
> loudly if personal data reappears in a published prompt instead of scrubbing it silently — the
> intended signal. The Gmail MCP connector is still attached to the triggers; it is inert and
> removing it is a separate `RemoteTrigger` change.
>
> **Reviewed 2026-07-25: four-lens review of the day's change + the refactor it asked for.**
> A functional lens re-ran the whole pipeline against a repo copy (fresh git, local bare origin,
> `plane/bake.py` stubbed so a fabricated story could not reach the live plane) and every artifact
> checked out: derived front matter, anchors, computed footer, index + ledger + verdict snapshot,
> homefeed carrying the writer's own `topics`/`importance`, stub with defaulted title/tag, commit
> pushed — for a writer run AND an evaluator run. Three real edge cases in `ensure_front_matter`
> came out of the correctness lens and are fixed with tests: a body starting with a blank line put
> `published: true` OUTSIDE the front matter (string-partition surgery replaced by matching the
> whole block by span); the `published:` check scanned only `text[:600]`, so a long title earned a
> duplicate key while an early body line wrongly skipped the repair (now scans the block only); and
> `GENERATED_TS_RE` was unanchored, able to take its timestamp from a story's own text (now anchored
> on the word *Generated*). An unterminated block is now left alone with a warning instead of
> getting a second one. **Refactor** (the review's headline finding): the five writer prompts each
> repeated the same publish block, so it moved into `_shared/publish-step.md` +
> `_shared/publish-outcomes.md`, bracketing the one genuinely per-stream line (the `{teaser}` rule).
> Extraction was done the byte-identical way — the shared run was computed by comparing the five
> sections line-for-line, and the regenerated prompts differ from the pre-extraction files ONLY in
> two intended wording changes. Also: `publish.py`'s `EMBED_DEFAULTS` deleted (both consumers —
> `dedup.py` and `plane/bake.py` — now default the endpoint themselves, so the token literal count
> went DOWN), `run_step`'s now-unused `env` parameter dropped, `normalize_front_matter` reuses
> `_iso_offset` instead of re-inlining it, and `COMMIT_TITLE` → `EDITION_NAME` (it names the
> edition in three places now, not just the commit).
>
> **Two majors from the same review, both fixed.** (1) **A future front-matter date is now
> impossible.** Jekyll's `future` defaults to false and `_config.yml` never overrides it, so a
> front-matter date ahead of the build clock drops the post from the site — silently, and for the
> evaluator that is the one page a notification links to. The stamp is now clamped to `now` with a
> loud WARNING when `--date` runs ahead of the clock, and — the root fix — **the stub's click URL is
> derived from the front-matter date actually written**, not from `--date`, so the page and the link
> to it can no longer come from different sources. (2) **The evaluator regained a crash fallback:**
> moving it onto `publish.py` put it on a code path that can raise before reaching the controlled
> FAILED checks, while writers kept DEDUP.md's manual escape hatch; `weekly-evaluator.md` now
> carries the equivalent (front-matter block + `git add … reader-profile.md` + commit + push). Two
> stale prompt lines the change had left behind (a renamed cross-reference, a cold-run instruction
> still saying to hand-write front matter) are also fixed. Spec suite 425 → 432, and the
> front-matter tests are now clock-relative: they had hardcoded dates and times, which the new clamp
> exposed as latent flakiness — a fixed 08:03 stamp is "the future" to a suite run at 01:56.
>
> **Added 2026-07-25: registry expansion — 187 → 234 domains, every one probe-verified.**
> Discovery was starving at the two thinnest desks: **science** cited 5 distinct domains in 30 days
> with nature.com saturated at 42% and its quota waived in 75% of editions; **sports** cited 4, with
> srf.ch saturated and the quota waived in EVERY edition. 20 new sources were added — 7 each to
> science (eLife, PLOS, PNAS, LBL, ORNL, IOP, Semantic Scholar's API), sports (L'Équipe, kicker,
> Autosport, ESPN) and news (UN News, ECB press, Le Monde, El País, ANSA, DW, RFI — the linguistic
> spread the 0.84 top-5 share needed), then a scouted second wave took it to 47 new domains:
> Fermilab/NOAA/USGS-quakes/NOIRLab/NRAO/AAS Nova/APS-Physics and MPG for science; MLCommons, NIST,
> ACL Anthology, NVIDIA, Epoch, Stanford HAI, Cohere, DeepSeek for ai-ml/weekend; Tour de Suisse,
> Diamond League, ITA, IIHF, Le Tour for sports; European Parliament, UN Geneva, WHO, WTO, Fedlex,
> FINMA, BIS and canton Vaud's press releases for news. `letemps.ch` gained the `sports` stream (its
> sport feed verified fresh) rather than registering an unknown sports outlet. **`reach` is measured, never
> guessed:** each candidate was fetched through `tools/fetch.py` with the bearer stripped (a success
> there is genuinely direct) and then via `--proxy`, with the payload classified so a 200 that is
> really a JS shell cannot be recorded as a working feed. Only feed/JSON responders were registered;
> **A freshness gate was added after the first pass shipped a corpse:** `worldathletics.org/rss`
> answers 200 with 50 items whose newest is 1471 days old, and `gazzetta.it` 959 — both were removed
> again; `news.cnrs.fr`, which a scout reported as "200, valid RSS", is 4189 days stale and never
> entered. Reachable is not alive. Candidates were rejected wholesale, including `openreview.net` (403 direct, and the proxy returns
> the SPA shell rather than API JSON — the ai-ml/weekend prompts list it as a fallback that in fact
> never resolves) and a batch whose feed URLs simply 404. Entries enter as `status: candidate`, so
> preflight surfaces them in both the fetch list and `candidates_to_try` and the lifecycle promotes
> them on real citations. **All 47 carry their evidence in the file**: each `seed` note records the
> HTTP status, payload type and — for the 39 real feeds — the age of the newest item (`newest 0d`,
> `newest 26d`, `newest undated` for IIHF's date-less feed); the 7 feed-less entries say so
> explicitly rather than implying a feed exists. Recording that took a second pass, because the
> prober kept dying mid-run at the same item: `news.un.org` answers **gzip**, and decoding the raw
> stream as UTF-8 raised `UnicodeDecodeError` — the freshness fetch now reads bytes and decompresses.
> All eight domains that pass had missed re-probed clean (newest 0d). The file was edited through `registry.py`'s own loader/dumper with a guard
> asserting all 187 pre-existing entries stay byte-identical (it fired once, correctly: the file is
> NOT alphabetical — `sync` appends — so re-sorting would have churned every entry); the resulting
> diff is +285 lines, zero deletions, and `registry.py sync` reports "nothing to fold".
>
> **Changed 2026-07-25: deterministic procedure removed FROM the prompts.** The
> 2026-07-18 determinization moved the mechanics into tools but left the prompts still *narrating*
> them — publish.py's 10-step list, the fetch chain's internals, the `DONE`/`FAILED` taxonomy, the
> bridge/Drive infrastructure notes, per-stream reachability tables. Those are gone; what a tool
> derives is no longer transcribed for the model, while everything the model alone produces
> (`[via snippet]` / `[new source]` / `[ongoing since]` tagging, the Discovery footer contract,
> beat + importance rubric, `final.json` and candidate contracts, ONGOING keep/drop, date
> discipline) is untouched. Three enabling tool changes let incantations leave the prompts
> rather than merely move: **(1)** `dedup.py` defaults the embed-proxy worker/token (the same
> constants `publish.py` already injects), so DEDUP.md Step A is a bare command and the
> `EMBED_WORKER_URL=… EMBED_TOKEN=…` block is deleted — verified live with both vars unset;
> **(2)** the Step-A verdict snapshot rides along inside `publish.py` (both `/tmp` files are still
> on disk), one fewer command in the writer's hands; **(3)** `publish.py --slug evaluator` — stub
> (clicking through to the review page, the one post still rendered) + the honest git tail, no
> story preprocessing — replaces the Evaluator's hand-rolled `$(date -u …)` stub JSON, manual
> quote-escaping and `git add/commit/push` block, and it inherits the rebase retry, the
> commit-failure semantics and the bare-date normalization that block never had. Weekend's
> cross-cutting grounding now calls `tools/plane/query.py entities|thread` (local ledger) instead
> of raw `curl` + bearer against the Worker twin. `assemble.py` also resolves a `{slug}` token per
> generated file, so each prompt now carries its own literal `preflight.py --slug news` instead of
> making the routine work out its slug at fire time.
>
> **Second wave, same day — the last derivable things left the prompts.** **(4) Front matter is
> derived**, not dictated: a routine writes the brief BODY and `publish.py` prepends the block
> (layout/title/categories from the slug, `published: true` for the review, date = the brief's own
> `_Generated` stamp with the DATE part pinned to the edition's — Jekyll builds the permalink from
> front matter while the stub links from `--date`, so a midnight-crossing run would otherwise
> publish the review at a URL its own notification 404s on). Replayed against the last 11 real
> briefs, the derived block matches what the routines hand-wrote field-for-field. **(5)
> `--notify-title` and `--notify-tags` now default from (slug, date)** — the teaser is the only
> notification input a writer still supplies. **(6) `metrics.py` refreshes source-health itself**,
> so the Evaluator's fire-start is one command instead of two plus a stated ordering rule.
> **(7)** An adversarial audit of the cuts (three lenses; the contract lens found nothing lost)
> surfaced a REAL pre-existing hole this change would have made permanent: the Evaluator's bounded
> auto-apply writes `reader-profile.md`, which sits under none of the staged paths — every past
> landing (e.g. `c353f7b`) happened only because the model hand-extended its own `git add`, an
> improvisation the one-command tail forbids. `publish.py` now stages `reader-profile.md` for
> `--slug evaluator` only (writers just read it).
>
> Net over the whole read surface (prompt + DEDUP.md): −12.6% — news −16.2%, DEDUP.md −25.7%
> (237 → 174 lines), a News run reading ~20% less plumbing; spec suite 397 → 425. Watch is NOT
> included — it is un-shimmed (live prompt inline in the trigger) and is already
> all-invocations-plus-one-judgment, so it has nothing to cut.

> **Fixed 2026-07-18 (post-audit, latest): eight hardening fixes from an external read-only
> audit (codex, at 63683b1).** (1) `publish.py` git tail is now honest: commit results are
> checked (a failed commit + no-op push used to print DONE), fold-free `git add` pathspecs are
> filtered to existing dirs, push-failure notes are amended INTO the commit, and commit/push
> failure exits 1 with FAILED — covered by real-git tests (`RealGitTest`). (2) The editorial
> extractor no longer emits Markdown `---` rules as prose (both live cards showed one), skips
> fenced code, and escapes `&` in linked URLs exactly once — `test_editorials.py` pins all
> three. (3) Sports fully integrated into weekly QA: evaluator prompt (cadence, inputs, quotas,
> §K range), `/prompts/` page, homepage diagram (five desks). (4) `/prompts/` redacts the
> notification email at render (`replace` filter); `check_publish.py` gained an
> `include_relative` scan (excluded files republished THROUGH pages were invisible to the
> path-based check); `routines/README.md` corrected — the prompts page is deliberate
> transparency, the files are public content. (5) Registry write-contention: fold-free
> `registry.py sync` never rewrites the YAML (an untouched file can't merge-conflict) but
> still purges dead buffer entries + the append buffers got `merge=union`; SPIKE C1 amended —
> per-edition sync is deliberate (the evaluator-only cadence starved discovery 07-07→07-10).
> (6) GPG policy scoped in both CLAUDE.mds: automation commits are unsigned by design,
> interactive commits stay signed. (7) Stale §3/§5.2 pgvector banners marked SUPERSEDED; §1.4
> feedback re-scoped homepage-only. (8) `sources/lint.py` tag-integrity is replay-stable:
> novelty judged against the domain's earliest registry lifecycle date vs the post date, not
> today's registry (17/19 replayed editions false-flagged before); same-day registrations are
> attributed by creation stream, so a sibling edition's fresh domain still flags tag_false and
> earns no quota credit. A 2-Opus adversarial pass then hardened the fixes themselves (5
> execution-verified findings folded in: the sibling-day lint hole, a tag_missing flood on
> pre-registry editions, dead-buffer candidates_open inflation, a page-global redaction
> whitelist bypass in check_publish, and unmatched-fence prose loss in the editorial
> extractor — all pinned by tests). Plus the audit's two unnumbered risks: homepage URL
> dedup now keeps the NEWEST telling of a re-cited primary URL (in-place supersede;
> same-date cross-stream repeats keep the first), and `dedup.canon_url` keeps
> discriminating query params (tracking-stripped, sorted) so query-keyed CMS stories
> (`watch?v=`, `article.php?id=`) no longer falsely collide into an unconditional
> exact-key drop — the reverse miss still falls through to the cosine check. The
> canon/norm split itself stays deliberate: identity key vs feed↔index join key.

> **Fixed 2026-07-18 (night): editorial sections restored to the homepage.** Retiring
> the brief pages orphaned the briefs' SECTION-level synthesis prose — Weekend's "Cross-cutting
> threads" and the Science/Sports "Why it matters" roundups are not per-story content, so the
> homefeed never carried them and they became unreachable anywhere on the site.
> `build_stories_feed.py` now extracts those sections (heading-matched, emoji/hyphen-tolerant;
> latest edition per stream, ≤3, sanitized inline HTML — links/bold/em rebuilt from escaped
> text) into `feed.editorials`; the homepage renders them as 2-col **AI-editorial** cards (panel
> background, inverted "AI editorial" chip, italic title, and a standing disclosure line —
> "Opinion, written by the desk's AI … not itself sourced reporting") placed at the top of the
> grid. Editorial cards hide under beat filters; since later the same evening they are
> read-markable like stories (explicit ✓ only — no headline-open or vote implicit paths, as they
> have neither), keyed `ed-<stream>-<date>` on the article element in the same `homeRead:v1`
> map, so they count in the unread badge, obey the Unread/Read filter, and roam through the
> `/readstate` sync unchanged (the Worker is key-agnostic). A fresh editorial for the same desk
> gets a new id and comes back unread. Two landed on
> rebuild: Weekend 07-18 (5 paras) + Science 07-08 (2 paras). One self-inflicted bug caught by
> the suite mid-build: a duplicate `_MONTHS` constant shifted every card's date label by a
> month — the goldens flagged it instantly.

> **Added 2026-07-18 (night, later): writers WIRED to the plane — continuity gets real data.**
> Two hooks, both live at the next fires: **(1)** `dedup.py check` now enriches every ONGOING
> verdict with `thread` — the matched story's ACTUAL coverage arc (last ≤8 entries
> `{date, headline, event_date?}`) fetched from `/plane/thread` (same host + bearer the check
> already uses; best-effort, ≤10 distinct threads, a plane outage degrades to prior behavior).
> DEDUP.md Step B binds the writers to it: sequence claims ("seventh consecutive night") must
> match the timeline's entries, the arc's start date comes from its first row, and one clause
> of arc context replaces re-explained background. Zero new prompt steps — the enrichment rides
> the verdicts JSON the writers already read. **(2)** The Weekend cross-cutting-threads section
> now grounds itself in `/plane/entities` (the week's recurring actors, cross-stream) +
> `/plane/thread` (a candidate theme's real arc) before writing — the data proves a theme
> cross-cuts; judgment still picks and develops it. Live-verified end to end: a crafted
> Iran/Hormuz candidate came back ONGOING (0.820) with its thread's 6-row timeline attached;
> an unrelated control stayed NEW/bare. Spec suite 364 → 366.

> **Added 2026-07-18 (night): the plane is now SANDBOX-REACHABLE — mounted on embed-proxy.**
> The analytical plane's queries are served by the embed-proxy Worker as `/plane/*` (search /
> related / thread / entities / beats / sources / stats + bearer-gated `ingest`), same
> hostname, same `EMBED_TOKEN`. Mounted THERE deliberately: the env_018 egress allowlist
> enumerates EXACT hostnames (not `*.workers.dev`) and cannot be edited programmatically — a
> new worker host would be unreachable from the routines; embed-proxy already is. Data path:
> `tools/plane/bake.py` bakes the ledger into a 7.4MB artifact (magic + meta JSON + float32
> vectors + precomputed norms, KV `plane:v1`); the publish tail refreshes it after every
> edition (`publish.py` `plane-push`, non-fatal). The `POST /` embed contract is UNCHANGED and
> never touches KV. Pre-deploy adversarial review (2 Opus agents) confirmed embed-route
> byte-equivalence and caught four real 500s in the new routes (JSON-null body, NaN/overflow
> `days`, `__proto__`-named entities crashing the aggregation, malformed artifact dates) — all
> fixed + pinned in the 23-check smoke (`tools/embed-proxy/test/smoke.mjs`). Live-verified:
> fresh embed of a stored story cosines 1.0000 against its ledger vector; remote search
> parity-IDENTICAL to the local CLI (241ms); Iran thread = 11 stories via the Worker. The
> local CLI remains the offline reference. Routines can now query the plane at compose time —
> prompt wiring (thread-aware continuity framing) is the deliberate next step, not yet done.

> **Added 2026-07-18 (evening): Phase 2 analytical plane BUILT (`tools/plane/`) — SERVERLESS.**
> **The ledger is the database**: `query.py` folds `index/ledger/*.jsonl` in-process via
> `store.py materialize()` (the canonical folding, never re-implemented) on every invocation —
> brute-force cosine for vector search (~1.6k × 1024-dim ≈ 0.2s, no index needed), dict
> groupbys for the graph side. No database, no service, no sync step, no state; stdlib only; a
> fresh clone answers every query with zero setup. Key realization: the ledger's `seen`
> payloads carry the embeddings (base64 f16) — 1,625 stories 2026-05-27→present, ALL with
> vectors, no re-embedding, and the 40-day `index/stories/` pruning is irrelevant. Queries:
> semantic `search` (embeds via embed-proxy, same bge-m3), `related`, `thread` timelines (the
> Iran/Hormuz thread reads as an 11-story line across two streams), `beats`, `entities`,
> `sources`, `stats`. *(A first cut used local Postgres 17 + pgvector per the original §5.2
> sketch — built, loaded, verified, then replaced and uninstalled the SAME evening at Rafael's
> call: a resident server fights the pipeline's zero-infra character and bought nothing at
> this scale. Upgrade path if the corpus ever outgrows brute force: an embedded FILE —
> DuckDB/sqlite-vec — never a server.)* **Graph decision:** no graph DB either — the
> 2026-05-31 calibration showed cosine gives nearness, never relationship type, so the typed
> edges live in fields + groupbys (thread_id, entities, source_domain, affiliations, feedback).
> **Writers now emit `entities`** (DEDUP.md Step C, 2–5 canonical actors/places/artifacts,
> only-when-present like affiliations — old payloads stay byte-identical) as the graph's node
> vocabulary. **Plus a data bug the plane exposed on day one:** the 2026-07-18 weekend run
> recorded 6 stories with BLANK headlines → all six shared legacy id `2026-07-18-weekend-story`
> and one degenerate thread. `record` now has a deterministic backstop (`url_headline()`:
> blank headline → readable URL-derived fallback, distinct ids guaranteed); the six historical
> records are left as-is (homepage recovered their prose via the URL join). Spec suite
> 353 → 363. The plane is read-only and optional: nothing in the publish path depends on it.

> **Changed 2026-07-18: homepage frontend review → slim-down + packing/table fixes.**
> A 4-agent specialist review (css-layout, js-state, architecture reviewers + adversarial Opus
> synthesis; 24 findings verified against source, 2 struck as factually wrong) drove two commits:
> **(1) Slim-down (`e7c8745`)** — `_includes/head/custom.html` 842 → 301 lines. The brief-page
> machinery that outlived the retired pages (story-tagger, og-image/arXiv article-preview loader,
> per-story + overall feedback widgets and their CSS, the `__BRIEF` injection) had silently
> re-targeted the one remaining `single`-layout post — the evaluator review, where it restyled
> review bullets as story headlines with 👍/👎 thumbs posting into the Evaluator's own feedback
> ledger — and is now deleted (recoverable from git). Kept, verified individually: `window.__FB`
> config (homepage grid + propose form read it), the `.page__content` theme stub, unlock modal +
> propose form incl. the shared `.fb-btn` chrome (a cross-use the synthesis missed), Folio tokens,
> and the dark-mode `.page__title a` fix. Evaluator bullets render as plain prose. Two real bugs
> fixed en route: `home_harness.py` had embedded only the FIRST `<script>` block since 2026-07-11
> (the 620-line folio engine went completely untested — one-line `re.findall` fix), and the "How
> this works" modal's focus trap made its `/prompts/` link keyboard-unreachable (two-stop trap
> now). Plus `home.html` consolidation: 11 one-off `:focus-visible` rules → 3 grouped, duplicate
> button rules merged, dead link styling dropped from the now-span beat chip.
> **(2) Packing + tables (`97cbc8c`)** — the fixed harness immediately exposed real masonry holes
> (maxGap 383px at 3 cols, 645px at 2 cols — every large gap an unfilled notch above a 2-col
> lead). Three additions to the folio engine's notch machinery: **eager tallest-fit backfill**
> from the whole remaining queue at notch creation (first-fit-by-arrival was the main culprit);
> **waste-aware lead pair choice** (score top + waste, full-weight penalty for a notch nothing
> left in the queue can ever fill); and a **bottom-steal pass** (residual notches absorb
> bottom-of-column cards — the only cards that move without leaving a hole — with a ≤100px
> shift-steal fallback that trades a 600px+ hole for a small seam on near-miss fits). Measured:
> 1440px 383→187, 800px 645→157, mobile 20 (= the grid gap); zero overlaps at every width; sync
> checks green both signed-out and signed-in. Separately, the theme's light-palette table skin
> rendered the evaluator's Health-Summary header near-invisible on dark paper — post tables are
> re-skinned variable-driven in custom.html (th/td ink-on-panel, hairline borders, striping off).
> All verified live by screenshot: homepage, a filtered re-layout, and the evaluator table.
> **(3) Read-filter roaming** — the All/Unread/Read segmented toggle now roams across devices
> with the beat chips: the `/prefs` object gains a validated `rs` field (`""|"unread"|"read"`,
> invalid coerces to All; feedback-sink Worker + 3 new smoke checks, 46 total), `topicPrefs:v1`
> carries `rs` in the same whole-object LWW shadow (side benefit: the filter persists across
> reloads even signed out — it used to reset to All every load), and the harness stubs
> `GET /prefs` + asserts the roamed filter lands signed-in and zero prefs traffic flows
> signed-out. Worker redeployed same-day.

> **Changed 2026-07-18 (later): individual brief pages retired.** The homepage story feed carries
> every story's full prose (never trimmed, since 2026-07-10), so the per-edition pages at
> `/{y}/{m}/{d}/{slug}/` were redundant — `_config.yml` now sets `published: false` on all posts
> by default. **The `_posts/*.md` files stay** (they remain the data source for
> `build_stories_feed`, `build_stats`, and the Evaluator); only the rendered pages are gone.
> The **Evaluator review keeps its page** (its content is not on the homepage) via a required
> `published: true` in its front matter — template updated, 10 historical reviews backfilled.
> Ripples: brief notification stubs now click through to the site root (`publish.py`), the News +
> Weekend emails end with an `All stories:` homepage link instead of `Full brief:`, and the
> homepage card's beat chip is a plain span (it used to link the edition page). Old ntfy/email
> links to brief pages 404 by design. The brief-page feedback widget path in `custom.html` is
> inert (pages gone, homepage voting unaffected).

> **Added 2026-07-18: determinization of the mechanical tier (less AI, same quality).** Five
> surfaces where a model was replaying deterministic procedure moved into tools; the editorial core
> (research, story selection, writing, ONGOING keep/drop, teasers, evaluator judgment) is untouched.
> **(1) `tools/fetch.py`** — the curl→proxy fallback chain as a logging wrapper (one JSON line per
> attempt to `/tmp/fetch.log`; `--proxy` skips the direct attempt; no bearer in env → proxy step
> auto-skipped, so the Evaluator degrades to direct-only). The prompt-prose fetch dance is gone.
> **(2) `tools/footer.py`** — Coverage-footer telemetry is COMPUTED at publish (registry tier
> split, direct-vs-snippet from `[via snippet]` tags, exact word count + token estimate, `Feeds
> hit` aggregated from the fetch log); writer-authored lines (Languages, Gaps, Discovery,
> stream-specific) preserved. The pipeline's "only health signal" stops being self-reported
> (this supersedes the same-morning self-reported token-estimate footer line, `581dba3`).
> **(3) `tools/publish.py`** — the whole writer publish tail is ONE call: record → anchor →
> footer → source lint → registry/institutions sync → date lint → feed+stats → source health →
> notification stub (real JSON encoding, computed UTC timestamp) → commit/push with the homefeed
> rebase retry; bare front-matter dates normalized to full ISO timestamps. DEDUP.md Steps C.25–E
> collapsed to its step list; the skipped-step failure class (the 07-07→07-10 registry-sync gap)
> is structurally closed. **(4) Evaluator determinized further**: `metrics.py` computes dimensions
> B/D/F/G/H/K/L into `health.json → briefs` plus the off-main self-delivery guard
> (`continuity.off_main`), and `tools/evaluator/linkcheck.py` does dimension C's deterministic
> 20-link sample + curl resolution — "read, don't recount" now covers every countable dimension;
> Opus keeps claim spot-checks, editorial shape (M), halo audit (N), synthesis, proposals.
> **(5) Watch gate**: `tools/watch/due.py` (cooldown arithmetic; quiet ticks stop after one Bash
> call printing `NONE DUE`) + `tools/watch/fire.py match|push` (stub + targeted `last_fired`
> rewrite preserving YAML formatting + commit/push) — Haiku's only remaining job is the
> WebSearch-snippet `match_when` judgment; trigger prompt updated in place (still un-shimmed,
> `routines/watch.md` mirrors it). Spec suite 317 → 353.

> **Added 2026-07-17: Sports stream + topic-selection sync.** (1) **Sports** — a fifth writer
> (`claude-opus-4-8`, weekly Monday `0 7 * * 1`, `_posts/{d}-sports.md`, no email). Scope: Swiss +
> global majors (Super League/Swiss NT, UEFA + big-5 football, F1, tennis, alpine skiing, NL/NHL
> hockey). Primary-source discipline mapped to sport: T1 = official results/standings + federation
> announcements + CAS/WADA rulings; the transfer-rumour exception (official confirmation is the
> fact, everything earlier tagged `[rumour]`); anti-commodity mandate (lead with what a result
> *means*, never the score). `routines/src/sports.md` → `assemble.py`; single-topic beat `sports`
> (`build_stories_feed` TOPICS `#c26b2e` + stream guard); `sports` added to every stream
> enumeration (build_stories_feed, build_stats, sources/{registry,health,lint,preflight},
> dedup, store/verdicts) and the shared beat vocab; registry seeded with 16 sports sources
> (15 official T1 + BBC Sport, plus SRF gains a `sports` stream). Trigger id: `trig_01PfmuHXkgjhZREW6XfztZrb`
> (weekly Mon `0 7 * * 1`; first run 2026-07-20; see `routines/MANIFEST.md`). (2) **Topic-selection sync** — the homepage beat-chip
> selection now roams across devices via the feedback Worker's new `GET|POST /prefs` route
> (`prefs:{reader}` KV, whole-object LWW-by-ts; the selection is one statement of intent, so it
> replaces rather than merges). Frontend mirrors read-state's local-first model (`topicPrefs:v1`,
> debounced push, pull+merge on login). CORS restricted to the site origin like `/readstate`.

> **Added 2026-07-10: whole-system evaluation fixes + passkey accounts (plan
> `go-ahead-i-trust-memoized-cray`).** A 9-agent read-only sweep found three criticals; all fixed
> same-day. **(1) Bridge v2** (`bridge.sh`, local): `pages_selfheal` now polls
> `repos/…/pages/builds/latest` (the 2026-07-03 version read `GET /pages` `.status`, which reflects
> the *served* deploy — it missed the Jul-9 wedge for ~23h) and also detects a **built-but-stale
> SHA** vs `origin/main` (push/build race → `POST /pages/builds` rebuild, rate-limited via a state
> file); dirty-tree resilience (auto-`stash --include-untracked` → `pull --rebase` → `stash apply`;
> a stray local edit no longer kills the tick — 31 prior silent aborts); timestamped ticks,
> self-rotating log at `~/Library/Logs/news-brief-bridge.log`. **(2) Source diversification
> unblocked**: `registry.py sync` was never invoked anywhere (candidates.jsonl grew, registry
> starved, `candidates_to_try` = 0 for news/science) — now DEDUP **Step C.25b** (every writer, right
> after `lint.py`); registry seeded to 137 domains (18 probation science venue seeds +
> retired-stream backfill); fossil T1/T2 domain tables deleted from writer prompts (sources come
> from the preflight plan); `lint.py append_candidates` made idempotent. **(3) Story identity**:
> `dedup.py record` re-runs now **converge** on the first run's sids (norm_url → cited-urls overlap
> → cosine ≥0.93); `tools/store/reconcile.py` is a report-only publish-sid⁄edition-index integrity
> lint; the 2026-07-07 Cuba fork healed via a `merged-into:` ledger status event. **Evaluator loop
> closed before the Sunday fire**: `proposals/reader-model-2026-07-05.json` backfilled + stamped,
> two reader-validated preferences applied to `reader-profile.md`, **bounded auto-apply granted**
> (evaluator may append dated "Learned preferences" lines itself — append-only, real-feedback-only;
> registry/source-weights stay human-gated), new dimension M (editorial shape: vendor-PR-lead share,
> aggregator-shape, personalization), self-delivery guard (stale continuity + `claude/*` branch
> check), weekend ~50/50±15pp bias target. **Writer prompts**: News gains lead-first rule +
> per-story depth spec; affiliations mandatory-Semantic-Scholar → best-effort chain (arXiv native →
> S2 one-attempt → OpenAlex → omit); operational telemetry footers moved into HTML comments
> (evaluator still reads them in raw markdown); Weekend quotas → quality-capped ceilings.
> **Homepage**: story text is never trimmed (`_trim` deleted from `build_stories_feed.py` — the text
> is the whole point); Brief-tier cards render folded (headline-only, click-to-expand — presentation
> only, full text always in the DOM). **Passkey accounts + read-state sync** (SPIKE
> 2026-07-07-read-state-sync, SHIPPED): feedback-sink Worker gains WebAuthn auth
> (`@simplewebauthn/server` — first bundled-dep worker; invite-gated registration via new secret
> `INVITE_TOKEN`, discoverable credentials, UV required, rpID `khalic-lab.github.io`) + 90-day
> rolling KV sessions + `GET/POST /readstate` (per-reader `{sid:{ts,v}}` LWW tombstone map, 64KB/
> 2000-entry caps, 90-day age-out; CORS on `/auth/*`+`/readstate` locked to the site origin);
> homepage client syncs `homeRead:v1` through a `syncState:v1` shadow (debounced 30s push +
> visibility flush, keepalive fetch; signed-out = zero sync traffic); votes carry the session
> bearer → server-pinned `reader`. Spec suite now 274 tests; harness gained SYNCCHECK headless
> assertions.

> **Added 2026-07-10 (later): the affiliation element**
> (`docs/SPIKE-2026-07-10-affiliation-element.md` — prior-art + live-API measurements behind
> every choice below; supersedes the "best-effort chain" wording in the block above).
> **Principle: affiliation is the paper's provenance, displayed and recorded — never a
> selection signal** (LLM judges measurably over-reject low-prestige affiliations,
> arXiv:2509.15122; every papers prompt now carries an explicit anti-halo guard).
> **Retrieval** (measured 2026-07-10): index APIs cannot do this for preprints — S2 has
> nothing for hours-old papers, and OpenAlex's arXiv records carry EMPTY institutions even
> once indexed (~6-day lag) — so arXiv preprints read the paper's own HTML author block via
> the fetch-proxy (~97% of new submissions; the 2026-07-10 ai-ml fire went 10/10 this way),
> bioRxiv/medRxiv use the details-API's `author_corresponding_institution`, and journal DOIs
> use OpenAlex (institutions resolved — verified on fresh Nature papers). Shared partial
> `routines/_shared/affiliations.md` (byline format law `AUTHORS (Inst1; Inst2; Inst3)`,
> ≤3 then `+N more`, sentinel `(affiliation not listed)`, ONE extra fetch per paper max).
> **Data:** Step C final.json gains `"affiliations": [...]` → persisted on index records
> (only-when-present; old payloads stay byte-identical) → ledger via the verbatim dual-write;
> `dedup.py parse_affiliations` + `affil-backfill` patched 52 historical records from post
> bylines (idempotent, ledger untouched; the parser rejects link targets, author-count/
> author-annotation fragments, paper-name-before-`et al.` parens, and anything after the
> first backtick tag — every trap the June single-line bylines actually contained). **Display:** homepage card source line is
> institution-first — `ETH Zurich · arxiv.org` (`affiliation_label`, ≤2 names then `+N`;
> proper case inside the lowercased src line; wraps, never ellipsized). **Ledger:**
> `sources/institutions.yml` (`tools/sources/institutions.py sync`, DEDUP Step C.25c) — the
> registry's twin keyed by canonical institution name: citations/streams/first_seen/
> last_cited/lifecycle, probation→established at the same ≥5 floor, hand-curated `aliases:`
> fold variants self-healingly; bootstrapped from the backfilled citations, then hand-seeded
> to 167 entries with every `class` set (39 frontier-lab, 39 university, 36 government,
> 22 industry, 31 independent — the big-lab catalog spans US/EU/CN/JP/KR frontier labs,
> big-tech research arms, AI-safety orgs, and national labs). The `aliases:` map is mirrored
> into the writer prompts as a generated canonical-names block in
> `routines/_shared/affiliations.md` (`institutions.py sync-prompts` + `assemble.py`;
> `sync-prompts --check` runs inside the spec suite, so an alias edit that skips the mirror
> fails the tests) — bylines are canonical at the source, the ledger fold is the backstop.
> NO imported prestige rank (CSRankings/Nature Index considered and rejected).
> **Evaluator:** new dimension N — affiliation coverage rate (target <20% sentinel; was 70%
> on 2026-07-07 under the API chain) + halo audit (unaffiliated papers must not
> systematically score importance 1). Spec suite 274 → 304.

> **Added 2026-07-07: story-store migration, steps 1–4 (`docs/SPIKE-2026-07-07-continuous-news.md`).**
> The story (not the edition) is now the durable unit. **Identity:** `st-{sha1(norm_url)[:12]}`
> (`tools/store/store.py`). **Primary store:** an append-only event ledger
> `index/ledger/{ingest-day}.jsonl` (`seen/update/publish/status/feedback` events; `.gitattributes`
> `merge=union`; materialized snapshot `.materialized.json` is git-ignored, regenerated per consumer).
> `dedup.py record` **dual-writes**: the legacy per-edition `index/stories/*.jsonl` stays byte-identical
> (retire at end of migration) + `seen`/`publish` ledger events (non-fatal on failure — a broken ledger
> never costs an edition). History backfilled (`tools/store/backfill.py`, 1456 records → 1411 stories
> after URL-fold). **Anchors:** Step C.25 runs `tools/store/anchor.py --index <edition file>` (bullet
> `<a id="st-…">` / H3 kramdown IAL) so brief-page votes and homefeed votes (`sid` in `homefeed.json`)
> share the store id. **Feedback:** folded continuously by the bridge (`tools/feedback/fold.py` after
> drain) — resolution direct/legacy/url, `ev:"feedback"` appended BEFORE `consumed:true` flips; the
> Evaluator's 7-day window arithmetic is retired (the 27%-orphaning class is structurally impossible).
> **Sources:** `sources/registry.yml` (bootstrapped citation-driven from live streams, retired-pipeline
> domains excluded; credibility lifecycle candidate→probation→established; since 2026-11-27 sync
> promotes on index citations and applies two-week computed reach flips, and judgment transitions stay
> human-gated; machine appends go to `sources/candidates.jsonl`, folded by `registry.py sync`;
> `last-cited.jsonl` has no producer, so preflight computes dormancy from the index).
> Writers' first research action = `tools/sources/preflight.py --slug {slug}`; `lint.py` checks
> `[new source]` tags / Discovery footer / caps at Step C.25; `health.py` → `_data/source-health.json`
> at Step D. **Caps + discovery quota are REPORT-ONLY** until armed (SPIKE step 5, data-gated).
> **Evaluator:** `tools/evaluator/metrics.py` → `_data/health.json` computes the mechanical dimensions;
> proposals also machine-readable (`proposals/*-{date}.{json,yml}`, `applied:true` stamp protocol);
> Sunday source-scout duty (≤20 fetches through tools/fetch.py; the evaluator holds the fetch-proxy token since 2026-11-27, previously none by
> design). Spec suite: `python3 -m unittest discover -s tools/tests` (212+ tests, RED/GREEN-committed).

> **Added 2026-07-03: Pages deploy self-heal + News moved to midday.** *(Self-heal superseded
> 2026-07-10 — see the block above: it now polls `pages/builds/latest` and catches stale-SHA races.)*
> News trigger cron `0 17 * * *`
> → `0 10 * * *` (UTC) — 19:00 → 12:00 Bern (summer; fixed-UTC cron, so 11:00 Bern in winter). See the
> writers table above. Separately: a transient GitHub Pages deploy failure poisons the current commit
> SHA (Pages deployments are keyed by SHA, and **nothing retries a failed Pages build**), freezing the
> site on the last good deploy — this stranded 2026-07-02's brief for ~15h because no later commit was
> pushed overnight to advance the SHA. The **bridge now self-heals** (`bridge.sh` step 4): after its
> normal push, on a *quiet* tick (nothing else advanced the SHA) it queries the Pages status API and, if
> `errored`, pushes an empty commit to mint a fresh deployment ID (rate-limited to ≤1 retry / 25 min;
> pings ntfy). The manual fix is the same — a **new commit**; rebuilding the *same* SHA (`POST
> /pages/builds` or a workflow rerun) just re-collides with the failed record ("Deployment failed, try
> again later"). Caveat: the bridge runs 07–22h, so a post-22:00 Pages failure heals at 07:00. See the
> `pages-deploy-wedge` memory for the full diagnosis.

> **Fixed 2026-07-03: Evaluator + Watch `outcomes` stranding.** Both triggers carried a
> `session_context.outcomes.git_repository.branches` key the writers don't have; it silently diverted
> each run's output onto a fresh `claude/{admiring-edison,serene-mayer}-*` branch while the session
> believed its `git push origin main` succeeded. Every Sunday review since 2026-05-31 (except 06-14)
> stranded that way — the Evaluator wasn't dead, its delivery was hijacked — along with one 06-17
> Watch fire. The four reviews + their `consumed:true` feedback flips were recovered to main and the
> `outcomes` / `autofix_on_pr_create` keys removed from both triggers (see `routines/MANIFEST.md`).

> **Removed 2026-06-18:** the dedicated Markets routine and all market content. The Markets
> routine (was `trig_01GBugAS5qw88yQK3tv8kKWx`, cron `30 18 * * 1-5`) had been disabled since
> 2026-05-30; on 2026-06-18 the Morning Overview's pre-open market snapshot section was dropped
> too, and the dedup snapshot-genre collapse machinery removed — so **no brief emits market
> content**. The consolidated evening email covers three streams (World/Switzerland, AI/ML,
> Cyber+Papers). Published May market briefs are kept as a frozen archive; the disabled trigger
> config is retained server-side (the RemoteTrigger API exposes no delete).

> **Redesigned 2026-06-29 (cadence + topics — `docs/SPIKE-2026-06-29-cadence-redesign.md`).** Replaced the
> old daily Overview + Cyber+Papers + AI/ML cadence with the per-topic lineup above: **News** (daily midday,
> CH+world — retargets the Morning Overview trigger), **AI/ML** (Tue+Fri midday, now also carries ALL arXiv
> ML papers + author affiliations), **Science** (NEW weekly Wed, non-AI science — retargets the Cyber+Papers
> trigger), **Weekend** (now the in-depth weekly revisit; dedup scoped to its own slug via `--only-slug`).
> **Security/cyber dropped pipeline-wide; the consolidated evening email is gone** (News = News-only weekday
> email; AI/ML + Science = none; Weekend keeps its digest). Trigger IDs are REUSED (no delete API); the
> `overview`/`cyber-papers` slugs are retired (old posts + index files kept as archive). **Triggers now run
> BOOTSTRAP SHIMS** (except Watch) that `git pull` + read `routines/<slug>.md` at fire time — so prompt edits
> are repo-only, no RemoteTrigger mirror (see `routines/MANIFEST.md` + CLAUDE.md "Editing a routine").
> Affiliations: Semantic Scholar `authors.affiliations` on AI/ML, Science, Weekend paper items.

> **Changed 2026-05-30:** Per-routine model tiers split by job (see `docs/SPIKE-model-tiering.md`):
> **writing** — the 4 writers (Overview, AI/ML, Cyber+Papers, Weekend) moved
> `claude-sonnet-4-6` → `claude-opus-4-8` (latest Opus) for reader-facing quality;
> **analysis** — the Weekly Evaluator moved `claude-opus-4-7` → `claude-opus-4-8` (weekly QA backstop);
> **polling** — Watch moved `claude-sonnet-4-6` → `claude-haiku-4-5` (high-frequency,
> mechanical snippet judgment — does not write or analyze briefs). Same date: the
> pedagogical-tone block's "hardest case" rule was tightened — pure-math / hep-th / quant-ph
> results must now be explained (stakes + concrete anchor + honest scope), not flagged-and-skipped.

### 1.2 Data model (what lives where)

| Artifact | Location | Shape | Producer → Consumer |
|---|---|---|---|
| Brief | `_posts/{YYYY-MM-DD}-{slug}.md` | front-matter (`layout,title,date,categories`) + body + Coverage footer | writer → homefeed/stats + Evaluator (data-only since 2026-07-18 — pages unpublished; only evaluator posts render, via `published: true`) |
| Notification stub | `pending-notifications/{ts}-{slug}.json` (watch: `{ts}-watch-{id}.json`; missing-story alert: `{ts}-alert-{slug}.json`) | `{title, click, body, tags}` | writer/watch/`publish.py` alert → bridge (then deleted) |
| Missing-story alert state | `index/alerts/{sha1(key)[:16]}.json` (site-excluded) | `{key: "warn\|parity\|<edition>\|<story>", edition}` — one file per problem already alerted; pruned after 30 days | `publish.py` (after the feed step) → `publish.py` dedupe |
| Watch registry | `watches.yml` | `[{id, query, match_when, cooldown_days, last_fired}]` | user + Watch (writes `last_fired`) |
| Local lane state (shadow) | `~/Library/Application Support/claude-routines/lane.db` (SQLite; Mac only, not in git) | `feeds, seen, items, item_keys, vectors, decisions` — schema in `tools/local/state.py`; 60 days | `tools/local/lane.py tick` → `lane.py report` |
| Live feed | `live_entries`, `live_items` in `lane.db`; its page data `_data/live.json` | `{built, changed, changed_text, count, days: [{date, label, entries}], left_out}`, ready to print (`live.view`) | `lane.py tick --live` → bridge → `_layouts/live.html` |
| Local lane feeds | `sources/feeds.yml` | `{name: {url, domain, lang, streams, window_hours?, enabled?, note?}}` | user → `lane.py` |
| Bridge config | `/usr/local/src/news-brief-ntfy-bridge/.env` | `NTFY_TOPIC, NTFY_SERVER, REPO, FEEDBACK_WORKER_URL, FEEDBACK_TOKEN` | bridge.sh |
| Bridge state | `/usr/local/src/news-brief-ntfy-bridge/.{pull,freshness}-fail-count`, `.{pull,freshness}-alerted`, `.freshness-alerted.json` | failure streaks of the pull and of the edition check, and whether their alert reached ntfy; editions whose alert ntfy accepted (pruned at 14 days) | bridge.sh (source: `tools/bridge/bridge.sh`) |
| Git creds | `…/git-credentials` (mode 600) | `https://x-access-token:<tok>@github.com` | bridge git push |
| Legacy briefs | `briefs/{stream}/{date}.md` | pre-Pages layout, only May 2–4 | **deleted 2026-07-03** (recoverable from git history) |
| Coverage footer | inside each brief | `Direct fetches: N \| via-snippet: M`, `Feeds hit`, `Gaps` | **the only health signal** — COMPUTED by `tools/footer.py` at publish since 2026-07-18 (writer authors only Languages/Gaps/Discovery + stream-specific lines) |
| Reader feedback | `feedback/{YYYY-MM}.jsonl` | `{id, ts, reader, brief, story_id, vote 1/-1/0, reason, surface, source_domain, consumed}` | widget→Worker→bridge → `fold.py` → ledger → Evaluator |
| Reader profile | `reader-profile.md` + `reader-profile/source-weights.yml` (`never:`/`reduce:`) | NL editorial brief + domain lists | Evaluator proposes (human-gated) → writers read |
| Story ledger | `index/ledger/{YYYY-MM-DD}.jsonl` (ingest day, append-only, merge=union) | `{ev: seen\|update\|publish\|status\|feedback\|notify, ts, actor, …}` — record schema in SPIKE 2026-07-07 §3.1 | dedup.py dual-write + backfill + fold.py → `store.py materialize` (all consumers) |
| Source registry | `sources/registry.yml` (+ `sources/candidates.jsonl` machine appends; `last-cited.jsonl` has no producer — dormancy comes from the index) | per-domain `{class, tier, status, reach, probe, streams, last_cited, subsources, lifecycle}` | `registry.py bootstrap/sync` + human → `preflight.py`/`lint.py`/writers |
| Source health | `_data/source-health.json` | per-stream 30d `{stories, unique_domains, new_domains, top5_share, saturated, waiver_rate}` | `health.py` (writer Step D) → Evaluator + homepage-adjacent tooling |
| Evaluator metrics | `_data/health.json` | `{week, streams, feedback, sources, continuity}` | `tools/evaluator/metrics.py` (evaluator fire start) → Evaluator |
| Machine proposals | `proposals/{name}-{date}.json` | `[{id, dimension, target, change, evidence, applied, applied_by?}]` | Evaluator emits → human/auto applies + stamps → next Evaluator verifies |
| Read state (sync) | Cloudflare KV `readstate:{reader}` (not in repo) | `{sid: {ts, v: 0\|1}}` LWW tombstone map (`st-` ids only); client shadow `syncState:v1` + paint source `homeRead:v1` in localStorage | homepage JS (`assets/js/sync.js`) ↔ feedback-sink Worker (passkey session) |
| Reader state (local only) | browser localStorage | `homeRead:v1` `{sid: ms}`, `topicPrefs:v1` `{topics, rs, ts}` (roamed via `/prefs`), `syncSession:v1` `{token, reader, at}`; sessionStorage `homeOg:v2:<url>`. `liveSeen:v1` `"<ISO time>"` (the newest live entry the reader has been through; `assets/js/live.js`). Retired, never reuse: `siteKey`, `homeOg:v1:`, `autoPreview:v2:`, `homeUnread:v1` | `assets/js/store.js` (45-day prune) |
| Institutions ledger | `sources/institutions.yml` | `meta.synced_editions` + `aliases:` + per-institution `{class, status, streams, first_seen, last_cited, citations, lifecycle}` | writer bylines → Step C `affiliations` → `institutions.py sync` (Step C.25c); class + aliases hand-curated |
| Passkey auth | Cloudflare KV `cred:{id}` / `session:{token}` / `chal:{kind}:{c}` (not in repo) | credential pubkey+counter; 90d rolling sessions; single-use challenges TTL 300s | feedback-sink `/auth/*` (registration invite-gated by `INVITE_TOKEN` secret) |
| Spec suite | `tools/tests/` (stdlib unittest + fixtures) | 775 tests, OK, 1 skip (2026-09-25; the old environment-dependent PyYAML/clock failures are gone). Site checks: `test_frontend_static`, `test_liquid_balance`, `test_admin_harness`, `test_feed_views`; browser checks live in `tools/verify/`: store invariants, fold, registry, institutions, affiliations + prompt-mirror drift, lint, metrics (+ computed briefs dimensions), dedup convergence, post-derived prose, reconcile, dual-write byte-identity goldens, fetch wrapper, computed footer, publish orchestrator + missing-story alert, watch gate, linkcheck (+ Weekend recap), reading surface, plane (bake artifact roundtrip, cosine/groupbys, entities + blank-headline record path, thread enrichment) | dev/CI-less drift guard (`python3 -m unittest discover -s tools/tests`); worker smokes run separately (`node tools/feedback-sink/test/smoke.mjs` 46 checks, `node tools/embed-proxy/test/smoke.mjs` 23 checks) |
| Plane artifact | Cloudflare KV `plane:v1` on embed-proxy (not in repo; namespace `459b76a2…`) | magic `PLANEv1\0` + meta JSON (n, dim, ts, norms, compact stories incl. entities) + n×1024 float32 vectors (~7.4MB), baked from the ledger | `tools/plane/bake.py --push` (publish-tail `plane-push`, every edition) → embed-proxy `/plane/*` queries (dedup check thread-enrichment, ad-hoc); `tools/plane/query.py` = offline reference twin |

### 1.3 Dedup today

The compose-time embeddings dedup (`tools/dedup/dedup.py` + the `embed-proxy` Worker + the in-repo
`index/stories/*.jsonl`) is **live**: each writer embeds its candidate stories, compares them against
the recent index, and drops/threads repeats. See §3–§6 for the design and §6 for the verdict logic
+ calibration.

This superseded the **original** mechanism — a same-day, same-stream-pair, arXiv-ID-only
exact-string exclusion in the Cyber+Papers prompt ("read today's Overview brief, exclude any arXiv
IDs it already cited"). That spanned no days, no other streams, and matched only arXiv IDs (not
*stories*), which is why "Bilaterals III" ran every few days from May 3 → May 24 untouched.

### 1.3b The local lane and the desk sheets

`tools/local/lane.py` polls the English, German and French RSS feeds in `sources/feeds.yml` and settles for each new item whether it is
news: mechanical checks, then embeddings (`Qwen3-Embedding-4B`), then Qwen 4 for the pairs the
embeddings cannot settle. Verdicts are `stale`, `same`, `development` and `new`. The last two also get one or two of
the site's topics, from the feed's entry or from the model.

**Models and hours.** Both models are hosted on OpenRouter since 2026-12-29 (`tools/local/openrouter.py`): `qwen/qwen4-35b-a3b`
for the questions and `qwen/qwen3-embedding-4b` for similarity, about $1 to $3 a month. The job sends nothing more once a
month has cost $15. It reads the key from opencode's file on the Mac at run time. When the hosted models fail, new stories
wait (the live feed waits with them), and between 01:00 and 06:00 (`--model-hours` in `run.sh`) the Mac's own two models settle them. They never run
during the owner's day. News runs at 05:30; the bridge carries its sheet at 04:25, 04:55 and 05:25 without notifying
anybody, and the News notification goes out at 07:00.

**Alerts.** Each tick writes `status.json` next to the installed code: when it ran, the month's cost, and every problem
with the date it began. The bridge reads it with `tools/health/lane.py` and sends one ntfy message per problem, and one
when it is over: no finished tick for 3 hours, hosted models gone for 2 hours (at once when the account is refused or the
budget is spent), the live feed not written for 3 hours, a source silent for 3 days, 80% of the budget used. Late editions are `tools/health/freshness.py`.
None of this runs when the Mac is off, so ntfy itself holds a scheduled "nothing heard from your Mac" message, which the
bridge pushes further into the future about once an hour: it arrives after about three hours of silence, or at 08:30
when that would be late in the evening.

In the two hours before a News edition (the only desk that reads one so far; `DESKS` in the file below, and
`_shared/desk-sheet.md` in the writer's prompt), the tick also writes its **desk sheet** (`tools/local/desk_sheet.py`): every story of that
desk since the last edition, copies merged, repeats marked and not hidden, with the article text of the 40 most reported.
The bridge commits it to main as `index/desk/<slug>.json`. The writer reads it first, with `tools/desk.py list` and
`show`, and fetches only what it does not cover. A sheet that is missing or older than six hours changes nothing: the
edition works from its source plan. arXiv is not in the sheets. The dedup check of §1.3 still decides what is a repeat.
Design and measurements: `docs/PLAN-2026-12-28-local-first-phases.md`.

**The live feed** (first version, 2026-12-29, News only; page `/live/`, linked from nowhere yet). `tick --live` runs
`tools/local/live.py` after the sorting: one entry per story, written when the story comes in and kept current after
that. `mistralai/mistral-5-flash` (the owner's choice) answers five questions:

1. *choose*: how much each new story matters, 0 to 3, and whether it belongs to an entry already there;
2. *settle*: all that matter in one view: which are one story, and which make the day (28 new entries in 24 hours, then 2 an
   hour; a 3 always gets in; Switzerland first at equal weight);
3. *write*: the entry, from up to four of its articles read on the Mac;
4. *update*: whether later reports change nothing, add a detail (`minor`), or move the story (`major`: the entry goes to the top);
5. *proof*: for each sentence of a new or changed entry, the passage it rests on, copied word for word, and what is wrong
   with it: the speaker, the day, the scope, a missing denial. The writer then corrects those points.

The model can join two stories by mistake, and then one of them would go missing. Three rules in code keep that from
happening. Two stories that the lane kept apart and that are each in four outlets (`OWN`) are not joined. When the writer
sets a source apart as another event's, that report is judged again in the next pass, and nothing can join it to another
story. A joined report the writer never got to read comes back too. And a story in five outlets (`WIDE`), sports results
aside, always gets an entry, whatever grade the model gives it.

Sport is left out (2026-12-29). `tools/local/topics.py` keeps the label `sports` for this alone: a story whose reports are
mostly labelled so (with or without `switzerland`) is neither offered to the model nor listed among the headlines
(`_sport`). One in five outlets is offered, because a death or a crime can carry the label, and the prompt grades plain
sport 0. An entry that is already there still gets its updates.

Code checks each answer before it counts: every sentence cites a source that exists, every number and every copied passage
is in a source, the length fits. A refused answer is asked for once more with the reason. A story that fails three passes
stays a headline, and so does one still waiting: what is in no entry is listed at the foot of the page for a day. An entry
leaves the page after 72 hours without a change.

A pass takes at most 15 minutes and stops at the first failure of the service; the rest waits for the next hour. The desk
sheet is written before it. The writer stops when $1 of the month's budget is left, which is kept for the sorting. The
bridge commits the page's data as `_data/live.json`; control characters are taken out first, because one of them would stop
the build of the whole site. `assets/js/live.js` closes what the reader has already been through, so a visit has an end.
The editions do not depend on any of this.

Measured on 28 December, on 20 entries read against their sources: 5 misled the reader without question 5, and in the next
round 7 of about 169 sentences were wrong, 3 of them titles. The rules were tightened on those points afterwards. Cost:
about $0.15 a day, more than half of it for question 5 and the corrections.

| To | Run |
|---|---|
| Install or update the hourly job | `tools/local/install.sh` (commit first; it installs HEAD) |
| See whether it is installed and current | `tools/local/install.sh --check` |
| Read a day, or two weeks | `python3 tools/local/lane.py report --day 2026-12-29`, `… report --days 14` |
| Read a sheet as a writer does | `python3 tools/desk.py list --slug news`, then `… show --slug news 3 7` |
| See failing feeds and counts | `python3 tools/local/lane.py status` |
| Re-measure after a model, prompt or cut-off change | `python3 tools/local/bench.py embed`, `… bench.py judge`, `… bench.py topics`; add `--openrouter` for the hosted models |
| Stop it | `tools/local/install.sh --uninstall` (state and code stay) |

`python3` here is Homebrew's (3.12 or later). An item no model could be asked about waits; the desk
sheet lists it as unjudged. The lane never loads the resident model. Log: `~/Library/Logs/claude-routines-lane.log`.

### 1.4 Reader feedback loop (LIVE 2026-06-18; homepage-only since 2026-07-18; passkeys-only 2026-07-25)

Human-gated, web-widget-only — the homepage story cards are the feedback surface
(the per-brief-page widgets died with the brief pages, 2026-07-18; `brief` in the payload
means the *stream/edition* a story belongs to, not a page). Captures 👍/👎 + an optional free-text
reason on either thumb, and folds it into the writers' editorial guidance **through a human gate**
(never auto-mutated from a tap — the documented n=1 sycophancy trap).

```
homepage votes (assets/js/votes.js; kill switch + URL via window.__FB in _includes/tokens.html —
                      the per-brief-page widget was deleted 2026-07-18 with the brief pages)
  │  POST /submit (CORS site-origin; passkey session Bearer — passkeys-only since 2026-07-25)
  ▼
feedback-sink Worker (tools/feedback-sink/) ── Cloudflare KV   [khalic-lab CF acct;
  │                                                             bearer FEEDBACK_TOKEN on /drain+/ack]
  ▼  bridge tick: drain (GET /drain) → feedback/{YYYY-MM}.jsonl, commit, push, then ack (POST /ack)
GitHub main  ──┬─ RAW ungated: feedback/*.jsonl (append-only, dedup by id)
               │
               ├─ Weekly Evaluator: reads last 7d feedback → PROPOSES patches to
               │     reader-profile.md / source-weights.yml (Patch-proposals section); flips
               │     consumed:true. ◀── HUMAN GATE (Rafael applies)
               └─ Writers (News/AI-ML/Science/Weekend): read reader-profile.md +
                     source-weights.yml at compose time (favor/demote; never:/reduce:).
```

- **Worker:** `https://feedback-sink.khalic-lab.workers.dev` — `/submit` public (shape-capped,
  no bearer: a browser can't keep one), `/drain`+`/ack` bearer-gated (two-phase delete-on-ack so a
  missed bridge tick neither loses nor double-commits). Not on the env_018 allowlist — it's called
  by the *browser* and the *Mac bridge*, never the routine sandbox. Since 2026-07-10 also the
  account backend (`/auth/*` passkeys + `/readstate` sync — see the 2026-07-10 block in §1.1 and
  `tools/feedback-sink/README.md`); a signed-in browser's `/submit` carries the session bearer,
  so `reader` is server-pinned instead of self-declared.
- **Bridge:** `feedback.py drain` before commit (rides the "Drained N" commit), `ack` after push.
  `feedback.py` sends an identifiable User-Agent — Cloudflare 403s the default `Python-urllib` UA.
- **Privacy:** reason text routes through the private Worker + private repo, never an ntfy topic.

**The dedup check must run inside the cloud sandbox, at compose time.** That is the only
moment a writer can decide "skip this story / thread it as ongoing." And the cloud sandbox:

- is **ephemeral** (no local disk persists between runs),
- has **HTTP/HTTPS egress only, through an allowlist proxy** (no raw TCP → no Postgres wire on :5432),
- can reach: the **git repo**, **allowlisted HTTPS hosts**, and its **MCP connectors**.

⇒ **A pgvector instance on the Mac is unreachable from the sandbox at compose time.**
`localhost` isn't routable from the cloud, and even a hosted Postgres needs its wire
protocol, which the HTTP proxy blocks. So the compute-time index must be one of:
**(a) the git repo, (b) an allowlisted HTTPS object store / API, or (c) an allowlisted HTTPS service.**

This does **not** kill the pgvector idea — it relocates it. See §3.

**Fetch-path quirk (why writers curl before WebFetch).** Inside the sandbox `WebFetch` 403s on
public feeds it should reach (arXiv RSS, Nature, …), while `Bash{curl -fsSL}` egresses
through a different path and usually succeeds. A 2026-05-03 audit found 0/18 direct fetches in a
Morning Overview run under HTML-first sourcing; the pipeline pivoted to **feed-first** (machine-
readable RSS/JSON on separate infra) and **curl-before-WebFetch**. The per-brief Coverage footer
(`Direct fetches: N | via-snippet: M`, `Feeds hit: {ok via curl | ok via WebFetch | fail — HTTP NNN}`)
is the only signal this still works — if curl *also* starts failing, the egress proxy is the wall.

**Fetch proxy (added 2026-06-18) — the real 403 fix.** The bulk of the chronic 403s (lab blogs,
CNBC/TechCrunch/Bloomberg/Fortune, etc.) were NOT the WebFetch quirk and NOT anti-bot — they were
simply hosts **not on the env_018 allowlist** (only the ~11 feed hosts in §7.1 are). The fix is
`tools/fetch-proxy/` — a Cloudflare Worker (`https://fetch-proxy.khalic-lab.workers.dev`, twin of
og-proxy/embed-proxy, bearer-gated) that fetches any public URL from Cloudflare's edge with a real
browser User-Agent. The sandbox reaches **one** allowlisted host (the worker) instead of enumerating
fifty news/lab domains, and the browser-UA-from-edge bypasses the datacenter-IP anti-bot 403s on
Cloudflare/Akamai-fronted sites. All 4 writers route non-allowlisted hosts through it (direct curl
stays for the feed hosts; arXiv stays direct per its rate-limit ask). The proxy mirrors upstream
status, so `curl -fsSL` keeps fail→snippet semantics; footers mark proxied fetches `{ok via proxy}`.
Hard Cloudflare Bot-Management / JS-challenge sites can still block even the proxy. Since 2026-09-25 a
403 to the browser headers is retried once with an honest UA (`news-brief-fetch/1.0`), inside the
same 20 s budget: www.admin.ch's WAF refuses a client that claims Chrome without being one and
serves the honest one (verified from the edge), which opened the Federal Council communiqués. A
retried answer carries `X-Proxy-Retry: honest-ua`.

---

## 3. Target: two-plane hybrid

> **Status (2026-06-22, SUPERSEDED 2026-07-18):** Phase 1 — the online-plane compose-time dedup
> below — is **BUILT and LIVE** (`tools/dedup/dedup.py`, `embed-proxy`, `index/stories/`).
> **Phase 2 is now ALSO built — but NOT as sketched here.** The shipped analytical plane is
> serverless (`tools/plane/query.py` folds the ledger in-process; Worker twin on embed-proxy
> `/plane/*` — see the dated 2026-07-18 blocks in §0). The local-pgvector + S3 right-hand side
> of this section and §5.2 is retained as the original design rationale only; do not build it.

Split the system into an **online plane** (compute-time, cloud, must be allowlisted) and an
**analytical plane** (offline, local Mac, where pgvector lives and gives the "superpowers").
The datalake (S3) is the seam between them.

```
                         ┌──────────────── ONLINE PLANE (cloud sandbox) ─────────────────┐
   writer routine ──┐    │  compose-time dedup:                                            │
   (after feed      │    │   1 assemble candidate stories (headline+summary+url+date)      │
    sweep)          ├───▶│   2 embed candidates  ───────────────▶ [EMBEDDINGS API]  (§4)   │
                    │    │   3 pull recent index slice (last N days) ◀── S3 / repo (§3.1)  │
                    │    │   4 cosine-sim candidates vs recent vectors                      │
                    │    │   5 tag: NEW | REPEAT(skip) | ONGOING(thread to first-seen)      │
                    │    │   6 compose brief; append new story-items + vectors back ───┐    │
                    └────┤                                                              │    │
                         └──────────────────────────────────────────────────────────┬─┴────┘
                                                                                      ▼
                                       ┌─────────────────────────────────────────────────────┐
                                       │  S3 DATALAKE  (the seam — allowlisted HTTPS)          │
                                       │   raw/briefs/{date}/{slug}.md      ← archived briefs   │
                                       │   stories/{date}/{slug}.jsonl      ← decomposed items  │
                                       │   index/embeddings.parquet         ← vectors + meta     │
                                       │   index/manifest.json              ← model ver, dims    │
                                       └───────────────────────────┬─────────────────────────┘
                                                                    │ sync (pull new partitions)
                          ┌──────────────── ANALYTICAL PLANE (local Mac) ─────────┴───────────┐
                          │  cron sync job (extend bridge, or new timer):                     │
                          │   load stories + embeddings → Postgres + pgvector                  │
                          │                                                                    │
                          │  SUPERPOWERS (local, fast, rich SQL + vector):                     │
                          │   • semantic search  "everything on Iran/Hormuz"                   │
                          │   • story threading  (cluster by cosine, order by date)            │
                          │   • coverage analytics → feed the Evaluator a real DB, not grep    │
                          │   • source/citation graph, tier/lang distribution over time        │
                          └────────────────────────────────────────────────────────────────┘
```

Key property: **embeddings are computed once** (online, at ingest) and stored in the parquet
index; the local plane just *loads* them into pgvector. No double-embedding, no drift.

### 3.1 Where the compute-time index lives — RESOLVED → B (§7 Q2)

> **RESOLVED (2026-06-22):** built on **option B** — the in-repo `index/stories/*.jsonl`. The A/B/C
> trade-offs below are retained as the original rationale; **A (S3) is the Phase-2 migration path**.

| Option | Cloud-reachable via | Pros | Cons |
|---|---|---|---|
| **A. S3 parquet** (matches your ask) | `*.amazonaws.com` (HTTPS) | scales, cheap, decouples from repo, natural datalake | needs AWS creds in env + allowlist; concurrent-write care |
| **B. In-repo embeddings file** (`index/embeddings.parquet` committed) | git (already allowlisted) | zero external infra, versioned, deterministic, free | repo grows (~few MB/yr at this volume); rebase contention on the file |
| **C. Hosted vector service behind a Worker** (e.g. a CF Worker fronting an index) | `*.workers.dev` | reuses og-proxy infra, no AWS | another service to run; cold-start |

Recommendation to debate: **B for v1** (simplest, deterministic, no new creds — get dedup
working), **migrate to A** once the datalake/analytics value is wanted. The two aren't
exclusive: the repo file can be mirrored to S3 by the local sync job.

---

## 4. Embeddings provider — RESOLVED → Workers-AI bge-m3 (§7 Q3)

> **RESOLVED (2026-06-22):** the pipeline uses **Workers-AI `@cf/baai/bge-m3`** (1024-dim) via the
> `embed-proxy` Worker — the table's middle row. Voyage / LLM-judgment were considered, not adopted.

The routines' existing **Hugging-Face MCP does NOT expose an embeddings endpoint** (it's
hub/papers/spaces queries). So compute-time embeddings need one of:

| Provider | Sandbox reach | Notes |
|---|---|---|
| **Voyage AI** (`api.voyageai.com`, `voyage-3`) | allowlist + API key in env | Anthropic-recommended; best retrieval quality; ~1024-dim |
| **Cloudflare Worker + Workers AI** (`@cf/baai/bge-*`) | `*.workers.dev` | reuses og-proxy pattern; cheap/free tier; one endpoint to own |
| **No cloud embeddings → LLM-judgment dedup** | none | writer pulls a *text* manifest of recent headlines and judges "already covered?" itself. Embeddings then live **only** in the local pgvector plane for search/analytics. Simplest cloud path; slightly less deterministic than a cosine threshold |

The third row is worth real consideration: it keeps the cloud side dead-simple (just a JSON
manifest of recent stories in the repo) and confines all embedding/vector machinery to the
local pgvector plane the user explicitly wants. Dedup precision at compose time comes from
the model's judgment over ~a few hundred recent headlines rather than a similarity score.

---

## 5. Schemas

### 5.1 Story item (the dedup unit) — `index/stories/{date}-{slug}.jsonl` (flat, dash-joined), one per line

```json
{
  "id": "2026-05-24-cyber-bilaterals-iii",
  "date": "2026-05-24",
  "stream": "cyber-papers",
  "headline": "Federal Council publishes Bilaterals III ratification roadmap",
  "summary": "One-sentence neutral summary used for embedding + dedup.",
  "url": "https://...",
  "source_domain": "admin.ch",
  "tier": "T1",
  "tags": ["switzerland"],
  "topics": ["switzerland"],              // homepage beat(s), 1-2 from the controlled vocabulary;
                                          //   writer-supplied (newsroom-ethos rubric), [] if omitted.
                                          //   NOTE: no record carries these yet (added 2026-07-06;
                                          //   they flow in as routines fire) — the feed's join-rate
                                          //   line shows when they start landing
  "importance": 3,                        // homepage card size: 3=lead 2=standard 1=brief; null if
                                          //   the writer didn't score it (feed derives a fallback)
  "thread_id": "bilaterals-iii",          // assigned when matched to a prior story
  "first_seen_date": "2026-05-03",          // earliest member of the thread (first COVERAGE)
  "event_date": "2026-05-02",               // when the event HAPPENED (nullable; ISO 8601 reduced
                                            //   precision YYYY|YYYY-MM|YYYY-MM-DD). Distinct from
                                            //   `date` (compose) and `first_seen_date` (coverage).
  "embedding_model": "bge-m3",
  "emb": "<base64 float16 x1024>"           // packed via dedup.py encode_vec (~8x smaller than
                                            //   float text); decoded to an in-memory `embedding`
                                            //   list by load_recent_index(). The raw-float
                                            //   `embedding` column is the Phase-2 parquet shape.
}
```

**Homepage feed — `_data/homefeed.json`.** The front page (`_layouts/home.html`, rewritten
2026-09-24) prints a composed front followed by one day edition per date (beat and read filters,
tier glyphs, og:images lazy-loaded via og-proxy into reserved slots on front cards, per-story thumbs
posting `surface:"home"`). It decides nothing: every choice below is made here and emitted as data.
`tools/build_stories_feed.py` **parses the recent `_posts/*.md` briefs** for each story's real
prose (headline, body, and the writers' `Why it matters` paragraph — the dedup summary is a terse
embedding one-liner, deliberately not used for display), then overlays `topics`/`importance` **and
the writer-recorded `headline`/`deck`/`display_body`/`why` prose** from the matching `index/stories/*.jsonl`
record — **joined by exact edition identity `(date, stream, normalized_url)`** (slugified headlines
diverge between the post's bold lead and the record's curated headline, so URL is the key; the
edition is part of the key), slug-id as fallback; the build prints the join rate. A story's
`headline`/`deck`/`summary`/`why` are printed as escaped text, so `plain_emphasis()` drops
markdown emphasis markers from them (`_x_`, `*x*`, `**x**`; underscores inside words, URLs and code
spans stay, 2026-09-25). The headline
is stripped at assembly, after the ids: `id` is slugified from the parsed lead and `sid` comes from
the url, so no id, supersede key or dedup key sees the printed string.

**A BARE URL IS NOT AN IDENTITY (fixed 2026-07-26, external-review R3).** The join used to key one
record per normalized URL for the whole 14-day window, so two editions that legitimately re-cite one
primary source — an ONGOING story, a Weekend recap of the week's News — shared a map slot and
**filesystem glob order** decided which edition's curated headline/deck/body/importance every card
wore. Live corruption: the 2026-07-24 News Iran card rendered the 2026-07-25 Weekend framing at the
Weekend's importance 2 instead of its own 3, and the same on 2026-07-18 News. The join also now tries
**every URL the story cites**, in prose order, still inside the same edition — a story often cites two
sources and the record names the primary, which is not always the one the prose reaches first (that
missed 4 cards in the window, including 2026-07-26's lead). `tools/tests/test_feed_join.py` pins both,
including a glob-order-independence test.

**`feed["board"]` — the ONE ranked sequence the page renders (2026-07-26).** `build_board()` orders
the stories `(date, tier, position)`, so each date is one contiguous run. Each board item also
carries `age_days` (a clamped 0..3 bucket, data only since 2026-09-24), `daybreak`, `day_label` and
`kind` (always `story` since 2026-12-29). `feed["stories"]`/`feed["count"]`/`feed["topics"]` keep
their exact shapes — the board holds copies, and `test_feed_sid.py` pins that nothing leaked into
the stories.

**The page's views (2026-09-24, `build_views()`).** Every board item gets `edition`
(`<date>-<stream>`, the `/submit` `brief`) and `period` `{start, end, start_text, end_text, label}`:
the span that edition reports on, **start = the day after the same desk's previous `_posts/` edition,
capped at the lookback its routine prompt states** (`PERIOD_CAP_DAYS`: news 1 day; science and weekend
7; ai-ml uncapped — "since the last AI/ML edition"; a first-ever edition starts at the cap).
Not the post footer, whose date−7..date overlaps the previous weekly edition by a day. Stories get
`tier`/`tier_label`, `hl_dot` (the terminal period, from the headline's own punctuation), `unfurl`
(image eligible: lead/feature with a url, not arXiv/doi.org), `boot_open` (today's leads open, R33),
`show_desk`, `event_label` ("Happened 16 Sep", 2026-09-25: only when the index record's `event_date`
is a day-precise date before `period.start`; month-only, missing, malformed and later dates give "",
so the period rule is untouched; the board copies keep `event_date`, `feed.stories` does not).
Views: `days` (one per date, a contiguous board slice `[first, first+count)`, newest first),
`front` (board indices: walk the newest dates until they hold four leads/features; the lead is the
window's first lead, then leads and features in board order, briefs only to fill; since
2026-09-25 also `reserve`, the order the front refills in under the Unread
filter: the same selection in up to 4 rounds, each over what the earlier rounds left, round 0 ==
`items`, no index twice), `beats` (chip counts over the whole board),
`edition_label`/`count_line` (masthead) and `build_stamp` (the newest writer post's front-matter
`date:` — input-derived, so a rebuild from the same posts does not change it; the page compares it
with `edition.json` on resume). Board items past round 0 of the reserve carry `in_reserve`: the
page renders them as `<template>` copies in the front plus a hidden "On the front" pointer in their
day. Under Unread, `assets/js/refill.js` shows the first four unread reserve entries that match the
beats (lead slot to the first importance-3 one); Read puts the builder's front back exactly.
**Reading dims and never hides, moves or folds (owner ruling, 2026-07-26) — AMENDED by the owner on
2026-09-25:** under All the front is composed ONCE, at load, from the unread stories, through the
same pick Unread uses (beats aside; they filter as before); a partly-read All front is filled
with read stories in reserve order after the unread ones, the lead staying unread (2026-09-25);
with nothing unread it is the builder's front, dimmed, never empty. Within a session reading still only dims: a tick under All moves and
hides nothing, and Unread→All shows the load-time front, not a new pick. Signed in, the roamed
read set can land after first paint: the local set composes first and the FIRST roam takes the
pick once more, only if the reader has not interacted with the page since load: a pointer, key,
focus, wheel or touch anywhere, or a scroll of their own (one that moves the top item; a scroll
restored by a reload or history step before load settles is the browser's, and a #fragment load
counts as interaction, since a recompose could hide the row it names). Otherwise that roam only
dims, like every later one; a recompose anchors on the first thing on screen it does not hide. Every
story is on the page once: a builder-front story All leaves off gets its real day row back (a
`<template>` beside its pointer); the day header counts what is on the front as composed. `tools/tests/test_feed_views.py` pins all of it, including the CLI
under `python3 -S` on sparse `_posts/` trees; `test_feed_age.py` re-checks the views on the
committed artifact.

**Plain `- ` bullets are stories (fixed 2026-07-26, R4).** The parser accepted only `###` headings and
bullets opening on a bold lede, while `routines/src/weekend.md`'s format block specifies bare
bullets — 3 of the 2026-07-25 Weekend edition's 5 headline bullets were recorded, anchored, embedded,
dedup-checked and then absent from the only reading surface the site has. A plain bullet must cite a
source (a linkless one is a desk aside); a commentary section's bullets (older posts) are never harvested. The
anchor stub is now matched structurally too: `_posts/2026-07-13-news.md` carries writer-authored
anchors (`st-iran-hormuz-0713`) which made every one of its bullets fail to match at all, so that
edition contributed **0 of its 7** recorded stories. A non-canonical anchor is markup, not an id.
`edition_parity()` reports, by identity rather than by count, any kept record of the current edition
that reached no card; `--strict-parity` makes it fatal.

**Citation tails, and no silent drop (fixed 2026-09-25).** `strip_trailing_citations()` did not know
the news desk's `25.09.2026` date form, so a story closing on two sources (`[Euronews, 25.09.2026](u) ·
[SRF, 25.09.2026](u)`) kept its tail, the middot and bare domains read as a byline, the body came back
empty and `load_recent()` dropped the story without a word: 12 of 21 News stories on 23–25 Sep,
29 stories across Aug–Sep counting the ai-ml and weekend shapes. The walk now takes a run of N
sources in any of the desks' forms (dated links in every date form, undated links chained into
the run by middots, a trailing `([…](u) · `[preprint]`)` parenthetical); a byline written into the
middle of a line is split out (`_INLINE_BYLINE_RE`) and a paper cited as a sentence's subject is
prose (`_cited_subject`). A story whose prose still cannot be found keeps its card with the lede
as body and a `WARN no body parsed: <post> story <id>` line, and `edition_parity()` counts every
parsed story. `tools/tests/test_citation_tails.py` pins the shapes with the real 25 Sep lines.

**The record's `headline` wins over the parsed one (2026-07-25), and it matters more than it looks.**
The post's bold run is a *lead sentence* by the writers' spec ("a bolded lead sentence stating what
happened AND when"), while `display_body` is that same paragraph — so pairing the parsed lead with
the recorded body printed the headline verbatim underneath itself on 27 of 80 cards, and the median
front-page headline was 114 characters / 19 words. Overlaying the record's curated headline takes
that to 76 chars / 12 words with zero duplication, joining 78/80 in the current window, no backfill.
The parser is not at fault (its group(3) is the post-bold remainder); the defect was mixed
provenance. **`hid` is still slugified from the PARSED lead on purpose** — it is the story id the
reader's localStorage read-state is keyed on, so it must stay byte-stable across this change. Recorded prose
beats the markdown re-parse (the record is authored, the parse is recovered); as records accumulate
the parser becomes legacy fallback only.

**`deck` — the writer-authored front-page standfirst (2026-07-25, Guardian `trailText` pattern).**
The card prints headline + deck folded, and reveals `display_body` behind "More". Written in
DEDUP.md Step C and budgeted by the story's own `importance`, which is what the card's tier label
already reads from (`tier`: 3 → Lead, 2 → Feature, else Brief): **3 → 1–2 complete sentences
≤160 chars, 2 → one sentence ≤110 chars, 1 → omitted** (briefs are headline-only by design). It
exists because the owner's 2026-07-25 ruling bars mid-text clamps — the front page may not crop a
sentence or print an ellipsis the writer did not write — so shortening a folded card has to happen
*editorially, at the source*, not with CSS. **Unlike every other overlaid field, `deck` takes no
fallback**: there is nothing in the post to recover it from, so the build emits the key **only when
the record carries a non-empty one**, exactly as it does for `affiliations` and for the same reason
(Liquid counts `""` as truthy, so an always-present key would open an empty standfirst slot under
every brief and every pre-2026-07-25 record). Decks therefore appear gradually as new editions
publish; nothing is backfilled and nothing synthesizes one. `tools/tests/test_deck.py` pins the
absence contract. The rendered page is verified by `tools/verify/` (a local run of GitHub's own
Pages build container, then a Playwright suite over the built site). Unmatched stories get derived tags (topic from section+keywords,
importance from brief position). Output is URL-deduped across streams, sorted newest+lead first,
and capped per-edition (each stream's latest edition keeps ≥6 stories, so weekly Science never
vanishes). Writers regenerate and commit it after `record` (DEDUP.md Step D; `_data/` is in their
publish `git add`, and their push-retry regenerates it on a rebase conflict — two editions firing
the same minute both rewrite this whole file).

### 5.2 Local pgvector (SUPERSEDED 2026-07-18 — never built; kept as design history)

> The shipped Phase-2 plane is serverless (`tools/plane/`, ledger folded in-process; Worker twin
> on embed-proxy `/plane/*`). A resident Postgres was explicitly rejected. This sketch stays only
> so the schema thinking isn't lost if the embedded-file upgrade (DuckDB/sqlite-vec) ever lands.

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE stories (
  id              text PRIMARY KEY,
  date            date NOT NULL,
  stream          text NOT NULL,
  headline        text NOT NULL,
  summary         text NOT NULL,
  url             text,
  source_domain   text,
  tier            text,
  tags            text[],
  thread_id       text,
  first_seen_date date,
  event_date      date,        -- when the event happened (nullable); != date/first_seen_date
  embedding       vector(1024)
);
CREATE INDEX ON stories USING hnsw (embedding vector_cosine_ops);
CREATE INDEX ON stories (date);
CREATE INDEX ON stories (thread_id);
```

---

## 6. Compose-time sequence (BUILT — `tools/dedup/dedup.py`)

```
writer fires
  ├─ git pull --ff-only
  ├─ feed sweep (egress now fixed) → candidate stories
  ├─ embed candidates                         [§4 provider]
  ├─ load recent index slice (last N days)    [§3.1 store]
  ├─ for each candidate:
  │     sim = max cosine vs recent vectors
  │     sim ≥ T_high → REPEAT  → skip, or one-line "[ongoing since {first_seen}]"
  │     T_low ≤ sim < T_high → ONGOING → thread_id = matched, write update framing
  │     sim < T_low → NEW → fresh thread_id
  ├─ compose _posts/{d}-{slug}.md (no dupes; ongoing stories threaded)
  ├─ write pending-notifications/{ts}-{slug}.json
  ├─ append new story-items + vectors to index store
  └─ git commit && push
        ↓ (later, local)
local sync cron → pull new partitions → upsert into pgvector
```

`check` decides in precedence order (see `decide_verdict`): **(1)** deterministic exact-source
match — same canonical URL or arXiv id as a recent story → REPEAT, cosine-independent; **(2)** cosine
vs the recent index → REPEAT/ONGOING/NEW. (A third snapshot-genre collapse layer, which dropped
recurring FX/index/session market snapshots, was removed 2026-06-18 with the Markets stream.)

`T_high`/`T_low` **calibrated 2026-05-31** against a 485-pair hand-labelled gold set: `T_high=0.945`,
`T_low=0.72`. Key finding: **cosine does not separate "same story restated" (REPEAT) from "same story
with a real update" (ONGOING)** — they overlap across 0.6–0.95 — so the cosine threshold alone catches
almost no reruns. Repeat-suppression therefore rests on the **deterministic (1) exact-source layer** (offline-replay:
78 cross-day reruns auto-dropped vs 6 cosine-only, `exact-url` dominating) **plus** the `DEDUP.md` Step-B
ONGOING-defaults-to-drop policy (writer judgment). Thread auto-linking in `record` is gated separately
at `AUTOLINK_MIN=0.93`, above the observed 0.914 DISTINCT ceiling, to avoid false merges. See
`tools/dedup/dedup.py`, `tools/dedup/test_dedup_calibration.py`, and `docs/archive/DEDUP-DIAGNOSIS-2026-05-31.md`.

**Added 2026-06-08 (see `docs/archive/REVIEW-2026-06-08-feedback-and-dates.md`).** Threading now also has an
**arXiv distinct-paper guard** (`_distinct_paper`): a candidate carrying an arXiv id the match is not
about is not threaded to it. It runs in three places — `cmd_record` **validates writer-supplied
`thread_id`s** (the load-bearing fix: the 2026-06-06 SASA "[ongoing since 2026-05-14]" was a *writer
hand-set* thread onto a distinct paper — cosine was only 0.71, so autolink never saw it), `autolink`
applies it as defense-in-depth, and `check`/`decide_verdict` strips the misleading continuation
(`continuation:false`, `first_seen_date:null`, `match_reason:distinct-paper`) so a writer is handed no
since-date. Restricted to arXiv (CVE/product sagas are left to editorial judgment); offline replay
confirms it touches exactly 2 historical index records. A new nullable **`event_date`** field records
when the event happened (deterministic `YYYY-MM` from arXiv ids, else writer-supplied day precision,
else null) — the date `[ongoing since]` should bind to. For a **scheduled** event (a future,
fixed date — vote/IPO/conference, detected as `event_date` after the thread's first coverage),
`record` **carries `event_date` forward** along the thread so later briefs read it instead of
re-deriving (the fix for the 2026-06-06 "vote this weekend" misdating — the 14-June vote was put on
"Sunday 7 June" twice). A `lint` subcommand flags adjacent weekday-vs-date slips (hard) and bare
relative framing of a dated event with no absolute date nearby — "votes this weekend" / "vote
tomorrow" (advisory). All deterministic + offline.

---

## 7. Open questions / preconditions (Phase 1 items RESOLVED — see inline)

1. **env_018 allowlist contents — RESOLVED (2026-06-18).** The Custom allowed-domains list is:
   `export.arxiv.org`, `services.nvd.nist.gov`, `www.cisa.gov`, `www.quantamagazine.org`,
   `embed-proxy.khalic-lab.workers.dev`, `www.nature.com`, `www.aljazeera.com`, `www.ecb.europa.eu`
   (now dead — markets removed; safe to drop), `api.semanticscholar.org`, `www.srf.ch`,
   `www.letemps.ch`, plus `fetch-proxy.khalic-lab.workers.dev` (added 2026-06-18; since 2026-07-18
   `embed-proxy.…workers.dev` also serves the analytical plane as `/plane/*` — new capabilities
   mount on existing allowlisted hostnames because this list is exact-hostname and UI-managed). The chronic AI/ML
   403s were this list not covering lab/news hosts — now solved via the fetch-proxy (§1.4) rather than
   by enumerating every domain.
2. **Compute-time index store — RESOLVED (2026-06-22): option B**, the in-repo
   `index/stories/*.jsonl`; A (S3) is the Phase-2 migration path. §3.1.
3. **Embeddings provider — RESOLVED (2026-06-22): Workers-AI `@cf/baai/bge-m3`** (1024-dim) via the
   `embed-proxy` Worker. Voyage / LLM-judgment were considered but not adopted. §4.
4. **Evaluator env migration — RESOLVED (2026-05-30).** The Weekly Evaluator now runs on
   env_018 (model `claude-opus-4-8` as of 2026-05-30), alongside the writers + Watch. Its Sunday
   link-health probes run under the same network settings; the env_011 loose end is closed.
5. **Story decomposition: who writes the `stories/*.jsonl`?** Either the writer emits it as
   a side artifact during compose, or a post-commit job parses the markdown brief into
   story items. Former is cleaner (writer knows the structure); latter decouples but must
   re-parse prose.
6. **Backfill.** ~50 existing briefs in `_posts/` can be decomposed + embedded once to seed
   the index and the labeled dedup test set.

---

## 8. Out of scope (explicitly deferred)

- Closing the Evaluator loop (auto-PR of patches) — separate track.
- Migrating the legacy `briefs/` dir — resolved 2026-07-03: deleted (was dead weight; git history keeps it).
- Replacing ntfy delivery — unchanged by this design. (The Gmail-draft digests were removed 2026-07-25.)
