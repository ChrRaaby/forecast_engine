# EXP-025: Gemini Decision 2 for small yes/no checks (polarity check; researcher claim check)

_Card written 2026-12-18 by Claude (cloud), for Christian, BEFORE any build or run (Part A results added the same evening).
Status 2026-12-20: Part A replay PASSED as a screen; Christian chose "confirm on fresh checks first" (F-32, ~2027-01-03); Part B
is a card addition only (no spend without his go).
IDs: EXP-025 and B-109 (confirmed free 18 Dec: the Neon researcher card took EXP-026 / B-110). Parent: B-96 (checker
upkeep). Format: `docs/experiments/TEMPLATE.md`; pass rule modelled on the B-96 check (`tools/polarity_swap_check.py`)._

## In plain words

After every yes/no forecast, a small "checker" model reads each member's answer and asks one question: does the final
"Probability: ZZ%" mean the chance of YES, or did the model accidentally give the chance of NO? If it says NO (or "some other
event"), that member is left out of the median. Today GPT-6.1 Terra does this job.

Gemini Decision 2 is a new kind of model built for exactly this: you give it a text and a fixed multiple-choice question, and it
returns probabilities for each answer, no prose. It is about 10x cheaper per check and answers in a fraction of a second.

The test: take every polarity check the bot has already done (4,944 of them, stored on the PC), ask Decision 2 the same question on
the same text, and see (a) how often it agrees with Terra, and (b) on the cases where it matters (any flag or any disagreement),
who was actually right, judged by reading the forecaster's text by hand. About $0.40, capped at $1.

**What it would save, honestly:** Terra costs about $0.0008 per check and the bot does about 125 checks a day, so ~$0.10/day or
~$3/month. Decision 2 would cost ~$0.30/month. Saving: **~$2.70/month**, about 4% of the base spend plan. Side gains: Terra failed
53 of its 3,935 checks (1.3%, the member is then kept unchecked); Decision 2 claims 120-170 ms answers and no free text to parse.
Terra stays in use either way (critic, extractor, keywords), so this does not retire a model.

## The leakage screen: Decision 2 cannot do that job (finding, not a test)

The coordinator's brief also named the backtest leakage screen (its second model, `google/gemini-2.5-flash`, is gone from
OpenRouter; checked today). **I recommend not testing Decision 2 there**, because our own rule forbids it:

- ADR-0008 / `evals/leakage_screen.py`: the screen model must be **released on or before 2025-12-01** (the evaluation-model cutoff),
  because a model that already knows how things turned out could flag on its own knowledge, which makes the excluded questions
  correlate with outcomes. Decision 2 was released 2026-12-15, so the code refuses it, and rightly so.
- The screen is **idle today**: it only guards AskNews-archive backtests (`evals/asof_research.py`); live replays use the frozen live
  research (B-38) and never call it. No screen verdicts are cached on the PC. So nothing is broken right now.
- What to do instead (proposed as a backlog row, not part of this card): when the next archive backtest is planned, replace the
  secondary screen with a pre-cutoff model that is still served (both checked on OpenRouter today: `anthropic/claude-haiku-4.5`,
  released 2025-10-15, already in the allowed table; `google/gemini-2.5-flash-lite`, 2025-07-22, would need adding) and re-run the
  stored B-45/F-09 planted-leak validation before use. The primary, `openai/gpt-5-mini`, is still served (Azure only) today.

## Part A: polarity check (card)

- **Date / author:** 2026-12-18, Claude, for Christian (his ask in the project chat, 18 Dec).
- **Hypothesis:** Decision 2 gives the same polarity verdicts as Terra on at least 98% of stored checks, catches every real
  "answered for NO" case, and wrongly flags no more than 1% of real YES answers, at ~1/10 of the cost. Evidence: vendor page
  (blog.google, 15 Dec 2026: "calibrated probabilities", tops the Artificial Analysis Decision Index at 79, Decision 1 was 66;
  no calibration numbers given) and the OpenRouter listing. Certainty it passes: **medium**. The task is easy for a reader of
  English, but the rare flips are subtle (conditional probabilities, "the chance of the status quo"), and Decision 2 cannot
  "think aloud" first the way Terra does with reasoning on.
- **Change vs. baseline:** `polarity_check_model` `openai/gpt-6.1-terra` → `google/gemini-decision-2`, called through
  OpenRouter's separate `/api/v1/decisions` endpoint (not chat completions, so the bot needs a small new client function).
  Request: `state` = the stored check prompt text, verbatim (question, criteria excerpt, last 2,500 characters of the member's
  answer); one `choice` question "refers_to" with the four options YES / NO / OTHER / UNCLEAR and the same one-line definitions as
  today's prompt. Verdict = the option with the highest probability (pre-registered; see Decision rule for thresholds).
  Config hash: after build.
- **Model facts (OpenRouter, read 2026-12-18 ~20:30 UTC, not from memory):** id `google/gemini-decision-2` (canonical
  `google/gemini-decision-2-20261215`, listed 2026-12-15); $0.10 per M input tokens, $0 output; context 262k; served by Google
  Vertex and Google AI Studio, both up 100% last day; output type "decisions"; endpoint `/api/v1/decisions`; no seed or
  temperature settings. Knowledge cutoff not stated. Google AI Studio also has a no-cost tier (not used here; keeps one bill).
- **Question set:** every distinct stored polarity-check prompt in `data/runs/` (PC, read 2026-12-18): **4,944 checks, 2026-10-05
  to 2026-12-16** (3,935 by Terra, 1,009 by GPT-5 mini), plus the 2 known flips from research/09 (posts 45898, 45925) rebuilt as
  in B-96. Stored verdicts: YES 4,860, NO 28, OTHER 3, no verdict 53 (all Terra call failures). No DEV/HOLDOUT question split
  applies: no forecast is scored. Only questions' text and members' answers are read, never outcomes.
- **Evaluation model + release date:** google/gemini-decision-2, 2026-12-15. Release-date rule (T1) does not bite: the check judges
  what a number refers to, not what will happen, and it runs on live answers after its release. (It is exactly why it can't be the
  leakage screen, see above.)
- **Reference answer ("right answer"):** a hand label for every case where **any** of Terra / GPT-5 mini / Decision 2 says NO,
  OTHER or UNCLEAR, or where they disagree, or where Terra failed (about 31 + 53 + Decision 2's flags, expected ~100-150 cases),
  plus a random 50 of the all-agree YES cases as a sanity check. Labelled by Claude **blind** (reading the member's text and the
  question, without seeing any model's verdict), each with a one-line reason; Christian spot-checks any 10 he likes. Labels:
  YES / NO / OTHER / UNCLEAR, same meanings as the prompt.
- **Primary metric:** (1) misses: real flips (hand label NO or OTHER, plus the 2 known flips) that Decision 2 calls YES;
  (2) false flags: hand-labelled or all-agree YES cases that Decision 2 flags; (3) agreement with Terra on the 3,882 Terra cases
  with a verdict; (4) refusals or failed calls.
- **Expected effect & MDE / power, stated honestly:** false flags are well measured: with ~4,860 YES cases, a 1% rate is pinned to
  about ±0.3 points. Misses are not: there are only ~30-35 real flips, so "0 misses" means the true miss rate is **below ~10%**
  (95% upper bound, rule of three), not "never misses". Terra had the same limit when it passed B-96 (4 flags).
- **Arms:** one candidate (Decision 2) vs. the stored verdicts; m = 1. Terra is not re-run (its verdicts are stored; $0).
  Compute: one call per check, same as today.
- **Tier (protocol §6.2):** 2-like for an auditor swap: the replay is the screen; if it passes, a **fresh confirmation** on checks
  stored after the run date (about two weeks, ~1,700 checks, ~$0.15, same rule, same blind hand labels on flags/disagreements)
  must pass before the live switch. If confirmation fails, Terra stays.
- **Rerun:** first run.
- **Repeats k:** 1. Decision outputs are described as deterministic; a 50-case repeat is run once to confirm (+$0.004) and the
  number of changed verdicts is reported.
- **Cost estimate:** 4,946 checks × ~800 input tokens (stored prompts average ~700 tokens, plus the question) ≈ 4M tokens × $0.10/M
  = **about $0.40**. Hard cap **$1.00** (the script stops starting calls at the cap, using the `cost` OpenRouter reports per call).
  Hand labelling $0. Confirmation later ~$0.15. Key: experiments key. Certainty on cost: high (price is per input token only).
- **Decision rule (written before any run):** Decision 2 **passes** if all four hold:
  1. it misses **no** hand-confirmed flip and catches both known flips;
  2. it flags **at most 1%** of the YES cases (hand label where there is one, else the all-agree YES);
  3. it agrees with Terra on **at least 98%** of the Terra cases with a verdict (the bar used before);
  4. **at most 1%** of its calls fail or are refused (a refusal counts as a failure, never as YES).
  Pass + confirmation pass → recommend the swap to Christian (new `CONFIG_VERSION`, new `POLARITY_PROMPT_VERSION`, fail-open
  behaviour kept: a failed check keeps the member, as today). Fail → Terra stays; the disagreements are listed for Christian.
  If it fails only rule 1 or 2 by one or two cases, no threshold is tuned on this data; a different cut-off (for example "flag
  when P(YES) < 0.8") may be **reported as descriptive only** and would need its own fresh-sample card.
- **Side result reported either way:** how often Terra's own flags were right. Terra flags far more often than GPT-5 mini did
  (29 in 3,935, 0.7%, vs 2 in 1,009, 0.2%), half of all stored flags (16 of 31) are on the cheap shadow's GPT-6 Luna. If many Terra flags turn out
  wrong, live members are being dropped for nothing today; that would be worth knowing even if Decision 2 fails.

## Part A results (2026-12-18, run 20261218T203610Z on the PC, $0.43)

Replay: 4,946 calls, 0 failed or refused, agreement with Terra 3,864/3,882 (99.54%), with GPT-5 mini 1,008/1,009, both known flips
caught, 0 of 50 repeats changed. Blind hand labels (138 cases: every flag, disagreement and Terra failure, plus 50 random all-agree
YES; labelled before the verdicts were opened; files `labels.jsonl`, `hand_label_report.md` in the run folder, private):

| Rule | Result | Bar | |
|---|---|---|---|
| (1) misses of hand-confirmed flips | 0 of 8 (all 8 at P(YES) 0.04-0.11); Terra missed 0 of the 6 it saw | 0 | pass |
| (2) false flags on YES cases | 4 of 120 hand-YES, 0 in the 50-case sample; ~0.1% of all YES cases | <= 1% | pass |
| (3) agreement with Terra | 99.54% | >= 98% | pass |
| (4) failed or refused calls | 0 of 4,946 | <= 1% | pass |

- **Terra side result:** 15 false flags on the same 120 hand-YES cases (mostly 52-64% forecasts whose text weighs the No status quo),
  so about half of Terra's flags left a good member out of the median.
- **Grey zone:** 10 cases labelled UNCLEAR (number 53-68%, text leaning No: either a NO-probability or a slip). Terra flagged all 10,
  Decision 2 flagged 6. If all 4 it passed were real flips, it would have missed 4 of 18. One labeller; a second look would help.
- **Certainty:** low on misses (8 clear flips: "0 missed" means a miss rate probably below ~30%); good on false flags.
- **Status:** screen passed. Per the card, a fresh confirmation on checks stored after 2026-12-18 must pass before any live switch.

## Part B (added 2026-12-18 on Christian's "please do"): does each researcher figure or summary follow from its page?

_Card addition only. Runs AFTER the polarity replay (Part A). Any spend needs Christian's go. Nothing here changes what the EXP-024
arm or the live bot reads._

**In plain words.** The EXP-024 researcher writes a short block per question: a current figure, its date, a link, a quote, and a
few lines of summary. Our own code already checks one thing: is the quote really on the page ("checked on the page")? It does not
check whether the **figure and summary follow from that quote**. The weekly hand check found exactly that gap: a WHO bird-flu block
where the quote was correct but the summary stretched it into a wrong claim. Christian chose to log that kind ("stretched") apart
from invented figures. Decision 2 reads a text and answers fixed questions, so it can read the page text next to each claim and
answer "does the page support this?" at about a third of a cent per page.

**What it would be used for (if it passes):** a pointer for the weekly hand check (read the blocks it doubts first), and a count of
"stretched" claims per week. **Not** a filter: it never removes or relabels anything the forecasters see. Turning it into a filter
would be a change to the EXP-024 arm and needs its own card.

- **Input (state):** the page text our code fetched for the "checked on the page" step, plus the block's claim lines (figure + date,
  each summary sentence) and the question title. One request per block; one question per claim.
- **Question per claim (choice):** SUPPORTED (the page states it, at that date) / STRETCHED (the page has related text, but the claim
  says more than it: other date, other unit, wider scope, a trend the page does not state) / NOT_ON_PAGE (nothing on the page backs
  it) / CANNOT_TELL. Verdict = highest probability, fixed now.
- **Reference answer:** the weekly hand checks (data repo `postmortems/exp024-figure-checks.md`), each claim marked OK / stretched /
  invented by hand. "Invented" and "stretched" both count as "should be flagged".
- **Hard limit, stated up front:** pages that are paywalled, blocked (403) or need a browser have **no text to read**, so those blocks
  stay "not checked" and Decision 2 says nothing about them. In the researcher pilot that was most refusals (7 Dec: R3 9/15 right by
  hand, only 4/15 passed the quote check, mostly paywalls/403s). Expect Part B to cover well under half of the blocks.
- **Open build question (check before any spend):** is the fetched page text stored with each EXP-024 record? If yes, past blocks can
  be scored at once. If only the quote-found yes/no is stored, the build must start saving page text (private data repo; licensed
  text never in the public repo), and Part B can only score blocks from then on. Re-fetching old pages today is not allowed: the page
  may have changed since the forecast.
- **Sample size, honestly:** only **5 hand checks exist** (one stretched case). The rule below cannot be judged before about
  **20 hand-checked claims with at least 3 should-be-flagged ones**, at 5 checks a week around mid-January. Until then results are
  reported as a running tally, not as a pass/fail.
- **Pass rule (written now, judged at 20+ hand-checked claims with 3+ should-flag):** (1) it flags (STRETCHED or NOT_ON_PAGE) every
  hand-found invented or stretched claim it could read; (2) it flags at most 1 in 5 of the hand-OK claims (a pointer can afford
  some false alarms; a filter could not); (3) at most 5% failed or refused calls. Pass → use it as the hand-check pointer. Fail →
  drop Part B; the hand check carries on as today. Certainty at n≈20: low; with 3 flaggable cases, "caught all 3" only says its miss
  rate is probably below ~60%. That is enough for a pointer, not for trust.
- **Cost:** pages are roughly 5k-30k tokens, so ~$0.001-0.003 per block; ~30 blocks a week ≈ **$0.10 a week**, backfill of the blocks
  since 9 Dec (if page text is stored) ≈ $0.15. Cap $1 to the January judgment. Experiments key.
- **Leakage:** none. Everything is forward and live; no outcomes are read.

## Build
- `tools/gemini_decision_polarity.py` (Part A replay; `--dry-run`, `--limit N` smoke test, `--after YYYY-MM-DD` for the fresh
  confirmation) with offline tests `tests/test_gemini_decision_polarity.py`. Run on the PC (the stored checks live in `data/runs/`).
  No live code changes. Per-case results, the blind label sheet and the hand labels stay in the private data repo
  (`data/experiments/gemini-decision-polarity/<run>/`); only counts are in this card.
- Live switch (only after the confirmation passes and Christian's go): a small `decide()` client for `/api/v1/decisions` in
  `forecast_engine/`, `polarity_check_model` → `google/gemini-decision-2`, new `POLARITY_PROMPT_VERSION`, new `CONFIG_VERSION`,
  fail-open kept (a failed or refused check keeps the member).

## Fresh confirmation (F-32, written before it runs)
- Set: every distinct polarity check stored with a record `as_of` on or after **2026-12-19** (`--after 2026-12-19`), run on or after
  2027-01-03 (about 1,700 checks at ~125 a day). No known flips (they are in the replay). Cap $0.50.
- Same four rules as Part A, same blind hand labels (every flag, disagreement and Terra failure, plus 50 random all-agree YES).
- Honest limit: at the replay's rate (8 clear flips in 4,946) only ~3 clear flips are expected, so the confirmation mostly re-tests
  false flags and failures; the miss rate stays the weakly measured part.
- Pass → propose the live switch to Christian. Fail → Terra stays.

## Backlog rows

- **B-109** EXP-025 Gemini Decision 2: polarity check (Part A) and researcher claim check (Part B) (this card).
- **F-32** fresh confirmation of Part A (~2027-01-03).
- **F-33** Leakage screen secondary model gone (gemini-2.5-flash): replace with a pre-cutoff model and re-validate before the next
  archive backtest; Decision 2 is not allowed (release date after cutoff). $0 until a backtest is planned.
