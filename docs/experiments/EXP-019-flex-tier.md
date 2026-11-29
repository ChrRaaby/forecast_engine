# Cheaper "flex" calls for unpublished arms: experiment card and build brief

_Card 2026-11-26 (pilot ran 2026-11-28; built as B-105 on 2026-11-29), Claude (cloud, thread "Find ways to cut bot costs"), for Christian, who asked for a flex-only card the same
day ("yes write the card for flex only"). Written BEFORE any build or run. IDs **EXP-019 / B-105** (renumbered 2026-11-28: EXP-018 / B-104 went to the
reasoning-effort 2×2, PR #61; the file name keeps "exp018" so comments stay attached); re-check at freeze. Copy of /mnt/project-files/proposals/exp018-flex-tier-card.md (project file,
with Christian's comments)._

## In plain words

OpenRouter can serve some of our models at **half price** if we accept "flex" service. It is the same model and the same
dated version, but a lower place in the provider's queue. Answers come back slower, and when the provider is busy a call
can be refused. We want flex for the arms nobody publishes (shadows, experiment arms, fast lane), never for live forecasts.

Two things could go wrong, and this card tests both before anything switches:

1. **Answers change.** In theory they shouldn't, because it's the same model. But a different queue can mean a different
   host (Carbon's flex runs on Google AI Studio, while today it is mostly Google Vertex), so we check it.
2. **Too many refusals or too slow.** Then the saving shrinks or runs get too long.

```
  same recorded prompt  ──►  standard call now  ──►  answer S ┐
  (from our archive)    └─►  flex call now      ──►  answer F ┤  compare each with the answer we
                                                              │  recorded back then (R)
  If flex behaves like standard:  |F − R|  ≈  |S − R|  ◄──────┘
```

This needs **no resolved questions**, so the check can run in a day, not months.

## Card (EXP-019, draft)

- **Date / author:** 2026-11-26, Claude, for Christian.
- **Hypothesis:** for each flex-capable model, flex answers are interchangeable with standard answers (equivalence, not
  improvement). Evidence: OpenRouter docs (service tiers page, read 2026-11-26) describe flex as "lower price; lower
  processing priority" on the same model endpoint. Live endpoint list (read 2026-11-26): flex serves the same dated
  version as standard. Ours: none.
- **Models in scope (flex exists and saves money; prices per M tokens in/out, read 2026-11-26 from OpenRouter):**

  | Model | Used in | Standard | Flex | Flex host vs today's host |
  |---|---|---|---|---|
  | google/gemini-4-carbon | Carbon challenger shadow | $2/$10 ($4/$20 from 1 Dec) | $1/$5 (Google page: then $2/$10) | AI Studio only; today mostly Vertex |
  | openai/gpt-6-luna | cheap shadow, cheap test arms | $0.10/$0.50 | $0.05/$0.25 | OpenAI, same |
  | google/gemini-3.5-flash-lite | cheap shadow, cheap test arms | $0.30/$2.50 | $0.15/$1.25 | Google, same family of hosts |
  | openai/gpt-6.1-terra | research helper calls in test arms | $1/$5 | $0.50/$2.50 | OpenAI, same |
  | openai/gpt-6.1-sol | frontier-old arm (see "Not switched") | $2/$10 | $1/$5 | OpenAI, same |
  | google/gemini-3.1-pro-preview | frontier-old arm (see "Not switched") | $2/$12 | $1/$6 | Google, same |

  Out of scope: DeepSeek V4.1 Flash (today's cheapest host already costs the same as flex), and Sonnet 5.5, Grok 4.7 and
  Qwen3.8 Max (no flex; batch only, which is a separate, bigger build).
- **Question set:** binary questions from our own archive with a recorded standard answer for that model. Carbon: all of
  its binary questions (36 on 2026-11-26). Each other model: 60 binary questions, picked at random with a fixed seed from
  records since 2026-10-15. The exact recorded prompt, max_tokens and reasoning effort are replayed. Nothing is published.
- **Per question and model:** one standard call now (S) and one flex call now (F), sent in the same minute in random order.
  R is the recorded answer.
- **Primary metric, one per model:** the mean of |F − R| − |S − R| in percentage points of probability, with a 90% CI
  (paired bootstrap, two one-sided tests). **Pass if the whole 90% CI lies within ±2 points.** In plain words: flex may not
  move answers away from what the model normally says by more than standard itself does, give or take 2 points.
- **Service checks (descriptive, each with its n):** share of flex calls refused (capacity error) on the first try and after
  one retry 60 s later; latency median and 90th percentile for flex vs standard; empty or unparseable answers; host that
  served each call; billed cost per call (OpenRouter `usage.cost`).
- **Secondary (no decision):** for questions that have resolved by the run, the log score of F vs S. Reported only, because
  n will be small.
- **Power:** from F-13, cheap-roster replay noise is about 0.126 nats per question. In points of probability, the
  standard-vs-standard spread in our replays is typically a few points. With 60 questions, the 90% CI half-width should be
  roughly ±1 point if the per-question SD of the difference is ~5 points; with Carbon's 36, about ±1.4 points. This is a
  planning guess: the run reports the real SD, and if a CI is too wide to decide, that model counts as "not shown", not
  "failed", and keeps standard.
- **Decision rule, per model (written before the run):**
  - **Approve flex** for unpublished arms if (a) the equivalence test passes, (b) at most 10% of flex calls are still
    refused after one retry, and (c) the 90th-percentile flex latency is under 180 s, so the 10-minute run rhythm holds.
  - Otherwise that model stays on standard. Nothing else changes.
- **Tier:** infrastructure for unpublished arms only. No live change, no method change. Nothing published runs on flex,
  and the build adds a test that enforces this.
- **Cost estimate:** about $9.50 at 1 Dec prices (Carbon 36 × ~$0.12, Gemini 3.1 Pro 60 × ~$0.045, Sol 60 × ~$0.03,
  Luna/Flash-Lite/Terra under $1 together). **Cap $12**, on the experiments key. If it runs before 1 Dec, Carbon costs
  half (about $7 total).

## Roll-out if approved (clean switch points)

- **New arms and experiments** (including the EXP-017 fast lane, if this passes before its paid run starts) use flex from
  day one for the approved models.
- **Running unpublished arms switch together on one stated date**: the Carbon challenger, the `cheap` shadow, the
  cheap-old-prompt shadow, EXP-008 b/c/d, EXP-013 b/c/d, and EXP-016. That date goes into `code_versions.json`, and
  reports split by era. Because every cheap arm switches on the same run, comparisons between them stay like-for-like
  inside each era.
- **Not switched:** live forecasts (always standard), and the **EXP-013 frontier-old arm**, which is the control for the
  live EXP-013 decision (150 resolved questions or 2027-01-31). Its flex-able part saves only ~$0.02 per question, which
  isn't worth changing a control mid-comparison. Revisit after that decision.

**Expected saving:** about $0.065 per question (Carbon ~$0.04, cheap arms ~$0.02, helpers ~$0.005), so roughly $0.50 a day
at ~8 questions a day. From mid-December that's about **$20–25 by 2027-01-31**, and it carries on into the next season for
every new test arm. This is smaller than the $35–45 from the earlier estimate, because that estimate included
frontier-old's Sonnet, Grok and Qwen (batch only) and assumed frontier-old switches.

## Build brief (B-105, for a PC thread on Christian's OK; Opus 5.5)

Shared checkout rules: never switch branches or create worktrees; work on main; `git add` your own files only;
`pull --rebase` before push (no stash); push only after Christian's OK; check `git log origin/main..HEAD`. Build the PR in
a separate clone.

1. **Config:** add an optional `service_tier` (None or "flex") per `ForecasterSpec`, and for the helper calls of a
   config. Default None. The published config must never carry "flex": add a test that fails if any published or live
   config does.
2. **Client (`forecast_engine/llm.py`):** when the tier is "flex", send `service_tier: "flex"` in the request body and
   record the served tier from the response (`service_tier`) plus the host in `call.extra`. On a capacity refusal, retry
   once after 60 s. If it's still refused, **fall back to standard** and record `flex_fallback: true`, so a shadow never
   goes missing. Flex calls get a longer timeout (300 s).
3. **Pilot tool (`tools/exp018_flex_pilot.py`):** reads archived records, picks questions with a fixed seed, replays the
   exact recorded prompt as S and F in random order, and writes the report (equivalence CI per model, refusals, latency,
   cost) to the private data repo. It needs `--max-usd 12` and stops at the cap. No retry-to-fallback in the pilot:
   refusals are counted, not hidden.
4. **Tests:** request body has the tier, fallback path, refusal counting, the live-never-flex guard, and the cost cap.
5. Wait for CI (3.11) before merge. No `CONFIG_VERSION` change for the pilot. The roll-out step adds a `code_versions.json`
   entry with the switch date.

## Choices for Christian (DECIDED 2026-11-28, in comments on this card)

All three decided: run the pilot before 1 Dec while Carbon is cheap; keep the ±2 point bound; EXP-017 waits for this result so it starts on flex. Pilot script and question set: `proposals/exp018-pilot/` (296 items: Carbon 36, Sol/Gemini 3.1 Pro/Luna/Flash-Lite 60 each, Terra helper 20; seed 18).

Original questions:

1. Run the pilot before 1 Dec to save ~$2.50 on Carbon? That would only be realistic if the build happens this weekend.
2. Is ±2 percentage points the right "same enough" bound? A tighter ±1 needs about 4× the questions and cost.
3. Should the EXP-017 fast lane wait for this result so it starts on flex, or start on standard and switch later?

## Pilot result (ran 2026-11-28 19:29–20:00 UTC on Christian's PC, experiments key, $6.11 of $12 cap)

| Model | n pairs | mean \|F−R\|−\|S−R\| (pts) | 90% CI | lean F−S | equivalence | flex refused after retry | p90 latency S / F | verdict (rule as written) |
|---|---|---|---|---|---|---|---|---|
| Gemini 4 Carbon | 34 | +0.03 | −0.85 to +0.91 | −1.44 | pass | 2/36 | 87 / 58 s | **approve flex** (flag: lean >1 pt; host Vertex→AI Studio) |
| GPT-6.1 Sol | 60 | +0.05 | −0.45 to +0.58 | +0.48 | pass | 0/60 | 14 / 17 s | **approve flex** |
| GPT-6.1 Terra (helper) | – | – | – | – | n/a | 0/20 | 4 / 4 s | **approve flex** |
| Gemini 3.1 Pro | 60 | +1.02 | −0.18 to +2.28 | +0.85 | not shown | 0/60 | 22 / 50 s | stay standard |
| Gemini 3.5 Flash-Lite | 60 | −3.02 | −6.03 to −0.42 | +0.92 | not shown (flex CLOSER to recorded) | 0/60 | 6 / 13 s | stay standard |
| GPT-6 Luna | 57 | +1.26 | −0.60 to +3.46 | +0.14 | not shown | 1/60 (+2 unparseable on flex) | 9 / 21 s | stay standard |

Raw files on the PC: `data\exp018-pilot\results.jsonl`, `report.md`, `run.log` (report header still says EXP-018). Every answered flex call was served as flex, at about half the standard cost. Caveat: for both Gemini Pro models, tier and host changed together (standard mostly Google Vertex, flex Google AI Studio).

## Decision and as built (2026-11-29, B-105)

Christian agreed (2026-11-29) to switch **Carbon only**, keeping about 1 in 5 Carbon calls on the standard tier for an ongoing
flex-vs-standard check, because of the −1.4 point lean and the host change seen in the pilot. Differences from the brief above:

- Only the `challenger-gemini-4-carbon` shadow uses flex (`ForecasterSpec(service_tier="flex", standard_every=5)`: questions
  with id % 5 == 0 stay standard, deterministic so replays ask the same). Its config hash moves 3a166d58d59b → b9e3a8b98266;
  every other config hash and `CONFIG_VERSION` are unchanged (tests/test_go_live.py).
- The Terra helper calls stay standard for now: about $0.005 per question is not worth the extra plumbing in the research steps.
  Sol's flex pass is kept for future arms; the frontier-old control stays standard.
- A refused flex call is retried once after **30 s** (not 60 s), then sent on the standard tier; the record says so
  (`flex_attempts`, `flex_errors`, `flex_fallback`, `service_tier` in `call.extra`).
- A published config that asks for flex is refused when the bot starts (main.py `EngineBot`); tests in tests/test_flex_tier.py.
- Follow-up F-30 (~2026-12-20): compare Carbon flex with its standard sample; switch back if flex leans more than 2 points.
