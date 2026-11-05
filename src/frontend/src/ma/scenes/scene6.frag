// 水琴窟 — the water harp. A dark pool; each drop is an analytic ring shaded as a height field.
uniform vec3 uRipples[8];
uniform int uRippleCount;
uniform vec3 uTrickle[16];
uniform int uTrickleCount;
uniform float uSwell;

// Accumulates height, gradient and laplacian of one radial ring into acc (h, gx, gy, lap).
void ring(inout vec4 acc, vec2 p, vec2 c, float age, float amp, float k, float w, float a, float b,
          float speed) {
  vec2 dp = p - c;
  float d = length(dp) + 1e-4;
  float ph = d * k - age * w;
  float s = sin(ph);
  float co = cos(ph);
  float front = 1.0 - smoothstep(age * speed, age * speed + 0.14, d);
  float e = amp * exp(-d * a) * exp(-age * b) * front;
  float f1 = e * (k * co - a * s);
  float f2 = e * ((a * a - k * k) * s - 2.0 * a * k * co);
  acc.x += e * s;
  acc.yz += f1 * dp / d;
  acc.w += f2 + f1 / d;
}

void main() {
  vec2 uv = vUv;
  vec2 p = aspectUv(uv);
  float aspect = uRes.x / uRes.y;
  float still = 1.0 - smoothstep(0.0, 0.6, abs(uLocal));

  vec4 acc = vec4(0.0);
  for (int i = 0; i < 8; i++) {
    if (i >= uRippleCount) break;
    vec3 r = uRipples[i];
    float age = uTime - r.z;
    if (age < 0.0 || age > 9.0) continue;
    ring(acc, p, aspectUv(r.xy), age, 0.012, 40.0, 6.0, 3.0, 0.6, 0.16);
  }
  for (int i = 0; i < 16; i++) {
    if (i >= uTrickleCount) break;
    vec3 r = uTrickle[i];
    float age = uTime - r.z;
    if (age < 0.0 || age > 2.5) continue;
    ring(acc, p, aspectUv(r.xy), age, 0.003, 80.0, 9.0, 9.0, 2.2, 0.12);
  }

  vec2 sp = p * 2.6 + vec2(uTime * 0.05, -uTime * 0.03);
  float sAmp = 0.006 * (0.2 + 0.8 * uSwell);
  float n0 = noise(sp);
  float nx = noise(sp + vec2(0.05, 0.0));
  float ny = noise(sp + vec2(0.0, 0.05));
  acc.yz += vec2(nx - n0, ny - n0) / 0.05 * 2.6 * sAmp;
  acc *= still;

  vec2 grad = acc.yz;
  vec2 bend = grad * 0.035;

  // Pool: off-centre, lower right.
  vec2 c = aspectUv(vec2(0.64, 0.38));
  float pr = length((p - c) * vec2(0.85, 1.0));
  float pool = 1.0 - smoothstep(0.05, 0.95, pr);

  vec2 ruv = uv + vec2(bend.x / aspect, bend.y);
  vec3 col = paperBase(ruv);
  float bed = fbm(p * 6.0 + bend * 6.0 + 3.1);
  vec3 deep = mix(uPaperDeep, uAccent, mix(0.24, 0.18, uNight));
  deep = mix(deep, uInk, 0.08 * (1.0 - uNight));
  deep *= mix(1.0, 0.62, uNight);
  deep *= 1.0 + (bed - 0.5) * 0.12;
  col = mix(col, deep, pool * 0.9);

  // Stone rim: one soft dark arc on the pool's lower right.
  float R = min(0.4, 0.46 * aspect);
  vec2 rp = p - c;
  float ang = atan(rp.y, rp.x);
  float arcMask = smoothstep(-1.75, -1.25, ang) * (1.0 - smoothstep(-0.15, 0.3, ang));
  float rd = (length(rp) - R) * 16.0;
  float band = exp(-rd * rd);
  float rimN = 0.75 + 0.5 * fbm(rp * 9.0);
  vec3 rimCol = mix(uInk, uPaperDeep * 0.35, uNight);
  col = mix(col, rimCol, clamp(band * arcMask * rimN * 0.08, 0.0, 1.0));

  vec3 n = normalize(vec3(-grad, 1.0));
  vec3 L = normalize(vec3(-0.45, 0.6, 0.66));
  float diff = dot(n, L) - L.z;
  vec3 h = normalize(L + vec3(0.0, 0.0, 1.0));
  float spec = pow(max(dot(n, h), 0.0), 90.0);
  float flat0 = pow(h.z, 90.0);
  spec = max(spec - flat0, 0.0);
  float caustic = smoothstep(6.0, 18.0, -acc.w);

  float waterMask = mix(0.55, 1.0, pool);
  col *= 1.0 + diff * 0.55 * waterMask;
  vec3 hi = mix(mix(uPaper, vec3(1.0), 0.6), mix(uAccent, uInk, 0.55), uNight);
  float hiAmt = (spec * 0.35 + caustic * 0.14) * mix(1.0, 1.9, uNight) * waterMask;
  col = mix(col, hi, clamp(hiAmt, 0.0, 1.0));

  fragColor = vec4(col, 1.0);
}
