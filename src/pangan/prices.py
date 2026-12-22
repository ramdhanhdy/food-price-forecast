"""Daily national food prices from Bank Indonesia's PIHPS table (traditional markets), 2018 to today."""
import json
import time
import urllib.request
from datetime import date, datetime

import pandas as pd

import holidays
import numpy as np

from .config import DATA, SPIKE_LIMIT, SPIKE_LIMIT_LAST

URL = ("https://www.bi.go.id/hargapangan/WebSite/TabelHarga/GetGridDataDaerah?price_type_id=1&comcat_id=&province_id="
       "&regency_id=&market_id=&tipe_laporan=1&start_date={start}&end_date={end}")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36"}
FILE = DATA / "prices.csv"


def parse(payload: dict) -> list[dict]:
    """One row per series per day. Days the table marks '-' or leaves empty are skipped, never filled with 0."""
    rows = []
    for series in payload["data"]:
        for key, value in series.items():
            if "/" not in key or value in ("-", "", None):
                continue
            rows.append({"date": datetime.strptime(key, "%d/%m/%Y").date().isoformat(), "level": int(series["level"]),
                         "series": series["name"], "price": int(str(value).replace(",", ""))})
    return rows


def fetch_year(year: int, retries: int = 4) -> list[dict]:
    end = min(date(year, 12, 31), date.today())
    request = urllib.request.Request(URL.format(start=f"{year}-01-01", end=end.isoformat()), headers=UA)
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                return parse(json.load(response))
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    return []


def download(first_year: int = 2018) -> pd.DataFrame:
    rows = []
    for year in range(first_year, date.today().year + 1):
        rows += fetch_year(year)
        time.sleep(1)
    frame = pd.DataFrame(rows).drop_duplicates(["date", "series"]).sort_values(["series", "date"])
    DATA.mkdir(exist_ok=True)
    frame.to_csv(FILE, index=False)
    return frame


def load() -> pd.DataFrame:
    return pd.read_csv(FILE, parse_dates=["date"])


def daily(frame: pd.DataFrame, series: str) -> pd.Series:
    """Published prices of one series, indexed by date. Only days that were actually published."""
    part = frame[frame["series"] == series]
    return part.set_index("date")["price"].sort_index()


_DAYS_OFF = holidays.Indonesia(years=range(2017, 2029), categories=("public", "government"))


def is_day_off(day) -> bool:
    """Public holiday or collective-leave day. Known in advance, so usable on the day itself."""
    return pd.Timestamp(day).date() in _DAYS_OFF


def working_days(prices: pd.Series) -> pd.Series:
    """Drop prices published on days off: few markets report then, and the national average jumps falsely."""
    return prices[[not is_day_off(d) for d in prices.index]]


def spike_flags(prices: pd.Series, group: str) -> pd.Series:
    """True where a price is a false spike. Run on a series cut at a date, it uses only what was known that day:
    the newest day is judged against the days before it alone, with the stricter limit."""
    x = np.log(prices)
    before = x - x.shift(1).rolling(5, min_periods=3).median()
    after = x - x[::-1].shift(1).rolling(3, min_periods=1).median()[::-1]
    limit = SPIKE_LIMIT[group]
    both = (before.abs() > limit) & (after.abs() > limit) & (np.sign(before) == np.sign(after))
    newest = after.isna() & (before.abs() > SPIKE_LIMIT_LAST[group])
    return both | newest


def clean(prices: pd.Series, group: str) -> pd.Series:
    """Working-day prices with false spikes replaced: a straight line between the trusted days on either side,
    or the last trusted price when the spike is the newest day."""
    prices = working_days(prices).astype("float64")
    flagged = spike_flags(prices, group)
    return prices.mask(flagged).interpolate(method="time").ffill().bfill()


def checks(frame: pd.DataFrame, names: list[str]) -> pd.DataFrame:
    """Per series: span, published days, longest gap, and days whose price moved more than 25% from the day before."""
    out = []
    for name in names:
        s = daily(frame, name)
        gaps = s.index.to_series().diff().dt.days
        moves = s.pct_change().abs()
        out.append({"series": name, "first": s.index[0].date(), "last": s.index[-1].date(), "days": len(s),
                    "longest_gap_days": int(gaps.max()), "gaps_over_5_days": int((gaps > 5).sum()),
                    "non_positive": int((s <= 0).sum()), "day_moves_over_25pct": int((moves > 0.25).sum()),
                    "largest_day_move": round(float(moves.max()), 3)})
    return pd.DataFrame(out)
