#!/usr/bin/env python3
"""
核电 SSC 设计变更独立试点准备包 — 基于 Phase 1 R2 的合成预演脚本（run_pilot_dry_run.py, Route C R2）

严格约束：
1. 仅以只读方式调用上游 UEOT-DATA-BASE-PHASE1-R2/ 引擎与合成样本，严禁向任何上游目录写入或生成 __pycache__；
2. 所有运行均在临时隔离 SQLite 数据库上完成，不修改 UEOT-V1.0 或任何历史基线；
3. 输出报告明确标注 SYNTHETIC_DRY_RUN_ONLY，绝不冒充真实核电工业验证结果；
4. R2 补齐 P-07 supersede_assertion 历史保留与回放验证（RC-I1），并支持 --log-output 同步写出同次运行日志（RC-L1）。
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

# 防止在导入上游只读模块时产生任何 .pyc / __pycache__
sys.dont_write_bytecode = True

SCRIPT_DIR = Path(__file__).resolve().parent
PILOT_ROOT = SCRIPT_DIR.parent
WORKSPACE_ROOT = PILOT_ROOT.parent
PHASE1_R2_DIR = WORKSPACE_ROOT / "UEOT-DATA-BASE-PHASE1-R2"
SAMPLES_DIR = PHASE1_R2_DIR / "samples"
TEMPLATE_PATH = SCRIPT_DIR / "EXPERT_REVIEW_RUBRIC_TEMPLATE.json"

if not PHASE1_R2_DIR.is_dir():
    raise RuntimeError(f"Read-only upstream Phase 1 R2 directory not found: {PHASE1_R2_DIR}")

# 将只读上游目录加入 sys.path（sys.dont_write_bytecode=True 已启用）
sys.path.insert(0, str(PHASE1_R2_DIR))

from adapters.cae_result_adapter import ingest_cae_result_file  # noqa: E402
from adapters.dexpi_pid_adapter import ingest_dexpi_pid_file  # noqa: E402
from adapters.step_ap242_adapter import ingest_step_ap242_file  # noqa: E402
from ueot_db_engine import (  # noqa: E402
    Actor,
    GranularityMapping,
    UEOTSQLiteEngine,
)


REDLINES: Dict[str, Any] = {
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
}


def run_synthetic_pilot_dry_run() -> Dict[str, Any]:
    """在隔离临时 SQLite 数据库上执行完整合成试点预演流水线（含 P-07 supersede 历史回放验证）。"""
    template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    template_dim_ids = [d["dimension_id"] for d in template["dimensions"]]

    with tempfile.TemporaryDirectory(prefix="ueot_pilot_dry_run_") as tmpdir:
        db_path = Path(tmpdir) / "pilot_dry_run.db"
        with UEOTSQLiteEngine(str(db_path)) as engine:
            # Step 1: 注册不可变治理主体
            human = Actor("ACTOR_HumanChiefEngineer", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer")
            bot = Actor("ACTOR_CAE_SOLVER_BOT", "AI_OR_TOOL", "ThermalHydraulicsSolverBot")
            engine.register_actor(human)
            engine.register_actor(bot)

            # Step 2: 导入合成开放格式样本（DEXPI 2D P&ID + STEP AP242 3D）
            dexpi_res = ingest_dexpi_pid_file(engine, str(SAMPLES_DIR / "ssc001_pid_dexpi.xml"))
            step_res = ingest_step_ap242_file(engine, str(SAMPLES_DIR / "ssc001_3d_ap242.stp"))

            # Step 3: 冻结配置基线快照 CFG_BL_03
            snap_hash = engine.freeze_cfg_snapshot(
                "CFG_BL_03",
                {
                    "baseline": "CFG_BL_03",
                    "scope": "SYNTHETIC_SSC_001_DRY_RUN",
                    "rated_flow": 500,
                    "dn": 200,
                },
            )

            # Step 4: 导入合成 CAE 包（正常、裕量失败、过期快照）
            cae_pass_res = ingest_cae_result_file(
                engine,
                str(SAMPLES_DIR / "ssc001_cae_result.json"),
                override_snapshot_hash=snap_hash,
            )
            cae_margin_res = ingest_cae_result_file(
                engine,
                str(SAMPLES_DIR / "ssc001_cae_margin_fail.json"),
                override_snapshot_hash=snap_hash,
            )
            cae_stale_res = ingest_cae_result_file(
                engine,
                str(SAMPLES_DIR / "ssc001_cae_stale_snap.json"),
            )

            # Step 5: 注册显式 GranularityMapping（1:N 与 N:1）及 D-M4 occupies
            gm_2d_3d = GranularityMapping(
                mid="GM_2D_TO_3D_DRYRUN",
                src_reps=("REP_2D_PID_PUMP_001",),
                dst_reps=(
                    "REP_3D_CAD_PART_01_CASING",
                    "REP_3D_CAD_PART_02_IMPELLER",
                    "REP_3D_CAD_PART_03_MOTOR",
                    "REP_3D_CAD_PART_04_BASEPLATE",
                ),
                cardinality="1:N",
                ueo_scope="UEO_SSC_001",
                invariant_params=("rated_flow", "dn"),
                cfg="CFG_BL_03",
                approved=True,
                authority_ref=human.actor_id,
            )
            gm_3d_cae = GranularityMapping(
                mid="GM_3D_TO_CAE_DRYRUN",
                src_reps=(
                    "REP_3D_CAD_PART_01_CASING",
                    "REP_3D_CAD_PART_02_IMPELLER",
                    "REP_3D_CAD_PART_03_MOTOR",
                    "REP_3D_CAD_PART_04_BASEPLATE",
                ),
                dst_reps=("REP_CAE_LUMPED_PUMP_001",),
                cardinality="N:1",
                ueo_scope="UEO_SSC_001",
                invariant_params=("rated_flow", "dn"),
                cfg="CFG_BL_03",
                approved=True,
                authority_ref=human.actor_id,
            )
            engine.register_gran_map(gm_2d_3d)
            engine.register_gran_map(gm_3d_cae)

            occ_res = engine.register_occupies(
                occ_id="OCC_FP001_SSC001_DRYRUN",
                fp_ueo_id="FP_001",
                phys_ueo_id="UEO_SSC_001",
                cfg="CFG_BL_03",
                t_from=100,
                t_to=300,
                authority_ref=human.actor_id,
            )

            # Step 6 (P-01): 跨层一致性与 occupies 核查
            consistency_res = engine.check_2d3d_cae_consistency(
                "UEO_SSC_001", "CFG_BL_03", ["rated_flow", "dn"]
            )
            occupies_check_res = engine.check_occupies_cross_layer_consistency(
                "FP_001", "CFG_BL_03", ["rated_flow", "dn"], t_valid=120
            )

            # Step 7 (P-05): 4 步 CAE 升格门控测试
            # 7a. 非人类主体越权升格必须被拒
            prom_bot_reject = engine.promote_cae_output(
                pkg=cae_pass_res["pkg_id"],
                target_cfg="CFG_BL_03",
                t_valid=120,
                signer_id=bot.actor_id,
                signer_is_human=False,
                new_aid="ASN_DRYRUN_BOT_ATTEMPT",
                t_from=100,
                t_to=300,
                recorded_at=125,
            )
            # 7b. 过期快照升格必须被拒
            prom_stale_reject = engine.promote_cae_output(
                pkg=cae_stale_res["pkg_id"],
                target_cfg="CFG_BL_03",
                t_valid=120,
                signer_id=human.actor_id,
                signer_is_human=True,
                new_aid="ASN_DRYRUN_STALE_ATTEMPT",
                t_from=100,
                t_to=300,
                recorded_at=125,
            )
            # 7c. 裕量失败允许降级为 NCR_DEGRADED（绝不产出 Calculated）
            prom_margin_ncr = engine.promote_cae_output(
                pkg=cae_margin_res["pkg_id"],
                target_cfg="CFG_BL_03",
                t_valid=120,
                signer_id=human.actor_id,
                signer_is_human=True,
                new_aid="ASN_DRYRUN_MARGIN_ATTEMPT",
                t_from=100,
                t_to=300,
                recorded_at=125,
                allow_ncr_degrade=True,
                ncr_aid="ASN_DRYRUN_NCR_001",
            )
            # 7d. 合法人类签核升格成功
            prom_human_pass = engine.promote_cae_output(
                pkg=cae_pass_res["pkg_id"],
                target_cfg="CFG_BL_03",
                t_valid=120,
                signer_id=human.actor_id,
                signer_is_human=True,
                new_aid="ASN_DRYRUN_CALC_001",
                t_from=100,
                t_to=300,
                recorded_at=125,
            )

            # Step 8 (P-04): 变更传播与子集不变量 C_sigma ⊆ P_sigma ⊆ R_sigma
            propagation_res = engine.propagate_change_from_db(
                "UEO_SSC_001", confirmed_nodes=["UEO_HX_001"]
            )
            r_set = set(propagation_res.get("R_sigma_reachable", []))
            p_set = set(propagation_res.get("P_sigma_potential_impact", []))
            c_set = set(propagation_res.get("C_sigma_confirmed_impact", []))
            subset_invariant_ok = bool(
                propagation_res.get("subset_invariant_chain_C_P_R")
                and len(r_set) > 0
                and c_set.issubset(p_set)
                and p_set.issubset(r_set)
            )

            # Step 9 (P-06): 双时态历史回放（t_as_of=120 无前瞻 vs t_as_of=125 可见）
            replay_before = engine.query_historical_replay(
                ueo_id="UEO_SSC_001",
                prop="peak_casing_stress",
                cfg="CFG_BL_03",
                t_valid=120,
                t_as_of=120,
                allow_prospective=False,
            )
            replay_after = engine.query_historical_replay(
                ueo_id="UEO_SSC_001",
                prop="peak_casing_stress",
                cfg="CFG_BL_03",
                t_valid=120,
                t_as_of=125,
                allow_prospective=False,
            )
            calc_hits_after = [h for h in replay_after if h.get("value_role") == "Calculated"]
            ncr_hits_after = [h for h in replay_after if h.get("value_role") != "Calculated"]

            # Step 10 (P-07, RC-I1): 真实调用 supersede_assertion 并验证历史行保留 + 导出外部审计检查点
            supersede_target_aid = "ASN_DRYRUN_CALC_001"
            engine.supersede_assertion(
                supersede_target_aid,
                reason="SYNTHETIC_PILOT_P07_SUPERSEDE_REPLAY_CHECK",
                ledger="historical",
            )
            replay_after_supersede = engine.query_historical_replay(
                ueo_id="UEO_SSC_001",
                prop="peak_casing_stress",
                cfg="CFG_BL_03",
                t_valid=120,
                t_as_of=125,
                allow_prospective=False,
            )
            superseded_rows = [
                h for h in replay_after_supersede if h.get("aid") == supersede_target_aid
            ]
            audit_checkpoint = engine.export_audit_checkpoint()
            audit_verification = engine.verify_audit_chain(
                expected_head_hash=audit_checkpoint["head_hash"],
                expected_min_seq=audit_checkpoint["head_seq"],
            )
            summary = engine.get_summary()
            historical_ledger_count = int(summary.get("counts", {}).get("historical_ledger", 0))
            supersede_preserves_history_ok = bool(
                len(superseded_rows) == 1
                and superseded_rows[0].get("status") == "SUPERSEDED"
                and superseded_rows[0].get("deleted") is False
                and superseded_rows[0].get("historically_queryable") is True
                and historical_ledger_count >= 1
            )

    # 汇总合成预演检查断言（12/12）
    checks: Dict[str, bool] = {
        "ingest_dexpi_ok": len(dexpi_res.get("ingested_ueos", [])) >= 5,
        "ingest_step_ok": len(step_res.get("ingested_reps", [])) >= 4,
        "consistency_consistent": consistency_res.get("status") == "CONSISTENT",
        "occupies_consistent": occupies_check_res.get("status") == "CONSISTENT",
        "bot_promotion_rejected": (not prom_bot_reject.get("promoted")) and ("A_human_authority" in prom_bot_reject.get("failed_gates", [])),
        "stale_snapshot_rejected": (not prom_stale_reject.get("promoted")) and ("B_baseline_snapshot" in prom_stale_reject.get("failed_gates", [])),
        "margin_fail_ncr_degraded": (not prom_margin_ncr.get("promoted")) and (prom_margin_ncr.get("pkg_status") == "NCR_DEGRADED"),
        "human_promotion_passed": bool(prom_human_pass.get("promoted")) and (prom_human_pass.get("pkg_status") == "PROMOTED"),
        "propagation_subset_invariant": subset_invariant_ok,
        "bitemporal_no_lookahead": len(replay_before) == 0 and len(calc_hits_after) == 1 and len(ncr_hits_after) == 1,
        "p07_supersede_preserves_history": supersede_preserves_history_ok,
        "audit_checkpoint_verified": bool(audit_verification.get("valid")),
    }
    all_passed = all(checks.values())

    # 生成与 EXPERT_REVIEW_RUBRIC_TEMPLATE.json 的 P-01..P-07 对齐的合成预演映射
    dimension_dry_run_alignment: List[Dict[str, Any]] = [
        {
            "dimension_id": "P-01",
            "dry_run_status": "SYNTHETIC_PIPELINE_EXECUTED" if (checks["consistency_consistent"] and checks["occupies_consistent"]) else "DRY_RUN_FAIL",
            "engine_outputs": {
                "consistency_status": consistency_res.get("status"),
                "occupies_status": occupies_check_res.get("status"),
                "occ_id": occ_res.occ_id,
            },
            "industrial_score": None,
        },
        {
            "dimension_id": "P-02",
            "dry_run_status": "SYNTHETIC_SCHEMA_READY_NOT_FIELD_TESTED",
            "engine_outputs": {
                "active_cfg": "CFG_BL_03",
                "snapshot_hash": snap_hash,
            },
            "industrial_score": None,
        },
        {
            "dimension_id": "P-03",
            "dry_run_status": "SYNTHETIC_PIPELINE_EXECUTED" if checks["stale_snapshot_rejected"] else "DRY_RUN_FAIL",
            "engine_outputs": {
                "frozen_cfg": "CFG_BL_03",
                "stale_snapshot_decision": prom_stale_reject.get("decision"),
                "stale_snapshot_failed_gates": prom_stale_reject.get("failed_gates"),
            },
            "industrial_score": None,
        },
        {
            "dimension_id": "P-04",
            "dry_run_status": "SYNTHETIC_PIPELINE_EXECUTED" if checks["propagation_subset_invariant"] else "DRY_RUN_FAIL",
            "engine_outputs": {
                "R_sigma_reachable": sorted(r_set),
                "P_sigma_potential_impact": sorted(p_set),
                "C_sigma_confirmed_impact": sorted(c_set),
                "subset_invariant_chain_C_P_R": subset_invariant_ok,
            },
            "industrial_score": None,
        },
        {
            "dimension_id": "P-05",
            "dry_run_status": "SYNTHETIC_PIPELINE_EXECUTED" if (checks["bot_promotion_rejected"] and checks["margin_fail_ncr_degraded"] and checks["human_promotion_passed"]) else "DRY_RUN_FAIL",
            "engine_outputs": {
                "bot_attempt_decision": prom_bot_reject.get("decision"),
                "margin_fail_pkg_status": prom_margin_ncr.get("pkg_status"),
                "human_attempt_pkg_status": prom_human_pass.get("pkg_status"),
            },
            "industrial_score": None,
        },
        {
            "dimension_id": "P-06",
            "dry_run_status": "SYNTHETIC_PIPELINE_EXECUTED" if checks["bitemporal_no_lookahead"] else "DRY_RUN_FAIL",
            "engine_outputs": {
                "replay_at_t120_count": len(replay_before),
                "replay_at_t125_calculated_count": len(calc_hits_after),
                "replay_at_t125_ncr_count": len(ncr_hits_after),
            },
            "industrial_score": None,
        },
        {
            "dimension_id": "P-07",
            "dry_run_status": "SYNTHETIC_PIPELINE_EXECUTED" if (checks["audit_checkpoint_verified"] and checks["p07_supersede_preserves_history"]) else "DRY_RUN_FAIL",
            "engine_outputs": {
                "supersede_target_aid": supersede_target_aid,
                "supersede_status": superseded_rows[0].get("status") if superseded_rows else None,
                "supersede_historically_queryable": superseded_rows[0].get("historically_queryable") if superseded_rows else None,
                "historical_ledger_count": historical_ledger_count,
                "audit_checkpoint": audit_checkpoint,
                "audit_verification_valid": audit_verification.get("valid"),
            },
            "industrial_score": None,
        },
    ]

    report: Dict[str, Any] = {
        "report_type": "PILOT_PIPELINE_SYNTHETIC_DRY_RUN",
        "execution_mode": "SYNTHETIC_DRY_RUN_ONLY",
        "template_status": "PRE_PILOT_TEMPLATE_NOT_RUN",
        "contains_real_field_data": False,
        "generated_at_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "upstream_engine_readonly_dir": "UEOT-DATA-BASE-PHASE1-R2",
        "aligned_template_dimensions": template_dim_ids,
        "redlines": REDLINES,
        "pipeline_checks": checks,
        "all_dry_run_checks_passed": all_passed,
        "dimension_dry_run_alignment": dimension_dry_run_alignment,
        "engine_summary": summary,
        "audit_checkpoint": audit_checkpoint,
        "audit_verification": audit_verification,
    }
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT SSC Pilot Synthetic Dry Run (Read-Only Phase 1 R2)")
    parser.add_argument(
        "--output",
        default=str(SCRIPT_DIR / "pilot_dry_run_report.json"),
        help="Path to write pilot_dry_run_report.json",
    )
    parser.add_argument(
        "--log-output",
        default=None,
        help="Optional path to write exact stdout log from this same run (ensures head_hash/head_seq sync)",
    )
    args = parser.parse_args()

    report = run_synthetic_pilot_dry_run()
    out_path = Path(args.output)
    out_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    passed_cnt = sum(1 for v in report["pipeline_checks"].values() if v)
    total_cnt = len(report["pipeline_checks"])
    log_lines = [
        f"[SYNTHETIC_DRY_RUN_ONLY] Pilot pipeline checks: {passed_cnt}/{total_cnt} PASSED",
        f"P-07 supersede historical_ledger={report['engine_summary']['counts']['historical_ledger']} "
        f"preserves_history={report['pipeline_checks']['p07_supersede_preserves_history']}",
        f"Audit checkpoint: seq={report['audit_checkpoint']['head_seq']} head_hash={report['audit_checkpoint']['head_hash']}",
        f"Report written to: {out_path}",
    ]
    log_text = "\n".join(log_lines) + "\n"
    if args.log_output:
        Path(args.log_output).write_text(log_text, encoding="utf-8")
    print(log_text, end="")
    return 0 if report["all_dry_run_checks_passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
