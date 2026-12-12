var DEFAULT_SERVER = 'http://100.67.43.118:8090';

function getServer() {
  return new Promise(function (resolve) {
    chrome.storage.sync.get({ server: DEFAULT_SERVER }, function (o) {
      resolve((o.server || DEFAULT_SERVER).replace(/\/+$/, ''));
    });
  });
}

async function call(path) {
  var base = await getServer();
  var r = await fetch(base + path, { cache: 'no-store' });
  if (!r.ok) { throw new Error('HTTP ' + r.status); }
  return r.json();
}

chrome.runtime.onMessage.addListener(function (msg, sender, send) {
  var p;
  if (msg.type === 'enqueue') {
    p = call('/api/enqueue?id=' + encodeURIComponent(msg.id) +
      '&title=' + encodeURIComponent(msg.title || '') +
      '&secs=' + (msg.secs || 0));
  } else if (msg.type === 'status') {
    p = call('/api/prepare/' + encodeURIComponent(msg.id));
  } else {
    return false;
  }
  p.then(function (d) { send({ ok: true, data: d }); })
   .catch(function (e) { send({ ok: false, error: String(e && e.message || e) }); });
  return true;
});

// ---- menu de contexto ----
var LINK_PATTERNS = [
  'https://www.youtube.com/watch*', 'https://m.youtube.com/watch*',
  'https://www.youtube.com/shorts/*', 'https://youtu.be/*'
];

function idFromUrl(u) {
  try {
    var x = new URL(u), m;
    if (x.hostname === 'youtu.be') { m = x.pathname.match(/^\/([A-Za-z0-9_-]{11})/); return m && m[1]; }
    if (x.pathname === '/watch') { m = x.searchParams.get('v'); return m && /^[A-Za-z0-9_-]{11}$/.test(m) ? m : null; }
    m = x.pathname.match(/^\/shorts\/([A-Za-z0-9_-]{11})/);
    return m && m[1];
  } catch (e) { return null; }
}

function toast(tabId, text, bad) {
  chrome.scripting.executeScript({
    target: { tabId: tabId },
    args: [text, !!bad],
    func: function (t, isBad) {
      var old = document.getElementById('ict-toast');
      if (old) { old.remove(); }
      var d = document.createElement('div');
      d.id = 'ict-toast';
      d.textContent = t;
      d.style.cssText = 'position:fixed;right:16px;bottom:16px;z-index:2147483647;padding:10px 16px;' +
        'border-radius:8px;color:#fff;font:14px Arial,sans-serif;box-shadow:0 2px 10px rgba(0,0,0,.5);' +
        'background:' + (isBad ? '#6b6b6b' : '#ff2a22');
      document.documentElement.appendChild(d);
      setTimeout(function () { d.remove(); }, 4000);
    }
  }).catch(function () {});
}

chrome.runtime.onInstalled.addListener(function () {
  chrome.contextMenus.removeAll(function () {
    chrome.contextMenus.create({
      id: 'ict-link', title: 'Enviar para o celular (iCan\u2019tTube)',
      contexts: ['link'], targetUrlPatterns: LINK_PATTERNS
    });
    chrome.contextMenus.create({
      id: 'ict-page', title: 'Enviar este v\u00eddeo para o celular',
      contexts: ['page'], documentUrlPatterns: ['https://www.youtube.com/watch*']
    });
  });
});

chrome.contextMenus.onClicked.addListener(function (info, tab) {
  var id = idFromUrl(info.menuItemId === 'ict-link' ? info.linkUrl : info.pageUrl);
  if (!id || !tab) { return; }
  call('/api/enqueue?id=' + encodeURIComponent(id) + '&title=&secs=0').then(function (d) {
    if (d.state === 'ready') { toast(tab.id, '\u2713 Esse v\u00eddeo j\u00e1 est\u00e1 no celular'); }
    else if (d.state === 'error') { toast(tab.id, 'Falhou: ' + (d.error || 'erro'), true); }
    else { toast(tab.id, 'Enviado! Baixando no celular\u2026'); }
  }).catch(function () { toast(tab.id, 'Celular inacess\u00edvel', true); });
});
