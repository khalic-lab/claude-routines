---
layout: single
title: "Weekly Pipeline Review — 2026-12-27"
date: 2026-12-27T11:38:55+01:00
categories: [evaluator]
published: true
---

# Weekly Brief Pipeline Review — 2026-12-27

_Coverage: briefs from 2026-12-21 to 2026-12-27._
_Files read: 6 news, 2 AI/ML (expect ~2), 1 science (expect ~1), 1 sports (expect ~1), 1 weekend (2026-12-26), prior review found (2026-12-20, 7 days old)._

**Headline: a complete week with sound facts, but some footers misreport what was tried.** All 11 expected editions are on main, nothing was stranded or lost, and 8/8 sampled claims hold. Four things need attention:
- **Sports missed two official pages that carried its lead.** Young Boys' own site lists the 20 December result, and FC Vaduz's site prints the league table with the goal difference that decided the "winter champion" line. Neither was tried. The registry's probe for the league itself (sfl.ch) is a dead 404 (§A).
- **Two News footers call hosts unreachable that answered.** One of those editions also waived discovery while citing a new primary, senate.gov, as its first story's anchor (§A, Patch 1).
- **AI/ML cited an X post as a story's first link**, the first aggregator citation in the trend table (§B, Patch 2).
- **No proposal has been applied since 11-29.** The backlog is five prompt patches and three registry files, plus this week's.

## Health summary

| Metric                          | Value | Target | Status |
|---------------------------------|-------|--------|--------|
| Unique domains 30d (worst stream vs its tier, source-health) | **sports 2**, science 7 (news 59, ai-ml 32, weekend 32) | ≥30 news/ai-ml · ≥10 weekly | 🔴 |
| New domains this window (portfolio, source-health) | 20 registered. 30-day: news 43, ai-ml 25, weekend 23, science 6, **sports 0/3** | ≥2–3/wk (≥10/mo) | 🟡 |
| Top-5 outlet share (worst of news/ai-ml, source-health) | news **0.663** (↓ from 0.747), ai-ml 0.528 | ≤0.50 (→0.35); weekly streams report only | 🔴 |
| Waiver rate (worst stream, source-health) | **sports 1.00**, science 0.67, news 0.33, ai-ml 0.14, weekend 0.00 | ≤50% | 🔴 |
| Discovery footer present (every brief) | 11/11 (8 met, 3 waived) | 100% | 🟢 |
| T1 share (briefs.t1_share)      | 41.2%. Weekend 76%, science 71%, ai-ml 58%, **news 11%**, **sports 0%** | ≥40% | 🟢 |
| T3 leakage count                | 1 (x.com; the footer counts it as T2) | 0 | 🟡 |
| Non-English citation % (portfolio) | ~33% (96/291 body links, host/path heuristic) | ≥10% | 🟢 |
| Link sample pass rate (measurable) | 19/20 (95%); recap 5/5 | ≥90% | 🟢 |
| Fabrication count               | 0 (`recap_unfetched` 0) | 0 | 🟢 |
| Single-source rate (portfolio)  | 18.5% (31/168). **Science 50%**, news 24.3% | <20% | 🟡 |
| Empty section instances         | 0 | <5 | 🟢 |
| Reading-surface flags (§D, surface.py) | 3 WARN, all from older editions; 0 parity, 0 overdue | 0 | 🟡 |
| Rendered-page faults (§D, visual capture) | capture unavailable | 0 | ⚪ |
| Repeat rate (worst stream, health.json) | weekend 0.05 (2 recap revisits, 0 same-stream) | judge | 🟢 |
| Direct-fetch ratio (portfolio)  | 0.99; every stream ≥0.94 | ≥0.35 | 🟢 |
| Feeds walled (briefs.feeds_walled) | 61, mostly 1–3 attempts each | 0 | 🟡 |
| Lost editions (continuity.lost_editions) | 0 | 0 | 🟢 |
| Source-lint violations (briefs.lint) | 0 quota; 2 cap (news rts.ch ×3, sports srf.ch ×3); 1 tag_missing (senate.gov) | 0 quota / 0 cap | 🟡 |
| Citations on `reach: blocked` domains without [via snippet] | 0 | 0 | 🟢 |
| Unconsumed feedback backlog (health.json) | 0 | 0 | 🟢 |
| Vendor-ONLY share (AI/ML, §M; vendor-led for trend) | vendor-only 4/21 (19%, ↓ from 47%); vendor-led 13/21 (62%) | ≤20% | 🟢 |
| Aggregator-shape failures (§M, of 5) | 0 | 0–1 | 🟢 |
| Personalization misses (§M, of 5) | 1 | 0–1 | 🟢 |
| Affiliation coverage (§N) | 4 of 53 paper bylines "not listed" (8%) | <20% | 🟢 |
| Halo audit (§N) | no skew | — | 🟢 |

## A–N: Detailed findings

### A. Source diversity & discovery

**Sports: the primaries were there.** The 12-21 edition cited two domains, srf.ch and bbc.co.uk, with T1 0/5 and srf.ch anchoring three stories. It met the letter of the two-official-pages rule: sihf.ch loaded without results, while sfl.ch and fis-ski.com failed. Its waiver is accurate this time. I fetched the obvious alternatives today, through the same proxy the writers use:

| Page | Result | What it carries |
|---|---|---|
| bscyb.ch (in the fetch list, not tried) | 200 | "Servette FC – BSC Young Boys 1:2, 20.12.2026" |
| fcvaduz.li (not registered) | 200 | Full Super League table: YB 43 points (+24), Lugano 43 (+23) |
| sfl.ch/super-league/spielplan-resultate/ (the registered probe) | **404** | nothing |
| sfl.ch home and /news/ | 200 | JavaScript shells, no results in the HTML |
| nationalleague.ch | 200 | JavaScript shell |
| fis-ski.com/en | **403** | nothing; also 403 on 12-14 and 12-21 |

So the lead could have been anchored on two official pages. The rule points writers at governing bodies whose sites do not render, while club pages do. This strengthens last week's pending sports patch (rm-1). I do not re-propose it. The registry file fixes the dead probe.

**News: two footers disagree with their own fetch logs.**
- **12-21:** the waiver lists unocha.org among domains "all … refused by the sandbox network". Feeds hit shows `unocha.org {1 fail ERR:56, 1 ok via proxy}`. The waiver also says the only new domain cited is an outlet. The first story is anchored on senate.gov, which is unregistered and a genuine primary (the Senate's own roll call). This edition should have read `met (senate.gov [new source])`. Because the tag is missing, senate.gov was never registered.
- **12-22:** Gaps calls clerk.house.gov "unreachable"; Feeds hit shows `1 ok via proxy`. The page may not have carried the vote, but that is a different statement.
- Sports made the same error with sihf.ch on 12-14, and Science with bas.ac.uk on 12-16. **Correction to last week's review:** it called that Science waiver honest and missed the bas.ac.uk mismatch. Four editions in two weeks across three streams makes this a shared-prompt problem (Patch 1).

**News T1 share is not only registry tiering.** Earlier reviews blamed the registry, which files new official sites as T2. That explains part of it: 10 of the 74 stories lead on official sources held at T2 or unregistered (senate.gov, govinfo.gov, fao.org, bs.ch, ec.europa.eu, elysee.fr, mfa.gov.cn, rechtspraak.nl, bag.admin.ch, gr.ch). Retiering them would lift the share from 11% to about 24%. The other three quarters lead on press, with RTS, Al Jazeera, SRF and RFI anchoring 33 of 74. Many of those are foreign breaking stories with no reachable primary, so the 40% target may not suit this desk (Q11).

**Science** waives less (0.67, down from 1.00) and met its quota with ISAS/JAXA and the University of Bern. Seven unique domains reflects a desk that anchors on doi.org. No patch.

### B. Aggregator leakage
One entry, `2026-12-25-ai-ml.md`, section "Industry, funding, regulation", Altman's proposal for a federal agency:
- `https://x.com/sama/status/2135841878721589325`

It is the story's first link. Gaps admits the post "was read as quoted by TechCrunch and The Decoder", so the anchor was not opened, and it carries no `[via snippet]` tag. Two causes: the AI/ML prompt has no explicit never-cite line, unlike News, Science and Sports, and the registry holds x.com as an active T2 outlet for this stream. Patch 2 and the registry file address both.

### C. Link health (claim checks)
- `linkcheck: 19/20 resolve (2xx/3xx) — window [2026-12-21, 2026-12-27], 282 links total; broken (404/410) 0, blocked 1, unreachable 0; measurable 19/20.`
- `linkcheck: recap 5/5 resolve (2xx/3xx) — Weekend "Week in headlines", always checked; broken (404/410) 0, blocked 0, unreachable 0; measurable 5/5.`

The blocked link is the GLM-5.4 model card (429, rate limiting). Claim checks: 8 checked, 8 consistent. One detail is not on the page cited for it: "a factor of four below the previous record" (Science 12-23, pristine galaxy) is absent from the NOIRLab release, and I did not open the Nature paper that is the item's first link.

**One reader-visible inconsistency.** News gives the next Ukraine truces as 31 December–2 January and 6–8 January. The Weekend says they start "from 30 December and from 5 January". The likely cause is time zones: the Christmas truce began at 22:00 Swiss time on 23 December, which is midnight on the 24th in Moscow. News gave Swiss time for the first truce and apparently Moscow dates for the next two. Neither edition says which clock it uses.

### D. Reading surface
`surface: 3 flag(s) -- 0 parity miss(es), 3 lede-fallback WARN(s), 0 overdue desk(s)`
- `FLAG WARN _posts/2026-12-12-weekend.md story st-f55ac4e061d5: no body parsed, card shows its lede`
- `FLAG WARN _posts/2026-12-15-ai-ml.md story st-65e7b41be407: no body parsed, card shows its lede`
- `FLAG WARN _posts/2026-12-15-ai-ml.md story st-6c2b806ed5d8: no body parsed, card shows its lede`

All three were explained in earlier reviews and are ageing out. No edition from this window raised a flag. No card carries a front-page deck (Q5).

**Rendered page: capture unavailable, and the cause is now known.** `ARCHITECTURE.md:163` and `tools/verify/README.md:159` describe `.github/workflows/visual-capture.yml`. The repo has no `.github` directory on main, and this clone's history shows no commit touching one. The workflow appears never to have been pushed (Q2).

**Tagging:** the beats I sampled fit. The 12-23 News edition has no importance-3 story, which the rubric does not allow. Vaud's first-ever budget rejection was the natural lead and scored 2.

### E. Coverage gap recurrence
- **Structural: Swiss federal sub-sites fetched by guessed URL.** bwl, astra, seco, bag and edoeb.admin.ch returned 404 on at least one page across four News editions, while admin.ch itself went 30 for 34. The communiqués are on admin.ch/newnsb, and the 12-26 edition found several under the offices' own `/de/newnsb/` paths. This is a URL problem, not a wall.
- **Temporary:** nature.com returned 503 on 25 of 25 Weekend attempts after working for Science on 12-23. The edition disclosed it and read abstracts through Europe PMC. That is good degraded behaviour.
- **congress.gov** failed 3 of 3 (403). AI/ML therefore cited the chip bill by snippet twice, while News read the full text at govinfo.gov on 12-22.

### F. Triangulation
Science is at 50% (7/14), above the 25% stream line. All seven are items resting on one paper or one institute release, honestly tagged. Three name no outside reaction where one would help the reader: the forest-floor map, the PROTAC mouse result and the PLACID instrument. Watch item.

### G. Tag discipline
- `[preprint]` and `[vendor PR]`: 5 of each sampled, all correct. Both `[disputed]` uses are apt.
- New candidates: metr.org (the evaluator's own report) and mediarelations.unibe.ch (the university's own release) are genuine primaries. No junk anchors.
- `[via snippet]`: 2, both congress.gov.

### I. Repetition
News and AI/ML have one same-stream repeat each. Both are ongoing stories with a new dated fact: the Somali refugee deadline and the chip bill. In the Weekend recap, `containment_mean` is **0.36**, up from 0.32 and over the provisional 0.30 line for a second week. The figure rests on two bullets, Vaud and Covid. Both restate the daily with no new fact, while the other three bullets carry later developments. `reconcile: 0 flagged, 0 resolved-by-merge, 24 editions checked.`

### K. Feed reachability
- Reach drift: 0 `(auto)` flips applied this week; 8 single-window flips pending (rechtspraak.nl, yle.fi, bluewin.ch, mfa.gov.cn, acoup.blog, artificialanalysis.ai, fda.gov, journals.plos.org). All look right.
- **swissinfo.ch has recovered:** 5 ok, 3 fail, and News cited it on 12-25. I recommend **rejecting** the demotion proposed on 12-13.
- The heaviest walls are science.org (5 fail, 1 ok), Empa and WSL (4/0 each), and the Finnish government and military sites (all 403).

### L. Output volume
No stream grew more than 25%. News rose from 1,801 to 2,172 words (+21%) with 74 stories against 64. The Weekend ran to 7,547 words and explained why, as its prompt requires.

### M. Editorial shape
- **Vendor-only fell to 4/21 (19%) without the pending patch.** Two are the prescribed short form (GPT-Ada and Google's agent security layer). The other two are full-length items on OpenAI's EIM1 incident (12-22 and 12-25). They lead with the control failure, not OpenAI's framing, and say the whole account is OpenAI's.
- **This changes my advice on last week's rm-2.** As written, it would have cut both EIM1 items to one sentence, and they were among the most useful of the week. If you apply it, add: "A lab reporting its own failure or incident is exempt; say plainly that the account is the lab's."
- Anthropic coverage was critical where warranted (the self-exemption, METR's audit). Two items lack the "written with a Claude model" disclosure that the others carry: the Opus 5.6 launch (12-22) and the maths refusals (12-25) (Q1).
- Aggregator-shape: 5 leads sampled, 0 failures. The Sports lead rests on one SRF report but adds its own framing.
- Personalization: 1 miss in 5. The 12-22 News lead on chip-equipment controls discusses the Netherlands, Japan and the EU, and never asks whether Swiss suppliers to that industry are exposed.
- The 2026-12-20 reader preference (say what a model is before what it claims) is followed in all seven model releases since. Where a card is silent, the brief says so.

### N. Affiliation element
Unlisted papers scored importance 2, 2, 1 and 1. Listed papers scored 2 or 3 in 31 of 49 cases. The unlisted sample is too small to show a bias and points to none.

## Prior proposals status
Only routine commits have reached main since 12-20, so nothing was stamped or landed.
- reader-model-2026-11-29 **rm-1** (Weekend sibling fetch) and **rm-2** (Science Gaps links): since 2026-11-29, 4 weeks, **pending**.
- reader-model-2026-12-13 **rm-1** (no brackets in link text): since 2026-12-13, 2 weeks, **pending**.
- reader-model-2026-12-20 **rm-1** (Sports club pages): 1 week, **pending**; strongly re-confirmed (§A).
- reader-model-2026-12-20 **rm-2** (AI/ML short form for lab reports): 1 week, **pending**; apply only with the exemption in §M.
- reader-model-2026-12-20 **rm-3** (learned preference): applied and verified.
- registry-2026-11-29 (nature.com to hub/T1; blog.computationalcomplexity.org): 4 weeks, **pending**.
- registry-2026-12-13 (court, parliament and agency tiers): 2 weeks, **pending**. Its swissinfo.ch demotion should be rejected (§K).
- registry-2026-12-20 (eight class/tier fixes): 1 week, **pending**.
- registry-2026-09-13 and 09-20 leftovers (europarl.europa.eu, plos.org, agu.org): moot (Q4).
- Applied by sync this week: 3 promotions (gr.ch, fda.gov, radiocentral.ch), 0 reach flips.

## Source scout (Sunday duty)
Stream picked: **sports**, with 0 new domains against a target of 3 a month, the lowest ratio again. Since supply has not been the constraint, I looked for pages that show results in plain HTML and tested the registered probes. **Fetches used: 13 of 20.** Appended 5 candidates, all `reach: proxy` (curl refused, proxy 200):
- **fcvaduz.li**: carries the full Super League table. The most useful find.
- **hclugano.ch**, **evz.ch**: National League clubs whose pages list dated recent matches.
- **scb.ch**, **fcsg.ch**: official club sites; I confirmed the page title only, not results.

The other eight fetches tested registered sites (table in §A, plus swiss-ski.ch and spenglercup.ch, both 200). The Spengler Cup site was live with current posts, which should help Monday's edition.

## Patch proposals (for human review)

### Patch 1 — Check the fetch log before calling a host unreachable or waiving discovery
**Target file:** `routines/_shared/newsroom-ethos.md`, line 27
**Section affected:** Discovery footer contract
**Issue:** Four editions in two weeks (News 12-21 and 12-22, Sports 12-14, Science 12-16) called a host unreachable that their own log shows answering. News 12-21 also waived discovery while anchoring a story on an unregistered official primary.
**Proposed change:**

> **Before:**
> ```
> The waiver is free but counted: give a real reason ("pursued X and Y, both paywalled"), not boilerplate.
> ```
>
> **After:**
> ```
> The waiver is free but counted: give a real reason ("pursued X and Y, both paywalled"), not boilerplate. Before writing Gaps or a waiver, do two checks. (1) Grep `/tmp/fetch.log` for every host you are about to call unreachable, blocked or refused: if any line for it says `"ok": true`, the host was reached, so write "reached, but the statement was not found there". (2) Grep `sources/registry.yml` for the domain of every story's first link: an unregistered official primary is a discovery, so tag it `[new source]` and write `met` once the quota is filled.
> ```

**Why this helps:** the waiver rate and the gap list are how this review decides what is walled, and wrong entries send fixes to the wrong place.
**Risk:** two extra greps per run. A 200 can still be a consent page or JavaScript shell, which the "not found there" wording covers.

### Patch 2 — AI/ML: state the never-cite rule for social posts
**Target file:** `routines/src/ai-ml.md`, line 144
**Section affected:** Constraints, deny-list
**Issue:** 12-25 anchored a story on an x.com post it had not opened. The rule exists in the shared source plan, but this prompt's own deny-list omits it, while News, Science and Sports each restate it.
**Proposed change:**

> **Before:**
> ```
> - **Deny-list — never cite (low-signal AI-spam):** aiweekly.co, aitoolsrecap.com, codersera.com, techtimes.com.
> ```
>
> **After:**
> ```
> - **Social posts and aggregators (X, Reddit, HN, Lobsters, Bluesky, Threads) → never cited, even when the post is the primary statement.** Link the person's or lab's own page if it carries the text; otherwise anchor on the outlet that quotes the post, and say in the item that it was a post.
> - **Deny-list — never cite (low-signal AI-spam):** aiweekly.co, aitoolsrecap.com, codersera.com, techtimes.com.
> ```

**Why this helps:** lab leaders often announce on X, so the case will recur, and the edition had two readable write-ups to anchor on.
**Risk:** the reader loses a direct link to the original wording, although the outlets linked usually embed it.

No other prompt patches.

## Reader-feedback → profile proposals (separate from the ≤5 prompt patches above)
No reader feedback this week.

## Machine-readable proposals
- `proposals/reader-model-2026-12-27.json`: Patch 1 as rm-1, Patch 2 as rm-2. No dispositions were owed.
- `proposals/registry-2026-12-27.yml`: register senate.gov; retire x.com; drop the dead sfl.ch probe; mark fis-ski.com and congress.gov blocked; class/tier fixes for 18 official primaries.

## Cross-week trend (if applicable)

| Metric | 11-22 | 11-29 | 12-13 | 12-20 | 12-27 |
|---|---|---|---|---|---|
| news top-5 share | 0.575 | 0.687 (method break) | 0.695 | 0.747 | 0.663 ↓ |
| ai-ml top-5 share | 0.46 | 0.50 | 0.536 | 0.529 | 0.528 |
| news unique 30d | 58 | 59 | 48 | 49 | 59 ↑ |
| science unique 30d | 5 | 7 | 8 | 6 | 7 |
| sports unique 30d | 3 | 3 | 3 | 3 | 2 ↓ |
| T1 share | 51.7% | 45.9% | 43.7% | 49.7% | 41.2% ↓ |
| news single-source | 26.8% | 27.9% | 24.6% | 25.0% | 24.3% |
| aggregator citations / T3 | 0/0 | 0/0 | 0/0 | 0/0 | 1/1 |
| surface flags | 0 | 0 | 5 | 6 | 3 |
| via-snippet (portfolio) | 5 | 1 | 7 | 4 | 2 |
| direct-fetch (portfolio) | — | — | 0.95 | 0.98 | 0.99 |
| weekend repeat rate | 0.54 | 0.13 | 0.06 | 0.11 | 0.05 (recap only) |
| AI/ML vendor-only (vendor-led) | — | 17% (42%) | 31% (75%) | 47% (67%) | 19% (62%) |
| link sample (measurable) | unmeas. | 20/20 | 18/20 | 18/20 | 19/20 |
| claim checks consistent | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 |

News diversity recovered as the winter session ended. The T1 fall comes mainly from News (27% to 11%), Science (93% to 71%) and the News desk's larger share of stories.

## Open questions for human review
- **Q11 (new, 2026-12-27):** should News have its own T1 target? With every official source correctly tiered it would sit near 24%, because much foreign breaking news has no reachable primary.
- Q9 (since 2026-12-20, week 2): could sync register government, court, central-bank and university hosts as `institutional`/T1 by default? This week needed 18 more hand fixes.
- Q10 (since 2026-12-20, week 2): could ws.parlament.ch be allowlisted for parliamentary vote data?
- Q5 (since 2026-12-13, week 3): `dedup.py record` drops `deck`, so the front page has no standfirsts.
- Q6 (since 2026-12-13, week 3): one bracket-tolerant `LINK_RE` across the six copies.
- Q7 (since 2026-12-13, week 3): what caused the 11-30 to 12-07 outage, and is there a "no commit for 24 h" alert?
- Q8 (since 2026-12-13, week 3): builder shapes behind the remaining WARNs.
- Q2 (since 2026-11-29, week 4): please push `.github/workflows/visual-capture.yml`; it is documented but not in the repo.
- Standing items: Q1, Q3, Q4, Q-egress.
