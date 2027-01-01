/** Fire along the stat bars. One small canvas lies over the three bars; each lit half gets a burning head at its tip, with
 *  flames streaming back and licking upwards, and as much of it as the number deserves. */
import { context, NOISE, program, QUAD, screen, SIDE, small } from "./gl";

const MAX = 4;
const PAPER: typeof SIDE = { home: [0.1, 0.72, 0.46], away: [1, 0.6, 0.08] };      // the same two, strong enough for the light theme
const FRAG = `
uniform vec2 uRes; uniform float uT,uN; uniform vec4 uBar[${MAX}]; uniform vec4 uCol[${MAX}]; uniform float uH,uLight;
${NOISE}
void main(){
  vec2 p=vec2(gl_FragCoord.x,uRes.y-gl_FragCoord.y); vec4 o=vec4(0.);
  for(int i=0;i<${MAX};i++){ if(float(i)>=uN) break;
    vec4 b=uBar[i]; float fire_=uCol[i].a, s=sign(b.y-b.x), L=abs(b.y-b.x);           // b: root x, tip x, middle y, heat
    if(fire_<.01||abs(p.y-b.z)>uH*6.) continue;
    vec2 q=vec2((b.y-p.x)*s,b.z-p.y)/uH;                                              // x: back from the tip, y: up, in bar heights
    float n=fbm(vec2(q.x*.5-uT*3.2,q.y*.62-uT*2.1)), n2=fbm(vec2(q.x*1.1-uT*4.6,q.y*1.0-uT*3.6+n*2.));
    float len=max(.5,min(L/uH,3.+14.*fire_)), back=clamp(q.x/len,0.,1.), rise=(.6+3.*fire_)*(1.-back*.7);
    float up=q.y>0.?q.y/rise:-q.y/.62; float body=q.x>0.?(1.-up)*(1.-back*.85):1.-length(vec2(q.x/(.75+.5*fire_),up*.9));
    float h=clamp(body*1.35+(n2-.6)*1.7*(.5+.5*clamp(q.y,0.,1.)),0.,1.)*smoothstep(0.,.2,fire_)*(1.-smoothstep(.45,1.,back));
    if(uLight>.5){ float a=smoothstep(.04,.42,h); o=vec4(min(fireOf(uCol[i].rgb,.32+h*.6),1.)*a,a)+o*(1.-a); continue; }  // on white paper fire needs body, not glow
    o=vec4(fireOf(uCol[i].rgb,h)*h*1.1,h*.45)+o*(1.-h*.45);
    float g=exp(-length(q*vec2(1.,1.))*.95)*fire_; o.rgb+=uCol[i].rgb*g*.55; o.a+=g*.12;
  }
  gl_FragColor=o; }`;

/** root and tip in CSS pixels from the canvas's left edge, y = the middle of the bar, heat 0..1 */
export interface Flame { root: number; tip: number; y: number; heat: number; side: "home" | "away" }

export class Bars {
  private gl; private prog; private tri; private raf = 0; private last = 0; private t = Math.random() * 50; private seen = true; private gone = false;
  private now: Flame[] = []; private want: Flame[] = []; private eye: IntersectionObserver;

  constructor(private canvas: HTMLCanvasElement, private height = 12) {
    const gl = context(canvas);
    if (!gl) throw new Error("no WebGL");
    this.gl = gl; this.prog = program(gl, QUAD, FRAG, 3); this.tri = screen(gl);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    this.eye = new IntersectionObserver(([e]) => { this.seen = e.isIntersecting; this.wake(); });
    this.eye.observe(canvas);
  }

  /** Always the same flames in the same order, so each one glides to its new length. */
  set(flames: Flame[]) { this.want = flames; if (this.now.length !== flames.length) this.now = flames.map((f) => ({ ...f, heat: 0 })); this.wake(); }

  private wake() { if (!this.raf && this.seen && !this.gone) this.raf = requestAnimationFrame(this.frame); }

  private frame = (at: number) => {
    this.raf = 0;
    if (this.gone || !this.seen || this.gl.isContextLost()) { this.last = 0; return; }
    const dt = this.last ? Math.min(0.05, (at - this.last) / 1000) : 0.016;
    if (this.last && dt < 0.02 && small()) { this.raf = requestAnimationFrame(this.frame); return; }   // phones: every other frame
    this.last = at; this.t = (this.t + dt) % 500;
    const k = 1 - Math.exp(-dt * 5);
    this.now.forEach((f, i) => { const w = this.want[i]; f.root = w.root; f.y = w.y; f.side = w.side; f.tip += (w.tip - f.tip) * k; f.heat += (w.heat - f.heat) * k; });
    this.draw();
    if (this.now.some((f, i) => f.heat > 0.01 || this.want[i].heat > 0.01)) this.raf = requestAnimationFrame(this.frame);
    else this.last = 0;
  };

  private draw() {
    const gl = this.gl, c = this.canvas, d = Math.min(window.devicePixelRatio || 1, 1.5), w = Math.round(c.clientWidth * d), h = Math.round(c.clientHeight * d);
    if (!w || !h) return;
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    const { p, u } = this.prog, lit = this.now.filter((f) => f.heat > 0.01).slice(0, MAX);
    if (!lit.length) return;
    gl.useProgram(p); gl.uniform2f(u("uRes"), w, h); gl.uniform1f(u("uT"), this.t); gl.uniform1f(u("uN"), lit.length); gl.uniform1f(u("uH"), this.height * d);
    const light = document.documentElement.dataset.theme === "light"; gl.uniform1f(u("uLight"), light ? 1 : 0);
    const bar = new Float32Array(MAX * 4), col = new Float32Array(MAX * 4);
    lit.forEach((f, i) => { bar.set([f.root * d, f.tip * d, f.y * d, f.heat], i * 4); col.set([...(light ? PAPER : SIDE)[f.side], f.heat], i * 4); });
    gl.uniform4fv(u("uBar"), bar); gl.uniform4fv(u("uCol"), col);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.tri); const a = gl.getAttribLocation(p, "a"); gl.enableVertexAttribArray(a); gl.vertexAttribPointer(a, 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }

  stop() { this.gone = true; cancelAnimationFrame(this.raf); this.eye.disconnect(); this.gl.getExtension("WEBGL_lose_context")?.loseContext(); }
}
