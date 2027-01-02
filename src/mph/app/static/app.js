// Booth's page scripts (spec/components/companion-app.md): sound and input
// only (REQ-APP-02). htmx swaps the views; these add the player bar, the
// selection of sounds, the keyboard, drafts, open sections and saving a copy.
// They compute no domain fact: what a rating means and how loud a take plays
// come with the page.

import htmx from "/static/vendor/htmx/htmx.esm.js";
import { BoothPlayer, clock, itemOf } from "/static/player.js";

const DRAFT = "booth.draft:"; // a form's unsaved choices and notes (REQ-APP-12)
const OPEN = "booth.open:"; // which sections Dean left open (REQ-APP-12)
const PLAY_AFTER = "booth.play-after"; // the take whose Play asked for its render first (REQ-UX-08)
const PICKED = "booth.selection"; // the sounds Dean selected, and whether they loop (REQ-UX-12)
// A box Dean types in, where no shortcut acts, and a control, which keeps
// its own Space (REQ-APP-10). A link doesn't use Space, so on a link, a take
// tab say, Space plays and pauses.
const TYPING = "textarea, select, [contenteditable]:not([contenteditable='false']), "
  + "input:not([type=radio], [type=checkbox], [type=range], [type=button], [type=submit], [type=reset])";
const CONTROL = "button, summary, input, audio, video, [tabindex]:not([tabindex='-1'])";
const scrolls = new Map(); // address -> where the page was scrolled to, for Back
const unstored = new Map(); // what the browser's own storage wouldn't take

// --- small helpers ---------------------------------------------------------------------

function player() {
  return document.querySelector("booth-player");
}

// The element that an attribute names, or null when there is no such attribute.
function named(id) {
  return id ? document.getElementById(id) : null;
}

function stored(key) {
  if (unstored.has(key)) return unstored.get(key);
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function store(key, value) {
  unstored.delete(key);
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {
    unstored.set(key, value); // storage full or turned off: kept until the page is left
  }
}

// Say how something went in the status area, which screen readers announce
// (REQ-APP-13); no words clear it. A screen reader finds it empty first, so the
// same words are announced again; to the eye they are there at once. Were the
// line itself empty for a moment, the player bar would drop and come up again
// under the pointer, which loses a click, and a page at its end would jump
// (REQ-APP-12).
export function say(words) {
  const status = document.getElementById("status");
  if (!status) return;
  const seen = document.createElement("span");
  seen.setAttribute("aria-hidden", "true");
  seen.textContent = words;
  status.replaceChildren(...(words ? [seen] : []));
  setTimeout(() => { if (seen.isConnected) status.textContent = words; }, 30);
}

// --- take tabs (REQ-UX-03, REQ-APP-10) -------------------------------------------------

// The take tabs are links, so each take has an address; the arrow keys move
// between them, as between the tabs of any tab bar. Only the last row of them
// meets the panel, so app.css draws tabs that need more rows than one as boxes
// of their own: whether they do is a state of this element, which its markup
// can't say and a new view doesn't undo.
class BoothTabs extends HTMLElement {
  connectedCallback() {
    if (this.wired) return;
    this.wired = true;
    const { states } = this.attachInternals();
    const count = () => {
      const tops = [...this.querySelectorAll("li")].map((tab) => tab.offsetTop);
      states[tops.some((top) => top > tops[0]) ? "add" : "delete"]("rows");
    };
    count(); // before they are drawn, which the observer would come after
    new ResizeObserver(count).observe(this);
    this.addEventListener("keydown", (event) => {
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
      const links = [...this.querySelectorAll("a[href]")];
      const at = links.indexOf(document.activeElement);
      if (at < 0) return;
      const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: links.length - 1 }[event.key];
      if (to === undefined) return;
      event.preventDefault();
      links[(to + links.length) % links.length].focus();
    });
  }
}

// --- the selection (REQ-UX-12) ---------------------------------------------------------

// The sounds Dean selected, kept by the browser (REQ-APP-04), so the
// selection outlasts a reload and stays while Dean moves between the sound
// views. A sound's + adds it, and takes it out again. The Components view's
// selection is made up, and keeps what its + buttons add to itself.
function madeUp() {
  return document.querySelector("booth-selection[data-shown]");
}

function picked() {
  const found = madeUp()?.shown ?? stored(PICKED);
  const items = Array.isArray(found?.items) ? found.items.filter((item) => item?.src && item.key) : [];
  return { items: items.map((item) => ({ ...item })), loop: Boolean(found?.loop) };
}

function keepPicked(found) {
  const shown = madeUp();
  if (shown) shown.shown = found;
  else store(PICKED, found.items.length || found.loop ? found : null);
  document.dispatchEvent(new CustomEvent("booth:picked"));
}

function pickOrUnpick(button) {
  const found = picked();
  const item = itemOf(button);
  const at = found.items.findIndex((one) => one.key === item.key);
  if (at >= 0) found.items.splice(at, 1);
  else found.items.push({ src: item.src, label: item.label, href: item.href, key: item.key, level: 1 });
  keepPicked(found);
  const count = found.items.length;
  const now = `${count} sound${count === 1 ? "" : "s"} in the selection`;
  say(at >= 0 ? `Took ${item.label} out of the selection. ${now}.` : `Added ${item.label} to the selection. ${now}.`);
}

// Each + is pressed while its sound is in the selection.
function markPicks(root = document) {
  const keys = new Set(picked().items.map((item) => item.key));
  for (const button of root.querySelectorAll("[data-pick]")) {
    button.setAttribute("aria-pressed", String(keys.has(button.dataset.key)));
  }
}

// The selection beside a list of sounds: each sound with its own play button,
// its level and a way to take it out, and the buttons that play them all.
// One in the Components view shows made-up sounds and keeps nothing.
class BoothSelection extends HTMLElement {
  #onPicked = () => this.render();

  connectedCallback() {
    if (!this.wired) {
      this.wired = true;
      this.shown = this.dataset.shown ? { items: JSON.parse(this.dataset.shown), loop: false } : null;
      this.list = this.querySelector("[data-picked]");
      this.row = this.querySelector("template[data-row]");
      this.loopBox = this.querySelector("[data-loop]");
      this.heading = this.querySelector("h2");
      this.addEventListener("click", (event) => this.#clicked(event));
      this.addEventListener("input", (event) => this.#changed(event));
      this.addEventListener("change", (event) => this.#changed(event));
    }
    document.addEventListener("booth:picked", this.#onPicked);
    this.render(); // what changed while it was away, when a view brings it back
  }

  disconnectedCallback() {
    document.removeEventListener("booth:picked", this.#onPicked);
  }

  get found() { return picked(); }

  // Keep a selection with a sound more or less: every selection on the page draws it again.
  #keep(found) {
    keepPicked(found);
  }

  render() {
    const { items, loop } = this.found;
    this.querySelector("[data-empty]").hidden = items.length > 0;
    this.querySelector("[data-actions]").hidden = items.length === 0;
    this.loopBox.checked = loop;
    const had = this.list.childElementCount;
    this.list.replaceChildren(...items.map((item) => this.#rowOf(item)));
    if (had && items.length > had) this.list.scrollTop = this.list.scrollHeight; // to the one just added
    player()?.mark(this);
    markPicks();
  }

  #rowOf(item) {
    const row = this.row.content.firstElementChild.cloneNode(true);
    row.dataset.key = item.key;
    const play = row.querySelector("[data-play]");
    Object.assign(play.dataset, { src: item.src, label: item.label, href: item.href, key: item.key });
    play.dataset.matched = play.dataset.plain = String(item.level);
    play.setAttribute("aria-label", `Play ${item.label}`);
    const name = row.querySelector("[data-name]");
    name.href = item.href;
    name.textContent = item.label;
    row.querySelector("[data-remove]").setAttribute("aria-label", `Take ${item.label} out of the selection`);
    const level = row.querySelector("[data-level]");
    level.value = String(item.level);
    level.setAttribute("aria-label", `Level of ${item.label}`);
    return row;
  }

  #clicked(event) {
    const hit = (selector) => event.target.closest?.(selector);
    const { items, loop } = this.found;
    const copies = () => items.map((item) => ({ ...item }));
    if (hit("[data-in-order]")) player().playInOrder(copies(), loop);
    else if (hit("[data-together]")) {
      const label = `${items.length} sound${items.length === 1 ? "" : "s"} together`;
      player().playTogether(copies(), loop, label).catch((error) => say(`Couldn't play them together: ${error.message}`));
    } else if (hit("[data-stop-all]")) player().stop();
    else if (hit("[data-clear]")) {
      this.#keep({ items: [], loop });
      this.heading.focus();
      say("Cleared the selection.");
    } else if (hit("[data-remove]")) {
      const at = items.findIndex((item) => item.key === hit("li").dataset.key);
      const [gone] = items.splice(at, 1);
      this.#keep({ items, loop });
      const next = this.list.children[Math.min(at, items.length - 1)];
      (next?.querySelector("[data-remove]") ?? this.heading).focus();
      say(`Took ${gone.label} out of the selection.`);
    }
  }

  // A level or the loop, changed: kept, and heard at once, but not drawn again, so
  // the slider or the box keeps the focus.
  #changed(event) {
    const found = this.found;
    const box = event.target;
    if (box.matches("[data-loop]")) {
      found.loop = box.checked;
      player().loop(found.loop);
    } else if (box.matches("[data-level]")) {
      const key = box.closest("li").dataset.key;
      const level = Number(box.value);
      for (const item of found.items) if (item.key === key) item.level = level;
      const play = box.closest("li").querySelector("[data-play]");
      play.dataset.matched = play.dataset.plain = String(level);
      player().level(key, level);
    } else return;
    if (this.shown) this.shown = found;
    else store(PICKED, found);
  }
}

customElements.define("booth-player", BoothPlayer);
customElements.define("booth-tabs", BoothTabs);
customElements.define("booth-selection", BoothSelection);

// Choosing another take while the player holds one of the benchmark's takes
// switches the player to it (REQ-UX-03): playing, it plays on, from the top
// or, with "Keep the playhead" on, at the same moment; paused with that
// switch on, it waits at the moment, so Play or Space plays the take on show.
// A part plays on, so it can be compared with the same part of the next take.
// The link itself shows the take.
function switchTake(tab) {
  const now = player();
  const takes = [...tab.closest("booth-tabs").querySelectorAll("a[data-src]")].map((a) => a.dataset.src);
  if (!now.current || !takes.includes(now.current.src) || now.current.src === tab.dataset.src) return;
  if (now.playing) now.play(itemOf(tab));
  else if (now.keeps) now.cue(itemOf(tab));
}

// --- forms and their drafts (REQ-APP-12) -----------------------------------------------

// What a person fills in in a form, by the names of its fields: as it is now, or as the
// page gave it. A file stays with the browser, what is hidden is the page's own, and what
// has to be said each time is never kept.
const NOT_FILLED_IN = new Set(["hidden", "submit", "button", "reset", "file"]);

function fieldsOf(form) {
  return [...form.elements].filter((one) => one.name && !NOT_FILLED_IN.has(one.type) && !("eachTime" in one.dataset));
}

function valuesOf(form, asGiven = false) {
  const found = {};
  for (const one of fieldsOf(form)) {
    if (one.type === "radio") {
      found[one.name] ??= "";
      if (asGiven ? one.defaultChecked : one.checked) found[one.name] = one.value;
    } else if (one.type === "checkbox") {
      found[one.name] = (asGiven ? one.defaultChecked : one.checked) ? one.value : "";
    } else if (one.type === "select-one" && asGiven) {
      found[one.name] = ([...one.options].find((o) => o.defaultSelected) ?? one.options[0])?.value ?? "";
    } else {
      found[one.name] = asGiven ? one.defaultValue : one.value;
    }
  }
  return found;
}

// Fill in a field, unless it is one of a few that the page doesn't have any more.
function fill(form, name, value) {
  const parts = fieldsOf(form).filter((one) => one.name === name);
  const offered = parts.flatMap((one) => (one.options ? [...one.options].map((o) => o.value) : one.type === "radio" ? [one.value] : [value]));
  if (value !== "" && !offered.includes(value)) return;
  for (const one of parts) {
    if (one.type === "radio") one.checked = one.value === value;
    else if (one.type === "checkbox") one.checked = value !== "";
    else if (one.value !== value) one.value = value;
  }
}

function draftOf(form) {
  const draft = stored(DRAFT + form.dataset.draft);
  return draft && typeof draft === "object" ? draft : {};
}

// What isn't saved: where a field differs from what the page gave, and, when the form was
// refused, whatever it was sent with, since the page shows that as if it stood.
function unsavedIn(form) {
  const [given, draft, refused] = [valuesOf(form, true), draftOf(form), "failed" in form.dataset];
  const found = Object.entries(valuesOf(form)).filter(([name, value]) => value !== given[name] || (refused && name in draft));
  return found.length ? Object.fromEntries(found) : null;
}

function showUnsaved(form) {
  const unsaved = unsavedIn(form) !== null;
  for (const part of form.querySelectorAll("[data-unsaved]")) part.hidden = !unsaved;
  for (const part of form.querySelectorAll("[data-said]")) part.hidden = unsaved;
}

// Keep what Dean has chosen and typed, as it is typed, until it is saved or discarded.
function keep(form) {
  store(DRAFT + form.dataset.draft, unsavedIn(form));
  showUnsaved(form);
}

// Every field as Dean left it, or else as the page gives it.
function restore(form) {
  const draft = draftOf(form);
  for (const [name, given] of Object.entries(valuesOf(form, true))) fill(form, name, String(draft[name] ?? given));
  explain(form);
  tally(form);
  showUnsaved(form);
}

// Saved: what was sent is done with, and what Dean typed since then stays.
function settle(form, sent) {
  const left = Object.entries(draftOf(form)).filter(([name, value]) => value !== sent[name]);
  store(DRAFT + form.dataset.draft, left.length ? Object.fromEntries(left) : null);
}

function discard(form) {
  store(DRAFT + form.dataset.draft, null);
  restore(form);
  say("Discarded what you hadn't saved.");
  if ("failed" in form.dataset) { // the page shows what was refused, not what stands
    htmx.ajax("GET", here(), { source: "#main", target: "#main", select: "#main", swap: "outerMorph" }).catch(() => {});
  }
}

// --- rating forms (REQ-UX-04, REQ-UX-05) -----------------------------------------------

// What saving the form's choice would mean, and whether it can be saved:
// both worked out by mph and sent with the page (REQ-APP-02).
function explain(form) {
  let meanings = {};
  try {
    meanings = JSON.parse(form.dataset.meanings || "{}");
  } catch {
    return;
  }
  const { stars, status } = valuesOf(form);
  const found = meanings[`${stars}:${status}`];
  if (!found) return;
  const text = form.querySelector(".meaning");
  if (text && text.textContent !== found.text) text.textContent = found.text;
  const save = form.querySelector("[type=submit]");
  if (found.savable) save?.removeAttribute("aria-disabled");
  else save?.setAttribute("aria-disabled", "true");
}

// "+ time": the player's time where the caret was in the notes, or at the end.
function insertTime(button) {
  const box = document.getElementById(button.dataset.insertTime);
  if (!box) return;
  const start = Number(box.dataset.caretStart ?? box.value.length);
  const end = Number(box.dataset.caretEnd ?? start);
  const before = box.value.slice(0, start);
  const gap = before && !/\s$/.test(before) ? " " : "";
  box.focus();
  box.setRangeText(`${gap}${clock(player().time)} `, start, end, "end");
  box.dispatchEvent(new Event("input", { bubbles: true }));
}

// --- what goes into a release (REQ-UX-18, REQ-REL-13) ----------------------------------

// How many of each heading's things are in the bundle, as they are chosen, and the names of
// the private ones among them, which stand with the words to confirm. Those words are for
// what is named with them, so their tick goes when that changes.
function tally(form) {
  const table = form.querySelector("[data-contents]");
  if (!table) return;
  const version = form.elements.version?.value;
  table.querySelector("[data-cover]")?.toggleAttribute("hidden", form.elements.cover_from?.value === "none");
  const named = new Set();
  for (const group of table.tBodies) {
    const rows = [...group.querySelectorAll("[data-row]:not([hidden])")];
    const there = rows.filter((row) => row.matches("[data-fixed], :has(input[value=in]:checked)"));
    group.querySelector("[data-count]").textContent = `${there.length} of ${rows.length}`;
    if ((group.dataset.only ?? version) !== version) continue;
    for (const row of there) if ("private" in row.dataset) named.add(row.dataset.row);
  }
  const allow = form.querySelector("[data-allow]");
  const changed = [...allow.querySelectorAll("[data-of]")].filter((one) => one.hidden === named.has(one.dataset.of));
  for (const one of changed) one.hidden = !one.hidden;
  allow.hidden = named.size === 0;
  if (changed.length) for (const one of allow.querySelectorAll("[data-each-time]")) one.checked = false;
}

// A heading's button: all of its things in the bundle, all but the private ones, or none.
function setAll(button) {
  const group = button.closest("tbody");
  for (const row of group.querySelectorAll("[data-row]")) {
    const fine = "private" in row.dataset ? "out" : "in";
    const one = row.querySelector(`input[value=${button.dataset.set === "fine" ? fine : button.dataset.set}]`);
    if (one) one.checked = true;
  }
  tally(button.form);
  keep(button.form);
  say(group.querySelector("summary").textContent);
}

// --- open sections (REQ-APP-12) --------------------------------------------------------

function reopen(root) {
  for (const section of root.querySelectorAll("details[data-section]")) {
    const wrong = section.querySelector("[aria-invalid=true]") !== null; // it shows what to put right
    const open = wrong || stored(OPEN + section.dataset.section);
    if (typeof open === "boolean" && section.open !== open) section.open = open;
  }
}

// --- saving a copy (REQ-FBK-09) --------------------------------------------------------

async function reason(response) {
  try {
    const page = new DOMParser().parseFromString(await response.text(), "text/html");
    return page.querySelector("main p")?.textContent?.trim() || response.statusText;
  } catch {
    return response.statusText || String(response.status);
  }
}

// Where the browser can ask where to save (Chrome), the copy streams to the
// chosen file with its progress shown; elsewhere the link downloads it.
async function saveCopy(link) {
  const shown = link.parentElement.querySelector("[data-saved]");
  const tell = (words) => { if (shown) shown.textContent = words; };
  let file;
  try {
    file = await window.showSaveFilePicker({ suggestedName: link.getAttribute("download") || undefined });
  } catch {
    return; // closed without choosing
  }
  tell("Saving…");
  say(`Saving ${file.name}…`);
  try {
    const response = await fetch(link.href);
    if (!response.ok) {
      const why = await reason(response);
      tell(`Not saved: ${why}`);
      say(`Not saved: ${why}`);
      return;
    }
    const total = Number(response.headers.get("Content-Length")) || 0;
    let sent = 0;
    let percent = -1;
    const counted = new TransformStream({
      transform(chunk, controller) {
        sent += chunk.byteLength;
        const now = total ? Math.floor((100 * sent) / total) : -1;
        if (now !== percent) {
          percent = now;
          tell(now < 0 ? "Saving…" : `Saving… ${now}%`);
        }
        controller.enqueue(chunk);
      },
    });
    await response.body.pipeThrough(counted).pipeTo(await file.createWritable());
    tell(`Saved ${file.name}`);
    say(`Saved ${file.name}`);
  } catch (error) {
    tell(`Not saved: ${error.message}`);
    say(`Not saved: ${error.message}`);
  }
}

// --- copying a command, or a text of its own (REQ-UX-18) -------------------------------

async function copy(button) {
  const box = named(button.dataset.copyFrom);
  const [words, name] = box ? [box.value, box.labels[0].textContent] : [button.dataset.copy, button.dataset.copy];
  try {
    await navigator.clipboard.writeText(words);
    say(`Copied: ${name}`);
  } catch {
    if (box) box.select();
    else getSelection().selectAllChildren(button.parentElement.querySelector("code") ?? button.parentElement);
    say("Couldn't copy it, so it is selected: press ⌘C.");
  }
}

// --- a picture (REQ-UX-18) -------------------------------------------------------------

// A picture is sent as soon as it is chosen, with the rest of its form, so the page can
// show how it will be used. One that Booth wouldn't take isn't sent.
function sendPicture(box) {
  if (!box.files.length) return;
  if (box.files[0].size > Number(box.dataset.most)) {
    box.value = "";
    say(box.dataset.tooBig);
    return;
  }
  say("Saving your picture…");
  box.form.requestSubmit(box.form.querySelector("[data-enter]"));
}

// --- the keyboard (REQ-APP-08, REQ-APP-10) ---------------------------------------------

// Space with nothing focused: the marked sound, unless it is the one that plays, which
// pauses or plays on, as anything else that plays does; else the first on the page.
function playOrPause() {
  const now = player();
  const play = markedRow()?.querySelector("[data-play]");
  if (play && now.current?.src !== play.dataset.src) {
    now.play(itemOf(play));
    return;
  }
  if (now.holds) {
    now.toggle();
    return;
  }
  const first = document.querySelector("#main [data-play]");
  if (first) now.play(itemOf(first));
}

// --- lists of sounds (REQ-UX-11, REQ-APP-10) -------------------------------------------

function soundRows() {
  return [...document.querySelectorAll("#main [data-sounds] [data-sound]")];
}

// The sound the keys act on: the one with the focus, else the one marked.
function markedRow() {
  return document.activeElement?.closest?.("[data-sound]") ?? document.querySelector("#main [data-sound][data-marked]");
}

// Whether the arrows are the list's: in it, or with nothing else focused.
// A slider, a list box or a radio button keeps its own.
function inAList(at) {
  if (!soundRows().length) return false;
  if (at?.matches?.("input[type=range], input[type=radio], select")) return false;
  return !at || at === document.body || at.id === "main" || Boolean(at.closest?.("[data-sounds]"));
}

// ↑ and ↓: mark the sound before or after, and move to its play button, so
// Space or Enter plays it.
function moveMark(step) {
  const rows = soundRows();
  const now = rows.indexOf(markedRow());
  const at = now < 0 ? (step > 0 ? 0 : rows.length - 1) : Math.min(rows.length - 1, Math.max(0, now + step));
  for (const row of rows) delete row.dataset.marked;
  rows[at].dataset.marked = "";
  rows[at].querySelector("button.play")?.focus();
}

document.addEventListener("keydown", (event) => {
  if (event.defaultPrevented || event.ctrlKey || event.metaKey || event.altKey) return;
  const at = document.activeElement;
  if (at?.closest?.(TYPING)) return; // never while a box has focus
  if (document.querySelector("dialog[open]")) return; // its own keys
  if (event.key === "/") {
    event.preventDefault();
    const box = document.getElementById("search-box");
    box?.focus();
    box?.select();
  } else if (event.key === "?") {
    event.preventDefault();
    document.getElementById("shortcuts")?.showModal();
  } else if (event.key === " ") {
    if (at?.closest?.(CONTROL)) return; // a focused control keeps Space
    event.preventDefault();
    playOrPause();
  } else if (event.key === "Escape") {
    if (player().holds) player().stop();
  } else if ((event.key === "ArrowDown" || event.key === "ArrowUp") && !event.shiftKey && inAList(at)) {
    event.preventDefault();
    moveMark(event.key === "ArrowDown" ? 1 : -1);
  } else if (event.key === "a" && markedRow()?.querySelector("[data-pick], button.pick")) {
    event.preventDefault();
    markedRow().querySelector("[data-pick], button.pick").click();
  } else if (event.key === "l" && markedRow()?.querySelector("[data-lineage]")) {
    event.preventDefault();
    markedRow().querySelector("[data-lineage]").click();
  }
});

// --- clicks, typing and sections -------------------------------------------------------

document.addEventListener("click", (event) => {
  const hit = (selector) => event.target.closest?.(selector);
  let found;
  if ((found = hit("[data-play]"))) player().play(itemOf(found));
  else if ((found = hit("[data-pick]"))) pickOrUnpick(found);
  else if ((found = hit("button.play[aria-disabled=true], button.pick[aria-disabled=true]"))) sayWhyOff(found);
  else if ((found = hit("booth-tabs a[data-src]"))) switchTake(found);
  else if ((found = hit("[data-copy], [data-copy-from]"))) copy(found);
  else if ((found = hit("[data-insert-time]"))) insertTime(found);
  else if ((found = hit("[data-discard]"))) discard(found.form);
  else if ((found = hit("[data-set]"))) setAll(found);
  else if (hit("[data-shortcuts]")) document.getElementById("shortcuts")?.showModal();
  else if ((found = hit("a[data-save]")) && window.showSaveFilePicker) {
    event.preventDefault();
    saveCopy(found);
  }
});

function onForm(event) {
  const form = event.target.closest?.("form[data-draft]");
  if (!form) return;
  if (event.target.name === "stars" || event.target.name === "status") explain(form);
  if (event.target.type === "radio") tally(form);
  keep(form);
}

document.addEventListener("input", onForm);
document.addEventListener("change", onForm);
document.addEventListener("change", (event) => {
  if (event.target.matches?.("form input[type=file][data-most]")) sendPicture(event.target);
});

// The caret in the notes, for "+ time".
document.addEventListener("focusout", (event) => {
  const box = event.target;
  if (box instanceof HTMLTextAreaElement) {
    box.dataset.caretStart = String(box.selectionStart);
    box.dataset.caretEnd = String(box.selectionEnd);
  }
});

// A button that would do nothing sends nothing: the form already says why.
document.addEventListener("submit", (event) => {
  const form = event.target;
  const pressed = event.submitter ?? form.querySelector("[type=submit]");
  const off = pressed?.getAttribute("aria-disabled") === "true";
  if (off || form.getAttribute("aria-busy") === "true") {
    event.preventDefault();
    event.stopImmediatePropagation();
    if (off) say(pressed.dataset.whyOff ?? form.querySelector(".meaning")?.textContent ?? "");
  }
}, true);

// How Dean leaves a section is kept with the click that turns it: a browser may put its
// toggle event off until it next draws, and a page left before that would forget it.
function keepSection(section, open) {
  if (section instanceof HTMLDetailsElement && section.dataset.section) store(OPEN + section.dataset.section, open);
}

document.addEventListener("click", (event) => {
  const section = event.target.closest?.("summary")?.parentElement;
  keepSection(section, !section?.open);
});
document.addEventListener("toggle", (event) => keepSection(event.target, event.target.open), true);

// --- what the page asks by itself ------------------------------------------------------

// A sound, part or take that isn't on disk has its play button off, tied to
// a note that says why, with the command that makes it again. Pressing the
// button says it too. Coming back to Booth, to its window or its tab, looks
// again, so what was made meanwhile can be played (REQ-UX-03). And while long
// work goes on, its part of the page asks every second how it goes
// (REQ-APP-26). Such a question waits while anything Dean did is on its way,
// and its answer is dropped if Dean has moved on or done something since, so
// it never undoes what that showed.
const LOOK = "HX-Booth-Look-Again";
const asked = new WeakMap(); // such a question -> the address it was asked at, and what Dean had done
let looking = false;
let done = 0; // requests Dean's own actions started
let silent = false; // whether Booth has stopped answering, which is said once
const STOPPED = "Booth isn't answering. Is `mph app` still running in the terminal?";
const ANSWERS = "Booth is answering again.";

function byItself(event) {
  return Boolean(event.target.matches?.("[data-asks]") || event.detail.ctx?.request?.headers?.[LOOK]);
}

function busy() {
  return document.querySelector("[aria-busy=true]") !== null;
}

function sayWhyOff(button) {
  say(named(button.getAttribute("aria-describedby"))?.textContent ?? "");
}

// What the player couldn't play, and why, which the player itself isn't told (REQ-APP-13):
// one after another, so the last one said is the last one missed. One that has gone from
// disk turns its play button off, if the view has one.
let saying = Promise.resolve();

async function sayMissed({ src, label }) {
  const answer = await fetch(src, { method: "HEAD" }).catch(() => null);
  let why = "it isn't on disk now. Its page says how to get it back.";
  if (!answer) why = STOPPED;
  else if (answer.ok) why = "this browser can't read it.";
  else if (!looking && [...document.querySelectorAll("#main [data-src]")].some((one) => one.dataset.src === src)) await look();
  say(`Couldn't play ${label}: ${why}`);
}

document.addEventListener("booth:missed", (event) => {
  saying = saying.then(() => sayMissed(event.detail));
});

function here() {
  return location.pathname + location.search;
}

function look() {
  looking = true; // the view's answer has the header's line too
  return htmx.ajax("GET", here(), {
    source: "#main", target: "#main", select: "#main", swap: "outerMorph", headers: { [LOOK]: "true" },
  }).catch(() => {}).finally(() => { looking = false; });
}

function lookAgain() {
  if (looking || document.hidden || busy()) return;
  if (document.querySelector("#main [data-gone], #main [data-looks]")) look();
  else askLine(); // the view stays as it is, but long work may have started or ended elsewhere
}

window.addEventListener("focus", lookAgain);
document.addEventListener("visibilitychange", lookAgain);

// Leaving the page calls off what htmx still reads for it, and what waits behind that, and
// both end quietly (REQ-APP-24): Firefox and Safari break such a read off as soon as another
// page is asked for, or the tab closes, and htmx logs that as an error. What Dean sent, such
// as a form, goes on as it would.
const STAYS_MS = 250; // still here so long after: what was asked for isn't a page, so this one asks on
let leaving = new AbortController();
let left = 0;

document.addEventListener("htmx:before:request", (event) => {
  const { request } = event.detail.ctx;
  if (request.method !== "GET" || !AbortSignal.any) return;
  if (leaving.signal.aborted && performance.now() - left > STAYS_MS) leaving = new AbortController();
  request.signal = AbortSignal.any([request.signal, leaving.signal]);
});

function leave() {
  left = performance.now();
  leaving.abort();
}

window.addEventListener("beforeunload", leave);
window.addEventListener("pagehide", leave);

// --- long work: the header's line, what ended, and a take that plays once it is rendered ---

// The header says what long work does (REQ-APP-26). While work goes on it asks by itself;
// coming back to Booth, it asks once, since work may have started or ended elsewhere.
function askLine() {
  const line = document.getElementById("work");
  if (!line || line.hasAttribute("data-asks")) return;
  htmx.ajax("GET", "/work", { source: line, target: line, swap: "outerHTML", headers: { [LOOK]: "true" } }).catch(() => {});
}

// Opening what ended, from the header or the Inbox, takes it off them (REQ-UX-01): that is
// said first, so the view it opens no longer lists it, and then the link is followed.
async function openEnded(link, event) {
  if ("seenSent" in link.dataset) return; // followed now
  const away = event.ctrlKey || event.metaKey || event.shiftKey || event.button !== 0;
  const told = fetch(link.dataset.seen, { method: "POST", keepalive: true }).catch(() => {});
  if (away) return; // another tab or window opens it
  event.preventDefault();
  event.stopImmediatePropagation();
  link.dataset.seenSent = "";
  await told;
  link.click();
}

document.addEventListener("click", (event) => {
  const link = event.target.closest?.("a[data-seen]");
  if (link) openEnded(link, event);
}, true);

// A pruned take's Play renders it first (REQ-UX-08, step 4): once its render is done and
// its page has its play button again, it plays. If it failed, or Dean went elsewhere, it
// doesn't.
document.addEventListener("submit", (event) => {
  const asked = event.submitter;
  if (asked?.dataset.playAfter) {
    sessionStorage.setItem(PLAY_AFTER, JSON.stringify({ group: asked.dataset.playAfter, key: asked.dataset.take }));
  }
});

function playWhenRendered() {
  let wanted = null;
  try {
    wanted = JSON.parse(sessionStorage.getItem(PLAY_AFTER) ?? "null");
  } catch {
    sessionStorage.removeItem(PLAY_AFTER);
  }
  if (!wanted) return;
  const ready = [...document.querySelectorAll("#main [data-play]")]
    .find((one) => one.dataset.group === wanted.group && one.dataset.key === wanted.key);
  if (ready) {
    sessionStorage.removeItem(PLAY_AFTER);
    player().play(itemOf(ready));
    say(`Rendered: playing ${wanted.key}.`);
  } else if (!document.querySelector(`#main .rendering[data-asks]`)) {
    sessionStorage.removeItem(PLAY_AFTER);
  }
}

// --- after htmx changes the page -------------------------------------------------------

const sent = new WeakMap(); // a request -> its form as it was sent

// Everything the server's HTML can't carry: drafts, open sections and which
// play buttons are playing.
function refresh(root = document) {
  for (const form of root.querySelectorAll("form[data-draft]")) restore(form);
  reopen(root);
  player()?.mark(root);
  playWhenRendered();
  markPicks(root);
}

document.addEventListener("htmx:before:request", (event) => {
  const { ctx } = event.detail;
  const from = event.target;
  if (byItself(event)) {
    if (busy()) event.preventDefault();
    else asked.set(ctx, { at: here(), done });
    return;
  }
  done += 1;
  from.setAttribute?.("aria-busy", "true");
  const pressed = ctx?.request?.submitter;
  pressed?.setAttribute("data-pressed", "");
  if (pressed?.dataset.says) say(pressed.dataset.says); // what Dean has to do elsewhere now
  if (from.matches?.("form[data-draft]")) sent.set(ctx, valuesOf(from));
});

document.addEventListener("htmx:after:request", (event) => {
  const { ctx } = event.detail;
  const status = ctx?.response?.status ?? 0;
  silent = false;
  if (sent.has(ctx) && status >= 200 && status < 300) settle(event.target, sent.get(ctx));
});

document.addEventListener("htmx:before:swap", (event) => {
  const { ctx, tasks } = event.detail;
  const then = asked.get(ctx); // also when the part that asked has gone since
  if (then && (then.at !== here() || then.done !== done)) {
    event.preventDefault();
    return;
  }
  // What an answer says is said as the page's own words are. One with nothing to say clears
  // the line, unless Booth asked by itself: what was said last answered Dean (REQ-APP-13).
  const line = tasks.findIndex(({ target }) => target?.id === "status"); // null: not on this page
  if (line < 0) return;
  const words = tasks.splice(line, 1)[0].fragment.textContent.trim();
  if (words || !then) say(words);
});

document.addEventListener("htmx:finally:request", (event) => {
  const form = event.target;
  const pressed = event.detail.ctx?.request?.submitter;
  form.removeAttribute?.("aria-busy");
  pressed?.removeAttribute("data-pressed");
  if (pressed?.dataset.focus) named(pressed.dataset.focus)?.focus(); // Undo, where Drop was
  if (!form.isConnected || !sent.has(event.detail.ctx)) return;
  for (const one of form.querySelectorAll("[data-each-time]")) one.checked = one.defaultChecked;
  const wrong = form.querySelector(".problem a[href^='#']");
  if (wrong) goTo(wrong.hash.slice(1));
  else if (pressed?.dataset.shows) document.getElementById(pressed.dataset.shows)?.scrollIntoView({ block: "nearest" });
});

// To the first thing that keeps a form from being saved.
function goTo(id) {
  const there = document.getElementById(id);
  const box = "input, select, textarea, button";
  (there?.matches(box) ? there : there?.querySelector(box))?.focus();
}

// What had the focus can be gone after a swap, as a button that has done its work is. What
// held it has the focus then, so that Tab goes on from there (REQ-APP-12).
let place = []; // what had the focus before a swap, and what holds that, from the inside out

document.addEventListener("htmx:before:swap", () => {
  place = [];
  for (let one = document.activeElement; one; one = one.parentElement) place.push(one);
});

function keepPlace() {
  if (place[0]?.isConnected || document.activeElement !== document.body) return;
  const there = place.find((one) => one.isConnected);
  if (!there || there === document.body) return;
  there.setAttribute("tabindex", "-1");
  there.focus({ preventScroll: true });
}

document.addEventListener("htmx:before:history:update", () => {
  scrolls.set(location.pathname + location.search, window.scrollY);
});

// A new view: to the top and focus on it, as a page load would; Back goes
// back to where the view was scrolled (REQ-APP-05).
document.addEventListener("htmx:after:swap", (event) => {
  const request = event.detail.ctx?.request ?? {};
  const headers = request.headers ?? {};
  if (headers["HX-History-Restore-Request"] || headers["HX-Boosted"]) {
    const back = Boolean(headers["HX-History-Restore-Request"]);
    const there = request.anchor ? document.getElementById(request.anchor) : null;
    if (there && !back) { // an address with a part of the page in it, such as a sound's lineage
      there.scrollIntoView({ block: "start" });
      there.focus({ preventScroll: true });
    } else {
      window.scrollTo(0, back ? (scrolls.get(location.pathname + location.search) ?? 0) : 0);
      document.getElementById("main")?.focus({ preventScroll: true });
    }
  } else {
    keepPlace();
  }
  refresh();
  if (document.getElementById("status")?.textContent === STOPPED) say(ANSWERS);
});

document.addEventListener("htmx:error", (event) => {
  const { error } = event.detail;
  const again = silent && byItself(event);
  silent = error instanceof TypeError;
  if (again) return; // it asks every second, and says so once
  say(silent ? STOPPED : "Something went wrong on this page. Reload it to carry on.");
});

refresh();
