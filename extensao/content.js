(function () {
  var BTN_ID = 'ict-send';
  var timer = null;

  function videoId() {
    if (location.pathname !== '/watch') { return null; }
    var v = new URLSearchParams(location.search).get('v');
    return v && /^[A-Za-z0-9_-]{11}$/.test(v) ? v : null;
  }

  function videoTitle() {
    var h = document.querySelector('ytd-watch-metadata h1, h1.ytd-watch-metadata');
    var t = (h && h.textContent || '').trim();
    return t || document.title.replace(/\s*-\s*YouTube\s*$/, '');
  }

  function videoSecs() {
    var v = document.querySelector('video');
    return v && isFinite(v.duration) ? Math.floor(v.duration) : 0;
  }

  function setBtn(btn, text, cls, disabled) {
    btn.textContent = text;
    btn.className = (btn.className.indexOf('ict-float') >= 0 ? 'ict-float ' : '') + (cls || '');
    btn.disabled = !!disabled;
  }

  function reset(btn) { setBtn(btn, 'Enviar para o celular', '', false); }

  function ask(msg, cb) {
    try {
      chrome.runtime.sendMessage(msg, function (r) {
        if (chrome.runtime.lastError || !r) { cb({ ok: false, error: 'extensão indisponível' }); return; }
        cb(r);
      });
    } catch (e) { cb({ ok: false, error: 'recarregue a página' }); }
  }

  function show(btn, d) {
    if (d.state === 'ready') {
      setBtn(btn, '✓ No celular', 'ict-ok', false);
      setTimeout(function () { reset(btn); }, 4000);
      return true;
    }
    if (d.state === 'error') {
      setBtn(btn, 'Falhou: ' + (d.error || 'erro').slice(0, 40), 'ict-err', false);
      setTimeout(function () { reset(btn); }, 6000);
      return true;
    }
    setBtn(btn, 'Baixando no celular… ' + (d.pct || 0) + '%', '', true);
    return false;
  }

  function poll(btn, id) {
    clearTimeout(timer);
    timer = setTimeout(function () {
      if (videoId() !== id) { clearTimeout(timer); reset(btn); return; }
      ask({ type: 'status', id: id }, function (r) {
        if (!r.ok) { setBtn(btn, 'Celular inacessível', 'ict-err', false); setTimeout(function () { reset(btn); }, 5000); return; }
        if (!show(btn, r.data)) { poll(btn, id); }
      });
    }, 2000);
  }

  function click(btn) {
    var id = videoId();
    if (!id) { return; }
    setBtn(btn, 'Enviando…', '', true);
    ask({ type: 'enqueue', id: id, title: videoTitle(), secs: videoSecs() }, function (r) {
      if (!r.ok) {
        setBtn(btn, 'Celular inacessível', 'ict-err', false);
        setTimeout(function () { reset(btn); }, 5000);
        return;
      }
      if (!show(btn, r.data)) { poll(btn, id); }
    });
  }

  function mount() {
    var btn = document.getElementById(BTN_ID);
    if (!videoId()) { if (btn) { btn.remove(); } return; }
    var host = document.querySelector('ytd-watch-metadata #actions #top-level-buttons-computed') ||
               document.querySelector('ytd-watch-metadata #actions');
    if (btn && (host ? btn.parentNode === host : btn.classList.contains('ict-float'))) { return; }
    if (btn) { btn.remove(); }
    btn = document.createElement('button');
    btn.id = BTN_ID;
    btn.type = 'button';
    btn.onclick = function () { click(btn); };
    if (host) { host.appendChild(btn); } else { btn.className = 'ict-float'; document.body.appendChild(btn); }
    reset(btn);
  }

  var pending = null;
  function schedule() {
    if (pending) { return; }
    pending = setTimeout(function () { pending = null; mount(); }, 300);
  }

  document.addEventListener('yt-navigate-finish', schedule);
  new MutationObserver(schedule).observe(document.body, { childList: true, subtree: true });
  mount();
})();
