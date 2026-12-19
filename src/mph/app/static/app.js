// Booth's page scripts (spec/components/companion-app.md): sound and input
// only (REQ-APP-02). htmx swaps the views; these add the player bar, the
// keyboard, drafts, open sections and saving a copy. They compute no domain
// fact: what a rating means and how loud a take plays come with the page.

import htmx from "/static/vendor/htmx/htmx.esm.js";
import { BoothPlayer, clock, itemOf } from "/static/player.js";

const DRAFT = "booth.draft:"; // a form's unsaved choices and notes (REQ-APP-12)
const OPEN = "booth.open:"; // which sections Dean left open (REQ-APP-12)
// A box Dean types in, where no shortcut acts, and a control, which keeps
// its own Space (REQ-APP-10). A link doesn't use Space, so on a link, a take
// tab say, Space plays and pauses.
const TYPING = "textarea, select, [contenteditable]:not([contenteditable='false']), "
  + "input:not([type=radio], [type=checkbox], [type=range], [type=button], [type=submit], [type=reset])";
const CONTROL = "button, summary, input, audio, video, [tabindex]:not([tabindex='-1'])";
const scrolls = new Map(); // address -> where the page was scrolled to, for Back

// --- small helpers ---------------------------------------------------------------------

function player() {
  return document.querySelector("booth-player");
}

function stored(key) {
  try {
    return JSON.parse(localStorage.getItem(key) ?? "null");
  } catch {
    return null;
  }
}

function store(key, value) {
  try {
    if (value === null) localStorage.removeItem(key);
    else localStorage.setItem(key, JSON.stringify(value));
  } catch {
    // storage full or turned off: the page still works, without memory
  }
}

// Say how something went in the status area, which screen readers announce
// (REQ-APP-13). Cleared first, so the same words are announced again.
export function say(words) {
  const status = document.getElementById("status");
  if (!status) return;
  status.textContent = "";
  setTimeout(() => { status.textContent = words; }, 30);
}

// --- take tabs (REQ-UX-03, REQ-APP-10) -------------------------------------------------

// The take tabs are links, so each take has an address; the arrow keys move
// between them, as between the tabs of any tab bar.
class BoothTabs extends HTMLElement {
  connectedCallback() {
    if (this.wired) return;
    this.wired = true;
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

customElements.define("booth-player", BoothPlayer);
customElements.define("booth-tabs", BoothTabs);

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

// --- rating forms (REQ-UX-04, REQ-UX-05) -----------------------------------------------

function choice(form, name) {
  return form.querySelector(`input[name="${name}"]:checked`)?.value ?? "";
}

function chosenAtFirst(form, name) {
  return [...form.querySelectorAll(`input[name="${name}"]`)].find((r) => r.defaultChecked)?.value ?? "";
}

function stateOf(form) {
  return { stars: choice(form, "stars"), status: choice(form, "status"), notes: form.elements.notes?.value ?? "" };
}

function untouched(form) {
  return { stars: chosenAtFirst(form, "stars"), status: chosenAtFirst(form, "status"), notes: form.elements.notes?.defaultValue ?? "" };
}

function same(a, b) {
  return a.stars === b.stars && a.status === b.status && a.notes === b.notes;
}

// What saving the form's choice would mean, and whether it can be saved:
// both worked out by mph and sent with the page (REQ-APP-02).
function explain(form) {
  let meanings = {};
  try {
    meanings = JSON.parse(form.dataset.meanings || "{}");
  } catch {
    return;
  }
  const { stars, status } = stateOf(form);
  const found = meanings[`${stars}:${status}`];
  if (!found) return;
  const text = form.querySelector(".meaning");
  if (text && text.textContent !== found.text) text.textContent = found.text;
  const save = form.querySelector("[type=submit]");
  if (found.savable) save?.removeAttribute("aria-disabled");
  else save?.setAttribute("aria-disabled", "true");
}

function showUnsaved(form, unsaved) {
  for (const part of form.querySelectorAll("[data-unsaved]")) part.hidden = !unsaved;
  for (const part of form.querySelectorAll("[data-said]")) part.hidden = unsaved;
}

// Keep what Dean has chosen and typed, as it is typed, until it is saved or
// discarded (REQ-APP-12).
function keep(form) {
  const now = stateOf(form);
  const unsaved = !same(now, untouched(form));
  store(DRAFT + form.dataset.draft, unsaved ? now : null);
  showUnsaved(form, unsaved);
}

function check(form, name, value) {
  const radio = [...form.querySelectorAll(`input[name="${name}"]`)].find((r) => r.value === value);
  if (radio && !radio.checked) radio.checked = true;
}

function restore(form) {
  const draft = stored(DRAFT + form.dataset.draft);
  if (draft && typeof draft === "object") {
    check(form, "stars", String(draft.stars ?? ""));
    check(form, "status", String(draft.status ?? ""));
    const notes = form.elements.notes;
    if (notes && typeof draft.notes === "string" && notes.value !== draft.notes) notes.value = draft.notes;
  }
  explain(form);
  showUnsaved(form, !same(stateOf(form), untouched(form)));
}

function discard(form) {
  store(DRAFT + form.dataset.draft, null);
  form.reset();
  explain(form);
  showUnsaved(form, false);
  say("Discarded what you hadn't saved.");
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

// --- open sections (REQ-APP-12) --------------------------------------------------------

function reopen(root) {
  for (const section of root.querySelectorAll("details[data-section]")) {
    const open = stored(OPEN + section.dataset.section);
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

// --- copying a command -----------------------------------------------------------------

async function copy(button) {
  try {
    await navigator.clipboard.writeText(button.dataset.copy);
    say(`Copied: ${button.dataset.copy}`);
  } catch {
    const code = button.parentElement.querySelector("code");
    if (code) getSelection().selectAllChildren(code);
    say("Couldn't copy it, so it is selected: press ⌘C.");
  }
}

// --- the keyboard (REQ-APP-08, REQ-APP-10) ---------------------------------------------

function playOrPause() {
  const now = player();
  if (now.current) {
    now.toggle();
    return;
  }
  const first = document.querySelector("#main [data-play]");
  if (first) now.play(itemOf(first));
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
    if (player().current) player().stop();
  }
});

// --- clicks, typing and sections -------------------------------------------------------

document.addEventListener("click", (event) => {
  const hit = (selector) => event.target.closest?.(selector);
  let found;
  if ((found = hit("[data-play]"))) player().play(itemOf(found));
  else if ((found = hit("button.play[aria-disabled=true]"))) sayWhyOff(found);
  else if ((found = hit("booth-tabs a[data-src]"))) switchTake(found);
  else if ((found = hit("[data-copy]"))) copy(found);
  else if ((found = hit("[data-insert-time]"))) insertTime(found);
  else if ((found = hit("[data-discard]"))) discard(found.form);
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
  keep(form);
}

document.addEventListener("input", onForm);
document.addEventListener("change", onForm);

// The caret in the notes, for "+ time".
document.addEventListener("focusout", (event) => {
  const box = event.target;
  if (box instanceof HTMLTextAreaElement) {
    box.dataset.caretStart = String(box.selectionStart);
    box.dataset.caretEnd = String(box.selectionEnd);
  }
});

// A save that would do nothing isn't sent: the form already says why.
document.addEventListener("submit", (event) => {
  const form = event.target;
  const save = event.submitter ?? form.querySelector("[type=submit]");
  if (save?.getAttribute("aria-disabled") === "true" || form.getAttribute("aria-busy") === "true") {
    event.preventDefault();
    event.stopImmediatePropagation();
    if (save?.getAttribute("aria-disabled") === "true") say(form.querySelector(".meaning")?.textContent ?? "");
  }
}, true);

document.addEventListener("toggle", (event) => {
  const section = event.target;
  if (section instanceof HTMLDetailsElement && section.dataset.section) {
    store(OPEN + section.dataset.section, section.open);
  }
}, true);

// --- what isn't on disk (REQ-UX-03) ---------------------------------------------------

// A sound, part or take that isn't on disk has its play button off, tied to
// a note that says why, with the command that makes it again. Pressing the
// button says it too. Coming back to Booth, to its window or its tab, looks
// again, so what was made meanwhile can be played. The look waits while
// anything Dean did is on its way, and its answer is dropped if Dean has
// moved on or done something since, so it never undoes what that showed.
const LOOK = "HX-Booth-Look-Again";
let look = null; // the look on its way: the address it asked for, and what Dean had done
let done = 0; // requests Dean's own actions started

function sayWhyOff(button) {
  say(document.getElementById(button.getAttribute("aria-describedby") ?? "")?.textContent ?? "");
}

function here() {
  return location.pathname + location.search;
}

function lookAgain() {
  if (look || document.hidden || document.querySelector("[aria-busy=true]")) return;
  if (!document.querySelector("#main [data-gone]")) return;
  look = { at: here(), done };
  htmx.ajax("GET", look.at, {
    source: "#main", target: "#main", select: "#main", swap: "outerMorph", headers: { [LOOK]: "true" },
  }).catch(() => {}).finally(() => { look = null; });
}

window.addEventListener("focus", lookAgain);
document.addEventListener("visibilitychange", lookAgain);

document.addEventListener("htmx:before:request", (event) => {
  if (!event.detail.ctx?.request?.headers?.[LOOK]) done += 1;
});

document.addEventListener("htmx:before:swap", (event) => {
  if (!event.detail.ctx?.request?.headers?.[LOOK]) return;
  if (!look || look.at !== here() || look.done !== done) event.preventDefault();
});

// --- after htmx changes the page -------------------------------------------------------

// Everything the server's HTML can't carry: drafts, open sections and which
// play buttons are playing.
function refresh(root = document) {
  for (const form of root.querySelectorAll("form[data-draft]")) restore(form);
  reopen(root);
  player()?.mark(root);
}

document.addEventListener("htmx:before:request", (event) => {
  event.target.setAttribute?.("aria-busy", "true");
});

document.addEventListener("htmx:after:request", (event) => {
  const form = event.target;
  const status = event.detail.ctx?.response?.status ?? 0;
  if (form.matches?.("form[data-draft]") && status >= 200 && status < 300) {
    store(DRAFT + form.dataset.draft, null); // saved: the draft is done with
  }
});

document.addEventListener("htmx:finally:request", (event) => {
  const elt = event.target;
  elt.removeAttribute?.("aria-busy");
  const status = event.detail.ctx?.response?.status ?? 0;
  if (elt.matches?.("form[data-draft]") && elt.isConnected && status >= 200 && status < 300) {
    elt.reset(); // the form now shows the rating that stands
    explain(elt);
    showUnsaved(elt, false);
  }
});

document.addEventListener("htmx:before:history:update", () => {
  scrolls.set(location.pathname + location.search, window.scrollY);
});

// A new view: to the top and focus on it, as a page load would; Back goes
// back to where the view was scrolled (REQ-APP-05).
document.addEventListener("htmx:after:swap", (event) => {
  const headers = event.detail.ctx?.request?.headers ?? {};
  if (headers["HX-History-Restore-Request"] || headers["HX-Boosted"]) {
    const back = Boolean(headers["HX-History-Restore-Request"]);
    window.scrollTo(0, back ? (scrolls.get(location.pathname + location.search) ?? 0) : 0);
    document.getElementById("main")?.focus({ preventScroll: true });
  }
  refresh();
});

document.addEventListener("htmx:error", (event) => {
  const { error } = event.detail;
  say(error instanceof TypeError
    ? "Booth isn't answering. Is `mph app` still running in the terminal?"
    : "Something went wrong on this page. Reload it to carry on.");
});

refresh();
