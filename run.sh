#!/data/data/com.termux/files/usr/bin/bash
cd "$(dirname "$0")"
mkdir -p ~/cache/ipad-yt/thumbs ~/logs
while true; do
  timeout 120 pip install -U -q yt-dlp yt-dlp-ejs >> ~/logs/ipad-yt-update.log 2>&1
  python app.py >> ~/logs/ipad-yt.log 2>&1 &
  PID=$!
  for i in $(seq 1 1440); do
    sleep 60
    kill -0 $PID 2>/dev/null || break
  done
  kill $PID 2>/dev/null
  wait $PID 2>/dev/null
done
