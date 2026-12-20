export type Mode = "Idle" | "Listening" | "Thinking" | "Speaking";

const vertex = `
attribute vec2 position;
varying vec2 uv;
void main() {
  uv = position;
  gl_Position = vec4(position, 0., 1.);
}`;

// Orthographic ray/sphere intersection. Sample translucent waves along the
// refracted ray, then composite the glass surface and two softbox reflections.
const fragment = `
precision highp float;
varying vec2 uv;
uniform float time, mode;
float shine(vec3 n, vec3 light, float power) {
  return pow(max(dot(n, normalize(light)), 0.), power);
}
void main() {
  float listening = float(mode == 1.);
  float thinking = float(mode == 2.);
  float speaking = float(mode == 3.);
  float beat = sin(time*6.)*.6 + sin(time*9.)*.4;
  float radius = .945 + .009*sin(time*1.4) + listening*(.017+.01*sin(time*4.)) + speaking*.024*beat;
  vec2 p = uv / radius;
  float r = length(p);
  if (r > 1.) discard;
  vec3 n = vec3(p, sqrt(max(0., 1.-r*r)));
  vec3 ray = refract(vec3(0.,0.,-1.), n, .76);
  float phase = time * (.6 + thinking*1.6 + listening*.7 + speaking*1.1);
  float tilt = .28 + .12*sin(phase) + thinking*phase;
  mat2 spin = mat2(cos(tilt),-sin(tilt),sin(tilt),cos(tilt));
  vec3 blue = vec3(.08,.32,.91);
  vec3 teal = vec3(.04,.83,.81);
  vec3 color = mix(blue,teal,smoothstep(-.8,.9,p.x+.25*p.y));
  color = mix(color,vec3(.87,.98,1.),.68*smoothstep(-.45,1.,p.y));
  for(int i=0; i<6; i++){
    float k = float(i);
    vec3 q = n + ray*(1.45-k*.22);
    vec2 v = spin*q.xy;
    float amp = .18 + listening*.13 + speaking*(.13+.12*beat);
    float d = v.y + amp*sin(3.7*v.x+phase+k*.68+q.z) + .06*cos(7.*v.x-phase) + .095*(k-2.5);
    vec3 tint = mix(blue,teal,.5+.5*cos(k+phase*.4));
    color = mix(color,tint,.52*exp(-abs(d)*5.));
    color += vec3(.46,.77,.94)*(.4*exp(-abs(d)*28.)+.38*exp(-abs(d)*160.));
  }
  float edge = pow(1.-n.z,1.6);
  color = mix(color,vec3(.08,.43,.81),edge);
  color += .58*shine(n,vec3(-.5,.72,.5),12.) + .65*shine(n,vec3(-.46,.69,.57),110.);
  color += vec3(.35,.73,.86)*shine(n,vec3(.4,-.8,.38),16.);
  color += vec3(.58,.82,1.)*exp(-abs(r-.94)*55.)*(.55+.4*sin(p.x*6.+p.y*3.));
  color += .76*smoothstep(.976,1.,r);
  gl_FragColor = vec4(color,1.-smoothstep(.993,1.,r));
}`;

const states = { Idle: 0, Listening: 1, Thinking: 2, Speaking: 3 };

export function mountOrb(canvas: HTMLCanvasElement, mode: () => Mode) {
  const gl = canvas.getContext("webgl", { alpha: true, premultipliedAlpha: false, depth: false, antialias: false });
  if (!gl) return;
  const program = gl.createProgram();
  if (!program) return;
  function attach(type: number, source: string) {
    const shader = gl!.createShader(type);
    if (!shader) return;
    gl!.shaderSource(shader, source);
    gl!.compileShader(shader);
    gl!.attachShader(program!, shader);
    gl!.deleteShader(shader);
  }
  attach(gl.VERTEX_SHADER, vertex);
  attach(gl.FRAGMENT_SHADER, fragment);
  gl.linkProgram(program);
  if (!gl.getProgramParameter(program, gl.LINK_STATUS)) {
    gl.deleteProgram(program);
    return;
  }
  gl.useProgram(program);
  const buffer = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1,-1, 3,-1, -1,3]), gl.STATIC_DRAW);
  const position = gl.getAttribLocation(program, "position");
  gl.enableVertexAttribArray(position);
  gl.vertexAttribPointer(position, 2, gl.FLOAT, false, 0, 0);
  const time = gl.getUniformLocation(program, "time");
  const state = gl.getUniformLocation(program, "mode");
  const reduced = matchMedia("(prefers-reduced-motion: reduce)");
  let frame = 0;
  let last = -Infinity;
  function draw(now: number) {
    if (document.hidden || gl!.isContextLost()) return;
    if (!reduced.matches) frame = requestAnimationFrame(draw);
    if (now - last < 1000 / (mode() === "Idle" ? 20 : 30)) return;
    last = now;
    gl!.uniform1f(time, reduced.matches ? 0 : now / 1000);
    gl!.uniform1f(state, states[mode()]);
    gl!.clear(gl!.COLOR_BUFFER_BIT);
    gl!.drawArrays(gl!.TRIANGLES, 0, 3);
    canvas.hidden = false;
  }
  function refresh() {
    cancelAnimationFrame(frame);
    const size = Math.min(640, Math.ceil(canvas.parentElement!.clientWidth * devicePixelRatio));
    canvas.width = canvas.height = size;
    gl!.viewport(0, 0, size, size);
    last = -Infinity;
    draw(performance.now());
  }
  function lost() {
    cancelAnimationFrame(frame);
    canvas.hidden = true;
  }
  const resize = new ResizeObserver(refresh);
  resize.observe(canvas.parentElement!);
  reduced.addEventListener("change", refresh);
  document.addEventListener("visibilitychange", refresh);
  canvas.addEventListener("webglcontextlost", lost);
  return () => {
    lost();
    resize.disconnect();
    reduced.removeEventListener("change", refresh);
    document.removeEventListener("visibilitychange", refresh);
    canvas.removeEventListener("webglcontextlost", lost);
    gl.deleteBuffer(buffer);
    gl.deleteProgram(program);
  };
}
