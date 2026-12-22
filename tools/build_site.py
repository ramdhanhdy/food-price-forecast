"""Build the results page and the README charts from the tracked result files.

Usage: python tools/build_site.py [--check]

Reads data/forecasts.csv and results/, writes index.html, assets/data.js and docs/figures/*.svg. Every number on the
page and in the charts comes from those files. The build stops if they disagree with each other. The output is the
same on every run. --check writes nothing and fails if a built file is out of date.
"""
import argparse
import csv
import json
import sys
from html import escape
from pathlib import Path

from pangan.config import FIRST_TEST_ORIGIN, FOODS, ROOT, THRESHOLDS

TEMPLATE = Path(__file__).with_name("site_template.html")
FIGURES = "docs/figures"
NAMES = {"seasonal": "Seasonal rate", "recent": "Last three years", "stat": "Logistic regression", "jev": "Jev"}
COLUMNS = {"seasonal": "usual_rate", "recent": "recent_rate", "stat": "p_stat"}   # Jev has no public weekly answers
VERDICTS = {"better": "better", "worse": "worse", "unclear": "unclear", "insufficient_events": "too few events"}
MINUS = "\u2212"


def read(path: str) -> list[dict]:
    with (ROOT / path).open(encoding="utf-8", newline="") as lines:
        return list(csv.DictReader(lines))


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"build_site: {message}")


def signed(value: float, digits: int = 4) -> str:
    return f"{MINUS if value < 0 else '+'}{abs(value):.{digits}f}"


def percent(value: float) -> str:
    return f"{value * 100:.0f}%"


def food_name(food: str) -> str:
    name = FOODS[food][1]
    return name[0].upper() + name[1:]


def question_name(food: str, question: str) -> str:
    change = THRESHOLDS[FOODS[food][2]][question]
    return f"{'Rise' if change > 0 else 'Fall'} of {abs(change) * 100:.0f}% or more"


def question_short(food: str, question: str) -> str:
    change = THRESHOLDS[FOODS[food][2]][question]
    return f"{'up' if change > 0 else 'down'} {abs(change) * 100:.0f}%"


def load() -> dict:
    """Everything shown, keyed by food and question, after checking that the files agree with each other."""
    weekly = {}
    for row in read("data/forecasts.csv"):
        if row["origin"] >= FIRST_TEST_ORIGIN and row["outcome"] != "":
            weekly.setdefault((row["food"], row["question"]), []).append(row)
    scores = {(r["food"], r["question"]): r for r in read("results/jev/scores_jev.csv")}
    pairs = {}
    for row in read("results/jev/comparisons_jev.csv"):
        pairs.setdefault((row["food"], row["question"]), {})[f"{row['forecaster']}_{row['baseline']}"] = row

    # the key-free results and the paid run must describe the same questions with the same numbers
    for row in read("results/scores.csv"):
        paid = scores[row["food"], row["question"]]
        require(all(paid[name] == value for name, value in row.items()), f"scores differ for {row['food']} {row['question']}")
    for row in read("results/comparisons.csv"):
        paid = pairs[row["food"], row["question"]][f"{row['forecaster']}_{row['baseline']}"]
        require(paid == row, f"comparisons differ for {row['food']} {row['question']}")
    for row in read("results/jev/coverage_jev.csv"):
        require(row["n_total"] == row["n_matched"] == scores[row["food"], row["question"]]["n"], "Jev coverage is not complete")

    origins = sorted({row["origin"] for rows in weekly.values() for row in rows})
    questions = []
    for food in FOODS:
        for question in THRESHOLDS[FOODS[food][2]]:
            rows = sorted(weekly[food, question], key=lambda row: row["origin"])
            require([row["origin"] for row in rows] == origins, f"{food} {question} does not cover every week")
            outcome = [int(row["outcome"]) for row in rows]
            chances = {name: [float(row[column]) for row in rows] for name, column in COLUMNS.items()}
            score = scores[food, question]
            require(len(rows) == int(score["n"]) and sum(outcome) == int(score["events"]), f"counts differ for {food} {question}")
            for name, values in chances.items():
                brier = sum((p - o) ** 2 for p, o in zip(values, outcome)) / len(rows)
                require(abs(brier - float(score[f"brier_{name}"])) < 1.5e-6, f"{name} score differs for {food} {question}")
            questions.append({"food": food, "question": question, "outcome": outcome, "chances": chances,
                              **figures(score, pairs[food, question])})
    total = figures(scores["all", "all"], pairs["all", "all"])
    require(sum(q["n"] for q in questions) == total["n"], "question counts do not add up")
    require(sum(q["events"] for q in questions) == total["events"], "event counts do not add up")

    calibration = {name: [] for name in COLUMNS}
    for row in read("results/calibration.csv"):
        low, high = float(row["bin_lo"]), float(row["bin_hi"])
        calibration[row["forecaster"]].append({"lo": low, "hi": high, "n": int(row["n"]), "events": int(row["events"]),
                                               "said": float(row["mean_forecast"]), "happened": float(row["observed"])})
    for name, bins in calibration.items():
        require(sum(b["n"] for b in bins) == total["n"] and sum(b["events"] for b in bins) == total["events"],
                f"{name} calibration counts do not add up")
    return {"origins": origins, "questions": questions, "all": total, "calibration": calibration}


def figures(score: dict, pairs: dict) -> dict:
    return {"n": int(score["n"]), "events": int(score["events"]),
            "brier": {name: float(score[f"brier_{name}"]) for name in NAMES},
            "pairs": {key: {"diff": float(row["diff"]), "lo": float(row["lo90"]), "hi": float(row["hi90"]),
                            "skill": float(row["skill"]), "verdict": row["verdict"]} for key, row in pairs.items()}}


def year_starts(origins: list[str]) -> list[tuple[str, int]]:
    starts = {}
    for index, origin in enumerate(origins):
        starts.setdefault(origin[:4], index)
    return list(starts.items())


# --- charts for the README -------------------------------------------------------------------------------------------

STYLE = """
.bg{fill:#fff}.ink{fill:#14201b}.muted{fill:#56625c}.line{stroke:#dfe5e1}.zero{stroke:#14201b}.lane{fill:#f1f5f2}
.rise{stroke:#c2331f}.fall{stroke:#0b7268}.risef{fill:#c2331f}.fallf{fill:#0b7268}
.season{fill:#66726b;stroke:#66726b}.stat{fill:#2450c8;stroke:#2450c8}.jev{fill:#a35f00;stroke:#a35f00}.gap{stroke:#b9c4be}
.hollow{fill:#fff}text{font-family:system-ui,-apple-system,"Segoe UI",Helvetica,Arial,sans-serif}.b{font-weight:650}
@media (prefers-color-scheme:dark){
.bg,.hollow{fill:#111714}.ink{fill:#e9efeb}.muted{fill:#a8b5ae}.line{stroke:#2e3a34}.zero{stroke:#e9efeb}.lane{fill:#1b2420}
.rise{stroke:#ff8069}.fall{stroke:#4fc3b5}.risef{fill:#ff8069}.fallf{fill:#4fc3b5}
.season{fill:#9aa7a0;stroke:#9aa7a0}.stat{fill:#8fadff;stroke:#8fadff}.jev{fill:#f0a63a;stroke:#f0a63a}.gap{stroke:#4a5851}}
""".strip()


def text(x: float, y: float, body: str, css: str = "ink", size: int = 15, anchor: str = "start") -> str:
    where = "" if anchor == "start" else f' text-anchor="{anchor}"'
    return f'<text x="{x:g}" y="{y:g}" class="{css}" font-size="{size}"{where}>{escape(body, quote=False)}</text>'


def svg(width: int, height: int, title: str, description: str, parts: list[str]) -> str:
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" '
            f'role="img" aria-labelledby="t d">\n<title id="t">{escape(title)}</title>\n<desc id="d">{escape(description)}</desc>\n'
            f'<style>{STYLE}</style>\n<rect class="bg" width="{width}" height="{height}" rx="8"/>\n' + "\n".join(parts) + "\n</svg>\n")


def ticks(outcome: list[int], left: float, width: float, top: float, height: float) -> str:
    step = width / len(outcome)
    return "".join(f"M{left + (i + .5) * step:.1f} {top:g}v{height:g}" for i, hit in enumerate(outcome) if hit)


def overview_chart(data: dict, narrow: bool) -> str:
    """One lane per question, one mark per week in which the answer was yes."""
    total, weeks = data["all"], len(data["origins"])
    width, pad, size = (380, 14, 13) if narrow else (840, 24, 15)
    left, right = (74, 338) if narrow else (250, 768)
    parts = [text(pad, 32, f"{total['events']} yes answers in {total['n']:,} questions", "ink b", 17 if narrow else 20)]
    if narrow:
        parts += [text(pad, 53, f"One lane per question, {weeks} weeks each.", "muted", size),
                  text(pad, 71, "A mark is a week when it happened.", "muted", size)]
        legend, y = 92, 104
    else:
        parts.append(text(pad, 56, f"Each lane is one question asked for {weeks} weeks. A mark is a week when it happened.", "muted", size))
        legend, y = 32, 74
    x = pad if narrow else 600
    parts += [f'<rect class="risef" x="{x}" y="{legend - 11}" width="4" height="13"/>', text(x + 10, legend, "price rise", "ink", size),
              f'<rect class="fallf" x="{x + 100}" y="{legend - 11}" width="4" height="13"/>', text(x + 110, legend, "price fall", "ink", size)]
    first = y
    food = None
    for q in data["questions"]:
        if q["food"] != food:
            food = q["food"]
            y += 8
            if narrow:
                y += 16
                parts.append(text(pad, y - 4, food_name(food), "ink b", size))
            else:
                parts.append(text(pad, y + 13, food_name(food), "ink b", size))
        css = "rise" if q["question"].startswith("up") else "fall"
        parts += [text(left - 8, y + 13, question_short(food, q["question"]), "muted", size, "end"),
                  f'<rect class="lane" x="{left}" y="{y + 1}" width="{right - left}" height="15"/>',
                  f'<path class="{css}" stroke-width="{1.4 if narrow else 2}" d="{ticks(q["outcome"], left, right - left, y + 1, 15)}"/>',
                  text(width - pad, y + 13, str(q["events"]), "ink", size, "end")]
        y += 18
    for year, index in year_starts(data["origins"]):
        x = left + index / weeks * (right - left)
        parts += [f'<path class="line" d="M{x:.1f} {y + 2}v6"/>', text(x, y + 22, f"’{year[2:]}" if narrow else year, "muted", size)]
    require(y > first, "no lanes drawn")
    names = "; ".join(f"{food_name(q['food'])} {question_short(q['food'], q['question'])}: {q['events']}" for q in data["questions"])
    return svg(width, y + 36, f"{total['events']} yes answers in {total['n']:,} weekly questions",
               f"Weeks out of {weeks} in which each question came true. {names}.", parts)


def comparison_chart(data: dict, narrow: bool) -> str:
    """Score differences with their published 90% ranges. Left of zero is better."""
    brier, pairs = data["all"]["brier"], data["all"]["pairs"]
    width, pad, size = (380, 14, 13) if narrow else (840, 24, 15)
    left, right = (22, 358) if narrow else (252, 590)
    low, high = -0.005, 0.0025
    scale = lambda value: left + (value - low) / (high - low) * (right - left)
    parts = [text(pad, 32, "Jev beat the season. The small model" if narrow else "Jev beat the season. The small model may have. Neither clearly beat the other.",
                  "ink b", 17 if narrow else 20)]
    y = 58
    if narrow:
        parts += [text(pad, 53, "may have. No clear winner of the two.", "ink b", 17), text(pad, 76, "Difference in Brier score, with 90% range.", "muted", size)]
        y = 78
    else:
        parts.append(text(pad, y, "Difference in Brier score with its 90% range. Lower is better, so left of zero is a lead.", "muted", size))
    recent = brier["recent"] - brier["seasonal"]
    groups = [(f"Against the seasonal rate ({brier['seasonal']:.4f})", [
                  ("recent", NAMES["recent"], f"scored {brier['recent']:.4f}", recent, None, "no range published"),
                  ("stat", NAMES["stat"], f"scored {brier['stat']:.4f}", None, pairs["stat_seasonal"], "unclear: range includes zero"),
                  ("jev", "Jev (paid model)", f"scored {brier['jev']:.4f}", None, pairs["jev_seasonal"], "better: range is below zero")]),
              ("Head to head", [("jev", "Jev against", "logistic regression", None, pairs["jev_stat"], "unclear: range includes zero")])]
    top = y + 22
    y = top
    rows, spoken = [], []
    for heading, members in groups:
        y += 24
        rows.append(text(pad, y, heading, "ink b", size))
        y += 10
        for css, name, detail, point, pair, note in members:
            if pair:
                require(note.startswith(VERDICTS[pair["verdict"]]), f"chart note does not match the verdict for {name}")
                point = pair["diff"]
            label = signed(point)
            span = f"{signed(pair['lo'])} to {signed(pair['hi'])}" if pair else ""
            if narrow:
                rows += [text(pad, y + 16, f"{name} {detail}" if pair and "against" in name else f"{name}, {detail}", "ink", size),
                         text(pad, y + 54, f"{label}{f' ({span})' if span else ''}", "ink", size), text(pad, y + 71, note, "muted", size)]
                line, step = y + 30, 84
            else:
                rows += [text(pad, y + 18, name, "ink", size), text(pad, y + 36, detail, "muted", 14),
                         text(610, y + 18, f"{label}{f'  ({span})' if span else ''}", "ink", 14), text(610, y + 36, note, "muted", 14)]
                line, step = y + 22, 50
            if pair:
                rows.append(f'<path class="{css}" stroke-width="5" stroke-linecap="round" stroke-opacity=".45" '
                            f'd="M{scale(pair["lo"]):.1f} {line}H{scale(pair["hi"]):.1f}"/>')
                rows.append(f'<circle class="{css}" cx="{scale(point):.1f}" cy="{line}" r="6.5"/>')
            else:
                rows.append(f'<circle class="season hollow" stroke-width="2.5" cx="{scale(point):.1f}" cy="{line}" r="6"/>')
            spoken.append(f"{name} {detail}: {label}{f', 90% range {span}' if span else ''}, {note}")
            y += step
    bottom = y + 2
    parts.append(f'<path class="zero" stroke-width="1.2" stroke-dasharray="3 3" d="M{scale(0):.1f} {top + 34}V{bottom}"/>')
    parts += rows
    for value in (-0.004, -0.002, 0, 0.002):
        parts += [f'<path class="line" d="M{scale(value):.1f} {bottom}v6"/>',
                  text(scale(value), bottom + 21, "0" if value == 0 else signed(value, 3), "muted", size, "middle")]
    parts += [text(scale(0) - 10, bottom + 41, "← better", "ink", size, "end"), text(scale(0) + 10, bottom + 41, "worse →", "ink", size)]
    return svg(width, bottom + 56, "How the four forecasters compare", ". ".join(spoken) + ".", parts)


def calibration_chart(data: dict, narrow: bool) -> str:
    """Said against happened, for each range of stated chance of the logistic regression."""
    bins = data["calibration"]["stat"]
    width, pad, size = (380, 14, 13) if narrow else (840, 24, 15)
    left, right = (22, 350) if narrow else (150, 610)
    scale = lambda value: left + value / 0.7 * (right - left)
    parts = [text(pad, 32, "Low chances held up. High ones did not." if narrow else "The small model’s low chances held up. Its high ones did not.",
                  "ink b", 17 if narrow else 20)]
    if narrow:
        parts.append(text(pad, 54, "Logistic regression, grouped by stated chance.", "muted", size))
        legend, y = 78, 92
    else:
        parts.append(text(pad, 57, f"Logistic regression, all {data['all']['n']:,} questions grouped by the chance it stated.", "muted", size))
        legend, y = 84, 100
        parts += [text(pad, legend, "Stated", "muted", 14), text(636, legend, "Happened / cases", "muted", 14)]
    x = left if narrow else left + 6
    parts += [f'<circle class="stat hollow" stroke-width="2.5" cx="{x}" cy="{legend - 5}" r="5.5"/>', text(x + 13, legend, "average said", "ink", size),
              f'<circle class="stat" cx="{x + 128}" cy="{legend - 5}" r="6"/>', text(x + 141, legend, "actually happened", "ink", size)]
    top, spoken = y, []
    rows = []
    for row in bins:
        band = f"{percent(row['lo'])} to {percent(row['hi'])}"
        said, happened = percent(row["said"]), percent(row["happened"])
        if narrow:
            rows += [text(pad, y + 18, band, "ink b", size), text(width - pad, y + 18, f"{row['events']} of {row['n']:,} happened", "muted", size, "end")]
            line, step = y + 34, 54
        else:
            rows += [text(pad, y + 26, band, "ink", size), text(636, y + 26, f"{row['events']} of {row['n']:,}", "ink", size)]
            line, step = y + 21, 42
        near, far = sorted((row["said"], row["happened"]))
        rows.append(f'<path class="gap" stroke-width="4" d="M{scale(near):.1f} {line}H{scale(far):.1f}"/>')
        rows.append(f'<circle class="stat hollow" stroke-width="2.5" cx="{scale(row["said"]):.1f}" cy="{line}" r="5.5"/>')
        rows.append(f'<circle class="stat" cx="{scale(row["happened"]):.1f}" cy="{line}" r="6"/>')
        if row["said"] - row["happened"] > 0.1:
            rows += [text(scale(row["happened"]) - 12, line + 5, happened, "ink b", size, "end"), text(scale(row["said"]) + 12, line + 5, said, "ink b", size)]
        else:
            rows.append(text(scale(far) + 13, line + 5, f"said {said}, happened {happened}", "muted", size))
        spoken.append(f"{band}: said {said}, happened {happened}, {row['events']} of {row['n']} cases")
        y += step
    for value in (0, .2, .4, .6):
        parts += [f'<path class="line" d="M{scale(value):.1f} {top}V{y + 6}"/>', text(scale(value), y + 23, percent(value), "muted", size, "middle")]
    return svg(width, y + 38, "Stated chance against what happened, logistic regression", ". ".join(spoken) + ".", parts + rows)


# --- the page ---------------------------------------------------------------------------------------------------------

def lanes(data: dict) -> str:
    out, food = [], None
    for q in data["questions"]:
        if q["food"] != food:
            out.append(("</div>\n" if food else "") + f'<div class="lane-group"><h3>{escape(food_name(q["food"]))}</h3>')
            food = q["food"]
        path = "".join(f"M{i + .5:g} 0V1" for i, hit in enumerate(q["outcome"]) if hit)
        label = f"{food_name(food)}, {question_name(food, q['question']).lower()}: {q['events']} of {q['n']} weeks. Explore this question."
        out.append(f'<a class="lane" href="?food={food}&amp;q={q["question"]}#explore" data-food="{food}" data-question="{q["question"]}" '
                   f'aria-label="{escape(label)}"><span class="lane-name">{question_short(food, q["question"])}</span>'
                   f'<svg class="{"rise" if q["question"].startswith("up") else "fall"}" viewBox="0 0 {q["n"]} 1" preserveAspectRatio="none" '
                   f'aria-hidden="true"><path d="{path}"/></svg><span class="lane-count">{q["events"]}</span></a>')
    return "\n".join(out) + "</div>"


def years(data: dict) -> str:
    weeks = len(data["origins"])
    return "".join(f'<span style="left:{index / weeks * 100:.2f}%">{year}</span>' for year, index in year_starts(data["origins"]))


def question_rows(data: dict) -> str:
    out = []
    for q in data["questions"]:
        cells = "".join(f'<td class="num">{q["brier"][name]:.4f}</td>' for name in NAMES)
        verdicts = "".join(f"<td>{VERDICTS[q['pairs'][key]['verdict']]}</td>" for key in ("stat_seasonal", "jev_seasonal", "jev_stat"))
        out.append(f'<tr><th scope="row">{escape(food_name(q["food"]))}, {question_short(q["food"], q["question"])}</th>'
                   f'<td class="num">{q["events"]}</td>{cells}{verdicts}</tr>')
    return "\n".join(out)


def page(data: dict) -> str:
    total, brier = data["all"], data["all"]["brier"]
    values = {"n": f"{total['n']:,}", "events": str(total["events"]), "rate": f"{total['events'] / total['n'] * 100:.1f}%",
              "weeks": str(len(data["origins"])), "lanes": lanes(data), "years": years(data), "question_rows": question_rows(data)}
    for name in NAMES:
        change = (brier["seasonal"] - brier[name]) / brier["seasonal"]
        values[f"brier_{name}"] = f"{brier[name]:.4f}"
        values[f"change_{name}"] = f"{abs(change) * 100:.1f}% {'lower' if change > 0 else 'higher'}"
    for key, pair in total["pairs"].items():
        values |= {f"{key}_diff": signed(pair["diff"]), f"{key}_lo": signed(pair["lo"]), f"{key}_hi": signed(pair["hi"]),
                   f"{key}_verdict": VERDICTS[pair["verdict"]]}
    for name, bins in data["calibration"].items():
        for index, row in enumerate(bins):
            values |= {f"cal_{name}_{index}_said": percent(row["said"]), f"cal_{name}_{index}_happened": percent(row["happened"]),
                       f"cal_{name}_{index}_n": f"{row['n']:,}", f"cal_{name}_{index}_events": str(row["events"])}
    html = TEMPLATE.read_text(encoding="utf-8")
    for name, value in values.items():
        html = html.replace("{{" + name + "}}", value)
    require("{{" not in html, "the template has an unknown placeholder")
    return html


def script(data: dict) -> str:
    foods = {food: {"name": food_name(food),
                    "questions": {q["question"]: {"name": question_name(food, q["question"]), "n": q["n"], "events": q["events"],
                                                  "brier": q["brier"], "pairs": q["pairs"], "outcome": "".join(map(str, q["outcome"])),
                                                  "chances": q["chances"]}
                                  for q in data["questions"] if q["food"] == food}} for food in FOODS}
    body = {"names": NAMES, "origins": data["origins"], "all": data["all"], "calibration": data["calibration"], "foods": foods}
    return ("// Built by tools/build_site.py from data/forecasts.csv and results/. Do not edit.\n"
            f"window.OUTLOOK = {json.dumps(body, separators=(',', ':'))};\n")


def build() -> dict[str, str]:
    data = load()
    files = {"index.html": page(data), "assets/data.js": script(data)}
    for name, draw in (("overview", overview_chart), ("comparison", comparison_chart), ("calibration", calibration_chart)):
        files[f"{FIGURES}/{name}.svg"] = draw(data, narrow=False)
        files[f"{FIGURES}/{name}-narrow.svg"] = draw(data, narrow=True)
    return files


def main() -> int:
    parser = argparse.ArgumentParser(description="Build the results page and the README charts.")
    parser.add_argument("--check", action="store_true", help="write nothing; fail if a built file is out of date")
    check = parser.parse_args().check
    stale = []
    for name, body in build().items():
        path = ROOT / name
        if check:
            if not path.is_file() or path.read_bytes() != body.encode("utf-8"):
                stale.append(name)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(body.encode("utf-8"))
    for name in stale:
        print(f"build_site: out of date: {name}", file=sys.stderr)
    if not stale:
        print("up to date" if check else "built")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main())
