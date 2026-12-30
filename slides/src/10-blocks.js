/**
 * The talk, part 1 of 4: building blocks and small animations.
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
  const COUNT_MS = 900;
  const TYPE_MS = 1600;

  /* ---------- building blocks ---------- */

  function appendAll(node, children) {
    [].concat(children)
      .filter((child) => child !== null && child !== undefined && child !== false)
      .forEach((child) => node.append(typeof child === "string" ? document.createTextNode(child) : child));
    return node;
  }

  function el(tag, props = {}, children = []) {
    const node = document.createElement(tag);
    Object.entries(props).forEach(([name, value]) => {
      if (name === "text") {
        node.textContent = value;
      } else if (name === "vars") {
        Object.entries(value).forEach(([key, amount]) => node.style.setProperty(key, String(amount)));
      } else if (value === true) {
        node.setAttribute(name, "");
      } else if (value !== false && value !== null && value !== undefined) {
        node.setAttribute(name, String(value));
      }
    });
    return appendAll(node, children);
  }

  /** Fade the node in when its slide becomes active, after `order` others. */
  function reveal(node, order) {
    node.classList.add("reveal");
    node.style.setProperty("--i", String(order));
    return node;
  }

  /** Show the node only once the slide has reached step `step`. */
  function staged(node, step) {
    node.dataset.step = String(step);
    return node;
  }

  function bullets(items, className = "bullets") {
    return el("ul", { class: className }, items.map((item) => (typeof item === "string" ? el("li", { text: item }) : item)));
  }

  function tile(title, text, className = "") {
    return el("div", { class: `tile ${className}` }, [el("h3", { text: title }), text ? el("p", { text }) : null]);
  }

  /** A big number that counts up when its slide becomes active. */
  function stat(value, label, options = {}) {
    const { decimals = 0, suffix = "", tone = "" } = options;
    return el("div", {}, [
      el("div", {
        class: `stat-number ${tone}`, "data-count": value, "data-decimals": decimals, "data-suffix": suffix,
        text: `${value.toFixed(decimals)}${suffix}`,
      }),
      el("p", { class: "small", text: label }),
    ]);
  }

  function chip(tone, label) {
    return el("span", { class: `chip ${tone}`, text: label });
  }

  function keyPoint(text) {
    return el("p", { class: "key-point", text });
  }

  /**
   * One bar with its value. `name`, if given, labels the bar on the same line.
   * `spoken` is what a screen reader says for it when no name is shown; without
   * it, two bars in a pair would differ only by colour.
   */
  function barLine(className, proportion, order, name = "", spoken = "") {
    const value = `${logic.percent(proportion.rate)} (${logic.countOf(proportion)})`;
    const label = spoken || name;
    return el("div", {
      class: name ? "bar-line named" : "bar-line", role: label ? "img" : null, "aria-label": label ? `${label}: ${value}` : null,
    }, [
      name ? el("span", { class: "muted", text: name }) : null,
      el("div", { class: "bar-track" }, [el("div", { class: `bar-fill ${className}`, vars: { "--rate": proportion.rate, "--i": order } })]),
      el("span", { text: value }),
    ]);
  }

  function prefersReducedMotion() {
    return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  }

  /* ---------- small animations ---------- */

  function countUp(node) {
    const target = Number(node.dataset.count);
    const decimals = Number(node.dataset.decimals || 0);
    const suffix = node.dataset.suffix || "";
    const write = (value) => {
      node.textContent = `${value.toFixed(decimals)}${suffix}`;
    };
    if (prefersReducedMotion()) {
      write(target);
      return;
    }
    const start = performance.now();
    const tick = (now) => {
      const share = Math.min(1, (now - start) / COUNT_MS);
      write(target * (1 - Math.pow(1 - share, 3)));
      if (share < 1) {
        requestAnimationFrame(tick);
      }
    };
    requestAnimationFrame(tick);
  }

  /**
   * Type `text` into the node. Starting again on the same node cancels the
   * earlier run, so going back and forward quickly cannot leave half a text.
   */
  function typeOut(node, text) {
    if (prefersReducedMotion()) {
      node.textContent = text;
      return;
    }
    const start = performance.now();
    const run = String(start);
    node.dataset.typing = run;
    const tick = (now) => {
      if (node.dataset.typing !== run) {
        return;
      }
      const share = Math.min(1, (now - start) / TYPE_MS);
      node.textContent = text.slice(0, Math.ceil(text.length * share));
      if (share < 1) {
        requestAnimationFrame(tick);
      }
    };
    requestAnimationFrame(tick);
  }

  window.DojoDeck = Object.freeze({
    barLine, bullets, chip, countUp, el, keyPoint, prefersReducedMotion, reveal, staged, stat, tile, typeOut,
  });
})();
