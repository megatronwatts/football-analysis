/** The effects over the live picture: the burning ball and GOAL! lettering, sparks, and flames at the edge when an attack gets hot.
 *
 *  Coordinates: the picture is 1 high and `aspect` wide, (0,0) is the middle, y points up. One fragment shader draws the big
 *  shapes and one point list draws the small ones. It only runs while there is something to show. */
import { clamp, context, NOISE, program, QUAD, ramp, screen, SIDE, small, type RGB } from "./gl";

const MAIN = `
uniform vec2 uRes; uniform float uT,uDim,uFlash,uLines,uTrail,uLen,uSpin,uText,uBurn,uEdgeL,uEdgeR;
uniform vec3 uBall,uTint,uEdgeC; uniform vec2 uDir,uFocus,uRingA,uRingB; uniform vec4 uBox,uSize,uShow; uniform sampler2D uTex;
${NOISE}
// A football: black where the surface looks at one of 12 corners of an icosahedron, seams halfway between neighbours.
vec3 leather(vec3 n){
  const float g=.850651,k=.525731; float b1=-1.,b2=-1.,pent=-1.; vec3 m=abs(n);
  // by symmetry the nearest corner is one of these three
  float c0=max(m.y*g+m.x*k,max(m.z*g+m.y*k,m.x*g+m.z*k)); pent=c0;
  // centres of the 20 faces: (1,1,1) and the three cyclic (0, 1/phi, phi)
  float f0=(m.x+m.y+m.z)*.57735;
  float f1=m.x*.356822+m.y*.0+m.z*.934172, f2=m.y*.356822+m.x*.934172, f3=m.z*.356822+m.y*.934172;
  b1=max(f0,max(f1,max(f2,f3)));
  float mn=min(f0,min(f1,min(f2,f3)));
  b2=-1.; if(f0<b1)b2=max(b2,f0); if(f1<b1)b2=max(b2,f1); if(f2<b1)b2=max(b2,f2); if(f3<b1)b2=max(b2,f3);
  b2=max(b2,max(f1-2.*.356822*m.x,max(f2-2.*.356822*m.y,f3-2.*.356822*m.z))); // the neighbour on the other side of a mirror
  float black=smoothstep(.930,.940,pent);
  float seam=1.-smoothstep(.004,.016,b1-b2);
  return mix(vec3(.96),vec3(.05,.05,.07),max(black,seam*.75));
}
mat3 turn(float a){ float c=cos(a),s=sin(a); vec3 x=normalize(vec3(.45,.85,.25)); float o=1.-c;
  return mat3(o*x.x*x.x+c,o*x.x*x.y-x.z*s,o*x.z*x.x+x.y*s, o*x.x*x.y+x.z*s,o*x.y*x.y+c,o*x.y*x.z-x.x*s, o*x.z*x.x-x.y*s,o*x.y*x.z+x.x*s,o*x.z*x.z+c); }
// The lettering at a point of its 1024x320 box. Each letter has its own size and strength, so they can land one by one.
vec4 one(vec2 q,float x,float i,float size,float show){ vec2 l=(q-vec2(x,148.))/max(size,.01); if(show<=0.||abs(l.x)>159.||abs(l.y)>159.) return vec4(0.);
  return texture2D(uTex,vec2((l.x+160.+i*320.)/1280.,l.y/320.+.5))*show; }
vec4 letters(vec2 uv){ vec2 q=uv*vec2(1024.,320.); return max(max(one(q,168.,0.,uSize.x,uShow.x),one(q,604.,1.,uSize.y,uShow.y)),max(one(q,772.,2.,uSize.z,uShow.z),one(q,896.,3.,uSize.w,uShow.w))); }
void over(inout vec4 o,vec4 c){ o=c+o*(1.-c.a); }
float ring(vec2 p,vec2 r){ if(r.y<=0.) return 0.; float d=length(p-uFocus)-r.x; return r.y*(exp(-d*d*2200.)+.45*exp(-abs(d+.02)*26.)*step(d,0.)); }
void main(){
  vec2 p=(gl_FragCoord.xy-.5*uRes)/uRes.y; float asp=uRes.x/uRes.y; vec4 o=vec4(0.,0.,0.,uDim*(.72+.5*dot(p,p)));
  o.a=min(o.a,.92);

  // flames at the edge the attack is heading for
  if(uEdgeL+uEdgeR>.01){
    float e=p.x<0.?uEdgeL:uEdgeR, d=asp*.5-abs(p.x);
    float n=fbm(vec2(d*7.-uT*.9,p.y*5.-uT*1.7)); float reach=.03+.14*e*(.15+n*n*1.9);
    float h=clamp((1.-d/reach)*.85+(n-.5)*1.7,0.,1.)*(1.-smoothstep(.7,1.5,d/reach))*e*smoothstep(-.5,-.2,p.y+.22*n)*step(d,reach*1.6);
    float a=smoothstep(.03,.5,h)*.88; over(o,vec4(min(fire(.34+h*.5),1.)*a,a));
  }

  // anime speed lines racing to the focus
  if(uLines>.01){
    vec2 q=p-uFocus; float a=atan(q.y,q.x),r=length(q); float s=floor(a*26.),k=hash(vec2(s,floor(uT*14.)));
    float w=abs(fract(a*26.)-.5)*2.; float l=smoothstep(.55,1.,k)*(1.-smoothstep(.1,.85,w))*smoothstep(.16+.3*hash(vec2(k,s)),.95,r);
    over(o,vec4(mix(vec3(1.),uTint,.35),1.)*l*uLines*.8);
  }
  float rg=ring(p,uRingA)+ring(p,uRingB); o.rgb+=mix(vec3(1.,.75,.4),uTint,.4)*rg;

  // burning letters: each point looks down for a letter it could be the flame of
  if(uText>.01){
    vec2 q=(p-uBox.xy)/uBox.zw; // -1..1 inside the box
    if(abs(q.x)<1.15&&q.y>-1.6&&q.y<2.5){
      vec2 uv=q*vec2(.5,.5)+.5; float n=fbm(vec2(p.x*9.,p.y*6.-uT*2.6)), up=0.;
      float dith=hash(gl_FragCoord.xy+fract(uT)*61.);
      for(int i=0;i<12;i++){ float s=(float(i)+dith)/12.; vec2 j=vec2((noise(vec2(p.x*13.+s*5.,p.y*9.-uT*4.+s*3.))-.5)*.09*s,-s*(.16+.42*noise(vec2(p.x*7.,uT*1.8))));
        vec2 t=uv+j; if(t.y<1.3&&t.y>-.3) up=max(up,letters(t).b*(1.-s)); }
      float h=clamp(up*1.9-(1.-n)*1.1,0.,1.)*uText*(1.-smoothstep(.35,.95,uBurn)); over(o,vec4(fire(h)*h*1.15,h*.55));
      vec4 m=letters(uv);
      float eat=uBurn<=0.?1.:smoothstep(-.02,.05,fbm(p*9.)-uBurn*1.1+(.5-uv.y)*-.25), lit=uBurn<=0.?0.:(1.-smoothstep(.0,.14,abs(fbm(p*9.)-uBurn*1.1+(.5-uv.y)*-.25)))*m.g;
      float line=clamp(m.g-m.r,0.,1.)*eat; over(o,vec4(vec3(.16,.01,.0),1.)*line*uText);
      vec3 face=mix(vec3(1.,.30,.02),vec3(1.,.93,.62),smoothstep(.12,.9,1.-uv.y+.35*(n-.5))); face=mix(face,vec3(1.),smoothstep(.02,.0,abs(fract(uv.x*.5-uT*.45+uv.y*.12)-.5)-.02)*.7);
      over(o,vec4(face,1.)*m.r*eat*uText); o.rgb+=vec3(1.,.5,.12)*lit*uText;
    }
  }

  // the ball and its fire
  if(uBall.z>.001){
    vec2 q=(p-uBall.xy)/uBall.z; float d=length(q);
    if(uTrail>.01){
      float al=-dot(q,uDir),pe=dot(q,vec2(-uDir.y,uDir.x));
      float n=fbm(vec2(al*.55-uT*7.,pe*.95)); pe+=(n-.5)*max(al,0.)*.55; float n2=fbm(vec2(al*1.1-uT*10.,pe*1.9+n*1.5));
      float back=clamp(al/uLen,0.,1.);
      float body=al>0.?(1.524-abs(pe)*mix(.952,2.9,back))*(1.-back*.92):1.524-.952*d;
      float h=clamp(min(body,1.05)*1.45+(n2-.62)*1.9*(.35+back),0.,1.)*uTrail*(1.-smoothstep(.6,1.,back));
      over(o,vec4(fire(h)*h*1.2,h*.6)); o.rgb+=vec3(1.,.35,.08)*uTrail*.22*exp(-max(d-1.,0.)*.9);
    }
    if(d<1.03){
      vec3 n=vec3(q,sqrt(max(0.,1.-d*d))); vec3 c=leather(turn(uSpin)*n);
      float l=.28+.85*max(0.,dot(n,normalize(vec3(-.35,.65,.7)))); c*=l; c+=pow(max(0.,dot(reflect(vec3(0,0,-1),n),normalize(vec3(-.35,.65,.7)))),22.)*.35;
      float rim=pow(1.-n.z,2.2); c=mix(c,vec3(1.,.55,.15),rim*.85*uTrail); float a=1.-smoothstep(.97,1.03,d); over(o,vec4(c,1.)*a);
    }
  }
  over(o,vec4(1.,.97,.9,1.)*uFlash);
  gl_FragColor=o;
}`;

const DOTS_V = `attribute vec4 a; attribute vec4 c; attribute vec2 k; uniform vec2 uRes; varying vec4 vc; varying vec2 vk;
void main(){ gl_Position=vec4(a.x*2.*uRes.y/uRes.x,a.y*2.,0.,1.); gl_PointSize=a.z*uRes.y; vc=c; vk=vec2(a.w,k.x); }`;
const DOTS_F = `uniform sampler2D uTex; varying vec4 vc; varying vec2 vk;
void main(){ vec2 q=gl_PointCoord-.5; float s=sin(vk.x),c=cos(vk.x); vec2 r=mat2(c,s,-s,c)*q;
  if(vk.y<-1.5){ float f=abs(r.x)*2./max(.15,abs(cos(vk.x*2.3))); if(f>.8||abs(r.y)>.22) discard; gl_FragColor=vec4(vc.rgb*(.72+.28*cos(vk.x*2.3)),1.)*vc.a; return; } // paper
  if(vk.y<-.5){ float d=length(q)*2.; float g=pow(max(0.,1.-d),2.2); gl_FragColor=vec4(vc.rgb*g+g*g*.7,g*.25)*vc.a; return; }          // spark
  if(max(abs(r.x),abs(r.y))>.36) discard; vec2 uv=(r/.72+.5); uv.x=(uv.x+vk.y)/8.; gl_FragColor=texture2D(uTex,uv)*vc.a; }`;

const EMOJI = ["⚽", "🔥", "🎉", "👏", "🤩", "⚡", "🏆", "🙌"];
const SPARK = -1, PAPER = -2;
interface Dot { x: number; y: number; vx: number; vy: number; size: number; rot: number; spin: number; life: number; age: number; c: RGB; kind: number; drag: number; fall: number }

const GOAL_S = 4.9, HIT = 0.95;
const FONT = "italic 900 200px 'Arial Black', 'Space Grotesk', Impact, sans-serif";

export class Stage {
  private gl: WebGLRenderingContext;
  private main; private dots; private tri; private buf; private text; private emoji;
  private raf = 0; private last = 0; private t = 0; private slow = 0; private scale: number;
  private list: Dot[] = [];
  private goal: { t: number; side: "home" | "away"; hit: boolean } | null = null;
  private edge = { l: 0, r: 0, tl: 0, tr: 0, c: SIDE.home };
  private gone = false;

  constructor(private canvas: HTMLCanvasElement, private onHit?: () => void) {
    const gl = context(canvas);
    if (!gl) throw new Error("no WebGL");
    this.gl = gl;
    this.scale = small() ? 0.6 : 0.85;
    this.main = program(gl, QUAD, MAIN, small() ? 3 : 4);
    this.dots = program(gl, DOTS_V, DOTS_F, 1);
    this.tri = screen(gl);
    this.buf = gl.createBuffer();
    this.text = this.texture(); this.letters(); this.emoji = this.texture();
    const e = document.createElement("canvas"); e.width = 1024; e.height = 128;
    const g = e.getContext("2d")!;
    g.font = "100px 'Apple Color Emoji','Segoe UI Emoji','Noto Color Emoji',sans-serif"; g.textAlign = "center"; g.textBaseline = "middle";
    EMOJI.forEach((m, i) => g.fillText(m, i * 128 + 64, 70));
    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, e);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    // draw one goal frame nobody sees: the graphics chip then has everything ready when a real one comes
    this.goal = { t: 1.3, side: "home", hit: true }; this.burst(0, 0, 1, [[0, 0, 0]], 0, 0.01);
    this.draw(0); this.goal = null; this.list = []; gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
  }

  private texture() {
    const gl = this.gl, t = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, t);
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    return t;
  }

  /** A goal: about five seconds, during the game's own celebration. */
  score(side: "home" | "away") { this.goal = { t: 0, side, hit: false }; this.wake(); }

  /** How hot the attack is (0..1) and which end of the picture it is going for. */
  heat(level: number, right: boolean, side: "home" | "away") {
    this.edge.tl = right ? 0 : level; this.edge.tr = right ? level : 0;
    if (level > 0) this.edge.c = SIDE[side];
    this.wake();
  }

  /** A handful of sparks at the picture's edge, for the smaller moments. */
  sparks(x: number, y: number, side: "home" | "away", n = 26) { this.burst(x, y, n, [SIDE[side]], 0.5, 0.012); this.wake(); }

  private burst(x: number, y: number, n: number, colors: RGB[], speed: number, size: number) {
    for (let i = 0; i < n; i++) {
      const a = Math.random() * 6.283, v = speed * (0.25 + Math.random() ** 2);
      this.list.push({ x, y, vx: Math.cos(a) * v * 1.25, vy: Math.sin(a) * v + 0.1, size: size * (0.6 + Math.random() * 1.6), rot: 0, spin: 0, life: 0.5 + Math.random() * 1.1, age: 0,
        c: colors[i % colors.length], kind: SPARK, drag: 2.1, fall: 0.35 });
    }
  }

  private wake() { if (!this.raf && !this.gone) { this.last = 0; this.raf = requestAnimationFrame(this.frame); } }

  private frame = (now: number) => {
    this.raf = 0;
    if (this.gone || this.gl.isContextLost()) return;
    const gap = this.last ? (now - this.last) / 1000 : 0.016;
    this.last = now;
    // a device that cannot keep up gets a smaller picture to draw, which fire hides well
    if (gap > 0.026 && gap < 0.2) { if (++this.slow > 12 && this.canvas.width > 480) { this.scale *= 0.75; this.slow = 0; } } else this.slow = Math.max(0, this.slow - 0.2);
    this.step(Math.min(gap, 0.05));
    const busy = this.goal || this.list.length || this.edge.l + this.edge.r + this.edge.tl + this.edge.tr > 0.01;
    if (busy) this.raf = requestAnimationFrame(this.frame);
    else { this.gl.clearColor(0, 0, 0, 0); this.gl.clear(this.gl.COLOR_BUFFER_BIT); }
  };

  step(dt: number) {
    this.t = (this.t + dt) % 500;
    const e = this.edge, k = 1 - Math.exp(-dt * 3.5);
    e.l += (e.tl - e.l) * k; e.r += (e.tr - e.r) * k;
    for (const d of this.list) {
      d.age += dt; if (d.age < 0) continue;
      const f = Math.exp(-d.drag * dt);
      d.vx *= f; d.vy = d.vy * f - d.fall * dt; d.x += d.vx * dt; d.y += d.vy * dt; d.rot += d.spin * dt;
    }
    this.list = this.list.filter((d) => d.age < d.life && d.y > -0.65);
    if (this.goal && (this.goal.t += dt) > GOAL_S) this.goal = null;
    this.draw(dt);
  }

  /** G, A, L and ! side by side, drawn once; the ball takes the place of the O. Red = face, green = outline, blue = a soft
   *  glow around the letter, which is where its flames come from. */
  private letters() {
    const c = document.createElement("canvas"); c.width = 1280; c.height = 320;
    const g = c.getContext("2d")!;
    g.fillStyle = "#000"; g.fillRect(0, 0, 1280, 320);
    g.globalCompositeOperation = "lighter"; g.font = FONT; g.textAlign = "center"; g.textBaseline = "middle"; g.lineJoin = "round"; g.lineWidth = 26;
    ["G", "A", "L", "!"].forEach((ch, i) => {
      const x = i * 320 + 160, y = 160;
      g.strokeStyle = "#0f0"; g.strokeText(ch, x, y); g.fillStyle = "#f00"; g.fillText(ch, x, y);
      g.save(); g.shadowColor = "#00f"; g.shadowBlur = 26; g.shadowOffsetX = 4000; g.strokeStyle = "#00f"; g.strokeText(ch, x - 4000, y); g.restore();   // only the shadow lands on the canvas
    });
    const gl = this.gl;
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, true);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, c);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL, false);
  }

  private draw(dt: number) {
    const gl = this.gl, c = this.canvas, { clientWidth: cw, clientHeight: ch } = c;
    if (!cw || !ch) return;
    const k = Math.min(Math.max(this.scale * Math.min(window.devicePixelRatio || 1, 2), 360 / cw), 1280 / cw);
    const w = Math.max(2, Math.round(cw * k)), h = Math.max(2, Math.round(ch * k));
    if (c.width !== w || c.height !== h) { c.width = w; c.height = h; }
    gl.viewport(0, 0, w, h); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT);
    const asp = w / h, g = this.goal, { p, u } = this.main;
    const f = (n: string, ...v: number[]) => { const at = u(n); if (v.length === 1) gl.uniform1f(at, v[0]); else if (v.length === 2) gl.uniform2f(at, v[0], v[1]); else if (v.length === 3) gl.uniform3f(at, v[0], v[1], v[2]); else gl.uniform4f(at, v[0], v[1], v[2], v[3]); };

    let ball = [0, 0, 0], dir = [1, 0], trail = 0, len = 7, dim = 0, flash = 0, lines = 0, text = 0, burn = 0, focus = [0, 0], ringA = [0, 0], ringB = [0, 0];
    const box = [0, 0.05, Math.min(0.78, asp * 0.46), 0]; box[3] = box[2] * 320 / 1024;
    const size = [1, 1, 1, 1], show = [0, 0, 0, 0];
    const spot = [box[0] + box[2] * (386 / 512 - 1), box[1] - box[3] * 0.06], ballR = box[3] * 0.5;
    if (g) {
      const t = g.t, s = g.side === "home" ? -1 : 1, out = ramp(GOAL_S - 0.75, GOAL_S, t);
      dim = ramp(0, 0.35, t) * 0.62 * (1 - out);
      if (t < HIT + 0.16) {                                   // in from the scorers' side, swinging, straight at the viewer
        const at = (q: number) => { const m = clamp(q / HIT, 0, 1.2), e2 = m * m * (1.6 - 0.6 * m); return [s * (asp * 0.5 + 0.25) * (1 - e2), 0.34 * Math.sin(m * 2.6) * (1 - m) - 0.16 * (1 - e2), 0.035 + 0.13 * m ** 3 + ramp(0.94, 1.17, m) * 0.9]; };
        const a = at(t), b = at(t - 0.02), dx = a[0] - b[0], dy = a[1] - b[1], n = Math.hypot(dx, dy) || 1;
        ball = a; dir = [dx / n, dy / n]; trail = 1 - ramp(HIT, HIT + 0.14, t); len = 8.5 * (1 - 0.5 * ramp(0.5, HIT, t));
        focus = [a[0], a[1]]; lines = ramp(0.1, 0.6, t) * (1 - ramp(HIT, HIT + 0.16, t));
        if (trail > 0.5 && dt > 0) this.embers(a[0], a[1], a[2], dir);
      }
      if (!g.hit && t >= HIT) {
        g.hit = true; this.onHit?.();
        this.burst(0, 0, small() ? 90 : 170, [[1, 0.5, 0.12], [1, 0.75, 0.3], SIDE[g.side]], 1.5, 0.02);
        this.party(g.side, asp);
      }
      const a = t - HIT;
      if (a >= 0) {
        flash = a < 0.05 ? 0.6 : 0.6 * Math.exp(-(a - 0.05) * 11);          // one flash only
        ringA = [a * 1.5, Math.max(0, 1 - a * 1.5)]; ringB = [Math.max(0, a - 0.12) * 1.05, a > 0.12 ? Math.max(0, 0.8 - (a - 0.12) * 1.2) : 0];
        lines = Math.max(lines, 0.55 * Math.exp(-a * 2.4));
        text = ramp(0.12, 0.2, a); burn = ramp(GOAL_S - 1.0, GOAL_S - 0.1, t);
        if (burn > 0) { burn = 0.05 + burn; text *= 1 - ramp(GOAL_S - 0.25, GOAL_S, t); }
        for (let i = 0; i < 4; i++) {
          const v = clamp((a - 0.12 - i * 0.075) / 0.3);
          size[i] = 1 + (1 - v) ** 2 * 1.7 - Math.sin(v * Math.PI) * 0.12; show[i] = Math.min(1, v * 2.5);
        }
        const z = 1 + a * 0.012; box[2] *= z; box[3] *= z;
        const d = clamp((a - 0.3) / 0.34);                                  // the ball drops into the O
        if (d > 0) {
          const bounce = d < 1 ? 1 - d * d : 0, after = a - 0.64, hop = after > 0 && after < 0.3 ? Math.sin(after / 0.3 * Math.PI) * 0.035 : 0;
          const rise = ramp(GOAL_S - 0.8, GOAL_S - 0.1, t);                 // and leaves upwards
          ball = [spot[0], spot[1] + bounce * 0.8 + hop + rise * rise * 1.1, ballR]; dir = [0, rise > 0.02 ? 1 : -1]; trail = 0.95; len = rise > 0.02 ? 1.2 + 4 * rise : 2.3 + bounce * 3;
        }
      }
    }
    gl.useProgram(p);
    f("uRes", w, h); f("uT", this.t); f("uDim", dim); f("uFlash", flash); f("uLines", lines); f("uTrail", trail); f("uLen", len); f("uSpin", this.t * 7);
    f("uText", text); f("uBurn", burn); f("uEdgeL", this.edge.l); f("uEdgeR", this.edge.r); f("uEdgeC", ...this.edge.c); f("uTint", ...(g ? SIDE[g.side] : SIDE.home));
    f("uBall", ball[0], ball[1], ball[2]); f("uDir", dir[0], dir[1]); f("uFocus", focus[0], focus[1]); f("uRingA", ringA[0], ringA[1]); f("uRingB", ringB[0], ringB[1]); f("uSize", ...size); f("uShow", ...show); f("uBox", box[0], box[1], box[2], box[3]);
    gl.bindTexture(gl.TEXTURE_2D, this.text);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.tri);
    gl.enableVertexAttribArray(0); gl.disableVertexAttribArray(1); gl.disableVertexAttribArray(2);
    gl.bindAttribLocation(p, 0, "a"); const at = gl.getAttribLocation(p, "a");
    gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    this.drawDots(w, h);
  }

  private embers(x: number, y: number, r: number, dir: number[]) {
    for (let i = 0; i < 3; i++) this.list.push({ x: x + (Math.random() - 0.5) * r * 1.6, y: y + (Math.random() - 0.5) * r * 1.6, vx: -dir[0] * 0.35 + (Math.random() - 0.5) * 0.3, vy: -dir[1] * 0.35 + Math.random() * 0.3,
      size: 0.008 + Math.random() * 0.016, rot: 0, spin: 0, life: 0.35 + Math.random() * 0.6, age: 0, c: [1, 0.45 + Math.random() * 0.3, 0.12], kind: SPARK, drag: 1.5, fall: -0.15 });
  }

  /** Paper in the scorers' colour and a few emoji, thrown up from both lower corners. */
  private party(side: "home" | "away", asp: number) {
    const many = small() ? 0.6 : 1, c: RGB[] = [SIDE[side], [1, 1, 1], [0.95, 0.05, 0.17]];
    for (let i = 0; i < 110 * many; i++) {
      const s = i % 2 ? 1 : -1, emoji = i % 9 === 0;
      this.list.push({ x: s * asp * 0.5, y: -0.45, vx: -s * (0.35 + Math.random() * 1.25) * Math.min(1, asp / 1.5), vy: 1.1 + Math.random() * 1.2, size: emoji ? 0.1 + Math.random() * 0.05 : 0.028 + Math.random() * 0.02,
        rot: emoji ? (Math.random() - 0.5) * 0.8 : Math.random() * 6, spin: (Math.random() - 0.5) * (emoji ? 2.4 : 9), life: 2.4 + Math.random() * 1.4, age: -Math.random() * (emoji ? 0.7 : 0.35), c: c[i % 3], kind: emoji ? Math.floor(Math.random() * EMOJI.length) : PAPER, drag: 1.15, fall: 0.95 });
    }
  }

  private drawDots(w: number, h: number) {
    const gl = this.gl, n = this.list.length;
    if (!n) return;
    const d = new Float32Array(n * 10);
    this.list.forEach((q, i) => {
      const a = q.age < 0 ? 0 : q.kind === SPARK ? 1 - q.age / q.life : clamp((q.life - q.age) * 2.5), pop = q.kind >= 0 ? clamp(q.age * 6) : 1;
      d.set([q.x, q.y, q.size * (q.kind === SPARK ? 0.5 + 0.5 * a : pop) * (q.kind >= 0 ? 1.4 : 1), q.rot, q.c[0], q.c[1], q.c[2], a, q.kind, 0], i * 10);
    });
    const { p, u } = this.dots;
    gl.useProgram(p); gl.uniform2f(u("uRes"), w, h); gl.bindTexture(gl.TEXTURE_2D, this.emoji);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf); gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW);
    ([["a", 4, 0], ["c", 4, 16], ["k", 2, 32]] as [string, number, number][]).forEach(([name, size, off]) => { const at = gl.getAttribLocation(p, name); if (at >= 0) { gl.enableVertexAttribArray(at); gl.vertexAttribPointer(at, size, gl.FLOAT, false, 40, off); } });
    gl.drawArrays(gl.POINTS, 0, n);
  }

  /** For checks: jump to a moment of the goal. */
  seek(t: number, side: "home" | "away" = "home") { this.list = []; this.goal = { t: 0, side, hit: false }; for (let x = 0; x < t; x += 1 / 60) this.step(1 / 60); cancelAnimationFrame(this.raf); this.raf = 0; }

  stop() { this.gone = true; cancelAnimationFrame(this.raf); this.gl.getExtension("WEBGL_lose_context")?.loseContext(); }
}
