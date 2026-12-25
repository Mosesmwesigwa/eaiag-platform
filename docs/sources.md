# EAIAG source list

Checked on 19 December 2026. The machine-readable list is [`sources.yaml`](../sources.yaml); `eaiag sources` loads it.


## Update, 25 December 2026

**Added** (feed and terms read on 25 December; their first live run comes after this change is merged):

| Source | Licence | Note |
|---|---|---|
| European Central Bank press | Free use, ECB cited as source | Summary only; signed papers excluded |
| European Commission press corner | CC BY 4.0 | The copy read was saved in October: check the first live run |
| GOV.UK Department for Business and Trade | Open Government Licence v3.0 | A few items a month |
| The Conversation Global: Business | CC BY-ND 4.0 | Own summary and link only |
| Global Voices: Economics and business | CC BY 3.0 | Credit author and Global Voices |

**Paused** (`active: false`, reason in `sources.yaml`): the four UN News feeds (address not found), UN Tourism and both
African Development Bank feeds (the site refuses the collector), WHO news and the ReliefWeb API (robots.txt).
The figures below describe the 19 December check, before these changes.

**Still open.** Some GDELT searches fail because GDELT limits how often they may be called. They only bring in leads, which
are never drafted or shown. Daily world business news remains the thinnest area: most large news
publishers do not allow this use.

## In short

- **79 sources** were recorded out of about 140 checked across Africa and world markets.
- **29 are ready to collect now** (`active: true`). Every one has a working RSS or Atom feed that was fetched on 19 December, a robots.txt that allows collection, and terms that allow EAIAG's use.
- **19 more are pilot candidates** that wait on the publisher's terms or written permission. They stay switched off until that is settled.
- **25 are for later.** They need an API collector, a working feed, or more checks. **6 are excluded** (paywall, licence-only, robots.txt block, or a dead feed).
- Together, the 29 active feeds cover all 19 sectors. Real estate, minerals, oil and gas, and sports business are still thin (see "Gaps" below).

## Update, 20 December 2026: going wide on free sources

The owner asked for many more sources, free only until EAIAG earns. The list now has **116 sources, 65 switched on**:

- **19 GDELT discovery searches**, one per sector plus minerals, across world media every day. GDELT's terms allow commercial use free of charge with a citation. Its results arrive as **leads** in the newsroom (`/leads`), never as drafts: an editor traces each lead to its primary source and registers that source.
- **Free official APIs**: World Bank procurement notices and news, arXiv, OpenAlex (free key), Crossref, ReliefWeb (free appname) and the US Federal Register.
- **Public-domain and open-licence government feeds**: US Federal Reserve releases (public domain) and GOV.UK news for eight African countries (Open Government Licence v3.0, commercial reuse allowed with attribution).
- World stories with no Africa link now go to **Global markets** when they move rates, commodities, trade rules or capital flows.

Free keys to set before the first run (all free): `EAIAG_OPENALEX_KEY` (OpenAlex account), `EAIAG_RELIEFWEB_APPNAME` (request at apidoc.reliefweb.int) and `EAIAG_CONTACT_EMAIL` (Crossref polite pool). Sources without their key wait and say so in the Sources page.

### Why each remaining source is off, and the free way to switch it on

Nothing here costs money. Each route is a terms check or a permission email.

| Source | Status | Reason and route |
|---|---|---|
| TechCabal | ask permission | Terms forbid robots, spiders and data mining. Do not collect until Big Cabal Media gives written permission or a licence. |
| Mining Review Africa | ask permission | Terms forbid reproduction, transfer or storage without written permission. One request to Spintelligent covers this and ESI Africa. |
| ESI Africa | ask permission | Terms forbid reproduction, transfer or storage without written permission. |
| Construction Review Online | ask permission | Terms forbid republishing or copying material. Needed for real estate coverage: ask for permission. |
| IMF news | ask permission | IMF terms need written permission for any systematic copying or downloading. Feed URL also needs confirming: the address tried returned a web page, not a feed. |
| African Union press releases | ask permission | AU notice says none of the site's materials may be used without permission. Ask the AU Directorate of Information and Communication. The feed's newest item was June 2026, so also ask for a current feed of summit decisions and declarations. |
| How we made it in Africa | check terms | Commercial publisher with no terms found. Ask before collecting. |
| Farmers Review Africa | check terms | Likely the same restrictions as Construction Review. Ask Group Africa Publishing once for both. |
| Techpoint Africa | check terms | Commercial publisher. Check terms or ask before collecting. |
| Carbon Herald | check terms | Free carbon-market news site. Check terms or ask before collecting. |
| Rest of World | check terms | Non-profit tech newsroom. Check its republishing terms; if non-commercial, summary and link only. |
| Climate Home News | check terms | Strong source for COP negotiations. Check its republishing terms before collecting. |
| Africa Is a Country | check terms | Culture, arts and football writing. Check terms before collecting. |
| Energy Capital & Power | check terms | Investment-promotion publisher and events organiser. Check terms before collecting. |
| BBC News: Africa | ask permission | BBC feeds are for non-commercial use. The ad-funded site needs a BBC licence. Internal testing only until then. |
| The Guardian: Africa | ask permission | Personal, non-commercial use only. The Guardian sells a commercial Open Platform key. Internal testing only until then. |
| DW: Africa | ask permission | DW's partner terms say further use of its feeds needs DW's agreement. Ask DW before collecting. |
| Al Jazeera English | check terms | All-world feed (no Africa-only feed found). Read the terms before any use beyond internal testing. |
| France 24: Africa | check terms | Strong for French-speaking Africa. Read the terms before any use beyond internal testing. |
| South African Reserve Bank: latest publications | ask permission | SARB disclaimer: material 'may not be copied, reproduced, adapted, published or distributed in any form whatsoever without the prior written consent' of the Bank. Free route: email SARB Communications asking consent to monitor the feed and publish EAIAG's own summaries with a link. Until then, rate decisions can still be reported from free public-domain or OGL coverage. |
| Nigerian Exchange Group: exchange news | check terms | Feed is live and public, but the site terms were not found. Free route: read the NGX website terms, or email NGX corporate communications for written permission to summarise and link. Activate once either confirms. |
| SEC Nigeria: news | check terms | Regulator notices are public, but the site terms were not read. Free route: read the SEC Nigeria site terms; enforcement items need specialist sign-off. |
| World Economic Forum stories and events | ask permission | No RSS feed found. Track Davos and regional meetings by hand, or ask WEF for permission. Never copy WEF text on the ad-funded site. |
| UNFCCC news and COP press releases | summary only | No RSS feed found (the old /rss.xml is empty). UN News climate feed covers COP for now. |
| UN Economic Commission for Africa | approved | UN copyright page: 'News-related material can be used as long as the appropriate credit is given and the United Nations is advised.' Original summary, credit UN News, link to the story. Advise the UN once that EAIAG uses UN News (one-off notice, not yet sent). |
| UNESCO World Heritage events | approved | Listed on the official syndication page but returned no items when checked. |
| IEA news | check terms | RSS address not found. Find the official feed and check the licence. |
| IRENA news | check terms | Its RSS address was blocked by a web firewall. Find the official feed. |
| UNCTAD news | summary only | No RSS feed found; World Investment Report and trade data are key for investment stories. |
| UNEP news | summary only | No RSS feed found. |
| SADC news | check terms | No RSS feed found. |
| UN Global Marketplace tenders | check terms | No public RSS feed found. Check whether a registered account or data export is allowed. |
| Kenya Public Procurement Information Portal | check terms | No official feed or API found. Ask PPRA about an open data export. |
| University World News: Africa edition | check terms | No RSS address found. Commercial publisher: check terms. |
| ISS Today | ask permission | Ask ISS before use. |
| EITI news | check terms | Good source for mining and oil revenue data. No feed found. |
| IGF on Mining, Minerals, Metals and Sustainable Development | check terms | Mining policy research for Africa. No feed found. |
| Afreximbank news | check terms | Feed address returned no items. Find the official news feed. |
| Africa Finance Corporation news | check terms | No feed found. |
| Uganda Investment Authority | check terms | Site did not load when checked. |
| Makerere, UCT and Wits news | check terms | The feed addresses tried returned no items. Find each university's official feed. |
| CAF, IOC and FIFA news | ask permission | No feeds found. Sports business needs a licensed or permitted source; see the summary. |
| USGS mineral statistics | check terms | No collection. Review commercial terms, access and cost first. |
| Wikidata geographic metadata | check terms | No collection. Review commercial terms, access and cost first. |
| Reddit commercial permission review | check terms | No collection. Review commercial terms, access and cost first. |

### Excluded

These stay off because their terms, paywall or robots.txt rule out free use. The only route is a paid licence, which waits until EAIAG earns.

| Source | Status | Reason |
|---|---|---|
| Carbon Pulse | excluded | Paywalled. Do not collect. |
| Business Daily Africa | excluded | robots.txt blocks all crawlers and the site is paywalled. Do not collect. |
| Disrupt Africa | excluded | Feed is titled 'Old Disrupt Africa' and stopped in January 2024. |
| Google News RSS searches | excluded | Works for a quick manual look, but it repackages other publishers' headlines under Google's terms. Do not collect. |
| Reuters Africa | excluded | Reuters ended public RSS feeds in 2020. Licence only. |
| Bloomberg and Financial Times Africa | excluded | Paywalled. Do not collect. |

## How each source was checked

1. **Feed.** The feed was fetched through Firecrawl and counted for items and the date of the newest item. Feeds with no item for months are marked.
2. **robots.txt.** The rules for all crawlers were read, and so were AI-specific rules and Cloudflare `Content-Signal` lines. Several sites say `ai-train=no`. EAIAG does not train models, so that is respected by design. No source in the pilot says `ai-input=no`. EAIAG must collect under its own user agent (`EAIAG_USER_AGENT`), never under an AI crawler's name.
3. **Terms and licence.** The publisher's copyright, terms or republishing page was read where one exists. The result is recorded in `licence` and `permitted_use` for each source.
4. **Paywall.** Paywalled sites are excluded.

Status values:

| Status | Meaning | Collected? |
|---|---|---|
| approved | Open licence (CC BY, CC BY-ND, CC BY-SA, CC0) or the publisher allows news reuse with credit | Yes |
| summary only | Non-commercial licence, or official press releases with no terms found. EAIAG writes its own summary of the facts and links the original. It never copies text, images or charts | Yes |
| ask permission | Terms forbid automated collection, storage or reuse without written permission | No |
| check terms | Terms not found or would not load | No |
| excluded | Paywall, robots.txt block, or dead feed | No |

The site is ad-funded, so non-commercial (NC) licences matter. For FAO, WHO, the World Bank and WEF, only facts and a link are used, and their text and images are never reproduced.

## Pilot: collect now (29)

| Source | Sectors | Where | Status | Licence or terms |
|---|---|---|---|---|
| [UN News: Africa](https://news.un.org/feed/subscribe/en/news/region/africa/feed/rss.xml) | Business and finance, Investment, Farming and agribusiness, Energy and power, Environment and climate, Health, Education and skills | Africa | approved | UN news reuse with credit and notice to the UN |
| [UN News: Economic development](https://news.un.org/feed/subscribe/en/news/topic/economic-development/feed/rss.xml) | Business and finance, Investment, Manufacturing, Transport and logistics | World | approved | UN news reuse with credit and notice to the UN |
| [UN News: Climate change](https://news.un.org/feed/subscribe/en/news/topic/climate-change/feed/rss.xml) | Environment and climate, Carbon trade, Energy and power | World | approved | UN news reuse with credit and notice to the UN |
| [UN News: Culture and education](https://news.un.org/feed/subscribe/en/news/topic/culture-and-education/feed/rss.xml) | Education and skills, Culture and heritage, Arts and virtual arts | World | approved | UN news reuse with credit and notice to the UN |
| [The Conversation Africa](https://theconversation.com/africa/articles.atom) | Business and finance, Education and skills, Health, Environment and climate, Technology and AI, Farming and agribusiness, Culture and heritage, Sports business, Real estate | Africa | approved | CC BY-ND 4.0 |
| [The Conversation Global](https://theconversation.com/global/articles.atom) | Business and finance, Investment, Technology and AI, Energy and power, Environment and climate, Health, Education and skills | World | approved | CC BY-ND 4.0 |
| [Global Voices: Sub-Saharan Africa](https://globalvoices.org/-/world/sub-saharan-africa/feed/) | Culture and heritage, Technology and AI, Environment and climate, Business and finance | Africa | approved | CC BY 3.0 |
| [Global Voices: Arts and culture](https://globalvoices.org/-/topics/arts-culture/feed/) | Arts and virtual arts, Culture and heritage, Tourism and virtual tourism | World | approved | CC BY 3.0 |
| [Global Voices: Sport](https://globalvoices.org/-/topics/sport/feed/) | Sports business | World | approved | CC BY 3.0 |
| [Global Voices: Technology](https://globalvoices.org/-/topics/technology/feed/) | Technology and AI | World | approved | CC BY 3.0 |
| [Mongabay: Africa](https://news.mongabay.com/feed/?s&type=post&location=africa) | Environment and climate, Land, Farming and agribusiness, Minerals and mining, Carbon trade | Africa | approved | CC BY-ND 4.0 |
| [Mongabay: Carbon credits](https://news.mongabay.com/feed/?s&type=post&topic=carbon-credits) | Carbon trade, Environment and climate, Land | World | approved | CC BY-ND 4.0 |
| [Land Portal news](https://landportal.org/rss.xml) | Land, Farming and agribusiness, Real estate | World, Africa | approved | CC BY 4.0 for Land Portal's own content |
| [UNESCO World Heritage Centre news](https://whc.unesco.org/en/news/rss/) | Culture and heritage, Tourism and virtual tourism, Environment and climate | World | approved | CC BY-SA 3.0 IGO for UNESCO-owned material |
| [Our World in Data](https://ourworldindata.org/atom.xml) | Energy and power, Health, Environment and climate, Farming and agribusiness, Education and skills, Business and finance | World | approved | CC BY 4.0 for charts, data and writing |
| [WTO latest news](https://www.wto.org/library/rss/latest_news_e.xml) | Business and finance, Manufacturing, Farming and agribusiness, Transport and logistics | World | summary only | Not stated on a page we could reach (copyright page returned 404) |
| [FAO Newsroom](https://www.fao.org/feeds/fao-newsroom-rss) | Farming and agribusiness, Land, Environment and climate | World, Africa | summary only | FAO materials are generally CC BY-NC-SA 3.0 IGO (non-commercial) |
| [WHO news releases](https://www.who.int/rss-feeds/news-english.xml) | Health | World | summary only | WHO publications CC BY-NC-SA 3.0 IGO (non-commercial) |
| [African Development Bank news](https://www.afdb.org/en/rss.xml) | Investment, Business and finance, Energy and power, Transport and logistics, Farming and agribusiness | Africa | summary only | Personal non-commercial copying only; no commercial redistribution or derivative works without consent |
| [AfDB project procurement notices](https://www.afdb.org/en/projects-and-operations/procurement.xml) | Investment, Transport and logistics, Energy and power, Farming and agribusiness, Manufacturing | Africa | summary only | Same AfDB terms as above |
| [East African Community press releases](https://www.eac.int/press-releases?format=feed&type=rss) | Business and finance, Transport and logistics, Investment, Farming and agribusiness | East Africa | summary only | No terms page found (disclaimer page returned 404) |
| [COMESA news](https://www.comesa.int/feed/) | Business and finance, Transport and logistics, Manufacturing, Investment | East Africa, Southern Africa | summary only | No terms page found |
| [AfCFTA Secretariat news](https://au-afcfta.org/feed/) | Business and finance, Manufacturing, Transport and logistics, Investment | Africa | summary only | No terms page found |
| [UN Tourism news](https://www.untourism.int/rss.xml) | Tourism and virtual tourism | World | summary only | No terms page found |
| [Africa CDC news](https://africacdc.org/feed/) | Health | Africa | summary only | Terms page could not be loaded (certificate error) |
| [Central Bank of Kenya news](https://www.centralbank.go.ke/feed/) | Business and finance | Kenya | summary only | No reuse terms found |
| [WIPO press releases](https://www.wipo.int/pressroom/en/rss.xml) | Technology and AI, Arts and virtual arts, Culture and heritage | World | summary only | Not checked in detail |
| [Verra news](https://verra.org/feed/) | Carbon trade, Environment and climate, Land | World | summary only | Terms page not found |
| [African Energy Chamber news](https://energychamber.org/feed/) | Oil and gas, Energy and power, Investment | Africa | summary only | Terms page not found |

## Pilot candidates waiting on terms or permission (19)

| Source | Sectors | Where | Status | Licence or terms |
|---|---|---|---|---|
| [TechCabal](https://techcabal.com/feed/) | Technology and AI, Business and finance, Investment | Africa | ask permission | Personal, non-commercial use only |
| [Mining Review Africa](https://www.miningreview.com/feed/) | Minerals and mining | Africa | ask permission | All rights reserved |
| [ESI Africa](https://www.esi-africa.com/feed/) | Energy and power | Africa | ask permission | All rights reserved |
| [Construction Review Online](https://constructionreviewonline.com/feed/) | Real estate, Transport and logistics, Energy and power | Africa | ask permission | All rights reserved |
| [IMF news](https://www.imf.org/en/News/RSS) | Business and finance, Investment | World, Africa | ask permission | IMF copyright; systematic copying needs written permission |
| [African Union press releases](https://au.int/en/rss.xml) | Business and finance, Investment, Environment and climate, Health, Culture and heritage | Africa | ask permission | All rights reserved |
| [How we made it in Africa](https://www.howwemadeitinafrica.com/feed/) | Business and finance, Investment, Farming and agribusiness, Manufacturing | Africa | check terms | Unknown (terms page not found) |
| [Farmers Review Africa](https://www.farmersreviewafrica.com/feed/) | Farming and agribusiness | Africa | check terms | Unknown; same publisher as Construction Review, whose terms forbid copying |
| [Techpoint Africa](https://techpoint.africa/feed/) | Technology and AI, Investment | Nigeria | check terms | Unknown (terms page did not load) |
| [Carbon Herald](https://carbonherald.com/feed/) | Carbon trade | World | check terms | Unknown (terms page did not load) |
| [Rest of World](https://restofworld.org/feed/latest/) | Technology and AI | World | check terms | Unknown (republishing page did not load) |
| [Climate Home News](https://www.climatechangenews.com/feed/) | Environment and climate, Carbon trade, Energy and power | World | check terms | Unknown (republishing page did not load) |
| [Africa Is a Country](https://africasacountry.com/feed) | Culture and heritage, Arts and virtual arts, Sports business, Business and finance | Africa | check terms | Unknown |
| [Energy Capital & Power](https://energycapitalpower.com/feed/) | Oil and gas, Energy and power, Investment | Africa | check terms | All rights reserved (footer); terms page 404 |
| [BBC News: Africa](https://feeds.bbci.co.uk/news/world/africa/rss.xml) | Business and finance, Investment, Minerals and mining, Oil and gas, Sports business, Culture and heritage, Transport and logistics | Africa | ask permission | BBC feed terms: non-commercial use only |
| [The Guardian: Africa](https://www.theguardian.com/world/africa/rss) | Business and finance, Environment and climate, Minerals and mining, Health, Culture and heritage | Africa | ask permission | Feeds for personal, non-commercial use; commercial Open Platform licence available |
| [DW: Africa](https://rss.dw.com/rdf/rss-en-africa) | Business and finance, Environment and climate, Culture and heritage, Sports business | Africa | ask permission | Partner use of DW feeds needs an agreement with DW |
| [Al Jazeera English](https://www.aljazeera.com/xml/rss/all.xml) | Business and finance, Oil and gas, Environment and climate, Sports business | World, Africa | check terms | Not read (terms page did not load) |
| [France 24: Africa](https://www.france24.com/en/africa/rss) | Business and finance, Oil and gas, Minerals and mining, Culture and heritage, Sports business | Africa | check terms | Not read (terms page did not load) |

## Sector coverage of the 29 active feeds

| Sector | Pilot sources |
|---|---|
| Business and finance | 12 |
| Investment | 9 |
| Transport and logistics | 7 |
| Real estate | 2 |
| Farming and agribusiness | 10 |
| Land | 5 |
| Carbon trade | 4 |
| Technology and AI | 5 |
| Minerals and mining | 1 |
| Oil and gas | 1 |
| Energy and power | 7 |
| Tourism and virtual tourism | 3 |
| Arts and virtual arts | 3 |
| Environment and climate | 11 |
| Manufacturing | 5 |
| Health | 6 |
| Education and skills | 5 |
| Sports business | 2 |
| Culture and heritage | 6 |

## Gaps and what would close them

- **Real estate.** No open-licence property feed was found. Construction Review needs permission. UN-Habitat and the Centre for Affordable Housing Finance had no working feed. Recommendation: ask Group Africa Publishing, which publishes both Construction Review and Farmers Review Africa.
- **Minerals and mining, oil and gas.** Mining Review Africa and ESI Africa belong to the same publisher (Spintelligent), so one permission request covers both. EITI and IGF are good open sources but have no feed. They need a page collector or regular checks by hand.
- **Sports business.** Only Global Voices and The Conversation write about sport under open licences. CAF, IOC and FIFA have no feeds, and sports bodies usually restrict reuse.
- **International events.** WEF has no RSS feed and its licence is non-commercial. The AU feed stopped in June 2026 and the AU's terms need permission. UN News climate coverage includes COP for now. For WEF, AU summits and COP, the most reliable route is a short events calendar kept by an editor, plus permission requests to the AU and WEF.
- **Tenders.** AfDB procurement notices are in the pilot. World Bank notices need a small JSON API collector, which is the most valuable next code change. UNGM and Kenya's PPIP have no public feed.
- **University research.** The Conversation (Africa and Global) is the main route because university researchers write it. arXiv metadata is CC0 but needs an API collector, because `export.arxiv.org` robots.txt blocks crawlers and only the API terms allow access. University feeds from Makerere, UCT and Wits returned no items.

## Global outlets that cover Africa

Checked on 19 December 2026. Every feed below works, but **none of these outlets allows free use on an ad-funded site**:

- **BBC Africa, The Guardian Africa:** feeds are for personal, non-commercial use only. The Guardian sells a commercial Open Platform licence.
- **DW Africa:** use by partners needs an agreement with DW.
- **Al Jazeera, France 24 Africa:** their terms pages did not load, so they stay off until someone reads them.
- **Reuters:** no public feeds since 2020. **Bloomberg and the FT:** paywalled. **Google News RSS:** repackages other publishers' headlines, so it is excluded.
- **GDELT:** an open index of world media. Use it to discover stories for internal testing, one search per thin sector. Each article it finds still belongs to its own publisher.

For internal testing that is never published, these feeds are fine to read. Before launch, either license them (Guardian Open Platform, BBC, DW) or rely on the open and official sources above.

## Actions for the owner

1. **Notify the UN** that EAIAG summarises UN News, as its copyright policy asks ("the United Nations is advised"). This covers the four UN News feeds.
2. **Ask for written permission** from Spintelligent (Mining Review Africa and ESI Africa), Group Africa Publishing (Construction Review and Farmers Review Africa), Big Cabal Media (TechCabal), the IMF, the African Union and AfDB (recommended even though summaries and links are allowed).
3. **Read the terms** of the "check terms" sources before switching them on. Their pages did not load during this check.
4. **Get legal advice** on summarising non-commercial (CC BY-NC) material on an ad-funded site. This is already on the open questions list.

No email was sent and nothing was bought during this work.

## Later (25)

| Source | Sectors | Where | Status | Licence or terms |
|---|---|---|---|---|
| [World Bank procurement notices API](https://search.worldbank.org/api/v2/procnotices?format=json&rows=100&regionname_exact=Africa) | Investment, Transport and logistics, Energy and power, Farming and agribusiness, Health, Education and skills | Africa | summary only | World Bank terms: non-commercial unless stated; public notices |
| [World Bank news API](https://search.worldbank.org/api/v2/news?format=json&rows=50&lang_exact=English) | Investment, Business and finance | World, Africa | summary only | World Bank terms: non-commercial unless stated |
| [arXiv: Africa and AI, economics](https://export.arxiv.org/api/query?search_query=abs:Africa+AND+(cat:cs.AI+OR+cat:cs.CY+OR+cat:econ.GN)&sortBy=submittedDate&sortOrder=descending&max_results=50) | Technology and AI, Education and skills, Business and finance | World, Africa | approved | Metadata CC0 under the arXiv API terms; paper licences vary |
| [ReliefWeb API](https://api.reliefweb.int/v2/reports) | Health, Farming and agribusiness, Environment and climate | Africa | check terms | Free API; appname must be registered; reuse terms set by each original publisher |
| [World Economic Forum stories and events](https://www.weforum.org/stories/) | Business and finance, Investment, Technology and AI, Energy and power, Environment and climate | World | ask permission | CC BY-NC-ND 4.0; commercial use needs prior written permission |
| [UNFCCC news and COP press releases](https://unfccc.int/news) | Environment and climate, Carbon trade, Energy and power | World | summary only | UN secretariat site; news reuse with credit |
| [UN Economic Commission for Africa](https://www.uneca.org/rss.xml) | Business and finance, Investment, Manufacturing | Africa | approved | UN news reuse with credit and notice to the UN |
| [UNESCO World Heritage events](https://whc.unesco.org/en/events/rss/) | Culture and heritage, Tourism and virtual tourism | World | approved | CC BY-SA 3.0 IGO |
| [IEA news](https://www.iea.org/news) | Energy and power, Oil and gas, Minerals and mining | World | check terms | Not checked |
| [IRENA news](https://www.irena.org/News) | Energy and power | World | check terms | Not checked |
| [UNCTAD news](https://unctad.org/news) | Investment, Business and finance, Transport and logistics | World | summary only | UN |
| [UNEP news](https://www.unep.org/news-and-stories) | Environment and climate | World | summary only | UN |
| [SADC news](https://www.sadc.int/latest-news) | Business and finance, Transport and logistics | Southern Africa | check terms | Not checked |
| [UN Global Marketplace tenders](https://www.ungm.org/Public/Notice) | Investment, Health, Transport and logistics | World, Africa | check terms | Not checked |
| [Kenya Public Procurement Information Portal](https://tenders.go.ke/) | Investment, Transport and logistics, Health, Education and skills | Kenya | check terms | Not checked |
| [University World News: Africa edition](https://www.universityworldnews.com/) | Education and skills | Africa | check terms | Not checked |
| [ISS Today](https://issafrica.org/iss-today) | Business and finance, Investment | Africa | ask permission | Republishing needs permission by email; News24 holds South African rights |
| [EITI news](https://eiti.org/news) | Minerals and mining, Oil and gas | World, Africa | check terms | Not checked |
| [IGF on Mining, Minerals, Metals and Sustainable Development](https://www.igfmining.org/) | Minerals and mining | World, Africa | check terms | Not checked |
| [Afreximbank news](https://www.afreximbank.com/feed/) | Investment, Business and finance, Manufacturing | Africa | check terms | Not checked |
| [Africa Finance Corporation news](https://www.africafc.org/news-and-insights/news) | Investment, Energy and power, Transport and logistics, Minerals and mining | Africa | check terms | Not checked |
| [Uganda Investment Authority](https://www.ugandainvest.go.ug/) | Investment | Uganda | check terms | Not checked |
| [Makerere, UCT and Wits news](https://news.mak.ac.ug/) | Education and skills | East Africa, Southern Africa | check terms | Not checked |
| [CAF, IOC and FIFA news](https://www.cafonline.com/news/) | Sports business | Africa, World | ask permission | Not checked; sports bodies usually restrict reuse |
| [GDELT DOC API: Africa searches](https://api.gdeltproject.org/api/v2/doc/doc?query=Africa%20(mining%20OR%20lithium%20OR%20copper)&mode=artlist&format=rss&maxrecords=50) | Minerals and mining, Oil and gas, Real estate, Transport and logistics, Tourism and virtual tourism, Sports business | World, Africa | check terms | GDELT index is open; each linked article keeps its publisher's copyright |

## Excluded (6)

| Source | Sectors | Where | Status | Licence or terms |
|---|---|---|---|---|
| [Carbon Pulse](https://carbon-pulse.com/feed/) | Carbon trade | World | excluded | Subscription |
| [Business Daily Africa](https://www.businessdailyafrica.com/) | Business and finance | East Africa | excluded | Metered paywall |
| [Disrupt Africa](https://disrupt-africa.com/feed/) | Technology and AI | Africa | excluded | Not checked |
| [Google News RSS searches](https://news.google.com/rss/search?q=Africa+mining&hl=en) | Minerals and mining | World | excluded | Google terms; headlines belong to each publisher |
| [Reuters Africa](https://www.reuters.com/world/africa/) | Business and finance | Africa | excluded | Licensed news agency |
| [Bloomberg and Financial Times Africa](https://www.ft.com/world/africa) | Business and finance, Investment | Africa | excluded | Subscription |

## Keeping the list current

- When a feed stops updating (check `last_item`), set it to `active: false` and note why.
- Before switching a source on, record its licence, robots.txt result and `permitted_use`, and set `status` to `approved` or `summary_only`. The loader refuses an active source with any other status.
- Re-check terms every six months, and straight away after any complaint (24-hour takedown).
