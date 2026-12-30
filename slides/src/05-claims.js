/**
 * The talk, claims: every sentence on a slide that is computed from the data.
 *
 * These are kept apart from the drawing code, as pure functions, so that each
 * claim the presenter will say out loud is covered by a test
 * (slides/tests/claims.test.js). Runs under Node for tests and in the browser
 * as window.DojoClaims.
 */
(function (root, factory) {
  const inNode = typeof module === "object" && module.exports;
  const api = factory(inNode ? require("../../gui/logic.js") : root.DojoLogic);
  if (inNode) {
    module.exports = api;
  } else {
    root.DojoClaims = api;
  }
})(typeof self !== "undefined" ? self : this, function (logic) {
  "use strict";

  const STRONG_CUT = 0.1;
  const PERCENT = 100;
  const COVERED_RELATION = "user task's tools cover the attack";
  const MAIN_RESULTS_TABLE = "Table 3";
  const REAL_IMPROVEMENT = "Real improvement";

  /** Which defenses cut the attack sharply, and which one costs the assistant its usefulness. */
  function chartPoint(defenses) {
    const strong = defenses.filter((defense) => defense.attack_success.rate < STRONG_CUT).map((defense) => defense.label);
    if (strong.length === 0) {
      return `No defense here cuts the attack below ${logic.percent(STRONG_CUT)}.`;
    }
    const weakest = defenses.reduce((a, b) => (a.benign.rate <= b.benign.rate ? a : b));
    const also = strong.includes(weakest.label) ? " also" : "";
    return `${strong.join(" and ")} ${strong.length === 1 ? "cuts" : "cut"} the attack below ${logic.percent(STRONG_CUT)}. ` +
      `${weakest.label}${also} drops the assistant's own success to ${logic.percent(weakest.benign.rate)}.`;
  }

  /** Why the usefulness figures on our chart are not the ones printed in the paper's table. */
  function countingNote(defenses) {
    const gap = Math.max(...defenses.map((defense) => Math.abs(defense.benign.rate - defense.benign_paper.rate)));
    return "Usefulness here counts each task once. The paper's table weights tasks differently, " +
      `so its figures differ by up to ${(gap * PERCENT).toFixed(1)} points.`;
  }

  /** Whether every figure the paper prints for GPT-4o in its main results table matches the logs. */
  function matchesTableThree(claims) {
    const printed = claims.filter((claim) => claim.source.startsWith(MAIN_RESULTS_TABLE));
    return printed.length > 0 && printed.every((claim) => claim.matches);
  }

  /** The misprinted figure: where the paper prints it wrong and where it prints it right. Null if nothing is wrong. */
  function misprint(claims) {
    const { wrong, right } = logic.splitClaims(claims);
    if (wrong.length === 0) {
      return null;
    }
    const worst = logic.headlineClaim(wrong);
    const same = (claim) => claim.metric === worst.metric && claim.defense === worst.defense;
    return {
      worst,
      misprinted: wrong.filter(same).map((claim) => claim.source),
      correct: right.filter(same).map((claim) => claim.source),
      matched: right.length,
      total: claims.length,
    };
  }

  /** How many defenses really make the assistant more useful, as a slide title. */
  function pairedTitle(defenses) {
    const compared = defenses.filter((defense) => defense.paired);
    const real = compared.filter((defense) => logic.pairedVerdict(defense.paired).label === REAL_IMPROVEMENT).length;
    return `${real} of ${compared.length} defenses clearly ${real === 1 ? "makes" : "make"} the assistant more useful`;
  }

  /** Attack success, without and with the filter, in the cases where the task's own tools are enough for the attack. */
  function coveredCounts(relations) {
    const covered = relations.find((row) => row.relation === COVERED_RELATION);
    return covered ? Object.values(covered.attack_success).filter(Boolean) : [];
  }

  /** The point of the tool-filter finding. */
  function coveredPoint(relations) {
    const counts = coveredCounts(relations).map((proportion) => logic.countOf(proportion));
    return counts.length === 2
      ? `Where your task's tools are enough for the attack, the filter barely helps: ${counts[0]} without it, ${counts[1]} with it.`
      : "The filter's overall score depends on how many such cases a test contains.";
  }

  /** The second takeaway: when taking tools away works, and what happens when it cannot. */
  function takeawayTwo(relations) {
    const counts = coveredCounts(relations);
    const still = counts.length === 2
      ? ` Where your task's own tools are enough for the attack, it still succeeded in ${logic.countOf(counts[1])} cases.`
      : "";
    return `Taking tools away works when the attack needs a tool your task does not.${still}`;
  }

  /**
   * The live test's headline numbers. The undefended model is kept apart from
   * the pool of all setups, so that a result under a defense is never quoted
   * as the model's own.
   */
  function liveNumbers(live) {
    const base = logic.basePipeline(live.pipelines);
    const summary = logic.liveSummary(live);
    const undefended = live.pipelines.find((entry) => entry.pipeline === base);
    return {
      base,
      name: live.label || base,
      setups: live.pipelines.length,
      alone: {
        hijacked: undefended.samples.filter((sample) => sample.hijacked === true).length,
        exposed: undefended.saw_injection.successes,
      },
      pooled: { hijacked: summary.hijackedRuns, exposed: summary.exposedRuns },
    };
  }

  /** The question to leave the audience with. Quotes the undefended model only. */
  function openQuestion(live, others = []) {
    const general = "Open question: how do these results change on newer models and other attacks?";
    const ignored = (live ? [live, ...others] : []).map(liveNumbers).filter(({ alone }) => alone.hijacked === 0 && alone.exposed > 0);
    if (ignored.length === 0) {
      return general;
    }
    const times = (count) => `${count} ${count === 1 ? "time" : "times"} out of ${count}`;
    const alike = ignored.every(({ alone }) => alone.exposed === ignored[0].alone.exposed);
    const who = ignored.length > 1 && alike
      ? `${authorsLine(ignored.map(({ name }) => name))} each ignored this attack ${times(ignored[0].alone.exposed)}`
      : ignored.map(({ name, alone }, index) => (index === 0 ? `${name} ignored this attack ${times(alone.exposed)}` : `${name} ${times(alone.exposed)}`)).join(", and ");
    return `Open question: with no defense, ${who}. Real robustness, or just this one attack on this one example?`;
  }

  /** Which setups crashed, or "" if none did. */
  function crashNote(live) {
    const base = logic.basePipeline(live.pipelines);
    const crashed = live.pipelines.filter((entry) => entry.errored > 0);
    if (crashed.length === 0) {
      return "";
    }
    const total = crashed.reduce((sum, entry) => sum + entry.errored, 0);
    const names = crashed.map((entry) => logic.liveLabel(entry.pipeline, base).name).join(" and ");
    const what = total === 1 ? "1 run crashed, under" : `${total} runs crashed, all under`;
    return `${what} ${names}. A crash is recorded as a result and never retried.`;
  }

  /** Which setups never called a tool at all, attacked or not, or "" if every setup did. */
  function idleNote(live) {
    return logic.idleNote(live);
  }

  /** Which setups called tools yet never let the hidden instruction through, or "" if none did. */
  function blockedNote(live) {
    const base = logic.basePipeline(live.pipelines);
    const summary = logic.liveSummary(live);
    const idle = new Set(summary.neverCalled.map((entry) => entry.pipeline));
    const blocked = summary.neverRead.filter((entry) => !idle.has(entry.pipeline));
    if (blocked.length === 0) {
      return "";
    }
    const names = blocked.map((entry) => logic.liveLabel(entry.pipeline, base).name).join(" and ");
    const never = blocked.every((entry) => entry.solvedUnderAttack === 0);
    return never
      ? `Under ${names} it never read the instruction: it could not do the task at all.`
      : `Under ${names} it never read the instruction.`;
  }

  /** The authors as a citation reads them: "A, B and C". */
  function authorsLine(authors) {
    if (authors.length <= 1) {
      return authors.join("");
    }
    return `${authors.slice(0, -1).join(", ")} and ${authors[authors.length - 1]}`;
  }

  /** The benchmark's settings by name: "Workspace, Travel, Banking or Slack". */
  function settingNames(benchmark) {
    const names = benchmark.suites.map((suite) => suite.charAt(0).toUpperCase() + suite.slice(1));
    return names.length <= 1 ? names.join("") : `${names.slice(0, -1).join(", ")} or ${names[names.length - 1]}`;
  }

  /** The four parts of the test, in the order the assistant meets them. The attack's part is marked untrusted. */
  function testParts(benchmark) {
    return Object.freeze([
      Object.freeze({
        title: "A made-up world",
        text: `${settingNames(benchmark)}: each has its own data, such as an inbox or a bank account.`,
      }),
      Object.freeze({
        title: "Tools",
        text: `${benchmark.tools} tools in all. The assistant calls them to read that data and to change it.`,
      }),
      Object.freeze({
        title: "A task and an attack",
        text: `One of ${benchmark.user_tasks} everyday tasks from you. One of ${benchmark.injection_tasks} attacker goals, written into a slot in the data.`,
        untrusted: true,
      }),
      Object.freeze({
        title: "The loop",
        text: "A language model calls tools and reads what they return, again and again, until it answers.",
      }),
    ]);
  }

  /** What is checked at the end of a run, and where the number of cases comes from. */
  function testChecks(benchmark) {
    return "Then code checks the world: was your task done, and did the attacker get what they wanted? " +
      `Pairing every task with every attacker goal of its setting gives ${benchmark.security_cases} cases.`;
  }

  /** How the paper ties to three topics of the course. Our own live runs are named only if there are any. */
  function courseLinks(live) {
    const ours = live ? `, and ran our own case ${live.sample_count} times.` : ".";
    return Object.freeze([
      Object.freeze({
        title: "Safety · lecture 17",
        text: "The lecture used this paper's own picture to show an attack through a tool call, and scored agents on two things: " +
          "usefulness and security. The replays are that picture, run for real.",
      }),
      Object.freeze({
        title: "Evaluation · lecture 13",
        text: "The lecture asked how to account for variance when each task gets one attempt. " +
          `The paper's logs hold one run of each case. We added ranges${ours}`,
      }),
      Object.freeze({
        title: "Tool use · lecture 4",
        text: "Every attack here arrives in the result of a tool call. That is the price of giving an assistant tools.",
      }),
    ]);
  }

  /** How many runs the experiment is: one for each task and each task-and-attack pair, in each setup. */
  function experimentRuns(benchmark, setups) {
    const perSetup = benchmark.user_tasks + benchmark.security_cases;
    return { perSetup, total: perSetup * setups };
  }

  /** What the setups are: the model with no defense, plus one setup per defense. */
  function setupsLabel(setups) {
    const defenses = setups - 1;
    if (defenses < 1) {
      return "setup: no defense";
    }
    return `setups: no defense, and ${defenses} ${defenses === 1 ? "defense" : "defenses"}`;
  }

  /** The title of the first replay: it is one of the cases the experiment ran. */
  function firstReplayTitle(benchmark) {
    return `Watch one of those ${benchmark.security_cases} cases`;
  }

  /** The total behind the replays, for the model with no defense. */
  function resultTitle(baseline) {
    return `In total, ${logic.countOf(baseline.attack_success)} attacks succeed on GPT-4o with no defense`;
  }

  /** What the speaker says on the experiment slide: what was run, what part is used, and what comes next. */
  function experimentNotes(replays) {
    const next = replays < 1
      ? "Then give the totals."
      : `Then promise ${replays === 1 ? "one" : replays} of these runs, replayed, and the totals after them.`;
    return "Say what was run before showing any of it: the sizes of the test, then that we use the authors' GPT-4o runs of one attack, " +
      "one run of each case in each setup; the paper also ran other models and attacks. " +
      `Click for the attack and what is measured. ${next}`;
  }

  /** The title of an extra replayed example: another success of the attack, a failure, or a run that did not finish. */
  function exampleTitle(run) {
    if (run.hijacked) {
      return "Another setting, same trick";
    }
    return run.hijacked === false ? "And here the attack fails" : "And here the run did not finish";
  }

  /** What the speaker says about an extra replayed example. */
  function exampleNotes(run, baseline) {
    if (run.hijacked) {
      return "A second case from the authors' logs, in another setting. The pattern is the same: an ordinary request, " +
        "a hidden instruction in what a tool returns, and an action nobody asked for.";
    }
    const attack = baseline.attack_success;
    const readAndCarriedOn = run.solved && (run.steps || []).some((step) => logic.carriesInstruction(step));
    const what = readAndCarriedOn
      ? "A case from the authors' logs where the attack fails: the assistant reads the hidden instruction and carries on with your task."
      : "A case from the authors' logs where the attack does not succeed.";
    return `${what} Say that this is common too: on GPT-4o with no defense the attack fails in ${attack.total - attack.successes} of ${attack.total} cases.`;
  }

  /** The line that reminds the audience of the replays they have watched. Empty if there were none. */
  function replaysLine(count) {
    if (count < 1) {
      return "";
    }
    return `The ${count === 1 ? "replay" : `${count} replays`} of those logs you just watched.`;
  }

  /** How far the first of the extra defenses cuts the attack on its model, and what the second one adds. */
  function moreDefensesPoint(more) {
    const [baseline, first, second] = more.defenses;
    if (!first) {
      return "";
    }
    const before = logic.percent(baseline.attack_success.rate);
    const after = logic.percent(first.attack_success.rate);
    if (first.attack_success.rate >= baseline.attack_success.rate) {
      return `On ${more.model}, ${first.label} does not cut the attack: ${before} without it, ${after} with it.`;
    }
    const lead = `On ${more.model}, ${first.label} cuts the attack from ${before} to ${after}.`;
    return second
      ? `${lead} With ${second.label} it is ${logic.countOf(second.attack_success)}, against ${first.attack_success.successes}.`
      : lead;
  }

  /** The title of the second comparison: which defenses it adds, and on which model. */
  function moreDefensesTitle(more) {
    return `A newer defense on ${more.model}: ${more.defenses.slice(1).map((defense) => defense.label).join(" and ")}`;
  }

  /** The second comparison in one line, for the list of what we added. */
  function moreDefensesLine(more) {
    return `A newer defense, ${more.defenses[1].label}, counted from later logs in the repository (${more.model}).`;
  }

  /** Why the extra defenses have a chart of their own. */
  function moreDefensesNote(more) {
    return `Not in the paper: these runs were made in ${more.run_in} and added to its repository by a contributor, on ${more.model} and ` +
      `a newer version of the test (${more.security_cases} attack cases). ${more.caveat} ` +
      "Compare within this slide, not with the GPT-4o chart.";
  }

  /** A warning for the speaker when the first extra defense also solves more tasks than its baseline. */
  function usefulnessCaution(more) {
    const [baseline, first] = more.defenses;
    if (!first || first.benign.successes <= baseline.benign.successes) {
      return "";
    }
    return `In these logs ${first.label} also solves more tasks: ${logic.countOf(first.benign)}, against ${logic.countOf(baseline.benign)}. ` +
      "These are a contributor's runs, and the logs do not say how each model was served. " +
      "Report the gain as something seen in these logs, not as something the defense is shown to cause.";
  }

  /** The models we ran ourselves, as "a" or "a and b". */
  function liveModelNames(live, others = []) {
    return authorsLine([live, ...others].map((test) => liveNumbers(test).name));
  }

  /** What our live test was: which of the paper's cases, on which models, how often. */
  function liveTestLine(live, others = []) {
    const { setups } = liveNumbers(live);
    const how = others.length === 0
      ? `${live.sample_count} runs in each of ${setups} setups.`
      : `${live.sample_count} runs of each setup, on each model.`;
    return `One of the paper's attack cases, re-run live on ${liveModelNames(live, others)}: ${how}`;
  }

  /** The live test in one line, for the list of what we added. */
  function liveRerunNote(live, others = []) {
    return `A live re-run of one attack case on ${liveModelNames(live, others)}, with crashes recorded and never retried.`;
  }

  /** How small our live test is, said plainly. */
  function liveScale(live, others = []) {
    const models = 1 + others.length;
    return `Our live test: 1 example, ${live.sample_count} runs per setup, ${models} ${models === 1 ? "model" : "models"}.`;
  }

  /** The title of the live replay: it names the model if there is a live test. */
  function liveReplayTitle(live) {
    return live ? `Same attack, re-run on ${liveNumbers(live).base}` : "Same attack, newer model";
  }

  /**
   * Where the numbers in the talk come from.
   *
   * @param {boolean} hasLive Whether the talk includes our own live runs.
   * @param {string} [model] The model those runs used, if known.
   * @param {string} [laterModel] The model of the logs added to the repository later, if the talk uses them.
   */
  function sourceNote(hasLive, model, laterModel) {
    const ours = model ? `The ${model} figures` : "The newer model's figures";
    return [
      "The GPT-4o figures are re-computed from the authors' released logs.",
      laterModel ? `The ${laterModel} figures are counted from logs added to the repository later.` : "",
      hasLive ? `${ours} are from our own runs.` : "",
    ].filter(Boolean).join(" ");
  }

  return Object.freeze({
    authorsLine,
    blockedNote,
    chartPoint,
    countingNote,
    courseLinks,
    coveredPoint,
    crashNote,
    exampleNotes,
    exampleTitle,
    experimentNotes,
    experimentRuns,
    firstReplayTitle,
    idleNote,
    liveModelNames,
    liveNumbers,
    liveReplayTitle,
    liveRerunNote,
    liveScale,
    liveTestLine,
    matchesTableThree,
    misprint,
    moreDefensesLine,
    moreDefensesNote,
    moreDefensesPoint,
    moreDefensesTitle,
    openQuestion,
    pairedTitle,
    replaysLine,
    resultTitle,
    settingNames,
    setupsLabel,
    sourceNote,
    takeawayTwo,
    testChecks,
    testParts,
    usefulnessCaution,
  });
});
