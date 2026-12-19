// The player bar (spec/components/companion-app.md, REQ-APP-08): one player
// for everything, which keeps playing while Dean moves between views, since
// only the view above it is swapped. Its switches, "Match loudness" and
// "Keep the playhead" (REQ-FBK-01), are kept in the browser (REQ-APP-04).
// It computes no domain fact (REQ-APP-02): each play button carries the
// volume to play at, matched and plain, worked out by mph.

const KEY = "booth.player";

function load() {
  try {
    return { match: true, keep: false, ...JSON.parse(localStorage.getItem(KEY) || "{}") };
  } catch {
    return { match: true, keep: false };
  }
}

export function clock(seconds) {
  const whole = Math.max(0, Math.floor(seconds || 0));
  return `${Math.floor(whole / 60)}:${String(whole % 60).padStart(2, "0")}`;
}

// What a play button or take tab says to play.
export function itemOf(element) {
  const d = element.dataset;
  return {
    src: d.src,
    label: d.label || "",
    href: d.href || "",
    matched: Number.parseFloat(d.matched) || 1,
    plain: Number.parseFloat(d.plain) || 1,
    group: d.group || "",
    key: d.key || "",
  };
}

export class BoothPlayer extends HTMLElement {
  #from = null; // where the take loading starts, when it keeps the moment

  connectedCallback() {
    if (this.audio) return; // moved, not new
    this.audio = this.querySelector("[data-audio]");
    this.toggleButton = this.querySelector("[data-toggle]");
    this.stopButton = this.querySelector("[data-stop]");
    this.now = this.querySelector("[data-now]");
    this.nowPlain = this.querySelector("[data-now-plain]");
    this.idle = this.querySelector("[data-idle]");
    this.timeText = this.querySelector("[data-time]");
    this.lengthText = this.querySelector("[data-length]");
    this.seek = this.querySelector("[data-seek]");
    this.current = null;
    this.switches = load();
    for (const box of this.querySelectorAll("[data-switch]")) {
      box.checked = Boolean(this.switches[box.dataset.switch]);
      box.addEventListener("change", () => {
        this.switches[box.dataset.switch] = box.checked;
        try { localStorage.setItem(KEY, JSON.stringify(this.switches)); } catch { /* private mode */ }
        this.#level();
      });
    }
    this.toggleButton.addEventListener("click", () => this.toggle());
    this.stopButton.addEventListener("click", () => this.stop());
    this.seek.addEventListener("input", () => { this.audio.currentTime = Number(this.seek.value); });
    this.audio.addEventListener("timeupdate", () => this.#tick());
    this.audio.addEventListener("loadedmetadata", () => {
      if (this.#from !== null) this.audio.currentTime = this.#from;
      this.#from = null;
      this.#tick();
    });
    this.audio.addEventListener("play", () => this.#state());
    this.audio.addEventListener("pause", () => this.#state());
    this.audio.addEventListener("ended", () => this.#state());
  }

  get playing() { return Boolean(this.current) && !this.audio.paused; }

  // Where the player is: for a take still loading, where it will start.
  get time() { return this.#from ?? (this.audio.currentTime || 0); }

  get keeps() { return Boolean(this.switches.keep); }

  // Play ``item``. The same thing again pauses or resumes it.
  play(item) {
    if (this.current && this.current.src === item.src) {
      this.toggle();
      return;
    }
    this.#load(item);
    this.audio.play().catch(() => this.#state());
    this.#state();
  }

  // Put ``item`` in the player, ready to play from where it starts.
  cue(item) {
    if (this.current && this.current.src === item.src) return;
    this.#load(item);
    this.#state();
  }

  // With "Keep the playhead" on, a take or a part starts at the moment of the
  // take or part of its benchmark it replaces, playing or paused
  // (REQ-FBK-01); else, or after that one played to its end, from the top.
  #start(item) {
    const now = this.current;
    const same = Boolean(now?.group) && now.group === item.group && now.key !== item.key;
    return this.keeps && same && !this.audio.ended ? this.time : 0;
  }

  #load(item) {
    const at = this.#start(item);
    this.current = item;
    this.#from = at > 0 ? at : null;
    this.audio.src = item.src;
    this.#level();
    this.#say(item);
    this.#tick();
  }

  toggle() {
    if (!this.current) return;
    if (this.audio.paused) this.audio.play().catch(() => this.#state());
    else this.audio.pause();
  }

  stop() {
    this.audio.pause();
    this.audio.removeAttribute("src");
    this.audio.load();
    this.current = null;
    this.#from = null;
    this.#say(null);
    this.#tick();
    this.#state();
  }

  // Mark the buttons that play what is playing, after any swap too.
  mark(root = document) {
    for (const button of root.querySelectorAll("[data-play]")) {
      const on = Boolean(this.current) && button.dataset.src === this.current.src && !this.audio.paused;
      button.setAttribute("aria-pressed", String(on));
    }
  }

  // What is playing, linking to where it is shown when it is shown somewhere.
  #say(item) {
    this.now.hidden = !item?.href;
    this.nowPlain.hidden = !item || Boolean(item.href);
    this.idle.hidden = Boolean(item);
    if (item?.href) {
      this.now.href = item.href;
      this.now.textContent = item.label;
    } else if (item) {
      this.nowPlain.textContent = item.label;
    }
  }

  #level() {
    if (!this.current) return;
    this.audio.volume = Math.min(1, this.switches.match ? this.current.matched : this.current.plain);
  }

  #tick() {
    const length = Number.isFinite(this.audio.duration) ? this.audio.duration : 0;
    this.timeText.textContent = clock(this.time);
    this.lengthText.textContent = clock(length);
    this.seek.max = String(length);
    this.seek.value = String(this.time);
    this.seek.disabled = !this.current || !length;
  }

  #state() {
    const playing = Boolean(this.current) && !this.audio.paused;
    this.toggleButton.disabled = !this.current;
    this.stopButton.disabled = !this.current;
    this.toggleButton.setAttribute("aria-label", playing ? "Pause" : "Play");
    this.toggleButton.firstElementChild.textContent = playing ? "❚❚" : "▶";
    this.mark();
  }
}
