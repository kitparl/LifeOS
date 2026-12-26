/*
 * Shared engine of the DSA pattern explainers. A lesson page calls Explainer({...}) with its own
 * story, code and step generator; the engine draws the 3D scene, animates between steps by item id,
 * and runs the controls. The lesson format is documented in ../README.md.
 */
'use strict';

/* ---------- scene items a lesson can use (y is up, z comes towards the viewer) ---------- */
const X = (i, n, gap = 1.08) => (i - (n - 1) / 2) * gap;
const Box = (id, x, y, z, t, c = 'n', o) => ({ k: 'box', id, x, y, z, w: .87, h: .8, d: .87, t, c, ...o });
const Ball = (id, x, y, z, t, c = 'n', o) => ({ k: 'ball', id, x, y, z, w: .84, h: .84, d: .84, t, c, ...o });
const Pin = (id, x, y, z, t, c = 'a', o) => ({ k: 'pin', id, x, y, z, w: 0, h: 0, d: 0, t, c, ...o });
const Text = (id, x, y, z, t, c = 'm', o) => ({ k: 'text', id, x, y, z, w: 0, h: 0, d: 0, t, c, size: .3, ...o });
const Tile = (id, x, z, w, d, c = 'n', o) => ({ k: 'tile', id, x, y: -.04, z, w, h: 0, d, c, ...o });
/**
 * Arrow from item a to item b. `bend` lifts it into an arc, `flow` sends a dot along it, `line` drops the head,
 * A box shows its text in front, or on top when it is flat. `top: true` or `top: false` decides it.
 * Any item: `tell` hides it while a quiz question is open, because it shows the answer. `told` is a tone used only after that.
 */
const Link = (id, a, b, c = 'm', o) => ({ k: 'link', id, a, b, c, x: 0, y: 0, z: 0, w: 0, h: 0, d: 0, bend: 0, flow: false, ...o });
/** A row of boxes. opts: c(i,v) colour, bars (height by value), idx (index labels), key(i,v) stable ids, y, z, gap. */
function Row(id, arr, opts = {}) {
  const { c = () => 'n', bars, idx = true, key = (i) => i, y = 0, z = 0, gap = 1.08, o } = opts;
  const nums = arr.map(Number), lo = Math.min(...nums), span = Math.max(1, Math.max(...nums) - lo);
  return arr.flatMap((v, i) => [
    Box(`${id}${key(i, v)}`, X(i, arr.length, gap), y, z, v, c(i, v) || 'n', { h: bars ? .7 + ((nums[i] - lo) / span) * 1.1 : .8, ...o }),
    ...(idx ? [Text(`${id}#${i}`, X(i, arr.length, gap), y - .1, z + .78, i)] : []),
  ]);
}
/** A Row whose window lo..hi is lifted onto a tile, with LEFT and RIGHT pins. opts: tone, c(i,v) colour inside, h(i) box height, pins, z. */
function Slide(id, arr, lo, hi, opts = {}) {
  const { tone = 'a', c = () => tone, h = () => .8, pins = true, z = 0 } = opts, n = arr.length, inside = (i) => i >= lo && i <= hi, top = (i) => h(i) + (inside(i) ? .24 : 0);
  return [
    ...Row(id, arr, { z, c: (i, v) => (inside(i) ? c(i, v) : 'n') }).map((b) => { const i = +b.id.slice(id.length); return b.k !== 'box' ? b : { ...b, h: h(i), ...(inside(i) ? { y: .24 } : { o: .42 }) }; }),
    hi >= lo && Tile(`${id}win`, (X(lo, n) + X(hi, n)) / 2, z, (hi - lo + 1) * 1.08, 1.3, tone),
    pins && lo < n && Pin(`${id}L`, X(lo, n), top(lo), z, 'LEFT', 'a'), pins && hi >= 0 && Pin(`${id}R`, X(hi, n), top(hi), z, 'RIGHT', 'b'),
  ];
}
/** A flat row of notes in front of the scene, such as counts. entries: [key, text, tone]. */
const Notes = (id, entries, opts = {}) => { const { z = 2.75, w = 1.5 } = opts; return entries.map(([k, t, c = 'n'], i) => Box(`${id}${k}`, X(i, entries.length, w + .18), 0, z, t, c, { w, h: .52, d: .5, note: true })); };
/** Floor positions [x, z] of a linked list of n nodes. The last one points back to node c, or c = -1: the list ends. */
function LoopAt(n, c) {
  const gap = 1.35, size = n - c, r = Math.max(1.1, size * .3);
  if (c < 0) return (i) => [(i - n / 2) * gap, 0];
  return (i) => { const g = Math.PI + ((i - c) / size) * 2 * Math.PI; return i < c ? [(i - c) * gap - r, 0] : [Math.cos(g) * r, -Math.sin(g) * r]; };
}
/** A linked list drawn with LoopAt: balls n0, n1… and arrows l0, l1… `tone(i)` colours a node, `o(i)` fades it. */
function Chain(labels, c, tone = () => 'n', o = () => 1) {
  const n = labels.length, at = LoopAt(n, c), last = n - 1, end = at(n);
  return [
    ...labels.map((t, i) => Ball(`n${i}`, at(i)[0], 0, at(i)[1], t, tone(i) || 'n', { o: o(i) })),
    ...labels.slice(1).map((_, i) => Link(`l${i}`, `n${i}`, `n${i + 1}`)),
    ...(c < 0 ? [Text('null', end[0], 0, 0, 'null', 'm', { size: .4 }), n > 0 && Link(`l${last}`, `n${last}`, [end[0] - .35, 0, 0])]
      : [c === last ? Link(`l${last}`, [at(last)[0] + .3, .3, at(last)[1]], [at(last)[0] - .3, .3, at(last)[1]], 'p', { bend: .3 }) : Link(`l${last}`, `n${last}`, `n${c}`, 'p')]),
  ];
}
/** The next pointers of a plain list of n nodes: [1, 2, ..., null]. */
const inRow = (n) => Array.from({ length: n }, (_, i) => (i < n - 1 ? i + 1 : null));
/** The nodes reached from node i by following next. */
const walk = (next, i) => { const out = []; for (; i !== null && !out.includes(i); i = next[i]) out.push(i); return out; };
/**
 * Linked-list nodes n0, n1… whose arrows may point anywhere. next[i]: a node, null, or undefined for no arrow. at(i): floor position [x, z].
 * opts: tone(i), o(i), wire(i) arrow colour, left(i) writes "null" on the left, far: longer arrows become arcs, pins [name, node or null, tone].
 */
function Wires(labels, next, at, opts = {}) {
  const { tone = () => 'n', o = () => 1, wire = () => 'm', left = () => false, far = 2, pins = [] } = opts;
  const arrow = (i, [x, z], j) => {
    if (j === undefined) return [];
    if (j === null) { const s = left(i) ? -1 : 1; return [Text(`null${i}`, x + s * 1.08, 0, z, 'null'), Link(`l${i}`, `n${i}`, [x + s * .8, 0, z], wire(i))]; }
    if (j === i) return [Link(`l${i}`, [x + .3, .3, z], [x - .3, .3, z], wire(i), { bend: .5 })];
    const [x2, z2] = at(j), d = x2 - x;
    return [Link(`l${i}`, `n${i}`, `n${j}`, wire(i), { bend: Math.abs(d) > far ? .9 : z2 === z && d < 0 ? .3 : 0 })];
  };
  return [
    ...labels.flatMap((t, i) => [Ball(`n${i}`, at(i)[0], 0, at(i)[1], t, tone(i) || 'n', { o: o(i) }), ...arrow(i, at(i), next[i])]),
    ...pins.filter((p) => p && p[1] !== null).map(([t, i, c]) => Pin(`p${t}`, at(i)[0], .8, at(i)[1], t, c)),
  ];
}
/**
 * A heap as a shelf: the top is the tall box at x, the others follow in order (dir -1: to the left). items, top first: [id, text, tone, sub].
 * cols is the number of places, w the width of one.
 */
function Shelf(id, title, items, opts = {}) {
  const { x = 0, z = 0, dir = 1, cols = 6, w = 1.02, tone = 'a' } = opts, sub = items.some((t) => t[3] != null);
  return [
    Tile(`${id}T`, x + (dir * (cols - 1) * w) / 2, z, cols * w + .15, sub ? 2.3 : 1.3, tone, { t: title }),
    ...items.map(([key, t, c = tone, s], i) => Box(key, x + dir * i * w, 0, z, t, c, { w: w - .14, h: i ? .45 : .9, ...(s != null ? { sub: s } : {}) })),
  ];
}
/**
 * A Row for a binary search: boxes outside l..r fade, pins mark L, R and MID (null: no pin, n: just behind the last box). opts as in Row, plus
 * mt: tone of MID, level: [value, label] drawn as a wall behind the bars, as high as a bar with that value.
 */
function Halves(id, arr, l, r, m, opts = {}) {
  const { c = () => 'n', mt = 'y', y = 0, z = 0, gap = 1.08, level } = opts, n = arr.length, lo = Math.min(...arr), span = Math.max(1, Math.max(...arr) - lo);
  const row = Row(id, arr, { ...opts, c: (i, v) => (i === m ? mt : c(i, v)) }).map((b) => { const i = +b.id.slice(id.length); return b.k !== 'box' || (i >= l && i <= r) ? b : { ...b, o: .18 }; });
  const top = (i) => y + (row.find((b) => b.id === `${id}${i}`)?.h ?? .1), wall = level && .7 + Math.min(1.15, Math.max(-.08, (level[0] - lo) / span)) * 1.1;
  return [
    ...row, ...[[l, 'L', 'a'], [r, 'R', 'b'], [m, 'MID', mt]].filter(([i]) => i != null && i >= 0 && i <= n).map(([i, t, tone]) => Pin(`${id}${t}`, X(i, n, gap), top(i), z, t, tone)),
    ...(level ? [Box(`${id}wall`, 0, y, z - .62, null, 'y', { w: n * gap + .5, h: wall, d: .06, o: .24 }), Text(`${id}wt`, (n * gap) / 2 + .9, y + wall - .1, z - .62, level[1], 'y', { size: .36 })] : []),
  ];
}
/**
 * The line of possible answers first..last when we search for the answer itself. Settled ones are red (fail) or green (work), m is being tried.
 * opts: max (the largest that works is wanted, so green is on the left), t: title, done: the final answer. A long line shows only its open part.
 */
function Answers(first, last, l, r, m, opts = {}) {
  const { max, t, done, z = 2.6, width = 10.5 } = opts, all = last - first < 14, [a, b] = all ? [first, last] : [l, r], side = max ? ['g', 'r'] : ['r', 'g'], parts = [];
  const tone = (v) => (v === done ? 'g' : v === m ? 'y' : v < l || (max && v === l && l > first) ? side[0] : v > r || (!max && v === r && r < last) ? side[1] : 'n');
  const add = (id, text, c, w, o) => parts.push([id, text, c, w, o]), one = (v) => add(`A${v}`, v, tone(v), .84, { h: v === m || v === done ? .85 : .42, o: v < l || v > r ? .5 : 1 }), some = (id, p, q) => p <= q && add(id, p === q ? p : `${p} … ${q}`, 'n', 2.6);
  if (a > first) add('Aless', `≤ ${a - 1}`, side[0], 1.8, { o: .5 });
  if (b - a < 9 || all) for (let v = a; v <= b; v++) one(v); else if (m == null) some('Aopen', a, b); else { some('Alow', a, m - 1); one(m); some('Ahigh', m + 1, b); }
  if (b < last) add('Amore', `≥ ${b + 1}`, side[1], 1.8, { o: .5 });
  const sum = parts.reduce((s, p) => s + p[3], 0), k = Math.min(1, width / sum); let x = (-sum * k) / 2;
  return [Tile('Atile', 0, z, sum * k + .2, .95, 'n', { t }), ...parts.map(([id, text, c, w, o]) => { x += w * k; return Box(id, x - (w * k) / 2, 0, z, text, c, { w: w * k - .12, h: .42, d: .6, ...o }); })];
}
/** The width of one place when n things share a row. */
const fit = (n, width = 12.5, most = 1) => Math.min(most, width / n);
/** A text (or list) as a row of flat boxes that shrink to fit. draw(v, i) gives [tone, options, text], or null when the box is somewhere else now; its seat stays. */
function Chars(id, text, draw, opts = {}) {
  const { z = 2.1, gap = fit(text.length), idx = false, h = .5, top } = opts, n = text.length;
  return [...text].flatMap((v, i) => {
    const look = draw(v, i), x = X(i, n, gap);
    return [Tile(`${id}s${i}`, x, z, gap - .08, .86), look && Box(`${id}${i}`, x, 0, z, look[2] ?? v, look[0], { w: gap - .16, h, d: .62, top, ...look[1] }), idx && Text(`${id}#${i}`, x, 0, z + .75, i, 'm', { size: .28 })];
  });
}
/** A stack that stands upright. items from the bottom to the top: [id, text, tone, options]. opts: x, z, w, most: how many it ever holds (then its parts keep their height). */
function Pile(id, title, items, opts = {}) {
  const { x = 0, z = -.6, w = 1.3, most = 6 } = opts, h = Math.min(.56, 3.3 / Math.max(most, items.length));
  return [Tile(`${id}T`, x, z, w + .3, 1.15, 'n', { t: title }), ...items.map(([key, t, c = 'a', o], i) => Box(key, x, i * h, z, t, c, { w, d: .8, h: h - .06, top: false, ...o }))];
}
/** A queue on the floor: the first one stands left, next to the title. items from the first to the last: [id, text, tone, options]. opts: x of the middle, z, w, most: how many places it shows, top: true when seen from above. */
function Queue(id, title, items, opts = {}) {
  const { x = 0, z = 2.1, w = .9, most = 6, top = false } = opts, n = Math.max(most, items.length), g = fit(n, most * (w + .1), w + .1);
  return [Tile(`${id}T`, x, z, n * g + .2, .95, 'n'), Text(`${id}N`, x - (n * g) / 2 - .75, .1, z, title, 'm', { size: .3, w: 1.1 }), ...items.map(([key, t, c = 'a', o], i) => Box(key, x + X(i, n, g), 0, z, t, c, { w: g - .12, h: .42, d: .66, top, note: true, ...o }))];
}
/**
 * A hash map as a row of drawers: the key on top, the value below. entries: [key, value, tone, options], options.key: more options of the key alone.
 * opts: x of the middle, z, w of a drawer, most: how many places it shows.
 */
function Dict(id, title, entries, opts = {}) {
  const { x = 0, z = 2, w = 1.1, most = 6 } = opts, n = Math.max(most, entries.length), g = fit(n, most * w, w), look = { w: g - .12, d: .6, top: false, note: true };
  return [Tile(`${id}T`, x, z, n * g + .15, .95, 'n'), Text(`${id}N`, x - (n * g) / 2 - .3 - title.length * .1, .3, z, title, 'm', { size: .3, w: title.length * .2 }), ...entries.flatMap(([k, v, c = 'a', { key, ...o } = {}], i) => [Box(`${id}v${k}`, x + X(i, n, g), 0, z, v, c, { ...look, h: .46, ...o }), Box(`${id}k${k}`, x + X(i, n, g), .5, z, k, 'n', { ...look, h: .4, o: o.o ?? 1, tell: o.tell, ...key })])];
}
/** Numbers as a row of towers. draw(v, i) gives [tone, options], or null for no tower. opts: x and z of the middle, width, high: the tallest one, idx: place numbers in front. */
function Bars(id, values, draw, opts = {}) {
  const { x = 0, z = 0, width = 11, high = 2.3, idx = true } = opts, n = values.length, gap = fit(n, width, 1.2), top = Math.max(1, ...values);
  return values.flatMap((v, i) => { const look = draw(v, i), px = x + X(i, n, gap); return [look && Box(`${id}${i}`, px, 0, z, v, look[0], { w: gap - .16, h: .5 + (Math.max(0, v) / top) * high, d: .8, ...look[1] }), idx && Text(`${id}#${i}`, px, 0, z + .75, i, 'm', { size: .3 })]; });
}
/**
 * How often each key occurs: a labelled place per key, with one block on it for each time. counts: Map of key to number.
 * draw(key, j) gives [tone, options] of block j, and of the label when j is -1. opts: x, y, z, gap, high: of the tallest tower, most: the largest number it ever holds.
 */
function Tally(id, counts, draw, opts = {}) {
  const keys = [...counts.keys()], { x = 0, y = 0, z = 0, gap = fit(keys.length, 10.5, 1), high = 1.7, most = Math.max(1, ...counts.values()) } = opts, h = Math.min(.42, high / most);
  return keys.flatMap((k, i) => [-1, ...times(counts.get(k))].map((j) => { const [tone, o] = draw(k, j), px = x + X(i, keys.length, gap); return j < 0 ? Box(`${id}k${k}`, px, y, z, k, tone, { w: gap - .12, h: .5, d: .6, top: false, note: true, ...o }) : Box(`${id}${k}_${j}`, px, y + .54 + j * h, z, '', tone, { w: (gap - .12) * .8, h: h - .06, d: .5, note: true, ...o }); }));
}
/** The bits of a number from 0 on, the highest one first. */
const bitsOf = (v, width) => Array.from({ length: width }, (_, i) => Math.floor(v / 2 ** (width - 1 - i)) % 2);
/**
 * Digits as a row of small boxes that end on the right, so that rows of different length stand digit below digit. The box p places from the right has
 * the id `${id}${p}`. opts: width: number of places, tone, draw(p, v): more options of a box, or null to hide it, x, y, z, gap, label: text on the
 * left, worth(p): text above a place.
 */
function Digits(id, digits, opts = {}) {
  const { width = digits.length, tone = 'a', draw = () => ({}), x = 0, y = 0, z = 0, gap = fit(width, 8, 1.05), label, worth } = opts, at = (p) => x + X(width - 1 - p, width, gap), n = digits.length;
  return [
    label != null && Text(`${id}t`, x - (width * gap) / 2 - .35 - String(label).length * .1, y + .2, z, label, tone, { size: .36, w: String(label).length * .2 }),
    ...digits.map((v, i) => { const p = n - 1 - i, look = draw(p, v); return look && Box(`${id}${p}`, at(p), y, z, v, tone, { w: gap - .14, h: .6, d: .5, top: false, ...look }); }),
    ...(worth ? times(width, (p) => Text(`${id}w${p}`, at(p), y + .95, z, worth(p), 'm', { size: .28 })) : []),
  ];
}
/** A number as a row of switches, ones in colour. The switch worth 2^p has the id `${id}${p}`. opts as in Digits, worth: true writes 1, 2, 4… above. */
const Bits = (id, value, width, opts = {}) => Digits(id, bitsOf(value, width), { ...opts, width, worth: opts.worth && ((p) => 2 ** p), draw: (p, b) => { const o = opts.draw ? opts.draw(p, b) : {}; return o && { ...(b ? {} : { c: 'n' }), ...o }; } });
/**
 * Addition as on paper: a above b, the result below a line. a, b, out: digits, highest first. now: the place being added.
 * into: carry that arrives at this place, over: carry that leaves it (hidden while a question is open). names: labels of a and b, y: height of the result.
 */
function Addition(a, b, opts) {
  const { width, now = -1, out = [], into, over, names = [], y = .5, worth } = opts, gap = fit(width, 8, 1.05), at = (p) => X(width - 1 - p, width, gap);
  const row = (id, digits, up, tone, label) => Digits(id, digits, { width, gap, tone, label, y: y + up, draw: (p) => (p === now ? { c: 'y' } : p < now ? { o: .4 } : {}) });
  const carry = (id, p, v, o) => v && p < width ? Box(id, at(p), y + 3, 0, v, 'p', { w: gap - .3, h: .45, d: .4, top: false, ...o }) : null;
  return [
    ...row('a', a, 2.1, 'a', names[0]), ...row('b', b, 1.25, 'b', names[1]), Box('line', 0, y + 1.02, 0, '', 'm', { w: width * gap + .3, h: .05, d: .3 }),
    ...Digits('r', out, { width, gap, y, tone: 'g', draw: (p) => (p === now ? { tell: true } : {}) }),
    carry(`c${now}`, now, into), carry(`c${now + 1}`, now + 1, over, { tell: true }), ...(worth ? times(width, (p) => Text(`w${p}`, at(p), y - .3, .5, worth(p), 'm', { size: .28 })) : []),
  ];
}
/**
 * A plane with coordinates that stands upright like a blackboard. pts: [x, y] that must fit on it. at(p): its place [x, y] in the scene, u: length of one unit.
 * grid: lines and numbers, dot(id, p, text, tone, options), line(id, p, q, tone, options), rect(id, x1, y1, x2, y2, tone, options), ring(id, centre, radius, tone, options).
 * opts: width, height, x of the middle, y of the lower edge.
 */
function Plane(pts, opts = {}) {
  const { width = 10, height = 4.3, x = 0, y = .4 } = opts, side = (k) => { const v = pts.map((p) => p[k]); return [Math.min(...v), Math.max(...v)]; }, [x0, x1] = side(0), [y0, y1] = side(1);
  const u = Math.min(width / Math.max(1, x1 - x0), height / Math.max(1, y1 - y0)), at = ([a, b]) => [x + (a - (x0 + x1) / 2) * u, y + (b - y0) * u], step = [1, 2, 5, 10, 20, 50, 100, 200, 500].find((s) => s * u >= .55) || 1000;
  const marks = (lo, hi) => { const out = []; for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) out.push(v); return out; }, line = (id, p, q, c = 'a', o) => Link(id, [...at(p), 0], [...at(q), 0], c, { line: true, ...o });
  return {
    u, at, line,
    grid: [
      ...marks(x0, x1).flatMap((v) => [line(`gx${v}`, [v, y0], [v, y1], 'm', { o: v ? .22 : .6 }), Text(`tx${v}`, at([v, y0])[0], y - .42, 0, v, 'm', { size: .28 })]),
      ...marks(y0, y1).flatMap((v) => [line(`gy${v}`, [x0, v], [x1, v], 'm', { o: v ? .22 : .6 }), Text(`ty${v}`, at([x0, v])[0] - .45, at([x0, v])[1] - .1, 0, v, 'm', { size: .28 })]),
    ],
    dot: (id, p, t, c = 'n', o) => Ball(id, ...at(p), .12, t, c, { w: .5, h: .5, d: .5, ...o }),
    rect(id, a, b, c, d, tone = 'a', o) { const p = at([a, b]), q = at([c, d]); return Box(id, (p[0] + q[0]) / 2, p[1], -.06, null, tone, { w: Math.max(.05, q[0] - p[0]), h: Math.max(.05, q[1] - p[1]), d: .06, o: .3, top: false, ...o }); },
    ring: (id, p, r, c = 'a', o) => times(24, (i) => { const g = (k) => [p[0] + r * Math.cos((k * Math.PI) / 12), p[1] + r * Math.sin((k * Math.PI) / 12)]; return line(`${id}_${i}`, g(i), g(i + 1), c, o); }),
  };
}
/** How often each value occurs, as a Map in the order of their first appearance. */
const countOf = (list) => { const m = new Map(); for (const v of list) m.set(v, (m.get(v) || 0) + 1); return m; };
/** What the calls of a class have returned so far, as a row in front. opts: z, title, top: true when seen from above. */
function Replies(list, opts = {}) {
  const { z = 2.4, title = 'ANSWERS', top = false } = opts, n = Math.max(6, list.length), gap = Math.min(1.45, 10.4 / n);
  return [Text('re', X(0, n, gap) - 1.3, 0, z, title, 'm', { size: .28, w: 1.3 }), ...list.map((v, i) => Box(`re${i}`, X(i, n, gap) + .4, 0, z, String(v), 'n', { w: gap - .12, h: top ? .16 : .42, d: .6, top, note: true }))];
}
/**
 * A tree of choices, the root at the back. nodes: [{ id, from: id of the parent, t }], the root first and children in their order. All of them fix the
 * places, so nothing moves when the tree grows. draw(n) gives { c: tone, o, ... } for a node, or null to hide it.
 * opts: edge(n) options of the arrow to it, z of the root, dz between levels, width of the whole tree, gap: largest space per leaf.
 */
function Tree(nodes, draw, opts = {}) {
  const { edge = () => ({}), z = -3, dz = 1.3, width = 12, gap = 1.6 } = opts, at = new Map(); let leaves = 0;
  const place = (n, d) => { const k = nodes.filter((c) => c.from === n.id).map((c) => place(c, d + 1)), x = k.length ? (k[0] + k.at(-1)) / 2 : leaves++; at.set(n.id, [x, d]); return x; };
  place(nodes[0], 0);
  const g = Math.min(gap, width / leaves), shown = nodes.map((n) => [n, draw(n)]).filter(([, look]) => look);
  return shown.flatMap(([n, { c = 'n', ...look }]) => {
    const [x, d] = at.get(n.id);
    return [Box(n.id, (x - (leaves - 1) / 2) * g, 0, z + d * dz, n.t, c, { w: Math.min(1.3, g - .1), h: .34, d: .66, note: true, ...look }), n.from != null && Link(`to${n.id}`, n.from, n.id, 'm', { fade: .7, ...edge(n) })];
  });
}
/**
 * A trie of all `words`, standing upright: one node per beginning, with its last letter in it. Every word fixes its places, so nothing moves while the trie grows.
 * draw(p) gives [tone, options, small text beside it] for the beginning p ('' is the root), or null to hide it; a node is a cube when options.end is set: a word ends here.
 * edge(p): [tone, options] of the line to it from above. opts: x and y of the middle of the lowest level, high and width of the whole trie.
 */
function Trie(words, draw, opts = {}) {
  const { edge = () => ['m'], x = 0, y = 0, high = 4.4, width = 11, gap = 1.5 } = opts, ids = [...new Set(['', ...words.flatMap((w) => [...w].map((_, i) => w.slice(0, i + 1)))])].sort(), at = new Map(); let leaves = 0;
  const place = (p) => { const k = ids.filter((q) => q.length === p.length + 1 && q.startsWith(p)).map(place), px = k.length ? (k[0] + k.at(-1)) / 2 : leaves++; at.set(p, px); return px; };
  place('');
  const deep = Math.max(1, ...ids.map((p) => p.length)), g = Math.min(gap, width / leaves), dy = Math.min(1.2, high / deep), w = Math.min(.74, g - .1, dy * .68), shown = new Map(ids.map((p) => [p, draw(p)]));
  return ids.filter((p) => shown.get(p)).flatMap((p) => {
    const [c, { end, ...o } = {}, side] = shown.get(p), [tone, look] = edge(p), px = x + (at.get(p) - (leaves - 1) / 2) * g, py = y + (deep - p.length) * dy, up = p.slice(0, -1), size = { w, h: w, d: w, note: true, ...o };
    return [end ? Box(`t${p}`, px, py, 0, p.at(-1), c, { ...size, top: false }) : Ball(`t${p}`, px, py, 0, p.at(-1) ?? '', c, size), side != null && Text(`v${p}`, px + w / 2 + .08 + String(side).length * .07, py + w * .8, .1, side, 'm', { size: .28, w: .3 }), p && shown.get(up) && Link(`u${p}`, `t${up}`, `t${p}`, tone, { line: true, ...look })];
  });
}
/**
 * A flat board. at(r, c): floor position [x, z] of a cell. cells(draw): a low box per cell, draw(r, c) gives [text, tone, options].
 * box(id, r, c, text, tone, options): one such box with its own id, so that it can move to another cell. opts: x, z of the middle, size of a cell.
 */
function Board(rows, cols, opts = {}) {
  const { x = 0, z = 0, size = 1.1 } = opts, at = (r, c) => [x + X(c, cols, size), z + X(r, rows, size)];
  const box = (id, r, c, t, tone = 'n', o) => Box(id, at(r, c)[0], 0, at(r, c)[1], t, tone, { w: size - .1, d: size - .1, h: .2, note: true, ...o });
  const cell = (draw, r, c) => box(`c${r}_${c}`, r, c, ...draw(r, c));
  return { at, size, box, cells: (draw) => Array.from({ length: rows * cols }, (_, i) => cell(draw, Math.floor(i / cols), i % cols)) };
}
/**
 * Numbers that each have their own seat, for cyclic sort. cards: [{ id, v }] in their present order, first: the number of the first seat.
 * opts: now: the place we look at, home: the place its number belongs to (null: none), tone(card, place) or null for the usual one (green at home),
 * o(card, place) more options of a box, word: what a seat is called.
 */
function Seats(cards, first, opts = {}) {
  const { now, home, tone = () => null, o = () => ({}), word = 'seat' } = opts, n = cards.length, gap = Math.min(1.25, 11.5 / n), at = (k) => X(k, n, gap);
  return [
    ...cards.map((q, k) => Box(`v${q.id}`, at(k), 0, 0, q.v, k === now ? 'y' : tone(q, k) || (q.v === k + first ? 'g' : 'n'), { w: gap - .22, ...(k === home && k !== now ? { told: 'b' } : {}), ...o(q, k) })),
    ...cards.map((_, k) => Tile(`s${k}`, at(k), 0, gap - .08, 1.1, 'n', { t: `${word} ${k + first}` })),
    now != null && Pin('i', at(now), .8, 0, 'i', 'y'), now != null && home != null && home !== now && Link('go', `v${cards[now].id}`, `v${cards[home].id}`, 'b', { bend: .9, flow: true, tell: true }),
  ];
}
/**
 * A directed graph in columns: arrows run from left to right, and one that closes a circle runs back as a high arc. ids: node names, edges: [[from, to], ...].
 * opts: x and z of the middle, width, depth, w: width of a node when the names are long (boxes instead of balls), id: prefix of the item ids.
 * at(v): floor position [x, z], level(v): column. items(node, wire): node(v) gives [tone, options], wire(from, to) the same for an arrow; null hides it.
 */
function Graph(ids, edges, opts = {}) {
  const { x = 0, z = 0, width = 11, depth = 5, w, id = 'n' } = opts, key = (a, b) => `${id}${a}>${b}`, seen = {}, back = new Set(), lv = Object.fromEntries(ids.map((v) => [v, 0])), row = {};
  const visit = (v) => { seen[v] = 1; for (const [a, b] of edges) if (a === v) { if (seen[b] === 1) back.add(key(a, b)); else if (!seen[b]) visit(b); } seen[v] = 2; };
  ids.forEach((v) => seen[v] || visit(v)); ids.forEach(() => edges.forEach(([a, b]) => { if (!back.has(key(a, b))) lv[b] = Math.max(lv[b], lv[a] + 1); }));
  const n = Math.max(...ids.map((v) => lv[v])) + 1, dx = Math.min(2.6, (width - 1) / Math.max(1, n - 1));
  for (let k = 0; k < n; k++) {
    const mid = (v) => { const p = edges.filter(([a, b]) => b === v && lv[a] < k).map(([a]) => row[a]); return p.length ? p.reduce((s, q) => s + q, 0) / p.length : 0; }, col = ids.filter((v) => lv[v] === k).sort((a, b) => mid(a) - mid(b));
    col.forEach((v, i) => { row[v] = X(i, col.length, Math.min(1.9, depth / col.length)) + (n > 2 && k % 2 ? .35 : 0); });
  }
  const at = (v) => [x + X(lv[v], n, dx), z + row[v]], bend = (a, b) => (back.has(key(a, b)) ? 1.3 : lv[b] - lv[a] > 1 ? .8 : 0);
  return {
    at, level: (v) => lv[v],
    items: (node, wire = () => ['m']) => [
      ...ids.map((v) => { const q = node(v); return q && (w ? Box(`${id}${v}`, at(v)[0], 0, at(v)[1], v, q[0], { w, h: .36, d: .72, note: true, ...q[1] }) : Ball(`${id}${v}`, at(v)[0], 0, at(v)[1], v, q[0], { note: true, ...q[1] })); }),
      ...edges.map(([a, b]) => { const q = wire(a, b); return q && Link(key(a, b), `${id}${a}`, `${id}${b}`, q[0], { bend: bend(a, b), ...q[1] }); }),
    ],
  };
}
/** Neighbours of the nodes 0..n-1 (or of n names) as a list per node. With `one` an edge leads only from its first node to its second. */
function near(ids, edges, one) {
  const out = Object.fromEntries((typeof ids === 'number' ? times(ids) : ids).map((v) => [v, []]));
  edges.forEach(([a, b]) => { out[a].push(b); if (!one) out[b].push(a); });
  return out;
}
/** How many edges away each node is from `from` (a node or a list of them), as { node: distance }, nearest first. A node out of reach is missing. */
function hops(adj, from) {
  const d = new Map([].concat(from).map((v) => [v, 0]));
  for (const [v, k] of d) for (const u of adj[v]) if (!d.has(u)) d.set(u, k + 1);
  return d;
}
/**
 * A network of nodes in any shape, laid out so that nodes few edges apart stand close together. ids: node names, edges: [[a, b], ...].
 * opts: x and z of the middle, width, depth, w: width of a node when names are long (boxes instead of balls), id: prefix, arrow: edges have a direction.
 * at(v): floor position. items(node, wire): node(v) gives [tone, options, small text above], wire(a, b, i) gives [tone, options]; null hides it. Edge i has the id `${id}e${i}`.
 */
function Net(ids, edges, opts = {}) {
  const { x = 0, z = 0, width = 9, depth = 5, w, id = 'n', arrow = false, space = 2.4 } = opts, n = ids.length, adj = near(ids, edges), order = [], dfs = (v) => { if (!order.includes(v)) { order.push(v); adj[v].forEach(dfs); } };
  ids.forEach(dfs);
  const far = ids.map((v) => { const d = hops(adj, v); return ids.map((u) => d.get(u) ?? 2.4); }), p = ids.map((v) => { const a = (order.indexOf(v) / n) * 2 * Math.PI; return [Math.cos(a) * n / 4, Math.sin(a) * n / 5]; });
  // Each node moves to the place its distances to all others ask for, again and again (stress majorization).
  for (let k = 0; k < 150; k++) p.forEach((a, i) => {
    let sx = 0, sz = 0, sum = 0;
    p.forEach((b, j) => { if (i === j) return; const d = far[i][j], q = 1 / (d * d), len = Math.hypot(a[0] - b[0], a[1] - b[1]) || .01; sx += q * (b[0] + (d * (a[0] - b[0])) / len); sz += q * (b[1] + (d * (a[1] - b[1])) / len); sum += q; });
    if (sum) p[i] = [sx / sum, sz / sum];
  });
  const mean = (k) => p.reduce((s, q) => s + q[k], 0) / n, mx = mean(0), mz = mean(1), cov = (f) => p.reduce((s, q) => s + f(q[0] - mx, q[1] - mz), 0), turn = Math.atan2(2 * cov((a, b) => a * b), cov((a, b) => a * a - b * b)) / 2, cos = Math.cos(turn), sin = Math.sin(turn);
  const flat = p.map(([a, b]) => [(a - mx) * cos + (b - mz) * sin, (b - mz) * cos - (a - mx) * sin]), box = [0, 1].map((k) => { const v = flat.map((q) => q[k]), lo = Math.min(...v), hi = Math.max(...v); return [(lo + hi) / 2, Math.min(space, (k ? depth - 1 : width - 1) / Math.max(.01, hi - lo))]; });
  const place = Object.fromEntries(ids.map((v, i) => [v, [x + (flat[i][0] - box[0][0]) * box[0][1], z + (flat[i][1] - box[1][0]) * box[1][1]]])), at = (v) => place[v], both = (a, b) => arrow && edges.some(([c, d]) => c === b && d === a);
  return {
    at,
    items: (node, wire = () => ['m']) => [
      ...ids.flatMap((v) => { const q = node(v), [px, pz] = at(v); return q ? [w ? Box(`${id}${v}`, px, 0, pz, v, q[0], { w, h: .36, d: .72, note: true, ...q[1] }) : Ball(`${id}${v}`, px, 0, pz, v, q[0], { note: true, ...q[1] }), q[2] != null && Text(`${id}s${v}`, px, w ? .5 : .95, pz, q[2], q[0] === 'n' ? 'm' : q[0], { size: .36, w: .5 })] : []; }),
      ...edges.map(([a, b], i) => { const q = wire(a, b, i); return q && Link(`${id}e${i}`, `${id}${a}`, `${id}${b}`, q[0], { line: !arrow, bend: both(a, b) ? .5 : 0, ...q[1] }); }),
    ],
  };
}
/**
 * Union Find for a lesson: every group has a boss, and up tells who stands above whom. find(v): the boss, path(v): the way up to him, size(v): of the whole group,
 * bosses(): one per group, tone(v): a colour that a group keeps, join(a, b): the smaller group goes under the boss of the larger one, returns [boss, the one below him] or null when it is one group already.
 */
function Union(ids) {
  const up = new Map(ids.map((v) => [v, v])), count = new Map(ids.map((v) => [v, 1])), tones = new Map();
  const path = (v) => { const p = [v]; while (up.get(v) !== v) p.push(v = up.get(v)); return p; }, find = (v) => path(v).at(-1), bosses = () => ids.filter((v) => up.get(v) === v);
  const tone = (v) => { const b = find(v); if (!tones.has(b)) { const used = bosses().filter((r) => r !== b).map((r) => tones.get(r)), often = (t) => used.filter((u) => u === t).length; tones.set(b, [...'apgbr'].sort((s, t) => often(s) - often(t))[0]); } return tones.get(b); };
  const join = (a, b) => { let x = find(a), y = find(b); if (x === y) return null; if (count.get(x) < count.get(y)) [x, y] = [y, x]; up.set(y, x); count.set(x, count.get(x) + count.get(y)); return [x, y]; };
  return { ids, up, path, find, bosses, tone, join, size: (v) => count.get(find(v)) };
}
/** The groups of a Union as trees, the bosses on top. draw(v) gives [tone, options], edge(v) the same for the line to the one above. opts: x, z, top: height of the bosses, width, gap, dy, w: width of a node when the names are long. */
function Forest(U, draw, opts = {}) {
  const { x = 0, z = 0, top = 2.6, width = 11, gap = 1.25, dy = 1.1, w, id = 'f', edge = () => ['m'] } = opts, at = new Map(); let leaves = 0;
  const place = (v, d) => { const k = U.ids.filter((u) => u !== v && U.up.get(u) === v).map((u) => place(u, d + 1)), px = k.length ? (k[0] + k.at(-1)) / 2 : leaves++; at.set(v, [px, d]); return px; };
  U.bosses().forEach((v) => place(v, 0));
  const g = Math.min(gap, width / leaves), s = Math.min(.82, g - .1), spot = (v) => [x + (at.get(v)[0] - (leaves - 1) / 2) * g, top - at.get(v)[1] * dy];
  return U.ids.flatMap((v) => { const [px, py] = spot(v), [c, o] = draw(v), [tone, look] = edge(v), p = U.up.get(v); return [w ? Box(`${id}${v}`, px, py, z, v, c, { w: Math.min(w, g - .1), h: .5, d: .6, top: false, note: true, ...o }) : Ball(`${id}${v}`, px, py, z, v, c, { w: s, h: s, d: s, note: true, ...o }), p !== v && Link(`${id}u${v}`, `${id}${v}`, `${id}${p}`, tone, { ...look })]; });
}
/** [f(0), f(1), ..., f(n - 1)] */
const times = (n, f = (i) => i) => Array.from({ length: n }, (_, i) => f(i));
/**
 * A table of saved answers, for dynamic programming. left, top: labels of the rows and columns, '' for none. cell(r, c): [text, tone, options], or null for no cell.
 * opts: now [r, c, value, tone]: the cell being filled, its value drops in (after the answer, in a quiz). from [[r, c, text, best], ...]: the cells it is made of,
 * orange and with an arrow each, the best one turns green. A text shows only on a long arrow. id, x and z of the middle, w and d of a cell.
 */
function Memo(left, top, cell, opts = {}) {
  const { id = 'm', x = 0, z = 0, w = 1.1, d = .95 } = opts, now = opts.now?.[1] < top.length ? opts.now : null, from = (now && opts.from) || [], at = (r, c) => [x + X(c, top.length, w), z + X(r, left.length, d)], wide = (t) => String(t).length * .2;
  const source = (r, c) => { const f = from.find((q) => q[0] === r && q[1] === c); return f && { c: 'b', o: 1, ...(f[3] ? { told: 'g' } : {}) }; };
  const box = (r, c, t, tone, o, more) => Box(`${id}${r}_${c}`, at(r, c)[0], 0, at(r, c)[1], t, tone, { w: w - .1, d: d - .1, h: .2, note: true, ...o, ...more });
  const label = (key, px, pz, t, on) => t !== '' && Text(`${id}${key}`, px, .12, pz, t, on ? 'y' : 'm', { size: .42, w: wide(t) });
  return [
    ...top.map((t, c) => label(`c${c}`, at(0, c)[0], at(0, 0)[1] - d * .95, t, now?.[1] === c)), ...left.map((t, r) => label(`r${r}`, at(0, 0)[0] - w * .65 - wide(t) / 2, at(r, 0)[1], t, now?.[0] === r)),
    ...left.flatMap((_, r) => top.map((_t, c) => { const q = cell(r, c); return q && (now?.[0] === r && now[1] === c ? box(r, c, null, 'y') : box(r, c, q[0], q[1], q[2], source(r, c))); })),
    ...(now ? [Box(`${id}new${now[0]}_${now[1]}`, at(now[0], now[1])[0], .22, at(now[0], now[1])[1], now[2], now[3] || 'g', { w: w - .22, d: d - .22, h: .2, tell: true, note: true })] : []),
    ...from.map(([r, c, t, best], i) => Link(`${id}f${i}`, `${id}${r}_${c}`, `${id}${now[0]}_${now[1]}`, 'b', { t: Math.hypot(r - now[0], c - now[1]) < 1.5 ? null : t, bend: Math.min(1.5, .3 + .22 * Math.hypot(r - now[0], c - now[1])), flow: true, ...(best ? { told: 'g' } : {}) })),
  ];
}
/** Choices for "which number comes here?": the right one and two wrong ones, from small to big. Returns { ch, p } for a step. */
function Guess(right, ...wrong) {
  const list = [...new Set([right, ...wrong.filter((v) => v >= 0), right + 1, right + 2])].slice(0, 3).sort((a, b) => a - b);
  return { ch: list.map((v, i) => [String(v), '', 'abp'[i]]), p: list.indexOf(right) };
}
/** Choices from any values, the right one first. Numbers are shown from small to big. With nothing else to choose there is no question. */
function Pick(right, ...others) {
  const list = [...new Set([right, ...others.filter((v) => v != null)])].slice(0, 3);
  if (list.length < 2) return { ch: [] };
  if (list.every((v) => typeof v === 'number')) list.sort((a, b) => a - b); else list.sort((a, b) => (String(a) < String(b) ? -1 : 1));
  return { ch: list.map((v, i) => [String(v), '', 'abp'[i]]), p: list.indexOf(right) };
}
/**
 * A binary tree from `binary` or `plant`, standing upright. draw(n) gives [tone, options, small text beside it] of a node, or null to hide it.
 * edge(n): [tone, options] of the line to it from above. opts: x and y of the middle of the lowest level.
 */
function BinaryTree(nodes, draw, edge = () => ['m'], gap = 1.05, opts = {}) {
  const { x: X0 = 0, y: Y0 = 0 } = opts, deep = Math.max(...nodes.map((n) => n.dep)), place = (n) => [X0 + X(n.pos, nodes.length, gap), Y0 + (deep - n.dep) * 1.3 + .45, 0], shown = new Map(nodes.map((n) => [n, draw(n)]));
  return nodes.filter((n) => shown.get(n)).flatMap((n) => { const [c, o, side] = shown.get(n), [tone, look] = edge(n), [x, y] = place(n), text = side == null ? '' : String(side); return [Ball(`n${n.id}`, x, y, 0, n.v, c, o), text && Text(`s${n.id}`, x + (n.up?.left === n ? -1 : 1) * (.68 + text.length * .045), y + .4, 0, text, 'm', { w: text.length * .1 }), n.up && shown.get(n.up) && Link(`e${n.id}`, `n${n.up.id}`, `n${n.id}`, tone, { line: true, ...look })]; });
}
/**
 * A binary tree in columns: a left child stands one column to the left of its parent, a right child one to the right. Two nodes in one place stand side by side.
 * col: Map from node to column, cols: all columns from left to right, x(c): the middle of a column. draw and edge as in BinaryTree.
 */
function Lanes(nodes, opts = {}) {
  const { y = 0, width = 11 } = opts, col = new Map(); nodes.forEach((n) => col.set(n, n.up ? col.get(n.up) + (n.up.left === n ? -1 : 1) : 0));
  const cols = [...new Set(col.values())].sort((a, b) => a - b), gap = fit(cols.length, width, 1.75), x = (c) => X(cols.indexOf(c), cols.length, gap), deep = Math.max(...nodes.map((n) => n.dep));
  const place = (n) => { const same = nodes.filter((m) => m.dep === n.dep && col.get(m) === col.get(n)); return [x(col.get(n)) + X(same.indexOf(n), same.length, .74), y + (deep - n.dep) * 1.25 + .45]; };
  return { col, cols, x, gap, items: (draw, edge = () => ['m']) => nodes.flatMap((n) => { const [c, o] = draw(n), [tone, look] = edge(n), [px, py] = place(n); return [Ball(`n${n.id}`, px, py, 0, n.v, c, { w: .72, h: .72, d: .72, note: true, ...o }), n.up && Link(`e${n.id}`, `n${n.up.id}`, `n${n.id}`, tone, { line: true, ...look })]; }) };
}
/** The nodes of the tree below `root`, level by level, with their places for BinaryTree. Nodes are { id, v, left, right }; call it again when the tree has changed. */
function plant(root) {
  const nodes = [root].filter(Boolean); let pos = 0;
  if (root) { root.up = null; root.dep = 0; }
  for (const n of nodes) for (const k of [n.left, n.right]) if (k) { k.up = n; k.dep = n.dep + 1; nodes.push(k); }
  const walk = (n) => { if (n) { walk(n.left); n.pos = pos++; walk(n.right); } }; walk(root);
  return nodes;
}
/** A tree as the judge writes it: level by level with null for a missing child. */
function levelOrder(root) {
  const out = [], line = [root]; for (const n of line) { out.push(n ? n.v : null); if (n) line.push(n.left, n.right); }
  while (out.length && out.at(-1) === null) out.pop();
  return JSON.stringify(out);
}
/**
 * A search can take hundreds of steps. add(make) builds only the first `max` of them; skip(scene, line) adds one step
 * that tells how many were left out, if any.
 */
function Story(max = 20) {
  const S = []; let more = 0;
  return {
    S, add(make) { if (S.length < max) S.push(make()); else more++; },
    skip(s, l) { if (more) S.push({ s, v: { skipped: more }, l, c: 'n', t: tr(`Fast forward: ${more} more step${more > 1 ? 's' : ''}`, `Fast forward: ${more} steps aur`), m: tr('They follow the same rules as the steps before. Here we jump to the end.', 'Woh pehle wale steps ke hi rules se chalte hain. Yahan hum seedha ant par jate hain.') }); },
  };
}
/** A time line that fits all `points`. x(t): position, bar(id, [start, end], z, tone, o): labelled bar, axis(z): the numbers. */
function TimeLine(points, width = 10) {
  const lo = Math.min(...points), hi = Math.max(...points), unit = width / Math.max(1, hi - lo), x = (t) => (t - (lo + hi) / 2) * unit;
  const marks = [...new Set(points)].sort((a, b) => a - b).reduce((m, t) => (m.length && (t - m.at(-1)) * unit < .6 ? m : [...m, t]), []);
  return {
    x,
    axis: (z) => marks.map((t) => Text(`t${t}`, x(t), 0, z, t)),
    bar(id, [s, e], z, c, o) { const w = Math.max(.24, (e - s) * unit), t = `${s}–${e}`; return Box(id, x((s + e) / 2), 0, z, w < 1 ? null : t, c, { w, h: .4, d: .7, ...(w < 1 ? { sub: t } : {}), ...o }); },
  };
}

/* ---------- small helpers for lesson text and input ---------- */
const chip = (v, tone = 'n') => `<span class="c${tone}">${v}</span>`;
const op = (v, hi) => (hi ? `<i data-hi="${hi}">${v}</i>` : `<i>${v}</i>`);
/** A text in both languages. The engine shows the one the reader has chosen. */
const tr = (en, hi) => ({ en, hi });
/** An input error in both languages: `throw bad('...', '...')`. */
const bad = (en, hi) => Object.assign(new Error(en), { hi });
const rand = (lo, hi) => lo + Math.floor(Math.random() * (hi - lo + 1));
const randList = (n, lo, hi) => Array.from({ length: n }, () => rand(lo, hi));
const shuffle = (a) => { a = [...a]; for (let i = a.length - 1; i > 0; i--) { const j = rand(0, i); [a[i], a[j]] = [a[j], a[i]]; } return a; };
function int(s, name, lo, hi) {
  if (!/^\s*[-+]?\d+\s*$/.test(s) || +s < lo || +s > hi) throw bad(`${name} must be a whole number from ${lo} to ${hi}.`, `${name}: ${lo} se ${hi} ke beech poora number daalo.`);
  return +s;
}
function ints(s, name, min, max, lo, hi) {
  const parts = s.trim() ? s.split(',').map((v) => v.trim()) : [];
  if (parts.length < min || parts.length > max) throw bad(`${name}: enter ${min} to ${max} numbers separated by commas.`, `${name}: ${min} se ${max} numbers daalo, comma ke saath.`);
  return parts.map((v) => int(v, name, lo, hi));
}
/** "1-4, 3-6" as [[1, 4], [3, 6]]. `least` is the smallest allowed length (0 lets start and end be equal). */
function ranges(s, name, min, max, top, least = 0) {
  const parts = s.trim() ? s.split(',') : [];
  if (parts.length < min || parts.length > max) throw bad(`${name}: enter ${min} to ${max} ranges like 1-4, 3-6.`, `${name}: ${min} se ${max} ranges daalo, jaise 1-4, 3-6.`);
  return parts.map((p) => {
    const m = p.trim().match(/^(\d+)\s*-\s*(\d+)$/);
    if (!m || +m[2] - m[1] < least || +m[2] > top) throw bad(`${name}: write start-end, for example 1-4. The end may be at most ${top}${least ? ' and must be after the start' : ''}.`, `${name}: start-end likho, jaise 1-4. End zyada se zyada ${top}${least ? ' aur start ke baad' : ''}.`);
    return [+m[1], +m[2]];
  });
}
/** "10-20, 30-5" as [[10, 20], [30, 5]]. Unlike `ranges`, the second number may be the smaller one. */
function pairs(s, name, min, max, lo, hi) {
  const parts = s.trim() ? s.split(',').map((p) => p.trim().match(/^(\d+)\s*-\s*(\d+)$/)) : [];
  if (parts.length < min || parts.length > max || parts.includes(null)) throw bad(`${name}: enter ${min} to ${max} pairs like 10-20, 30-5.`, `${name}: ${min} se ${max} jodi daalo, jaise 10-20, 30-5.`);
  return parts.map((m) => [int(m[1], name, lo, hi), int(m[2], name, lo, hi)]);
}
/** "1-0, 2-0" as rules between two different things. A rule that is there twice counts once. */
function rules(s, name, min, max, lo, hi) {
  const out = pairs(s, name, min, max, lo, hi);
  if (out.some(([a, b]) => a === b)) throw bad(`${name}: a rule needs two different numbers.`, `${name}: ek rule mein do alag numbers chahiye.`);
  return [...new Map(out.map((p) => [p.join('-'), p])).values()];
}
/** Like `rules`, for edges without a direction: 1-0 is the same as 0-1. */
const joins = (s, name, min, max, lo, hi) => [...new Map(rules(s, name, min, max, lo, hi).map((e) => [[...e].sort((a, b) => a - b).join('-'), e])).values()];
/** "1 3, 0, -" as lists of numbers, one per comma. A dash is an empty list. */
function lists(s, name, min, max, len, lo, hi) {
  const parts = s.trim() ? s.split(',').map((p) => (p.trim() === '-' ? [] : p.trim().split(/\s+/).filter(Boolean))) : [];
  if (parts.length < min || parts.length > max || parts.some((p) => p.length > len)) throw bad(`${name}: ${min} to ${max} lists with at most ${len} numbers, like 1 3, 0, - (a dash is an empty list).`, `${name}: ${min} se ${max} lists, har ek mein zyada se zyada ${len} numbers, jaise 1 3, 0, - (dash matlab khaali list).`);
  return parts.map((p) => p.map((v) => int(v, name, lo, hi)));
}
/** Random edges [a, b] that connect the n nodes first, first + 1, ...: a tree and `more` extra edges. */
function randNet(n, more = 0, first = 0) {
  const o = shuffle(times(n, (i) => i + first)), out = new Map(), add = (a, b) => a !== b && out.set([a, b].sort((p, q) => p - q).join('-'), Math.random() < .5 ? [a, b] : [b, a]);
  for (let k = 1; k < n; k++) add(o[rand(Math.max(0, k - 3), k - 1)], o[k]);
  for (let k = 0, all = Math.min(n - 1 + more, (n * (n - 1)) / 2); k < 60 && out.size < all; k++) add(rand(first, first + n - 1), rand(first, first + n - 1));
  return shuffle([...out.values()]);
}
/** Random rules [before, after] between the n things first, first + 1, ... One in four times they contain a circle, unless circle is false. */
function randRules(n, count, first = 0, circle = true) {
  const o = shuffle(times(n, (i) => i + first)), out = new Map(), add = (i, j) => out.set(`${o[i]}-${o[j]}`, [o[i], o[j]]);
  for (let k = 1; k < n; k++) if (Math.random() < .85) add(rand(0, k - 1), k);
  for (let k = 0; k < 40 && out.size < count; k++) { const j = rand(1, n - 1); add(rand(0, j - 1), j); }
  if (circle && Math.random() < .25) { const [a, b] = shuffle([...out.values()])[0]; out.set(`${b}-${a}`, [b, a]); }
  return [...out.values()];
}
/** Returns the list, or fails when it does not go from small to big. */
function sorted(a, name) {
  if (a.some((x, i) => i && x < a[i - 1])) throw bad(`${name} must go from small to big.`, `${name} chhote se bade order mein hona chahiye.`);
  return a;
}
/** "1 4 5, 1 3 4" as sorted rows. A row may be empty. */
function rows(s, name, max, len, lo, hi) {
  const parts = s.split(',').map((p) => p.trim().split(/\s+/).filter(Boolean));
  if (parts.length > max || parts.some((p) => p.length > len)) throw bad(`${name}: at most ${max} rows with ${len} numbers each, like 1 4, 2 6.`, `${name}: zyada se zyada ${max} rows, har ek mein ${len} numbers, jaise 1 4, 2 6.`);
  return parts.map((p, i) => sorted(p.map((x) => int(x, name, lo, hi)), `Row ${i + 1}`));
}
/** "1 1 0, 1 0 1" as a table: all rows have the same length. */
function table(s, name, maxRows, maxCols, lo, hi) {
  const t = s.split(',').map((p) => p.trim().split(/\s+/).filter(Boolean));
  if (t.length > maxRows || t[0].length > maxCols || !t[0].length || t.some((p) => p.length !== t[0].length)) throw bad(`${name}: at most ${maxRows} rows with ${maxCols} numbers, all rows equally long, like 1 0, 0 1.`, `${name}: zyada se zyada ${maxRows} rows aur ${maxCols} numbers, sab rows barabar lambi, jaise 1 0, 0 1.`);
  return t.map((p) => p.map((x) => int(x, name, lo, hi)));
}
/** "push 3, pop" as calls of a class: [['push', 3], ['pop']]. kinds: for each operation one reader per argument, such as (v) => int(v, 'x', 1, 9). */
function calls(s, max, kinds) {
  const list = s.split(',').map((p) => p.trim().split(/\s+/)).filter((p) => p[0]), names = Object.keys(kinds).join(', ');
  if (!list.length || list.length > max || list.some(([op, ...a]) => !Object.hasOwn(kinds, op) || a.length !== kinds[op].length)) throw bad(`Use 1 to ${max} calls of ${names}, separated by commas like in the example.`, `1 se ${max} calls daalo: ${names}, comma ke saath, jaise example mein.`);
  return list.map(([op, ...a]) => [op, ...a.map((v, i) => kinds[op][i](v))]);
}
/** Points of a plane: "1 1, 3 -2" as [[1, 1], [3, -2]], all different unless same is true. */
function points(s, name, min, max, lo, hi, same) {
  const t = s.split(',').map((p) => p.trim().split(/\s+/).filter(Boolean)).filter((p) => p.length);
  if (t.length < min || t.length > max || t.some((p) => p.length !== 2) || (!same && new Set(t.map((p) => p.map(Number).join())).size < t.length)) throw bad(`${name}: ${min} to ${max} ${same ? '' : 'different '}points like 1 1, 3 2.`, `${name}: ${min} se ${max} ${same ? '' : 'alag '}points, jaise 1 1, 3 2.`);
  return t.map((p) => p.map((v) => int(v, name, lo, hi)));
}
/** n different points with coordinates from lo to hi, as an input text. */
function randPoints(n, lo, hi) { const l = new Set(); while (l.size < n) l.add(`${rand(lo, hi)} ${rand(lo, hi)}`); return [...l].join(', '); }
/**
 * A binary tree written level by level: "3, 2, 5, null, 4". Returns its nodes, the root first: { id, v, dep, pos (place from left to right) }
 * and the nodes up, left, right, or null.
 */
function binary(s, name, max, lo, hi) {
  const a = s.split(',').map((x) => (/^\s*null\s*$/i.test(x) ? null : int(x, name, lo, hi))), node = (i, up) => (a[i] == null ? null : { id: i, v: a[i], up, dep: up ? up.dep + 1 : 0, left: null, right: null });
  const nodes = [node(0, null)].filter(Boolean); let i = 1, pos = 0;
  for (const n of nodes) for (const side of ['left', 'right']) if (i < a.length) { n[side] = node(i++, n); if (n[side]) nodes.push(n[side]); }
  if (!nodes.length || nodes.length > max || i < a.length || nodes.at(-1).dep > 4) throw bad(`${name}: use 1 to ${max} nodes on at most 5 levels, level by level, for example 3, 2, 5, null, 4.`, `${name}: 1 se ${max} nodes, zyada se zyada 5 levels, level by level, jaise 3, 2, 5, null, 4.`);
  const walk = (n) => { if (n) { walk(n.left); n.pos = pos++; walk(n.right); } }; walk(nodes[0]);
  return nodes;
}
/** Text of a random tree with n nodes for `binary`, at most 5 levels deep. */
function randTree(n, lo, hi) {
  const out = [rand(lo, hi)]; let free = 2;
  for (let left = n - 1; left > 0; free--) if (free === 1 || Math.random() < .7) { out.push(rand(lo, hi)); free += 2; left--; } else out.push('null');
  const text = out.join(', ');
  try { binary(text, 'Tree', n, lo, hi); return text; } catch { return randTree(n, lo, hi); }
}
/** A binary tree in which smaller values are on the left and larger ones on the right. */
function searchTree(s, name, max, lo, hi) {
  const nodes = binary(s, name, max, lo, hi), row = [...nodes].sort((a, b) => a.pos - b.pos);
  if (row.some((n, i) => i && row[i - 1].v >= n.v)) throw bad(`${name}: smaller values must be on the left, larger ones on the right.`, `${name}: chhoti values left mein, badi right mein honi chahiye.`);
  return nodes;
}
/** Text of a random search tree with n different values for `searchTree`. */
function randSearchTree(n, lo, hi) {
  for (;;) {
    let root = null; const add = (at, v) => (!at ? { v, left: null, right: null } : (at[v < at.v ? 'left' : 'right'] = add(at[v < at.v ? 'left' : 'right'], v), at));
    shuffle(times(hi - lo + 1, (i) => lo + i)).slice(0, n).forEach((v) => { root = add(root, v); });
    if (plant(root).at(-1).dep < 5) return levelOrder(root).slice(1, -1).replaceAll(',', ', ');
  }
}
function letters(s, name, min, max, re = /^[a-z]+$/) {
  s = s.trim();
  if (s.length < min || s.length > max || !re.test(s)) throw bad(`${name}: use ${min} to ${max} valid characters (example in the box).`, `${name}: ${min} se ${max} sahi characters daalo (example box mein hai).`);
  return s;
}

/** The arrow for what this step does: the thing at a goes to b, an item's id or a place [x, y, z]. */
const Go = (id, a, b, c = 'm', o) => Link(id, a, b, c, { bend: .55, flow: true, tell: true, ...o });

/**
 * Arrows for what is about to move: boxes that change their row, one that jumps over others, or two that swap places, between a step and the next.
 * A box whose text changes stands for something else afterwards, so it gets none.
 * Scenes with links of their own are left alone, and so are steps that sort a row or move nearly everything.
 */
function Moves(now, next, n) {
  if (!next || now.some((i) => i.k === 'link')) return [];
  const solid = (i) => (i.k === 'box' || i.k === 'ball') && !i.tell && !i.note, to = new Map(next.filter(solid).map((i) => [i.id, i]));
  const near = (a, b) => Math.abs(a.x - b.x) < .05 && Math.abs(a.y - b.y) < .05 && Math.abs(a.z - b.z) < .05;
  const going = now.filter((i) => solid(i) && to.get(i.id)?.t === i.t && !near(i, to.get(i.id))).map((i) => ({ i, j: to.get(i.id) }));
  const swapped = ({ i, j }) => going.some((o) => o.i !== i && near(o.i, j) && near(o.j, i)), row = ({ i, j }) => Math.abs(i.z - j.z) > .6 || Math.abs(i.y - j.y) > .8;
  const slid = going.filter((g) => !row(g) && !swapped(g)), jump = slid.filter(({ i, j }) => Math.abs(i.x - j.x) >= 1.5), sorting = slid.length > 0;
  const rows = going.filter(row), mixed = rows.length > 2 && rows.every((g) => rows.some((o) => o !== g && Math.abs(o.i.z - g.j.z) < .05));
  const jumps = (g) => slid.length > 1 && jump.length === 1 && g === jump[0] && slid.every((o) => o === g || Math.abs(o.i.x - o.j.x) < 1.25);
  const spots = new Set(), moves = going.filter((g) => (row(g) && !mixed) || jumps(g) || (swapped(g) && !sorting)).filter(({ j }) => { const k = `${j.x.toFixed(1)}|${j.z.toFixed(1)}`; return !spots.has(k) && spots.add(k); });
  if (moves.length > 5) return [];
  return moves.map((g, m) => Go(`go${n}-${m}`, g.i, g.j, g.i.c === 'n' ? 'm' : g.i.c, { bend: Math.hypot(g.i.x - g.j.x, g.i.z - g.j.z) < .3 ? 0 : swapped(g) && g.j.x < g.i.x ? .95 : .55 }));
}

function Explainer(L) {
  const root = document.documentElement, body = document.body;
  const framed = window.parent !== window;
  const RGB = {
    dark: { a: [55, 191, 174], b: [233, 155, 81], g: [78, 203, 131], r: [229, 100, 126], p: [158, 128, 240], y: [230, 194, 84], n: [82, 116, 154], m: [140, 164, 191] },
    light: { a: [22, 160, 144], b: [226, 126, 38], g: [38, 160, 94], r: [216, 66, 90], p: [128, 90, 216], y: [205, 158, 22], n: [186, 201, 222], m: [90, 108, 134] },
  };
  const esc = (s) => String(s).replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');

  /* ----- theme: ?theme= from the app, otherwise the device ----- */
  const wanted = new URLSearchParams(location.search).get('theme');
  root.dataset.theme = root.dataset.theme || (['light', 'dark'].includes(wanted) ? wanted : matchMedia('(prefers-color-scheme: light)').matches ? 'light' : 'dark');

  /* ----- language: English unless the reader chose Hinglish. The app passes ?lang= and saves the choice;
     a page opened on its own remembers it in this browser. ----- */
  const LANG_KEY = 'dsa-explainer-lang', LANGS = [['en', 'English'], ['hi', 'Hinglish']];
  const saved = () => { try { return localStorage.getItem(LANG_KEY); } catch { return null; } };
  let lang = (framed ? new URLSearchParams(location.search).get('lang') : saved()) === 'hi' ? 'hi' : 'en';
  const tx = (v) => (v && v.en !== undefined ? v[lang] : v ?? '');
  /** Fixed page text: remembered, so that switching the language can refill it in place. */
  const fixed = [];
  const st = (v) => `<span data-tx="${fixed.push(v) - 1}">${tx(v)}</span>`;

  /* ----- page skeleton ----- */
  body.classList.toggle('framed', framed);
  body.innerHTML = `<div id="app">
<header class="head"><h1>${L.n ? `<small>${String(L.n).padStart(2, '0')}</small>` : ''}${esc(L.name)}</h1>
<div class="lang" role="group" aria-label="Language">${LANGS.map(([k, t]) => `<button data-lang-to="${k}">${t}</button>`).join('')}</div>
<p>${st(L.problem)}</p>
<div class="tools">${framed ? '' : '<button id="theme" aria-label="Switch light or dark">◐</button>'}
<button id="quiz" aria-pressed="false">? ${st('Quiz me')}</button>
<button id="edit" aria-expanded="false">✎ ${st(tr('Your input', 'Apna input'))}</button></div></header>
<section class="scene"><canvas id="cv" role="img" aria-label="3D view of the current step"></canvas>
<div class="hud"><div class="legend">${(L.legend || []).map(([c, t]) => `<span class="t${c}">● ${st(t)}</span>`).join('')}</div><div class="badge" id="badge"></div></div>
<div class="foot"><span>↔ ${st(tr('Drag to rotate', 'Ghumane ke liye drag karo'))}</span><button id="view">⟳ Reset view</button></div></section>
<nav class="tabs" role="tablist">${[['play', 'Steps'], ['idea', 'Idea'], ['code', 'Java code'], ['compare', 'Compare']].map(([k, t]) => `<button role="tab" id="tab-${k}" data-tab="${k}">${t}</button>`).join('')}</nav>
<section class="play" id="play"><div class="eq" id="eq"></div><div class="say" id="say" aria-live="polite"></div><div class="acts" id="acts"></div></section>
<section class="pane" id="idea"><div class="story cy"><span class="lab">${st(tr('IN REAL LIFE', 'REAL LIFE MEIN'))}</span><br><b>${st(L.idea.title)}</b><p>${st(L.idea.story)}</p></div>
<div class="map">${L.idea.map.map(([a, b]) => `<span>${st(a)}</span><i>→</i><span>${st(b)}</span>`).join('')}</div>
<div><span class="lab">${st(tr('THE TRICK', 'ASLI TRICK'))}</span><p>${st(L.idea.trick)}</p></div>
<div><span class="lab">${st(tr('USE IT WHEN YOU SEE', 'KAB USE KARNA HAI'))}</span><ul>${L.idea.when.map((t) => `<li>${st(t)}</li>`).join('')}</ul></div>
<div class="trap"><b class="tr">${st(tr('Common mistake:', 'Aam galti:'))}</b> ${st(L.idea.trap)}</div></section>
<section class="pane" id="code"><div class="vars" id="vars"></div><div class="code" id="lines"></div>
<div class="big"><span>Time <b class="ta">${L.time}</b></span><span>Space <b class="ta">${L.space}</b></span></div></section>
<section class="pane" id="compare"><span class="lab">${st(tr('SAME INPUT, TWO WAYS', 'SAME INPUT, DO TAREEKE'))}</span>
<div class="race">${['slow', 'fast'].map((k) => `<div class="metric"><small>${st(L[k].name)}</small><b class="${k === 'slow' ? 'tb' : 'ta'}" id="${k}N">0</b><small>${st(L[k].unit || L.unit || 'steps')} · ${L[k].big}</small><div class="bar"><div id="${k}B" style="background:var(--${k === 'slow' ? 'b' : 'a'})"></div></div></div>`).join('')}</div>
<button class="primary" id="race"></button><p class="note" id="raceSay"></p>
<div class="scale"><span class="lab">${st(tr('NOW MAKE THE INPUT BIGGER', 'AB INPUT BADA KARO'))}</span><div class="track"><input type="range" id="size" min="0" max="${(L.sizes || [10, 100, 1e3, 1e4, 1e5, 1e6]).length - 1}" value="2" aria-label="Input size"><b id="sizeN"></b></div>
<p>${st(L.slow.name)}<b class="tb" id="slowT"></b></p><p>${st(L.fast.name)}<b class="ta" id="fastT"></b></p></div>
<p class="note">${st(L.why)}</p></section>
<section class="ctl"><div class="track"><input type="range" id="seek" min="0" value="0" aria-label="Step"><span id="count"></span></div>
<div class="btns"><button id="reset">↻ Reset</button><button id="prev">← Back</button><button id="auto">▶ Play</button><button class="primary" id="next">Next →</button></div></section>
<form class="ask" id="ask" hidden>${L.inputs.map((f) => `<label>${st(f.label)}<input name="${f.key}" value="${esc(f.value)}" autocomplete="off" autocapitalize="off" spellcheck="false"></label>`).join('')}
<span class="err" id="err" role="alert"></span><div><button type="button" id="random">Random</button><button class="primary">${st(tr('Use this', 'Yeh use karo'))}</button></div></form></div>`;
  const $ = (id) => document.getElementById(id);
  document.title = `${L.name} · Explained`;

  /* ----- code: "//@tag" at the end of a line names it, so steps can highlight by name ----- */
  const code = L.code.replace(/^\n|\s+$/g, '').split('\n').map((raw) => {
    const [text, tags = ''] = raw.split('//@');
    return { text: text.trimEnd(), tags: tags.trim().split(',') };
  });
  body.classList.toggle('long', code.length > 19);
  const paint = (s) => esc(s).replace(/(\/\/.*)|('[^']*'|"[^"]*"|\b\d+\b)|\b(int|long|char|boolean|void|class|while|for|if|else|return|new|continue|break|null|true|false|private|static|this)\b/g,
    (m, c, v, k) => `<span class="${c ? 'c' : v ? 'v' : 'k'}">${m}</span>`);

  /* ----- state ----- */
  let input, steps = [], pos = 0, tab = 'idea', quiz = false, shown = true, note = null, noteTimer, playing = false, timer, raceTimer, score = [0, 0], shake = 0, raced = false;
  const step = () => steps[pos];
  const asking = () => quiz && !shown && step().p != null;
  const choicesOf = (s) => s.ch || L.choices || [];

  function start(raw) {
    input = L.parse(raw);
    steps = L.run(input).map((s) => ({ ...s, s: stackPins(s.s.filter(Boolean)) })).map((s, i, all) => ({ ...s, s: [...s.s, ...Moves(s.s, all[i + 1]?.s, i)] }));
    stop(); stopRace(); pos = 0; score = [0, 0]; note = null; shown = !quiz;
    $('seek').max = steps.length - 1;
    const cut = 100 / steps.length;
    $('seek').style.setProperty('--trk', `linear-gradient(90deg,${steps.map((s, i) => `var(--${s.c || 'n'}) ${i * cut}% ${(i + 1) * cut}%`).join(',')})`);
    bounds = measure(); live.clear();
    raced = false; raceShow(0);
    update();
  }

  function update() {
    const s = step(), hide = asking(), last = pos === steps.length - 1;
    const right = note === 'right', wrong = Number.isInteger(note), tone = right ? 'g' : wrong ? 'r' : hide ? 'p' : s.c || 'n';
    const [bl, bv, bc = 'p'] = s.b || (L.badge && L.badge(input)) || [];
    $('badge').hidden = bl == null; $('badge').className = `badge c${bc}`; $('badge').innerHTML = `<small>${bl}</small>${bv}`;
    $('eq').hidden = !s.e; $('eq').innerHTML = s.e || '';
    if (lang === 'hi') for (const i of $('eq').querySelectorAll('[data-hi]')) i.textContent = i.dataset.hi;
    const title = right ? `${tx(tr('Correct!', 'Sahi!'))} ${tx(s.t)}` : wrong ? tx(tr(`Not “${tx(choicesOf(s)[note][0])}” here`, `Yahan “${tx(choicesOf(s)[note][0])}” nahi`)) : hide ? tx(s.q || L.ask) : tx(s.t);
    const msg = hide ? tx(tr('Look at the 3D view, then pick a move below.', '3D view dekho, phir neeche se move chuno.')) : tx(s.m);
    $('say').innerHTML = `<b class="t t${tone}">${title}</b><p>${msg}</p>`;
    $('say').style.borderLeftColor = `var(--${tone})`;
    const ch = choicesOf(s);
    $('acts').hidden = !ch.length;
    $('acts').innerHTML = ch.map(([label, sub, c], i) => `<button class="c${c || 'n'}" data-i="${i}" ${s.p == null || playing || (quiz && shown) ? 'disabled' : ''}>${tx(label)}${sub ? `<small>${tx(sub)}</small>` : ''}</button>`).join('');
    $('vars').innerHTML = Object.entries(s.v || {}).map(([k, v]) => `<div class="var"><small>${k}</small><b>${v}</b></div>`).join('');
    const on = hide ? [] : [].concat(s.l || []);
    $('lines').innerHTML = code.map((c, i) => `<div class="${c.tags.some((t) => t && on.includes(t)) ? 'hl' : ''}" style="--h:var(--${s.c || 'n'});--h-bg:var(--${s.c || 'n'}-bg)"><u>${i + 1}</u>${paint(c.text) || ' '}</div>`).join('');
    $('seek').value = pos;
    $('count').textContent = quiz ? `Score ${score[0]}/${score[1]} · ${pos + 1}/${steps.length}` : `Step ${pos + 1} of ${steps.length}`;
    $('prev').disabled = $('reset').disabled = pos === 0;
    $('auto').textContent = playing ? 'Ⅱ Pause' : '▶ Play'; $('auto').disabled = last || quiz;
    $('next').textContent = hide ? tx(tr('Show answer', 'Answer dikhao')) : last ? tx(tr('New input ↻', 'Naya input ↻')) : 'Next →';
    fit();
  }

  function go(n) {
    clearTimeout(noteTimer); note = null;
    pos = Math.max(0, Math.min(steps.length - 1, n));
    shown = !quiz || step().p == null;
    update();
  }
  function next() {
    if (quiz && !shown) { shown = true; score[1]++; clearTimeout(noteTimer); note = null; return update(); }
    if (pos === steps.length - 1) return randomize();
    go(pos + 1);
  }
  function choose(i) {
    const s = step();
    if (s.p == null) return;
    clearTimeout(noteTimer);
    if (quiz && !shown) score[1]++;
    if (i === s.p) {
      if (!quiz) return go(pos + 1);
      score[0]++; shown = true; note = 'right';
      return update();
    }
    shake = performance.now();
    shown = true;
    note = i;
    update();
    if (!quiz) noteTimer = setTimeout(() => { note = null; update(); }, 4500);
  }
  function stop() { playing = false; clearTimeout(timer); }
  function play() {
    if (playing) { stop(); return update(); }
    playing = true; note = null; clearTimeout(noteTimer); update();
    const tick = () => {
      if (pos + 1 >= steps.length - 1) stop();
      go(pos + 1);
      if (playing) timer = setTimeout(tick, L.pace || 2100);
    };
    timer = setTimeout(tick, 900);
  }
  function randomize() {
    const raw = L.random();
    for (const f of L.inputs) $('ask').elements[f.key].value = raw[f.key];
    $('err').textContent = '';
    start(raw);
  }

  /* ----- compare tab ----- */
  const counts = () => [L.slow.count(input, steps), L.fast.count(input, steps)];
  const fmt = (n) => n < 1e6 ? Math.round(n).toLocaleString('en-US') : n < 1e15 ? `${+(n / (n < 1e9 ? 1e6 : n < 1e12 ? 1e9 : 1e12)).toPrecision(3)} ${n < 1e9 ? 'million' : n < 1e12 ? 'billion' : 'trillion'}` : 'astronomical';
  function duration(ops) {
    const s = ops / 1e8;
    if (s < 1e-3) return 'instant';
    for (const [limit, unit, name] of [[1, 1e-3, 'ms'], [60, 1, 'sec'], [3600, 60, 'min'], [86400, 3600, 'hours'], [3.15e7, 86400, 'days'], [3.15e9, 3.15e7, 'years']]) if (s < limit) return `${Math.round(s / unit) || 1} ${name}`;
    return 'over 100 years';
  }
  function raceShow(k) {
    const both = counts(), top = Math.max(...both, 1);
    ['slow', 'fast'].forEach((id, i) => {
      const n = Math.min(both[i], Math.round(top * k));
      $(`${id}N`).textContent = fmt(n); $(`${id}B`).style.width = `${(100 * n) / top}%`;
    });
  }
  function stopRace() { clearInterval(raceTimer); raceTimer = null; raceText(); }
  function raceText() {
    const [s, f] = counts(), pct = Math.round((100 * (s - f)) / s);
    $('race').textContent = raceTimer ? 'Ⅱ Stop' : tx(tr('▶ Race them', '▶ Race karo'));
    $('raceSay').innerHTML = tx(!raced ? tr('Run both on the input you see in 3D.', '3D mein jo input hai, usi par dono chalao.')
      : s > f ? tr(`<b class="ta">${tx(L.fast.name)}</b> needed ${fmt(s - f)} fewer (${pct}% less work).`, `<b class="ta">${tx(L.fast.name)}</b> ko ${fmt(s - f)} kam lage (${pct}% kam kaam).`)
        : tr('This input is tiny, so there is no gain yet. Try the slider below.', 'Input bahut chhota hai, isliye abhi fayda nahi dikhta. Slider try karo.'));
    fit();
  }
  function race() {
    if (raceTimer) return stopRace();
    let k = 0;
    raceTimer = setInterval(() => {
      k = Math.min(1, k + .02); raceShow(k);
      if (k < 1) return;
      raced = true; stopRace();
    }, 40);
    raceText();
  }
  function scale() {
    const n = (L.sizes || [10, 100, 1e3, 1e4, 1e5, 1e6])[$('size').value];
    $('sizeN').textContent = `n = ${n.toLocaleString('en-US')}`;
    for (const k of ['slow', 'fast']) { const ops = L[k].grow(n); $(`${k}T`).textContent = `${fmt(ops)} · ${duration(ops)}`; }
  }

  /** Show everything in `next`, keeping the current step, input and quiz. */
  function setLang(next) {
    lang = next === 'hi' ? 'hi' : 'en';
    root.lang = lang === 'hi' ? 'hi-Latn' : 'en';
    document.querySelectorAll('[data-lang-to]').forEach((b) => { const on = b.dataset.langTo === lang; b.classList.toggle('sel', on); b.setAttribute('aria-pressed', on); });
    document.querySelectorAll('[data-tx]').forEach((e) => { e.innerHTML = tx(fixed[e.dataset.tx]); });
    $('err').textContent = '';
    raceText(); update(); showTab(tab);
  }

  /* ----- layout: pick one of three shapes, then shrink text until nothing overflows ----- */
  function layout() {
    const w = innerWidth, h = innerHeight, shape = w >= 860 && h >= 600 ? 'desk' : w > h ? 'land' : 'port';
    body.classList.remove('desk', 'land', 'port'); body.classList.add(shape);
    if (shape === 'desk' && tab === 'play') tab = 'idea';
    showTab(tab);
  }
  function showTab(name) {
    tab = name; body.dataset.tab = name;
    $('play').hidden = !body.classList.contains('desk') && name !== 'play';
    for (const k of ['play', 'idea', 'code', 'compare']) {
      if (k !== 'play') $(k).hidden = k !== name;
      $(`tab-${k}`).classList.toggle('sel', k === name); $(`tab-${k}`).setAttribute('aria-selected', k === name);
    }
    fit(); resize();
  }
  function shrink(el, size, min) {
    do { el.style.fontSize = `${size}px`; size -= .5; } while (size >= min && (el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1));
  }
  function fit() {
    if (!$('play').hidden) {
      shrink($('say'), body.classList.contains('desk') ? 14.5 : 13.5, 9);
      $('eq').style.fontSize = ''; const base = parseFloat(getComputedStyle($('eq')).fontSize); shrink($('eq'), base, 8);
    }
    if (tab === 'idea' || tab === 'compare') shrink($(tab), body.classList.contains('port') ? 17 : 15, 8.5);
    if (tab === 'code') {
      const box = $('lines'), longest = Math.max(...code.map((c) => c.text.length)) + 4;
      const cols = body.classList.contains('land') && body.classList.contains('long') ? 2 : 1, rows = Math.ceil(code.length / cols);
      const size = Math.min(14, (box.clientWidth / cols - 14) / (longest * .605), (box.clientHeight - 8) / (rows * 1.32));
      box.style.fontSize = `${size}px`;
      box.style.lineHeight = `${Math.min(size * 1.85, (box.clientHeight - 6) / rows)}px`;
    }
  }

  /* ----- 3D ----- */
  const cv = $('cv'), ctx = cv.getContext('2d'), live = new Map();
  const home = { yaw: -.3, pitch: .36, ...L.cam };
  let W = 1, H = 1, yaw = home.yaw, pitch = home.pitch, ty = yaw, tp = pitch, drag = null, bounds, mid = [0, 0, 0], S = 40, ox = 0, oy = 0, F = 26, before = 0;
  let light = false, tones = RGB.dark;

  function stackPins(items) {
    const seen = {};
    for (const it of items) if (it.k === 'pin') { const at = `${it.x.toFixed(1)}|${it.z.toFixed(1)}`; it.up = seen[at] || 0; seen[at] = it.up + 1; }
    return items;
  }
  function measure() {
    const lo = [1e9, 1e9, 1e9], hi = [-1e9, -1e9, -1e9];
    for (const s of steps) for (const i of s.s) {
      if (i.k === 'link') {
        // Only a label above an arc needs room of its own.
        const ends = i.t != null && i.bend > 0 && [i.a, i.b].map((r) => (Array.isArray(r) ? r[1] : ((q) => (q ? q.y + (q.k === 'box' ? q.h : 0) : 0))(s.s.find((q) => q.id === r))));
        if (ends) hi[1] = Math.max(hi[1], (ends[0] + ends[1]) / 2 + i.bend + .3);
        continue;
      }
      const y0 = i.k === 'ball' ? i.y - i.h / 2 : i.y, y1 = y0 + i.h + (i.k === 'pin' ? .75 + .42 * (i.up || 0) : i.k === 'text' ? .2 : 0);
      [[i.x - i.w / 2, i.x + i.w / 2], [y0, y1], [i.z - i.d / 2, i.z + i.d / 2]].forEach(([a, b], k) => { lo[k] = Math.min(lo[k], a); hi[k] = Math.max(hi[k], b); });
    }
    return [lo, hi];
  }
  function raw(x, y, z) {
    x -= mid[0]; y -= mid[1]; z -= mid[2];
    const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
    const X1 = x * cy - z * sy, Z = x * sy + z * cy, f = F / (F - (y * sp + Z * cp));
    return [X1 * f, -(y * cp - Z * sp) * f, y * sp + Z * cp, f];
  }
  const P = (x, y, z) => { const q = raw(x, y, z); return [ox + q[0] * S, oy + q[1] * S, q[2], S * q[3]]; };
  function frameScene() {
    const [lo, hi] = bounds; mid = lo.map((v, i) => (v + hi[i]) / 2);
    F = Math.max(20, 2.6 * Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]));
    const c = [];
    for (let i = 0; i < 8; i++) c.push(raw((i & 1 ? hi : lo)[0], (i & 2 ? hi : lo)[1], (i & 4 ? hi : lo)[2]));
    const xs = c.map((p) => p[0]), ys = c.map((p) => p[1]), x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const top = 46, bottom = 34, side = 20;
    S = Math.max(2, Math.min((W - 2 * side) / Math.max(1, x1 - x0), (H - top - bottom) / Math.max(1, y1 - y0), 78));
    ox = W / 2 - (S * (x0 + x1)) / 2; oy = top + (H - top - bottom) / 2 - (S * (y0 + y1)) / 2;
  }
  const css = (c, k = 1, a = 1) => `rgba(${c.map((v) => Math.min(255, Math.round(k > 1 ? v + (255 - v) * (k - 1) : v * k))).join()},${a})`;
  /** `halo`: a thin rim in the colour of the background, for text that may stand in front of other things. */
  function write(t, x, y, size, color, weight = 750, halo = false) {
    ctx.font = `${weight} ${size}px system-ui,-apple-system,sans-serif`; ctx.fillStyle = color; ctx.textAlign = 'center'; ctx.textBaseline = 'middle';
    if (halo) { ctx.strokeStyle = light ? 'rgba(244,248,253,.85)' : 'rgba(9,18,32,.8)'; ctx.lineWidth = 3.5; ctx.lineJoin = 'round'; ctx.strokeText(t, x, y); }
    ctx.fillText(t, x, y);
  }
  function shape(pts, fill, stroke, w = 1.1) {
    ctx.beginPath(); pts.forEach((p, i) => (i ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]))); ctx.closePath();
    if (fill) { ctx.fillStyle = fill; ctx.fill(); }
    if (stroke) { ctx.strokeStyle = stroke; ctx.lineWidth = w; ctx.lineJoin = 'round'; ctx.stroke(); }
  }
  const labelSize = (t, unit, w) => Math.max(8, Math.min(26, unit * .44, (unit * w * 1.45) / Math.max(1, String(t).length)));

  function drawBox(i) {
    const w = i.w / 2, d = i.d / 2, Q = (u, v, k) => P(i.x + u, i.y + v, i.z + k), c = i.rgb;
    const A = Q(-w, 0, d), B = Q(w, 0, d), C = Q(w, i.h, d), D = Q(-w, i.h, d), E = Q(-w, 0, -d), G0 = Q(w, 0, -d), G = Q(w, i.h, -d), J = Q(-w, i.h, -d);
    const plain = i.c === 'n';
    const shade = light ? [plain ? 1.45 : 1, .84, plain ? 1.7 : 1.22] : [.62, .42, 1];
    const edge = light ? css(c, plain ? .82 : .75) : css(c, plain ? 1.15 : 1.35);
    ctx.save(); ctx.globalAlpha = i.o;
    if (i.c !== 'n' && !light) { ctx.shadowColor = css(c); ctx.shadowBlur = 11; }
    const faces = [[[G0, E, J, G], shade[1]], [[E, A, D, J], shade[1]], [[B, G0, G, C], shade[1]], [[D, C, G, J], shade[2]], [[A, B, C, D], shade[0]]];
    for (const [f, k] of faces) {
      let area = 0; f.forEach((p, n) => { const q = f[(n + 1) % 4]; area += p[0] * q[1] - q[0] * p[1]; });
      if (area < 0) shape(f, css(c, k), edge);
    }
    ctx.shadowBlur = 0;
    if (i.t != null && i.t !== '') {
      const onTop = i.top ?? i.h < .5, p = onTop ? Q(0, i.h + .01, 0) : Q(0, i.h / 2, d + .01);
      const ink = i.c === 'n' ? (light ? '#1d2f4b' : '#e3eeff') : onTop && !light ? '#07131f' : '#fff';
      write(i.t, p[0], p[1], labelSize(i.t, p[3], i.w), ink, 800);
    }
    if (i.sub != null) { const p = Q(0, -.02, d + .3); write(i.sub, p[0], p[1], Math.max(9, Math.min(13, p[3] * .2)), css(tones.m), 650, true); }
    ctx.restore();
  }
  function drawBall(i) {
    const p = P(i.x, i.y, i.z), r = (i.w / 2) * p[3], c = i.rgb;
    ctx.save(); ctx.globalAlpha = i.o;
    if (i.c !== 'n' && !light) { ctx.shadowColor = css(c); ctx.shadowBlur = 14; }
    const g = ctx.createRadialGradient(p[0] - r * .35, p[1] - r * .4, r * .1, p[0], p[1], r);
    g.addColorStop(0, css(c, 1.45)); g.addColorStop(.55, css(c, light ? 1.02 : .8)); g.addColorStop(1, css(c, light ? .84 : .48));
    ctx.beginPath(); ctx.arc(p[0], p[1], Math.max(1, r), 0, 7); ctx.fillStyle = g; ctx.fill(); ctx.shadowBlur = 0;
    ctx.strokeStyle = css(c, light ? .78 : 1.2); ctx.lineWidth = 1.2; ctx.stroke();
    if (i.t != null) write(i.t, p[0], p[1] + 1, labelSize(i.t, p[3], i.w), i.c === 'n' && light ? '#1d2f4b' : '#fff', 800);
    if (i.sub != null) write(i.sub, p[0], p[1] + r + 9, Math.max(9, Math.min(13, p[3] * .23)), css(tones.m), 700, true);
    ctx.restore();
  }
  function end(ref, arc) {
    const i = Array.isArray(ref) ? { x: ref[0], y: ref[1], z: ref[2], w: 0, h: 0, k: 'at', o: 1 } : ref.id ? { ...ref, o: 1 } : live.get(ref);
    if (!i) return null;
    const y = i.k === 'box' ? i.y + (arc ? i.h : i.h / 2) : i.y;
    // An arc touches the top of a box. A flat box has its label there, so the arc stays at the edge.
    return { x: i.x, y, z: i.z, r: arc && i.k === 'box' ? ((i.top ?? i.h < .5) ? .32 * i.w : .05) : (i.w / 2) * 1.12, o: i.o, ball: i.k === 'ball' };
  }
  function drawLink(i, time) {
    const a = end(i.a, i.bend > 0), b = end(i.b, i.bend > 0); if (!a || !b) return;
    const len = Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z) || 1;
    // A high arc leaves a ball steeply, so it is outside the ball much sooner than a straight line.
    const cut = (e, r) => Math.min(.45, r / (e.ball && i.bend > 0 ? Math.hypot(len, 4 * i.bend) : len)), t0 = cut(a, a.r), t1 = 1 - cut(b, b.r + .04);
    const at = (t) => P(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t + i.bend * 4 * t * (1 - t), a.z + (b.z - a.z) * t);
    const pts = Array.from({ length: 19 }, (_, n) => at(t0 + ((t1 - t0) * n) / 18)), tip = pts[18], tail = pts[16];
    ctx.save(); ctx.globalAlpha = i.o * Math.min(a.o, b.o) * (i.fade || 1); ctx.strokeStyle = ctx.fillStyle = css(i.rgb);
    ctx.lineWidth = i.c === 'm' || i.c === 'n' ? 2 : 3; ctx.lineCap = 'round'; if (i.dash) ctx.setLineDash([5, 6]);
    ctx.beginPath(); pts.forEach((p, n) => (n ? ctx.lineTo(p[0], p[1]) : ctx.moveTo(p[0], p[1]))); ctx.stroke(); ctx.setLineDash([]);
    if (!i.line) {
      const an = Math.atan2(tip[1] - tail[1], tip[0] - tail[0]), s = Math.max(6, Math.min(11, S * .2));
      shape([tip, [tip[0] - s * Math.cos(an - .5), tip[1] - s * Math.sin(an - .5)], [tip[0] - s * Math.cos(an + .5), tip[1] - s * Math.sin(an + .5)]], css(i.rgb));
    }
    if (i.flow && !calm.matches) { const p = at(t0 + (t1 - t0) * ((time / 1100) % 1)); ctx.beginPath(); ctx.arc(p[0], p[1], 4.5, 0, 7); ctx.fillStyle = light ? css(i.rgb, .7) : '#fff'; ctx.fill(); }
    if (i.t != null) { const p = at((t0 + t1) / 2), steep = !i.bend && Math.abs(tip[0] - pts[0][0]) < .5 * Math.abs(tip[1] - pts[0][1]); write(i.t, p[0] + (steep ? 11 : 0), p[1] - (steep ? 0 : 9), Math.max(10, Math.min(14, S * .24)), css(i.rgb, light ? .8 : 1.3), 750, true); }
    ctx.restore();
  }
  function drawPin(i, time) {
    const p = P(i.x, i.y, i.z), bob = calm.matches ? 0 : 2 * Math.sin(time * .0035), size = Math.max(9, Math.min(13, S * .2)), Y = p[1] - 13 + bob - i.upNow * (size + 8);
    ctx.save(); ctx.globalAlpha = i.o; ctx.font = `800 ${size}px system-ui,-apple-system,sans-serif`;
    const w = ctx.measureText(i.t).width + 12, x = Math.max(w / 2 + 2, Math.min(W - w / 2 - 2, p[0]));
    if (!i.up) shape([[p[0] - 5, p[1] - 10 + bob], [p[0] + 5, p[1] - 10 + bob], [p[0], p[1] - 2 + bob]], css(i.rgb));
    ctx.beginPath(); ctx.roundRect(x - w / 2, Y - size - 4, w, size + 7, 5); ctx.fillStyle = css(i.rgb, light ? .82 : 1.1); ctx.fill();
    write(i.t, x, Y - size / 2 - .5, size, light ? '#fff' : '#07131f', 850); ctx.restore();
  }
  function drawTile(i) {
    const w = i.w / 2, d = i.d / 2, q = [[-w, d], [w, d], [w, -d], [-w, -d]].map(([u, v]) => P(i.x + u, i.y, i.z + v));
    ctx.save(); ctx.globalAlpha = i.o; shape(q, css(i.rgb, 1, i.c === 'n' ? .25 : .2), css(i.rgb, 1, .75), 1.6);
    if (i.t != null) { const p = P(i.x, i.y, i.z + d + .28); write(i.t, p[0], p[1], Math.max(9, Math.min(13, S * .21)), css(i.rgb, light ? .75 : 1.3), 750, true); }
    ctx.restore();
  }

  const MOVING = ['x', 'y', 'z', 'w', 'h', 'd'];
  function animate(dt) {
    const k = calm.matches ? 1 : 1 - Math.exp(-dt / 130), here = new Set();
    const hide = asking();
    for (const item of step().s) {
      if (item.tell && hide) continue;
      const t = item.told && !hide ? { ...item, c: item.told } : item;
      here.add(t.id);
      let c = live.get(t.id); const rgb = tones[t.c] || tones.n;
      if (!c || c.k !== t.k) { c = { ...t, o: 0, rgb: [...rgb], upNow: t.up || 0, y: t.y + (t.k === 'box' || t.k === 'ball' ? .7 : 0), hop: 0 }; live.set(t.id, c); }
      const was = {}; for (const p of MOVING) was[p] = c[p];
      const o = c.o, col = c.rgb, up = c.upNow, base = c.base || { ...was };
      for (const p of ['dash', 'fade', 'sub']) if (!(p in t)) delete c[p]; // an option of the last step that is gone now
      Object.assign(c, t);
      const pos1 = {}; for (const p of MOVING) pos1[p] = base[p] + (t[p] - base[p]) * k;
      c.base = pos1; Object.assign(c, pos1);
      const far = t.k === 'box' ? t.x - pos1.x : 0;
      if (Math.abs(far) > .02) { c.y += .5 * Math.min(1, Math.abs(far)); c.z += .5 * Math.max(-1, Math.min(1, far)); }
      c.o = o + ((t.o ?? 1) - o) * k; c.upNow = up + ((t.up || 0) - up) * k; c.rgb = col.map((v, n) => v + (rgb[n] - v) * k);
    }
    for (const [id, c] of live) if (!here.has(id)) { c.o -= c.o * Math.min(1, k * 1.6); if (c.o < .03) live.delete(id); }
  }
  function draw(time) {
    requestAnimationFrame(draw);
    if (!bounds || W < 2) return;
    const dt = Math.min(60, time - before); before = time;
    light = root.dataset.theme === 'light'; tones = light ? RGB.light : RGB.dark;
    yaw += (ty - yaw) * .2; pitch += (tp - pitch) * .2;
    animate(dt); frameScene();
    ctx.clearRect(0, 0, W, H); ctx.save();
    const since = time - shake; if (shake && since < 420 && !calm.matches) ctx.translate(Math.sin(since * .06) * 6 * (1 - since / 420), 0);
    const [lo, hi] = bounds, fy = lo[1] - .12, x0 = Math.floor(lo[0] - 1), x1 = Math.ceil(hi[0] + 1), z0 = Math.floor(lo[2] - 1.5), z1 = Math.ceil(hi[2] + 1.5);
    ctx.strokeStyle = light ? '#b9c8dc66' : '#35527144'; ctx.lineWidth = 1; ctx.beginPath();
    for (let x = x0; x <= x1; x++) { const a = P(x, fy, z0), b = P(x, fy, z1); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); }
    for (let z = z0; z <= z1; z++) { const a = P(x0, fy, z), b = P(x1, fy, z); ctx.moveTo(a[0], a[1]); ctx.lineTo(b[0], b[1]); }
    ctx.stroke();
    const all = [...live.values()], of = (k) => all.filter((i) => i.k === k);
    of('tile').forEach(drawTile);
    of('link').filter((i) => !(i.bend > 0)).forEach((i) => drawLink(i, time));
    all.filter((i) => i.k === 'box' || i.k === 'ball').map((i) => [P(i.x, i.y + (i.k === 'box' ? i.h / 2 : 0), i.z)[2], i]).sort((a, b) => a[0] - b[0]).forEach(([, i]) => (i.k === 'box' ? drawBox(i) : drawBall(i)));
    of('link').filter((i) => i.bend > 0).forEach((i) => drawLink(i, time));
    of('text').forEach((i) => { const p = P(i.x, i.y, i.z); ctx.globalAlpha = i.o; write(i.t, p[0], p[1], Math.max(9, Math.min(19, p[3] * i.size)), css(i.rgb, i.c === 'm' ? 1 : light ? .78 : 1.25), 700, true); ctx.globalAlpha = 1; });
    of('pin').forEach((i) => drawPin(i, time));
    ctx.restore();
  }
  function resize() {
    const r = cv.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 2);
    W = r.width; H = r.height; cv.width = W * d; cv.height = H * d; ctx.setTransform(d, 0, 0, d, 0, 0);
  }

  /* ----- wiring ----- */
  cv.onpointerdown = (e) => { drag = [e.clientX, e.clientY, ty, tp]; cv.setPointerCapture(e.pointerId); };
  cv.onpointermove = (e) => { if (!drag) return; ty = Math.max(-1.3, Math.min(1.3, drag[2] - (e.clientX - drag[0]) * .008)); tp = Math.max(.05, Math.min(1.35, drag[3] + (e.clientY - drag[1]) * .007)); };
  cv.onpointerup = cv.onpointercancel = () => { drag = null; };
  $('view').onclick = cv.ondblclick = () => { ty = home.yaw; tp = home.pitch; };
  document.querySelectorAll('[data-tab]').forEach((b) => { if (b !== body) b.onclick = () => { showTab(b.dataset.tab); if (b.dataset.tab === 'compare' && !raceTimer) race(); }; });
  const user = (fn) => () => { stop(); if (body.classList.contains('desk') ? tab === 'idea' : false) showTab('code'); fn(); };
  $('next').onclick = user(next); $('prev').onclick = user(() => go(pos - 1)); $('reset').onclick = user(() => go(0));
  $('auto').onclick = () => { if (body.classList.contains('desk') && tab === 'idea') showTab('code'); play(); };
  $('seek').oninput = (e) => { stop(); go(+e.target.value); };
  $('acts').onclick = (e) => { const b = e.target.closest('button'); if (b && !b.disabled) user(() => choose(+b.dataset.i))(); };
  $('race').onclick = race; $('size').oninput = scale;
  $('quiz').onclick = () => { quiz = !quiz; score = [0, 0]; stop(); $('quiz').classList.toggle('on', quiz); $('quiz').setAttribute('aria-pressed', quiz); if (quiz && !body.classList.contains('desk')) showTab('play'); go(pos); };
  const ask = (open) => { $('ask').hidden = !open; $('edit').setAttribute('aria-expanded', open); };
  $('edit').onclick = () => ask($('ask').hidden);
  $('random').onclick = randomize;
  $('ask').onsubmit = (e) => {
    e.preventDefault();
    try { $('err').textContent = ''; start(Object.fromEntries(new FormData(e.target))); ask(false); if (!body.classList.contains('desk')) showTab('play'); } catch (err) { $('err').textContent = (lang === 'hi' && err.hi) || err.message; }
  };
  if (!framed) $('theme').onclick = () => { root.dataset.theme = root.dataset.theme === 'light' ? 'dark' : 'light'; };
  addEventListener('keydown', (e) => {
    if (e.key === 'Escape') { if (!$('ask').hidden) return ask(false); if (framed) parent.postMessage('dsa-explainer:close', location.origin); return; }
    if (e.target.tagName === 'INPUT') return;
    if (e.key === 'ArrowRight') { stop(); next(); } else if (e.key === 'ArrowLeft') { stop(); go(pos - 1); }
  });
  addEventListener('resize', layout);
  document.querySelector('.lang').onclick = (e) => {
    const to = e.target.dataset.langTo;
    if (!to || to === lang) return;
    setLang(to);
    if (framed) parent.postMessage(`dsa-explainer:lang:${to}`, location.origin);
    else try { localStorage.setItem(LANG_KEY, to); } catch { /* private mode: the choice lasts for this visit */ }
  };

  start(Object.fromEntries(L.inputs.map((f) => [f.key, f.value])));
  scale(); tab = innerWidth >= 860 && innerHeight >= 600 ? 'idea' : 'play'; layout(); setLang(lang);
  requestAnimationFrame(draw);
}
