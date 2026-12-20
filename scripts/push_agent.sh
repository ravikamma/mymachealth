#!/bin/zsh
set -euo pipefail

TOKEN_FILE="$HOME/.mymachealth_token"
if [[ ! -f "$TOKEN_FILE" ]]; then
  echo "Missing $TOKEN_FILE" >&2
  exit 1
fi

export MYMACHEALTH_PUSH_TOKEN="$(< "$TOKEN_FILE")"
export PYTHONPATH="/Users/ravikamma/.gemini/antigravity/scratch/mymachealth/src"
if [[ -z "${SSL_CERT_FILE:-}" && -f /etc/ssl/cert.pem ]]; then
  export SSL_CERT_FILE="/etc/ssl/cert.pem"
fi

exec /usr/local/bin/python3 -m mymachealth \
  --push-url "https://mymachealth.ravikumar1983.workers.dev"
