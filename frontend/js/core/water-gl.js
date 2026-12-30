/** Liquid in a rounded vessel. WebGL 2 draws the waves; without it, or with reduced motion, a still SVG shows the same level. */
const VERT = `#version 300 es
in vec2 p;out vec2 v;void main(){v=p*.5+.5;gl_Position=vec4(p,0.,1.);}`;
const FRAG = `#version 300 es
precision mediump float;in vec2 v;out vec4 o;uniform float level,time,kick;uniform vec3 deep,light,glass;uniform vec2 size;
float box(vec2 q,vec2 b,float r){vec2 d=abs(q)-b+r;return length(max(d,0.))+min(max(d.x,d.y),0.)-r;}
void main(){
  vec2 px=(v-.5)*size;float edge=box(px,size*.5-3.,min(size.x,size.y)*.24);
  float a=1.-smoothstep(-1.,1.,edge);if(a<=0.){o=vec4(0.);return;}
  float x=v.x*6.2831;float w=(.012+kick*.03);
  float s1=level+w*sin(x*1.2+time*1.7)+w*.6*sin(x*2.3-time*2.3);
  float s2=level+w*sin(x*1.1-time*1.4+2.)+w*.6*sin(x*1.9+time*1.9);
  float px1=1.5/size.y;float back=smoothstep(s2+px1,s2-px1,v.y),front=smoothstep(s1+px1,s1-px1,v.y);
  if(level<=.002){back=0.;front=0.;}
  vec3 c=mix(glass,mix(light,glass,.45),back);
  c=mix(c,mix(deep,light,smoothstep(0.,max(level,.01),v.y)),front);
  c+=front*.10*smoothstep(.02,0.,abs(v.y-s1));
  for(int i=0;i<9;i++){float f=float(i);vec2 b=vec2(fract(f*.37+.13)+.02*sin(time+f),fract(f*.61+time*(.05+.02*fract(f*.7))));
    float d=length((v-vec2(b.x,b.y*level))*size)-(2.+3.*fract(f*.53));c+=front*.16*(1.-smoothstep(0.,1.5,abs(d)-.4));}
  c+=.10*smoothstep(3.,0.,abs(edge+5.))+.07*smoothstep(.10,.0,abs(v.x-.16))*smoothstep(.1,.4,v.y)*smoothstep(.95,.7,v.y);
  c=mix(c,mix(deep,light,.55),.75*(1.-smoothstep(1.,3.5,abs(edge+2.))));
  o=vec4(c*a,a);}`;
const rgb = name => {
  const d = document.createElement('canvas').getContext('2d');
  d.fillStyle = getComputedStyle(document.documentElement).getPropertyValue(name).trim() || '#83C9F4';
  d.fillRect(0, 0, 1, 1);
  return [...d.getImageData(0, 0, 1, 1).data].slice(0, 3).map(c => c / 255);
};
export function waterVessel(level = 0) {
  const box = document.createElement('div');
  box.className = 'vessel';
  const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const canvas = document.createElement('canvas');
  const gl = still ? null : canvas.getContext('webgl2', { premultipliedAlpha: true, antialias: false });
  let shown = 0, target = level, kick = 0, visible = false, colors, frame = 0;
  const flat = () => { box.innerHTML = '<div class="flat"><i></i></div>'; box.querySelector('i').style.height = `${target * 100}%`; };
  box.set = v => { kick = Math.min(1, kick + Math.abs(v - target) * 6 + .15); target = v; if (!gl) flat(); };
  if (!gl) { flat(); return box; }
  const make = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const prog = gl.createProgram();
  gl.attachShader(prog, make(gl.VERTEX_SHADER, VERT));
  gl.attachShader(prog, make(gl.FRAGMENT_SHADER, FRAG));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) { flat(); return box; }
  gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const at = gl.getAttribLocation(prog, 'p');
  gl.enableVertexAttribArray(at);
  gl.vertexAttribPointer(at, 2, gl.FLOAT, false, 0, 0);
  const U = Object.fromEntries(['level', 'time', 'kick', 'deep', 'light', 'glass', 'size'].map(n => [n, gl.getUniformLocation(prog, n)]));
  box.append(canvas);
  const palette = () => { colors = { deep: rgb('--sky-mark'), light: rgb('--sky'), glass: rgb('--raised').map((c, i) => c * .88 + rgb('--sky')[i] * .12) }; };
  palette();
  const themes = new MutationObserver(palette);
  themes.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme'] });
  let seen = false;
  function draw(now) {
    frame = 0;
    if (!box.isConnected) { if (seen) { themes.disconnect(); watch.disconnect(); gl.getExtension('WEBGL_lose_context')?.loseContext(); } return; }
    seen = true;
    if (!visible) return;
    const scale = Math.min(2, devicePixelRatio), w = Math.round(box.clientWidth * scale), h = Math.round(box.clientHeight * scale);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; gl.viewport(0, 0, w, h); }
    shown += (target - shown) * .05; kick *= .98;
    gl.uniform1f(U.level, shown * .94); gl.uniform1f(U.time, now / 1000); gl.uniform1f(U.kick, kick); gl.uniform2f(U.size, w, h);
    for (const k of ['deep', 'light', 'glass']) gl.uniform3fv(U[k], colors[k]);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
    frame = requestAnimationFrame(draw);
  }
  const watch = new IntersectionObserver(([e]) => { visible = e.isIntersecting; if (!frame) frame = requestAnimationFrame(draw); });
  watch.observe(box);
  canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); if (box.isConnected) flat(); });
  return box;
}
