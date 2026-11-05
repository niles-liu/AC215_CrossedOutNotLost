// 障子 — the screen. A lantern behind a paper panel; the DOM panel slides, the light spills.
uniform float uOpen;    // 0 closed .. 1 open
uniform vec4 uPanel;    // panel rect, uv (x0, y0, x1, y1), y up
uniform vec3 uLamp;     // lantern center (uv) and radius (in aspectUv units)
uniform float uFlicker; // seconds since the last flicker began

float box(vec2 uv, vec4 r, float s) {
  vec2 lo = smoothstep(r.xy - s, r.xy + s, uv);
  vec2 hi = 1.0 - smoothstep(r.zw - s, r.zw + s, uv);
  return lo.x * lo.y * hi.x * hi.y;
}

void main() {
  vec2 uv = vUv;
  vec2 p = aspectUv(uv);
  vec3 col = paperBase(uv);

  float dusk = smoothstep(-0.8, 0.9, uLocal);
  col = mix(col, uPaperDeep * (1.0 - 0.08 * dusk), dusk * 0.75);

  float floorY = uPanel.y;
  float below = 1.0 - smoothstep(floorY - 0.004, floorY, uv.y);
  col = mix(col, uPaperDeep * 0.97, below * 0.22);

  vec2 lc = aspectUv(uLamp.xy);
  float r = max(uLamp.z, 0.005);
  vec2 dv = p - lc;
  float d = length(vec2(dv.x, dv.y * 0.72));

  float breath = 1.0 + 0.05 * (noise(vec2(uTime * 0.6, 3.1)) - 0.5);
  float a = uFlicker / 0.4;
  float dip = (a >= 0.0 && a <= 1.0) ? sin(3.14159265 * a) : 0.0;
  dip = dip * dip * 0.5;
  float bright = (0.72 + 0.4 * dusk + 0.3 * uNight) * breath * (1.0 - dip);

  vec3 warm = mix(uAccent, uAccent * vec3(1.0, 0.8, 0.62), dusk * 0.6);
  vec3 hot = mix(warm, vec3(1.0, 0.93, 0.8), 0.5);

  float panel = box(uv, uPanel, 0.0015);
  float disc = 1.0 - smoothstep(r * 0.88, r * 1.04, d);
  float halo = exp(-pow(d / (r * 2.2), 2.0));
  float diffuse = exp(-pow(d / (r * 3.4), 2.0));
  float room = exp(-d / (r * 6.0));
  float leak = 0.55 + 0.45 * fbm(p * 14.0 + 7.0);

  float direct = (disc + halo * 0.55) * (1.0 - panel);
  float through = panel * (diffuse * 0.8 + room * 0.15) * leak;
  float spill = room * (0.1 + 0.5 * uOpen) * (1.0 - panel * 0.6) * (0.85 + 0.15 * leak);

  vec2 m = vec2(lc.x, 2.0 * floorY - lc.y);
  vec2 rv = p - m;
  rv.x += (noise(vec2(p.y * 40.0, uTime * 0.3)) - 0.5) * r * 0.25;
  float rd = length(vec2(rv.x, rv.y * 0.4));
  float fade = exp(-(floorY - uv.y) * 6.0);
  float refl = exp(-pow(rd / (r * 1.8), 2.0)) * below * fade * (0.08 + 0.2 * uOpen);

  float L = (direct + through + spill + refl) * bright;
  vec3 light = mix(warm, hot, clamp(disc * (1.0 - panel) + through * 0.3, 0.0, 1.0));

  vec3 day = mix(col, light, clamp(L * 0.62, 0.0, 0.92));
  vec3 night = col * mix(0.62, 1.0, clamp(L, 0.0, 1.0)) + light * L * 0.7;
  col = mix(day, night, uNight);

  fragColor = vec4(clamp(col, 0.0, 1.0), 1.0);
}
