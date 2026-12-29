const INCLUDE_LABELS = {
  all: "Every game",
  national: "National TV games",
  ranked: "Ranked teams or seeded players",
  ranked_matchup: "Two ranked teams or two seeds",
  favourites: "Only my teams",
};

const store = {
  get(key, fallback) {
    try {
      return JSON.parse(localStorage.getItem(key)) ?? fallback;
    } catch {
      return fallback;
    }
  },
  set(key, value) {
    localStorage.setItem(key, JSON.stringify(value));
  },
};

const state = {
  days: store.get("days", 7),
  demo: store.get("demo", false),
  hidden: new Set(store.get("hidden", [])),
  picks: store.get("picks", {}),
  plan: null,
  leagues: [],
  openEditor: null,
  planRequest: 0,
};

const $ = (id) => document.getElementById(id);

const THEME_ICONS = {
  moon: '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>',
  sun: '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>',
};

const CHEVRON = '<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M6 9l6 6 6-6"/></svg>';

function icon(markup) {
  const span = document.createElement("span");
  span.className = "ico";
  span.innerHTML = markup;
  return span;
}

const systemDark = () => window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
const resolvedDark = () => {
  const choice = store.get("theme", null);
  return choice ? choice === "dark" : systemDark();
};

function paintThemeButton() {
  const dark = resolvedDark();
  const button = $("theme-toggle");
  button.innerHTML = dark ? THEME_ICONS.sun : THEME_ICONS.moon;
  button.setAttribute("aria-pressed", String(dark));
  button.title = dark ? "Switch to light mode" : "Switch to dark mode";
}

function setupTheme() {
  const stored = store.get("theme", null);
  if (stored) document.documentElement.dataset.theme = stored;
  paintThemeButton();
  $("theme-toggle").addEventListener("click", () => {
    const next = resolvedDark() ? "light" : "dark";
    store.set("theme", next);
    document.documentElement.dataset.theme = next;
    paintThemeButton();
  });
  if (window.matchMedia) {
    window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
      if (!store.get("theme", null)) paintThemeButton();
    });
  }
}

function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(props)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  for (const child of children.flat()) {
    if (child == null || child === false) continue;
    node.append(child instanceof Node ? child : document.createTextNode(child));
  }
  return node;
}

async function api(path, options = {}) {
  const init = { ...options, headers: { "Content-Type": "application/json" } };
  if (init.body !== undefined) init.body = JSON.stringify(init.body);
  const response = await fetch(path, init);
  if (response.status === 204) return null;
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    const message = Array.isArray(detail) ? detail.map((d) => d.msg).join("; ") : detail;
    throw new Error(message || `${response.status} ${response.statusText}`);
  }
  return data;
}

function setStatus(text, isError = false) {
  const status = $("status");
  status.textContent = text;
  status.classList.toggle("error", isError);
}

function renderCalendarNote(plan) {
  const note = $("calendar-note");
  const cal = plan.calendar || {};
  if (!cal.is_sample) {
    note.className = "calendar-note";
    note.textContent = cal.label ? `Reading your calendar: ${cal.label}` : "";
    return;
  }
  note.className = "calendar-note sample";
  const why = state.demo
    ? "The “Use the sample calendar” box is ticked — untick it to read the calendar in your config.toml."
    : "Your config.toml still points at the sample file. Set up your own calendar (an exported .ics or iCloud), as the README explains, then click Refresh.";
  note.replaceChildren(
    el("strong", {}, "This is example data, not your calendar. "),
    el("span", {}, `Any “clash” is one of the sample week’s events. ${why}`)
  );
}

function setSearchMessage(text, isError = false) {
  const message = $("search-message");
  message.textContent = text;
  message.classList.toggle("error", isError);
}

function planQuery() {
  return new URLSearchParams({ days: state.days, demo: state.demo }).toString();
}

function groupBy(items, keyOf) {
  const groups = new Map();
  for (const item of items) {
    const key = keyOf(item);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(item);
  }
  return groups;
}

async function loadPlan() {
  const request = ++state.planRequest;
  $("plan").classList.add("loading");
  $("refresh").classList.add("spin");
  setStatus("Checking your calendar and ESPN…");
  try {
    const plan = await api(`/api/plan?${planQuery()}`);
    if (request !== state.planRequest) return;
    state.plan = plan;
    renderPlan();
  } catch (error) {
    if (request === state.planRequest) setStatus(error.message, true);
  } finally {
    if (request === state.planRequest) {
      $("plan").classList.remove("loading");
      $("refresh").classList.remove("spin");
    }
  }
}

function renderPlan() {
  const plan = state.plan;
  if (!plan) return;
  renderFilters(plan.verdicts);
  renderCalendarNote(plan);
  renderPickControls();
  setStatus(
    `${plan.calendar_events} calendar events · ${plan.games.filter(pickable).length} games · ` +
      `updated ${plan.generated_label} (${plan.timezone})`
  );
  $("warnings").replaceChildren(...plan.warnings.map((text) => el("li", {}, text)));

  const container = $("plan");
  const shown = plan.games.filter((game) => !state.hidden.has(game.verdict));
  if (!plan.games.length) {
    container.replaceChildren(
      el("p", { class: "empty" }, `No games in the next ${state.days} days. Switch on more sports on the left.`)
    );
    return;
  }
  if (!shown.length) {
    container.replaceChildren(el("p", { class: "empty" }, "Every game is hidden. Turn a filter back on above."));
    return;
  }
  const days = groupBy(shown, (game) => game.day);
  container.replaceChildren(
    ...[...days.values()].map((games) =>
      el("section", { class: "day" }, el("h3", {}, games[0].day_label), el("ul", { class: "games" }, games.map(gameRow)))
    )
  );
}

function planNote(game) {
  if (!game.game_time) return game.note;
  return `Live game: ${game.game_time}${game.note ? ` · ${game.note}` : ""}`;
}

function howToWatch(game) {
  const services = game.services.join(", ");
  if (game.how) return game.how;
  if (game.verdict === "replay") return `Watch the replay on ${services}`;
  if (game.verdict === "live" && services) return `Replay on ${services} too`;
  return "";
}

const PICKED_BY_DEFAULT = new Set(["live", "replay"]);

const defaultPick = (game) => PICKED_BY_DEFAULT.has(game.verdict);
const pickable = (game) => game.pickable !== false;

function isPicked(game) {
  if (!pickable(game)) return false;
  const choice = state.picks[game.id];
  return choice ? choice.on : defaultPick(game);
}

function setPick(game, on, save = true) {
  if (on === defaultPick(game)) delete state.picks[game.id];
  else state.picks[game.id] = { on, start: game.start };
  if (save) store.set("picks", state.picks);
}

function prunePicks() {
  const cutoff = Date.now() - 3 * 24 * 60 * 60 * 1000;
  for (const [id, choice] of Object.entries(state.picks)) {
    if (!choice || !(Date.parse(choice.start) >= cutoff)) delete state.picks[id];
  }
  store.set("picks", state.picks);
}

const pickedGames = () => (state.plan ? state.plan.games.filter(isPicked) : []);
const shownGames = () => (state.plan ? state.plan.games.filter((game) => !state.hidden.has(game.verdict)) : []);

function pickShown(on) {
  for (const game of shownGames().filter(pickable)) setPick(game, on, false);
  store.set("picks", state.picks);
  renderPlan();
}

function renderPickControls() {
  const plan = state.plan;
  const picked = pickedGames();
  const button = $("download");
  button.disabled = picked.length === 0;
  button.textContent = picked.length ? `Add ${picked.length} to calendar` : "Add to calendar";

  const bar = $("pick-bar");
  const choosable = plan ? plan.games.filter(pickable) : [];
  bar.hidden = !choosable.length;
  if (bar.hidden) return;
  const hiddenPicked = picked.filter((game) => state.hidden.has(game.verdict)).length;
  const summary =
    `${picked.length} of ${choosable.length} games ticked for your calendar` +
    (hiddenPicked ? ` (${hiddenPicked} hidden by your filters)` : "");
  bar.replaceChildren(
    el("span", {}, summary),
    el("button", { type: "button", class: "link", onclick: () => pickShown(true) }, "Tick all shown"),
    el("button", { type: "button", class: "link", onclick: () => pickShown(false) }, "Untick all shown")
  );
}

async function exportPicked() {
  const ids = pickedGames().map((game) => game.id);
  if (!ids.length) return;
  const button = $("download");
  button.disabled = true;
  button.textContent = "Preparing…";
  try {
    const response = await fetch("/api/plan.ics", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ days: state.days, demo: state.demo, ids }),
    });
    if (!response.ok) {
      const detail = (await response.json().catch(() => null))?.detail;
      const message = Array.isArray(detail) ? detail.map((d) => d.msg).join("; ") : detail;
      throw new Error(message || `${response.status} ${response.statusText}`);
    }
    const count = response.headers.get("X-Event-Count") || ids.length;
    const url = URL.createObjectURL(await response.blob());
    const link = el("a", { href: url, download: "watch-plan.ics" });
    document.body.append(link);
    link.click();
    link.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
    setStatus(`Saved ${count} games to watch-plan.ics. Open it to add them to your calendar.`);
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    renderPickControls();
  }
}

function gameRow(game) {
  const how = howToWatch(game);
  const picked = isPicked(game);
  const box = !pickable(game) ? null : el("input", {
    type: "checkbox",
    checked: picked,
    "aria-label": `Add ${game.matchup} to your calendar`,
    onchange: (event) => {
      setPick(game, event.target.checked);
      row.classList.toggle("picked", event.target.checked);
      renderPickControls();
    },
  });
  const row = el(
    "li",
    { class: `game ${game.verdict}${picked ? " picked" : ""}` },
    box
      ? el("label", { class: "pick", title: "Add to calendar" }, box)
      : el("span", { class: "pick", title: "Already started: add its replay instead" }),
    el("span", { class: "time" }, game.time),
    el("span", { class: "league" }, game.league_name),
    el(
      "div",
      { class: "what" },
      el("div", { class: "matchup" }, game.favourite ? el("span", { class: "star", title: "Your team" }, "★ ") : null, game.matchup),
      game.detail ? el("div", { class: "sub" }, game.detail) : null,
      el("div", { class: "sub" }, game.channels === "-" ? "No channels listed" : game.channels)
    ),
    el(
      "div",
      { class: "plan" },
      el("span", { class: "badge" }, game.label),
      how ? el("span", { class: "how" }, how) : null,
      planNote(game) ? el("div", { class: "sub" }, planNote(game)) : null
    )
  );
  return row;
}

function renderFilters(verdicts) {
  $("filters").replaceChildren(
    ...verdicts.map((verdict) =>
      el(
        "button",
        {
          type: "button",
          class: `chip ${verdict.key}`,
          "aria-pressed": String(!state.hidden.has(verdict.key)),
          onclick: () => {
            if (state.hidden.has(verdict.key)) state.hidden.delete(verdict.key);
            else state.hidden.add(verdict.key);
            store.set("hidden", [...state.hidden]);
            renderPlan();
          },
        },
        `${verdict.label} ${verdict.count}`
      )
    )
  );
}

function setLinkMessage(text, isError = false) {
  const message = $("link-message");
  message.textContent = text;
  message.classList.toggle("error", isError);
}

function renderCalendarBox(info) {
  if (info.linked) {
    $("calendar-state").textContent = `Linked to ${info.host}. Your real events are in use.`;
    $("unlink").hidden = false;
  } else {
    $("calendar-state").textContent =
      "Not linked. Paste a secret .ics link from Google, Outlook or iCloud to plan around your own events.";
    $("unlink").hidden = true;
  }
}

async function loadCalendar() {
  try {
    renderCalendarBox(await api("/api/calendar"));
  } catch (error) {
    setLinkMessage(error.message, true);
  }
}

async function linkCalendar(event) {
  event.preventDefault();
  const url = $("link-url").value.trim();
  if (!url) return;
  setLinkMessage("Checking the link…");
  try {
    const info = await api("/api/calendar", { method: "POST", body: { url } });
    $("link-url").value = "";
    setLinkMessage("Linked. Showing your calendar.");
    if (state.demo) {
      state.demo = false;
      store.set("demo", false);
      $("demo").checked = false;
    }
    renderCalendarBox(info);
    loadPlan();
  } catch (error) {
    setLinkMessage(error.message, true);
  }
}

async function unlinkCalendar() {
  try {
    renderCalendarBox(await api("/api/calendar", { method: "DELETE" }));
    setLinkMessage("Disconnected. Back to the calendar in your config.");
    loadPlan();
  } catch (error) {
    setLinkMessage(error.message, true);
  }
}

async function loadLeagues() {
  state.leagues = await api("/api/leagues");
  renderLeagues();
}

function renderLeagues() {
  const sorted = [...state.leagues].sort((a, b) => Number(b.enabled) - Number(a.enabled));
  $("leagues").replaceChildren(...sorted.map(leagueItem));
}

function leagueItem(league) {
  const open = state.openEditor === league.key;
  return el(
    "li",
    { class: league.enabled ? "on" : "" },
    el(
      "div",
      { class: "league-row" },
      el(
        "label",
        { class: "check" },
        el("input", {
          type: "checkbox",
          checked: league.enabled,
          onchange: (event) => saveLeague(league, { enabled: event.target.checked }),
        }),
        el("span", {}, league.name)
      ),
      el(
        "button",
        {
          type: "button",
          class: "disclosure",
          "aria-expanded": String(open),
          "aria-label": `Teams and filters for ${league.name}`,
          title: open ? "Close" : "Teams & filters",
          onclick: () => {
            state.openEditor = open ? null : league.key;
            renderLeagues();
          },
        },
        icon(CHEVRON)
      )
    ),
    league.teams.length ? el("div", { class: "sub" }, `★ ${league.teams.join(", ")}`) : null,
    open ? leagueEditor(league) : null
  );
}

function leagueEditor(league) {
  const isTennis = league.format === "tennis";
  const teams = el("input", {
    type: "text",
    value: league.teams.join(", "),
    placeholder: isTennis ? "Alcaraz, de Minaur" : "Celtics, BOS",
  });
  const include = el(
    "select",
    {},
    Object.entries(INCLUDE_LABELS).map(([value, label]) => el("option", { value, selected: value === league.include }, label))
  );
  return el(
    "form",
    {
      class: "editor",
      onsubmit: (event) => {
        event.preventDefault();
        state.openEditor = null;
        saveLeague(league, { teams: teams.value.split(","), include: include.value });
      },
    },
    el("label", {}, isTennis ? "Players to follow (comma-separated)" : "Teams to follow (comma-separated)", teams),
    el("label", {}, "Also show", include),
    el(
      "div",
      { class: "row" },
      el("button", { type: "submit" }, "Save"),
      league.custom ? el("button", { type: "button", class: "danger", onclick: () => removeLeague(league) }, "Remove") : null
    )
  );
}

async function saveLeague(league, change) {
  try {
    await api(`/api/leagues/${encodeURIComponent(league.key)}`, { method: "PATCH", body: change });
    loadPlan();
  } catch (error) {
    setStatus(error.message, true);
  }
  await loadLeagues();
}

async function removeLeague(league) {
  if (!confirm(`Remove ${league.name} from your sports?`)) return;
  try {
    await api(`/api/leagues/${encodeURIComponent(league.key)}`, { method: "DELETE" });
    state.openEditor = null;
    loadPlan();
  } catch (error) {
    setStatus(error.message, true);
  }
  await loadLeagues();
}

function resultItem(result) {
  const added = result.added_as ? el("span", { class: "sub" }, "Added") : null;
  const button = added
    ? null
    : el("button", { type: "button", onclick: (event) => addLeague(result, event.currentTarget) }, "Add");
  return el(
    "li",
    {},
    el("div", {}, el("div", {}, result.name), el("div", { class: "sub" }, `${result.sport} · ${result.format}`)),
    added ?? button
  );
}

async function addLeague(result, button) {
  button.textContent = "Adding…";
  try {
    const body = { name: result.name, short: result.short, sport: result.sport, slug: result.slug };
    await api("/api/leagues", { method: "POST", body });
    button.replaceWith(el("span", { class: "sub" }, "Added"));
    setSearchMessage(`Added ${result.name}. It's switched on under Your sports.`);
    await loadLeagues();
    loadPlan();
  } catch (error) {
    button.textContent = "Add";
    setSearchMessage(error.message, true);
  }
}

async function search(event) {
  event.preventDefault();
  const query = $("search").value.trim();
  if (query.length < 2) {
    setSearchMessage("Type at least 2 letters.", true);
    return;
  }
  setSearchMessage("Searching ESPN…");
  $("results").replaceChildren();
  try {
    const results = await api(`/api/search?${new URLSearchParams({ q: query })}`);
    setSearchMessage(results.length ? "" : `ESPN has no league matching "${query}".`);
    $("results").replaceChildren(...results.map(resultItem));
  } catch (error) {
    setSearchMessage(error.message, true);
  }
}

function setupControls() {
  const days = $("days");
  days.value = String(state.days);
  if (!days.value) days.value = "7";
  state.days = Number(days.value);
  days.addEventListener("change", () => {
    state.days = Number(days.value);
    store.set("days", state.days);
    loadPlan();
  });

  const demo = $("demo");
  demo.checked = state.demo;
  demo.addEventListener("change", () => {
    state.demo = demo.checked;
    store.set("demo", state.demo);
    loadPlan();
  });

  $("refresh").addEventListener("click", loadPlan);
  $("search-form").addEventListener("submit", search);
  $("search").addEventListener("input", () => setSearchMessage(""));
  $("link-form").addEventListener("submit", linkCalendar);
  $("download").addEventListener("click", exportPicked);
  $("unlink").addEventListener("click", unlinkCalendar);
  $("link-url").addEventListener("input", () => setLinkMessage(""));
}

prunePicks();
setupTheme();
setupControls();
loadCalendar();
loadLeagues().catch((error) => setStatus(error.message, true));
loadPlan();
