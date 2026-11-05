// 白 — the sheet. One sumi dot breathing; it leans toward the hand and ripples when touched.
void main() {
  vec2 uv = vUv;
  vec2 p = aspectUv(uv);
  vec3 col = paperBase(uv);

  vec2 center = aspectUv(vec2(0.38, 0.56));
  vec2 hand = aspectUv(uPointer);
  vec2 lean = (hand - center) * 0.03 * uInside * uVitality;
  float breath = 0.98 + 0.02 * sin(uTime * 0.9);
  float r = 0.055 * breath * (1.0 + 0.5 * max(0.0, uLocal));
  float d = length(p - center - lean);
  float edge = fbm(p * 18.0 + uTime * 0.02) * 0.012;
  float dot = 1.0 - smoothstep(r - 0.004 - edge, r + 0.004 + edge, d);
  float halo = (1.0 - smoothstep(r, r * 2.6, d)) * 0.08;

  float ripple = 0.0;
  for (int i = 0; i < 8; i++) {
    if (i >= uDropCount) break;
    vec3 drop = uDrops[i];
    float age = uTime - drop.z;
    if (age < 0.0 || age > 6.0) continue;
    float dd = length(p - aspectUv(drop.xy));
    float ring = sin(dd * 26.0 - age * 3.2) * exp(-dd * 4.0) * exp(-age * 0.7);
    ripple += ring * 0.05;
  }

  float ink = clamp(dot + halo + max(ripple, 0.0), 0.0, 1.0);
  float leave = smoothstep(0.0, 1.0, max(0.0, uLocal));
  ink *= 1.0 - leave * 0.6;
  col = mix(col, uInk, ink * 0.92);
  fragColor = vec4(col, 1.0);
}
