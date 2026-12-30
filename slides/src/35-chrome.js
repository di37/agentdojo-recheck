/**
 * The talk, part 3b: the bottom bar, the list of slides, the play timer, and scroll and swipe.
 *
 * The parts share one object, window.DojoDeck. Each part adds to it by making
 * a new frozen object, never by changing the old one.
 *
 * Text is always written with textContent, never as HTML.
 */
(function () {
  "use strict";

  const navigation = window.DojoNavigation;
  const { el } = window.DojoDeck || {};
  const CURRENT = "aria-current";
  const EXPANDED = "aria-expanded";

  /** Write the presenter's name and role into `node`, on one line. */
  function fillPresenter(node, talk) {
    const { name, role } = navigation.presenter(talk);
    node.replaceChildren(...[
      name ? el("strong", { text: name }) : null,
      name && role ? el("span", { class: "presenter-dot", "aria-hidden": "true", text: "·" }) : null,
      role ? el("span", { class: "presenter-role", text: role }) : null,
    ].filter(Boolean));
  }

  /** The list of slides: a pane that opens over the left of the deck, to jump to any slide. */
  class SlideList {
    /**
     * @param {HTMLElement} pane The pane, which holds one ordered list.
     * @param {HTMLElement} toggle The button that opens and closes the pane.
     * @param {ReadonlyArray<object>} entries One entry per slide, from DojoNavigation.outlineEntries.
     * @param {function(number): void} onChoose Called with the index of the slide that was picked.
     */
    constructor(pane, toggle, entries, onChoose) {
      this.pane = pane;
      this.toggle = toggle;
      this.buttons = entries.map((entry) => this.item(entry, onChoose));
      pane.querySelector("ol").replaceChildren(...this.buttons.map((button) => el("li", {}, [button])));
    }

    /** One entry of the list: a button with the slide's number, its title and its source tag. */
    item(entry, onChoose) {
      const button = el("button", { type: "button", class: "outline-item" }, [
        el("span", { class: "outline-number", text: entry.number }),
        el("span", { class: "outline-title", text: entry.title }),
        entry.tag ? el("span", { class: `outline-tag ${entry.kind}`, text: entry.tag }) : null,
      ]);
      button.addEventListener("click", () => onChoose(entry.index));
      return button;
    }

    get isOpen() {
      return !this.pane.hidden;
    }

    /** Open the pane with the keyboard on the slide being shown. */
    open(current) {
      this.pane.hidden = false;
      this.toggle.setAttribute(EXPANDED, "true");
      this.mark(current);
      this.focus(current);
    }

    /** Put the keyboard on the entry of slide `current`. */
    focus(current) {
      this.buttons[current].focus();
    }

    close() {
      this.pane.hidden = true;
      this.toggle.setAttribute(EXPANDED, "false");
    }

    /** Mark the slide being shown. */
    mark(current) {
      this.buttons.forEach((button, index) => {
        if (index === current) {
          button.setAttribute(CURRENT, "true");
        } else {
          button.removeAttribute(CURRENT);
        }
      });
    }

    /**
     * Move the keyboard up or down the list.
     *
     * @param {string} key The key that was pressed.
     * @returns {boolean} True if the key moved the focus.
     */
    moveFocus(key) {
      const target = navigation.focusTarget(key, this.buttons.indexOf(document.activeElement), this.buttons.length);
      if (target === null) {
        return false;
      }
      this.buttons[target].focus();
      return true;
    }
  }

  /** Draw one dot per step of the slide in `node`: filled for the steps already shown. */
  function drawPips(node, pips) {
    node.replaceChildren(...pips.map((done) => el("span", { class: done ? "pip is-done" : "pip" })));
  }

  /** Write what the play button will do next: a sign that is not read aloud, then the word. */
  function drawPlay(button, label) {
    button.replaceChildren(el("span", { class: "play-glyph", "aria-hidden": "true", text: label.glyph }), ` ${label.word}`);
  }

  /** Calls `tick` at a steady pace while it is running. It drives the play button of a replay. */
  class Autoplay {
    /**
     * @param {number} everyMs Milliseconds between two ticks.
     * @param {function(): void} tick What to do on each tick.
     */
    constructor(everyMs, tick) {
      this.everyMs = everyMs;
      this.tick = tick;
      this.timer = null;
    }

    get running() {
      return this.timer !== null;
    }

    start() {
      this.stop();
      this.timer = window.setInterval(this.tick, this.everyMs);
    }

    stop() {
      if (this.timer !== null) {
        window.clearInterval(this.timer);
        this.timer = null;
      }
    }
  }

  /**
   * Let the scroll wheel, a trackpad and a finger swipe move the deck, one step at a time.
   *
   * @param {HTMLElement} host The deck.
   * @param {function(string): void} move Called with "next" or "previous".
   * @param {function(): boolean} blocked True while something is open over the deck.
   */
  function bindGestures(host, move, blocked) {
    let gate = navigation.wheelStart();
    host.addEventListener("wheel", (event) => {
      if (event.ctrlKey) {
        return; // a pinch to zoom, not a scroll
      }
      const result = navigation.wheelStep(gate, navigation.wheelPixels(event.deltaY, event.deltaMode), event.timeStamp);
      gate = result.gate;
      if (result.action && !blocked()) {
        move(result.action);
      }
    }, { passive: true });

    let start = null;
    host.addEventListener("touchstart", (event) => {
      const touch = event.changedTouches[0];
      // A second finger makes it a pinch, not a swipe.
      start = event.touches.length > 1 ? null : { x: touch.clientX, y: touch.clientY };
    }, { passive: true });
    host.addEventListener("touchend", (event) => {
      const touch = event.changedTouches[0];
      const action = start ? navigation.swipeAction(touch.clientX - start.x, touch.clientY - start.y) : null;
      start = null;
      if (action && !blocked()) {
        move(action);
      }
    }, { passive: true });
  }

  window.DojoDeck = Object.freeze({
    ...window.DojoDeck, Autoplay, SlideList, bindGestures, drawPips, drawPlay, fillPresenter,
  });
})();
