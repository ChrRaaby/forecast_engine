# EXP-020: Researcher rerun: does a fair quote rule make R3 pass, and does it read the resolution page?

_DRAFT card, written before any build or paid call, 2026-12-09, on Christian's message of 2026-12-09 ("go ahead and draft the experiment
card", "go ahead and add the test"). Not frozen: the quote rule (decision 1 below) is Christian's choice. The paid run needs its own "go"
naming up to $3.00. No forecasts, no scores, nothing in `main.py` or the live path._

- **Date / author:** 2026-12-09, Claude (B-107; follows B-102)
- **Hypothesis:** in B-102, R3 (Sonnet 5.5 with web search) had the right figure on 9 of 15 but only 4 of 15 passed the validator. Every
  correct figure the validator refused was on a page our own fetch could not read back (paywall, 403, page changed since, value composed
  from an infobox), and none of the 15 was a made-up figure. If a quote may also be checked against the text the **search provider**
  returned for that page (not text the model wrote), R3 should reach the pass bar without letting invented figures through. Second
  question (Christian's test, from miss cards 22 and 24, tag research-findable-missed): when the resolution criteria name a page that
  shows the current value, does R3 bring that value back?
- **Change vs. baseline:** none in the reader. R3 is run exactly as in B-102 (same model, prompt, `BLOCK_RULES`, 2 searches, $0.15 and 4
  minutes per question). Two validators read the **same** answers (paired, no extra calls):
  - **Rule S** (strict, B-102 unchanged): the quote must be on the page we fetched ourselves.
  - **Rule E** (evidence): as Rule S, **or**, only when our own fetch of the cited page failed (error, 403, paywall text, timeout) or
    does not contain the quote: the quote is word for word in the text the search provider returned for that same link (Anthropic's
    cited text / result snippet, carried in the API response), and the value is in the quote. The model's own words never count as
    evidence. Pages changed since: accepted only through the provider text, and the as-of date must come from the provider text or page.
- **Question set:** 20 questions, no HOLDOUT (tournament questions, not the DEV/HOLDOUT benchmark):
  - 15 drawn as in B-102 (seed 1200, 5 per group: javascript / index / no_usable_link; "open" = outcome not due yet; questions with
    no current figure anywhere excluded by hand before any spend, with the reason saved). None of B-102's 15 questions.
  - 5 in a new group **resolution_page**: questions whose resolution criteria name one page (tracker, dashboard) that shows the value
    itself. Fixed: **46429** (EU AI Act tracker, member states with "Clear" authorities; miss card 22) and **46571** (WastewaterSCAN
    national RSV category; miss card 24). Both are resolved: the reader is asked for the value the page shows now, and the hand check
    compares it with what the page shows on the day of the run (a reading test, not a re-forecast). Plus 3 drawn pending questions of the
    same kind, picked by hand from the draw and shown to Christian with the rest.
- **Evaluation model(s) + release dates:** anthropic/claude-sonnet-5.5 via OpenRouter `/responses`, `openrouter:web_search` engine native.
- **Primary metric:** correct current figure (hand-checked in a browser on the day), accepted by the validator. Counts, per group.
- **Expected effect & MDE:** B-102 Rule S: 4 of 15 accepted and correct; by hand 9 of 15. Expected under Rule E: about 9 to 12 of 20.
  With 20 questions an exact 95% interval on 12 of 20 is 36% to 81%: this card decides "good enough to build a shadow arm card", it
  cannot measure a rate.
- **Arms:** one reader (R3); two rules on the same answers. R0, R1, R2 are dropped: in B-102 they found 1, 2 and 4 of 15 and R2 cost
  more than R3 per question.
- **Tier:** not applicable (no forecast reaches anything). A pass only leads to a separate card for a shadow arm.
- **Rerun:** follows B-102 with a new rule; fresh questions only, so B-102's answers are not re-graded after the fact.
- **Repeats k:** 1.
- **Cost estimate:** B-102 R3 cost $0.058 a question on average, $0.077 at most (OpenRouter's returned cost includes the $0.01 search
  fee). 20 x $0.06 = about $1.20; hard cap **$3.00** for the run ($0.15 a question, stop before a reserve would pass the cap). Experiments
  OpenRouter key, not the live key. Row in `budget-ledger.md`.
- **Decision rule (fixed before the run):**
  - **Step 0 (first paid question, about $0.08):** does the API response carry the provider's text for each cited link? If not, Rule E
    cannot be built honestly: stop, report, spend nothing more.
  - **Pass (Rule E):** under the caps; **no invented figure** among accepted blocks (accepted, wrong by hand, and not true on its stated
    as-of date); a correct, accepted figure on **at least 12 of 20**. At most 1 accepted figure that was true on its stated date but has
    since moved (stale), reported as such.
  - **Rule S** is reported next to it for the same answers, so the effect of the rule alone is visible.
  - **resolution_page group:** reported on its own, in counts, with 46429 and 46571 named. "Brought back the value the page shows" on
    4 or 5 of 5 is a finding for the shadow-arm card; 2 or fewer says the reader does not solve cards 22/24 and the gap stays open.
  - **Pass →** Claude drafts the shadow-arm card ("researcher block added to today's research", own go). **Fail or step 0 stop →**
    no researcher arm; the research-findable-missed gap goes back to the tally, and the next miss review notes it.

## Build (free, before the run)
- `tools/researcher_pilot.py`: `--include ID:GROUP` for fixed questions (also resolved ones), the `resolution_page` group, keep the full
  provider text per cited link in `results.jsonl` (private data repo only; at most the quote goes into public files).
- `evals/researcher_block.py`: `validate(..., evidence=...)` for Rule E, next to the unchanged strict check; offline tests, including
  "a quote only in the model's own words is refused" and "provider text for a different link is refused".
- Nothing in `main.py`, `forecast_engine/` or the live path; the provenance test does not move.

## Safety
As B-102: public links only, the guarded page opener, no prediction-market sites (no Kalshi data), page and search text treated as data.
Public repo gets counts and short quotes (under 200 characters) only.

## Results (generated)
**Step 0, 2026-12-09 ($0.062, question 46429):** Christian chose Rule E and gave a go up to $3.00 (2026-12-09). The `/responses` answer
carries only the searched links (`openrouter:web_search` item: query + source URLs) and no annotations: **no provider text**, so Rule E
cannot be built on this path. Run stopped as the card says; nothing more spent. (Side note, not a result: on 46429 R3 returned 9
"Clear" member states with a quote from the tracker page, the band the question resolved on.)

## Decision
Stopped at step 0 and superseded (Christian, 2026-12-09, "agreed"): the strict check stays as a label, not a gate, and the
researcher is tested in forecast scores as an unpublished shadow arm, EXP-024 (`EXP-024-researcher-shadow.md`). No rerun.
