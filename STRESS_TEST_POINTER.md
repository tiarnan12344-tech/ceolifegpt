# Overnight Stress-Test — High-Ticket Dropshipping Idea

**Date:** 27 May 2026
**Source:** Anthony Tambellini Instagram carousel (@anthonytambooo, 11 May 2026)
**Owner:** Tiarnan Nijs (CEO)

The full overnight stress-test deliverable lives in the sister repo:

- **Repo:** `tiarnan12344-tech/agentic-marketing-system`
- **Branch:** `claude/agentic-ecosystem-stress-test-hoQeG`
- **Folder:** `STRESS_TEST_OUTPUT/`

### What the four agents produced
| File | Brief |
|---|---|
| `01_market_viability.md` | Saturation, success rates, Tambellini credibility, hidden gotchas |
| `02_unit_economics.md` | Real margins, CAC at real CPCs, 12-mo P&L, FX/working-capital drag |
| `03_legal_ops.md` | Wayfair nexus, MAP enforcement, US entity, Form 5472, product liability |
| `04_ecosystem_fit.md` | Block-by-block audit of THIS repo + agentic-marketing-system; build plan |
| `CEO_REPORT.md` + `CEO_Stress_Test_Report.pdf` | Synthesis & decision recommendation |

### Why this repo matters for that report
`04_ecosystem_fit.md` is an audit of `autogpt_platform/backend/backend/blocks/` (the ~150 blocks shipping in this fork) to determine which dropshipping capabilities already exist and which would need to be built. Key gap: **no Shopify, Stripe, Google Ads, Google Merchant Center, Klaviyo, MAP-monitor, returns/RMA, or TaxJar blocks**. Salvage value of building those: **~70% reusable** across the operator's other products (HRC Poker, JobApply Ireland).

### Recommended next 4–6 weeks (touches this repo)
1. New blocks in `autogpt_platform/backend/backend/blocks/`:
   - `shopify/` (Admin API: products, inventory, orders)
   - `stripe/` (charge, capture, refund, dispute evidence)
   - `google_ads/` (campaign, ad-group, keyword, asset mutations)
   - `google_merchant_center/` (Content API + Shopping feed)
   - `klaviyo/` (flows + segments)
2. New AutoGPT graph templates in `autogpt_platform/graph_templates/`:
   - `supplier_research.json`, `shopify_listing.json`, `google_ads_campaign.json`,
     `fulfilment_check.json`, `map_compliance_audit.json`
