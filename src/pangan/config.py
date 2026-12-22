"""What the project forecasts: foods, thresholds, growing regions. Every rule that a reader might question lives here."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"

HORIZON_DAYS = 14          # each question asks about the price 14 days after its start date
SETTLE_SLACK_DAYS = 4      # the closing price may be up to 4 days older than day 14 (weekends, holidays)
SETTLE_AFTER_DAYS = 10     # if day 14 falls in a long closure (Eid), the first price after it closes the question
SEASON_HALF_WINDOW = 30    # "same season" = start dates within 30 days of the same day of year
MIN_SEASON_WINDOWS = 60    # below this many past periods the usual rate falls back to the all-year rate
# False spikes. Prices published on public holidays and collective-leave days are not used at all (few markets report).
# On other days a price is a false spike when it sits this far (log change) from the 5 days before AND the 3 days after,
# on the same side of both. "last" is the stricter limit for the newest day, which has no days after it yet.
SPIKE_LIMIT = {"fast": 0.10, "seasonal": 0.08}
SPIKE_LIMIT_LAST = {"fast": 0.20, "seasonal": 0.10}
CONFIRM_DAYS = 3           # a closing price is final once 3 later published days exist
# Days between a price's date and its publication. The table is updated 10:00-13:00 WIB on working days and may be
# revised until the next day (https://www.bi.go.id/hargapangan/Informasi/FAQ). A forecast is issued at the end of the
# question date, so a price dated that day counts as published.
PUBLISH_LAG_DAYS = 0
RECENT_YEARS = 3           # second baseline: the usual rate from the last 3 years only
FIRST_TEST_ORIGIN = "2021-01-01"  # questions from here on are scored; earlier ones are history
FIRST_ORIGIN = "2019-01-07"  # first weekly question date; 2018 is kept as history for the inputs

# key: (name in the price table, English label, group, crop whose growing regions supply the weather)
FOODS = {
    "cabai_rawit": ("Cabai Rawit", "bird's eye chili", "fast", "cabai_rawit"),
    "cabai_merah": ("Cabai Merah", "red chili", "fast", "cabai_besar"),
    "bawang_merah": ("Bawang Merah", "shallots", "fast", "bawang_merah"),
    "daging_ayam": ("Daging Ayam", "chicken", "seasonal", None),
    "bawang_putih": ("Bawang Putih", "garlic", "seasonal", None),
    "telur_ayam": ("Telur Ayam", "eggs", "seasonal", None),
}

# question key -> signed change over the horizon; positive = rise of at least, negative = fall of at least
THRESHOLDS = {
    "fast": {"up10": 0.10, "up20": 0.20, "down10": -0.10},
    "seasonal": {"up5": 0.05, "up10": 0.10, "down5": -0.05},
}

# Top five producing regencies per crop in 2024 (Ministry of Agriculture horticulture production table),
# with their share of national production as the weight. Coordinates are the regency seat.
# Limitation: the 2024 choice and weights are applied to every year, including question dates before that table
# existed, so the rain inputs of the historical test carry that hindsight.
GROWING_REGIONS = {
    "cabai_rawit": [("Kediri", -7.817, 112.017, 7.1), ("Malang", -7.980, 112.630, 5.8), ("Lombok Timur", -8.650, 116.532, 4.1),
                    ("Temanggung", -7.319, 110.193, 3.6), ("Garut", -7.245, 107.921, 3.4)],
    "cabai_besar": [("Kerinci", -2.056, 101.391, 11.1), ("Garut", -7.245, 107.921, 7.2), ("Bandung", -7.033, 107.518, 6.1),
                    ("Karo", 3.100, 98.491, 4.9), ("Simalungun", 2.959, 99.069, 3.2)],
    "bawang_merah": [("Brebes", -6.869, 109.038, 19.6), ("Solok", -0.801, 100.657, 10.3), ("Nganjuk", -7.605, 111.903, 9.9),
                     ("Enrekang", -3.565, 119.770, 9.8), ("Bima", -8.460, 118.727, 5.1)],
}
RAIN_START = "2008-01-01"      # ten years of rain before the first price, for the "normal for the season" figure
# ERA5, the slowest source in the archive blend, is published with a delay of 5 days
# (https://open-meteo.com/en/docs/historical-weather-api). Rain of day d is usable only when d + 5 is before the
# question date.
RAIN_DELAY_DAYS = 5
HEAVY_RAIN_MM = 50.0           # a day at or above this counts as a heavy-rain day
