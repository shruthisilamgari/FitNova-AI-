/**
 * What the Form Detective looks for. Everything here is plain geometry on MediaPipe's 33 body points, with no camera or
 * page code, so the rules can be read and tested on their own. x grows to the right of the picture, y grows downward.
 */
export const P = { nose: 0, earL: 7, earR: 8, shL: 11, shR: 12, elL: 13, elR: 14, wrL: 15, wrR: 16, hipL: 23, hipR: 24, knL: 25, knR: 26, anL: 27, anR: 28, heL: 29, heR: 30, toL: 31, toR: 32 };
export const STATUS = {
  aligned: ['Movement looks aligned', 'move', 'check'],
  posture: ['Check your posture', 'challenge', 'alert'],
  position: ['Try adjusting your position', 'nutrition', 'swap'],
  visibility: ['Camera visibility is insufficient', 'main', 'camera'],
  unsure: ['Unable to assess this movement confidently', 'ai', 'info'],
};
const deg = r => r * 180 / Math.PI;
export const angle = (a, b, c) => {
  const u = [a.x - b.x, a.y - b.y], v = [c.x - b.x, c.y - b.y], m = Math.hypot(...u) * Math.hypot(...v);
  return m ? deg(Math.acos(Math.min(1, Math.max(-1, (u[0] * v[0] + u[1] * v[1]) / m)))) : 180;
};
/** Degrees between a line and straight up. */
export const lean = (low, high) => Math.abs(deg(Math.atan2(high.x - low.x, low.y - high.y)));
/** Degrees between a line and level. */
export const tilt = (a, b) => { const d = Math.abs(deg(Math.atan2(b.y - a.y, b.x - a.x))); return Math.min(d, 180 - d); };
const mid = (a, b) => ({ x: (a.x + b.x) / 2, y: (a.y + b.y) / 2, v: Math.min(a.v, b.v) });
const mean = list => list.reduce((s, x) => s + x, 0) / list.length;

/** Raw landmarks (0 to 1 of the picture) become points in one scale, with body measures that several rules share. */
export function body(landmarks, aspect = 1) {
  const p = landmarks.map(l => ({ x: l.x * aspect, y: l.y, v: l.visibility ?? 0 }));
  const sh = mid(p[P.shL], p[P.shR]), hip = mid(p[P.hipL], p[P.hipR]), torso = Math.hypot(sh.x - hip.x, sh.y - hip.y) || 1e-6;
  const width = Math.abs(p[P.shL].x - p[P.shR].x) / torso;
  const side = mean([P.shL, P.hipL, P.knL, P.anL].map(i => p[i].v)) >= mean([P.shR, P.hipR, P.knR, P.anR].map(i => p[i].v)) ? 'L' : 'R';
  const at = name => p[P[name + side]];
  const facing = Math.sign(p[P.nose].x - mean([p[P.earL].x, p[P.earR].x])) || 1;
  return { p, sh, hip, torso, width, side, at, facing, sideOn: width < .55, frontOn: width > .5 };
}
const knee = (b, s) => angle(b.p[P[`hip${s}`]], b.p[P[`kn${s}`]], b.p[P[`an${s}`]]);
const near = b => ['sh', 'hip', 'kn', 'an'].map(n => P[n + b.side]);
const LEGS = [P.shL, P.shR, P.hipL, P.hipR, P.knL, P.knR, P.anL, P.anR], ARMS = [P.shL, P.shR, P.elL, P.elR, P.wrL, P.wrR, P.hipL, P.hipR];

/**
 * view: how to stand for the camera. needs: points that must be seen. value: the number that shows the movement.
 * reps: [deep, back] thresholds for counting. hold: true while the shape is held. faults: [id, test, what to try].
 */
export const MOVES = {
  squat: { name: 'Squat', slug: 'squat', view: 'side', needs: near, value: b => knee(b, b.side), reps: [115, 155],
    faults: [['chest', b => knee(b, b.side) < 140 && lean(b.at('hip'), b.at('sh')) > 52, 'Lift your chest a little as you sit back.'],
      ['heel', b => knee(b, b.side) < 140 && b.p[P[`he${b.side}`]].v > .6 && (b.p[P[`to${b.side}`]].y - b.p[P[`he${b.side}`]].y) / b.torso > .13, 'Keep your heels on the floor.'],
      ['hinge', b => knee(b, b.side) < 140 && (b.at('kn').x - b.at('hip').x) * b.facing < b.torso * .12, 'Send your hips back, as if to a chair.']] },
  lunge: { name: 'Lunge', slug: 'reverse-lunge', view: 'side', needs: () => LEGS, value: b => Math.min(knee(b, 'L'), knee(b, 'R')), reps: [118, 152],
    faults: [['tall', b => Math.min(knee(b, 'L'), knee(b, 'R')) < 140 && lean(b.hip, b.sh) > 24, 'Stay tall through your chest.'],
      ['front', b => { const s = (b.p[P.anL].x - b.p[P.anR].x) * b.facing > 0 ? 'L' : 'R', k = b.p[P[`kn${s}`]], a = b.p[P[`an${s}`]]; return knee(b, s) < 130 && (k.x - a.x) * b.facing > b.torso * .34; }, 'Take a slightly longer step, so your front knee stays over your foot.']] },
  plank: { name: 'Plank', slug: 'plank', view: 'side', needs: near, value: b => angle(b.at('sh'), b.at('hip'), b.at('an')), hold: b => lean(b.at('hip'), b.at('sh')) > 58 && b.at('sh').y < b.at('an').y + b.torso * .25,
    ready: 'Come into your plank, side-on to the camera.',
    faults: [['low', b => sag(b) > .11, 'Lift your hips a little.'], ['high', b => sag(b) < -.16, 'Lower your hips a little.']] },
  press: { name: 'Shoulder Press', slug: 'shoulder-press', view: 'front', needs: () => ARMS, value: b => mean(['L', 'R'].map(s => angle(b.p[P[`sh${s}`]], b.p[P[`el${s}`]], b.p[P[`wr${s}`]]))), reps: [105, 152],
    faults: [['back', b => lean(b.hip, b.sh) > 14, 'Keep your ribs down and stand tall.'], ['even', b => Math.abs(b.p[P.wrL].y - b.p[P.wrR].y) / b.torso > .24, 'Press both hands up evenly.']] },
  armraise: { name: 'Side Arm Raise', slug: 'arm-raise', view: 'front', needs: () => ARMS, value: b => 180 - mean(['L', 'R'].map(s => angle(b.p[P[`hip${s}`]], b.p[P[`sh${s}`]], b.p[P[`wr${s}`]]))), reps: [100, 145],
    faults: [['even', b => Math.abs(b.p[P.wrL].y - b.p[P.wrR].y) / b.torso > .26, 'Lift both arms evenly.'], ['elbows', b => mean(['L', 'R'].map(s => angle(b.p[P[`sh${s}`]], b.p[P[`el${s}`]], b.p[P[`wr${s}`]]))) < 145, 'Straighten your elbows softly.'], ['back', b => lean(b.hip, b.sh) > 14, 'Stand tall and keep your ribs down.']] },
  mountain: { name: 'Mountain Pose', slug: 'mountain-pose', view: 'front', needs: () => LEGS, value: b => lean(b.hip, b.sh), hold: b => mean([knee(b, 'L'), knee(b, 'R')]) > 158 && lean(b.hip, b.sh) < 30,
    ready: 'Stand facing the camera with your feet under your hips.',
    faults: [['tall', b => lean(b.hip, b.sh) > 7, 'Stack your shoulders over your hips.'], ['shoulders', b => tilt(b.p[P.shL], b.p[P.shR]) > 7, 'Let both shoulders rest at the same height.'], ['weight', b => Math.abs(b.hip.x - mean([b.p[P.anL].x, b.p[P.anR].x])) / b.torso > .16, 'Share your weight between both feet.']] },
  tree: { name: 'Tree Pose', slug: 'tree-pose', view: 'front', needs: () => LEGS, value: b => lean(b.hip, b.sh), hold: b => Math.abs(b.p[P.anL].y - b.p[P.anR].y) / b.torso > .28 && Math.max(knee(b, 'L'), knee(b, 'R')) > 150,
    ready: 'Lift one foot to your calf or inner thigh.',
    faults: [['tall', b => lean(b.hip, b.sh) > 9, 'Grow tall through the top of your head.'], ['hips', b => tilt(b.p[P.hipL], b.p[P.hipR]) > 11, 'Level your hips.'],
      ['foot', b => { const s = b.p[P.anL].y < b.p[P.anR].y ? 'L' : 'R', o = s === 'L' ? 'R' : 'L'; return Math.abs(b.p[P[`an${s}`]].y - b.p[P[`kn${o}`]].y) / b.torso < .09; }, 'Rest your foot above or below the knee, not on it.']] },
  warrior2: { name: 'Warrior II', slug: 'warrior-2', view: 'front', needs: () => [...LEGS, P.wrL, P.wrR], value: b => Math.min(knee(b, 'L'), knee(b, 'R')), hold: b => Math.abs(b.p[P.anL].x - b.p[P.anR].x) / b.torso > 1.05 && Math.min(knee(b, 'L'), knee(b, 'R')) < 158,
    ready: 'Step your feet wide, bend one knee and open your arms.',
    faults: [['arms', b => Math.max(tilt(b.p[P.shL], b.p[P.wrL]), tilt(b.p[P.shR], b.p[P.wrR])) > 17, 'Bring both arms level with your shoulders.'], ['tall', b => lean(b.hip, b.sh) > 13, 'Keep your body upright, over your hips.'], ['bend', b => Math.min(knee(b, 'L'), knee(b, 'R')) > 140, 'Bend your front knee a little more, if it is comfortable.'],
      ['back', b => Math.max(knee(b, 'L'), knee(b, 'R')) < 155, 'Straighten your back leg.']] },
  sidebend: { name: 'Standing Side Bend', slug: 'side-bend', view: 'front', needs: () => LEGS, value: b => lean(b.hip, b.sh), reps: [14, 6], rising: true,
    faults: [['far', b => lean(b.hip, b.sh) > 42, 'Make the bend a little smaller.'], ['hips', b => Math.abs(b.hip.x - mean([b.p[P.anL].x, b.p[P.anR].x])) / b.torso > .4, 'Keep your hips over your feet.']] },
};
/** How far the hips sit below (+) or above (-) the line from shoulder to ankle, as a share of the torso. */
function sag(b) {
  const s = b.at('sh'), a = b.at('an'), h = b.at('hip'), f = (h.x - s.x) / ((a.x - s.x) || 1e-6);
  return (h.y - (s.y + (a.y - s.y) * f)) / b.torso;
}

/** Judges one picture. confidence is how clearly the needed points were seen, from 0 to 1. */
export function assess(id, landmarks, aspect = 1) {
  const m = MOVES[id];
  if (!landmarks?.length) return { status: 'visibility', confidence: 0, tips: ['Step back until your whole body is in the picture.'], faults: [] };
  const b = body(landmarks, aspect), need = m.needs(b), seen = need.map(i => b.p[i].v), confidence = mean(seen);
  const outside = need.some(i => landmarks[i].x < -.02 || landmarks[i].x > 1.02 || landmarks[i].y < -.02 || landmarks[i].y > 1.02);
  if (confidence < .5 || outside) return { status: 'visibility', confidence, tips: ['Step back until your whole body is in the picture.'], faults: [] };
  if (Math.min(...seen) < .35 || confidence < .65) return { status: 'unsure', confidence, tips: ['Try brighter light, or clothes that stand out from the background.'], faults: [] };
  if (m.view === 'side' && !b.sideOn) return { status: 'position', confidence, tips: ['Turn sideways to the camera.'], faults: [] };
  if (m.view === 'front' && !b.frontOn) return { status: 'position', confidence, tips: ['Turn to face the camera.'], faults: [] };
  const value = m.value(b), holding = m.hold ? m.hold(b) : null;
  if (holding === false) return { status: 'position', confidence, tips: [m.ready], faults: [], value, holding };
  const found = m.faults.filter(([, test]) => test(b));
  return { status: found.length ? 'posture' : 'aligned', confidence, faults: found.map(f => f[0]), tips: found.map(f => f[2]), value, holding };
}

/** Follows a whole set: counts repetitions or seconds held, smooths the verdict, and remembers what came up most. */
export class Tracker {
  constructor(id) { this.id = id; this.m = MOVES[id]; this.reps = 0; this.held = 0; this.deep = false; this.last = null; this.shown = null; this.streak = 0; this.seen = {}; this.frames = 0; this.judged = 0; this.sum = 0; }
  add(landmarks, aspect, now) {
    const r = assess(this.id, landmarks, aspect), gap = this.last == null ? 0 : Math.min(.5, (now - this.last) / 1000);
    this.last = now;
    this.frames += 1; this.sum += r.confidence;
    if (['aligned', 'posture'].includes(r.status)) {
      this.judged += 1;
      for (const f of r.faults) this.seen[f] = (this.seen[f] ?? 0) + 1;
      if (this.m.reps) {
        const [deep, back] = this.m.reps, down = back > deep ? r.value < deep : r.value > deep, up = back > deep ? r.value > back : r.value < back;
        if (!this.deep && down) this.deep = true;
        else if (this.deep && up) { this.deep = false; this.reps += 1; }
      } else if (r.holding) this.held += gap;
    }
    // A verdict must last five pictures before it is shown, so one odd frame does not flash a warning.
    if (this.next?.status === r.status && this.next.tips[0] === r.tips[0]) this.streak += 1; else { this.next = r; this.streak = 1; }
    if (this.streak >= 5 || !this.shown) this.shown = r;
    return { ...this.shown, confidence: r.confidence, value: r.value };
  }
  /** Tips that came up in at least 15% of the pictures that could be judged. */
  summary() {
    const common = this.m.faults.filter(([id]) => (this.seen[id] ?? 0) >= Math.max(3, this.judged * .15));
    const clear = this.frames ? this.sum / this.frames : 0, enough = this.judged >= 15 && this.judged / this.frames >= .4;
    return { reps: this.reps, seconds: Math.round(this.held), visibility: Math.round(clear * 100) / 100, enough, tips: common.map(f => f[2]) };
  }
}
/** Pairs of points joined on the picture. */
export const BONES = [[11, 12], [11, 23], [12, 24], [23, 24], [11, 13], [13, 15], [12, 14], [14, 16], [23, 25], [25, 27], [24, 26], [26, 28], [27, 31], [28, 32], [27, 29], [28, 30]];
