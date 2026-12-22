"""Calendar inputs: the festive dates that move food demand in Indonesia.

Islamic dates come from the Umm al-Qura calendar (hijridate). They are computed years ahead, so they are known on any
question date. Indonesia's official dates, confirmed shortly before each feast, can differ by one day.
"""
from datetime import date
from functools import lru_cache

from hijridate import Hijri


@lru_cache
def festive_dates(first_year: int = 2017, last_year: int = 2028) -> dict[str, list[date]]:
    out = {"ramadan_start": [], "eid_al_fitr": [], "eid_al_adha": []}
    for hijri_year in range(1438, 1452):
        for key, month, day in (("ramadan_start", 9, 1), ("eid_al_fitr", 10, 1), ("eid_al_adha", 12, 10)):
            g = Hijri(hijri_year, month, day).to_gregorian()
            d = date(g.year, g.month, g.day)
            if first_year <= d.year <= last_year:
                out[key].append(d)
    return out


def _days_to_next(origin: date, dates: list[date]) -> int | None:
    ahead = [(d - origin).days for d in dates if d >= origin]
    return min(ahead) if ahead else None


def calendar_inputs(origin: date) -> dict:
    f = festive_dates()
    ramadan = any(start <= origin < eid for start, eid in zip(f["ramadan_start"], f["eid_al_fitr"]))
    new_year = date(origin.year + 1, 1, 1)
    christmas = date(origin.year, 12, 25) if origin <= date(origin.year, 12, 25) else date(origin.year + 1, 12, 25)
    return {
        "month": origin.month,
        "in_ramadan": ramadan,
        "days_to_ramadan": _days_to_next(origin, f["ramadan_start"]),
        "days_to_eid_al_fitr": _days_to_next(origin, f["eid_al_fitr"]),
        "days_to_eid_al_adha": _days_to_next(origin, f["eid_al_adha"]),
        "days_to_christmas": (christmas - origin).days,
        "days_to_new_year": (new_year - origin).days,
        "rainy_season_month": origin.month in (11, 12, 1, 2, 3),
    }
