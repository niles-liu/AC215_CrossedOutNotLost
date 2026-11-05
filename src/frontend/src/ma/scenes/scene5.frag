// 桜 — petals. Three depth layers of cells, one petal per cell; the plane drifts under wind and
// gravity integrated on the CPU, so a change of wind never makes a petal jump.
uniform vec2 uDrift;
uniform float uSpin;
uniform float uPx;
uniform vec3 uImp[8];
uniform int uImpCount;

vec2 rot(vec2 v, float a) {
  float c = cos(a);
  float s = sin(a);
  return vec2(c * v.x - s * v.y, s * v.x + c * v.y);
}

// x runs along the petal; the notch is at the outer tip (+x), the base (-x) tapers
float petalShape(vec2 d, float a, float b) {
  float bt = b * mix(0.5, 1.0, smoothstep(-a, a * 0.35, d.x));
  float e = (length(vec2(d.x / a, d.y / bt)) - 1.0) * bt;
  float notch = length(vec2(d.x - a * 1.06, d.y)) - a * 0.3;
  return max(e, -notch);
}

// returns (alpha, deep-center weight)
vec2 petals(vec2 p, float L, float cell, float speed, float size, float aa) {
  vec2 off = uDrift * speed + vec2(L * 0.37, L * 0.61);
  vec2 id = floor((p - off) / cell);
  float leave = max(uLocal, 0.0) * 1.15;
  float r = uPx * 80.0;
  float alpha = 0.0;
  float core = 0.0;
  for (int j = -1; j <= 1; j++) {
    for (int i = -1; i <= 1; i++) {
      vec2 cid = id + vec2(float(i), float(j));
      vec2 seed = cid + vec2(L * 41.0, L * 17.0);
      float k = hash12(seed + 7.31);
      if (k < 0.14) continue;
      float present = 1.0 - smoothstep(k - 0.1, k, leave);
      if (present <= 0.001) continue;
      vec2 h = hash22(seed);
      float f = 0.5 + h.x * 0.7;
      float ph = h.y * 6.2831;
      float swayT = uTime * f + ph;
      vec2 sway = vec2(sin(swayT) * 0.22, sin(swayT * 0.63 + ph) * 0.1);
      vec2 c = (cid + 0.5 + (h - 0.5) * 0.5 + sway) * cell + off;

      vec2 push = vec2(0.0);
      for (int n = 0; n < 8; n++) {
        if (n >= uImpCount) break;
        vec3 im = uImp[n];
        vec2 dv = c - im.xy;
        float dd = length(dv);
        push += dv / max(dd, 1e-4) * (im.z * r * 0.9 * exp(-dd * dd / (r * r)));
      }
      float pl = length(push);
      push *= min(1.0, cell * 0.85 / max(pl, 1e-5));
      c += push * (0.7 + 0.15 * L);

      vec2 d = p - c;
      float sz = size * (0.8 + 0.4 * k);
      float reach = sz * 1.1 + aa;
      if (dot(d, d) > reach * reach) continue;
      float dir = h.y > 0.5 ? 1.0 : -1.0;
      float ang = ph * 3.0 + uSpin * (0.4 + h.x) * dir + 0.35 * cos(swayT);
      vec2 pd = rot(d, -ang);
      float tumble = 0.3 + 0.7 * abs(cos(uSpin * (0.3 + k * 0.6) + ph * 2.0));
      float sd = petalShape(pd, sz, sz * 0.62 * tumble);
      float a = (1.0 - smoothstep(-aa, aa, sd)) * present;
      float cc = 1.0 - smoothstep(0.0, sz * 1.2, length(pd + vec2(sz * 0.6, 0.0)));
      alpha = max(alpha, a);
      core = max(core, cc * a);
    }
  }
  return vec2(alpha, core);
}

vec3 petalColor(float toPaper, float core) {
  vec3 base = mix(uAccent, uPaper, toPaper);
  vec3 deep = base * vec3(0.95, 0.82, 0.85);
  return mix(base, deep, core);
}

void main() {
  vec2 uv = vUv;
  vec2 p = aspectUv(uv);
  vec3 col = paperBase(uv);
  float px = fwidth(p.y);

  vec2 far = petals(p, 0.0, 0.075, 0.6, 0.0075, px * 3.5);
  col = mix(col, petalColor(0.55, far.y / max(far.x, 1e-3)), far.x * 0.8);

  vec2 mid = petals(p, 1.0, 0.11, 0.85, 0.012, px * 2.2);
  col = mix(col, petalColor(0.28, mid.y / max(mid.x, 1e-3)), mid.x * 0.88);

  vec2 near = petals(p, 2.0, 0.165, 1.2, 0.018, px * 1.5);
  col = mix(col, petalColor(0.04, near.y / max(near.x, 1e-3)), near.x * 0.94);

  fragColor = vec4(col, 1.0);
}
