// Deep imports on purpose: tone's root index calls getContext() at module load, which would create
// an AudioContext as soon as this chunk is preloaded. These paths only create it inside enable().
import {
  FMSynth,
  Filter,
  Gain,
  LFO,
  Limiter,
  MembraneSynth,
  Noise,
  NoiseSynth,
  Panner,
  PolySynth,
  Reverb,
  Signal,
  Synth,
  Volume,
} from "tone/build/esm/classes.js";
import { getContext, start } from "tone/build/esm/core/Global.js";
import type { MaAudio } from "./index";

const CHIME_HZ = [659.26, 739.99, 830.61, 987.77, 1108.73];
const PENTA = [0, 2, 4, 7, 9];
const DROP_BASE_MIDI = 64;
const DUCK_GAIN = 10 ** (-12 / 20);

function midiHz(m: number): number {
  return 440 * 2 ** ((m - 69) / 12);
}

function dropHz(y: number): number {
  const steps = PENTA.length * 2;
  const i = Math.round(Math.min(1, Math.max(0, y)) * steps);
  const octave = Math.floor(i / PENTA.length);
  const degree = PENTA[i % PENTA.length] ?? 0;
  return midiHz(DROP_BASE_MIDI + octave * 12 + degree);
}

function clamp01(v: number): number {
  return Number.isFinite(v) ? Math.min(1, Math.max(0, v)) : 0;
}

function rand(a: number, b: number): number {
  return a + Math.random() * (b - a);
}

type Graph = ReturnType<typeof build>;

function build() {
  const ctx = getContext();
  const limiter = new Limiter(-8).toDestination();
  const fader = new Gain(0).connect(limiter);
  const ducker = new Gain(1).connect(fader);
  const bus = new Gain(1).connect(ducker);

  const bedFade = new Gain(0).connect(bus);
  const bedSwell = new Gain(1).connect(bedFade);
  const bedVol = new Volume(-27).connect(bedSwell);
  const bedFilter = new Filter({ type: "bandpass", frequency: 400, Q: 0.8 }).connect(bedVol);
  const noise = new Noise({ type: "pink", fadeIn: 0.5, fadeOut: 0.5 }).connect(bedFilter);
  const center = new Signal({ value: 400, units: "frequency" });
  center.connect(bedFilter.frequency);
  const sweep = new LFO({ frequency: 0.05, min: -90, max: 90 });
  sweep.connect(bedFilter.frequency);
  const swell = new LFO({ frequency: 0.031, min: 0.55, max: 1 });
  swell.connect(bedSwell.gain);

  const roomVerb = new Reverb({ decay: 2.2, preDelay: 0.02, wet: 0.35 }).connect(bus);
  const chimePan = new Panner(0).connect(roomVerb);
  const drift = new LFO({ frequency: 0.07, min: -0.35, max: 0.35 });
  drift.connect(chimePan.pan);
  const chimeHp = new Filter({ type: "highpass", frequency: 900, Q: 0.5 }).connect(chimePan);
  const chimes = new PolySynth(FMSynth, {
    harmonicity: 5.07,
    modulationIndex: 7,
    oscillator: { type: "sine" },
    envelope: { attack: 0.002, decay: 3.2, sustain: 0, release: 1.5 },
    modulation: { type: "sine" },
    modulationEnvelope: { attack: 0.002, decay: 0.5, sustain: 0, release: 0.5 },
  }).connect(chimeHp);
  chimes.maxPolyphony = 10;
  chimes.volume.value = -18;

  const pondVerb = new Reverb({ decay: 4, preDelay: 0.03, wet: 1 });
  const pondDark = new Filter({ type: "lowpass", frequency: 1200, Q: 0.5 });
  const pondReturn = new Gain(0.6).connect(bus);
  pondVerb.chain(pondDark, pondReturn);
  const pondDry = new Gain(0.8).connect(bus);
  const pondSend = new Gain(1).connect(pondVerb);
  const drops = Array.from({ length: 3 }, () => {
    const pan = new Panner(0).fan(pondDry, pondSend);
    const pluck = new Synth({
      oscillator: { type: "sine" },
      envelope: { attack: 0.002, decay: 0.16, sustain: 0, release: 0.08 },
      volume: -14,
    }).connect(pan);
    const ping = new Synth({
      oscillator: { type: "triangle" },
      envelope: { attack: 0.004, decay: 0.9, sustain: 0, release: 0.3 },
      volume: -28,
    }).connect(pan);
    return { pan, pluck, ping };
  });

  const knockSend = new Gain(0.25).connect(roomVerb);
  const knockBus = new Gain(1).fan(bus, knockSend);
  const thump = new MembraneSynth({
    pitchDecay: 0.025,
    octaves: 2,
    oscillator: { type: "sine" },
    envelope: { attack: 0.001, decay: 0.14, sustain: 0, release: 0.05 },
    volume: -14,
  }).connect(knockBus);
  const tockFilter = new Filter({ type: "bandpass", frequency: 1600, Q: 2.5 }).connect(knockBus);
  const tock = new NoiseSynth({
    noise: { type: "white" },
    envelope: { attack: 0.001, decay: 0.035, sustain: 0, release: 0.02 },
    volume: -16,
  }).connect(tockFilter);

  return {
    ctx,
    fader,
    ducker,
    bedFade,
    bedVol,
    noise,
    center,
    lfos: [sweep, swell, drift],
    chimes,
    drops,
    thump,
    tock,
  };
}

export function createAudio(): MaAudio {
  let g: Graph | null = null;
  let on = false;
  let pending: Promise<boolean> | null = null;
  let ducked = false;
  let wind = 0.2;
  let tick: ReturnType<typeof setInterval> | undefined;
  let knockTimer: ReturnType<typeof setTimeout> | undefined;
  let sleepTimer: ReturnType<typeof setTimeout> | undefined;
  let lastDrop = 0;
  let lastGust = 0;
  let dropVoice = 0;

  function strike(graph: Graph, time: number, velocity: number) {
    const hz = CHIME_HZ[Math.floor(Math.random() * CHIME_HZ.length)] ?? 659.26;
    graph.chimes.triggerAttackRelease(hz * rand(0.997, 1.003), 3, time, clamp01(velocity));
  }

  function knockAt(graph: Graph, time: number, velocity: number) {
    graph.thump.triggerAttackRelease(180, 0.1, time, velocity);
    graph.tock.triggerAttackRelease(0.04, time, velocity * 0.8);
    graph.thump.triggerAttackRelease(176, 0.06, time + 0.12, velocity * 0.35);
    graph.tock.triggerAttackRelease(0.02, time + 0.12, velocity * 0.25);
  }

  function scheduleKnock() {
    knockTimer = setTimeout(
      () => {
        if (!on || !g) return;
        knockAt(g, g.ctx.now(), 0.8);
        scheduleKnock();
      },
      rand(36_000, 48_000),
    );
  }

  function stopSchedulers() {
    clearInterval(tick);
    clearTimeout(knockTimer);
    tick = undefined;
    knockTimer = undefined;
  }

  async function turnOn(): Promise<boolean> {
    const ctx = getContext();
    await start();
    if (ctx.state !== "running") return false;
    g ??= build();
    const graph = g;
    clearTimeout(sleepTimer);
    const now = graph.ctx.now();
    if (graph.noise.state !== "started") graph.noise.start(now);
    for (const lfo of graph.lfos) if (lfo.state !== "started") lfo.start(now);
    graph.ducker.gain.setValueAtTime(ducked ? DUCK_GAIN : 1, now);
    graph.fader.gain.cancelScheduledValues(now);
    graph.fader.gain.rampTo(1, 0.3, now);
    graph.bedFade.gain.cancelScheduledValues(now);
    graph.bedFade.gain.setValueAtTime(0, now);
    graph.bedFade.gain.rampTo(1, 4, now);
    applyWind(graph, 0.01);
    on = true;
    stopSchedulers();
    tick = setInterval(() => {
      if (!on || !g) return;
      if (Math.random() < 0.01 + 0.2 * wind ** 1.5) {
        strike(g, g.ctx.now() + rand(0, 0.12), rand(0.15, 0.25 + 0.4 * wind));
      }
    }, 250);
    scheduleKnock();
    return true;
  }

  function applyWind(graph: Graph, ramp: number) {
    graph.bedVol.volume.rampTo(-30 + 16 * wind, ramp);
    graph.center.rampTo(300 + 600 * wind, ramp);
  }

  return {
    get enabled() {
      return on;
    },
    enable() {
      if (on) return Promise.resolve(true);
      pending ??= turnOn()
        .catch(() => false)
        .finally(() => {
          pending = null;
        });
      return pending;
    },
    disable() {
      on = false;
      stopSchedulers();
      if (!g) return;
      const graph = g;
      const now = graph.ctx.now();
      graph.fader.gain.cancelScheduledValues(now);
      graph.fader.gain.rampTo(0, 1, now);
      clearTimeout(sleepTimer);
      sleepTimer = setTimeout(() => {
        if (on) return;
        const t = graph.ctx.now();
        graph.noise.stop(t);
        for (const lfo of graph.lfos) lfo.stop(t);
      }, 1200);
    },
    drop(x, y) {
      if (!on || !g) return;
      const ms = performance.now();
      if (ms - lastDrop < 80) return;
      lastDrop = ms;
      const voice = g.drops[dropVoice];
      dropVoice = (dropVoice + 1) % g.drops.length;
      if (!voice) return;
      const t = g.ctx.now();
      const hz = dropHz(y);
      voice.pan.pan.setValueAtTime((clamp01(x) * 2 - 1) * 0.7, t);
      voice.pluck.triggerAttackRelease(hz * 0.82, 0.12, t, 0.9);
      voice.pluck.frequency.exponentialRampTo(hz * 1.08, 0.05, t);
      voice.ping.triggerAttackRelease(hz * 2, 0.4, t + 0.015, 0.6);
    },
    gust(strength) {
      if (!on || !g) return;
      const ms = performance.now();
      if (ms - lastGust < 300) return;
      lastGust = ms;
      const s = clamp01(strength);
      const n = 2 + Math.round(2 * s);
      let t = g.ctx.now();
      for (let i = 0; i < n; i++) {
        strike(g, t, (0.2 + 0.6 * s) * rand(0.7, 1));
        t += rand(0.06, 0.22);
      }
    },
    setWind(level) {
      wind = clamp01(level);
      if (on && g) applyWind(g, 1.5);
    },
    duck(next) {
      ducked = next;
      if (!g) return;
      const now = g.ctx.now();
      g.ducker.gain.cancelScheduledValues(now);
      g.ducker.gain.rampTo(next ? DUCK_GAIN : 1, next ? 1 : 2, now);
    },
    knock() {
      if (on && g) knockAt(g, g.ctx.now(), 0.8);
    },
    preload() {},
  };
}
