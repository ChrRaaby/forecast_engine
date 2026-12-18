"""EXP-026 (B-110): Gemini 4 Neon vs Claude Sonnet 5.5 as the researcher, on the same fresh questions at the same moment.

Both readers are the live EXP-024 step (`forecast_engine.research_researcher.build`) with only the model and its prices changed, so
each figure carries the same label ("checked on the page" / "not checked"). No forecasts, no scores, nothing in the live path.

    # free: draw 5 questions per group (javascript / index / no_usable_link / resolution_page), save and print them
    poetry run python tools/neon_researcher.py --pick --data data --exclude-picks data/experiments/B-102/picks-2026-12-05.json
    # PAID (Christian's go 2026-12-18, cap $5): step 0 = --limit 1, then the rest with --skip 1
    poetry run python tools/neon_researcher.py --run --go --picks <picks.json> --limit 1
    # free, after the hand check (verdict: found / wrong / not found)
    poetry run python tools/neon_researcher.py --report --sheet <run>/sheet.csv

resolution_page = questions whose resolution link a plain download can read (kind "usable"): the page itself shows the value.
Outputs: data/experiments/EXP-026/ (private data repo). Key: OPENROUTER_API_KEY (experiments); the live key is never read.
"""
from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
import random
import sys
import time
from collections import Counter, defaultdict
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evals import source_links  # noqa: E402
from evals.replay import snapshot_from_dict  # noqa: E402
from forecast_engine import research_researcher as rr  # noqa: E402
from forecast_engine.clock import SystemClock  # noqa: E402
from forecast_engine.config import ResearcherConfig  # noqa: E402
from tools.researcher_pilot import is_number_question, pending_questions  # noqa: E402

SEED, PER_GROUP = 1200, 5
GROUPS = (*source_links.GROUPS, "resolution_page")
FIXED_EXCLUDE = {46429: "EXP-020 carded miss 22", 46571: "EXP-020 carded miss 24"}
MAX_RUN_USD = 5.00
SONNET = ResearcherConfig()  # as live in EXP-024
# OpenRouter list price 2026-12-18: $3 / $15 per M tokens (reasoning as output), $0.014 per Google search
NEON = replace(SONNET, model="google/gemini-4-neon", usd_per_m_in=3.0, usd_per_m_out=15.0, usd_per_search=0.014,
               max_cost_usd_per_q=0.20)
READERS = {"sonnet": SONNET, "neon": NEON}
RESERVE_USD = {"sonnet": 0.25, "neon": 0.35}  # worst case kept free before a reader starts
OUT_DIR = Path("experiments") / "EXP-026"
VERDICTS = ("found", "wrong", "not found", "unverified")  # unverified: no source we could read; counts as not correct
SHEET = ("question_id", "group", "type", "question", "reader", "status", "value", "as_of_date", "source_url", "quote", "label",
         "history_rows", "history_checked", "developments", "cost_usd", "over_cap", "seconds", "searches", "error",
         "checked_value", "verdict")


def group_of(kind: str) -> str | None:
    return source_links.group_of(kind) or ("resolution_page" if kind == source_links.USABLE else None)


def draw(qs, kinds: dict[int, str], exclude: set[int], seed: int = SEED, per_group: int = PER_GROUP):
    pools: dict[str, list[int]] = {g: [] for g in GROUPS}
    for q in sorted(qs, key=lambda q: q.question_id):
        g = group_of(kinds[q.question_id])
        if g and is_number_question(q):
            pools[g].append(q.question_id)
    drawn = {}
    for g, ids in pools.items():
        order = list(ids)
        random.Random(f"{seed}:{g}").shuffle(order)
        drawn[g] = sorted([i for i in order if i not in exclude][:per_group])
    return drawn, {g: len(v) for g, v in pools.items()}


def pick(data: Path, now: datetime, exclude: dict[int, str]) -> dict[str, Any]:
    qs = [q for q in pending_questions(data / "runs", now) if is_number_question(q)]
    kinds, links = source_links.classify_questions(qs)
    drawn, pool = draw(qs, kinds, set(exclude))
    by_id = {q.question_id: q for q in qs}
    rows = [{"question_id": i, "group": g, "kind": kinds[i], "type": by_id[i].question_type, "question": by_id[i].question_text,
             "links": [u for u in links if u in f"{by_id[i].resolution_criteria}\n{by_id[i].fine_print}"],
             "resolves": str(by_id[i].scheduled_resolution_time)[:10], "snapshot": by_id[i].to_dict()}
            for g in GROUPS for i in drawn[g]]
    return {"picked_at": now.isoformat(), "seed": SEED, "pool": pool, "excluded": {str(k): v for k, v in exclude.items()},
            "questions": rows}


def row_for(name: str, q: dict, calls: list, errors: list[str], seconds: float) -> dict[str, Any]:
    call = calls[0] if calls else None
    x = (call.extra if call else {}) or {}
    blk = (x.get("researcher_block") or {}).get("block")
    cur = (blk or {}).get("current") or {}
    hist = (blk or {}).get("history") or []
    status = "error" if (call is None or call.error) else "found" if cur else "nothing usable" if blk is None else "not_found"
    return {"question_id": q["question_id"], "group": q["group"], "type": q["type"], "question": q["question"], "reader": name,
            "status": status, "value": cur.get("value", ""), "as_of_date": cur.get("as_of", ""), "source_url": cur.get("url", ""),
            "quote": cur.get("quote", ""), "label": cur.get("label", ""), "history_rows": len(hist),
            "history_checked": sum(r.get("label") == rr.CHECKED for r in hist), "developments": len((blk or {}).get("developments") or []),
            "cost_usd": round(call.cost_usd or 0.0, 5) if call else 0.0, "over_cap": bool(x.get("over_cap")),
            "seconds": round(seconds, 1), "searches": x.get("searches", 0), "error": "; ".join(errors)[:200],
            "checked_value": "", "verdict": "" if cur else "not found"}


def write_sheet(path: Path, rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=SHEET)
        w.writeheader()
        w.writerows(rows)


async def run(picks: dict[str, Any], out: Path, max_usd: float, build=rr.build, clock=None) -> list[dict[str, Any]]:
    clock = clock or SystemClock()
    out.mkdir(parents=True, exist_ok=True)
    rows, spent, stopped = [], 0.0, ""
    with (out / "results.jsonl").open("w", encoding="utf-8") as fh:
        for q in picks["questions"]:
            snap = snapshot_from_dict(q["snapshot"])
            for name, cfg in READERS.items():
                if spent + RESERVE_USD[name] > max_usd:
                    stopped = f"run limit: ${spent:.3f} spent, {name} could need ${RESERVE_USD[name]:.2f} of ${max_usd:.2f}"
                    break
                t0 = time.monotonic()
                calls, _, errors = await build(snap, clock, cfg)
                row = row_for(name, q, calls, errors, time.monotonic() - t0)
                spent += sum(c.cost_usd or 0.0 for c in calls)
                fh.write(json.dumps({"row": row, "calls": [c.to_dict() for c in calls]}, ensure_ascii=False, default=str) + "\n")
                fh.flush()
                rows.append(row)
                write_sheet(out / "sheet.csv", rows)
                print(f"{q['question_id']} {q['group']} {name}: {row['status']} {row['value'][:40]!r} [{row['label']}] "
                      f"${row['cost_usd']:.4f} {row['searches']} searches {row['seconds']:.0f}s (run ${spent:.3f})")
            if stopped:
                print(stopped)
                break
    return rows


def verdict(rows: list[dict[str, Any]], other: list[dict[str, Any]], n: int = 20) -> tuple[str, list[str]]:
    """Neon earns a third EXP-024 arm: correct on >= 60% of the n questions (12 of 20; 11 of 17), >= Sonnet's count, no made-up
    figure, mean cost <= $0.15."""
    need = -(-3 * n // 5)
    ok, ok_other = sum(r["verdict"] == "found" for r in rows), sum(r["verdict"] == "found" for r in other)
    wrong = sum(r["verdict"] == "wrong" for r in rows)
    unchecked = sum(bool(r["value"]) and r["verdict"] not in VERDICTS for r in rows + other)
    cost = sum(float(r["cost_usd"]) for r in rows) / max(1, len(rows))
    why = [f"correct {ok} of {len(rows)} (needs {need})", f"Sonnet {ok_other}", f"wrong {wrong}", f"mean ${cost:.3f}"]
    if unchecked or len(rows) < n:
        return "open", why + [f"{unchecked} unchecked", f"{len(rows)} of {n} run"]
    return ("pass" if ok >= need and ok >= ok_other and wrong == 0 and cost <= 0.15 else "fail"), why


def report_lines(rows: list[dict[str, Any]]) -> list[str]:
    by = defaultdict(list)
    for r in rows:
        by[r["reader"]].append(r)
    out = ["# EXP-026: Neon vs Sonnet as the researcher", "", "Counts. With under 20 paired questions only a gap of about 5 is visible.", "",
           "| Reader | Questions | Value given | Labelled checked | Correct (hand) | Wrong (hand) | Cost mean / max | Searches mean | "
           "Seconds mean |", "|" + "---|" * 9]
    for name in READERS:
        rs = by.get(name) or []
        if rs:
            c = [float(r["cost_usd"]) for r in rs]
            out.append(f"| {name} | {len(rs)} | {sum(bool(r['value']) for r in rs)} | {sum(r['label'] == rr.CHECKED for r in rs)} | "
                       f"{sum(r['verdict'] == 'found' for r in rs)} | {sum(r['verdict'] == 'wrong' for r in rs)} | ${sum(c) / len(c):.3f} / "
                       f"${max(c):.3f} | {sum(float(r['searches']) for r in rs) / len(rs):.1f} | "
                       f"{sum(float(r['seconds']) for r in rs) / len(rs):.0f} |")
    out += ["", "| Group | " + " | ".join(f"{n}: correct / wrong / not found" for n in READERS) + " |", "|---|" + "---|" * len(READERS)]
    for g in GROUPS:
        cells = []
        for name in READERS:
            v = Counter(r["verdict"] for r in by.get(name) or [] if r["group"] == g)
            cells.append(f"{v['found']} / {v['wrong']} / {v['not found']}")
        out.append(f"| {g} | " + " | ".join(cells) + " |")
    s = {r["question_id"]: r["verdict"] == "found" for r in by.get("sonnet") or []}
    n = {r["question_id"]: r["verdict"] == "found" for r in by.get("neon") or []}
    both = set(s) & set(n)
    out += ["", f"Paired ({len(both)} questions): both correct {sum(s[q] and n[q] for q in both)}, only Neon "
                f"{sum(n[q] and not s[q] for q in both)}, only Sonnet {sum(s[q] and not n[q] for q in both)}, neither "
                f"{sum(not s[q] and not n[q] for q in both)}."]
    v, why = verdict(by.get("neon") or [], by.get("sonnet") or [], n=len({r["question_id"] for r in rows}))
    out += ["", f"Decision rule (fixed before the run): Neon **{v}** ({'; '.join(why)})."]
    return out


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = p.add_mutually_exclusive_group(required=True)
    for m in ("--pick", "--run", "--report"):
        mode.add_argument(m, action="store_true")
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--picks", type=Path)
    p.add_argument("--sheet", type=Path)
    p.add_argument("--exclude", action="append", default=[], metavar="ID:REASON")
    p.add_argument("--exclude-picks", action="append", default=[], type=Path, help="earlier picks files: their questions are left out")
    p.add_argument("--limit", type=int, default=0, help="run only the first N questions (step 0: 1)")
    p.add_argument("--skip", type=int, default=0, help="skip the first N questions (after step 0: 1)")
    p.add_argument("--max-cost", type=float, default=MAX_RUN_USD)
    p.add_argument("--go", action="store_true")
    args = p.parse_args(argv)
    now = datetime.now(timezone.utc)
    out_dir = args.data / OUT_DIR
    if args.pick:
        ex = dict(FIXED_EXCLUDE)
        for f in args.exclude_picks:
            ex.update({int(r["question_id"]): f"in {f.name}" for r in json.loads(f.read_text(encoding="utf-8"))["questions"]})
        ex.update({int(x.split(":", 1)[0]): x.partition(":")[2] for x in args.exclude})
        picks = pick(args.data, now, ex)
        out_dir.mkdir(parents=True, exist_ok=True)
        path = out_dir / f"picks-{now:%Y-%m-%d}.json"
        path.write_text(json.dumps(picks, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        print(f"candidates per group: {picks['pool']}")
        for q in picks["questions"]:
            print(f"  {q['group']:16} {q['question_id']} {q['type']}, resolves {q['resolves']}: {q['question'][:110]}")
        print(f"saved: {path}")
        return 0
    if args.report:
        rows = list(csv.DictReader(args.sheet.open(encoding="utf-8-sig", newline="")))
        lines = report_lines(rows)
        (args.sheet.parent / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return 0
    if not (args.picks and args.go):
        p.error("--run needs --picks and --go (PAID; Christian's go 2026-12-18, cap $5)")
    import dotenv

    dotenv.load_dotenv(ROOT / ".env")
    if not os.getenv("OPENROUTER_API_KEY"):
        print("OPENROUTER_API_KEY not set")
        return 2
    picks = json.loads(args.picks.read_text(encoding="utf-8"))
    qs = picks["questions"][args.skip:]
    picks = {**picks, "questions": qs[:args.limit] if args.limit else qs}
    out = out_dir / f"run-{now:%Y%m%dT%H%M%SZ}"
    asyncio.run(run(picks, out, min(args.max_cost, MAX_RUN_USD)))
    print(f"written: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
