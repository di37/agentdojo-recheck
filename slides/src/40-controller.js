/**
 * The talk, part 4 of 4: the controller: keyboard, clicker, scroll, swipe, steps, replays, notes, help
 * and the list of slides.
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
  const navigation = window.DojoNavigation;
  const data = window.DOJO_DATA;
  const BUILD_COMMAND = "uv run --project agentdojo python analysis/build_slides.py";
  const REQUIRED_KEYS = Object.freeze([
    "talk", "citation", "benchmark", "defenses", "paper_check", "tool_relations", "walkthroughs",
  ]);
  const NEXT_KEYS = new Set(["ArrowRight", "ArrowDown", "PageDown", " ", "Enter"]);
  const PREVIOUS_KEYS = new Set(["ArrowLeft", "ArrowUp", "PageUp", "Backspace"]);
  const PLAY_MS = 2200;
  const PERCENT = 100;
  const SPOKEN_LENGTH = 320;
  const INSTANT = "instant";

  function showProblem(message) {
    const box = document.getElementById("problem");
    box.textContent = message;
    box.hidden = false;
  }

  /* ---------- the deck controller ---------- */

  const {
    Autoplay, SlideList, bindGestures, countUp, drawPips, drawPlay, el, fillPresenter, prefersReducedMotion,
  } = window.DojoDeck || {};

  /** The deck: which slide is showing, how far it has been revealed, and everything that moves it. */
  class Deck {
    /**
     * @param {HTMLElement} host The element that holds the slides.
     * @param {ReadonlyArray<object>} definitions One definition per slide, from DojoDeck.buildSlides.
     */
    constructor(host, definitions) {
      this.host = host;
      this.definitions = definitions;
      this.autoplay = new Autoplay(PLAY_MS, () => this.playTick());
      this.sections = definitions.map((definition, index) => this.frame(definition, index));
      this.steps = definitions.map(() => 0);
      this.index = 0;
      this.notes = document.getElementById("notes");
      this.help = document.getElementById("help");
      this.list = new SlideList(
        document.getElementById("outline"), document.getElementById("outline-toggle"),
        navigation.outlineEntries(definitions), (index) => this.choose(index),
      );
    }

    /** Build the section of one slide: its label row, its title and its content. */
    frame(definition, index) {
      const label = definition.sourceLabel || logic.sourceLabel(definition.kind);
      const head = definition.kind || definition.kicker || definition.playable
        ? el("header", { class: "slide-head" }, [
            definition.kind ? el("span", { class: `source ${definition.kind}`, text: label }) : null,
            definition.kicker ? el("span", { class: "kicker", text: definition.kicker }) : null,
            definition.playable ? this.playButton(definition) : null,
          ])
        : null;
      return el("section", {
        class: `slide ${definition.className || ""}`, id: `slide-${index + 1}`, "data-index": index,
        "aria-label": `Slide ${index + 1} of ${this.definitions.length}: ${definition.title}`,
      }, [el("div", { class: "slide-content" }, [head, el(definition.heading || "h2", { text: definition.title }), ...definition.build()])]);
    }

    /** The play button of a replay: it runs the steps of the slide on a timer. */
    playButton(definition) {
      const button = el("button", { type: "button", class: "control primary play" });
      drawPlay(button, navigation.playLabel(false, 0, definition.steps));
      button.addEventListener("click", (event) => {
        this.togglePlay();
        if (event.detail > 0) {
          this.restoreFocus();
        }
      });
      return button;
    }

    /**
     * Put the slides on the page and open the one named in the address (#4 is slide 4).
     *
     * The page never scrolls by itself: every move goes through show(), so the
     * deck always knows which slide is on screen.
     */
    start() {
      this.host.replaceChildren(...this.sections);
      this.sections.forEach((section, index) => this.applySteps(index));
      this.bind();
      const wanted = Number(window.location.hash.replace("#", "")) - 1;
      const opensAt = Number.isInteger(wanted) && wanted >= 0 && wanted < this.sections.length ? wanted : 0;
      this.show(opensAt, { instant: true, complete: true });
    }

    /** Connect the keyboard, the buttons, the window size, the scroll wheel and swipes. */
    bind() {
      document.addEventListener("keydown", (event) => this.onKey(event));
      const control = (id, action) => document.getElementById(id).addEventListener("click", (event) => {
        action();
        if (event.detail > 0 && this.help.hidden) {
          this.restoreFocus();
        }
      });
      control("next", () => this.next());
      control("prev", () => this.previous());
      control("notes-toggle", () => this.toggleNotes());
      control("help-toggle", () => this.toggleHelp(true));
      control("help-close", () => this.toggleHelp(false));
      control("outline-toggle", () => this.toggleList(!this.list.isOpen));
      control("outline-close", () => this.toggleList(false));
      // A click on the slide behind the list closes the list.
      this.host.addEventListener("click", () => {
        if (this.list.isOpen) {
          this.toggleList(false);
        }
      });
      window.addEventListener("resize", () => this.sections[this.index].scrollIntoView({ behavior: INSTANT, block: "start" }));
      // The scroll wheel and a swipe do what the arrow keys do: one step, then the next slide.
      bindGestures(
        this.host,
        (action) => (action === "next" ? this.next() : this.previous()),
        () => !this.help.hidden || this.list.isOpen,
      );
    }

    /**
     * After a mouse click on a control, give the keyboard back to the slides (or
     * to the list of slides, if it is open), so the next Space or clicker press
     * advances instead of pressing that control again.
     */
    restoreFocus() {
      if (this.list.isOpen) {
        this.list.focus(this.index);
      } else {
        this.host.focus({ preventScroll: true });
      }
    }

    /** Whether the key press is Space or Enter on a button that can be pressed: the button handles it. */
    static pressesButton(event) {
      return event.target instanceof HTMLButtonElement && !event.target.disabled && (event.key === " " || event.key === "Enter");
    }

    /** A key was pressed: move the deck, or open or close one of its panes. */
    onKey(event) {
      if (event.metaKey || event.ctrlKey || event.altKey) {
        return;
      }
      if (!this.help.hidden) {
        this.onKeyInHelp(event);
        return;
      }
      if (this.list.isOpen) {
        this.onKeyInList(event);
        return;
      }
      const actions = {
        Home: () => this.show(0, { instant: true, complete: true }),
        End: () => this.show(this.sections.length - 1, { instant: true, complete: true }),
        s: () => this.toggleList(true),
        p: () => this.togglePlay(),
        n: () => this.toggleNotes(),
        f: () => this.fullScreen(),
        "?": () => this.toggleHelp(true),
      };
      const action = NEXT_KEYS.has(event.key) ? () => this.next()
        : PREVIOUS_KEYS.has(event.key) ? () => this.previous()
          : actions[event.key.length === 1 ? event.key.toLowerCase() : event.key];
      if (!action || Deck.pressesButton(event)) {
        return;
      }
      event.preventDefault();
      action();
    }

    /** While help is open: Escape or ? closes it, and nothing moves the slides behind it. */
    onKeyInHelp(event) {
      const closes = event.key === "Escape" || event.key === "?";
      const pressesClose = event.target.id === "help-close" && (event.key === " " || event.key === "Enter");
      if (closes) {
        this.toggleHelp(false);
      }
      if (!pressesClose && (closes || event.key === "Tab" || NEXT_KEYS.has(event.key) || PREVIOUS_KEYS.has(event.key))) {
        event.preventDefault();
      }
    }

    /**
     * While the list of slides is open: Escape or S closes it, the up and down
     * arrows move along it, and nothing moves the slides behind it.
     */
    onKeyInList(event) {
      const closes = event.key === "Escape" || event.key.toLowerCase() === "s";
      if (closes) {
        this.toggleList(false);
      }
      const moved = !closes && this.list.moveFocus(event.key);
      if (!Deck.pressesButton(event) && (closes || moved || NEXT_KEYS.has(event.key) || PREVIOUS_KEYS.has(event.key))) {
        event.preventDefault();
      }
    }

    /** Jump straight to the slide picked in the list. Picking the slide already showing only closes the list. */
    choose(index) {
      this.toggleList(false);
      if (index !== this.index) {
        this.show(index, { instant: true, complete: true });
      }
    }

    /** Whether the slide being shown still has a step to reveal. */
    hasMore() {
      return navigation.hasMore(this.steps[this.index], this.definitions[this.index].steps);
    }

    /** Reveal the next step of the slide, or go to the next slide when it has none left. */
    next() {
      this.autoplay.stop();
      if (this.hasMore()) {
        this.setStep(this.steps[this.index] + 1);
      } else if (this.index < this.sections.length - 1) {
        this.show(this.index + 1);
      }
    }

    /** Going back to an earlier slide shows it whole, as it was left. */
    previous() {
      this.autoplay.stop();
      if (this.steps[this.index] > 0) {
        this.setStep(this.steps[this.index] - 1);
      } else if (this.index > 0) {
        this.show(this.index - 1, { complete: true });
      }
    }

    /**
     * Go to a slide.
     *
     * @param {number} index The slide, counting from 0.
     * @param {{instant?: boolean, complete?: boolean}} [how] `instant` skips the scroll animation;
     *     `complete` shows every step of the slide at once, for a jump rather than a step forward.
     */
    show(index, { instant = false, complete = false } = {}) {
      this.autoplay.stop();
      if (complete) {
        this.steps = navigation.completed(this.steps, this.definitions, index);
        this.applySteps(index);
      }
      const behavior = instant || prefersReducedMotion() ? INSTANT : "smooth";
      this.sections[index].scrollIntoView({ behavior, block: "start" });
      this.activate(index);
    }

    /** Play or pause the replay on this slide. At the end, play starts it over. */
    togglePlay() {
      if (!this.definitions[this.index].playable) {
        return;
      }
      if (this.autoplay.running) {
        this.pause();
        return;
      }
      this.setStep(this.hasMore() ? this.steps[this.index] + 1 : 0);
      if (this.hasMore()) {
        this.autoplay.start();
      }
      this.updateChrome();
    }

    /** One beat of a replay that is playing: reveal a step, and stop after the last one. */
    playTick() {
      if (this.hasMore()) {
        this.setStep(this.steps[this.index] + 1);
      }
      if (!this.hasMore()) {
        this.pause();
      }
    }

    /** Stop a replay that is playing, for example when something opens over the deck. */
    pause() {
      if (this.autoplay.running) {
        this.autoplay.stop();
        this.updateBar();
      }
    }

    /** Make slide `index` the one being shown. Its entrance animations run the first time only. */
    activate(index) {
      const section = this.sections[index];
      const first = !section.classList.contains("is-active");
      this.index = index;
      section.classList.add("is-active");
      if (first) {
        section.querySelectorAll("[data-count]").forEach((node) => countUp(node));
        this.applySteps(index);
      }
      this.updateChrome();
    }

    /** Show the current slide up to `step`. */
    setStep(step) {
      this.steps = this.steps.map((value, index) => (index === this.index ? step : value));
      this.applySteps(this.index);
      this.updateChrome();
    }

    /** Show or hide each stepped piece of slide `index`, to match how far it has been revealed. */
    applySteps(index) {
      const section = this.sections[index];
      const step = this.steps[index];
      section.querySelectorAll("[data-step]").forEach((node) => node.classList.toggle("is-shown", Number(node.dataset.step) <= step));
      if (this.definitions[index].update) {
        this.definitions[index].update(section, step);
      }
    }

    /** The bottom bar: where we are, how many steps this slide has left, and what the play button does. */
    updateBar() {
      const definition = this.definitions[this.index];
      const total = this.sections.length;
      const step = this.steps[this.index];
      const atStart = this.index === 0 && step === 0;
      const atEnd = this.index === total - 1 && !this.hasMore();
      document.getElementById("counter").textContent = navigation.counterText(this.index, total);
      document.getElementById("progress-bar").style.width = `${((this.index + 1) / total) * PERCENT}%`;
      drawPips(document.getElementById("steps"), navigation.stepPips(step, definition.steps));
      document.getElementById("prev").toggleAttribute("disabled", atStart);
      document.getElementById("next").toggleAttribute("disabled", atEnd);
      document.getElementById("next").classList.toggle("has-more", this.hasMore());
      const play = this.sections[this.index].querySelector(".play");
      if (play) {
        drawPlay(play, navigation.playLabel(this.autoplay.running, step, definition.steps));
      }
      this.list.mark(this.index);
    }

    /** Bring everything around the slides up to date: the bar, the notes, what a screen reader hears, the address. */
    updateChrome() {
      const definition = this.definitions[this.index];
      const total = this.sections.length;
      this.updateBar();
      document.getElementById("notes-text").textContent = definition.notes || "";
      this.sections.forEach((section, index) => {
        section.toggleAttribute("inert", index !== this.index);
        section.setAttribute("aria-hidden", String(index !== this.index));
      });
      document.getElementById("live").textContent =
        `Slide ${this.index + 1} of ${total}: ${definition.title}. Step ${this.steps[this.index]} of ${definition.steps}. ${this.spoken()}`.trim();
      window.history.replaceState(null, "", `#${this.index + 1}`);
    }

    /** What just appeared on the slide, for a screen reader. */
    spoken() {
      const section = this.sections[this.index];
      const step = this.steps[this.index];
      const beat = section.querySelector(".beat.is-current");
      const revealed = step > 0 ? [...section.querySelectorAll(`[data-step="${step}"]`)] : [];
      const parts = beat ? [beat, ...section.querySelectorAll(".alert.is-shown, .outcome.is-shown")] : revealed;
      const words = (node) => [...node.childNodes].map((child) => child.textContent).join(" ");
      return logic.shorten(logic.squash(parts.map(words).join(" ")), SPOKEN_LENGTH);
    }

    toggleNotes() {
      this.notes.hidden = !this.notes.hidden;
      document.getElementById("notes-toggle").setAttribute("aria-pressed", String(!this.notes.hidden));
    }

    /** Open or close the help. Opening it pauses a replay and closes the list of slides. */
    toggleHelp(open) {
      if (open) {
        this.pause();
        this.list.close();
      }
      this.help.hidden = !open;
      (open ? document.getElementById("help-close") : this.host).focus({ preventScroll: true });
    }

    /** Open or close the list of slides. Opening it pauses a replay. */
    toggleList(open) {
      if (open) {
        this.pause();
        this.list.open(this.index);
        return;
      }
      this.list.close();
      this.host.focus({ preventScroll: true });
    }

    fullScreen() {
      const unavailable = () => showProblem("Full screen is not available in this window. Use your browser's own full-screen command instead.");
      try {
        const request = document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
        Promise.resolve(request).catch(unavailable);
      } catch (error) {
        unavailable();
      }
    }
  }

  function start() {
    if (!logic || !navigation || !data || !window.DojoClaims || !SlideList || !Autoplay || !window.DojoDeck.buildSlides) {
      showProblem(`The slides have no data. From the project's folder, run: ${BUILD_COMMAND}`);
      return;
    }
    const missing = REQUIRED_KEYS.filter((key) => !(key in data));
    if (missing.length > 0) {
      showProblem(`The slides' data is out of date (missing ${missing.join(", ")}). Rebuild with: ${BUILD_COMMAND}`);
      return;
    }
    try {
      fillPresenter(document.getElementById("presenter"), data.talk);
      new Deck(document.getElementById("deck"), window.DojoDeck.buildSlides()).start();
    } catch (error) {
      showProblem(`The slides could not be drawn: ${error.message}. Rebuilding may fix it: ${BUILD_COMMAND}`);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", start);
  } else {
    start();
  }
})();
