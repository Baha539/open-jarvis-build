#!/usr/bin/env bash
set -euo pipefail

HOST="\${QWEN3_EC2_HOST:-63.180.210.173}"
USER="\${QWEN3_EC2_USER:-ec2-user}"
KEY="\${QWEN3_EC2_KEY:-$HOME/Bot-Key.pem}"
BASE="https://raw.githubusercontent.com/Baha539/open-jarvis-build/jarvis-autonomy-task-recovery/scripts"
REMOTE_SCRIPT="$BASE/setup-qwen3-ec2.sh"

if ! command -v ssh >/dev/null 2>&1 || ! command -v scp >/dev/null 2>&1; then
  pkg install -y openssh
fi
if ! command -v curl >/dev/null 2>&1; then
  pkg install -y curl
fi
if [ ! -f "$KEY" ]; then
  echo "SSH key not found: $KEY"
  exit 2
fi
chmod 600 "$KEY"

SSH=(ssh -i "$KEY" -o BatchMode=yes -o StrictHostKeyChecking=accept-new)
SCP=(scp -i "$KEY" -o BatchMode=yes -o StrictHostKeyChecking=accept-new)
STATUS="$("\${SSH[@]}" "$USER@$HOST" 'cat /tmp/jarvis-qwen3-setup.status 2>/dev/null || echo NONE')"

if [ "$STATUS" = "FAILED" ]; then
  "\${SSH[@]}" "$USER@$HOST" 'tail -n 100 /tmp/jarvis-qwen3-setup.log'
  echo "Previous Qwen3 setup failed; inspect the log above before retrying."
  exit 3
fi

if [ "$STATUS" != "DONE" ] && [ "$STATUS" != "RUNNING" ]; then
  TMP_SCRIPT="$HOME/.jarvis-qwen3-setup.sh"
  curl -fsSL "$REMOTE_SCRIPT" -o "$TMP_SCRIPT"
  "\${SCP[@]}" "$TMP_SCRIPT" "$USER@$HOST:/tmp/jarvis-qwen3-setup.sh"
  "\${SSH[@]}" "$USER@$HOST" 'nohup bash /tmp/jarvis-qwen3-setup.sh >/tmp/jarvis-qwen3-setup.log 2>&1 </dev/null & echo $!'
fi

finished=0
for _ in $(seq 1 120); do
  STATUS="$("\${SSH[@]}" "$USER@$HOST" 'cat /tmp/jarvis-qwen3-setup.status 2>/dev/null || echo RUNNING')"
  if [ "$STATUS" = "DONE" ]; then
    finished=1
    break
  fi
  if [ "$STATUS" = "FAILED" ]; then
    "\${SSH[@]}" "$USER@$HOST" 'tail -n 100 /tmp/jarvis-qwen3-setup.log'
    exit 4
  fi
  sleep 5
done
if [ "$finished" -ne 1 ]; then
  echo "Qwen3 setup is still running on EC2. Check /tmp/jarvis-qwen3-setup.log."
  exit 5
fi

"${SSH[@]}" "$USER@$HOST" 'sudo systemctl start qwen3.service'

PID_FILE="$HOME/.qwen3-tunnel.pid"
if [ -f "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    kill "$OLD_PID" 2>/dev/null || true
    sleep 1
  fi
fi
nohup "\${SSH[@]}" -N -L 127.0.0.1:8080:127.0.0.1:8080 \
  -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
  "$USER@$HOST" >"$HOME/.qwen3-tunnel.log" 2>&1 </dev/null &
echo "$!" >"$PID_FILE"
sleep 3
curl -fsS http://127.0.0.1:8080/v1/models
echo
echo "QWEN3_READY"
