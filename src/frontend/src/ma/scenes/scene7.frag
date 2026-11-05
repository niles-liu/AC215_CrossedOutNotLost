// 月 — the moon. The one centred thing: a pale disc over a dusk wash, setting into the mist
// when the page is left alone, rising again at a touch.
uniform float uSet;
uniform float uClock;

const float RADIUS = 0.115;
const float HORIZON = 0.3;
const float RING_LIFE = 1.2;

void main() {
  vec2 uv = vUv;
  vec2 p = aspectUv(uv);
  float px = 1.0 / uRes.y;
  float sunk = clamp(uSet, 0.0, 1.0);

  // Grain comes from the composite at full resolution; this target is scaled down.
  float wash = fbm(p * 2.0) * 0.5;
  vec3 paper = mix(uPaper, uPaperDeep, wash * 0.35);

  float dusk = mix(0.03, 0.13, smoothstep(0.1, 1.0, uv.y)) * (1.0 - 0.75 * sunk);
  vec3 sky = mix(paper, uAccent, dusk);
  sky = mix(sky, mix(uPaperDeep, uInk, 0.08), 0.18 * sunk);

  vec3 bright = mix(min(uPaper + vec3(0.07), vec3(0.975)), uInk, uNight);
  float arrive = clamp(-uLocal, 0.0, 1.0);
  vec2 center = vec2(0.5 * uRes.x / uRes.y, mix(0.6, 0.06, sunk) - 0.14 * arrive);
  vec2 rel = p - center;
  float d = length(rel);
  float edge = 4.0 * px;
  float disc = 1.0 - smoothstep(RADIUS - edge, RADIUS + edge, d);
  disc *= 1.0 - smoothstep(0.85, 1.0, sunk);

  vec2 surf = rel / RADIUS;
  float maria = smoothstep(0.45, 0.75, fbm(surf * 2.4 + vec2(3.1, 7.7)));
  float pores = fbm(surf * 9.0 + 11.0) - 0.5;
  float limb = smoothstep(0.55, 1.0, d / RADIUS);
  vec3 moon = bright;
  moon = mix(moon, mix(paper, uAccent, 0.08), maria * 0.16 + limb * 0.05);
  moon += pores * 0.018;

  float halo = exp(-max(d - RADIUS, 0.0) * 9.0) * (1.0 - smoothstep(RADIUS - edge, RADIUS + edge, d));
  halo *= 1.0 - smoothstep(0.7, 1.0, sunk);
  vec3 col = mix(sky, bright, halo * 0.22 * (1.0 - 0.5 * sunk));
  col = mix(col, moon, disc);

  float light = 0.0;
  for (int i = 0; i < 8; i++) {
    if (i >= uDropCount) break;
    vec3 drop = uDrops[i];
    float age = uTime - drop.z;
    if (age < 0.0 || age > RING_LIFE) continue;
    float k = age / RING_LIFE;
    float env = sin(3.14159265 * k);
    float moving = (1.0 - uReduced);
    float dd = length(p - aspectUv(drop.xy));
    float r = mix(0.02, 0.9, k);
    float e = (dd - r) / mix(0.03, 0.08, k);
    float band = exp(-e * e);
    light += env * mix(0.35, band, moving);
  }
  light = clamp(light, 0.0, 1.0);
  vec3 glow = mix(min(uPaper + vec3(0.08), vec3(0.98)), uInk, uNight);
  col = mix(col, glow, light * (disc * 0.5 + halo * 0.25 + 0.04));

  float t = uTime;
  vec2 m = p * vec2(1.1, 2.6) + vec2(t * 0.015, 0.0);
  float body = warp(m, t);
  float line = HORIZON + (body - 0.5) * 0.22;
  float mist = 1.0 - smoothstep(line - 0.24, line + 0.05, uv.y);
  mist = clamp(mist * (0.6 + 0.6 * body), 0.0, 1.0);
  float ground = 1.0 - smoothstep(0.0, 0.16, uv.y);
  mist = max(mist, ground);
  vec3 mistCol = mix(paper, uPaperDeep, 0.25 + 0.3 * body);
  col = mix(col, mistCol, mist * 0.92);

  fragColor = vec4(col, 1.0);
}
