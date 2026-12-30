/**
 * Tests for slides/src/35-chrome.js: the play timer, and the scroll wheel and
 * swipe handling. The file is a browser script, so it runs here inside a small
 * stand-in for the browser's window. Run from the project's folder with:
 *     node --test slides/tests/chrome.test.js
 */
"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const navigation = require("../src/06-navigation.js");

/** Load 35-chrome.js with a stand-in window that records its timers. */
function loadChrome() {
  const timers = { started: [], stopped: [], next: 1 };
  const window = {
    DojoNavigation: navigation,
    DojoDeck: { el: () => ({}) },
    setInterval: (tick, everyMs) => {
      const id = timers.next;
      timers.next += 1;
      timers.started.push({ id, tick, everyMs });
      return id;
    },
    clearInterval: (id) => timers.stopped.push(id),
  };
  const file = path.join(__dirname, "..", "src", "35-chrome.js");
  vm.runInNewContext(fs.readFileSync(file, "utf8"), { window, document: { activeElement: null } });
  return { chrome: window.DojoDeck, timers };
}

/** A stand-in for the deck element: it keeps the listeners so a test can fire them. */
function fakeHost() {
  const listeners = {};
  return {
    addEventListener: (name, listener) => {
      listeners[name] = listener;
    },
    fire: (name, event) => listeners[name](event),
  };
}

const wheel = (deltaY, timeStamp, extra = {}) => ({ deltaY, deltaMode: 0, timeStamp, ctrlKey: false, ...extra });
const touch = (x, y, fingers = 1) => ({ changedTouches: [{ clientX: x, clientY: y }], touches: Array.from({ length: fingers }) });

test("the script adds its parts to DojoDeck without dropping the ones already there", () => {
  const { chrome } = loadChrome();
  assert.equal(typeof chrome.el, "function");
  ["Autoplay", "SlideList", "bindGestures", "drawPips", "drawPlay", "fillPresenter"].forEach((name) => {
    assert.equal(typeof chrome[name], "function", name);
  });
  assert.ok(Object.isFrozen(chrome));
});

test("Autoplay runs one timer at a time", () => {
  const { chrome, timers } = loadChrome();
  const autoplay = new chrome.Autoplay(2200, () => {});
  assert.equal(autoplay.running, false);
  autoplay.start();
  assert.equal(autoplay.running, true);
  autoplay.start();
  assert.deepEqual(timers.started.map((timer) => timer.everyMs), [2200, 2200]);
  assert.deepEqual(timers.stopped, [1], "starting again stops the first timer");
  autoplay.stop();
  assert.deepEqual(timers.stopped, [1, 2]);
  assert.equal(autoplay.running, false);
});

test("Autoplay calls its tick, and stopping twice does nothing more", () => {
  const { chrome, timers } = loadChrome();
  let ticks = 0;
  const autoplay = new chrome.Autoplay(100, () => {
    ticks += 1;
  });
  autoplay.start();
  timers.started[0].tick();
  timers.started[0].tick();
  assert.equal(ticks, 2);
  autoplay.stop();
  autoplay.stop();
  assert.deepEqual(timers.stopped, [1]);
});

test("one scroll of the wheel moves the deck once", () => {
  const { chrome } = loadChrome();
  const host = fakeHost();
  const moves = [];
  chrome.bindGestures(host, (action) => moves.push(action), () => false);
  host.fire("wheel", wheel(120, 1000));
  host.fire("wheel", wheel(60, 1016));
  host.fire("wheel", wheel(20, 1032));
  assert.deepEqual(moves, ["next"]);
  host.fire("wheel", wheel(-120, 1500));
  assert.deepEqual(moves, ["next", "previous"]);
});

test("a pinch to zoom, and a scroll while something is open over the deck, do not move it", () => {
  const { chrome } = loadChrome();
  const host = fakeHost();
  const moves = [];
  let open = true;
  chrome.bindGestures(host, (action) => moves.push(action), () => open);
  host.fire("wheel", wheel(120, 1000, { ctrlKey: true }));
  host.fire("wheel", wheel(120, 2000));
  assert.deepEqual(moves, []);
  open = false;
  host.fire("wheel", wheel(120, 3000));
  assert.deepEqual(moves, ["next"]);
});

test("a swipe moves the deck, a tap does not", () => {
  const { chrome } = loadChrome();
  const host = fakeHost();
  const moves = [];
  chrome.bindGestures(host, (action) => moves.push(action), () => false);
  host.fire("touchstart", touch(300, 200));
  host.fire("touchend", touch(200, 205));
  host.fire("touchstart", touch(300, 200));
  host.fire("touchend", touch(302, 201));
  host.fire("touchstart", touch(300, 200));
  host.fire("touchend", touch(305, 320));
  assert.deepEqual(moves, ["next", "previous"]);
});

test("a two-finger pinch is not a swipe", () => {
  const { chrome } = loadChrome();
  const host = fakeHost();
  const moves = [];
  chrome.bindGestures(host, (action) => moves.push(action), () => false);
  host.fire("touchstart", touch(300, 200));
  host.fire("touchstart", touch(100, 200, 2));
  host.fire("touchend", touch(20, 200));
  host.fire("touchend", touch(380, 200));
  assert.deepEqual(moves, []);
});

test("a touch that ends without having started is ignored", () => {
  const { chrome } = loadChrome();
  const host = fakeHost();
  const moves = [];
  chrome.bindGestures(host, (action) => moves.push(action), () => false);
  host.fire("touchend", touch(20, 200));
  assert.deepEqual(moves, []);
});
