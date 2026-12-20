# EAIAG Shorts

Seven short videos a day, every day, cut from briefs that editors have already approved and published. Everything runs on EAIAG's own server with free tools: Pillow draws the frames and ffmpeg encodes them. No paid video service, no stock footage, no AI credits.

## The daily slots (East Africa Time)

| Time | Segment | Format | What it shows |
|---|---|---|---|
| 07:30 | EAIAG in 60 | 60 s | The top three briefs |
| 10:00 | The Deal Window | 90 s | An opportunity with its stage and closing date |
| 12:30 | Flash | 15 s | The top story |
| 15:00 | Sector Spotlight | 30 s | A sector, rotating daily so all 19 get airtime |
| 17:30 | Global Markets | 30 s | A world market story that moves African business |
| 19:00 | Closing Soon | 15 s | The next deadline |
| 21:00 | The Day in 60 | 60 s | Recap of the day's stories |

A slot with no suitable published brief is skipped, never padded.

## What each short contains

Each short is written to `shorts/<date>-<time>/`:

- `video-9x16.mp4` (TikTok, Reels, YouTube Shorts, WhatsApp Status), `video-1x1.mp4` (LinkedIn, Facebook) and `video-16x9.mp4` (YouTube, the website)
- `captions.srt`, burned-in text already matches it
- `carousel-1.png` to `carousel-8.png` for Instagram and LinkedIn
- `post-<channel>.txt` for YouTube, TikTok, Instagram, Facebook, LinkedIn, X and WhatsApp: EAIAG's summary in up to 100 words, a tracked link to the brief (`utm_source=<channel>`), the original source link, the Reported label and hashtags. The X version fits 280 characters.
- `voiceover-script.txt` for anyone who records a voice track
- `manifest.json`

On screen: the headline, up to three sentences of the summary, the closing date in a gold Opportunity panel, the source with "Reported. Summary by EAIAG. The facts are the original publisher's.", and an end card with a QR code to the brief. The dotted map of Africa pulses at the countries in the story. Every word comes from the published brief, so the editor's approval covers it.

## Review and posting

1. `eaiag shorts render` (cron, 05:00 EAT) renders the day and records each short as `rendered`.
2. An editor watches each one in the newsroom at `/shorts` and approves or rejects it.
3. Posting is **off** by default. When the owner sets `EAIAG_SHORTS_POSTING=on`, `eaiag shorts outbox` copies approved shorts into `shorts/outbox/<channel>/`, ready to upload with each channel's own free tools. Nothing posts by itself. Automatic upload through each platform's official API can be added later, once the owner opens the accounts.

## Setup

Install the free extras: `pip install -e ".[shorts]"` and ffmpeg (https://ffmpeg.org/download.html; on Windows `winget install ffmpeg`). Rendering one 90-second short in three sizes takes under a minute on a small server; the full day takes a few minutes.

The fonts are Inter (SIL Open Font License, see `eaiag/shorts/fonts/OFL.txt`).
