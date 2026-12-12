var DEFAULT_SERVER = 'http://100.67.43.118:8090';
var inp = document.getElementById('server');
chrome.storage.sync.get({ server: DEFAULT_SERVER }, function (o) { inp.value = o.server; });
document.getElementById('save').onclick = function () {
  var v = inp.value.trim().replace(/\/+$/, '') || DEFAULT_SERVER;
  chrome.storage.sync.set({ server: v }, function () {
    document.getElementById('st').textContent = 'Salvo ✓';
    setTimeout(function () { document.getElementById('st').textContent = ''; }, 2000);
  });
};
