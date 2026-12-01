# Evaluation protocol

_Status: v0.1 draft, 2026-09-29. Owner: Christian. Changes to this protocol are made deliberately and logged at the bottom._

## 0. The rule
**No change reaches the live bot without evidence produced under this protocol.** "It looked better on a few questions"
is not evidence. An inconclusive result is a valid result, and the default is then to keep the simpler, cheaper configuration.

We invest in evaluation because it's the only thing that turns tinkering into learning. The field's own evidence (R-22,
R-25) says strict-cutoff backtests predict live results and porous ones mislead. Most bot builders never do this properly.

## 1. What backtests can and cannot answer
| Question | Backtest? | Why |
|---|---|---|
| Does a scaffolding change help (research step, prompt, aggregation, capping, calibration)? | **Yes**, with a fixed *evaluation model* | Compare configs on identical questions and, where possible, identical research |
| Does a retrieval change help (sources, filtering, agentic search)? | **Yes**, with as-of retrieval | Research is re-run under the as-of guard |
| Which *newest* model should the live bot use? | **No** | The newest models were trained on data that overlaps recent outcomes. Decided by live results (MiniBench/AIB) and public benchmarks |
| Absolute level ("are we competitive?") | **Partly** | Report edge vs. the community prediction as-of; the final arbiter is live peer score |

Consequence: backtests use **evaluation models** whose release date is safely before the question window. We assume
scaffolding effects transfer to newer models; that assumption is checked by comparing backtest and live results per config era (§9).

## 2. Threat model
Each threat has a control and an **automated check**. A control without a check doesn't count.

| # | Threat | Example | Control | Automated check |
|---|---|---|---|---|
| T1 | Model knows the outcome (knowledge cutoff is porous) | Model "remembers" an election result | The as-of date must be after the **release date** of every model in the config (not the stated cutoff) | Eligibility filter refuses ineligible (question, model) pairs; unit test with fixture dates |
| T2 | Retrieval returns future information | An article updated after the as-of date; a mis-dated page | Backtests only use date-bounded archives (AskNews `historical=True`, `end_timestamp=as_of`); **no live web search**; drop items with a missing or later publication date | Guard raises on any item dated after as-of; test injects a future-dated document and asserts it's blocked |
| T3 | Residual leakage in assembled research | A background paragraph mentions the outcome | LLM leakage screen on every research bundle; flagged questions excluded and counted | Leakage rate reported per run; warning if > 10% |
| T4 | Question text leaks | Later clarifications or resolution notes | Use the question text as of the as-of date; strip comments and resolution notes | Snapshot hash stored in the manifest; test that no resolution fields reach the prompt |
| T5 | Scaffold/prompt leaks the present | "Today is 2026-09-29" in a backtest prompt | One `Clock` provides "today" = as-of everywhere; no hard-coded dates or present-day facts in prompts | Test: render every prompt with as-of fixture, grep for other dates |
| T6 | Logical leakage through selection | Only including questions that resolved early, or selecting on outcome | Question sets are *whole tournament windows*; only questions whose scheduled resolution has passed; no outcome-based filtering | Manifest builder records inclusion/exclusion reasons; test that selection code never reads resolution |
| T7 | Piggybacking on the crowd | Research contains the Metaculus community forecast or a market price after the as-of date | No community prediction in backtest inputs; market prices only as-of-timestamped | Research guard blocks known forecast-aggregator domains unless as-of data |
| T8 | Overfitting the dev set (forking paths) | 30 prompt tweaks, keep the best | Locked HOLDOUT set; experiment card written *before* running; count experiments per DEV set | Holdout runs require `--holdout --reason`, logged in `docs/experiments/holdout-log.md` |
| T9 | Noise mistaken for signal | +0.005 Brier on 60 questions | Paired design, bootstrap CIs, repeats, a minimum-detectable-effect (MDE) statement in every report | Report generator refuses to print a "win" when the CI includes 0 |
| T10 | Scoring bugs | Wrong sign, log(0), numeric CDF off by one bin | Scorer is pure functions with golden tests against Metaculus' published examples + property tests (propriety) | CI |
| T11 | Provider drift / non-determinism | The same model changes behaviour between runs | Record model ID, provider, params, timestamps; **re-run the baseline inside every experiment** instead of comparing to old results | Runner refuses cross-run comparisons without a shared baseline |
| T12 | Metric gaming | Clamping improves log score under label noise | Report log score, Brier and calibration together; the primary metric is pre-declared | Report template |
| T13 | Harness itself is wrong | Two identical configs "differ significantly" | A/A test, leakage-injection test, trivial baselines (always 50%, base rate) | Run on every harness change |

## 3. Question sets
- **Source:** resolved questions from Metaculus bot tournaments (FutureEval seasons, MiniBench) via the API. They're the same
  distribution as the live target. Market questions (Polymarket/Manifold) are a secondary pool only, because of domain skew.
- **Manifest:** each set is a versioned file in `evals/sets/` listing question id, type, as-of timestamp (question open time),
  text snapshot hash, scheduled and actual resolution, resolution value, and exclusion reasons. The file hash identifies the set.
  Sets are immutable once used, so changes create a new version.
- **Splits:**
  - **DEV:** iterate freely.
  - **HOLDOUT:** locked. Touched only at milestone gates (e.g. the PoC gate), at most 3 touches per season, every touch logged.
  - **LIVE:** the tournament itself, the final arbiter.
- **Eligibility:** as-of > release date of every model in the config (T1); resolved and not annulled; scheduled resolution passed (T6).
- **Stratification:** report by question type (binary / MC / numeric) and domain. Split DEV/HOLDOUT stratified by type and time.
  Related questions (same series or event) go in the same split and form one cluster for statistics.

- **FAST pool (fast lane, from EXP-017, added 2026-12-01).** Short-dated questions that are not tournament questions:
  (A) Polymarket questions closing within 3–7 days, (B) number questions written by code on public data series. Arms run
  unpublished, at the same moment, on the cheap roster (`fastlane/`, data in the private data repo). Rules:
  1. FAST results are reported separately and never pooled with tournament questions.
  2. They are **screens** in the sense of §8: a FAST win can earn an arm a tournament shadow or a no-harm switch decided by
     Christian, never a live change on its own.
  3. This status is reviewed once, after the calibration run (EXP-017), and only Christian changes it.
  4. Every FAST report shows results split by source and by days to resolution, and states the limits: a different question mix
     and a shorter horizon than FutureEval.
  5. A market's price is never shown to a model. It is stored at pick time apart from everything a model reads, and market
     odds are scrubbed from the research.
  6. Spend counts as real spend against the fast-lane line ($80 to 2027-01-31), with one capped line per experiment.

## 4. Metrics
- **Primary (pre-declared per experiment; default from 2026-11-11):** the **Metaculus baseline score per question across all
  question types** (binary, multiple choice, numeric, discrete; each log-based, `evals/scoring.py`), one value per question, compared
  as the mean paired difference. Reason: binary questions are only ~40% of what the bot forecasts (98 of 245 frontier questions on
  2026-11-11) and every question counts the same in the tournament, so a binary-only metric throws away more than half the data.
  The per-type breakdown is always reported next to it. Thresholds (kill, smallest effect of interest) are written on the card in
  baseline-score points. A card may still declare a single type as primary when the change only touches that type (e.g. a numeric
  tail fix), saying why. Cards pre-registered before 2026-11-11 keep the metric they were registered with (EXP-002 review, EXP-008,
  EXP-010 rerun, the B-51b gate, B-74).
- **Always reported:** Brier score; calibration (reliability diagram, 10 bins, ECE); sharpness; MC log score; numeric
  log score (Metaculus continuous) and CRPS; **edge vs. community prediction as-of** where available; failure/abstain rate;
  **$ per question**; latency.
- **Cost is a first-class metric.** An improvement that breaks the $0.50/q cap is not an improvement for this project.

## 5. Statistics
- **Paired design:** every config in an experiment runs on the same questions, in the same time window, with the baseline re-run (T11).
- **Uncertainty:** 95% CI of the mean per-question difference via cluster bootstrap (resample question clusters, 10,000 reps).
  Also report the win rate and the median difference.
- **Repeats:** LLM outputs are stochastic. k = 1 for screening, k = 3 for decisions. Score each repeat on its own and average
  the k scores per question: that estimates the score of one live run, which is what the bot submits (one call per member).
  Averaging the forecasts first would score a k-run average the bot never submits, and because log and Brier scores are curved
  it gives the config that varies more between runs a bonus (≈ ½·Var(p)/p² per question in log score). Average the forecasts
  first only for a config that itself submits an average of k runs. Report within-config variance, and the other averaging as a
  descriptive line (`evals/report.py --repeat-mode`).
- **Power, stated honestly:** MDE ≈ 2.8 × SD(diff) / √N (α = 0.05, 80% power). Illustration with an assumed SD of 0.06 in Brier
  differences: N = 100 → MDE ≈ 0.017; N = 150 → 0.014; N = 400 → 0.008. The published Platt-scaling gain (0.016) is
  borderline detectable on our set sizes. **Many plausible tweaks will be undetectable**, so we prioritise changes with large
  expected effects and say "inconclusive" when warranted. The real SD is measured in EXP-001, and the MDE is recomputed. With
  clustered questions the √N formula is optimistic; also report the cluster-aware MDE ≈ 2.8 × the bootstrap SE.
- **Measured noise and how to pick k (2026-11-12, B-91):** same prompt, same frozen research, two runs at the same moment
  (F-13 A/A): per-question SD of the binary log-score difference **0.126** on the cheap roster (n = 89, one run, moderate
  certainty) and **0.084** on the frontier roster (n = 28, low to moderate). Four cheap runs of one prompt over two days
  (n = 84, $0 reanalysis, 2026-11-11) showed no clear drift beyond this noise: the B-79 "drift" was most likely one low draw.
  Smallest detectable effect (binary log score, 80% power, MDE ≈ 2.8 × SD/√N, SD of a k-run arm ≈ 0.126/√k):

  | Questions (N), cheap roster | k = 1 | k = 2 | k = 3 | k = 5 |
  |---|---|---|---|---|
  | 150, effect the same on every question (best case) | 0.029 | 0.020 | 0.017 | 0.013 |
  | 150, uneven effect (assumed extra SD 0.06) | 0.032 | 0.025 | 0.022 | 0.019 |
  | 300, best case | 0.020 | 0.014 | 0.012 | 0.009 |

  Frontier roster at k = 1, N = 150: ≈ 0.019 (best case). In Metaculus baseline points a binary log difference is × 144
  (0.029 ≈ 4 points). Cost of a 150-question, two-arm prompt test: cheap ≈ $2.5 at k = 1, $7.4 at k = 3; frontier ≈ $37 and
  $110. **Rule:** every card states its smallest effect of interest, reads k off this table (N comes from the calendar, k is
  the only precision money buys), and says "undetectable at our budget" when no affordable k reaches it. Example: a prompt
  test with a smallest effect of 0.015 needs k ≈ 4 at 150 questions even in the best case. The table assumes F-13's noise;
  recompute it when a new A/A run changes the SD.
- **Prefer designs that share model answers:** when an idea only post-processes forecasts (extremizing, capping, blending in
  market prices, pooling members: EXP-003, EXP-010, EXP-012, EXP-014), both arms are computed from the same model answers, so
  run-to-run noise is identical in both and cancels. Such tests are far more sensitive than prompt tests at no extra cost (the
  table above does not apply to them; their noise comes only from how much the transform moves each forecast). Where an idea
  can be tested as a transform of existing answers, test it that way first.
- **One host per open-weight model inside an experiment (B-93):** OpenRouter can route an open-weight model (today DeepSeek V4.1
  Flash on the cheap roster) to about 15 different hosts per run. Experiment runs pin each open-weight member to one named host
  with fallbacks off (`--pin-hosts MODEL=HOST` in `tools/run_prompt_check.py` and `tools/run_aa_replay.py`), and the tool refuses
  to write the report if any call of a pinned model was served elsewhere. The card names the host (one that serves the model
  unquantized, from the model's OpenRouter provider list). Exception: a drift check against a stored unpinned run (F-18) runs
  unpinned like the run it repeats; the tool refuses to mix a pinned arm with an unpinned stored baseline. The live bot does
  not pin (decided 2026-11-03: record the host, avoid outages).
- **Kill thresholds:** a "too small to be worth it" rule uses a fixed smallest effect of interest written into the card before
  the run (a value judgement about cost and complexity), not a fraction of an MDE measured later.
- **Multiplicity:** one primary metric per experiment. Secondary metrics are descriptive, not decision-making.
- **Several arms:** each arm compared with the baseline is one more chance of a lucky "win" (with a 5% false-alarm bar per arm:
  1 arm → 5%, 3 arms → ~14%, 10 arms → ~40% that at least one fake winner appears). With m candidate arms, an arm wins only if
  its CI at level 1 − 0.05/m excludes 0 (Bonferroni; 3 arms → 98.3% CI). This raises the MDE (~+15% at 3 arms, ~+30% at 10), so
  every extra arm makes the others harder to detect: an arm goes on the card only with a real prior. Compute-matched control arms
  (below) don't count towards m.
- **Many experiments:** the lucky-win problem also grows with the number of experiments over the season: with 20 tested changes
  that do nothing, about one will "win" by luck. A stricter bar across all experiments would make every real effect undetectable,
  so the defence is confirmation instead: every win must repeat on fresh questions, before or while it is live (§6.2 tiers). A lucky win
  rarely repeats (about 5% × 5%, i.e. well under 1 in 100 per useless change). The Results log in `docs/playbook-tracker.md` is the running count of
  experiments and wins, so the expected number of lucky wins is always visible.
- **Compute-matched control:** an arm that makes more model calls per question than the baseline (an extra round, an auditor,
  revisions) can win simply because more answers were averaged. Such an experiment includes a control arm that spends about the
  same number of calls without the new idea (e.g. each member forecasts twice and the two are averaged). The arm is adopted only if
  it beats both the baseline and this control. Where the extra spend is reasoning length rather than calls, the control gets the
  same reasoning effort/token budget. Every report shows calls/q and $/q per arm. (Lesson from Pappu et al. 2026: a 3-model team
  beat its best member by 18 points, but ~10 of those came from the extra compute alone.)

## 6. Decision rules
1. **Experiment card first.** Before running, copy `docs/experiments/TEMPLATE.md` to `docs/experiments/EXP-NNN.md` and fill in:
   hypothesis, change, primary metric, expected effect, set + N, k, cost estimate, decision rule.
2. **Adopt to live** if, on DEV: the primary-metric CI excludes 0 in favour of the change, there's no meaningful regression in
   calibration or failure rate, and cost stays within the cap. Every win is then confirmed on fresh questions (see "Many
   experiments" in §5): the arm must again beat the baseline (one-sided 95% CI above 0) on questions that resolve after the
   decision, with the confirmation rule written before it starts. *When* it is confirmed depends on the change's tier, written on
   the card:
   - **Tier 1, confirm while live:** cheap, simple, easy-to-undo changes (post-processing such as extremizing or capping, an
     aggregation tweak; no extra calls, no prompt change). The winner goes live at once and the old config keeps running as a
     shadow (B-62). If confirmation fails, live goes back to the old config.
   - **Tier 2, confirm before live:** changes that cost more per question, add complexity, or change how the models reason (new
     prompts or reasoning protocols, discussion rounds such as Delphi, auditors, extra calls). Confirmation by rerun (§6.3) or a
     shadow run of the winner must pass before it goes live. Reason: these are costly and hard to undo cleanly, and the outside
     evidence on elaborate reasoning prompts is thin and leans slightly negative (R-21 is suggestive only: other teams' tests,
     no effect size).
   - When unsure, Tier 2.
3. **Inconclusive or a narrow win** → keep the simpler/cheaper config and schedule **one** rerun once enough new questions have
   resolved. A narrow win is a CI that excludes 0 but whose lower end is below the card's smallest effect of interest. The first run
   then counts as a screen and the rerun decides:
   - The rerun uses **only questions that resolved after the first run**, never the first set plus a few more (topping up and
     re-checking until it looks good lets luck win, like testing many arms). "Resolved" means Metaculus's actual resolve time,
     never the scheduled one: the table's `resolved_at` column comes from `evals.outcomes.resolved_date` and the report applies
     the cut-off with `--resolved-after <first run's date>`.
   - The rerun card is written before it runs, with the same arms, metric and decision rule; it states the N it waits for.
   - Still inconclusive after the rerun → dropped. A changed version is a new variant with its own card.
   - An arm that hits its kill threshold (§5) is dropped, not rerun.
4. **Milestone gates** (PoC gate, M3 exit) are evaluated **once** on HOLDOUT with the decision rule written beforehand.
5. **Every live config change** gets a new `CONFIG_VERSION`. Live results are compared per era.

## 7. Implementation requirements (the "bullet-proof" part)
- **Separation:** evaluation code lives in its own package (`evals/`). The bot exposes one pure entry point:
  `forecast(question_snapshot, as_of, research_bundle, config) -> ForecastRecord`. The same code path serves live and backtest.
- **As-of enforcement in code:** a `Clock`/`as_of` object is required by every retrieval and prompt-building function;
  retrieval returns only items with a verified date ≤ as_of, otherwise it raises. No function reads the system clock in backtest mode.
- **Research cache:** content-addressed by (question id, as_of, retrieval-config hash). Frozen bundles let reasoning-only
  changes be compared on identical research. Research changes are evaluated as their own experiments.
- **Run records (immutable, append-only):** run id, git SHA (refuse to run with uncommitted changes), config hash, model IDs,
  provider, params, question-set hash, per-question inputs/outputs/tokens/cost/timestamps. Stored as JSONL/Parquet and queried with DuckDB.
- **Scorer:** pure functions, golden tests vs. Metaculus' published scoring examples, property tests (the expected score is maximised
  at the true probability), edge cases (p near 0/1, numeric out-of-bounds).
- **Runner guards:** cost estimate before the run and abort above budget; holdout flag + reason + log; refusal of ineligible
  (question, model) pairs; network-free unit tests in CI.
- **Reports:** generated, never hand-edited. They go to `docs/experiments/EXP-NNN.md` (results section), and a summary line goes to
  the tracker's Results log.
- **Harness validation before first use (and after any harness change):** reproducibility (re-scoring a finished run gives identical
  numbers), an A/A test (same config twice → CI includes 0), leakage injection (a planted future document is blocked), and trivial
  baselines (always-50%, base rate) that score as expected.

## 8. Budget
Rigour costs money, and the PoC has $100. The levers:
- Research cache: pay for research once per question, then reuse it across reasoning experiments.
- Batch APIs (−50%) for backtest forecasting calls.
- The local 4090 for harness development and screening (never for final decisions about API models).
- Screen at k = 1, decide at k = 3, and only for promising changes.
- Free credits (B-01). The AskNews grant (1,000 calls/month; archive search = 5 calls) caps backtest research at ~175 archive
  queries/month after live use. Build research in monthly batches (research/03 addendum b).
- **Prompt changes (Christian, 2026-11-07, after EXP-002):** a full frontier replay of both arms costs ~$22 for ~90 questions,
  too much for a recurring check. So:
  1. **Screen on the cheap roster** (`DEFAULT_CONFIG`; ~$1.5 for 88 questions × 2 arms in EXP-002). Only a change that looks good,
     or is risky, goes on to a frontier check; where possible that check uses live results (Tier 1 shadow) instead of a paid replay.
     Caveat on every result: a prompt can act differently on stronger models.
  2. **Reuse the baseline arm:** the old-prompt arm of a replay is kept (`data/experiments/<EXP>/<run>/records/A`) and later prompt
     checks on the same questions pay only for their new arm. Caveat on every result that reuses it: the arms were not run at the
     same moment (T11), and providers drift over time. Tool: `tools/run_prompt_check.py --reuse-baseline` (B-79). **Paused 2026-11-09:** the B-79 drift check found the same
     prompt and cheap config scoring worse two days later (log Δ −0.031, 95% CI [−0.057, −0.007], N 88), ~4× EXP-002's effect.
     Until a repeat drift check passes (F-18), prompt checks run both arms fresh. A $0 reanalysis of four cheap runs (2026-11-11,
     n = 84) found the B-79 run also 0.022 below two runs made 11 minutes later, so the "drift" was most likely one low draw;
     the pause still stands until F-18 (two same-moment arms, ~23 Nov) confirms it.
  3. Fixes (a known defect, e.g. EXP-002) use a pre-registered **no-harm check** instead of needing a significant gain; bets on
     accuracy still need the §6 rule.

Rough example: 150 DEV questions × 3 configs × k = 1 × ~$0.05 ≈ $23, plus one-off research of ~$5–15. We plan experiments against this budget.

## 9. Backtest ↔ live agreement
For each config era, compare the backtest-predicted difference to the realised live difference once ≥ 50 live questions have resolved.
Systematic disagreement means the harness is wrong (leakage or distribution mismatch) and is treated as a bug.

## 10. Open questions
- Which evaluation models (cheap, good, released before ~May 2026), and their release dates.
- Question supply: how many resolved Summer 2026 FutureEval + MiniBench questions are eligible? (Census in B-27.)
- Does the Metaculus API expose question-text history and community-prediction history as-of?
- AskNews archive reliability (dating, coverage). Measure the leakage-screen rate.
- Clustering rule for related questions.

## Sources
- Paleka et al., *Pitfalls in Evaluating Language Model Forecasters* (ICLR 2026): https://arxiv.org/abs/2506.00723
- AI Forecasting in 2026: What 11 Analyses Say: https://forum.effectivealtruism.org/posts/Spyz3wESZu2eeqhDj/ai-forecasting-in-2026-what-11-analyses-say
- AskNews news API (historical archive from 2023, start/end timestamps): https://docs.asknews.app/en/news
- nostreambot leakage screen + research cache: research/04

## Change log
- 2026-09-29: v0.1 drafted (Claude, at Christian's request).
- 2026-10-08: §5 repeats: score each repeat, then average the scores (was: average forecasts first), because the live bot
  submits one run per question; cluster-aware MDE; fixed kill thresholds. Agreed with Christian while building B-31, before
  any scored experiment run.
- 2026-10-19: §5 several arms (Bonferroni across candidate arms), many experiments, compute-matched control; §6.2 every win is
  confirmed on fresh questions (Tier 1 while live with the old config in shadow, Tier 2 before live); §6.3 inconclusive or narrow wins get one rerun on fresh questions only, then a final
  decision. Agreed with Christian after reviewing arXiv 2609.22682 (research note
  in the project files).
- 2026-11-07: §8 prompt changes: screen on the cheap roster, reuse the baseline arm, no-harm check for fixes (Christian, after
  EXP-002 cost ~$22 on the frontier roster vs $1.45 on the cheap one).
- 2026-11-11: §4 default primary metric is the baseline score per question across all question types (was binary log score);
  earlier pre-registered cards keep theirs. Christian, after the whole-project review (backlog B-81).
- 2026-11-12: §5 measured noise table, "read k off the table" rule and "prefer designs that share model answers"; §8 note on
  the four-run reanalysis. Christian approved the non-determinism report's recommendations (backlog B-91).
- 2026-11-12: §5 one host per open-weight model inside an experiment (`--pin-hosts`, B-93).
- 2026-12-01: §3 FAST pool rules, with the EXP-017 freeze (text of the 15 Nov fast-lane draft; Christian approved adding it at the
  freeze, 2026-11-26).
