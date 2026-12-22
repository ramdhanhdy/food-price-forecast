# Food Price Outlook

A historical test of two-week food price forecasts for Indonesia.

The goal is a weekly outlook for restaurant and retail buyers: which staple food prices may jump or fall, compared with what is usual for the season. That outlook does not exist yet. Nothing here is buying advice.

## The test

Each week, each food gets yes/no questions that the price data can settle, for example "Will the national price of bird's eye chili be at least 10% higher in 14 days?"

Foods: bird's eye chili, red chili, shallots, chicken, garlic, eggs.

Three offline forecasters answer every settled question and are scored on the same rows:

- the usual rate for the season;
- the usual rate over the last three years;
- a small statistical model.

## Results

**The statistical model showed no clear lead over the seasonal usual rate.**

5,508 settled questions, question dates 4 January 2021 to 30 November 2026. Brier score, lower is better.

| Forecaster | Brier score | Against the seasonal rate |
|---|---|---|
| Seasonal usual rate | 0.0628 | baseline |
| Last three years | 0.0644 | 2.5% worse |
| Statistical model | 0.0607 | 3.4% better, unclear |

90% range of the score difference, statistical model minus seasonal rate: −0.0044 to +0.0001. The range includes zero. Without garlic the lead is 0.7%, also unclear.

Of 18 food questions, the statistical model has a lower Brier score than the seasonal rate on 13. On the stricter 90% range test it is better on none. That test gives no verdict for a question with fewer than 10 "yes" or 10 "no" outcomes.

## Jev comparison

A fresh run of `jev-1.16.0` covered all **5,508 questions** in 1,836 requests. Jev scored **0.060288**, a 4.1% lower Brier score than the seasonal rate (0.062837). Its small lead over logistic regression (0.060711) was inconclusive: the 90% interval for the paired difference was −0.002497 to +0.001605.

The models saw different inputs, and Jev may have encountered the historical period during training. These results do not establish a live forecasting advantage. See the [paired comparisons](results/jev/comparisons_jev.csv), [coverage](results/jev/coverage_jev.csv) and [method](docs/method.md). The paid run is separate from the reproducible offline benchmark; raw API responses are excluded.

## Limits

- Historical test only, with no live record.
- National average price, not a supplier's price.
- One price snapshot. Weather and calendar inputs carry some hindsight.
- Thresholds and the cleaning method were chosen after looking at the data.
- Weekly questions overlap, so there is less evidence than the question count suggests.

The full list, the timing rules and a worked example are in [docs/method.md](docs/method.md).

## Reproduce

You need Python 3.12 or later and [uv](https://docs.astral.sh/uv/). Neither level needs a key.

### Level 1: score the stored forecasts

This works from a public copy. The first command downloads packages. The rest run offline.

```
uv sync --locked
uv run pytest                      # 55 tests
uv run python -m pangan.score
```

It reads `data/forecasts.csv`, which holds outcomes, usual rates and model forecasts, with no prices. It reproduces `results/scores.csv`, `results/comparisons.csv` and `results/calibration.csv`.

To compare without overwriting the stored results:

```
uv run python -m pangan.score --out ../score-check --check results
```

Level 1 checks the scoring. It does not check how the forecasts or outcomes were made.

### Level 2: full rebuild

This needs a network. It downloads prices from Bank Indonesia and rain from Open-Meteo, then rebuilds everything:

```
uv run python -m pangan.build download   # prices.csv, rain.csv
uv run python -m pangan.build inputs     # questions.csv, inputs.csv, requests.jsonl
uv run python -m pangan.model            # forecasts.csv
uv run python -m pangan.score            # results/
```

It overwrites the stored rain data, forecasts and results. The numbers can drift if a source has revised its data. The sources' terms apply to what you download. The free Open-Meteo API is for non-commercial use.

## Optional decision model

This needs a paid key and `data/requests.jsonl` from `build inputs`. Answers are used only for requests that match exactly:

```
JEV_API_KEY=... uv run python -m pangan.jev
uv run python -m pangan.score --jev data/jev_answers.jsonl --requests data/requests.jsonl --out results/jev
```

The second command writes separate `*_jev.csv` files and leaves the main results unchanged.

## What a public copy contains

Included: the code, the documents, `data/forecasts.csv`, `data/rain.csv` and `results/`.

Not included: `data/prices.csv`, `data/questions.csv`, `data/inputs.csv`, `data/example_request.json` and `research/`. The Bank Indonesia price site says all rights reserved and gives no reuse permission. The National Food Agency's terms forbid redistribution of its data, which is in `research/`.

## Files

- `src/pangan/config.py`: foods, thresholds, regions, delays and cleaning limits.
- `src/pangan/prices.py`, `weather.py`, `festive.py`: data loading and cleaning.
- `src/pangan/questions.py`: question dates, settlement, usual rates.
- `src/pangan/features.py`, `build.py`: inputs known on the question date.
- `src/pangan/model.py`: the statistical model.
- `src/pangan/score.py`: scoring and comparisons.
- `src/pangan/state.py`, `jev.py`: the optional decision model.
- `docs/method.md`: method and limits.
- `docs/third-party.md`: sources, attribution and terms.
- `results/archive/`: scores from earlier runs, kept for comparison.
- `DESIGN.html`: the design note written before the test.

## Data and licence

No licence is granted yet. Third-party data keeps its own terms. Details are in [docs/third-party.md](docs/third-party.md).

- Prices: Bank Indonesia, [PIHPS Nasional](https://www.bi.go.id/hargapangan), traditional markets.
- Rain: Open-Meteo Historical Weather API, Best Match: a blend of ECMWF IFS, ERA5 and ERA5-Land. [Weather data by Open-Meteo.com](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Contains modified Copernicus Climate Change Service information 2026. Neither the European Commission nor ECMWF is responsible for any use of it.
- Growing regions: Ministry of Agriculture of Indonesia, horticulture production 2024.
- Holidays: the `holidays` library. Ramadan and Eid: the `hijridate` library.