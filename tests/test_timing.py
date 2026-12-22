"""Nothing a forecast uses may be unavailable on its cutoff: the question date, or the quarter start for training."""
import json

import numpy as np
import pandas as pd

from pangan import build, model
from pangan.config import FOODS, GROWING_REGIONS, THRESHOLDS
from pangan.features import VARIETIES
from pangan.model import training_mask
from pangan.prices import clean, spike_flags, working_days
from pangan.questions import build_questions, horizon_change, price_known_on, usual_rate
from pangan.weather import rain_inputs

EID_2025 = ("2025-03-28", "2025-04-07")   # nothing is published on these days


def day(text):
    return pd.Timestamp(text)


def published(start, end, *closed):
    """A flat price on every weekday from `start` to `end`, except the `closed` ranges."""
    days = pd.bdate_range(start, end)
    for first, last in closed:
        days = days[(days < first) | (days > last)]
    return pd.Series(100.0, index=days)


def trusted(prices):
    return price_known_on(pd.Series(False, index=prices.index))


def labels(final, *origins, flagged=None):
    """The "up 10%" question of each origin, with its dates as timestamps."""
    if flagged is None:
        flagged = pd.Series(False, index=final.index)
    q = build_questions(final, flagged, final[pd.to_datetime(list(origins))], THRESHOLDS["fast"])
    q = q[q["question"] == "up10"].reset_index(drop=True)
    return q.assign(**{c: pd.to_datetime(q[c]) for c in ("origin", "end_date", "close_date", "known_on")})


def trains(rows, start):
    return training_mask(rows, day(start)).tolist()


def test_outcome_known_on_the_quarter_start_is_not_training_data_yet():
    q = labels(published("2021-01-04", "2021-04-16"), "2021-03-12", "2021-03-15")
    assert trains(q, "2021-04-01") == [True, False] and trains(q, "2021-04-02") == [True, True]
    assert q["known_on"].tolist() == [day("2021-03-31"), day("2021-04-01")]


def test_closure_over_day_14_counts_confirmations_after_reopening():
    q = labels(published("2025-01-06", "2025-04-18", EID_2025), "2025-03-17")     # day 14 is Eid
    assert trains(q, "2025-04-01") == [False] and trains(q, "2025-04-10") == [False] and trains(q, "2025-04-11") == [True]
    assert q.loc[0, "close_date"] == day("2025-03-27") and q.loc[0, "known_on"] == day("2025-04-10")


def test_eid_quarter_start_with_a_missing_date_among_the_confirmations():
    s = published("2025-01-06", "2025-04-18", EID_2025, ("2025-04-09", "2025-04-09"))
    q = labels(s, "2025-03-17")
    assert trains(q, "2025-04-01") == [False] and trains(q, "2025-04-11") == [False] and trains(q, "2025-04-12") == [True]
    assert q.loc[0, "known_on"] == day("2025-04-11")


def test_closing_price_after_day_14_is_confirmed_from_that_later_day():
    q = labels(published("2025-01-06", "2025-04-25", ("2025-03-24", "2025-04-07")), "2025-03-17")
    assert trains(q, "2025-04-01") == [False] and trains(q, "2025-04-12") == [True]
    assert q.loc[0, "close_date"] == day("2025-04-08") and q.loc[0, "known_on"] == day("2025-04-11")


def test_closure_too_long_leaves_the_question_unsettled():
    q = labels(published("2025-01-06", "2025-04-25", ("2025-03-24", "2025-04-11")), "2025-03-17")
    assert q[["outcome", "close_date", "known_on"]].isna().all().all() and trains(q, "2026-01-01") == [False]


def test_missing_dates_delay_confirmation():
    s = published("2021-01-04", "2021-04-16", ("2021-03-30", "2021-03-31"))
    q = labels(s, "2021-03-15")
    assert trains(q, "2021-04-01") == [False] and trains(q, "2021-04-05") == [False] and trains(q, "2021-04-06") == [True]
    assert q.loc[0, "known_on"] == day("2021-04-05")


def test_periods_with_fewer_than_three_later_days_are_unsettled():
    s = published("2021-03-01", "2021-03-31")
    changes = horizon_change(s, trusted(s))
    tail = changes[day("2021-03-15"):]                  # day 14 of the first of these has two later days
    assert tail["change"].isna().all() and tail["known_on"].isna().all()
    assert changes.loc[day("2021-03-12"), "known_on"] == day("2021-03-31")
    q = labels(s, "2021-03-15")
    assert q[["outcome", "close_date", "known_on"]].isna().all().all() and trains(q, "2026-01-01") == [False]


def test_usual_rate_leaves_out_an_old_period_that_is_not_confirmed_yet():
    s = published("2025-01-06", "2025-04-18", EID_2025)
    s[day("2025-03-25")] = 200.0      # closes the period from 03-11; its third later day is 04-08
    changes = horizon_change(s, trusted(s))
    assert usual_rate(changes, day("2025-04-08"), 0.5)["share"] == 0
    assert usual_rate(changes, day("2025-04-09"), 0.5)["share"] > 0


def test_usual_rate_is_unchanged_by_any_price_after_the_question_date():
    raw = working_days(published("2025-01-06", "2025-04-18", EID_2025))
    raw[day("2025-03-27")] = 150.0    # whether this is a false spike depends on the days after the closure
    origin = day("2025-04-08")
    changed = raw.copy()
    changed[changed.index > origin] = 150.0

    def baseline(prices):
        changes = horizon_change(clean(prices, "fast"), price_known_on(spike_flags(prices, "fast")))
        return usual_rate(changes, origin, 0.3)

    assert baseline(raw) == baseline(changed)


def spiky_prices():
    """Holidays, gaps, a real step, single false spikes, and one whose neighbour is judged only a day later."""
    raw = working_days(published("2025-02-03", "2025-06-13", ("2025-03-03", "2025-03-10"), ("2025-04-09", "2025-04-09")))
    raw[day("2025-04-21"):] *= 1.15
    for date, factor in (("2025-02-17", 1.5), ("2025-03-27", 1.5), ("2025-05-16", 1.5), ("2025-05-19", 1.12),
                         ("2025-05-21", 1.12)):
        raw[day(date)] *= factor
    return raw


def test_replaced_closing_price_waits_for_the_trusted_day_it_leans_on():
    raw = spiky_prices()

    def label(prices):
        return labels(clean(prices, "fast"), "2025-05-02", flagged=spike_flags(prices, "fast")).loc[0]

    full = label(raw)
    early = label(raw[:"2025-05-21"])   # three days after the closing day, its neighbour still looks real
    assert pd.isna(early["outcome"]) and pd.isna(early["change"])
    assert full["close_date"] == day("2025-05-16") and full["known_on"] == day("2025-05-23")
    assert label(raw[:"2025-05-23"])["change"] == full["change"]


def test_every_past_change_is_reproducible_from_the_prices_up_to_known_on():
    raw = spiky_prices()

    def changes(prices):
        return horizon_change(clean(prices, "fast"), price_known_on(spike_flags(prices, "fast")))

    full = changes(raw)
    parts = {t: changes(raw[:t]) for t in raw.index[20:]}
    for part in parts.values():                       # once given, a value never changes
        done = part["change"].notna()
        np.testing.assert_allclose(part.loc[done, "change"], full["change"].reindex(part.index)[done])
    for t, part in parts.items():                     # and it is given from known_on on, not before
        assert part["change"].notna().equals(full["known_on"].reindex(part.index) <= t)


def rain_table(start, end):
    days = pd.date_range(start, end)
    return pd.DataFrame({name: 10.0 for regions in GROWING_REGIONS.values() for name, *_ in regions}, index=days)


def test_replaced_days_wait_for_the_next_trusted_day_and_a_replaced_newest_day_stays_open():
    days = pd.bdate_range("2021-03-01", "2021-03-12")
    flagged = pd.Series(days.isin([day("2021-03-02"), day("2021-03-03"), day("2021-03-12")]), index=days)
    known = price_known_on(flagged)
    assert known[[day("2021-03-02"), day("2021-03-03"), day("2021-03-04")]].tolist() == [day("2021-03-09")] * 3
    assert known[day("2021-03-09")] == day("2021-03-12") and known[day("2021-03-10"):].isna().all()


def test_rain_stops_six_days_before_the_question_date():
    rain = rain_table("2015-01-01", "2021-01-31")
    origin = day("2021-01-04")
    seen = rain_inputs(rain, "cabai_rawit", origin)
    later, last_day = rain.copy(), rain.copy()
    later.loc["2020-12-30":] = 99.0
    last_day.loc["2020-12-29"] = 99.0
    assert rain_inputs(later, "cabai_rawit", origin) == seen
    assert rain_inputs(last_day, "cabai_rawit", origin) != seen
    assert seen["rain_data_until"] == "2020-12-29"


def price_table(days, values):
    """The same prices for every series the build reads, in the shape prices.load returns."""
    names = [name for name, *_ in FOODS.values()] + [v for group in VARIETIES.values() for v in group]
    return pd.concat([pd.DataFrame({"date": days, "level": 1, "series": name, "price": values}) for name in names],
                     ignore_index=True)


def run_build(folder, monkeypatch, prices, rain):
    """The real build step, reading the given tables and writing into `folder`."""
    monkeypatch.setattr(build, "DATA", folder)
    monkeypatch.setattr(build.price_source, "load", lambda: prices)
    monkeypatch.setattr(build.weather, "load", lambda: rain)
    build.inputs()


def test_build_finds_replaced_days_in_the_published_prices(tmp_path, monkeypatch):
    days = pd.bdate_range("2019-01-01", "2019-02-28")
    spike = day("2019-01-28")                           # closing day of the question of 01-14, a false spike
    frame = price_table(days, [1500 if d == spike else 1000 for d in days])
    run_build(tmp_path, monkeypatch, frame, rain_table("2016-01-01", "2019-02-28"))
    q = pd.read_csv(tmp_path / "questions.csv")
    rows = q[q["origin"] == "2019-01-14"]
    assert len(rows) and set(rows["close_date"]) == {"2019-01-28"} and set(rows["change"]) == {0.0}
    assert set(rows["known_on"]) == {"2019-02-01"}      # not 01-31: it leans on 01-29, confirmed a day later


def test_forecast_file_covers_every_test_question_and_holds_no_prices(tmp_path, monkeypatch):
    days = pd.bdate_range("2019-01-01", "2019-06-28")
    run_build(tmp_path, monkeypatch, price_table(days, [1000] * len(days)), rain_table("2016-01-01", "2019-06-28"))
    monkeypatch.setattr(model, "DATA", tmp_path)
    monkeypatch.setattr(model, "FIRST_TEST_ORIGIN", "2019-04-01")
    model.run()
    out = pd.read_csv(tmp_path / "forecasts.csv")
    assert list(out.columns) == ["food", "origin", "question", "outcome", "usual_rate", "recent_rate", "p_stat", "source"]
    key = ["food", "origin", "question"]
    asked = pd.read_csv(tmp_path / "questions.csv")
    asked = asked[asked["origin"] >= "2019-04-01"].sort_values(key, ignore_index=True)
    shared = key + ["outcome", "usual_rate", "recent_rate"]
    pd.testing.assert_frame_equal(out[shared], asked[shared])
    assert out["outcome"].isna().any()                  # unsettled questions are listed too


def test_built_requests_ignore_everything_unavailable_on_the_question_date(tmp_path, monkeypatch):
    origin = day("2019-05-06")
    days = pd.bdate_range("2019-01-01", "2019-06-28")
    frame = price_table(days, [1000 + 20 * (i % 7) for i in range(len(days))])
    rain = rain_table("2016-01-01", "2019-06-28")

    def requests(prices, weather):
        run_build(tmp_path, monkeypatch, prices, weather)
        with (tmp_path / "requests.jsonl").open(encoding="utf-8") as lines:
            return [r for r in map(json.loads, lines) if r["origin"] == origin.date().isoformat()]

    seen = requests(frame, rain)
    later_prices = frame.copy()
    later_prices.loc[later_prices["date"] > origin, "price"] *= 3
    later_rain = rain.copy()
    later_rain.loc[origin - pd.Timedelta(days=5):] = 99.0
    assert len(seen) == len(FOODS) and requests(later_prices, later_rain) == seen
