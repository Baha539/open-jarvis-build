#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail

REPO="${GH_REPO:-Baha539/open-jarvis-build}"
KEY_DIR="${HOME}/.config/jarvis-signing"
KEYSTORE="${KEY_DIR}/jarvis-release.jks"
ALIAS="jarvis-release"

command -v gh >/dev/null || { echo "ERROR: install GitHub CLI (gh) first"; exit 1; }
command -v keytool >/dev/null || { echo "ERROR: Java keytool not found"; exit 1; }
command -v base64 >/dev/null || { echo "ERROR: base64 not found"; exit 1; }
gh auth status >/dev/null || { echo "ERROR: GitHub CLI is not authenticated"; exit 1; }

mkdir -p "$KEY_DIR"
chmod 700 "$KEY_DIR"

if [[ -e "$KEYSTORE" ]]; then
  echo "ERROR: Keystore already exists: $KEYSTORE"
  echo "Refusing to overwrite it. Keep this file backed up; it is required for every future update."
  exit 1
fi

printf 'Create a permanent Jarvis signing key. Save the password in a password manager.\n'
read -r -s -p 'New keystore password (at least 6 characters): ' STORE_PASS
printf '\n'
if [[ ${#STORE_PASS} -lt 6 ]]; then
  echo "ERROR: password must contain at least 6 characters"
  exit 1
fi
read -r -s -p 'Confirm password: ' CONFIRM
printf '\n'
if [[ "$STORE_PASS" != "$CONFIRM" ]]; then
  echo "ERROR: passwords do not match"
  exit 1
fi

trap 'unset STORE_PASS CONFIRM' EXIT
keytool -genkeypair -noprompt \
  -keystore "$KEYSTORE" -storetype JKS \
  -storepass "$STORE_PASS" -keypass "$STORE_PASS" \
  -alias "$ALIAS" -keyalg RSA -keysize 3072 -validity 10000 \
  -dname "CN=Jarvis Android Release, OU=Mobile, O=Jarvis"

chmod 600 "$KEYSTORE"
echo "Uploading permanent Android signing secrets to $REPO ..."
base64 "$KEYSTORE" | tr -d '\n' | gh secret set JARVIS_KEYSTORE_BASE64 --repo "$REPO"
printf '%s' "$STORE_PASS" | gh secret set JARVIS_KEYSTORE_PASSWORD --repo "$REPO"
printf '%s' "$ALIAS" | gh secret set JARVIS_KEY_ALIAS --repo "$REPO"
printf '%s' "$STORE_PASS" | gh secret set JARVIS_KEY_PASSWORD --repo "$REPO"

echo
echo "JARVIS_SIGNING_SECRETS_CONFIGURED"
echo "Keystore backup: $KEYSTORE"
echo "IMPORTANT: copy this keystore to a second secure backup. Never delete it or generate another one."
echo "The repository will only receive encrypted GitHub Actions secrets; the keystore is not committed."
