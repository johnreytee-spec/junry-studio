document.addEventListener('click', e => {
  const b = e.target.closest('[data-copy]');
  if (!b) return;
  const el = document.getElementById(b.dataset.copy), text = el.value || el.textContent;
  const done = () => { b.textContent = 'Copied'; };
  if (navigator.clipboard) navigator.clipboard.writeText(text).then(done);
  else { const r = document.createRange(); r.selectNodeContents(el); getSelection().removeAllRanges(); getSelection().addRange(r); if (el.select) el.select(); document.execCommand('copy'); done(); }
});
document.addEventListener('submit', e => {
  const q = e.target.dataset.confirm;
  if (q && !confirm(q)) return e.preventDefault();
  setTimeout(() => e.target.querySelectorAll('button').forEach(b => b.disabled = true));
});
addEventListener('pageshow', e => { if (e.persisted) location.reload(); });
// Refresh when something changed, but never while typing or watching.
const live = document.getElementById('live');
let dirty = false;
document.addEventListener('input', () => { dirty = true; });
if (live) setInterval(async () => {
  if (document.hidden || dirty || [...document.querySelectorAll('video')].some(v => !v.paused)) return;
  try { const r = await fetch('/stamp', {redirect: 'error'}); if (r.ok && await r.text() !== live.dataset.stamp) location.reload(); } catch {}
}, 6000);

// Dialogs and photo previews
document.querySelectorAll('[data-open]').forEach(b => b.onclick = () => document.getElementById(b.dataset.open).showModal());
document.querySelectorAll('dialog').forEach(d => {
  d.querySelectorAll('[data-close]').forEach(b => b.onclick = () => d.close());
  d.onclick = e => { if (e.target === d) d.close(); };
  if (d.dataset.back) d.addEventListener('close', () => history.replaceState(null, '', d.dataset.back));
  if ('auto' in d.dataset) d.showModal();
});
document.querySelectorAll('input[type=file][name=images]').forEach(i => i.onchange = () => {
  const box = i.closest('form').querySelector('.prev'); box.replaceChildren();
  [...i.files].slice(0, 10).forEach(f => { const m = new Image(); m.alt = f.name; m.src = URL.createObjectURL(f); box.append(m); });
});

// Script length, counted roughly the way it will be spoken
const sc = document.getElementById('script'), cn = document.getElementById('count');
if (sc && cn) {
  const run = () => {
    const w = (sc.value.match(/\d{3}|\d+|[^\W\d_]+/gu) || []).filter(x => x.toLowerCase() !== 'y').reduce((n, x) => n + (/^\d{3}$/.test(x) ? 3 : 1), 0), max = +sc.dataset.max;
    cn.textContent = w ? `${w} sa ${max} na salita` + (w > max ? ', masyadong mahaba' : '') : `Hanggang ${max} na salita`;
    cn.className = w > max ? 'over' : '';
  };
  sc.addEventListener('input', run); run();
}
