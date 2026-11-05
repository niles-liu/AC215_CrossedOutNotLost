// 墨流し — water under the ink. Paper with a slow, barely-there sheen; the fluid canvas sits above.
void main() {
  vec2 uv = vUv;
  vec3 col = paperBase(uv);
  vec2 p = aspectUv(uv);
  float drift = max(0.0, uLocal);
  float w = warp(p * 1.4 + vec2(0.0, uTime * 0.01 + drift * 0.3), uTime * 0.4);
  float sheen = smoothstep(0.48, 0.82, w);
  col = mix(col, uPaperDeep, sheen * 0.22);
  col = mix(col, uAccent, sheen * 0.035 * (1.0 - 0.5 * uNight));
  fragColor = vec4(col, 1.0);
}
