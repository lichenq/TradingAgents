# SourcingAgents Design: OPC Amazon US FBA Product Selection

**Date:** 2026-10-10  
**Status:** Draft for user review  
**Working name:** SourcingAgents  

## 1. Goal

Build a multi-agent product-selection system for a **one-person company (OPC)** doing **small-scale Amazon.com FBA** (self-inventory), inspired by TradingAgents (analysts → bull/bear debate → buyer → risk → portfolio manager).

**Phase 1 success criteria:** help reject bad SKUs and keep a reproducible deep-dive archive (roughly weekly cadence). The agent is **not** responsible for forcing a real purchase.

## 2. Constraints (locked)

| Item | Choice |
|------|--------|
| Marketplace | Amazon.com (US) primary |
| Fulfillment | Self-inventory FBA |
| Budget | ≤ CNY 20,000 per trial (default hard cap) |
| Entry mode | Deep-dive on a user-provided ASIN / competitor (`analyze` only) |
| Data (Phase 1) | Public Amazon page facts + user-supplied cost / differentiation assumptions; no paid tools required |
| Output | Two-layer: one-page actionable summary + full debate report |
| Kill rules | Default conservative light-capital package |
| Differentiation | User supplies hypothesis per ASIN; agents (esp. Bear) try to falsify it |
| Delivery form | Cursor/OpenClaw **Skill + non-interactive scripts** first; not inside the stock-trading runtime |

## 3. Architecture (Phase 1)

```text
brief (ASIN + cost + differentiation + budget)
        │
        ▼
1. Facts Intake     → verified_product_facts
        │
        ▼
2. Hard Gates       → fail: 放弃 + one-page veto (stop; no LLM debate)
        │ pass
        ▼
3. Analyst Team     → Demand/Competition, Review/Quality, Unit Economics, Ops Feasibility
        │
        ▼
4. Bull vs Bear     → structured debate (falsify differentiation / cost underestimation)
        │
        ▼
5. Buyer            → 上 / 观望补数据 / 放弃 + trial plan if 上
        │
        ▼
6. Risk → PM        → final decision
        │
        ▼
decision_summary.md + complete_report.md + JSON artifacts
```

### Mapping from TradingAgents

| TradingAgents | SourcingAgents |
|---------------|----------------|
| ticker + position context | ASIN + cost / differentiation / budget brief |
| verified_market_facts | verified_product_facts |
| Analysts | Four sourcing analysts |
| Bull / Bear | Bull / Bear (falsify differentiation) |
| Trader | Buyer |
| Risk + Portfolio Manager | Same finalization structure |
| `analyze` | Phase 1 only |
| `recommend` | Phase 2 |

## 4. Phased roadmap

### Phase 1 (this design / next implementation)

- Specified-ASIN deep dive, hard gates, analysts, debate, two-layer reports
- Skill + scripts; public page + user cost assumptions

### Phase 2 (data hardening + discovery)

| Capability | Purpose |
|------------|---------|
| Keepa auto-ingest | Price / BSR history into `verified_product_facts` |
| Recommend pool | Category / keyword scout → shortlist → feed Phase 1 `analyze` |

### Phase 3 (go-to-market after validation)

| Capability | Purpose |
|------------|---------|
| Ads coaching | Budget / structure advice from trial signals (no auto-spend) |
| Listing + A+ generation | Draft detail page and A+; imagery may use GPT image-class models; **human review before upload** |

**Explicitly out of roadmap:** auto purchase orders; auto-publish to Amazon (generate ≠ publish).

### Extension fields (Phase 1 defines names only)

- Phase 2: `keepa_price_history`, `keepa_bsr_history`, `est_monthly_sales`
- Phase 3: `listing_draft_ref`, `aplus_draft_ref`, `ads_plan_ref`

Phase 2/3 agents (names only in Phase 1): `Scout`, `Keepa Ingestor`, `Ads Coach`, `Listing/A+ Creative`.

## 5. Data contracts

### 5.1 Input `brief.json`

| Field | Required | Notes |
|-------|----------|-------|
| `asin` | yes | or `product_url` resolvable to ASIN |
| `marketplace` | no | default US marketplace id |
| `budget_cny` | no | default `20000` |
| `cost` | yes | see below |
| `differentiation_hypothesis` | no | empty ⇒ treat as no clear differentiation (stricter gates) |
| `notes` | no | free text |

**`cost` object** (default currency CNY; mark currency explicitly if USD):

| Field | Notes |
|-------|-------|
| `unit_purchase` | unit COGS |
| `moq` | used for first-order sizing |
| `packaging_per_unit` | packaging / accessories |
| `inbound_freight_per_unit` | inbound freight per unit; may set `estimated: true` |
| `other_per_unit` | other per-unit costs |
| `currency` | `CNY` / `USD` |

Missing critical cost fields ⇒ do **not** debate; decision `观望补数据` with a missing-field list.

### 5.2 `verified_product_facts`

Phase 1 sources:

- Public page: title, brand, category path, price, rating, review count, BSR if visible, variant summary
- User cost + differentiation (kept verbatim, `source: user`)
- Simple unit economics trial (price − estimated FBA fees − costs; fee marked `estimated`)

**Failure policy:** if critical public fields (price, review count) cannot be obtained ⇒ abort or `观望补数据`. **Never invent sales volume.**

### 5.3 Hard gates (default light-capital pack)

Checked in order. Any hit ⇒ `放弃`, one-page veto only, no analyst/debate spend.

| ID | Default rule |
|----|----------------|
| G1 | Estimated first order (goods + inbound + packaging) at MOQ / trial qty > `budget_cny` |
| G2 | After ads assumed at **25%** of price, estimated gross margin **< 15%** |
| G3 | High-risk category keywords (children, ingestible/drug-device-like skincare, plug/voltage-sensitive, obvious safety complaint types — editable list) |
| G4 | Brand registry / special certification required and brief does not claim readiness |
| G5 | No differentiation hypothesis **and** heuristic “strong head monopoly” (high rating + heavy review wall) ⇒ reject; if hypothesis present ⇒ pass to debate for falsification |

Persist `gate_result.json` (pass/fail + reason codes) for later threshold tuning.

### 5.4 Decision enum

Final decision is exactly one of: `上` | `观望补数据` | `放弃`.

If `上`, must include: suggested first-order units, target price band, budget split, 30-day validation metrics (stop rules).

## 6. Agents and debate

### 6.1 Analysts (after gates pass; Phase 1 default serial)

| Role | Mandate | Forbidden |
|------|---------|-----------|
| Demand & Competition | Demand signals, price band, density, readable meaning of BSR/review mass; whether differentiation is something buyers pay for | Invent monthly sales; claim “blue ocean” without facts |
| Review & Quality | 1–3★ themes, return risks, expectation gaps | Ignore concentrated complaint themes |
| Unit Economics | Unit P&L from verified costs + estimated fees; break-even units; max trial size in budget | Treat `estimated` as verified without labeling |
| Ops Feasibility | Dimensional weight, seasonality, variant complexity, light-capital ops | Assume a team / multi-warehouse setup |

Each report: lean (bullish/neutral/bearish) → 3–5 evidence bullets tied to facts fields → key unknowns → one-line stance on differentiation hypothesis.

### 6.2 Bull vs Bear (default 2 rounds: Bull→Bear→Bull→Bear)

- **Bull:** argue a ≤20k trial is justified.
- **Bear:** falsify first — fake differentiation, fee underestimation, moat, review bombs, inventory trap.
- Claims must cite analyst reports or `verified_product_facts`.
- `estimated` figures may be confidence-downgraded by Bear.
- Empty differentiation ⇒ Bull limited to execution/value angle; Bear favored by default.

**Research Judge** (quick model OK) writes consensus vs open disputes for Buyer.

### 6.3 Buyer → Risk → PM

- **Buyer:** decision + trial plan if `上`.
- **Risk:** may downgrade `上` → `观望补数据` / `放弃` when red lines or underestimation appear.
- **PM:** sole external final call; cannot override hard gates for “gut feel”.

## 7. Outputs

Directory: `results/{title}-{asin}-{date}/`

| Artifact | Purpose |
|----------|---------|
| `decision_summary.md` | One-page: verdict, why, budget split, next 3 actions, gaps, 30-day metrics |
| `complete_report.md` | Facts → gates → analysts → debate → Buyer/Risk/PM |
| `brief.json` | Input snapshot |
| `verified_product_facts.json` | Machine-readable facts |
| `gate_result.json` | Gate codes |
| `final_decision.json` | Stable schema for Phase 2 reuse |

Reports default to **Chinese**.

## 8. Delivery shape, errors, acceptance

### 8.1 Delivery

- Prefer **separate mini-project** (e.g. `~/projects/SourcingAgents`) plus a Cursor Skill entry that calls non-interactive `run.sh`.
- Do **not** embed into TradingAgents stock graph runtime.
- Example: `run.sh analyze --asin B0XXXX --brief path/to/brief.json --json`
- LLM: deep/quick split similar to TradingAgents (debate + PM deep; judge/summary quick).

### 8.2 Error / degrade

| Case | Behavior |
|------|----------|
| Invalid ASIN / critical public fetch fail | No debate; `观望补数据` or abort with missing list |
| Missing required cost | Same |
| Gate fail | Summary + `gate_result` only |
| Single analyst fail | Mark `degraded`; if economics or reviews core-fail ⇒ cannot emit `上` |
| LLM timeout / rate limit | Retry N times; persist partials; `观望补数据` |
| Absurd cost vs page price | Risk/PM must call out; no silent ignore |

Principle: **missing trusted facts > fabricated demand metrics.**

### 8.3 Phase 1 acceptance

1. Given brief ⇒ two Markdown layers + `final_decision.json`
2. Synthetic G1/G2 cases ⇒ skip debate, `放弃`, correct reason codes
3. Missing cost ⇒ `观望补数据`, no invented COGS
4. With differentiation hypothesis ⇒ Bear section attempts falsification
5. Reruns leave an auditable directory
6. Skill/README documents brief filling, how to read summary, and Phase 2/3 roadmap

**Not in Phase 1 acceptance:** real inventory purchase, recommend-pool hit rate, A+ image quality.

### 8.4 Cross-phase interfaces

- Keep `final_decision.json` / facts schema stable so Phase 2 scout only feeds ASINs (+ optional prefilled facts) into the same `analyze`
- Keepa fields are optional additions; decision enum unchanged
- Listing/A+/ads consume `上` packages; they do not rewrite gate logic

## 9. YAGNI boundaries (Phase 1)

Implement only the Phase 1 pipeline above. Phase 2/3 capabilities are specified for sequencing and schema hooks, not for Phase 1 code.
