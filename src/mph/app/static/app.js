// Booth's page scripts (spec/components/companion-app.md): sound and input
// only (REQ-APP-02). htmx swaps the views; these add the player bar, the
// keyboard, drafts, open sections and saving a copy. They compute no domain
// fact: what a rating means and how loud a take plays come with the page.

import htmx from "/static/vendor/htmx/htmx.esm.js";
import { BoothPlayer, clock, itemOf } from "/static/player.js";

const DRAFT = "booth.draft:"; // a form's unsaved choices and notes (REQ-APP-12)
const OPEN = "booth.open:"; // which sections Dean left open (REQ-APP-12)
const PLAY_AFTER = "booth.play-after"; // the take whose Play asked for its render first (REQ-UX-08)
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

// --- forms and their drafts (REQ-APP-12) -----------------------------------------------

// What a person fills in in a form, by the names of its fields: as it is now, or as the
// page gave it. A file stays with the browser, and what is hidden is the page's own.
const NOT_FILLED_IN = new Set(["hidden", "submit", "button", "reset", "file"]);

function fieldsOf(form) {
  return [...form.elements].filter((one) => one.name && !NOT_FILLED_IN.has(one.type));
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
    const code = button.parentElement.querySelector("code");
    if (box) box.select();
    else if (code) getSelection().selectAllChildren(code);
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
  else if ((found = hit("[data-copy], [data-copy-from]"))) copy(found);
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

document.addEventListener("toggle", (event) => {
  const section = event.target;
  if (section instanceof HTMLDetailsElement && section.dataset.section) {
    store(OPEN + section.dataset.section, section.open);
  }
}, true);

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

function byItself(event) {
  return Boolean(event.target.matches?.("[data-asks]") || event.detail.ctx?.request?.headers?.[LOOK]);
}

function busy() {
  return document.querySelector("[aria-busy=true]") !== null;
}

function sayWhyOff(button) {
  say(named(button.getAttribute("aria-describedby"))?.textContent ?? "");
}

function here() {
  return location.pathname + location.search;
}

function lookAgain() {
  if (looking || document.hidden || busy()) return;
  if (!document.querySelector("#main [data-gone], #main [data-looks]")) {
    askLine(); // the view stays as it is, but long work may have started or ended elsewhere
    return;
  }
  looking = true; // the view's answer has the header's line too
  htmx.ajax("GET", here(), {
    source: "#main", target: "#main", select: "#main", swap: "outerMorph", headers: { [LOOK]: "true" },
  }).catch(() => {}).finally(() => { looking = false; });
}

window.addEventListener("focus", lookAgain);
document.addEventListener("visibilitychange", lookAgain);

// Leaving the page calls off what htmx still reads for it, which then ends quietly
// (REQ-APP-24): Firefox and Safari break such a read off as soon as another page is asked
// for, or the tab closes, and htmx logs that as an error. What Dean sent, such as a form,
// goes on as it would.
let leaving = new AbortController();

document.addEventListener("htmx:before:request", (event) => {
  const { request } = event.detail.ctx;
  if (request.method === "GET" && AbortSignal.any) request.signal = AbortSignal.any([request.signal, leaving.signal]);
});

function leave() {
  leaving.abort();
  leaving = new AbortController(); // the page may stay, when what was asked for isn't a page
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
  if (!byItself(event)) return;
  const then = asked.get(event.detail.ctx);
  if (!then || then.at !== here() || then.done !== done) event.preventDefault();
});

document.addEventListener("htmx:finally:request", (event) => {
  const form = event.target;
  const pressed = event.detail.ctx?.request?.submitter;
  form.removeAttribute?.("aria-busy");
  pressed?.removeAttribute("data-pressed");
  if (pressed?.dataset.focus) named(pressed.dataset.focus)?.focus(); // Undo, where Drop was
  if (!form.isConnected || !sent.has(event.detail.ctx)) return;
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
  const again = silent && byItself(event);
  silent = error instanceof TypeError;
  if (again) return; // it asks every second, and says so once
  say(silent
    ? "Booth isn't answering. Is `mph app` still running in the terminal?"
    : "Something went wrong on this page. Reload it to carry on.");
});

refresh();
