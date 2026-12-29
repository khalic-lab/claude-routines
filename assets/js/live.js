// The live feed's one script: where the reader stopped. Entries that have not moved since are closed
// and a line marks the place, so a visit is what is new and then an end.
//
//   liveSeen:v1   <ISO time>   the newest entry the reader has been through, local only
//
// The mark moves when the reader reaches that line (or the end of the page), not when the page loads: a
// glance at the top must not use up what is below it.
import { load, save } from './state.js';

const KEY = 'liveSeen:v1';
const root = document.documentElement;
const entries = [...document.querySelectorAll('.entry[data-moved]')];
const newest = entries.length ? entries[0].dataset.moved : null;
const stored = load(KEY, null);
const seen = typeof stored === 'string' && /^\d{4}-\d\d-\d\dT[\d:]+Z$/.test(stored) ? stored : null;

if (newest) {
  const fresh = seen ? entries.filter((e) => e.dataset.moved > seen) : entries;
  const line = document.querySelector('[data-news]');
  let stop = document.querySelector('[data-end]');
  if (seen) {
    line.textContent = fresh.length
      ? `${fresh.length} ${fresh.length === 1 ? 'story is' : 'stories are'} new or updated since your last visit.`
      : 'Nothing new since your last visit.';
    for (const e of entries) if (!fresh.includes(e)) e.querySelector('details').open = false;
    const first = entries.find((e) => !fresh.includes(e));
    if (first && fresh.length) {
      const mark = document.createElement('p');
      mark.className = 'live-stop';
      mark.textContent = 'You are up to date. Below is what you have seen.';
      first.before(mark);
      stop = mark;
    }
  }
  if (fresh.length && stop) {
    const io = new IntersectionObserver((hits) => {
      if (!hits.some((h) => h.isIntersecting)) return;
      io.disconnect();
      save(KEY, newest);
    });
    io.observe(stop);
  }
  // a link to one entry opens it
  const open = () => {
    let id = '';
    try { id = decodeURIComponent(location.hash.slice(1)); } catch { /* not an address of ours */ }
    const at = id && document.getElementById(id);
    const box = at && at.matches('.entry') && at.querySelector('details');
    if (box) { box.open = true; at.scrollIntoView(); }
  };
  addEventListener('hashchange', open);
  open();
}

root.classList.add('js');
window.__siteReady = true;
