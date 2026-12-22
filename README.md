# Food Price Outlook

**Can a forecast tell a food buyer more about the next two weeks than the season already does?**

This project tests that on six Indonesian staple foods. It is historical research: no live forecasts exist, and nothing here is buying advice.

<picture>
  <source media="(max-width: 600px)" srcset="docs/figures/overview-narrow.svg">
  <img src="docs/figures/overview.svg" alt="Timeline of 18 weekly questions from 2021 to 2026. The answer was yes 373 times in 5,508 questions. Most marks are for bird's eye chili and red chili. Some questions, such as garlic falling 5% or chicken rising 10%, never came true." width="840">
</picture>

## What we found

- **The small statistical model showed no clear lead.** Its error score was 3.4% lower than the seasonal rate, but the 90% range of the difference includes zero.
- **Jev, a paid outside model, did beat the seasonal rate**, by 4.1%. It may have seen these years in training, so this is a best case.
- **Between the two models, the result is inconclusive.** They also saw different inputs.
- **The statistical model is reliable at low chances and overconfident at high ones.** When it said more than 50%, the move happened in 14 of 56 cases.

<picture>
  <source media="(max-width: 600px)" srcset="docs/figures/comparison-narrow.svg">
  <img src="docs/figures/comparison.svg" alt="Differences in Brier score with 90% ranges. Against the seasonal rate: last three years +0.0016, no range published; logistic regression −0.0021, range −0.0044 to +0.0001, unclear; Jev −0.0025, range −0.0037 to −0.0015, better. Jev against logistic regression: −0.0004, range −0.0025 to +0.0016, unclear." width="840">
</picture>

All four forecasters answered the same 5,508 settled questions, dated 4 January 2021 to 30 November 2026. The Brier score is the average squared gap between the stated chance and what happened, so lower is better.

| Forecaster | Brier score | Against the seasonal rate | Can you reproduce it here? |
|---|---|---|---|
| Seasonal rate: how often it happened at this time of year | 0.062837 | baseline | yes |
| The same rate over the last three years | 0.064415 | 2.5% worse | yes |
| Statistical model (logistic regression) | 0.060711 | 3.4% better, unclear | yes |
| Jev (`jev-1.16.0`, paid) | 0.060288 | 4.1% better | no, totals only |

Without garlic, the statistical model's lead falls to 0.7%, also unclear. On single questions it has a lower score than the seasonal rate on 13 of 18, and passes the 90% range test on none.

**[Explore the interactive dashboard](https://ramdhanhdy.github.io/food-price-forecast/)** · [Read the full report](https://ramdhanhdy.github.io/food-price-forecast/RESULTS.html)

Pick a food and a price move, set an alert threshold, and check calibration. To explore offline, download the repository and open [`index.html`](index.html).

## The business question

A restaurant group or retailer can buy early, wait, or change the menu. Experienced buyers already know that chili tends to jump in December. So the bar is not "can we predict prices" but "can we add something to what the season tells us".

Each week, each food gets three yes/no questions that the price data can settle. For example: "Will the national price of bird's eye chili be at least 10% higher in 14 days?"

- **Bird's eye chili, red chili, shallots:** up 10%, up 20%, down 10%.
- **Chicken, garlic, eggs:** up 5%, up 10%, down 5%.

## Can the stated chances be trusted?

<picture>
  <source media="(max-width: 600px)" srcset="docs/figures/calibration-narrow.svg">
  <img src="docs/figures/calibration.svg" alt="Stated chance against what happened for the logistic regression. 0 to 5%: said 2%, happened 2%, 64 of 3,046 cases. 5 to 10%: said 7%, happened 7%, 66 of 999. 10 to 20%: said 14%, happened 12%, 102 of 838. 20 to 30%: said 24%, happened 24%, 86 of 365. 30 to 50%: said 37%, happened 20%, 41 of 204. 50 to 100%: said 61%, happened 25%, 14 of 56." width="840">
</picture>

Up to about 30%, what the model said is close to what happened. Above that it overstates. There is no such chart for Jev, because its individual answers are not public.

## An example for a buyer

*The costs here are made up. The counts come from the public forecasts.*

A buyer for a restaurant group can order two weeks of bird's eye chili today or wait. Three costs matter:

- **Buying early** ties up cash and cold storage, and some chili spoils.
- **A false alarm** means paying that for nothing.
- **A missed jump** means buying at the higher price.

Say a missed jump costs her five times as much as buying early. Then acting makes sense when the chance of a jump is above 1 in 5, or 20%. Over the 306 test weeks, a 10% jump happened 54 times:

| Acting at 20% or more | Alerts | Right | False alarms | Missed jumps |
|---|---|---|---|---|
| Seasonal rate | 126 | 33 | 93 | 21 |
| Statistical model | 89 | 29 | 60 | 25 |

The model would have raised 33 fewer false alarms and missed 4 more jumps. If spoilage hurts most, that looks useful. If running short hurts most, it does not. Both miss more than a third of the jumps.

Two cautions:

- **A stockout is a different risk.** This test covers prices, not whether a supplier can deliver. If an empty kitchen is the real fear, safety stock and a second supplier matter more than a price forecast.
- **This is not a savings estimate.** It is one food and one line, counted on known history. At high chances the model overstates, so a buyer who only acts at 40% should not take that 40% at face value.

## Research, not live predictions

| Part | Status |
|---|---|
| Historical test of three key-free forecasters | Done. Scores can be recomputed from this repository. |
| Jev on the same questions | Done once, as a paid run of 1,836 requests. Only the totals are public. |
| Weekly outlook with live forecasts | Does not exist. |
| Track record of live forecasts | Does not exist. |

For Jev, every answer was matched to the exact facts for that food and week, and all 5,508 questions were covered. That makes the questions the same for all four, not the inputs: Jev also got price levels, more calendar fields and rain amounts. See the [paired comparisons](results/jev/comparisons_jev.csv), [coverage](results/jev/coverage_jev.csv) and [method](docs/method.md#optional-decision-model-jev).

## Limits

- Historical test only, with no live record.
- National average price in traditional markets, not a supplier's price.
- One price snapshot. Weather and calendar inputs carry some hindsight.
- The price moves and the cleaning method were chosen after looking at the data.
- Weekly questions overlap, so there is less evidence than the question count suggests.
- Jev may have encountered the test years during training.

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

To rebuild the results page and the charts above from the same files, or check that they are up to date:

```
uv run python tools/build_site.py
uv run python tools/build_site.py --check
```

### Level 2: full rebuild

This needs a network. It downloads prices from Bank Indonesia and rain from Open-Meteo, then rebuilds everything:

```
uv run python -m pangan.build download   # prices.csv, rain.csv
uv run python -m pangan.build inputs     # questions.csv, inputs.csv, requests.jsonl
uv run python -m pangan.model            # forecasts.csv
uv run python -m pangan.score            # results/
```

It overwrites the stored rain data, forecasts and results. The numbers can drift if a source has revised its data. The sources' terms apply to what you download. The free Open-Meteo API is for non-commercial use.

### Optional: the paid model

This needs a paid key and `data/requests.jsonl` from `build inputs`. Answers are used only for requests that match exactly:

```
JEV_API_KEY=... uv run python -m pangan.jev
uv run python -m pangan.score --jev data/jev_answers.jsonl --requests data/requests.jsonl --out results/jev
```

The second command writes separate `*_jev.csv` files and leaves the main results unchanged.

## What a public copy contains

Included: the code, the documents, the results page, `data/forecasts.csv`, `data/rain.csv` and `results/`.

Not included: `data/prices.csv`, `data/questions.csv`, `data/inputs.csv`, `data/example_request.json` and `research/`. The Bank Indonesia price site says all rights reserved and gives no reuse permission. The National Food Agency's terms forbid redistribution of its data, which is in `research/`. Raw Jev answers are not included either.

<details>
<summary>Files</summary>

- `src/pangan/config.py`: foods, thresholds, regions, delays and cleaning limits.
- `src/pangan/prices.py`, `weather.py`, `festive.py`: data loading and cleaning.
- `src/pangan/questions.py`: question dates, settlement, usual rates.
- `src/pangan/features.py`, `build.py`: inputs known on the question date.
- `src/pangan/model.py`: the statistical model.
- `src/pangan/score.py`: scoring and comparisons.
- `src/pangan/state.py`, `jev.py`: the optional paid model.
- `tools/build_site.py`, `site_template.html`: build `index.html`, `assets/data.js` and `docs/figures/`.
- `assets/site.css`, `site.js`: style and controls of the results page.
- `RESULTS.html`: the full written report.
- `docs/method.md`: method and limits.
- `docs/third-party.md`: sources, attribution and terms.
- `results/archive/`: scores from earlier runs, kept for comparison.
- `DESIGN.html`: the design note written before the test.

</details>

## Data and licence

No licence is granted yet. Third-party data keeps its own terms. Details are in [docs/third-party.md](docs/third-party.md).

- Prices: Bank Indonesia, [PIHPS Nasional](https://www.bi.go.id/hargapangan), traditional markets.
- Rain: Open-Meteo Historical Weather API, Best Match: a blend of ECMWF IFS, ERA5 and ERA5-Land. [Weather data by Open-Meteo.com](https://open-meteo.com/) ([CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)). Contains modified Copernicus Climate Change Service information 2026. Neither the European Commission nor ECMWF is responsible for any use of it.
- Growing regions: Ministry of Agriculture of Indonesia, horticulture production 2024.
- Holidays: the `holidays` library. Ramadan and Eid: the `hijridate` library.
