#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077

SECRETS="$HOME/.config/open-jarvis-signing/github-actions-secrets.txt"
[[ -s "$SECRETS" ]] || { echo "Signing secrets file not found: $SECRETS"; exit 1; }
command -v gh >/dev/null 2>&1 || { echo "Install GitHub CLI first: pkg install gh"; exit 1; }
gh auth status >/dev/null 2>&1 || { echo "Authenticate first: gh auth login"; exit 1; }

count=0
while IFS='=' read -r name value; do
  [[ -n "$name" && -n "$value" ]] || { echo "Invalid secret entry"; exit 1; }
  case "$name" in
    JARVIS_KEYSTORE_BASE64|JARVIS_KEYSTORE_PASSWORD|JARVIS_KEY_ALIAS|JARVIS_KEY_PASSWORD) ;;
    *) echo "Unexpected secret name; refusing upload"; exit 1 ;;
  esac
  printf '%s' "$value" | gh secret set "$name" --repo Baha539/open-jarvis-build
  count=$((count + 1))
done < "$SECRETS"

[[ "$count" -eq 4 ]] || { echo "Expected exactly four secrets, uploaded $count"; exit 1; }
rm -f "$SECRETS"
echo "ALL_FOUR_GITHUB_ACTION_SECRETS_SET"
echo "Local secret-values file deleted. Keep the .p12 signing key backed up securely."
