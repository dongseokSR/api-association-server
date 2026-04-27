#!/bin/bash
cd "$(dirname "$0")"

PID_FILE=".server.pid"

if [ "$1" = "stop" ]; then
    if [ -f "$PID_FILE" ]; then
        kill $(cat "$PID_FILE") 2>/dev/null && echo "Server stopped." || echo "Already stopped."
        rm -f "$PID_FILE"
    else
        echo "Server is not running."
    fi
    exit 0
fi

# 라이브러리 설치 (처음 한 번만 필요)
pip3 install -r requirements.txt -q

# 서버 실행
python3 server.py &
echo $! > "$PID_FILE"
wait
