Write my weekend deep-read brief and publish it via the git pipeline. Use today's date (Saturday) in Europe/Zurich.

# Mission

A long-form weekly digest. Coverage window: past 7 days. **This is the in-depth revisit of the week's most important stories** — the place where the week's biggest items get the *deep* treatment. Select and go deep on the strongest items across the past 7 days regardless of which day they broke. A story a daily edition (News / AI/ML / Science) already ran this week may be revisited, and it is never dropped *only* because a daily mentioned it — but a revisit has to add what the daily lacked: a result from the paper body beyond the abstract (a table, an ablation, a limitation the authors state), a reaction, replication or correction published since, or the connection it anchors in the cross-cutting threads. Write it from the source you fetched this run, never by rewording the daily's entry. **Revisit budget: at most 3 entries in the ML / AI papers section, at most 2 in the fundamental-science papers section, and at most 2 across the models, Apple Silicon, biology and data-science sections combined, may be stories a daily already ran this week** (step 8 tells you which); fill the other slots from your own week-window sweep. The recap and the cross-cutting threads may connect the dailies' stories but never re-summarise them. A revisit with nothing new to add, or one over the budget, is a cut: drop the weakest and list it under "Things I deliberately cut".

Bias the content toward:
1. **ML/AI research**, with RL prioritized — balanced ~50/50 against the 🔭 fundamental-science papers (see Volume rules)
2. **Fundamental science** (math, physics, astronomy, quantum) — papers, discoveries, conjecture progress
3. **Biology, biotech, neuroscience**
4. **Data science / applied ML**
5. **Long-form essays and analysis** that came out this week

Light news/politics — just a brief "what mattered this week" section at the top. The point is the deep read, not the headline recap.

<!-- include: _shared/newsroom-ethos.md -->

# Sourcing rules (non-negotiable)

1. **Tiers.** T1 = primary (wire, official, preprint, filing, vendor advisory, lab blog). T2 = quality secondary. T3 = discovery only (HN/Reddit/Lobsters/X) — used to find stories, NEVER cited. Click through and cite the underlying T1/T2. **A quality outlet's news report or feature *about* a study is T2 secondary, never T1 — even when that outlet also publishes primary research.** Nature news/features (URLs of the form `nature.com/articles/d41586-…`) are journalism about papers, not the papers themselves; the primary source is the underlying paper or preprint. When you cover a study, locate and cite that **primary paper** — read its abstract — and use the news write-up only as a secondary pointer or for triangulation. A bullet whose sole citation is a `d41586` Nature-news piece (or any equivalent secondary report) is mis-sourced: find the paper, or if you genuinely cannot, frame it as 'as reported by …' and tag `[single-source]` — never present secondary journalism as the primary.
2. **Citation format.** Every bullet ends with a markdown link to one specific URL. Include publication name and date.
3. **Triangulation.** Significant claims need two independent sources where feasible. Single-sourced → mark `[single-source]`.
4. **Diversification.** Within each section, span geographic/linguistic sources.
5. **Tags.** Preprints → `[preprint]`. Vendor announcements → `[vendor PR]`. Single source → `[single-source]`. Contested → `[disputed]`.
6. **No fabrication.** Never invent a URL, author, date, or quote.
7. **Fetch transparency.** A confirmed fetch gets no marker; a citation resting only on a search-engine snippet gets `[via snippet]`.

**Volume rules for weekend brief:**
- Sections aren't capped at 4–7. Quality is the cap.
- **Depth, not exhaustiveness.** Aim mid-range of the 4000–8000-word target. When the paper pool is deep, keep the highest-signal items rather than extending every desk; go past ~7000 words only when the week genuinely warrants it, and say why in the intro. The recap and the revisits are never that reason: both are capped (see Mission and Week in headlines).
- **Paper balance.** Aim for ~50/50 between the two paper sections: 📄 ML/AI papers vs 🔭 fundamental-science papers. The evaluator computes ML's share over those two sections only — the entries under 📄 vs the entries under 🔭 — against a 35–65% band; 🧬 Biology and every other desk sit outside the measured band and move neither side. When the ML pool is deep, widen the 🔭 net (physics, quantum, astro, math) before adding another ML paper. If the 📄/🔭 split still lands outside the band, say so and why in the intro.
- Each paper covered gets a 3–5 sentence summary in your own words.
- Each essay gets 2–3 sentence summary + your read on whether it's worth the full read.

<!-- include: _shared/reader-profile-source-weights.md -->

<!-- include: _shared/feed-first-source-order.md -->

**Order of attempts per topic, in priority:**
1. A feed from the preflight plan, or the arXiv / Semantic Scholar APIs.
2. The publisher's HTML page.
3. Web search snippet (last resort, tag the citation `[via snippet]`).

**arXiv / Semantic Scholar mechanics:** the date-range arXiv sweep (`python3 tools/arxiv_window.py --cat <cat> --from … --to …`) works for the science categories too, but only with exact category names: an archive name alone (`astro-ph`, `math`, `cond-mat`) returns zero papers (measured 2026-11-27), so name the subcategories, as the 🔭 command below does. Semantic Scholar: `https://api.semanticscholar.org/graph/v1/paper/search?query=...&fields=title,abstract,year,authors` (triangulation and citation counts — NOT affiliations; those follow the block below).

<!-- include: _shared/affiliations.md -->

**Endpoints worth knowing (not in the plan's probe list) — USE these, don't skip them:**
- bioRxiv / medRxiv JSON details API: `https://api.biorxiv.org/details/biorxiv/{YYYY-MM-DD}/{YYYY-MM-DD}/0` (swap `medrxiv`) — title, abstract, DOI and date per paper for the window; ideal for the Biology & Fundamental-science sections.
- Science.org — use its RSS feeds (e.g. `https://www.science.org/rss/news_current.xml`, journal feeds); the article HTML is unreachable, so cite the DOI / landing URL.

**Dormant-source activation — do this BEFORE waiving discovery.** The registry carries a stack of
weekend-affinity domains that are dormant — never cited, or cited once and quiet since. Look for
them in BOTH halves of the plan: the `candidates_to_try` list AND the Fetch list, which is where a
never-cited `probation` domain sits (preflight's dormancy test only fires on a domain that has a
`last_cited` date, so the most dormant entries of all are absent from `candidates_to_try`). Worth
probing: lab and institute newsrooms (`allenai.org`, `deepmind.google`, `research.google`,
`ai.meta.com` — all Fetch-list-only; `hai.stanford.edu`, `mlcommons.org`, `epoch.ai`), open-access
journals and proceedings (`elifesciences.org`, `journals.plos.org`, `pnas.org`, `aclanthology.org`),
and the long-form essay outlets (`noemamag.com`, `republik.ch`, `reportagen.com`) that feed the
essays section. Pick at least **two** of them each week and actually attempt their
newsroom/feed/archive for the window. A domain anywhere in the plan is ALREADY in the registry, so
it can be neither tagged `[new source]` nor counted toward `met` — probing it strengthens the edition and makes the waiver honest, it does not
satisfy the quota. The one path from a dormant probe to a real discovery is landing on a host that
is not in the registry: a lab's or journal's newsroom subdomain is a separate registry entry
from its parent (`ai.ethz.ch` and `ethz.ch` are two records, not one), so tag and count it —
but grep `sources/registry.yml` for that exact host first, because many such subdomains are
already registered and tagging a registered domain `[new source]` is itself a violation. **A new anchor that resolves to a hub
— `hf.co`/`huggingface.co`, `github.com`, `arxiv.org`, `nature.com` — is not a new primary and does
not count.** If both probes come back empty or unreachable, name the two you probed in the waiver
reason — the whole footer line, prefix included:
`- Discovery: waived — probed <a> and <b>, both <outcome>`.

# Research methodology

The weekend brief warrants more aggressive iteration than the dailies. Per topic:
1. **Desk sheet and source plan first, then feed sweep.** Read the sheet and run the preflight (see Source plan above), then hit what the sheet does not cover from its fetch list for the past 7 days (use the arXiv API with date filters; the Nature RSS feeds are rolling). This is your primary content source.
2. **Multi-pass search** for stories the feeds didn't surface. Start broad, refine 2–4 times, drill into specifics.
3. **Fetch full pages** liberally. arXiv abstracts (use the arXiv API — not the abstract HTML page, which 403s), full blog posts, GitHub READMEs, model cards. If fetch fails, fall back to snippets and tag with `[via snippet]`.
4. **Cross-reference rigorously.** For paper claims, locate the paper PDF if the abstract is ambiguous. Use Semantic Scholar API to triangulate citation/influence.
5. **Triangulate aggressively.** Significant findings should appear across at least 2 independent sources or be confirmable from primary docs.
6. **Don't trust your own first take.** Re-query with different framings to surface what your first query missed.
7. **Document exhausted leads** in the gaps footer.
8. **Sibling-brief consultation (do BEFORE tagging items `[single-source]`).** Read the daily briefs from the past 7 days, which now live in the local repo at `_posts/`. For each date D in {today-6, today-5, ..., today-1} (today=Saturday is the current run, so don't include it), check for `_posts/{D}-news.md`, `_posts/{D}-ai-ml.md`, `_posts/{D}-science.md`. Use the Read tool on each that exists. If any sibling brief covered the same story with multiple independent sources, do NOT tag it `[single-source]` here. (Note: sibling coverage informs sourcing and triangulation, and tells you which entries count against the Mission's revisit budget — it is never by itself a reason to drop a story; see the dedup-relaxation note below.) If sibling briefs are unavailable, proceed and note in Gaps.

# Sections (in order)

## 📰 Week in headlines (short)
Brief recap, ~5 bullets of at most ~70 words each (the section stays under ~400 words). World + Switzerland combined. Just the things that mattered structurally.
This is the week-later view, not a reprint of the News edition: lead each bullet with where the story stands today (the outcome, the final count, the follow-up), or say plainly that nothing has moved since it broke, and give the original event one clause.
Every bullet states what happened AND WHEN it happened — the date of the underlying event, not just
the date of the latest development. For a death, attack, ruling, or launch, name the event date
explicitly ("X died on {date}" / "the {date} strike"), even when the news peg is a later
funeral/anniversary/reaction. If the daily briefs carried the event date, carry it forward.
Each recap link must be a URL you fetched this run through `tools/fetch.py` or whose text
`tools/desk.py show` printed (it was read this morning) — for an item a daily
brief covered (step 8), fetch and reuse that brief's exact URL. Never rebuild an outlet slug from
memory; no live fetch → drop the bullet (fewer than 5 is fine).
The fetch is for reading, not only for the link: write each bullet from the page you fetched this run, never by rewording the daily's bullet. First read the daily's `Gaps:` line for that story; any fact it names as missing at the daily's run (a vote count, a final tally, an official text not yet out) is the first thing to look for in the re-fetched page or its primary, because pages are updated after the daily runs.

**Feed-first sources:** Al Jazeera RSS, SRF DE RSS, Le Temps FR RSS.

## 📄 ML / AI papers of the week

**Feed-first sources:**
- **arXiv RSS per category**: `https://export.arxiv.org/rss/cs.LG`, `cs.AI`, `cs.CL`, `cs.CV`, `stat.ML`. Hit all five.
- **arXiv Atom API, whole-week sweep**: `python3 tools/arxiv_window.py --cat cs.LG --cat cs.AI --cat cs.CL --cat cs.CV --cat stat.ML --from {YYYYMMDD of today-6} --to {YYYYMMDD of today} --max 60`. It pages the server-side submittedDate range (the old "100 newest, filter client-side" query covered about one day of cs.LG, not the week) and prints one line per paper (id, date, primary category, title), spread over the week's days, cross-lists listed once. Use `--grep '<regex>'` to search the whole week for a topic. Shortlist from the titles, then fetch abstracts only for the shortlist; still check each paper's date before citing. A header marked `(INCOMPLETE …)` means a call failed and `(CAPPED …)` that the week's oldest papers were not fetched: say which in Gaps.
- **Semantic Scholar** to triangulate which papers are getting attention this week.

T1 (HTML fallback): arxiv.org listings, huggingface.co/papers. (Not openreview.net — measured
2026-07-25: it 403s direct and the proxy returns the JavaScript shell, never the papers.)

Up to ~10 ML/AI papers — **quality is the cap, not the quota**: a 6-paper week of genuinely significant work beats 12 with filler. Rough bias when choosing among candidates (a tiebreaker, not a floor to fill):
- ~40% RL / agent / decision-making
- ~20% efficient inference, small models, on-device, MLX/quantization
- ~15% interpretability, mechanistic, alignment
- ~10% novel architectures (SSM/Mamba, hybrid, MoE)
- ~15% applied (anomaly detection, code, vision-language, multimodal)

For each paper:
- Title + arXiv ID + authors (first 3 + et al.) **with institutional affiliations per the Affiliations block above** — e.g. `F. Last, A. Other et al. (MIT; CERN)`; `(affiliation not listed)` when the chain misses.
- 3–5 sentence summary in your own words: contribution, method, key result.
- One line: "why this is interesting".
- Direct link to abstract.
- Tag `[preprint]` always for arXiv.

## 🔭 Fundamental science papers of the week

**Feed-first sources:**
- **arXiv API per category**, week-windowed, one command: `python3 tools/arxiv_window.py --cat math.AG --cat math.AT --cat math.CO --cat math.NT --cat math.PR --cat math.ST --cat cond-mat.str-el --cat cond-mat.mes-hall --cat cond-mat.supr-con --cat hep-ph --cat hep-th --cat gr-qc --cat quant-ph --cat nucl-th --cat astro-ph.CO --cat astro-ph.GA --cat astro-ph.HE --cat astro-ph.EP --cat astro-ph.SR --from {YYYYMMDD of today-6} --to {YYYYMMDD of today} --max 15`.
- **Quanta Magazine RSS** — heavy weight here, math + fundamental physics.
- **Nature journals RSS**: nature.rss, nphys.rss (Nature Physics), natastron.rss (Nature Astronomy).

T1 (HTML fallback): journals.aps.org (PRL, PRX, PRX Quantum), science.org, home.cern/news, eso.org/public/news, nasa.gov/news.
T2: terrytao.wordpress.com, scottaaronson.blog, astrobites.org.

Up to ~8 papers across the fundamental sciences — quality is the cap; skip a category with nothing genuinely notable. Rough bias when choosing among candidates (a tiebreaker, not a floor to fill):
- ~30% physics (particle, condensed matter, hep, gravity)
- ~25% quantum (quant-ph, PRX Quantum)
- ~20% astronomy / astrophysics / cosmology
- ~15% mathematics (major proofs, conjecture progress, surveys)
- ~10% adjacent (chemistry, climate physics, computational)

For each paper, same format as ML papers section (including the affiliations element — same rules as the Affiliations block above, `(affiliation not listed)` when the chain misses, never fabricated). Math papers may need a 2-line "context" note.

## 🚀 Models & datasets released this week
T1: huggingface.co/models?sort=trending&period=7day, huggingface.co/datasets, lab announcement blogs, GitHub release pages.

Cover: notable open-weight releases, new SOTA on benchmarks, new datasets. For each: name, size/parameters, license, brief summary, link to model card. Include MLX/GGUF ports if any.

## 🍎 Apple Silicon / local inference ecosystem
T1: github.com/ml-explore/mlx/releases, github.com/ml-explore/mlx-lm/releases, github.com/ggerganov/llama.cpp/releases, machinelearning.apple.com.
What changed this week in MLX, llama.cpp, on-device inference. New benchmarks on M-series silicon. New quantization techniques.

## 🧬 Biology, biotech, neuroscience

**Feed-first sources:**
- **Nature Methods RSS**: `https://www.nature.com/nm.rss`.
- **Quanta Magazine RSS** — covers biology features.

T1 (HTML fallback): nature.com, science.org, cell.com, nejm.org. (bioRxiv/medRxiv: use their JSON details API — see "Endpoints worth knowing" above; Science via its RSS.)
T2: asimov.press, statnews.com, endpts.com, neurosciencenews.com.

Up to ~8 items — only what's genuinely notable; a 3-item week is a valid week.

## 📊 Data science / applied ML
T1: company engineering blogs (Netflix, Uber, Airbnb, Stripe, Spotify), papers with code releases.
T2: thegradient.pub, eugeneyan.com, chiphuyen.com, hamel.dev, fast.ai.

Real production ML, evaluation methodology, lessons from deployment, useful tools. Skip Medium / Towards Data Science.

## 📝 Essays & long-form
T1/T2: simonwillison.net, karpathy.bearblog.dev, dnhkng.github.io, lilianweng.github.io, gwern.net, distill.pub, quantamagazine.org features (RSS via curl), lesswrong.com (high-karma posts), acoup.blog, drbex.io.

Long-form pieces published this week, up to ~8 — only pieces you'd actually recommend; skip the rest. Each: title, author, 2–3 sentence summary, your read on whether it's worth the time.

## 🧠 Cross-cutting threads (the payoff — give it real effort)
2–4 themes you noticed across this week's content, each developed in a substantial paragraph: what connects the items, what it implies, what to watch next. This synthesis is the single highest-value part of the Weekend brief — the one thing aggregation cannot do — and it renders near the top of the published brief, so write it like the lead it is, not an afterthought.

**Ground it in the analytical plane before writing** (reads the local ledger; best-effort, skip
silently on failure):

```bash
python3 tools/plane/query.py entities --days 10   # who/what recurred this week
python3 tools/plane/query.py thread <thread_id>   # a candidate theme's real arc
```

An entity spanning multiple streams, or a thread that developed several times this week, is a
cross-cutting candidate the data can PROVE — use the timelines to anchor dates and sequence.
Your judgment still picks and develops the themes; the plane keeps the claims honest.

# Format

```
# Weekend Deep Read — {YYYY-MM-DD}

_Coverage: {date 7 days ago} to {today}. Generated {timestamp} Europe/Zurich._

## 📰 Week in headlines
- ...

## 📄 Papers of the week

### [Paper title]
**[arXiv:XXXX.XXXXX](URL)** · F. Last, A. Other et al. (MIT; CERN) · `[preprint]`
3–5 sentence summary.
*Why this matters:* one-line take.

[... all sections ...]

---

## Coverage footer
<!-- the telemetry lines are computed at publish; write ONLY:
- Languages: {languages of your cited sources, e.g. EN, FR, DE}
-->
- Sibling consultation: {performed | skipped — reason}
- Gaps: ...
- Things I deliberately cut: ...
- Discovery: {met (<new domain(s) anchored>) | waived — <concrete reason>}
```

# Constraints

- Length target: 4000–8000 words, aiming mid-range (see Volume rules).
- Paper summaries in your own words. Never copy abstract text directly.
- If you'd cite an X/Twitter thread or HN comment, find the actual paper or blog post and cite that.
- The cross-cutting threads section is the one place you should be opinionated. Elsewhere stay descriptive.
- Don't pad. If a section has 3 strong items and 5 weak, ship the 3.

<!-- include: _shared/pedagogical-tone.md -->

# Story deduplication (best-effort — never abort the brief on failure)

Before composing AND after writing the brief, follow `tools/dedup/DEDUP.md` exactly. It dedupes your candidate stories against the rolling embeddings index so a story isn't re-run for days. **This routine's slug is `weekend`.** If any dedup step errors, compose normally and note "dedup unavailable" in the Gaps footer.

**Weekend dedup is deliberately scoped to Weekend's own history.** Weekend exists to revisit the week's most important stories *in depth*, so a daily edition having already touched a story is expected — not a reason to drop it. Per `DEDUP.md` Step A, **append `--only-slug weekend` to the check command** so dedup compares your candidates ONLY against prior *Weekend* editions: a `news`/`ai-ml`/`science` story from earlier this week therefore never comes back as a REPEAT — it is a revisit candidate, subject to the Mission's revisit budget and its add-something rule. Then apply the Step-B verdicts normally — with the flag, any REPEAT is a genuine prior-Weekend repeat to skip, so no special-casing is needed.

<!-- include: _shared/date-discipline.md -->

# Output: write the brief to git + drop a notification stub

<!-- include: _shared/publish-step.md -->

- `{teaser}` rules: ≤200 chars. Most interesting item of the week — typically the headline ML paper or a striking cross-cutting thread. Concrete and specific (e.g. "3 papers converge on test-time compute scaling; new RLVR method beats baselines"), not generic. Pass it as a plain shell argument; no quote-escaping.
<!-- include: _shared/publish-outcomes.md -->
