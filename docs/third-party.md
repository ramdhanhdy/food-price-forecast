# Third-party data and software

No licence is granted yet. Third-party data keeps its own terms. Terms were read on 22 December 2026. This is a record of what was found, not legal advice.

"Public copy" means the files meant for publication. It leaves out some files that a working copy has.

## Bank Indonesia, PIHPS Nasional

- **What is used:** daily national food prices from traditional markets, 2018 to 21 December 2026. Market type 1 is "Pasar Tradisional" ([reference list](https://www.bi.go.id/hargapangan/WebSite/TabelHarga/GetRefPriceType)).
- **Attribution:** Sumber: Bank Indonesia, Pusat Informasi Harga Pangan Strategis (PIHPS) Nasional.
- **Terms:** the [site](https://www.bi.go.id/hargapangan/) says "Hak Cipta © 2022 PIHPS Nasional - Semua Hak Dilindungi" (all rights reserved). No reuse permission was found there or in the [FAQ](https://www.bi.go.id/hargapangan/Informasi/FAQ).
- **Not in a public copy:** `data/prices.csv`, `data/questions.csv`, `data/inputs.csv`, `data/example_request.json` and the price snapshots in `research/`.
- **In a public copy:** results worked out from the prices. `data/forecasts.csv` has yes/no outcomes and rates, and `results/` has scores. The documents quote a few single prices as examples, and `DESIGN.html` shows how often prices moved. Including these is this project's choice. It is not a permission from Bank Indonesia.

## Open-Meteo

- **What is used:** daily rainfall at 14 points, from the Historical Weather API, Best Match: a blend of ECMWF IFS, ERA5 and ERA5-Land.
- **Attribution:** [Weather data by Open-Meteo.com](https://open-meteo.com/), licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
- **Changes made:** this project averages the points by production share and totals the rain over 14 and 30 days.
- **Terms:** [licence](https://open-meteo.com/en/licence) and [terms of use](https://open-meteo.com/en/terms). The free API is for non-commercial use only, with call limits. The stored snapshot was fetched through it. Commercial use of the API needs a paid plan.
- **In a public copy:** yes, `data/rain.csv`.

## Copernicus Climate Change Service and ECMWF

- **What is used:** ERA5, ERA5-Land and ECMWF IFS values, received through Open-Meteo.
- **Attribution:** Contains modified Copernicus Climate Change Service information 2026. Neither the European Commission nor ECMWF is responsible for any use that may be made of the Copernicus information or data it contains.
- **Terms:** [licence to use Copernicus Products](https://cds.climate.copernicus.eu/licences/licence-to-use-copernicus-products), which gives the notice wording above. ECMWF has [announced](https://forum.ecmwf.int/t/cc-by-licence-to-replace-licence-to-use-copernicus-products-on-02-july-2025/13464) that CC BY 4.0 replaced it from 2 July 2025.
- **In a public copy:** yes, as part of `data/rain.csv`.

## Ministry of Agriculture of Indonesia

- **What is used:** horticulture production by regency, 2024, to pick growing regions and their weights.
- **Attribution:** Sumber: Kementerian Pertanian, Direktorat Jenderal Hortikultura, Jumlah Produksi Komoditas Pertanian Sektor Hortikultura Level Kabupaten/Kota Tahun 2024, diolah.
- **Terms:** [dataset page](https://satudata.pertanian.go.id/datasets/detail_data/392). No reuse licence was found on the data portal. Permission for commercial reuse is not confirmed.
- **In a public copy:** the region names and weights in `src/pangan/config.py`. The spreadsheet itself is not included.

## TypeSafe Jev (optional)

- **What is used:** a paid model service, only when run with a key.
- **Terms:** [customer agreement](https://typesafe.ai/legal/mca).
- **In a public copy:** no requests and no recorded answers. Summary scores of recorded answers are reported.

## Research snapshots

These were looked at while choosing a source. The code does not use them. None is in a public copy.

| Source | What was saved | Terms |
|---|---|---|
| National Food Agency (Bapanas) | today's and yesterday's prices | [Terms](https://badanpangan.go.id/syarat-dan-ketentuan) forbid copying and redistributing. |
| Ministry of Trade, SP2KP | one web page, no price table | [Satu Data Kemendag terms](https://satudata.kemendag.go.id/syarat-ketentuan) |
| Info Pangan Jakarta | an error response, no data | No reuse terms found. |
| World Food Programme, via HDX | dataset description, no prices | [Dataset page](https://data.humdata.org/dataset/wfp-food-prices-for-indonesia), CC BY-IGO |

## Software

Python packages are installed from PyPI by `uv`. Their code is not copied into this repository.

| Package | Used for | Licence |
|---|---|---|
| [`holidays`](https://pypi.org/project/holidays/) | public holidays and collective leave | MIT |
| [`hijridate`](https://pypi.org/project/hijridate/) | Umm al-Qura dates for Ramadan and Eid | MIT |
| [`pandas`](https://pypi.org/project/pandas/) | tables | BSD-3-Clause |
| [`scikit-learn`](https://pypi.org/project/scikit-learn/) | logistic regression | BSD-3-Clause |

`pytest` and the packages these depend on keep their own licences. `uv.lock` lists the exact versions.
