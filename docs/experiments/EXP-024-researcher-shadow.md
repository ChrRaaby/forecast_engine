# EXP-024: Researcher block in the research, as an unpublished shadow (does it make forecasts better?)

_DRAFT card, 2026-12-09, written before any build or spend, on Christian's "agreed" (2026-12-09) to: drop the strict quote check as a
gate, keep it as a label, skip the EXP-020 rerun and test the researcher where it matters, in forecast scores. Switching it on needs
Christian's go on this card (build, then cost)._

- **Date / author:** 2026-12-09, Claude (B-108; follows B-102 and EXP-020)
- **Hypothesis:** the most frequent fixable miss is "the resolution source showed the current value and the brief did not have it"
  (tag research-findable-missed: miss cards 1, 8, 10, 12, 22, 24). In B-102 the R3 researcher (Sonnet 5.5 + web search) brought back the
  right current figure on 9 of 15 hard questions with no made-up figure (1 stale). Adding its block to the research should improve
  scores on questions about a number or a category that a page shows, and change little elsewhere.
- **Change vs. baseline:** one research step. Both arms are the cheap ensemble (`DEFAULT_CONFIG` roster and prompt) on the live research
  (`EXP013_FULL_RESEARCH`), so only the block differs:
  - **Control `exp024-control`:** cheap ensemble on the live research.
  - **Arm `exp024-researcher`:** the same plus the researcher block: current value, as-of date, link, quote, up to 12 history rows, up
    to 5 developments, "not found" lines. Every figure carries a label the forecasters see: **checked on the page** (the quote is on the
    page we fetched) or **not checked** (we could not read the page back). Nothing is refused for being unchecked; a block that is not
    valid JSON or has no link is dropped (shown as "researcher: nothing usable").
  - Researcher = B-102's R3 unchanged (`evals/researcher.py`): one call, at most 2 searches, $0.15 and 4 minutes per question,
    experiments key. Prediction-market sites excluded from search (no Kalshi data). It runs once per question and both arms read the same
    base research from the per-question cache.
- **Question set:** every FutureEval / MiniBench tournament question the live bot forecasts from switch-on, forward only (no backtest, no
  HOLDOUT, no leakage risk: the searches happen at forecast time). About 30 questions a week (cost watch, 7 days to 2026-12-09).
- **Evaluation model(s):** cheap roster as live in `DEFAULT_CONFIG`; researcher anthropic/claude-sonnet-5.5 via OpenRouter.
- **Primary metric:** Metaculus baseline score per question, arm minus control, paired, all question types (as EXP-013).
  Secondary, descriptive: the same on questions where the block has a current value; share of questions with a value; share checked.
- **Expected effect & MDE:** unknown; EXP-013's research steps moved scores by a few points at most. At 100 paired questions the 95%
  interval on a mean difference is likely around ±4 points (EXP-015/016 noise), so only an effect of about 4+ points is detectable.
- **Arms:** one candidate arm (m = 1, 95% interval) plus its control, both making the same number of forecast calls; the arm adds one
  researcher call.
- **Tier (protocol §6.2):** 2, confirm before live: it changes what the published forecast would read.
- **Rerun:** first run.
- **Repeats k:** 1.
- **Made-up figures (safety check):** each week the miss review hand-checks 5 drawn researcher blocks with a value (figure, date, page).
  Any figure that is invented (not on any page, not true at its stated date) is logged; 2 or more invented in the first 20 checked
  stops the arm early.
- **Cost estimate:** researcher $0.058 a question (B-102 mean) + two cheap-ensemble forecasts. Roughly $0.08 a question, $2.50 a week,
  about $16 to 31 Jan 2027 from switch-on mid-December. Experiments key ($119 of $250 used, 2026-12-09). Note: the OpenRouter account
  itself had about $73 left on 2026-12-09 at $4.41 a day (runs out around 25 Dec, cost check of that day); this arm adds about $0.35 a day,
  so it needs a top-up before switch-on.
- **Decision rule (fixed before switch-on):**
  - **Review at 100 resolved paired questions** (expected around late January / February 2027), interim look at 50 for harm only.
  - **Adopt (propose for live, its own go):** arm minus control above 0 with the 95% interval excluding 0, and the made-up-figure check
    passed.
  - **Harm stop (at 50 or 100):** interval entirely below 0, or the made-up-figure stop above.
  - **Inconclusive:** interval spans 0. Then look at the "block has a value" subset (descriptive only) and decide with Christian whether
    to run on to 200 or stop. No post-hoc subgroups as evidence.

## Build (free, then Christian's go to switch on)
Built 2026-12-09 on Christian's go ("go ahead with the build"): `forecast_engine/research_researcher.py`, step `researcher` in
`research_v2.apply`, `ResearcherConfig`, `EXP024_ARMS` in `config.py` (not in `SHADOW_CONFIGS`), cost-watch line, tests
`tests/test_research_researcher.py`. Switched on 2026-12-09 on Christian's go ("go ahead and merge and switch it on i will take care of the topup"); to stop: remove `**EXP024_ARMS` from `SHADOW_CONFIGS`. Planned at drafting:
- `forecast_engine/research_researcher.py` (or similar): call R3, render the block with the two labels, cache per question.
- `config.py`: `ResearcherConfig` on the research config; `EXP024_SHADOWS` with the two arms in `SHADOW_CONFIGS`; live configs unchanged.
- Code provenance line and offline tests (rendering, labels, drop rules, cost cap, cache shared by the arms). The tool-only
  dependencies (Playwright, ADR-0014) are not needed: the check uses a plain fetch; a page that needs a browser counts as "not checked".
- Cost watch: a line for EXP-024.

## Results (generated)
_(at 50 and 100 resolved)_

## Decision
_(Christian)_
