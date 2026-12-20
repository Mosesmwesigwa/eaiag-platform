# Free test server on Oracle Cloud

A private test copy of EAIAG on an Oracle Cloud **Always Free** virtual machine, opened in a browser. Nothing here costs money, and nothing is public: the site and sign-up pages need the newsroom password.

## What you need

- An Oracle Cloud Free Tier account. The card is only checked, not charged.
- **Never press "Upgrade to Pay As You Go".** Free Tier accounts can't be billed. Upgraded ones can.
- Only use shapes marked **Always Free eligible**: `VM.Standard.A1.Flex` (Ampere, up to 4 OCPU and 24 GB in total) or `VM.Standard.E2.1.Micro`.
- Image: **Canonical Ubuntu 24.04**.

## Create the server

1. Console > Compute > Instances > Create instance.
2. Image: Ubuntu 24.04. Shape: Ampere `VM.Standard.A1.Flex`, 2 OCPU and 12 GB (or E2.1.Micro if Ampere says "out of capacity").
3. Networking: keep the new public subnet and **Assign a public IPv4 address**.
4. SSH keys: **Generate a key pair for me** and download the private key.
5. After it starts, open its subnet's **Default Security List** and add two ingress rules: source `0.0.0.0/0`, TCP, destination ports `80` and `443`.

## Install EAIAG

Open **Cloud Shell** (the `>_` icon at the top of the Oracle console), upload the private key with the Cloud Shell menu, then:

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
| `sudo eaiag-admin update` | Gets the latest code from GitHub and restarts, keeping data and passwords |
| `sudo eaiag-admin status` | Checks that everything runs |

Addresses use the free `sslip.io` name for the server's IP, with free automatic HTTPS from Caddy:

- Site: `https://SERVER_IP.sslip.io` (user name `eaiag`)
- Newsroom: `https://newsroom.SERVER_IP.sslip.io` (your name)
- Join and Ask: `https://join.SERVER_IP.sslip.io` (user name `eaiag`)

## What runs, and what stays off

- On: the newsroom, the join pages, the site, free collection every 3 hours and a daily database backup (last 7 days).
- Off: AI drafting on a schedule (run `eaiag-admin run draft` by hand, inside the US$10 cap), newsletter sending, Shorts posting, AI answers, AI translations and the plans page.
- The database is SQLite in `/srv/eaiag/data`. Settings and keys are in `/srv/eaiag/.env`, readable only by the app.

## If something goes wrong

- **Out of capacity** for Ampere: try again later, choose another availability domain, or use E2.1.Micro (the script adds swap).
- **Page doesn't load:** check the two ingress rules for ports 80 and 443, then `sudo eaiag-admin status`.
- **Certificate warning:** wait two minutes after setup; Caddy fetches the certificate on the first visit.
- Oracle may stop an Always Free VM that stays almost idle for 7 days. Collection every 3 hours keeps it lightly busy; if it stops, start it again from the console.
