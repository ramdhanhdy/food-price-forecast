"use strict";
// Draws the interactive parts of index.html from assets/data.js. No network, no storage.
(() => {
  const { names, origins, all, calibration, foods } = window.OUTLOOK;
  const WEEKS = origins.length;
  const WEEKLY = ["stat", "seasonal", "recent"];              // Jev has no public weekly answers
  const VERDICT = { better: "Better", worse: "Worse", unclear: "Unclear", insufficient_events: "Too few events" };
  const $ = (id) => document.getElementById(id);
  const state = { food: "cabai_rawit", question: "up10", week: origins.indexOf("2024-12-16"), alert: 20, shown: { stat: true, seasonal: true, recent: false } };

  const signed = (value) => {
    const size = Math.abs(value);
    const digits = size > 0 && size < 0.00005 ? 6 : 4;        // never print a real difference as zero
    return (value < 0 ? "\u2212" : "+") + size.toFixed(digits);
  };
  const percent = (value) => `${Math.round(value * 100)}%`;
  const chance = (value) => value > 0 && value < 0.005 ? "under 1%" : percent(value);
  const date = (iso) => new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric", timeZone: "UTC" });
  const inSentence = (key) => key === "jev" ? "Jev" : `the ${key === "recent" ? "three-year rate" : names[key].toLowerCase()}`;
  const capital = (text) => text[0].toUpperCase() + text.slice(1);

  // rows: { key, label, diff, lo, hi, verdict }; lo and hi are missing where no range was published
  function forest(target, rows, low, high, ends) {
    const x = (value) => ((value - low) / (high - low)) * 100;
    const body = rows.map((row) => {
      const hasRange = row.lo !== undefined;
      return `<div class="forest-row ${row.key}"><span>${row.label}</span>
        <span class="track" aria-hidden="true"><i class="zero" style="left:${x(0)}%"></i>${hasRange
          ? `<i class="range" style="left:${x(row.lo)}%;width:${x(row.hi) - x(row.lo)}%"></i>` : ""}<i class="point${hasRange ? "" : " open"}" style="left:${x(row.diff)}%"></i></span>
        <span class="value">${signed(row.diff)} <small>${hasRange ? `(${signed(row.lo)} to ${signed(row.hi)})` : ""}</small></span>
        <span class="verdict">${row.verdict}</span></div>`;
    });
    const axis = ends.map((value) => `<span style="left:${x(value)}%">${value === 0 ? "0" : signed(value).replace(/0+$/, "")}</span>`).join("");
    target.innerHTML = `${body.join("")}<div class="forest-axis" aria-hidden="true">${axis}
      <span class="left" style="left:${x(0)}%">\u2190 better</span><span class="right" style="left:${x(0)}%">worse \u2192</span></div>`;
  }

  const pairRow = (source, key, base, label) => {
    const pair = source.pairs[`${key}_${base}`];
    return { key, label, diff: pair.diff, lo: pair.lo, hi: pair.hi, verdict: VERDICT[pair.verdict] };
  };

  function drawOverall() {
    const base = document.querySelector("input[name=reference]:checked").value;
    const rows = [];
    if (base === "seasonal") {
      rows.push({ key: "recent", label: names.recent, diff: all.brier.recent - all.brier.seasonal, verdict: "No range published" });
    }
    if (base !== "stat") rows.push(pairRow(all, "stat", base, names.stat));
    rows.push(pairRow(all, "jev", base, names.jev));
    forest($("overall-forest"), rows, -0.007, 0.003, [-0.006, -0.003, 0, 0.002]);
    const verdict = (key) => all.pairs[`${key}_${base}`].verdict === "better"
      ? `${capital(inSentence(key))} counts as better: the whole range is below zero.`
      : `${capital(inSentence(key))} scored lower on average, but the range includes zero, so the result is unclear.`;
    $("overall-text").textContent = base === "stat"
      ? "Jev against the logistic regression is inconclusive. The range includes zero, so the test cannot say which is better."
      : `${verdict("stat")} ${verdict("jev")}`;
  }

  const current = () => foods[state.food].questions[state.question];

  function radios(target, name, options, selected) {
    target.querySelectorAll("label").forEach((label) => label.remove());
    target.insertAdjacentHTML("beforeend", options.map(([value, label]) =>
      `<label><input type="radio" name="${name}" value="${value}"${value === selected ? " checked" : ""}><span>${label}</span></label>`).join(""));
  }

  function drawQuestion() {
    const q = current();
    const against = (name) => ({ better: "clearly beat", worse: "clearly lost to", unclear: "showed no clear lead over" })[q.pairs[`${name}_seasonal`].verdict];
    const key = q.events < 10
      ? "That is too few to judge any forecaster."
      : `The logistic regression ${against("stat")} the season. Jev ${against("jev")} the season${q.pairs.jev_stat.verdict === "unclear"
        ? ", and the two models cannot be told apart." : `, and did clearly ${q.pairs.jev_stat.verdict} than the logistic regression.`}`;
    $("summary").innerHTML = `<strong>${foods[state.food].name}, ${q.name.toLowerCase()}:</strong> happened in ${q.events} of ${q.n} weeks (${(q.events / q.n * 100).toFixed(1)}%). ${key}`;

    const most = Math.max(...Object.values(q.brier));
    $("bars").innerHTML = Object.keys(names).map((name) => `<div class="${name}"><div class="row"><span>${names[name]}</span>
      <span class="num">${q.brier[name].toFixed(4)}</span></div><div class="bar" style="width:${q.brier[name] / most * 100}%"></div></div>`).join("");

    const rows = [["stat", "seasonal"], ["jev", "seasonal"], ["stat", "recent"], ["jev", "recent"], ["jev", "stat"]]
      .map(([name, base]) => pairRow(q, name, base, `${name === "stat" ? "Logistic" : "Jev"} v ${{ seasonal: "seasonal", recent: "three years", stat: "logistic" }[base]}`));
    const reach = Math.max(...rows.flatMap((row) => [Math.abs(row.lo), Math.abs(row.hi)])) * 1.08;
    const end = Number((reach * 0.8).toPrecision(1));
    forest($("question-forest"), rows, -reach, reach, [-end, 0, end]);

    const falling = state.question.startsWith("down");
    $("strip").setAttribute("class", `strip ${falling ? "fall" : "rise"}`);
    $("strip").innerHTML = `<path d="${[...q.outcome].map((hit, i) => hit === "1" ? `M${i + 0.5} 0V1` : "").join("")}"/>`;
    document.querySelectorAll(".lane").forEach((lane) => {
      if (lane.dataset.food === state.food && lane.dataset.question === state.question) lane.setAttribute("aria-current", "true");
      else lane.removeAttribute("aria-current");
    });
    drawLines();
    drawWeek();
    drawAlerts();
  }

  // The chance axis stops at 25%, 50% or 100%, whichever holds every line and the alert line.
  const ceiling = () => {
    const highest = Math.max(state.alert / 100, ...WEEKLY.map((name) => Math.max(...current().chances[name])));
    return [0.25, 0.5, 1].find((top) => highest <= top);
  };

  function drawLines() {
    const top = ceiling();
    const q = current();
    $("lines").innerHTML = ["recent", "seasonal", "stat"].filter((name) => state.shown[name]).map((name) =>
      `<path class="${name}" d="M${q.chances[name].map((p, i) => `${i + 0.5} ${(100 - p / top * 100).toFixed(2)}`).join("L")}"/>`).join("");
    $("axis").innerHTML = [1, 0.5, 0].map((share) => `<span style="top:${(1 - share) * 100}%">${Number((share * top * 100).toFixed(1))}%</span>`).join("");
    $("alert-line").style.top = `${100 - state.alert / top}%`;
    $("act-text").textContent = `act at ${state.alert}%, set below`;
  }

  function drawWeek() {
    const q = current();
    const said = WEEKLY.map((name) => `${names[name].toLowerCase()} ${chance(q.chances[name][state.week])}`).join(", ");
    const text = `${date(origins[state.week])}: ${said}. ${q.outcome[state.week] === "1" ? "It happened." : "It did not happen."}`;
    $("cursor").style.left = `${(state.week + 0.5) / WEEKS * 100}%`;
    $("week").value = state.week;
    $("week").setAttribute("aria-valuetext", text);
    $("week-text").textContent = capital(text);
  }

  function count(q, name, line) {
    let alerts = 0, right = 0;
    q.chances[name].forEach((p, i) => { if (p >= line) { alerts += 1; right += Number(q.outcome[i]); } });
    return { alerts, right, wrong: alerts - right, missed: q.events - right };
  }

  function drawAlerts() {
    const q = current();
    const falling = state.question.startsWith("down");
    const rows = WEEKLY.map((name) => [name, count(q, name, state.alert / 100)]);
    const most = Math.max(1, ...rows.map(([, c]) => c.alerts + c.missed));
    const part = (css, value) => value ? `<i class="${css}" style="width:${value / most * 100}%"></i>` : "";
    $("alerts").innerHTML = rows.map(([name, c]) => `<tr><th scope="row">${names[name]}</th><td class="num">${c.alerts}</td><td class="num">${c.right}</td>
      <td class="num">${c.wrong}</td><td class="num">${c.missed}</td><td class="wide"><span class="stack" aria-hidden="true">${part("right", c.right)}${part("false", c.wrong)}${part("missed", c.missed)}</span></td></tr>`).join("");
    document.querySelector(".alerts").classList.toggle("fall", falling);
    document.querySelector(".alerts").closest(".panel").querySelector(".key").classList.toggle("fall-key", falling);
    $("alert-text").textContent = `${state.alert}%`;
    $("alert").setAttribute("aria-valuetext", `${state.alert}%`);
    const times = 100 / state.alert;
    const ratio = Number.isInteger(times) ? String(times) : `about ${times.toFixed(1)}`;
    $("alert-meaning").textContent = falling
      ? `For a likely fall, acting means waiting to buy. ${state.alert}% suits a buyer who gains ${ratio} times as much from a real fall as waiting costs.`
      : `${state.alert}% suits a buyer for whom a missed rise costs ${ratio} times as much as buying early does, if the stated chances can be trusted.`;
  }

  const rowText = (row) => `${percent(row.lo)} to ${percent(row.hi)}`;

  function drawCalibration() {
    const name = document.querySelector("input[name=calibration]:checked").value;
    const bins = calibration[name];
    const x = (value) => value / 0.75 * 100;
    $("calibration-rows").innerHTML = bins.map((row) => {
      const [near, far] = [Math.min(row.said, row.happened), Math.max(row.said, row.happened)];
      const wide = far - near > 0.1;
      const labels = wide
        ? `<em class="${row.happened > 0.06 ? "before" : ""}" style="left:calc(${x(row.happened)}% ${row.happened > 0.06 ? "- 13px" : "+ 13px"})">${percent(row.happened)}</em><em style="left:calc(${x(row.said)}% + 13px)">${percent(row.said)}</em>`
        : `<em style="left:calc(${x(far)}% + 13px)">said ${percent(row.said)}, happened ${percent(row.happened)}</em>`;
      return `<div class="cal-row stat"><span class="band">${rowText(row)}</span><span class="cases">${row.events} of ${row.n.toLocaleString("en-US")} happened</span>
        <span class="cal-track"><b style="left:${x(near)}%;width:${x(far) - x(near)}%"></b><i style="left:${x(row.said)}%"></i><i class="happened" style="left:${x(row.happened)}%"></i>${labels}</span></div>`;
    }).join("");
    const worst = bins[4], last = bins[5];
    $("calibration-text").textContent = `From 30% to 50%, ${inSentence(name)} said ${percent(worst.said)} on average and ${percent(worst.happened)} happened. `
      + `Above 50% there are only ${last.n} cases: ${percent(last.said)} said, ${percent(last.happened)} happened.`;
  }

  function select(food, question) {
    const changed = food !== state.food;
    state.food = food;
    const keys = Object.keys(foods[food].questions);
    state.question = keys.includes(question) ? question : keys[0];
    if (changed || !$("questions").querySelector("input")) {
      radios($("questions"), "question", keys.map((key) => [key, foods[food].questions[key].name]), state.question);
    }
    document.querySelector(`input[name=food][value=${food}]`).checked = true;
    document.querySelector(`input[name=question][value=${state.question}]`).checked = true;
    drawQuestion();
  }

  function remember() {
    history.replaceState(null, "", `?food=${state.food}&q=${state.question}${location.hash}`);
  }

  radios($("foods"), "food", Object.entries(foods).map(([key, food]) => [key, food.name]), state.food);
  $("series").innerHTML = WEEKLY.map((name) => `<label class="${name}"><input type="checkbox" value="${name}"${state.shown[name] ? " checked" : ""}><i></i>${names[name]}</label>`).join("") + `<span class="act"><i></i><span id="act-text"></span></span>`;

  $("reference").addEventListener("change", drawOverall);
  $("calibration-choice").addEventListener("change", drawCalibration);
  $("foods").addEventListener("change", (event) => { select(event.target.value, state.question); remember(); });
  $("questions").addEventListener("change", (event) => { select(state.food, event.target.value); remember(); });
  $("series").addEventListener("change", (event) => { state.shown[event.target.value] = event.target.checked; drawLines(); });
  $("week").addEventListener("input", (event) => { state.week = Number(event.target.value); drawWeek(); });
  $("alert").addEventListener("input", (event) => { state.alert = Number(event.target.value); drawLines(); drawAlerts(); });
  const point = (event) => {
    const box = $("plot").getBoundingClientRect();
    state.week = Math.min(WEEKS - 1, Math.max(0, Math.floor((event.clientX - box.left) / box.width * WEEKS)));
    drawWeek();
  };
  $("plot").addEventListener("pointermove", point);
  $("plot").addEventListener("pointerdown", point);
  document.querySelector(".lane-grid").addEventListener("click", (event) => {
    const lane = event.target.closest(".lane");
    if (!lane || event.ctrlKey || event.metaKey || event.shiftKey) return;
    event.preventDefault();
    select(lane.dataset.food, lane.dataset.question);
    history.replaceState(null, "", lane.getAttribute("href"));
    $("explore").scrollIntoView();
    document.querySelector("input[name=food]:checked").focus({ preventScroll: true });
  });

  const asked = new URLSearchParams(location.search);
  drawOverall();
  drawCalibration();
  select(Object.hasOwn(foods, asked.get("food")) ? asked.get("food") : state.food, asked.get("q") || state.question);
})();
