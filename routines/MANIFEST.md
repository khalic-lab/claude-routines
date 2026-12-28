# Routine manifest — claude.ai RemoteTrigger config

**The live trigger prompts are BOOTSTRAP SHIMS, not full prompts (changed 2026-06-29).** Each
writer/evaluator trigger's `events[0].data.message.content` is a small shim that tells the routine to
`git pull` and read its real prompt from `routines/<file>.md` in the cloned repo, then execute it. The shim
also injects the fetch-proxy bearer, so the repo keeps the `${FETCH_PROXY_TOKEN}` placeholder and the real
token lives only in the trigger shim + the Worker secret.

**Consequence — to change a routine's PROMPT, just edit `routines/src/<slug>.md` (or a shared partial), run
`python3 routines/assemble.py`, and commit + push. NO `RemoteTrigger update` needed.** The routine reads the
latest file at fire time. A `RemoteTrigger update` is only needed to change a trigger's **schedule**
(`cron_expression`), **display name**, **session_context** (tools/model/sources), or the **shim text /
injected token** itself. All routines share `environment_id = env_018zypSdRSdGdrZ8J5usqCWA`.

The `*.md` files beside this manifest ARE the live prompts (read at runtime via the shim); the four writer
prompts are generated from `src/` + `_shared/` (see `assemble.py`). `watch.md` is the exception — Watch
still carries its full prompt inline in the trigger (not shimmed). **2026-07-18: Watch prompt v2**
(deterministic gate — `tools/watch/due.py` decides what's due, `tools/watch/fire.py` does stub +
`last_fired` + commit/push; the model only judges snippets): the trigger content was updated in place
via RemoteTrigger and `routines/watch.md` mirrors it byte-for-byte in spirit (ASCII inline copy).

| Routine | prompt file | trigger_id | cron (stored as `CRON_TZ=Europe/Zurich`, so UTC moves with DST) | model | shim? |
|---|---|---|---|---|---|
| News | `news.md` | `trig_012KfuF2Fc8KxNRS9KT1iuYb` | `0 12 * * *` (12:00 Zurich, daily; 10:00 UTC summer / 11:00 winter) | `claude-opus-5-6` | yes |
| AI/ML | `ai-ml.md` | `trig_01QVL6eSmHTUrmnSLHrpNN9Q` | `0 12 * * 2,5` (12:00 Zurich, Tue+Fri — same slot as News; publish.py resolves the registry.yml race) | `claude-opus-5-6` | yes |
| Science | `science.md` | `trig_01YLiCr5YJ2XNh2QyPbkyzQP` | `0 17 * * 3` (17:00 Zurich, Wed) | `claude-opus-5-6` | yes |
| Weekend Deep Read | `weekend.md` | `trig_01XKzge4DxP6wTjLwtkoYeqj` | `30 9 * * 6` (09:30 Zurich, Sat) | `claude-opus-5-6` | yes |
| Sports | `sports.md` | `trig_01PfmuHXkgjhZREW6XfztZrb` | `0 9 * * 1` (09:00 Zurich, Mon) | `claude-sonnet-5-6` | yes |
| Weekly Evaluator | `weekly-evaluator.md` | `trig_01F5npsKTQTLKekAZ5BczKtG` | `30 11 * * 0` (11:30 Zurich, Sun) | `claude-opus-5-6` | yes |
| Watch | `watch.md` | `trig_01FgrFMfsreu597nKUXEEQMt` | `27 2,6,10,14,18,22 * * *` (every 4h at :27 Zurich) | `claude-haiku-5-5` (since 2026-11-28) | no (full inline) |

> **Watch is disabled since 2026-12-28** (`enabled: false` on the trigger; nothing else changed): `watches.yml` is empty.
> Enable the trigger again when there is a watch. Its cron stays in the table.
>
> **Retired 2026-06-29** (trigger IDs REUSED above): `morning-overview.md` → retargeted to **News** (daily,
> CH+world — evening until 2026-07-03, midday since); `cyber-papers.md` → retargeted to **Science** (weekly Wed, non-AI science). Security
> dropped pipeline-wide; the old consolidated evening email and the AI/ML/science split are gone. The
> Markets trigger (`trig_01GBugAS5qw88yQK3tv8kKWx`) remains disabled.

## Bootstrap shim (the live trigger content, verbatim shape)

Each shimmed trigger's `content` is (Name/file vary per routine):

```
You are the {Name} routine for the claude-routines news pipeline. Your complete, authoritative
instructions live in the repo, not in this message.

1. The repo `khalic-lab/claude-routines` is cloned as your working directory. Run
   `git pull --ff-only origin main` to get the latest.
2. Read `routines/{file}.md` with the Read tool. That file is your FULL prompt for this run -- execute it
   exactly, top to bottom, as if its contents were this message. Do not summarize or describe it; follow it.
3. Wherever that file shows the literal placeholder ${FETCH_PROXY_TOKEN}, use this bearer token instead:
   <the fetch-proxy Worker bearer — in the Worker secret + tools/fetch-proxy/.dev.vars>

If `git pull` fails or `routines/{file}.md` is missing or unreadable, do NOT fabricate a brief: write a
short post (and a notification stub) noting the routine prompt was unreadable, then stop.
```

The **Weekly Evaluator** shim says "review" rather than "brief". It carries step 3's token line since
2026-11-27 (owner decision): its link checks retry through the fetch proxy and its Sunday scout fetches
candidates with `tools/fetch.py`.

## Full `session_context` per routine (verbatim — required to reconstruct a schedule/shim/session update)

### news (trigger `trig_012KfuF2Fc8KxNRS9KT1iuYb`)
```json
{
  "allowed_tools": ["WebFetch", "WebSearch", "Read", "Write", "Bash", "Edit", "Glob", "Grep"],
  "model": "claude-opus-5-6",
  "sources": [{"git_repository": {"url": "https://github.com/khalic-lab/claude-routines"}}]
}
```

### ai-ml (trigger `trig_01QVL6eSmHTUrmnSLHrpNN9Q`)
```json
{
  "allowed_tools": ["WebFetch", "WebSearch", "Read", "Write", "Bash", "Edit", "Glob", "Grep"],
  "model": "claude-opus-5-6",
  "sources": [{"git_repository": {"url": "https://github.com/khalic-lab/claude-routines"}}]
}
```

### science (trigger `trig_01YLiCr5YJ2XNh2QyPbkyzQP`)
```json
{
  "allowed_tools": ["WebFetch", "WebSearch", "Read", "Write", "Bash", "Edit", "Glob", "Grep"],
  "model": "claude-opus-5-6",
  "sources": [{"git_repository": {"url": "https://github.com/khalic-lab/claude-routines"}}]
}
```

### weekend (trigger `trig_01XKzge4DxP6wTjLwtkoYeqj`)
```json
{
  "allowed_tools": ["WebFetch", "WebSearch", "Read", "Write", "Bash", "Edit", "Glob", "Grep"],
  "model": "claude-opus-5-6",
  "sources": [{"git_repository": {"url": "https://github.com/khalic-lab/claude-routines"}}]
}
```

### sports (trigger `trig_01PfmuHXkgjhZREW6XfztZrb`; added 2026-07-17)
```json
{
  "allowed_tools": ["WebFetch", "WebSearch", "Read", "Write", "Bash", "Edit", "Glob", "Grep"],
  "model": "claude-sonnet-5-6",
  "sources": [{"git_repository": {"url": "https://github.com/khalic-lab/claude-routines"}}]
}
```
> Shim shape identical to the other writers (step-3 fetch-proxy token line included — the sports
> routine fetches official sports sites via the proxy). Name **Sports**, file **sports.md**. Weekly
> Monday. Do NOT add an `outcomes` key (strands publishes to a `claude/*` branch).

### weekly-evaluator (trigger `trig_01F5npsKTQTLKekAZ5BczKtG`)
```json
{
  "allowed_tools": ["WebFetch", "WebSearch", "Read", "Write", "Bash", "Edit", "Glob", "Grep"],
  "model": "claude-opus-5-6",
  "sources": [{"git_repository": {"url": "https://github.com/khalic-lab/claude-routines"}}]
}
```
> **`outcomes` + `autofix_on_pr_create` REMOVED 2026-07-03.** The `outcomes.git_repository.branches`
> key diverted every run's push onto a fresh `claude/admiring-edison-*` branch — four Sunday reviews
> (05-31 → 06-28) stranded there invisibly (recovered to main 2026-07-03) while the session believed
> its `git push origin main` succeeded. Do NOT re-add `outcomes` to any routine that must publish
> to main.

### watch (trigger `trig_01FgrFMfsreu597nKUXEEQMt`)
```json
{
  "allowed_tools": ["WebFetch", "WebSearch", "Read", "Write", "Bash", "Edit", "Glob", "Grep"],
  "model": "claude-haiku-5-5",
  "sources": [{"git_repository": {"url": "https://github.com/khalic-lab/claude-routines"}}]
}
```
> **`outcomes` + `autofix_on_pr_create` REMOVED 2026-07-03** (same stranding defect as the
> Evaluator — a 2026-06-17 `Watch fired: meteoswiss-inca` commit sat only on
> `claude/serene-mayer-25muf9`; its notification never reached the phone).

## Hooks ride the checkout (2026-09-13)

`.claude/settings.json` in the repo registers a `Stop` and a `SessionEnd` hook that run
`tools/usage/record.py --hook`. Inside a routine sandbox the hook reads the run's own transcript
(handed over on stdin as `transcript_path`), sums real token usage per model, appends one record to
`index/usage/<YYYY-MM>-<routine>.jsonl` and commits + pushes it; `publish.py` also appends a partial
`stage: "publish"` record inside the edition commit. On the Mac the hook exits at once
(`platform.system() == "Darwin"` gate) so interactive sessions never pollute the ledger. Nothing in
the triggers changed -- the hook is picked up because the sandbox's working directory is the clone.
Plan and contracts: `docs/PLAN-2026-09-13-usage-measurement-and-admin.md`.
