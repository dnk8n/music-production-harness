// The player bar (spec/components/companion-app.md, REQ-APP-08): one player
// for everything, which keeps playing while Dean moves between views, since
// only the view above it is swapped. Its switches, "Match loudness" and
// "Keep the playhead" (REQ-FBK-01), are kept in the browser (REQ-APP-04).
// It computes no domain fact (REQ-APP-02): each play button carries the
// volume to play at, matched and plain, worked out by mph. It also plays a
// selection of sounds (REQ-UX-12): one after another, or all at once from a
// common start, each at the level Dean set.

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

const LEAD = 0.1; // seconds from pressing "Play together" to the common start

export class BoothPlayer extends HTMLElement {
  #from = null; // where the take loading starts, when it keeps the moment
  #list = null; // sounds played one after another: { items, at, loop, missed }
  #layer = null; // sounds played together: { context, sources, gains, started, length, loop, label }
  #ticking = 0;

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
    this.audio.addEventListener("ended", () => this.#next());
    this.audio.addEventListener("playing", () => { if (this.#list) this.#list.missed = 0; });
    this.audio.addEventListener("error", () => this.#missed());
  }

  get playing() {
    if (this.#layer) return this.#layer.context.state === "running";
    return Boolean(this.current) && !this.audio.paused;
  }

  // Whether it holds anything: one sound, a list of them, or a layer.
  get holds() { return Boolean(this.current || this.#layer); }

  // Where the player is: for a take still loading, where it will start.
  get time() { return this.#from ?? (this.audio.currentTime || 0); }

  get keeps() { return Boolean(this.switches.keep); }

  // Play ``item``. The same thing again pauses or resumes it.
  play(item) {
    if (this.current && this.current.src === item.src && !this.#list) {
      this.toggle();
      return;
    }
    this.#endLayer();
    this.#list = null;
    this.#load(item);
    this.audio.play().catch(() => this.#state());
    this.#state();
  }

  // Play ``items`` one after another, each at its own level, and from the
  // first again after the last while ``loop`` (REQ-UX-12).
  playInOrder(items, loop) {
    if (!items.length) return;
    this.#endLayer();
    this.#list = { items, at: 0, loop, missed: 0 };
    this.#playListed();
  }

  #playListed() {
    const { items, at } = this.#list;
    const item = items[at];
    this.#load({ ...item, label: `${item.label} (${at + 1} of ${items.length})`, group: "", key: item.key });
    this.audio.play().catch(() => this.#state());
    this.#state();
  }

  // After a sound plays to its end: the next one in the list, if any.
  #next() {
    const list = this.#list;
    if (list && (list.at + 1 < list.items.length || list.loop)) {
      list.at = (list.at + 1) % list.items.length;
      this.#playListed();
      return;
    }
    this.#list = null;
    this.#state();
  }

  // What it holds can't be played, such as a sound that has gone from disk. The page says
  // so (REQ-APP-13), and a list goes on with its next one, unless none of them plays.
  #missed() {
    const list = this.#list;
    const item = list ? list.items[list.at] : this.current;
    if (!item) return;
    this.audio.pause(); // a browser may go on saying that it plays
    this.dispatchEvent(new CustomEvent("booth:missed", { bubbles: true, detail: item }));
    if (list && ++list.missed < list.items.length) {
      this.#next();
      return;
    }
    this.#list = null;
    this.#state();
  }

  // Play ``items`` at once, from a common start, each at its own level, and
  // round again while ``loop``. The sounds are fetched and decoded first, so
  // they all start on time. The bar follows the audio's own state: Firefox
  // starts it suspended and lets it run a moment later.
  async playTogether(items, loop, label) {
    if (!items.length) return;
    this.stop();
    const context = new AudioContext();
    const layer = { context, sources: [], gains: new Map(), started: 0, length: 0, loop, label };
    this.#layer = layer;
    context.addEventListener("statechange", () => {
      if (this.#layer === layer) this.#state();
    });
    this.#say({ label: `Loading ${label}…` });
    this.#state();
    let buffers;
    try {
      buffers = await Promise.all(items.map(async (item) => {
        const response = await fetch(item.src);
        if (!response.ok) throw new Error(`${item.label} isn't on disk now`);
        return context.decodeAudioData(await response.arrayBuffer());
      }));
    } catch (error) {
      if (this.#layer === layer) this.stop();
      throw error;
    }
    if (this.#layer !== layer) return; // stopped while loading
    layer.started = context.currentTime + LEAD;
    layer.length = Math.max(...buffers.map((buffer) => buffer.duration));
    let left = items.length;
    items.forEach((item, at) => {
      const gain = context.createGain();
      gain.gain.value = item.level;
      gain.connect(context.destination);
      const source = context.createBufferSource();
      source.buffer = buffers[at];
      source.loop = loop;
      source.connect(gain);
      source.addEventListener("ended", () => {
        left -= 1;
        if (!left && this.#layer === layer) this.stop();
      });
      source.start(layer.started);
      layer.sources.push(source);
      layer.gains.set(item.key, gain);
    });
    this.#say({ label: loop ? `${label}, looping` : label });
    this.#ticking = setInterval(() => this.#tick(), 250);
    this.#state();
  }

  // A sound's level, changed while it plays.
  level(key, level) {
    const gain = this.#layer?.gains.get(key);
    if (gain) gain.gain.value = level;
    if (this.#list) {
      for (const item of this.#list.items) if (item.key === key) item.level = level;
    }
    if (this.current?.key === key && this.current.level !== undefined) {
      this.current.level = level;
      this.#level();
    }
  }

  // Loop the sounds playing together, or the list, from now on.
  loop(on) {
    if (this.#list) this.#list.loop = on;
    if (!this.#layer) return;
    this.#layer.loop = on;
    for (const source of this.#layer.sources) source.loop = on;
  }

  #endLayer() {
    const layer = this.#layer;
    if (!layer) return;
    this.#layer = null;
    clearInterval(this.#ticking);
    for (const source of layer.sources) {
      try { source.stop(); } catch { /* not started yet */ }
    }
    layer.context.close().catch(() => {});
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
    if (this.#layer) {
      const { context } = this.#layer;
      (context.state === "running" ? context.suspend() : context.resume()).then(() => this.#state());
      return;
    }
    if (!this.current) return;
    if (this.audio.error) this.#load(this.current); // it couldn't be played: it may be there now
    if (this.audio.paused) this.audio.play().catch(() => this.#state());
    else this.audio.pause();
  }

  stop() {
    this.#endLayer();
    this.#list = null;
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
    const level = this.current.level ?? (this.switches.match ? this.current.matched : this.current.plain);
    this.audio.volume = Math.min(1, level);
  }

  #tick() {
    const layer = this.#layer;
    if (layer) { // how far the sounds playing together are, round again while they loop
      const gone = Math.max(0, layer.context.currentTime - layer.started);
      this.timeText.textContent = clock(layer.loop && layer.length ? gone % layer.length : gone);
      this.lengthText.textContent = clock(layer.length);
      this.seek.disabled = true;
      return;
    }
    const length = Number.isFinite(this.audio.duration) ? this.audio.duration : 0;
    this.timeText.textContent = clock(this.time);
    this.lengthText.textContent = clock(length);
    this.seek.max = String(length);
    this.seek.value = String(this.time);
    this.seek.disabled = !this.current || !length;
  }

  #state() {
    const playing = this.playing;
    this.toggleButton.disabled = !this.holds;
    this.stopButton.disabled = !this.holds;
    this.toggleButton.setAttribute("aria-label", playing ? "Pause" : "Play");
    this.toggleButton.firstElementChild.textContent = playing ? "❚❚" : "▶";
    this.mark();
  }
}
