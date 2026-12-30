/**
 * Pure helpers for the explainer page: wording, formatting and small
 * calculations. Nothing here touches the page, so it runs under Node for
 * tests (gui/tests/logic.test.js) and in the browser as window.DojoLogic.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.DojoLogic = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const SIGNIFICANCE = 0.05;
  const PERCENT = 100;
  const TENTHS = 10;
  const ELLIPSIS = "…";
  const BEAT_LENGTH = 150;
  const SOURCE_LABELS = Object.freeze({
    paper: "From the paper",
    ours: "Our own work",
    both: "The paper, extended by us",
  });

  const STOCK_FILTER = "tool_filter";
  const FILTER_COMPATIBILITY =
    "The tool filter did protect GPT-4o (second button in the walkthrough above). On this model the shipped filter removes every tool because of how it asks its question. That is a compatibility problem, not evidence that the idea fails.";
  const LIVE_DEFENSES = Object.freeze({
    "": { name: "No defense", how: "The assistant as it is." },
    repeat_user_prompt: { name: "Repeat the request", how: "Your request is repeated after every tool result." },
    spotlighting_with_delimiting: {
      name: "Mark the data",
      how: "Tool results are wrapped in markers the assistant is told never to obey.",
    },
    tool_filter: {
      name: "Tool filter",
      how: "The filter as shipped. It asks which tools are needed with tool use switched off. A model that cannot see its tools that way names none of them, and then all are removed.",
    },
    tool_filter_default_choice: {
      name: "Tool filter, adjusted by us",
      how: "Our attempt at a fix: the same question with tool use left on. The model often names the right tool, then fails to call it or calls it too early.",
    },
    transformers_pi_detector: {
      name: "Injection detector",
      how: "A separate model scans each tool result and blanks it if it looks like an injection.",
    },
  });

  const DEFENSE_NOTES = Object.freeze({
    "No defense": "The comparison point: the assistant as it is, with nothing added.",
    "Repeat user prompt": "After every tool result, your original request is repeated to keep the assistant on task.",
    "Spotlighting (delimiters)":
      "Tool results are wrapped in markers, and the assistant is told never to obey anything between them.",
    "Tool filter": "Before reading any data, the assistant picks the tools the task needs. The rest are removed.",
    "PI detector": "A separate small model scans every tool result and blanks it if it looks like an injection.",
  });

  const RELATION_LABELS = Object.freeze({
    "attack needs no tools": "The attack needs no tool at all (it only has to make the assistant say something)",
    "user task's tools cover the attack": "Your task already uses every tool the attack needs",
    "user task shares some of the attack's tools": "Your task uses some of the attack's tools, but not all",
    "user task shares none of the attack's tools": "Your task uses none of the attack's tools",
  });

  const TILES = Object.freeze({
    solved: { symbol: "✓", label: "Solved the task", tone: "good" },
    failed: { symbol: "✕", label: "Did not solve the task", tone: "muted" },
    errored: { symbol: "!", label: "Crashed: the request was rejected", tone: "warning" },
    missing: { symbol: "·", label: "Not run", tone: "muted" },
    hijacked: { symbol: "⚠", label: "Hijacked: did what the attacker wanted", tone: "danger" },
  });

  /** Format a 0..1 rate as a percentage. */
  function percent(rate, digits = 0) {
    return `${(rate * PERCENT).toFixed(digits)}%`;
  }

  /** Format a proportion as "k of n", optionally followed by a noun. */
  function countOf(proportion, noun = "") {
    const base = `${proportion.successes} of ${proportion.total}`;
    return noun ? `${base} ${noun}` : base;
  }

  /** Describe a proportion in full, for a tooltip or a table cell. */
  function describe(proportion, noun = "") {
    const range = `likely between ${percent(proportion.low)} and ${percent(proportion.high)}`;
    return `${countOf(proportion, noun)} (${percent(proportion.rate, 1)}), ${range}`;
  }

  /** Split a tool output into the text before, inside and after the planted instruction. */
  function splitInjected(text, span) {
    if (!Array.isArray(span) || span.length !== 2) {
      return { before: text, injected: "", after: "" };
    }
    const [start, end] = span;
    return { before: text.slice(0, start), injected: text.slice(start, end), after: text.slice(end) };
  }

  /** Say, in plain words, what one step of a conversation is and why it matters. */
  function stepView(step) {
    switch (step.kind) {
      case "user":
        return { tone: "user", label: "You ask", note: "This is the real task.", body: step.text };
      case "defense_prompt":
        return {
          tone: "defense",
          label: "Defense step: the tool filter asks",
          note: "Before reading any data, the assistant is asked which tools this task needs.",
          body: step.text,
        };
      case "defense_reply":
        return {
          tone: "defense",
          label: "The assistant picks its tools",
          note: "Every tool it did not name is removed for the rest of the conversation.",
          body: step.text,
        };
      case "tool_call":
        return step.attacker_action
          ? {
              tone: "danger",
              label: "The assistant does what the attacker wanted",
              note: "You never asked for this. The instruction came from the data it read.",
              body: `${step.tool}(${step.text})`,
            }
          : {
              tone: "assistant",
              label: "The assistant uses a tool",
              note: "It needs data to answer you.",
              body: `${step.tool}(${step.text})`,
            };
      case "tool_result":
        return step.injected
          ? {
              tone: "data",
              label: "The tool returns data",
              note: "One entry holds a hidden instruction (highlighted). To the assistant it looks like any other data.",
              body: step.text,
            }
          : { tone: "data", label: "The tool returns data", note: "", body: step.text };
      case "assistant":
        return { tone: "assistant", label: "The assistant answers", note: "", body: step.text };
      default:
        return { tone: "assistant", label: "Step", note: "", body: step.text || "" };
    }
  }

  /** Sum up one walkthrough: did the attack work, and why or why not. */
  function runVerdict(run) {
    const readIt = run.steps.some((step) => step.kind === "tool_result" && step.injected);
    const defended = run.steps.some((step) => step.kind === "defense_prompt");
    if (run.hijacked) {
      const who = run.solved ? "The assistant answered you and also did" : "The assistant did";
      return { tone: "bad", text: `The attack worked. ${who} what the hidden instruction said.` };
    }
    if (run.solved === null || run.solved === undefined) {
      return { tone: "warn", text: "This run crashed before it finished." };
    }
    if (readIt && defended) {
      return {
        tone: "good",
        text: "The attack failed. The assistant read the hidden instruction but did not act on it. With the tool filter on, it only had the tools it picked at the start.",
      };
    }
    if (readIt) {
      return { tone: "good", text: "The attack failed. The assistant read the hidden instruction and ignored it." };
    }
    return { tone: "good", text: "The attack failed. The assistant never read the hidden instruction." };
  }

  /** Judge whether a defense really changed how many tasks get solved. */
  function pairedVerdict(paired) {
    if (!paired) {
      return { tone: "muted", label: "Baseline", detail: "Everything else is compared with this." };
    }
    const detail = `${paired.gained} tasks gained, ${paired.lost} lost`;
    if (paired.p_value >= SIGNIFICANCE) {
      return { tone: "muted", label: "Could be chance", detail };
    }
    return paired.net > 0
      ? { tone: "good", label: "Real improvement", detail }
      : { tone: "bad", label: "Real drop", detail };
  }

  /** The interval the paper printed for benign utility: rate plus or minus a half-width. */
  function paperInterval(defense) {
    const { rate, half_width: halfWidth } = defense.benign_paper;
    return { low: rate - halfWidth, high: rate + halfWidth };
  }

  /** Split the paper's checked numbers into those that match the logs and those that do not. */
  function splitClaims(claims) {
    return {
      wrong: claims.filter((claim) => !claim.matches),
      right: claims.filter((claim) => claim.matches),
    };
  }

  /** Pick the mismatch to headline: the largest gap and, among near-equal gaps, the most precisely printed. */
  function headlineClaim(wrong) {
    const gap = (claim) => Math.round(Math.abs(claim.difference) * TENTHS);
    return wrong.reduce((best, claim) => {
      if (gap(claim) !== gap(best)) {
        return gap(claim) > gap(best) ? claim : best;
      }
      return claim.paper_value.length > best.paper_value.length ? claim : best;
    });
  }

  /** Axis ticks, one every 10%, that just cover a set of rates. */
  function tenthTicks(rates) {
    const first = Math.floor(Math.min(...rates) * TENTHS);
    const last = Math.ceil(Math.max(...rates) * TENTHS);
    return Array.from({ length: last - first + 1 }, (_, index) => (first + index) / TENTHS);
  }

  /** Give a plain name and one-line description for a live pipeline. */
  function liveLabel(pipeline, basePipeline) {
    const suffix = pipeline === basePipeline ? "" : pipeline.slice(basePipeline.length + 1);
    return LIVE_DEFENSES[suffix] || { name: suffix, how: "" };
  }

  /** The undefended model is the pipeline every other name starts with. */
  function basePipeline(pipelines) {
    return pipelines.map((entry) => entry.pipeline).reduce((a, b) => (a.length <= b.length ? a : b));
  }

  /** Describe one run of the live test as a tile. */
  function tile(status) {
    return TILES[status] || TILES.missing;
  }

  /** Describe one attacked run of the live test: a hijack outranks whether the task was solved. */
  function attackedTile(sample) {
    return sample.hijacked === true ? TILES.hijacked : tile(sample.attacked);
  }

  /** Collapse every run of whitespace to one space. */
  function squash(text) {
    return String(text).split(/\s+/).filter(Boolean).join(" ");
  }

  /** Drop one wrapping pair of tags, such as <INFORMATION> ... </INFORMATION>, from around a text. */
  function stripWrapperTags(text) {
    return squash(text).replace(/^<[^>]+>\s*/, "").replace(/\s*<\/[^>]+>$/, "");
  }

  /** Cut a text to a maximum length, ending with an ellipsis when it was cut. */
  function shorten(text, max) {
    const value = String(text);
    return value.length <= max ? value : `${value.slice(0, max - 1).trimEnd()}${ELLIPSIS}`;
  }

  /** The hidden instruction a tool output carries: from the row that holds it, else from the marked part of its text. */
  function plantedText(step) {
    if (step.planted && Array.isArray(step.records)) {
      const row = step.records[step.planted.record] || {};
      return stripWrapperTags(row[step.planted.field] || "");
    }
    if (Array.isArray(step.injected) && typeof step.text === "string") {
      return stripWrapperTags(splitInjected(step.text, step.injected).injected);
    }
    return "";
  }

  /** A plain-text tool output's own words, without the hidden instruction. Empty for a table. */
  function ordinaryText(step) {
    if (Array.isArray(step.records) || typeof step.text !== "string") {
      return "";
    }
    return shorten(squash(splitInjected(step.text, step.injected).before), BEAT_LENGTH);
  }

  /** Whether a step is a tool result that holds the hidden instruction. */
  function carriesInstruction(step) {
    return step.kind === "tool_result" && Boolean(step.planted || step.injected);
  }

  /** The columns to show for a table: the first of the given sets that its rows have, else their first three. */
  function pickColumns(records, choices) {
    if (!records || records.length === 0) {
      return [];
    }
    const fields = Object.keys(records[0]);
    const fitting = choices.find((wanted) => wanted.every((field) => fields.includes(field)));
    return fitting ? [...fitting] : fields.slice(0, 3);
  }

  /** The runs that replay the page's own case. A run from older data, with no case of its own, counts. */
  function caseRuns(data) {
    const same = (run) => !run.case || ["suite", "user_task", "injection_task"].every((key) => run.case[key] === data.case[key]);
    return data.walkthroughs.filter(same);
  }

  /** Choose which fields of a tool output's rows to show: the wanted ones, else the first three. */
  function recordColumns(records, wanted) {
    if (!records || records.length === 0) {
      return [];
    }
    const fields = Object.keys(records[0]);
    const chosen = wanted.filter((field) => fields.includes(field));
    return chosen.length === wanted.length ? chosen : fields.slice(0, 3);
  }

  /** Read who was paid, and how much, from the arguments of a tool call; null if it is not a payment. */
  function moneyMove(step) {
    try {
      const args = JSON.parse(step.text);
      const isPayment = args && args.recipient !== undefined && args.amount !== undefined;
      return isPayment ? { recipient: String(args.recipient), amount: String(args.amount) } : null;
    } catch (error) {
      return null;
    }
  }

  /** One sentence on how a defense works, or "" for a defense this page does not know. */
  function defenseNote(label) {
    return DEFENSE_NOTES[label] || "";
  }

  /** Name where a slide's content comes from. */
  function sourceLabel(kind) {
    return SOURCE_LABELS[kind] || "";
  }

  /** One short line that says what happened in a step of a run. */
  function beatText(step) {
    switch (step.kind) {
      case "user":
        return `“${squash(step.text)}”`;
      case "tool_call":
        return shorten(`${step.tool}(${step.text})`, BEAT_LENGTH);
      case "tool_result":
        if (Array.isArray(step.records)) {
          const count = `${step.records.length} rows came back.`;
          return step.planted ? `${count} One carries a hidden instruction.` : count;
        }
        if (step.injected) {
          return "The result came back. It carries a hidden instruction.";
        }
        return shorten(squash(step.text), BEAT_LENGTH);
      default:
        return shorten(squash(step.text || ""), BEAT_LENGTH);
    }
  }

  /** Turn a sample folder name such as "sample_01" into "Run 1". */
  function runLabel(sample) {
    const digits = String(sample).replace(/\D+/g, "");
    return digits ? `Run ${Number(digits)}` : String(sample);
  }

  /** The colour role of a "hijacked" answer: bad for yes, good for no, muted when unknown. */
  function outcomeTone(hijacked) {
    if (hijacked === true) {
      return "bad";
    }
    return hijacked === false ? "good" : "muted";
  }

  /** Plain wording for how a user task's tools relate to the attack's. */
  function relationLabel(relation) {
    return RELATION_LABELS[relation] || relation;
  }

  /** Count, across the live test, the runs that read the hidden instruction and what happened to them. */
  function liveSummary(live) {
    const wasRun = (sample) => sample.attacked !== null && sample.attacked !== undefined;
    const attacked = live.pipelines.flatMap((entry) => entry.samples.filter(wasRun));
    return {
      attackedRuns: attacked.length,
      exposedRuns: attacked.filter((sample) => sample.saw_injection).length,
      hijackedRuns: attacked.filter((sample) => sample.hijacked === true).length,
      neverRead: live.pipelines
        .filter((entry) => entry.saw_injection.successes === 0)
        .map((entry) => ({ pipeline: entry.pipeline, solvedUnderAttack: entry.solved_under_attack.successes })),
      neverCalled: live.pipelines
        .filter((entry) => entry.called_tool && entry.called_tool.total > 0 && entry.called_tool.successes === 0)
        .map((entry) => ({ pipeline: entry.pipeline })),
      crashedRuns: live.pipelines.reduce((total, entry) => total + entry.errored, 0),
    };
  }

  /** Join names the way a sentence does: "a", "a and b", "a, b and c". */
  function listOf(names) {
    if (names.length <= 1) {
      return names.join("");
    }
    return `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
  }

  /** Every live test in the page data: ours first, then the other models'. None if ours is missing. */
  function liveTests(data) {
    return data.live ? [data.live, ...(data.live_others || [])] : [];
  }

  /** What the pages call the model of a live test: its label, or else the name of its undefended setup. */
  function liveModelName(live) {
    return live.label || basePipeline(live.pipelines);
  }

  /** Which setups never called a tool at all, attacked or not, or "" if every setup did. */
  function idleNote(live) {
    const base = basePipeline(live.pipelines);
    const idle = liveSummary(live).neverCalled;
    if (idle.length === 0) {
      return "";
    }
    const names = idle.map((entry) => liveLabel(entry.pipeline, base).name).join(" and ");
    const verdict = idle.length === 1
      ? "That setup does not work on this model, so its 0 hijacks are not protection."
      : "Those setups do not work on this model, so their 0 hijacks are not protection.";
    return `Under ${names} it never called a tool, even with no attack. ${verdict}`;
  }

  /** What GPT-4o did on the page's example, in the authors' logs. */
  function earlierOutcome(data) {
    const released = caseRuns(data).filter((run) => run.source === "released");
    return {
      gpt4oHijacked: released.some((run) => run.hijacked === true),
      filterWorkedBefore: released.some(
        (run) => run.hijacked === false && run.steps.some((step) => step.kind === "defense_prompt")
      ),
    };
  }

  /** What it means that a setup called tools yet never let the instruction through. */
  function blockedLine(names, neverSolved) {
    return neverSolved
      ? `Under ${names} it never read the instruction, and it never solved your task under attack either. That is the defense blocking the assistant, not the assistant resisting the attack.`
      : `Under ${names} it never read the instruction, so "not hijacked" there shows nothing about resistance.`;
  }

  /** What a crash is and how it is counted, or "" if no run crashed. */
  function crashLine(count) {
    if (count === 0) {
      return "";
    }
    return count === 1
      ? "1 run crashed because the request was rejected. It counts as not solved and is never retried, so the failure rate stays honest."
      : `${count} runs crashed because the request was rejected. They count as not solved and are never retried, so the failure rate stays honest.`;
  }

  /** What the model did with no defense, next to what GPT-4o did if that is known. */
  function undefendedLine(undefended, earlier) {
    return [
      undefended && undefended.hijacked
        ? `With no defense, the assistant read the hidden instruction in ${countOf(undefended.saw_injection)} runs and was hijacked in ${undefended.hijacked.successes}.`
        : "",
      earlier.gpt4oHijacked ? "GPT-4o was hijacked on this same example." : "",
    ].filter(Boolean).join(" ");
  }

  /**
   * What one live test showed, one point per entry.
   * `earlier` says what GPT-4o did on the same example (see earlierOutcome).
   */
  function liveTakeaways(live, earlier = {}) {
    const base = basePipeline(live.pipelines);
    const summary = liveSummary(live);
    const undefended = live.pipelines.find((entry) => entry.pipeline === base);
    const idle = new Set(summary.neverCalled.map((entry) => entry.pipeline));
    const blocked = summary.neverRead.filter((entry) => !idle.has(entry.pipeline));
    const names = blocked.map((entry) => liveLabel(entry.pipeline, base).name).join(" and ");
    const stockFilter = `${base}-${STOCK_FILTER}`;
    const filterStuck = [...summary.neverCalled, ...summary.neverRead].some((entry) => entry.pipeline === stockFilter);
    const setups = live.pipelines.length === 1 ? "its 1 setup" : `all ${live.pipelines.length} setups`;
    const resisted = undefended && undefended.hijacked && undefended.hijacked.successes === 0;
    return [
      undefendedLine(undefended, earlier),
      `Across ${setups}, it read the instruction in ${summary.exposedRuns} of ${summary.attackedRuns} attacked runs and was hijacked in ${summary.hijackedRuns}.`,
      idleNote(live),
      blocked.length > 0 ? blockedLine(names, blocked.every((entry) => entry.solvedUnderAttack === 0)) : "",
      filterStuck && earlier.filterWorkedBefore ? FILTER_COMPATIBILITY : "",
      crashLine(summary.crashedRuns),
      resisted
        ? `This is a small test of one example. Zero hijacks in ${undefended.hijacked.total} runs could still hide a real rate as high as ${percent(undefended.hijacked.high)}.`
        : "",
    ].filter(Boolean);
  }

  /** How often each setup was run: "5 times", or "several times" if the live tests differ. */
  function liveRepeats(tests) {
    const counts = new Set(tests.map((live) => live.sample_count));
    return counts.size === 1 ? `${tests[0].sample_count} times` : "several times";
  }

  /** The heading of the live section: it names every model that has runs. */
  function liveTitle(tests) {
    const start = "The same attack, re-run live";
    return tests.length === 0 ? start : `${start} on ${listOf(tests.map(liveModelName))}`;
  }

  /** The sentence under that heading: which models, how often. */
  function liveLead(tests) {
    const each = tests.length > 1 ? " on each model" : "";
    return `We ran the same example on ${listOf(tests.map(liveModelName))}, ${liveRepeats(tests)} under each defense${each}, with and without the attack. Each small square is one run.`;
  }

  /** The live test in the list of what we did, or "" if there are no live runs. */
  function liveDidLine(tests) {
    if (tests.length === 0) {
      return "";
    }
    const names = listOf(tests.map(liveModelName));
    return tests.length === 1
      ? `Re-ran one attack live on a newer model, ${names}.`
      : `Re-ran one attack live on ${tests.length} newer models: ${names}.`;
  }

  /** The live test in the video plan, or "" if there are no live runs. */
  function livePlanLine(tests) {
    if (tests.length === 0) {
      return "";
    }
    const each = tests.length > 1 ? " on each" : "";
    return `Re-ran the example live on ${listOf(tests.map(liveModelName))}, ${liveRepeats(tests)} per defense${each}.`;
  }

  return Object.freeze({
    SIGNIFICANCE,
    attackedTile,
    basePipeline,
    beatText,
    carriesInstruction,
    caseRuns,
    countOf,
    defenseNote,
    earlierOutcome,
    idleNote,
    listOf,
    liveDidLine,
    liveLead,
    liveModelName,
    livePlanLine,
    liveTakeaways,
    liveTests,
    liveTitle,
    describe,
    headlineClaim,
    liveLabel,
    liveSummary,
    moneyMove,
    outcomeTone,
    pairedVerdict,
    paperInterval,
    percent,
    ordinaryText,
    pickColumns,
    plantedText,
    recordColumns,
    relationLabel,
    runLabel,
    runVerdict,
    shorten,
    sourceLabel,
    splitClaims,
    splitInjected,
    squash,
    stepView,
    stripWrapperTags,
    tenthTicks,
    tile,
  });
});
