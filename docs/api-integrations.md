# External APIs: cost-benefit analysis, technical profiles and the dummy-API hub

*Scope: every API named in the earlier planning chat (37 entries, grouped as in that chat). Prices and terms were checked against public pages in late 2026. Where a figure could not be confirmed it says **verify**. Latency, jitter and failure figures marked **assumed** are engineering assumptions, because no provider publishes them for the tiers we would use. They are the values the dummy APIs reproduce.*

---

## 1. The answer in one table

| | Count | Which |
|---|---|---|
| APIs in the list | **37** | §3 |
| Possible to integrate | **31** | every entry except the 6 with no usable API |
| **Integrated in the product today**, each behind a dummy that behaves like the real API | **31** | all of them: the 11 below plus the 20 of the second wave (Connected services screen, `api/app/services/connectors.py`, `api/app/routers/connected.py`, `mockapis/hub/extra.py`) |
| No usable API, whatever the budget | **6** | Grid-India, MERIT / Vidyut PRAVAH, Agmarknet (data.gov.in), FSSAI FoSCoS, Verra / Gold Standard registries, CCTS / India REC registry |
| **Tier 1: go live now** (first wave) | **11** | Open-Meteo, NASA POWER, Electricity Maps, Climatiq, IEX member API, DISCOM smart-meter HES, OpenADR 3, WhatsApp Cloud API, GSTIN + Udyam (Cashfree), reference FX rate, Modbus/MQTT gateway |
| **Tier 2: go live at pilot**, when a paying pilot or licence justifies the cost or paperwork | **10** | Solcast, WattTime, Bhashini, GST e-invoice / e-way bill, Account Aggregator, Carbonmark, IMD, CEA data API, document OCR (Document AI / Textract / Azure), lab LIMS |
| **Tier 3: keep optional**: integrated, but redundant, low value or blocked by partnership, so not worth paying for yet | **10** | PXIL / HPX, Carbon Interface, Schneider EcoStruxure, OPC UA, AWS IoT / Azure IoT Hub, Claude vision, ULIP, MCA data, OCEN, GS1 DataKart |

The tiers now set the order in which to switch each dummy to its live service; every one of the 31 already works end-to-end against its dummy.

**Scope advice in one line:** expand into what the grid and the MSME's own paperwork already produce (exchange prices, smart meters, DR calls, GST and e-way bills, WhatsApp). Don't spend on more carbon-factor or weather vendors (one of each is enough) or on registries that have no API yet.

---

## 2. How to read the ratings

- **Accessibility**
  - **Open**: no key.
  - **Key**: self-serve sign-up.
  - **Licence / partner**: contract, membership, approval or utility cooperation.
  - **No API**: portal, PDF or dashboard only.
- **Cost**: the published list price where one exists, with its source. "Not published" means the vendor quotes on request.
- **Advantage**: what the API does better than the alternative we would otherwise use.
- **Benefit**: what it changes for CarbonKhata's users: the plant, the OEM or brand, the cluster, or the judges.
- **Verdict**: the tiers from §1.

---

## 3. Cost-benefit, API by API

### 3.1 Power market and grid

| # | API | Accessibility | Cost | Advantage | Benefit to CarbonKhata | Verdict |
|---|---|---|---|---|---|---|
| 1 | **IEX member API** (DAM, G-DAM, RTM) | Licence: members only. IEX's API covers order placement, trade data and real-time monitoring for iDAM/RTM; more than 10 members, including 5 DISCOMs, have integrated [IEX-tech] | No API fee published. Access comes through a trading member, whose margin on traded energy is the real cost (**verify** with the trader) | The only source of the cleared prices the pool actually pays | The EMS plans each 15-minute block on real prices. The cluster pool's bid book becomes executable | **Tier 1**: integrated through the trading-member route; the dummy uses an **assumed** schema |
| 2 | PXIL / HPX | Licence: members | Not published | A second price reference | Small: IEX clears most Indian exchange volume, so a second exchange adds little to an MSME pool | **Tier 3** |
| 3 | CEA data API | Open or key (**verify**: CEA lists an API for installed capacity) | Free | Official capacity by state and source | Context charts only. The BRSR factor comes from CEA's annual CO₂ baseline database, a published file and not an API | **Tier 2**: cheap, low value |
| 4 | Grid-India data | **No API**: daily PSP reports as PDF [Grid-India PSP] | Free | Official frequency, demand and RE share | The frequency signal is already measured at the plant's own incomer meter, which is better and needs no API | **No API** |
| 5 | MERIT / Vidyut PRAVAH | **No API found**: public dashboards (**verify**) | Free | Merit-order and state availability | Nice-to-have context | **No API** |
| 6 | **DISCOM smart meter (HES)** | Licence or utility. India's AMI design is meter (DLMS, IS 15959) → DCU → head-end system → MDM over IEC 61968, with no consumer REST API defined [CEA-AMI]. Access needs the DISCOM or AMISP to expose one | Not published; per-utility agreement | A utility-grade, tamper-evident, billing-grade reading | The ledger's electricity line becomes the DISCOM's own number. This replaces bill photos, as you decided | **Tier 1**: the dummy uses an **assumed** REST shape with real OBIS codes |
| 7 | **OpenADR 3** (DR standard) | Open standard (free OpenAPI spec [OpenADR3]). Works only where the DISCOM runs a VTN | Free spec. The DISCOM bears the VTN cost | Automatic DR calls instead of SMS or phone, so the response is measurable and paid | The DR call from the demo controls now reaches the EMS over OpenADR, and the EMS responds within one poll (3 s) | **Tier 1** |

### 3.2 Weather and solar

| # | API | Accessibility | Cost | Advantage | Benefit | Verdict |
|---|---|---|---|---|---|---|
| 8 | **Open-Meteo** | Open: no key on the free tier, which is **non-commercial** with no uptime guarantee [Open-Meteo pricing] | Free for non-commercial use. Commercial plans are paid (**verify** the current price) | Free, fast, simple columnar JSON | The 48-hour solar forecast drives battery reserve planning | **Tier 1**. Commercial deployment needs the paid plan |
| 9 | **NASA POWER** | Open: no key, no fixed published rate limit (heavy use is throttled) [NASA POWER] | Free | 20+ years of satellite irradiance for any point | Rooftop sizing and an expected-yield check per plant; shown on the Energy screen | **Tier 1** |
| 10 | IMD APIs | Key: registration, with IP whitelisting reported (**verify**) | Free (**verify**) | Official heatwave and rain alerts | Heat-stress alerts for workers and compressors | **Tier 2** |
| 11 | Solcast | Key. Hobbyist tier: 10 calls a day, personal use only. Commercial plans by quote [Solcast KB] | Commercial: quote | Bankable 5–15-minute forecasts | Better intraday RTM bids once the pool trades real volume | **Tier 2**: when the pool trades |

### 3.3 Carbon factors

| # | API | Accessibility | Cost | Advantage | Benefit | Verdict |
|---|---|---|---|---|---|---|
| 12 | **Electricity Maps** | Key. Free tier is personal and non-commercial, with limited zones. Commercial plans have a 14-day trial [EMaps pricing] | Commercial from about **€4,500 a year per signal** (pricing calculator; **verify** for the India zones) | Live and historical grid gCO₂/kWh for Indian regions (5 India zones) | Shows the hour-by-hour carbon benefit of load shifting. BRSR still uses the CEA factor | **Tier 1**. Pay only when customers want hourly (24/7) carbon claims |
| 13 | WattTime | Key. India is covered in API v3 through a modelled signal. Full data needs a licence. Limit 3,000 requests per 5 min [WattTime] | Free tier limited; licence by quote | Marginal emissions, the right signal for "when to run" | Overlaps Electricity Maps. Pick one | **Tier 2** (alternative to #12) |
| 14 | **Climatiq** | Key. Free plan about 250 calls a month, non-commercial, and suspended over quota [Climatiq pricing] | Data Pro about **€250 a month** (**verify**) | Large curated factor library, including CEA plant-level and CBAM factors | Cross-checks our own factor library and CBAM numbers | **Tier 1** as a cross-check only. Never the source of a ledger number |
| 15 | Carbon Interface | Key (**verify** that the service is still maintained) | Free tier | Travel and freight factors | Redundant with Climatiq and our own library | **Tier 3** |

### 3.4 Plant data

| # | API | Accessibility | Cost | Advantage | Benefit | Verdict |
|---|---|---|---|---|---|---|
| 16 | **Modbus TCP / MQTT** (protocols) | Open protocols. Needs a gateway on site | Gateway hardware only | Reads PowerLogic and EasyLogic meters directly | Already the product's ingest path (MQTT, or HTTP in no-Docker mode) | **Tier 1** (already built) |
| 17 | Schneider EcoStruxure (PME, Resource Advisor) | Partner or customer | Licence | Plants that already run it | Redundant where we read the meters directly (#16). Partnership-gated | **Tier 3** |
| 18 | OPC UA | Open protocol | Free | Machine states from PLCs | Few small MSME plants have OPC UA PLCs. Meter signatures already infer the states | **Tier 3** (per plant, later) |
| 19 | AWS IoT Core / Azure IoT Hub | Key: pay as you go | Usage-based (**verify**) | Fleet scale | Unneeded below a few hundred plants. Our MQTT broker suffices | **Tier 3** |

### 3.5 Capture and language

| # | API | Accessibility | Cost | Advantage | Benefit | Verdict |
|---|---|---|---|---|---|---|
| 20 | Claude vision | Key | Per token | Reads any photo | You chose smart meters over photo reading. Keep as a fallback for plants without smart meters | **Tier 3** (parked) |
| 21 | Document AI / Textract / Azure Document Intelligence | Key | Per page (**verify**) | Bulk bill and certificate parsing | Useful for mill test certificates at scale | **Tier 2** |
| 22 | **WhatsApp Cloud API** | Key + Meta business verification | Per-message pricing since 1 Jul 2025. **Service replies inside the 24-hour window are free**. India utility about ₹0.115 and marketing about ₹0.78–0.86 per message (sources conflict; rates were revised in 2026) [Meta pricing] | The app operators already use | Operators send slips and entries on WhatsApp. Our replies are service messages, so they cost **nothing** | **Tier 1** |
| 23 | Bhashini | Key: registration plus DIBD approval; commercial use needs approval [Bhashini] | Unclear (**verify**) | Indian-language speech and translation | Hindi voice notes to register entries | **Tier 2** |

### 3.6 Supplier identity, tax and logistics

| # | API | Accessibility | Cost | Advantage | Benefit | Verdict |
|---|---|---|---|---|---|---|
| 24 | **GSTIN + Udyam check** (Cashfree; Setu and Masters India are alternatives) | Key: business KYC with the provider | Per call, not published. Benchmark **≈ ₹5 per call** (GSTZen) [GST pricing]. Cashfree states an average response under 1 s | Authoritative legal name, status and address | Onboarding fills in from the GSTIN. Fake or cancelled suppliers are caught | **Tier 1** |
| 25 | GST e-invoice / e-way bill | Licence: through a GSP, or direct after one-time portal enablement. 6-hour token, IP whitelisting [e-way bill] | GSP fees (**verify**) | Every steel receipt and dispatch is already reported here | **Removes manual entry of material receipts**: the most underrated item on the list | **Tier 2**: first after Tier 1 |
| 26 | ULIP | Registration (government platform) | Free (**verify**) | Vehicle data | Transport emissions are minor for these plants | **Tier 3** |
| 27 | MCA company data | Through paid providers | Per call | Director and company checks | GSTIN already covers identity | **Tier 3** |

### 3.7 Finance

| # | API | Accessibility | Cost | Advantage | Benefit | Verdict |
|---|---|---|---|---|---|---|
| 28 | Account Aggregator | Licence: an FIU registered on the AA network [Sahamati] | Sahamati fee schedule. A third-party estimate (not official) puts it at about ₹5–15 per consent and per fetch | Consent-based bank and GST data for lenders | The green-loan story: a lender sees verified savings plus financials | **Tier 2** |
| 29 | OCEN | Lender partners | Partner | Embedded credit | Depends on lenders adopting it | **Tier 3** |
| 30 | **Reference FX rate** | Open. RBI and FBIL publish no API, so we use ECB reference rates through Frankfurter [Frankfurter] | Free | Daily EUR→INR for CBAM files | CBAM exports show the rate and its date | **Tier 1** |

### 3.8 Carbon markets and registries

| # | API | Accessibility | Cost | Advantage | Benefit | Verdict |
|---|---|---|---|---|---|---|
| 31 | Verra / Gold Standard registries | **No official public API**: web search and exports (**verify**) | Free | Credit serial checks | Manual check suffices at our volume | **No API** |
| 32 | CCTS / India REC registry | **No public API**. Grid Controller of India runs the registry and BEE administers the scheme; first trading is expected around Mar–Apr 2027 [CCTS] | n/a | The future Indian credit market | Revisit once the registry publishes an API | **No API** (yet) |
| 33 | Carbonmark | Key | Fees on trades (**verify**) | Price discovery for voluntary credits | Only matters once the cluster has credits to sell | **Tier 2** |

### 3.9 FMCG batch tracing

| # | API | Accessibility | Cost | Advantage | Benefit | Verdict |
|---|---|---|---|---|---|---|
| 34 | GS1 India DataKart / Digital Link | Membership | Membership fee | Standard product master and QR | Our batch QR already works. GS1 is for brands that mandate it | **Tier 3** |
| 35 | FSSAI FoSCoS | **No public API found**: public lookup only (**verify**) | Free | Licence check | Manual check at onboarding | **No API** |
| 36 | Agmarknet (data.gov.in) | **No API**: data.gov.in states "API for this resource does not exist" for the daily commodity price dataset [Agmarknet]. The earlier chat's claim was wrong | Free | Ingredient prices | Nice-to-have | **No API** |
| 37 | Lab systems (LIMS) | Per-lab integration (CSV or vendor API) | Per lab | Test results straight into the batch record | Real value for Annapurna-type plants | **Tier 2** (per customer) |

---

## 4. What Tier 1 costs to run for real

| API | Pilot (1 plant) | Cluster (50 plants) | Note |
|---|---|---|---|
| Open-Meteo | Paid commercial plan (**verify**) | Same plan | One call an hour per site |
| NASA POWER | ₹0 | ₹0 | Called once a week per site, then cached |
| Electricity Maps | €0 (CEA factor) → about €4,500 a year when hourly carbon is sold | Same, one zone | Optional: the product works on the CEA factor |
| Climatiq | about €250 a month (**verify**) | Same | Cross-check only. Can be dropped |
| IEX via trading member | Trader margin on traded kWh | Same | Not an API fee. It is the price of exchange access |
| Smart-meter HES | Per DISCOM agreement | Same | The main dependency on the utility |
| OpenADR 3 | ₹0 | ₹0 | The DISCOM runs the VTN |
| WhatsApp | ≈ ₹0: every reply is a service message | ≈ ₹0 + verification | Business-initiated templates are charged per message |
| GSTIN / Udyam | ≈ ₹5 per check | ≈ ₹250 for 50 suppliers | One-off per supplier, plus periodic re-checks |
| FX (ECB) | ₹0 | ₹0 | |
| Modbus/MQTT | Gateway hardware | Same per plant | Already in the plan |

**Cost-benefit verdict.** The mandatory recurring spend for Tier 1 is small: the Open-Meteo commercial plan plus per-call KYB. The large items are optional: Electricity Maps and Climatiq. The real gatekeepers are not money but **access**: the DISCOM's HES and VTN, and an IEX trading member. That is why the dummies matter: the product is ready the day access is granted.

---

## 5. How the product calls external APIs

One client (`api/app/services/integrations.py`) wraps every provider. It applies:

- **Timeout** per provider: 6–25 s.
- **Retries**: up to 2, with exponential backoff that honours `Retry-After` on 429 and 5xx.
- **Circuit breaker**: after 3 consecutive failures, calls fail instantly for 60 s instead of piling up.
- **Last-good cache**, with a TTL per provider (forecast 1 h, NASA 7 days, FX 6 h, grid carbon 15 min).
- **Fallback**: a modelled value marked `simulated` or `fallback`, so the EMS, onboarding and CBAM never stop.
- **Telemetry**: p50, p95, jitter (mean |Δ| between consecutive calls), success rate, last error and mode (`mock` or `live`). This is shown in **Data sources & APIs**, where each provider has a **Test now** button.

No number in the ledger comes from an external API except the smart-meter reading, which is the meter itself. Climatiq is a cross-check. Exchange prices feed decisions; costs are posted from the plant's own meter readings and the decisions taken.

---

## 6. Technical profile of each integrated API, and how the dummy imitates it

Latency is the round trip for a client in India. **Jitter** is the mean absolute difference between consecutive latencies. **Failure per request** is 5xx plus timeouts.

| Provider | Format returned | Auth | Published facts | p50 / p95 / p99 (ms) | Jitter | Failure per request | Rate limit (dummy) |
|---|---|---|---|---|---|---|---|
| Open-Meteo | JSON, columnar: `hourly.time[]`, `hourly.<var>[]`, `hourly_units`. Error 400 `{"error":true,"reason"}` | none | Free tier non-commercial, no service guarantee | 180 / 650 / 1,106 **assumed** | ≈205 ms | 0.5 % **assumed** | 600 per min |
| Electricity Maps v3 | JSON per zone `{zone, carbonIntensity, datetime, updatedAt, isEstimated, …}`; history = 24 hourly points | `auth-token` header | Free tier personal and limited zones; schema per docs (docs blocked our fetch: **verify** field names) | 220 / 800 / 1,365 **assumed** | ≈252 ms | 0.8 % | 30 per min |
| IEX member API | **Assumed**: `{market, deliveryDate, currency, unit:"Rs/MWh", region, publishedAt, blocks:[{block 1–96, timeSlot, purchaseBidMW, sellBidMW, mcvMW, mcpRsMWh}]}` | Bearer | Members only; no public schema | 120 / 450 / 778 **assumed** (member link) | ≈143 ms | 0.8 % | 120 per min |
| Smart-meter HES | **Assumed** REST: `{meterId, readAt, registers:[{obis, name, value, unit, scaler}], communication}` with real OBIS codes (1.0.1.8.0.255 = import kWh) | Bearer | AMI chain DLMS → DCU → HES → MDM [CEA-AMI] | 900 / 3,500 / 6,141 **assumed** (RF mesh to DCU) | ≈1,115 ms | 3 % | 60 per min |
| Cashfree GSTIN v2 / Udyam | GSTIN: `reference_id, GSTIN, legal_name_of_business, trade_name_of_business, gst_in_status, date_of_registration, constitution_of_business, taxpayer_type, nature_of_business_activities, principal_place_address, principal_place_split_address, valid, message`. Errors `{type, code, message}`. Udyam: `status` SUCCESS / UDYAM_NOT_FOUND / UDYAM_IS_CANCELLED; duplicate `verification_id` → 409 | `x-client-id` + `x-client-secret` | Average response under 1 s (Cashfree) | 650 / 2,400 / 4,122 **assumed** (mean ≈890 ms, consistent) | ≈758 ms | 1.5 % | 60 per min |
| OpenADR 3 VTN | JSON per the OpenADR 3 OpenAPI: `programs`, `events` (`intervalPeriod{start,duration:"PT45M"}`, `intervals[].payloads[]`), `reports`; RFC 7807 problem errors | OAuth2 client credentials → Bearer | Spec is public [OpenADR3]. VTN latency depends on the utility | 150 / 500 / 823 **assumed** | ≈155 ms | 0.7 % | 240 per min |
| NASA POWER | GeoJSON Feature: `properties.parameter.ALLSKY_SFC_SW_DWN.{JAN…DEC, ANN}` (climatology) or `{YYYYMMDD: value}` (daily); fill value −999 | none | Free; throttled under load; latency not documented | 1,800 / 6,500 / 11,060 **assumed** (slow, batch-oriented service) | ≈2,046 ms | 3 % | 30 per min |
| WhatsApp Cloud API | Send → `{messaging_product, contacts[], messages[{id:"wamid…"}]}`. Inbound = webhook signed with `X-Hub-Signature-256` (HMAC-SHA256 of the body with the app secret). Media: `GET /{media-id}` → `{url, mime_type, sha256, file_size, id}`; **the URL expires in 5 min** and the download needs the Bearer token | Bearer | Per-message pricing; webhook format and media flow per Meta docs [Meta webhooks, Meta media] | 300 / 1,100 / 1,884 **assumed** | ≈347 ms | 0.7 % | 80 per second |
| FX (Frankfurter / ECB) | `{amount, base, date, rates:{INR}}` | none | Daily ECB reference rate, working days only | 200 / 700 / 1,176 **assumed** | ≈219 ms | 0.5 % | 120 per min |
| Climatiq | `{co2e, co2e_unit:"kg", co2e_calculation_method, emission_factor{activity_id, source, year, region, …}, constituent_gases{…}}`. Errors `{error, error_code, message}` | Bearer | Free plan about 250 calls a month; Energy v1 endpoints reportedly deprecated July 2026 | 350 / 1,200 / 1,999 **assumed** | ≈374 ms | 0.8 % | 60 per min |

**Why these assumptions.** Simple JSON services on global CDNs (Open-Meteo, FX, OpenADR) answer in a few hundred ms from India with a long tail. KYB providers call the GST network behind them, so they are slower and more variable. A head-end system wakes a meter over RF mesh through a data concentrator, so seconds and ~3 % failed reads are normal. NASA POWER computes from a large archive and is known to be slow. Latency is modelled as **lognormal** with σ = ln(p95/p50)/1.645, which gives the long right tail real APIs show.

**Downtime.** None of these providers publishes an SLA for the tier we would use (free tiers explicitly have none). Planned maintenance and outages are therefore modelled as switches in the dummy (below), and the product is tested to survive them.

---

## 7. The dummy-API hub (runs on the same laptop)

`python -m mockapis.hub.main` serves on **:9000**. `scripts\dev.ps1` starts it automatically.

- **Same paths and formats as the real providers.** For example:
  - `/open-meteo/v1/forecast`
  - `/electricitymaps/v3/carbon-intensity/latest`
  - `/cashfree/verification/gstin`
  - `/openadr/openadr3/3.0.1/events`
  - `/whatsapp/v21.0/{phone-number-id}/messages`

  Going live only changes the base URL and key.
- **Same rules:**
  - auth headers are checked, with the provider's own error body on failure;
  - per-key rate limits return **429 with `Retry-After`**;
  - GSTIN check digits are validated;
  - Udyam duplicates return 409;
  - WhatsApp media URLs expire after 5 minutes;
  - webhooks are HMAC-signed;
  - only the DISCOM role may create OpenADR events.
- **Same behaviour:** latency, jitter and failure rates follow §6.
- **Linked to the demo:**
  - Exchange prices are the same seeded draws as the EMS model, so the 19.2 % saving and the −66.2 % evening cut stay identical.
  - The HES reads the simulator's incomer register, which accumulates import kWh.
  - "DISCOM DR call" on the demo controls is posted to the OpenADR VTN.
- **Control room: `http://<laptop>:9000/_admin`**
  - Shows live p50, p95, jitter, errors and 429s per provider.
  - **Outage**, **Slow ×5**, **Error burst 40 %**, **Maintenance 10 min** and **Reset** buttons.
  - A request log.

  Use it to show that the plant keeps running when a provider fails: Data sources shows "down · fallback", and the screens keep their last good value.
- **WhatsApp simulator: `http://<laptop>:9000/_whatsapp`** (opens on a phone too). Choose the sender:
  - Ramesh is the operator.
  - Priya is the ESG custodian.
  - An unknown number is refused.

  Then type `DIESEL 40 CH-2291`, or attach a photo with the slip number as the caption. CarbonKhata verifies the signature, posts the entry with the same hold rules as the app or saves the photo in `captures\`, and replies in the chat.

### Switching a provider to the real service

Edit `.env` and restart:

```
OPEN_METEO_URL=https://api.open-meteo.com/v1
ELECTRICITYMAPS_URL=https://api.electricitymap.org/v3
ELECTRICITYMAPS_API_KEY=<your key>
```

A provider with a real URL but no key shows **needs key** and uses its fallback. It is never sent the dummy's key.

For WhatsApp, also point the Meta app's webhook to `https://<public host>/api/v1/integrations/whatsapp/webhook`. Use the verify token `WHATSAPP_VERIFY_TOKEN`, and map operator numbers to users in `WHATSAPP_SENDERS`.

---

## 8. Not verified (check before quoting)

- **Unpublished prices:** Open-Meteo commercial, Solcast commercial, WattTime licence, Cashfree and Setu per-call, Bhashini, GSP fees, Carbonmark fees.
- **Figures from secondary or conflicting sources:**
  - Electricity Maps "≈ €4,500 a year per signal" (pricing calculator; terms change);
  - Climatiq Data Pro "≈ €250 a month";
  - WhatsApp India per-message rates (sources disagree after the 2026 revision);
  - the AA per-fetch estimate (third party, not Sahamati).
- **Schemas we could not read or that are not public:**
  - the Electricity Maps field list (docs refused automated access);
  - the IEX member API;
  - the smart-meter HES REST shape;
  - India zone codes in Electricity Maps.

  The dummies follow the closest documented equivalents.
- **Claims to confirm:**
  - e-way bill turnover thresholds (₹5 cr vs ₹10 cr in different sources);
  - IMD registration terms;
  - whether CEA's data API is current;
  - FSSAI and the Verra / Gold Standard registries having no API;
  - Carbon Interface still being maintained.
- **All latency, jitter and failure figures in §6 marked "assumed"** are engineering estimates.

## 9. Sources

- [IEX-tech] IEX, Exchange trading technology: https://www.iexindia.com/technology/exchange-trading
- [Grid-India PSP] Grid-India daily PSP report (example): https://report.grid-india.in/ReportData/Daily%20Report/PSP%20Report/2022-2023/June%202022/11.06.22_NLDC_PSP.pdf
- [CEA-AMI] CEA, AMI Interoperability Report (2025): https://cea.nic.in/wp-content/uploads/dp_t/2025/01/AMI_Interoperability_Report__Final-3.pdf
- [OpenADR3] OpenADR Alliance, OpenADR 3.0: https://www.openadr.org/openadr-3-0 · spec listing: https://apis.io/apis/openadr-alliance/openadr-3-api/
- [Open-Meteo pricing] https://open-meteo.com/en/pricing · docs: https://open-meteo.com/en/docs
- [NASA POWER] https://power.larc.nasa.gov/docs/services/api/temporal/daily/ · FAQ: https://power.larc.nasa.gov/docs/faqs/solar/
- [Solcast KB] https://kb.solcast.com.au/home-hobbyists-faqs · https://solcast.com/pricing/live-and-forecast
- [EMaps pricing] https://www.electricitymaps.com/pricing-calculator · API: https://www.electricitymaps.com/platform/api · docs: https://portal.electricitymaps.com/docs
- [WattTime] https://docs.watttime.org · coverage: https://watttime.org/news-and-insights/the-methodology-behind-our-latest-global-data-expansion/
- [Climatiq pricing] https://www.climatiq.io/pricing · billing: https://www.climatiq.io/docs/guides/account-setup/plans-billing-and-invoices
- [Meta pricing] https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing · rate card (Jul 2025): https://www.salesforce.com/en-us/wp-content/uploads/sites/4/WhatsApp_Business-Messaging-WhatsApp-Rate_Card_Jul_1_2025-to-Jul-31-2025.pdf
- [Meta webhooks] https://developers.facebook.com/documentation/business-messaging/whatsapp/webhooks/reference/messages/image.md
- [Meta media] https://developers.facebook.com/documentation/business-messaging/whatsapp/business-phone-numbers/media.md
- [Bhashini] https://bhashini.gitbook.io/bhashini-apis/
- [GST pricing] Cashfree GSTIN v2: https://www.cashfree.com/docs/api-reference/vrs/v2/gstin/verify-gstin · Udyam: https://www.cashfree.com/docs/api-reference/vrs/v2/udyam/verify-udyam · GSTZen: https://www.gstzen.in/?p=3321 · Setu: https://docs.setu.co/data/gst
- [e-way bill] https://www.mastersindia.co/blog/e-invoicing-api-integration-modes/ · https://www.cygnet.one/topic/eway-bill-api-erp-integration-logistics-automation/
- [Sahamati] https://sahamati.org.in/faq/ · https://developer.sahamati.org.in/
- [Frankfurter] https://api.frankfurter.app
- [CCTS] https://www.spglobal.com/energy/en/news-research/latest-news/energy-transition/111226-interview-indian-industries-show-uneven-carbon-market-readiness-first-trading-by-march-april-2027
- [Agmarknet] https://www.data.gov.in/resource/variety-wise-daily-market-prices-data-commodity
