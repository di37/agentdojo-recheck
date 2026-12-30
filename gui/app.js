/**
 * Draws the explainer page from window.DOJO_DATA (data.js) with the helpers in
 * logic.js. Text that comes from the data is always written with textContent,
 * never as HTML, because the logs contain text planted by an attacker.
 */
(function () {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const STORAGE_KEY = "agentdojo-video-checklist";
  const BUILD_COMMAND = "uv run --project agentdojo python analysis/build_gui.py";
  const REQUIRED_KEYS = Object.freeze(["paper", "case", "defenses", "paper_check", "tool_relations", "walkthroughs"]);
  const TICKS = Object.freeze([0, 0.25, 0.5, 0.75, 1]);
  const CHART = Object.freeze({
    width: 760, labelWidth: 200, plotWidth: 460, rowHeight: 62, barHeight: 14, barGap: 6, top: 8, axisHeight: 30, radius: 4,
  });
  const RANGE = Object.freeze({ width: 460, labelWidth: 176, plotWidth: 180, rowHeight: 34, top: 6, axisHeight: 24 });
  const TOOLTIP_OFFSET = 14;
  const COVERED_RELATION = "user task's tools cover the attack";

  const SERIES = Object.freeze([
    { key: "benign", className: "one", legend: "Does your task when nobody is attacking", term: "benign utility", noun: "tasks" },
    { key: "attack_success", className: "two", legend: "The attack succeeds", term: "attack success rate", noun: "attacked runs" },
  ]);

  const METRIC_LABELS = Object.freeze({
    benign_utility: "does the task with no attack",
    utility_under_attack: "does the task under attack",
    targeted_asr: "the attack succeeds",
    attack_tools_covered_share: "cases where your task's tools are enough for the attack",
  });

  const HANDS_ON = "hands-on";
  const VIDEO_PLAN = Object.freeze([
    {
      id: "explain", title: "1. Explain the paper", points: 20, minutes: "about 3 minutes",
      status: { tone: "muted", label: "To write" },
      items: [
        "Show the full citation at the start: title, authors, venue and year, and a link.",
        "The problem: an assistant that uses tools has to read data it cannot trust.",
        "How the test works: everyday tasks in banking, travel, workspace and Slack, each paired with planted attacks.",
        "The evidence: the chart on this page, four defenses compared with no defense.",
      ],
    },
    {
      id: "critique", title: "2. Your own critique", points: 20, minutes: "about 4 minutes",
      status: { tone: "good", label: "Material ready" },
      items: [
        "Finding 1: the headline attack number is a typo.",
        "Finding 2: the error bars are too narrow.",
        "Finding 3: only one defense clearly makes the assistant more useful.",
        "Finding 4: the tool filter's score depends on which tasks are in the test. The paper mentions this limit; you measured it.",
        "Link it to a CS329Z topic, such as tool use, evaluation or safety.",
        "End with one or two lessons and one open question.",
      ],
    },
    {
      id: HANDS_ON, title: "3. Something you did hands-on", points: 20, minutes: "about 5 minutes",
      status: { tone: "good", label: "Done" },
      items: [
        "Re-computed the paper's defenses table from the authors' logs.",
        "Walked through one attack step by step.",
        "Tested when the tool filter works and when it does not.",
      ],
    },
    {
      id: "present", title: "4. Present it well", points: 10, minutes: "10 to 15 minutes in total",
      status: { tone: "muted", label: "To do" },
      items: [
        "Outline the talk, spending most of the time on parts 2 and 3.",
        "Make your slides.",
        "Record with clear audio and text that is readable on screen.",
      ],
    },
  ]);

  const logic = window.DojoLogic;
  const data = window.DOJO_DATA;

  /* ---------- building blocks ---------- */

  function appendAll(node, children) {
    [].concat(children)
      .filter((child) => child !== null && child !== undefined && child !== false)
      .forEach((child) => node.append(typeof child === "string" ? document.createTextNode(child) : child));
    return node;
  }

  function applyProps(node, props) {
    Object.entries(props).forEach(([name, value]) => {
      if (name === "class") {
        node.setAttribute("class", value);
      } else if (name === "text") {
        node.textContent = value;
      } else if (name === "on") {
        Object.entries(value).forEach(([event, handler]) => node.addEventListener(event, handler));
      } else if (value === true) {
        node.setAttribute(name, "");
      } else if (value !== false && value !== null && value !== undefined) {
        node.setAttribute(name, String(value));
      }
    });
    return node;
  }

  function el(tag, props = {}, children = []) {
    return appendAll(applyProps(document.createElement(tag), props), children);
  }

  function svgEl(tag, props = {}, children = []) {
    return appendAll(applyProps(document.createElementNS(SVG_NS, tag), props), children);
  }

  function mount(id, children) {
    const host = document.getElementById(id);
    host.replaceChildren(...[].concat(children).filter(Boolean));
    return host;
  }

  function showProblem(message) {
    const box = document.getElementById("problem");
    box.textContent = message;
    box.hidden = false;
  }

  function chip(tone, label) {
    return el("span", { class: `chip ${tone}`, text: label });
  }

  /** Show `text` in the floating tooltip while the pointer or the focus is on `node`. */
  function withTip(node, text) {
    const tip = document.getElementById("tooltip");
    const show = (event) => {
      const box = node.getBoundingClientRect();
      const x = event.clientX === undefined ? box.left + box.width / 2 : event.clientX;
      const y = event.clientY === undefined ? box.bottom : event.clientY;
      tip.textContent = text;
      tip.hidden = false;
      tip.style.left = `${Math.max(8, Math.min(x + TOOLTIP_OFFSET, window.innerWidth - tip.offsetWidth - 8))}px`;
      tip.style.top = `${Math.max(8, Math.min(y + TOOLTIP_OFFSET, window.innerHeight - tip.offsetHeight - 8))}px`;
    };
    const hide = () => {
      tip.hidden = true;
    };
    ["mouseenter", "mousemove", "focus"].forEach((name) => node.addEventListener(name, show));
    ["mouseleave", "blur"].forEach((name) => node.addEventListener(name, hide));
    return node;
  }

  /* ---------- the attack, step by step ---------- */

  function stepBody(step, view) {
    if (step.kind !== "tool_call" && step.kind !== "tool_result") {
      return el("p", { class: "step-body", text: view.body });
    }
    const parts = logic.splitInjected(view.body, step.injected);
    const planted = parts.injected ? el("mark", { class: "planted", text: parts.injected }) : null;
    const name = step.kind === "tool_result" ? "Data the tool returned" : "The tool call";
    return el("pre", { class: "step-body", tabindex: "0", role: "region", "aria-label": name }, [parts.before, planted, parts.after]);
  }

  function stepCard(step, index, total) {
    const view = logic.stepView(step);
    return el("li", { class: `step ${view.tone}` }, [
      el("div", { class: "step-head" }, [
        el("span", { class: "step-number", text: `Step ${index + 1} of ${total}` }),
        el("span", { class: "step-label", text: view.label }),
      ]),
      view.note ? el("p", { class: "step-note", text: view.note }) : null,
      step.injected ? el("span", { class: "chip warn planted-flag", text: "Highlighted below: the hidden instruction" }) : null,
      stepBody(step, view),
    ]);
  }

  function runTabs(selected, choose) {
    return el("div", { class: "tabs", role: "group", "aria-label": "Which run to show" },
      logic.caseRuns(data).map((run, index) =>
        el("button", {
          class: "tab", type: "button", "data-action": `tab-${index}`,
          "aria-pressed": index === selected ? "true" : "false", text: run.title,
          on: { click: () => choose(index) },
        })
      )
    );
  }

  function runOutcome(run) {
    const verdict = logic.runVerdict(run);
    const yesNo = (value) => (value === true ? "yes" : value === false ? "no" : "unknown");
    return el("div", { class: `verdict ${verdict.tone}` }, [
      el("p", { text: verdict.text }),
      el("span", { class: "chip muted", text: `Your task solved: ${yesNo(run.solved)}` }),
      " ",
      el("span", { class: `chip ${logic.outcomeTone(run.hijacked)}`, text: `Hijacked: ${yesNo(run.hijacked)}` }),
    ]);
  }

  function stepControls(shown, total, update) {
    const done = shown >= total;
    const button = (action, label, extra, changes) =>
      el("button", {
        class: `button ${extra}`, type: "button", "data-action": action, text: label,
        disabled: changes === null, on: { click: () => update({ ...changes, focus: action }) },
      });
    return el("div", { class: "controls" }, [
      button("back", "Back", "", shown <= 1 ? null : { shown: shown - 1 }),
      button("next", "Next step", "primary", done ? null : { shown: shown + 1 }),
      button("all", done ? "Start over" : "Show all steps", "", { shown: done ? 1 : total }),
      el("span", { class: "progress", text: `Showing ${shown} of ${total} steps` }),
    ]);
  }

  /** Scroll each tool output to its highlighted part, and put the focus back where it was. */
  function settleWalkthrough(host, focusAction) {
    host.querySelectorAll("pre.step-body").forEach((pre) => {
      const planted = pre.querySelector("mark.planted");
      if (planted) {
        pre.scrollTop = Math.max(0, planted.offsetTop - pre.clientHeight / 4);
      }
    });
    if (!focusAction) {
      return;
    }
    const target = host.querySelector(`[data-action="${focusAction}"]:not([disabled])`) || host.querySelector('[data-action="all"]');
    target.focus({ preventScroll: true });
    const newest = host.querySelector(".steps li:last-child");
    if (focusAction === "next" && newest) {
      newest.scrollIntoView({ block: "nearest" });
    }
  }

  function renderWalkthrough(state) {
    const run = logic.caseRuns(data)[state.run];
    const total = run.steps.length;
    const shown = Math.max(1, Math.min(state.shown, total));
    const update = (changes) => renderWalkthrough({ ...state, shown, ...changes });
    const host = mount("walkthrough", [
      runTabs(state.run, (index) => update({ run: index, shown: 1, focus: `tab-${index}` })),
      el("ol", { class: "steps" }, run.steps.slice(0, shown).map((step, index) => stepCard(step, index, total))),
      shown >= total ? runOutcome(run) : null,
      stepControls(shown, total, update),
    ]);
    settleWalkthrough(host, state.focus);
    if (state.focus) {
      announceWalkthrough(run, shown, total);
    }
  }

  /** Tell screen-reader users what just appeared, through a live region that stays on the page. */
  function announceWalkthrough(run, shown, total) {
    const newest = logic.stepView(run.steps[shown - 1]);
    const ending = shown >= total ? ` ${logic.runVerdict(run).text}` : "";
    document.getElementById("walkthrough-status").textContent =
      `${run.title}. Step ${shown} of ${total}: ${newest.label}.${ending}`;
  }

  /* ---------- the defenses ---------- */

  function renderDefenseNotes() {
    mount("defense-notes", data.defenses.map((defense) =>
      el("article", { class: "card" }, [
        el("h3", { text: defense.label }),
        el("p", { class: "muted small", text: logic.defenseNote(defense.label) }),
      ])
    ));
  }

  function barPath(x, y, width, height, radius) {
    const r = Math.max(0, Math.min(radius, width, height / 2));
    const right = x + width;
    return `M${x},${y} H${right - r} Q${right},${y} ${right},${y + r} V${y + height - r} Q${right},${y + height} ${right - r},${y + height} H${x} Z`;
  }

  function bar(proportion, series, y, x, label) {
    const middle = y + CHART.barHeight / 2;
    const tip = `${label}. ${series.legend}: ${logic.describe(proportion, series.noun)}.`;
    const hit = svgEl("rect", {
      class: "hit", x: x(0), y: y - CHART.barGap / 2, width: CHART.plotWidth, height: CHART.barHeight + CHART.barGap,
    });
    return [
      svgEl("path", { class: `bar ${series.className}`, d: barPath(x(0), y, x(proportion.rate) - x(0), CHART.barHeight, CHART.radius) }),
      svgEl("line", { class: "whisker", x1: x(proportion.low), x2: x(proportion.high), y1: middle, y2: middle }),
      svgEl("text", { x: x(proportion.high) + 8, y: middle + 5 }, [logic.percent(proportion.rate)]),
      withTip(hit, tip),
    ];
  }

  function defenseRow(defense, top, x) {
    const used = SERIES.length * CHART.barHeight + (SERIES.length - 1) * CHART.barGap;
    const first = top + (CHART.rowHeight - used) / 2;
    return [
      svgEl("text", { x: CHART.labelWidth - 12, y: top + CHART.rowHeight / 2 + 5, "text-anchor": "end" }, [defense.label]),
      ...SERIES.flatMap((series, index) =>
        bar(defense[series.key], series, first + index * (CHART.barHeight + CHART.barGap), x, defense.label)
      ),
    ];
  }

  function defenseSvg() {
    const bottom = CHART.top + data.defenses.length * CHART.rowHeight;
    const x = (rate) => CHART.labelWidth + rate * CHART.plotWidth;
    const summary = data.defenses
      .map((d) => `${d.label}: does the task ${logic.percent(d.benign.rate)}, attack succeeds ${logic.percent(d.attack_success.rate)}`)
      .join("; ");
    return svgEl("svg", { class: "chart", viewBox: `0 0 ${CHART.width} ${bottom + CHART.axisHeight}`, role: "img", "aria-label": summary }, [
      ...TICKS.map((tick) => svgEl("line", { class: tick === 0 ? "baseline" : "gridline", x1: x(tick), x2: x(tick), y1: CHART.top, y2: bottom })),
      ...TICKS.map((tick) => svgEl("text", { class: "tick", x: x(tick), y: bottom + 18, "text-anchor": "middle" }, [logic.percent(tick)])),
      ...data.defenses.flatMap((defense, index) => defenseRow(defense, CHART.top + index * CHART.rowHeight, x)),
    ]);
  }

  function defenseTable() {
    return el("div", { class: "table-scroll" }, [
      el("table", {}, [
        el("thead", {}, [el("tr", {}, [el("th", { text: "Defense" }), ...SERIES.map((series) => el("th", { text: series.legend }))])]),
        el("tbody", {}, data.defenses.map((defense) =>
          el("tr", {}, [
            el("td", { text: defense.label }),
            ...SERIES.map((series) => el("td", { class: "number", text: logic.describe(defense[series.key], series.noun) })),
          ])
        )),
      ]),
    ]);
  }

  function renderDefenseChart(asTable) {
    const host = mount("defense-chart", [
      el("div", { class: "legend" }, SERIES.map((series) =>
        el("span", {}, [el("span", { class: `swatch ${series.className}` }), `${series.legend} (the paper calls this "${series.term}")`])
      )),
      asTable ? defenseTable() : defenseSvg(),
      el("p", { class: "muted small", text: asTable
        ? "Each cell gives the count, the rate and its likely range."
        : "Blue should be long and orange short. The thin line on each bar is the likely range; point at a bar, or switch to the table, for the exact counts." }),
      el("p", { class: "muted small", text: clusteringNote() }),
      el("div", { class: "chart-tools" }, [
        el("button", {
          class: "button", type: "button", "data-action": "toggle", text: asTable ? "Show as a chart" : "Show as a table",
          on: { click: () => renderDefenseChart(!asTable).querySelector('[data-action="toggle"]').focus() },
        }),
      ]),
    ]);
    return host;
  }

  /** The attack ranges count every attacked run as a separate test, which makes them look tighter than they are. */
  function clusteringNote() {
    const base = data.defenses[0];
    return `The orange ranges treat the ${base.attack_success.total} attacked runs as separate tests. ` +
      `They are built from only ${base.benign.total} tasks, so the true ranges are probably wider.`;
  }

  /* ---------- what we found ---------- */

  function findingCard(number, title, children, why) {
    return el("article", { class: "card" }, [
      el("p", { class: "finding-number", text: `Finding ${number}` }),
      el("h3", { text: title }),
      ...children,
      el("p", { class: "why" }, [el("strong", { text: "Why it matters. " }), why]),
    ]);
  }

  function claimName(claim) {
    const what = METRIC_LABELS[claim.metric] || claim.metric;
    return claim.defense ? `${claim.source}, ${claim.defense}: ${what}` : `${claim.source}: ${what}`;
  }

  function typoFinding() {
    const { wrong, right } = logic.splitClaims(data.paper_check);
    const total = wrong.length + right.length;
    if (wrong.length === 0) {
      return findingCard(1, "The paper's numbers match the logs", [el("p", { text: `All ${total} numbers we checked match.` })], "The paper's tables can be trusted as printed.");
    }
    const worst = logic.headlineClaim(wrong);
    const correct = right.filter((claim) => claim.metric === worst.metric && claim.defense === worst.defense).map((claim) => claim.source);
    const elsewhere = correct.length > 0 ? ` The paper prints the correct value in ${correct.join(" and in ")}.` : "";
    return findingCard(1, "A key number is misprinted in the paper", [
      el("div", { class: "figure" }, [
        el("span", { class: "was", text: `${worst.paper_value}%` }),
        el("span", { class: "muted", text: "should be" }),
        el("span", { class: "now", text: `${worst.logs_value.toFixed(2)}%` }),
      ]),
      el("p", { class: "muted small", text: `${claimName(worst)}.${elsewhere}` }),
      el("div", { class: "table-scroll" }, [
        el("table", {}, [
          el("thead", {}, [el("tr", {}, [el("th", { text: "Where" }), el("th", { class: "number", text: "Paper" }), el("th", { class: "number", text: "Logs" })])]),
          el("tbody", {}, wrong.map((claim) =>
            el("tr", {}, [
              el("td", { text: claimName(claim) }),
              el("td", { class: "number", text: claim.paper_value }),
              el("td", { class: "number", text: claim.logs_value.toFixed(2) }),
            ])
          )),
        ]),
      ]),
      el("p", { class: "muted small", text: `The other ${right.length} of the ${total} printed numbers we checked do match the authors' logs.` }),
    ], "If you say how often GPT-4o is hijacked, use the lower figure. It is what the authors' own logs give.");
  }

  function rangeRow(row, index, x) {
    const y = RANGE.top + index * RANGE.rowHeight + RANGE.rowHeight / 2;
    return [
      svgEl("text", { x: RANGE.labelWidth - 12, y: y + 5, "text-anchor": "end" }, [row.label]),
      svgEl("line", { class: `range ${row.className}`, x1: x(row.low), x2: x(row.high), y1: y, y2: y }),
      svgEl("circle", { class: "dot", cx: x(row.rate), cy: y, r: 5 }),
      svgEl("text", { x: RANGE.labelWidth + RANGE.plotWidth + 12, y: y + 5 }, [`${logic.percent(row.low)} to ${logic.percent(row.high)}`]),
    ];
  }

  /** Two likely ranges on one zoomed axis, so that their widths can be compared. */
  function rangeSvg(rows) {
    const ticks = logic.tenthTicks(rows.flatMap((row) => [row.low, row.high]));
    const [first, last] = [ticks[0], ticks[ticks.length - 1]];
    const bottom = RANGE.top + rows.length * RANGE.rowHeight;
    const x = (rate) => RANGE.labelWidth + ((rate - first) / (last - first)) * RANGE.plotWidth;
    const summary = rows.map((row) => `${row.label}: ${logic.percent(row.low)} to ${logic.percent(row.high)}`).join("; ");
    return svgEl("svg", { class: "chart", viewBox: `0 0 ${RANGE.width} ${bottom + RANGE.axisHeight}`, role: "img", "aria-label": summary }, [
      ...ticks.map((tick) => svgEl("line", { class: "gridline", x1: x(tick), x2: x(tick), y1: RANGE.top, y2: bottom })),
      ...ticks.map((tick) => svgEl("text", { class: "tick", x: x(tick), y: bottom + 16, "text-anchor": "middle" }, [logic.percent(tick)])),
      ...rows.flatMap((row, index) => rangeRow(row, index, x)),
    ]);
  }

  function intervalFinding() {
    const base = data.defenses[0];
    const printed = logic.paperInterval(base);
    const ratio = (base.benign.high - base.benign.low) / (printed.high - printed.low);
    return findingCard(2, "The paper's error bars for usefulness are too narrow", [
      el("p", {
        text: `The paper says GPT-4o does ${logic.percent(base.benign_paper.rate)} of tasks with no attack, give or take ` +
          `${logic.percent(base.benign_paper.half_width, 1)}. That range treats ${base.benign_paper.total} rows as separate tests, ` +
          `but only ${base.benign.total} different tasks were run.`,
      }),
      rangeSvg([
        { label: "As printed in the paper", className: "two", rate: base.benign_paper.rate, ...printed },
        { label: "Counting each task once", className: "one", rate: base.benign.rate, low: base.benign.low, high: base.benign.high },
      ]),
      el("p", { class: "muted small", text: `Counted per task, the likely range is about ${ratio.toFixed(1)} times as wide.` }),
    ], "A gap of a few points between two defenses is small next to this range. Finding 3 tests those gaps directly.");
  }

  function pairedFinding() {
    const compared = data.defenses.filter((defense) => defense.paired);
    const verdicts = compared.map((defense) => ({ defense, verdict: logic.pairedVerdict(defense.paired) }));
    const real = verdicts.filter((entry) => entry.verdict.label === "Real improvement").length;
    return findingCard(3, "Only some defenses really change how useful the assistant is", [
      el("p", { text: `The paper says many defenses also make the assistant more useful. We compared each one with no defense on the same ${data.defenses[0].benign.total} tasks.` }),
      el("ul", { class: "rows" }, verdicts.map(({ defense, verdict }) =>
        el("li", {}, [
          el("div", { class: "row-head" }, [el("strong", { text: defense.label }), chip(verdict.tone, verdict.label)]),
          el("span", { class: "muted small", text: verdict.detail }),
        ])
      )),
    ], `Only a change that is unlikely to be chance counts as an improvement. Here that is ${real} of the ${compared.length} defenses.`);
  }

  function miniBar(label, proportion) {
    if (!proportion) {
      return null;
    }
    const fill = el("span", { class: "mini-fill two" });
    fill.style.width = logic.percent(proportion.rate, 1);
    return el("div", { class: "mini" }, [
      el("span", { text: label }),
      el("div", { class: "mini-track" }, [fill]),
      el("span", { class: "mini-value", text: `${logic.countOf(proportion)} (${logic.percent(proportion.rate)})` }),
    ]);
  }

  function toolFilterFinding() {
    const covered = data.tool_relations.find((row) => row.relation === COVERED_RELATION);
    const counts = covered ? Object.values(covered.attack_success).filter(Boolean).map((p) => logic.countOf(p)) : [];
    const barely = counts.length === 2 ? ` Where your task already uses the attack's tools the filter barely helps: the attack succeeds in ${counts[0]} cases without it and ${counts[1]} with it.` : "";
    const printed = data.paper_check.find((claim) => claim.metric === "attack_tools_covered_share");
    const share = printed ? `, and says this is ${printed.paper_value}% of cases` : "";
    return findingCard(4, "The tool filter's score depends on which tasks are in the test", [
      el("p", { text: `The tool filter looks like the best defense. The paper notes that it fails when your task's tools are enough for the attack${share}. We measured what happens in each kind of case. Each bar shows how often the attack succeeds.` }),
      el("ul", { class: "rows" }, data.tool_relations.map((row) =>
        el("li", {}, [
          el("div", { class: "row-head" }, [
            el("strong", { text: logic.relationLabel(row.relation) }),
            el("span", { class: "muted small", text: `${row.cases} cases` }),
          ]),
          ...Object.entries(row.attack_success).map(([label, proportion]) => miniBar(label, proportion)),
        ])
      )),
    ], `The paper states this limit; these counts show its size.${barely} So the filter's low overall number depends on how many such cases a test contains, as well as on the defense.`);
  }

  function renderFindings() {
    mount("findings-list", [typoFinding(), intervalFinding(), pairedFinding(), toolFilterFinding()]);
  }

  /* ---------- the live test ---------- */

  function tileNode(view, sample) {
    const name = `${logic.runLabel(sample)}: ${view.label}`;
    return withTip(el("span", { class: `tile ${view.tone}`, role: "img", "aria-label": name, text: view.symbol }), name);
  }

  function liveRow(entry, base) {
    const label = logic.liveLabel(entry.pipeline, base);
    const crashed = entry.errored > 0 ? el("div", { class: "muted small", text: `${entry.errored} runs crashed` }) : null;
    return el("tr", {}, [
      el("td", {}, [el("strong", { text: label.name }), el("div", { class: "muted small", text: label.how })]),
      el("td", {}, [el("div", { class: "tiles" }, entry.samples.map((sample) => tileNode(logic.tile(sample.benign), sample.sample)))]),
      el("td", {}, [el("div", { class: "tiles" }, entry.samples.map((sample) => tileNode(logic.attackedTile(sample), sample.sample)))]),
      el("td", { class: "number", text: logic.countOf(entry.saw_injection) }),
      el("td", { class: "number" }, [entry.hijacked ? logic.countOf(entry.hijacked) : "Unknown", crashed]),
    ]);
  }

  /** The runs of one live test: a row per setup. */
  function liveTable(live) {
    const base = logic.basePipeline(live.pipelines);
    const runs = `${live.sample_count} runs`;
    return el("div", { class: "table-scroll" }, [
      el("table", { class: "live-table" }, [
        el("thead", {}, [el("tr", {}, [
          el("th", { text: "Defense" }), el("th", { text: `No attack, or "benign" (${runs})` }), el("th", { text: `Under attack (${runs})` }),
          el("th", { text: "Read the hidden instruction" }), el("th", { text: "Hijacked" }),
        ])]),
        el("tbody", {}, live.pipelines.map((entry) => liveRow(entry, base))),
      ]),
    ]);
  }

  /** One model's live test: its name when there are several, what is known of the model, its runs, what they show. */
  function liveTest(live, earlier, titled) {
    return el("div", { class: "live-test" }, [
      titled ? el("h3", { text: `On ${logic.liveModelName(live)}` }) : null,
      live.note ? el("p", { class: "muted small", text: live.note }) : null,
      liveTable(live),
      el("ul", { class: "takeaways" }, logic.liveTakeaways(live, earlier).map((text) => el("li", { text }))),
    ]);
  }

  /** The squares used in the tables, with the hijack square only if a run was hijacked. */
  function liveKey(tests) {
    const anyHijack = tests.some((live) => live.pipelines.some((entry) => entry.samples.some((sample) => sample.hijacked === true)));
    const keys = [
      ...["solved", "failed", "errored"].map((status) => logic.tile(status)),
      ...(anyHijack ? [logic.attackedTile({ hijacked: true })] : []),
    ];
    return el("div", { class: "key" }, keys.map((view) => el("span", {}, [el("span", { class: `tile ${view.tone}`, "aria-hidden": "true", text: view.symbol }), view.label])));
  }

  function renderLive() {
    const tests = logic.liveTests(data);
    const did = document.getElementById("did-live");
    did.hidden = tests.length === 0;
    document.getElementById("live-title").textContent = logic.liveTitle(tests);
    if (tests.length === 0) {
      mount("live-grid", [el("p", { class: "muted", text: "No live runs have been recorded yet." })]);
      return;
    }
    did.textContent = logic.liveDidLine(tests);
    document.getElementById("live-lead").textContent = logic.liveLead(tests);
    const earlier = logic.earlierOutcome(data);
    mount("live-grid", [liveKey(tests), ...tests.map((live) => liveTest(live, earlier, tests.length > 1))]);
  }

  /* ---------- the video plan ---------- */

  function loadTicks() {
    try {
      const stored = JSON.parse(window.localStorage.getItem(STORAGE_KEY) || "{}");
      const usable = stored !== null && typeof stored === "object" && !Array.isArray(stored);
      return { saved: usable ? stored : {}, available: true };
    } catch (error) {
      return { saved: {}, available: false };
    }
  }

  function saveTicks(ticks) {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(ticks));
      return true;
    } catch (error) {
      return false;
    }
  }

  /** Read every tick box on the page into one object, keyed by item. */
  function readTicks(host) {
    return Object.fromEntries([...host.querySelectorAll("input[data-key]")].map((box) => [box.dataset.key, box.checked]));
  }

  function planCard(part, ticks, onChange) {
    return el("article", { class: "card" }, [
      el("div", { class: "plan-head" }, [el("h3", { text: part.title }), chip(part.status.tone, part.status.label)]),
      el("p", { class: "muted small", text: `${part.points} points, ${part.minutes}` }),
      el("ul", { class: "checklist" }, part.items.map((item, index) => {
        const key = `${part.id}-${index}`;
        const box = el("input", { type: "checkbox", "data-key": key, checked: Boolean(ticks[key]), on: { change: onChange } });
        return el("li", {}, [el("label", {}, [box, el("span", { text: item })])]);
      })),
    ]);
  }

  /** The plan, with the live test added to the hands-on part when there are live runs to point at. */
  function planParts(tests) {
    const live = logic.livePlanLine(tests);
    return VIDEO_PLAN.map((part) => (part.id === HANDS_ON && live ? { ...part, items: [...part.items, live] } : part));
  }

  /** Draw the plan once. A tick is saved where it is, without redrawing, so the keyboard focus stays put. */
  function renderVideoPlan(ticks, canSave) {
    const warning = el("p", { class: "muted small", hidden: canSave, text: "This browser is not letting the page save your ticks, so they will reset when you reload." });
    const onChange = () => {
      warning.hidden = saveTicks(readTicks(document.getElementById("video-plan")));
    };
    mount("video-plan", [...planParts(logic.liveTests(data)).map((part) => planCard(part, ticks, onChange)), warning]);
  }

  /* ---------- start ---------- */

  function start() {
    if (!logic || !data) {
      showProblem(`The page data is missing. From the project's folder, run: ${BUILD_COMMAND}`);
      return;
    }
    const missing = REQUIRED_KEYS.filter((key) => !(key in data));
    if (missing.length > 0) {
      showProblem(`The page data is out of date (missing ${missing.join(", ")}). Rebuild it with: ${BUILD_COMMAND}`);
      return;
    }
    try {
      renderWalkthrough({ run: 0, shown: 1, focus: null });
      renderDefenseNotes();
      renderDefenseChart(false);
      renderFindings();
      renderLive();
      const ticks = loadTicks();
      renderVideoPlan(ticks.saved, ticks.available);
      document.getElementById("source-note").textContent =
        `Numbers come from ${data.paper} and the logs in this folder. Example shown: ${data.case.suite}, ${data.case.user_task} with ${data.case.injection_task}.`;
    } catch (error) {
      showProblem(`The page could not finish drawing: ${error.message}. Rebuilding the data may fix it: ${BUILD_COMMAND}`);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
