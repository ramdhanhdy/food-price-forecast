"""Score the forecasters on the settled test questions.

Usage: python -m pangan.score [--out DIR] [--draws N] [--seed N] [--check DIR] [--jev ANSWERS --requests REQUESTS]

By default the seasonal usual rate, the recent usual rate and the statistical model are scored from
data/forecasts.csv (written by pangan.model, holds no prices), into scores.csv, comparisons.csv and calibration.csv.

With --jev the decision model is added, on the questions it answered for an unchanged request only, and all four
forecasters are compared on those same questions, into scores_jev.csv, comparisons_jev.csv and coverage_jev.csv.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DATA, FIRST_TEST_ORIGIN, FOODS, ROOT, THRESHOLDS
from .state import request_key

KEY = ["food", "origin", "question"]
COLUMNS = KEY + ["outcome", "usual_rate", "recent_rate", "p_stat", "source"]
FORECASTERS = {"seasonal": "usual_rate", "recent": "recent_rate", "stat": "p_stat", "jev": "p_jev"}
BASE_FORECASTERS = ["seasonal", "recent", "stat"]
BASE_PAIRS = [("stat", "seasonal"), ("stat", "recent")]
JEV_PAIRS = BASE_PAIRS + [("jev", "seasonal"), ("jev", "recent"), ("jev", "stat")]
COMPARISON_COLUMNS = ["food", "question", "forecaster", "baseline", "n", "events", "blocks",
                      "diff", "lo90", "hi90", "skill", "verdict"]
EXCLUSIONS = ["no_answer", "error", "input_changed", "unverifiable"]
BINS = [0, 0.05, 0.1, 0.2, 0.3, 0.5, 1.0]
BLOCK_WEEKS = 4        # questions are resampled in 4-week blocks, because weekly 14-day periods overlap
DRAWS = 20000
SEED = 7
MIN_EVENTS = 10        # a verdict needs at least this many "yes" and this many "no" outcomes
DECIMALS = 6
CHECK_TOLERANCE = 1e-5


class ScoreError(Exception):
    """The inputs cannot be scored as they are."""


def load() -> pd.DataFrame:
    """Every settled test question with all three key-free forecasts. Nothing is dropped or filled in."""
    try:
        forecasts = pd.read_csv(DATA / "forecasts.csv", usecols=COLUMNS, parse_dates=["origin"])
    except ValueError as error:
        raise ScoreError(f"forecasts.csv: {error}") from None
    repeated = forecasts[forecasts.duplicated(KEY)]
    if len(repeated):
        raise ScoreError(f"forecasts.csv: {len(repeated)} repeated question keys, first {tuple(repeated.iloc[0][KEY])}")
    settled = forecasts[(forecasts["origin"] >= FIRST_TEST_ORIGIN) & forecasts["outcome"].notna()]
    if settled.empty:
        raise ScoreError("forecasts.csv: no settled test questions")
    data = settled.sort_values(KEY, ignore_index=True)
    if not data["outcome"].isin([0, 1]).all():
        raise ScoreError("forecasts.csv: outcomes must be 0 or 1")
    for column in (FORECASTERS[name] for name in BASE_FORECASTERS):
        bad = ~data[column].between(0, 1)          # a missing value is not between either
        if bad.any():
            first = data.loc[bad].iloc[0]
            raise ScoreError(f"{bad.sum()} settled test questions have a missing or impossible {column}, "
                             f"first {(first['food'], first['origin'].date().isoformat(), first['question'])}")
    if not data["source"].isin(["model", "usual_rate"]).all():
        raise ScoreError("forecasts.csv: source must be model or usual_rate")
    # blocks follow the question dates of the whole test, so a partial subset keeps the same calendar blocks
    data["block"] = data["origin"].rank(method="dense").astype(int).sub(1) // BLOCK_WEEKS
    return data


def _jsonl(path: Path):
    with path.open(encoding="utf-8") as lines:
        for number, line in enumerate(lines, 1):
            try:
                yield json.loads(line)
            except json.JSONDecodeError as error:
                raise ScoreError(f"{path.name}: line {number}: {error}") from None


def _record_problem(record: dict, request: dict | None) -> str:
    """Why an answer record cannot be used; empty when it answers exactly the current request."""
    if record.get("error"):
        return "error"
    if not record.get("answers"):
        return "no_answer"
    if not record.get("request_sha256"):
        return "unverifiable"
    if request is None or request_key(request, record.get("model")) != record["request_sha256"]:
        return "input_changed"
    return ""


def add_jev(data: pd.DataFrame, answers_path: Path, requests_path: Path) -> pd.DataFrame:
    """`data` with p_jev where the unchanged request was answered; `excluded` says why the rest have none."""
    requests = {}
    for request in _jsonl(requests_path):
        pair = (request["food"], request["origin"])
        if pair in requests:
            raise ScoreError(f"{requests_path.name}: two requests for {pair}")
        requests[pair] = request
    answered, problems, models = {}, {}, set()
    for record in _jsonl(answers_path):
        pair = (record["food"], record["origin"])
        problem = _record_problem(record, requests.get(pair))
        problems.setdefault(pair, set()).add(problem)
        if problem:
            continue
        for question in requests[pair]["questions"]:
            answer = record["answers"].get(question) or {}
            if answer.get("type") != "noul" or answer.get("noul") is None:
                continue
            chance, key = answer["noul"], (*pair, question)
            if not 0 <= chance <= 1:
                raise ScoreError(f"{answers_path.name}: impossible probability {chance} for {key}")
            if answered.setdefault(key, chance) != chance:
                raise ScoreError(f"{answers_path.name}: conflicting answers for {key}")
            models.add(record["model"])
    if len(models) > 1:
        raise ScoreError(f"{answers_path.name}: answers from several models cannot be scored as one: {sorted(models)}")

    chances, excluded = [], []
    for key in zip(data["food"], data["origin"].dt.strftime("%Y-%m-%d"), data["question"]):
        chance = answered.get(key)
        chances.append(np.nan if chance is None else chance)
        if chance is not None:
            excluded.append("")
            continue
        seen = problems.get(key[:2], set())
        # a usable record that lacks this question is a missing answer, whatever else the file holds
        reason = "no_answer" if "" in seen else next((r for r in ("input_changed", "unverifiable", "error") if r in seen), "no_answer")
        excluded.append(reason)
    return data.assign(p_jev=chances, excluded=excluded)


def brier(data: pd.DataFrame, column: str) -> float:
    return float(((data[column] - data["outcome"]) ** 2).mean())


def compare(rows: pd.DataFrame, forecaster: str, baseline: str, draws: int = DRAWS, seed: int = SEED) -> dict:
    """Brier of the forecaster minus Brier of the baseline on the same questions; below zero is better.

    The 90% interval resamples whole blocks of question dates, so foods and questions sharing a date stay together.
    """
    column, base_column = FORECASTERS[forecaster], FORECASTERS[baseline]
    outcome = rows["outcome"]
    gain = (rows[column] - outcome) ** 2 - (rows[base_column] - outcome) ** 2
    blocks = gain.groupby(rows["block"]).agg(["sum", "size"])
    picks = np.random.default_rng(seed).integers(0, len(blocks), size=(draws, len(blocks)))
    means = blocks["sum"].to_numpy()[picks].sum(axis=1) / blocks["size"].to_numpy()[picks].sum(axis=1)
    low, high = (float(v) for v in np.quantile(means, [0.05, 0.95]))
    events = int(outcome.sum())
    if min(events, len(rows) - events) < MIN_EVENTS:
        verdict = "insufficient_events"
    else:
        verdict = "better" if high < 0 else "worse" if low > 0 else "unclear"
    base = brier(rows, base_column)
    return {"forecaster": forecaster, "baseline": baseline, "n": len(rows), "events": events, "blocks": len(blocks),
            "diff": float(gain.mean()), "lo90": low, "hi90": high,
            "skill": 1 - brier(rows, column) / base if base > 0 else np.nan, "verdict": verdict}


def groups(data: pd.DataFrame):
    """All questions together, then each food and question."""
    yield "all", "all", data
    for (food, question), rows in data.groupby(["food", "question"]):
        yield food, question, rows


def tables(data: pd.DataFrame, forecasters: list[str], pairs: list[tuple[str, str]],
           draws: int, seed: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    scores, comparisons = [], []
    for food, question, rows in groups(data) if len(data) else ():
        scores.append({"food": food, "question": question, "n": len(rows), "events": int(rows["outcome"].sum()),
                       "came_true": float(rows["outcome"].mean()),
                       **{f"brier_{name}": brier(rows, FORECASTERS[name]) for name in forecasters}})
        comparisons += [{"food": food, "question": question, **compare(rows, name, base, draws, seed)}
                        for name, base in pairs]
    score_columns = ["food", "question", "n", "events", "came_true"] + [f"brier_{name}" for name in forecasters]
    return pd.DataFrame(scores, columns=score_columns), pd.DataFrame(comparisons, columns=COMPARISON_COLUMNS)


def calibration(data: pd.DataFrame, forecasters: list[str]) -> pd.DataFrame:
    """Per forecaster and range of stated chances: how often it happened."""
    parts = []
    for name in forecasters:
        column = FORECASTERS[name]
        bins = pd.cut(data[column], BINS, labels=False, include_lowest=True).rename("bin")
        part = data.groupby(bins).agg(n=("outcome", "size"), events=("outcome", "sum"),
                                      mean_forecast=(column, "mean"), observed=("outcome", "mean")).reset_index()
        codes = part.pop("bin").astype(int)
        part.insert(0, "forecaster", name)
        part.insert(1, "bin_lo", [BINS[c] for c in codes])
        part.insert(2, "bin_hi", [BINS[c + 1] for c in codes])
        parts.append(part.astype({"events": int}))
    return pd.concat(parts, ignore_index=True)


def coverage(data: pd.DataFrame) -> pd.DataFrame:
    """How many settled test questions have a usable Jev answer, and why the others do not."""
    out = []
    for food, question, rows in groups(data):
        counts = rows["excluded"].value_counts()
        out.append({"food": food, "question": question, "n_total": len(rows), "n_matched": int(counts.get("", 0)),
                    **{reason: int(counts.get(reason, 0)) for reason in EXCLUSIONS}})
    return pd.DataFrame(out)


def pair_violations(data: pd.DataFrame, column: str) -> int:
    """Times a larger rise was given a higher chance than a smaller rise of the same food on the same date."""
    wide = data.pivot_table(index=["food", "origin"], columns="question", values=column)
    count = 0
    for food, rows in wide.groupby(level="food"):
        rises = [key for key, t in sorted(THRESHOLDS[FOODS[food][2]].items(), key=lambda item: item[1]) if t > 0]
        for low, high in zip(rises, rises[1:]):
            if low in rows and high in rows:
                count += int((rows[high] > rows[low] + 1e-9).sum())
    return count


def check(out: Path, tracked: Path, names: list[str]) -> list[str]:
    """Differences between the files just written and the same files in `tracked`, numbers within a small tolerance."""
    problems = []
    for name in names:
        if not (tracked / name).is_file():
            problems.append(f"{name}: not found in {tracked}")
            continue
        try:
            pd.testing.assert_frame_equal(pd.read_csv(out / name), pd.read_csv(tracked / name), check_dtype=False,
                                          check_exact=False, rtol=0, atol=CHECK_TOLERANCE)
        except AssertionError as error:
            problems.append(f"{name}: {error}")
    return problems


def _write(out: Path, frames: dict[str, pd.DataFrame]) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for name, frame in frames.items():
        frame.round(DECIMALS).to_csv(out / name, index=False)
    return list(frames)


def score_key_free(data: pd.DataFrame, out: Path, draws: int, seed: int) -> list[str]:
    scores, comparisons = tables(data, BASE_FORECASTERS, BASE_PAIRS, draws, seed)
    written = _write(out, {"scores.csv": scores, "comparisons.csv": comparisons,
                           "calibration.csv": calibration(data, BASE_FORECASTERS)})
    print(scores.round(4).to_string(index=False))
    print("\nall questions together:")
    print(comparisons[comparisons["food"] == "all"].round(4).to_string(index=False))
    print("\nlarger rise given a higher chance than a smaller one: stat", pair_violations(data, "p_stat"))
    return written


def score_with_jev(data: pd.DataFrame, answers: Path, requests: Path, out: Path, draws: int, seed: int) -> list[str]:
    data = add_jev(data, answers, requests)
    covered = coverage(data)
    matched = data[data["excluded"] == ""]
    forecasters = BASE_FORECASTERS + ["jev"]
    scores, comparisons = tables(matched, forecasters, JEV_PAIRS, draws, seed)
    written = _write(out, {"scores_jev.csv": scores, "comparisons_jev.csv": comparisons, "coverage_jev.csv": covered})
    total = covered.iloc[0]
    print(f"Jev answers to unchanged requests: {total['n_matched']} of {total['n_total']} questions | excluded:",
          ", ".join(f"{reason} {total[reason]}" for reason in EXCLUSIONS))
    if matched.empty:
        print("no question has a Jev answer to its unchanged request: coverage_jev.csv written, score tables are empty")
        return written
    print(scores.round(4).to_string(index=False))
    print("\nall matched questions together:")
    print(comparisons[comparisons["food"] == "all"].round(4).to_string(index=False))
    print("\ncalibration on matched questions:")
    print(calibration(matched, forecasters).round(3).to_string(index=False))
    print("\nlarger rise given a higher chance than a smaller one: jev", pair_violations(matched, "p_jev"),
          "| stat", pair_violations(matched, "p_stat"))
    print("correlation of jev with the seasonal rate it was given:", round(float(matched["p_jev"].corr(matched["usual_rate"])), 3),
          "| with stat:", round(float(matched["p_jev"].corr(matched["p_stat"])), 3))
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pangan.score", description="Score the settled test questions.")
    parser.add_argument("--out", type=Path, default=ROOT / "results", help="directory for the score files")
    parser.add_argument("--draws", type=int, default=DRAWS, help="bootstrap draws")
    parser.add_argument("--seed", type=int, default=SEED, help="bootstrap seed")
    parser.add_argument("--check", type=Path, metavar="DIR", help="compare the files written with those in DIR")
    parser.add_argument("--jev", type=Path, metavar="ANSWERS", help="Jev answers (jsonl); needs --requests")
    parser.add_argument("--requests", type=Path, help="current requests (jsonl) the Jev answers must match")
    args = parser.parse_args(argv)
    if (args.jev is None) != (args.requests is None):
        parser.error("--jev and --requests go together")
    if args.check and args.check.resolve() == args.out.resolve():
        parser.error("--check compares --out with another directory; pass a different --out")
    try:
        data = load()
        print("questions settled:", len(data), "|", data["origin"].min().date(), "to", data["origin"].max().date())
        print("stat forecasts that fell back to the usual rate:", int((data["source"] == "usual_rate").sum()))
        if args.jev:
            written = score_with_jev(data, args.jev, args.requests, args.out, args.draws, args.seed)
        else:
            written = score_key_free(data, args.out, args.draws, args.seed)
    except (ScoreError, OSError) as error:
        print(f"score: {error}", file=sys.stderr)
        return 1
    if args.check:
        problems = check(args.out, args.check, written)
        for problem in problems:
            print(f"score: differs from {args.check}: {problem}", file=sys.stderr)
        if problems:
            return 1
        print(f"\nmatches {args.check}: {', '.join(written)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
