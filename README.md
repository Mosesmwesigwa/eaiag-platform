# EAIAG platform

EAIAG is a free, AI-assisted and editor-reviewed business publication. It connects African markets with each other and with the world. It gathers from registered sources, drafts short briefs with Claude, and publishes only what an editor approves. Editions go out every Tuesday and Friday at 07:00 East Africa Time.

This repository is the first working version. It covers the core cycle: collect, draft, review, publish.

## How it works

| Step | What happens | Command | Paid? |
|---|---|---|---|
| Register sources | Feeds listed in `sources.yaml`, each with a note of what its terms permit | `eaiag sources` | No |
| Collect | Reads each active feed (respecting robots.txt), removes duplicates, tags each item by sector, country and region, and ranks it | `eaiag collect` | No |
| Draft | Shortlists the best items and asks Claude for a brief that keeps reported fact, claim and analysis separate. Runs automated checks against the source text | `eaiag draft` | Yes, within the monthly cap |
| Review | Editors edit, label, approve, request changes or reject in the newsroom app. Land, carbon, allegations and investment promotions need specialist sign-off first | `eaiag editor` | No |
| Publish | Builds the Tuesday or Friday edition from approved briefs, re-checks deadlines, and writes the static site, RSS feed and an email version | `eaiag publish` | No |
| Correct | Editors publish a correction on a live brief; it shows on the brief and on the public standards page | newsroom app | No |

### Trust labels

EAIAG cannot ask most sources to confirm that their news is authentic. The checks confirm that a summary matches what was published, that links work and that deadlines are current. Every brief carries one of three labels:

- **Reported:** summarised from a published source, attributed and linked. EAIAG has not confirmed the facts with the author.
- **Registered contributor:** written by a contributor whose identity EAIAG has verified and who is responsible for its accuracy.
- **Company or sponsored:** supplied by a company or advertiser about its own business.

### Sectors

Business and finance, investment, transport and logistics, real estate, farming and agribusiness, land, carbon trade, technology and AI, minerals and mining, oil and gas, energy and power, tourism and virtual tourism, arts and virtual arts, environment and climate, manufacturing, health, education and skills, sports business, culture and heritage. Edit `eaiag/taxonomy.py` to change them.

### AI spending limit

Drafting uses `claude-opus-5-5` by default (set `EAIAG_MODEL` to change it). Before each call, the platform reserves the most the call could cost. Afterwards it records the real cost from the API's usage figures. At 75% of the monthly limit it logs an alert. At 90% it drafts only the highest-ranked items. At 100% it makes no more paid calls. Collection, review and publishing keep working without AI.

As a rough guide, one brief uses about 1,500 input and 500 output tokens, about US$0.02 at current Opus 5.5 prices. 16 briefs a week costs well under the US$10 monthly AI allowance. Check prices in `eaiag/budget.py` before going live.

## Set up

Requires Python 3.11 or later.

```sh
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"          # add ,postgres for PostgreSQL
cp .env.example .env              # then fill in the values
# sources.yaml holds the checked source list; see docs/sources.md
set -a; . ./.env; set +a

eaiag init
eaiag sources
eaiag collect
eaiag draft                       # needs ANTHROPIC_API_KEY, or `ant auth login` on the server
eaiag editor                      # open http://127.0.0.1:8000, sign in with any name and EAIAG_EDITOR_TOKEN
eaiag publish --kind tue          # --kind is only needed outside Tuesday and Friday
python -m http.server -d site     # preview the public site
```

Run the tests with `pytest`.

## Going live

- **Server:** one small Linux server running PostgreSQL, the newsroom app behind HTTPS (for example Caddy or nginx), and the cron jobs in `deploy/crontab.example`.
- **Public site:** upload the `site/` folder to a static host such as Cloudflare Pages after each `eaiag publish`.
- **Email:** each edition also produces `site/edition/<date>-email.html`. Paste it into your email service, or connect the service's API in a later step. Brevo's free tier sends 300 emails a day, so move to a paid plan before the list passes 300.
- **Sources:** register about 30 to 40 permitted feeds for the pilot. Keep `active: false` until you have checked a source's terms.
- **Secrets:** keep `.env` off GitHub. It is already in `.gitignore`.

## Not built yet

These features are in the prototype, but not in this version yet:

- Contributor accounts and company submissions
- WhatsApp alerts and digests
- Sending email directly from the platform
- Reader watchlists
- Languages other than English
- Country pages
- Events calendar
- Deal room
- Ask EAIAG
- Advertising, with tracked links and QR codes
- Paid plans

Build them after the core cycle has run on schedule for a few weeks.

## Legal

Take legal advice before launch on data protection (Uganda, Kenya and Rwanda each have a law), defamation, copyright and financial promotion rules. Publish a privacy notice, and collect consent before sending newsletters.
