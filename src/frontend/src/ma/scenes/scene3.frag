// 縦書き — the poem. Mist that is thick while the poem arrives or leaves and thin at rest; it
// trails the hand by a breath, and a tap leaves one faint ring.
uniform vec2 uHand;
uniform vec2 uDrift;
uniform float uClock;

void main() {
  vec2 uv = vUv;
  vec2 p = aspectUv(uv);

  // Grain comes from the composite at full resolution; this target is half size.
  float wash = fbm(p * 2.0) * 0.5;
  vec3 col = mix(uPaper, uPaperDeep, wash * 0.35);

  float away = clamp(abs(uLocal) * 2.0, 0.0, 1.0);
  float density = mix(0.32, 1.0, smoothstep(0.0, 1.0, away));

  vec2 hand = aspectUv(uHand) - aspectUv(vec2(0.5));
  vec2 drift = clamp(uDrift, vec2(-3.0), vec2(3.0)) * 0.025;
  vec2 domain = p * 1.6 - hand * 0.45 - drift;
  domain += vec2(uTime * 0.012, uTime * 0.005 + uLocal * 0.5);
  float m = warp(domain, uTime);

  float low = 1.0 - smoothstep(0.0, 1.05, uv.y);
  float shape = mix(0.45, 1.0, low);
  float veil = smoothstep(0.32, 0.82, m) * density * shape;
  float detail = (fbm(domain * 3.0 + m) - 0.5) * 0.25 * density;

  float ring = 0.0;
  for (int i = 0; i < 8; i++) {
    if (i >= uDropCount) break;
    vec3 drop = uDrops[i];
    float age = uTime - drop.z;
    if (age < 0.0 || age > 3.5) continue;
    float d = length(p - aspectUv(drop.xy));
    float r = age * 0.11;
    float e = (d - r) * 34.0;
    float band = exp(-e * e);
    ring += band * exp(-age * 1.1) * (1.0 - smoothstep(0.0, 0.45, d));
  }
  ring *= 1.0 - uReduced;

  float deep = clamp(veil + detail + ring * 0.6, 0.0, 1.0);
  vec3 deeper = mix(uPaperDeep, uInk, 0.035);
  col = mix(col, deeper, deep * 0.85);
  fragColor = vec4(col, 1.0);
}
