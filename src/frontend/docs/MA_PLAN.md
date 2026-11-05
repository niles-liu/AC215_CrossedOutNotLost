# 間 — Ma: a plan for a beautiful, useless page

A single route in the existing frontend that does nothing. No content, no task, no call to
action. It exists so that every drag, click and scroll feels like water finding its level.
This document is the full plan: concept, design system, motion system, scene storyboard,
architecture, library pins, budgets, phasing and the checklist that decides when it is done.

Research basis: a 24-source, 113-claim sweep run on 2026-11-04 with 25 claims adversarially
verified (21 confirmed, 4 refuted). Engineering claims below are the confirmed ones. Design
claims (aesthetic principles, palette, type) did not go through verification and rest on
secondary sources plus judgment; they are marked **[design]**. Refuted claims are listed in
§12 so nobody re-introduces them.

---

## 0. Status (2026-11-04, branch `ma-serene`)

Built. All seven scenes, the engine, scroll, sound and fonts are implemented under
`src/frontend/src/ma/` and reachable at `#/ma`. Rendered headlessly in Chrome (SwiftShader) in
both themes with no shader or console errors; the full checklist in §15 still needs a pass on
real hardware and with a screen reader. Known gaps against this plan:

- The `#/ma` chunk is 101 kB gzipped against the 95 kB budget (motion + lenis + fluid + scenes).
- Touch drags in the ink scene scroll instead of combing, so phones get taps and scroll there.
- Scene 2 keeps strokes in uniforms rather than the `uPrev` feedback target, because the
  composite pass needs the target's alpha.
- The seal is driven by `q`, not by CSS `animation-trigger`, since the layers are fixed overlays
  outside the scroll flow.
- The wind bed's gain range may be close to inaudible and wants tuning by ear.

---

## 1. Concept

**Name:** 間 (ma). The page is the interval, not the content.

**Thesis.** Kenya Hara distinguishes MUJI's *emptiness* from minimalism: emptiness is not
subtraction, it is a receptacle the viewer fills. **[design]** Takuma Kakehi's reading of ma is
"the interval designed, not cut". **[design]** Naoto Fukasawa's *without thought* attaches design
to gestures people already make, so no control demands attention. **[design]** Those three ideas
are the whole brief:

1. **Nothing to accomplish.** No buttons with verbs. No progress. No end state that rewards you.
2. **Every gesture is already a gesture.** Scroll, drag and click are the only inputs, and the
   page answers them the way a pond answers a stone.
3. **Emptiness is composed.** Whitespace is set with the same care as type. Pauses are timed.

**Seven scenes**, entered by continuous scroll, each a different Japanese quiet: ink on water,
raked sand, a vertical poem, a paper screen, falling petals, a water-harp, and the moon.

**What "useless" means in practice.** No analytics, no sign-up, no links out, no text longer than
a haiku, no state that persists between visits except the audio opt-in.

---

## 2. Principles translated into rules

| Principle | What it means here | Concrete rule |
|---|---|---|
| 間 ma (interval) | Space and pause are material | Min 24vh between scene anchors; every state change has a ≥ 240 ms pause before anything else moves |
| 侘寂 wabi-sabi | Imperfection, materials | Paper grain, slightly uneven margins (asymmetric `clamp()` padding), nothing pixel-symmetric |
| 渋い shibui | Restraint that rewards attention | One accent color used once per scene at most; hover reveals, never shouts |
| 簡素 kanso | Simplicity of means | Fragment-shader quads only, no 3D meshes in v1; ≤ 4 fonts files; no icon library |
| 幽玄 yūgen | Depth, suggestion | Mist and translucency hide more than they show; things arrive from fog |
| 物の哀れ mono no aware | Transience | Ink fades, petals fall, the moon sets; nothing can be kept |
| 静寂 seijaku | Stillness | Idle for 8 s and all motion decays to a still frame; the page is allowed to stop |
| 自然 shizen | Naturalness | Physical springs carry gesture velocity; no overshoot, no bounce |

Density is also Japanese (Kakehi's Shibuya point) **[design]**, so one scene, the petals, is
allowed to be full. Everything else is sparse.

---

## 3. Color system

Hex values for traditional Japanese colors are screen approximations of pigments and dyes, and
published lists disagree (≈250 to 519 named colors; Wikipedia and nipponcolors differ on several).
Treat every value as an interpretation and keep the name next to it. **[design]**

### Tokens (light, "washi")

```css
:root {
  /* paper */
  --ma-paper:        #F3EEE4; /* interpretation of 生成り kinari, unbleached */
  --ma-paper-deep:   #E9E2D4; /* shadow side of the sheet */
  /* ink */
  --ma-sumi:         #27221F; /* 墨色 sumi-iro, warm near-black; never #000 */
  --ma-sumi-wash:    #27221F; /* used at 6–18% alpha for washes */
  /* hundred greys 百鼠 */
  --ma-gin-nezumi:   #97867C; /* 銀鼠 */
  --ma-rikyu-nezumi: #656255; /* 利休鼠 */
  --ma-ai-nezumi:    #5C544E; /* 藍鼠 */
  --ma-su-nezumi:    #6E5F57; /* 素鼠 */
  --ma-shiro-nezumi: #B9A193; /* 白鼠 */
  /* accents, one per scene */
  --ma-shu:          #FF3500; /* 朱 cinnabar: the seal only, ≤ 12px */
  --ma-byakuroku:    #A5BA93; /* 白緑: moss on stones */
  --ma-mizu:         #86ABA5; /* 水色: water */
  --ma-sakura:       #FCC9B9; /* 桜色: petals */
  --ma-fuji:         #89729E; /* 藤色: dusk */
  --ma-kuchiba:      #D57835; /* 朽葉: the shōji lantern */
}
```

### Dark ("yoru", night)

Not an inversion. The sheet becomes indigo-black and the ink becomes the paper.

```css
--ma-paper: #1B2024;  /* a darkened 藍色 ai-iro reading */
--ma-paper-deep: #141A1E;
--ma-sumi: #E9E2D4;
--ma-fuji: #A995BC;  /* lifted so the dusk still reads */
```

Both themes must pass AA for the few words shown (sumi on paper ≈ 13:1; greys are for
decoration, never for text under 24px).

### Rules

- Washes are alpha, not lighter greys, so the paper grain shows through.
- The seal (落款) in shu red appears once, bottom-right of the last scene, 10px square.
- No gradients between hues. Gradients are only paper → paper-deep.
- Use the Japanese Color Atlas palette builder to export the token file if the set changes.

---

## 4. Typography

### Families (self-hosted via Fontsource, subset before shipping)

| Role | Family | Package | Why |
|---|---|---|---|
| Japanese display (poem, scene titles) | Shippori Mincho | `@fontsource/shippori-mincho@5.3.0` | Classical mincho with calm counters |
| Japanese small (captions, the seal) | Zen Kaku Gothic New | `@fontsource/zen-kaku-gothic-new@5.3.1` | Neutral, pairs with mincho |
| Latin display | Cormorant Garamond | `@fontsource/cormorant-garamond@5.3.0` | Wide, low contrast enough to sit beside kanji; a narrow Latin looks pinched next to kanji **[design]** |
| Latin small | system-ui | none | Zero cost |

**Weight budget.** Japanese fonts carry 2,000 to 12,000 kanji and exceed 2 MB per file. The page
shows at most ~60 distinct Japanese characters, so subset to exactly those with `pyftsubset`
(fonttools) or glyphhanger at build time and ship ≤ 40 kB per Japanese face. Fontsource's own
unicode-range splits are the fallback if subsetting is skipped, never the full file.

**Stack order.** List the Latin family first so ASCII never renders in the Japanese font's
widths; list each Japanese family under both its English and Japanese names.

### Metrics (Japanese)

- Body (there is almost none): ≥ 12px, line-height 150%, letter-spacing 0.05em.
- Line length: 15–40 characters horizontal, 20–38 vertical.
- Justify Japanese runs; no inter-word spaces means no rivers.
- Set `lang="ja"` on every Japanese element so glyph selection and line-breaking are correct.

### Vertical text (tategaki) — verified

```css
.poem {
  writing-mode: vertical-rl;      /* Japanese columns run right to left */
  text-orientation: mixed;        /* default: kana/kanji upright, Latin rotated 90° cw */
}
.poem .date { text-orientation: upright; }   /* keeps digits upright, does NOT make them fullwidth */
.poem .year { text-combine-upright: all; }   /* 縦中横: "26" set as one upright block */
```

`vertical-lr` is for Mongolian and `sideways-*` is rarely right for CJK. `text-orientation`
is Baseline since 2020.

### Latin metrics

- Display 400 weight, tracking +0.02em, never bold.
- Nothing above 48px. Scale: 12 / 14 / 18 / 28 / 44.

---

## 5. Layout and composition

- One column, full-bleed canvas behind, DOM text above. No cards, no borders, no lines.
- **Asymmetric padding** via `clamp(24px, 5vw, 64px)` on one side and `clamp(32px, 8vw, 128px)`
  on the other, swapping sides per scene (odd scenes lean left, even lean right). **[design]**
- **Tatami proportion** (1:2) for the one rectangle that exists, the shōji screen. **[design]**
- A scene is one viewport tall on desktop and 100svh on mobile, with a 24vh gap of pure paper
  between scenes. The gaps are ma; nothing happens in them, which is the point.
- Text is placed on thirds, never centered, except the final moon.
- Mobile: same scenes, no hover states, drag thresholds doubled, DPR capped at 1.5.

---

## 6. Motion system (verified against Motion docs on 2026-11-04)

Library: **`motion@14.9.1`** (`motion/react`). The docs-verified behaviors used here: three
transition types (tween, spring, inertia); physical springs carry gesture velocity; duration
springs take `visualDuration` + `bounce` on a -1..1 scale where 0 is critically damped and
negative is overdamped (quick start, slow settle, **no overshoot**); `visualDuration` overrides
`duration` and lets a spring line up with time-based tweens; setting stiffness/damping/mass
overrides bounce and duration. Duration springs can be pre-compiled to CSS `linear()` so the
cheap transitions ship as CSS. These behaviors were checked against the live motion.dev docs
(which describe the current release) and the 12.x typings; negative bounce is a Motion-era
feature, so never downgrade below 12.

### Tokens — `src/ma/motion/tokens.ts`

```ts
export const spring = {
  settle: { type: "spring", visualDuration: 0.6, bounce: 0 },        // UI state changes
  breath: { type: "spring", visualDuration: 1.2, bounce: -0.2 },     // reveals, fades
  drift:  { type: "spring", visualDuration: 2.4, bounce: -0.4 },     // ambient drift, moon
  // physical: used for anything that follows the pointer, so velocity carries over
  hand:   { type: "spring", stiffness: 60, damping: 20, mass: 1 },   // ζ ≈ 1.29, overdamped
  water:  { type: "spring", stiffness: 30, damping: 14, mass: 1.2 }, // ζ ≈ 1.17, slower
} as const;

export const tween = {
  enter: { duration: 1.0, ease: [0.22, 1, 0.36, 1] },  // quint-out, no bounce
  exit:  { duration: 0.8, ease: [0.64, 0, 0.78, 0] },  // quint-in
  hover: { duration: 0.24, ease: "easeOut" },
} as const;

export const inertia = {
  release: { type: "inertia", power: 0.6, timeConstant: 500, bounceStiffness: 80, bounceDamping: 30 },
} as const;

export const pause = { beat: 0.24, rest: 0.8, idleStill: 8 } as const; // seconds
```

Damping ratio ζ = damping / (2·√(stiffness·mass)); keep every physical spring at ζ ≥ 1 so
nothing overshoots. A unit test asserts this for every entry in `spring`.

### Rules

- **Minimum visible duration 300 ms**, except hover (240 ms). Nothing snaps.
- **Drag release** always goes through `inertia` with `modifyTarget` snapping to the nearest rest
  position (shōji open/closed, stone at a grid of rest points).
- **Pointer following** uses `hand` so the element lags the pointer by a breath instead of
  sticking to it.
- **Scroll-linked values** are smoothed: `useSpring(useScroll().scrollYProgress, { stiffness: 40, damping: 20 })`.
- **Animate only `transform` and `opacity`** on DOM elements, and keep filter/blur effects inside
  the shader where they are free. (The compositor-only list is not formally just those two
  properties, but these two are the safe set.)
- **Ration layer promotion.** Every promoted layer costs memory and GPU texture upload, and on
  constrained devices the cost outweighs the benefit. Only the canvas, the shōji panel and the
  three stones get `will-change`; nothing else.
- `MotionConfig reducedMotion="user"` at the route root.

---

## 7. Scroll

Library: **`lenis@1.3.27`** (≥ 1.3.26 required).

- Lenis moves the **native** scroll position, so Motion's `useScroll` / `scroll()` and CSS
  scroll-driven animations keep working, as do anchors, `position: sticky` and screen readers.
- Integrate through Motion's frame loop, not Lenis's own RAF:

```ts
const lenis = new Lenis({ autoRaf: false, lerp: 0.07, wheelMultiplier: 0.8 });
frame.setup((t) => lenis.raf(t.timestamp), true);   // setup, NOT update
```

  Motion reads scroll in its `read` step; `update` runs after `read`, so driving Lenis from
  `update` leaves every main-thread scroll animation one frame behind.
- **Reduced motion is built in.** From 1.3.26 `respectReducedMotion` defaults to true: lerp is
  forced to 1, programmatic scrolls become instant, the preference is read live, and the instance
  keeps running so canvas/DOM sync survives. Do not destroy Lenis under reduced motion (older
  guides do). Read `lenis.prefersReducedMotion` to adapt the custom pieces.
- **Caveats to design around.** Wheel scrolling runs on the main thread, so a long task stalls the
  scroll and everything linked to it (keep shader uploads off the main thread's hot path and the
  JS per frame tiny). Lenis does not support CSS scroll-snap, which is fine: snapping is done by
  the fractional-scroll trick below.

### Scene progression: continuous, never hijacked (from the taotajima.jp teardown)

Accumulate scroll into one float `p`. `Math.floor(p)` is the current scene, `fract(p)` is the
transition progress fed to the shader as a uniform. Any amount or speed of scrolling is honored
immediately. After input stops, `p` eases toward the nearest integer each frame
(`p += (round(p) - p) * 0.03`), so scenes settle without ever blocking input. Only two scenes are
visible at once, so the transition shader needs two samplers.

### CSS scroll-driven vs scroll-triggered — verified distinction

- **Scroll-driven** (`animation-timeline: scroll()` / `view()`): progress is bound to scroll
  position; faster scrolling means faster animation; duration and delay are ignored. Use for the
  cheap parallax of the poem's columns and the paper-deep gradient shift. Firefox needs a
  non-zero `animation-duration` (1 ms).
- **Scroll-triggered** (`animation-trigger` + `timeline-trigger`): time-based animations that
  play, pause or reverse when an element crosses an offset and always run for their full duration.
  Chrome 145+ only. Use for the seal's appearance, gated:

```css
@supports (timeline-trigger-name: --seal) {
  .seal { animation-trigger: --seal play-forwards play-backwards; }
  .scene-7 { timeline-trigger: --seal view() contain 25% contain 75%; }
}
```

  Fallback is an IntersectionObserver that sets a class.

---

## 8. Gesture grammar

Library for drag: Motion's own `drag` props cover v1. `@use-gesture/react@10.3.1` is held in
reserve for pinch and multi-touch in the sand scene if Motion's gestures prove limiting.

| Input | Meaning everywhere | Response |
|---|---|---|
| Scroll | Time passing | Scene progression (§7), shader `uTime` advances faster while scrolling |
| Drag on canvas | A hand through water / sand | Fluid splat along the path, raking lines; release leaves inertia in the fluid |
| Drag on object | Moving a thing | `hand` spring follows, `inertia` on release, snaps to rest |
| Click/tap | A drop | One ripple at the point, one note; a 240 ms pause before anything else |
| Hover (desktop) | Breath on glass | 240 ms opacity to 0.08 wash under the pointer; never a cursor change except `grab` on draggables |
| Idle 8 s | Stillness | Motion decays to a still frame; a single touch wakes it over 1.2 s |
| Keyboard | Equivalent | Arrow keys move the focused stone/shōji by 8px steps with the same springs; Enter drops a stone |

No double-click, no long-press, no right-click behaviors. The browser's own gestures (back
swipe, pull-to-refresh) are never prevented.

---

## 9. Visual engine

### Decision: one raw WebGL2 full-screen quad, no three.js in v1

Every effect in the storyboard is a fragment shader on a camera-filling plane (the taotajima
"fold" is exactly that: no 3D, one quad, a fragment shader). A ~150-line quad renderer
(`src/ma/gl/quad.ts`: context, compile, uniforms, ping-pong framebuffers, resize with DPR cap)
replaces `three@0.187` + `@react-three/fiber@9.8.2` (≈150 kB gzipped). R3F comes back only if a
later version wants real meshes. `@funtech-inc/use-shader-fx` is **not** used: its hook roster
could not be verified, it is stale (last publish 2025-04-07, pinned to older three), and its
peer set does not match R3F 9.

One `<canvas>` for the whole route, `position: fixed`, shared across scenes; each scene is a
program and the transition mixes the two active programs' outputs.

### Effects and their sources

| Effect | Technique | Tuning |
|---|---|---|
| Suminagashi ink | **`webgl-fluid-enhanced@0.8.0`**, the maintained wrapper of PavelDoGreat's MIT WebGL-Fluid-Simulation (WebGL2 with WebGL1 half-float fallback, runs on mobile). Pointer = splat. | Defaults are the neon look (SIM 128, DYE 1024/512 mobile, density dissipation 1, velocity dissipation 0.2, curl 30, pressure 0.8 × 20 Jacobi iterations, splat radius 0.25, force 6000, bloom + sunrays + colorful on). For ink: dissipation 0.15 / 0.05 (lingers), curl 4, splat radius 0.12, force 900, bloom/sunrays/colorful **off**, back color = paper, SIM 96, DYE 512 (mobile 64/256). The ink-wash reading is editorial, not a repo claim; tune by eye. |
| Mist, smoke, marbled wash | Two-level fBM domain warp (Quilez): `q = (fbm(p), fbm(p+(5.2,1.3)))`, `r = (fbm(p+4q+(1.7,9.2)), fbm(p+4q+(8.3,2.8)))`, `out = fbm(p+4r)`. Offsets are arbitrary decorrelation seeds; the 4.0 is the knob. | ≈3× a plain fBm; run at half resolution and upscale. 5 octaves max. |
| Raked sand | Height field = sin along a drag-path distance field + fBm grain; shaded with a normal from `dFdx/dFdy` and a low sun. | Path stored as up to 64 points in a uniform array; older paths decay. |
| Water ripples (suikinkutsu) | Analytic rings: `sin(d·k − t·ω)·exp(−d·a)·exp(−t·b)` summed over ≤ 8 live drops. No fluid solve needed. | k 40, ω 6, a 3, b 0.6 |
| Paper grain | Static blue-noise texture (64 kB PNG) multiplied at 4% over everything. | Tiled, never scaled with DPR |
| Petals | Canvas-2D? No: instanced points in the same GL context, 400 sprites, simplex-driven drift (`simplex-noise@4.0.3` on CPU for 400 is fine). | Wind = pointer velocity low-passed |
| Shōji light | DOM panel with `backdrop-filter`? No: paint-heavy. Translucency is faked in the shader (lantern glow behind, panel alpha), and the DOM panel is only a transparent drag surface. | |
| Fold transition | Two samplers, mix by `slideProgress·X − uv.y·Y + uv.x·Z + W`, both textures offset vertically by progress. | Per the taotajima teardown |

Marbling by a true fluid solver blurs edges (Stable Fluids) and the sharper BiMocq2 solver has
unsolved real-time cost; the closed-form "Mathematical Marbling" ink-drop transform is the cheap
alternative if a crisper marble is wanted later.

### Budget

- DPR: `min(devicePixelRatio, 1.5)`; 2.0 only when a 1-second probe measures ≥ 55 fps.
- Target 60 fps on a 2020 phone, 120 fps on ProMotion for the DOM springs.
- Shader work per frame ≤ 4 ms on an M1 at 1.5 DPR; profile with the GPU panel.
- RAF stops when the tab is hidden, when the route changes, and after the 8 s idle still.
- Fluid sim runs only while scene 1 or its transition is visible.

---

## 10. Sound

Library: **`tone@15.1.22`**. The Web Audio `AudioContext` starts **suspended** on a fresh load and
renders nothing until a user gesture resumes it. Scheduling before it runs yields silence or wrong
timing. `Tone.start()` (which calls `getContext().resume()`) from a **click handler** is the most
reliable unlock. (Chrome may already allow autoplay after prior interaction or for installed PWAs;
never depend on that.)

- The first scene asks nothing but offers a 12px "音" glyph. Clicking it calls `Tone.start()` and
  fades the bed in over 4 s. The choice persists in `localStorage` wrapped in try/catch; the
  default is silence.
- Layers: a low filtered-noise wind bed (bandpass noise, cutoff slow-LFO'd), a wind-chime
  generator (strike timing and force driven by the same wind value as the petals, PyChimes
  architecture), the suikinkutsu drop (sine pluck → convolution reverb, pitch from tap y), and
  the shishi-odoshi knock every 36 to 48 s, randomized.
- Everything ducks to −12 dB under reduced motion and mutes when the tab is hidden.
- Total audio assets ≤ 300 kB (one impulse response, no samples otherwise).

---

## 11. Scene storyboard

Each scene: what you see, what the three gestures do, how it leaves. Transitions are the
fractional-scroll fold or dissolve.

### 0 · 白 Shiro — the sheet
Paper, grain, one sumi dot breathing (`drift` spring on scale 0.96↔1.0). The 音 glyph. No title.
- Scroll: dot elongates into the first ink drop and the fold begins.
- Drag: nothing, by design; the dot drifts 4px toward the hand with `water` and returns.
- Click: a ripple of wash and the first note if sound is on.

### 1 · 墨流し Suminagashi — ink on water
The fluid sim. Ink enters where the pointer enters.
- Scroll: velocity dissipation drops so the ink streams downward with you.
- Drag: a comb; fast drags make thin threads, slow drags make soft clouds (force ∝ speed, radius ∝ 1/speed).
- Click: a single dense drop that spreads for 6 s.
- Leaves by the fold, taking the ink with it.

### 2 · 枯山水 Karesansui — raked sand
Grain, three stones (DOM, draggable, `hand` spring, `inertia` release, snap to a 1/12 grid of rests).
- Scroll: the sun angle lowers so ridges lengthen. Between scrolls the sun circles the garden
  once every five minutes on the wall clock, so shadows keep swinging even while the page is
  still, and its position carries over between visits.
- Drag on sand: rakes parallel lines that follow the path with a 120 ms lag and persist until
  the next three strokes.
- Drag on a stone: it moves; the sand re-rakes around its new rest over 1.2 s.
- Click: nothing lands; a ripple of shadow passes, 240 ms.

### 3 · 縦書き Tategaki — the poem
One haiku in Shippori Mincho, `vertical-rl`, three columns on the right third. Mist shader behind.
- Scroll: characters condense from the mist (opacity via scroll-driven animation, mist density
  via uniform); scrolling back dissolves them.
- Drag: the mist follows the hand.
- Click: a character nearest the tap sharpens for a breath.

### 4 · 障子 Shōji — the screen
A 1:2 panel across 60% of the viewport, lantern behind in kuchiba.
- Drag horizontally: the panel slides with the hand; release → `inertia` with `modifyTarget`
  to open or closed; light spills as it opens.
- Scroll: dusk; paper goes toward paper-deep and the lantern warms.
- Click: the lantern flickers once.
- Under `prefers-reduced-transparency` the panel is opaque paper.

### 5 · 桜 Sakura — petals
The dense scene. 400 petals, wind from pointer velocity.
- Scroll: gravity direction tilts with scroll velocity.
- Drag: a gust along the path.
- Click: petals within 80px scatter and settle.
- Wind chimes respond to the same wind.

### 6 · 水琴窟 Suikinkutsu — the water harp
Darkened pool, ripple shader, ≤ 8 live rings.
- Click: a drop and a note; pitch rises toward the top of the screen.
- Drag: a continuous trickle of tiny rings and a soft noise swell.
- Scroll: the pool stills.

### 7 · 月 Tsuki — the moon
Centered, the one centered thing. The seal appears bottom-right by scroll trigger. The moon
sets over 60 s of idle and the sheet returns to scene 0's paper. Scrolling up is the only way
back. There is no footer.

---

## 12. Architecture in this repo

```
src/frontend/src/ma/
  MaPage.tsx            route root: MotionConfig, Lenis, canvas, scenes
  motion/tokens.ts      §6 tokens
  motion/useLenis.ts    autoRaf:false + frame.setup
  motion/useSceneScroll.ts  float p, floor/fract, gravitate
  motion/useReducedMotion.ts  OS pref + in-page toggle (WCAG 2.3.3)
  gl/quad.ts            WebGL2 quad renderer, ping-pong, DPR cap
  gl/shaders/*.frag     one per scene + fold.frag, mist.frag, grain.frag
  gl/fluid.ts           webgl-fluid-enhanced wrapper with ink preset
  scenes/Scene{0..7}.tsx
  audio/bed.ts, chimes.ts, drop.ts
  ma.css                tokens, tategaki, layout; scoped under [data-page="ma"]
  __tests__/            tokens, scroll math, reduced-motion, route
```

- Route: add `{ name: "ma" }` to `parseRoute` in `Root.tsx` for `#/ma`, render `MaPage` through
  `React.lazy` + `Suspense` so none of this lands in the existing bundle. Hide the nav on that
  route.
- `document.documentElement.dataset.page = "ma"` while mounted so `ma.css` cannot leak into the
  app, and `index.css`'s `body { max-width: 960px; padding: 16px }` is overridden only under
  that attribute.
- Shaders import as `?raw` strings (Vite built-in), no GLSL plugin.
- Biome, TypeScript strict and `noUncheckedIndexedAccess` apply as-is; Biome's
  `useExhaustiveDependencies` will complain about RAF effects, use targeted ignores with reasons.
- Nothing touches the backend, the API types or `tests/test_contract.py`.

### Dependencies to add (`pnpm add`)

| Package | Version | Role |
|---|---|---|
| `motion` | 14.9.1 | springs, drag, scroll, frame loop |
| `lenis` | 1.3.27 | smooth scroll (≥ 1.3.26 for built-in reduced motion) |
| `webgl-fluid-enhanced` | 0.8.0 | ink scene |
| `simplex-noise` | 4.0.3 | petal drift, CPU side |
| `tone` | 15.1.22 | sound |
| `@fontsource/shippori-mincho` | 5.3.0 | JP display |
| `@fontsource/zen-kaku-gothic-new` | 5.3.1 | JP small |
| `@fontsource/cormorant-garamond` | 5.3.0 | Latin display |
| dev: `fonttools` (via `uvx`) | — | subsetting at build |

Held in reserve, not installed: `@use-gesture/react@10.3.1`, `three@0.187.0`,
`@react-three/fiber@9.8.2`, `@react-three/drei@10.7.9`.

### Bundle budget for `#/ma` (gzipped, lazy chunk)

| Piece | Budget |
|---|---|
| motion + lenis + page code | ≤ 70 kB |
| webgl-fluid-enhanced + shaders | ≤ 25 kB |
| tone (lazy, only after 音 click) | ≤ 90 kB |
| fonts (subset) | ≤ 120 kB total |
| grain texture + impulse response | ≤ 150 kB |
| **First paint of scene 0** | ≤ 200 kB, ≤ 1.5 s on 4G |

---

## 13. Accessibility and restraint

WCAG 2.3.3 Animation from Interactions (AAA): motion triggered by interaction, including
parallax, scroll-linked effects and drag inertia, must be disableable unless essential. Here
nothing is essential, so all of it is.

- **Three switches, any one wins:** OS `prefers-reduced-motion` (Lenis and `MotionConfig` honor
  it natively), an in-page "静" toggle that sets the same state, and the 8 s idle still.
- **Under reduced motion:** springs resolve instantly through `MotionConfig`; the fluid sim
  renders one frame and freezes; petals are a still field; scroll is 1:1; sound stays opt-in and
  ducks; the fold becomes a cross-dissolve of 0 ms. Do not use `* { animation: none !important }`,
  it breaks the few essential transitions and the C39 technique warns against it.
- `prefers-reduced-transparency` → shōji opaque, mist off. `prefers-contrast: more` → greys
  replaced by sumi for any text.
- Keyboard: every draggable is focusable with a visible 2px shu outline; arrows move it; the
  scene progression also responds to PageDown/PageUp through Lenis's native scroll.
- Screen readers: the canvas is `aria-hidden`; the poem is real text with `lang="ja"`; each scene
  is a `<section aria-label>`; the sound control is a real `<button aria-pressed>`.
- No flashing above 3 Hz anywhere; the lantern flicker is a 400 ms single dip.
- No cookies, no network calls after load, no third-party scripts.

---

## 14. Phasing

Each phase ends when its exit criteria pass; no phase starts the next scene's polish early.

**P0 · Scaffold (½ day).** Route, lazy chunk, `data-page` scoping, tokens file, fonts subset
pipeline, `ma.css`. Exit: `#/ma` shows the paper with the breathing dot; `pnpm build` size of the
main chunk unchanged; `pnpm lint` and `pnpm test` green.

**P1 · Motion backbone (1 day).** Lenis via `frame.setup`, `useSceneScroll` with gravitate,
`MotionConfig`, reduced-motion hook with the three switches, the still-after-idle timer. Exit:
eight empty sections scroll continuously, settle to integers, honor reduced motion live when the
OS setting changes without reload.

**P2 · GL quad and ink (1½ days).** `quad.ts`, grain, fold transition between two solid-color
programs, then the fluid sim with the ink preset. Exit: 60 fps at DPR 1.5 on a 2020 phone with
ink; RAF stops when hidden.

**P3 · Scenes 2–7 (3 days).** One scene per half day in storyboard order, each with its three
gestures and keyboard equivalent. Exit per scene: gesture table in §8 verified by hand; shader
≤ 4 ms per frame.

**P4 · Sound (1 day).** `Tone.start()` gate, bed, chimes, drop, knock; ducking; persistence.
Exit: silent by default, unlock on first click, no console warnings about the AudioContext.

**P5 · Polish (1 day).** Pause timing, ma gaps, asymmetric padding, dark theme, the seal,
copy of the haiku, idle decay. Exit: a 10-minute unprompted session by someone who has not seen
the plan, watched for any moment that reads as "UI".

**P6 · Verification (½ day).** §15 checklist in full, Lighthouse, a11y pass, bundle report.

Total: about 8½ working days for one person.

---

## 15. Verification checklist

Motion
- [ ] Every `spring` token has ζ ≥ 1 (unit test) and no DOM element overshoots on release.
- [ ] No visible transition under 300 ms except hover.
- [ ] `frame.setup` drives Lenis; scroll-linked values show no one-frame lag at 120 Hz.
- [ ] Scene float settles to an integer within 2 s of input stopping and never blocks input.
- [ ] Only canvas, shōji and stones have `will-change`; DevTools Layers panel shows ≤ 6 layers.

Rendering
- [ ] 60 fps with ink at DPR 1.5 on a 2020 phone; 120 fps DOM springs on ProMotion.
- [ ] GPU frame ≤ 4 ms on M1 for every scene; mist at half resolution.
- [ ] RAF halts on `visibilitychange`, route change, and after 8 s idle; resumes in ≤ 1.2 s.
- [ ] WebGL1 fallback renders ink; no-WebGL falls back to paper + DOM only, no error.

Type and color
- [ ] Japanese fonts shipped subset, ≤ 40 kB each; nothing renders in a fallback mincho.
- [ ] Poem is `vertical-rl`, digits upright via `text-orientation`/`text-combine-upright`.
- [ ] Sumi on paper ≥ 7:1 in both themes; greys never used for text under 24px.
- [ ] Shu appears exactly once.

Accessibility
- [ ] OS reduced motion: scroll 1:1, springs instant, sim frozen, verified live without reload.
- [ ] In-page 静 toggle produces the identical state.
- [ ] All draggables keyboard-operable with visible focus; screen reader announces 8 sections.
- [ ] `prefers-reduced-transparency` and `prefers-contrast` paths checked.
- [ ] No audio before a click; `Tone.start()` called from the click handler only.

Budget and hygiene
- [ ] Main app chunk size unchanged from before P0 (compare `vite build` output).
- [ ] `#/ma` first paint ≤ 200 kB gz; Tone chunk loads only after opt-in.
- [ ] No network requests after load; no `localStorage` except the audio flag, wrapped in try/catch.
- [ ] `pnpm lint`, `pnpm format`, `pnpm build`, `pnpm test` green; `uv run pytest` untouched and green.
- [ ] Ten-minute silent session: nothing reads as a control, nothing asks for anything.

---

## 16. Claims that were refuted (do not reintroduce)

1. "Only `transform` and `opacity` can be animated on the compositor." Refuted 0–3. They are the
   safe pair, not a formal closed list.
2. "`will-change: transform` or `translateZ(0)` is required for compositor-only animation."
   Refuted 0–3. Promotion is a tool to ration, not a prerequisite.
3. "Lenis defaults to lerp 0.1 and duration 1.2 s, and setting lerp disables duration/easing."
   Refuted 0–3. Read the README option table for the installed version instead of assuming.
4. "`use-shader-fx` ships `useFluid`, `useRipple`, `useMarble` … returning `[updateFx, setParams, fxObject]`."
   Refuted 0–3; the library's API is unverified, which is one reason it is not in the stack.

---

## 17. Sources

Verified (primary)
- Motion transitions: https://motion.dev/docs/react-transitions
- Motion + Lenis: https://motion.dev/docs/lenis · https://motion.dev/docs/scroll
- Lenis README and v1.3.26 release: https://github.com/darkroomengineering/lenis
- CSS writing modes: https://www.w3.org/International/articles/vertical-text/ · https://developer.mozilla.org/en-US/docs/Web/CSS/text-orientation
- Scroll-triggered vs scroll-driven: https://developer.mozilla.org/en-US/docs/Web/CSS/Guides/Animation_triggers/Using_scroll-triggered_animations · https://www.w3.org/TR/scroll-animations-1/
- Layer management: https://web.dev/articles/stick-to-compositor-only-properties-and-manage-layer-count · https://www.w3.org/TR/css-will-change-1/
- Fluid simulation: https://github.com/PavelDoGreat/WebGL-Fluid-Simulation
- Domain warping: https://iquilezles.org/articles/warp
- Autoplay: https://github.com/tonejs/tone.js/wiki/Autoplay · https://developer.chrome.com/blog/autoplay/
- WCAG 2.3.3: https://www.w3.org/WAI/WCAG21/Understanding/animation-from-interactions · C39 https://www.w3.org/WAI/WCAG22/Techniques/css/C39.html

Design (secondary, unverified)
- Kenya Hara on emptiness: https://qz.com/quartzy/1140182/mujis-design-philosophy-is-emptiness-not-minimalism-says-kenya-hara
- Kakehi, "Japan doesn't design with less, it designs with ma": https://uxdesign.cc/japan-doesnt-design-with-less-it-designs-with-ma-73f8e3ce6ee5
- Fukasawa, "without thought": https://www.stirworld.com/stirpad/news/stir-news/naoto-fukasawas-things-in-themselves-offer-insight-into-design-without-thought/
- Traditional colors: https://en.wikipedia.org/wiki/Traditional_colors_of_Japan · https://japanese-color-atlas.pages.dev/en/guides/japanese-traditional-colors
- Japanese web typography: https://medium.com/@masaharuhayataki/japanese-web-typography-anatomy-and-best-practices-185449b7be65
- taotajima.jp teardown: https://medium.com/@akella/taotajima-jp-webgl-deconstruction-af4946e8e8ed
- Garden Eight profile: https://tympanus.net/codrops/?p=117849
- Digital marbling: https://blog.amandaghassaei.com/2022/10/25/digital-marbling/
- Spring physics: https://blog.maximeheckel.com/posts/the-physics-behind-spring-animations/
