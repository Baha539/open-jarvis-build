#!/usr/bin/env bash
set -euo pipefail

STATUS_FILE=/tmp/jarvis-qwen3-setup.status
MODEL_DIR=/opt/qwen3
LLAMA_DIR=/opt/llama.cpp
MODEL_FILE="$MODEL_DIR/Qwen3-0.6B-Q4_K_M.gguf"
MODEL_URL="https://huggingface.co/tensorblock/Qwen_Qwen3-0.6B-GGUF/resolve/main/Qwen3-0.6B-Q4_K_M.gguf"

printf 'RUNNING\n' | sudo tee "$STATUS_FILE" >/dev/null
trap 'printf "FAILED\n" | sudo tee "$STATUS_FILE" >/dev/null' ERR

sudo dnf install -y git cmake gcc-c++ make curl
sudo mkdir -p "$MODEL_DIR" "$LLAMA_DIR"
if [ ! -d "$LLAMA_DIR/.git" ]; then
  sudo git clone --depth 1 https://github.com/ggml-org/llama.cpp.git "$LLAMA_DIR"
fi
sudo chown -R ec2-user:ec2-user "$LLAMA_DIR" "$MODEL_DIR"

if [ ! -x "$LLAMA_DIR/build/bin/llama-server" ]; then
  cmake -S "$LLAMA_DIR" -B "$LLAMA_DIR/build" \
    -DCMAKE_BUILD_TYPE=Release \
    -DGGML_NATIVE=ON \
    -DLLAMA_BUILD_SERVER=ON \
    -DLLAMA_BUILD_TESTS=OFF \
    -DLLAMA_BUILD_EXAMPLES=OFF
  cmake --build "$LLAMA_DIR/build" --target llama-server -j1
fi

if [ ! -s "$MODEL_FILE" ]; then
  curl -fL --retry 4 --retry-delay 3 "$MODEL_URL" -o "$MODEL_FILE.part"
  mv "$MODEL_FILE.part" "$MODEL_FILE"
fi

sudo tee /etc/systemd/system/qwen3.service >/dev/null <<'UNIT'
[Unit]
Description=Qwen3 0.6B local OpenAI-compatible API
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=ec2-user
WorkingDirectory=/opt/llama.cpp
ExecStart=/opt/llama.cpp/build/bin/llama-server -m /opt/qwen3/Qwen3-0.6B-Q4_K_M.gguf --host 127.0.0.1 --port 8080 --ctx-size 2048 --threads 2 --threads-batch 2 --alias Qwen3-0.6B
Restart=on-failure
RestartSec=5
LimitNOFILE=65535

[Install]
WantedBy=multi-user.target
UNIT

sudo systemctl daemon-reload
sudo systemctl enable qwen3.service
sudo systemctl restart qwen3.service

ready=0
for _ in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:8080/v1/models >/tmp/qwen3-models.json; then
    ready=1
    break
  fi
  sleep 3
done
if [ "$ready" -ne 1 ]; then
  sudo journalctl -u qwen3.service -n 80 --no-pager
  exit 1
fi

printf 'DONE\n' | sudo tee "$STATUS_FILE" >/dev/null
echo "QWEN3_SETUP_DONE"
cat /tmp/qwen3-models.json
