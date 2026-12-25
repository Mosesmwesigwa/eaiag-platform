# Running EAIAG without a server (free)

GitHub Actions does the work on a schedule and Cloudflare Pages serves the website. There is no
server to rent or look after. The owner reviews everything before it goes out.

## How it runs

| When (East Africa Time) | What happens |
|---|---|
| Every 3 hours | Collect new items from the active sources and refresh the review preview |
| 22:00 every night | Draft the best items with Claude, inside the US$10 monthly AI cap |
| Any time before the edition | **The owner looks at the review preview, then presses Approve drafts** |
| Every run | Reject waiting drafts whose source is more than seven days old (open tenders are kept) |
| 07:00 every morning | Publish up to eight stories the owner approved, newest first |
| 07:30 every day | Render the day's Shorts from published stories (downloadable from the run for 30 days) |

Workflows: `.github/workflows/pipeline.yml` and `.github/workflows/approve.yml`.

Where things are kept, all inside this private repository:

- `data` branch: the database (`eaiag.db`). Every run adds a commit, so the history is the backup.
- `site` branch: the public website. Cloudflare Pages publishes it.
- `review` branch: the preview of the next edition with every waiting draft approved, plus
  `review.html`, the numbered list of drafts and any that are blocked. It tells search engines to stay away.

Nothing reaches the `site` branch until the owner has approved it and the edition is published.

## Reviewing and approving

1. Open the review preview (the `review` branch address in Cloudflare Pages) and `review.html`.
2. In GitHub, open **Actions → approve drafts → Run workflow**.
3. Leave the boxes empty to approve every ready draft, or type the numbers to hold back, such as `4, 9`.
   Drafts about land rights, carbon claims, allegations or investment promotions need your
   specialist sign-off: type their numbers in the second box.
4. Approved drafts go live the next morning at 07:00. Any that have become older than seven days by then are held back.

Drafts with a failed automated check are never approved, whatever is typed.

## One-time setup (owner)

Everything below is on free plans. Never choose a paid upgrade.

1. **Claude key:** GitHub repository → Settings → Secrets and variables → Actions → New repository
   secret. Name `ANTHROPIC_API_KEY`, value: the key from console.anthropic.com. Without it, collecting
   and the preview still run, and drafting is skipped.
2. **Cloudflare Pages:** Cloudflare dashboard → Workers & Pages → Create → Pages → Connect to Git →
   choose `eaiag-platform`. Production branch: `site`. Build command: leave empty. Output directory: `/`.
   The `review` branch then gets its own preview address automatically.
3. **Lock every address with Cloudflare Access** (free for up to 50 people, sign-in by a one-time code
   sent to an approved email):
   1. Pages project → Settings → General → **Enable access policy**. This covers the preview addresses.
   2. Open that policy (Manage), then under Access → Applications pick the project → Configure. In
      Public hostname, delete the `*` from Subdomain and save (rename the application if it complains).
   3. Back in the Pages project, Settings → General → **Enable access policy** again.
   4. Check there are two policies: one for `eaiag.pages.dev` (or the project's name) and one for
      `*.eaiag.pages.dev`.
   5. If a custom domain is added later: Zero Trust → Access → Applications → Add a self-hosted
      application for that domain, with the same rule.
   6. In each policy, allow only the reviewers' email addresses (Include → Emails), with the
      one-time PIN login method.
   The review preview also tells search engines not to index it (`robots.txt` and an `X-Robots-Tag` header).
4. **Newsletter sign-up on Brevo:**
   1. Brevo → Contacts → Settings → Contact attributes: add two text attributes, `COUNTRY` and `SECTOR`.
   2. Brevo → Contacts → Forms → Create a subscription form. Add the email field and the two attributes
      as optional fields. Choose the list readers should join.
   3. On the Share step, copy the embed HTML and find the form's address, which looks like
      `https://….sibforms.com/serve/…`.
   4. GitHub → Settings → Secrets and variables → Actions → Variables: add `EAIAG_SIGNUP_URL` with that address.
   The site's own sign-up form (footer and `/newsletter.html`, in EAIAG's design) then sends readers to
   Brevo. No Brevo key is ever placed in the website. Unsubscribe links are added by Brevo to every email.
   Brevo's free plan sends 300 emails a day: review the plan when the list nears 250 subscribers.
5. Optional: a repository variable `EAIAG_SITE_URL` if the address is not https://eaiag.com yet.

**Publishing stays off.** Editions are not published and the public site (`site` branch) is not
updated until the owner adds the repository variable `EAIAG_PUBLISHING` with the value `on`.
Until then only the protected review preview is built.

The workflows only run from the default branch, so they start once this code is merged into `main`.

## Switched off without a server

These need the public service, which has no server here, so they are left off the site:
Ask EAIAG (no menu link), contributor applications ("Applications open soon."), deal room
introductions ("Introductions are not available yet."), and the sponsor click counter (sponsor
links go straight to the advertiser). Shorts are kept as downloads on each run, not copied to Google Drive.

## Security settings (owner, in Cloudflare)

- **Branch control:** Pages project → Settings → Builds → Branch control. Production branch: `site`.
  Preview branches: **Custom**, include only `review`. Then delete any old deployments made from
  other branches (Deployments → ⋯ → Delete). Code and data branches also carry `_worker.js`, which
  answers "not found" for every address, so even if one is built nothing leaks.
- **Cloudflare Access** on `eaiag.pages.dev` and `*.eaiag.pages.dev` (steps above), until launch.
- In GitHub, only the steps that read or write the `data`, `site` and `review` branches get the
  GitHub token, and only the drafting step gets the Claude key.
