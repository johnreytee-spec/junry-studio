document.addEventListener('click', e => {
  const b = e.target.closest('[data-copy]');
  if (!b) return;
  const el = document.getElementById(b.dataset.copy), text = el.value || el.textContent;
  const done = () => { b.textContent = 'Copied'; };
  if (navigator.clipboard) navigator.clipboard.writeText(text).then(done);
  else { const r = document.createRange(); r.selectNodeContents(el); getSelection().removeAllRanges(); getSelection().addRange(r); if (el.select) el.select(); document.execCommand('copy'); done(); }
});
document.addEventListener('submit', e => {
  const q = (e.submitter && e.submitter.dataset.confirm) || e.target.dataset.confirm;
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

// Live progress bars
function fill(m, pct) { m.querySelector('i').style.width = pct + '%'; m.querySelector('b').textContent = Math.round(pct) + '%'; m.setAttribute('aria-valuenow', Math.round(pct)); }
const jobs = [...document.querySelectorAll('[data-job]')];
if (jobs.length) {
  scrollTo(0, 0);
  const tick = async () => {
    let d;
    try { const r = await fetch('/progress', {redirect: 'error'}); if (!r.ok) throw 0; d = await r.json(); } catch { return setTimeout(tick, 4000); }
    let done = false;
    for (const c of jobs) {
      const p = d[c.dataset.job], m = c.querySelector('.meter');
      if (p) { m.top = Math.max(m.top ?? +m.getAttribute('aria-valuenow'), p.pct); fill(m, m.top); c.querySelector('.what').textContent = p.label; }
      else if (!c.over) { c.over = done = true; fill(m, 100); c.querySelector('.what').innerHTML = 'Done. <a href="">Show the video</a>'; }
    }
    // Open the result by itself, unless he is typing or watching something.
    if (done && !dirty && ![...document.querySelectorAll('video')].some(v => !v.paused)) return setTimeout(() => location.reload(), 700);
    if (jobs.some(c => !c.over)) setTimeout(tick, 1000);
  };
  tick();
}

// Dialogs and photo previews
document.querySelectorAll('[data-open]').forEach(b => b.onclick = () => document.getElementById(b.dataset.open).showModal());
document.querySelectorAll('dialog').forEach(d => {
  d.querySelectorAll('[data-close]').forEach(b => b.onclick = () => d.close());
  d.onclick = e => { if (e.target === d) d.close(); };
  if (d.dataset.back) d.addEventListener('close', () => history.replaceState(null, '', d.dataset.back));
  if ('auto' in d.dataset) d.showModal();
});
document.querySelectorAll('input[type=file][name=images],input[type=file][name=photo]').forEach(i => i.onchange = () => {
  const box = i.closest('form').querySelector('.prev'); box.replaceChildren();
  [...i.files].slice(0, 10).forEach(f => { const m = new Image(); m.alt = f.name; m.src = URL.createObjectURL(f); box.append(m); });
});

// Script length, counted roughly the way it will be spoken
const sc = document.getElementById('script'), cn = document.getElementById('count');
if (sc && cn) {
  const run = () => {
    const w = (sc.value.match(/\d{3}|\d+|[^\W\d_]+/gu) || []).filter(x => x.toLowerCase() !== 'y').reduce((n, x) => n + (/^\d+$/.test(x) ? (sc.dataset.point ? 0 : x.length === 3 ? 3 : 1) : 1), 0), max = +sc.dataset.max;
    cn.textContent = w ? `${w} of ${max} words` + (w > max ? ', too long' : '') : `Up to ${max} words`;
    cn.className = w > max ? 'over' : '';
  };
  sc.addEventListener('input', run); run();
}

// Home: live overlay preview, color and layout pickers, random numbers
const st = document.getElementById('studio');
if (st) {
  const $ = n => st.elements[n], pv = document.getElementById('pv'), data = k => JSON.parse(st.dataset[k]), any = a => a[Math.floor(Math.random() * a.length)];
  let timer, turn = 0, url;
  const mark = () => st.querySelectorAll('[data-color]').forEach(b => b.setAttribute('aria-pressed', b.dataset.color === $('theme').value.split('/')[0]));
  const mv = document.getElementById('mv'), play = document.getElementById('play');
  const still = () => { mv.pause(); mv.hidden = true; play.hidden = false; play.disabled = false; play.firstChild.textContent = '▶ Play'; };
  const form = () => {
    const f = new FormData();
    ['csrf', 'script', 'theme', 'hook', 'layout', 'draw', 'day'].forEach(k => f.set(k, $(k) ? $(k).value : ''));
    if (!f.get('script').trim()) f.set('script', sc.placeholder.replace('Example: ', ''));
    return f;
  };
  play.onclick = async () => {
    const me = turn; play.disabled = true; play.firstChild.textContent = 'Loading…';
    try {
      const r = await fetch('/motion', {method: 'POST', body: form()});
      if (me !== turn) return;
      if (!r.ok) throw 0;
      mv.src = URL.createObjectURL(await r.blob()); mv.hidden = false; play.hidden = true; await mv.play();
    } catch { if (me === turn) still(); }
  };
  mv.onclick = still;
  const draw = async () => {
    const me = ++turn, f = form(); still();
    pv.classList.add('wait');
    try {
      const r = await fetch('/preview', {method: 'POST', body: f});
      if (!r.ok || me !== turn) return;
      const h = r.headers.get('X-Draw'); st.querySelectorAll('[data-draw]').forEach(b => b.setAttribute('aria-pressed', b.dataset.draw === h));
      const u = URL.createObjectURL(await r.blob()); pv.src = u; if (url) URL.revokeObjectURL(url); url = u;
    } catch {} finally { if (me === turn) pv.classList.remove('wait'); }
  };
  const soon = ms => { clearTimeout(timer); timer = setTimeout(draw, ms); };
  const lays = [...document.querySelectorAll('#templates [name=layout]')], at = () => lays.findIndex(x => x.checked);
  const name = () => { const t = lays[at()].closest('.th'), r = document.getElementById('ratio'); document.getElementById('tname').textContent = t.textContent.trim(); if (r) r.textContent = t.dataset.kind === 'wide' ? '16:9 landscape' : '9:16 portrait'; if (st.fits) st.fits(); };
  // Come back to the template and color he used last
  const keepLook = () => { try { localStorage.setItem('look', JSON.stringify({layout: lays[at()].value, theme: $('theme').value})); } catch {} };
  try { const was = JSON.parse(localStorage.getItem('look')), x = was && lays.find(l => l.value === was.layout); if (x) { x.checked = true; if (/^\w+\/\w+$/.test(was.theme)) $('theme').value = was.theme; } } catch {}
  const pick = i => { lays[(i + lays.length) % lays.length].checked = true; line(); name(); keepLook(); soon(0); };
  st.querySelectorAll('[data-go]').forEach(b => b.onclick = () => pick(at() + +b.dataset.go));
  const gal = document.getElementById('templates');
  gal.addEventListener('input', () => { line(); name(); keepLook(); soon(0); });
  gal.querySelectorAll('[data-filter]').forEach(b => b.onclick = () => {
    gal.querySelectorAll('[data-filter]').forEach(x => x.setAttribute('aria-pressed', x === b));
    gal.querySelectorAll('.th').forEach(t => t.hidden = b.dataset.filter !== 'all' && t.dataset.kind !== b.dataset.filter);
  });
  gal.querySelector('.thumbs').addEventListener('click', e => { if (e.target.closest('.th') && scrollY > 200) scrollTo({top: 0, behavior: 'smooth'}); });
  const line = () => { if (st.own) return; $('hook').value = any(data(lays[at()].closest('.th').dataset.kind === 'full' ? 'tags' : 'hooks').filter(x => new Date().getMonth() === 11 || !/pasko|pasku/i.test(x))) || ''; };
  st.addEventListener('input', e => { if (e.target.id === 'script') soon(350); if (e.target.id === 'hook') { st.own = !!e.target.value.trim(); soon(350); } });
  // Enter in this box must not start a video
  $('hook').addEventListener('keydown', e => { if (e.key === 'Enter') e.preventDefault(); });
  document.getElementById('newtext').onclick = () => { const was = $('hook').value; st.own = false; for (let k = 0; k < 9; k++) { line(); if ($('hook').value !== was) break; } st.own = true; soon(0); };
  st.querySelectorAll('[data-color]').forEach(b => b.onclick = () => { $('theme').value = b.dataset.color + '/' + $('theme').value.split('/')[1]; mark(); keepLook(); soon(0); });
  st.querySelectorAll('[data-draw]').forEach(b => b.onclick = () => { $('draw').value = b.dataset.draw; soon(0); });
  if ($('day')) $('day').addEventListener('change', () => soon(0));
  document.getElementById('shuffle').onclick = () => { $('theme').value = any([...st.querySelectorAll('[data-color]')]).dataset.color + '/' + any(data('patterns')); mark(); pick(Math.floor(Math.random() * lays.length)); };
  st.querySelectorAll('[data-game]').forEach(b => b.onclick = () => {
    b.classList.remove('hit'); void b.offsetWidth; b.classList.add('hit'); clearTimeout(b.t); b.t = setTimeout(() => b.classList.remove('hit'), 900);
    const g = b.dataset.game, rnd = n => crypto.getRandomValues(new Uint32Array(1))[0] % n, top = g === '2D' ? 31 : +g.split('/')[1];
    let t;
    if (g === '3D') t = `3D: ${rnd(10)}${rnd(10)}${rnd(10)}`;
    else if (g === '2D') t = `2D: ${1 + rnd(31)}, ${1 + rnd(31)}`;
    else { const s = new Set(); while (s.size < 6) s.add(1 + rnd(top)); t = `${g}: ` + [...s].sort((x, y) => x - y).map(x => String(x).padStart(2, '0')).join(', '); }
    const old = sc.value.trim();
    sc.value = old ? old + (/[.!?]$/.test(old) ? ' ' : '. ') + t + '.' : `${(st.querySelector('[name=wlang]:checked') || {}).value === 'bisaya' ? 'Guide hearing karon boss!' : 'Hearing ngayon boss!'} ${t}.`;
    sc.dispatchEvent(new Event('input', {bubbles: true})); soon(0);
  });
  // A new Bisaya script in one press. Numbers already in the box stay; an empty box gets a 3D and a 2D.
  const wr = document.getElementById('write');
  st.querySelectorAll('[name=wlang]').forEach(x => x.addEventListener('change', () => wr.click()));
  const write = wr.onclick = async () => {
    const t = wr.querySelector('span'), nums = (sc.value.match(/(?:3D|2D|6\/\d\d)\s*:\s*\d[\d, ]*\d/gi) || []).map(x => x.trim()), d = new FormData();
    if (st.wrote !== sc.value && sc.value.trim() && !confirm('Replace the words in the box? Your numbers stay.')) return;
    d.set('csrf', st.querySelector('[name=csrf]').value); d.set('lang', st.querySelector('[name=wlang]:checked').value); wr.disabled = true;
    try {
      const r = await fetch('/write', {method: 'POST', body: d}); if (!r.ok) throw 0;
      const got = await r.json();
      sc.value = got.line + (nums.length ? ' ' + nums.join('. ') + '.' : '');
      if (!nums.length) ['3D', '2D'].forEach(g => st.querySelector(`[data-game="${g}"]`).click());
      st.wrote = sc.value; st.filled = false; t.textContent = 'Write another one';
      sc.dispatchEvent(new Event('input', {bubbles: true})); soon(0);
    } catch { t.textContent = 'That did not work. Try again'; }
    wr.disabled = false;
  };
  const ph = pv.parentElement;
  if (!matchMedia('(prefers-reduced-motion:reduce)').matches) st.addEventListener('pointermove', e => {
    const r = ph.getBoundingClientRect(), c = v => Math.max(-1, Math.min(1, v));
    ph.style.setProperty('--x', c((e.clientX - r.x - r.width / 2) / 500)); ph.style.setProperty('--y', c((e.clientY - r.y - r.height / 2) / 500));
  });
  // Automatic, or his own clip from Google Flow
  const kind = () => lays[at()].closest('.th').dataset.kind, modes = [...st.querySelectorAll('[name=mode]')], clip = st.querySelector('[name=clip]');
  const ratio = () => { const r = document.getElementById('ratio'); if (r) r.textContent = kind() === 'wide' ? '16:9 landscape' : '9:16 portrait'; };
  const mode = () => {
    const m = modes.find(x => x.checked).value;
    st.querySelectorAll('[data-mode]').forEach(x => { x.hidden = x.dataset.mode !== m; x.querySelectorAll('input').forEach(i => i.disabled = x.hidden); });
    ratio();
  };
  if (modes.length) {
    modes.forEach(x => x.addEventListener('change', mode)); mode();
    const fit = document.getElementById('fit'), up = document.getElementById('up'), say = t => { up.querySelector('b').textContent = t; };
    // The bar shows as soon as a video is chosen, and says what is still missing
    const next = () => { if (st.sending) return; up.hidden = modes.find(x => x.checked).value !== 'flow' || !clip.files[0]; fill(up, 0); say(!sc.value.trim() ? 'Paste your script, then press Go.' : st.filled ? 'Script filled in. Check it, then press Go.' : 'Ready. Press Go to start.'); };
    sc.addEventListener('input', next); modes.forEach(x => x.addEventListener('change', next));
    document.querySelectorAll('[data-game]').forEach(x => x.addEventListener('click', () => setTimeout(next)));
    sc.addEventListener('invalid', e => {
      e.preventDefault(); sc.classList.add('miss');
      sc.scrollIntoView({block: 'center', behavior: 'smooth'}); sc.focus({preventScroll: true});
    });
    sc.addEventListener('input', e => { sc.classList.remove('miss'); if (e.isTrusted) st.filled = false; });
    // An empty box is filled for him: the script he last got prompts for today, or a fresh 3D hint
    const fillIn = async () => {
      if (sc.value.trim()) return;
      let old; try { old = JSON.parse(localStorage.getItem('script')); } catch {}
      if (old && Date.now() - old.at < 432e5) { sc.value = old.text; sc.dispatchEvent(new Event('input', {bubbles: true})); }
      else await write();
      st.filled = !!sc.value.trim(); next();
    };
    const keep = () => { try { localStorage.setItem('script', JSON.stringify({text: sc.value, at: Date.now()})); } catch {} };
    // His template is never changed for him. A clip of the other shape is cropped around his face.
    const fits = () => {
      if (!st.shape || !clip.files[0]) return;
      fit.textContent = kind() === st.shape ? 'Your video fits this template.' : `${document.getElementById('tname').textContent} stays. Your video will be cropped around your face.`;
    };
    st.fits = fits;
    clip.addEventListener('change', () => {
      const f = clip.files[0]; document.getElementById('clipname').textContent = f ? f.name : '2. Choose your Flow video';
      if (!f) return next();
      fillIn();
      const v = document.createElement('video'); v.preload = 'metadata'; v.src = URL.createObjectURL(f);
      v.onloadedmetadata = () => {
        URL.revokeObjectURL(v.src);
        const want = v.videoWidth > v.videoHeight ? 'wide' : 'full';
        st.shape = want; fits();
        next();
      };
    });
    const box = document.getElementById('flowbox'), el = n => document.getElementById(n);
    const ask = async () => {
      await fillIn(); keep();
      const r = await fetch('/flow', {method: 'POST', body: form()}), d = await r.json();
      if (d.error) return alert(d.error);
      el('fratio').textContent = d.ratio; el('fpic').value = d.picture; el('fvid').value = d.video; el('fphoto').href = d.photo; el('fsay').textContent = d.says; el('fsec').textContent = d.seconds;
      el('fnote').textContent = `Place: ${d.place}. Wearing: ${d.wear}. Filmed as: ${d.film}.` + (st.filled ? ' Your box was empty, so a script was filled in. Change it if you want, then get the prompts again.' : '') + (d.long ? ' Your script is long for 10 seconds. Shorten it.' : '');
      if (!box.open) box.showModal();
    };
    el('prompts').onclick = ask; el('again').onclick = ask;
st.addEventListener('submit', e => {
      if (modes.find(x => x.checked).value !== 'flow' || !clip.files[0]) return;
      e.preventDefault();
      const x = new XMLHttpRequest(), b = st.querySelector('.goo'); st.sending = true;
      const body = new FormData(st); b.textContent = 'Uploading…'; up.hidden = false; fill(up, 0); say('Uploading your video… 0%');
      const bad = m => { st.sending = false; next(); b.textContent = 'Go'; b.disabled = false; fit.textContent = m; };
      x.upload.onprogress = v => { if (!v.lengthComputable) return; const n = Math.round(v.loaded / v.total * 100); fill(up, n); say(n < 100 ? `Uploading your video… ${n}%` : 'Uploaded. Checking your video…'); };
      x.onload = () => { let to; try { to = JSON.parse(x.responseText).to; } catch {} to ? (localStorage.removeItem('script'), history.scrollRestoration = 'manual', location.assign(to)) : bad(x.status === 413 ? 'That video is too big. Use one under 250 MB.' : 'The upload did not work. Try again.'); };
      x.onerror = () => bad('The connection dropped. Try again.');
      x.open('POST', st.action); x.setRequestHeader('X-Up', '1'); x.send(body);
    });
  }
  line(); name(); mark(); draw();
}

// A link or a save that points inside a closed section opens it
const hit = location.hash.length > 1 && document.getElementById(location.hash.slice(1));
if (hit) { for (let d = hit.closest('details'); d; d = d.parentElement.closest('details')) d.open = true; hit.scrollIntoView(); }

// Show how many songs were chosen
document.querySelectorAll('input[type=file][name=songs],input[type=file][name=reels]').forEach(i => i.onchange = () => { i.closest('label').querySelector('span').textContent = i.files.length === 1 ? i.files[0].name : `${i.files.length} files chosen`; });

// Face swap: Automatic with the Gemini key, or made by hand in Google Flow
const fs = document.getElementById('fswap');
if (fs) {
  const up = () => {
    const m = fs.elements.mode.value, flow = m === 'flow', a = fs.querySelector('[name=avatar]:checked'), n = document.getElementById('fsnotes').value.trim();
    fs.querySelectorAll('[data-fs]').forEach(e => e.hidden = e.dataset.fs !== m);
    fs.elements.photo.required = !flow; fs.elements.result.required = flow;
    document.getElementById('fsgo').textContent = flow ? 'Save the result' : m === 'pc' ? 'Swap on my PC' : 'Swap face';
    document.getElementById('fsprompt').value = fs.dataset.prompt + (n ? ' ' + n : '');
    const l = document.getElementById('fsphoto'); if (a) { l.href = a.dataset.photo; l.hidden = false; } else l.hidden = true;
  };
  fs.addEventListener('input', up); fs.addEventListener('change', up); up();
}

// Genjutsu page: mode, reference video preview, pictures numbered @1 @2 ..., prompt switch
const gj = document.getElementById('gj');
if (gj) {
  const vid = gj.querySelector('#gjvid'), vin = vid.querySelector('input'), vtag = vid.querySelector('video');
  const pin = gj.querySelector('input[name=pics]'), chosen = gj.querySelector('.gjchosen'), ta = gj.querySelector('textarea[name=prompt]');
  const tog = gj.querySelector('input[name=use_prompt]');
  let urls = [];
  const mode = () => gj.elements.mode.value;
  const draw = () => {
    gj.querySelectorAll('[data-gj]').forEach(e => e.hidden = e.dataset.gj !== mode());
    urls.forEach(u => URL.revokeObjectURL(u)); urls = [];
    const pics = [...gj.querySelectorAll('input[name=avatar]:checked')].map(a => a.dataset.photo)
      .concat([...pin.files].map(f => { const u = URL.createObjectURL(f); urls.push(u); return u; }));
    chosen.innerHTML = '';
    pics.forEach((src, k) => {
      const b = document.createElement('button'); b.type = 'button'; b.title = 'Add @' + (k + 1) + ' to the prompt';
      b.innerHTML = '<img alt=""><em>@' + (k + 1) + '</em>'; b.querySelector('img').src = src;
      b.onclick = () => { if (!tog.checked) { tog.checked = true; ta.disabled = false; } ta.focus(); const p = ta.selectionStart ?? ta.value.length;
        const add = (p && !/\s$/.test(ta.value.slice(0, p)) ? ' ' : '') + '@' + (k + 1) + ' '; ta.setRangeText(add, p, ta.selectionEnd ?? p, 'end'); };
      chosen.append(b);
    });
    ta.disabled = !tog.checked;
  };
  vin.addEventListener('change', () => {
    const f = vin.files[0]; if (!f) return;
    vtag.src = URL.createObjectURL(f); vtag.hidden = false; vtag.play().catch(() => {});
    vid.classList.add('has');
  });
  gj.addEventListener('change', draw); draw();
  gj.addEventListener('submit', e => { const n = gj.querySelectorAll('input[name=avatar]:checked').length + pin.files.length, top = mode() === 'motion' ? 49 : 30;
    if (n > top) { e.preventDefault(); alert('Use up to ' + top + ' pictures in total.'); } });
}
