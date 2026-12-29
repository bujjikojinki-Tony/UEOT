#!/usr/bin/env python3
"""
UEOT-DATA-BASE-2D3D-CAE-R3 中的 R2 定点整改回归测试脚本（完整兼容并保留 T-R2-01..T-R2-07）

覆盖范围：
  - 原型侧全部 5 项 HIGH 缺陷：D-H1 (A-05), D-H2 (A-06), D-H3 (B-05), D-H4 (B-06), D-H5 (C-05)
  - 原型侧关键 MEDIUM / LOW 边界：D-M1 (A-02), D-M2 (A-08), D-M3 (A-09), D-M5 (B-02),
    D-M6 (B-04), D-M7 (B-07), D-M8 (B-08), D-M9 (C-08), D-M10, D-L1 (A-12), D-L2 (B-10), D-L3 (A-11)
  - Z3 5.5.0 侧（在 Z3 解释器下自动执行，否则标注跳过但建议用 .venv_z3 运行）：
    D-M11 (GranMap EXT-07 & V-07/V-09 + 消融), D-M12 (EXT-06 标注), D-M13 (V-01 含 2D∧CAE),
    D-M14 (EXT-02 跨对象重放非冗余 + V-08 + 消融), D-M15 (fault-inject 精确打穿 V-04、V-03 纵深保持 unsat)

用法：
  PYTHONDONTWRITEBYTECODE=1 .venv_z3/bin/python -B test_r2_remediation.py --json r2_regression_results.json
  或纯 Python 仅跑原型项：
  PYTHONDONTWRITEBYTECODE=1 python3 -B test_r2_remediation.py --prototype-only
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List

import ueot_2d3d_cae_prototype as proto

try:
    import z3
    import run_2d3d_cae_z3_check as z3check

    HAS_Z3 = True
except ImportError:
    HAS_Z3 = False


def make_base_cp() -> proto.UEOTSemanticControlPlane:
    cp = proto.UEOTSemanticControlPlane()
    cp.register_actor(proto.Actor("ACTOR_HumanChiefEngineer", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))
    cp.register_actor(proto.Actor("ACTOR_CAE_SOLVER_BOT", "AI_OR_TOOL", "SolverBot"))
    cp.register_ueo(proto.UEO("UEO_SSC_001", "PHYSICAL_INSTANCE", "CentrifugalPump", "SIPump", "SafetyInjection"))
    cp.register_ueo(proto.UEO("UEO_SSC_002", "PHYSICAL_INSTANCE", "CentrifugalPump", "SIPump2", "SafetyInjection"))
    return cp


def test_dh1_and_dm2_invariant_params_cannot_be_bypassed() -> Dict[str, Any]:
    """D-H1 (A-05) & D-M2 (A-08): 强制并入 GranMap.invariant_params，禁止缩小或空 key_params 绕过失配。"""
    cp = make_base_cp()
    cp.register_rep(proto.Representation("R2D", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_1", {"rated_flow": 510, "dn": 200}, "pid://1"))
    cp.register_rep(proto.Representation("R3D_1", "REP_3D_GEOMETRY", "UEO_SSC_001", "CFG_1", {"rated_flow": 500, "dn": 200}, "cad://1"))
    cp.register_rep(proto.Representation("R3D_2", "REP_3D_GEOMETRY", "UEO_SSC_001", "CFG_1", {"rated_flow": 500, "dn": 200}, "cad://2"))
    cp.register_gran_map(
        proto.GranularityMapping(
            mid="GM_1",
            src_reps=("R2D",),
            dst_reps=("R3D_1", "R3D_2"),
            cardinality="1:N",
            ueo_scope="UEO_SSC_001",
            invariant_params=("rated_flow", "dn"),
            cfg="CFG_1",
            approved=True,
            authority_ref="ACTOR_HumanChiefEngineer",
        )
    )
    # D-H1: 调用方仅传 ["dn"]，试图绕过 rated_flow 510 vs 500 失配
    res_subset = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_1", ["dn"])
    assert res_subset["status"] == "BLOCK_SET" and res_subset["reason"] == "CROSS_REP_MISMATCH", res_subset
    assert "rated_flow" in res_subset["effective_params"], res_subset

    # D-M2: 调用方传空 key_params=[]，仍必须并入 invariant_params 检出失配
    res_empty_with_map = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_1", [])
    assert res_empty_with_map["status"] == "BLOCK_SET" and res_empty_with_map["reason"] == "CROSS_REP_MISMATCH", res_empty_with_map

    # D-M2: 无映射且空 key_params=[] -> fail-closed BLOCK_SET (EMPTY_KEY_PARAMS)
    cp2 = make_base_cp()
    cp2.register_rep(proto.Representation("R2D_SINGLE", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_2", {"rated_flow": 500}, "pid://2"))
    res_empty_no_map = cp2.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_2", [])
    assert res_empty_no_map["status"] == "BLOCK_SET" and res_empty_no_map["reason"] == "EMPTY_KEY_PARAMS", res_empty_no_map
    return {"subset_result": res_subset["reason"], "empty_with_map": res_empty_with_map["reason"], "empty_no_map": res_empty_no_map["reason"]}


def test_dm3_and_dl1_fail_closed_empty_or_unknown_ueo() -> Dict[str, Any]:
    """D-M3 (A-09) & D-L1 (A-12): 不存在的 UEO、空字符串 UEO 或空表示集必须 fail-closed 进入 BLOCK_SET。"""
    cp = make_base_cp()
    r_unknown = cp.check_2d3d_cae_consistency("UEO_DOES_NOT_EXIST", "CFG_1", ["dn"])
    r_empty_uid = cp.check_2d3d_cae_consistency("", "CFG_1", ["dn"])
    r_empty_reps = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_EMPTY", ["dn"])
    assert r_unknown["status"] == "BLOCK_SET" and r_unknown["reason"] == "INVALID_OR_UNKNOWN_UEO", r_unknown
    assert r_empty_uid["status"] == "BLOCK_SET" and r_empty_uid["reason"] == "INVALID_OR_UNKNOWN_UEO", r_empty_uid
    assert r_empty_reps["status"] == "BLOCK_SET" and r_empty_reps["reason"] == "EMPTY_REPRESENTATION_SET", r_empty_reps
    return {"unknown_ueo": r_unknown["reason"], "empty_ueo": r_empty_uid["reason"], "empty_reps": r_empty_reps["reason"]}


def test_dh2_dm1_dl3_gran_map_validation_and_explicit_1to1() -> Dict[str, Any]:
    """D-H2 (A-06), D-M1 (A-02), D-L3 (A-11): 校验 cardinality、非空 src/dst、存在性与作用域，且 1:1 须显式映射。"""
    cp = make_base_cp()
    cp.register_rep(proto.Representation("R2D", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_1", {"dn": 200}, "pid://1"))
    cp.register_rep(proto.Representation("R3D_1", "REP_3D_GEOMETRY", "UEO_SSC_001", "CFG_1", {"dn": 200}, "cad://1"))
    cp.register_rep(proto.Representation("R3D_OTHER_UEO", "REP_3D_GEOMETRY", "UEO_SSC_002", "CFG_1", {"dn": 200}, "cad://other"))

    # D-M1: 等计数 1:1 无显式 GranMap -> 必须 BLOCK_SET (UNCOVERED_GRANULARITY_DIFF)
    res_no_map = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_1", ["dn"])
    assert res_no_map["status"] == "BLOCK_SET" and res_no_map["reason"] == "UNCOVERED_GRANULARITY_DIFF", res_no_map

    # D-H2: 空 dst + 错误 cardinality (src=2, dst=0, card="1:1") -> register_gran_map 拒绝
    rejected_empty_dst = False
    try:
        cp.register_gran_map(
            proto.GranularityMapping("GM_BAD_BAG", ("R2D", "R3D_1"), (), "1:1", "UEO_SSC_001", ("dn",), "CFG_1", True, "ACTOR_HumanChiefEngineer")
        )
    except ValueError:
        rejected_empty_dst = True
    assert rejected_empty_dst, "Empty dst / invalid cardinality bag was not rejected"

    # D-L3: 引用不存在的幽灵 rep ID -> register_gran_map 拒绝
    rejected_ghost = False
    try:
        cp.register_gran_map(
            proto.GranularityMapping("GM_GHOST", ("R2D",), ("REP_GHOST_999",), "1:1", "UEO_SSC_001", ("dn",), "CFG_1", True, "ACTOR_HumanChiefEngineer")
        )
    except ValueError:
        rejected_ghost = True
    assert rejected_ghost, "Ghost rep ID in GranMap was not rejected"

    # D-H2: 引用跨 UEO 的 rep -> register_gran_map 拒绝
    rejected_cross_ueo = False
    try:
        cp.register_gran_map(
            proto.GranularityMapping("GM_CROSS", ("R2D",), ("R3D_OTHER_UEO",), "1:1", "UEO_SSC_001", ("dn",), "CFG_1", True, "ACTOR_HumanChiefEngineer")
        )
    except ValueError:
        rejected_cross_ueo = True
    assert rejected_cross_ueo, "Cross-UEO rep in GranMap was not rejected"

    # D-M1 正向: 注册合法显式 1:1 GranMap 后放行 VALID_EXPLICIT_1_TO_1_MAP
    cp.register_gran_map(
        proto.GranularityMapping("GM_1TO1_OK", ("R2D",), ("R3D_1",), "1:1", "UEO_SSC_001", ("dn",), "CFG_1", True, "ACTOR_HumanChiefEngineer")
    )
    res_with_1to1 = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_1", ["dn"])
    assert res_with_1to1["status"] == "CONSISTENT" and res_with_1to1["reason"] == "VALID_EXPLICIT_1_TO_1_MAP", res_with_1to1
    return {
        "no_map_1to1": res_no_map["reason"],
        "rejected_empty_dst": rejected_empty_dst,
        "rejected_ghost": rejected_ghost,
        "rejected_cross_ueo": rejected_cross_ueo,
        "explicit_1to1_ok": res_with_1to1["reason"],
    }


def test_dh3_cross_object_cae_replay_blocked() -> Dict[str, Any]:
    """D-H3 (B-05): CAE 表示锚在 UEO_SSC_001，试图升格写到 UEO_SSC_002 -> I_identity=F 拒绝。"""
    cp = make_base_cp()
    cp.register_rep(proto.Representation("REP_CAE_001", "REP_CAE_MODEL", "UEO_SSC_001", "CFG_1", {"rated_flow": 500}, "cae://1"))
    snap = cp.freeze_cfg_snapshot("CFG_1", {"rated_flow": 500})
    pkg = proto.CAEPackage(
        pkg_id="PKG_REPLAY",
        rep_cae_id="REP_CAE_001",
        ueo_id="UEO_SSC_002",  # 跨对象重放攻击
        prop="stress_margin",
        calc_value=1.5,
        unit="ratio",
        target_cfg="CFG_1",
        input_snapshot_hash=snap,
        solver_ver="Solver-4.2",
        mesh_fingerprint="sha256:m1",
        bc_hash="sha256:bc1",
        converged=True,
        margin_ok=True,
    )
    cp.register_cae_package(pkg)
    res = cp.promote_cae_output(pkg, "CFG_1", 10, "ACTOR_HumanChiefEngineer", True, "ASN_REPLAY", 0, 20, 5)
    assert (not res["promoted"]) and ("I_identity" in res["failed_gates"]), res
    assert "ASN_REPLAY" not in cp.assertions
    return {"promoted": res["promoted"], "failed_gates": res["failed_gates"]}


def test_dh4_dm6_dm7_dm8_dl2_promotion_hardening() -> Dict[str, Any]:
    """D-H4 (B-06), D-M6 (B-04), D-M7 (B-07), D-M8 (B-08), D-L2 (B-10): 升格通道独占与边界加固。"""
    cp = make_base_cp()
    cp.register_rep(proto.Representation("REP_CAE_001", "REP_CAE_MODEL", "UEO_SSC_001", "CFG_1", {"rated_flow": 500}, "cae://1"))
    snap = cp.freeze_cfg_snapshot("CFG_1", {"rated_flow": 500})

    # D-H4: add_assertion 禁止外部直接写入 Calculated
    blocked_direct_calc = False
    try:
        cp.add_assertion(
            proto.QualifiedAssertion(
                aid="ASN_BYPASS_CALC",
                ueo_id="UEO_SSC_001",
                prop="stress",
                value=100.0,
                unit="MPa",
                value_role="Calculated",
                context="Bypass",
                cfg="CFG_1",
                t_from=0,
                t_to=20,
                recorded_at=5,
                provenance={},
                authority_holder="ACTOR_HumanChiefEngineer",
                is_human_authority=True,
            )
        )
    except PermissionError:
        blocked_direct_calc = True
    assert blocked_direct_calc, "Direct Calculated assertion via add_assertion was not blocked"

    # D-M7: 禁止外部直接构造或篡改 CAEPackage.status="PROMOTED"
    blocked_forged_init = False
    try:
        proto.CAEPackage("PKG_FORGED", "REP_CAE_001", "UEO_SSC_001", "p", 1.0, "u", "CFG_1", snap, "v1", "m1", "b1", True, True, status="PROMOTED")
    except ValueError:
        blocked_forged_init = True
    assert blocked_forged_init, "Forged PROMOTED CAEPackage init was not blocked"

    pkg_ws = proto.CAEPackage("PKG_WS", "REP_CAE_001", "UEO_SSC_001", "p", 1.0, "u", "CFG_1", snap, "   ", "m1", "b1", True, True)
    blocked_status_mutate = False
    try:
        pkg_ws.status = "PROMOTED"  # type: ignore[misc]
    except AttributeError:
        blocked_status_mutate = True
    assert blocked_status_mutate, "External mutation of CAEPackage.status was not blocked"

    # D-M6: 纯空白 solver_ver="   " 被 E_evidence_closure 拒绝
    res_ws = cp.promote_cae_output(pkg_ws, "CFG_1", 10, "ACTOR_HumanChiefEngineer", True, "ASN_WS", 0, 20, 5)
    assert (not res_ws["promoted"]) and ("E_evidence_closure" in res_ws["failed_gates"]), res_ws

    # D-M8: 传入 signer_id="ACTOR_CAE_SOLVER_BOT" 且伪造 signer_is_human=True 必须被拒绝
    pkg_bot = proto.CAEPackage("PKG_BOT", "REP_CAE_001", "UEO_SSC_001", "p", 1.0, "u", "CFG_1", snap, "v1", "m1", "b1", True, True)
    res_bot = cp.promote_cae_output(pkg_bot, "CFG_1", 10, "ACTOR_CAE_SOLVER_BOT", True, "ASN_BOT", 0, 20, 5)
    assert (not res_bot["promoted"]) and ("A_human_authority" in res_bot["failed_gates"]), res_bot

    # D-L2: recorded_at > t_to 被 T_bitemporal 拒绝
    pkg_late = proto.CAEPackage("PKG_LATE", "REP_CAE_001", "UEO_SSC_001", "p", 1.0, "u", "CFG_1", snap, "v1", "m1", "b1", True, True)
    res_late = cp.promote_cae_output(pkg_late, "CFG_1", 10, "ACTOR_HumanChiefEngineer", True, "ASN_LATE", 0, 20, 25)
    assert (not res_late["promoted"]) and ("T_bitemporal" in res_late["failed_gates"]), res_late

    # D-M10: 输出附带 ax08_gate_mapping
    assert "ax08_gate_mapping" in res_ws and "I_identity" in res_ws["ax08_gate_mapping"]

    return {
        "blocked_direct_calc": blocked_direct_calc,
        "blocked_forged_init": blocked_forged_init,
        "blocked_status_mutate": blocked_status_mutate,
        "whitespace_failed_gates": res_ws["failed_gates"],
        "bot_spoof_failed_gates": res_bot["failed_gates"],
        "late_record_failed_gates": res_late["failed_gates"],
    }


def test_dh5_dm5_dm9_overlap_snapshot_history_and_bitemporal() -> Dict[str, Any]:
    """D-H5 (C-05), D-M5 (B-02), D-M9 (C-08): 重叠 ACTIVE 冲突吸收、追加式快照历史、双时态前瞻边界。"""
    cp = make_base_cp()

    # D-H5: 两条重叠 ACTIVE Design 断言 [0,30) 与 [10,40) -> 第二条被阻断并记入 block_set
    cp.add_assertion(
        proto.QualifiedAssertion(
            aid="ASN_D1", ueo_id="UEO_SSC_001", prop="rated_flow", value=500, unit="m3/h",
            value_role="Design", context="BL", cfg="CFG_1", t_from=0, t_to=30, recorded_at=5,
            provenance={}, authority_holder="ACTOR_HumanChiefEngineer", is_human_authority=True,
        )
    )
    overlap_blocked = False
    try:
        cp.add_assertion(
            proto.QualifiedAssertion(
                aid="ASN_D2_OVERLAP", ueo_id="UEO_SSC_001", prop="rated_flow", value=501, unit="m3/h",
                value_role="Design", context="BL", cfg="CFG_1", t_from=10, t_to=40, recorded_at=6,
                provenance={}, authority_holder="ACTOR_HumanChiefEngineer", is_human_authority=True,
            )
        )
    except ValueError:
        overlap_blocked = True
    assert overlap_blocked and len(cp.block_set) == 1, (overlap_blocked, cp.block_set)
    assert "ASN_D2_OVERLAP" not in cp.assertions

    # D-M5: freeze_cfg_snapshot 追加式历史，保留旧指纹并标记 SUPERSEDED
    h1 = cp.freeze_cfg_snapshot("CFG_1", {"rated_flow": 500})
    h2 = cp.freeze_cfg_snapshot("CFG_1", {"rated_flow": 510})
    hist = cp.get_cfg_snapshot_history("CFG_1")
    assert len(hist) == 2 and hist[0]["snapshot_hash"] == h1 and hist[0]["status"] == "SUPERSEDED", hist
    assert hist[1]["snapshot_hash"] == h2 and hist[1]["status"] == "ACTIVE", hist

    # D-M9: recorded_at=5 写入 [100, 200)，默认历史回放 (t_as_of=10, t_valid=150) 禁止前瞻；显式 allow_prospective=True 可见
    cp.add_assertion(
        proto.QualifiedAssertion(
            aid="ASN_FUTURE", ueo_id="UEO_SSC_001", prop="future_flow", value=520, unit="m3/h",
            value_role="Design", context="Plan", cfg="CFG_1", t_from=100, t_to=200, recorded_at=5,
            provenance={}, authority_holder="ACTOR_HumanChiefEngineer", is_human_authority=True,
        )
    )
    replay_default = cp.query_historical_replay("UEO_SSC_001", "future_flow", "CFG_1", t_valid=150, t_as_of=10)
    replay_prospective = cp.query_historical_replay("UEO_SSC_001", "future_flow", "CFG_1", t_valid=150, t_as_of=10, allow_prospective=True)
    assert len(replay_default) == 0 and len(replay_prospective) == 1, (replay_default, replay_prospective)

    return {
        "overlap_blocked": overlap_blocked,
        "block_set_count": len(cp.block_set),
        "snapshot_history_len": len(hist),
        "old_snapshot_status": hist[0]["status"],
        "default_prospective_hits": len(replay_default),
        "explicit_prospective_hits": len(replay_prospective),
    }


def test_z3_r2_alignment_and_ablations() -> Dict[str, Any]:
    """D-M11, D-M12, D-M13, D-M14, D-M15: Z3 5.5.0 对齐、消融与故障注入诚实性校验（兼容 R3 新增 V-09）。"""
    ok_normal, rep_normal = z3check.run_z3_checks(fault_inject=False, include_ablation=True)
    assert ok_normal, rep_normal
    assert rep_normal["violations_passed"] == rep_normal["violations_total"] and rep_normal["violations_total"] >= 8
    v_normal_map = {v["id"]: v for v in rep_normal["violation_checks"]}
    for vid in [f"V-0{i}" for i in range(1, 9)]:
        assert v_normal_map[vid]["actual"] == "unsat", v_normal_map[vid]
    assert rep_normal["ablation_passed"] == 7 and rep_normal["ablation_total"] == 7

    # D-M13: V-01 包含 2D∧CAE
    v01_desc = v_normal_map["V-01"]["description"]
    assert "2D∧CAE" in v01_desc, v01_desc

    # D-M15: --fault-inject 精确打穿 V-04 (sat)，而 V-03 仍为 unsat (AX-07 + AX-12 纵深保护)
    ok_fault, rep_fault = z3check.run_z3_checks(fault_inject=True, include_ablation=False)
    assert not ok_fault, "Fault inject should fail overall_ok"
    v_map = {v["id"]: v for v in rep_fault["violation_checks"]}
    assert v_map["V-04"]["actual"] == "sat", v_map["V-04"]
    assert v_map["V-03"]["actual"] == "unsat", v_map["V-03"]

    # D-M11 & D-M14: 消融表确认 EXT-07 (GranMap) 与 EXT-02 (Cross-Object Replay) 均有独立贡献
    ab_map = {a["dropped_axiom"]: a for a in rep_normal["ablation_checks"]}
    assert ab_map["EXT-07"]["independent_contribution_confirmed"], ab_map["EXT-07"]
    assert ab_map["EXT-02"]["independent_contribution_confirmed"], ab_map["EXT-02"]

    return {
        "z3_version": rep_normal["z3_version"],
        "violations_passed": f"{rep_normal['violations_passed']}/{rep_normal['violations_total']}",
        "ablation_passed": f"{rep_normal['ablation_passed']}/{rep_normal['ablation_total']}",
        "fault_inject_v04": v_map["V-04"]["actual"],
        "fault_inject_v03": v_map["V-03"]["actual"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT-DATA-BASE-2D3D-CAE-R3 中 R2 定点整改回归测试")
    parser.add_argument("--json", dest="json_out", help="输出结构化 JSON 结果文件路径")
    parser.add_argument("--prototype-only", action="store_true", help="仅运行原型侧回归（跳过 Z3 项）")
    args = parser.parse_args()

    tests: List[tuple[str, str, Callable[[], Dict[str, Any]]]] = [
        ("T-R2-01", "D-H1(A-05) & D-M2(A-08) invariant_params 强制并入防缩小/空参数绕过", test_dh1_and_dm2_invariant_params_cannot_be_bypassed),
        ("T-R2-02", "D-M3(A-09) & D-L1(A-12) 空/不存在 UEO 与空表示集 fail-closed", test_dm3_and_dl1_fail_closed_empty_or_unknown_ueo),
        ("T-R2-03", "D-H2(A-06) & D-M1(A-02) & D-L3(A-11) GranMap 结构校验与显式 1:1 映射", test_dh2_dm1_dl3_gran_map_validation_and_explicit_1to1),
        ("T-R2-04", "D-H3(B-05) CAE 跨对象证据重放阻断", test_dh3_cross_object_cae_replay_blocked),
        ("T-R2-05", "D-H4(B-06) & D-M6/7/8/10 & D-L2 Calculated 独占通道、空白串、状态机与注册人类签核", test_dh4_dm6_dm7_dm8_dl2_promotion_hardening),
        ("T-R2-06", "D-H5(C-05) & D-M5(B-02) & D-M9(C-08) 重叠断言冲突吸收、追加式快照与双时态前瞻边界", test_dh5_dm5_dm9_overlap_snapshot_history_and_bitemporal),
    ]
    if not args.prototype_only:
        if not HAS_Z3:
            print("[R2-REGRESSION] ERROR: z3 not installed in current interpreter. Run with .venv_z3/bin/python or --prototype-only.", file=sys.stderr)
            return 2
        tests.append(("T-R2-07", "D-M11..D-M15 Z3 5.5.0 对齐、GranMap(EXT-07)、跨对象(EXT-02)消融与故障注入", test_z3_r2_alignment_and_ablations))

    results: List[Dict[str, Any]] = []
    all_passed = True
    for tid, title, fn in tests:
        try:
            detail = fn()
            results.append({"id": tid, "title": title, "passed": True, "detail": detail})
            print(f"  - {tid}: [PASS] {title}")
        except Exception as exc:
            all_passed = False
            results.append({"id": tid, "title": title, "passed": False, "error": repr(exc)})
            print(f"  - {tid}: [FAIL] {title} -> {exc!r}", file=sys.stderr)

    summary = {
        "document_id": "UEOT-DATA-BASE-2D3D-CAE-R2-REGRESSION-ON-R3-20261216",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "redlines": proto.REDLINES,
        "total_tests": len(results),
        "passed_tests": sum(1 for r in results if r["passed"]),
        "overall_status": "R2_REGRESSION_ALL_PASSED_PENDING_SUNNY_R3_RETEST" if all_passed else "FAILED",
        "tests": results,
    }
    if args.json_out:
        out_path = Path(args.json_out)
        out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[R2-REGRESSION] JSON written to: {out_path}")

    print(f"[R2-REGRESSION] Overall: {summary['overall_status']} ({summary['passed_tests']}/{summary['total_tests']})")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
