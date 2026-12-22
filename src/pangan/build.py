"""Build steps. Usage: python -m pangan.build download | inputs"""
import json
import sys

import pandas as pd

from . import prices as price_source
from . import weather
from .config import DATA, FIRST_ORIGIN, FOODS, THRESHOLDS
from .features import VARIETIES, price_inputs, variety_inputs
from .festive import calendar_inputs
from .questions import build_questions, weekly_origins
from .state import build_model_questions, build_state


def download() -> None:
    frame = price_source.download()
    print("prices:", len(frame), "rows,", frame["series"].nunique(), "series,", frame["date"].min(), "to", frame["date"].max())
    rain = weather.download()
    print("rain:", rain.shape[0], "days x", rain.shape[1], "regions,", rain.index[0].date(), "to", rain.dropna().index[-1].date())


def inputs() -> None:
    frame = price_source.load()
    rain = weather.load()
    requests, revised = [], []
    lookback = pd.Timedelta(days=420)
    question_rows, input_rows, example = [], [], None
    for food, (name, _label, group, crop) in FOODS.items():
        raw = price_source.working_days(price_source.daily(frame, name))
        final = price_source.clean(raw, group)
        # what was known on each question date: the same cleaning, run on the data cut at that date
        known = {o: price_source.clean(raw[o - lookback:o], group) for o in weekly_origins(raw, FIRST_ORIGIN)}
        origin_price = pd.Series({o: k.iloc[-1] for o, k in known.items()})
        revised.append(((origin_price / final.reindex(origin_price.index) - 1).abs() > 0.02).sum())
        raw_varieties = {v: price_source.working_days(price_source.daily(frame, v)) for v in VARIETIES.get(name, [])}
        flagged = price_source.spike_flags(raw.astype("float64"), group)
        questions = build_questions(final, flagged, origin_price, THRESHOLDS[group])
        questions.insert(0, "food", food)
        question_rows.append(questions)
        for origin_text, block in questions.groupby("origin"):
            origin = pd.Timestamp(origin_text)
            price = price_inputs(known[origin], origin)
            festive = calendar_inputs(origin.date())
            rain_in = weather.rain_inputs(rain, crop, origin) if crop else None
            known_varieties = {v: price_source.clean(s[origin - pd.Timedelta(days=60):origin], group) for v, s in raw_varieties.items()}
            varieties = variety_inputs(known_varieties, name, origin)
            usual = {r.question: {"share": r.usual_rate, "periods": int(r.usual_periods), "basis": r.usual_basis}
                     for r in block.itertuples()}
            row = {"origin": origin_text, "food": food, **price, **festive, **(rain_in or {})}
            for variety, values in varieties.items():
                row[f"variety_change_14d:{variety}"] = values["change_14d"]
            input_rows.append(row)
            example = {"food": food, "origin": origin_text,
                       "state": build_state(food, origin_text, price, festive, rain_in, varieties, usual),
                       "questions": build_model_questions(food)}
            requests.append(example)
    all_questions = pd.concat(question_rows, ignore_index=True)
    all_inputs = pd.DataFrame(input_rows)
    all_questions.to_csv(DATA / "questions.csv", index=False)
    all_inputs.to_csv(DATA / "inputs.csv", index=False)
    (DATA / "example_request.json").write_text(json.dumps(requests[-1], indent=2, ensure_ascii=False), encoding="utf-8")
    with (DATA / "requests.jsonl").open("w", encoding="utf-8") as f:
        for r in requests:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print("questions:", len(all_questions), "| settled:", int(all_questions["outcome"].notna().sum()),
          "| question dates:", all_questions["origin"].nunique(), "| inputs rows:", len(all_inputs), "x", all_inputs.shape[1], "columns",
          "| question-date prices later revised by more than 2%:", int(sum(revised)))


if __name__ == "__main__":
    {"download": download, "inputs": inputs}[sys.argv[1]]()
