/** Small WebGL helpers and the shader parts the effects share. Everything is drawn by code: no pictures or videos to load. */

export const NOISE = `
float hash(vec2 p){ vec3 q=fract(vec3(p.xyx)*.1031); q+=dot(q,q.yzx+33.33); return fract((q.x+q.y)*q.z); }
float noise(vec2 p){ vec2 i=floor(p),f=fract(p); f=f*f*(3.-2.*f);
  return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+vec2(1,1)),f.x),f.y); }
float fbm(vec2 p){ float a=.5,s=0.; for(int i=0;i<OCT;i++){ s+=a*noise(p); p=mat2(1.6,1.2,-1.2,1.6)*p+7.3; a*=.5; } return s/(1.-pow(.5,float(OCT))); }
// heat 0..1 -> light. Classic fire runs red, orange, yellow, white; a tint makes it a team's own fire.
vec3 fire(float h){ return vec3(1.,.16,.03)*smoothstep(0.,.35,h)+vec3(0.,.46,.03)*smoothstep(.22,.68,h)+vec3(0.,.26,.66)*smoothstep(.66,1.,h); }
vec3 fireOf(vec3 c,float h){ return c*c*1.15*smoothstep(0.,.4,h)+(c*.55)*smoothstep(.3,.7,h)+(1.-c)*.8*smoothstep(.66,1.,h); }
`;

export function context(canvas: HTMLCanvasElement): WebGLRenderingContext | null {
  return canvas.getContext("webgl", { alpha: true, premultipliedAlpha: true, antialias: false, depth: false, powerPreference: "high-performance" });
}

export function program(gl: WebGLRenderingContext, vs: string, fs: string, octaves: number) {
  const make = (type: number, src: string) => {
    const s = gl.createShader(type)!;
    gl.shaderSource(s, src);
    gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS) && !gl.isContextLost()) throw new Error(gl.getShaderInfoLog(s) ?? "shader");
    return s;
  };
  const p = gl.createProgram()!;
  gl.attachShader(p, make(gl.VERTEX_SHADER, vs));
  gl.attachShader(p, make(gl.FRAGMENT_SHADER, `precision highp float;\n#define OCT ${octaves}\n${fs}`));
  gl.linkProgram(p);
  if (!gl.getProgramParameter(p, gl.LINK_STATUS) && !gl.isContextLost()) throw new Error(gl.getProgramInfoLog(p) ?? "link");
  const at: Record<string, WebGLUniformLocation | null> = {};
  return { p, u: (name: string) => (at[name] ??= gl.getUniformLocation(p, name)) };
}

export const QUAD = "attribute vec2 a; void main(){ gl_Position=vec4(a,0.,1.); }";

/** One triangle that covers the whole canvas. */
export function screen(gl: WebGLRenderingContext) {
  const b = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, b);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  return b;
}

export type RGB = [number, number, number];
/** The home and away colours of the stat bars, as light. */
export const SIDE: Record<"home" | "away", RGB> = { home: [0.24, 1, 0.62], away: [1, 0.72, 0.16] };

export const clamp = (v: number, a = 0, b = 1) => Math.min(b, Math.max(a, v));
export const ramp = (a: number, b: number, v: number) => { const t = clamp((v - a) / (b - a)); return t * t * (3 - 2 * t); };
export const calm = () => typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches;
/** Phones get less detail from the start; anything that still cannot keep up is turned down while it runs. */
export const small = () => typeof window !== "undefined" && (window.innerWidth < 800 || (navigator.hardwareConcurrency ?? 8) <= 4);
