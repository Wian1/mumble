# Deploying to a VPS

Topology: one small Linux VPS running a single PocketBase binary. PocketBase serves the API, the
admin UI (`/_/`), and the static PWA build from `pb_public`, and gets its own Let's Encrypt
certificate. No reverse proxy is needed. See `docs/decisions/0002-hosting-vps.md`.

## One-time VPS setup

Any 1 vCPU / 1 GB Debian or Ubuntu VPS is plenty. Point a DNS A/AAAA record at it first.

```bash
# on the VPS, as root
useradd --system --home /opt/mumble --shell /usr/sbin/nologin mumble
mkdir -p /opt/mumble/{pb_data,pb_public,pb_migrations,pb_hooks}

# fetch the pinned PocketBase binary (verifies the checksum)
cd /opt/mumble && curl -fsSLO https://raw.githubusercontent.com/<you>/<repo>/main/server/pocketbase/fetch.sh
# ...or scp server/pocketbase/fetch.sh over, then:
bash fetch.sh linux_amd64 && rm fetch.sh
chown -R mumble:mumble /opt/mumble

# systemd unit: edit the domain in ExecStart first
cp mumble.service /etc/systemd/system/mumble.service
systemctl daemon-reload && systemctl enable --now mumble

# firewall: 80 is needed for the ACME HTTP challenge and redirects
ufw allow 22,80,443/tcp && ufw enable

# create the first superuser
sudo -u mumble /opt/mumble/pocketbase superuser upsert you@example.com 'a-long-password' --dir=/opt/mumble/pb_data
```

Give the deploy user passwordless `sudo systemctl restart mumble` (and write access to
`/opt/mumble/pb_public`, `pb_migrations`, `pb_hooks`).

## Each deploy

```bash
DEPLOY_HOST=deploy@your-vps ./deploy/deploy.sh
```

## Backups

`pb_data/` holds everything (SQLite + uploaded audio). Back it up with PocketBase's built-in
backups (admin UI, Settings → Backups, can push to S3-compatible storage) or a nightly `rsync`.

## Run the same setup locally

```bash
./server/pocketbase/fetch.sh          # detects your OS
npm run build
cp -r apps/web/build/. server/pocketbase/pb_public/
cd server/pocketbase && ./pocketbase serve --http=127.0.0.1:8090
```

Open <http://127.0.0.1:8090>. Service workers are allowed on `localhost`/`127.0.0.1`, so the PWA
is installable locally too.
