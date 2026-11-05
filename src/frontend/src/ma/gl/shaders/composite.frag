uniform sampler2D uA;
uniform sampler2D uB;
uniform float uFold;

// Fold (taotajima.jp): mix by a progress that depends on both uv axes, while both textures
// slide vertically by the progress so the crease travels.
void main() {
  vec2 uv = vUv;
  float p = uFold;
  float e = p * 1.9 - uv.y * 0.6 + uv.x * 0.25 - 0.15;
  float m = smoothstep(0.0, 0.3, e);
  float lift = p * 0.08;
  vec2 uvA = vec2(uv.x, clamp(uv.y + lift * m, 0.0, 1.0));
  vec2 uvB = vec2(uv.x, clamp(uv.y - (1.0 - p) * 0.08 * (1.0 - m), 0.0, 1.0));
  vec4 a = texture(uA, uvA);
  vec4 b = texture(uB, uvB);
  float shade = 1.0 - 0.08 * smoothstep(0.0, 0.3, e) * (1.0 - smoothstep(0.3, 0.6, e));
  vec4 c = mix(a, b, m);
  c.rgb *= shade;
  c.rgb += grain(gl_FragCoord.xy, 0.0) * 0.035 * c.a;
  fragColor = c;
}
