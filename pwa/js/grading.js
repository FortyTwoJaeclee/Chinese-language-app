// Pure stroke grading in the normalised 0..1024 top-left space. Thresholds are exactly v1's.

export const THRESHOLDS = Object.freeze({
  minExpectedLen: 40,
  shortAbs: 45,
  shortRatio: 0.25,
  reverseDot: -0.35,
  reverseStart: 220,
  passStart: 235,
  passEnd: 260,
  passAvgDev: 165,
  passDot: 0.25,
  passLenRatio: 0.4,
});

function distPointToSegment(p, a, b) {
  const dx = b[0] - a[0];
  const dy = b[1] - a[1];
  const lenSq = dx * dx + dy * dy;
  if (lenSq === 0) return Math.hypot(p[0] - a[0], p[1] - a[1]);
  let t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lenSq;
  t = Math.max(0, Math.min(1, t));
  return Math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy));
}

export function distToPolyline(p, poly) {
  if (poly.length === 1) return Math.hypot(p[0] - poly[0][0], p[1] - poly[0][1]);
  let best = Infinity;
  for (let i = 1; i < poly.length; i++) {
    best = Math.min(best, distPointToSegment(p, poly[i - 1], poly[i]));
  }
  return best;
}

export function polylineLength(poly) {
  let total = 0;
  for (let i = 1; i < poly.length; i++) {
    total += Math.hypot(poly[i][0] - poly[i - 1][0], poly[i][1] - poly[i - 1][1]);
  }
  return total;
}

/**
 * @param {number[][]} pts user stroke points [[x,y],...]
 * @param {number[][]} median expected median [[x,y],...]
 * @returns {{result:'pass'|'reverse'|'short'|'fail', metrics:object|null}}
 */
export function evaluateStroke(pts, median) {
  const T = THRESHOLDS;
  if (!Array.isArray(median) || median.length < 2) return { result: 'fail', metrics: null };
  if (!Array.isArray(pts) || pts.length < 2) return { result: 'short', metrics: null };

  const uLen = polylineLength(pts);
  const eLen = Math.max(T.minExpectedLen, polylineLength(median));
  const u0 = pts[0];
  const u1 = pts[pts.length - 1];
  const e0 = median[0];
  const e1 = median[median.length - 1];

  if (uLen < Math.min(T.shortAbs, eLen * T.shortRatio)) {
    return { result: 'short', metrics: { uLen, eLen } };
  }

  const start = Math.hypot(u0[0] - e0[0], u0[1] - e0[1]);
  const end = Math.hypot(u1[0] - e1[0], u1[1] - e1[1]);
  const udx = u1[0] - u0[0];
  const udy = u1[1] - u0[1];
  const edx = e1[0] - e0[0];
  const edy = e1[1] - e0[1];
  const dot = (udx * edx + udy * edy) / ((Math.hypot(udx, udy) * Math.hypot(edx, edy)) || 1);
  const avgDev = pts.reduce((acc, p) => acc + distToPolyline(p, median), 0) / pts.length;
  const revStart = Math.hypot(u0[0] - e1[0], u0[1] - e1[1]);
  const metrics = { uLen, eLen, start, end, dot, avgDev, revStart };

  if (dot < T.reverseDot && revStart < T.reverseStart) return { result: 'reverse', metrics };

  const pass = start < T.passStart && end < T.passEnd && avgDev < T.passAvgDev &&
    dot > T.passDot && uLen >= eLen * T.passLenRatio;
  return { result: pass ? 'pass' : 'fail', metrics };
}
