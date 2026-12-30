export type Stroke = { dot: number; turn: number; rank: number; pts: number[][] };
export type Frame = { left: number; top: number; width: number; height: number };
export type Flour = { draw: (held: boolean[]) => void; close: () => void; end: () => void };

const DENSITY = 760;
const SPREAD = 0.046;
const ARC = 0.105;
const SETTLE = 0.22;
const ROUND = 1.9;
const NEVER = 1e6;
const FIELDS = 8;

const placing = `
attribute vec2 spot;
attribute vec2 drift;
attribute float along;
attribute float size;
attribute float shade;
attribute float born;
uniform vec2 scale;
uniform vec2 shift;
uniform float now;
uniform float unit;
uniform vec2 light;
varying float alpha;
void main() {
  float on = born >= 0.0 ? smoothstep(0.0, ${SETTLE}, now - born) : 1.0 - smoothstep(0.0, ${SETTLE}, now + born);
  float away = (fract(along - light.x + 0.5) - 0.5) * 16.0;
  float glow = light.y * exp(-away * away);
  gl_Position = vec4((spot + drift * (1.0 - on + glow * 0.12)) * scale + shift, 0.0, 1.0);
  gl_PointSize = size * unit * (1.0 + glow * 0.9);
  alpha = on * mix(shade, 1.0, glow);
}`;
const colouring = `
precision mediump float;
uniform vec3 colour;
varying float alpha;
void main() {
  float cover = alpha * smoothstep(0.5, 0.28, length(gl_PointCoord - 0.5));
  gl_FragColor = vec4(colour * cover, cover);
}`;

function program(gl: WebGLRenderingContext): WebGLProgram | null {
  const made = gl.createProgram();
  for (const [kind, text] of [
    [gl.VERTEX_SHADER, placing],
    [gl.FRAGMENT_SHADER, colouring],
  ] as const) {
    const shader = gl.createShader(kind);
    if (!shader) return null;
    gl.shaderSource(shader, text);
    gl.compileShader(shader);
    gl.attachShader(made, shader);
  }
  gl.linkProgram(made);
  return gl.getProgramParameter(made, gl.LINK_STATUS) ? made : null;
}

function at(pts: number[][], t: number, axis: 0 | 1): number {
  const [a = 0, b = 0, c = 0, d = 0] = pts.map((point) => point[axis] ?? 0);
  const u = 1 - t;
  return u * u * u * a + 3 * u * u * t * b + 3 * u * t * t * c + t * t * t * d;
}

function lengthOf(pts: number[][]): number {
  let length = 0;
  for (let step = 1; step <= 8; step++)
    length += Math.hypot(
      at(pts, step / 8, 0) - at(pts, (step - 1) / 8, 0),
      at(pts, step / 8, 1) - at(pts, (step - 1) / 8, 1),
    );
  return length;
}

const heap = (spread: number) => (Math.random() + Math.random() + Math.random() - 1.5) * spread;

function grainsOf(strokes: Stroke[], wait: number) {
  const grains: number[] = [];
  const dots: number[] = [];
  const delays: number[] = [];
  strokes.forEach(({ dot, turn, rank, pts }, order) => {
    const count = Math.round(lengthOf(pts) * DENSITY);
    for (let index = 0; index < count; index++) {
      const t = (index + Math.random()) / count;
      const stray = Math.random() < 0.03 ? 2.2 : 1;
      const spread = (SPREAD * stray) / 0.75;
      grains.push(
        at(pts, t, 0) + heap(spread),
        at(pts, t, 1) + heap(spread),
        heap(0.3),
        -0.12 + heap(0.3),
        (order + t) / strokes.length,
        0.016 + Math.random() ** 3 * 0.022,
        0.45 + Math.random() * 0.5,
        0,
      );
      dots.push(dot);
      delays.push(rank * wait + (turn + t) * ARC);
    }
  });
  return { grains: new Float32Array(grains), dots, delays, born: new Float32Array(dots.length).fill(NEVER) };
}

export function flour(
  canvas: HTMLCanvasElement,
  drawing: SVGSVGElement,
  strokes: Stroke[],
  frame: Frame,
  wait: number,
  onLost: () => void,
): Flour | null {
  const gl = canvas.getContext("webgl", { antialias: false });
  const made = gl && program(gl);
  if (!gl || !made) return null;
  gl.useProgram(made);
  const { grains, dots, delays, born } = grainsOf(strokes, wait);
  const fixed = gl.createBuffer();
  const changing = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, fixed);
  gl.bufferData(gl.ARRAY_BUFFER, grains, gl.STATIC_DRAW);
  for (const [name, size, offset] of [
    ["spot", 2, 0],
    ["drift", 2, 2],
    ["along", 1, 4],
    ["size", 1, 5],
    ["shade", 1, 6],
  ] as const) {
    const place = gl.getAttribLocation(made, name);
    gl.enableVertexAttribArray(place);
    gl.vertexAttribPointer(place, size, gl.FLOAT, false, FIELDS * 4, offset * 4);
  }
  gl.bindBuffer(gl.ARRAY_BUFFER, changing);
  gl.bufferData(gl.ARRAY_BUFFER, born, gl.DYNAMIC_DRAW);
  const place = gl.getAttribLocation(made, "born");
  gl.enableVertexAttribArray(place);
  gl.vertexAttribPointer(place, 1, gl.FLOAT, false, 0, 0);
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

  const uniform = (name: string) => gl.getUniformLocation(made, name);
  const [now, light] = [uniform("now"), uniform("light")];
  const colour = getComputedStyle(drawing).getPropertyValue("--text").trim();
  const parts = [1, 3, 5].map((from) => Number.parseInt(colour.slice(from, from + 2), 16) / 255);
  gl.uniform3f(uniform("colour"), parts[0] ?? 1, parts[1] ?? 1, parts[2] ?? 1);

  const start = performance.now() - 1000;
  const clock = () => (performance.now() - start) / 1000;
  let held: boolean[] | null = null;
  let lit = Number.NEGATIVE_INFINITY;
  let until = 0;
  let waiting = 0;

  const paint = () => {
    waiting = 0;
    const time = clock();
    const gone = (time - lit) / ROUND;
    gl.uniform1f(now, time);
    gl.uniform2f(light, gone, gone > 0 && gone < 1 ? Math.min(1, gone * 9, (1 - gone) * 9) : 0);
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.POINTS, 0, dots.length);
    if (time < until) ask();
  };
  const ask = () => {
    waiting ||= requestAnimationFrame(paint);
  };
  const last = (seconds: number) => {
    until = Math.max(until, clock() + seconds);
    ask();
  };

  const fit = () => {
    const { offsetParent } = canvas;
    if (!offsetParent) return;
    const [own, around] = [drawing.getBoundingClientRect(), offsetParent.getBoundingClientRect()];
    const sharp = Math.min(devicePixelRatio, 2);
    Object.assign(canvas.style, {
      left: `${own.left - around.left}px`,
      top: `${own.top - around.top}px`,
      width: `${own.width}px`,
      height: `${own.height}px`,
    });
    canvas.width = Math.round(own.width * sharp);
    canvas.height = Math.round(own.height * sharp);
    gl.viewport(0, 0, canvas.width, canvas.height);
    const unit = Math.min(own.width / frame.width, own.height / frame.height);
    const [across, down] = [(2 * unit) / own.width, (-2 * unit) / own.height];
    gl.uniform2f(uniform("scale"), across, down);
    gl.uniform2f(
      uniform("shift"),
      -across * (frame.left + frame.width / 2),
      -down * (frame.top + frame.height / 2),
    );
    gl.uniform1f(uniform("unit"), unit * sharp);
    ask();
  };
  const watching = new ResizeObserver(fit);
  watching.observe(drawing);
  const lost = (event: Event) => {
    event.preventDefault();
    onLost();
  };
  canvas.addEventListener("webglcontextlost", lost);

  return {
    draw(next) {
      const time = clock();
      dots.forEach((dot, grain) => {
        const holds = next[dot] ?? false;
        if (held === null) born[grain] = holds ? 0 : NEVER;
        else if (holds !== held[dot]) born[grain] = holds ? time + (delays[grain] ?? 0) : -time;
      });
      gl.bufferSubData(gl.ARRAY_BUFFER, 0, born);
      last(held === null ? 0 : wait * next.length + 4 * ARC + SETTLE + 0.1);
      held = [...next];
    },
    close() {
      lit = clock() + 0.5;
      last(ROUND + 0.7);
    },
    end() {
      cancelAnimationFrame(waiting);
      watching.disconnect();
      canvas.removeEventListener("webglcontextlost", lost);
      gl.deleteBuffer(fixed);
      gl.deleteBuffer(changing);
      gl.deleteProgram(made);
    },
  };
}
