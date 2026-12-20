# Newsletter

Readers sign up with their email, and that's it: they're subscribed. Sectors, countries and a name are optional. Every email has a one-click unsubscribe link and the matching mail headers, so Gmail and Outlook show their own Unsubscribe button. A hard bounce or a spam complaint also unsubscribes the address.

## How it runs

- **Sign-up:** `eaiag public` runs a small public service (default port 8081) for the sign-up page, the form in the site footer, unsubscribe, and the Brevo webhook. It is separate from the newsroom app. Point `EAIAG_PUBLIC_URL` at it, for example `https://join.eaiag.com`.
- **Sending:** `eaiag newsletter send` emails the latest edition to every subscriber who hasn't had it yet. Stories that match a reader's sectors and countries come first, marked "For you". Brevo's free tier sends 300 a day, so a run stops at the limit and the next run carries on. Cron runs it after each edition and then hourly.
- **Sending is off** until the owner sets `EAIAG_NEWSLETTER_SENDING=on` and `EAIAG_BREVO_API_KEY` (free Brevo account). Until then, every email is written to `email-outbox/` as an `.eml` file for checking, and nothing reaches readers.
- **Stats:** add the webhook address shown on the newsroom's Newsletter page in Brevo (transactional webhooks: delivered, opened, click, hard bounce, spam, unsubscribed). The page then shows sent, opened, clicked, bounced and the most-clicked links for each edition. `eaiag newsletter stats` prints the same.

We keep the email, optional name, interests and sign-up date. No IP addresses. The privacy page at `/privacy.html` is a draft until the owner's legal review.

## Sponsors and short links

- `eaiag newsletter sponsor --name "Company" --url https://...` adds a sponsor line to the latest edition's email (or `--edition <slug>`). It is always labelled "Sponsored" and says that sponsors don't choose or edit the stories. Run it without `--name` to remove it.
- The site publishes short links for videos and social posts (Cloudflare Pages `_redirects`): `eaiag.com/newsletter` and `/join` go to the sign-up page, `/deals` and `/grants` go to opportunities, `/markets` goes to Global markets, and `/today` goes to the newsfeed. Every Short now ends with "Get the free newsletter: eaiag.com/newsletter", and every social caption carries the link.
