from datetime import date

import pandas as pd

from pangan.config import THRESHOLDS
from pangan.features import price_inputs
from pangan.festive import calendar_inputs, festive_dates
from pangan.prices import clean, is_day_off, parse, spike_flags, working_days
from pangan.questions import (build_questions, horizon_change, is_true, price_asof, price_known_on, settlement, usual_rate,
                              weekly_origins)


def series(values, start="2020-01-01"):
    """Prices on working days only, like the source."""
    days = pd.bdate_range(start, periods=len(values))
    return pd.Series([float(v) for v in values], index=days)


def unflagged(s):
    return pd.Series(False, index=s.index)


def changes(s):
    """Past changes of a series without false spikes."""
    return horizon_change(s, price_known_on(unflagged(s)))


def closing(s, end):
    return settlement(s, price_known_on(unflagged(s)), pd.DatetimeIndex([end])).iloc[0]


def test_parse_skips_unpublished_days():
    payload = {"data": [{"no": "I", "name": "Beras", "level": 1, "01/12/2026": "16,550", "02/12/2026": "-", "03/12/2026": ""}]}
    assert parse(payload) == [{"date": "2026-12-01", "level": 1, "series": "Beras", "price": 16550}]


def test_price_asof_uses_the_last_published_day_within_slack():
    s = series([100, 101, 102, 103, 104])           # Wed 1 Jan .. Tue 7 Jan 2020
    assert price_asof(s, pd.Timestamp("2020-01-05")) == 102.0   # Sunday -> Friday's price
    assert price_asof(s, pd.Timestamp("2020-01-20")) is None    # too old


def test_question_settles_on_the_price_14_days_later():
    s = series([100] * 10 + [111] * 10)
    change = changes(s)["change"]
    first = s.index[0]
    assert round(change[first], 2) == 0.11
    assert is_true(change[first], 0.10) and not is_true(change[first], 0.20) and not is_true(change[first], -0.10)


def test_last_two_weeks_stay_unsettled():
    s = series(range(100, 160))
    assert pd.isna(changes(s)["change"].iloc[-1])


def test_usual_rate_ignores_everything_after_the_question_date():
    s = series([100 + (i % 7) for i in range(600)])
    origin = s.index[400]
    before = usual_rate(changes(s), origin, 0.02)
    changed = s.copy()
    changed.iloc[401:] = 999.0   # every price published after the question date
    after = usual_rate(changes(changed), origin, 0.02)
    assert before == after and before["periods"] > 0


def test_price_inputs_ignore_everything_after_the_question_date():
    s = series([100 + (i % 11) for i in range(500)])
    origin = s.index[300]
    changed = s.copy()
    changed.iloc[301:] = 5.0
    assert price_inputs(s, origin) == price_inputs(changed, origin)


def test_higher_threshold_is_never_more_usual_than_the_lower_one():
    s = series([100 * (1 + 0.3 * ((i // 9) % 3)) for i in range(900)])
    q = build_questions(s, unflagged(s), s[s.index[300]::5], THRESHOLDS["fast"])
    wide = q.pivot(index="origin", columns="question", values="usual_rate")
    assert (wide["up20"] <= wide["up10"]).all()


def test_closing_price_waits_for_three_later_days():
    s = series(range(100, 140))
    assert pd.isna(closing(s, s.index[-3])["price"])
    assert closing(s, s.index[-4])["price"] == float(s.iloc[-4])


def test_one_question_date_per_week():
    s = series(range(100, 400))
    origins = weekly_origins(s, "2020-01-06")
    assert all(o.day_of_week == 0 for o in origins) and len(set(origins)) == len(origins)


def test_festive_dates_match_known_years_within_a_day():
    eid = festive_dates()["eid_al_fitr"]
    for known in (date(2023, 4, 22), date(2024, 4, 10), date(2025, 3, 31)):
        assert min(abs((d - known).days) for d in eid) <= 1


def test_calendar_inputs_around_eid_2024():
    c = calendar_inputs(date(2024, 4, 1))
    assert c["in_ramadan"] and 8 <= c["days_to_eid_al_fitr"] <= 10 and c["days_to_new_year"] == 275


def test_prices_on_days_off_are_dropped():
    s = series([100] * 30, start="2024-12-16")       # includes Christmas Day and New Year's Day
    kept = working_days(s)
    assert is_day_off("2024-12-25") and pd.Timestamp("2024-12-25") not in kept.index and pd.Timestamp("2024-12-24") in kept.index


def test_spike_is_replaced_and_a_real_move_is_kept():
    spike = series([100] * 10 + [140, 138] + [100] * 10, start="2024-02-12")
    assert clean(spike, "fast").max() == 100.0
    step = series([100] * 10 + [125] * 10, start="2024-02-12")
    assert (clean(step, "fast") == working_days(step)).all()


def test_newest_day_is_judged_with_the_days_before_only():
    s = series([100] * 10 + [112], start="2024-02-12")
    assert not spike_flags(s, "fast").iloc[-1]                  # 12% on the newest day: kept
    s.iloc[-1] = 135.0
    assert spike_flags(s, "fast").iloc[-1] and clean(s, "fast").iloc[-1] == 100.0   # 35%: held at the last trusted price


def test_cleaning_at_a_date_ignores_later_prices():
    s = series([100 + (i % 9) for i in range(200)], start="2024-02-12")
    cut = s[:s.index[150]]
    changed = s.copy(); changed.iloc[151:] = 7.0
    assert (clean(cut, "fast") == clean(changed[:s.index[150]], "fast")).all()


def test_recent_baseline_uses_only_the_last_three_years():
    s = series([100 + (i % 7) for i in range(1500)])
    origin = s.index[1400]
    all_years = usual_rate(changes(s), origin, 0.02)
    recent = usual_rate(changes(s), origin, 0.02, recent_years=3)
    assert 0 < recent["periods"] < all_years["periods"]


def test_question_closing_inside_a_long_closure_uses_the_first_price_after_it():
    s = pd.concat([series([100] * 10, start="2025-03-10"), series([120] * 10, start="2025-04-08")])
    assert closing(s, pd.Timestamp("2025-04-02"))["price"] == 120.0
