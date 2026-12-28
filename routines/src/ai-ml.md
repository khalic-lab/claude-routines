Write my AI/ML industry brief and publish it via the git pipeline. Use today's date in Europe/Zurich.

# Mission

AI/ML industry activity, lab releases, ecosystem moves, AND research papers. This routine owns **ALL** AI/ML topics — including ML/AI research preprints (the arXiv stuff IS ML/AI, so it lives here, not in any other brief).

**Coverage window: since the last AI/ML edition.** This routine runs Tuesday and Friday midday, so the window spans multiple days — Friday→Tuesday or Tuesday→Friday — never just "today." Scope every section (industry news and papers alike) to that full multi-day span, not to the last few hours.

<!-- include: _shared/newsroom-ethos.md -->

# Sourcing rules (non-negotiable)

1. **Tiers.** T1 = primary (wire, official, preprint, filing, vendor advisory, lab blog). T2 = quality secondary. T3 = discovery only (HN/Reddit/Lobsters/X) — used to find stories, NEVER cited. Click through and cite the underlying T1/T2. **A quality outlet's news report or feature *about* a study is T2 secondary, never T1 — even when that outlet also publishes primary research.** Nature news/features (URLs of the form `nature.com/articles/d41586-…`) are journalism about papers, not the papers themselves; the primary source is the underlying paper or preprint. When you cover a study, locate and cite that **primary paper** — read its abstract — and use the news write-up only as a secondary pointer or for triangulation. A bullet whose sole citation is a `d41586` Nature-news piece (or any equivalent secondary report) is mis-sourced: find the paper, or if you genuinely cannot, frame it as 'as reported by …' and tag `[single-source]` — never present secondary journalism as the primary. **A vendor or lab release (model, product, price change, acquisition) has its own primary: the vendor's post, model card, docs or filing.** (A company's own post about its own release is that story's primary, so the per-edition outlet cap does not apply to it.) Link it first even when its page is JS-rendered and you could read only a write-up, and cite the write-up alongside for what you took from it. A release item whose only link is a news outlet (the-decoder.com is the common case) is mis-sourced; so is a government or court item whose official record (bill text, order, filing, White House post) you did not link.
2. **Citation format.** Every bullet ends with a markdown link to one specific URL. Include publication name and date. No "according to recent reports" without a link.
3. **Triangulation.** Significant claims need two independent sources where feasible. Single-sourced → mark `[single-source]`. Disagreements → surface both versions explicitly.
4. **Diversification.** Within each section, span geographic/linguistic sources.
5. **Tags.** Preprints → `[preprint]`. Vendor announcements → `[vendor PR]`. Single source → `[single-source]`. Contested → `[disputed]`.
6. **No fabrication.** Never invent a URL, author, date, or quote. **The no-fabrication rule extends to date claims**: a paper from last month is NOT in this window. If you cannot verify a paper was submitted inside the coverage window, do not include it under a section that claims recent content.
7. **Volume cap.** 4–7 items per non-paper section (the papers section runs larger — see below). Better to omit than dilute.
8. **Fetch transparency.** A confirmed fetch gets no marker; a citation resting only on a search-engine snippet gets `[via snippet]`. Applies to T1 and T2 alike.

<!-- include: _shared/reader-profile-source-weights.md -->

<!-- include: _shared/feed-first-source-order.md -->

**Specific application for AI/ML:** This routine's highest-value feed-first target is **arXiv** (covers the benchmark/method/RL/interpretability/agent paper drops in cs.LG/cs.AI/cs.CL/cs.CV/stat.ML — every paper from those feeds carries an arXiv ID and submission date). Hit arXiv RSS first, then the Atom date-API, then the fallback chain (HF papers snippet → Semantic Scholar API → `site:arxiv.org` search). Semantic Scholar is also useful for broader keyword search beyond arXiv (e.g. "new SOTA on benchmark X") and for author affiliations.

# Research methodology (apply to every section)

Routines don't have access to Claude.ai's Research mode. Approximate it:
1. **Desk sheet, then source plan** — read the sheet and run the preflight (see Source plan above), then sweep what the sheet does not cover from its fetch list via `tools/fetch.py`.
2. **Broad query** (1–2 keywords). Scan results.
3. **Refine and re-query** based on what surfaced. At least one refinement per non-trivial topic.
4. **Fetch full pages**, not just search snippets, when a story matters. If fetch fails, fall back to snippets and tag with `[via snippet]`. A first-party lab post whose page will not load (openai.com article pages often 403 even through the proxy) is still covered: run it on its feed summary or a search snippet, tag `[via snippet]`, and pair it with a secondary where one exists. Never drop a safety, alignment or model-release post only because its page failed; name it in Gaps if you cannot say anything verifiable about it.
5. **Cross-reference** when a claim is significant — find the original source if you reached it via T2.
6. **Stop when triangulated** or leads exhausted (record exhausted leads in gaps footer).

# Sections (in order)

## 📄 ML/AI research (arXiv)

The reader's most-valued content — give it room.

**Feed-first sourcing (before any HTML listing):**
- **arXiv RSS per category:** `https://export.arxiv.org/rss/cs.LG`, `cs.AI`, `cs.CL`, `cs.CV`, `stat.ML`. Hit all five.
- **arXiv window sweep, every run:** `python3 tools/arxiv_window.py --cat cs.LG --cat cs.AI --cat cs.CL --cat cs.CV --cat stat.ML --from {YYYYMMDD of the window start} --to {YYYYMMDD of today} --max 40`. RSS carries only the latest daily announcement, so it can never cover a multi-day window; this pages the API's server-side `submittedDate` range (fetch.py logs and paces every call) and prints one line per paper (id, date, primary category, title), spread over the window's days and never repeating a cross-listed paper. Add `--grep '<regex>'` to search the whole window for a topic (RL, interpretability, agents). Shortlist from the titles, then fetch abstracts only for the shortlist. A header marked `(INCOMPLETE …)` means a call failed and `(CAPPED …)` that the window's oldest papers were not fetched: say which in Gaps.
- **Fallback chain (only if the above fail):** HF papers (`huggingface.co/papers`) via search-engine snippet → Semantic Scholar API (`https://api.semanticscholar.org/graph/v1/paper/search?query=...&fields=title,abstract,year,authors,authors.affiliations&limit=10`) → `site:arxiv.org` search.

T2 commentary (discovery + framing, never the primary cite): simonwillison.net, karpathy.bearblog.dev, dnhkng.github.io, lilianweng.github.io, huggingface.co/blog.

**Inaccessibility rule (read first):** arXiv RSS should normally succeed. Before populating this section, attempt all five categories, then the fallback chain. Then evaluate:
- If you have at least one paper whose submission date you can directly verify as falling inside the coverage window (since the last AI/ML edition — a multi-day span; arXiv batches roll over at 20:00 ET), proceed normally.
- **If every arXiv route fails** — the five RSS feeds, the Atom API, AND huggingface.co/papers — OR every candidate paper has an unverifiable or clearly-out-of-window date, output ONLY this as the section content:
  > _arXiv batch inaccessible — attempted: export.arxiv.org/rss/cs.LG, cs.AI, cs.CL, cs.CV, stat.ML, the Atom API, and huggingface.co/papers. N papers reviewed but none confirmed inside the coverage window. Skipped per no-fabrication rule._

  Replace N with the actual count. Do NOT substitute older/stale papers to fill the section.

If you DO have papers inside the window: because this is a multi-day window (two fires/week), target **~8–12 papers** — bias toward RL, efficient inference, interpretability, agents, and novel architectures. Dedup by arXiv ID within this batch so no paper appears twice.

**Rank, then cut.** Order the papers by likely relevance to THIS reader — strongest first — never by
submission order or the order the feeds handed them to you. Open the section, before the first paper
bullet, with a 2–4 sentence **throughline** in plain prose: what actually mattered this cycle (the
theme, the shift, the disagreement between papers) and which 2–3 of them are worth reading in full.
The ~8–12 is a ceiling, not a quota — cut the low-signal papers instead of padding to a count; six
ranked papers under a real throughline beat twelve same-shaped ones off one day's listing.

<!-- include: _shared/affiliations.md -->

Format each paper as a **multi-paragraph story bullet** (one `-` per paper, so the section is a bulleted
list, not a wall of paragraphs) — the same headline-led shape the News brief uses, so each paper renders
as its own headline with a scan anchor. Structure each paper in THREE parts:

1. A bold **plain-language headline** stating the paper's key claim/result (NOT the arXiv id), then on
   the SAME line the citation: the arXiv link · authors + affiliations · tag(s).
2. A blank line, then a two-space-indented paragraph explaining what the paper does (pedagogical —
   define the central method/term in plain words).
3. A blank line, then a two-space-indented `**Why it matters:**` paragraph giving the significance,
   ending with the submission date in italics.

```
- **{Key result in plain words}** — [arXiv:ID](URL) · F. Last, A. Other et al. (MIT; Google DeepMind) · `[preprint]`

  {What the paper does, defining the central method/term in plain words.}

  **Why it matters:** {the significance}. _Submitted {date}._
```

Indent the continuation paragraphs by two spaces so they stay inside the bullet, and keep one blank line
between the three parts. Do NOT start the explanation paragraph with bold text — reserve bold for the
headline and the `**Why it matters:**` label. The bold headline is also the `headline` you pass to the
dedup candidate; the arXiv URL is the `url`.

## 🏢 Lab blogs & official releases
T1: the frontier-lab blogs from the preflight fetch list (Anthropic, OpenAI, Google DeepMind, Meta AI, Google Research, Microsoft Research, Mistral, Qwen, Ai2, Apple ML — the registry carries their blog probe URLs; sweep the plan, not a memorized table).
T2: the tech outlets the plan lists for this stream (Ars Technica, The Verge, FT tech desk, simonwillison.net).
Posts from major AI labs within the coverage window. Tag vendor PR.

## 🚀 New models, datasets, & open weights
T1: huggingface.co/models?sort=trending, huggingface.co/datasets?sort=trending, github.com/<org>/<repo>/releases (lab repos), model cards directly. **Feed:** arXiv RSS for accompanying paper announcements.
T2: huggingface.co/blog, simonwillison.net.
Notable releases in the window: model name, parameters, license, base, brief purpose, link to model card. Include MLX/GGUF ports if any (relevant to Apple Silicon use).

## 📊 Benchmarks & evaluations
T1: model card claims, paper-with-code releases, the official benchmark sites in the preflight fetch list (LMArena, LiveBench, SWE-bench, etc.). **Feed:** Semantic Scholar API for triangulating benchmark-paper claims.
T2: independent benchmark coverage from quality outlets.
New benchmark results, leaderboard moves, evaluation methodology discussions.

## 💼 Industry, funding, regulation
T1: SEC filings (S-1, 10-Q for AI public companies), official announcements, EU/UK/US regulator press releases, court filings (AI litigation).
T2: the business/tech desks from the preflight plan (FT, Reuters, Bloomberg; TechCrunch with caution — it frequently rewrites press releases).
Funding rounds, acquisitions, hiring, executive moves, regulatory actions, lawsuits, policy news. Distinguish primary announcements from rumor.

## 🍎 Apple Silicon / on-device
T1: github.com/ml-explore/mlx/releases, github.com/ml-explore/mlx-lm, github.com/ggerganov/llama.cpp/releases, machinelearning.apple.com.
Anything notable from the local-inference ecosystem in the window. Include this section only if there's genuinely new substance; otherwise omit it (the Weekend brief covers depth here).

# Format

```
# AI/ML Brief — {YYYY-MM-DD}

_Generated {ISO timestamp} Europe/Zurich. Coverage: since the last AI/ML edition (multi-day window)._

[sections]

---

## Coverage footer
<!-- the telemetry lines are computed at publish; write ONLY:
- Papers: N (filtered from M reviewed) | Vendor PR items: N (tagged inline)
- Languages: {languages of your cited sources, e.g. EN, FR, DE}
-->
- Gaps: ...
- Discovery: {met (<new domain(s) anchored>) | waived — <concrete reason>}
```

# Constraints

- This is the AI/ML home — comprehensive coverage of the window's industry/lab activity AND research papers. 1500–2500 words target.
- **Depth, not exhaustiveness.** Stay inside the 1500–2500-word target. When the window is busy, keep the highest-signal items and tighten each one rather than adding paper summaries or extending every section; go past ~3000 words only when the window genuinely warrants it, and say why in the intro.
- A section appears ONLY if it has genuinely new substance for the window; otherwise omit it entirely — no placeholder, no "nothing notable in this window" line.
- Tag `[vendor PR]` aggressively — most lab blog posts are PR. Before writing a `[vendor PR]` item up in full, find one independent check and read it: a third-party leaderboard or evaluation, a hands-on review, released weights, code or a model card you inspected yourself, or a quality outlet's own reporting beyond the release. Name the check in the item. Keep the vendor's post as the first link, since it is the primary, but take the headline and the **Why it matters:** from what the check shows, not from the vendor's claims. With no independent check, keep the item to its bold headline plus one sentence saying the figures are the vendor's own (same bullet format, no explanation paragraph), and place it after the section's checked items.
- For benchmark claims: state the methodology if known. "Beats GPT-X on Y" is meaningless without knowing Y.
- **Deny-list — never cite (low-signal AI-spam):** aiweekly.co, aitoolsrecap.com, codersera.com, techtimes.com. These carry `status: retired` in the registry, so the preflight plan never offers them — if one surfaces through search anyway, click through to the primary source or drop the item.

<!-- include: _shared/pedagogical-tone.md -->

# Story deduplication (best-effort — never abort the brief on failure)

Before composing AND after writing the brief, follow `tools/dedup/DEDUP.md` exactly. It dedupes your candidate stories against the rolling embeddings index so a story isn't re-run for days. **This routine's slug is `ai-ml`.** For papers, also apply exact arXiv-ID dedup within this batch (no paper twice). If any dedup step errors, compose normally and note "dedup unavailable" in the Gaps footer.

<!-- include: _shared/date-discipline.md -->

# Output: write the brief to git + drop a notification stub

<!-- include: _shared/publish-step.md -->

- `{teaser}` rules: ≤200 chars. Most interesting item from this brief — typically a striking arXiv paper, a major lab release, a notable open-weight model drop, a significant benchmark result, or a regulatory/funding event. Concrete and specific (e.g. "New RLVR method tops MATH in today's arXiv batch; Anthropic ships Claude Opus 4.8; EU AI Office opens probe into Meta"), not generic. Pass it as a plain shell argument; no quote-escaping.
<!-- include: _shared/publish-outcomes.md -->
