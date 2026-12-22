"""The small statistical forecaster: a logistic regression per food group and question, refitted every quarter.

At each refit it sees only questions whose outcome was known before the quarter began. Foods of one group share a model.

It writes data/forecasts.csv, the one file scoring needs: every test question with its outcome (empty while unsettled),
both usual rates and this model's probability. It holds no prices, so it can be shared where the price files cannot.
"""
import math

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .config import DATA, FIRST_TEST_ORIGIN, FOODS, THRESHOLDS

PRICE = ["change_7d", "change_14d", "change_30d", "change_90d", "position_in_year_range", "typical_day_move_30d"]
RAIN = ["rain_14d_vs_normal", "rain_30d_vs_normal", "heavy_rain_days_14d"]
MIN_TRAIN_EVENTS = 5   # with fewer past "yes" outcomes the model is not fitted and the usual rate is used
KEY = ["food", "origin", "question"]


def _logit(p: pd.Series) -> pd.Series:
    p = p.clip(0.01, 0.99)
    return np.log(p / (1 - p))


def design(rows: pd.DataFrame, group: str) -> pd.DataFrame:
    x = rows[PRICE + (RAIN if group == "fast" else [])].copy()
    x["usual_logit"] = _logit(rows["usual_rate"].fillna(0.5))
    x["month_sin"] = np.sin(2 * math.pi * rows["month"] / 12)
    x["month_cos"] = np.cos(2 * math.pi * rows["month"] / 12)
    x["in_ramadan"] = rows["in_ramadan"].astype(int)
    x["eid_near"] = 1 - rows["days_to_eid_al_fitr"].clip(upper=60) / 60
    x["new_year_near"] = 1 - rows["days_to_new_year"].clip(upper=60) / 60
    for food in sorted(rows["food"].unique())[1:]:
        x[f"food_{food}"] = (rows["food"] == food).astype(int)
    return x


def training_mask(rows: pd.DataFrame, start: pd.Timestamp) -> pd.Series:
    """Questions the refit of `start` may learn from: settled, with the outcome known strictly before that day."""
    return rows["outcome"].notna() & (rows["known_on"] < start)


def run() -> pd.DataFrame:
    questions = pd.read_csv(DATA / "questions.csv", parse_dates=["origin", "end_date", "known_on"])
    inputs = pd.read_csv(DATA / "inputs.csv", parse_dates=["origin"])
    data = questions.merge(inputs, on=["food", "origin"])
    out = []
    for group, thresholds in THRESHOLDS.items():
        foods = [f for f, v in FOODS.items() if v[2] == group]
        for question in thresholds:
            rows = data[data["food"].isin(foods) & (data["question"] == question)].reset_index(drop=True)
            x = design(rows, group)
            for start in pd.date_range(FIRST_TEST_ORIGIN, rows["origin"].max(), freq="QS"):
                test = (rows["origin"] >= start) & (rows["origin"] < start + pd.DateOffset(months=3))
                train = training_mask(rows, start)
                if not test.any():
                    continue
                y = rows.loc[train, "outcome"].astype(int)
                fill = x[train].median()
                if y.sum() < MIN_TRAIN_EVENTS or y.sum() == len(y):
                    p, source = rows.loc[test, "usual_rate"].to_numpy(), "usual_rate"
                else:
                    model = make_pipeline(StandardScaler(), LogisticRegression(alpha=2.0, max_iter=2000))
                    model.fit(x[train].fillna(fill), y)
                    p, source = model.predict_proba(x[test].fillna(fill))[:, 1], "model"
                part = rows.loc[test, KEY + ["outcome", "usual_rate", "recent_rate"]].copy()
                part["p_stat"] = np.round(p, 4)
                part["source"] = source
                out.append(part)
    result = pd.concat(out).sort_values(KEY, ignore_index=True)
    result["outcome"] = result["outcome"].astype("Int64")
    result.to_csv(DATA / "forecasts.csv", index=False)
    return result


if __name__ == "__main__":
    print(len(run()), "forecasts written")
