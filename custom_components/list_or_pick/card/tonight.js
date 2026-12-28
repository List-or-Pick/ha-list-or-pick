/**
 * The Tonight card for List or Pick.
 *
 * It has no dependencies and no build step. Everything it shows comes from Home
 * Assistant: the Tonight sensor says when something changed, and the get_picks
 * action returns the details. Text is always set as text, never as HTML.
 */

const DOMAIN = "list_or_pick";
const TYPE = "list-or-pick-tonight";
const REFRESH_MS = 5 * 60 * 1000;
const TICK_MS = 20 * 1000;
const CLOSES_IN = [
  ["00:30:00", "30 minutes"],
  ["01:00:00", "1 hour"],
  ["02:00:00", "2 hours"],
  ["04:00:00", "4 hours"],
  ["24:00:00", "1 day"],
];

/** Colors for options without a picture. The colors, their order and the hash match the List or Pick apps. */
const PALETTE = [
  ["#ff7e5f", "#feb47b"],
  ["#2c3e50", "#4ca1af"],
  ["#c31432", "#f45c43"],
  ["#f7971e", "#ffd200"],
  ["#614385", "#516395"],
  ["#b24592", "#f15f79"],
  ["#1a2980", "#26d0ce"],
  ["#42275a", "#734b6d"],
];

const STYLE = `
:host { display: block; height: 100%; }
* { box-sizing: border-box; }
ha-card {
  --lop-bg: #1a1a2e; --lop-tile: #2a2a4d; --lop-text: #f9f9f9; --lop-muted: #b9b9d0;
  --lop-accent: #ff6b6b; --lop-gold: #ffd166; --lop-on-accent: #1a1a2e; --lop-radius: 16px;
  --lop-title: Outfit, var(--ha-font-family-body, sans-serif);
  --lop-body: "DM Sans", var(--ha-font-family-body, sans-serif);
  position: relative; overflow: hidden; height: 100%; min-height: 160px; padding: 20px;
  display: flex; flex-direction: column; gap: 14px;
  background: var(--lop-bg); color: var(--lop-text); border: none; border-radius: 24px;
  font-family: var(--lop-body); font-size: 15px; line-height: 1.4;
}
ha-card.ha {
  --lop-bg: var(--ha-card-background, var(--card-background-color));
  --lop-tile: var(--secondary-background-color); --lop-text: var(--primary-text-color);
  --lop-muted: var(--secondary-text-color); --lop-accent: var(--primary-color);
  --lop-on-accent: var(--text-primary-color, #fff);
  --lop-title: var(--ha-font-family-body, inherit); --lop-body: var(--ha-font-family-body, inherit);
  --lop-radius: 12px; border-radius: var(--ha-card-border-radius, 12px);
}
h2 { margin: 0; font: 700 24px/1.2 var(--lop-title); overflow-wrap: anywhere; }
p { margin: 0; }
.muted { color: var(--lop-muted); }
/* On a narrow card the switcher goes above the title. Reversed wrapping makes flex-end the top. */
.head { display: flex; flex-wrap: wrap-reverse; align-items: flex-end; gap: 12px; }
.head > :first-child { flex: 1 1 180px; min-width: 0; }
button, input, select { font: inherit; color: inherit; }
button { cursor: pointer; border: none; background: none; min-height: 44px; }
button:disabled { cursor: default; }
:focus-visible { outline: 3px solid var(--lop-gold); outline-offset: 2px; }
.switcher { flex: none; display: flex; align-items: center; white-space: nowrap; margin: -8px -8px 0 auto; }
.step { width: 44px; font-size: 26px; border-radius: 50%; }
.options { display: grid; gap: 10px; }
.option {
  position: relative; overflow: hidden; display: flex; align-items: center; gap: 12px;
  width: 100%; min-height: 60px; padding: 10px 16px; text-align: left;
  background: var(--lop-tile); border-radius: var(--lop-radius); border: 2px solid transparent;
  font: 600 18px/1.25 var(--lop-title); overflow-wrap: anywhere;
}
.option span { flex: 1; min-width: 0; }
.option img { width: 44px; height: 44px; object-fit: cover; border-radius: 8px; }
.option.on { border-color: var(--lop-accent); }
.option small { font: 500 14px var(--lop-body); color: var(--lop-muted); white-space: nowrap; }
/* Side by side in the item's own colors, like the apps. The Home Assistant theme keeps plain rows. */
ha-card:not(.ha) .options {
  display: flex; gap: 2px; height: 220px; overflow: hidden; border-radius: var(--lop-radius);
}
ha-card:not(.ha) .option {
  flex: 1 1 0; flex-direction: column; justify-content: center; min-width: 0; padding: 12px 8px;
  border: none; border-radius: 0; color: #fff; text-align: center; text-shadow: 0 2px 4px rgb(0 0 0 / 35%);
}
ha-card:not(.ha) .option::before {
  content: ""; position: absolute; inset: 0; z-index: 1;
  background: linear-gradient(rgb(0 0 0 / 28%), transparent 50%, rgb(0 0 0 / 15%));
}
ha-card:not(.ha) .option:has(img)::before { background: linear-gradient(transparent 40%, rgb(0 0 0 / 75%)); }
ha-card:not(.ha) .option img { position: absolute; inset: 0; width: 100%; height: 100%; border-radius: 0; }
ha-card:not(.ha) .option span {
  position: relative; z-index: 1; flex: none; max-width: 100%; overflow: hidden;
  display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 4;
}
ha-card:not(.ha) .option:has(img) span { margin-top: auto; margin-bottom: 26px; -webkit-line-clamp: 3; }
ha-card:not(.ha) .option small {
  position: absolute; left: 8px; bottom: 10px; z-index: 1; padding: 2px 8px; border-radius: 999px;
  background: rgb(0 0 0 / 40%); color: #fff; font-size: 12px; text-shadow: none;
}
ha-card:not(.ha) .option:focus-visible { outline-offset: -5px; }
ha-card:not(.ha) .option.on::after {
  content: "✓"; position: absolute; top: 10px; right: 10px; z-index: 1; width: 26px; height: 26px;
  border-radius: 50%; background: #fff; color: #1a1a2e; font: 700 15px/26px sans-serif; text-shadow: none;
}
ha-card:not(.ha) .option.on::before { box-shadow: inset 0 0 0 4px #fff; }
ha-card:not(.ha) .option.won { flex-grow: 1.8; font-size: 24px; }
ha-card:not(.ha) .option.won::before {
  box-shadow: inset 0 0 0 3px var(--lop-gold), inset 0 0 26px rgb(255 209 102 / 60%);
}
.option.lost { filter: saturate(0.55) brightness(0.8); }
ha-card:not(.ha) .option.won small { left: 50%; transform: translateX(-50%); }
.ribbon {
  position: absolute; top: 14px; left: 50%; z-index: 1; transform: translateX(-50%); padding: 4px 12px;
  border-radius: 999px; background: linear-gradient(90deg, #f59e0b, #ffd166, #f59e0b); color: #1a1a2e;
  font: 700 11px/1.3 var(--lop-body); letter-spacing: 0.08em; text-shadow: none; text-transform: uppercase; white-space: nowrap;
}
.meta { display: flex; flex-wrap: wrap; column-gap: 12px; }
.owner { font-weight: 700; color: var(--lop-text); overflow-wrap: anywhere; }
.owner::before {
  content: ""; display: inline-block; width: 15px; height: 15px; margin-right: 5px; vertical-align: -2px; background: currentColor;
  mask: url('data:image/svg+xml,<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="M12 4a4 4 0 1 1 0 8 4 4 0 0 1 0-8m0 10c4.4 0 8 1.8 8 4v2H4v-2c0-2.2 3.6-4 8-4"/></svg>') center / contain no-repeat;
}
.people { display: flex; flex-wrap: wrap; gap: 6px; }
.person {
  display: flex; flex-direction: column; align-items: center; gap: 4px; padding: 6px;
  min-width: 64px; max-width: 84px; border-radius: 14px; font-size: 13px;
}
.person.on { background: var(--lop-tile); }
.person i {
  position: relative; display: grid; place-items: center; width: 48px; height: 48px;
  border-radius: 50%; background: var(--lop-tile) center / cover; font: 700 20px var(--lop-title);
  border: 3px solid var(--lop-muted);
}
.person.on i { border-color: var(--lop-accent); }
.person.voted i { border-color: var(--lop-gold); }
.person.voted i::after {
  content: "✓"; position: absolute; right: -6px; bottom: -6px; width: 20px; height: 20px;
  border-radius: 50%; background: var(--lop-gold); color: #1a1a2e; font: 700 13px/20px sans-serif;
  text-align: center;
}
.person b { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-weight: 500; }
.row { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; }
.main, .quiet { padding: 10px 20px; border-radius: 999px; font-weight: 700; }
.main { background: var(--lop-accent); color: var(--lop-on-accent); }
.quiet { background: var(--lop-tile); }
.main:disabled { opacity: 0.5; }
.qr { display: flex; align-items: center; gap: 12px; margin-top: auto; font-size: 14px; }
.qr img { width: 120px; height: 120px; border-radius: 8px; background: #fff; }
.error { color: var(--lop-text); border-left: 4px solid var(--lop-accent); padding-left: 10px; }
.winner {
  display: grid; place-items: center; gap: 6px; padding: 26px 16px; text-align: center;
  border-radius: var(--lop-radius); background: var(--lop-gold); color: #1a1a2e;
  box-shadow: 0 0 36px rgb(255 209 102 / 45%);
}
.winner strong { font: 700 34px/1.15 var(--lop-title); overflow-wrap: anywhere; }
form { display: grid; gap: 10px; }
label { display: grid; gap: 4px; font-size: 13px; color: var(--lop-muted); }
input, select {
  width: 100%; min-height: 44px; padding: 8px 12px; border-radius: 10px;
  border: 1px solid var(--lop-muted); background: var(--lop-tile); color: var(--lop-text); font-size: 16px;
}
.confetti { position: absolute; inset: 0; pointer-events: none; overflow: hidden; }
.confetti i {
  position: absolute; top: -12px; width: 9px; height: 14px; border-radius: 2px;
  animation: fall 2.2s ease-in forwards;
}
@keyframes fall { to { transform: translateY(620px) rotate(560deg); opacity: 0; } }
@media (prefers-reduced-motion: reduce) { .confetti { display: none; } }
`;

/** Create an element. Strings become text, so nothing from a pick can become HTML. */
const el = (tag, props = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (key in node) node[key] = value;
    else if (value !== undefined) node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
  return node;
};

/** Palette slot for a name: 64-bit FNV-1a over its UTF-8 bytes. */
const paletteIndex = (name) => {
  let hash = 0xcbf29ce484222325n;
  for (const byte of new TextEncoder().encode(name)) {
    hash = BigInt.asUintN(64, (hash ^ BigInt(byte)) * 0x100000001b3n);
  }
  return Number(hash % BigInt(PALETTE.length));
};

/** Background per option ID. An option whose color is taken gets the next free one. */
const gradients = (options) => {
  const used = new Set();
  return Object.fromEntries(
    options.map((option) => {
      let index = paletteIndex(option.name);
      while (used.has(index) && used.size < PALETTE.length) index = (index + 1) % PALETTE.length;
      used.add(index);
      return [option.id, `linear-gradient(135deg, ${PALETTE[index].join(", ")})`];
    }),
  );
};

const loadFonts = () => {
  if (loadFonts.done || !window.FontFace) return;
  loadFonts.done = true;
  for (const [name, file] of [["Outfit", "outfit"], ["DM Sans", "dm-sans"]]) {
    const url = new URL(`./${file}.woff2`, import.meta.url).href;
    document.fonts.add(new FontFace(name, `url("${url}")`, { weight: "100 900", display: "swap" }));
  }
};

// The server decides within a minute after the closing time
const closing = (pick) => pick.closes_at && new Date(pick.closes_at) - Date.now() < 15000;

const remaining = (closesAt) => {
  const minutes = Math.ceil((new Date(closesAt) - Date.now()) / 60000);
  if (minutes <= 0) return "Closing now";
  if (minutes < 60) return `Closes in ${minutes} min`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `Closes in ${hours} h${minutes % 60 ? ` ${minutes % 60} min` : ""}`;
  const days = Math.floor(hours / 24);
  return `Closes in ${days} day${days > 1 ? "s" : ""}`;
};

const isTheirs = (pick) => !!pick.my_role && pick.my_role !== "creator";

const howPicked = (pick) => {
  const votes = pick.options.map((option) => option.votes ?? 0).sort((a, b) => b - a);
  const score = pick.total_votes > 1 && pick.options.every((o) => o.votes !== null) ? `, ${votes.filter((v, i) => i < 2 || v).join("–")}` : "";
  switch (pick.picked_by) {
    case "majority":
      return `Picked by vote${score}`;
    case "lister":
      return `Decided by ${(isTheirs(pick) && pick.creator_name) || "the list's creator"}${score}`;
    default:
      return "Decided";
  }
};

/** Whose list this is, when someone else made it. This home can't close those. */
const owner = (pick) =>
  isTheirs(pick) ? (pick.creator_name ? `${pick.creator_name}'s list` : "Someone else's list") : null;

class ListOrPickTonight extends HTMLElement {
  #hass;
  #config = {};
  #sensor;
  #data;
  #pick;
  #chosen;
  #person;
  #option;
  #creating = false;
  #busy = false;
  #error = "";
  #celebrate = false;
  #request = 0;
  #timers = [];
  #root = this.attachShadow({ mode: "open" });

  static getStubConfig(hass) {
    const entity = Object.values(hass.entities ?? {}).find(
      (entry) => entry.platform === DOMAIN && entry.translation_key === "tonight",
    );
    return { entity: entity?.entity_id ?? "", theme: "brand" };
  }

  static getConfigForm() {
    return {
      schema: [
        { name: "entity", required: true, selector: { entity: { filter: { integration: DOMAIN, domain: "sensor" } } } },
        {
          name: "theme",
          selector: {
            select: {
              mode: "dropdown",
              options: [
                { value: "brand", label: "List or Pick" },
                { value: "ha", label: "Same as Home Assistant" },
              ],
            },
          },
        },
      ],
      computeLabel: (field) => ({ entity: "Tonight sensor", theme: "Colors" })[field.name],
    };
  }

  setConfig(config) {
    if (!config.entity) throw new Error("Choose the Tonight sensor of your List or Pick account");
    this.#config = { theme: "brand", ...config };
    this.#sensor = undefined;
    if (this.#config.theme === "brand") loadFonts();
    if (this.#hass) this.hass = this.#hass;
  }

  set hass(hass) {
    this.#hass = hass;
    const sensor = hass.states[this.#config.entity];
    if (sensor === this.#sensor && sensor) return;
    this.#sensor = sensor;
    if (!sensor || sensor.state === "unavailable") this.#render();
    else this.#load();
  }

  getCardSize() {
    return 6;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6, rows: "auto" };
  }

  connectedCallback() {
    this.#timers = [
      setInterval(() => this.#sensor && this.#load(), REFRESH_MS),
      setInterval(() => this.#tick(), TICK_MS),
    ];
  }

  disconnectedCallback() {
    this.#timers.forEach(clearInterval);
  }

  get #account() {
    const id = this.#sensor?.attributes.config_entry_id;
    return this.#data?.accounts.find((account) => account.config_entry_id === id);
  }

  async #load() {
    const request = ++this.#request;
    const { config_entry_id, list_id } = this.#sensor.attributes;
    if (!config_entry_id) return;
    try {
      const { response } = await this.#hass.callService(
        DOMAIN, "get_picks", { config_entry_id, include_qr: true }, undefined, false, true,
      );
      if (request !== this.#request) return;
      const before = this.#pick;
      // A pick someone switched to stays until it is decided, then the card moves on by itself
      if (before?.status === "completed") this.#chosen = undefined;
      this.#data = response;
      const shown = (id) => response.picks.find((pick) => pick.list_id === id);
      this.#pick = shown(this.#chosen) ?? shown(list_id);
      if (before?.list_id !== this.#pick?.list_id) {
        this.#person = this.#option = undefined;
        this.#error = "";
      }
      this.#celebrate =
        before?.list_id === this.#pick?.list_id && before?.status !== "completed" && !!this.#pick?.winner;
      if (this.#celebrate) this.#creating = false;
    } catch (err) {
      if (request !== this.#request) return;
      this.#error = err.message;
    }
    this.#render();
  }

  async #act(action, data) {
    this.#busy = true;
    this.#error = "";
    this.#render();
    try {
      const { config_entry_id } = this.#sensor.attributes;
      await this.#hass.callService(DOMAIN, action, { config_entry_id, ...data }, undefined, false);
      this.#person = this.#option = undefined;
      this.#creating = false;
      await this.#load();
    } catch (err) {
      this.#error = err.message.replace(/^Validation error: /, "");
    }
    this.#busy = false;
    this.#render();
  }

  #tick() {
    const node = this.#root.querySelector("[data-closes]");
    if (node) node.textContent = remaining(node.dataset.closes);
  }

  #render() {
    // Typing in the form must survive an update of the pick
    if (this.#creating && !this.#busy && !this.#error && this.#root.querySelector("form")) return;
    const focused = this.#root.activeElement?.dataset.key;
    const card = el("ha-card", { className: this.#config.theme === "ha" ? "ha" : "" }, this.#content());
    if (this.#celebrate) {
      card.append(this.#confetti());
      this.#celebrate = false;
    }
    const form = this.#creating && this.#root.querySelector("form");
    const values = form ? Object.fromEntries(new FormData(form)) : {};
    this.#root.replaceChildren(el("style", { textContent: STYLE }), card);
    for (const [name, value] of Object.entries(values)) {
      const field = card.querySelector(`[name="${name}"]`);
      if (field) field.value = value;
    }
    if (focused) card.querySelector(`[data-key="${CSS.escape(focused)}"]`)?.focus();
  }

  #content() {
    if (!this.#sensor) return [el("p", {}, `${this.#config.entity} was not found.`)];
    if (this.#sensor.state === "unavailable") {
      return [el("h2", {}, "List or Pick"), el("p", { className: "muted" }, "List or Pick can't be reached right now.")];
    }
    if (this.#creating) return this.#form();
    if (!this.#data) return [this.#problem()];
    if (!this.#pick) return this.#empty();
    if (this.#pick.status === "completed") return this.#decided();
    if (this.#pick.status === "tie_pending") return this.#tie();
    return this.#voting();
  }

  /** Switch between picks when several are open. */
  #switcher() {
    const closes = (pick) => (pick.closes_at ? Date.parse(pick.closes_at) : Infinity);
    const picks = this.#data.picks
      .filter(
        (pick) =>
          pick === this.#pick ||
          pick.status === "tie_pending" ||
          // Without a deadline, a pick that only someone else can decide may stay open for months
          (pick.status === "active" && (pick.closes_at || pick.can_vote || pick.mode === "group")),
      )
      .sort((a, b) => (closes(a) === closes(b) ? 0 : closes(a) - closes(b)));
    if (picks.length < 2) return null;
    const index = picks.indexOf(this.#pick);
    const step = (by, sign, label) =>
      el(
        "button",
        {
          className: "step",
          "data-key": `step${by}`,
          "aria-label": label,
          disabled: this.#busy,
          onclick: () => {
            this.#pick = picks[(index + by + picks.length) % picks.length];
            this.#chosen = this.#pick.list_id;
            this.#person = this.#option = undefined;
            this.#error = "";
            this.#render();
          },
        },
        sign,
      );
    return el(
      "div",
      { className: "switcher" },
      step(-1, "‹", "Previous pick"),
      el("span", { className: "muted" }, `${index + 1} of ${picks.length}`),
      step(1, "›", "Next pick"),
    );
  }

  #problem() {
    return this.#error && el("p", { className: "error", role: "alert" }, this.#error);
  }

  #votes(option) {
    return option.votes === null ? null : el("small", {}, `${option.votes} vote${option.votes === 1 ? "" : "s"}`);
  }

  get #branded() {
    return this.#config.theme !== "ha";
  }

  /** Give an option its own color, unless the card follows the Home Assistant theme. */
  #paint(node, option) {
    if (this.#branded) node.style.background = gradients(this.#pick.options)[option.id];
    return node;
  }

  #picture(option) {
    return (
      option.image_url && el("img", { src: option.image_url, alt: "", onerror: (event) => event.target.remove() })
    );
  }

  #optionButton(option, enabled) {
    const button = el(
      "button",
      {
        className: `option${this.#option === option.id ? " on" : ""}`,
        "data-key": `option-${option.id}`,
        "aria-pressed": String(this.#option === option.id),
        disabled: !enabled || this.#busy,
        onclick: () => {
          this.#option = option.id;
          this.#render();
        },
      },
      this.#picture(option),
      el("span", {}, option.name),
      this.#votes(option),
    );
    return this.#paint(button, option);
  }

  /** The options side by side, with the winner framed in the middle. */
  #podium() {
    const { options, winner } = this.#pick;
    const won = options.find((option) => option.name === winner);
    if (!won) return null;
    const others = options.filter((option) => option !== won);
    const order = others.length > 1 ? [others[0], won, ...others.slice(1)] : [won, ...others];
    return el(
      "div",
      { className: "options" },
      order.map((option) =>
        this.#paint(
          el(
            "div",
            { className: `option ${option === won ? "won" : "lost"}` },
            this.#picture(option),
            option === won && el("b", { className: "ribbon" }, "Winner"),
            el("span", {}, option.name),
            this.#votes(option),
          ),
          option,
        ),
      ),
    );
  }

  /** People who can use this dashboard. Without anyone set up, the account itself votes. */
  #voters() {
    const { household, can_vote, mode } = this.#pick;
    const voters = household.filter((voter) => voter.tablet_voting);
    if (can_vote && (!household.length || (mode === "single" && !household.some((voter) => voter.can_vote)))) {
      voters.push({ person: "", name: this.#account?.name ?? "You", can_vote: true, voted: false });
    }
    return voters;
  }

  #voting() {
    const pick = this.#pick;
    const voters = this.#voters();
    const able = voters.filter((voter) => voter.can_vote);
    const mine = able.find(
      (voter) => this.#hass.states[voter.person]?.attributes.user_id === this.#hass.user?.id,
    );
    const voter =
      able.find((candidate) => candidate.person === this.#person) ?? mine ?? (able.length === 1 ? able[0] : undefined);
    const option = voter && pick.options.find((candidate) => candidate.id === this.#option);
    const several = able.length > 1;
    return [
      el(
        "div",
        { className: "head" },
        el(
          "div",
          {},
          el("h2", {}, pick.title),
          this.#meta(),
        ),
        this.#switcher(),
      ),
      voters.length > 0 &&
        el("div", { className: "people", role: "group", "aria-label": "Who is voting?" }, voters.map((v) => this.#avatar(v, voter))),
      el("div", { className: "options" }, pick.options.map((o) => this.#optionButton(o, !!voter))),
      option
        ? el(
            "div",
            { className: "row" },
            el(
              "button",
              {
                className: "main",
                "data-key": "vote",
                disabled: this.#busy,
                onclick: () =>
                  this.#act("vote", { pick: pick.list_id, option: option.id, ...(voter.person && { voter: voter.person }) }),
              },
              `Vote ${option.name} as ${voter.name}`,
            ),
            el(
              "button",
              {
                className: "quiet",
                disabled: this.#busy,
                onclick: () => {
                  this.#option = undefined;
                  this.#render();
                },
              },
              "Not yet",
            ),
            el("span", { className: "muted" }, pick.mode === "single" ? "This decides the pick." : "Votes are final."),
          )
        : el(
            "p",
            { className: "muted" },
            voter
              ? `Tap a choice for ${voter.name}.`
              : several
                ? "Tap who you are, then your choice."
                : voters.length && voters.every((v) => v.voted)
                  ? closing(pick)
                    ? "Everyone here voted. Picking the winner."
                    : "Everyone here voted. Waiting for the rest."
                  : "Waiting for votes.",
            // It doesn't wait for people who only vote here, because its creator didn't invite them
            isTheirs(pick) &&
              pick.mode === "group" &&
              pick.close_when_all_voted &&
              able.length > 0 &&
              " This list can close early, so vote soon.",
          ),
      this.#problem(),
      // A personal code counts as the same vote as this card. The open one is only for homes
      // without voters, because whoever scans that can vote again.
      voter?.qr_image
        ? this.#qr(voter.qr_image, `Or scan to vote as ${voter.name} on your phone.`)
        : !pick.household.length && this.#qr(pick.qr_image, "Scan to vote on your phone."),
      !option && this.#newPick("quiet"),
    ];
  }

  /** Whose list it is, if not this account's, and when it closes. */
  #meta() {
    const pick = this.#pick;
    const whose = owner(pick);
    if (!whose && !pick.closes_at) return null;
    return el(
      "p",
      { className: "muted meta" },
      whose && el("span", { className: "owner" }, whose),
      pick.closes_at && el("span", { "data-closes": pick.closes_at }, remaining(pick.closes_at)),
    );
  }

  #avatar(voter, selected) {
    const picture = this.#hass.states[voter.person]?.attributes.entity_picture;
    const icon = el("i", { "aria-hidden": "true" }, picture ? "" : voter.name[0].toUpperCase());
    if (picture) icon.style.backgroundImage = `url(${JSON.stringify(this.#hass.hassUrl?.(picture) ?? picture)})`;
    const on = selected?.person === voter.person;
    return el(
      "button",
      {
        className: `person${on ? " on" : ""}${voter.voted ? " voted" : ""}`,
        "data-key": `person-${voter.person}`,
        "aria-pressed": String(on),
        "aria-label": `${voter.name}${voter.voted ? ", voted" : ""}`,
        disabled: !voter.can_vote || this.#busy,
        onclick: () => {
          this.#person = voter.person;
          this.#option = undefined;
          this.#render();
        },
      },
      icon,
      el("b", {}, voter.name),
    );
  }

  #tie() {
    const pick = this.#pick;
    const decides = pick.can_resolve_tie && this.#hass.user?.is_admin;
    const top = Math.max(...pick.options.map((option) => option.votes ?? 0));
    const tied = pick.options.filter((option) => option.votes === null || option.votes === top);
    const option = decides && tied.find((candidate) => candidate.id === this.#option);
    return [
      el(
        "div",
        { className: "head" },
        el("div", {}, el("h2", {}, "It's a tie!"), el("p", { className: "muted" }, pick.title)),
        this.#switcher(),
      ),
      el("div", { className: "options" }, tied.map((o) => this.#optionButton(o, decides))),
      option
        ? el(
            "div",
            { className: "row" },
            el(
              "button",
              {
                className: "main",
                "data-key": "vote",
                disabled: this.#busy,
                onclick: () => this.#act("close", { pick: pick.list_id, option: option.id }),
              },
              `Go with ${option.name}`,
            ),
          )
        : el(
            "p",
            { className: "muted" },
            decides
              ? "Tap the winner to break it."
              : `${(isTheirs(pick) && pick.creator_name) || "The list's creator"} breaks the tie.`,
          ),
      this.#problem(),
    ];
  }

  #decided() {
    const pick = this.#pick;
    const podium = this.#branded && this.#podium();
    if (podium) {
      return [
        el(
          "div",
          { className: "head" },
          el("div", {}, el("h2", {}, pick.title), el("p", { className: "muted" }, howPicked(pick))),
          this.#switcher(),
        ),
        podium,
        this.#newPick(),
        this.#problem(),
        this.#qr(this.#account?.start_qr_image, "Start your own pick"),
      ];
    }
    return [
      el("div", { className: "head" }, el("p", { className: "muted" }, pick.title), this.#switcher()),
      pick.winner
        ? el("div", { className: "winner" }, el("strong", {}, pick.winner), el("span", {}, howPicked(pick)))
        : el("h2", {}, "Closed without a winner"),
      this.#newPick(),
      this.#problem(),
      this.#qr(this.#account?.start_qr_image, "Start your own pick"),
    ];
  }

  #empty() {
    const account = this.#account;
    if (account?.lists_left === 0) {
      const date = account.resets_at && new Date(account.resets_at);
      const day = date?.toLocaleDateString(this.#hass.locale?.language, { month: "long", day: "numeric" });
      return [
        el("h2", {}, "That's all the lists this month"),
        el("p", { className: "muted" }, day ? `New ones unlock ${day}.` : ""),
        this.#qr(account.start_qr_image, "Or start one from your own free account."),
      ];
    }
    return [
      el("h2", {}, "Nothing to decide."),
      el("p", { className: "muted" }, "Suspicious."),
      this.#newPick(),
      this.#problem(),
    ];
  }

  #newPick(className = "main") {
    if (!this.#hass.user?.is_admin || this.#account?.lists_left === 0) return null;
    const button = el(
      "button",
      {
        className,
        "data-key": "new",
        onclick: () => {
          this.#creating = true;
          this.#error = "";
          this.#render();
        },
      },
      "New pick",
    );
    return el("div", { className: "row" }, button);
  }

  #form() {
    const field = (name, label, props = {}) =>
      el("label", {}, label, el("input", { name, "data-key": name, autocomplete: "off", ...props }));
    const left = this.#account?.lists_left;
    return [
      el("h2", {}, "New pick"),
      el(
        "form",
        {
          onsubmit: (event) => {
            event.preventDefault();
            const values = Object.fromEntries(new FormData(event.target));
            this.#chosen = undefined;
            this.#act("create_pick", {
              title: values.title,
              options: [values.a, values.b, values.c].filter((name) => name.trim()),
              closes_in: values.closes_in,
            });
          },
        },
        field("title", "What are you deciding?", { required: true, maxLength: 200, placeholder: "Dinner tonight?" }),
        field("a", "First option", { required: true }),
        field("b", "Second option", { required: true }),
        field("c", "Third option (optional)"),
        el(
          "label",
          {},
          "Voting stays open for",
          el(
            "select",
            { name: "closes_in", "data-key": "closes_in" },
            CLOSES_IN.map(([value, text]) => el("option", { value, selected: value === "02:00:00" }, text)),
          ),
        ),
        el(
          "div",
          { className: "row" },
          el("button", { className: "main", disabled: this.#busy }, "Start"),
          el(
            "button",
            {
              className: "quiet",
              type: "button",
              onclick: () => {
                this.#creating = false;
                this.#error = "";
                this.#render();
              },
            },
            "Cancel",
          ),
          left != null && el("span", { className: "muted" }, `${left} list${left === 1 ? "" : "s"} left this month`),
        ),
      ),
      this.#problem(),
    ];
  }

  #qr(image, text) {
    return image && el("div", { className: "qr" }, el("img", { src: image, alt: "QR code" }), el("span", {}, text));
  }

  #confetti() {
    const colors = ["#ff6b6b", "#ffd166", "#f9f9f9", "#00c896"];
    const box = el("div", { className: "confetti", "aria-hidden": "true" });
    for (let i = 0; i < 40; i++) {
      const piece = el("i");
      piece.style.cssText = `left:${Math.random() * 100}%;background:${colors[i % 4]};animation-delay:${Math.random() * 0.6}s`;
      box.append(piece);
    }
    setTimeout(() => box.remove(), 3500);
    return box;
  }
}

if (!customElements.get(TYPE)) {
  customElements.define(TYPE, ListOrPickTonight);
  window.customCards = window.customCards ?? [];
  window.customCards.push({
    type: TYPE,
    name: "List or Pick: Tonight",
    description: "Vote on tonight's pick and see who won.",
    preview: true,
    documentationURL: "https://github.com/List-or-Pick/ha-list-or-pick",
    getEntitySuggestion: (hass, entity) => {
      const entry = hass.entities?.[entity];
      return entry?.platform === DOMAIN && entry.translation_key === "tonight"
        ? { config: { type: `custom:${TYPE}`, entity } }
        : null;
    },
  });
}
