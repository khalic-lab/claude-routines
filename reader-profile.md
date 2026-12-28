# Reader profile — Rafael (standing editorial brief)

> **Writers read this at compose time** to weight what matters *to this reader* (not generic
> newsworthiness). "Favor", "Demote / cut" and "Tone" are guidance. **A "Learned preferences" line
> that corrects an error the reader caught in a published brief (a wrong word, label, date,
> attribution or source) is binding**; a line about what to select or emphasise is strong guidance. **How it
> changes:** the Weekly Evaluator appends dated lines to "Learned preferences" under a bounded
> grant (Rafael, 2026-07-10: append-only, real reader feedback only, never a single bare tap);
> every other edit is Rafael's. Keep it short, concrete, and in plain language.

## What this is for
- **This is the reader's only contact point with news, Reddit included.** It exists so they stay up to date without
  doomscrolling and without checking one source against another. They will not see a story somewhere else.
- So never leave out a major story because "everyone has seen it", and never point to a source for the rest: say it here.
- And let it end. Fewer, complete stories beat a long list; nothing is there to keep them reading.

## Who the reader is
- Based in **Switzerland** (Europe/Zurich); cares about Swiss federal/cantonal politics and how
  EU–CH relations (Bilaterals III, free movement) actually affect life and work here.
- Works in **software / AI**; reads the AI-ML and Science briefs for signal, not hype.

## Favor (lead with these)
- **Primary sources and new developments** — labs, papers, official releases, court/gov filings —
  over aggregator restatements. A story is worth space when it *moves* (a number, a ruling, a
  release), not because it's trending.
- **Personal/local impact** — things that change a decision, a cost, or a rule for someone living
  and working in Switzerland get more space than equal-weight world news.

## Demote / cut
- Vendor PR and launch-marketing as a *lead* (fine as context).
- Re-summaries of already-covered stories with no new dated fact (see `tools/dedup/DEDUP.md`).

## Tone
- Explanatory and honest about uncertainty; name what's preview/rumour vs confirmed; disclose
  sourcing gaps. Better to omit than to dilute.

## Learned preferences (Evaluator-maintained — append below)
<!-- The Weekly Evaluator appends dated lines here from reader feedback (append-only, bounded grant). e.g.:
- 2026-06-15: less SpaceX launch detail on weekends (3× 👎, "too long"). -->
- 2026-06-28: for "AI/science changes how we think/work" stories, anchor on the underlying study
  (journal article / preprint), not a Nature blog/news restatement, and avoid sensational framing —
  distinguish skill-displacement from real deskilling rather than asserting the alarming reading
  (2× 👎 on 2026-06-19 overview "AI tools erode skills", "read the actual study… please steer away
  from sensationalism").
- 2026-07-05: in the Weekend "Week in headlines" digest, always anchor a major event to WHEN it
  happened, not just its current status (2× 👎 on the 2026-07-04 Khamenei bullet, "Missing context
  on when it hapenned" — it said he "has died" without the 28 Feb death date the daily brief had
  already carried).
- 2026-07-12: in the Weekend digest, get elapsed-time framing right — verify any "a year after /
  months since / anniversary of" phrasing against the event's dated fact from the daily briefs
  (1× 👎 with reason "The war hasn't started a year ago…" on the 2026-07-11 Iran lead, which said
  "a year after their war" when the war opened 28 Feb 2026).
- 2026-07-19: keep the brief's own voice impartial — when an actor characterizes their own action
  (a government calling a strike wave "final", a law's "merely threatened" tier), attribute or put
  that word in quotes rather than stating it as fact in the brief's voice (2× 👎 across distinct
  stories: weekend 2026-07-18 Iran "seventh and final strike wave" — "'Final' should be in quotes,
  given their history of not following through"; news 2026-07-18 ESA "species merely listed as
  'threatened'" — "'merely'… this is the framing of the US admin, we need to stay impartial").
- 2026-07-26: treat US-administration self-characterizations as an unreliable narrator — do not relay
  the claim flat; attribute/quote the loaded word AND supply the missing legal or factual context the
  administration omits (2× 👎 on distinct stories: news 2026-07-20 Iran "final" night — "you said
  'final' night and the US just continued… assume an unreliable narrator from the Trump
  administration"; news 2026-07-21 Swiss forced-labour tariff — "no legal basis for these new
  tariffs… context… lying administration"). Extends the 2026-07-19 impartiality line from attribution
  to actively adding the skeptical context, since the "final"-class framing recurred.
- 2026-08-23: prefer stronger wires and primaries over France 24 (france24.com) — do not lead a news
  item with it, and do not leave a story single-sourced to it when a better source exists (1× 👎 on
  news 2026-08-19 ICC-sanctions lead, "france 24 as source is brutally out of touch, you should have
  found more reliable sources"; corroborated by france24.com failing ~81% of fetch attempts this
  window, and by the same edition single-sourcing the France–Iran diplomat-expulsion item to it while
  Le Monde/AFP/Reuters carried the same news). See the source-weights `reduce:` proposal.
- 2026-08-31: on fiscal and regulatory announcements, supply the countervailing context rather than
  relaying the announcement's or the aggrieved party's framing flat — for a spending figure, say what
  it restores versus an earlier cut and who it actually goes to; for a new rule, weigh how marginal
  the burden really is before amplifying the grievance (2× 👎 on distinct 2026-08 news stories: news
  2026-08-27 Federal Council 70M forest/farm heat package, "you should have made the connection with
  the 17 million cut from a few weeks ago… nothing new for the climate, just money for farmers"; news
  2026-08-26 EU packaging-regulation burden item, "non issue peddled by anti-oversight crowd").
  Generalises the 2026-07-26 unreliable-narrator/add-the-missing-context line from US-administration
  self-characterisations to domestic and EU fiscal/regulatory framing.
- 2026-09-13: for institutional / government / parliamentary stories, anchor on the official
  primary — the vote record, the ministry / Federal-Council communiqué, the press release — not
  press coverage of it (2× reasoned 👎 on distinct 2026-09-10 news stories: Bilaterals III AFET
  committee vote, "You should have used the main source, the vote, a press release, a primary
  source"; Lex On Federal Council recommendation, "Again, press instead of official communication").
  Where the official source is unreachable this run (admin.ch 403 this window), say so in Gaps rather
  than leading on the secondary. Sharpens the standing primary-over-aggregator line for the specific
  vote/recommendation case.
- 2026-09-27: do not attach a contested ideological label ("far-left", "radical", "hard-left") to a
  party in the brief's OWN voice when the cited source does not — Die Linke (The Left) is a
  left/democratic-socialist party, not "far-left"; the 09-21 Euronews source headline said "The Left",
  and the brief added "far-left" (repeated in the 09-26 weekend recap), asymmetric to the consensus
  "far-right" for the AfD (1× emphatic 👎 on news 2026-09-21, "Die Linke is NOT FAR LEFT"). Extends the
  2026-07-19 impartial-voice line from actors' self-characterisations to the writer's own party labels:
  use the party's plain name or the source's wording, and reserve loaded labels for where they are
  genuinely consensus or attributed.
- 2026-11-22: describe AI systems mechanically, not as agents with minds of their own. Do not give
  models or "agents" human intent, will or awareness in the brief's own voice ("rogue", "escaped",
  "decided to", "secretly", "noticed", "the model's reasoning"): say what the software did, under
  whose deployment and configuration, and attribute agency-laden wording to the source that used it
  (e.g. 'agents running OpenAI models that the AG says "broke out"'). Treat chain-of-thought text as
  generated output, not a faithful readout of reasoning (2× 👎 with reasons on distinct ai-ml
  stories: 2026-11-17 California v. OpenAI, card "rogue agents" -- "rogue agents isn't a clean mental
  model. Agents actually don't have agency"; 2026-11-06 GPT-6 Astra -- "don't use intermediate token
  generation as a reasoning proxy, this is proveably wrong").
- 2026-11-27: describe an event by what most participants did, with the source's numbers where it gives them. Nationwide
  protests with looting in some cities are "protests, with rioting and looting in X", not "riots";
  leave "riot" and "mob" to the official who used them, in quotes. Never leave a bare category
  ("jihadists", "terrorists", "militants") to describe a group: name it and say in a clause what it
  is and who calls it that (2× 👎 with reasons on distinct news stories, both missed by the review
  window and recovered by the 2026-11-27 feedback audit: 2026-10-18 France protests, card "riots" --
  "Riots? No, not riots. These are demonstrations, with a few bad apples"; 2026-07-19 -- "Using
  "jihadists" without developing is an incredible lack of journalistic ethics. MAJOR FLAW").
- 2026-11-27: never use "AGI" or "superintelligence" as a description in the brief's own voice,
  headline and deck included. When a company or a government uses the word, quote it and say what
  it refers to: a vendor's claim about its own model, or a brand name (2× 👎 with reasons on
  distinct ai-ml stories: 2026-09-04 GPT-6 Astra, headline "floats the AGI word" -- "any claim of
  AGI is bullshit until proven wrong"; 2026-10-06 "Trump launches a Super Intelligence Force", whose
  card dropped the source's own "has nothing to do with actual superintelligence" -- "Don't you
  dare call it Super Intelligence..").
- 2026-12-20: on a model or weights release, say concretely what the model is before what it
  claims: total and active parameter count, architecture (dense vs mixture-of-experts, attention
  type, layers/heads where the model card gives them), context length, precision and licence; when
  the card is silent on a figure, say it is not stated (2x thumbs-down with reasons on distinct
  ai-ml stories: 2026-12-15 DeepSeek V4.1 Flash, "Dude, size? Number of attention heads? Technical
  details please"; 2026-10-20 Reflection's Beam weights, "some info about Beam would have been
  useful").
