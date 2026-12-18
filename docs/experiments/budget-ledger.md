# Experiment spend ledger

Frontier-model experiment budget: **$180**, approved by Christian 2026-10-07 (ADR-0009 amendment), on top of the $100 PoC.
Every run that spends money adds a row (tools append automatically). Costs are OpenRouter-reported.

| Date | Experiment | Run | What | Calls | Cost | Cumulative | Left of $180 |
|---|---|---|---|---|---|---|---|
| 2026-10-07 | EXP-005 | 20261007T215557Z-pilot | protocol pilot, arms B/C, openai/gpt-6.1-sol, openai/gpt-6-luna, 10 questions (unscored) | 60 | $0.666 | $0.666 | $179.33 |
| 2026-10-08 | EXP-005 | benchmark-forward (planned) | forward test on 11 benchmark questions, arms A/B/C, gpt-6.1-sol + gemini-3.1-pro-preview, k=1; **hard cap $5** (actual cost added as its own row after the run) | 0 | $0.000 | $0.666 | $179.33 |
| 2026-10-08 | EXP-005 | 20261008T211403Z | benchmark-forward, 11 questions, arms A/B/C, openai/gpt-6.1-sol, google/gemini-3.1-pro-preview, k=1 (research incl.) | 98 | $1.972 | $2.638 | $177.36 |
| 2026-11-07 | EXP-002 | 20261107T225241Z | EXP-002 screen (cheap config, booked by hand: the tool crashed on the ledger before this fix), 88 binary records × 2 arms + polarity audit; verdict GO LIVE (no-harm) | 1056 | $1.446 | $4.084 | $175.92 |
| 2026-11-09 | EXP-012 | (planned) | market matcher, one cheap judge call per record (~590 records + weekly top-ups); **hard cap $5** (actual cost added as its own row after the run) | 0 | $0.000 | $4.084 | $175.92 |
| 2026-11-09 | B-79 | 20261109T211141Z | B-79 drift check, 88 binary records (88 with reused arm A), cheap config | 264 | $0.550 | $4.634 | $175.37 |
| 2026-11-09 | EXP-012 | 20261109T211634Z | market matcher, judge google/gemini-3.5-flash-lite, 6 binary records (step 1b, draft table) | 6 | $0.006 | $4.640 | $175.36 |
| 2026-11-09 | B-32 | 20261109T210025Z | A/A replay, 89 binary records × 2, cheap config | 534 | $1.190 | $5.830 | $174.17 |
| 2026-11-09 | EXP-012 | 20261109T212543Z | market matcher, judge google/gemini-3.5-flash-lite, 161 binary records (step 1b, draft table) | 86 | $0.077 | $5.907 | $174.09 |
| 2026-11-09 | EXP-012 | 20261109T212544Z | market matcher, judge google/gemini-3.5-flash-lite, 161 binary records (step 1b, draft table) | 29 | $0.026 | $5.933 | $174.07 |
| 2026-11-09 | EXP-012 | 20261109T212634Z | market matcher, judge google/gemini-3.5-flash-lite, 161 binary records (step 1b, draft table) | 1 | $0.001 | $5.934 | $174.07 |
| 2026-11-09 | B-32 | 20261109T215614Z | A/A replay, 28 binary records × 2, frontier config | 280 | $4.470 | $10.404 | $169.60 |
| 2026-11-12 | B-95 | 20261112T221755Z | research-noise test, 30 binary questions × 3 forecasts, 2 research fetches each (60 AskNews calls), cheap config | 270 | $0.754 | $11.158 | $168.84 |
| 2026-11-15 | EXP-015 | (planned) | number check range-calibrated-2026-11-14 vs live prompt, 102 numeric/discrete tournament records × 2 arms, cheap config, DeepSeek pinned; est. $2.52, **hard cap $5** (actual cost added as its own row by the tool after the run) | 0 | $0.000 | $11.158 | $168.84 |
| 2026-11-15 | EXP-016 | (planned) | number check per-value-discrete-2026-11-15 vs live prompt, 22 discrete tournament records (≤ 25 values) × 2 arms, cheap config, DeepSeek pinned; est. $0.54, **hard cap $3** (actual cost added as its own row by the tool after the run) | 0 | $0.000 | $11.158 | $168.84 |
| 2026-11-15 | EXP-015 | 20261115T201603Z | number check range-calibrated-2026-11-14, 102 numeric/discrete records × 2 arms, cheap config, hosts pinned {'deepseek/deepseek-v4.1-flash': 'wafer'} | 612 | $1.670 | $12.828 | $167.17 |
| 2026-11-15 | EXP-016 | 20261115T203650Z | number check per-value-discrete-2026-11-15, 22 numeric/discrete records × 2 arms, cheap config, hosts pinned {'deepseek/deepseek-v4.1-flash': 'wafer'} | 132 | $0.420 | $13.248 | $166.75 |
| 2026-11-23 | F-18 | 20261123T222244Z | prompt check dates-yes-2026-11-07, 121 binary records (0 with reused arm A), cheap config | 726 | $1.726 | $14.974 | $165.03 |
| 2026-12-07 | B-102 | 20261205T215654Z, 20261205T215747Z, 20261206T004844Z, 20261207T202444Z | researcher pilot, 4 readers × 15 questions (R3 via OpenRouter incl. search fee; R2 booked incl. Google queries at $0.014) | 60 | $2.096 | $17.070 | $162.93 |
| 2026-12-09 | EXP-020 | step0-46429 | step 0: one R3 call (Sonnet 5.5 + web search) to see whether the API returns the provider's text; it does not, run stopped | 1 | $0.062 | $17.132 | $162.87 |
| 2026-12-18 | EXP-026 | 20261218T202938Z, 20261218T203023Z | Neon vs Sonnet researcher, 2 readers × 17 questions via OpenRouter incl. search fees | 34 | $3.048 | $20.180 | $159.82 |

## EXP-008 research desk: separate line, $50 from the $100 PoC

Christian, 2026-11-01 (F-14 decision 5); outside the $300 season cap and the $180 frontier budget. Booked cost counts Google's
grounding fee at list price ($0.014 per search query); "real" is what is actually paid (Google's fee is $0 while the project stays
inside its 5,000 free queries a month). Add one row a month from the monitor (OpenRouter) and the Google billing report.
**Christian, 2026-11-11 (F-20): real spend counts against the $50; booked is shown beside it.**

| Date | What | Booked | Real (est.) | Real cumulative | Left of $50 |
|---|---|---|---|---|---|
| 2026-11-07 | B-70 pilot (PC): 5 arm-runs, 15 searches, critic + Gemini only, no forecasts | $0.516 | ~$0.03 (grounding inside the free tier) | ~$0.03 | ~$49.97 |
