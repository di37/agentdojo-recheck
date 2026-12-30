/**
 * The talk, part 2b: the pieces the assignment asks for around the paper.
 *
 * The paper's full citation for the title slide, what came before the paper,
 * how its test works, and how it ties to the course.
 *
 * The parts share one object, window.DojoDeck. Each part adds to it by making
 * a new frozen object, never by changing the old one.
 *
 * Text is always written with textContent, never as HTML.
 */
(function () {
  "use strict";

  const claims = window.DojoClaims;
  const { el, keyPoint, reveal, staged, tile } = window.DojoDeck;

  // From the paper's Section 2, "Benchmarking agents and prompt injections".
  const EARLIER_TESTS = Object.freeze([
    Object.freeze({
      title: "Agent tests",
      text: "Checked whether an assistant can use tools, in one step or over many. No attacker was involved.",
    }),
    Object.freeze({
      title: "Tests with simulated tools",
      text: "A second AI model played the tools and gave the score. A hidden instruction can fool that model too.",
    }),
    Object.freeze({
      title: "Injection tests",
      text: "Tried hidden instructions on simple cases with no tools, or handed the model one poisoned result in a single step.",
    }),
  ]);

  /** The paper's full citation: title, authors, where it was published, and a link. */
  function citationBlock(citation) {
    return el("div", { class: "citation" }, [
      el("span", { class: "citation-label", text: "The paper" }),
      el("p", { class: "citation-title", text: citation.title }),
      el("p", { class: "citation-authors", text: claims.authorsLine(citation.authors) }),
      el("p", { class: "citation-venue", text: `${citation.venue} · ${citation.link}` }),
    ]);
  }

  function beforeSlide() {
    return {
      kind: "paper", kicker: "Before this paper", steps: 1,
      title: "Earlier tests left out either the attacker or the tools",
      notes: "One breath: earlier tests had tools but no attacker, or an attacker but no real tools. Then click for what this paper changed. This is the paper's own account of earlier work, from its Section 2; the simulated-tools test it names is ToolEmu, and the single-step one is InjecAgent.",
      build: () => [
        el("div", { class: "tiles" }, EARLIER_TESTS.map((test, index) => reveal(tile(test.title, test.text), index + 1))),
        staged(keyPoint("AgentDojo puts both together: the assistant chooses its own tools over many steps while the attack sits in the data, and code checks the outcome, not another model."), 1),
      ],
    };
  }

  function howItWorksSlide(benchmark) {
    return {
      kind: "paper", kicker: "How it works", steps: 1,
      title: "How AgentDojo tests an assistant",
      notes: "A classmate should be able to redraw this: world, tools, task plus attack slot, loop, then two checks. The two checks are what the paper calls utility and security. The paper runs 10 models through this loop; the replays and main results use GPT-4o's logs.",
      build: () => [
        el("div", { class: "flow" }, claims.testParts(benchmark).map((part, index) =>
          reveal(tile(part.title, part.text, part.untrusted ? "untrusted" : ""), index + 1)
        )),
        staged(keyPoint(claims.testChecks(benchmark)), 1),
      ],
    };
  }

  function courseSlide(live) {
    return {
      kind: "ours", kicker: "The course", steps: 1,
      title: "Where this fits in CS329Z",
      notes: "Name the three topics out loud: safety, evaluation, tool use. The safety lecture showed a defense that drove attacks on AgentDojo to zero and paid for it in usefulness; the PI detector on the chart slide shows the same trade.",
      build: () => [
        el("div", { class: "tiles" }, claims.courseLinks(live).map((link, index) => reveal(tile(link.title, link.text), index + 1))),
        staged(keyPoint("It supports the lecture's point that security costs usefulness. It also adds a warning: one headline number can hide a misprint and a range that is too narrow."), 1),
      ],
    };
  }

  window.DojoDeck = Object.freeze({ ...window.DojoDeck, beforeSlide, citationBlock, courseSlide, howItWorksSlide });
})();
