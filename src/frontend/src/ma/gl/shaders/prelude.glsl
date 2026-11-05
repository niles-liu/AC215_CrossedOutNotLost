#version 300 es
precision highp float;
precision highp int;

in vec2 vUv;
out vec4 fragColor;

uniform vec2 uRes;        // drawing buffer size in px
uniform float uTime;      // seconds, slows to a halt when the page is still
uniform float uDt;        // seconds since last frame
uniform float uScene;     // continuous scene float q, 0..7
uniform float uLocal;     // q - this scene's index: 0 at rest, >0 leaving, <0 arriving
uniform float uProgress;  // fract(q): transition progress between scene and scene+1
uniform float uRole;      // 0 = outgoing scene (A), 1 = incoming scene (B)
uniform vec2 uPointer;    // 0..1, y up
uniform vec2 uPointerVel; // units per second
uniform float uDown;      // 1 while a pointer is pressed
uniform float uInside;    // 1 while the pointer is over the page
uniform float uVitality;  // 1 live, decays to 0 when still (idle or reduced motion)
uniform float uReduced;   // 1 when reduced motion is on
uniform vec3 uPaper;
uniform vec3 uPaperDeep;
uniform vec3 uInk;
uniform vec3 uAccent;     // this scene's one accent color
uniform float uNight;     // 1 in the dark theme
uniform vec2 uPath[64];   // recent drag path, 0..1
uniform int uPathCount;
uniform int uPathHead;
uniform vec3 uDrops[8];   // x, y, and the uTime at which each recent click landed
uniform int uDropCount;
uniform sampler2D uPrev;  // previous frame of this scene's target (for feedback effects)

float hash12(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * 0.1031);
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.x + p3.y) * p3.z);
}

vec2 hash22(vec2 p) {
  vec3 p3 = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
  p3 += dot(p3, p3.yzx + 33.33);
  return fract((p3.xx + p3.yz) * p3.zy);
}

float noise(vec2 p) {
  vec2 i = floor(p);
  vec2 f = fract(p);
  vec2 u = f * f * (3.0 - 2.0 * f);
  return mix(
    mix(hash12(i), hash12(i + vec2(1.0, 0.0)), u.x),
    mix(hash12(i + vec2(0.0, 1.0)), hash12(i + vec2(1.0, 1.0)), u.x),
    u.y
  );
}

float fbm(vec2 p) {
  float v = 0.0;
  float a = 0.5;
  mat2 r = mat2(0.8, 0.6, -0.6, 0.8);
  for (int i = 0; i < 5; i++) {
    v += a * noise(p);
    p = r * p * 2.0 + 100.0;
    a *= 0.5;
  }
  return v;
}

// Quilez two-level domain warp; returns 0..1-ish
float warp(vec2 p, float t) {
  vec2 q = vec2(fbm(p + t * 0.05), fbm(p + vec2(5.2, 1.3)));
  vec2 r = vec2(fbm(p + 4.0 * q + vec2(1.7, 9.2) + t * 0.08), fbm(p + 4.0 * q + vec2(8.3, 2.8)));
  return fbm(p + 4.0 * r);
}

float grain(vec2 fragCoord, float t) {
  return hash12(fragCoord + fract(t) * 0.0) - 0.5;
}

vec2 aspectUv(vec2 uv) {
  return vec2(uv.x * uRes.x / uRes.y, uv.y);
}

vec3 paperBase(vec2 uv) {
  float g = grain(gl_FragCoord.xy, 0.0) * 0.045;
  float wash = fbm(aspectUv(uv) * 2.0) * 0.5;
  return mix(uPaper, uPaperDeep, wash * 0.35) + g;
}
