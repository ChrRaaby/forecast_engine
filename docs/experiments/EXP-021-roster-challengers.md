# Roster challengers for the Feb 2027 swap window: three cards (EXP-021, EXP-022, EXP-023)

_Drafted 2026-12-09 by Claude (PC), for Christian, who asked for cards for the new models and a look at Gemini 4 Neon. Written BEFORE any build or run. IDs are draft: re-check at freeze (EXP-019 was the last one used). Parent item: B-96(b)/(c). Nothing is built or switched on by this file._

## In plain words

Our roster picks swap only at fixed windows (next: early Feb 2027, B-96). To decide a swap then, we need each newcomer's answers on the
same live questions as the model it would replace, so we can recompute the roster median with the newcomer in place of the old model.
A newcomer cannot be replayed on questions opened before its release (protocol T1), so the only honest test is a **forward shadow**: the
newcomer answers every new tournament question beside the live roster, on the same research, and its answer is never published. Gemini 4
Carbon already runs this way (since 2026-11-15). These three cards add the same kind of arm for three more models.

| Card | Newcomer (listed) | Would replace | Price in/out per M | Real cost per answer (est.) |
|---|---|---|---|---|
| EXP-021 | openai/gpt-6.2-sol (2026-11-17) | gpt-6.1-sol | $2 / $10 (same) | ~$0.015 (6.1 Sol measured $0.0145) |
| EXP-022 | qwen/qwen4-max (2026-11-16) | qwen3.8-max-0902 | $1.43 / $4.28 (30% lower) | ~$0.015 (3.8 Max measured $0.021) |
| EXP-023 | google/gemini-4-neon (2026-11-18) | gemini-3.1-pro-preview, beside Carbon | $3 / $15 | ~$0.03 standard, ~$0.02 on flex |

"Real cost per answer" is the measured average of the model it replaces in our own run records (190 Carbon, ~100 per roster model),
scaled by the price ratio. Certainty: **medium**. Token use of a new model can differ by a factor of 1.5 either way (reasoning models
vary), and the catalogue's "$0.08 per call" figures are a deliberately pessimistic 12k-in/6k-out guess, about 4x too high.

## Gemini 4 Neon: what I could and could not find out

- **Facts (OpenRouter list, read 2026-12-09):** listed 2026-11-18; $3/$15 per M; 1M-token context; reasoning supported. The vendor
  description calls it "fast, mid-priced ... built for coding and agentic work". Carbon is described as "a frontier Gemini 4 model for
  coding, agentic and complex reasoning", Argon as the "flagship reasoning model". Hydrogen is "the high-efficiency workhorse".
- **What that means (judgement):** the description says nothing about forecasting quality, and I found no benchmark. Neon sits between
  Hydrogen ($1.5/$7.5) and Carbon ($4/$20) in price. It is **25% cheaper than Carbon but 25-50% dearer than the Gemini 3.1 Pro it
  would replace**, so it only earns a slot if it is about as good as Carbon at a lower price, or better than 3.1 Pro by enough to be worth
  the extra. A plain upgrade case ("Neon instead of 3.1 Pro at the same cost") does not exist.
- **Gemini 4 Hydrogen** ($1.5/$7.5, slightly cheaper than 3.1 Pro): I would **not** add it. It is the "cheap and fast" tier, so it
  competes with Gemini 3.5 Flash-Lite in the cheap shadow, not with a frontier slot, and Neon already tests whether a mid tier is enough.
  If Neon looks as good as Carbon, Hydrogen is the next cheaper step to try, after the swap window.
- **Argon** ($4/$20, listed 2026-10-13) is older and as dear as Carbon; skip.
- Christian is cost-sensitive, so the most useful question for Google is not "is Neon good" but "**is Neon as good as Carbon**": if yes,
  Neon is the cheaper way to get a Gemini 4 model into the roster, and Carbon's flex arm can be stopped.

## Shared design (all three cards)

- **Question set:** every tournament question from the go-live date, about 4-5 a day (live key: 30 questions in the last 7 days), same
  base research as the live question, same moment as the live roster. No DEV/HOLDOUT split is touched; HOLDOUT is not used.
  Expected size by 2027-01-31 if started 2026-12-12: about 200-230 questions asked, of which only some will have resolved by early Feb
  (the share is unknown to me; Carbon's resolved count is the planning guide, and the F-xx look will state it).
- **Config:** the same shape as `challenger-gemini-4-carbon` in `forecast_engine/config.py`: the live roster with the one newcomer as a
  single forecaster, `min_successful_forecasters=1`, unpublished, in `CHALLENGER_SHADOWS`. Needs a `config` hash entry in
  `tests/test_go_live.py` and a `code_versions.json` line; `CONFIG_VERSION` unchanged because nothing published changes.
- **Primary metric (swap check, protocol T11 pairing):** per question, log score of the **roster median with the newcomer in place of the
  old model** minus the log score of the live roster median, on the same questions. Binary first; numeric and multiple choice reported
  separately with their own n.
- **No-harm bar (B-96(c), decided 2026-11-12):** a like-for-like swap passes if the newcomer is **not worse than 1 baseline point (0.02 log
  per question)**, tested one-sided at 95%. Adopt means "may replace the old model in the Feb window"; it is then a roster swap with a new
  `CONFIG_VERSION` and an era split. A "this model is better" claim, or a swap that raises cost, goes through protocol §6 instead.
- **Power, stated honestly:** at the protocol's illustration SD of 0.06 in score differences, N=100 resolved shared questions gives an MDE of
  about 0.017. The roster median moves less than a single member (four other models stay), so the SD of the median difference is probably
  well below a single model's, which helps. That is a planning guess; the report prints the measured SD. If the CI is too wide to show
  "not worse than 0.02", the result is **inconclusive and the old model stays**.
- **Arms and CI level:** one candidate arm per card, baseline = the live roster median, so m=1 per card (95% one-sided). Reading three cards
  together is three tests; I would apply a Bonferroni split (m=3, one-sided 98.3%) only if more than one is announced as a win. Stated here
  so it is fixed before results.
- **Tier:** 1 = confirm while live (unpublished shadow, no live change).
- **Rerun:** first run for all three.
- **Repeats k:** 1 per question (as Carbon). Single-run noise is paid for by the paired design and N, not by repeats.
- **Release-date check (T1):** the shadow only forecasts questions whose as-of date is after the release date of its model. Live forecasting
  is always after, so this is satisfied by construction; the existing eligibility filter will refuse any other case.
- **Stop rule:** each arm stops on 2027-02-15 (after the swap check) or earlier if its cost per answer runs above 2x the estimate, if
  more than 20% of its calls fail, or if the model is retired.

## EXP-021: GPT-6.2 Sol in place of GPT-6.1 Sol

- **Date / author:** 2026-12-09, Claude, for Christian.
- **Hypothesis:** 6.2 Sol is "an upgrade to GPT-6.1 Sol" from the same vendor at an identical price ($2/$10), so it should be at least
  as good as 6.1 Sol. This is the cheapest and most likely swap on the list. Evidence: OpenRouter description and price (read 2026-12-09).
  Certainty it is not worse: **medium**; newer models sometimes forecast worse (more confident, less calibrated), which is why we test.
- **Change vs. baseline:** `openai/gpt-6.2-sol` replaces `openai/gpt-6.1-sol` in the median recomputation. Config hash: after build.
- **Evaluation model + release:** openai/gpt-6.2-sol, listed 2026-11-17 (6.1 Sol: 2026-09-29).
- **Primary metric:** as shared. **Decision rule:** pass the no-harm bar and no fail-rate problem → propose the swap for the Feb window
  (a recommendation to Christian, not an automatic swap). Fails or inconclusive → 6.1 Sol stays; re-test once if OpenAI ships a further
  Sol revision.
- **Cost estimate:** ~$0.015 × ~215 questions = **about $3.2** to 2027-01-31 (range $2.5-$5). Certainty: medium.
- **MDE:** see shared section.

## EXP-022: Qwen4 Max in place of Qwen3.8 Max

- **Date / author:** 2026-12-09, Claude, for Christian.
- **Hypothesis:** Qwen4 Max is "the flagship in Alibaba's Qwen4 series" at 30% lower per-token price than Qwen3.8 Max, so it could be
  better, cheaper, or both. Whether it reasons for more tokens (its description says reasoning is on by default) decides if it is
  really cheaper per answer; the first week's measured cost answers that. Certainty it is as good: **low-medium**: this is a different
  generation, not a patch, and we have no forecasting evidence for it.
- **Change vs. baseline:** `qwen/qwen4-max` replaces `qwen/qwen3.8-max-0902`. Config hash: after build.
- **Evaluation model + release:** qwen/qwen4-max, listed 2026-11-16 (3.8 Max: 2026-09-03). OpenRouter host list not yet checked for
  Qwen4 Max; the served-model alert (B-94) will report hosts once it runs. Qwen3.8 Max's host mix also matters: a swap changes it.
- **Decision rule:** as EXP-021. If it passes **and** costs less per answer than 3.8 Max, the swap is a saving and a no-harm swap. If it passes
  but costs more, it is a pricier swap and goes through protocol §6.
- **Cost estimate:** ~$0.015 × ~215 = **about $3.2** (range $2.5-$6). Certainty: medium-low (token use unknown).

## EXP-023: Gemini 4 Neon beside Carbon, in place of Gemini 3.1 Pro

- **Date / author:** 2026-12-09, Claude, for Christian, who asked to look at Neon.
- **Hypothesis:** Neon is a cheaper way into the Gemini 4 generation than Carbon. Specifically: Neon's score is within 0.02 log of Carbon's on
  the same questions, and its median-swap score is not worse than the live roster's (3.1 Pro). Evidence for it: price tier only
  (see "what I could and could not find out" above). **Certainty that this holds: low.** Vendor positioning ("coding and agentic") points
  away from forecasting. If Neon is worse than Carbon but better than 3.1 Pro, we learn that the generation, not just the tier, helps.
- **Change vs. baseline:** `google/gemini-4-neon` as a single forecaster on the base research, same shape as the Carbon challenger but on the **standard tier** (built 2026-12-09 as `challenger-gemini-4-neon`, config hash 1479fae90771; flex for Neon is not confirmed on OpenRouter, so not used). EXP-021's arm is `challenger-gpt-6.2-sol` (d30f58c6d534). EXP-022 (Qwen4 Max) is **not built** (Christian, 2026-12-09: skip the top models, follow the recommendations).
- **Evaluation model + release:** google/gemini-4-neon, listed 2026-11-18.
- **Arms:** Neon vs. live roster median (as shared), **and** Neon vs. Carbon paired on the same questions (descriptive, no adoption
  decision by itself). Compute-matched control: not needed, one call per question as Carbon.
- **Decision rule:** adopt-candidate for the swap window if Neon passes the no-harm bar against the live median **and** is within 0.02 log of
  Carbon (so we can pick the cheaper of the two). If Neon passes but Carbon is better by more than 0.02, the Feb choice is Carbon or 3.1 Pro
  on price, as already planned. If both pass, the cheaper per answer wins, and Carbon's arm stops.
- **Cost estimate:** ~$0.03 standard, ~$0.02 on mostly-flex × ~215 = **about $6** (range $5-$9) on the standard tier. Certainty: medium-low. Carbon's measured
  $0.039 per answer includes cheaper-price weeks (before the 1 Dec doubling); Neon at $3/$15 should land below Carbon's current cost.

## Cost and budget, plainly

- **All three together: about $11-15 by 2027-01-31** (range $9-$20), or about $0.25-0.30 a day on top of today's.
- **Which key pays:** the experiments key ($119 of $250 used, $1.66 a day on the 21:16 reading, limit around 2027-02-25 at that pace; the pace may be higher now, so recheck at build). The three arms bring that limit forward by about a week.
- **The real money constraint is the OpenRouter account itself:** the cost check on 2026-12-09 measured about $73 left at $4.41 a day, so it runs out around
  25 Dec even without these arms (my earlier $78 and $2.37 a day were an older reading and are wrong). Three more arms add about $0.30 a day: about $4.7 a day,
  out around 24 Dec, one day sooner. A top-up is needed before Christmas regardless; the cost-watch alert already warns about it (B-106).
- **Cheaper options, if you want them:** run only EXP-021 and EXP-023 (about $8-10), or start each arm one month later (about $5-7 less, but then the
  Feb check has about 100 fewer questions and will probably be inconclusive). I would not do the second; thin data is how you pay for a test and get no answer.

## My recommendation (judgement)

1. **Start EXP-021 and EXP-023 now,** EXP-022 optional. 6.2 Sol is the likeliest free upgrade; Neon is the only model that could make the Google slot
   cheaper than Carbon.
2. **Qwen4 Max is the one I would drop first if cost matters:** it is the weakest case for a quality gain (we have no evidence), though it
   might be a saving. Its worth is mostly "30% cheaper per token", about $1 over the season. Not a big prize.
3. **Do not start a new arm for Gemini 4 Hydrogen or GPT-6.2 Astra** ($8/$40, 4x the Sol slot): both fail the cost-sensitive test before any quality test.
4. **None of the arms can replace the live roster before early Feb 2027**, and some will end inconclusive at about 100-150 resolved questions.
   The honest expected outcome is: 6.2 Sol passes, Neon and Qwen4 Max are a coin flip.

## Build brief (for a PC thread on Christian's OK; Sonnet 5.5)

Shared checkout rules: never switch branches or create worktrees; work on main; `git add` your own files only; `pull --rebase` before push (no stash); push only
after Christian's OK; check `git log origin/main..HEAD`. Build in a separate clone.

1. Add three entries to `CHALLENGER_SHADOWS` in `forecast_engine/config.py`, same shape as `challenger-gemini-4-carbon`; names
   `challenger-gpt-6.2-sol`, `challenger-qwen4-max`, `challenger-gemini-4-neon`.
2. Add their config hashes to `tests/test_go_live.py`; add the `code_versions.json` line the provenance test prints. `CONFIG_VERSION` unchanged.
3. Check `tests/test_flex_tier.py` (it asserts which shadows use flex: allow Neon only if Christian chose flex).
4. Check the model IDs with `poetry run python tools/check_models.py`; add the three models to `tools/model_catalog.py`'s role list so the monthly check tracks them.
5. Run `poetry run pytest`, wait for CI, then Christian's OK before merge. The first run adds three shadow answers per question (about +$0.06 a question).
6. Add a follow-up F-xx (~2027-01-15) to read per-arm cost, fail rate and resolved count, and one for the Feb window swap check.

## Results (generated)
## Decision
