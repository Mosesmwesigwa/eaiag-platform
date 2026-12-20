# Watchlists, alerts and the WhatsApp digest

- **Watch list:** on the sign-up page readers can add up to 10 words, such as company names,
  projects or topics, and tick "daily alert".
- **Email alerts:** `eaiag alerts send` runs at 18:00 EAT. Each reader who asked gets at most one
  email a day with the newly published stories that match their sectors, countries or watch words,
  and why each one matched. Alerts share Brevo's free 300-a-day allowance with the newsletter.
  Until `EAIAG_NEWSLETTER_SENDING=on` they are only written to the outbox as previews.
- **WhatsApp Channel digest:** `eaiag alerts whatsapp` writes the day's top five stories with tracked
  links to `EAIAG_WHATSAPP_DIR` at 07:30 EAT, and the newsroom's **WhatsApp** page shows the same
  text to copy. Posting to a WhatsApp Channel by hand is free. Sending through the WhatsApp Business
  API is charged per message, so it isn't built until EAIAG earns.
