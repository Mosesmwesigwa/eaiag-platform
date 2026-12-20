# Country pages, events calendar, deal room and diaspora corner

All four are built into the static site by `eaiag build` and `eaiag publish`.

- **Country pages** (`/countries.html`, `/country/<name>.html`): one page per African country with its
  open opportunities, deal room projects, events and latest stories.
- **Events calendar** (`/events.html`, `/events.ics`): editors add events in the newsroom (**Events**)
  from the organiser's official page: name, dates, place, sectors and a link only, no copied photos or
  text. Readers can subscribe to the `.ics` feed in any calendar app.
- **Deal room** (`/dealroom.html`): editors list projects for **verified companies** only (see
  `docs/contributors.md`), labelled Company or sponsored. Contact details are never shown. Readers ask
  for an introduction through the public service (`/intro`). An editor asks the company, then presses
  **Company agreed** (both sides get an email with each other's details) or **Company declined** (the
  requester is told, nothing is shared). EAIAG makes introductions only. Suspending a company removes
  its listings at the next build.
- **Diaspora corner** (`/diaspora.html`): stories that mention the diaspora, remittances, returnees or
  diaspora bonds, deal room projects marked open to diaspora investors, and diaspora events.

Short links: `/deals`, `/events`, `/diaspora`, `/countries`.
