# Free test server on Oracle Cloud

A private test copy of EAIAG on an Oracle Cloud **Always Free** virtual machine, opened in a browser. Nothing here costs money, and nothing is public: the site and sign-up pages need the newsroom password.

The same setup runs on any Ubuntu 24.04 server, ARM64 or AMD64, so EAIAG is never tied to Oracle (see "Moving to another host").

## How it fits together

| Part | Where | Cost |
|---|---|---|
| Code, docs, history | GitHub | Free |
| Database (PostgreSQL), newsroom, join and Ask pages, collection, Shorts rendering | Oracle VM, in Docker Compose | Free (Always Free) |
| HTTPS | Caddy on the VM, free certificates | Free |
| Public pages at launch | Cloudflare (DNS, CDN, Pages for the static site) | Free plan |
| Off-server backups | Backblaze B2 (10 GB) or Google Drive (15 GB) | Free tiers |
| Finished videos | Video channels and Google Drive | Free |

Cloudflare comes in at launch, when the domain is ready. It isn't part of the test server, and nothing here changes DNS.

## Oracle rules to stay free

- The card is only checked, not charged. **Never press "Upgrade to Pay As You Go".** Free Tier accounts can't be billed. Upgraded ones can.
- Don't build on the US$300 trial credit. Use only shapes and services marked **Always Free eligible**.
- Always Free in 2026: Ampere A1 up to **2 OCPU and 12 GB memory in total**, two `VM.Standard.E2.1.Micro` (1 GB each), 200 GB of boot and block storage, 20 GB object storage.
- The home region is fixed at sign-up. The owner chose **Germany Central (Frankfurt)** (Dec 2026).
- Oracle may reclaim an Always Free VM that stays almost idle for 7 days. Collection every 3 hours keeps it lightly busy. Off-server backups mean a lost VM can be rebuilt.
- There is no uptime guarantee or support on Always Free. Fine for testing and the pilot. Plan paid hosting once EAIAG earns.

## Create the server

1. Console > Compute > Instances > Create instance.
2. Image: **Canonical Ubuntu 24.04**. Shape: Ampere `VM.Standard.A1.Flex`, **2 OCPU and 12 GB** (the whole free allowance). If it says "out of capacity", try another availability domain, try later, or use `VM.Standard.E2.1.Micro` (the script adds swap).
3. Boot volume: 100 GB (inside the 200 GB free).
4. Networking: keep the new public subnet and **Assign a public IPv4 address**.
5. SSH keys: **Generate a key pair for me** and download the private key.
6. After it starts, open its subnet's **Default Security List** and add two ingress rules: source `0.0.0.0/0`, TCP, destination ports `80` and `443`.

## Install EAIAG

Open **Cloud Shell** (the `>_` icon at the top of the Oracle console), upload the private key from the Cloud Shell menu, then:

```sh
chmod 600 ssh-key-*.key
ssh -i ssh-key-*.key ubuntu@SERVER_IP
```

On the server, make a read-only key so it can fetch the private repository:

```sh
ssh-keygen -t ed25519 -N "" -f ~/.ssh/eaiag_deploy -C eaiag-test-server && cat ~/.ssh/eaiag_deploy.pub
```

Add the line it shows (a public key, safe to share) on GitHub: repository > Settings > Deploy keys > Add deploy key, title "Oracle test server", **leave "Allow write access" off**. Then:

```sh
printf 'Host github.com\n  IdentityFile ~/.ssh/eaiag_deploy\n' >> ~/.ssh/config
ssh -o StrictHostKeyChecking=accept-new -T git@github.com || true
git clone -b claude/project-thread-1fpwmf git@github.com:Mosesmwesigwa/eaiag-platform.git
sudo bash eaiag-platform/deploy/oracle/setup.sh
```

The branch name changes as pull requests merge. After the stack is merged, clone `main` instead.

## Use it

| Command | What it does |
|---|---|
| `sudo eaiag-admin login` | Shows the three addresses and the password |
| `sudo eaiag-admin set-key ANTHROPIC_API_KEY` | Saves a key privately; the value never shows on screen |
| `sudo eaiag-admin run collect` | Runs any `eaiag` command now (`draft`, `build`, `budget`, `shorts render` ...) |
| `sudo eaiag-admin status` | Shows what is running and the latest collection log |
| `sudo eaiag-admin update` | Backs up, gets the latest code from GitHub and restarts, keeping data and passwords |
| `sudo eaiag-admin backup-setup` | Chooses free storage for the daily encrypted off-server copy |
| `sudo eaiag-admin backup-key` | Shows the passphrase that opens off-server copies. Keep it somewhere safe off the server |
| `sudo eaiag-admin restore [FILE]` | Puts a backup back (asks first, backs up the current database before) |
| `sudo eaiag-admin restore-test` | Loads the latest backup into a scratch database and counts rows |

Addresses use the free `sslip.io` name for the server's IP, with free automatic HTTPS from Caddy:

- Site: `https://SERVER_IP.sslip.io` (user name `eaiag`)
- Newsroom: `https://newsroom.SERVER_IP.sslip.io` (your name)
- Join and Ask: `https://join.SERVER_IP.sslip.io` (user name `eaiag`)

## What runs, and what stays off

- Docker Compose services: `db` (PostgreSQL 16), `editor` (newsroom), `public` (join and Ask), `worker` (collection every 3 hours, free) and `caddy` (HTTPS). Only Caddy is reachable from the internet.
- On: the site, newsroom and join pages behind the password, free collection, backups.
- Off: AI drafting on a schedule (run `sudo eaiag-admin run draft` by hand, inside the US$10 cap), newsletter sending, Shorts posting, AI answers, AI translations and the plans page. `setup.sh` forces these off on every run.
- Settings and keys are in `/srv/eaiag/.env`, readable only by root. Never in GitHub, never in chat.

## Backups and recovery

| What | When | Kept |
|---|---|---|
| Database dump on the server | Every 6 hours, and before every update or restore | 7 days |
| Encrypted bundle off the server: database, static site, settings, Caddy config | Daily at 04:30 EAT | 30 days |
| Restore test into a scratch database | 1st of each month | Result in `/srv/eaiag/logs/backup.log` |
| Code and deployment configuration | Every change | GitHub |

Targets: lose at most 6 hours of data while the server lives, at most 24 hours if the server is lost, and be back within about 4 hours on a new server.

## Moving to another host

Any Ubuntu 24.04 server (ARM64 or AMD64) works, from another free tier to a paid VPS:

1. Create the server, open ports 80 and 443, and run the install steps above.
2. On the new server, put the saved backup passphrase in place of the new one: `sudo nano /srv/eaiag/.env`, line `EAIAG_BACKUP_PASSPHRASE=`. Then copy the newest off-server bundle onto it and run `sudo eaiag-admin restore eaiag-YYYYMMDD.tar.gz.gpg`.
3. At launch, point the Cloudflare DNS names at the new IP.

Nothing uses Oracle-only services: standard Linux, Docker, PostgreSQL and files.

## Videos

Shorts are rendered on the server with Pillow and ffmpeg (seven a day, a few seconds each), which the free VM handles. If rendering ever needs more power, the same image can run `eaiag shorts render` on another machine pointed at the database. A job queue for that is a later step, not needed now.

## If something goes wrong

- **Out of capacity** for Ampere: try another availability domain or later, or use E2.1.Micro.
- **Page doesn't load:** check the two ingress rules for ports 80 and 443, then `sudo eaiag-admin status`.
- **Certificate warning:** wait two minutes after setup; Caddy fetches the certificate on the first visit.
- **VM stopped by Oracle:** start it again from the console. If it was deleted, rebuild with "Moving to another host".
