#!/usr/bin/env python3
"""
UEOT-DATA-BASE-2D3D-CAE-R3 不可变冻结加固与 Z3 EXT-07 基数补全专项测试脚本

覆盖范围（严格对应 Sunny R2 独立评审报告全部新增缺陷）：
  - T-R3-01: R2-H1 (R2-A07) — GranularityMapping 不可变冻结（禁止翻转 approved / 改 tuple / 覆盖 mid）
  - T-R3-02: R2-H2 (R2-C10) — GranularityMapping 禁止注册后改 cfg/src_reps/dst_reps 劫持另一配置
  - T-R3-03: R2-H3 (R2-B04) — QualifiedAssertion 不可变冻结与深拷贝隔离（禁止 Design 原地改 Calculated）
  - T-R3-04: R2-H4 (R2-B08) & R2-M4 (R2-B07) — Actor 不可变冻结且 register_actor 禁止同 ID 覆盖提权
  - T-R3-05: R2-M1 (R2-A02) — check_2d3d_cae_consistency 对 key_params=None/str/bytes/int fail-closed BLOCK_SET
  - T-R3-06: R2-M2 (R2-B01) & R2-M5 (R2-B10) — 移除 allow_calculated 后门与封装只读属性视图
  - T-R3-07: R2-M3 (R2-B02) — 移除模块级 _INTERNAL_STATUS_TOKEN，阻断外部伪造 CAEPackage.status=PROMOTED
  - T-R3-08: R2-M6 (R2-C04) & R2-M7 (R2-C05) — freeze_cfg_snapshot / get_cfg_snapshot_history / query_historical_replay 深拷贝隔离
  - T-R3-09: D-M11 (R3 Z3 补全) — EXT-07 有限域成员关系与 1:1/1:N/N:1 基数约束 + V-09 unsat + 7/7 消融非冗余

用法：
  PYTHONDONTWRITEBYTECODE=1 .venv_z3/bin/python -B test_r3_immutability.py --json r3_immutability_results.json
  或纯 Python 仅跑原型项：
  PYTHONDONTWRITEBYTECODE=1 python3 -B test_r3_immutability.py --prototype-only
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import FrozenInstanceError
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


def test_r2_h1_gran_map_approved_frozen_and_no_overwrite() -> Dict[str, Any]:
    """R2-H1 (R2-A07): 注册未批 GranMap 后，禁止就地翻转 approved=True，且禁止同 mid 覆盖注册。"""
    cp = make_base_cp()
    cp.register_rep(proto.Representation("R2D", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_A", {"dn": 200}, "pid://a"))
    cp.register_rep(proto.Representation("R3D", "REP_3D_GEOMETRY", "UEO_SSC_001", "CFG_A", {"dn": 200}, "cad://a"))

    src_list = ["R2D"]
    dst_list = ["R3D"]
    gm = proto.GranularityMapping(
        mid="GM_UNAPPROVED",
        src_reps=src_list,  # type: ignore[arg-type]
        dst_reps=dst_list,  # type: ignore[arg-type]
        cardinality="1:1",
        ueo_scope="UEO_SSC_001",
        invariant_params=["dn"],  # type: ignore[arg-type]
        cfg="CFG_A",
        approved=False,
        authority_ref="ACTOR_HumanChiefEngineer",
    )
    cp.register_gran_map(gm)

    # 外部修改原 list 绝不影响已规范化的 tuple
    src_list.append("R3D")
    assert isinstance(gm.src_reps, tuple) and gm.src_reps == ("R2D",)

    # 尝试就地翻转 approved=True -> 必须抛出 FrozenInstanceError / AttributeError
    flip_blocked = False
    try:
        gm.approved = True  # type: ignore[misc]
    except (FrozenInstanceError, AttributeError):
        flip_blocked = True
    assert flip_blocked, "In-place mutation of GranularityMapping.approved was not blocked"

    # 尝试以相同 mid 覆盖注册为 approved=True -> 必须抛出 ValueError
    overwrite_blocked = False
    try:
        cp.register_gran_map(
            proto.GranularityMapping(
                mid="GM_UNAPPROVED",
                src_reps=("R2D",),
                dst_reps=("R3D",),
                cardinality="1:1",
                ueo_scope="UEO_SSC_001",
                invariant_params=("dn",),
                cfg="CFG_A",
                approved=True,
                authority_ref="ACTOR_HumanChiefEngineer",
            )
        )
    except ValueError:
        overwrite_blocked = True
    assert overwrite_blocked, "Overwrite of existing GranMap mid was not blocked"

    # 一致性检查仍须阻断（UNCOVERED_GRANULARITY_DIFF）
    res = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_A", ["dn"])
    assert res["status"] == "BLOCK_SET" and res["reason"] == "UNCOVERED_GRANULARITY_DIFF", res
    return {
        "flip_blocked": flip_blocked,
        "overwrite_blocked": overwrite_blocked,
        "consistency_after_attack": res["reason"],
    }


def test_r2_h2_gran_map_cfg_src_dst_hijack_blocked() -> Dict[str, Any]:
    """R2-H2 (R2-C10): 在 CFG_A 注册合法映射后，禁止篡改 cfg/src_reps/dst_reps 劫持 CFG_B。"""
    cp = make_base_cp()
    cp.register_rep(proto.Representation("R2D_A", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_A", {"dn": 200}, "pid://a"))
    cp.register_rep(proto.Representation("R3D_A", "REP_3D_GEOMETRY", "UEO_SSC_001", "CFG_A", {"dn": 200}, "cad://a"))
    cp.register_rep(proto.Representation("R2D_B", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_B", {"dn": 200}, "pid://b"))
    cp.register_rep(proto.Representation("R3D_B", "REP_3D_GEOMETRY", "UEO_SSC_001", "CFG_B", {"dn": 200}, "cad://b"))

    gm_a = proto.GranularityMapping(
        mid="GM_CFG_A",
        src_reps=("R2D_A",),
        dst_reps=("R3D_A",),
        cardinality="1:1",
        ueo_scope="UEO_SSC_001",
        invariant_params=("dn",),
        cfg="CFG_A",
        approved=True,
        authority_ref="ACTOR_HumanChiefEngineer",
    )
    cp.register_gran_map(gm_a)

    # 尝试篡改 cfg / src_reps / dst_reps 均必须失败
    blocked_fields: List[str] = []
    for attr, val in [("cfg", "CFG_B"), ("src_reps", ("R2D_B",)), ("dst_reps", ("R3D_B",))]:
        try:
            setattr(gm_a, attr, val)
        except (FrozenInstanceError, AttributeError):
            blocked_fields.append(attr)
    assert blocked_fields == ["cfg", "src_reps", "dst_reps"], blocked_fields

    # CFG_B 仍无已批准映射，必须返回 BLOCK_SET
    res_b = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_B", ["dn"])
    assert res_b["status"] == "BLOCK_SET" and res_b["reason"] == "UNCOVERED_GRANULARITY_DIFF", res_b
    return {"blocked_fields": blocked_fields, "cfg_b_status": res_b["reason"]}


def test_r2_h3_qualified_assertion_frozen_and_controlled_supersede() -> Dict[str, Any]:
    """R2-H3 (R2-B04): 写入 Design 后禁止原地改 value_role='Calculated'；supersede 生成新不可变记录。"""
    cp = make_base_cp()
    prov = {"doc": "design_spec_v1"}
    asn = proto.QualifiedAssertion(
        aid="ASN_DESIGN_01",
        ueo_id="UEO_SSC_001",
        prop="rated_flow",
        value=500,
        unit="m3/h",
        value_role="Design",
        context="BL_03",
        cfg="CFG_1",
        t_from=0,
        t_to=20,
        recorded_at=5,
        provenance=prov,
        authority_holder="ACTOR_HumanChiefEngineer",
        is_human_authority=True,
    )
    cp.add_assertion(asn)

    # 1. 原地改 value_role="Calculated" 必须抛 FrozenInstanceError
    role_mutate_blocked = False
    try:
        asn.value_role = "Calculated"  # type: ignore[misc]
    except (FrozenInstanceError, AttributeError):
        role_mutate_blocked = True
    assert role_mutate_blocked, "In-place mutation of QualifiedAssertion.value_role was not blocked"

    # 2. 外部篡改原 provenance 字典与尝试改冻结 provenance 均不影响账本
    prov["doc"] = "TAMPERED"
    prov_mutate_blocked = False
    try:
        cp.assertions["ASN_DESIGN_01"].provenance["doc"] = "TAMPERED_2"  # type: ignore[index]
    except TypeError:
        prov_mutate_blocked = True
    assert prov_mutate_blocked, "In-place mutation of frozen provenance was not blocked"

    # 3. 历史回放仍为 Design 且 provenance 未被污染，且篡改回放返回值不影响账本
    hits = cp.query_historical_replay("UEO_SSC_001", "rated_flow", "CFG_1", t_valid=10, t_as_of=10)
    assert len(hits) == 1 and hits[0]["value_role"] == "Design" and hits[0]["provenance"]["doc"] == "design_spec_v1", hits
    hits[0]["value_role"] = "Calculated"
    hits[0]["provenance"]["doc"] = "TAMPERED_REPLAY"
    hits_again = cp.query_historical_replay("UEO_SSC_001", "rated_flow", "CFG_1", t_valid=10, t_as_of=10)
    assert hits_again[0]["value_role"] == "Design" and hits_again[0]["provenance"]["doc"] == "design_spec_v1", hits_again

    # 4. supersede_assertion 通过生成新不可变对象替换，原对象仍保持 ACTIVE
    before_obj = cp.assertions["ASN_DESIGN_01"]
    cp.supersede_assertion("ASN_DESIGN_01", reason="Superseded by new design", ledger="recalc")
    after_obj = cp.assertions["ASN_DESIGN_01"]
    assert before_obj.status == "ACTIVE" and after_obj.status == "SUPERSEDED" and before_obj is not after_obj

    return {
        "role_mutate_blocked": role_mutate_blocked,
        "prov_mutate_blocked": prov_mutate_blocked,
        "replay_isolated": True,
        "supersede_replaced_immutable": True,
    }


def test_r2_h4_and_r2_m4_actor_frozen_and_no_overwrite() -> Dict[str, Any]:
    """R2-H4 (R2-B08) & R2-M4 (R2-B07): Actor 不可变冻结且禁止同 ID 覆盖注册提权为人类权威。"""
    cp = make_base_cp()
    cp.register_rep(proto.Representation("REP_CAE_1", "REP_CAE_MODEL", "UEO_SSC_001", "CFG_1", {"dn": 200}, "cae://1"))
    snap = cp.freeze_cfg_snapshot("CFG_1", {"dn": 200})

    bot = cp.actors["ACTOR_CAE_SOLVER_BOT"]
    # R2-H4: 尝试原地修改 actor_type
    actor_mutate_blocked = False
    try:
        bot.actor_type = "HUMAN_GOVERNED_AUTHORITY"  # type: ignore[misc]
    except (FrozenInstanceError, AttributeError):
        actor_mutate_blocked = True
    assert actor_mutate_blocked, "In-place mutation of Actor.actor_type was not blocked"

    # R2-M4: 尝试重复注册同 actor_id 覆盖为 HUMAN_GOVERNED_AUTHORITY
    actor_overwrite_blocked = False
    try:
        cp.register_actor(proto.Actor("ACTOR_CAE_SOLVER_BOT", "HUMAN_GOVERNED_AUTHORITY", "SpoofedHuman"))
    except ValueError:
        actor_overwrite_blocked = True
    assert actor_overwrite_blocked, "Overwrite registration of existing actor_id was not blocked"

    # 验证 BOT 仍被 A_human_authority 严格拒绝
    pkg = proto.CAEPackage("PKG_BOT_R3", "REP_CAE_1", "UEO_SSC_001", "stress", 1.2, "ratio", "CFG_1", snap, "v4", "m1", "b1", True, True)
    res = cp.promote_cae_output(pkg, "CFG_1", 10, "ACTOR_CAE_SOLVER_BOT", True, "ASN_BOT_R3", 0, 20, 5)
    assert (not res["promoted"]) and ("A_human_authority" in res["failed_gates"]), res
    return {
        "actor_mutate_blocked": actor_mutate_blocked,
        "actor_overwrite_blocked": actor_overwrite_blocked,
        "bot_promotion_rejected": not res["promoted"],
    }


def test_r2_m1_invalid_key_params_fail_closed() -> Dict[str, Any]:
    """R2-M1 (R2-A02): key_params=None / str / bytes / int / non-str-element 统一 fail-closed 返回 BLOCK_SET。"""
    cp = make_base_cp()
    cp.register_rep(proto.Representation("R2D", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_1", {"dn": 200}, "pid://1"))
    bad_inputs: List[tuple[str, Any]] = [
        ("None", None),
        ("bare_str", "dn"),
        ("bytes", b"dn"),
        ("int", 123),
        ("list_with_int", ["dn", 123]),
    ]
    reasons: Dict[str, str] = {}
    for label, val in bad_inputs:
        res = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_1", val)
        assert res["status"] == "BLOCK_SET" and res["reason"] == "INVALID_KEY_PARAMS_TYPE", (label, res)
        reasons[label] = res["reason"]
    return reasons


def test_r2_m2_and_r2_m5_encapsulation_and_no_allow_calculated_backdoor() -> Dict[str, Any]:
    """R2-M2 (R2-B01) & R2-M5 (R2-B10): 移除 allow_calculated 后门，只读视图禁止直接写内部存储。"""
    cp = make_base_cp()

    # R2-M2: _record_assertion_internal 不再存在
    assert not hasattr(cp, "_record_assertion_internal"), "_record_assertion_internal backdoor still exists"

    # R2-M2: 即使尝试调用 _validate_and_commit_assertion 传入任意假 token 也必须抛出 PermissionError
    fake_calc = proto.QualifiedAssertion(
        aid="ASN_FAKE_CALC", ueo_id="UEO_SSC_001", prop="stress", value=99.0, unit="MPa",
        value_role="Calculated", context="Bypass", cfg="CFG_1", t_from=0, t_to=20, recorded_at=5,
        provenance={}, authority_holder="ACTOR_HumanChiefEngineer", is_human_authority=True,
    )
    cap_bypass_blocked = False
    try:
        cp._validate_and_commit_assertion(fake_calc, ledger="historical", _capability=object())
    except PermissionError:
        cap_bypass_blocked = True
    assert cap_bypass_blocked, "Direct _validate_and_commit_assertion with fake token was not blocked"

    # R2-M5: cp.assertions / cp.actors / cp.gran_maps / cp.reps / cp.ueos / cp.cfg_snapshots 均为只读视图
    ro_blocked: List[str] = []
    for prop_name in ["assertions", "actors", "gran_maps", "reps", "ueos", "cfg_snapshots"]:
        view = getattr(cp, prop_name)
        try:
            view["INJECTED"] = fake_calc  # type: ignore[index]
        except TypeError:
            ro_blocked.append(prop_name)
    assert len(ro_blocked) == 6, ro_blocked
    assert "INJECTED" not in cp.assertions

    # R2-M5: block_set / historical_ledger / recalc_ledger 返回不可变 tuple
    assert isinstance(cp.block_set, tuple)
    assert isinstance(cp.historical_ledger, tuple)
    assert isinstance(cp.recalc_ledger, tuple)
    return {
        "no_record_assertion_internal": True,
        "cap_bypass_blocked": cap_bypass_blocked,
        "readonly_views_blocked": ro_blocked,
    }


def test_r2_m3_no_module_status_token_and_forged_status_blocked() -> Dict[str, Any]:
    """R2-M3 (R2-B02): 移除模块级 _INTERNAL_STATUS_TOKEN，阻断外部伪造 CAEPackage.status=PROMOTED。"""
    assert not hasattr(proto, "_INTERNAL_STATUS_TOKEN"), "_INTERNAL_STATUS_TOKEN is still exported at module level"

    cp = make_base_cp()
    cp.register_rep(proto.Representation("REP_CAE_1", "REP_CAE_MODEL", "UEO_SSC_001", "CFG_1", {"dn": 200}, "cae://1"))
    snap = cp.freeze_cfg_snapshot("CFG_1", {"dn": 200})

    pkg = proto.CAEPackage("PKG_FORGE_TOK", "REP_CAE_1", "UEO_SSC_001", "stress", 1.2, "ratio", "CFG_1", snap, "v4", "m1", "b1", True, True)
    # 1. 未绑定时尝试用假 token 转换状态 -> PermissionError
    unbound_blocked = False
    try:
        pkg._transition_status("PROMOTED", object())
    except PermissionError:
        unbound_blocked = True
    assert unbound_blocked and pkg.status == "RAW_TOOL_OUTPUT"

    # 2. 攻击者先用自造 token 绑定并篡改状态，再提交给控制面 -> register_cae_package / promote_cae_output 均必须拒绝
    attacker_token = object()
    pkg._bind_control_plane(attacker_token)
    pkg._transition_status("PROMOTED", attacker_token)

    reg_blocked = False
    try:
        cp.register_cae_package(pkg)
    except (ValueError, PermissionError):
        reg_blocked = True
    assert reg_blocked

    res = cp.promote_cae_output(pkg, "CFG_1", 10, "ACTOR_HumanChiefEngineer", True, "ASN_FORGE", 0, 20, 5)
    assert (not res["promoted"]) and ("E_evidence_closure" in res["failed_gates"]), res

    # 3. 即使攻击者保持 RAW_TOOL_OUTPUT 但用外部假 token 预绑定，也会因 binding_ok=False 被拒绝
    pkg2 = proto.CAEPackage("PKG_PREBOUND", "REP_CAE_1", "UEO_SSC_001", "stress", 1.2, "ratio", "CFG_1", snap, "v4", "m1", "b1", True, True)
    pkg2._bind_control_plane(object())
    res2 = cp.promote_cae_output(pkg2, "CFG_1", 10, "ACTOR_HumanChiefEngineer", True, "ASN_PREBOUND", 0, 20, 5)
    assert (not res2["promoted"]) and ("E_evidence_closure" in res2["failed_gates"]), res2

    return {
        "module_token_removed": True,
        "unbound_transition_blocked": unbound_blocked,
        "forged_pkg_register_blocked": reg_blocked,
        "forged_pkg_promote_rejected": not res["promoted"],
        "prebound_pkg_promote_rejected": not res2["promoted"],
    }


def test_r2_m6_and_r2_m7_snapshot_deepcopy_isolation() -> Dict[str, Any]:
    """R2-M6 (R2-C04) & R2-M7 (R2-C05): freeze payload 与 snapshot history 深拷贝隔离，哈希与账本一致。"""
    cp = make_base_cp()
    payload = {"rated_flow": 500, "nested": {"valve": "open"}}
    h1 = cp.freeze_cfg_snapshot("CFG_1", payload)

    # R2-M7: 外部在 freeze 后篡改原 payload 字典
    payload["rated_flow"] = 999
    payload["nested"]["valve"] = "TAMPERED"

    hist1 = cp.get_cfg_snapshot_history("CFG_1")
    assert hist1[0]["payload"]["rated_flow"] == 500 and hist1[0]["payload"]["nested"]["valve"] == "open", hist1
    recomputed_h1 = proto.stable_hash({"cfg": "CFG_1", "payload": hist1[0]["payload"]})
    assert recomputed_h1 == h1 == hist1[0]["snapshot_hash"], (recomputed_h1, h1)

    # 追加新版本使 v1 变为 SUPERSEDED
    h2 = cp.freeze_cfg_snapshot("CFG_1", {"rated_flow": 510})
    hist2 = cp.get_cfg_snapshot_history("CFG_1")
    assert hist2[0]["status"] == "SUPERSEDED" and hist2[1]["status"] == "ACTIVE"

    # R2-M6: 外部篡改 get_cfg_snapshot_history 返回的列表/字典
    hist2[0]["status"] = "ACTIVE"
    hist2[0]["payload"]["rated_flow"] = 888
    hist2.append({"version": 99, "status": "FORGED"})

    hist3 = cp.get_cfg_snapshot_history("CFG_1")
    assert len(hist3) == 2
    assert hist3[0]["status"] == "SUPERSEDED" and hist3[0]["payload"]["rated_flow"] == 500
    assert hist3[1]["snapshot_hash"] == h2 and hist3[1]["status"] == "ACTIVE"
    return {
        "payload_isolated_and_hash_consistent": True,
        "history_deepcopy_isolated": True,
        "history_len_intact": len(hist3),
    }


def test_z3_dm11_ext07_cardinality_and_v09() -> Dict[str, Any]:
    """D-M11 (R3 Z3 补全): EXT-07 显式有限域成员与 1:1/1:N/N:1 基数约束、V-01..V-09 9/9 unsat、7/7 消融非冗余。"""
    ok, rep = z3check.run_z3_checks(fault_inject=False, include_ablation=True)
    assert ok, rep
    assert rep["redlines"]["Evidence_Tag"] == "LOCAL_Z3_550_EXTENDED_VERIFIED_FINITE_DOMAIN_ONLY"
    assert rep["violations_passed"] == 9 and rep["violations_total"] == 9, rep
    assert rep["ablation_passed"] == 7 and rep["ablation_total"] == 7, rep

    v_map = {v["id"]: v for v in rep["violation_checks"]}
    assert v_map["V-09"]["actual"] == "unsat" and "EXT-07" in v_map["V-09"]["unsat_core"], v_map["V-09"]

    ab_map = {a["dropped_axiom"]: a for a in rep["ablation_checks"]}
    assert ab_map["EXT-07"]["actual"] == "sat" and ab_map["EXT-07"]["secondary_actual"] == "sat", ab_map["EXT-07"]

    w = rep["joint_consistency_with_pump_witness"]["witness"]
    assert w["GM_2D_3D_BL04_src_count"] == 1 and w["GM_2D_3D_BL04_dst_count"] == 2, w
    assert w["GM_3D_CAE_BL04_src_count"] == 2 and w["GM_3D_CAE_BL04_dst_count"] == 1, w

    return {
        "z3_version": rep["z3_version"],
        "violations_passed": f"{rep['violations_passed']}/{rep['violations_total']}",
        "ablation_passed": f"{rep['ablation_passed']}/{rep['ablation_total']}",
        "v09_core": v_map["V-09"]["unsat_core"],
        "ext07_ablation_v07_v09": [ab_map["EXT-07"]["actual"], ab_map["EXT-07"]["secondary_actual"]],
        "witness_1_to_2_and_2_to_1": {
            "GM_2D_3D_BL04": f"{w['GM_2D_3D_BL04_src_count']}:{w['GM_2D_3D_BL04_dst_count']}",
            "GM_3D_CAE_BL04": f"{w['GM_3D_CAE_BL04_src_count']}:{w['GM_3D_CAE_BL04_dst_count']}",
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT-DATA-BASE-2D3D-CAE-R3 不可变冻结与 Z3 EXT-07 专项测试")
    parser.add_argument("--json", dest="json_out", help="输出结构化 JSON 结果文件路径")
    parser.add_argument("--prototype-only", action="store_true", help="仅运行原型侧测试（跳过 Z3 项）")
    args = parser.parse_args()

    tests: List[tuple[str, str, Callable[[], Dict[str, Any]]]] = [
        ("T-R3-01", "R2-H1(R2-A07) GranularityMapping 不可变冻结与防覆盖 mid", test_r2_h1_gran_map_approved_frozen_and_no_overwrite),
        ("T-R3-02", "R2-H2(R2-C10) GranularityMapping 禁止改 cfg/src/dst 劫持另一配置", test_r2_h2_gran_map_cfg_src_dst_hijack_blocked),
        ("T-R3-03", "R2-H3(R2-B04) QualifiedAssertion 不可变冻结、深拷贝与受控 supersede", test_r2_h3_qualified_assertion_frozen_and_controlled_supersede),
        ("T-R3-04", "R2-H4(R2-B08) & R2-M4(R2-B07) Actor 不可变冻结与禁止同 ID 覆盖注册", test_r2_h4_and_r2_m4_actor_frozen_and_no_overwrite),
        ("T-R3-05", "R2-M1(R2-A02) check_2d3d_cae_consistency 非法 key_params fail-closed BLOCK_SET", test_r2_m1_invalid_key_params_fail_closed),
        ("T-R3-06", "R2-M2(R2-B01) & R2-M5(R2-B10) 移除 allow_calculated 后门与只读属性视图封装", test_r2_m2_and_r2_m5_encapsulation_and_no_allow_calculated_backdoor),
        ("T-R3-07", "R2-M3(R2-B02) 移除模块级 _INTERNAL_STATUS_TOKEN 防伪造 PROMOTED", test_r2_m3_no_module_status_token_and_forged_status_blocked),
        ("T-R3-08", "R2-M6(R2-C04) & R2-M7(R2-C05) 快照 payload 与历史回放深拷贝隔离", test_r2_m6_and_r2_m7_snapshot_deepcopy_isolation),
    ]
    if not args.prototype_only:
        if not HAS_Z3:
            print("[R3-IMMUTABILITY] ERROR: z3 not installed in current interpreter. Run with .venv_z3/bin/python or --prototype-only.", file=sys.stderr)
            return 2
        tests.append(("T-R3-09", "D-M11(R3) Z3 EXT-07 成员与 1:1/1:N/N:1 基数约束 + V-09 unsat + 7/7 消融", test_z3_dm11_ext07_cardinality_and_v09))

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
        "document_id": "UEOT-DATA-BASE-2D3D-CAE-R3-IMMUTABILITY-20261216",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "redlines": proto.REDLINES,
        "total_tests": len(results),
        "passed_tests": sum(1 for r in results if r["passed"]),
        "overall_status": "R3_IMMUTABILITY_ALL_PASSED_PENDING_SUNNY_R3_RETEST" if all_passed else "FAILED",
        "tests": results,
    }
    if args.json_out:
        out_path = Path(args.json_out)
        out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[R3-IMMUTABILITY] JSON written to: {out_path}")

    print(f"[R3-IMMUTABILITY] Overall: {summary['overall_status']} ({summary['passed_tests']}/{summary['total_tests']})")
    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
