"""Weekly yes/no questions, how each one is settled, and the usual rate it is compared with.

A forecast is issued at the end of its question date. The price of that date is usable, since it defines the question;
every past outcome it learns from or compares with must have been known strictly before it.
"""
import numpy as np
import pandas as pd

from .config import (CONFIRM_DAYS, HORIZON_DAYS, MIN_SEASON_WINDOWS, PUBLISH_LAG_DAYS, RECENT_YEARS, SEASON_HALF_WINDOW,
                     SETTLE_AFTER_DAYS, SETTLE_SLACK_DAYS)


def price_asof(prices: pd.Series, day: pd.Timestamp, slack_days: int = SETTLE_SLACK_DAYS):
    """Last published price on or before `day`, at most `slack_days` old. None when nothing that recent exists."""
    known = prices[:day]
    if known.empty or (day - known.index[-1]).days > slack_days:
        return None
    return float(known.iloc[-1])


def weekly_origins(prices: pd.Series, first: str) -> list[pd.Timestamp]:
    """One question date per week: the first published day from Monday on. A week with no prices has no questions."""
    out = []
    for monday in pd.date_range(first, prices.index[-1], freq="W-MON"):
        week = prices[monday:monday + pd.Timedelta(days=4)]
        if not week.empty:
            out.append(week.index[0])
    return out


def price_known_on(flagged: pd.Series) -> pd.Series:
    """For each published day: the day on which its cleaned price can no longer change. Empty while it still can.

    `flagged` marks the replaced days (see prices.spike_flags). The filter looks at the CONFIRM_DAYS published days
    after a price, and a replaced price is drawn towards the next trusted day, so it is final only when that day is.
    """
    days = flagged.index
    confirmed = pd.Series(days, index=days).shift(-CONFIRM_DAYS) + pd.Timedelta(days=PUBLISH_LAG_DAYS)
    return confirmed.mask(flagged).bfill()


def closing_days(published: pd.DatetimeIndex, ends: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """The day whose price closes a period ending on each of `ends`; empty where no published day can.

    That is the last published day up to the end, or after a long closure the first one following it.
    """
    days = published.append(pd.DatetimeIndex([pd.NaT]))   # position -1 and position len(published) are both "no day"
    before = days[published.searchsorted(ends, side="right") - 1]
    after = days[published.searchsorted(ends)]
    recent = (ends - before) <= pd.Timedelta(days=SETTLE_SLACK_DAYS)
    soon = before.notna() & ((after - ends) <= pd.Timedelta(days=SETTLE_AFTER_DAYS))
    return before.where(recent, after.where(soon, pd.NaT))


def settlement(final: pd.Series, known_on: pd.Series, ends: pd.DatetimeIndex) -> pd.DataFrame:
    """The one closing rule, for question outcomes and past periods alike. Indexed by `ends`: the closing day, its
    cleaned price and the day that price was known. All three are empty while a period is unsettled.
    """
    days = closing_days(final.index, ends)
    known = known_on.reindex(days)
    days = days.where(known.notna().to_numpy(), pd.NaT)
    return pd.DataFrame({"close_date": days, "price": final.reindex(days).to_numpy(), "known_on": known.to_numpy()},
                        index=ends)


def horizon_change(final: pd.Series, known_on: pd.Series, horizon_days: int = HORIZON_DAYS) -> pd.DataFrame:
    """For every published day: the price change to `horizon_days` later, and the day that change was known.

    Both ends are cleaned prices, so it is known once the later of the two is final. Empty while unsettled.
    """
    closing = settlement(final, known_on, final.index + pd.Timedelta(days=horizon_days))
    known = np.maximum(closing["known_on"].to_numpy(), known_on.to_numpy())   # empty in either stays empty
    change = np.where(np.isnat(known), np.nan, closing["price"].to_numpy() / final.to_numpy() - 1)
    return pd.DataFrame({"change": change, "known_on": known}, index=final.index)


def is_true(change: float, threshold: float) -> bool:
    return change >= threshold if threshold > 0 else change <= threshold


def usual_rate(changes: pd.DataFrame, origin: pd.Timestamp, threshold: float, horizon_days: int = HORIZON_DAYS,
               recent_years: int | None = None) -> dict:
    """Share of earlier periods in which the question was true. `changes` comes from horizon_change.

    A period counts when it started more than `horizon_days` + 7 days before `origin` and its change was known
    strictly before `origin`. "Same season" keeps start dates within SEASON_HALF_WINDOW days of the origin's day of
    year, in any year, so it also takes in such periods from the current year (the basis text "earlier years" is kept
    because it is part of the model request). With too few of those, all earlier periods are used.
    """
    old_enough = changes.index + pd.Timedelta(days=horizon_days + 7) < origin
    closed = changes.loc[old_enough & (changes["known_on"] < origin), "change"].dropna()
    if recent_years:
        closed = closed[closed.index >= origin - pd.DateOffset(years=recent_years)]
    if closed.empty:
        return {"share": None, "periods": 0, "basis": "no history"}
    distance = (closed.index.day_of_year - origin.day_of_year) % 365
    distance = pd.Series(distance, index=closed.index).where(lambda d: d <= 182, lambda d: 365 - d)
    season = closed[(distance <= SEASON_HALF_WINDOW).values]
    pool, basis = (season, "same season, earlier years") if len(season) >= MIN_SEASON_WINDOWS else (closed, "all earlier periods")
    hits = (pool >= threshold) if threshold > 0 else (pool <= threshold)
    return {"share": round(float(hits.mean()), 3), "periods": int(len(pool)), "basis": basis}


def build_questions(final: pd.Series, flagged: pd.Series, origin_price: pd.Series,
                    thresholds: dict[str, float]) -> pd.DataFrame:
    """`final` is the cleaned price history and `flagged` marks its replaced days; `origin_price` is the price as it
    was known on each question date.

    A question compares the confirmed closing price with the price the reader saw on the question date. `known_on` is
    the day its outcome became known; it, `close_date`, `change` and `outcome` are empty while unsettled.
    """
    known_on = price_known_on(flagged)
    changes = horizon_change(final, known_on)
    closings = settlement(final, known_on, origin_price.index + pd.Timedelta(days=HORIZON_DAYS))
    rows = []
    for (origin, start), closing in zip(origin_price.items(), closings.itertuples()):
        settled = pd.notna(closing.known_on)
        change = closing.price / start - 1 if settled else None
        for key, threshold in thresholds.items():
            usual = usual_rate(changes, origin, threshold)
            recent = usual_rate(changes, origin, threshold, recent_years=RECENT_YEARS)
            rows.append({"origin": origin.date().isoformat(), "question": key, "threshold": threshold,
                         "origin_price": round(float(start), 1), "end_date": closing.Index.date().isoformat(),
                         "close_date": closing.close_date.date().isoformat() if settled else None,
                         "known_on": closing.known_on.date().isoformat() if settled else None,
                         "change": round(float(change), 4) if settled else None,
                         "outcome": int(is_true(change, threshold)) if settled else None,
                         "usual_rate": usual["share"], "usual_periods": usual["periods"], "usual_basis": usual["basis"],
                         "recent_rate": recent["share"], "recent_periods": recent["periods"]})
    return pd.DataFrame(rows)
