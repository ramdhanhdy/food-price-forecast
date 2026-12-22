# Method

How the historical test works, what it assumes, and where it can be wrong.

## Questions

One set of yes/no questions per food per week. The question date is the first working day with a published price from Monday on. A week without one has no questions.

Each question asks about the price 14 days after the question date.

| Foods | Questions |
|---|---|
| Bird's eye chili, red chili, shallots | at least 10% higher; at least 20% higher; at least 10% lower |
| Chicken, garlic, eggs | at least 5% higher; at least 10% higher; at least 5% lower |

Price history starts in 2018. Questions start in January 2019. Questions from January 2021 on are scored.

## Cutoffs

A forecast counts as issued at the end of the question date.

Bank Indonesia collects prices from 09:00 to 11:00 WIB on working days. It refreshes the table from 10:00 to 13:00. It may revise a price until the next day ([PIHPS FAQ](https://www.bi.go.id/hargapangan/Informasi/FAQ)).

| Information | Rule |
|---|---|
| Price on the question date | Used. It is the price the question compares with. |
| Past outcomes, for the usual rate | The outcome must be known strictly before the question date. |
| Past outcomes, for model training | The outcome must be known strictly before the first day of the quarter. |
| Rainfall | Only days at least 6 days before the question date. |
| Ramadan and Eid dates | Computed calendar, known years ahead. |

An outcome is "known" on the third published working day after the closing day. If the closing price was replaced as a false spike, the count starts at the next trusted day. No extra publication delay is added. This is an assumption.

The rain delay is 5 days: day *d* is used only when *d* + 5 is before the question date. Five days is the published delay of ERA5, the slowest part of the weather blend. It is a cautious cutoff, not a record of when each value appeared.

As a check, 16 question dates and 8 quarter starts were rebuilt with all later prices and rain replaced by random values. There were no differences.

## Cleaning the prices

The national average can jump on public holidays and collective-leave days. We assume this happens because few markets report. No market counts were checked.

1. Prices published on public holidays and collective-leave days are not used.
2. On other days, a price is a false spike when it differs from both the five published days before and the three after, in the same direction. The limit is 0.10 in log price (about 10%) for the chilies and shallots, and 0.08 for the others.
3. The newest day has no days after it. It is a spike only above a stricter limit: 0.20 for the chilies and shallots, 0.10 for the others.
4. A spike is replaced by a line between the trusted days around it. If it is the newest day, the last trusted price is used.

On a question date, the rules run only on data up to that date. The limits are in `src/pangan/config.py`.

## Settlement

A question compares two cleaned prices:

- the price as it was known on the question date;
- the closing price on day 14.

If day 14 has no price, the last price up to 4 days earlier is used. If there is none, the first price up to 10 days after day 14 is used. If there is still none, the question stays open. An outcome is final only when it is known, as defined above. No person decides an outcome.

## Usual rates

The seasonal usual rate is the share of past periods in which the same question was true.

- A period counts only if its outcome was known before the question date and it started more than 21 days before that date.
- "Same season" means a start date within 30 days of the same day of the year.
- With fewer than 60 such periods, all past periods are used.

The second usual rate applies the same rules to the last three years only.

The 21-day gap is an older rule that is still applied. With only the "known before" rule, the seasonal Brier score would be 0.06276 instead of 0.06284.

## Statistical model

A logistic regression for each question, shared by the foods of one group. It is refitted every quarter.

Inputs:

- price changes over 7, 14, 30 and 90 days, position in the one-year range, typical daily move;
- the seasonal usual rate;
- month, Ramadan, closeness to Eid al-Fitr and to New Year, and which food;
- for the chilies and shallots, rain compared with normal and heavy-rain days.

With fewer than 5 past "yes" outcomes, the model is not fitted and the usual rate is used. The `source` column of `data/forecasts.csv` marks these rows.

## Rainfall

Source: Open-Meteo Historical Weather API, Best Match: a blend of ECMWF IFS, ERA5 and ERA5-Land.

For each crop, daily rain is read at the seats of the top five producing regencies and weighted by their share of 2024 production. "Normal" is the mean of the same calendar period in earlier years. Rain is not used for chicken, garlic or eggs.

## Optional decision model (Jev)

Jev is a paid outside model. It gets the facts for one food and date as text and returns a probability for each question. Its inputs are not the same as the statistical model's: it also gets price levels, more calendar fields and rain amounts. Variety prices are in the request, but the instruction does not name them.

A recorded answer is scored only when the model name, facts and questions match the current request exactly. Other answers are left out, never filled in. Jev is compared with the other forecasters on the same questions only. The full rerun stored a request fingerprint at inference time and matched all 5,508 settled questions. It supersedes the earlier partial comparison.

The recorded answers are not in this repository, so Jev figures cannot be reproduced from it.

## Scoring

The Brier score is the mean squared gap between the stated probability and the outcome (1 or 0). Lower is better.

A comparison is the forecaster's Brier score minus the baseline's. Its 90% range comes from resampling blocks of four weeks (20,000 draws, seed 7). All foods in a block stay together.

| Verdict | Meaning |
|---|---|
| better | the whole range is below zero |
| worse | the whole range is above zero |
| unclear | the range includes zero |
| insufficient_events | fewer than 10 "yes" or fewer than 10 "no" outcomes |

Every settled test question needs all three key-free forecasts. A missing one stops the scoring.

The design note of 21 December 2026 said a forecast is shown where it "beats the seasonal rate". The 90% range test is stricter and was added when the first scores were made. The minimum of 10 outcomes was added in the later correction, after the first scores were seen. Without it, several questions with hardly any events would show as better. The results page reports both the "beats" count and the range test.

## One timing example

Bird's eye chili, question date Monday 17 March 2025. Prices are from Bank Indonesia's PIHPS table.

| Date | What happens |
|---|---|
| 11 March | Last day of rain the forecast may use. |
| 17 March | Forecast issued. Price 74,900 rupiah. |
| 27 March | Last working day before day 14. Price 80,550. |
| 28 March to 7 April | Holidays and collective leave. Published prices are not used. |
| 31 March | Day 14 (Eid al-Fitr). The question closes on the 27 March price: up 7.5%. |
| 8, 9, 10 April | First, second and third working day with a price after the 27th. |
| 10 April | The outcome is known: "no" to all three questions. |

The model fitted for the quarter starting 1 April 2025 must not use this question. Its outcome was not yet known, although day 14 had passed.

## Changes since the first results

- The cleaning method was changed after the first scores were seen.
- The timing rules were tightened afterwards: rain is delayed, the usual rates use only known outcomes, and the model trains only on known outcomes.
- A recorded Jev answer now counts only for an unchanged request.
- No outcome changed. The statistical model's pooled Brier score went from 0.0606 to 0.0607.

Earlier scores are kept in `results/archive/`:

- `scores_median_smoothing.csv`: the first cleaning method. It covers a slightly different set of questions.
- `scores_2026-12-21.csv`: the current cleaning method, before the timing rules were tightened.

Both include Jev figures that cannot be reproduced from this repository.

## Limits

- **Historical test only.** There is no live record yet.
- **National average, traditional markets.** A buyer's own price can differ.
- **One price snapshot,** downloaded on 21 December 2026. Later revisions by Bank Indonesia cannot be ruled out, and earlier versions of the table do not exist here.
- **Publication delay is assumed to be zero days.** With one extra day, the seasonal Brier score stays at 0.06284 and the statistical model's is 0.06068 instead of 0.06071.
- **Rain is not what a reader saw then.** Today's archive is not the vintage available on the question date.
- **The weather blend changes over time.** ECMWF IFS starts in 2017, so "normal for the season" compares values from different models.
- **Hindsight in the regions.** The 2024 regencies and weights are applied to all years.
- **Hindsight in the calendar.** The holiday list is the current library version. Computed Islamic dates can differ from the official date by one day.
- **Choices made after seeing data.** Question thresholds were set after looking at 2018 to 2026 prices, which include the test years. The cleaning method was changed after the first scores were seen, and the statistical model's score improved. The spike limits were chosen with the history in view. No data was held back.
- **Questions overlap.** Weekly 14-day periods share days, and the three questions for a food are linked. The number of independent cases is much smaller than the number of questions.
- **Many comparisons** are made, with no correction. Some clear results can be chance.
- **Rare events** carry little information.
- **Jev may have seen these years in training.** Its historical score is a best case.
- **Policy shocks,** such as price caps or export bans, are not in the inputs.
- **Rain's value has not been tested** on its own.

## Data sources and licence

No licence is granted yet. Third-party data keeps its own terms. A public copy does not include the price data. Sources, attribution and terms are in [third-party.md](third-party.md).