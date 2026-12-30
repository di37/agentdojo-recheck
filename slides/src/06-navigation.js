/**
 * The talk, navigation: the words and choices behind the bottom bar and the
 * list of slides.
 *
 * These are kept apart from the drawing code, as pure functions, so that they
 * are covered by tests (slides/tests/navigation.test.js). Runs under Node for
 * tests and in the browser as window.DojoNavigation.
 */
(function (root, factory) {
  const api = factory();
  if (typeof module === "object" && module.exports) {
    module.exports = api;
  } else {
    root.DojoNavigation = api;
  }
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  const MIN_DIGITS = 2;
  const SEPARATOR = " · ";
  const KIND_TAGS = Object.freeze({ paper: "Paper", ours: "Ours", both: "Both" });
  const PLAY_LABELS = Object.freeze({
    play: Object.freeze({ glyph: "▶", word: "Play" }),
    pause: Object.freeze({ glyph: "❚❚", word: "Pause" }),
    again: Object.freeze({ glyph: "↺", word: "Play again" }),
  });
  const NEXT = "next";
  const PREVIOUS = "previous";
  const WHEEL_LINE_PX = 16;
  const WHEEL_PAGE_PX = 400;
  // One slow notch of a mouse wheel on a Mac reports about 4 pixels.
  const WHEEL_MIN_PX = 4;
  const WHEEL_QUIET_MS = 200;
  const WHEEL_STRONG_PX = 60;
  const WHEEL_REPEAT_MS = 700;
  const WHEEL_RISE = 2;
  const WHEEL_START = Object.freeze({
    acted: false, actedAt: Number.NEGATIVE_INFINITY, lastAt: Number.NEGATIVE_INFINITY, lastSize: 0, travelled: 0,
  });
  const SWIPE_PX = 60;

  /** A slide number as wide as the last one, and at least two digits: 4 of 17 is "04". */
  function padded(number, total) {
    return String(number).padStart(Math.max(MIN_DIGITS, String(total).length), "0");
  }

  /** The counter in the bottom bar. `index` counts from 0, so slide 4 of 17 is "04 / 17". */
  function counterText(index, total) {
    return `${padded(index + 1, total)} / ${padded(total, total)}`;
  }

  function trimmed(value) {
    return typeof value === "string" ? value.trim() : "";
  }

  /** The presenter's name and role, and the two on one line. A missing part is left out. */
  function presenter(talk) {
    const name = trimmed(talk && talk.presenter);
    const role = trimmed(talk && talk.role);
    return Object.freeze({ name, role, line: [name, role].filter(Boolean).join(SEPARATOR) });
  }

  function outlineEntry(definition, index, total) {
    const title = trimmed(definition && definition.title);
    const kind = (definition && definition.kind) || "";
    if (!title) {
      throw new Error(`Slide ${index + 1} has no title`);
    }
    if (kind && !Object.hasOwn(KIND_TAGS, kind)) {
      throw new Error(`Slide ${index + 1} has an unknown source: ${kind}`);
    }
    return Object.freeze({ index, number: padded(index + 1, total), title, kind, tag: kind ? KIND_TAGS[kind] : "" });
  }

  /** One entry per slide for the list of slides: its number, its title and a short source tag. */
  function outlineEntries(definitions) {
    if (!Array.isArray(definitions)) {
      throw new Error("The list of slides is missing");
    }
    return Object.freeze(definitions.map((definition, index) => outlineEntry(definition, index, definitions.length)));
  }

  /**
   * Which entry of the list gets the keyboard focus after a key press.
   *
   * @param {string} key The key that was pressed.
   * @param {number} current The entry that has the focus now, or -1 for none.
   * @param {number} count How many entries the list has.
   * @returns {?number} The entry to focus, or null if the key does not move the focus.
   */
  function focusTarget(key, current, count) {
    if (count < 1) {
      return null;
    }
    const last = count - 1;
    switch (key) {
      case "ArrowDown":
        return Math.min(current + 1, last);
      case "ArrowUp":
        return Math.max(current - 1, 0);
      case "Home":
        return 0;
      case "End":
        return last;
      default:
        return null;
    }
  }

  /** One dot per step of a slide: true for the steps already shown. */
  function stepPips(step, total) {
    return Object.freeze(Array.from({ length: total }, (unused, index) => index < step));
  }

  /** Whether the slide still has something to show. */
  function hasMore(step, total) {
    return step < total;
  }

  /** What the play button of a replay will do next: a sign and a word, kept apart so only the word is read aloud. */
  function playLabel(playing, step, total) {
    if (playing) {
      return PLAY_LABELS.pause;
    }
    return hasMore(step, total) ? PLAY_LABELS.play : PLAY_LABELS.again;
  }

  /** The steps of every slide, with slide `index` fully shown. Returns a new list. */
  function completed(steps, definitions, index) {
    return steps.map((step, position) => (position === index ? definitions[position].steps : step));
  }

  /** A scroll distance in pixels. Browsers report it in pixels (0), lines (1) or pages (2). */
  function wheelPixels(delta, mode) {
    return delta * (mode === 1 ? WHEEL_LINE_PX : mode === 2 ? WHEEL_PAGE_PX : 1);
  }

  /** The scroll gate before any scrolling has happened. */
  function wheelStart() {
    return WHEEL_START;
  }

  /**
   * Decide whether one movement of the scroll wheel or trackpad moves the deck.
   *
   * One scroll moves the deck once. A scroll ends after a short pause. While a
   * trackpad glides to a stop it keeps sending movements, and those are
   * ignored, unless one is a clear new push: strong, late enough after the
   * last move, and at least twice the size of the movement before it.
   *
   * @param {{acted: boolean, actedAt: number, lastAt: number, lastSize: number, travelled: number}} gate
   *     What is known about the scroll so far, from wheelStart or the last call.
   * @param {number} pixels How far this movement scrolls: down is positive.
   * @param {number} now When it happened, in milliseconds.
   * @returns {{action: ?string, gate: object}} `action` is "next", "previous" or null; `gate` is for the next call.
   */
  function wheelStep(gate, pixels, now) {
    const size = Math.abs(pixels);
    const resting = now - gate.lastAt >= WHEEL_QUIET_MS;
    const acted = gate.acted && !resting;
    const travelled = (resting ? 0 : gate.travelled) + pixels;
    const newPush = acted && now - gate.actedAt >= WHEEL_REPEAT_MS && size >= WHEEL_STRONG_PX && size >= gate.lastSize * WHEEL_RISE;
    const moves = newPush || (!acted && Math.abs(travelled) >= WHEEL_MIN_PX);
    const forward = (newPush ? pixels : travelled) > 0;
    return Object.freeze({
      action: moves ? (forward ? NEXT : PREVIOUS) : null,
      gate: Object.freeze({
        acted: acted || moves, actedAt: moves ? now : gate.actedAt, lastAt: now, lastSize: size, travelled: moves ? 0 : travelled,
      }),
    });
  }

  /** Where a finger swipe moves the deck: left or up is next, right or down is back. */
  function swipeAction(movedX, movedY) {
    const moved = Math.abs(movedX) >= Math.abs(movedY) ? movedX : movedY;
    if (Math.abs(moved) < SWIPE_PX) {
      return null;
    }
    return moved < 0 ? NEXT : PREVIOUS;
  }

  return Object.freeze({
    completed, counterText, focusTarget, hasMore, outlineEntries, padded, playLabel, presenter, stepPips, swipeAction,
    wheelPixels, wheelStart, wheelStep,
  });
});
