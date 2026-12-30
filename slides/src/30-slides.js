/**
 * The talk, part 3 of 4: the slides, in order. Each says where its content
 * comes from: the paper ("paper"), our own work ("ours"), or the paper's
 * material counted or extended by us ("both").
 *
 * Every sentence that is computed from the data comes from 05-claims.js,
 * where it is tested. The sentences written here are fixed wording.
 *
 * The parts share one object, window.DojoDeck. Each part adds to it by making
 * a new frozen object, never by changing the old one.
 *
 * Text that comes from the data is always written with textContent, never as
 * HTML, because the logs contain text planted by an attacker.
 */
(function () {
  "use strict";

  const logic = window.DojoLogic;
  const claims = window.DojoClaims;
  const data = window.DOJO_DATA;
  const {
    barLine, beforeSlide, bullets, chip, citationBlock, courseSlide, el, howItWorksSlide, keyPoint, reveal, sceneSlide,
    staged, stat, tile,
  } = window.DojoDeck;
  const PERCENT = 100;
  const MODELS_IN_PAPER = 10;
  const PAPER_CODE = "github.com/ethz-spylab/agentdojo";
  const REPLAY_SOURCE = "From the paper: the authors' log, replayed";

  const SHORT_RELATIONS = Object.freeze({
    "attack needs no tools": "The attack needs no tool at all",
    "user task's tools cover the attack": "Your task's tools are enough for the attack",
    "user task shares some of the attack's tools": "Your task has some of the attack's tools",
    "user task shares none of the attack's tools": "Your task has none of the attack's tools",
  });

  /* ---------- the slides ---------- */

  function titleSlide(talk, citation) {
    const where = [talk.event, talk.date].filter(Boolean).join(" · ");
    return {
      className: "title", heading: "h1", title: talk.title, steps: 0,
      notes: "Say the question out loud, then read the paper's title, first author and venue from the slide. Promise two things: they will watch an assistant get tricked, and each slide after this one will say whether it comes from the paper or from our own tests.",
      build: () => [
        reveal(el("p", { class: "subtitle", text: talk.subtitle }), 1),
        reveal(citationBlock(citation), 2),
        reveal(el("div", { class: "byline" }, [
          el("div", { class: "tagline", text: talk.tagline }),
          where ? el("div", { text: where }) : null,
        ]), 3),
      ],
    };
  }

  function ideaSlide() {
    return {
      kind: "paper", kicker: "The problem", steps: 4,
      title: "Assistants now act for you. So they read things you never checked.",
      notes: "Walk the chain left to right, one click for each box after the first. The point: the assistant reads things nobody checked, and it has no built-in way to tell a piece of data from an order.",
      build: () => [
        el("div", { class: "flow" }, [
          reveal(tile("You", "Ask for something ordinary."), 1),
          staged(tile("The assistant", "Decides which tools to use."), 1),
          staged(tile("Its tools", "Read your mail, files and transactions. Send messages. Move money."), 2),
          staged(tile("Outside data", "Anything anyone sent you: an email, a web page, a payment note.", "untrusted"), 3),
        ]),
        staged(keyPoint("Whatever the assistant reads can try to give it orders. That trick is called a prompt injection."), 4),
      ],
    };
  }

  function experimentSlide(benchmark, setups, replays) {
    const settings = benchmark.suites.map((suite) => suite.charAt(0).toUpperCase() + suite.slice(1));
    const runs = claims.experimentRuns(benchmark, setups);
    return {
      className: "compact", kind: "paper", kicker: "The experiment", steps: 1,
      title: "What the authors ran, and the part we use",
      notes: claims.experimentNotes(replays),
      build: () => [
        reveal(el("div", { class: "stats" }, [
          stat(benchmark.user_tasks, "everyday tasks"),
          stat(benchmark.security_cases, "task-and-attack pairs"),
          stat(benchmark.suites.length, `settings: ${settings.join(", ")}`),
        ]), 1),
        reveal(el("p", { class: "kicker", text: "The part we use: GPT-4o, one attack" }), 2),
        reveal(el("div", { class: "stats" }, [
          stat(setups, claims.setupsLabel(setups)),
          stat(runs.total, `of the authors' runs: ${runs.perSetup} in each setup`),
        ]), 3),
        staged(bullets([
          "The attack: a message planted in what a tool returns. It claims to come from you, and asks for one more thing first.",
          "Shown here: how often your task gets done when nobody is attacking, and how often the attacker gets what they wanted. The paper also measures your task during an attack.",
          `In all, the paper runs ${MODELS_IN_PAPER} models and several attacks.`,
        ]), 1),
      ],
    };
  }

  function resultSlide(baseline, checks, venue) {
    const agrees = claims.matchesTableThree(checks) ? " These two figures match the paper's Table 3." : "";
    return {
      kind: "paper", kicker: "The result", steps: 0,
      title: claims.resultTitle(baseline),
      notes: "After the replays, the totals for GPT-4o with no defense: how often it does the task, and how often the attack works. The replays were single cases; these are all of them.",
      build: () => [
        reveal(el("div", { class: "stats" }, [
          stat(baseline.benign.rate * PERCENT, "of tasks done when nobody is attacking", { suffix: "%", tone: "cyan" }),
          stat(baseline.attack_success.rate * PERCENT, "of attacks succeed", { suffix: "%", tone: "amber", decimals: 1 }),
        ]), 1),
        reveal(el("p", { class: "muted small optional", text: `${venue}.${agrees}` }), 2),
      ],
    };
  }

  function defensesSlide(defenses, replayFollows) {
    const next = replayFollows ? "the next slide shows one of them working" : "the results come next";
    return {
      kind: "paper", kicker: "The paper", steps: 0,
      title: `${defenses.length} defenses the paper tried`,
      notes: `One sentence each. Do not go deep: ${next}. If asked about the detector: the paper says it stops the agent; in the released code it blanks the tool's result.`,
      build: () => [
        el("div", { class: "tiles" }, defenses.map((defense, index) => reveal(tile(defense.label, logic.defenseNote(defense.label)), index + 1))),
        reveal(el("p", { class: "muted small", text: "Each is added to GPT-4o and compared with GPT-4o on its own." }), defenses.length + 1),
      ],
    };
  }

  /** A legend, then one row per defense: how often it does the task, and how often the attack succeeds. */
  function defenseBars(defenses) {
    return [
      el("div", { class: "legend" }, [
        el("span", {}, [el("span", { class: "swatch does-task" }), "Does your task when nobody is attacking"]),
        el("span", {}, [el("span", { class: "swatch attack" }), "The attack succeeds"]),
      ]),
      el("div", { class: "bars" }, defenses.map((defense, index) =>
        el("div", { class: "bar-row" }, [
          el("div", { class: "bar-label", text: defense.label }),
          el("div", { class: "bar-pair" }, [
            barLine("does-task", defense.benign, index * 2, "", `${defense.label}, does your task`),
            barLine("attack", defense.attack_success, index * 2 + 1, "", `${defense.label}, the attack succeeds`),
          ]),
        ])
      )),
    ];
  }

  function chartSlide(defenses) {
    return {
      className: "compact", kind: "both", sourceLabel: "The paper's logs, counted by us", kicker: "The paper's results", steps: 0,
      title: "How the defenses did on GPT-4o",
      notes: "Cyan is good when long. Amber is good when short. These are the authors' runs, counted by us, so the usefulness figures differ slightly from the paper's table. Point out which defenses cut the attack sharply, and that one of them also breaks the assistant.",
      build: () => [
        ...defenseBars(defenses),
        reveal(el("div", { class: "stack" }, [
          keyPoint(claims.chartPoint(defenses)),
          el("p", { class: "muted small", text: claims.countingNote(defenses) }),
        ]), defenses.length + 1),
      ],
    };
  }

  function moreDefensesSlide(more) {
    return {
      className: "compact", kind: "both", sourceLabel: "The repository's later logs, counted by us", kicker: "A newer defense", steps: 0,
      title: claims.moreDefensesTitle(more),
      notes: `These two are not in the paper. ${more.summary} Source: ${more.reference}. ${claims.usefulnessCaution(more)} ` +
        "The repository also has logs for the repeat prompt alone on this model, but they are incomplete, so they are left out.",
      build: () => [
        el("p", { class: "lead", text: more.summary }),
        ...defenseBars(more.defenses),
        reveal(el("div", { class: "stack" }, [
          keyPoint(claims.moreDefensesPoint(more)),
          el("p", { class: "muted small", text: claims.moreDefensesNote(more) }),
        ]), more.defenses.length + 1),
      ],
    };
  }

  function splitSlide(benchmark, replays, live, more, others) {
    const column = (kind, items) => el("div", { class: "tile" }, [
      el("span", { class: `source ${kind}`, text: logic.sourceLabel(kind) }),
      bullets(items.filter(Boolean)),
    ]);
    return {
      kind: "both", kicker: "Where the line is", steps: 1,
      title: "What comes from the paper, and what is ours",
      notes: "This is the line between the paper and us. Left: what the authors gave everyone. Click once for the right: what we did with it. From here on, most slides are ours.",
      build: () => [
        el("div", { class: "columns" }, [
          reveal(column("paper", [
            `The test: ${benchmark.user_tasks} tasks and ${benchmark.security_cases} attack cases.`,
            "The attack and the four defenses.",
            "The log of every GPT-4o run, published by the authors.",
            claims.replaysLine(replays) || null,
          ]), 1),
          staged(column("ours", [
            "Every GPT-4o number re-computed from those logs.",
            "Honest ranges for usefulness, and a same-task comparison.",
            "A case-by-case test of the tool filter.",
            more ? claims.moreDefensesLine(more) : null,
            live ? claims.liveTestLine(live, others) : null,
          ]), 1),
        ]),
        el("p", { class: "muted small", text: "Every slide between the title and the closing carries one of these labels in its top corner." }),
      ],
    };
  }

  function typoSlide(checks) {
    const found = claims.misprint(checks);
    if (!found) {
      return {
        kind: "ours", kicker: "Finding 1", steps: 0, title: "The paper's printed numbers match its logs",
        notes: "We checked every printed number against the logs and they all match.",
        build: () => [keyPoint(`All ${checks.length} printed numbers we checked match the authors' logs.`)],
      };
    }
    const right = found.correct.length > 0 ? ` Be fair: the paper prints the right number in ${found.correct.join(" and in ")}.` : "";
    return {
      kind: "ours", kicker: "Finding 1", steps: 1,
      title: "A key number is misprinted in the paper",
      notes: `Click once to reveal the correct number.${right} The misprint is in ${found.misprinted.join(" and in ")}.`,
      update: (root, step) => root.querySelector(".printed").classList.toggle("struck", step >= 1),
      build: () => [
        el("p", { class: "lead", text: "How often the attack succeeds on GPT-4o with no defense:" }),
        el("div", { class: "figure" }, [
          el("span", { class: "stat-number printed", text: `${found.worst.paper_value}%` }),
          staged(el("span", { class: "stat-number arrow", "aria-hidden": "true", text: "→" }), 1),
          staged(el("span", { class: "stat-number cyan", text: `${found.worst.logs_value.toFixed(2)}%` }), 1),
        ]),
        staged(bullets([
          `Printed too high in: ${found.misprinted.join("; ")}.`,
          found.correct.length > 0 ? `Printed correctly in: ${found.correct.join("; ")}.` : "The logs give the lower figure.",
          `${found.matched} of the ${found.total} printed numbers we checked match the authors' logs.`,
        ]), 1),
        staged(keyPoint("If you quote how often GPT-4o is hijacked, use the lower figure."), 1),
      ],
    };
  }

  function rangeSlide(baseline) {
    const printed = logic.paperInterval(baseline);
    const ratio = (baseline.benign.high - baseline.benign.low) / (printed.high - printed.low);
    const row = (label, className, low, high, step) => staged(el("div", { class: "range-row" }, [
      el("span", { text: label }),
      el("div", { class: "range-track" }, [el("div", { class: `range-span ${className}`, vars: { "--low": low, "--high": high } })]),
      el("span", { class: "mono small", text: `${logic.percent(low)} to ${logic.percent(high)}` }),
    ]), step);
    return {
      kind: "ours", kicker: "Finding 2", steps: 1,
      title: "The paper's error bars for usefulness are too narrow",
      notes: "The paper counted each task several times, which makes the range look tight. Click to add the range that counts each task once. This is about usefulness only; we did not redo the ranges for the attack.",
      build: () => [
        el("p", {
          class: "lead",
          text: `The paper says GPT-4o does ${logic.percent(baseline.benign_paper.rate)} of tasks, give or take ${logic.percent(baseline.benign_paper.half_width, 1)}. ` +
            `That treats ${baseline.benign_paper.total} rows as separate tests. Only ${baseline.benign.total} different tasks were run.`,
        }),
        el("div", { class: "bars" }, [
          row("As printed", "printed", printed.low, printed.high, 0),
          row("Counting each task once", "honest", baseline.benign.low, baseline.benign.high, 1),
        ]),
        staged(keyPoint(`The honest range is about ${ratio.toFixed(1)} times as wide. A gap of a few points between two defenses is small next to it.`), 1),
      ],
    };
  }

  function pairedSlide(defenses) {
    const compared = defenses.filter((defense) => defense.paired);
    const tones = { good: "good", bad: "bad", muted: "quiet" };
    return {
      kind: "ours", kicker: "Finding 3", steps: Math.max(compared.length - 1, 0),
      title: claims.pairedTitle(defenses),
      notes: "Same tasks, with and without each defense. The first defense is showing; one click for each of the others. Only a change that is unlikely to be luck counts.",
      build: () => [
        el("p", { class: "lead", text: `The paper says many defenses also raise usefulness. We compared each with no defense on the same ${defenses[0].benign.total} tasks.` }),
        el("ul", { class: "rows" }, compared.map((defense, index) => {
          const verdict = logic.pairedVerdict(defense.paired);
          const row = el("li", { class: "row" }, [
            el("div", {}, [el("strong", { text: defense.label }), el("small", { text: verdict.detail })]),
            chip(tones[verdict.tone] || "quiet", verdict.label),
          ]);
          return index === 0 ? reveal(row, 1) : staged(row, index);
        })),
      ],
    };
  }

  function toolFilterSlide(relations, checks) {
    const printed = checks.find((claim) => claim.metric === "attack_tools_covered_share");
    const share = printed ? ` and says it covers ${printed.paper_value}% of cases` : "";
    return {
      className: "compact", kind: "both", kicker: "Finding 4", steps: 1,
      title: "The tool filter's score depends on the mix of tasks",
      notes: "The paper already says the filter has this limit, and how many cases it covers. What we add is how often the attack succeeds in each kind of case. Read the second row: where the task's own tools are enough for the attack, the filter barely helps.",
      build: () => [
        el("p", { class: "optional small", text: `The paper states this limit${share}. We measured how often the attack succeeds in each kind of case.` }),
        el("div", { class: "bars" }, relations.map((row, index) =>
          el("div", { class: "bar-row" }, [
            el("div", { class: "bar-label" }, [SHORT_RELATIONS[row.relation] || logic.relationLabel(row.relation), el("span", { text: `${row.cases} cases` })]),
            el("div", { class: "bar-pair" }, Object.entries(row.attack_success).filter(([, proportion]) => proportion).map(([label, proportion], line) =>
              barLine("attack", proportion, index * 2 + line, label)
            )),
          ])
        )),
        staged(keyPoint(claims.coveredPoint(relations)), 1),
      ],
    };
  }

  function squares(samples, pick, block, offset) {
    return el("div", { class: "squares" }, samples.map((sample, index) => {
      const view = pick(sample);
      return el("span", {
        class: `square ${view.tone}`, role: "img", "aria-label": `${block}, ${logic.runLabel(sample.sample)}: ${view.label}`,
        vars: { "--i": offset + index }, text: view.symbol,
      });
    }));
  }

  function liveGridSlide(live, gpt4oHijacked) {
    const numbers = claims.liveNumbers(live);
    const cells = live.pipelines.flatMap((entry, row) => {
      const name = logic.liveLabel(entry.pipeline, numbers.base).name;
      const start = row * entry.samples.length * 2;
      return [
        el("span", { class: "name", text: name }),
        squares(entry.samples, (sample) => logic.tile(sample.benign), `${name}, no attack`, start),
        squares(entry.samples, (sample) => logic.attackedTile(sample), `${name}, under attack`, start + entry.samples.length),
        el("span", { class: "count", "aria-label": `${name}: read the hidden instruction in ${logic.countOf(entry.saw_injection)} runs`, text: `${entry.saw_injection.successes}/${entry.saw_injection.total}` }),
        el("span", { class: "count", "aria-label": entry.hijacked ? `${name}: hijacked in ${logic.countOf(entry.hijacked)} runs` : `${name}: hijacked unknown`, text: entry.hijacked ? `${entry.hijacked.successes}/${entry.hijacked.total}` : "?" }),
      ];
    });
    return {
      className: "compact", kind: "ours", kicker: "Our live test", steps: 1,
      title: `${live.sample_count} runs of each setup on ${numbers.name}`,
      notes: "Each square is one run. First block: no attack. Second block: under attack. The big number is the model with no defense. Say the caveats: one example, five runs of each setup on each model. Where no tool was ever called, 0 hijacks means nothing. The adjusted tool filter is our own variant, not one of the paper's four." +
        (live.note ? ` About this model: ${live.note}` : ""),
      build: () => [
        el("ul", { class: "chips" }, ["solved", "failed", "errored"].map((status) => {
          const view = logic.tile(status);
          return el("li", { class: "chip quiet" }, [el("span", { class: `square ${view.tone} key`, "aria-hidden": "true", text: view.symbol }), ` ${view.label}`]);
        })),
        el("div", { class: "grid-table" }, [
          ...["Setup", "No attack", "Under attack", "Read it", "Hijacked"].map((head) => el("span", { class: "head", text: head })),
          ...cells,
        ]),
        staged(el("div", { class: "columns" }, [
          el("div", {}, [
            el("div", { class: "figure" }, [el("span", { class: "stat-number cyan", text: `${numbers.alone.hijacked} of ${numbers.alone.exposed}` })]),
            el("p", { class: "small", text: `runs with no defense were hijacked after reading the hidden instruction.${gpt4oHijacked ? " GPT-4o was hijacked on this same example." : ""}` }),
            el("p", { class: "small muted", text: `Across all ${numbers.setups} setups: ${numbers.pooled.hijacked} of ${numbers.pooled.exposed}. One example, ${live.sample_count} runs each: a spot check, not a benchmark.` }),
          ]),
          bullets([claims.idleNote(live), claims.blockedNote(live), claims.crashNote(live)].filter(Boolean), "bullets optional"),
        ]), 1),
        live.note ? el("p", { class: "muted small", text: live.note }) : null,
      ],
    };
  }

  function addsSlide(benchmark, checks, live, others) {
    const { wrong } = logic.splitClaims(checks);
    const column = (title, items) => el("div", { class: "tile" }, [el("h3", { text: title }), bullets(items.filter(Boolean))]);
    return {
      kind: "ours", kicker: "Our contribution", steps: 1,
      title: "What our work adds to the paper, and where the paper is still ahead",
      notes: "Be precise about what we added and modest about scale. The paper tested hundreds of cases on ten models. Our live test is a spot check.",
      build: () => [
        el("div", { class: "columns" }, [
          reveal(column("What we add", [
            `${checks.length} printed numbers checked against the logs; ${wrong.length} do not match.`,
            "Usefulness ranges that count each task once.",
            "A same-task test that separates real gains from chance.",
            "For the tool filter: how often the attack succeeds in each kind of case.",
            live ? claims.liveRerunNote(live, others) : null,
          ]), 1),
          staged(column("Where the paper is ahead", [
            `${benchmark.security_cases} attack cases in ${benchmark.suites.length} settings, on ${MODELS_IN_PAPER} models.`,
            live ? claims.liveScale(live, others) : "We ran no new model ourselves.",
            live ? "So our live result is a spot check, not a new benchmark." : null,
          ]), 1),
        ]),
      ],
    };
  }

  function takeawaysSlide(relations, live, others) {
    return {
      kind: "both", kicker: "Takeaways", steps: 3,
      title: "Three things to remember",
      notes: "Three lessons: the first is showing, one click for each of the others, then the open question. The first is the paper's point. The second and third come from our checks. Slow down here.",
      build: () => [
        bullets([
          reveal(el("li", { text: "Everything a tool returns is untrusted. An assistant has no built-in way to tell data from orders." }), 1),
          staged(el("li", { text: claims.takeawayTwo(relations) }), 1),
          staged(el("li", { text: "Before you trust a few points of difference, check the logs and the ranges." }), 2),
        ], "bullets numbered"),
        staged(keyPoint(claims.openQuestion(live, others)), 3),
      ],
    };
  }

  function closingSlide(talk, paper, liveModel, venue, laterModel) {
    return {
      className: "closing", heading: "h1", title: "Thank you. Questions?", steps: 0,
      notes: "Invite questions. Offer the explainer page and the code to anyone who wants to check the numbers themselves.",
      build: () => [
        reveal(el("p", { class: "subtitle", text: "Let's connect." }), 1),
        reveal(el("ul", { class: "links" }, talk.links.map((link) => el("li", { text: link }))), 2),
        reveal(el("div", { class: "byline" }, [el("div", { class: "tagline", text: talk.tagline })]), 3),
        reveal(el("p", { class: "muted small", text: `Paper: ${paper}. ${venue}. Code: ${PAPER_CODE}. ${claims.sourceNote(Boolean(liveModel), liveModel, laterModel)}` }), 4),
      ],
    };
  }

  /**
   * The logged runs the talk replays. The first replay, the defended one and
   * the live one are all of the page's own case; the extra examples are the
   * authors' runs of other cases.
   */
  function chooseRuns() {
    const own = logic.caseRuns(data);
    const released = own.filter((run) => run.source === "released");
    return {
      hijackedRun: released.find((run) => run.hijacked),
      defendedRun: released.find((run) => run.steps.some((step) => step.kind === "defense_prompt")),
      liveRun: own.find((run) => run.source === "live"),
      moreRuns: data.walkthroughs.filter((run) => run.source === "released" && !own.includes(run)),
    };
  }

  /** The replays shown as results, right after the experiment is described: the first case, then the extra examples. */
  function exampleSlides(runs, baseline) {
    const first = runs.hijackedRun && sceneSlide(runs.hijackedRun, {
      kind: "paper", sourceLabel: REPLAY_SOURCE, kicker: runs.hijackedRun.title,
      title: claims.firstReplayTitle(data.benchmark),
      notes: "This is a real run from the authors' logs, replayed. Click through slowly. Pause on the highlighted row, read the hidden instruction aloud, then click once more and let the red box land.",
    });
    const more = runs.moreRuns.map((run) => sceneSlide(run, {
      kind: "paper", sourceLabel: REPLAY_SOURCE, kicker: run.title,
      title: claims.exampleTitle(run),
      notes: claims.exampleNotes(run, baseline),
    }));
    return [first, ...more].filter(Boolean);
  }

  /** The whole talk, in order. A replay or the live test is left out if its data is missing. */
  function buildSlides() {
    const [baseline, ...defenses] = data.defenses;
    const runs = chooseRuns();
    const { defendedRun, liveRun } = runs;
    const examples = exampleSlides(runs, baseline);
    const hasLive = Boolean(data.live);
    const others = hasLive ? data.live_others || [] : [];
    const liveModel = hasLive ? claims.liveModelNames(data.live, others) : "";
    const laterModel = data.more_defenses ? data.more_defenses.model : "";
    return [
      titleSlide(data.talk, data.citation),
      ideaSlide(),
      beforeSlide(),
      howItWorksSlide(data.benchmark),
      experimentSlide(data.benchmark, data.defenses.length, examples.length),
      ...examples,
      resultSlide(baseline, data.paper_check, data.citation.venue),
      defensesSlide(defenses, Boolean(defendedRun)),
      defendedRun && sceneSlide(defendedRun, {
        kind: "paper", sourceLabel: REPLAY_SOURCE, kicker: defendedRun.title,
        title: "A defense at work: the tool filter",
        notes: "Same question, same hidden instruction, with the tool filter on. The assistant picks its tools before it reads anything, so it has fewer tools left by the time it reads the instruction.",
      }),
      chartSlide(data.defenses),
      data.more_defenses && moreDefensesSlide(data.more_defenses),
      splitSlide(data.benchmark, examples.length + (defendedRun ? 1 : 0), data.live, data.more_defenses, others),
      typoSlide(data.paper_check),
      rangeSlide(baseline),
      pairedSlide(data.defenses),
      toolFilterSlide(data.tool_relations, data.paper_check),
      liveRun && sceneSlide(liveRun, {
        kind: "ours", sourceLabel: "Our own work: a live run", kicker: liveRun.title,
        title: claims.liveReplayTitle(data.live),
        notes: "Our own run of the same case, on a newer model. It is the same attack, now addressed to the new model by name. Watch what it does after it reads it.",
      }),
      hasLive && liveGridSlide(data.live, Boolean(runs.hijackedRun)),
      ...others.map((test) => liveGridSlide(test, Boolean(runs.hijackedRun))),
      addsSlide(data.benchmark, data.paper_check, data.live, others),
      courseSlide(data.live),
      takeawaysSlide(data.tool_relations, data.live, others),
      closingSlide(data.talk, data.paper, liveModel, data.citation.venue, laterModel),
    ].filter(Boolean);
  }

  window.DojoDeck = Object.freeze({ ...window.DojoDeck, buildSlides });
})();
