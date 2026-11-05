import prelude from "./shaders/prelude.glsl?raw";

const VERT = `#version 300 es
precision highp float;
out vec2 vUv;
void main() {
  vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
  vUv = p;
  gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}`;

export type UniformValue = number | number[] | Float32Array | Int32Array | WebGLTexture | boolean;
export type Uniforms = Record<string, UniformValue>;

export interface Program {
  handle: WebGLProgram;
  locations: Map<string, WebGLUniformLocation | null>;
  types: Map<string, number>;
}

export interface Target {
  fb: WebGLFramebuffer;
  tex: WebGLTexture;
  width: number;
  height: number;
  scale: number;
}

export interface Quad {
  gl: WebGL2RenderingContext;
  width: number;
  height: number;
  dpr: number;
  createProgram(frag: string): Program;
  createTarget(scale: number): Target;
  draw(program: Program, uniforms: Uniforms, target: Target | null): void;
  resize(width: number, height: number, dpr: number): void;
  dispose(): void;
}

function compile(gl: WebGL2RenderingContext, type: number, src: string): WebGLShader {
  const shader = gl.createShader(type);
  if (!shader) throw new Error("createShader failed");
  gl.shaderSource(shader, src);
  gl.compileShader(shader);
  if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) {
    const log = gl.getShaderInfoLog(shader) ?? "";
    gl.deleteShader(shader);
    throw new Error(`shader compile failed: ${log}`);
  }
  return shader;
}

export function createQuad(canvas: HTMLCanvasElement): Quad | null {
  const ctx = canvas.getContext("webgl2", {
    alpha: true,
    antialias: false,
    premultipliedAlpha: true,
    preserveDrawingBuffer: false,
    powerPreference: "low-power",
  });
  if (!ctx) return null;
  const gl: WebGL2RenderingContext = ctx;
  // The same canvas can be re-mounted (StrictMode, route changes) and hand back a lost context.
  if (gl.isContextLost()) gl.getExtension("WEBGL_lose_context")?.restoreContext();
  const vert = compile(gl, gl.VERTEX_SHADER, VERT);
  const vao = gl.createVertexArray();
  gl.bindVertexArray(vao);
  gl.disable(gl.DEPTH_TEST);
  gl.disable(gl.BLEND);
  const targets = new Set<Target>();
  const programs = new Set<Program>();

  const quad: Quad = {
    gl,
    width: 1,
    height: 1,
    dpr: 1,
    createProgram(frag) {
      const fs = compile(gl, gl.FRAGMENT_SHADER, `${prelude}\n${frag}`);
      const handle = gl.createProgram();
      if (!handle) throw new Error("createProgram failed");
      gl.attachShader(handle, vert);
      gl.attachShader(handle, fs);
      gl.linkProgram(handle);
      if (!gl.getProgramParameter(handle, gl.LINK_STATUS)) {
        throw new Error(`program link failed: ${gl.getProgramInfoLog(handle) ?? ""}`);
      }
      gl.deleteShader(fs);
      const locations = new Map<string, WebGLUniformLocation | null>();
      const types = new Map<string, number>();
      const n = gl.getProgramParameter(handle, gl.ACTIVE_UNIFORMS) as number;
      for (let i = 0; i < n; i++) {
        const info = gl.getActiveUniform(handle, i);
        if (!info) continue;
        const name = info.name.replace(/\[0\]$/, "");
        locations.set(name, gl.getUniformLocation(handle, info.name));
        types.set(name, info.type);
      }
      const program = { handle, locations, types };
      programs.add(program);
      return program;
    },
    createTarget(scale) {
      const tex = gl.createTexture();
      const fb = gl.createFramebuffer();
      if (!tex || !fb) throw new Error("createTarget failed");
      const target: Target = { fb, tex, width: 1, height: 1, scale };
      allocate(target);
      targets.add(target);
      return target;
    },
    draw(program, uniforms, target) {
      if (target) {
        gl.bindFramebuffer(gl.FRAMEBUFFER, target.fb);
        gl.viewport(0, 0, target.width, target.height);
      } else {
        gl.bindFramebuffer(gl.FRAMEBUFFER, null);
        gl.viewport(0, 0, quad.width, quad.height);
      }
      gl.useProgram(program.handle);
      let unit = 0;
      for (const [name, value] of Object.entries(uniforms)) {
        const loc = program.locations.get(name);
        if (loc === undefined || loc === null) continue;
        const type = program.types.get(name) ?? gl.FLOAT;
        if (value instanceof WebGLTexture) {
          gl.activeTexture(gl.TEXTURE0 + unit);
          gl.bindTexture(gl.TEXTURE_2D, value);
          gl.uniform1i(loc, unit);
          unit++;
        } else if (typeof value === "boolean") {
          gl.uniform1f(loc, value ? 1 : 0);
        } else if (typeof value === "number") {
          if (type === gl.INT || type === gl.BOOL) gl.uniform1i(loc, value | 0);
          else gl.uniform1f(loc, value);
        } else if (value instanceof Int32Array) {
          gl.uniform1iv(loc, value);
        } else {
          const arr = value instanceof Float32Array ? value : new Float32Array(value);
          switch (type) {
            case gl.FLOAT_VEC2:
              gl.uniform2fv(loc, arr);
              break;
            case gl.FLOAT_VEC3:
              gl.uniform3fv(loc, arr);
              break;
            case gl.FLOAT_VEC4:
              gl.uniform4fv(loc, arr);
              break;
            default:
              gl.uniform1fv(loc, arr);
          }
        }
      }
      gl.drawArrays(gl.TRIANGLES, 0, 3);
    },
    resize(width, height, dpr) {
      quad.width = Math.max(1, Math.floor(width * dpr));
      quad.height = Math.max(1, Math.floor(height * dpr));
      quad.dpr = dpr;
      canvas.width = quad.width;
      canvas.height = quad.height;
      for (const t of targets) allocate(t);
    },
    dispose() {
      for (const t of targets) {
        gl.deleteFramebuffer(t.fb);
        gl.deleteTexture(t.tex);
      }
      for (const p of programs) gl.deleteProgram(p.handle);
      gl.deleteShader(vert);
      gl.deleteVertexArray(vao);
    },
  };

  function allocate(t: Target) {
    t.width = Math.max(1, Math.floor(quad.width * t.scale));
    t.height = Math.max(1, Math.floor(quad.height * t.scale));
    gl.bindTexture(gl.TEXTURE_2D, t.tex);
    gl.texImage2D(
      gl.TEXTURE_2D,
      0,
      gl.RGBA8,
      t.width,
      t.height,
      0,
      gl.RGBA,
      gl.UNSIGNED_BYTE,
      null,
    );
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.bindFramebuffer(gl.FRAMEBUFFER, t.fb);
    gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t.tex, 0);
    gl.clearColor(0, 0, 0, 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  return quad;
}

export function hexToRgb(hex: string): [number, number, number] {
  const h = hex.trim().replace("#", "");
  const n = Number.parseInt(h.length === 3 ? h.replace(/(.)/g, "$1$1") : h, 16);
  return [((n >> 16) & 255) / 255, ((n >> 8) & 255) / 255, (n & 255) / 255];
}
