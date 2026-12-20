#!/usr/bin/env bash
# EAIAG test server setup for an Oracle Cloud Always Free VM (Ubuntu 24.04, Ampere A1 or E2.1.Micro).
#
# Run it from a checkout of this repository:   sudo bash deploy/oracle/setup.sh
# Safe to run again: it updates the code and keeps the database, .env and passwords.
#
# What it does
#   - installs Python, ffmpeg, Caddy (free web server with automatic HTTPS) and the EAIAG app in /srv/eaiag
#   - creates a long random newsroom password (never printed in logs; see it with: sudo eaiag-admin login)
#   - serves three free https addresses on <ip>.sslip.io, a free name that points at the server's IP:
#       site      https://<ip>.sslip.io           public site, behind the newsroom password (test only)
#       newsroom  https://newsroom.<ip>.sslip.io  editor app, its own sign-in (any name + the password)
#       join      https://join.<ip>.sslip.io      sign-up and Ask pages, behind the newsroom password (test only)
#   - collects from sources every 3 hours (free, no AI). AI drafting, newsletter sending, Shorts posting
#     and every paid switch stay OFF. Nothing here costs money.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then echo "Please run with sudo: sudo bash $0" >&2; exit 1; fi

SRC="$(cd "$(dirname "$0")/../.." && pwd)"
BASE=/srv/eaiag
APP="$BASE/app"
ENVF="$BASE/.env"
export DEBIAN_FRONTEND=noninteractive

say() { printf '\n==> %s\n' "$*"; }

. /etc/os-release
if [ "${VERSION_ID%%.*}" -lt 24 ]; then echo "Please use the Ubuntu 24.04 image (found $PRETTY_NAME)." >&2; exit 1; fi

say "Installing system packages (a few minutes)"
apt-get update -q
apt-get install -y -q python3 python3-venv python3-pip git rsync ffmpeg caddy curl iptables-persistent >/dev/null

# Small free VMs (E2.1.Micro has 1 GB) need swap to install and render Shorts.
if [ ! -f /swapfile ] && [ "$(awk '/MemTotal/ {print $2}' /proc/meminfo)" -lt 4000000 ]; then
  say "Adding 2 GB swap for this small server"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

say "Opening web ports 80 and 443 in the server firewall"
for port in 80 443; do
  iptables -C INPUT -p tcp --dport "$port" -m conntrack --ctstate NEW -j ACCEPT 2>/dev/null \
    || iptables -I INPUT 1 -p tcp --dport "$port" -m conntrack --ctstate NEW -j ACCEPT
done
netfilter-persistent save >/dev/null 2>&1 || true

say "Creating the eaiag user and folders"
id eaiag >/dev/null 2>&1 || useradd --system --home "$BASE" --shell /usr/sbin/nologin eaiag
mkdir -p "$APP" "$BASE/data" "$BASE/site" "$BASE/logs" "$BASE/backups"
rsync -a --delete --exclude .git --exclude .venv --exclude '__pycache__' "$SRC/" "$APP/"
echo "$SRC" > "$BASE/source-checkout"

say "Installing the EAIAG app"
[ -d "$BASE/venv" ] || python3 -m venv "$BASE/venv"
"$BASE/venv/bin/pip" install -q --upgrade pip
"$BASE/venv/bin/pip" install -q "$APP[shorts]"

IP="${EAIAG_SERVER_IP:-$(curl -fsS --max-time 10 https://api.ipify.org || curl -fsS --max-time 10 https://ifconfig.me)}"
case "$IP" in *[!0-9.]*|"") echo "Could not find the server's public IP. Run again with EAIAG_SERVER_IP=x.x.x.x" >&2; exit 1;; esac
HOST="$IP.sslip.io"

rand() { python3 -c 'import secrets; print(secrets.token_urlsafe(24))'; }
setenv() {  # setenv NAME VALUE : add or replace one line in .env without printing it
  python3 - "$ENVF" "$1" "$2" <<'PY'
import sys, pathlib
path, name, value = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
lines = [l for l in lines if not l.startswith(name + "=")] + [f"{name}={value}"]
path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
}
getenv() { grep -m1 "^$1=" "$ENVF" 2>/dev/null | cut -d= -f2- || true; }

say "Writing settings (existing passwords and keys are kept)"
if [ ! -f "$ENVF" ]; then
  grep -v '^EAIAG_EDITOR_TOKEN=\|^EAIAG_PUBLIC_SECRET=\|^ANTHROPIC_API_KEY=\|^EAIAG_BREVO_API_KEY=' "$APP/.env.example" > "$ENVF"
fi
[ -n "$(getenv EAIAG_EDITOR_TOKEN)" ] || setenv EAIAG_EDITOR_TOKEN "$(rand)"
[ -n "$(getenv EAIAG_PUBLIC_SECRET)" ] || setenv EAIAG_PUBLIC_SECRET "$(rand)"
setenv EAIAG_DATABASE_URL "sqlite:///$BASE/data/eaiag.db"
setenv EAIAG_SOURCES_FILE "$APP/sources.yaml"
setenv EAIAG_SITE_DIR "$BASE/site"
setenv EAIAG_SITE_URL "https://$HOST"
setenv EAIAG_PUBLIC_URL "https://join.$HOST"
setenv EAIAG_SHORTS_DIR "$BASE/data/shorts"
setenv EAIAG_EMAIL_OUTBOX "$BASE/data/email-outbox"
setenv EAIAG_WHATSAPP_DIR "$BASE/data/whatsapp"
# Test server: every sending, posting and paid switch stays off.
for k in EAIAG_NEWSLETTER_SENDING EAIAG_SHORTS_POSTING EAIAG_ASK_AI EAIAG_TRANSLATE_AI EAIAG_PLANS_PUBLIC; do setenv "$k" off; done
chown -R eaiag:eaiag "$BASE"
chmod 600 "$ENVF"
chmod 755 "$BASE" "$BASE/site"

run_eaiag() { sudo -u eaiag bash -c "cd $BASE && set -a && . $ENVF && set +a && $BASE/venv/bin/eaiag $*"; }

say "Preparing the database and the site"
[ -f "$BASE/data/eaiag.db" ] && cp "$BASE/data/eaiag.db" "$BASE/backups/eaiag-$(date +%Y%m%d-%H%M%S).db"
run_eaiag init
run_eaiag upgrade
run_eaiag sources
run_eaiag build

say "Starting the newsroom and join services"
for svc in editor public; do
  port=8000; [ "$svc" = public ] && port=8081
  cat > "/etc/systemd/system/eaiag-$svc.service" <<UNIT
[Unit]
Description=EAIAG $svc app
After=network.target

[Service]
User=eaiag
WorkingDirectory=$BASE
EnvironmentFile=$ENVF
ExecStart=$BASE/venv/bin/eaiag $svc --host 127.0.0.1 --port $port
Restart=always

[Install]
WantedBy=multi-user.target
UNIT
done
systemctl daemon-reload
systemctl enable -q eaiag-editor eaiag-public
systemctl restart eaiag-editor eaiag-public

say "Setting up HTTPS with Caddy"
HASH="$(caddy hash-password --plaintext "$(getenv EAIAG_EDITOR_TOKEN)")"
cat > /etc/caddy/Caddyfile <<CADDY
# Written by deploy/oracle/setup.sh. Test server: the site and join pages need the newsroom password.
(test_lock) {
	basicauth {
		eaiag $HASH
	}
	header X-Robots-Tag "noindex, nofollow"
}

$HOST {
	import test_lock
	root * $BASE/site
	try_files {path} {path}.html {path}/index.html
	file_server
}

newsroom.$HOST {
	header X-Robots-Tag "noindex, nofollow"
	reverse_proxy 127.0.0.1:8000
}

join.$HOST {
	import test_lock
	reverse_proxy 127.0.0.1:8081
}
CADDY
systemctl enable -q caddy
systemctl restart caddy

say "Scheduling free collection every 3 hours (no AI, no sending)"
cat > /etc/cron.d/eaiag <<CRON
# EAIAG test server. Free jobs only. Server clock is UTC (EAT is UTC+3).
0 */3 * * * eaiag cd $BASE && set -a && . $ENVF && set +a && $BASE/venv/bin/eaiag collect >> $BASE/logs/eaiag.log 2>&1
# Daily database backup, one per weekday, so the last 7 days are kept.
30 1 * * * eaiag cp $BASE/data/eaiag.db $BASE/backups/eaiag-\$(date +\%a).db
CRON

install -m 755 "$APP/deploy/oracle/eaiag-admin" /usr/local/bin/eaiag-admin

say "Done"
cat <<DONE

  Site:      https://$HOST
  Newsroom:  https://newsroom.$HOST
  Join:      https://join.$HOST

  See the sign-in details:      sudo eaiag-admin login
  Add the Claude key privately: sudo eaiag-admin set-key ANTHROPIC_API_KEY
  Update to the latest code:    sudo eaiag-admin update

  HTTPS certificates can take a minute or two the first time.
DONE
