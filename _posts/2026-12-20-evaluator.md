---
layout: single
title: "Weekly Pipeline Review — 2026-12-20"
date: 2026-12-20T11:39:20+01:00
categories: [evaluator]
published: true
---

# Weekly Brief Pipeline Review — 2026-12-20

_Coverage: briefs from 2026-12-14 to 2026-12-20._
_Files read: 6 news, 2 AI/ML (expect ~2), 1 science (expect ~1), 1 sports (expect ~1), 1 weekend (2026-12-19), prior review found (2026-12-13, 7 days old)._

**Headline: every edition arrived. The weak points are the same as last week.** All 11 expected editions are on main. `continuity.off_main` is clean (no commits off main, no remote branches, `shallow_skipped` 0), and `lost_editions` is empty. Quality on News, Science and Weekend is steady: 8/8 claim checks hold, there were no fabrications, and the direct-fetch ratio is 0.98. Three things are wrong:
- **Sports** had its first edition since the outage and was the weakest brief: 0 T1, 6/6 single-source, srf.ch ×5. Its Discovery waiver also misstates its own fetch log (§A).
- **AI/ML vendor-only items** exceeded 20% for the second week running (47%). Both full-length misses are Anthropic's own reports (§M).
- **No human apply step has landed since 11-29.** Every proposal from 11-29 and 12-13 is still pending, including the `deck` and `LINK_RE` tooling questions.

## Health summary

| Metric                          | Value | Target | Status |
|---------------------------------|-------|--------|--------|
| Unique domains 30d (worst stream vs its tier, source-health) | **sports 3**, science 6 (news 49, weekend 35, ai-ml 32) | ≥30 news/ai-ml · ≥10 weekly | 🔴 |
| New domains this window (portfolio, source-health) | 9 registered as candidates this window. 30-day: news 32, weekend 26, ai-ml 23, science 5/3, **sports 0/3** | ≥2–3/wk (≥10/mo) | 🟡 |
| Top-5 outlet share (worst of news/ai-ml, source-health) | news **0.747** (↑ from 0.695), ai-ml 0.529 | ≤0.50 (→0.35); weekly report-only | 🔴 |
| Waiver rate (worst stream, source-health) | **science 1.00, sports 1.00**, news 0.46, ai-ml 0.29, weekend 0.00 | ≤50% | 🔴 |
| Discovery footer present (every brief) | 11/11 (6 met, 5 waived; all 6 `met` pass the primary-only test, with one subdomain caveat) | 100% | 🟢 |
| T1 share (briefs.t1_share)      | 49.7%. Science 93%, weekend 78%, ai-ml 53%, **news 27%**, **sports 0%** | ≥40% | 🟢 |
| T3 leakage count                | 0 | 0 | 🟢 |
| Non-English citation % (portfolio) | ~28% (60/211 body links, host/path heuristic) | ≥10% | 🟢 |
| Link sample pass rate (measurable) | 18/20 (90%); recap 5/5. Broken 1, blocked 1, unreachable 0 | ≥90% | 🟢 |
| Fabrication count               | 0 (recap 5/5 resolve, `recap_unfetched` 0) | 0 | 🟢 |
| Single-source rate (portfolio)  | 19.1% (29/152). **News 25.0%, sports 100%** | <20% | 🟡 |
| Empty section instances         | 1 (sports 🧠 Why it matters) | <5 | 🟢 |
| Reading-surface flags (§D, surface.py) | 6 WARN (2 new, on 12-15 AI/ML), 0 parity, 0 overdue | 0 | 🟡 |
| Rendered-page faults (§D, visual capture) | capture unavailable (`visual` branch still absent) | 0 | ⚪ |
| Repeat rate (worst stream, health.json) | weekend 0.11 (4 recap revisits, 0 same-stream); news 0.016 (1/64) | judge | 🟢 |
| Direct-fetch ratio (portfolio)  | 0.98 (149/152); every stream ≥0.83 | ≥0.35 | 🟢 |
| Feeds walled (briefs.feeds_walled) | 28. Heaviest: science.org 5/2, bbc.co.uk 4/0, gov.il 4/0, consilium 4/1, swissinfo.ch 3/0 | 0 | 🟡 |
| Lost editions (continuity.lost_editions) | 0 | 0 | 🟢 |
| Source-lint violations (briefs.lint) | 0 quota. 1 cap (sports srf.ch ×5), 1 institutional bar (news 12-19 admin.ch 33%), 1 tag_missing (a subdomain artefact) | 0 quota / 0 cap | 🟡 |
| Citations on `reach: blocked` domains without [via snippet] | 0 (no `blocked` entries; no retired/demoted or `never:` domain cited) | 0 | 🟢 |
| Unconsumed feedback backlog (health.json) | 0 | 0 | 🟢 |
| Vendor-ONLY share (AI/ML, §M; vendor-led for trend) | **vendor-only 7/15 (47%)**; vendor-led 10/15 (67%) | ≤20% | 🔴 |
| Aggregator-shape failures (§M, of 5) | 0 | 0–1 | 🟢 |
| Personalization misses (§M, of 5) | 1 | 0–1 | 🟢 |
| Affiliation coverage (§N) | 11 of ~60 paper bylines "not listed" (18%) | <20% | 🟢 |
| Halo audit (§N) | no matched-pair skew (see §N) | — | 🟢 |

## A–N: Detailed findings

### A. Source diversity & discovery
- **Sports (🔴 on every source row)** had its first edition since 11-30, and it was the stream's weakest yet. It cited 3 domains, had T1 0/6, 6/6 single-source and srf.ch ×5. The 11-27 patches require two official pages per run. The fetch log shows that sfl.ch (404), fis-ski.com (403) and fia.com (ERR:56) were attempted. **The waiver is not accurate, though.** Gaps and Discovery both say sihf.ch "failed or [was] refused", while the computed Feeds hit line reads `sihf.ch {1 fail ERR:56, 1 ok via proxy}`. Under the prompt's own rule (`routines/src/sports.md:49`), a claim of an unreachable official site that contradicts Feeds hit is a false claim. More important, both Super League leads (Lugano beat Thun; Basel's ninth winless game) have their clubs' own domains in the fetch list: fclugano.com and fcb.ch, both registry candidates. Neither was tried. The edition used 17 research calls, against 47–141 for the other streams. Supply is not the problem: there are 64 sports-affine entries. Effort on the primaries is. Patch 1.
- **Science** (6 domains, waiver 1.00 over 30 days): the 12-16 edition anchored one new domain (uni-hamburg.de) against a quota of two. A second (eva.mpg.de) was reached, but its story repeated the 12-12 Weekend. The waiver names five institutional newsrooms that were unreachable (BAS, LSHTM, IPGP, EPFL, Vertex), consistent with `feeds_walled`. That is an honest waiver against a real wall. The stream's low unique-domain count comes from leading on Nature/Science DOIs, which is correct for a papers desk. No patch.
- **News top-5 share rose to 0.747.** SRF, Le Temps, Al Jazeera, DW and admin.ch still carry the desk. A winter-session week of parliament and Federal Council items pushed admin.ch over the institutional bar on 12-19 (4/12). That reflects the Friday Federal Council cycle, not lazy sourcing. Discovery stayed healthy: 4 of 6 editions met, with nakilat.com (the tanker operator's own statement), hennepinattorney.org (the charging prosecutor), boj.or.jp and seco.admin.ch. The seco.admin.ch claim is a subdomain of the registered, T1 admin.ch, so its novelty is debatable (standing Q3), although SECO is a genuine primary. Both waivers (12-14, 12-17) name hosts blocked by egress policy (gov.il, gerichte-zh.ch, sust.admin.ch, courdecassation.fr).
- **News T1 share of 27% is registry tiering again.** Sync registers new domains as `outlet`/T2. This week that covered the Bank of Japan, a county prosecutor, the FTC, a Senate committee and three university or Max Planck newsrooms. The registry proposal below fixes the window's eight. The class default itself is the root cause (Q9).
- **AI/ML 12-15 waiver**: `tag_missing` on api-docs.deepseek.com is a subdomain artefact. The parent, deepseek.com, is registered as a candidate, so the writer was right not to tag it and right to waive.

### C. Link health (claim checks)
- `linkcheck: 18/20 resolve (2xx/3xx) — window [2026-12-14, 2026-12-20], 206 links total; broken (404/410) 1, blocked 1, unreachable 0; measurable 18/20.`
- `linkcheck: recap 5/5 resolve (2xx/3xx) — Weekend "Week in headlines", always checked; broken (404/410) 0, blocked 0, unreachable 0; measurable 5/5.`

**Broken:** `2026-12-14-news.md`, World section, Iran–Kuwait item: `euronews.com/2026/12/14/kuwaiti-authorities-report-drone-interceptions-early-on-monday-amid-suspic` returns 404 through the proxy, re-checked by hand. The run's fetch log shows euronews.com `{2 ok via proxy}`, and Euronews natively cuts its slugs at about 100 characters. The likeliest explanation is a live-blog URL that was retired, not an invented link. It is not counted as a fabrication, and the item's Al Jazeera link carries every fact. **Blocked:** admin.ch/fr/newnsb/ndCQVoGHmtSD (403p), a known intermittent wall.

Claim checks: **8 checked, 8 consistent.** The samples were arXiv 2612.21511 (260 tasks, 42%/71%, 12 agents), arXiv 2612.29416 (147k features, F1 0.01–0.05, seven hours), Google's Gemini agent post (US, Canada, Australia, South Korea), Ars Technica on the FTC's $1B ("non-negotiable"), DW on the Canadian Supreme Court (Luamba, "eclipsed", 1990 precedent), SRF on the Epstein veto override (415 votes), MLX v0.33.0 (`MLX_COMPILE_RECOMPUTE`, int8 QMM, fp32 clipping) and Quanta's "Why Does Nature Rhyme?" (exponent 0.326419). One partial match: the FTC item's "previous record $170 million (2019)" is correct but is not on the Ars page. It presumably came from the FTC snippet, since ftc.gov was unreadable.

### D. Reading surface
`surface: 6 flag(s) -- 0 parity miss(es), 6 lede-fallback WARN(s), 0 overdue desk(s)`
- `FLAG WARN _posts/2026-12-15-ai-ml.md story st-65e7b41be407` (OpenAI Skydive) and `FLAG WARN _posts/2026-12-15-ai-ml.md story st-6c2b806ed5d8` (Gemini agent): these are new this week. The writer used the prescribed unchecked-`[vendor PR]` short form (`routines/src/ai-ml.md:142`, headline only), so these WARNs are expected, the same shape as last week's.
- The four older WARNs (12-08 Molmo, 12-11 ×2, 12-12 Littlewood middot) carry over unchanged. They are builder shapes, and Q8 is still open.
- **Front-page decks: still 0 of 80 cards.** `tools/dedup/dedup.py` still has no `"deck"` key (Q5, week 2).
- Rendered page: capture unavailable (`couldn't find remote ref visual`).

### E. Coverage gap recurrence
- **Structural (≥3 this week): parliamentary roll-calls that load by script.** The parlament.ch Curia Vista vote data failed on 12-15, 12-17 and 12-18, so no Bilaterals III vote count could be given beyond what RTS or SRF printed. SRF's session ticker failed on 12-15, 12-16 and 12-17, so winter-session votes were dropped. This is the most-dropped Swiss content of the week, during the busiest parliamentary week of the year. Q10 asks whether the parlament.ch open-data API (ws.parlament.ch, `fail 1` this week) can be added to the egress allowlist.
- Official primaries walled by egress policy (gov.il, courts in France, Canada and Zurich, ftc.gov, consilium) remain the Q-egress standing item.

### F. Triangulation
News sits exactly at 25.0% (16/64), on the per-stream line. Its single-source items are mostly Swiss institutional items cited to the Federal Council release alone (tagged `[official PR]`), which is acceptable. Sports (6/6) is the real miss and is covered by Patch 1.

### G. Tag discipline
- `[preprint]` (37): 5 sampled, all arXiv and correct. `[vendor PR]` (12): 5 sampled, all on vendor posts and correct.
- New registry candidates in the window (9): spot-checked hennepinattorney.org (the county prosecutor's own charging release, a genuine primary) and mpic.de (the Max Planck institute's own release for its Nature paper, a genuine primary). No junk anchors.
- `[via snippet]`: 1 each in news, ai-ml, sports and weekend. Low and flat. The AI/ML FTC citation is tagged `[new source] [via snippet]`, so the edition's discovery rests on banking.senate.gov, which was actually read.

### I. Repetition
News has 1 same-stream repeat out of 64. The Weekend's 4 "repeats" are its Week-in-headlines recap revisits, which the prompt allows. The recap's `containment_mean` is **0.32**, just over the provisional 0.30 re-summary line. That is a watch item, not a defect yet: the five recap links all resolve and were fetched that run. Paper sections carry 0 revisits. `reconcile: 0 flagged, 0 resolved-by-merge, 22 editions checked.`

### K. Feed reachability
- Reach drift: **0 `(auto)` flips applied this week; 2 single-window flips pending** (gov.uk, nakilat.com, both recorded `direct` and observed proxy-only). Both look right.
- **swissinfo.ch** failed in every News edition again (3/0). Its demotion is pending in registry-2026-12-13.
- **bbc.co.uk** article pages are 4/0 for sports, while the BBC RSS feed works via proxy. That is why the Premier League item rests on a feed snippet.

### L. Output volume
No stream grew more than 25%. Science rose from 2,717 to 3,300 words (+21%) with 14 stories against 11. Weekend rose from 6,601 to 7,423 (+12%) with 36 against 34. News rose from 1,649 to 1,852 (+12%) during winter-session week.

### M. Editorial shape
- **Vendor-led 10/15 (67%), vendor-only 7/15 (47%).** Five of the seven are the prescribed short form: Skydive, Gemini agent, Titanium, Claude Conjectures and Inkling Interaction. They are placed last and labelled "the figures are X's own", so the rule is working. **The two real misses are both full-length Anthropic posts in `2026-12-15-ai-ml.md`:** the risk-report update and the Economic Index. Each paragraph discloses its own weakness ("Anthropic's self-assessments with no outside check"; "neither is a neutral sample") and still runs at full length. Last week's two full-length misses included another Anthropic post. Two weeks over 20% makes this recurring (Patch 2). It overlaps with Q1, the conflict-of-interest question.
- Aggregator-shape: 5 leads sampled (News 12-14 Israeli inquiry, 12-15 free-movement vote, 12-17 Golan peacekeepers, 12-18 VAT/security fund, 12-19 UN Secretary-General). Each cites UN News, VBS/admin.ch, parlament.ch or two quality outlets where the primary was closed or walled, and adds framing. 0 failures.
- Personalization: 5 sampled (Mistral 5, "relevant to Swiss and EU organisations"; Skydive, "not for Pro users in Switzerland"; the Swiss–EU machinery agreement; BoJ; ECB hike). **1 miss:** the 12-18 ECB rate hike says nothing about the franc or the gap to the SNB. That angle plausibly exists for a Swiss reader. The BoJ item rightly has no Swiss angle.

### N. Affiliation element
- Coverage: 11/60 (18%), under target. Science 0/14, AI/ML 5/17, Weekend 6/29, all with honest Gaps notes ("arXiv HTML had no author block").
- Halo: of the "not listed" papers, 2/10 are at importance 2; of the affiliated, 22/46 are at 2–3. Matched picks show no prestige skew. Of the 12-15 "worth reading in full" trio, the two unaffiliated papers scored 2 and 1 and the Rice University paper scored 1. The gap in the totals comes from the Weekend's long tail at importance 1 (26/36 entries), which is mostly arXiv-only bylines. Watch it; no patch.

## Prior proposals status
- reader-model-2026-11-29 **rm-1** (Weekend sibling-fetch rule, `routines/src/weekend.md:84`): first proposed 2026-11-29, 3 weeks, **pending** (line unchanged).
- reader-model-2026-11-29 **rm-2** (Science Gaps must link what it withholds, `routines/src/science.md:138`): 2026-11-29, 3 weeks, **pending**.
- reader-model-2026-12-13 **rm-1** (no brackets in link text, `routines/_shared/feed-first-source-order.md:18`): 2026-12-13, 1 week, **pending**.
- registry-2026-11-29 **nature.com → hub/T1** and **blog.computationalcomplexity.org register**: 3 weeks, **pending** (nature.com is still outlet/T2).
- registry-2026-12-13 (caselaw.nationalarchives.gov.uk register; swissinfo.ch demote; landtag.sachsen-anhalt.de class fix; six government primaries T2 → T1): 1 week, **pending**. swissinfo.ch re-confirmed this week (3/0).
- registry-2026-09-13 europarl.europa.eu and registry-2026-09-20 plos.org, agu.org: 14 and 13 weeks, moot (Q4).
- Applied this week: 0 `(auto)` reach flips and 3 promotions (thinkingmachines.ai and vbs.admin.ch → probation; en.kremlin.ru → established).

## Source scout (Sunday duty)
Stream picked: **sports**. Its new_domains are 0 against the weekly tier's 3/month, the lowest ratio again (science 5/3; news 32/10; ai-ml 23/10; weekend 26/3), with candidates_open 44. The caveat from last week still holds: last week's five scouted winter primaries (hcd.ch, zsclions.ch and others) were not tried on 12-14. Supply is not sports' binding constraint (Patch 1). This week's scout therefore targeted what the 12-14 edition actually covered, the Super League and National League clubs the registry lacks. **Fetches used: 10 of 20.** Appended 5 candidates, all `reach: proxy` (curl refused, proxy 200, page title confirmed): fcsion.ch (FC Sion), fcthun.ch/news (FC Thun, the champions), servettefc.ch (Servette FC), lausanne-sport.ch (FC Lausanne-Sport, a Vaud club) and gotteron.ch (HC Fribourg-Gottéron). Dropped: fcz.ch (200, but no identifiable content in the response; `/news` 404) and lhc.ch (an unofficial fan site).

## Patch proposals (for human review)

### Patch 1 — Sports: try the club's own page for every Swiss result, and keep Gaps honest
**Target file:** `routines/src/sports.md`, line 49
**Section affected:** Source rules, official-pages bullet
**Issue:** 12-14 ran 0 T1 and 6/6 single-source. Its two Super League leads had their clubs' domains (fclugano.com, fcb.ch) in the fetch list, and neither was tried. Its Gaps and waiver call sihf.ch unreachable while Feeds hit shows `ok via proxy`.
**Proposed change:**

> **Before:**
> ```
> A Discovery waiver names the pages tried and what each returned; "not fetched" is not a reason.
> ```
>
> **After:**
> ```
> A Discovery waiver names the pages tried and what each returned; "not fetched" is not a reason.
> For every Swiss club result you run, also fetch that club's own news page from the fetch list
> (fclugano.com, fcb.ch, bscyb.ch, hcd.ch, zsclions.ch, ...) with `python3 tools/fetch.py --proxy`
> before tagging the item `[single-source]`; cite it first when it carries the result. Before
> writing Gaps, re-read Feeds hit: a host listed there with any `ok` must not be called unreachable.
> ```

**Why this helps:** the club press room is the cheapest reachable primary for exactly the stories the desk leads on, and it counts toward the discovery quota.
**Risk:** more fetches per run (about 4–6, against today's 17 calls); club pages are partisan, so the result still needs the league table or SRF as a cross-check.

### Patch 2 — AI/ML: the short-form rule covers lab reports, including Anthropic's
**Target file:** `routines/src/ai-ml.md`, line 142
**Section affected:** Vendor PR handling
**Issue:** Vendor-only items ran above 20% for a second week (31%, then 47%). Both full-length misses this week are Anthropic reports (risk update, Economic Index). The writer treats research and policy reports as exempt from the check-or-short-form rule.
**Proposed change:**

> **Before:**
> ```
> With no independent check, keep the item to its bold headline plus one sentence saying the figures are the vendor's own (same bullet format, no explanation paragraph), and place it after the section's checked items.
> ```
>
> **After:**
> ```
> With no independent check, keep the item to its bold headline plus one sentence saying the figures are the vendor's own (same bullet format, no explanation paragraph), and place it after the section's checked items. This covers a lab's research, risk and economics reports as much as its product launches, and it covers Anthropic's own posts: a report with no independent check gets the short form however significant it looks; if it matters, say in that one sentence why.
> ```

**Why this helps:** it closes the exemption the writer is applying, and the one where the conflict-of-interest risk is highest.
**Risk:** a genuinely important self-report (a lab raising its own risk rating) gets one sentence. Rafael may prefer to allow one full item per edition when it is explicitly marked "self-report".

No other prompt patches. Science's waiver was honest, and News's discovery is healthy. Its T1 and top-5 numbers are a registry-class problem, handled in the registry file and Q9.

## Reader-feedback → profile proposals (separate from the ≤5 prompt patches above)
Window tallies: ai-ml 2 👎 (one bare, one reasoned, on the same story). `feedback.reasoned` lists two events:
- `b9b56700…` (st-11337413cb0b, 2026-12-15 AI/ML "DeepSeek updates V4.1 Flash", 👎, "Dude, size? Number of attention heads? Technical details please"): **applied** (rm-3).
- `2820a610…` (st-e0cc4bc86ef7, 2026-10-20 AI/ML "Reflection's Beam weights go open", 👎, carried and deferred since October, "some info about Beam would have been useful"): **applied** (rm-3). This is the second distinct story on the same theme: an open-weights release that does not say what the model is. That clears the 2-story bar.

**Auto-applied** to reader-profile.md under Learned preferences (bounded grant):

> **Before:** _(section ends with the 2026-11-27 "AGI / superintelligence" line)_
>
> **After:** _(appended)_
> ```
> - 2026-12-20: on a model or weights release, say concretely what the model is before what it
>   claims: total and active parameter count, architecture (dense vs mixture-of-experts, attention
>   type, layers/heads where the model card gives them), context length, precision and licence; when
>   the card is silent on a figure, say it is not stated (2x thumbs-down with reasons on distinct
>   ai-ml stories: ...).
> ```

Note that the 12-15 DeepSeek item did give "about 763 billion parameters stored in FP8". The reader wanted the architecture, and the 12-18 Mistral 5 item (95B/7B active, MoE) shows the desk can supply it. No source-weights proposal.

## Machine-readable proposals
Written: `proposals/reader-model-2026-12-20.json`, holding Patch 1 as rm-1, Patch 2 as rm-2, the learned-preference line as rm-3 (`applied: true, applied_by: evaluator`) and two disposition rows. Also written: `proposals/registry-2026-12-20.yml`, with class/tier fixes for this window's eight mis-tiered primaries: boj.or.jp and hennepinattorney.org go outlet → institutional/T1; ftc.gov, banking.senate.gov and seco.admin.ch go T2 → T1; uni-hamburg.de, mpic.de and news.mcmaster.ca go outlet → institutional/T1. Earlier pending items are not re-proposed.

## Cross-week trend

| Metric | 11-15 | 11-22 | 11-29 | 12-13 | 12-20 |
|---|---|---|---|---|---|
| news top-5 share | 0.608 | 0.575 | 0.687 (method break) | 0.695 | 0.747 ↑ |
| ai-ml top-5 share | 0.439 | 0.46 | 0.50 | 0.536 | 0.529 |
| news unique 30d | 63 | 58 | 59 | 48 | 49 |
| science unique 30d | 5 | 5 | 7 | 8 | 6 |
| sports unique 30d | 4 | 3 | 3 | 3 | 3 |
| T1 share | 63.9% | 51.7% | 45.9% | 43.7% | 49.7% |
| news single-source | 28.3% | 26.8% | 27.9% | 24.6% | 25.0% |
| aggregator citations / T3 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| surface flags | 2 | 0 | 0 | 5 | 6 |
| via-snippet (portfolio) | 1 | 5 | 1 | 7 | 4 |
| direct-fetch (portfolio) | — | — | — | 0.95 | 0.98 |
| weekend repeat rate | 0.59 | 0.54 | 0.13 | 0.06 | 0.11 (recap only) |
| AI/ML vendor-only (vendor-led) | — | — | 17% (42%) | 31% (75%) | 47% (67%) |
| link sample (measurable) | 4/20 unmeas. | 4/20 unmeas. | 20/20 | 18/20 | 18/20 |
| claim checks consistent | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 |

Factual reliability is flat and good. The worsening rows are concentration (news top-5) and vendor framing (AI/ML). Both have pending fixes that nobody has applied. Sports has not moved off 3 domains in six weeks.

## Open questions for human review
- **Q9 (new, 2026-12-20):** `registry.py sync` registers every new domain as `outlet`/T2, including central banks, prosecutors, federal agencies, parliamentary committees and university newsrooms. This is why News T1 sits at 17–27% and why each week's registry file repeats the same class fixes. Could sync default `.gov`, `.admin.ch`, `.europa.eu`, central-bank and `.edu`/university-newsroom hosts to `institutional`/T1 (subject to evaluator review), the way huggingface.co is a hub?
- **Q10 (new, 2026-12-20):** parliamentary vote data (parlament.ch Curia Vista, which loads by script) failed on three News editions in the winter session. Could the parlament.ch open-data web service (ws.parlament.ch) be allowlisted, or registered as a probe?
- Q7 (since 2026-12-13, week 2): what caused the 11-30 → 12-07 full-pipeline outage, and is there a "no commit on main for 24 h" alert? It did not recur.
- Q5 (since 2026-12-13, week 2): `dedup.py record` still drops `deck`, so the front page has 0 standfirsts.
- Q6 (since 2026-12-13, week 2): one bracket-tolerant `LINK_RE` across the six copies.
- Q8 (since 2026-12-13, week 2): builder shapes (prose middot; an inline `— sentence` after a short-form tag).
- Q2 (since 2026-11-29, week 3): the `visual` branch still does not exist. Is the screenshot workflow pushed?
- Q4 (since 2026-11-29, week 3): stamp the three moot 09-13/09-20 registry items `superseded`?
- Q1 (since 2026-11-29, week 3): conflict-of-interest handling for stories about Anthropic and Claude. It recurred this week through the vendor-only route (Patch 2).
- Standing items: Q3, Q-egress.
