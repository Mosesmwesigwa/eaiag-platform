# Running EAIAG without a server (free)

GitHub Actions does the work on a schedule and Cloudflare Pages serves the website. There is no
server to rent or look after. The owner reviews everything before it goes out.

## How it runs

| When (East Africa Time) | What happens |
|---|---|
| Every 3 hours | Collect new items from the active sources and refresh the review preview |
| 22:00 every night | Draft the best items with Claude, inside the US$10 monthly AI cap |
| Any time before the edition | **The owner looks at the review preview, then presses Approve drafts** |
| 07:00 Tuesday and Friday | Publish the edition from the drafts the owner approved |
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
4. Approved drafts go out in the next Tuesday or Friday edition at 07:00.

Drafts with a failed automated check are never approved, whatever is typed.

## One-time setup (owner)

1. **Claude key:** GitHub repository → Settings → Secrets and variables → Actions → New repository
   secret. Name `ANTHROPIC_API_KEY`, value: the key from console.anthropic.com. Without it, collecting
   and the preview still run, and drafting is skipped.
2. **Cloudflare Pages:** Cloudflare dashboard → Workers & Pages → Create → Pages → Connect to Git →
   choose `eaiag-platform`. Production branch: `site`. Build command: leave empty. Output directory: `/`.
   The `review` branch then gets its own preview address automatically.
3. Optional: a repository variable `EAIAG_SITE_URL` if the address is not https://eaiag.com yet.

The workflows only run from the default branch, so they start once this code is merged into `main`.

## Not covered yet

- Newsletter sign-up, contributor applications, deal room introductions and Ask EAIAG answers use
  the public service, which needs a running server. On the static site those forms have nowhere to send to yet.
- Preview addresses on Cloudflare Pages can be opened by anyone who knows them.
- Shorts are kept as downloads on each run, not copied to Google Drive.
