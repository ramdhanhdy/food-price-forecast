"""Daily rainfall at the main growing regions, and the rain inputs per crop.

The source is the Open-Meteo archive in its default "Best Match" mode, a blend of ECMWF IFS, ERA5 and ERA5-Land. The
stored file holds today's version of past days, not the values that could be read on those days.
"""
import json
import time
import urllib.parse
import urllib.request
from datetime import date, timedelta

import pandas as pd

from .config import DATA, GROWING_REGIONS, HEAVY_RAIN_MM, RAIN_DELAY_DAYS, RAIN_START

URL = "https://archive-api.open-meteo.com/v1/archive?"
FILE = DATA / "rain.csv"


def fetch_point(lat: float, lon: float, start: str, end: str, retries: int = 4) -> pd.Series:
    query = urllib.parse.urlencode({"latitude": lat, "longitude": lon, "start_date": start, "end_date": end,
                                    "daily": "precipitation_sum", "timezone": "Asia/Jakarta"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(URL + query, timeout=120) as response:
                daily = json.load(response)["daily"]
            return pd.Series(daily["precipitation_sum"], index=pd.to_datetime(daily["time"]), dtype="float64")
        except Exception:
            if attempt == retries - 1:
                raise
            time.sleep(5 * (attempt + 1))
    raise RuntimeError("unreachable")


def download() -> pd.DataFrame:
    """One column per region, up to yesterday. A day the archive has no value for stays empty."""
    end = (date.today() - timedelta(days=1)).isoformat()
    points = {name: (lat, lon) for regions in GROWING_REGIONS.values() for name, lat, lon, _ in regions}
    columns = {}
    for name, (lat, lon) in points.items():
        columns[name] = fetch_point(lat, lon, RAIN_START, end)
        time.sleep(1)
    frame = pd.DataFrame(columns)
    frame.index.name = "date"
    DATA.mkdir(exist_ok=True)
    frame.to_csv(FILE)
    return frame


def load() -> pd.DataFrame:
    return pd.read_csv(FILE, parse_dates=["date"], index_col="date")


def crop_rain(rain: pd.DataFrame, crop: str) -> pd.Series:
    """Daily rainfall for a crop: the growing regions averaged by their share of national production."""
    regions = GROWING_REGIONS[crop]
    weights = pd.Series({name: weight for name, _, _, weight in regions})
    return (rain[weights.index] * weights).sum(axis=1, min_count=len(weights)) / weights.sum()


def rain_inputs(rain: pd.DataFrame, crop: str, origin: pd.Timestamp) -> dict:
    """Rain published before the origin date: days d with d + RAIN_DELAY_DAYS before it.

    'Normal' is the mean of the same calendar period in earlier years only.
    """
    series = crop_rain(rain, crop)
    known = series[:origin - pd.Timedelta(days=RAIN_DELAY_DAYS + 1)].dropna()
    last = known.index[-1]
    out = {"rain_data_until": last.date().isoformat()}
    for days in (14, 30):
        total = float(known[last - pd.Timedelta(days=days - 1):last].sum())
        earlier = []
        for year in range(known.index[0].year + 1, last.year):
            try:
                end = last.replace(year=year)
            except ValueError:  # 29 February
                end = last.replace(year=year, day=28)
            window = series[end - pd.Timedelta(days=days - 1):end]
            if len(window) == days and window.notna().all():
                earlier.append(float(window.sum()))
        normal = sum(earlier) / len(earlier) if earlier else None
        out[f"rain_{days}d_mm"] = round(total, 1)
        out[f"rain_{days}d_normal_mm"] = round(normal, 1) if normal is not None else None
        out[f"rain_{days}d_vs_normal"] = round(total / normal, 2) if normal and normal >= 10 else None
    regions = [name for name, _, _, _ in GROWING_REGIONS[crop]]
    heavy = (rain.loc[last - pd.Timedelta(days=13):last, regions] >= HEAVY_RAIN_MM).sum()
    out["heavy_rain_days_14d"] = int(heavy.sum())
    out["regions_with_heavy_rain_14d"] = int((heavy > 0).sum())
    return out
