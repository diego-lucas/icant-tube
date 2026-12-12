import os, re, json, time, shutil, subprocess, threading, urllib.request
from flask import Flask, request, jsonify, send_file, abort, Response

HOME = os.path.expanduser("~")
BASE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.join(HOME, "cache", "ipad-yt")
THUMBS = os.path.join(CACHE, "thumbs")
CFG_PATH = os.path.join(BASE, "config.json")
HIST_PATH = os.path.join(BASE, "history.json")
HTML_PATH = os.path.join(BASE, "index.html")
TITLES_PATH = os.path.join(BASE, "titles.json")
CLIPS_PATH = os.path.join(BASE, "clips.json")
MAX_CACHE = int(os.environ.get("MAX_CACHE_MB", "2048")) * 1024 * 1024
MAX_SECS = int(os.environ.get("MAX_MINUTES", "90")) * 60
PORT = int(os.environ.get("PORT", "8090"))
ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
FINAL_RE = re.compile(r"^[A-Za-z0-9_-]{11}_(360|720)\.mp4$")
PCT_RE = re.compile(r"(\d+(?:\.\d+)?)%")
FMTS = {
    "720": ("bv*[vcodec^=avc1][height<=720]+ba[acodec^=mp4a]/"
            "b[vcodec^=avc1][acodec^=mp4a][height<=720]/18"),
    "360": "18/b[vcodec^=avc1][acodec^=mp4a][height<=360]",
}

app = Flask(__name__)
jobs = {}
lock = threading.Lock()
hlock = threading.Lock()
tlock = threading.Lock()
clock = threading.Lock()


def load_hist():
    try:
        with open(HIST_PATH) as f:
            return json.load(f)
    except Exception:
        return {}


def save_hist(h):
    if len(h) > 50:
        for k in sorted(h, key=lambda k: h[k].get("ts", 0))[:len(h) - 50]:
            del h[k]
    tmp = HIST_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(h, f)
    os.replace(tmp, HIST_PATH)


def load_titles():
    try:
        with open(TITLES_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def set_titles(new):
    """Guarda titulos {id: {title, secs}} num arquivo proprio, que o historico nao apaga."""
    with tlock:
        t = load_titles()
        t.update(new)
        tmp = TITLES_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(t, f, ensure_ascii=False)
        os.replace(tmp, TITLES_PATH)


def fetch_title(vid):
    try:
        url = ("https://www.youtube.com/oembed?format=json&url="
               "https://www.youtube.com/watch?v=" + vid)
        data = urllib.request.urlopen(url, timeout=6).read()
        return json.loads(data.decode("utf-8")).get("title", "")[:200]
    except Exception:
        return ""


def get_quality():
    try:
        with open(CFG_PATH) as f:
            q = json.load(f).get("quality")
        if q in FMTS:
            return q
    except Exception:
        pass
    return "720"


def fmt_dur(s):
    if not s:
        return ""
    s = int(s)
    h, r = divmod(s, 3600)
    m, sec = divmod(r, 60)
    return "%d:%02d:%02d" % (h, m, sec) if h else "%d:%02d" % (m, sec)


def classify(text):
    t = (text or "").lower()
    if "confirm your age" in t or "age-restricted" in t or "inappropriate for some users" in t:
        return "age"
    if ("sign in to confirm" in t or "not a bot" in t or "http error 403" in t
            or "http error 429" in t or "too many requests" in t):
        return "blocked"
    if "does not pass filter" in t or "live event" in t or "is live" in t:
        return "long"
    if "unavailable" in t or "private video" in t or "removed" in t or "not available" in t:
        return "gone"
    return ""


def prune():
    files = [os.path.join(CACHE, f) for f in os.listdir(CACHE) if FINAL_RE.match(f)]
    files.sort(key=os.path.getmtime)
    total = sum(os.path.getsize(f) for f in files)
    while len(files) > 1 and total > MAX_CACHE:
        f = files.pop(0)
        total -= os.path.getsize(f)
        os.remove(f)


def cleanup_partials():
    for f in os.listdir(CACHE):
        p = os.path.join(CACHE, f)
        if os.path.isfile(p) and not FINAL_RE.match(f):
            os.remove(p)


def worker(vid, q, name):
    job = jobs[name]
    path = os.path.join(CACHE, name + ".mp4")
    cmd = ["yt-dlp", "--no-playlist", "--no-warnings", "--newline", "--progress",
           "--progress-template", "download:PCT %(progress._percent_str)s",
           "--match-filter", "duration<=%d" % MAX_SECS,
           "-f", FMTS[q], "--merge-output-format", "mp4",
           "--postprocessor-args", "Merger:-movflags +faststart",
           "-o", os.path.join(CACHE, name + ".%(ext)s"),
           "https://www.youtube.com/watch?v=" + vid]
    tail = []
    try:
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                             universal_newlines=True)
        for line in p.stdout:
            line = line.strip()
            m = PCT_RE.search(line)
            if line.startswith("PCT") and m:
                job["pct"] = int(float(m.group(1)))
            elif line:
                tail = (tail + [line])[-4:]
        p.wait()
    except Exception as e:
        tail = [str(e)]
    with lock:
        if os.path.exists(path):
            jobs.pop(name, None)
            prune()
        else:
            errs = [t for t in tail if t.startswith("ERROR")]
            job["state"] = "error"
            job["error"] = (errs[-1] if errs else "video longo demais, ao vivo ou indisponivel")[:200]
            job["kind"] = classify("\n".join(tail))


@app.route("/")
def index():
    with open(HTML_PATH, "rb") as f:
        r = Response(f.read(), mimetype="text/html")
    r.headers["Cache-Control"] = "no-cache"
    return r


@app.route("/api/config")
def config():
    q = request.args.get("quality")
    if q in FMTS:
        with open(CFG_PATH, "w") as f:
            json.dump({"quality": q}, f)
    return jsonify(quality=get_quality())


@app.route("/api/history")
def history():
    with hlock:
        h = load_hist()
        if request.args.get("clear"):
            h = {}
            save_hist(h)
        items = sorted(h.values(), key=lambda x: x.get("ts", 0), reverse=True)
    return jsonify(items=items[:30])


@app.route("/api/progress")
def progress():
    vid = request.args.get("id", "")
    if not ID_RE.match(vid):
        abort(404)
    with hlock:
        h = load_hist()
        e = h.get(vid) or {"id": vid, "title": "", "duration": "", "secs": 0, "pos": 0}
        title = request.args.get("title")
        if title:
            e["title"] = title[:200]
            e["duration"] = request.args.get("duration", "")[:12]
            try:
                e["secs"] = int(request.args.get("secs", "0"))
            except ValueError:
                pass
            set_titles({vid: {"title": e["title"], "secs": e["secs"]}})
        if request.args.get("t") is not None:
            try:
                e["pos"] = max(0, int(float(request.args.get("t"))))
            except ValueError:
                pass
        e["ts"] = int(time.time())
        h[vid] = e
        save_hist(h)
    return jsonify(ok=True)


@app.route("/api/cache")
def cache():
    if request.args.get("clear"):
        with lock:
            busy = [n + ".mp4" for n in jobs]
            for f in os.listdir(CACHE):
                if FINAL_RE.match(f) and f not in busy:
                    try:
                        os.remove(os.path.join(CACHE, f))
                    except OSError:
                        pass
    used = 0
    count = 0
    for f in os.listdir(CACHE):
        if FINAL_RE.match(f):
            try:
                used += os.path.getsize(os.path.join(CACHE, f))
                count += 1
            except OSError:
                pass
    return jsonify(count=count, used=used, max=MAX_CACHE, free=shutil.disk_usage(CACHE).free)


@app.route("/api/cache/list")
def cache_list():
    with hlock:
        h = load_hist()
    meta = load_titles()
    items = []
    for f in os.listdir(CACHE):
        if FINAL_RE.match(f):
            try:
                st = os.stat(os.path.join(CACHE, f))
            except OSError:
                continue
            vid = f[:11]
            items.append({"name": f, "id": vid, "quality": f[12:15], "size": st.st_size,
                          "ts": st.st_mtime, "title": (meta.get(vid) or h.get(vid) or {}).get("title", ""),
                          "secs": (meta.get(vid) or h.get(vid) or {}).get("secs") or 0,
                          "pos": h.get(vid, {}).get("pos") or 0})
    missing = [i for i in items if not i["title"]]
    found = {}

    def look(i):
        t = fetch_title(i["id"])
        if t:
            found[i["id"]] = {"title": t, "secs": 0}
    ths = [threading.Thread(target=look, args=(i,)) for i in missing]
    for t in ths:
        t.start()
    for t in ths:
        t.join(8)
    if found:
        set_titles(found)
    for i in items:
        if i["id"] in found:
            i["title"] = found[i["id"]]["title"]
        i["title"] = i["title"] or i["id"]
        i["duration"] = fmt_dur(i["secs"])
    items.sort(key=lambda x: x["ts"], reverse=True)
    return jsonify(items=items)


@app.route("/api/cache/delete")
def cache_delete():
    name = request.args.get("name", "")
    if not FINAL_RE.match(name):
        abort(404)
    with lock:
        if name[:-4] in jobs:
            return jsonify(ok=False, error="em uso")
        try:
            os.remove(os.path.join(CACHE, name))
        except OSError:
            return jsonify(ok=False, error="nao encontrado")
    return jsonify(ok=True)


def load_clips():
    try:
        with open(CLIPS_PATH, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_clips(c):
    tmp = CLIPS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False)
    os.replace(tmp, CLIPS_PATH)


def num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return round(x, 1) if 0 <= x < 86400 else None


@app.route("/api/clips")
def clips_list():
    vid = request.args.get("id", "")
    if not ID_RE.match(vid):
        abort(404)
    with clock:
        items = load_clips().get(vid, [])
    return jsonify(items=sorted(items, key=lambda x: x["start"]))


@app.route("/api/clips/save")
def clips_save():
    vid = request.args.get("id", "")
    if not ID_RE.match(vid):
        abort(404)
    start = num(request.args.get("start"))
    end = num(request.args.get("end")) if request.args.get("end", "") != "" else None
    if start is None or (request.args.get("end", "") != "" and end is None):
        return jsonify(ok=False, error="minutagem invalida")
    if end is not None and end <= start:
        return jsonify(ok=False, error="o fim precisa ser depois do inicio")
    name = (request.args.get("name") or "").strip()[:60]
    cid = request.args.get("cid", "")
    with clock:
        c = load_clips()
        lst = c.get(vid, [])
        for it in lst:
            if cid and it["id"] == cid:
                it.update(name=name, start=start, end=end)
                break
        else:
            if len(lst) >= 50:
                return jsonify(ok=False, error="limite de 50 trechos por video")
            lst.append({"id": "%x" % int(time.time() * 1000), "name": name,
                        "start": start, "end": end})
        c[vid] = lst
        save_clips(c)
    return jsonify(ok=True)


@app.route("/api/clips/delete")
def clips_delete():
    vid = request.args.get("id", "")
    if not ID_RE.match(vid):
        abort(404)
    cid = request.args.get("cid", "")
    with clock:
        c = load_clips()
        c[vid] = [it for it in c.get(vid, []) if it["id"] != cid]
        if not c[vid]:
            del c[vid]
        save_clips(c)
    return jsonify(ok=True)


TS_RE = re.compile(r"^[\s\-\u2022*>\u25b6\u25ba\[(]*((?:\d{1,2}:)?\d{1,2}:\d{2})[\s\])]*[\-\u2013\u2014:.|]*\s*(.*)$")


def ts_secs(t):
    n = 0
    for p in t.split(":"):
        n = n * 60 + int(p)
    return n


def fetch_chapters(vid):
    """Devolve ([(inicio, fim|None, nome)], origem) lendo capitulos ou minutagens da descricao."""
    r = subprocess.run(["yt-dlp", "-J", "--no-playlist", "--no-warnings", "--skip-download",
                        "https://www.youtube.com/watch?v=" + vid],
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=60)
    info = json.loads(r.stdout.decode("utf-8"))
    dur = info.get("duration") or 0
    out = []
    for c in info.get("chapters") or []:
        end = c.get("end_time")
        out.append((float(c.get("start_time") or 0),
                    float(end) if end and (not dur or end < dur - 1) else None,
                    (c.get("title") or "").strip()))
    if out:
        return out, "capitulos"
    marks = []
    for line in (info.get("description") or "").splitlines():
        m = TS_RE.match(line.strip())
        if m:
            marks.append((ts_secs(m.group(1)), m.group(2).strip()))
    if len(marks) < 2:
        return [], ""
    marks.sort()
    for i, (st, name) in enumerate(marks):
        nxt = marks[i + 1][0] if i + 1 < len(marks) else None
        out.append((float(st), float(nxt) if nxt is not None and nxt > st else None, name))
    return out, "descricao"


@app.route("/api/clips/import")
def clips_import():
    vid = request.args.get("id", "")
    if not ID_RE.match(vid):
        abort(404)
    try:
        found, origin = fetch_chapters(vid)
    except Exception:
        return jsonify(ok=False, error="nao consegui ler o video no YouTube")
    with clock:
        c = load_clips()
        lst = c.get(vid, [])
        have = set(it["start"] for it in lst)
        added = 0
        for i, (st, en, name) in enumerate(found):
            st = round(st, 1)
            if st in have or len(lst) >= 50:
                continue
            lst.append({"id": "%x" % (int(time.time() * 1000) + i), "name": name[:60],
                        "start": st, "end": round(en, 1) if en else None})
            have.add(st)
            added += 1
        if added:
            c[vid] = lst
            save_clips(c)
    return jsonify(ok=True, found=len(found), added=added, origin=origin)


@app.route("/api/search")
def search():
    q = request.args.get("q", "").strip()[:100]
    if not q:
        return jsonify(results=[])
    try:
        r = subprocess.run(
            ["yt-dlp", "--flat-playlist", "--dump-json", "--no-warnings", "ytsearch12:" + q],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True, timeout=60)
    except Exception:
        return jsonify(error="busca falhou"), 500
    out = r.stdout
    res = []
    for line in out.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if ID_RE.match(d.get("id", "")):
            res.append({"id": d["id"], "title": d.get("title") or "",
                        "duration": fmt_dur(d.get("duration")),
                        "secs": int(d.get("duration") or 0)})
    kind = classify(r.stderr) if not res else ""
    return jsonify(results=res, kind=kind)


@app.route("/api/enqueue")
def enqueue():
    vid = request.args.get("id", "")
    if not ID_RE.match(vid):
        abort(404)
    title = (request.args.get("title") or "").strip()[:200]
    if title:
        try:
            secs = int(request.args.get("secs", "0"))
        except ValueError:
            secs = 0
        with hlock:
            h = load_hist()
            e = h.get(vid) or {"id": vid, "pos": 0}
            e.update(title=title, secs=secs, duration=fmt_dur(secs), ts=int(time.time()))
            h[vid] = e
            save_hist(h)
        set_titles({vid: {"title": title, "secs": secs}})
    return prepare(vid)


@app.route("/api/prepare/<vid>")
def prepare(vid):
    if not ID_RE.match(vid):
        abort(404)
    q = get_quality()
    name = "%s_%s" % (vid, q)
    path = os.path.join(CACHE, name + ".mp4")
    with lock:
        if os.path.exists(path):
            os.utime(path, None)
            pos = load_hist().get(vid, {}).get("pos", 0)
            return jsonify(state="ready", file=name + ".mp4", pos=pos)
        job = jobs.get(name)
        if job is None:
            job = {"state": "working", "pct": 0}
            jobs[name] = job
            threading.Thread(target=worker, args=(vid, q, name), daemon=True).start()
        elif job["state"] == "error":
            jobs.pop(name, None)
            return jsonify(state="error", error=job["error"], kind=job.get("kind", ""))
        return jsonify(state="working", pct=job["pct"])


@app.route("/video/<name>")
def video(name):
    if not FINAL_RE.match(name) or not os.path.exists(os.path.join(CACHE, name)):
        abort(404)
    return send_file(os.path.join(CACHE, name), mimetype="video/mp4",
                     conditional=True, max_age=0)


@app.route("/thumb/<vid>")
def thumb(vid):
    if not ID_RE.match(vid):
        abort(404)
    path = os.path.join(THUMBS, vid + ".jpg")
    if not os.path.exists(path):
        try:
            data = urllib.request.urlopen(
                "https://i.ytimg.com/vi/%s/mqdefault.jpg" % vid, timeout=15).read()
        except Exception:
            abort(404)
        with open(path, "wb") as f:
            f.write(data)
    r = send_file(path, mimetype="image/jpeg")
    r.headers["Cache-Control"] = "max-age=86400"
    return r


if __name__ == "__main__":
    os.makedirs(THUMBS, exist_ok=True)
    cleanup_partials()
    app.run(host="0.0.0.0", port=PORT, threaded=True)
