* **Submission Header:** Problem 1 - High-Precision Bond Pricing Engine
* **Candidate Name:** Raj Bharath
* **Institution & Roll Identifier:** VIT-AP University | 23BCE8517
* **GitHub Repository Link:** https://github.com/RajBharath9040/high-precision-bond-pricing-engine
* **Target Commit Hash:** 982148f1ec917e9e5de807568a554ca283a9ffb3

## 1. Problem Definition
Institutional fixed-income pricing engines must deterministically compute dirty/clean prices, accrued interest, cash-flow schedules, Yield-to-Maturity (YTM), interest-rate sensitivities, and demand elasticity across heterogeneous bond term sheets. Standard IEEE-754 floating-point implementations introduce binary rounding drift, misalign irregular coupon stubs, or fail to converge during YTM root-finding under extreme yield regimes.

## 2. Solution Approach with Usecase
1. **Term-Sheet Ingestion:** Users supply bond contracts via Default Portfolio (`data/sample_portfolio.json`), Custom JSON (`--input`), or Interactive Terminal prompts (`--interactive`), parsed into immutable `BondSpec` models.
2. **Schedule Generation:** `generate_cash_flows()` steps backward from `maturity_date` to preserve End-of-Month (EOM) alignment and isolate irregular first/last stubs.
3. **Deterministic Valuation & Risk:** `BondPricer.price()` computes accrued interest, dirty/clean price, Macaulay/Modified duration, convexity, DV01, and midpoint Price Elasticity of Demand inside a 28-digit `Decimal` context.
4. **Decision Trade-Off:** Pure Python `decimal.Decimal` was selected over C-float NumPy arrays to guarantee exact base-10 financial parity without floating-point drift, while caching immutable schedules per `BondSpec` amortizes calendar arithmetic across repeated yield shocks.

## 3. User Interface Design
Exposed as a typed Python library (`BondPricer`) paired with a multi-mode CLI (`python -m bond_engine.cli`) supporting Default Portfolio evaluation + benchmarking, `--input <path>` for custom JSON portfolios, and `--interactive` for validated terminal bond entry.

## 4. System Architecture & Technical Approach
- **Fixed-Point Arithmetic:** All cash flows and discount factors $(1 + y/f)^{-p} = \exp(-p \cdot \ln(1 + y/f))$ evaluate inside `decimal.localcontext(prec=28)` using Banker's Rounding (`ROUND_HALF_EVEN`) at output boundaries.
- **Period-Exact ICMA Discounting:** Remaining periods $p = p_{	ext{stub}} + k$ combine exact stub day-count fractions with integer whole periods $k$ to guarantee par pricing parity on coupon dates.
- **Safeguarded YTM Solver:** `solve_ytm()` combines central-difference Newton-Raphson updates with dynamic bisection bracketing (`[-0.50, 5.00]`), achieving quadratic convergence (~6 iterations) without overshoot.
- **Elasticity Formulation:** Computes both yield elasticity of price ($-D_{	ext{mod}} \cdot y$) and midpoint arc Price Elasticity of Demand ($rac{\Delta Q / ar{Q}}{\Delta P / ar{P}}$).

## 5. Invariants, Concurrency & Edge Conditions
- **Accounting Parity Invariant:** $|	ext{Dirty Price} - (	ext{Clean Price} + 	ext{Accrued Interest})| < 10^{-24}$ across all settlement dates.
- **Par Pricing Invariant:** On coupon dates where $	ext{YTM} = 	ext{Coupon Rate}$, $	ext{Dirty Price} = 	ext{Clean Price} = 	ext{Face Value}$ and $	ext{Accrued Interest} = 0$.
- **YTM Round-Trip Invariant:** $|	ext{solve\_ytm}(	ext{price}(y)) - y| < 10^{-13}$ across negative (`-1.5%`), zero, par, and distressed (`18.5%`) yields.
- **Convexity & Monotonicity:** Strictly decreasing price-yield curve with positive second derivative $(P(y-\Delta y)+P(y+\Delta y))/2 > P(y)$.
- **Edge Cases Covered:** Feb 29 leap-year accruals, `30/360 US` EOM rules, zero-coupon bonds, maturity boundary ($t=0$), `Modified Following` month-end weekend rollbacks, and malformed JSON/interactive user inputs.

## 6. Empirical Benchmarks & Performance Metrics
- **Environment:** Python 3.11.5 (Windows / `python:3.11-slim` container), 28-digit `Decimal` precision, single-threaded execution, 10-year semi-annual bond (`ACT/ACT ICMA`, 20 periods).
- **Throughput & Latency:** 2,867 full bond valuations/sec (348.78 µs mean latency per valuation including duration, convexity, DV01, and elasticity).
- **Numerical Accuracy:** Zero drift across 10,000 consecutive yield-shock evaluations; YTM solver converges to `< 1e-14` price residual in ≤ 7 iterations.

## 7. Trade-Off Analysis & Scalability Limits
- **Trade-Off:** 28-digit software `Decimal` arithmetic trades ~15x raw speed compared to hardware `float64` in exchange for exact base-10 financial determinism.
- **10x Bottleneck & Remediation:** At 100,000+ valuations/sec, Python object allocation and `Decimal.ln()/exp()` become CPU-bound. Remediation: preserve `BondSpec` schedule caching, shard batches across worker processes via `multiprocessing`, and port the inner discounting kernel to Rust (`rust_decimal`) or Cython `int64` fixed-point arithmetic (`10^-12` scaling).

## 8. AI Assistance Audit Log (Mandatory)
- **Tools Utilized:** Gemini (system architecture, mathematical formulation, invariant test generation, and technical review).
- **Flawed AI Logic Diagnosed & Fixed:** During initial implementation, the AI-drafted `ACT/ACT ICMA` discounting method passed a multi-year span (`settlement_date` to `cf.accrual_end`) with a single period's reference bounds into `year_fraction()`, causing multi-year day counts to divide by one 181-day period and misprice par bonds (`1001.80` instead of `1000.00`). Additionally, `price()` lacked a maturity-date boundary guard (`settlement_date == maturity_date`). I diagnosed both defects via automated invariant tests (`test_invariant_par_bond_pricing_on_coupon_date` and `test_edge_case_zero_coupon_and_maturity_boundary`) and implemented exact period counting (`stub_periods + idx`) plus explicit maturity boundary handling.
