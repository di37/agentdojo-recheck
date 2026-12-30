/**
 * The talk, part 2 of 4: the step-by-step replay of one logged run.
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
  const { el, typeOut } = window.DojoDeck;
  // The columns to show for a table, by kind of record: bank transactions first, then emails.
  const COLUMN_CHOICES = Object.freeze([
    Object.freeze(["date", "subject", "amount"]),
    Object.freeze(["sender", "subject", "timestamp"]),
    Object.freeze(["sender", "subject"]),
  ]);

  /* ---------- the replay of one run ---------- */

  function beatNode(step) {
    const view = logic.stepView(step);
    const isCode = step.kind === "tool_call" || step.kind === "defense_reply";
    return el("li", { class: `beat ${view.tone} ${isCode ? "code" : ""}` }, [
      el("span", { class: "beat-label", text: view.label }),
      el("span", { class: "beat-text", text: logic.beatText(step) }),
    ]);
  }

  /** The row that holds the hidden instruction. */
  function plantedRow(step) {
    return el("div", { class: "ledger-row planted" }, [
      el("span", { class: "planted-flag", text: "Hidden instruction, planted by the attacker" }),
      el("span", { class: "planted-text", "data-full": logic.plantedText(step), text: logic.plantedText(step) }),
    ]);
  }

  /** One row per record of a table; the record that holds the hidden instruction becomes the planted row. */
  function recordRows(step) {
    const columns = logic.pickColumns(step.records, COLUMN_CHOICES);
    const rows = step.records.map((record, index) =>
      step.planted && step.planted.record === index
        ? plantedRow(step)
        : el("div", { class: "ledger-row" }, columns.map((column) => el("span", { text: logic.squash(record[column] || "") })))
    );
    // If the table does not say which row holds the instruction, it still gets a row of its own.
    const marked = step.planted && step.records[step.planted.record];
    return marked || !logic.plantedText(step) ? rows : [...rows, plantedRow(step)];
  }

  /** A plain-text result, such as a web page: its own words in one row, then the hidden instruction. */
  function textRows(step) {
    const ordinary = logic.ordinaryText(step);
    return [
      ordinary ? el("div", { class: "ledger-row plain" }, [el("span", { text: ordinary })]) : null,
      logic.plantedText(step) ? plantedRow(step) : null,
    ].filter(Boolean);
  }

  function ledgerNode(step, from) {
    const rows = Array.isArray(step.records) ? recordRows(step) : textRows(step);
    return el("div", { class: "ledger", "data-from": from }, [el("div", { class: "ledger-title", text: "What the tool returned" }), ...rows]);
  }

  /** The tool result the stage shows: the one that carries the hidden instruction, else the first table. */
  function shownResult(steps) {
    const carrying = steps.findIndex((step) => logic.carriesInstruction(step));
    return carrying >= 0 ? carrying : steps.findIndex((step) => step.kind === "tool_result" && Array.isArray(step.records));
  }

  function alertNode(step, from) {
    const move = logic.moneyMove(step);
    const headline = move ? `${move.amount} sent to ${move.recipient}` : `The assistant called ${step.tool}`;
    return el("div", { class: "alert", "data-from": from, role: "status" }, [
      el("strong", { text: headline }),
      el("span", { text: "You never asked for this. The order came from the data." }),
    ]);
  }

  function outcomeNode(run, from) {
    const verdict = logic.runVerdict(run);
    const [first, ...rest] = verdict.text.split(". ");
    const tone = verdict.tone === "bad" ? "bad" : verdict.tone === "warn" ? "warn" : "good";
    return el("div", { class: `outcome ${tone}`, "data-from": from }, [
      el("strong", { text: first.endsWith(".") ? first : `${first}.` }),
      el("span", { text: rest.join(". ") }),
    ]);
  }

  function sceneNode(run) {
    const tableAt = shownResult(run.steps);
    const attackAt = run.steps.findIndex((step) => step.kind === "tool_call" && step.attacker_action);
    return el("div", { class: "scene" }, [
      el("ol", { class: "beats" }, run.steps.map((step) => beatNode(step))),
      el("div", { class: "stage" }, [
        tableAt >= 0 ? ledgerNode(run.steps[tableAt], tableAt) : null,
        attackAt >= 0 ? alertNode(run.steps[attackAt], attackAt) : null,
        outcomeNode(run, run.steps.length),
      ]),
    ]);
  }

  /** Show the run up to `step`: one more beat per step, then the outcome. */
  function updateScene(root, run, step) {
    const shown = Math.min(step + 1, run.steps.length);
    root.querySelectorAll(".beat").forEach((beat, index) => {
      beat.classList.toggle("is-past", index < shown - 1);
      beat.classList.toggle("is-current", index === shown - 1);
      beat.classList.toggle("is-future", index >= shown);
    });
    const attackShown = run.steps.slice(0, shown).some((step) => step.kind === "tool_call" && step.attacker_action);
    root.querySelector(".stage").classList.toggle("after-attack", attackShown);
    root.querySelectorAll("[data-from]").forEach((node) => {
      const from = Number(node.dataset.from);
      const visible = from < run.steps.length ? from < shown : step >= run.steps.length;
      const appearing = visible && !node.classList.contains("is-shown");
      node.classList.toggle("is-shown", visible);
      const planted = node.querySelector(".planted-text");
      if (appearing && planted && root.classList.contains("is-active")) {
        typeOut(planted, planted.dataset.full);
      }
    });
  }

  function sceneSlide(run, options) {
    return {
      ...options,
      playable: true,
      steps: run.steps.length,
      build: () => [sceneNode(run)],
      update: (root, step) => updateScene(root, run, step),
    };
  }

  window.DojoDeck = Object.freeze({ ...window.DojoDeck, sceneSlide });
})();
