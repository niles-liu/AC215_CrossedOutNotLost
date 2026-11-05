export const PATH_LENGTH = 64;
export const DROP_LENGTH = 8;

export interface InputState {
  x: number;
  y: number;
  vx: number;
  vy: number;
  down: boolean;
  inside: boolean;
  lastActive: number;
  path: Float32Array;
  pathCount: number;
  pathHead: number;
  drops: Float32Array;
  dropCount: number;
  dropHead: number;
  dropTotal: number;
  listeners: Set<(kind: "down" | "up" | "move" | "drop", x: number, y: number) => void>;
}

export function createInput(): InputState {
  return {
    x: 0.5,
    y: 0.5,
    vx: 0,
    vy: 0,
    down: false,
    inside: false,
    lastActive: performance.now(),
    path: new Float32Array(PATH_LENGTH * 2),
    pathCount: 0,
    pathHead: 0,
    drops: new Float32Array(DROP_LENGTH * 3),
    dropCount: 0,
    dropHead: 0,
    dropTotal: 0,
    listeners: new Set(),
  };
}

export function addDrop(input: InputState, x: number, y: number, time: number) {
  const i = input.dropHead * 3;
  input.drops[i] = x;
  input.drops[i + 1] = y;
  input.drops[i + 2] = time;
  input.dropHead = (input.dropHead + 1) % DROP_LENGTH;
  input.dropCount = Math.min(DROP_LENGTH, input.dropCount + 1);
  input.dropTotal += 1;
  for (const l of input.listeners) l("drop", x, y);
}

function pushPath(input: InputState, x: number, y: number) {
  const i = input.pathHead * 2;
  input.path[i] = x;
  input.path[i + 1] = y;
  input.pathHead = (input.pathHead + 1) % PATH_LENGTH;
  input.pathCount = Math.min(PATH_LENGTH, input.pathCount + 1);
}

export function clearPath(input: InputState) {
  input.pathCount = 0;
  input.pathHead = 0;
}

export function attachInput(input: InputState, now: () => number): () => void {
  let lastT = now();
  let lastX = input.x;
  let lastY = input.y;
  let downX = 0;
  let downY = 0;
  let moved = 0;

  const norm = (e: PointerEvent): [number, number] => [
    e.clientX / window.innerWidth,
    1 - e.clientY / window.innerHeight,
  ];

  const onMove = (e: PointerEvent) => {
    const [x, y] = norm(e);
    const t = now();
    const dt = Math.max(1, t - lastT) / 1000;
    input.vx = (x - lastX) / dt;
    input.vy = (y - lastY) / dt;
    input.x = x;
    input.y = y;
    input.inside = true;
    input.lastActive = t;
    lastX = x;
    lastY = y;
    lastT = t;
    if (input.down) {
      moved += Math.hypot(x - downX, y - downY);
      pushPath(input, x, y);
    }
    for (const l of input.listeners) l("move", x, y);
  };
  const onDown = (e: PointerEvent) => {
    if (!e.isPrimary) return;
    const [x, y] = norm(e);
    input.x = x;
    input.y = y;
    input.down = true;
    input.lastActive = now();
    downX = x;
    downY = y;
    moved = 0;
    for (const l of input.listeners) l("down", x, y);
  };
  const onUp = (e: PointerEvent) => {
    if (!input.down) return;
    const [x, y] = norm(e);
    input.down = false;
    input.lastActive = now();
    if (moved < 0.01) addDrop(input, x, y, now() / 1000);
    for (const l of input.listeners) l("up", x, y);
  };
  const onLeave = () => {
    input.inside = false;
    input.vx = 0;
    input.vy = 0;
  };
  const onScroll = () => {
    input.lastActive = now();
  };
  const opts = { passive: true } as const;
  window.addEventListener("pointermove", onMove, opts);
  window.addEventListener("pointerdown", onDown, opts);
  window.addEventListener("pointerup", onUp, opts);
  window.addEventListener("pointercancel", onUp, opts);
  window.addEventListener("scroll", onScroll, opts);
  window.addEventListener("keydown", onScroll, opts);
  document.addEventListener("pointerleave", onLeave);
  return () => {
    window.removeEventListener("pointermove", onMove);
    window.removeEventListener("pointerdown", onDown);
    window.removeEventListener("pointerup", onUp);
    window.removeEventListener("pointercancel", onUp);
    window.removeEventListener("scroll", onScroll);
    window.removeEventListener("keydown", onScroll);
    document.removeEventListener("pointerleave", onLeave);
  };
}
