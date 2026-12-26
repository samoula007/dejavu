pkill -f "wrangler dev"; npm run -s build:worker > .next-build.log 2>&1 || { grep -iA8 error .next-build.log | head -30; exit 1; }
(nohup npm start > .start.log 2>&1 &); for i in $(seq 1 30); do curl -sf -o /dev/null http://127.0.0.1:3000/ && break; sleep 1; done
