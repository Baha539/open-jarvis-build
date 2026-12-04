#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077

if ! command -v openssl >/dev/null 2>&1; then
  command -v pkg >/dev/null 2>&1 || { echo "Termux pkg is unavailable"; exit 1; }
  pkg install -y openssl-tool
fi
command -v openssl >/dev/null 2>&1 || { echo "OpenSSL installation failed"; exit 1; }

DIR="$HOME/.config/open-jarvis-signing"
mkdir -p "$DIR"
KEY="$DIR/jarvis-release.p12"
TMP_KEY="$DIR/private-key.pem"
TMP_CERT="$DIR/release-cert.pem"
SECRETS="$DIR/github-actions-secrets.txt"

if [[ -e "$KEY" ]]; then
  echo "Signing key already exists: $KEY"
  echo "Refusing to overwrite it. Back it up before rotating."
  exit 1
fi

read -rsp "Permanent signing password (12+ chars): " PASS1
echo
read -rsp "Repeat password: " PASS2
echo
[[ "${#PASS1}" -ge 12 ]] || { echo "Password too short"; exit 1; }
[[ "$PASS1" == "$PASS2" ]] || { echo "Passwords do not match"; exit 1; }

cleanup() {
  unset PASS1 PASS2
  rm -f "$TMP_KEY" "$TMP_CERT"
}
trap cleanup EXIT

openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out "$TMP_KEY"
openssl req -new -x509 -key "$TMP_KEY" -out "$TMP_CERT" -days 36500 \
  -subj "/CN=Open Jarvis Permanent Release/"
KEY_PASS="$PASS1" openssl pkcs12 -export -inkey "$TMP_KEY" -in "$TMP_CERT" \
  -out "$KEY" -name jarvis-release -passout env:KEY_PASS
chmod 600 "$KEY"
KEY_PASS="$PASS1" openssl pkcs12 -in "$KEY" -noout -passin env:KEY_PASS >/dev/null

B64="$(base64 < "$KEY" | tr -d '\n')"
{
  printf 'JARVIS_KEYSTORE_BASE64=%s\n' "$B64"
  printf 'JARVIS_KEYSTORE_PASSWORD=%s\n' "$PASS1"
  printf 'JARVIS_KEY_ALIAS=jarvis-release\n'
  printf 'JARVIS_KEY_PASSWORD=%s\n' "$PASS1"
} > "$SECRETS"
chmod 600 "$SECRETS"
unset B64

echo
echo "PERMANENT_SIGNING_KEY_CREATED"
echo "Key file: $KEY"
echo "Secret values saved locally (permissions 600): $SECRETS"
echo "Do NOT upload this file to GitHub, commit it, or send it in chat."
echo "Open the file locally and add each NAME=VALUE as a GitHub Actions repository secret."
echo "After confirming all four secrets are saved in GitHub, securely delete $SECRETS."
