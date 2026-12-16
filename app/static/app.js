document.addEventListener('click', e => {
  const b = e.target.closest('[data-copy]');
  if (!b) return;
  const el = document.getElementById(b.dataset.copy), text = el.value || el.textContent;
  const done = () => { b.textContent = 'Nakopya'; };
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
