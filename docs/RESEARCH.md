# PropertyPixel research

PropertyPixel tells whether a Sydney apartment building was built before 1990 from a photo of the whole building and from free public data. It runs on your own machine with no paid API calls.

Tested 14 December 2026 from a cloud container. Bot checks can differ from a home connection, so a site marked blocked here may still open in your own browser.

## Decision

Picked on 14 December 2026: backend A (OpenCLIP zero-shot) and source 1 (NSW ePlanning API with StrataHub). The Ollama engine was removed from the code.

## Part 1. Seven backends

| # | Backend | How it works | Cost to run | Needs training data | Tested here |
|---|---------|--------------|-------------|---------------------|-------------|
| 1 | **OpenCLIP zero-shot (Python, FastAPI)** | Compares the photo with text prompts that describe old brick flats and new builds. Optional reference photos sharpen it. | CPU, about 600 MB model, under a second a photo | No | Yes, 7 of 7 right |
| 2 | **Local vision LLM through Ollama (Python, FastAPI)** | Sends the photo to Qwen2.5-VL, Qwen3-VL or Gemma 3 running locally and asks for a JSON answer with a decade and a reason. | 8 GB+ RAM, 5 to 30 seconds a photo on CPU, much faster with a GPU | No | Code written, not run here |
| 3 | CLIP linear probe (scikit-learn) | Same CLIP image vectors, then a logistic regression trained on your own labelled photos. | CPU | Yes, about 100+ labelled photos | No |
| 4 | Fine-tuned CNN or ViT (PyTorch, timm) | Retrains ConvNeXt or EfficientNet on labelled photos. | GPU for training | Yes, several hundred labelled photos | No |
| 5 | CLIP in the browser (Transformers.js) | Runs the CLIP model inside the React app. No server at all. | First load downloads 150 MB+, slower on phones | No | No |
| 6 | CLIP on Node.js (onnxruntime-node, Express) | Backend 1 with a JavaScript server. | CPU | No | No |
| 7 | Hand-built image rules (OpenCV) | Brick colour share, window size, glass balustrade detection, then fixed rules. | Tiny | No, but slow to tune | No |

Left out because they cost credits or need a paid key: Google Vision, AWS Rekognition, Hugging Face hosted inference, OpenAI and Claude vision APIs.

### Shortlist

**A. OpenCLIP zero-shot with NSW records (Recommended).** Built and working in this repo. Your 4 old example photos scored 0.98 to 1.00. The 3 new buildings scored 0.00 to 0.02. It runs on a laptop CPU. Its weak spot is an unusual building the prompts don't describe, such as a 1980s rendered block. Reference photos in `backend/examples/old` and `backend/examples/new` fix most of those cases, and a few dozen photos are enough to help.

**B. Local vision LLM through Ollama.** It gives a reason in words and a decade guess, which is easier to trust. It is slower, needs a stronger machine and can give a different answer on a rerun. It was not tested and is not in the code.

## Part 2. Public sources for photos and data

Each source was fetched with a normal browser user agent. "Blocked" means a captcha, a bot challenge or a refusal came back.

| # | Source | What it has | Result |
|---|--------|-------------|--------|
| 1 | **NSW ePlanning API** (api.apps1.nsw.gov.au) | Address to property id, lot and plan numbers (SP or DP), zoning | Open, JSON, no key |
| 2 | **NSW Spatial Services StrataHub** (portal.spatial.nsw.gov.au) | Strata plan registration date and lot count | Open, JSON, no key |
| 3 | **NSW Historical Imagery tiles** (portal.spatial.nsw.gov.au/tileservices) | Aerial photos from 1943 to 2005. Marrickville has 1943, 1955, 1971, 1975, 1982, 1986, 1991, 1994, 1996, 1998, 2004 and 2005 | Open, no key, CC BY 4.0 |
| 4 | SIX Maps NSW_Imagery (maps.six.nsw.gov.au) | Current aerial photo, cadastre | Open, no key |
| 5 | OpenStreetMap Nominatim | Geocoding | Open, 1 request a second limit. Found only the street for Bayley Street |
| 6 | OpenStreetMap Overpass | Building footprints, sometimes levels or start date | Main server timed out, mirror returned an error |
| 7 | Mapillary | Street level photos | Free, needs a free access token. No captcha. Not tested without a token |
| 8 | Wikimedia Commons geosearch | Geotagged photos | Open but almost nothing near these addresses |
| 9 | NSW Valuer General bulk sales data | Sale history | Blocked (Cloudflare challenge) |
| 10 | NSW State Heritage Inventory | Heritage listings | Blocked (403) |
| 11 | domain.com.au | Listing photos and data | Blocked (403) |
| 12 | realestate.com.au | Listing photos and data | Blocked (429) |
| 13 | property.com.au | Property history | Blocked (429) |
| 14 | allhomes.com.au | Listings | Blocked (403) |
| 15 | onthehouse.com.au | Property history | Blocked (Incapsula) |
| 16 | propertyvalue.com.au | Property history | Blocked (Incapsula) |
| 17 | homely.com.au | Listings | Blocked (Cloudflare challenge) |
| 18 | rent.com.au | Rental listings | Blocked (Cloudflare challenge) |
| 19 | auhouseprices.com | Sold prices | Blocked (Cloudflare challenge) |
| 20 | microburbs.com.au | Suburb data | Blocked (Cloudflare challenge) |
| 21 | ratemyagent.com.au | Agent sales | Blocked (DataDome captcha) |
| 22 | view.com.au | Listings | First request opened, the second was blocked (CloudFront 403) |
| 23 | realestateview.com.au | Listings | Gone (410) |
| 24 | soho.com.au (now soho.ai) | Listings | Opens with no challenge. I couldn't confirm the listing page addresses |
| 25 | oldlistings.com.au | Past listings | Home page opens. Listing pages not tested |

Every major listing portal blocks automated access. So the app takes the photo as an upload or an image link, and pulls the age evidence from NSW government data.

### What the NSW records say about your 7 buildings

| Address | Plan | Registered | App verdict |
|---------|------|------------|-------------|
| 5/20 Bayley Street Marrickville | SP11661 | 21 January 1977 | Pre-1990 (98%) |
| 22/19 Pile Street Marrickville | SP8904 | 11 November 1974 | Pre-1990 (98%) |
| 5/480 Illawarra Road Marrickville | SP4503 | 17 February 1970 | Pre-1990 (98%) |
| 26/324B Marrickville Road Marrickville | SP37933 | 19 November 1990 | Pre-1990 (95%) |
| 402/28 Cliff Road Epping | SP101810 | 27 August 2020 | Post-1990 (5%) |
| 14/10-14 Hazlewood Place Epping | SP94841 | 22 December 2016 | Post-1990 (6%) |
| 304/250 Wardell Road Marrickville | SP110466 | 22 May 2026 | Post-1990 (5%) |

A strata plan can only be registered once the building stands, so a date before 1990 settles it. A later date is weaker evidence. 324B Marrickville Road was registered in late 1990 but looks like a 1960s block, which fits a strata conversion. The photo carries that case.

### Shortlist

1. **NSW ePlanning API with StrataHub (Recommended).** Free, open JSON, covers every strata building in NSW and gave the right answer for 6 of your 7 buildings without a photo.
2. **NSW Historical Imagery.** Free aerial photos back to 1943. If the footprint is there in 1971 or 1986, the building is old. The app shows these as a strip for you to check by eye. Reading them automatically is a later step.
3. **Mapillary.** The only free source of street level building photos I found without a captcha. It needs a free account token and its coverage of side streets is patchy. I haven't tested it yet.

## Sources

- [NSW strata search](https://www.nsw.gov.au/housing-and-construction/strata/strata-search)
- [Spatial Services aerial and historical imagery](https://www.spatial.nsw.gov.au/products_and_services/aerial_and_historical_imagery)
- [Historical Imagery 1979 dataset](https://data.nsw.gov.au/data/dataset/d6ebb4a3-ba7d-41a6-8d01-a178123f8a27)
- [OpenHistoricalMap Sydney project (tile endpoints and licence)](https://wiki.openstreetmap.org/wiki/OpenHistoricalMap/Projects/Sydney)
- [NSW Imagery Theme REST service](https://portal.spatial.nsw.gov.au/server/rest/services/NSW_Imagery_Theme/MapServer)
- [Ollama Qwen3-VL](https://registry.ollama.ai/library/qwen3-vl)
- [PhotoPrism vision model comparison](https://docs.photoprism.app/developer-guide/vision/model-comparison/)
