# Advertising

Sponsor slots on the home page, a sector page, the opportunities page and the newsletter. Packages
start at US$50 (single edition), US$150 (monthly placement) and US$300 (sector partnership); change
them in `eaiag/ads.py`.

1. In the newsroom, **Ads** → New ad. It is saved as a draft.
2. When the advertiser has paid, press **Switch on**, then rebuild the site (`eaiag build`).
   The newsletter picks up a newsletter-slot ad automatically, unless the edition has its own sponsor.
3. Give the advertiser their tracked links (web, email, social) and the **QR code** (SVG, print-ready).
   They all go through `/go/<code>` on the public service, so the destination can be changed at any
   time without reprinting the QR code.
4. The Ads page shows clicks and scans in total, in the last 30 days and by channel. Send those
   totals to the advertiser as their report. Nothing about readers is stored.

Every ad is labelled "Sponsored" with the advertiser's name and "Sponsors do not choose, edit or rank
EAIAG's stories". Ads never touch story selection or ranking. There is no online payment: invoice the
advertiser yourself.
