// 枯山水 — raked sand. A height field (resting lines, rings around the stones, the hand's
// recent strokes) lit by a low sun that circles slowly and drops as the scene is scrolled away.
uniform vec4 uRake[80];      // 5 strokes x 32 points, two points per vec4, 0..1 y up
uniform vec4 uRakeInfo[5];   // x point count, y strength
uniform vec4 uRakeBox[5];    // stroke bounds: min.xy, max.xy
uniform vec4 uStones[3];     // smoothed rest: x, y, radius (screen heights), w settled 0..1
uniform vec3 uStoneNow[3];   // where the stones are right now, for their cast shadows
uniform vec3 uShade[4];      // x, y, time of recent clicks on the sand
uniform float uClock;
uniform float uSun;          // sun azimuth in radians, from the time of day

const float PI = 3.14159265;
const float TINE = 0.0115;
const float RAKE_W = 0.05;

float segDist(vec2 p, vec2 a, vec2 b) {
  vec2 pa = p - a;
  vec2 ba = b - a;
  float t = clamp(dot(pa, ba) / max(dot(ba, ba), 1e-8), 0.0, 1.0);
  return length(pa - ba * t);
}

vec2 rakePoint(int s, int j) {
  vec4 v = uRake[s * 16 + j / 2];
  return aspectUv((j % 2 == 0) ? v.xy : v.zw);
}

float ridge(float d) {
  return cos(d * 2.0 * PI / TINE);
}

void main() {
  vec2 uv = vUv;
  vec2 p = aspectUv(uv);

  float wander = (fbm(p * 1.3 + 7.0) - 0.5) * 0.02;
  float h = ridge(p.y + wander);

  for (int i = 0; i < 3; i++) {
    vec4 st = uStones[i];
    if (st.z <= 0.0) continue;
    float d = length(p - aspectUv(st.xy)) - st.z;
    float reach = max((st.z * 0.9 + 0.035) * st.w, 0.001);
    float m = (1.0 - smoothstep(reach * 0.6, reach + 0.002, d)) * smoothstep(0.0, 0.3, st.w);
    h = mix(h, ridge(max(d, 0.0)), m);
  }

  for (int s = 0; s < 5; s++) {
    vec4 info = uRakeInfo[s];
    int n = int(info.x + 0.5);
    if (n < 2 || info.y < 0.002) continue;
    vec4 bounds = uRakeBox[s];
    vec2 lo = aspectUv(bounds.xy) - RAKE_W;
    vec2 hi = aspectUv(bounds.zw) + RAKE_W;
    if (p.x < lo.x || p.y < lo.y || p.x > hi.x || p.y > hi.y) continue;
    float dmin = 1e3;
    vec2 a = rakePoint(s, 0);
    for (int j = 0; j < 31; j++) {
      if (j >= n - 1) break;
      vec2 b = rakePoint(s, j + 1);
      dmin = min(dmin, segDist(p, a, b));
      a = b;
    }
    float m = (1.0 - smoothstep(RAKE_W * 0.78, RAKE_W, dmin)) * info.y;
    h = mix(h, ridge(dmin), m);
  }

  float amp = 0.15 * TINE / (2.0 * PI);
  float hh = amp * (h + (noise(p * 180.0) - 0.5) * 0.35) + 0.003 * fbm(p * 2.5 + 11.0);

  vec2 slope = vec2(dFdx(hh) / dFdx(p.x), dFdy(hh) / dFdy(p.y));
  // The sun circles the garden once every five minutes on the wall clock, so it keeps moving
  // while the page is still; it sits a little lower on the far side and scrolling lowers it.
  float orbit = uSun;
  float el = clamp(0.42 + 0.06 * sin(orbit) - 0.26 * uLocal, 0.16, 0.8);
  vec2 toSun = vec2(cos(orbit), sin(orbit));
  vec3 L = vec3(toSun * cos(el), sin(el));
  vec3 nrm = normalize(vec3(-slope, 1.0));
  float dev = clamp(dot(nrm, L) / L.z - 1.0, -1.0, 1.0);
  float lum = 1.0 + dev * (dev < 0.0 ? 0.13 : 0.1);

  vec3 sand = mix(uPaper, uPaperDeep, 0.25 + 0.5 * fbm(p * 2.2 + 3.0));
  sand *= vec3(1.015, 1.0, 0.965);
  vec3 col = sand * lum;
  col += (hash12(gl_FragCoord.xy) - 0.5) * 0.05;
  col -= step(0.985, hash12(floor(gl_FragCoord.xy * 0.5) + 17.0)) * 0.035;

  float cot = cos(el) / sin(el);
  vec2 away = -toSun;
  float shadow = 0.0;
  for (int i = 0; i < 3; i++) {
    vec3 st = uStoneNow[i];
    if (st.z <= 0.0) continue;
    vec2 c = aspectUv(st.xy);
    float len = min(st.z * 0.55 * cot, st.z * 3.0);
    float d = segDist(p, c, c + away * len);
    float a = 1.0 - smoothstep(st.z * 0.55, st.z * 1.3, d);
    float along = clamp(dot(p - c, away) / max(len, 1e-4), 0.0, 1.0);
    shadow = max(shadow, a * (1.0 - along * 0.55));
  }
  col *= 1.0 - shadow * 0.16;

  float ripple = 0.0;
  if (uReduced < 0.5) {
    for (int i = 0; i < 4; i++) {
      vec3 dr = uShade[i];
      float age = uClock - dr.z;
      if (age < 0.0 || age > 0.24) continue;
      float r = age / 0.24;
      float dist = length(p - aspectUv(dr.xy));
      float front = 0.02 + r * 0.32;
      float w = (dist - front) / 0.05;
      ripple += exp(-w * w) * (1.0 - r) * smoothstep(0.0, 0.04, age);
    }
  }
  col *= 1.0 - min(ripple, 1.0) * 0.07;

  fragColor = vec4(col, 1.0);
}
