# UEOT-V1.1-EXT Candidate Deliverables (Branch `candidate/ueot-v1.1-ext`)

> **Governance Notice (Strict Red Lines — DO NOT VIOLATE)**
> - `UEOT-V1.0` (`main` branch) = **`READ_ONLY`** (untouched by this branch)
> - `Baseline Update` = **`NO_GO`**
> - `Current Verdict` = **`MAJOR_REVISION / NO_GO`**
> - `theory_PASS` = **`0`**
> - `Industrial Validation` = **`NOT_RUN`**
> - `CL-010a` = **`UNPROVEN`**, `CL-010b` = **`UNPROVEN`**
> - `global_originality_claim` = **`NOT_CLAIMED`**
> - All benchmarks & pilot dry-runs are **`SYNTHETIC_BENCHMARK_ONLY`** / **`SYNTHETIC_DRY_RUN_ONLY`** / **`PRE_PILOT_TEMPLATE_NOT_RUN`**
> - Lean 4 ↔ Z3 bridge TCB classification: **`PARTIALLY_MECHANIZED_SSOT_WITH_EXPLICIT_TCB`** (not `FULL_FORMAL_BIJECTION_PROVEN`)

---

## Directory Index

| Directory | Description | Independent Review (Sunny) |
|---|---|---|
| `UEOT-PAPER-V4.1/` | Honest Revised Manuscript V4.1 & Changelog | **`PASS`** (0 H/M/L) |
| `UEOT-DATA-BASE-2D3D-CAE-R3/` | In-memory prototype + Z3 5.5.0 (`V-01..09` 9/9 `unsat`, `EXT-01..07` 7/7 ablation) | **`PASS`** (0 H/M, 1 LOW `R3-L1`) |
| `UEOT-DATA-BASE-PHASE1-R2/` | SQLite persistent data base + open-format adapters + 12-table `state_hash` audit chain | **`PASS`** (0 H/M/L) |
| `UEOT-DATA-BASE-PHASE1-BENCH/` | Multi-process SQLite WAL concurrency & 1k/5k/10k scale benchmark (exposed bare-R2 TOCTOU & $O(N^2)$ write scaling) | **`PASS_WITH_MINOR_SYNC`** (0 H/M, 2 LOW) |
| `UEOT-DATA-BASE-PHASE2/` | Hardened engine (`BEGIN IMMEDIATE`, $O(1)$ incremental 12-table digest, composite indexes; 0 AX-02 race violations, 5k writes in 0.75s, 36/36 silent tamper detection) | **`PASS_WITH_MINOR_SYNC`** (0 H/M, 2 LOW) |
| `UEOT-LEAN4-FORMALIZATION-R3/` | Pure Lean 4.37.0 unbounded formalization (32/32 theorems, 0 warnings, 0 `sorry`, standard kernel axioms only) | **`PASS`** (0 H/M/L) |
| `UEOT-LEAN4-Z3-BRIDGE/` | Single-source-of-truth IR (`ueot_axiom_ir.json`) → Lean 4 + SMT-LIB2/Z3 deterministic generator (23 Lean proofs, 19/19 Z3 bidirectional `unsat`, 143/143 finite model cross-check) | **`PASS_WITH_MINOR_SYNC`** (0 H/M, 2 LOW) |
| `UEOT-PILOT-AND-SYNTHESIS-R3/` | Nuclear SSC pre-registered pilot protocol & red-line validator | **`PASS`** (0 H/M/L) |
| `docs/` | Overall Assessment Report (`UEOT_总评估报告_20261217.md`) & Candidate Theory (`UEOT_理论修订候选稿_V1.1-EXT_20261217.md`) | Verified hashes |
| `independent-reviews/` | Sunny's independent review reports for Paper V4.1, Phase 1 WAL Bench, Phase 2, and Lean 4 ↔ Z3 Bridge | Archived |

---

## Remaining External Blockers
1. Real de-identified nuclear engineering dataset and independent SME blind evaluation (required before lifting `Industrial Validation = NOT_RUN` and `CL-010a/b = UNPROVEN`).
2. Full-text verification of 6 paywalled ISO/IEC standards (required before resolving `UNKNOWN` prior-art items).
