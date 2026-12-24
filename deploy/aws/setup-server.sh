#!/usr/bin/env bash
# Install or update CareerPilot on an Ubuntu 24.04 server that already runs Caddy.
#   sudo bash setup-server.sh CODE.tgz APP_HOST DEMO_HOST
# Safe to repeat. Account data and the master key are never replaced.
set -euo pipefail
CODE="${1:?code archive}"; APP_HOST="${2:?app host}"; DEMO_HOST="${3:?demo host}"
APP=/opt/careerpilot DATA=/var/lib/careerpilot KEYS=/etc/careerpilot BACKUPS=/var/backups/careerpilot

id careerpilot >/dev/null 2>&1 || useradd --system --home "$DATA" --shell /usr/sbin/nologin careerpilot
id careerpilot-demo >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin careerpilot-demo
install -d -m 755 "$APP"
install -d -m 700 -o careerpilot -g careerpilot "$DATA" "$KEYS" "$BACKUPS"

# Dependencies are prepared before the running code is touched.
rm -rf "$APP/code.new"; install -d -m 755 "$APP/code.new"
tar -xzf "$CODE" -C "$APP/code.new" --no-same-owner
chmod -R a+rX "$APP/code.new"
[ -d "$APP/venv" ] || python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q -r "$APP/code.new/requirements-cloud.txt"
rm -rf "$APP/code.old"
[ ! -d "$APP/code" ] || mv "$APP/code" "$APP/code.old"
mv "$APP/code.new" "$APP/code"

ADMIN="$APP/venv/bin/python scripts/accounts_admin.py --root $DATA/accounts --key $KEYS/master.key"
[ -f "$KEYS/master.key" ] || (cd "$APP/code" && sudo -u careerpilot env PYTHONDONTWRITEBYTECODE=1 $ADMIN init)

# 169.254.169.254 is the cloud metadata address; the application never needs it.
COMMON="WorkingDirectory=$APP/code
Environment=PYTHONUTF8=1 PYTHONDONTWRITEBYTECODE=1
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
PrivateDevices=true
ProtectSystem=strict
ProtectHome=true
ProtectKernelTunables=true
ProtectControlGroups=true
RestrictSUIDSGID=true
CapabilityBoundingSet=
IPAddressDeny=169.254.169.254"

cat > /etc/systemd/system/careerpilot.service <<UNIT
[Unit]
Description=CareerPilot invited accounts
After=network-online.target
Wants=network-online.target

[Service]
User=careerpilot
ExecStart=$ADMIN run --port 8003 --origin https://$APP_HOST
Restart=always
RestartSec=5
MemoryMax=400M
CPUQuota=80%
ReadWritePaths=$DATA
$COMMON

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/careerpilot-demo.service <<UNIT
[Unit]
Description=CareerPilot public demo with temporary data
After=network-online.target
Wants=network-online.target

[Service]
User=careerpilot-demo
Environment=PORT=8004 BIND_HOST=127.0.0.1 CAREERPILOT_PUBLIC_ORIGIN=https://$DEMO_HOST
ExecStart=$APP/venv/bin/python scripts/demo_server.py
Restart=always
RestartSec=5
MemoryMax=300M
CPUQuota=50%
InaccessiblePaths=$DATA $KEYS $BACKUPS
$COMMON

[Install]
WantedBy=multi-user.target
UNIT

cat > /etc/systemd/system/careerpilot-backup.service <<UNIT
[Unit]
Description=Encrypted CareerPilot backup

[Service]
Type=oneshot
User=careerpilot
ExecStart=$ADMIN backup $BACKUPS --keep 14
ReadWritePaths=$DATA $BACKUPS
$COMMON
UNIT

cat > /etc/systemd/system/careerpilot-backup.timer <<UNIT
[Unit]
Description=Daily CareerPilot backup

[Timer]
OnCalendar=*-*-* 21:30:00 UTC
Persistent=true

[Install]
WantedBy=timers.target
UNIT

systemctl daemon-reload
systemctl enable -q careerpilot careerpilot-demo careerpilot-backup.timer
systemctl restart careerpilot careerpilot-demo
systemctl start careerpilot-backup.timer
for target in "8003 $APP_HOST" "8004 $DEMO_HOST"; do
  set -- $target
  for i in $(seq 1 30); do curl -sf -o /dev/null -H "Host: $2" "http://127.0.0.1:$1/api/health" && continue 2; sleep 1; done
  journalctl -u careerpilot -u careerpilot-demo -n 30 --no-pager
  echo "Port $1 did not become healthy. Previous code is in $APP/code.old" >&2
  exit 1
done

# The other sites on this Caddy stay as they are: one import line, validated before a graceful reload.
install -d -m 755 /etc/caddy/sites
cat > /etc/caddy/sites/careerpilot.caddy <<CADDY
$APP_HOST {
	encode gzip
	reverse_proxy 127.0.0.1:8003
}
$DEMO_HOST {
	encode gzip
	reverse_proxy 127.0.0.1:8004
}
CADDY
if ! grep -qF 'import /etc/caddy/sites/*.caddy' /etc/caddy/Caddyfile; then
  cp -p /etc/caddy/Caddyfile /etc/caddy/Caddyfile.before-careerpilot
  printf '\nimport /etc/caddy/sites/*.caddy\n' >> /etc/caddy/Caddyfile
fi
if ! caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/tmp/caddy-check 2>&1; then
  cat /tmp/caddy-check >&2
  rm /etc/caddy/sites/careerpilot.caddy
  exit 1
fi
systemctl reload caddy
echo "CareerPilot is running."
