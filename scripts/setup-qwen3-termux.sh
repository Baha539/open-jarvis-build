#!/usr/bin/env bash
set -euo pipefail

HOST="${QWEN3_EC2_HOST:-63.180.210.173}"
USER="${QWEN3_EC2_USER:-ec2-user}"
KEY="${QWEN3_EC2_KEY:-$HOME/Bot-Key.pem}"

if ! command -v ssh >/dev/null 2>&1; then pkg install -y openssh; fi
if ! command -v curl >/dev/null 2>&1; then pkg install -y curl; fi
if [ ! -f "$KEY" ]; then
  echo "SSH key not found: $KEY"
  exit 2
fi
chmod 600 "$KEY"

SSH=(ssh -i "$KEY" -o BatchMode=yes -o StrictHostKeyChecking=accept-new)
REMOTE_ACTIVE="$("${SSH[@]}" "$USER@$HOST" 'systemctl is-active litellm-proxy')"
if [ "$REMOTE_ACTIVE" != "active" ]; then
  echo "EC2 LiteLLM service is not active."
  exit 3
fi
REMOTE_HTTP="$("${SSH[@]}" "$USER@$HOST" 'curl -sS -o /dev/null -w "%{http_code}" http://127.0.0.1:4040/health')"
case "$REMOTE_HTTP" in
  200|401) ;;
  *) echo "EC2 proxy health check failed: HTTP $REMOTE_HTTP"; exit 4 ;;
esac

PID_FILE="$HOME/.qwen3-tunnel.pid"
if [ -f "$PID_FILE" ]; then
  OLD_PID="$(cat "$PID_FILE" 2>/dev/null || true)"
  if [ -n "$OLD_PID" ] && kill -0 "$OLD_PID" 2>/dev/null; then
    OLD_ARGS="$(ps -p "$OLD_PID" -o args= 2>/dev/null || true)"
    case "$OLD_ARGS" in
      *"127.0.0.1:8080:"*) kill "$OLD_PID" 2>/dev/null || true; sleep 1 ;;
    esac
  fi
fi

nohup "${SSH[@]}" -N -L 127.0.0.1:8080:127.0.0.1:4040 \
  -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
  "$USER@$HOST" >"$HOME/.qwen3-tunnel.log" 2>&1 </dev/null &
echo "$!" >"$PID_FILE"

ready=0
for _ in $(seq 1 15); do
  HTTP="$(curl -sS -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/health 2>/dev/null || true)"
  case "$HTTP" in
    200|401) ready=1; break ;;
  esac
  sleep 1
done
if [ "$ready" -ne 1 ]; then
  echo "SSH tunnel to EC2 LiteLLM port 4040 did not become ready."
  tail -n 30 "$HOME/.qwen3-tunnel.log" 2>/dev/null || true
  exit 5
fi

echo "QWEN3_READY"
echo "QWEN3_ENDPOINT=http://127.0.0.1:8080/v1"
echo "QWEN3_MODEL=qwen3"
