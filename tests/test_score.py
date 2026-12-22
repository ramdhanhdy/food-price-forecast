import json

import numpy as np
import pandas as pd
import pytest

from pangan import score
from pangan.state import request_key

MODEL = "jev-test"
QUESTIONS = ("up5", "up10")
ORIGINS = [d.date().isoformat() for d in pd.date_range("2021-01-04", periods=40, freq="W-MON")]


def forecast_rows():
    """40 weeks of two egg questions; up5 comes true every second week, up10 every fourth."""
    return pd.DataFrame([{"food": "telur_ayam", "origin": origin, "question": question,
                          "outcome": float(week % (2 if question == "up5" else 4) == 0),
                          "usual_rate": 0.3, "recent_rate": 0.2, "p_stat": 0.25, "source": "model"}
                         for week, origin in enumerate(ORIGINS) for question in QUESTIONS])


@pytest.fixture
def data_dir(tmp_path, monkeypatch):
    folder = tmp_path / "data"
    folder.mkdir()
    monkeypatch.setattr(score, "DATA", folder)
    save(folder, forecast_rows())
    return folder


def save(folder, rows):
    rows.to_csv(folder / "forecasts.csv", index=False)


def run(out, *extra):
    return score.main(["--out", str(out), "--draws", "500", *map(str, extra)])


def request(origin):
    return {"food": "telur_ayam", "origin": origin, "state": {"price": 100, "date": origin},
            "questions": {q: {"type": "noul"} for q in QUESTIONS}}


def answer(origin, chance=0.4, **changes):
    record = {"food": "telur_ayam", "origin": origin, "model": MODEL,
              "request_sha256": request_key(request(origin), MODEL),
              "answers": {q: {"type": "noul", "noul": chance} for q in QUESTIONS}}
    record.update(changes)
    return record


def jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    return path


def jev_args(tmp_path, answers):
    return ("--jev", jsonl(tmp_path / "answers.jsonl", answers),
            "--requests", jsonl(tmp_path / "requests.jsonl", [request(o) for o in ORIGINS]))


def test_scores_without_any_jev_file_and_ignores_one_left_in_data(data_dir, tmp_path):
    (data_dir / "jev_answers.jsonl").write_text("not json", encoding="utf-8")
    assert run(tmp_path / "out") == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["calibration.csv", "comparisons.csv", "scores.csv"]
    comparisons = pd.read_csv(tmp_path / "out" / "comparisons.csv")
    assert set(comparisons["forecaster"]) == {"stat"}


def test_brier_skill_and_counts_match_a_hand_calculation(data_dir, tmp_path):
    assert run(tmp_path / "out") == 0
    scores = pd.read_csv(tmp_path / "out" / "scores.csv").set_index("question")
    # up5: 20 yes, 20 no. Brier of a constant p is mean of (p - outcome)^2
    assert scores.loc["up5", "events"] == 20
    assert scores.loc["up5", "brier_seasonal"] == pytest.approx((0.49 + 0.09) / 2)
    assert scores.loc["up5", "brier_stat"] == pytest.approx((0.5625 + 0.0625) / 2)
    row = pd.read_csv(tmp_path / "out" / "comparisons.csv").set_index(["question", "baseline"]).loc[("up5", "seasonal")]
    assert row["diff"] == pytest.approx(0.3125 - 0.29)
    assert row["skill"] == pytest.approx(1 - 0.3125 / 0.29, abs=1e-6)
    assert row["verdict"] == "worse"
    bins = pd.read_csv(tmp_path / "out" / "calibration.csv").query("forecaster == 'stat'")
    assert bins[["bin_lo", "bin_hi", "n", "events"]].values.tolist() == [[0.2, 0.3, 80, 30]]


def test_unsettled_and_pre_test_questions_are_not_scored(data_dir):
    rows = forecast_rows()
    old = rows.head(2).assign(origin="2020-12-28")
    open_ = rows.head(2).assign(origin="2022-01-03", outcome=np.nan)
    save(data_dir, pd.concat([old, rows, open_]))
    assert len(score.load()) == len(rows)


@pytest.mark.parametrize("damage, message", [
    (lambda f: pd.concat([f, f.head(1)]), "1 repeated"),
    (lambda f: f.assign(p_stat=f["p_stat"].where(f.index != 3)), "missing or impossible p_stat"),
    (lambda f: f.assign(recent_rate=f["recent_rate"].where(f.index != 3)), "missing or impossible recent_rate"),
    (lambda f: f.assign(usual_rate=1.2), "missing or impossible usual_rate"),
    (lambda f: f.assign(outcome=f["outcome"] * 2), "outcomes must be 0 or 1"),
    (lambda f: f.assign(source="guess"), "source must be"),
    (lambda f: f.drop(columns="source"), "forecasts.csv"),
])
def test_incomplete_or_ambiguous_inputs_stop_the_run(data_dir, tmp_path, capsys, damage, message):
    save(data_dir, damage(forecast_rows()))
    assert run(tmp_path / "out") == 1
    assert message in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def rows_with_gains(block_gains):
    """One question per week; `block_gains[i]` is the forecaster-minus-baseline Brier difference in 4-week block i."""
    weeks = 4 * len(block_gains)
    gain = np.repeat(block_gains, 4)
    # outcome 0, baseline 0.5: forecaster p satisfies p^2 = 0.25 + gain
    return pd.DataFrame({"outcome": [0.0] * weeks, "usual_rate": 0.5, "p_stat": np.sqrt(0.25 + gain),
                         "block": np.arange(weeks) // 4})


def with_outcomes(rows):
    """Give the verdict enough events without changing any difference: mirror every second week."""
    flip = rows.index % 2 == 1
    rows.loc[flip, "outcome"] = 1.0
    rows.loc[flip, ["usual_rate", "p_stat"]] = 1 - rows.loc[flip, ["usual_rate", "p_stat"]]
    return rows


def test_a_lead_from_one_block_alone_is_not_called_better():
    one_block = with_outcomes(rows_with_gains([-0.2] + [0.001] * 19))
    result = score.compare(one_block, "stat", "seasonal")
    assert result["diff"] < 0 and result["verdict"] == "unclear"
    every_block = with_outcomes(rows_with_gains([-0.01] * 20))
    assert score.compare(every_block, "stat", "seasonal")["verdict"] == "better"


@pytest.mark.parametrize("events, verdict", [(9, "insufficient_events"), (10, "better"), (30, "better"),
                                             (31, "insufficient_events")])
def test_a_verdict_needs_ten_yes_and_ten_no(events, verdict):
    outcome = np.array([1.0] * events + [0.0] * (40 - events))
    rows = pd.DataFrame({"outcome": outcome, "usual_rate": 0.5, "p_stat": np.where(outcome == 1, 0.6, 0.4),
                         "block": np.arange(40) // 4})
    assert score.compare(rows, "stat", "seasonal")["verdict"] == verdict


def test_interval_ignores_row_order_and_is_not_narrowed_by_copies_of_a_date(data_dir):
    rows = forecast_rows()
    rows["p_stat"] = np.random.default_rng(1).uniform(0, 1, len(rows)).round(3)
    save(data_dir, rows.sample(frac=1, random_state=2))
    data = score.load()
    first = score.compare(data, "stat", "seasonal", draws=500)
    six_foods = score.compare(pd.concat([data] * 6, ignore_index=True), "stat", "seasonal", draws=500)
    assert (six_foods["lo90"], six_foods["hi90"]) == pytest.approx((first["lo90"], first["hi90"]))


def test_jev_is_compared_on_matched_questions_only_and_default_files_stay(data_dir, tmp_path):
    out = tmp_path / "out"
    assert run(out) == 0
    before = {p.name: p.read_bytes() for p in out.iterdir()}
    rows = forecast_rows()
    rows.loc[rows["origin"] >= ORIGINS[10], "p_stat"] = 0.9      # must not reach the matched scores
    save(data_dir, rows)
    assert run(out, *jev_args(tmp_path, [answer(o) for o in ORIGINS[:10]])) == 0
    assert {name: (out / name).read_bytes() for name in before} == before
    total = pd.read_csv(out / "scores_jev.csv").iloc[0]
    assert total["n"] == 20
    assert total["brier_stat"] == pytest.approx((8 * 0.5625 + 12 * 0.0625) / 20)
    comparisons = pd.read_csv(out / "comparisons_jev.csv")
    assert set(comparisons["n"][comparisons["food"] == "all"]) == {20}
    assert ("jev", "stat") in set(zip(comparisons["forecaster"], comparisons["baseline"]))
    covered = pd.read_csv(out / "coverage_jev.csv").iloc[0]
    assert (covered["n_total"], covered["n_matched"], covered["no_answer"]) == (80, 20, 60)


def test_unusable_answers_are_excluded_by_reason_and_never_filled(data_dir, tmp_path):
    missing_one = answer(ORIGINS[5])
    del missing_one["answers"]["up10"]
    answers = [
        answer(ORIGINS[0]),
        answer(ORIGINS[1], request_sha256=None),
        answer(ORIGINS[2], request_sha256=request_key(request("2000-01-01"), MODEL)),
        answer(ORIGINS[3], model="another-model"),          # hash was made for MODEL
        {"food": "telur_ayam", "origin": ORIGINS[4], "error": "HTTP 500"},
        missing_one,
        answer(ORIGINS[6], answers=None),
        {"food": "telur_ayam", "origin": ORIGINS[7], "error": "HTTP 500"},
        answer(ORIGINS[7]),                                  # retried successfully
        answer(ORIGINS[0]),                                  # identical repeat
    ]
    assert run(tmp_path / "out", *jev_args(tmp_path, answers)) == 0
    covered = pd.read_csv(tmp_path / "out" / "coverage_jev.csv").set_index("question").loc["all"]
    assert covered["n_matched"] == 5                         # weeks 0 and 7 both questions, week 5 one
    assert covered["unverifiable"] == 2 and covered["input_changed"] == 4 and covered["error"] == 2
    assert covered["no_answer"] == 80 - 5 - 2 - 4 - 2


def test_no_matching_answer_reports_coverage_instead_of_failing(data_dir, tmp_path, capsys):
    legacy = [answer(o, request_sha256=None) for o in ORIGINS]
    assert run(tmp_path / "out", *jev_args(tmp_path, legacy)) == 0
    assert "no question has a Jev answer" in capsys.readouterr().out
    assert pd.read_csv(tmp_path / "out" / "coverage_jev.csv")["unverifiable"].iloc[0] == 80
    assert pd.read_csv(tmp_path / "out" / "scores_jev.csv").empty


def test_two_different_answers_to_one_request_stop_the_run(data_dir, tmp_path, capsys):
    answers = [answer(ORIGINS[0], 0.4), answer(ORIGINS[0], 0.5)]
    assert run(tmp_path / "out", *jev_args(tmp_path, answers)) == 1
    assert "conflicting answers" in capsys.readouterr().err


def test_check_accepts_rounding_noise_and_rejects_a_changed_number(data_dir, tmp_path, capsys):
    tracked, out = tmp_path / "tracked", tmp_path / "out"
    assert run(tracked) == 0
    scores = pd.read_csv(tracked / "scores.csv")
    scores.assign(brier_stat=scores["brier_stat"] + 2e-6).to_csv(tracked / "scores.csv", index=False)
    assert run(out, "--check", tracked) == 0
    scores.assign(brier_stat=scores["brier_stat"] + 1e-3).to_csv(tracked / "scores.csv", index=False)
    assert run(out, "--check", tracked) == 1
    assert "scores.csv" in capsys.readouterr().err


def test_check_refuses_to_compare_a_directory_with_itself(data_dir, tmp_path):
    with pytest.raises(SystemExit):
        run(tmp_path / "out", "--check", tmp_path / "out")
