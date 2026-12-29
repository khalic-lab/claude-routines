// The read model (C6). Items are the elements that carry a read id (data-story): front cards and
// index rows; a reserve copy stands in for its story and reads as it. Reading dims and never
// hides, moves or folds (R3): paint touches the read class and the ✓ state only.
import { READ_KEY, readMap, save } from './state.js';
import { noteLocalRead } from './session.js';

export const isRead = (el) => !!readMap[el.dataset.story];
export function setRead(el, v) {
  const id = el.dataset.story;
  if (!id) return;
  if (v) readMap[id] = Date.now(); else delete readMap[id];
  save(READ_KEY, readMap);
  noteLocalRead(id, v);
}
export function paintEl(el) {
  const r = isRead(el);
  el.classList.toggle('is-read', r);
  const b = el.querySelector('.readbtn');
  if (b) {
    b.setAttribute('aria-pressed', String(r));
    b.title = r ? 'mark as unread' : 'mark as read';
  }
}
