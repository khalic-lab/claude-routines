---
layout: single
title: "Weekly Pipeline Review — 2026-12-13"
date: 2026-12-13T11:43:00+01:00
categories: [evaluator]
published: true
---

# Weekly Brief Pipeline Review — 2026-12-13

_Coverage: briefs from 2026-12-07 to 2026-12-13._
_Files read: 6 news, 2 AI/ML (expect ~2), 1 science (expect ~1), 0 sports (expect ~1), 1 weekend (2026-12-12), prior review found (2026-11-29, **14 days old**)._

**Headline: the whole pipeline was dark for seven days.** origin/main has no commit of any kind between 2026-11-30 12:20 CET (the bridge drain after that day's News) and 2026-12-07 12:07 CET (News 2026-12-07). Watch normally commits every ~4 hours, so it went quiet too. That is about 40 silent Watch fires plus every writer and this evaluator. `index/usage/` holds no session for any routine in that gap, and `continuity.lost_editions` is empty. These were **fires that never started, not lost editions**: no run reached the Stop hook, so no commit was stranded. Missed: News 12-01…12-06 (6), AI/ML 12-01 and 12-04, Science 12-02, Weekend 12-05, Evaluator 12-06 and Sports 12-07 (Monday 08:00 UTC; activity resumed before the 11:00 UTC News). That makes 12 editions. Every scheduled routine stopped at once, which points at the scheduler/account/environment layer rather than at any prompt. A repo-side failure would still leave usage records. The writers coped well. The 12-08 AI/ML and 12-12 Weekend Gaps lines name the missed editions and widen their windows. The Weekend explicitly carried two 2–4 December results that no edition had run. **`continuity.off_main` is clean**: no commits off main, no remote `claude/*` branches, `shallow_skipped` 0. Nothing on main was rewritten. The gap is the same on a deepened fetch.

## Health summary

| Metric                          | Value | Target | Status |
|---------------------------------|-------|--------|--------|
| Unique domains 30d (worst stream vs its tier, source-health) | **sports 3**, science 8 (news 48, weekend 40, ai-ml 30) | ≥30 news/ai-ml · ≥10 weekly | 🔴 |
| New domains this window (portfolio, source-health) | 13 registered as candidates this window. 30-day: news 36, weekend 29, ai-ml 23, science 6/3, **sports 0/3** | ≥2–3/wk (≥10/mo) | 🟡 |
| Top-5 outlet share (worst of news/ai-ml, source-health) | news **0.695**, ai-ml 0.536 | ≤0.50 (→0.35); weekly report-only | 🔴 |
| Waiver rate (worst stream, source-health) | **sports 1.00** (no edition this window, 30d stale), science 0.67, news 0.46, ai-ml 0.14, weekend 0.00 | ≤50% | 🔴 |
| Discovery footer present (every brief) | 10/10 (7 met, 3 waived; all 7 `met` pass the primary-only test) | 100% | 🟢 |
| T1 share (briefs.t1_share)      | 43.7%. Science 100%, ai-ml 61%, weekend 53%, **news 17.5%** | ≥40% | 🟢 |
| T3 leakage count                | 0 | 0 | 🟢 |
| Non-English citation % (portfolio) | ~32% (65/201 body links, host/path heuristic) | ≥10% | 🟢 |
| Link sample pass rate (measurable) | 18/20 (90%); recap 6/6. Broken 0, blocked 2, unreachable 0 | ≥90% | 🟢 |
| Fabrication count               | 0 (recap 6/6 resolve, `recap_unfetched` 0) | 0 | 🟢 |
| Single-source rate (portfolio)  | 12.6% (17/135). News 24.6%, just under the per-stream 25% | <20% | 🟢 |
| Empty section instances         | 0 | <5 | 🟢 |
| Reading-surface flags (§D, surface.py) | 5: 4 WARN, 1 OVERDUE (sports) | 0 | 🟡 |
| Rendered-page faults (§D, visual capture) | capture unavailable (`visual` branch still absent) | 0 | ⚪ |
| Repeat rate (worst stream, health.json) | weekend 0.059 (2/34, 0 same-stream); others 0.0 | judge | 🟢 |
| Direct-fetch ratio (portfolio)  | 0.95 (128/135); every stream ≥0.89 | ≥0.35 | 🟢 |
| Feeds walled (briefs.feeds_walled) | 18; heaviest consilium.europa.eu 5/1, republik.ch 5/1, swissinfo.ch (HTTP 410 in all 6 News editions) | 0 | 🟡 |
| Lost editions (continuity.lost_editions) | 0 (the 12 outage misses never started; see headline) | 0 | 🟢 |
| Source-lint violations (briefs.lint) | 0 quota. 3 cap (weekend nature.com ×5, a registry-class artefact; weekend srf.ch ×3; news 12-07 dw.com ×3). 1 institutional bar, 1 tag_false (a lint parse defect, §G), 1 tag_missing | 0 quota / 0 cap | 🟡 |
| Citations on `reach: blocked` domains without [via snippet] | 0 (no `blocked` entries in the registry) | 0 | 🟢 |
| Unconsumed feedback backlog (health.json) | 0 | 0 | 🟢 |
| Vendor-ONLY share (AI/ML, §M; vendor-led for trend) | vendor-only 5/16 (31%); vendor-led 12/16 (75%) | ≤20% | 🟡 |
| Aggregator-shape failures (§M, of 5) | 0 | 0–1 | 🟢 |
| Personalization misses (§M, of 5) | 0 | 0–1 | 🟢 |
| Affiliation coverage (§N) | 8 of 46 paper bylines "not listed" (17%) | <20% | 🟢 |
| Halo audit (§N) | no prestige skew (not-listed: 5/8 at importance 2; affiliated: 18/38 at 2–3) | — | 🟢 |

**Continuity:** the previous review (2026-11-29) is 14 days old. No review exists off main, and `off_main` is empty. The 12-06 review was never fired: it is one of the 12 outage misses, not a stranded run.

## A–N: Detailed findings

### A. Source diversity & discovery
- **Sports (🔴 on every source row)** had no edition this window because of the outage. Its 30-day numbers (3 domains, 0 new, waiver 1.00) are the four editions from 11-09 to 11-30 and carry no new evidence. The 11-27 sports patches have still not had a clean test week. The first is tomorrow (12-14).
- **Science** (8 domains, waiver 0.67): the one edition (12-09) waived honestly under the dormant-source rule. It probed psi.ch (no research news in the window) and ethz.ch (the feed was unreachable even via the proxy). The outage removed the 12-02 edition, and that edition is a quarter of the stream's 30-day sample. This is a cadence-and-outage shortfall, not a non-attempt.
- **News top-5 share 0.695** is unchanged in kind. SRF, Le Temps, Al Jazeera, DW and admin.ch carry the desk. Discovery is healthy (4 of 6 editions met, every one with a genuine government or institutional primary: sipri.org, landtag.sachsen-anhalt.de, federalreserve.gov, srbija.gov.rs). The two waivers name concrete walls (Knesset bot wall, clerk.house.gov script-rendered, gerichte-zh.ch, jcs.mil.kr).
- **News T1 share 17.5% is partly registry tiering, not sourcing.** Sync registers every new domain at T2, so this week's government primaries (cisa.gov, federalreserve.gov, hawley.senate.gov, srbija.gov.rs) all count as T2. So do the established parlament.ch and en.kremlin.ru, and landtag.sachsen-anhalt.de is even classed `outlet`. The tier definition makes official releases T1. The fix is a registry tier proposal (below), not a prompt change. The rest is genuine: News leads on broadcasters, which is correct for a daily desk.

### C. Link health (claim checks)
Linkcheck summary lines:
- `linkcheck: 18/20 resolve (2xx/3xx) — window [2026-12-07, 2026-12-13], 198 links total; broken (404/410) 0, blocked 2, unreachable 0; measurable 18/20.`
- `linkcheck: recap 6/6 resolve (2xx/3xx) — Weekend "Week in headlines", always checked; broken (404/410) 0, blocked 0, unreachable 0; measurable 6/6.`

Both blocked links are known walls (doi.org → science.org, and consilium.europa.eu, both 403 through the proxy). Claim checks: 8 checked, 8 consistent. The samples were Le Temps/AFP on the Zaranj explosion, arXiv 2612.09047 (10%/18%), arXiv 2612.17333 (29 tasks, 3.4%), Kyiv Independent (50-minute call, earlier broken truces), DW F-16 ("incorrect targeting", pilot in good condition), tagesschau (unanimous CDU executive vote on Mohring), Nature s41586-026-11383-w (4,000-year lineage) and The Decoder on Theta.

### D. Reading surface
`surface: 5 flag(s) -- 0 parity miss(es), 4 lede-fallback WARN(s), 1 overdue desk(s)`
- `FLAG WARN _posts/2026-12-08-ai-ml.md story st-336fdff6cd8c` (Molmo 3), `FLAG WARN _posts/2026-12-11-ai-ml.md story st-853afa0b882e` (OpenAI violence interventions), `FLAG WARN _posts/2026-12-11-ai-ml.md story st-ea02deb5ce0d` (Gemini Transcribe). The writer obeyed the format contract in all three: an unchecked `[vendor PR]` item is "bold headline plus one sentence", per `routines/src/ai-ml.md:142`. The two 12-11 items fold the sentence into the headline ("…the details are OpenAI's own"). Molmo puts it inline after the tag ("· `[vendor PR]` — Ai2's own figures…"). The parser does not read an inline `— sentence` tail after the tag as body. This is a builder shape gap, and the WARN is expected for this designed short form.
- `FLAG WARN _posts/2026-12-12-weekend.md story st-f55ac4e061d5` (inhomogeneous Littlewood). **Builder defect.** The body paragraph is 804 characters of prose, but it contains the formula `|q| · ‖α₁q − η₁‖ · ‖α₂q − η₂‖`. `_is_meta` (`tools/build_stories_feed.py:274`) treats any paragraph with two or more ` · ` as a byline. A multiplication middot in prose is a legal shape the parser misses, so the card shows only the lede.
- `FLAG OVERDUE sports: newest edition 2026-11-30 (13 days; cadence 7)`. The outage caused this; the desk is not dead.
- **Front-page decks: 0 of 80 cards carry one**, including all 11 importance-3 leads. `tools/dedup/dedup.py` `record` builds the stored record from an explicit field list (`:1180–1205`), and `deck` is not on it. `DEDUP.md:104` asks writers for a deck, and `build_stories_feed.py:1205` reads `im.get("deck")`. No ledger event or index record in the retained window holds a deck, so every standfirst a writer authors is dropped at record time. `tools/tests/test_deck.py` tests only the builder side, which is why this has passed. This is a tooling defect, not a writer error; see Q5.
- Rendered page: capture unavailable (`git fetch origin visual` → "couldn't find remote ref visual").

### E. Coverage gap recurrence
Structural (≥3 this week): **official records that are script-rendered or walled**: parlament.ch election results and Curia Vista (12-08, 12-09, 12-10 News), clerk.house.gov (12-11), main.knesset.gov.il (12-11), nato.int transcripts (12-08), consilium.europa.eu (12-10), and court sites (gerichte-zh.ch 12-09, courtlistener 12-11). The stories still ran on two broadcasters each, so this is a primary-source gap, not a coverage gap. It is the same Q-egress standing item. Single-domain fixes are not available from here.

### G. Tag discipline
- `[preprint]` (33 counted): 5 sampled, all arXiv, all correct. `[vendor PR]` (13): 5 sampled, all on vendor posts, correct.
- **`tag_false` on 2026-12-11-ai-ml (the-decoder.com) is a parser defect, not a writer error.** The writer tagged `caselaw.nationalarchives.gov.uk [new source]` on the Getty appeal, whose link text is "Court of Appeal, Getty Images v Stability AI [2026] EWCA Civ 1599, …". `LINK_RE = \[[^\]]*\]\(…\)` (`tools/sources/lint.py:55`, duplicated in linkcheck, metrics, footer, anchor and the feed builder) cannot match link text that contains brackets. The link is invisible, so the tag lands on the next link (The Decoder). Three consequences follow: the genuine discovery (a court judgment, an exemplary primary) was **never registered** as a candidate, the edition's tier count missed it, and linkcheck cannot sample it. Patch 1 is the cheap writer-side guard. Q6 asks for the real fix.
- New registry candidates in the window (13): spot-checked srbija.gov.rs (official government portal, genuine primary) and interoperable-context.org (the signatories' own joint letter, genuine primary). No junk anchors.
- `[via snippet]`: news 6, ai-ml 1, others 0. That is flat-low, and the NYT v. SpaceX item honestly says it rests on snippets.

### K. Feed reachability
- **swissinfo.ch returns HTTP 410 (Gone) in every News edition this week.** The registry carries no probe URL for it, and it was last cited 2026-06-11, so the writer is guessing a dead feed path daily. Registry proposal below.
- consilium.europa.eu (5 fail / 1 ok, 11/1 last week) and science.org (DOI landing pages) remain walled through both curl and the proxy. The writers already route around them (Council RSS summaries, Crossref metadata).
- Reach drift: 0 `(auto)` flips applied this week; 2 single-window flips pending (landtag.sachsen-anhalt.de, srbija.gov.rs, both recorded `direct`, observed proxy-only). Both look right.

### L. Output volume
`words_mean_prev_week` is null for ai-ml, science and weekend, because the outage left no prior-week editions. News fell from 1720 to 1619 (−6%). The 12-12 Weekend ran 7,261 words, covering an 11-day window with two carried results. That is long but explained.

### M. Editorial shape
- **Vendor-led 12/16 (75%), vendor-only 5/16 (31%).** Of the five vendor-only items, three (Molmo 3, OpenAI violence interventions, Gemini Transcribe) are the prescribed short form: correctly placed last, and doing what the rule asks. The two real misses are in `2026-12-11-ai-ml.md`. "Anthropic says pretraining data contributes to misbehaviour" is written up in full with The Decoder as its second link. The Decoder relays Anthropic's claims and is not an independent check, though the item's own "no outside replication" caveat is honest. "Black Forest Labs buys Zurich's mimic robotics" runs a body paragraph with no check. This is the first week above 20% (11-29: 17%), so there is no patch until it recurs.
- Aggregator-shape: 5 leads sampled (News 12-07 F-16, 12-08 Nimroz strike, 12-09 Siegmund, 12-12 Kremlin truces; AI/ML 12-11 Getty appeal). Each one cites a wire, official or court primary and adds framing. 0 failures.
- Personalization: 5 sampled (Vaud premium subsidies, St. Gallen's Theta, BFL buying a Zurich ETH spin-off, the SNB hold, the Hawley moratorium). The Swiss angle is present where it exists and absent where it does not. 0 misses.

## Prior proposals status
- **reader-model-2026-11-29 rm-1** (Weekend sibling-fetch rule, `routines/src/weekend.md:84`): first proposed 2026-11-29, 2 weeks, **pending** (line unchanged).
- **reader-model-2026-11-29 rm-2** (Science Gaps must link what it withholds, `routines/src/science.md:138`): 2026-11-29, 2 weeks, **pending**.
- **registry-2026-11-29 nature.com → hub/T1**: 2 weeks, **pending**. This week's evidence is the same: the 12-12 Weekend's five Nature papers were charged as outlet-cap ×5 again.
- **registry-2026-11-29 blog.computationalcomplexity.org add**: 2 weeks, **pending**. tag_missing recurred on the 12-12 Weekend.
- **registry-2026-09-13 europarl.europa.eu** (13 weeks) and **registry-2026-09-20 plos.org, agu.org** (12 weeks): **pending**, but moot (all three are registered), so see Q4.
- Applied this week: 0 (no `(auto)` flips; promotions: bfl.ai → probation on 12-11).

## Source scout (Sunday duty)
Stream picked: **sports** (new_domains 0 of the weekly tier's 3/month, the lowest ratio; candidates_open 39). The honest caveat is that sports does not lack candidates. It has 61 affine registry entries, 39 of them candidates, and still cites three domains. The deficit is in citation, not supply, and the 11-27 patches target that. The scout went to winter-season primaries the registry lacks: Swiss clubs and federations whose seasons run now. **Fetches used: 6 of 20.** Appended 5 candidates, all `reach: proxy` (curl ERR:56, proxy 200): hcd.ch (HC Davos, Spengler Cup host, newsroom), zsclions.ch (ZSC Lions newsroom), volleyball.ch (Swiss Volley), swiss.basketball (Swiss Basketball), swiss-aquatics.ch (Swiss Aquatics). Dropped: servettefc.ch/actualites (404 via proxy; path guess wrong).

## Patch proposals (for human review)

### Patch 1 — No square brackets inside link text
**Target file:** `routines/_shared/feed-first-source-order.md` (all writers), line 18
**Section affected:** New-source citation rule
**Issue:** Every tool parses links with `\[[^\]]*\]\(`. A title with brackets (UK/EU court neutral citations: `[2026] EWCA Civ 1599`) makes the link invisible, so the 12-11 caselaw.nationalarchives.gov.uk discovery was never registered, and the lint charged its tag to The Decoder.
**Proposed change:**

> **Before:**
> ```
> **New-source citation rule.** T3 aggregators (HN/Reddit/X) remain never-cited.
> ```
>
> **After:**
> ```
> **New-source citation rule.** T3 aggregators (HN/Reddit/X) remain never-cited. Link text never
> contains square brackets: write a court's neutral citation as `2026 EWCA Civ 1599`, not
> `[2026] EWCA Civ 1599` (the publish tooling cannot see a link whose title holds brackets, so its
> tag and tier are lost).
> ```

**Why this helps:** it closes the hole immediately for the stream (AI/ML regulation) most likely to cite case law.
**Risk:** none editorially; it is a workaround until the shared `LINK_RE` is fixed (Q6), after which the line can go.

No other prompt patches. Sports, the worst stream, had no edition to judge. Science's waiver was honest under the existing rule. The vendor-only rise is a first occurrence.

## Reader-feedback → profile proposals (separate from the ≤5 prompt patches above)
Window tallies: ai-ml 1 👍, news 1 👍, both bare taps, so no signal. `feedback.reasoned` holds one carried event:
- `2820a610…` (st-e0cc4bc86ef7, 2026-10-20 AI/ML, 👎, "some info about Beam would have been useful"): **deferred**. It is a preference (explain a newly named model) and still the only signal on that theme, which is below the 2-distinct-stories bar.

No reader-profile.md line appended. No source-weights proposal.

## Machine-readable proposals
Written: `proposals/reader-model-2026-12-13.json` (Patch 1 as rm-1, plus the one disposition row) and `proposals/registry-2026-12-13.yml`. The registry file proposes: register caselaw.nationalarchives.gov.uk (institutional/T1); swissinfo.ch demoted (410 on every probe, last cited June); and a tier/class fix to institutional T1 for official government primaries currently at T2 (cisa.gov, federalreserve.gov, hawley.senate.gov, parlament.ch, en.kremlin.ru, srbija.gov.rs) and landtag.sachsen-anhalt.de (class outlet → institutional, T1). The 11-29 nature.com and computationalcomplexity items stay pending in their own file and are not re-proposed.

## Cross-week trend

| Metric | 11-08 | 11-15 | 11-22 | 11-29 | 12-13 |
|---|---|---|---|---|---|
| news top-5 share | 0.643 | 0.608 | 0.575 | 0.687 (method break) | 0.695 |
| ai-ml top-5 share | 0.517 | 0.439 | 0.46 | 0.50 | 0.536 |
| news unique 30d | 65 | 63 | 58 | 59 | 48 ↓ (outage: 6 fewer editions) |
| ai-ml unique 30d | 31 | 34 | 30 | 29 | 30 |
| science unique 30d | 5 | 5 | 5 | 7 | 8 |
| sports unique 30d | 4 | 4 | 3 | 3 | 3 (no edition) |
| T1 share | 62.9% | 63.9% | 51.7% | 45.9% | 43.7% |
| news single-source | 21.8% | 28.3% | 26.8% | 27.9% | 24.6% ↓ |
| aggregator citations / T3 | 0/0 | 0/0 | 0/0 | 0/0 | 0/0 |
| surface flags | 6 | 2 | 0 | 0 | 5 |
| via-snippet (portfolio) | 0 | 1 | 5 | 1 | 7 |
| weekend repeat rate | 0.31 | 0.59 | 0.54 | 0.13 | 0.06 ↓ |
| AI/ML vendor-only (vendor-led) | — | — | — | 17% (42%) | 31% (75%) |
| link sample (measurable) | 5/20 unmeas. | 4/20 unmeas. | 4/20 unmeas. | 20/20 | 18/20 |
| claim checks consistent | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 |

There is no 12-06 column: that review was never fired. The 30-day source numbers now carry a one-week hole, and that hole, not the writers, explains the drop in news unique domains. The Weekend repeat rate kept falling, and the News single-source rate dipped under 25% for the first time in five weeks. The editorial quality of what did run is steady.

## Open questions for human review
- **Q7 (new, 2026-12-13):** What stopped every routine from 2026-11-30 ~11:20 UTC to 2026-12-07 ~11:00 UTC? Writers, Watch and this evaluator went silent together, with no usage records, which means no session started. Was it account usage limits, a disabled environment, or a scheduler incident? Is there an alert path for "no commit on main for 24 h" so the next one is caught on day one, not day eight?
- **Q5 (new, 2026-12-13):** `dedup.py record` drops `deck` (it is not on the record's field list at `tools/dedup/dedup.py:1180`), so the front page has had no standfirsts. Add `"deck": s.get("deck")` (omitted when empty, per `test_deck.py`'s no-empty-key rule) plus a record-side test?
- **Q6 (new, 2026-12-13):** Replace the six copies of `LINK_RE` with one bracket-tolerant link parser (one level of nested `[…]` in link text)? Patch 1 is only the stopgap.
- **Q8 (new, 2026-12-13):** Builder: treat ` · ` between math operands as prose (e.g. skip the middot-count byline test when the paragraph is ≥300 chars, or contains `‖`/`|q|`). Also parse an inline `— sentence` after a short-form item's tag as its body.
- Q2 (since 2026-11-29, week 2): the `visual` branch still does not exist. Is the screenshot workflow pushed?
- Q4 (since 2026-11-29, week 2): stamp the three moot 09-13/09-20 registry items `superseded`?
- Q1 (since 2026-11-29, week 2): a conflict-of-interest rule for stories about Claude's own results (the 11-25 Science silent drop). It did not recur this week.
- Q3 (since 2026-11-15, week 4): subdomain novelty. Folded into standing items.
- Standing items: Q3, Q-egress.
