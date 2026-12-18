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
    this.audio.addEventListener("loadedmetadata", () => this.#tick());
    this.audio.addEventListener("play", () => this.#state());
    this.audio.addEventListener("pause", () => this.#state());
    this.audio.addEventListener("ended", () => this.#state());
  }

  get playing() { return Boolean(this.current) && !this.audio.paused; }

  get time() { return this.audio.currentTime || 0; }

  // Play ``item``. The same thing again pauses or resumes it. Switching
  // between takes of one benchmark keeps the moment when asked to.
  play(item) {
    if (this.current && this.current.src === item.src) {
      this.toggle();
      return;
    }
    const keep = this.switches.keep && this.playing && this.current.group
      && this.current.group === item.group && this.current.key !== item.key;
    const at = keep ? this.audio.currentTime : 0;
    this.current = item;
    this.audio.src = item.src;
    this.#level();
    if (at) {
      this.audio.addEventListener("loadedmetadata", () => { this.audio.currentTime = at; }, { once: true });
    }
    this.audio.play().catch(() => this.#state());
    this.#say(item);
    this.#state();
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
    this.timeText.textContent = clock(this.audio.currentTime);
    this.lengthText.textContent = clock(length);
    this.seek.max = String(length);
    this.seek.value = String(this.audio.currentTime || 0);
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
