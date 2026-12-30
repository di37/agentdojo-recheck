/**
 * Tests for slides/src/06-navigation.js: the words and choices behind the
 * bottom bar and the list of slides. Run from the project's folder with:
 *     node --test slides/tests/navigation.test.js
 */
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const navigation = require("../src/06-navigation.js");

const SLIDES = [
  { title: "Can it be tricked?" },
  { title: "The problem", kind: "paper" },
  { title: "What we found", kind: "ours" },
  { title: "Takeaways", kind: "both" },
];

test("padded gives a slide number at least two digits, as wide as the last one", () => {
  assert.equal(navigation.padded(4, 17), "04");
  assert.equal(navigation.padded(17, 17), "17");
  assert.equal(navigation.padded(4, 120), "004");
});

test("counterText says which slide this is, out of how many", () => {
  assert.equal(navigation.counterText(3, 17), "04 / 17");
  assert.equal(navigation.counterText(0, 5), "01 / 05");
  assert.equal(navigation.counterText(99, 120), "100 / 120");
});

test("presenter puts the name and the role on one line", () => {
  assert.deepEqual(
    navigation.presenter({ presenter: " Isham Rashik ", role: "AI Engineer" }),
    { name: "Isham Rashik", role: "AI Engineer", line: "Isham Rashik · AI Engineer" }
  );
});

test("presenter leaves out a part that is missing, with no stray dot", () => {
  assert.equal(navigation.presenter({ presenter: "Isham Rashik", role: "  " }).line, "Isham Rashik");
  assert.equal(navigation.presenter({ presenter: "Isham Rashik" }).line, "Isham Rashik");
  assert.equal(navigation.presenter({ role: "AI Engineer" }).line, "AI Engineer");
  assert.deepEqual(navigation.presenter({ presenter: 7, role: null }), { name: "", role: "", line: "" });
  assert.deepEqual(navigation.presenter(undefined), { name: "", role: "", line: "" });
});

test("outlineEntries lists every slide with its number, title and a short source tag", () => {
  assert.deepEqual(navigation.outlineEntries(SLIDES), [
    { index: 0, number: "01", title: "Can it be tricked?", kind: "", tag: "" },
    { index: 1, number: "02", title: "The problem", kind: "paper", tag: "Paper" },
    { index: 2, number: "03", title: "What we found", kind: "ours", tag: "Ours" },
    { index: 3, number: "04", title: "Takeaways", kind: "both", tag: "Both" },
  ]);
});

test("outlineEntries refuses a slide with no title or an unknown source", () => {
  assert.throws(() => navigation.outlineEntries([{ title: "Fine" }, { title: "" }]), /Slide 2 has no title/);
  assert.throws(() => navigation.outlineEntries([{ title: "Fine", kind: "rumour" }]), /Slide 1 has an unknown source: rumour/);
  assert.throws(() => navigation.outlineEntries("slides"), /list of slides/);
});

test("outlineEntries does not change the slides and returns a list that cannot be changed", () => {
  const before = JSON.stringify(SLIDES);
  const entries = navigation.outlineEntries(SLIDES);
  assert.equal(JSON.stringify(SLIDES), before);
  assert.ok(Object.isFrozen(entries));
  assert.ok(entries.every((entry) => Object.isFrozen(entry)));
  assert.ok(Object.isFrozen(navigation.presenter({ presenter: "A", role: "B" })));
});

test("focusTarget moves up and down the list and stops at both ends", () => {
  assert.equal(navigation.focusTarget("ArrowDown", 0, 3), 1);
  assert.equal(navigation.focusTarget("ArrowDown", 2, 3), 2);
  assert.equal(navigation.focusTarget("ArrowUp", 2, 3), 1);
  assert.equal(navigation.focusTarget("ArrowUp", 0, 3), 0);
  assert.equal(navigation.focusTarget("Home", 2, 3), 0);
  assert.equal(navigation.focusTarget("End", 0, 3), 2);
});

test("focusTarget ignores other keys and an empty list", () => {
  assert.equal(navigation.focusTarget("ArrowRight", 1, 3), null);
  assert.equal(navigation.focusTarget("a", 1, 3), null);
  assert.equal(navigation.focusTarget("ArrowDown", 0, 0), null);
});

test("focusTarget starts from the first slide when nothing in the list has the focus", () => {
  assert.equal(navigation.focusTarget("ArrowDown", -1, 3), 0);
  assert.equal(navigation.focusTarget("ArrowUp", -1, 3), 0);
});

test("in a browser the helpers are published as window.DojoNavigation", () => {
  const file = path.join(__dirname, "..", "src", "06-navigation.js");
  const sandbox = { self: {} };
  vm.runInNewContext(fs.readFileSync(file, "utf8"), sandbox);
  assert.equal(sandbox.self.DojoNavigation.counterText(3, 17), "04 / 17");
});

/* ---------- steps, play, scrolling and swiping ---------- */

test("stepPips gives one dot per step, filled for the steps already shown", () => {
  assert.deepEqual(navigation.stepPips(2, 5), [true, true, false, false, false]);
  assert.deepEqual(navigation.stepPips(0, 2), [false, false]);
  assert.deepEqual(navigation.stepPips(3, 3), [true, true, true]);
  assert.deepEqual(navigation.stepPips(0, 0), []);
  assert.ok(Object.isFrozen(navigation.stepPips(1, 2)));
});

test("hasMore says whether the slide still has something to show", () => {
  assert.equal(navigation.hasMore(0, 3), true);
  assert.equal(navigation.hasMore(3, 3), false);
  assert.equal(navigation.hasMore(0, 0), false);
});

test("playLabel names what the play button will do next, with a sign kept apart from the word", () => {
  assert.deepEqual(navigation.playLabel(false, 0, 9), { glyph: "▶", word: "Play" });
  assert.deepEqual(navigation.playLabel(false, 4, 9), { glyph: "▶", word: "Play" });
  assert.deepEqual(navigation.playLabel(true, 4, 9), { glyph: "❚❚", word: "Pause" });
  assert.deepEqual(navigation.playLabel(false, 9, 9), { glyph: "↺", word: "Play again" });
  assert.deepEqual(navigation.playLabel(false, 0, 0), { glyph: "↺", word: "Play again" }, "a slide with no steps has nothing left to play");
  assert.ok(Object.isFrozen(navigation.playLabel(false, 0, 9)));
});

test("wheelPixels turns a scroll in lines or pages into pixels", () => {
  assert.equal(navigation.wheelPixels(120, 0), 120);
  assert.equal(navigation.wheelPixels(3, 1), 48);
  assert.equal(navigation.wheelPixels(-1, 2), -400);
});

/** Feed scroll movements, as [pixels, time in ms], through the gate. Returns the moves it allowed. */
const scroll = (events) => events.reduce((run, [pixels, now]) => {
  const result = navigation.wheelStep(run.gate, pixels, now);
  return { gate: result.gate, moves: result.action ? [...run.moves, result.action] : run.moves };
}, { gate: navigation.wheelStart(), moves: [] }).moves;

test("wheelStep moves the deck once per scroll: down is next, up is back", () => {
  assert.deepEqual(scroll([[100, 1000]]), ["next"]);
  assert.deepEqual(scroll([[-100, 1000]]), ["previous"]);
  assert.deepEqual(scroll([[120, 1000], [40, 1016], [8, 1032]]), ["next"]);
});

test("wheelStep lets one slow notch of a mouse wheel through, and adds up small movements", () => {
  assert.deepEqual(scroll([[4, 1000]]), ["next"], "a slow notch on a Mac reports about 4 pixels");
  assert.deepEqual(scroll([[3, 1000]]), [], "below the smallest scroll that counts");
  assert.deepEqual(scroll([[1, 1000], [1, 1016], [2, 1032]]), ["next"], "small movements of one scroll add up");
  assert.deepEqual(scroll([[1, 1000], [-1, 1016]]), []);
  assert.deepEqual(scroll([[0, 1000]]), []);
});

test("wheelStep treats a scroll in lines like one in pixels", () => {
  assert.deepEqual(scroll([[navigation.wheelPixels(3, 1), 1000]]), ["next"]);
  assert.deepEqual(scroll([[navigation.wheelPixels(-3, 1), 1000]]), ["previous"]);
});

test("wheelStep starts a new scroll after a pause", () => {
  assert.deepEqual(scroll([[100, 1000], [100, 1199]]), ["next"], "199 ms later is still the same scroll");
  assert.deepEqual(scroll([[100, 1000], [100, 1200]]), ["next", "next"], "200 ms of quiet ends the scroll");
  assert.deepEqual(scroll([[100, 1000], [-100, 1300]]), ["next", "previous"]);
});

test("wheelStep moves once for a hard trackpad fling, however long it glides", () => {
  const ramp = [[2, 0], [8, 16], [30, 32], [80, 48], [140, 64], [400, 80]];
  const glide = Array.from({ length: 220 }, (unused, index) => [Math.round(400 * 0.985 ** (index + 1)), 96 + index * 16]);
  assert.ok(glide.some(([pixels, now]) => now >= 800 && pixels >= 60), "the glide is still strong after 700 ms");
  assert.deepEqual(scroll([...ramp, ...glide]), ["next"]);
});

test("wheelStep lets a new push through while the last scroll is still gliding", () => {
  const glide = Array.from({ length: 60 }, (unused, index) => [Math.max(20 - index, 3), 16 + index * 16]);
  assert.deepEqual(scroll([[150, 0], ...glide, [150, 990]]), ["next", "next"]);
  assert.deepEqual(scroll([[150, 0], ...glide, [-150, 990]]), ["next", "previous"]);
});

test("wheelStep needs a new push to be strong, late enough and clearly bigger than the glide", () => {
  const steady = (size, until) => Array.from({ length: until / 100 }, (unused, index) => [size, 100 + index * 100]);
  assert.deepEqual(scroll([[100, 0], ...steady(100, 2000)]), ["next"], "a steady stream is one scroll");
  assert.deepEqual(scroll([[100, 0], [10, 150], [10, 300], [59, 450], [59, 600], [59, 700]]), ["next"], "59 pixels is not a strong push");
  assert.deepEqual(scroll([[100, 0], [10, 150], [10, 300], [10, 450], [10, 600], [60, 699]]), ["next"], "699 ms is too soon");
  assert.deepEqual(scroll([[100, 0], [10, 150], [10, 300], [10, 450], [10, 600], [60, 700]]), ["next", "next"]);
  assert.deepEqual(scroll([[100, 0], [40, 150], [40, 300], [40, 450], [40, 600], [79, 700]]), ["next"], "not twice the glide");
});

test("wheelStep returns a new gate and does not change the old one", () => {
  const gate = navigation.wheelStart();
  const before = JSON.stringify(gate);
  const result = navigation.wheelStep(gate, 100, 1000);
  assert.equal(JSON.stringify(gate), before);
  assert.notEqual(result.gate, gate);
  assert.ok(Object.isFrozen(result.gate));
});

test("swipeAction follows the longer direction of the swipe", () => {
  assert.equal(navigation.swipeAction(-80, 10), "next");
  assert.equal(navigation.swipeAction(80, 10), "previous");
  assert.equal(navigation.swipeAction(5, -90), "next");
  assert.equal(navigation.swipeAction(5, 90), "previous");
});

test("swipeAction ignores a tap or a short drag", () => {
  assert.equal(navigation.swipeAction(0, 0), null);
  assert.equal(navigation.swipeAction(30, -40), null);
});

test("completed marks one slide as fully shown and leaves the others alone", () => {
  const steps = [0, 2, 0];
  const definitions = [{ steps: 0 }, { steps: 5 }, { steps: 3 }];
  assert.deepEqual(navigation.completed(steps, definitions, 2), [0, 2, 3]);
  assert.deepEqual(steps, [0, 2, 0], "the old list is not changed");
});

/* ---------- edges the code review asked for ---------- */

test("swipeAction counts a swipe of exactly the smallest length, and a diagonal as sideways", () => {
  assert.equal(navigation.swipeAction(-60, 0), "next");
  assert.equal(navigation.swipeAction(-59, 0), null);
  assert.equal(navigation.swipeAction(-70, 70), "next");
  assert.equal(navigation.swipeAction(70, -70), "previous");
});

test("completed leaves the list as it is for a slide that does not exist", () => {
  assert.deepEqual(navigation.completed([0, 1], [{ steps: 2 }, { steps: 3 }], 5), [0, 1]);
  assert.deepEqual(navigation.completed([0, 1], [{ steps: 2 }, { steps: 3 }], -1), [0, 1]);
});

test("outlineEntries copes with no slides and refuses an empty slide", () => {
  assert.deepEqual(navigation.outlineEntries([]), []);
  assert.throws(() => navigation.outlineEntries([null]), /Slide 1 has no title/);
  assert.throws(() => navigation.outlineEntries([{ title: "   " }]), /Slide 1 has no title/);
});

test("focusTarget stays on the only entry of a one-slide list", () => {
  assert.equal(navigation.focusTarget("ArrowDown", 0, 1), 0);
  assert.equal(navigation.focusTarget("ArrowUp", 0, 1), 0);
  assert.equal(navigation.focusTarget("End", 0, 1), 0);
});
