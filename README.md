# claude-routines

**Purpose: one place for news, instead of doomscrolling.** Its reader stays up to date here and does not have to juggle
sources, check news sites or open Reddit. This is meant to be the only contact point with news. So it has to be complete
enough to trust, and it has to end: once read, the reader is up to date and can close it.

Automated news-brief pipeline. Remote claude.ai routines research and write daily/weekly briefs
into this repo, publish them as a Jekyll site, and push notifications through a local ntfy bridge.
Stories are deduped against a rolling embeddings index so the same item isn't re-run for days.

- **Site:** https://khalic-lab.github.io/claude-routines/ · **Story feed (RSS):** https://khalic-lab.github.io/claude-routines/stories.xml
- **Briefs:** `_posts/{YYYY-MM-DD}-{slug}.md` (`news`, `sports`, `ai-ml`, `science`, `weekend`, `evaluator`)
- **How it works / current state:** [`ARCHITECTURE.md`](ARCHITECTURE.md)
- **Working in this repo (for agents):** [`CLAUDE.md`](CLAUDE.md)
- **Design proposals & decisions:** `docs/SPIKE-*.md` · **Dated archive:** `docs/archive/`
