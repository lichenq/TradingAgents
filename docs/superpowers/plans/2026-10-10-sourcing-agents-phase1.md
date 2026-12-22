# SourcingAgents Phase 1 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ship a Skill + non-interactive script pipeline that deep-dives one Amazon US ASIN for OPC light-capital FBA and emits a two-layer Chinese decision report with stable JSON artifacts.

**Architecture:** Sequential Python pipeline (no LangGraph): load/validate `brief.json` → build `verified_product_facts` (public fetch + user costs) → deterministic hard gates → (on pass) LLM analysts → bull/bear debate → buyer → risk → PM → write `decision_summary.md` / `complete_report.md` / JSON. Phase 2/3 capabilities are schema hooks only.

**Tech Stack:** Python 3.12, `uv` or pip + `pyproject.toml`, `httpx`, `beautifulsoup4`, `pydantic` v2, `pytest`, OpenAI-compatible LLM client via env vars, bash `run.sh`.

**Spec:** `docs/superpowers/specs/2026-10-10-sourcing-agents-design.md` (in TradingAgents worktree `docs/sourcing-agents-design`; copy or symlink into the new repo as `docs/design.md` during Task 1).

## Global Constraints

- Marketplace default: Amazon.com (US); fulfillment: self-inventory FBA.
- Default budget cap: `budget_cny = 20000`.
- Decision enum only: `上` | `观望补数据` | `放弃`.
- Never invent monthly sales / BSR history; mark fee math as `estimated` where applicable.
- Gate failures skip all LLM debate spend.
- Reports default Chinese; CLI non-interactive only.
- Implement under **`/Users/chenqing/projects/SourcingAgents`** (new repo). Do not embed into TradingAgents stock graph.
- Phase 2/3 (Keepa, recommend pool, ads, Listing/A+) = field stubs + README roadmap only; no implementation.
- Keep nested control flow ≤ 2 levels; guard clauses; no speculative abstractions.

---

## File Structure (target repo)

```text
/Users/chenqing/projects/SourcingAgents/
  pyproject.toml
  README.md
  .env.example
  .gitignore
  run.sh
  docs/design.md                          # copy of approved spec
  sourcingagents/
    __init__.py
    schemas.py                            # Brief, Cost, Facts, GateResult, FinalDecision
    brief_loader.py
    amazon_public.py                      # fetch + parse; fixture/override fallback
    unit_economics.py
    gates.py
    llm.py                                # thin chat completion wrapper
    agents/
      __init__.py
      analysts.py
      debate.py
      buyer.py
      risk_pm.py
    pipeline.py
    report.py
  scripts/run_analyze.py
  tests/
    fixtures/
      brief_ok.json
      brief_missing_cost.json
      facts_sample.json
    test_brief_loader.py
    test_unit_economics.py
    test_gates.py
    test_amazon_public.py
    test_pipeline_gates_short_circuit.py
    test_report.py
  skill/
    SKILL.md                              # Cursor skill entry (install/copy to ~/.cursor/skills/sourcing-agents)
```

---

### Task 1: Scaffold repo + schemas + brief loader

**Files:**
- Create: `/Users/chenqing/projects/SourcingAgents/pyproject.toml`
- Create: `/Users/chenqing/projects/SourcingAgents/.gitignore`
- Create: `/Users/chenqing/projects/SourcingAgents/.env.example`
- Create: `/Users/chenqing/projects/SourcingAgents/docs/design.md` (copy from approved spec)
- Create: `/Users/chenqing/projects/SourcingAgents/sourcingagents/__init__.py`
- Create: `/Users/chenqing/projects/SourcingAgents/sourcingagents/schemas.py`
- Create: `/Users/chenqing/projects/SourcingAgents/sourcingagents/brief_loader.py`
- Create: `/Users/chenqing/projects/SourcingAgents/tests/test_brief_loader.py`
- Create: `/Users/chenqing/projects/SourcingAgents/tests/fixtures/brief_ok.json`
- Create: `/Users/chenqing/projects/SourcingAgents/tests/fixtures/brief_missing_cost.json`

**Interfaces:**
- Consumes: none
- Produces:
  - `CostBrief`, `Brief` pydantic models
  - `load_brief(path: str | Path) -> Brief`
  - `Brief.missing_cost_fields() -> list[str]`

- [ ] **Step 1: Create project root and pyproject**

```bash
mkdir -p /Users/chenqing/projects/SourcingAgents/{sourcingagents/agents,scripts,tests/fixtures,docs,skill}
cd /Users/chenqing/projects/SourcingAgents
git init
```

`pyproject.toml`:

```toml
[project]
name = "sourcingagents"
version = "0.1.0"
description = "OPC Amazon US FBA product-selection multi-agent pipeline"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
  "pydantic>=2.7",
  "httpx>=0.27",
  "beautifulsoup4>=4.12",
  "python-dotenv>=1.0",
]

[project.optional-dependencies]
dev = ["pytest>=8.0"]

[tool.pytest.ini_options]
testpaths = ["tests"]
pythonpath = ["."]
```

`.gitignore` must include: `.venv/`, `.env`, `results/`, `__pycache__/`, `.pytest_cache/`, `.worktrees/`.

`.env.example`:

```bash
SOURCINGAGENTS_LLM_API_KEY=
SOURCINGAGENTS_LLM_BASE_URL=https://api.openai.com/v1
SOURCINGAGENTS_DEEP_MODEL=gpt-4o
SOURCINGAGENTS_QUICK_MODEL=gpt-4o-mini
```

Copy the approved design spec into `docs/design.md`.

- [ ] **Step 2: Write failing tests for brief loader**

`tests/fixtures/brief_ok.json`:

```json
{
  "asin": "B0TESTASIN1",
  "budget_cny": 20000,
  "cost": {
    "unit_purchase": 25,
    "moq": 100,
    "packaging_per_unit": 2,
    "inbound_freight_per_unit": 8,
    "other_per_unit": 0,
    "currency": "CNY"
  },
  "differentiation_hypothesis": "更厚的硅胶垫减少滑动"
}
```

`tests/fixtures/brief_missing_cost.json`:

```json
{
  "asin": "B0TESTASIN2",
  "cost": {
    "unit_purchase": 25,
    "moq": 100,
    "currency": "CNY"
  }
}
```

`tests/test_brief_loader.py`:

```python
from pathlib import Path
from sourcingagents.brief_loader import load_brief

FIXTURES = Path(__file__).parent / "fixtures"


def test_load_brief_ok():
    brief = load_brief(FIXTURES / "brief_ok.json")
    assert brief.asin == "B0TESTASIN1"
    assert brief.budget_cny == 20000
    assert brief.missing_cost_fields() == []


def test_missing_cost_fields_detected():
    brief = load_brief(FIXTURES / "brief_missing_cost.json")
    missing = brief.missing_cost_fields()
    assert "packaging_per_unit" in missing
    assert "inbound_freight_per_unit" in missing
```

- [ ] **Step 3: Run tests — expect fail**

```bash
cd /Users/chenqing/projects/SourcingAgents
python3 -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/pytest tests/test_brief_loader.py -v
```

Expected: FAIL (`ModuleNotFoundError` or import error).

- [ ] **Step 4: Implement schemas + loader**

`sourcingagents/schemas.py`:

```python
from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field


class CostBrief(BaseModel):
    unit_purchase: Optional[float] = None
    moq: Optional[int] = None
    packaging_per_unit: Optional[float] = None
    inbound_freight_per_unit: Optional[float] = None
    other_per_unit: float = 0.0
    currency: Literal["CNY", "USD"] = "CNY"
    estimated: bool = False


class Brief(BaseModel):
    asin: str
    product_url: Optional[str] = None
    marketplace: str = "ATVPDKIKX0DER"
    budget_cny: float = 20000
    cost: CostBrief
    differentiation_hypothesis: Optional[str] = None
    notes: Optional[str] = None

    def missing_cost_fields(self) -> list[str]:
        required = [
            "unit_purchase",
            "moq",
            "packaging_per_unit",
            "inbound_freight_per_unit",
        ]
        missing: list[str] = []
        for name in required:
            if getattr(self.cost, name) is None:
                missing.append(name)
        return missing
```

`sourcingagents/brief_loader.py`:

```python
from __future__ import annotations
import json
from pathlib import Path
from sourcingagents.schemas import Brief


def load_brief(path: str | Path) -> Brief:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return Brief.model_validate(data)
```

`sourcingagents/__init__.py`:

```python
__version__ = "0.1.0"
```

- [ ] **Step 5: Run tests — expect pass**

```bash
.venv/bin/pytest tests/test_brief_loader.py -v
```

Expected: PASS.

- [ ] **Step 6: Commit**

```bash
cd /Users/chenqing/projects/SourcingAgents
git add pyproject.toml .gitignore .env.example docs/design.md sourcingagents tests
git commit -m "$(cat <<'EOF'
feat: scaffold SourcingAgents schemas and brief loader

EOF
)"
```

---

### Task 2: Unit economics calculator

**Files:**
- Create: `sourcingagents/unit_economics.py`
- Create: `tests/test_unit_economics.py`
- Modify: `sourcingagents/schemas.py` (add `UnitEconomics` model)

**Interfaces:**
- Consumes: `Brief`, listing price USD
- Produces: `compute_unit_economics(brief: Brief, list_price_usd: float, fx_usd_cny: float = 7.2) -> UnitEconomics`

Simplified US fee model (all `estimated=True`):
- referral_fee = `list_price_usd * 0.15`
- fba_fulfillment_usd = `4.50` flat placeholder for Phase 1 light SKU assumption
- convert CNY costs to USD via `fx_usd_cny`
- `gross_after_ads = (list_price - referral - fba - unit_cost_usd - ads) / list_price` where ads = `list_price * 0.25`
- `first_order_cny = (unit_purchase + packaging + inbound + other) * moq`

- [ ] **Step 1: Write failing test**

```python
from sourcingagents.brief_loader import load_brief
from sourcingagents.unit_economics import compute_unit_economics
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def test_first_order_and_margin_flags():
    brief = load_brief(FIXTURES / "brief_ok.json")
    econ = compute_unit_economics(brief, list_price_usd=19.99, fx_usd_cny=7.2)
    assert econ.estimated is True
    assert econ.first_order_cny == (25 + 2 + 8 + 0) * 100
    assert econ.ads_rate == 0.25
    assert isinstance(econ.gross_margin_after_ads, float)
```

- [ ] **Step 2: Run test — expect fail**

```bash
.venv/bin/pytest tests/test_unit_economics.py -v
```

Expected: FAIL import/attribute.

- [ ] **Step 3: Implement**

Add to `schemas.py`:

```python
class UnitEconomics(BaseModel):
    list_price_usd: float
    unit_cost_usd: float
    referral_fee_usd: float
    fba_fulfillment_usd: float
    ads_rate: float = 0.25
    gross_margin_after_ads: float
    first_order_cny: float
    estimated: bool = True
    fx_usd_cny: float = 7.2
```

`unit_economics.py`:

```python
from __future__ import annotations
from sourcingagents.schemas import Brief, UnitEconomics

REFERRAL_RATE = 0.15
FBA_FULFILLMENT_USD = 4.50
ADS_RATE = 0.25


def compute_unit_economics(
    brief: Brief,
    list_price_usd: float,
    fx_usd_cny: float = 7.2,
) -> UnitEconomics:
    c = brief.cost
    unit_cny = (
        float(c.unit_purchase)
        + float(c.packaging_per_unit)
        + float(c.inbound_freight_per_unit)
        + float(c.other_per_unit or 0)
    )
    unit_cost_usd = unit_cny / fx_usd_cny
    referral = list_price_usd * REFERRAL_RATE
    fba = FBA_FULFILLMENT_USD
    ads = list_price_usd * ADS_RATE
    net = list_price_usd - referral - fba - unit_cost_usd - ads
    margin = net / list_price_usd if list_price_usd else 0.0
    first_order = unit_cny * int(c.moq)
    return UnitEconomics(
        list_price_usd=list_price_usd,
        unit_cost_usd=unit_cost_usd,
        referral_fee_usd=referral,
        fba_fulfillment_usd=fba,
        ads_rate=ADS_RATE,
        gross_margin_after_ads=margin,
        first_order_cny=first_order,
        estimated=True,
        fx_usd_cny=fx_usd_cny,
    )
```

- [ ] **Step 4: Run tests — expect pass**

```bash
.venv/bin/pytest tests/test_unit_economics.py tests/test_brief_loader.py -v
```

- [ ] **Step 5: Commit**

```bash
git add sourcingagents/schemas.py sourcingagents/unit_economics.py tests/test_unit_economics.py
git commit -m "$(cat <<'EOF'
feat: add estimated US FBA unit economics helper

EOF
)"
```

---

### Task 3: Hard gates

**Files:**
- Create: `sourcingagents/gates.py`
- Create: `tests/test_gates.py`
- Modify: `sourcingagents/schemas.py` (add `GateResult`, `GateHit`)

**Interfaces:**
- Consumes: `Brief`, `UnitEconomics`, public fact signals (`rating`, `review_count`, `category_path`, `cert_ready: bool`)
- Produces: `evaluate_gates(...) -> GateResult` with `passed: bool`, `hits: list[GateHit]`

Default thresholds from spec: G1 budget, G2 margin &lt; 0.15 after 25% ads, G3 keyword list, G4 cert flag, G5 no diff + strong head heuristic (`rating >= 4.5 and review_count >= 1000`).

- [ ] **Step 1: Write failing tests**

```python
from sourcingagents.brief_loader import load_brief
from sourcingagents.unit_economics import compute_unit_economics
from sourcingagents.gates import evaluate_gates
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures"


def test_g1_budget_kill():
    brief = load_brief(FIXTURES / "brief_ok.json")
    brief.budget_cny = 1000  # force fail
    econ = compute_unit_economics(brief, list_price_usd=19.99)
    result = evaluate_gates(
        brief,
        econ,
        rating=4.0,
        review_count=100,
        category_path="Home & Kitchen",
        cert_ready=True,
    )
    assert result.passed is False
    assert any(h.code == "G1" for h in result.hits)


def test_g5_passes_when_hypothesis_present():
    brief = load_brief(FIXTURES / "brief_ok.json")
    econ = compute_unit_economics(brief, list_price_usd=39.99)
    # inflate price so G2 unlikely; keep strong head signals
    result = evaluate_gates(
        brief,
        econ,
        rating=4.8,
        review_count=5000,
        category_path="Home & Kitchen",
        cert_ready=True,
    )
    assert not any(h.code == "G5" for h in result.hits)
```

- [ ] **Step 2: Run — expect fail**

```bash
.venv/bin/pytest tests/test_gates.py -v
```

- [ ] **Step 3: Implement gates**

Add models:

```python
class GateHit(BaseModel):
    code: str
    message: str


class GateResult(BaseModel):
    passed: bool
    hits: list[GateHit] = Field(default_factory=list)
```

`gates.py` core logic (guard style):

```python
from __future__ import annotations
from sourcingagents.schemas import Brief, UnitEconomics, GateHit, GateResult

RISK_KEYWORDS = [
    "baby",
    "children",
    "infant",
    "supplement",
    "vitamin",
    "ingest",
    "electric plug",
    "220v",
    "110v",
    "skin treatment",
]


def evaluate_gates(
    brief: Brief,
    econ: UnitEconomics,
    *,
    rating: float | None,
    review_count: int | None,
    category_path: str,
    cert_ready: bool,
) -> GateResult:
    hits: list[GateHit] = []
    if econ.first_order_cny > brief.budget_cny:
        hits.append(GateHit(code="G1", message="首单估算超过预算上限"))
    if econ.gross_margin_after_ads < 0.15:
        hits.append(GateHit(code="G2", message="按25%广告假设后毛利率低于15%"))
    path_l = (category_path or "").lower()
    for kw in RISK_KEYWORDS:
        if kw in path_l:
            hits.append(GateHit(code="G3", message=f"类目命中高风险关键词: {kw}"))
            break
    if not cert_ready and any(k in path_l for k in ("baby", "children", "supplement")):
        hits.append(GateHit(code="G4", message="可能需要认证/备案且 brief 未声明已具备"))
    hypo = (brief.differentiation_hypothesis or "").strip()
    strong_head = (rating or 0) >= 4.5 and (review_count or 0) >= 1000
    if not hypo and strong_head:
        hits.append(GateHit(code="G5", message="无差异假设且头部信号偏强"))
    return GateResult(passed=len(hits) == 0, hits=hits)
```

- [ ] **Step 4: Run — expect pass**

```bash
.venv/bin/pytest tests/test_gates.py -v
```

- [ ] **Step 5: Commit**

```bash
git add sourcingagents/gates.py sourcingagents/schemas.py tests/test_gates.py
git commit -m "$(cat <<'EOF'
feat: add deterministic hard gates G1-G5

EOF
)"
```

---

### Task 4: Amazon public facts intake (+ override fallback)

**Files:**
- Create: `sourcingagents/amazon_public.py`
- Create: `tests/test_amazon_public.py`
- Create: `tests/fixtures/facts_sample.json`
- Create: `tests/fixtures/amazon_sample.html` (minimal static HTML for parser unit test)
- Modify: `sourcingagents/schemas.py` (add `ProductFacts`)

**Interfaces:**
- Consumes: ASIN, optional `facts_override` path, optional raw HTML
- Produces: `build_product_facts(asin, brief, *, html=None, override=None, fetch=True) -> ProductFacts`

Phase 1 reliability rule: if live fetch fails, require `--facts-override` JSON; never fabricate price/reviews.

- [ ] **Step 1: Write failing parser test using local HTML fixture**

Minimal `amazon_sample.html` containing identifiable hooks your parser will read (e.g. `#productTitle`, `.a-price .a-offscreen`, `#acrPopover` title rating, `#acrCustomerReviewText`). Keep fixture tiny.

```python
from pathlib import Path
from sourcingagents.amazon_public import parse_amazon_html

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_amazon_html_sample():
    html = (FIXTURES / "amazon_sample.html").read_text(encoding="utf-8")
    parsed = parse_amazon_html(html, asin="B0TESTASIN1")
    assert parsed.title
    assert parsed.list_price_usd > 0
    assert parsed.review_count >= 0
```

- [ ] **Step 2: Run — expect fail**

```bash
.venv/bin/pytest tests/test_amazon_public.py -v
```

- [ ] **Step 3: Implement parse + build with override**

`ProductFacts` fields: `asin`, `title`, `brand`, `category_path`, `list_price_usd`, `rating`, `review_count`, `bsr_text`, `variant_summary`, `source`, `fetch_errors`, plus embedded `unit_economics` optional later filled by pipeline.

Implement:
- `parse_amazon_html(html: str, asin: str) -> ProductFacts`
- `load_facts_override(path) -> ProductFacts`
- `fetch_amazon_html(asin: str) -> str` using httpx with a desktop User-Agent; on non-200 or captcha markers raise `FactsFetchError`
- `build_product_facts(...)` tries override → else html arg → else fetch; on failure raise clear error

- [ ] **Step 4: Run parser tests — pass** (live fetch test marked `@pytest.mark.integration` and skipped by default)

- [ ] **Step 5: Commit**

```bash
git add sourcingagents/amazon_public.py sourcingagents/schemas.py tests/test_amazon_public.py tests/fixtures
git commit -m "$(cat <<'EOF'
feat: parse Amazon public facts with override fallback

EOF
)"
```

---

### Task 5: LLM wrapper + analysts

**Files:**
- Create: `sourcingagents/llm.py`
- Create: `sourcingagents/agents/__init__.py`
- Create: `sourcingagents/agents/analysts.py`
- Create: `tests/test_analysts_prompt.py` (no live LLM; test prompt assembly / JSON parse with stub client)

**Interfaces:**
- Consumes: `Brief`, `ProductFacts`, `UnitEconomics`, `GateResult`
- Produces: `run_analysts(ctx, llm) -> dict[str, str]` keys: `demand`, `reviews`, `economics`, `ops`

- [ ] **Step 1: Write stub LLM + prompt tests**

```python
from sourcingagents.llm import LLMClient
from sourcingagents.agents.analysts import build_analyst_messages, parse_analyst_markdown


class StubLLM(LLMClient):
    def chat(self, messages, *, model=None) -> str:
        return "## 倾向\n中性\n## 证据\n- 测试证据\n## 未知\n- 无Keepa\n## 差异假设态度\n待证伪"


def test_build_messages_include_asin_and_hypothesis():
    msgs = build_analyst_messages(
        role="demand",
        asin="B0TESTASIN1",
        facts_json='{"asin":"B0TESTASIN1"}',
        hypothesis="更厚硅胶",
    )
    assert any("B0TESTASIN1" in m["content"] for m in msgs)
    assert any("更厚硅胶" in m["content"] for m in msgs)


def test_parse_analyst_markdown():
    text = StubLLM().chat([])
    parsed = parse_analyst_markdown(text)
    assert "中性" in parsed["lean"]
```

- [ ] **Step 2: Implement `LLMClient` reading env vars; `run_analysts` loops four roles with Chinese system prompts that forbid inventing sales; require citing facts JSON.**

Roles & system prompt titles exactly:
1. `demand` — Demand & Competition
2. `reviews` — Review & Quality
3. `economics` — Unit Economics narrative (numbers already in facts; explain, don’t invent)
4. `ops` — Ops Feasibility

- [ ] **Step 3: pytest pass without network**

- [ ] **Step 4: Commit**

```bash
git commit -m "$(cat <<'EOF'
feat: add LLM client and four sourcing analysts

EOF
)"
```

---

### Task 6: Debate + research judge

**Files:**
- Create: `sourcingagents/agents/debate.py`
- Create: `tests/test_debate.py` (stub LLM scripted responses)

**Interfaces:**
- Consumes: analyst reports dict + facts JSON + hypothesis
- Produces: `run_debate(ctx, llm) -> DebateResult` with `history: list[dict]`, `judge_summary: str`

Default 2 rounds: Bull, Bear, Bull, Bear, then Judge.

- [ ] **Step 1: Stub test asserts order of speakers and that bear prompt contains `证伪` and hypothesis text**

- [ ] **Step 2: Implement `debate.py` with guard: if hypothesis empty, bear system prompt includes「无差异假设，默认空头占优」**

- [ ] **Step 3: pytest pass**

- [ ] **Step 4: Commit**

```bash
git commit -m "$(cat <<'EOF'
feat: add bull/bear debate and research judge

EOF
)"
```

---

### Task 7: Buyer + Risk + PM

**Files:**
- Create: `sourcingagents/agents/buyer.py`
- Create: `sourcingagents/agents/risk_pm.py`
- Create: `tests/test_final_decision_schema.py`
- Modify: `sourcingagents/schemas.py` (`FinalDecision` model)

**Interfaces:**
- Produces: `FinalDecision` with fields:
  - `verdict: Literal["上","观望补数据","放弃"]`
  - `one_liner: str`
  - `first_order_units: int | None`
  - `price_band_usd: tuple[float,float] | None` (or `price_min_usd` / `price_max_usd`)
  - `budget_split: dict[str, float] | None`  # goods/inbound/ads_reserve
  - `metrics_30d: list[str]`
  - `next_actions: list[str]`
  - `risk_notes: list[str]`

Rules to encode in prompts + light post-validation:
- If gates failed, pipeline never calls these (Task 8); still unit-test parser.
- PM cannot emit `上` if Risk returned downgrade.
- Missing cost path emits `观望补数据` in pipeline before LLM (Task 8).

- [ ] **Step 1: Test JSON parse of FinalDecision from sample model output**

- [ ] **Step 2: Implement buyer → risk → pm chain; PM takes risk-adjusted proposal; use deep model**

- [ ] **Step 3: pytest pass**

- [ ] **Step 4: Commit**

```bash
git commit -m "$(cat <<'EOF'
feat: add buyer, risk, and portfolio manager finalization

EOF
)"
```

---

### Task 8: Pipeline orchestration + report export + gate short-circuit

**Files:**
- Create: `sourcingagents/pipeline.py`
- Create: `sourcingagents/report.py`
- Create: `scripts/run_analyze.py`
- Create: `run.sh`
- Create: `tests/test_pipeline_gates_short_circuit.py`
- Create: `tests/test_report.py`

**Interfaces:**
- Produces: `analyze(brief_path, *, facts_override=None, results_dir="results") -> Path` run directory
- Writes: `decision_summary.md`, `complete_report.md`, `brief.json`, `verified_product_facts.json`, `gate_result.json`, `final_decision.json`

Pipeline order:

1. `load_brief`
2. if `missing_cost_fields`: write `观望补数据` artifacts; return (no LLM)
3. `build_product_facts` + `compute_unit_economics`
4. `evaluate_gates`; on fail: write `放弃` summary + gate json; return (no LLM)
5. analysts → debate → buyer/risk/pm
6. `export_reports`

- [ ] **Step 1: Write short-circuit tests with stub LLM that raises if called**

```python
class BoomLLM:
    def chat(self, *args, **kwargs):
        raise AssertionError("LLM should not be called on gate fail")


def test_gate_fail_skips_llm(tmp_path):
    # brief with tiny budget + facts_override sample price
    ...
    out = analyze(..., llm=BoomLLM(), results_dir=tmp_path)
    final = json.loads((out / "final_decision.json").read_text())
    assert final["verdict"] == "放弃"
    assert (out / "decision_summary.md").exists()
```

Also test missing cost → `观望补数据` with BoomLLM.

- [ ] **Step 2: Implement `pipeline.py` + `report.py` Chinese templates**

`decision_summary.md` sections: 终裁 / 一句话理由 / 预算拆分 / 下一步三件事 / 补数或否决清单 / 30天验证指标.

- [ ] **Step 3: `scripts/run_analyze.py` argparse**

```bash
.venv/bin/python scripts/run_analyze.py analyze \
  --asin B0TESTASIN1 \
  --brief tests/fixtures/brief_ok.json \
  --facts-override tests/fixtures/facts_sample.json \
  --results-dir results \
  --json
```

`run.sh` loads `.env`, unsets proxy if needed, invokes `scripts/run_analyze.py`.

- [ ] **Step 4: pytest pass for short-circuit + report smoke**

- [ ] **Step 5: Commit**

```bash
git commit -m "$(cat <<'EOF'
feat: wire analyze pipeline, reports, and CLI entrypoint

EOF
)"
```

---

### Task 9: Skill, README, acceptance fixtures

**Files:**
- Create: `README.md`
- Create: `skill/SKILL.md`
- Create: `tests/fixtures/acceptance/` (brief_g1.json, brief_missing_cost.json already exist; facts overrides)
- Modify: `.env.example` if needed

**Interfaces:**
- Skill instructs agents to call `run.sh analyze ... --json` only (never interactive menus).
- README includes Phase 2/3 roadmap table from spec.

- [ ] **Step 1: Write `skill/SKILL.md`** with description triggers（选品/ASIN深挖/FBA/SourcingAgents）and exact command block.

- [ ] **Step 2: Write README**: install, fill brief, override facts when Amazon blocks, read outputs, roadmap (Keepa / recommend / ads / Listing+A+).

- [ ] **Step 3: Manual acceptance script (document in README, run once)**

```bash
# A) missing cost → 观望补数据
./run.sh analyze --brief tests/fixtures/brief_missing_cost.json --facts-override tests/fixtures/facts_sample.json --json

# B) G1 budget kill → 放弃, no LLM needed
./run.sh analyze --brief tests/fixtures/acceptance/brief_g1.json --facts-override tests/fixtures/facts_sample.json --json

# C) happy path with real LLM keys (optional): expect complete_report contains 多头/空头
```

- [ ] **Step 4: Copy skill to `~/.cursor/skills/sourcing-agents/` (or document the copy command)**

```bash
mkdir -p ~/.cursor/skills/sourcing-agents
cp skill/SKILL.md ~/.cursor/skills/sourcing-agents/SKILL.md
# also copy or symlink run.sh path instructions inside SKILL
```

- [ ] **Step 5: Commit**

```bash
git commit -m "$(cat <<'EOF'
docs: add README, Cursor skill, and acceptance fixtures

EOF
)"
```

---

## Plan Self-Review

| Spec requirement | Task |
|------------------|------|
| Brief + cost validation | Task 1 |
| verified facts, no fake sales | Task 4 + prompts in 5 |
| Hard gates G1–G5, skip LLM | Tasks 3, 8 |
| Four analysts | Task 5 |
| Bull/Bear falsify differentiation | Task 6 |
| Buyer / Risk / PM + two-layer reports | Tasks 7–8 |
| Skill + non-interactive CLI | Tasks 8–9 |
| Phase 2/3 roadmap only | Task 9 README + schema stubs note in `ProductFacts` optional fields documented in README |
| Chinese outputs | Task 8 templates + agent prompts |
| Separate repo | Task 1 path |

**Placeholder scan:** none intentional. Live Amazon fetch flakiness handled via `--facts-override` (explicit).

**Type consistency:** `Brief`, `UnitEconomics`, `GateResult`, `ProductFacts`, `FinalDecision` defined in `schemas.py` and reused across tasks.

---

## Execution Handoff

Plan complete and saved to:

`/Users/chenqing/projects/TradingAgents/.worktrees/sourcing-agents-design/docs/superpowers/plans/2026-10-10-sourcing-agents-phase1.md`

**Two execution options:**

1. **Subagent-Driven (recommended)** — fresh subagent per task, review between tasks  
2. **Inline Execution** — execute tasks in this session with checkpoints  

Which approach?
