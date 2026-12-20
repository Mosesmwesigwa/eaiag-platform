# Discovery review

This draft adds no scheduled work. No feed, credential, AI model or publishing
setting needs to be activated to evaluate it. Run python -m pytest -q locally.

## Offline preview

Run python -m eaiag.discovery news < leads.json with an authorised UTF-8 JSON
array such as [{"title":"Lagos housing investment","url":"https://example.org/report"}].
The geo and social formats use the same fields. Use crossref for a works
message.items export or openalex for a works results export. Only selected
metadata is read. No links are followed. Output is review-only JSON Lines.
The operator must check provenance and rights before importing exports.

## Editorial controls

The shortlist requires a country, regional or institutional signal and a sector.
Africa covers continental and multi-region bodies. Worldwide to Africa remains
a legacy display fallback and does not qualify a story. Repeated long titles
within the candidate batch are suppressed. This heuristic can miss paraphrases
and misread ambiguous cities or acronyms. Review local evidence before approval.
Check the issuer, original URL, notice amendments, time zone and closing date
before promoting a lead. A procurement keyword does not establish an open call.

After installation, eaiag health reports database status without contacting feeds.
Stale means more than 48 hours since collection. Sync registry changes with the
existing sources command before collection. Activation now requires a boolean
true flag, pilot tier and approved or summary_only status. Old entries missing
active default to disabled. The five new candidates have no live adapter.
Never enable a source merely because a feed is readable. No new paid services.
