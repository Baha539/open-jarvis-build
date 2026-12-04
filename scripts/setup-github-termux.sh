#!/usr/bin/env bash
set -euo pipefail

if ! command -v pkg >/dev/null 2>&1; then
  echo "This setup script must run inside native Termux."
  exit 2
fi

pkg install -y git gh curl

if gh auth status --hostname github.com >/dev/null 2>&1; then
  chmod 600 "$HOME/.config/gh/hosts.yml" 2>/dev/null || true
  echo "GITHUB_READY"
  gh auth status --hostname github.com
else
  echo "GITHUB_AUTH_REQUIRED"
  echo "Open an interactive Termux session and run:"
  echo "gh auth login --hostname github.com --git-protocol https --web"
  echo "Complete browser device authorization, then run: gh auth status"
fi
