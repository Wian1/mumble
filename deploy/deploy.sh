#!/usr/bin/env bash
# Build the PWA locally and ship it to the VPS. PocketBase serves the static
# build from pb_public and terminates HTTPS itself (Let's Encrypt autocert).
#
# Usage: DEPLOY_HOST=user@host ./deploy/deploy.sh
# First-time VPS setup: see deploy/README.md.
set -euo pipefail

: "${DEPLOY_HOST:?set DEPLOY_HOST=user@host}"
REMOTE_DIR="${REMOTE_DIR:-/opt/mumble}"

cd "$(dirname "$0")/.."

npm ci
npm test
npm run build

rsync -az --delete apps/web/build/ "$DEPLOY_HOST:$REMOTE_DIR/pb_public/"
rsync -az --delete server/pocketbase/pb_migrations/ "$DEPLOY_HOST:$REMOTE_DIR/pb_migrations/"
rsync -az --delete server/pocketbase/pb_hooks/ "$DEPLOY_HOST:$REMOTE_DIR/pb_hooks/"

ssh "$DEPLOY_HOST" "sudo systemctl restart mumble"
echo "Deployed to $DEPLOY_HOST:$REMOTE_DIR"
