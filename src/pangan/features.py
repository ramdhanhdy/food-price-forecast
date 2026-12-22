"""Price inputs known on a question date. Nothing here may look past the origin."""
import pandas as pd

from .questions import price_asof

VARIETIES = {
    "Cabai Rawit": ["Cabai Rawit Hijau", "Cabai Rawit Merah"],
    "Cabai Merah": ["Cabai Merah Besar", "Cabai Merah Keriting"],
}


def _change(prices: pd.Series, origin: pd.Timestamp, days: int):
    then = price_asof(prices, origin - pd.Timedelta(days=days))
    return round(float(prices[origin]) / then - 1, 4) if then else None


def price_inputs(prices: pd.Series, origin: pd.Timestamp) -> dict:
    known = prices[:origin]
    year = known[origin - pd.Timedelta(days=364):]
    high, low, now = float(year.max()), float(year.min()), float(known.iloc[-1])
    month = known[origin - pd.Timedelta(days=30):]
    return {
        "price": now,
        "change_7d": _change(known, origin, 7),
        "change_14d": _change(known, origin, 14),
        "change_30d": _change(known, origin, 30),
        "change_90d": _change(known, origin, 90),
        "year_high": high,
        "year_low": low,
        "position_in_year_range": round((now - low) / (high - low), 3) if high > low else None,
        "days_since_year_high": int((origin - year.idxmax()).days),
        "typical_day_move_30d": round(float(month.pct_change().abs().mean()), 4) if len(month) > 5 else None,
        "history_days": int(len(year)),
    }


def variety_inputs(known_by_series: dict[str, pd.Series], food_name: str, origin: pd.Timestamp) -> dict:
    """`known_by_series` holds each variety's cleaned prices as known on the question date."""
    out = {}
    for name in VARIETIES.get(food_name, []):
        prices = known_by_series[name][:origin]
        if prices.empty or (origin - prices.index[-1]).days > 4:
            continue
        then = price_asof(prices, origin - pd.Timedelta(days=14))
        out[name] = {"price": float(prices.iloc[-1]), "change_14d": round(float(prices.iloc[-1]) / then - 1, 4) if then else None}
    return out
