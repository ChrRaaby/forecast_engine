# EXP-026: Gemini 4 Neon as the researcher, head to head with Claude Sonnet 5.5

_Card written 2026-12-18 before any build or spend, on Christian's "Please do" (2026-12-10). Go for build and run: Christian,
2026-12-18, "ok to start the neon research experiment" (summary shown: about $3.40, cap $5). Numbered EXP-026 / B-110 because
another thread's draft holds EXP-025._

- **Date / author:** 2026-12-18, Claude (B-110; follows B-102, EXP-024)
- **Why now:** AskNews' newsletter of 9 Dec 2026 ranks Gemini 4 Neon first on its own research benchmark (DeepNews Evals): 93.5
  overall, 96.8 on finding the right articles, 86.7 on passage-level groundedness, 93.0 on cutoff adherence; Claude Sonnet 5.5, our
  researcher, 90.8 overall. **A hint, not evidence:** it is the vendor's own benchmark, Neon ran one round, on 12 questions.
- **Honest framing (judgement):** groundedness is not where our researcher failed. In B-102, every correct figure the checker refused
  was a page *our* fetch could not read (paywall, 403, changed page), not a misquote by the model. So the question this card can answer
  is narrower: **does Neon bring back the right current figure more often, or as often for less, than Claude?**
- **Hypothesis:** Neon finds the correct current figure at least as often as Sonnet 5.5, with no made-up figure.
- **Change vs. baseline:** the researcher model only. Both readers get the same prompt, block format, 2-search limit and $0.15
  B-102 caps, apart from Neon's own cap (below). They use the EXP-024 rule: each figure is labelled "checked on the page" or "not
  checked", and nothing is refused for being unchecked. The hand check decides "correct".
  - **Baseline, fresh:** Sonnet 5.5 (`ResearcherConfig()` as live in EXP-024) runs on the same questions at the same moment, not
    stored EXP-024 blocks, so time and page state match.
  - **Candidate:** `google/gemini-4-neon` through the same OpenRouter `/responses` call with `openrouter:web_search` (engine native =
    Google grounding).
- **Live check on OpenRouter, 2026-12-18:** `google/gemini-4-neon` is listed at $3 / $15 per M tokens in/out (reasoning billed as
  output), and $0.014 per web search. It supports `tools`, `reasoning`, `structured_outputs`. A batch variant is half price, too slow
  for this. Sonnet 5.5: $2 / $10, $0.01 per search. Unknown until step 0: OpenRouter documents `max_uses` as honoured by Anthropic
  only, so Neon's number of Google queries per call may not be bounded. In B-102 the Gemini reader averaged 3.5 queries a question.
- **Question set:** 20 fresh pending FutureEval / MiniBench number or category questions, drawn as in B-102: 5 each from javascript,
  index, no_usable_link and resolution_page. None of them was in B-102, nor was 46429 or 46571. Excluded by hand before any spend if no
  current figure exists yet. No HOLDOUT. No forecasts, no scores.
- **Primary metric:** correct current figure (hand-checked in a browser on the day), per reader. Paired on the same 20 questions.
- **Secondary:** made-up figures (a value on no page, untrue at its stated date), share labelled "checked", cost per question,
  seconds, Google queries per call.
- **Expected effect & MDE:** for scale, EXP-024's first 95 questions (Sonnet, live shadow, to 2026-12-18): a value on 56, 12 of
  them "checked", $0.068 a question. With 20 paired questions only a gap of about 5 or more questions is visible. A small edge either
  way reads as a tie.
- **Arms:** two readers, one comparison. No forecast arm here. Adding Neon to EXP-024 as a third shadow arm is the next step, own go.
- **Repeats k:** 1.
- **Cost estimate:** Neon about $0.10 a question (about 3k tokens in, 3k out incl. reasoning ≈ $0.054, plus about 3.5 Google
  queries ≈ $0.049). Sonnet about $0.07 (EXP-024 mean $0.068). 20 × $0.17 ≈ **$3.40**. **Hard cap $5.00** for the run. Per
  question: Neon $0.20 (flagged above), Sonnet $0.15. The run stops before a reader whose worst case would pass the cap. Experiments
  OpenRouter key. **Money caution:** the experiments key had $165 of $250 used on 2026-12-18 at $5.13 a day (limit around 3 Jan, cost
  watch), so this run needs headroom there first.
- **Step 0 (first question, about $0.20):** does Neon's `/responses` answer return the searched links, a usage block with
  `web_search_requests`, and a cost that includes the search fee? Do the Google queries stay at or under 4? If the queries are
  unbounded and push the cost past $0.20, stop and report.
- **Decision rule (fixed before the run):**
  - **Neon earns a third EXP-024 shadow arm** (own card amendment and go) if it is correct by hand on at least 12 of 20, at least as
    many as Sonnet, with no made-up figure, and at or under $0.15 a question on average.
  - **Neon replaces Sonnet:** never from this card. Swapping the researcher mid-run would reset EXP-024.
  - **Otherwise** (fewer correct than Sonnet, any made-up figure, or over cost): no Neon arm. Record it in the playbook tracker.

## Build (free, needs Christian's go)
- `tools/researcher_pilot.py`: a reader "R3N" = `ResearcherConfig(model="google/gemini-4-neon")` priced at Neon's list price, the
  `resolution_page` group, and the EXP-024 labels in the sheet next to the hand-check columns.
- Offline tests: Neon pricing, Google query counting, the per-question cap and the labels.
- Nothing in `main.py` or the live path.

## Follow-up noted, not part of this card
AskNews filters articles by publication timestamp. That could stand in for the retired Gemini 2.5 Flash step in the leakage screen
(B-28) with a plain date rule and no model cost. It needs its own card. The current screen and its tests stay until the replacement is
shown to catch the same leaks (CLAUDE.md: a leakage control is never weakened to make something pass).

## Question draw (2026-12-18, before any spend)
Seed 1200, B-102's 15 and 46429/46571 left out. 19 drawn questions were excluded by hand because their figure does not exist yet
(events on 24-26 Dec, votes not held, Q4 figures due in January; reasons saved in `picks-2026-12-18.json`). The javascript group has
only 2 left, so the run has **17 questions** (2 / 5 / 5 / 5). The pass bar keeps its share: 60%, **11 of 17** (was 12 of 20).
Expected cost 17 x $0.17, about $2.90 (cap $5 unchanged).

## Results (generated)
_(after the run)_

## Decision
_(Christian)_
