#!/usr/bin/env bash
# Creates server/.env from .env.example with fresh random secrets.
# usage: scripts/init-env.sh DOMAIN PUBLIC_IP PROXY_NETWORK
set -euo pipefail
cd "$(dirname "$0")/.."

if [ -f .env ]; then
  echo ".env already exists, not overwriting it." >&2
  exit 1
fi

DOMAIN="${1:?usage: scripts/init-env.sh DOMAIN PUBLIC_IP PROXY_NETWORK}"
PUBLIC_IP="${2:?usage: scripts/init-env.sh DOMAIN PUBLIC_IP PROXY_NETWORK}"
PROXY_NETWORK="${3:?usage: scripts/init-env.sh DOMAIN PUBLIC_IP PROXY_NETWORK}"

cp .env.example .env
set_kv() { sed -i "s|^$1=.*|$1=$2|" .env; }

set_kv DOMAIN "$DOMAIN"
set_kv PUBLIC_IP "$PUBLIC_IP"
set_kv PROXY_NETWORK "$PROXY_NETWORK"
set_kv LIVEKIT_API_KEY "API$(openssl rand -hex 6)"
set_kv LIVEKIT_API_SECRET "$(openssl rand -hex 32)"
set_kv MUMBLE_SUPERUSER_PASSWORD "$(openssl rand -hex 16)"
set_kv MUMBLE_ICE_SECRET "$(openssl rand -hex 24)"
chmod 600 .env

echo "Wrote $(pwd)/.env"
grep -E '^(DOMAIN|PUBLIC_IP|PROXY_NETWORK|MURMUR_DATA_DIR|MUMBLE_SUPERUSER_PASSWORD)=' .env
echo "(SuperUser password above: save it somewhere safe.)"
