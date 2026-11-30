let ctx: AudioContext | null = null;
let master: GainNode | null = null;
let muted = false;

function tone(f: number, d: number, type: OscillatorType = 'sine', v = 0.12, when = 0, to?: number) {
  if (!ctx || !master) return;
  const t = ctx.currentTime + when;
  const o = ctx.createOscillator();
  const g = ctx.createGain();
  o.type = type;
  o.frequency.setValueAtTime(f, t);
  if (to) o.frequency.exponentialRampToValueAtTime(to, t + d);
  g.gain.setValueAtTime(0.0001, t);
  g.gain.exponentialRampToValueAtTime(v, t + 0.01);
  g.gain.exponentialRampToValueAtTime(0.0001, t + d);
  o.connect(g);
  g.connect(master);
  o.start(t);
  o.stop(t + d + 0.05);
}

function noise(d: number, v: number, f0: number, f1: number) {
  if (!ctx || !master) return;
  const t = ctx.currentTime;
  const n = Math.floor(ctx.sampleRate * d);
  const buf = ctx.createBuffer(1, n, ctx.sampleRate);
  const data = buf.getChannelData(0);
  for (let i = 0; i < n; i++) data[i] = Math.random() * 2 - 1;
  const src = ctx.createBufferSource();
  src.buffer = buf;
  const flt = ctx.createBiquadFilter();
  flt.type = 'bandpass';
  flt.frequency.setValueAtTime(f0, t);
  flt.frequency.exponentialRampToValueAtTime(f1, t + d);
  const g = ctx.createGain();
  g.gain.setValueAtTime(v, t);
  g.gain.exponentialRampToValueAtTime(0.0001, t + d);
  src.connect(flt);
  flt.connect(g);
  g.connect(master);
  src.start(t);
}

function hum() {
  if (!ctx || !master) return;
  const g = ctx.createGain();
  g.gain.value = 0.018;
  g.connect(master);
  for (const f of [55, 55.7, 110.3]) {
    const o = ctx.createOscillator();
    o.type = 'sine';
    o.frequency.value = f;
    o.connect(g);
    o.start();
  }
}

export function initAudio() {
  if (ctx) {
    ctx.resume();
    return;
  }
  try {
    ctx = new AudioContext();
    master = ctx.createGain();
    master.gain.value = muted ? 0 : 0.55;
    master.connect(ctx.destination);
    hum();
  } catch {}
}

export function setMuted(m: boolean) {
  muted = m;
  if (ctx && master) master.gain.setTargetAtTime(m ? 0 : 0.55, ctx.currentTime, 0.05);
}

export const sfx = {
  open: () => {
    tone(520, 0.09, 'triangle', 0.07, 0, 780);
  },
  close: () => {
    tone(780, 0.09, 'triangle', 0.06, 0, 480);
  },
  select: () => {
    tone(880, 0.06, 'square', 0.04);
    tone(1320, 0.08, 'square', 0.035, 0.05);
  },
  chip: () => tone(1500, 0.03, 'square', 0.025),
  route: () => {
    [523, 659, 784, 1047].forEach((f, i) => tone(f, 0.16, 'triangle', 0.08, i * 0.07));
  },
  cancel: () => {
    tone(620, 0.12, 'sawtooth', 0.04, 0, 260);
  },
  arrive: () => {
    [523, 659, 784, 1047].forEach((f) => tone(f, 1.1, 'sine', 0.07));
    tone(1568, 0.9, 'triangle', 0.04, 0.12);
  },
  teleport: () => {
    noise(0.55, 0.28, 300, 4200);
    tone(180, 0.5, 'sine', 0.1, 0, 900);
  },
  preview: () => {
    tone(300, 0.5, 'sawtooth', 0.04, 0, 1200);
  },
  step: (sprint: boolean) => noise(0.07, sprint ? 0.1 : 0.06, 260, 140),
  intro: () => {
    noise(2.4, 0.12, 120, 2200);
    tone(80, 2.2, 'sine', 0.12, 0, 220);
  },
};
