#!/usr/bin/env bash
# EAIAG test server setup. Made for an Oracle Cloud Always Free VM, and works on any Ubuntu 24.04 server,
# ARM64 (Ampere) or AMD64. It is the same steps if you ever move to another provider.
#
# Run it from a checkout of this repository:   sudo bash deploy/oracle/setup.sh
# Safe to run again: it updates the code and keeps the database, settings and passwords.
#
# What it does
#   - installs Docker and runs EAIAG with Docker Compose: PostgreSQL, the newsroom, the join pages,
#     a free background worker and Caddy (free web server with automatic HTTPS)
#   - creates a long random newsroom password (see it with: sudo eaiag-admin login)
#   - serves three https addresses on <ip>.sslip.io, a free name that points at the server's IP:
#       site      https://<ip>.sslip.io           public site, behind the newsroom password (test only)
#       newsroom  https://newsroom.<ip>.sslip.io  editor app, its own sign-in (any name + the password)
#       join      https://join.<ip>.sslip.io      sign-up and Ask pages, behind the newsroom password (test only)
#   - backs up the database every 6 hours, and once a day sends an encrypted copy off the server
#     (after `sudo eaiag-admin backup-setup`). A restore test runs every month.
#   - collection every 3 hours (free, no AI). AI drafting, newsletter sending, Shorts posting
#     and every paid switch stay OFF. Nothing here costs money.
set -euo pipefail

if [ "$(id -u)" -ne 0 ]; then echo "Please run with sudo: sudo bash $0" >&2; exit 1; fi
. /etc/os-release
if [ "${VERSION_ID%%.*}" -lt 24 ]; then echo "Please use the Ubuntu 24.04 image (found $PRETTY_NAME)." >&2; exit 1; fi

SRC="$(cd "$(dirname "$0")/../.." && pwd)"
BASE=/srv/eaiag
ENVF="$BASE/.env"
export DEBIAN_FRONTEND=noninteractive
say() { printf '\n==> %s\n' "$*"; }

say "Installing Docker and tools (a few minutes)"
apt-get update -q
apt-get install -y -q docker.io docker-compose-v2 git rsync curl gnupg rclone iptables-persistent >/dev/null
systemctl enable -q --now docker

# Small free VMs (E2.1.Micro has 1 GB) need swap.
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

say "Copying the code to $BASE"
mkdir -p "$BASE/app" "$BASE/backups" "$BASE/logs"
rsync -a --delete --exclude .git --exclude .venv --exclude '__pycache__' "$SRC/" "$BASE/app/"
echo "$SRC" > "$BASE/source-checkout"
cp "$BASE/app/deploy/docker/compose.yaml" "$BASE/compose.yaml"

IP="${EAIAG_SERVER_IP:-$(curl -fsS --max-time 10 https://api.ipify.org || curl -fsS --max-time 10 https://ifconfig.me)}"
case "$IP" in *[!0-9.]*|"") echo "Could not find the server's public IP. Run again with EAIAG_SERVER_IP=x.x.x.x" >&2; exit 1;; esac
HOST="${EAIAG_HOST:-$IP.sslip.io}"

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
  grep -v '^EAIAG_DATABASE_URL=\|^EAIAG_EDITOR_TOKEN=\|^EAIAG_PUBLIC_SECRET=\|^ANTHROPIC_API_KEY=\|^EAIAG_BREVO_API_KEY=\|^EAIAG_SOURCES_FILE=\|^EAIAG_SITE_DIR=\|^EAIAG_SHORTS_DIR=\|^EAIAG_EMAIL_OUTBOX=' \
    "$BASE/app/.env.example" > "$ENVF"
fi
for k in EAIAG_EDITOR_TOKEN EAIAG_PUBLIC_SECRET POSTGRES_PASSWORD EAIAG_BACKUP_PASSPHRASE; do
  [ -n "$(getenv "$k")" ] || setenv "$k" "$(rand)"
done
setenv EAIAG_SITE_URL "https://$HOST"
setenv EAIAG_PUBLIC_URL "https://join.$HOST"
# Test server: every sending, posting and paid switch stays off.
for k in EAIAG_NEWSLETTER_SENDING EAIAG_SHORTS_POSTING EAIAG_ASK_AI EAIAG_TRANSLATE_AI EAIAG_PLANS_PUBLIC; do setenv "$k" off; done
chmod 600 "$ENVF"

say "Setting up HTTPS (Caddy)"
HASH="$(docker run --rm caddy:2 caddy hash-password --plaintext "$(getenv EAIAG_EDITOR_TOKEN)")"
cat > "$BASE/Caddyfile" <<CADDY
# Written by deploy/oracle/setup.sh. Test server: the site and join pages need the newsroom password.
(test_lock) {
	basicauth {
		eaiag $HASH
	}
	header X-Robots-Tag "noindex, nofollow"
}

$HOST {
	import test_lock
	root * /srv/eaiag/site
	try_files {path} {path}.html {path}/index.html
	file_server
}

newsroom.$HOST {
	header X-Robots-Tag "noindex, nofollow"
	reverse_proxy editor:8000
}

join.$HOST {
	import test_lock
	reverse_proxy public:8081
}
CADDY

say "Backing up the database before any change"
cd "$BASE"
if docker compose ps --status running db 2>/dev/null | grep -q db; then
  bash "$BASE/app/deploy/oracle/eaiag-admin" backup || true
fi

say "Building and starting EAIAG (the first build takes a few minutes)"
docker compose build -q
docker compose up -d --remove-orphans
docker compose exec -T worker eaiag upgrade >/dev/null 2>&1 || true

say "Scheduling backups"
cat > /etc/cron.d/eaiag <<CRON
# EAIAG server. Free jobs only. Server clock is UTC (EAT is UTC+3).
# Database backup every 6 hours, kept 7 days on the server.
0 */6 * * * root /usr/local/bin/eaiag-admin backup >> $BASE/logs/backup.log 2>&1
# Encrypted copy off the server once a day (needs: sudo eaiag-admin backup-setup).
30 1 * * * root /usr/local/bin/eaiag-admin backup-offsite >> $BASE/logs/backup.log 2>&1
# Restore test on the 1st of each month: loads the latest backup into a scratch database and counts rows.
0 2 1 * * root /usr/local/bin/eaiag-admin restore-test >> $BASE/logs/backup.log 2>&1
CRON
install -m 755 "$BASE/app/deploy/oracle/eaiag-admin" /usr/local/bin/eaiag-admin

say "Done"
cat <<DONE

  Site:      https://$HOST
  Newsroom:  https://newsroom.$HOST
  Join:      https://join.$HOST

  See the sign-in details:           sudo eaiag-admin login
  Add the Claude key privately:      sudo eaiag-admin set-key ANTHROPIC_API_KEY
  Send backups off the server:       sudo eaiag-admin backup-setup
  Update to the latest code:         sudo eaiag-admin update

  HTTPS certificates can take a minute or two the first time.
DONE
