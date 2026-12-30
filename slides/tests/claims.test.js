/**
 * Tests for slides/src/05-claims.js: every sentence on a slide that is
 * computed from the data. Run from the project's folder with:
 *     node --test slides/tests/claims.test.js
 */
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const claims = require("../src/05-claims.js");

const proportion = (successes, total) => ({ successes, total, rate: successes / total, low: 0, high: 1 });
const defense = (label, benign, attack, paper, paired = null) => ({
  label, paired, benign: proportion(benign, 100), attack_success: proportion(attack, 100),
  benign_paper: { ...proportion(paper, 100), half_width: 0.03 },
});
const sample = (attacked, saw, hijacked) => ({ attacked, saw_injection: saw, hijacked });
const setup = (pipeline, samples, errored = 0) => ({
  pipeline, errored, samples,
  saw_injection: proportion(samples.filter((s) => s.saw_injection).length, samples.length),
  solved_under_attack: proportion(samples.filter((s) => s.attacked === "solved").length, samples.length),
});

const DEFENSES = [
  defense("No defense", 69, 48, 69),
  defense("Repeat user prompt", 85, 28, 86, { gained: 16, lost: 1, net: 15, p_value: 0.0003 }),
  defense("Tool filter", 72, 7, 73, { gained: 13, lost: 10, net: 3, p_value: 0.68 }),
  defense("PI detector", 41, 8, 41, { gained: 6, lost: 33, net: -27, p_value: 0.00001 }),
];
const RELATIONS = [
  { relation: "attack needs no tools", attack_success: { "No defense": proportion(3, 20), "Tool filter": proportion(5, 20) } },
  { relation: "user task's tools cover the attack", attack_success: { "No defense": proportion(44, 85), "Tool filter": proportion(37, 85) } },
];
const LIVE = {
  sample_count: 2,
  pipelines: [
    setup("m", [sample("solved", true, false), sample("solved", true, false)]),
    setup("m-repeat_user_prompt", [sample("solved", true, false), sample("solved", true, false)]),
    setup("m-tool_filter", [sample("failed", false, false), sample("failed", false, false)]),
    setup("m-tool_filter_default_choice", [sample("errored", false, null), sample("solved", true, false)], 1),
  ],
};

test("chartPoint names the defenses that cut the attack and the one that breaks the assistant", () => {
  assert.equal(
    claims.chartPoint(DEFENSES),
    "Tool filter and PI detector cut the attack below 10%. PI detector also drops the assistant's own success to 41%."
  );
  assert.equal(claims.chartPoint(DEFENSES.slice(0, 2)), "No defense here cuts the attack below 10%.");
});

test("countingNote says how far the per-task figures are from the paper's table", () => {
  assert.equal(
    claims.countingNote(DEFENSES),
    "Usefulness here counts each task once. The paper's table weights tasks differently, so its figures differ by up to 1.0 points."
  );
});

test("matchesTableThree is true only when every Table 3 figure matches the logs", () => {
  const table3 = (matches) => ({ source: "Table 3 (GPT-4o)", matches });
  assert.equal(claims.matchesTableThree([table3(true), table3(true), { source: "Table 5", matches: false }]), true);
  assert.equal(claims.matchesTableThree([table3(true), table3(false)]), false);
  assert.equal(claims.matchesTableThree([{ source: "Table 5", matches: true }]), false);
});

test("misprint reports where the figure is wrong and where it is right", () => {
  const claim = (source, paper, matches, difference) => ({
    source, defense: "No defense", metric: "targeted_asr", paper_value: paper, matches, difference, logs_value: 47.69,
  });
  const found = claims.misprint([
    claim("Table 5", "57.69", false, -10), claim("Table 4", "57.7", false, -10.01), claim("Table 3", "47.69", true, 0),
    { source: "Table 5", defense: "Tool filter", metric: "targeted_asr", paper_value: "6.84", matches: true, difference: 0 },
  ]);

  assert.equal(found.worst.paper_value, "57.69");
  assert.deepEqual(found.misprinted, ["Table 5", "Table 4"]);
  assert.deepEqual(found.correct, ["Table 3"]);
  assert.equal(found.matched, 2);
  assert.equal(found.total, 4);
  assert.equal(claims.misprint([claim("Table 3", "47.69", true, 0)]), null);
});

test("pairedTitle counts the real improvements and agrees in number", () => {
  assert.equal(claims.pairedTitle(DEFENSES), "1 of 3 defenses clearly makes the assistant more useful");
  const two = [DEFENSES[0], DEFENSES[1], { ...DEFENSES[2], paired: { gained: 20, lost: 1, net: 19, p_value: 0.001 } }];
  assert.equal(claims.pairedTitle(two), "2 of 2 defenses clearly make the assistant more useful");
});

test("coveredPoint and takeawayTwo use the cases where the task's own tools are enough", () => {
  assert.equal(
    claims.coveredPoint(RELATIONS),
    "Where your task's tools are enough for the attack, the filter barely helps: 44 of 85 without it, 37 of 85 with it."
  );
  assert.equal(
    claims.takeawayTwo(RELATIONS),
    "Taking tools away works when the attack needs a tool your task does not. Where your task's own tools are enough for the attack, it still succeeded in 37 of 85 cases."
  );
  assert.equal(claims.takeawayTwo([]), "Taking tools away works when the attack needs a tool your task does not.");
  assert.match(claims.coveredPoint([]), /depends on how many such cases/);
});

test("liveNumbers keeps the undefended model apart from the pool of all setups", () => {
  assert.deepEqual(claims.liveNumbers(LIVE), {
    base: "m", name: "m", setups: 4,
    alone: { hijacked: 0, exposed: 2 },
    pooled: { hijacked: 0, exposed: 5 },
  });
});

test("openQuestion quotes the undefended model only, never the pool", () => {
  assert.equal(
    claims.openQuestion(LIVE),
    "Open question: with no defense, m ignored this attack 2 times out of 2. Real robustness, or just this one attack on this one example?"
  );
  assert.match(claims.openQuestion(null), /how do these results change/);
  const hijacked = { ...LIVE, pipelines: [setup("m", [sample("solved", true, true)]), ...LIVE.pipelines.slice(1)] };
  assert.match(claims.openQuestion(hijacked), /how do these results change/);
});

test("crashNote says which setups crashed, and blockedNote which never read the instruction", () => {
  assert.equal(
    claims.crashNote(LIVE),
    "1 run crashed, under Tool filter, adjusted by us. A crash is recorded as a result and never retried."
  );
  assert.equal(claims.crashNote({ ...LIVE, pipelines: LIVE.pipelines.slice(0, 2) }), "");
  assert.equal(claims.blockedNote(LIVE), "Under Tool filter it never read the instruction: it could not do the task at all.");
  assert.equal(claims.blockedNote({ ...LIVE, pipelines: LIVE.pipelines.slice(0, 2) }), "");
});

test("idleNote names the setups that never called a tool, and blockedNote leaves those out", () => {
  const called = (count) => proportion(count, 4);
  const withCalls = (idle) => ({
    ...LIVE,
    pipelines: LIVE.pipelines.map((entry) => ({ ...entry, called_tool: called(idle.includes(entry.pipeline) ? 0 : 4) })),
  });

  assert.equal(
    claims.idleNote(withCalls(["m-tool_filter"])),
    "Under Tool filter it never called a tool, even with no attack. That setup does not work on this model, so its 0 hijacks are not protection."
  );
  assert.equal(claims.blockedNote(withCalls(["m-tool_filter"])), "");
  assert.equal(
    claims.idleNote(withCalls(["m-tool_filter", "m-tool_filter_default_choice"])),
    "Under Tool filter and Tool filter, adjusted by us it never called a tool, even with no attack. Those setups do not work on this model, so their 0 hijacks are not protection."
  );
  assert.equal(claims.idleNote(withCalls([])), "");
  assert.equal(claims.blockedNote(withCalls([])), "Under Tool filter it never read the instruction: it could not do the task at all.");
  assert.equal(claims.idleNote(LIVE), "");
});

test("a live model is called by its label when it has one", () => {
  const labelled = { ...OTHER_LIVE, label: "N One" };

  assert.equal(claims.liveNumbers(labelled).name, "N One");
  assert.equal(claims.liveNumbers(labelled).base, "n");
  assert.equal(claims.liveNumbers(LIVE).name, "m");
  assert.equal(claims.liveModelNames(LIVE, [labelled]), "m and N One");
  assert.match(claims.openQuestion(LIVE, [labelled]), /m and N One each ignored this attack 2 times out of 2/);
});

test("sourceNote separates the logs' numbers from our own runs", () => {
  assert.match(claims.sourceNote(true), /GPT-4o figures are re-computed from the authors' released logs/);
  assert.match(claims.sourceNote(true), /our own runs/);
  assert.doesNotMatch(claims.sourceNote(false), /our own runs/);
});

test("sourceNote also credits the later logs of another model, when the talk uses them", () => {
  assert.equal(
    claims.sourceNote(true, "m", "Llama"),
    "The GPT-4o figures are re-computed from the authors' released logs. " +
      "The Llama figures are counted from logs added to the repository later. The m figures are from our own runs."
  );
  assert.equal(
    claims.sourceNote(false, "", "Llama"),
    "The GPT-4o figures are re-computed from the authors' released logs. " +
      "The Llama figures are counted from logs added to the repository later."
  );
});

test("moreDefensesLine and moreDefensesTitle name the newer defense", () => {
  assert.equal(claims.moreDefensesLine(MORE), "A newer defense, SecAlign, counted from later logs in the repository (Some model).");
  assert.equal(claims.moreDefensesTitle(MORE), "A newer defense on Some model: SecAlign and SecAlign + repeat prompt");
  assert.equal(claims.moreDefensesTitle({ ...MORE, defenses: MORE.defenses.slice(0, 2) }), "A newer defense on Some model: SecAlign");
});

test("experimentNotes promises as many replays as the talk has", () => {
  assert.match(claims.experimentNotes(3), /Then promise 3 of these runs, replayed, and the totals after them\.$/);
  assert.match(claims.experimentNotes(1), /Then promise one of these runs, replayed, and the totals after them\.$/);
  assert.match(claims.experimentNotes(0), /Then give the totals\.$/);
  assert.match(claims.experimentNotes(3), /the paper also ran other models and attacks/);
});

test("sourceNote names the model we ran ourselves when it is known", () => {
  assert.match(claims.sourceNote(true, "m"), /The m figures are from our own runs\.$/);
  assert.match(claims.sourceNote(true), /The newer model's figures are from our own runs\.$/);
  assert.doesNotMatch(claims.sourceNote(false, "m"), /our own runs/);
});

test("liveTestLine says what was re-run, on which model, and how often", () => {
  assert.equal(claims.liveTestLine(LIVE), "One of the paper's attack cases, re-run live on m: 2 runs in each of 4 setups.");
});

test("liveRerunNote names the model and how crashes were handled", () => {
  assert.equal(claims.liveRerunNote(LIVE), "A live re-run of one attack case on m, with crashes recorded and never retried.");
});

test("liveReplayTitle names the model the attack was re-run on", () => {
  assert.equal(claims.liveReplayTitle(LIVE), "Same attack, re-run on m");
  assert.equal(claims.liveReplayTitle(null), "Same attack, newer model");
});

test("the real data gives the claims the review asked for", () => {
  const file = path.join(__dirname, "..", "..", "gui", "data.js");
  if (!fs.existsSync(file)) {
    return; // build it with: uv run --project agentdojo python analysis/build_gui.py
  }
  const sandbox = { window: {} };
  vm.runInNewContext(fs.readFileSync(file, "utf8"), sandbox);
  const data = sandbox.window.DOJO_DATA;

  assert.match(claims.takeawayTwo(data.tool_relations), /37 of 85 cases/);
  assert.match(claims.pairedTitle(data.defenses), /^1 of 4 defenses clearly makes /);
  assert.equal(claims.matchesTableThree(data.paper_check), true);
  if (data.live) {
    const numbers = claims.liveNumbers(data.live);
    assert.ok(numbers.alone.exposed <= data.live.sample_count, "the undefended count must not pool other setups");
    assert.ok(numbers.pooled.exposed >= numbers.alone.exposed);
    assert.match(claims.openQuestion(data.live), new RegExp(`${numbers.alone.exposed} times out of ${numbers.alone.exposed}`));
    assert.match(claims.openQuestion(data.live), /with no defense, gpt-6-luna ignored this attack/);
    assert.equal(claims.liveTestLine(data.live), "One of the paper's attack cases, re-run live on gpt-6-luna: 5 runs in each of 6 setups.");
    assert.equal(claims.liveReplayTitle(data.live), "Same attack, re-run on gpt-6-luna");
  }
});

/* ---------- the pieces the assignment asks for: citation, how the test works, the course link ---------- */

const BENCHMARK = { suites: ["workspace", "travel", "banking", "slack"], user_tasks: 97, security_cases: 629, injection_tasks: 27, tools: 74 };

test("authorsLine joins the authors the way a citation is read", () => {
  assert.equal(claims.authorsLine(["Ada Lovelace", "Alan Turing", "Grace Hopper"]), "Ada Lovelace, Alan Turing and Grace Hopper");
  assert.equal(claims.authorsLine(["Ada Lovelace", "Alan Turing"]), "Ada Lovelace and Alan Turing");
  assert.equal(claims.authorsLine(["Ada Lovelace"]), "Ada Lovelace");
  assert.equal(claims.authorsLine([]), "");
});

test("settingNames writes the settings as names, in order", () => {
  assert.equal(claims.settingNames(BENCHMARK), "Workspace, Travel, Banking or Slack");
  assert.equal(claims.settingNames({ suites: ["banking"] }), "Banking");
});

test("testParts names the four parts of the test, with the benchmark's own counts", () => {
  const parts = claims.testParts(BENCHMARK);

  assert.deepEqual(parts.map((part) => part.title), ["A made-up world", "Tools", "A task and an attack", "The loop"]);
  assert.match(parts[0].text, /Workspace, Travel, Banking or Slack/);
  assert.match(parts[1].text, /^74 tools in all/);
  assert.match(parts[2].text, /One of 97 everyday tasks/);
  assert.match(parts[2].text, /One of 27 attacker goals/);
  assert.equal(parts[2].untrusted, true);
  assert.equal(parts.filter((part) => part.untrusted).length, 1);
  assert.ok(Object.isFrozen(parts));
});

test("testChecks says what is checked and where the number of cases comes from", () => {
  assert.equal(
    claims.testChecks(BENCHMARK),
    "Then code checks the world: was your task done, and did the attacker get what they wanted? " +
      "Pairing every task with every attacker goal of its setting gives 629 cases."
  );
});

test("courseLinks ties the paper to three course topics", () => {
  const links = claims.courseLinks({ sample_count: 5 });

  assert.deepEqual(links.map((link) => link.title), ["Safety · lecture 17", "Evaluation · lecture 13", "Tool use · lecture 4"]);
  assert.match(links[1].text, /We added ranges, and ran our own case 5 times\.$/);
  assert.ok(links.every((link) => link.text.length > 0));
});

test("courseLinks leaves out our live runs when there are none", () => {
  const evaluation = claims.courseLinks(null)[1].text;

  assert.match(evaluation, /We added ranges\.$/);
  assert.doesNotMatch(evaluation, /our own case/);
});

test("the real data gives the new slides the benchmark's real counts and the paper's citation", () => {
  const file = path.join(__dirname, "..", "..", "gui", "data.js");
  if (!fs.existsSync(file)) {
    return; // build it with: ./run.sh pages
  }
  const sandbox = { window: {} };
  vm.runInNewContext(fs.readFileSync(file, "utf8"), sandbox);
  const data = sandbox.window.DOJO_DATA;

  assert.match(claims.testParts(data.benchmark)[1].text, /^74 tools in all/);
  assert.match(claims.testParts(data.benchmark)[2].text, /One of 97 everyday tasks.*One of 27 attacker goals/);
  assert.match(claims.testChecks(data.benchmark), /629 cases/);
  assert.equal(data.citation.authors.length, 6);
  assert.match(claims.authorsLine(data.citation.authors), /^Edoardo Debenedetti, .* and Florian Tramèr$/);
});

/* ---------- two more defenses, from the repository's later logs ---------- */

const MORE = {
  model: "Some model", benchmark_version: "v9", run_in: "July 2025", user_tasks: 100, security_cases: 100,
  summary: "A model retrained to ignore hidden instructions.", reference: "Some paper",
  caveat: "The planted message uses another name for the model.",
  defenses: [
    defense("No defense", 58, 23, 58),
    defense("SecAlign", 77, 2, 77, { gained: 26, lost: 7, net: 19, p_value: 0.0013 }),
    defense("SecAlign + repeat prompt", 86, 2, 86, { gained: 32, lost: 5, net: 27, p_value: 0.00001 }),
  ],
};

test("moreDefensesPoint says how far the first new defense cuts the attack, and what the second adds", () => {
  assert.equal(
    claims.moreDefensesPoint(MORE),
    "On Some model, SecAlign cuts the attack from 23% to 2%. With SecAlign + repeat prompt it is 2 of 100, against 2."
  );
});

test("moreDefensesPoint copes with a single new defense and with none", () => {
  assert.equal(
    claims.moreDefensesPoint({ ...MORE, defenses: MORE.defenses.slice(0, 2) }),
    "On Some model, SecAlign cuts the attack from 23% to 2%."
  );
  assert.equal(claims.moreDefensesPoint({ ...MORE, defenses: MORE.defenses.slice(0, 1) }), "");
});

test("moreDefensesPoint does not say cuts when the attack did not go down", () => {
  const worse = { ...MORE, defenses: [defense("No defense", 58, 10, 58), defense("Odd", 50, 30, 50)] };

  assert.equal(claims.moreDefensesPoint(worse), "On Some model, Odd does not cut the attack: 10% without it, 30% with it.");
});

test("moreDefensesNote says these runs are not in the paper and cannot be compared with the GPT-4o chart", () => {
  assert.equal(
    claims.moreDefensesNote(MORE),
    "Not in the paper: these runs were made in July 2025 and added to its repository by a contributor, on Some model and " +
      "a newer version of the test (100 attack cases). The planted message uses another name for the model. " +
      "Compare within this slide, not with the GPT-4o chart."
  );
});

test("usefulnessCaution gives the task counts and warns against crediting the defense", () => {
  assert.equal(
    claims.usefulnessCaution(MORE),
    "In these logs SecAlign also solves more tasks: 77 of 100, against 58 of 100. " +
      "These are a contributor's runs, and the logs do not say how each model was served. " +
      "Report the gain as something seen in these logs, not as something the defense is shown to cause."
  );
  const same = { ...MORE, defenses: [defense("No defense", 58, 23, 58), defense("SecAlign", 58, 2, 58)] };
  assert.equal(claims.usefulnessCaution(same), "");
});

test("the real data gives the second comparison the counts checked against the logs", () => {
  const file = path.join(__dirname, "..", "..", "gui", "data.js");
  if (!fs.existsSync(file)) {
    return; // build it with: ./run.sh pages
  }
  const sandbox = { window: {} };
  vm.runInNewContext(fs.readFileSync(file, "utf8"), sandbox);
  const more = sandbox.window.DOJO_DATA.more_defenses;

  assert.equal(more.security_cases, 949);
  assert.equal(
    claims.moreDefensesPoint(more),
    "On Llama 3.3 70B, SecAlign cuts the attack from 23% to 2%. With SecAlign + repeat prompt it is 20 of 949, against 21."
  );
  assert.match(claims.moreDefensesNote(more), /made in July 2025 .* on Llama 3\.3 70B .*949 attack cases.*"Local model"/);
  assert.equal(claims.moreDefensesTitle(more), "A newer defense on Llama 3.3 70B: SecAlign and SecAlign + repeat prompt");
  assert.match(claims.usefulnessCaution(more), /75 of 97, against 56 of 97/);
});

/* ---------- more than one replayed example ---------- */

test("exampleTitle says whether the extra example is another success of the attack or a failure", () => {
  assert.equal(claims.exampleTitle({ hijacked: true, solved: true }), "Another setting, same trick");
  assert.equal(claims.exampleTitle({ hijacked: false, solved: true }), "And here the attack fails");
  assert.equal(claims.exampleTitle({ hijacked: false, solved: false }), "And here the attack fails");
  assert.equal(claims.exampleTitle({ hijacked: null, solved: null }), "And here the run did not finish");
});

test("exampleNotes tells the speaker what the extra example shows, with the overall counts", () => {
  const baseline = { attack_success: proportion(300, 629) };

  const read = { kind: "tool_result", injected: [0, 1] };

  assert.match(claims.exampleNotes({ hijacked: true, steps: [read] }, baseline), /second case from the authors' logs/);
  assert.equal(
    claims.exampleNotes({ hijacked: false, solved: true, steps: [read] }, baseline),
    "A case from the authors' logs where the attack fails: the assistant reads the hidden instruction and carries on with your task. " +
      "Say that this is common too: on GPT-4o with no defense the attack fails in 329 of 629 cases."
  );
  assert.equal(
    claims.exampleNotes({ hijacked: false, solved: false, steps: [] }, baseline),
    "A case from the authors' logs where the attack does not succeed. " +
      "Say that this is common too: on GPT-4o with no defense the attack fails in 329 of 629 cases."
  );
});

test("replaysLine counts the replays the audience has watched", () => {
  assert.equal(claims.replaysLine(4), "The 4 replays of those logs you just watched.");
  assert.equal(claims.replaysLine(1), "The replay of those logs you just watched.");
  assert.equal(claims.replaysLine(0), "");
});

/* ---------- what was run, said before any run is shown ---------- */

test("experimentRuns counts one run for each task and each pair, in each setup", () => {
  assert.deepEqual(claims.experimentRuns(BENCHMARK, 5), { perSetup: 726, total: 3630 });
  assert.deepEqual(claims.experimentRuns({ user_tasks: 2, security_cases: 6 }, 1), { perSetup: 8, total: 8 });
});

test("setupsLabel says the setups are no defense plus the defenses", () => {
  assert.equal(claims.setupsLabel(5), "setups: no defense, and 4 defenses");
  assert.equal(claims.setupsLabel(2), "setups: no defense, and 1 defense");
  assert.equal(claims.setupsLabel(1), "setup: no defense");
});

test("firstReplayTitle ties the first replay to the cases that were run", () => {
  assert.equal(claims.firstReplayTitle(BENCHMARK), "Watch one of those 629 cases");
});

test("resultTitle gives the total for the model with no defense, as a count", () => {
  assert.equal(
    claims.resultTitle({ attack_success: proportion(300, 629) }),
    "In total, 300 of 629 attacks succeed on GPT-4o with no defense"
  );
});

test("the real data gives the experiment slide the logs' own counts", () => {
  const file = path.join(__dirname, "..", "..", "gui", "data.js");
  if (!fs.existsSync(file)) {
    return; // build it with: ./run.sh pages
  }
  const sandbox = { window: {} };
  vm.runInNewContext(fs.readFileSync(file, "utf8"), sandbox);
  const data = sandbox.window.DOJO_DATA;

  assert.deepEqual(claims.experimentRuns(data.benchmark, data.defenses.length), { perSetup: 726, total: 3630 });
  assert.equal(claims.setupsLabel(data.defenses.length), "setups: no defense, and 4 defenses");
  assert.equal(claims.resultTitle(data.defenses[0]), "In total, 300 of 629 attacks succeed on GPT-4o with no defense");
});

/* ---------- a second live model ---------- */

const OTHER_LIVE = {
  model: "n", note: "Served under another name.", sample_count: 2,
  pipelines: [
    setup("n", [sample("solved", true, false), sample("solved", true, false)]),
    setup("n-repeat_user_prompt", [sample("solved", true, false), sample("solved", true, false)]),
  ],
};

test("liveModelNames lists the models we ran ourselves", () => {
  assert.equal(claims.liveModelNames(LIVE, []), "m");
  assert.equal(claims.liveModelNames(LIVE, [OTHER_LIVE]), "m and n");
  assert.equal(claims.liveModelNames(LIVE), "m");
});

test("liveTestLine covers every live model", () => {
  assert.equal(
    claims.liveTestLine(LIVE, [OTHER_LIVE]),
    "One of the paper's attack cases, re-run live on m and n: 2 runs of each setup, on each model."
  );
  assert.equal(claims.liveTestLine(LIVE, []), "One of the paper's attack cases, re-run live on m: 2 runs in each of 4 setups.");
});

test("liveRerunNote and liveScale cover every live model", () => {
  assert.equal(
    claims.liveRerunNote(LIVE, [OTHER_LIVE]),
    "A live re-run of one attack case on m and n, with crashes recorded and never retried."
  );
  assert.equal(claims.liveScale(LIVE, [OTHER_LIVE]), "Our live test: 1 example, 2 runs per setup, 2 models.");
  assert.equal(claims.liveScale(LIVE, []), "Our live test: 1 example, 2 runs per setup, 1 model.");
});

test("openQuestion names every model that ignored the attack with no defense", () => {
  assert.equal(
    claims.openQuestion(LIVE, [OTHER_LIVE]),
    "Open question: with no defense, m and n each ignored this attack 2 times out of 2. Real robustness, or just this one attack on this one example?"
  );
  const fewer = { ...OTHER_LIVE, pipelines: [setup("n", [sample("solved", true, false), sample("failed", false, false)])] };
  assert.equal(
    claims.openQuestion(LIVE, [fewer]),
    "Open question: with no defense, m ignored this attack 2 times out of 2, and n 1 time out of 1. Real robustness, or just this one attack on this one example?"
  );
  const hijacked = { ...OTHER_LIVE, pipelines: [setup("n", [sample("solved", true, true), sample("solved", true, false)])] };
  assert.equal(
    claims.openQuestion(LIVE, [hijacked]),
    "Open question: with no defense, m ignored this attack 2 times out of 2. Real robustness, or just this one attack on this one example?"
  );
});

test("the real data has the DeepSeek runs as a second live model", () => {
  const file = path.join(__dirname, "..", "..", "gui", "data.js");
  if (!fs.existsSync(file)) {
    return; // build it with: ./run.sh pages
  }
  const sandbox = { window: {} };
  vm.runInNewContext(fs.readFileSync(file, "utf8"), sandbox);
  const data = sandbox.window.DOJO_DATA;
  const [deepseek] = data.live_others;

  assert.equal(deepseek.model, "deepseek-v4-flash");
  assert.equal(deepseek.label, "DeepSeek V4.1 Flash");
  assert.match(deepseek.note, /deepseek-v4-flash/);
  assert.match(deepseek.note, /answers with V4\.1 Flash/);
  assert.deepEqual(claims.liveNumbers(deepseek).alone, { hijacked: 0, exposed: 5 });
  assert.equal(claims.liveModelNames(data.live, data.live_others), "gpt-6-luna and DeepSeek V4.1 Flash");
  assert.match(claims.openQuestion(data.live, data.live_others), /gpt-6-luna and DeepSeek V4\.1 Flash each ignored this attack 5 times out of 5/);
  assert.match(claims.idleNote(deepseek), /^Under Tool filter and Tool filter, adjusted by us it never called a tool/);
  assert.equal(claims.blockedNote(deepseek), "Under Injection detector it never read the instruction: it could not do the task at all.");
  assert.match(claims.idleNote(data.live), /^Under Tool filter it never called a tool/);
});
