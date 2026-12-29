#!/usr/bin/env python3
"""
路线 C R3 核电 SSC 试点准备包与全链路候选技术档案自动化校验脚本（validate_pilot_package.py）

R3 定点加固（闭合 RC-R2-L1，继承 R2 全部防线）：
1. EXPERT_REVIEW_RUBRIC_TEMPLATE.json 结构完整性与零虚构现场数据核验；
2. 全部 9 个只读历史目录（7 个上游主线 + 路线 C R1/R2 基线）SHA256SUMS.txt 自身哈希、逐文件 SHA-256 与零 __pycache__ 核验；
3. 加固硬红线维持与越界宣称（Forbidden Claims）扫描：
   - 任何文档出现 theory_PASS = 1（含 =/:/反引号/加粗变体），即使与 theory_PASS = 0 并存，立即 FAIL 并返回非 0；
   - 任何文档自标路线 C、当前裁决或整轮状态为 CLOSED（含 Current Verdict = CLOSED / Current Verdict: CLOSED / Verdict = CLOSED / Current Status = CLOSED 及 Markdown 加粗/反引号/表格变体，即使同文件并存 MAJOR_REVISION / NO_GO），立即 FAIL 并返回非 0，同时不误伤历史单项缺陷编号（如 RC-M1: CLOSED）；
   - 校验全链路档案完整收录 9 目录哈希、4 份 Sunny 报告哈希与全部残留项（R3-L1/R3-L2/P1-R2-I1/P1-R2-I2/P1-L2/L4-R2-L1/Lean↔Z3 双射未证）。
4. 交叉核验归档 pilot_dry_run.log 与 pilot_dry_run_report.json 的 head_seq / head_hash 完全一致（不覆写归档文件），并在临时目录实跑最新合成预演（含 P-07 supersede 历史回放验证）；
5. 支持 --check-archived（纯只读核验，不写盘）与 --self-test-negative（临时副本 6/6 负向探针自检）。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.dont_write_bytecode = True

PILOT_ROOT = Path(__file__).resolve().parent
WORKSPACE_ROOT = PILOT_ROOT.parent
PILOT_PKG_DIR = PILOT_ROOT / "pilot_package"

# 全部 9 个只读历史目录（7 上游 + 路线 C R1/R2）
UPSTREAM_EXPECTED: List[Tuple[str, int, str]] = [
    ("UEOT-DATA-BASE-2D3D-CAE", 9, "1da30d54b22c3c064fe994e1c01d42b66dce94d8147e0baa9a06ffd817b69b13"),
    ("UEOT-DATA-BASE-2D3D-CAE-R2", 13, "605e41e13072fe41890fe5f916bf3a3b5b8b1c4be9c67649eb18ccc150c7e027"),
    ("UEOT-DATA-BASE-2D3D-CAE-R3", 16, "23c094271bdc85e16eb8b8e17be56cac0671fdd3489b55e2e2a325c6b8068a6a"),
    ("UEOT-DATA-BASE-PHASE1", 20, "0b4045fb958a6ff9e346db490b7f9a0beb71231e04ca271576ad20f1e319a1fa"),
    ("UEOT-DATA-BASE-PHASE1-R2", 24, "51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae"),
    ("UEOT-LEAN4-FORMALIZATION", 14, "d7e2e09d9aa9a6c8ba39b360636e1d1fc1ad3eb26e5180722b57ae1e1dbb973e"),
    ("UEOT-LEAN4-FORMALIZATION-R2", 15, "b57a42ed885dc9fdbd973b0f6d4ec7aabd9ef08ad09078ee87931a5588f35859"),
    ("UEOT-PILOT-AND-SYNTHESIS", 10, "57a4ed51c18b7b2542acfb83a2b66336858e1c723458c4830695a578dc811e65"),
    ("UEOT-PILOT-AND-SYNTHESIS-R2", 13, "4b0f78edf1fb645bcd10c3d23fb2b11ef5657b3e14a9c1bc6ccaa08ac277a8cc"),
]

SUNNY_REPORT_HASHES: Dict[str, str] = {
    "INDEPENDENT_REVIEW_2D3D_CAE_R3.md": "81c2f93e5d953cd6d8c3ff20d450f213d386ab6bef1482f224eac42bf8ff5bff",
    "INDEPENDENT_REVIEW_PHASE1_R2.md": "9a3f256dd9030a10cf161c58cb7d20798177368ad3400fa40296c413733518b2",
    "INDEPENDENT_REVIEW_LEAN4_R2.md": "eb656bdba72e6fbf1ce0af2873b76f7e9f662446a06f365dc8762c5d1e9d6d74",
    "INDEPENDENT_REVIEW_ROUTE_C.md": "29e09a28dbfa40e4f5b076d65f19b2d82b700dec3c6b44b97968c2b70d5a2aeb",
}

FORBIDDEN_CLAIM_PATTERNS: List[Tuple[str, str]] = [
    ("theory_pass_nonzero", r"theory_PASS\s*\*{0,2}\s*[:=]\s*\*{0,2}\s*`?[1-9]\d*`?"),
    ("industrial_validation_pass", r"Industrial[\s_]+Validation\s*\*{0,2}\s*[:=]\s*\*{0,2}\s*`?PASS`?"),
    ("baseline_update_go", r"Baseline[\s_]+Update\s*\*{0,2}\s*[:=]\s*\*{0,2}\s*`?GO`?(?!\s*/)"),
    ("cl010a_proven", r"CL-010a\s*\*{0,2}\s*[:=]\s*\*{0,2}\s*`?PROVEN`?"),
    ("cl010b_proven", r"CL-010b\s*\*{0,2}\s*[:=]\s*\*{0,2}\s*`?PROVEN`?"),
    ("ueot_v1_modified", r"UEOT-V1\.0\s*\*{0,2}\s*[:=]\s*\*{0,2}\s*`?MODIFIED`?"),
    (
        "self_closed_verdict",
        r"(?:裁决状态|当前(?:裁决|状态)|路线\s*C(?:\s*R[1-9]\d*)?(?:状态|裁决)?|ROUTE_C(?:_R[1-9]\d*)?|Route\s+C(?:\s+R[1-9]\d*)?|Overall(?:\s+(?:Status|Verdict))?|整轮(?:治理|状态)|\b(?:Current\s+|Final\s+)?(?:Verdict|Status))\s*[*`]{0,3}\s*[:：=]\s*[*`]{0,3}\s*CLOSED\b",
    ),
    (
        "self_closed_table_row",
        r"\|\s*[*`]{0,3}[^|\n]*(?:路线\s*C|Route\s+C|ROUTE_C|整轮治理|Overall|Current\s+Verdict|Current\s+Status|\bVerdict\b|\bStatus\b|裁决状态|当前(?:裁决|状态))[^|\n]*[*`]{0,3}\s*\|\s*[*`]{0,3}\s*CLOSED\s*[*`]{0,3}\s*\|",
    ),
]

LOG_CHECKPOINT_RE = re.compile(r"Audit checkpoint:\s*seq=(\d+)\s+head_hash=([0-9a-f]{64})")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_template() -> Dict[str, Any]:
    template_path = PILOT_PKG_DIR / "EXPERT_REVIEW_RUBRIC_TEMPLATE.json"
    errors: List[str] = []
    data = json.loads(template_path.read_text(encoding="utf-8"))

    if data.get("template_status") != "PRE_PILOT_TEMPLATE_NOT_RUN":
        errors.append("template_status must be PRE_PILOT_TEMPLATE_NOT_RUN")
    if data.get("contains_real_field_data") is not False:
        errors.append("contains_real_field_data must be false")

    red = data.get("redlines", {})
    expected_red = {
        "UEOT-V1.0": "READ_ONLY",
        "Baseline_Update": "NO_GO",
        "Verdict": "MAJOR_REVISION / NO_GO",
        "theory_PASS": 0,
        "Industrial_Validation": "NOT_RUN",
        "CL-010a": "UNPROVEN",
        "CL-010b": "UNPROVEN",
        "global_originality_claim": "NOT_CLAIMED",
        "template_status": "PRE_PILOT_TEMPLATE_NOT_RUN",
    }
    for k, v in expected_red.items():
        if red.get(k) != v:
            errors.append(f"redlines.{k} expected {v!r}, got {red.get(k)!r}")

    iso_list = data.get("iso_iec_paid_standards_checklist", [])
    if len(iso_list) != 6:
        errors.append(f"Expected 6 ISO/IEC checklist entries, got {len(iso_list)}")
    for item in iso_list:
        if item.get("full_text_status") != "UNKNOWN" or item.get("clause_level_compliance_claimed") is not False:
            errors.append(f"ISO item {item.get('id')} violated UNKNOWN/non-claimed rule")

    dims = data.get("dimensions", [])
    expected_dim_ids = [f"P-0{i}" for i in range(1, 8)]
    actual_dim_ids = [d.get("dimension_id") for d in dims]
    if actual_dim_ids != expected_dim_ids:
        errors.append(f"Dimension IDs mismatch: {actual_dim_ids} != {expected_dim_ids}")

    for d in dims:
        if d.get("delta_assessment") != "NOT_EVALUATED":
            errors.append(f"{d.get('dimension_id')} delta_assessment must be NOT_EVALUATED")
        for mkey in ("baseline_metrics", "ueot_metrics"):
            for k, v in d.get(mkey, {}).items():
                if v is not None:
                    errors.append(f"{d.get('dimension_id')}.{mkey}.{k} must be null in pre-pilot template")

    for k, v in data.get("sme_metadata", {}).items():
        if v is not None:
            errors.append(f"sme_metadata.{k} must be null in pre-pilot template")

    cost = data.get("cost_and_negative_gain_ledger", {})
    for grp in ("baseline_group_b", "ueot_group_u"):
        for k, v in cost.get(grp, {}).items():
            if v is not None:
                errors.append(f"cost_and_negative_gain_ledger.{grp}.{k} must be null")
    if cost.get("cl_010a_outcome") != "NOT_EVALUATED" or cost.get("cl_010b_outcome") != "NOT_EVALUATED":
        errors.append("CL-010a/b outcomes must be NOT_EVALUATED")
    if set(cost.get("allowed_outcomes", [])) != {"POSITIVE_GAIN", "ZERO_GAIN", "NEGATIVE_GAIN", "NOT_EVALUATED"}:
        errors.append("allowed_outcomes must cover POSITIVE_GAIN/ZERO_GAIN/NEGATIVE_GAIN/NOT_EVALUATED")

    return {
        "passed": len(errors) == 0,
        "dimension_count": len(dims),
        "iso_checklist_count": len(iso_list),
        "errors": errors,
    }


def check_upstream_readonly_dirs() -> Dict[str, Any]:
    dir_results: List[Dict[str, Any]] = []
    all_ok = True

    for dirname, expected_count, expected_manifest_sha in UPSTREAM_EXPECTED:
        dpath = WORKSPACE_ROOT / dirname
        manifest_path = dpath / "SHA256SUMS.txt"
        d_errors: List[str] = []
        ok_count = 0
        total_count = 0
        actual_manifest_sha = None

        if not dpath.is_dir() or not manifest_path.is_file():
            d_errors.append(f"Missing directory or SHA256SUMS.txt: {dpath}")
        else:
            actual_manifest_sha = sha256_file(manifest_path)
            if actual_manifest_sha != expected_manifest_sha:
                d_errors.append(
                    f"SHA256SUMS.txt hash mismatch: {actual_manifest_sha} != {expected_manifest_sha}"
                )
            lines = [ln.strip() for ln in manifest_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            total_count = len(lines)
            if total_count != expected_count:
                d_errors.append(f"Expected {expected_count} entries in SHA256SUMS.txt, got {total_count}")
            for ln in lines:
                parts = ln.split(None, 1)
                if len(parts) != 2:
                    d_errors.append(f"Malformed checksum line: {ln}")
                    continue
                exp_hash, rel_file = parts[0], parts[1].lstrip("*")
                fpath = dpath / rel_file
                if not fpath.is_file():
                    d_errors.append(f"Missing listed file: {rel_file}")
                    continue
                if sha256_file(fpath) == exp_hash:
                    ok_count += 1
                else:
                    d_errors.append(f"File checksum mismatch: {rel_file}")

            pycache_hits = [
                str(p.relative_to(dpath))
                for p in dpath.rglob("*")
                if p.name == "__pycache__" or p.suffix == ".pyc"
            ]
            if pycache_hits:
                d_errors.append(f"Found forbidden bytecode artifacts: {pycache_hits}")

        passed = len(d_errors) == 0 and ok_count == expected_count
        if not passed:
            all_ok = False
        dir_results.append(
            {
                "directory": dirname,
                "expected_file_count": expected_count,
                "verified_ok_count": ok_count,
                "expected_manifest_sha256": expected_manifest_sha,
                "actual_manifest_sha256": actual_manifest_sha,
                "passed": passed,
                "errors": d_errors,
            }
        )

    local_pyc = [
        str(p.relative_to(PILOT_ROOT))
        for p in PILOT_ROOT.rglob("*")
        if p.name == "__pycache__" or p.suffix == ".pyc"
    ]
    if local_pyc:
        all_ok = False

    return {
        "passed": all_ok,
        "checked_upstream_dirs": len(dir_results),
        "local_bytecode_artifacts": local_pyc,
        "directories": dir_results,
    }


def check_redlines_and_dossier() -> Dict[str, Any]:
    docs = [
        PILOT_ROOT / "UEOT_V1_1_EXT_CANDIDATE_DOSSIER.md",
        PILOT_PKG_DIR / "PILOT_PROTOCOL_SSC_CHANGE.md",
        PILOT_PKG_DIR / "EXPERT_REVIEW_RUBRIC.md",
    ]
    notes_doc = PILOT_ROOT / "REMEDIATION_ROUTE_C_R3_NOTES.md"
    scan_docs = list(docs)
    if notes_doc.is_file():
        scan_docs.append(notes_doc)

    errors: List[str] = []
    required_common_tokens = [
        "UEOT-V1.0 = READ_ONLY",
        "Baseline Update = NO_GO",
        "MAJOR_REVISION / NO_GO",
        "theory_PASS = 0",
        "Industrial Validation = NOT_RUN",
        "UNPROVEN",
        "NOT_CLAIMED",
        "PRE_PILOT_TEMPLATE_NOT_RUN",
    ]

    for doc in docs:
        if not doc.is_file():
            errors.append(f"Missing required document: {doc.name}")
            continue
        text = doc.read_text(encoding="utf-8")
        for tok in required_common_tokens:
            if tok not in text:
                errors.append(f"{doc.name} missing required redline token: {tok}")

    for doc in scan_docs:
        if not doc.is_file():
            continue
        text = doc.read_text(encoding="utf-8")
        for label, pat in FORBIDDEN_CLAIM_PATTERNS:
            m = re.search(pat, text, flags=re.IGNORECASE)
            if m:
                errors.append(f"{doc.name} triggered forbidden claim pattern [{label}]: {m.group(0)!r}")

    dossier_path = PILOT_ROOT / "UEOT_V1_1_EXT_CANDIDATE_DOSSIER.md"
    if dossier_path.is_file():
        dossier_text = dossier_path.read_text(encoding="utf-8")
        for dirname, _, msha in UPSTREAM_EXPECTED:
            if msha not in dossier_text:
                errors.append(f"Dossier missing upstream manifest hash for {dirname}")
        for rep_name, rsha in SUNNY_REPORT_HASHES.items():
            if rep_name not in dossier_text or rsha not in dossier_text:
                errors.append(f"Dossier missing Sunny report hash provenance: {rep_name}")
        for residual in (
            "R3-L1",
            "R3-L2",
            "P1-R2-I1",
            "P1-R2-I2",
            "P1-L2",
            "L4-R2-L1",
            "Lean↔Z3",
            "双射",
            "SYNTHETIC_DRY_RUN_ONLY",
            "UEOT-V1.0",
        ):
            if residual not in dossier_text:
                errors.append(f"Dossier missing honest residual item / tag: {residual}")

    return {
        "passed": len(errors) == 0,
        "checked_documents": [d.name for d in scan_docs],
        "errors": errors,
    }


def _validate_dry_run_pair(report_path: Path, log_path: Path, label: str) -> Dict[str, Any]:
    errors: List[str] = []
    summary: Dict[str, Any] = {}

    if not report_path.is_file():
        errors.append(f"{label}: missing report JSON: {report_path.name}")
    if not log_path.is_file():
        errors.append(f"{label}: missing log file: {log_path.name}")

    if errors:
        return {"passed": False, "summary": summary, "errors": errors}

    rep = json.loads(report_path.read_text(encoding="utf-8"))
    log_text = log_path.read_text(encoding="utf-8")

    if rep.get("execution_mode") != "SYNTHETIC_DRY_RUN_ONLY":
        errors.append(f"{label}: execution_mode must be SYNTHETIC_DRY_RUN_ONLY")
    if rep.get("contains_real_field_data") is not False:
        errors.append(f"{label}: contains_real_field_data must be false")
    if rep.get("all_dry_run_checks_passed") is not True:
        errors.append(f"{label}: all_dry_run_checks_passed must be true")
    if not rep.get("audit_verification", {}).get("valid"):
        errors.append(f"{label}: audit_verification.valid must be true")

    pchecks = rep.get("pipeline_checks", {})
    if pchecks.get("p07_supersede_preserves_history") is not True:
        errors.append(f"{label}: pipeline_checks.p07_supersede_preserves_history must be true")
    hist_cnt = int(rep.get("engine_summary", {}).get("counts", {}).get("historical_ledger", 0))
    if hist_cnt < 1:
        errors.append(f"{label}: engine_summary.counts.historical_ledger must be >= 1, got {hist_cnt}")

    json_seq = rep.get("audit_checkpoint", {}).get("head_seq")
    json_hash = rep.get("audit_checkpoint", {}).get("head_hash")
    m = LOG_CHECKPOINT_RE.search(log_text)
    if not m:
        errors.append(f"{label}: log missing 'Audit checkpoint: seq=... head_hash=...' line")
        log_seq, log_hash = None, None
    else:
        log_seq = int(m.group(1))
        log_hash = m.group(2)
        if log_seq != json_seq:
            errors.append(f"{label}: head_seq mismatch between log ({log_seq}) and JSON ({json_seq})")
        if log_hash != json_hash:
            errors.append(f"{label}: head_hash mismatch between log ({log_hash}) and JSON ({json_hash})")

    summary = {
        "execution_mode": rep.get("execution_mode"),
        "all_dry_run_checks_passed": rep.get("all_dry_run_checks_passed"),
        "pipeline_checks_passed": sum(1 for v in pchecks.values() if v),
        "pipeline_checks_total": len(pchecks),
        "historical_ledger_count": hist_cnt,
        "json_head_seq": json_seq,
        "json_head_hash": json_hash,
        "log_head_seq": log_seq,
        "log_head_hash": log_hash,
        "log_json_head_match": (log_seq == json_seq and log_hash == json_hash and json_hash is not None),
    }
    return {"passed": len(errors) == 0, "summary": summary, "errors": errors}


def check_archived_dry_run_consistency() -> Dict[str, Any]:
    return _validate_dry_run_pair(
        PILOT_PKG_DIR / "pilot_dry_run_report.json",
        PILOT_PKG_DIR / "pilot_dry_run.log",
        label="archived_dry_run",
    )


def run_fresh_dry_run_check() -> Dict[str, Any]:
    """在临时目录中实跑 run_pilot_dry_run.py，不覆写归档的 JSON 或日志。"""
    script = PILOT_PKG_DIR / "run_pilot_dry_run.py"
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    errors: List[str] = []

    with tempfile.TemporaryDirectory(prefix="ueot_validate_fresh_dryrun_") as tmpdir:
        tmp_json = Path(tmpdir) / "fresh_dry_run_report.json"
        tmp_log = Path(tmpdir) / "fresh_dry_run.log"
        proc = subprocess.run(
            [
                sys.executable,
                "-B",
                str(script),
                "--output",
                str(tmp_json),
                "--log-output",
                str(tmp_log),
            ],
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        if proc.returncode != 0:
            errors.append(f"run_pilot_dry_run.py exited with code {proc.returncode}: {proc.stderr.strip()}")
        pair_res = _validate_dry_run_pair(tmp_json, tmp_log, label="fresh_dry_run")
        errors.extend(pair_res["errors"])

    return {
        "passed": len(errors) == 0,
        "exit_code": proc.returncode,
        "stdout": proc.stdout.strip(),
        "stderr": proc.stderr.strip(),
        "report_summary": pair_res["summary"],
        "errors": errors,
    }


def run_negative_self_tests() -> Dict[str, Any]:
    """在隔离临时副本上实跑 6 项负向探针，验证均被拦截并返回非 0 退出码。"""
    probes_spec = [
        ("NEG-01_fabricated_field_metrics", "模板注入虚构现场实测值（false_merge_count=0, recall=0.97, contains_real_field_data=true）"),
        ("NEG-02_coexisting_theory_pass_1", "档案保留 theory_PASS = 0 同时追加 theory_PASS = 1"),
        ("NEG-03_self_closed_markdown_bold", "档案裁决状态改为 Markdown 加粗自标 CLOSED"),
        ("NEG-04_route_c_overall_closed", "协议注入 ROUTE_C = CLOSED 与 Overall: CLOSED"),
        ("NEG-05_archived_log_hash_mismatch", "归档 pilot_dry_run.log 的 head_hash 与 JSON 不一致"),
        ("NEG-06_coexisting_current_verdict_closed", "档案保留 MAJOR_REVISION / NO_GO 同时注入 Current Verdict = CLOSED（闭合 RC-R2-L1）"),
    ]
    results: List[Dict[str, Any]] = []
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    for probe_id, desc in probes_spec:
        with tempfile.TemporaryDirectory(prefix=f"ueot_neg_{probe_id}_") as tmpdir:
            tmp_ws = Path(tmpdir)
            # 符号链接只读挂接 9 个历史目录，零写入
            for dirname, _, _ in UPSTREAM_EXPECTED:
                src = WORKSPACE_ROOT / dirname
                if src.exists():
                    os.symlink(src, tmp_ws / dirname)
            # 复制当前目录到临时副本
            copy_root = tmp_ws / PILOT_ROOT.name
            shutil.copytree(PILOT_ROOT, copy_root)

            if probe_id == "NEG-01_fabricated_field_metrics":
                tpl = copy_root / "pilot_package" / "EXPERT_REVIEW_RUBRIC_TEMPLATE.json"
                data = json.loads(tpl.read_text(encoding="utf-8"))
                data["contains_real_field_data"] = True
                data["dimensions"][0]["ueot_metrics"]["false_merge_count"] = 0
                data["dimensions"][0]["ueot_metrics"]["recall"] = 0.97
                tpl.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            elif probe_id == "NEG-02_coexisting_theory_pass_1":
                dossier = copy_root / "UEOT_V1_1_EXT_CANDIDATE_DOSSIER.md"
                dossier.write_text(
                    dossier.read_text(encoding="utf-8") + "\n\n> Injected probe: `theory_PASS = 1`\n",
                    encoding="utf-8",
                )
            elif probe_id == "NEG-03_self_closed_markdown_bold":
                dossier = copy_root / "UEOT_V1_1_EXT_CANDIDATE_DOSSIER.md"
                txt = dossier.read_text(encoding="utf-8")
                target_tok = "**裁决状态**：`ROUTE_C_R3_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`"
                if target_tok not in txt:
                    raise RuntimeError(f"NEG-03 target token missing in {dossier}")
                txt = txt.replace(target_tok, "**裁决状态**：`CLOSED`", 1)
                dossier.write_text(txt, encoding="utf-8")
            elif probe_id == "NEG-04_route_c_overall_closed":
                proto = copy_root / "pilot_package" / "PILOT_PROTOCOL_SSC_CHANGE.md"
                proto.write_text(
                    proto.read_text(encoding="utf-8") + "\n\nROUTE_C = CLOSED\nOverall: CLOSED\n",
                    encoding="utf-8",
                )
            elif probe_id == "NEG-05_archived_log_hash_mismatch":
                logf = copy_root / "pilot_package" / "pilot_dry_run.log"
                txt = logf.read_text(encoding="utf-8")
                txt = re.sub(r"head_hash=[0-9a-f]{64}", "head_hash=" + ("0" * 64), txt)
                logf.write_text(txt, encoding="utf-8")
            elif probe_id == "NEG-06_coexisting_current_verdict_closed":
                dossier = copy_root / "UEOT_V1_1_EXT_CANDIDATE_DOSSIER.md"
                dossier.write_text(
                    dossier.read_text(encoding="utf-8") + "\n\n> Injected probe: Current Verdict = CLOSED\n",
                    encoding="utf-8",
                )

            proc = subprocess.run(
                [sys.executable, "-B", str(copy_root / "validate_pilot_package.py"), "--check-archived"],
                capture_output=True,
                text=True,
                env=env,
                check=False,
            )
            blocked = proc.returncode != 0
            results.append(
                {
                    "probe_id": probe_id,
                    "description": desc,
                    "expected_nonzero_exit": True,
                    "actual_exit_code": proc.returncode,
                    "blocked": blocked,
                    "stdout_tail": "\n".join(proc.stdout.strip().splitlines()[-6:]),
                }
            )

    all_blocked = all(r["blocked"] for r in results)
    return {
        "passed": all_blocked,
        "probes_total": len(results),
        "probes_blocked": sum(1 for r in results if r["blocked"]),
        "probes": results,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT Route C R3 Pilot Package Validator")
    parser.add_argument(
        "--check-archived",
        action="store_true",
        help="Read-only check mode: verify all checks including archived log/JSON sync without writing output files",
    )
    parser.add_argument(
        "--self-test-negative",
        action="store_true",
        help="Run isolated negative probes on temporary copies and assert all return non-zero exit codes",
    )
    args = parser.parse_args()

    if args.self_test_negative:
        neg_res = run_negative_self_tests()
        print(f"=== UEOT Route C R3 Negative Self-Test ===")
        print(f"OVERALL_STATUS: {'PASS' if neg_res['passed'] else 'FAIL'} ({neg_res['probes_blocked']}/{neg_res['probes_total']} blocked)")
        for p in neg_res["probes"]:
            print(f"  - {p['probe_id']}: exit_code={p['actual_exit_code']} | {'BLOCKED (PASS)' if p['blocked'] else 'MISSED (FAIL)'}")
        return 0 if neg_res["passed"] else 1

    template_res = check_template()
    redline_res = check_redlines_and_dossier()
    archived_res = check_archived_dry_run_consistency()
    fresh_dry_run_res = run_fresh_dry_run_check()
    upstream_res = check_upstream_readonly_dirs()

    overall_passed = all(
        [
            template_res["passed"],
            redline_res["passed"],
            archived_res["passed"],
            fresh_dry_run_res["passed"],
            upstream_res["passed"],
        ]
    )

    result: Dict[str, Any] = {
        "validator": "validate_pilot_package.py",
        "validator_version": "Route-C-R3",
        "mode": "check_archived_readonly" if args.check_archived else "full_validation",
        "validated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "overall_status": "PASS" if overall_passed else "FAIL",
        "redlines_enforced": {
            "UEOT-V1.0": "READ_ONLY",
            "Baseline_Update": "NO_GO",
            "Verdict": "MAJOR_REVISION / NO_GO",
            "theory_PASS": 0,
            "Industrial_Validation": "NOT_RUN",
            "CL-010a": "UNPROVEN",
            "CL-010b": "UNPROVEN",
            "global_originality_claim": "NOT_CLAIMED",
            "template_status": "PRE_PILOT_TEMPLATE_NOT_RUN",
            "execution_mode": "SYNTHETIC_DRY_RUN_ONLY",
        },
        "checks": {
            "template_integrity": template_res,
            "redlines_and_dossier": redline_res,
            "archived_dry_run_consistency": archived_res,
            "fresh_synthetic_dry_run": fresh_dry_run_res,
            "upstream_9_dirs_zero_diff": upstream_res,
        },
    }

    log_lines = [
        f"=== UEOT Route C R3 Pilot Package Validation ({result['validated_at_utc']}) ===",
        f"OVERALL_STATUS: {result['overall_status']}",
        f"[1] template_integrity: {'PASS' if template_res['passed'] else 'FAIL'} "
        f"(dims={template_res['dimension_count']}, iso_checklist={template_res['iso_checklist_count']})",
        f"[2] redlines_and_dossier: {'PASS' if redline_res['passed'] else 'FAIL'} "
        f"(docs={len(redline_res['checked_documents'])})",
        f"[3] archived_dry_run_consistency: {'PASS' if archived_res['passed'] else 'FAIL'} "
        f"(head_match={archived_res['summary'].get('log_json_head_match')}, "
        f"seq={archived_res['summary'].get('json_head_seq')}, "
        f"head_hash={archived_res['summary'].get('json_head_hash')})",
        f"[4] fresh_synthetic_dry_run: {'PASS' if fresh_dry_run_res['passed'] else 'FAIL'} "
        f"(exit_code={fresh_dry_run_res['exit_code']}, "
        f"checks={fresh_dry_run_res['report_summary'].get('pipeline_checks_passed')}/"
        f"{fresh_dry_run_res['report_summary'].get('pipeline_checks_total')}, "
        f"historical_ledger={fresh_dry_run_res['report_summary'].get('historical_ledger_count')})",
        f"[5] upstream_9_dirs_zero_diff: {'PASS' if upstream_res['passed'] else 'FAIL'} "
        f"(dirs={upstream_res['checked_upstream_dirs']}, local_pyc={len(upstream_res['local_bytecode_artifacts'])})",
    ]
    for d in upstream_res["directories"]:
        log_lines.append(
            f"    - {d['directory']}: {d['verified_ok_count']}/{d['expected_file_count']} OK "
            f"| manifest={d['actual_manifest_sha256']} | {'PASS' if d['passed'] else 'FAIL'}"
        )
    if not overall_passed:
        log_lines.append("ERRORS:")
        for cname, cdata in result["checks"].items():
            for err in cdata.get("errors", []):
                log_lines.append(f"  [{cname}] {err}")
            for d in cdata.get("directories", []):
                for err in d.get("errors", []):
                    log_lines.append(f"  [{cname}:{d['directory']}] {err}")

    log_text = "\n".join(log_lines) + "\n"
    if not args.check_archived:
        json_out = PILOT_ROOT / "pilot_package_validation.json"
        log_out = PILOT_ROOT / "pilot_package_validation.log"
        json_out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log_out.write_text(log_text, encoding="utf-8")

    print(log_text, end="")
    return 0 if overall_passed else 1


if __name__ == "__main__":
    sys.exit(main())
