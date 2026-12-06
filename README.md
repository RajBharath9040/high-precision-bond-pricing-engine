# Yubi Engineering Campus Challenge — Problem 1: High-Precision Bond Pricing Engine

## Input & Execution Modes

### 1. Default Portfolio Mode
Evaluates the built-in portfolio (`data/sample_portfolio.json`) and runs the 10,000-valuation throughput benchmark:
```powershell
$env:PYTHONPATH="src"
python -m bond_engine.cli
```

### 2. Custom JSON Input Mode
Evaluates one or multiple bond specifications from a custom JSON file:
```powershell
$env:PYTHONPATH="src"
python -m bond_engine.cli --input data/my_bonds.json
```

**Example `data/my_bonds.json`:**
```json
[
  {
    "isin": "IN0020260042",
    "face_value": "1000.00",
    "coupon_rate": "0.0750",
    "frequency": 2,
    "issue_date": "2024-05-15",
    "maturity_date": "2034-05-15",
    "day_count": "ACT/ACT_ICMA",
    "business_day_conv": "MODIFIED_FOLLOWING",
    "settlement_date": "2026-12-06",
    "ytm": "0.0710"
  }
]
```
*Supported `day_count` values:* `ACT/ACT_ICMA`, `ACT/360`, `ACT/365F`, `30/360_US`.  
*Supported `frequency` values:* `0` (Zero-Coupon), `1` (Annual), `2` (Semi-Annual), `4` (Quarterly), `12` (Monthly).

### 3. Interactive Terminal Input Mode
Prompts interactively for one or more bonds with immediate field-by-field validation:
```powershell
$env:PYTHONPATH="src"
python -m bond_engine.cli --interactive
```

---

## Automated Testing & Containerized Execution

### Run All Tests (Invariants + All 3 Input Modes)
```powershell
$env:PYTHONPATH="src"
pytest -v
```

### Run via Docker
```bash
docker build -t yubi-bond-engine . && docker run --rm yubi-bond-engine
```

## Repository Structure
- `src/bond_engine/models.py`: Immutable domain models (`BondSpec`, `CashFlow`, `ValuationResult`) and convention enums.
- `src/bond_engine/daycount.py`: Exact base-10 day-count conventions (`ACT/360`, `ACT/365F`, `ACT/ACT_ICMA`, `30/360_US`) and business-day adjustments.
- `src/bond_engine/schedule.py`: Backward-from-maturity cash-flow schedule generator supporting irregular coupon stubs and End-of-Month (EOM) anchoring.
- `src/bond_engine/pricer.py`: 28-digit `Decimal` discounting engine, safeguarded Newton-Raphson + Bisection YTM root-finder, Macaulay/Modified duration, convexity, DV01, and Price Elasticity of Demand.
- `src/bond_engine/io_loader.py`: Schema validator, `Decimal` parser, JSON portfolio loader, and interactive terminal input handler.
- `src/bond_engine/cli.py`: Unified CLI entrypoint supporting Default Portfolio, Custom JSON (`--input`), and Interactive (`--interactive`) modes.
- `tests/test_invariants.py`: Financial invariant and edge-case verification suite.
- `tests/test_cli_modes.py`: End-to-end tests covering all three CLI input modes and error handling.
