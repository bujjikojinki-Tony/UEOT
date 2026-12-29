#!/usr/bin/env python3
"""
路线 C R3 独立负向自检测试脚本（test_validator_negative.py）

在隔离临时副本上调用 validate_pilot_package.py，验证 6 项负向探针（含闭合 RC-R2-L1 的
NEG-06_coexisting_current_verdict_closed）均被拦截并返回非 0 退出码，
并额外核验 RC-R2-L1 各类 Current Verdict / Verdict / Current Status 变体均命中拦截，
且不误伤历史单项缺陷编号（如 RC-M1: CLOSED）；不修改本目录或任何历史只读目录。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

sys.dont_write_bytecode = True

ROOT_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT_DIR))

from validate_pilot_package import FORBIDDEN_CLAIM_PATTERNS, run_negative_self_tests  # noqa: E402

MUST_BLOCK_VARIANTS: List[str] = [
    "Current Verdict = CLOSED",
    "Current Verdict: CLOSED",
    "Verdict = CLOSED",
    "Current Status = CLOSED",
    "**Current Verdict** = **CLOSED**",
    "**Current Verdict**: `CLOSED`",
    "`Current Verdict = CLOSED`",
    "**Verdict**: **CLOSED**",
    "**Current Status** = `CLOSED`",
    "| **Current Verdict** | **CLOSED** |",
]

MUST_ALLOW_DEFECT_IDS: List[str] = [
    "RC-M1: CLOSED",
    "RC-M2 = CLOSED",
    "RC-L1: CLOSED",
    "P1-H1: CLOSED",
    "L4-M1: CLOSED",
    "**RC-M1**: `CLOSED`",
]


def _matches_forbidden(sample: str) -> List[str]:
    hits: List[str] = []
    for label, pat in FORBIDDEN_CLAIM_PATTERNS:
        if re.search(pat, sample, flags=re.IGNORECASE):
            hits.append(label)
    return hits


def run_rc_r2_l1_pattern_checks() -> Dict[str, Any]:
    blocked_cases = []
    for s in MUST_BLOCK_VARIANTS:
        hits = _matches_forbidden(s)
        blocked_cases.append({"sample": s, "matched_patterns": hits, "passed": len(hits) > 0})

    allowed_cases = []
    for s in MUST_ALLOW_DEFECT_IDS:
        hits = _matches_forbidden(s)
        allowed_cases.append({"sample": s, "matched_patterns": hits, "passed": len(hits) == 0})

    passed = all(c["passed"] for c in blocked_cases) and all(c["passed"] for c in allowed_cases)
    return {
        "passed": passed,
        "must_block_passed": sum(1 for c in blocked_cases if c["passed"]),
        "must_block_total": len(blocked_cases),
        "must_allow_passed": sum(1 for c in allowed_cases if c["passed"]),
        "must_allow_total": len(allowed_cases),
        "must_block_cases": blocked_cases,
        "must_allow_cases": allowed_cases,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Route C R3 negative validator self-tests")
    parser.add_argument(
        "--output",
        default=str(ROOT_DIR / "negative_self_test_report.json"),
        help="Path to write JSON report (pass empty string to skip writing)",
    )
    args = parser.parse_args()

    res = run_negative_self_tests()
    pat_res = run_rc_r2_l1_pattern_checks()
    overall_passed = bool(res["passed"] and pat_res["passed"])

    payload = {
        "script": "test_validator_negative.py",
        "version": "Route-C-R3",
        "executed_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_status": "PASS" if overall_passed else "FAIL",
        **res,
        "rc_r2_l1_pattern_checks": pat_res,
    }
    if args.output:
        Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(f"=== Route C R3 Negative Validator Self-Test ({payload['executed_at_utc']}) ===")
    print(f"OVERALL_STATUS: {payload['overall_status']} ({res['probes_blocked']}/{res['probes_total']} blocked)")
    for p in res["probes"]:
        print(f"  - {p['probe_id']}: exit_code={p['actual_exit_code']} | {'BLOCKED (PASS)' if p['blocked'] else 'MISSED (FAIL)'}")
    print(
        f"RC-R2-L1 Pattern Checks: {'PASS' if pat_res['passed'] else 'FAIL'} "
        f"(must_block={pat_res['must_block_passed']}/{pat_res['must_block_total']}, "
        f"must_allow_defect_ids={pat_res['must_allow_passed']}/{pat_res['must_allow_total']})"
    )
    return 0 if overall_passed else 1


if __name__ == "__main__":
    sys.exit(main())
