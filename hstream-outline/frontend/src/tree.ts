/**
 * The outline's data and the edits on it, ported from dot-dash's store
 * (prompt-build-tool-dnd/src/store.ts). Pure functions: each takes a state and
 * returns the next one plus where the caret should go, so the element can
 * render, focus and post in one place.
 */

export type Field = 'title' | 'body';

export interface Bullet {
  id: string;
  parentId: string | null;
  title: string;
  text: string;
  collapsed: boolean;
  children: string[];
}

export interface State {
  bullets: Record<string, Bullet>;
  rootIds: string[];
}

export interface Focus {
  id: string;
  field?: Field;
  caret?: 'start' | 'end' | number;
}

/** The value posted to the server and rendered back: a nested list. */
export interface Node {
  id: string;
  title: string;
  text: string;
  collapsed: boolean;
  children: Node[];
}

export interface Result {
  state: State;
  focus?: Focus | null;
}

let counter = 0;
export function newId(): string {
  counter += 1;
  return `b${Date.now().toString(36)}${counter.toString(36)}${Math.random().toString(36).slice(2, 6)}`;
}

function makeBullet(parentId: string | null, title = ''): Bullet {
  return { id: newId(), parentId, title, text: '', collapsed: false, children: [] };
}

function clone(s: State): State {
  const bullets: Record<string, Bullet> = {};
  for (const [k, b] of Object.entries(s.bullets)) bullets[k] = { ...b, children: [...b.children] };
  return { bullets, rootIds: [...s.rootIds] };
}

function siblingsOf(s: State, id: string) {
  const parentId = s.bullets[id].parentId;
  const list = parentId ? s.bullets[parentId].children : s.rootIds;
  return { list, index: list.indexOf(id), parentId };
}

function setChildren(s: State, parentId: string | null, list: string[]) {
  if (parentId) s.bullets[parentId] = { ...s.bullets[parentId], children: list };
  else s.rootIds = list;
}

// ---- conversion ------------------------------------------------------------

export function fromNodes(nodes: Node[]): State {
  const s: State = { bullets: {}, rootIds: [] };
  const add = (n: Partial<Node>, parentId: string | null): string => {
    let id = typeof n.id === 'string' && n.id && !s.bullets[n.id] ? n.id : newId();
    const b: Bullet = {
      id,
      parentId,
      title: String(n.title ?? ''),
      text: String(n.text ?? ''),
      collapsed: !!n.collapsed,
      children: [],
    };
    s.bullets[id] = b;
    b.children = (Array.isArray(n.children) ? n.children : []).map((c) => add(c, id));
    return id;
  };
  s.rootIds = (Array.isArray(nodes) ? nodes : []).map((n) => add(n, null));
  if (s.rootIds.length === 0) {
    const b = makeBullet(null);
    s.bullets[b.id] = b;
    s.rootIds = [b.id];
  }
  return s;
}

export function toNodes(s: State): Node[] {
  const out = (id: string): Node => {
    const b = s.bullets[id];
    return { id: b.id, title: b.title, text: b.text, collapsed: b.collapsed, children: b.children.map(out) };
  };
  return s.rootIds.map(out);
}

/** A canonical JSON string, so values from the server and the client compare. */
export function canonical(nodes: unknown): string {
  const norm = (n: any): Node => ({
    id: String(n?.id ?? ''),
    title: String(n?.title ?? ''),
    text: String(n?.text ?? ''),
    collapsed: !!n?.collapsed,
    children: Array.isArray(n?.children) ? n.children.map(norm) : [],
  });
  return JSON.stringify(Array.isArray(nodes) ? nodes.map(norm) : []);
}

// ---- reading order ---------------------------------------------------------

/** Visible bullets top to bottom, with their depth. */
export function flatten(s: State): { id: string; depth: number }[] {
  const rows: { id: string; depth: number }[] = [];
  const walk = (ids: string[], depth: number) => {
    for (const id of ids) {
      rows.push({ id, depth });
      const b = s.bullets[id];
      if (!b.collapsed) walk(b.children, depth + 1);
    }
  };
  walk(s.rootIds, 0);
  return rows;
}

/** Every editor in reading order: each bullet's title, then its body. */
function focusOrder(s: State): Focus[] {
  return flatten(s).flatMap(({ id }) => [
    { id, field: 'title' as const },
    { id, field: 'body' as const },
  ]);
}

export function moveFocus(s: State, from: Focus, dir: -1 | 1): Focus | null {
  const order = focusOrder(s);
  const idx = order.findIndex((f) => f.id === from.id && f.field === (from.field ?? 'title'));
  const target = order[idx + dir];
  return target ? { ...target, caret: dir === 1 ? 'start' : 'end' } : null;
}

// ---- edits -----------------------------------------------------------------

export function setTitle(s: State, id: string, value: string): State {
  const title = value.replace(/\s*\n\s*/g, ' ');
  if (s.bullets[id].title === title) return s;
  const next = clone(s);
  next.bullets[id].title = title;
  return next;
}

export function setText(s: State, id: string, text: string): State {
  if (s.bullets[id].text === text) return s;
  const next = clone(s);
  next.bullets[id].text = text;
  return next;
}

export function toggleCollapse(s: State, id: string): State {
  const next = clone(s);
  next.bullets[id].collapsed = !next.bullets[id].collapsed;
  return next;
}

/** A new empty sibling right after `id`, focused. */
export function addSiblingAfter(s: State, id: string): Result {
  const next = clone(s);
  const { list, index, parentId } = siblingsOf(next, id);
  const nb = makeBullet(parentId);
  next.bullets[nb.id] = nb;
  const newList = [...list];
  newList.splice(index + 1, 0, nb.id);
  setChildren(next, parentId, newList);
  return { state: next, focus: { id: nb.id, field: 'title', caret: 'end' } };
}

/** Enter at the start: room above, and the caret stays with `id`. */
export function addSiblingBefore(s: State, id: string, field: Field): Result {
  const next = clone(s);
  const { list, index, parentId } = siblingsOf(next, id);
  const nb = makeBullet(parentId);
  next.bullets[nb.id] = nb;
  const newList = [...list];
  newList.splice(index, 0, nb.id);
  setChildren(next, parentId, newList);
  return { state: next, focus: { id, field, caret: 'start' } };
}

/** A new bullet takes `id`'s place, with `id` as its child. */
export function addParent(s: State, id: string): Result {
  const next = clone(s);
  const { list, index, parentId } = siblingsOf(next, id);
  const nb = makeBullet(parentId);
  nb.children = [id];
  next.bullets[nb.id] = nb;
  next.bullets[id].parentId = nb.id;
  const newList = [...list];
  newList.splice(index, 1, nb.id);
  setChildren(next, parentId, newList);
  return { state: next, focus: { id: nb.id, field: 'title', caret: 'end' } };
}

/** Enter mid-title: the rest moves down into a new sibling. */
export function splitTitle(s: State, id: string, at: number): Result {
  const next = clone(s);
  const b = next.bullets[id];
  const { list, index, parentId } = siblingsOf(next, id);
  const nb = makeBullet(parentId, b.title.slice(at).trimStart());
  b.title = b.title.slice(0, at).trimEnd();
  next.bullets[nb.id] = nb;
  const newList = [...list];
  newList.splice(index + 1, 0, nb.id);
  setChildren(next, parentId, newList);
  return { state: next, focus: { id: nb.id, field: 'title', caret: 'start' } };
}

/** Make `id` the last child of its previous sibling. */
export function indent(s: State, id: string, field: Field): Result {
  const { list, index } = siblingsOf(s, id);
  if (index <= 0) return { state: s };
  const next = clone(s);
  const prevId = list[index - 1];
  const b = next.bullets[id];
  setChildren(next, b.parentId, list.filter((x) => x !== id));
  next.bullets[prevId] = { ...next.bullets[prevId], collapsed: false, children: [...next.bullets[prevId].children, id] };
  b.parentId = prevId;
  return { state: next, focus: { id, field } };
}

/** Make `id` a sibling of its parent, just after it. */
export function outdent(s: State, id: string, field: Field): Result {
  const b0 = s.bullets[id];
  if (!b0.parentId) return { state: s };
  const next = clone(s);
  const parent = next.bullets[b0.parentId];
  const grandId = parent.parentId;
  setChildren(next, parent.id, parent.children.filter((x) => x !== id));
  const gList = grandId ? next.bullets[grandId].children : next.rootIds;
  const newG = [...gList];
  newG.splice(gList.indexOf(parent.id) + 1, 0, id);
  setChildren(next, grandId, newG);
  next.bullets[id].parentId = grandId;
  return { state: next, focus: { id, field } };
}

/** Swap with the previous sibling; at the top of a list, climb out above the parent. */
export function moveUp(s: State, id: string, field: Field): Result {
  const next = clone(s);
  const { list, index, parentId } = siblingsOf(next, id);
  if (index > 0) {
    const l = [...list];
    [l[index - 1], l[index]] = [l[index], l[index - 1]];
    setChildren(next, parentId, l);
  } else if (parentId) {
    const parent = next.bullets[parentId];
    const grandId = parent.parentId;
    setChildren(next, parentId, list.filter((x) => x !== id));
    const gList = grandId ? next.bullets[grandId].children : next.rootIds;
    const newG = [...gList];
    newG.splice(gList.indexOf(parentId), 0, id);
    setChildren(next, grandId, newG);
    next.bullets[id].parentId = grandId;
  } else return { state: s };
  return { state: next, focus: { id, field } };
}

/** Swap with the next sibling; at the bottom of a list, climb out below the parent. */
export function moveDown(s: State, id: string, field: Field): Result {
  const next = clone(s);
  const { list, index, parentId } = siblingsOf(next, id);
  if (index < list.length - 1) {
    const l = [...list];
    [l[index + 1], l[index]] = [l[index], l[index + 1]];
    setChildren(next, parentId, l);
  } else if (parentId) {
    const parent = next.bullets[parentId];
    const grandId = parent.parentId;
    setChildren(next, parentId, list.filter((x) => x !== id));
    const gList = grandId ? next.bullets[grandId].children : next.rootIds;
    const newG = [...gList];
    newG.splice(gList.indexOf(parentId) + 1, 0, id);
    setChildren(next, grandId, newG);
    next.bullets[id].parentId = grandId;
  } else return { state: s };
  return { state: next, focus: { id, field } };
}

/** Delete an empty, childless bullet; focus the editor before it. */
export function deleteBullet(s: State, id: string): Result {
  const b = s.bullets[id];
  if (b.children.length > 0) return { state: s };
  if (s.rootIds.length === 1 && s.rootIds[0] === id) return { state: s }; // keep one
  const order = focusOrder(s);
  const idx = order.findIndex((f) => f.id === id && f.field === 'title');
  const prev = idx > 0 ? order[idx - 1] : order[idx + 2] ?? null;
  const next = clone(s);
  const { list } = siblingsOf(next, id);
  setChildren(next, b.parentId, list.filter((x) => x !== id));
  delete next.bullets[id];
  return { state: next, focus: prev ? { ...prev, caret: idx > 0 ? 'end' : 'start' } : null };
}

/**
 * A multi-line paste into a title: the first line lands at the caret, every
 * other non-blank line becomes a bullet. Deeper indentation nests; list
 * markers are dropped.
 */
export function pasteTitles(s: State, id: string, pasted: string, start: number, end: number): Result {
  const lines = pasted
    .split(/\r?\n/)
    .map((l) => ({
      depth: (l.match(/^[ \t]*/)?.[0] ?? '').replace(/\t/g, '    ').length,
      title: l.replace(/^\s*(?:[•\-–—*]\s+)?/, '').trim(),
    }))
    .filter((l) => l.title !== '');
  if (lines.length === 0) return { state: s };
  const next = clone(s);
  const [first, ...rest] = lines;
  const b = next.bullets[id];
  b.title = b.title.slice(0, start) + first.title + b.title.slice(end);
  const stack = [{ depth: first.depth, id }];
  let lastId = id;
  for (const line of rest) {
    while (stack.length > 1 && stack[stack.length - 1].depth > line.depth) stack.pop();
    const top = stack[stack.length - 1];
    let nb: Bullet;
    if (line.depth > top.depth) {
      const parent = next.bullets[top.id];
      nb = makeBullet(top.id, line.title);
      next.bullets[nb.id] = nb;
      next.bullets[top.id] = { ...parent, collapsed: false, children: [nb.id, ...parent.children] };
      stack.push({ depth: line.depth, id: nb.id });
    } else {
      const { list, index, parentId } = siblingsOf(next, top.id);
      nb = makeBullet(parentId, line.title);
      next.bullets[nb.id] = nb;
      const newList = [...list];
      newList.splice(index + 1, 0, nb.id);
      setChildren(next, parentId, newList);
      stack[stack.length - 1] = { depth: Math.max(line.depth, top.depth), id: nb.id };
    }
    lastId = nb.id;
  }
  return { state: next, focus: { id: lastId, field: 'title', caret: 'end' } };
}
