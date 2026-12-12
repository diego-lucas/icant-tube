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
