---
layout: single
title: "Weekly Pipeline Review — 2026-11-29"
date: 2026-11-29T11:46:19+01:00
categories: [evaluator]
published: true
---

# Weekly Brief Pipeline Review — 2026-11-29

_Coverage: briefs from 2026-11-23 to 2026-11-29._
_Files read: 6 news, 2 AI/ML (expect ~2), 1 science (expect ~1), 1 sports (expect ~1), 1 weekend (2026-11-28), prior review found (`_posts/2026-11-22-evaluator.md`, 7 days old)._

This is the first review after the 2026-11-27 apply pass. That pass changed the method: 61 domains were reclassified, 101 reach flips and 100 promotions were applied, and T1 share now comes from the footers. Where a number moved because of that, the trend table marks it as a **method break**, not as a regression or a recovery. It is also the first week the evaluator holds the fetch-proxy bearer, so the link sample can be measured again (20/20, after six weeks of ⚪).

## Health summary

| Metric                          | Value | Target | Status |
|---------------------------------|-------|--------|--------|
| Unique domains 30d (worst stream vs its tier, source-health) | **sports 3**, science 7 (news 59, weekend 48, ai-ml 29) | ≥30 news/ai-ml · ≥10 weekly | 🔴 |
| New domains this window (portfolio, source-health) | 8 registered as candidates this week. 30-day: news 42, weekend 38, ai-ml 22, science 2/3, **sports 0/3** | ≥2–3/wk (≥10/mo) | 🟡 |
| Top-5 outlet share (worst of news/ai-ml, source-health) | news **0.687**, ai-ml 0.50 (method break: the denominator lost 61 institutional/hub domains) | ≤0.50 (→0.35); weekly report-only | 🔴 |
| Waiver rate (worst stream, source-health) | **sports 1.00** (science 0.50, news 0.33, ai-ml 0.22, weekend 0.20) | ≤50% | 🔴 |
| Discovery footer present (every brief) | 11/11 (5 met, 6 waived) | 100% | 🟢 |
| T1 share (briefs.t1_share)      | 45.9%. Science 92%, ai-ml 70%, weekend 51%, **news 26%**, **sports 0%** | ≥40% | 🟢 |
| T3 leakage count                | 0 | 0 | 🟢 |
| Non-English citation % (portfolio) | ~34% (64/187 body links, host/path heuristic) | ≥10% | 🟢 |
| Link sample pass rate (measurable) | 20/20; recap 5/5. Broken 0, blocked 0, unreachable 0 | ≥90% | 🟢 |
| Fabrication count               | 0 (the one suspect claim, in the Science Gaps line, checks out: see §C) | 0 | 🟢 |
| Single-source rate (portfolio)  | 12.2% (18/148). **news 27.9%** (17/61) | <20% (<25%/stream) | 🟡 |
| Empty section instances         | 0 | <5 | 🟢 |
| Reading-surface flags (§D, surface.py) | 0 | 0 | 🟢 |
| Rendered-page faults (§D, visual capture) | capture unavailable (no `visual` branch on origin) | 0 | ⚪ |
| Repeat rate (worst stream, health.json) | weekend 0.13 (5/39, 0 same-stream); all others 0.0 | judge | 🟢 |
| Direct-fetch ratio (portfolio)  | 0.99 (147/148); every stream ≥0.98 | ≥0.35 | 🟢 |
| Feeds walled (briefs.feeds_walled) | 24, most with 1–4 attempts; heaviest: techcrunch.com 13/6, consilium.europa.eu 11/1, lean-lang.org 7/1 | 0 | 🟡 |
| Lost editions (continuity.lost_editions) | 0 | 0 | 🟢 |
| Source-lint violations (briefs.lint) | 0 quota. 3 cap (sports ×2, pre-patch; weekend nature.com ×7, a registry-class artefact). 1 institutional bar, 1 tag_missing | 0 quota / 0 cap | 🟡 |
| Citations on `reach: blocked` domains without [via snippet] | 0 (the registry has no `blocked` entries) | 0 | 🟢 |
| Unconsumed feedback backlog (health.json) | 0 | 0 | 🟢 |
| Vendor-ONLY share (AI/ML, §M; vendor-led for trend) | vendor-only 2/12 (17%); vendor-led 5/12 (42%) | ≤20% | 🟢 |
| Aggregator-shape failures (§M, of 5) | 0 | 0–1 | 🟢 |
| Personalization misses (§M, of 5) | 0 | 0–1 | 🟢 |
| Affiliation coverage (§N) | ~8 of ~53 paper bylines "not listed" (~15%) | <20% | 🟢 |
| Halo audit (§N) | no prestige skew (not-listed papers: 4/6 at importance 2; affiliated: 12/24 at 2) | — | 🟢 |

**Continuity:** the prior review is 7 days old. `off_main.commits_not_on_main` is empty and `remote_branches` is empty. The fire-start pull printed "(forced update)", and `shallow_skipped` is 7. That is the expected signature of the shallow clone, not stranding. Every expected edition in the window is present on HEAD, so nothing suggests a rewrite.

## A–N: Detailed findings

### A. Source diversity & discovery
- **sports (worst stream): 3 unique domains, 0 new, waiver rate 1.00, T1 0%.** The only edition (11-23) cites autosport.com, srf.ch and bbc.co.uk and nothing else. Its waiver says "probed the feed list but found no new primary … official sites were JS shells or paywalled". Its `Feeds hit` line shows exactly one official host (diamondleague.com, 1 ok via proxy). No league or federation page was fetched (no sfl.ch, sihf.ch, fis-ski.com or fia.com), so this is a **non-attempt** under the §A rule. The waiver's "JS shells" claim has no matching fetch. This edition predates the 11-27 patch, which requires two official fetches every run and makes a waiver name what was tried. So 11-30 is the first real test of that patch. I am not re-proposing it.
- **science: 7 unique, 2/3 new, waiver 0.50.** The 11-25 waiver is honest. It tried the dormant ETH and PSI newsrooms, both of which failed (`ethz.ch` 3 fail / 1 ok, `psi.ch` 4/0), and anchored one new primary (aanda.org), one short of the quota of two. Top-5 share 1.00 is report-only at this tier.
- **news: 59 unique, 42 new, waiver 0.33, but top-5 outlet share 0.687 (was 0.575).** The rise is the method break. Once admin.ch, the UN and the EU institutions left the `outlet` class, the outlet denominator is mostly SRF, Le Temps, DW, Al Jazeera and Le Monde. The four News waivers (11-23 to 11-26) all name the primaries tried and why they failed (president.gov.ua, vm.ee, mid.ru, eur-lex, ustr.gov, weko.admin.ch), so they are honest. Two News editions met discovery after the 11-27 patch: esteri.it (Italy's foreign ministry) and osce.org.
- **ai-ml: 29 unique (one under the bar of 30), top-5 0.50 (at the bar).** It met discovery twice, both with state primaries: doj.state.or.us and governor.ny.gov. Thanksgiving week left few lab posts, which accounts for the narrow domain count.
- **Primary-only test of the five "met" claims:** esteri.it, osce.org, doj.state.or.us, governor.ny.gov, ahmath.org and mathematik.de are all institutional publishers of their own statements, so all pass.
- **Tier distribution:** News is at 26% T1 and sports at 0%. For sports this is a sourcing fact, not a tiering artefact: every citation is a T2 outlet. News's low share is mostly real (outlet reports standing in for unreachable government primaries; see §E). One registry artefact depresses the Weekend share: nature.com is `class: outlet, tier: T2`, so 7 primary Nature papers counted as T2 and tripped the outlet cap (registry proposal below).

### C. Link health and claim checks
```
linkcheck: 20/20 resolve (2xx/3xx) — window [2026-11-23, 2026-11-29], 181 links total; broken (404/410) 0, blocked 0, unreachable 0; measurable 20/20.
linkcheck: recap 5/5 resolve (2xx/3xx) — Weekend "Week in headlines", always checked; broken (404/410) 0, blocked 0, unreachable 0; measurable 5/5.
```
Per stream: news 6/6, ai-ml 5/5, science 3/3, weekend 5/5 plus 5/5 recap, sports 1/1. 18 of the 20 resolved only through the proxy (`200p`), which shows how much the bearer matters. `recap_unfetched` = 0.

**Claim checks: 8 checked, 8 consistent.** They were the ESA Euclid quasar figures, the NY AI-toy ban, the Oregon DOJ Grok suit, the OSCE 2027 budget, the esteri.it Kuwait drone release, the AHM statement, Tao's Polymath post, and the claim below.

**The one claim that needed a real check:** the 11-25 Science **Gaps** line states that the Lean FRO and the Mathlib Initiative certified the 17-million-line Lean proof of the Riemann Hypothesis on 21 November. It says the story "was researched and verified from those primary statements but could not be published in this edition for reasons outside the brief's editorial control". It cites nothing. Then the 11-28 Weekend said "neither lean-lang.org's blog nor a web search turned up that statement, so it is not stated as fact". **The claim is true.** mathlib-initiative.org's front page says it "fully endorses the Lean and Mathlib communities' verification of Levent Alpöge's proof of the Riemann Hypothesis". It links a joint statement at `leanprover-community.github.io/blog/posts/riemann-hypothesis/`, dated 2026-11-21 13:55. The 11-25 Science `Feeds hit` line shows it fetched both hosts. So there is no fabrication, but there are two failures:
1. **Science** put an uncited factual claim, the most important fact of the week in its field, into a footer line that readers do not see as sourced. It also gave an opaque reason for withholding the story (Patch 2, and Q1).
2. **Weekend** hedged a true, primary-sourced fact as unconfirmed. Its sibling's `Feeds hit` line named the two hosts to try, and it did not re-fetch them (Patch 1). The Weekend's handling was otherwise careful: it disclosed authorship by Claude and stated the claim as unconfirmed rather than repeating it. But on the week's lead story, the reader got doubt where a primary confirmation was available.

### D. Section vitality + reading surface
`surface: 0 flag(s) -- 0 parity miss(es), 0 lede-fallback WARN(s), 0 overdue desk(s)`. There were no empty sections. **Rendered page: capture unavailable.** `git fetch origin visual` returns "couldn't find remote ref visual". The 11-28 commit added the capture script and says "workflow file follows", so the job has not run yet. This is not a site fault.

**Homepage tagging spot-check (5 stories):** 4 consistent. 1 is a rubric miss. The current feed's top card is "Blocher calls SVP ticket an accident" at **importance 3**, the edition's lead. It is a former Federal Councillor's remark on his own YouTube programme ahead of the 9 December election. In the same feed, "COP31 ends with no final decision" and "North Korea expels Swiss envoy" are at 2. Commentary that moves no vote, figure or rule is a 2 under newsroom-ethos. It is a single instance, so I note it here and make no patch.

### E. Coverage gap recurrence
- **Government and international primaries unreachable (6/6 News editions, fourth week):** president.gov.ua, vm.ee, mid.ru, UN Women, UNODC, eur-lex (bot check), ustr.gov, weko.admin.ch, consilium.europa.eu, centcom.mil, electionresults.govt.nz, scc-csc.ca, wfp.org and fao.org. Note that many of the "walled" entries are **404s through the proxy**, not refusals: unodc 2×404, unwomen 2×404, ustr.gov 2×404, wfp/fao 404, scc-csc 404. That looks like guessed URLs as much as egress. It is still structural and still carried (Standing items).
- **Paywalled Le Temps / Le Monde past the opening paragraph:** 4 editions. The writers disclose it every time, and it is the reason for several single-source tags.
- **arXiv RSS empty:** both AI/ML editions. The new `arxiv_window.py` sweep covered it, and the Weekend's Thanksgiving four-day window is disclosed. This is now handled, not a gap.
- **TechCrunch article pages failing (AI/ML, 13 fail / 6 ok):** the 11-24 edition dropped three stories over it, including the $7.5B Decart deal. 4 of the failures are HTTP 404 through the proxy, which suggests guessed URLs as well as the wall.

### F. Triangulation rate
News is at 27.9% (17/61), the third week over 25%. Per edition: 5, 3, 0, 5, 4, 1. The last two are after the 11-27 anchor-only cap patch, and 11-28 is the best edition of the run. The causes the writers name are unreachable primaries (KCNA, junta statements, Israeli coalition text) and paywalls, not the old cap misreading. That is honest single-sourcing with Gaps disclosure, so I make no new patch. I will watch whether the post-patch editions stay low next week.

### G. Tag discipline
- `[preprint]`: 5 sampled across ai-ml and weekend, all arXiv/ECCC and correct. Nature journal papers are correctly untagged.
- `[vendor PR]`: 5 sampled (OpenAI perplexity, Claude Ship, DeepMind quantum, Inkling 2 Mini, GLM-5.4), all correct. The Nvidia reinstatement release is untagged. It is corporate-governance news with independent coverage (Ars Technica, CNBC), which is acceptable.
- `[disputed]`: weekend 4 (the VP ≠ VNP, ω, FFT and RH claims) and news 4, all appropriate.
- `[new source]` spot-check, 2 of this week's 8 new candidates: osce.org (the OSCE secretariat's own release, genuine) and ahmath.org (the association's own statement, genuine). focustaiwan.tw, CNA's English wire, is an outlet registration and correctly did not count toward discovery.
- **tag_missing:** blog.computationalcomplexity.org was cited untagged in the 11-28 Weekend and is not in the registry (registry proposal below).
- `[via snippet]`: 1 (news 11-27, the Council's ECB nomination from its RSS summary). It is falling, as expected.

### K. Feed reachability
**Reach drift:** 0 applied this week, 0 single-window flips pending. The 11-27 pass applied 101 flips by hand, so there is nothing left to compute. Of the 24 walled feeds, two are worth action:
- **consilium.europa.eu (11 fail / 1 ok):** 5×403 and 4×ERR:56 on 11-27. It cost the ECB-nomination and summit primaries. This is a real wall, not a URL problem. Its RSS summary worked, so the `[via snippet]` route is the right fallback, and the writers already use it.
- **lean-lang.org (7/1) and leanprover-community.github.io (3/1):** the Lean community's blog lives on the second host, not the first. That is the root of the §C Weekend miss.
Writer-side curl versus proxy: only srf.ch, letemps.ch, aljazeera.com, anthropic.com, microsoft.com, ecb.europa.eu and export.arxiv.org succeed by curl. Everything else needs the proxy. That is unchanged and expected.

### L. Output volume
Every stream is shorter than last week: weekend 7,423 words (was 8,078), science 3,041 (3,231), ai-ml 2,695 (2,914), news 1,710 (1,666, +3%), sports 844 (889). One cost outlier: **Science averaged 207 calls for 12 citations**. OpenAlex alone took 58 calls (29 failed, 3×404, 26 ok). The 11-27 batching patch (one OpenAlex call per edition, no retry) landed after this edition, so 12-02 is its first test.

### M. Editorial shape
- **Vendor share (AI/ML):** there were 12 non-paper items. 5 are vendor-led (OpenAI, Claude Ship, DeepMind, Inkling 2 Mini, Nvidia), down from 50%. 2 are vendor-only: OpenAI's perplexity post and Claude Ship. Both carry full explanation paragraphs, which the 11-27 rule now limits to one sentence. Both are 11-24 editions, before that rule landed. The 11-27 edition had no vendor items at all (Thanksgiving). GLM-5.4 led with Simon Willison quoting Z.ai, because z.ai was a JS shell. The new rule says to link the vendor first anyway. That is a pre-patch miss, not a finding.
- **Aggregator shape:** 0 of 5 failed. The five sampled leads were OSCE, NY toy ban, Euclid, Polymath and the USTR §301 tariff. The USTR lead rests on a law-firm summary because ustr.gov 404'd, and says so.
- **Personalization:** 0 of 5 missed. The USTR §301 rate for Switzerland, the Federal Council's pregnancy-cost change, the OSCE under the Swiss chair and the Skyguard/Oerlikon link in the Kuwait strike are all natural CH angles. The Grok suit carries no forced CH angle, which is correct.

## Prior proposals status
- **Applied in the 11-27 pass and verified against the target files:** reader-model 11-22 rm-1/rm-2 (`tools/arxiv_window.py`, called at `routines/src/weekend.md:106` and `routines/src/ai-ml.md:46`), rm-3 (the vendor-check rule at `routines/src/ai-ml.md:142`), 11-15 rm-1 (anchor-only cap at `routines/_shared/feed-first-source-order.md:10`), 11-15 rm-2 (`routines/src/sports.md:49`), 11-08 rm-1 (sihf.ch, `routines/src/sports.md:79`), and 10-18 rm-1 in its modified form (one batched OpenAlex call, `routines/_shared/affiliations.md:16`). The 11-27 rm-1..3 reader-profile lines are present. Every registry file from 07-12 to 11-22 is stamped. `assemble.py check` is OK on all five generated prompts.
- **Still pending, all minor:** registry-2026-09-13 europarl.europa.eu (11 weeks) and registry-2026-09-20 plos.org and agu.org (10 weeks). All three are already registry candidates, so these are moot; a `disposition: superseded` stamp would retire them.
- 07-12 rm-4 and 07-19 rm-2 are marked superseded (2026-11-27), so they are decided.

## Source scout (Sunday duty)
- **Stream picked: sports.** It has 0 of 3 new domains (ratio 0), against science 0.67, ai-ml 2.2, news 4.2 and weekend 12.7.
- As last week, the bench is not the constraint. Preflight already offers sports 39+ rotating candidates. The 11-23 writer fetched none of them, and the patch that compels two official fetches has now landed. So I kept the hunt small and aimed it at Swiss federations and organisers that the registry lacks. I grepped each domain first; spenglercup.ch was already registered and was dropped.
- **Appended to `sources/candidates.jsonl`, all `"reach": "proxy"` (curl ERR:56, proxy 200):** swiss-cycling.ch (Swiss Cycling federation, for the "rest" desk), handball.ch (Swiss Handball federation), and lauberhorn.ch (the Wengen World Cup organiser, for the January ⛷️ desk).
- **Fetches used: 4 of 20.** The ~16 claim-check fetches in §C are counted separately.

## Patch proposals (for human review)

### Patch 1 — The Weekend re-fetches a sibling's hosts before calling its fact unconfirmed
**Target file:** `routines/src/weekend.md`, line 84 (then `python3 routines/assemble.py`)
**Section affected:** step 8, Sibling-brief consultation
**Issue:** The 11-25 Science edition reported the Lean/Mathlib certification of the RH proof. Its `Feeds hit` line names leanprover-community.github.io and mathlib-initiative.org. The Weekend tried lean-lang.org (525) and a web search, then told readers the fact was unconfirmed. It is confirmed by a joint statement dated 21 November.
**Proposed change:**

> **Before:**
> ```
> If any sibling brief covered the same story with multiple independent sources, do NOT tag it `[single-source]` here.
> ```
>
> **After:**
> ```
> If any sibling brief covered the same story with multiple independent sources, do NOT tag it `[single-source]` here. Before you write that a sibling's fact "could not be confirmed", fetch the hosts listed for it in that sibling's `Feeds hit` line (and any URL it cites) with `python3 tools/fetch.py`; only if those fail too, say which you tried in Gaps.
> ```

**Why this helps:** The sibling's fetch log is a ready-made list of where the primary lives, and it costs 1–3 fetches.
**Risk:** A few extra calls per run. A sibling's host list can include its failed fetches too, so the writer still has to read what comes back.

### Patch 2 — A Gaps line does not carry uncited facts
**Target file:** `routines/src/science.md`, line 138 (then `python3 routines/assemble.py`)
**Section affected:** Coverage footer template
**Issue:** The 11-25 Gaps line asserted the week's biggest field development ("certification … on 21 November") with no link, and gave the reason for withholding it as "reasons outside the brief's editorial control". Readers cannot check either. The Weekend then contradicted it.
**Proposed change:**

> **Before:**
> ```
> - Gaps: things you tried to find but couldn't.
> ```
>
> **After:**
> ```
> - Gaps: things you tried to find but couldn't. Never state a news fact here that the body does not cite: if you verified a story but are leaving it out, give its primary URL and the concrete reason (out of window, already covered on <date>, could not be read in full), so a sibling edition can pick it up.
> ```

**Why this helps:** It keeps every factual claim sourced, and it turns a withheld story into a handoff the Weekend can use.
**Risk:** If the real reason is a tool or policy refusal the writer cannot describe, the line may get vaguer, not clearer (see Q1). The rule applies to one writer only; if it recurs elsewhere, move it to a shared partial.

## Reader-feedback → profile proposals
No new reader feedback this week: `feedback.by_stream` is empty and `notify_count` is 0. One reasoned event is still open in `feedback.reasoned`:
- `2820a610…` (st-e0cc4bc86ef7, ai-ml 2026-10-20, "Reflection's Beam weights go open", huggingface.co), 👎, carried, prior deferred: *"some info about Beam would have been useful"*. **Deferred again.** It is a preference (more explanation of a newly named model), not a correction of an error in the text. It is still the only signal of its kind, below the 2-distinct-stories bar. No existing Learned-preferences line covers it.

No reader-profile or source-weights change is proposed. **Reader brief-proposals:** there are no `proposals/*.jsonl` records.

## Machine-readable proposals
- `proposals/reader-model-2026-11-29.json`: rm-1 = Patch 1 and rm-2 = Patch 2, both `applied: false`, plus the one disposition row (2820a610, deferred).
- `proposals/registry-2026-11-29.yml`: nature.com class and tier fix (`outlet/T2` → `hub/T1`; the risk is noted in the file) and the blog.computationalcomplexity.org registration (`outlet`, T2, candidate). Both are `applied: false`.

## Cross-week trend
| Metric | 11-01 | 11-08 | 11-15 | 11-22 | 11-29 |
|---|---|---|---|---|---|
| news top-5 share | 0.653 | 0.643 | 0.608 | 0.575 | 0.687 (method break) |
| ai-ml top-5 share | 0.548 | 0.517 | 0.439 | 0.46 | 0.50 |
| news unique 30d | 58 | 65 | 63 | 58 | 59 |
| ai-ml unique 30d | 33 | 31 | 34 | 30 | 29 |
| science unique 30d | 7 | 5 | 5 | 5 | 7 ↑ |
| sports unique 30d | 4 | 4 | 4 | 3 | **3** (worst) |
| sports waiver rate | — | — | 0.50 | 0.75 | **1.00** |
| T1 share | — | 62.9% | 63.9% | 51.7% | 45.9% (method break: footer-computed tiers) |
| news single-source | — | 21.8% | 28.3% | 26.8% | 27.9% (post-patch editions 4, 1) |
| aggregator citations | 0 | 0 | 0 | 0 | 0 |
| T3 leakage | 0 | 0 | 0 | 0 | 0 |
| surface flags | 6 | 6 | 2 | 0 | 0 |
| via-snippet (portfolio) | 1 | 0 | 1 | 5 | 1 |
| weekend repeat rate | — | 0.31 | 0.59 | 0.54 | **0.13** ↓ |
| AI/ML vendor-led share | — | ~17% | 50% | 50% | 42% (vendor-only 17%) |
| link sample | 3/20 unmeas. | 5/20 unmeas. | 4/20 unmeas. | 4/20 unmeas. | **20/20 measurable** |
| claim checks consistent | 8/8 | 8/8 | 8/8 | 8/8 | 8/8 |

The 11-27 pass shows up at once wherever it touched a measurement. The link sample is measurable for the first time since October. The Weekend repeat rate fell from 0.54 to 0.13, and the arXiv window tool is the likely cause. The pending-proposal backlog fell from eleven unstamped files to three moot items. The weak points have not moved. Sports is the worst stream on every source metric. The News primary-source wall has lasted four weeks. And the week's biggest science story reached readers only as a hedge, because two editions did not hand facts to each other. Most of the patches that address these landed on 11-27, so next week is their first real test.

## Open questions for human review
- **Q1 (new, 2026-11-29):** Why did the 11-25 Science edition withhold the Lean/Mathlib RH certification "for reasons outside the brief's editorial control"? If a tool or policy refusal stopped it (the brief is written by Claude about Claude's co-authored result), the writers need a stated rule for conflict-of-interest stories: publish with disclosure, as the Weekend did, or hand off. A silent drop is not one.
- **Q2 (new, 2026-11-29):** The `visual` branch does not exist yet. Is the screenshot workflow file still to be pushed (commit c686250 says "workflow file follows")?
- **Q3 (since 2026-11-15, week 3):** Subdomain novelty. Does a new subdomain of a registered institution count as discovery? It did not recur this week.
- **Q4 (new, 2026-11-29):** Retire the three moot items in registry-2026-09-13 and -09-20 with a `superseded` stamp? All three domains are already candidates.
- Standing items: Q-egress (government primaries behind the Worker's egress wall, since 2026-11-08). New this week: about a third of those failures are 404s through the proxy, which points to URL guessing as much as the wall.
