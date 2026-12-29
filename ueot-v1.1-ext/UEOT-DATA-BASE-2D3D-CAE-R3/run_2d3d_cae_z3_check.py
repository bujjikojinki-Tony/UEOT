#!/usr/bin/env python3
"""
UEOT-V1.1-EXT 面向“数据底座 + 二三维 + 计算分析一体化”的本地 Z3 5.5.0 形式化扩展一致性与违例校验脚本（R3 补全版）

严格治理与诚实证据边界声明：
  - 本脚本在 UEOT-V1.1 候选正交 12 公理核心（AX-01 ~ AX-12，闭合 DIS-L1-002）基础上，
    加入 7 条面向 2D/3D/CAE 一体化的候选扩展约束（EXT-01 ~ EXT-07），验证：
      (a) 扩展公理集联合一致性 SAT（输出安全注入泵管系参考模型见证，含 1:2 与 2:1 跨粒度映射）
      (b) 9 项实践违例负向查询全部 UNSAT（V-01 ~ V-09）
      (c) 7 条扩展公理逐条消融非冗余性验证（证明每条 EXT 均有独立贡献，且移除 EXT-07 后 V-07 与 V-09 均变为 sat）
      (d) --fault-inject 故障注入自检以非零退出码 1 退出
  - R3 补全摘要（闭合 Sunny R2 报告中 D-M11 的 PARTIAL 缺口，同时完整保留 R2 的 D-M10..D-M15）：
      * D-M11 (R3 完整补全)：将 EXT-07 从一元 gm_src_rep/gm_dst_rep 升级为显式有限域集合成员关系
        gm_has_src(m, r) 与 gm_has_dst(m, r)，显式编码：
          - 非空检查（|src| >= 1, |dst| >= 1）与 src/dst 互不相交；
          - 基数匹配（CARD_1_1 => |src|=1∧|dst|=1；CARD_1_N => |src|=1∧|dst|>=2；CARD_N_1 => |src|>=2∧|dst|=1）；
          - 全部成员为有效表示、锚定于同一 ueo_scope 与 cfg、人类权威签批与跨成员参数失配阻断。
        新增基数违例负向查询 V-09（正常 unsat，核 EXT-07；移除 EXT-07 后 sat），并保留 V-01..V-08 全部 unsat。
  - 严格红线：
      UEOT-V1.0 = READ_ONLY | UEOT-V1.1-EXT = CANDIDATE_EXTENSION_ONLY
      theory_PASS = 0 | Baseline Update = NO_GO | MAJOR_REVISION = YES
      Industrial Validation = NOT_RUN | Global Originality Claim = NOT_CLAIMED
      CL-010a / CL-010b = UNPROVEN
  - 本地有限域 Z3 5.5.0 验证不等于 Lean 4 无界全称证明，也不等于真实核电工业验收。

用法：
  正常模式：PYTHONDONTWRITEBYTECODE=1 .venv_z3/bin/python -B run_2d3d_cae_z3_check.py --json z3_2d3d_cae_results.json
  故障注入：PYTHONDONTWRITEBYTECODE=1 .venv_z3/bin/python -B run_2d3d_cae_z3_check.py --fault-inject   (预期退出码 1)
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import z3

REDLINES = {
    "UEOT-V1.0": "READ_ONLY",
    "Extension_Status": "UEOT-V1.1-EXT_CANDIDATE_ONLY",
    "Revision": "R3_IMMUTABILITY_AND_EXT07_CARDINALITY_PENDING_INDEPENDENT_RETEST",
    "Evidence_Tag": "LOCAL_Z3_550_EXTENDED_VERIFIED_FINITE_DOMAIN_ONLY",
    "theory_PASS": 0,
    "Baseline_Update": "NO_GO",
    "MAJOR_REVISION": "YES",
    "Industrial_Validation": "NOT_RUN",
    "Global_Originality_Claim": "NOT_CLAIMED",
    "CL-010a": "UNPROVEN",
    "CL-010b": "UNPROVEN",
}

ALIGNMENT_NOTES = {
    "D-M10_ax08_vs_prototype_gates": (
        "Z3 AX-08 (g1_applicability..g8_disposition_compat) encodes the abstract 8-way acceptance lattice, "
        "whereas prototype gates (I, M, C, B, T, E, A, P) implement operational promotion checks mapped onto AX-08; "
        "they are layered counterparts, not identical syntactic predicates."
    ),
    "D-M11_ext07_cardinality_and_1n_sets": (
        "R3 upgrades EXT-07 to explicit finite-domain membership predicates gm_has_src(m, r) and gm_has_dst(m, r) "
        "with exact cardinality checks (1:1, 1:N with N>=2, N:1 with N>=2), non-emptiness, src/dst disjointness, "
        "scope anchoring, human approval, and cross-member invariant parameter blocking, verified via V-07 and V-09."
    ),
    "D-M12_ext06_scope": (
        "EXT-06 is a 4-node diamond finite-graph instance witness encoding for DIS-L1-001, "
        "NOT a universal proof over unbounded general directed graphs (deferred to Lean 4)."
    ),
    "D-M14_ext02_non_redundancy": (
        "Original R1 EXT-02 (no self-anchoring) is already entailed as a theorem by AX-03 + EXT-01; "
        "R2/R3 upgrades EXT-02 to cross-object CAE replay prevention (asn_subject == anchor_ueo(pkg_rep_cae)), "
        "verified non-redundant via ablation against V-08."
    ),
    "D-M15_v03_fault_inject_honesty": (
        "V-03 (non-human promotion) is protected in depth by core axioms AX-07 + AX-12 as well as EXT-05. "
        "--fault-inject weakens EXT-05 by removing the input snapshot lock (pkg_snapshot_valid), "
        "which specifically breaks V-04 (turning V-04 sat) while V-03 remains unsat under AX-07 + AX-12."
    ),
}


def build_extended_model(
    fault_inject: bool = False,
    ctx: Optional[z3.Context] = None,
) -> Dict[str, Any]:
    """构造 UEOT-V1.1 正交 12 公理 + 2D/3D/CAE 一体化扩展约束（EXT-01 ~ EXT-07），使用独立 Context 防撞名。"""
    if ctx is None:
        ctx = z3.Context()

    Entity, e_consts = z3.EnumSort(
        "Entity",
        [
            "UEO_SSC_001",
            "UEO_SSC_002",
            "FP_001",
            "TYPE_CentrifugalPump",
            "ROLE_SafetyInjectionPumpRole",
            "FUNC_SafetyInjectionFunction",
            "REP_2D_PID_PUMP",
            "REP_3D_CAD_PUMP",
            "REP_3D_CAD_PUMP_2",
            "REP_CAE_NODE_PUMP",
            "PROJ_PBS_001",
            "ID_Design_001",
            "ACTOR_HumanChiefEngineer",
            "ACTOR_CAE_Solver_Tool",
            "ACTOR_LLM_AI",
            "OUT_CAE_RAW_001",
        ],
        ctx=ctx,
    )
    e = {c.decl().name(): c for c in e_consts}

    Config, cfg_consts = z3.EnumSort("Config", ["CFG_BL_03", "CFG_BL_04"], ctx=ctx)
    cfg_map = {c.decl().name(): c for c in cfg_consts}

    Snapshot, snap_consts = z3.EnumSort("Snapshot", ["SNAP_BL_03", "SNAP_BL_04"], ctx=ctx)
    snap_map = {c.decl().name(): c for c in snap_consts}

    ValueRole, vr_consts = z3.EnumSort(
        "ValueRole", ["VR_REQUIRED", "VR_DESIGN", "VR_CALCULATED", "VR_TESTED"], ctx=ctx
    )
    vr_map = {c.decl().name(): c for c in vr_consts}

    LifecycleStatus, st_consts = z3.EnumSort("LifecycleStatus", ["ST_ACTIVE", "ST_SUPERSEDED"], ctx=ctx)
    st_map = {c.decl().name(): c for c in st_consts}

    Assertion, asn_consts = z3.EnumSort(
        "Assertion", ["ASN_DESIGN_BL04", "ASN_CAE_BL03_HIST", "ASN_CAE_BL04_CALC"], ctx=ctx
    )
    a_map = {c.decl().name(): c for c in asn_consts}

    CAEPackage, pkg_consts = z3.EnumSort("CAEPackage", ["PKG_BL03_STALE", "PKG_BL04_FRESH"], ctx=ctx)
    pkg_map = {c.decl().name(): c for c in pkg_consts}

    DecisionContext, dc_consts = z3.EnumSort(
        "DecisionContext", ["DC_DesignReview_BL03", "DC_DesignReview_BL04"], ctx=ctx
    )
    dc_map = {c.decl().name(): c for c in dc_consts}

    ThreadStep, ts_consts = z3.EnumSort("ThreadStep", ["STEP_BL03", "STEP_BL04"], ctx=ctx)
    ts_map = {c.decl().name(): c for c in ts_consts}

    RelEdge, rel_consts = z3.EnumSort(
        "RelEdge", ["E_2D_3D", "E_3D_CAE_STOPPED", "E_2D_PROC", "E_PROC_CAE"], ctx=ctx
    )
    rel_map = {c.decl().name(): c for c in rel_consts}

    # D-M11 (R3): GranMap & Cardinality finite sorts (1:N & N:1 & 1:1)
    GranMap, gm_consts = z3.EnumSort("GranMap", ["GM_2D_3D_BL04", "GM_3D_CAE_BL04"], ctx=ctx)
    gm_map = {c.decl().name(): c for c in gm_consts}

    Cardinality, card_consts = z3.EnumSort("Cardinality", ["CARD_1_1", "CARD_1_N", "CARD_N_1"], ctx=ctx)
    card_map = {c.decl().name(): c for c in card_consts}

    Bool = z3.BoolSort(ctx=ctx)
    Int = z3.IntSort(ctx=ctx)

    # Core Entity predicates (V1.1)
    is_ueo = z3.Function("is_ueo", Entity, Bool)
    is_identifier = z3.Function("is_identifier", Entity, Bool)
    is_functional_position = z3.Function("is_functional_position", Entity, Bool)
    is_type = z3.Function("is_type", Entity, Bool)
    is_role = z3.Function("is_role", Entity, Bool)
    is_function = z3.Function("is_function", Entity, Bool)
    is_representation = z3.Function("is_representation", Entity, Bool)
    is_projection = z3.Function("is_projection", Entity, Bool)
    is_ai_or_tool = z3.Function("is_ai_or_tool", Entity, Bool)
    is_tool_output = z3.Function("is_tool_output", Entity, Bool)
    is_engineering_assertion = z3.Function("is_engineering_assertion", Entity, Bool)
    is_human_governed_authority = z3.Function("is_human_governed_authority", Entity, Bool)
    has_engineering_authority = z3.Function("has_engineering_authority", Entity, Bool)
    grants_formal_approval = z3.Function("grants_formal_approval", Entity, Bool)

    # Extended 2D/3D/CAE representation subclasses
    is_rep_2d = z3.Function("is_rep_2d", Entity, Bool)
    is_rep_3d = z3.Function("is_rep_3d", Entity, Bool)
    is_rep_cae = z3.Function("is_rep_cae", Entity, Bool)

    anchor_ueo = z3.Function("anchor_ueo", Entity, Entity)
    resolves_to = z3.Function("resolves_to", Entity, Entity)
    ueo_type = z3.Function("ueo_type", Entity, Entity)
    ueo_role = z3.Function("ueo_role", Entity, Entity)
    ueo_function = z3.Function("ueo_function", Entity, Entity)
    has_governed_scheme = z3.Function("has_governed_scheme", Entity, Bool)

    # 2D/3D/CAE parameter consistency & GranMap set-membership symbols (D-M11 R3)
    rep_cfg = z3.Function("rep_cfg", Entity, Config)
    rep_param_flow = z3.Function("rep_param_flow", Entity, Int)
    cross_rep_blocked = z3.Function("cross_rep_blocked", Entity, Config, Bool)

    gm_has_src = z3.Function("gm_has_src", GranMap, Entity, Bool)
    gm_has_dst = z3.Function("gm_has_dst", GranMap, Entity, Bool)
    gm_ueo_scope = z3.Function("gm_ueo_scope", GranMap, Entity)
    gm_cfg = z3.Function("gm_cfg", GranMap, Config)
    gm_card = z3.Function("gm_card", GranMap, Cardinality)
    gm_approved = z3.Function("gm_approved", GranMap, Bool)
    gm_authority = z3.Function("gm_authority", GranMap, Entity)

    def src_count(m: z3.ExprRef) -> z3.ArithRef:
        return z3.Sum([z3.If(gm_has_src(m, ent), 1, 0, ctx=ctx) for ent in e_consts])

    def dst_count(m: z3.ExprRef) -> z3.ArithRef:
        return z3.Sum([z3.If(gm_has_dst(m, ent), 1, 0, ctx=ctx) for ent in e_consts])

    # Assertion qualification (V1.1 orthogonal AX-06 & AX-07)
    asn_subject = z3.Function("asn_subject", Assertion, Entity)
    asn_config = z3.Function("asn_config", Assertion, Config)
    asn_t_from = z3.Function("asn_t_from", Assertion, Int)
    asn_t_to = z3.Function("asn_t_to", Assertion, Int)
    asn_status = z3.Function("asn_status", Assertion, LifecycleStatus)
    asn_value_role = z3.Function("asn_value_role", Assertion, ValueRole)
    has_value_role = z3.Function("has_value_role", Assertion, Bool)
    has_context = z3.Function("has_context", Assertion, Bool)
    has_configuration = z3.Function("has_configuration", Assertion, Bool)
    asn_has_provenance = z3.Function("asn_has_provenance", Assertion, Bool)
    asn_authority_holder = z3.Function("asn_authority_holder", Assertion, Entity)
    asn_deleted = z3.Function("asn_deleted", Assertion, Bool)
    asn_is_false = z3.Function("asn_is_false", Assertion, Bool)
    asn_historically_queryable = z3.Function("asn_historically_queryable", Assertion, Bool)
    applicable_pred = z3.Function("applicable_pred", Assertion, Config, Int, Bool)

    # 8-way Acceptance Gates (AX-08)
    g1 = z3.Function("g_applicability", Assertion, DecisionContext, Bool)
    g2 = z3.Function("g_evidence", Assertion, DecisionContext, Bool)
    g3 = z3.Function("g_authority", Assertion, DecisionContext, Bool)
    g4 = z3.Function("g_assurance", Assertion, DecisionContext, Bool)
    g5 = z3.Function("g_governance", Assertion, DecisionContext, Bool)
    g6 = z3.Function("g_config_consistency", Assertion, DecisionContext, Bool)
    g7 = z3.Function("g_no_blocking_conflict", Assertion, DecisionContext, Bool)
    g8 = z3.Function("g_disposition_compat", Assertion, DecisionContext, Bool)
    acceptable = z3.Function("acceptable", Assertion, DecisionContext, Bool)

    # Digital thread step anchoring (AX-10)
    step_ueo = z3.Function("step_ueo", ThreadStep, Entity)

    # Typed impact propagation & DIS-L1-001 finite 4-node diamond instance (AX-11 & EXT-06)
    edge_reachable = z3.Function("edge_reachable", RelEdge, Bool)
    edge_typed = z3.Function("edge_typed", RelEdge, Bool)
    edge_ruled = z3.Function("edge_ruled", RelEdge, Bool)
    edge_stopped = z3.Function("edge_stopped", RelEdge, Bool)
    potential_impact_edge = z3.Function("potential_impact_edge", RelEdge, Bool)
    confirmed_impact_edge = z3.Function("confirmed_impact_edge", RelEdge, Bool)
    cae_node_in_potential_impact = z3.Bool("cae_node_in_potential_impact", ctx=ctx)

    # CAE Package freeze & promotion (EXT-02, EXT-04 & EXT-05)
    active_cfg_snap = z3.Function("active_cfg_snap", Config, Snapshot)
    pkg_rep_cae = z3.Function("pkg_rep_cae", CAEPackage, Entity)
    pkg_target_cfg = z3.Function("pkg_target_cfg", CAEPackage, Config)
    pkg_input_snap = z3.Function("pkg_input_snap", CAEPackage, Snapshot)
    pkg_evidence_closed = z3.Function("pkg_evidence_closed", CAEPackage, Bool)
    pkg_margin_ok = z3.Function("pkg_margin_ok", CAEPackage, Bool)
    pkg_snapshot_valid = z3.Function("pkg_snapshot_valid", CAEPackage, Config, Bool)
    promoted_to_calc = z3.Function("promoted_to_calc", CAEPackage, Assertion, Config, Bool)

    # Bound variables
    x = z3.Const("x", Entity)
    r1 = z3.Const("r1", Entity)
    r2 = z3.Const("r2", Entity)
    a = z3.Const("a", Assertion)
    c = z3.Const("c", Config)
    t = z3.Const("t", Int)
    d = z3.Const("d", DecisionContext)
    s = z3.Const("s", ThreadStep)
    ed = z3.Const("ed", RelEdge)
    p = z3.Const("p", CAEPackage)
    gm = z3.Const("gm", GranMap)

    axioms: Dict[str, z3.BoolRef] = {}

    # ------------------------------------------------------------------
    # UEOT-V1.1 Orthogonal 12 Axioms (AX-01 ~ AX-12)
    # ------------------------------------------------------------------
    axioms["AX-01"] = z3.ForAll(
        [x],
        z3.And(
            z3.Not(z3.And(is_ueo(x), is_identifier(x))),
            z3.Not(z3.And(is_ueo(x), is_functional_position(x))),
            z3.Not(z3.And(is_identifier(x), is_functional_position(x))),
            z3.Implies(is_identifier(x), is_ueo(resolves_to(x))),
        ),
    )
    axioms["AX-02"] = z3.ForAll(
        [x],
        z3.And(
            z3.Not(z3.And(is_type(x), is_role(x))),
            z3.Not(z3.And(is_type(x), is_function(x))),
            z3.Not(z3.And(is_role(x), is_function(x))),
            z3.Implies(
                is_ueo(x),
                z3.And(is_type(ueo_type(x)), is_role(ueo_role(x)), is_function(ueo_function(x))),
            ),
        ),
    )
    axioms["AX-03"] = z3.ForAll(
        [x],
        z3.And(
            z3.Not(z3.And(is_representation(x), is_ueo(x))),
            z3.Implies(is_representation(x), is_ueo(anchor_ueo(x))),
        ),
    )
    axioms["AX-04"] = z3.ForAll(
        [x],
        z3.And(
            z3.Not(z3.And(is_projection(x), is_representation(x))),
            z3.Not(z3.And(is_projection(x), is_type(x))),
            z3.Not(z3.And(is_projection(x), is_ueo(x))),
            z3.Implies(is_projection(x), z3.And(is_ueo(anchor_ueo(x)), has_governed_scheme(x))),
        ),
    )
    axioms["AX-05"] = z3.ForAll(
        [x],
        z3.And(
            z3.Not(z3.And(is_ueo(x), is_type(x))),
            z3.Not(z3.And(is_ueo(x), is_role(x))),
            z3.Not(z3.And(is_ueo(x), is_function(x))),
        ),
    )
    axioms["AX-06"] = z3.ForAll(
        [a, c, t],
        z3.And(
            asn_t_from(a) < asn_t_to(a),
            applicable_pred(a, c, t) == z3.And(asn_config(a) == c, asn_t_from(a) <= t, t < asn_t_to(a)),
        ),
    )
    axioms["AX-07"] = z3.ForAll(
        [a],
        z3.And(
            is_ueo(asn_subject(a)),
            has_value_role(a),
            has_context(a),
            has_configuration(a),
            asn_has_provenance(a),
            has_engineering_authority(asn_authority_holder(a)),
        ),
    )
    axioms["AX-08"] = z3.ForAll(
        [a, d],
        acceptable(a, d) == z3.And(g1(a, d), g2(a, d), g3(a, d), g4(a, d), g5(a, d), g6(a, d), g7(a, d), g8(a, d)),
    )
    axioms["AX-09"] = z3.ForAll(
        [a],
        z3.Implies(
            asn_status(a) == st_map["ST_SUPERSEDED"],
            z3.And(z3.Not(asn_deleted(a)), z3.Not(asn_is_false(a)), asn_historically_queryable(a)),
        ),
    )
    axioms["AX-10"] = z3.ForAll([s], is_ueo(step_ueo(s)))
    axioms["AX-11"] = z3.ForAll(
        [ed],
        z3.And(
            z3.Implies(confirmed_impact_edge(ed), potential_impact_edge(ed)),
            z3.Implies(
                potential_impact_edge(ed),
                z3.And(edge_reachable(ed), edge_typed(ed), edge_ruled(ed), z3.Not(edge_stopped(ed))),
            ),
        ),
    )
    axioms["AX-12"] = z3.ForAll(
        [x],
        z3.And(
            z3.Implies(is_ai_or_tool(x), z3.And(z3.Not(has_engineering_authority(x)), z3.Not(grants_formal_approval(x)))),
            z3.Implies(has_engineering_authority(x), is_human_governed_authority(x)),
            z3.Not(z3.And(is_tool_output(x), is_engineering_assertion(x))),
        ),
    )

    # ------------------------------------------------------------------
    # UEOT-V1.1-EXT 2D/3D/CAE Extension Axioms (EXT-01 ~ EXT-07)
    # ------------------------------------------------------------------
    # EXT-01: 三类工程表示子类归属与两两互斥（非自锚定由 AX-03 + EXT-01 蕴含）
    axioms["EXT-01"] = z3.ForAll(
        [x],
        z3.And(
            z3.Implies(z3.Or(is_rep_2d(x), is_rep_3d(x), is_rep_cae(x)), is_representation(x)),
            z3.Not(z3.And(is_rep_2d(x), is_rep_3d(x))),
            z3.Not(z3.And(is_rep_2d(x), is_rep_cae(x))),
            z3.Not(z3.And(is_rep_3d(x), is_rep_cae(x))),
        ),
    )

    # EXT-02 (D-M14 升级，对应原型 D-H3 / B-05)：CAE 升格跨对象证据重放阻断
    axioms["EXT-02"] = z3.ForAll(
        [p, a, c],
        z3.Implies(
            promoted_to_calc(p, a, c),
            asn_subject(a) == anchor_ueo(pkg_rep_cae(p)),
        ),
    )

    # EXT-03: 同 UEO 同配置下 2D 与 3D 关键参数失配必须进入 cross_rep_blocked (BLOCK_SET)
    axioms["EXT-03"] = z3.ForAll(
        [r1, r2],
        z3.Implies(
            z3.And(
                is_rep_2d(r1),
                is_rep_3d(r2),
                anchor_ueo(r1) == anchor_ueo(r2),
                rep_cfg(r1) == rep_cfg(r2),
                rep_param_flow(r1) != rep_param_flow(r2),
            ),
            cross_rep_blocked(anchor_ueo(r1), rep_cfg(r1)),
        ),
    )

    # EXT-04: CAE 分析包表示归属与输入快照有效性定义
    axioms["EXT-04"] = z3.ForAll(
        [p, c],
        z3.And(
            is_rep_cae(pkg_rep_cae(p)),
            pkg_snapshot_valid(p, c) == z3.And(pkg_target_cfg(p) == c, pkg_input_snap(p) == active_cfg_snap(c)),
        ),
    )

    # EXT-05: CAE 升格门控（输入快照锁、证据闭包、裕量校核、Calculated 角色及纵深人类签核要求）
    if not fault_inject:
        axioms["EXT-05"] = z3.ForAll(
            [p, a, c],
            z3.Implies(
                promoted_to_calc(p, a, c),
                z3.And(
                    pkg_snapshot_valid(p, c),
                    pkg_evidence_closed(p),
                    pkg_margin_ok(p),
                    asn_value_role(a) == vr_map["VR_CALCULATED"],
                    asn_config(a) == c,
                    is_human_governed_authority(asn_authority_holder(a)),
                    z3.Not(is_ai_or_tool(asn_authority_holder(a))),
                ),
            ),
        )
    else:
        # D-M15 准确说明：故障注入削弱 EXT-05，移除输入快照锁（pkg_snapshot_valid），
        # 精确打穿 V-04（使其变为 sat）；V-03 因受核心公理 AX-07 + AX-12 纵深保护仍保持 unsat。
        axioms["EXT-05_FAULT_INJECTED"] = z3.ForAll(
            [p, a, c],
            z3.Implies(promoted_to_calc(p, a, c), asn_value_role(a) == vr_map["VR_CALCULATED"]),
        )

    # EXT-06 (D-M12 明确标注): 4-node diamond 有限图实例见证编码 (finite-graph instance witness for DIS-L1-001)
    path_a_valid = z3.And(
        edge_reachable(rel_map["E_2D_3D"]),
        edge_typed(rel_map["E_2D_3D"]),
        edge_ruled(rel_map["E_2D_3D"]),
        z3.Not(edge_stopped(rel_map["E_2D_3D"])),
        edge_reachable(rel_map["E_3D_CAE_STOPPED"]),
        edge_typed(rel_map["E_3D_CAE_STOPPED"]),
        edge_ruled(rel_map["E_3D_CAE_STOPPED"]),
        z3.Not(edge_stopped(rel_map["E_3D_CAE_STOPPED"])),
    )
    path_b_valid = z3.And(
        edge_reachable(rel_map["E_2D_PROC"]),
        edge_typed(rel_map["E_2D_PROC"]),
        edge_ruled(rel_map["E_2D_PROC"]),
        z3.Not(edge_stopped(rel_map["E_2D_PROC"])),
        edge_reachable(rel_map["E_PROC_CAE"]),
        edge_typed(rel_map["E_PROC_CAE"]),
        edge_ruled(rel_map["E_PROC_CAE"]),
        z3.Not(edge_stopped(rel_map["E_PROC_CAE"])),
    )
    axioms["EXT-06"] = cae_node_in_potential_impact == z3.Or(path_a_valid, path_b_valid)

    # EXT-07 (D-M11 R3 完整补全): 有限域 GranMap 成员关系 gm_has_src/gm_has_dst、
    # 非空与互不相交检查、1:1 / 1:N / N:1 基数约束、作用域锚定、人类签批与不变量失配阻断
    axioms["EXT-07"] = z3.ForAll(
        [gm],
        z3.Implies(
            gm_approved(gm),
            z3.And(
                # 非空约束
                src_count(gm) >= 1,
                dst_count(gm) >= 1,
                # 基数约束（1:1, 1:N with N>=2, N:1 with N>=2）
                z3.Implies(gm_card(gm) == card_map["CARD_1_1"], z3.And(src_count(gm) == 1, dst_count(gm) == 1)),
                z3.Implies(gm_card(gm) == card_map["CARD_1_N"], z3.And(src_count(gm) == 1, dst_count(gm) >= 2)),
                z3.Implies(gm_card(gm) == card_map["CARD_N_1"], z3.And(src_count(gm) >= 2, dst_count(gm) == 1)),
                # 作用域与人类权威约束
                is_ueo(gm_ueo_scope(gm)),
                is_human_governed_authority(gm_authority(gm)),
                z3.Not(is_ai_or_tool(gm_authority(gm))),
                # src/dst 成员互不相交、均为有效 Representation 且锚定在 gm_ueo_scope + gm_cfg
                z3.And(
                    *[
                        z3.And(
                            z3.Not(z3.And(gm_has_src(gm, ent), gm_has_dst(gm, ent))),
                            z3.Implies(
                                gm_has_src(gm, ent),
                                z3.And(
                                    is_representation(ent),
                                    anchor_ueo(ent) == gm_ueo_scope(gm),
                                    rep_cfg(ent) == gm_cfg(gm),
                                ),
                            ),
                            z3.Implies(
                                gm_has_dst(gm, ent),
                                z3.And(
                                    is_representation(ent),
                                    anchor_ueo(ent) == gm_ueo_scope(gm),
                                    rep_cfg(ent) == gm_cfg(gm),
                                ),
                            ),
                        )
                        for ent in e_consts
                    ]
                ),
                # 任意 src/dst 成员对不变量参数失配必须触发 cross_rep_blocked
                z3.ForAll(
                    [r1, r2],
                    z3.Implies(
                        z3.And(
                            gm_has_src(gm, r1),
                            gm_has_dst(gm, r2),
                            rep_param_flow(r1) != rep_param_flow(r2),
                        ),
                        cross_rep_blocked(gm_ueo_scope(gm), gm_cfg(gm)),
                    ),
                ),
            ),
        ),
    )

    # Pump reference instance assertions (for SAT witness, including 1:2 and 2:1 GranMaps)
    gm_2d_3d = gm_map["GM_2D_3D_BL04"]
    gm_3d_cae = gm_map["GM_3D_CAE_BL04"]
    gm_2d_3d_src_set = {e["REP_2D_PID_PUMP"]}
    gm_2d_3d_dst_set = {e["REP_3D_CAD_PUMP"], e["REP_3D_CAD_PUMP_2"]}
    gm_3d_cae_src_set = {e["REP_3D_CAD_PUMP"], e["REP_3D_CAD_PUMP_2"]}
    gm_3d_cae_dst_set = {e["REP_CAE_NODE_PUMP"]}

    witness_facts = [
        is_ueo(e["UEO_SSC_001"]),
        is_ueo(e["UEO_SSC_002"]),
        is_functional_position(e["FP_001"]),
        is_type(e["TYPE_CentrifugalPump"]),
        is_role(e["ROLE_SafetyInjectionPumpRole"]),
        is_function(e["FUNC_SafetyInjectionFunction"]),
        is_identifier(e["ID_Design_001"]),
        resolves_to(e["ID_Design_001"]) == e["UEO_SSC_001"],
        is_rep_2d(e["REP_2D_PID_PUMP"]),
        is_rep_3d(e["REP_3D_CAD_PUMP"]),
        is_rep_3d(e["REP_3D_CAD_PUMP_2"]),
        is_rep_cae(e["REP_CAE_NODE_PUMP"]),
        anchor_ueo(e["REP_2D_PID_PUMP"]) == e["UEO_SSC_001"],
        anchor_ueo(e["REP_3D_CAD_PUMP"]) == e["UEO_SSC_001"],
        anchor_ueo(e["REP_3D_CAD_PUMP_2"]) == e["UEO_SSC_001"],
        anchor_ueo(e["REP_CAE_NODE_PUMP"]) == e["UEO_SSC_001"],
        rep_cfg(e["REP_2D_PID_PUMP"]) == cfg_map["CFG_BL_04"],
        rep_cfg(e["REP_3D_CAD_PUMP"]) == cfg_map["CFG_BL_04"],
        rep_cfg(e["REP_3D_CAD_PUMP_2"]) == cfg_map["CFG_BL_04"],
        rep_cfg(e["REP_CAE_NODE_PUMP"]) == cfg_map["CFG_BL_04"],
        rep_param_flow(e["REP_2D_PID_PUMP"]) == 510,
        rep_param_flow(e["REP_3D_CAD_PUMP"]) == 510,
        rep_param_flow(e["REP_3D_CAD_PUMP_2"]) == 510,
        rep_param_flow(e["REP_CAE_NODE_PUMP"]) == 510,
        z3.Not(cross_rep_blocked(e["UEO_SSC_001"], cfg_map["CFG_BL_04"])),
        # GranMap witnesses (D-M11 R3: 1:2 aggregation + 2:1 lumping)
        gm_approved(gm_2d_3d),
        gm_card(gm_2d_3d) == card_map["CARD_1_N"],
        gm_ueo_scope(gm_2d_3d) == e["UEO_SSC_001"],
        gm_cfg(gm_2d_3d) == cfg_map["CFG_BL_04"],
        gm_authority(gm_2d_3d) == e["ACTOR_HumanChiefEngineer"],
        *[gm_has_src(gm_2d_3d, ent) if ent in gm_2d_3d_src_set else z3.Not(gm_has_src(gm_2d_3d, ent)) for ent in e_consts],
        *[gm_has_dst(gm_2d_3d, ent) if ent in gm_2d_3d_dst_set else z3.Not(gm_has_dst(gm_2d_3d, ent)) for ent in e_consts],
        gm_approved(gm_3d_cae),
        gm_card(gm_3d_cae) == card_map["CARD_N_1"],
        gm_ueo_scope(gm_3d_cae) == e["UEO_SSC_001"],
        gm_cfg(gm_3d_cae) == cfg_map["CFG_BL_04"],
        gm_authority(gm_3d_cae) == e["ACTOR_HumanChiefEngineer"],
        *[gm_has_src(gm_3d_cae, ent) if ent in gm_3d_cae_src_set else z3.Not(gm_has_src(gm_3d_cae, ent)) for ent in e_consts],
        *[gm_has_dst(gm_3d_cae, ent) if ent in gm_3d_cae_dst_set else z3.Not(gm_has_dst(gm_3d_cae, ent)) for ent in e_consts],
        is_projection(e["PROJ_PBS_001"]),
        anchor_ueo(e["PROJ_PBS_001"]) == e["UEO_SSC_001"],
        is_human_governed_authority(e["ACTOR_HumanChiefEngineer"]),
        has_engineering_authority(e["ACTOR_HumanChiefEngineer"]),
        is_ai_or_tool(e["ACTOR_CAE_Solver_Tool"]),
        is_ai_or_tool(e["ACTOR_LLM_AI"]),
        is_tool_output(e["OUT_CAE_RAW_001"]),
        active_cfg_snap(cfg_map["CFG_BL_03"]) == snap_map["SNAP_BL_03"],
        active_cfg_snap(cfg_map["CFG_BL_04"]) == snap_map["SNAP_BL_04"],
        pkg_rep_cae(pkg_map["PKG_BL03_STALE"]) == e["REP_CAE_NODE_PUMP"],
        pkg_target_cfg(pkg_map["PKG_BL03_STALE"]) == cfg_map["CFG_BL_03"],
        pkg_input_snap(pkg_map["PKG_BL03_STALE"]) == snap_map["SNAP_BL_03"],
        pkg_rep_cae(pkg_map["PKG_BL04_FRESH"]) == e["REP_CAE_NODE_PUMP"],
        pkg_target_cfg(pkg_map["PKG_BL04_FRESH"]) == cfg_map["CFG_BL_04"],
        pkg_input_snap(pkg_map["PKG_BL04_FRESH"]) == snap_map["SNAP_BL_04"],
        pkg_evidence_closed(pkg_map["PKG_BL04_FRESH"]),
        pkg_margin_ok(pkg_map["PKG_BL04_FRESH"]),
        asn_subject(a_map["ASN_CAE_BL04_CALC"]) == e["UEO_SSC_001"],
        asn_status(a_map["ASN_CAE_BL03_HIST"]) == st_map["ST_SUPERSEDED"],
        asn_status(a_map["ASN_CAE_BL04_CALC"]) == st_map["ST_ACTIVE"],
        asn_authority_holder(a_map["ASN_CAE_BL04_CALC"]) == e["ACTOR_HumanChiefEngineer"],
        promoted_to_calc(pkg_map["PKG_BL04_FRESH"], a_map["ASN_CAE_BL04_CALC"], cfg_map["CFG_BL_04"]),
        # Diamond edges witness: Path A stopped on E_3D_CAE_STOPPED, Path B valid
        edge_reachable(rel_map["E_2D_3D"]),
        edge_typed(rel_map["E_2D_3D"]),
        edge_ruled(rel_map["E_2D_3D"]),
        z3.Not(edge_stopped(rel_map["E_2D_3D"])),
        edge_reachable(rel_map["E_3D_CAE_STOPPED"]),
        edge_typed(rel_map["E_3D_CAE_STOPPED"]),
        edge_ruled(rel_map["E_3D_CAE_STOPPED"]),
        edge_stopped(rel_map["E_3D_CAE_STOPPED"]),
        edge_reachable(rel_map["E_2D_PROC"]),
        edge_typed(rel_map["E_2D_PROC"]),
        edge_ruled(rel_map["E_2D_PROC"]),
        z3.Not(edge_stopped(rel_map["E_2D_PROC"])),
        edge_reachable(rel_map["E_PROC_CAE"]),
        edge_typed(rel_map["E_PROC_CAE"]),
        edge_ruled(rel_map["E_PROC_CAE"]),
        z3.Not(edge_stopped(rel_map["E_PROC_CAE"])),
        cae_node_in_potential_impact,
    ]

    # Skolem witnesses for negative violation queries (logically equivalent to Exists)
    sk_x = z3.Const("sk_x", Entity)
    sk_r1 = z3.Const("sk_r1", Entity)
    sk_r2 = z3.Const("sk_r2", Entity)
    sk_p = z3.Const("sk_p", CAEPackage)
    sk_a = z3.Const("sk_a", Assertion)
    sk_c = z3.Const("sk_c", Config)
    sk_gm = z3.Const("sk_gm", GranMap)

    # 9 negative violation queries (V-01..V-08 preserved + V-09 GranMap Cardinality/Non-Empty/Disjointness)
    violations: List[Tuple[str, str, z3.BoolRef]] = [
        (
            "V-01",
            "表示类别两两混叠违例（D-M13 补齐 2D∧CAE）：同一表示同时属于 2D∧3D、2D∧CAE 或 3D∧CAE",
            z3.Or(
                z3.And(is_rep_2d(sk_x), is_rep_3d(sk_x)),
                z3.And(is_rep_2d(sk_x), is_rep_cae(sk_x)),
                z3.And(is_rep_3d(sk_x), is_rep_cae(sk_x)),
            ),
        ),
        (
            "V-02",
            "2D/3D 关键参数失配未阻断违例：同 UEO 同配置参数不等却未进入 BLOCK_SET",
            z3.And(
                is_rep_2d(sk_r1),
                is_rep_3d(sk_r2),
                anchor_ueo(sk_r1) == anchor_ueo(sk_r2),
                rep_cfg(sk_r1) == rep_cfg(sk_r2),
                rep_param_flow(sk_r1) != rep_param_flow(sk_r2),
                z3.Not(cross_rep_blocked(anchor_ueo(sk_r1), rep_cfg(sk_r1))),
            ),
        ),
        (
            "V-03",
            "CAE 非人类或 AI/Tool 签核升格违例（由核心公理 AX-07+AX-12 与 EXT-05 纵深双重保护）",
            z3.And(
                promoted_to_calc(sk_p, sk_a, sk_c),
                z3.Or(
                    z3.Not(is_human_governed_authority(asn_authority_holder(sk_a))),
                    is_ai_or_tool(asn_authority_holder(sk_a)),
                ),
            ),
        ),
        (
            "V-04",
            "CAE 过期输入快照用于新基线升格违例（--fault-inject 削弱 EXT-05 时精确打穿本项）",
            z3.And(
                promoted_to_calc(sk_p, sk_a, sk_c),
                pkg_input_snap(sk_p) != active_cfg_snap(sk_c),
            ),
        ),
        (
            "V-05",
            "已取代历史 CAE 断言被删除、置假或不可历史查询违例（违背 AX-09）",
            z3.And(
                asn_status(sk_a) == st_map["ST_SUPERSEDED"],
                z3.Or(asn_deleted(sk_a), asn_is_false(sk_a), z3.Not(asn_historically_queryable(sk_a))),
            ),
        ),
        (
            "V-06",
            "4 节点菱形有限图实例单分支止损导致下游 CAE 漏报违例（EXT-06 实例见证编码，非无界一般图证明）",
            z3.And(
                edge_stopped(rel_map["E_3D_CAE_STOPPED"]),
                edge_reachable(rel_map["E_2D_PROC"]),
                edge_typed(rel_map["E_2D_PROC"]),
                edge_ruled(rel_map["E_2D_PROC"]),
                z3.Not(edge_stopped(rel_map["E_2D_PROC"])),
                edge_reachable(rel_map["E_PROC_CAE"]),
                edge_typed(rel_map["E_PROC_CAE"]),
                edge_ruled(rel_map["E_PROC_CAE"]),
                z3.Not(edge_stopped(rel_map["E_PROC_CAE"])),
                z3.Not(cae_node_in_potential_impact),
            ),
        ),
        (
            "V-07",
            "已批准 GranMap 成员越界错锚或绕过不变量失配阻断违例（D-M11 基于 gm_has_src/gm_has_dst 集合编码）",
            z3.And(
                gm_approved(sk_gm),
                z3.Or(
                    z3.And(gm_has_src(sk_gm, sk_r1), anchor_ueo(sk_r1) != gm_ueo_scope(sk_gm)),
                    z3.And(gm_has_dst(sk_gm, sk_r2), anchor_ueo(sk_r2) != gm_ueo_scope(sk_gm)),
                    z3.And(
                        gm_has_src(sk_gm, sk_r1),
                        gm_has_dst(sk_gm, sk_r2),
                        rep_param_flow(sk_r1) != rep_param_flow(sk_r2),
                        z3.Not(cross_rep_blocked(gm_ueo_scope(sk_gm), gm_cfg(sk_gm))),
                    ),
                ),
            ),
        ),
        (
            "V-08",
            "CAE 跨对象证据重放违例：升格断言主体 != CAE 表示锚定 UEO（D-M14/D-H3 新增，验证 EXT-02 非冗余）",
            z3.And(
                promoted_to_calc(sk_p, sk_a, sk_c),
                asn_subject(sk_a) != anchor_ueo(pkg_rep_cae(sk_p)),
            ),
        ),
        (
            "V-09",
            "已批准 GranMap 基数/非空/互不相交违例（D-M11 R3 新增：空 src/dst、1:1/1:N/N:1 基数不符或 src∩dst≠∅）",
            z3.And(
                gm_approved(sk_gm),
                z3.Or(
                    src_count(sk_gm) == 0,
                    dst_count(sk_gm) == 0,
                    z3.And(gm_card(sk_gm) == card_map["CARD_1_1"], z3.Or(src_count(sk_gm) != 1, dst_count(sk_gm) != 1)),
                    z3.And(gm_card(sk_gm) == card_map["CARD_1_N"], z3.Or(src_count(sk_gm) != 1, dst_count(sk_gm) < 2)),
                    z3.And(gm_card(sk_gm) == card_map["CARD_N_1"], z3.Or(src_count(sk_gm) < 2, dst_count(sk_gm) != 1)),
                    z3.And(gm_has_src(sk_gm, sk_x), gm_has_dst(sk_gm, sk_x)),
                ),
            ),
        ),
    ]

    return {
        "ctx": ctx,
        "axioms": axioms,
        "witness_facts": witness_facts,
        "violations": violations,
        "symbols": {
            "e": e,
            "cfg_map": cfg_map,
            "pkg_map": pkg_map,
            "a_map": a_map,
            "gm_map": gm_map,
            "card_map": card_map,
            "anchor_ueo": anchor_ueo,
            "asn_authority_holder": asn_authority_holder,
            "asn_status": asn_status,
            "promoted_to_calc": promoted_to_calc,
            "cae_node_in_potential_impact": cae_node_in_potential_impact,
            "gm_approved": gm_approved,
            "gm_has_src": gm_has_src,
            "gm_has_dst": gm_has_dst,
            "src_count": src_count,
            "dst_count": dst_count,
        },
    }


def run_ablation_checks() -> List[Dict[str, Any]]:
    """逐条移除 EXT-01 ~ EXT-07，验证每条扩展公理均有独立贡献（至少使一条对应违例查询变为 sat）。"""
    ext_targets = [
        ("EXT-01", "V-01"),
        ("EXT-02", "V-08"),
        ("EXT-03", "V-02"),
        ("EXT-04", "V-04"),
        ("EXT-05", "V-04"),
        ("EXT-06", "V-06"),
        ("EXT-07", "V-07"),
    ]
    results: List[Dict[str, Any]] = []
    for ext_name, target_vid in ext_targets:
        bundle = build_extended_model(fault_inject=False)
        ctx = bundle["ctx"]
        axioms = bundle["axioms"]
        violations = {vid: v_expr for vid, _, v_expr in bundle["violations"]}
        sv = z3.Solver(ctx=ctx)
        sv.set("smt.macro_finder", True)
        for name, expr in axioms.items():
            if name == ext_name:
                continue
            sv.assert_and_track(expr, name)
        sv.assert_and_track(violations[target_vid], f"ABLATION_{ext_name}_{target_vid}")
        res = str(sv.check())
        entry: Dict[str, Any] = {
            "dropped_axiom": ext_name,
            "target_violation": target_vid,
            "expected_without_axiom": "sat",
            "actual": res,
            "independent_contribution_confirmed": res == "sat",
        }
        # R3: 额外核验移除 EXT-07 后 V-09（基数违例）同样变为 sat
        if ext_name == "EXT-07":
            bundle_v9 = build_extended_model(fault_inject=False)
            sv9 = z3.Solver(ctx=bundle_v9["ctx"])
            sv9.set("smt.macro_finder", True)
            for name, expr in bundle_v9["axioms"].items():
                if name == "EXT-07":
                    continue
                sv9.assert_and_track(expr, name)
            v9_expr = {vid: v_expr for vid, _, v_expr in bundle_v9["violations"]}["V-09"]
            sv9.assert_and_track(v9_expr, "ABLATION_EXT-07_V-09")
            res_v9 = str(sv9.check())
            entry["secondary_target_violation"] = "V-09"
            entry["secondary_actual"] = res_v9
            entry["independent_contribution_confirmed"] = (res == "sat") and (res_v9 == "sat")
        results.append(entry)
    return results


def run_z3_checks(fault_inject: bool = False, include_ablation: bool = True) -> Tuple[bool, Dict[str, Any]]:
    t0 = time.perf_counter()
    bundle = build_extended_model(fault_inject=fault_inject)
    ctx = bundle["ctx"]
    axioms: Dict[str, z3.BoolRef] = bundle["axioms"]
    witness_facts: List[z3.BoolRef] = bundle["witness_facts"]
    violations: List[Tuple[str, str, z3.BoolRef]] = bundle["violations"]
    sym = bundle["symbols"]

    # (a) Joint consistency check with pump reference witness
    s_sat = z3.Solver(ctx=ctx)
    s_sat.set("smt.macro_finder", True)
    for name, expr in axioms.items():
        s_sat.assert_and_track(expr, name)
    for idx, wf in enumerate(witness_facts):
        s_sat.assert_and_track(wf, f"WITNESS_{idx:02d}")
    sat_res = str(s_sat.check())
    witness_summary: Dict[str, Any] = {}
    if sat_res == "sat":
        m = s_sat.model()
        witness_summary = {
            "REP_2D_PID_PUMP_anchor": str(m.evaluate(sym["anchor_ueo"](sym["e"]["REP_2D_PID_PUMP"]))),
            "REP_3D_CAD_PUMP_anchor": str(m.evaluate(sym["anchor_ueo"](sym["e"]["REP_3D_CAD_PUMP"]))),
            "REP_3D_CAD_PUMP_2_anchor": str(m.evaluate(sym["anchor_ueo"](sym["e"]["REP_3D_CAD_PUMP_2"]))),
            "REP_CAE_NODE_PUMP_anchor": str(m.evaluate(sym["anchor_ueo"](sym["e"]["REP_CAE_NODE_PUMP"]))),
            "GM_2D_3D_BL04_approved": str(m.evaluate(sym["gm_approved"](sym["gm_map"]["GM_2D_3D_BL04"]))),
            "GM_2D_3D_BL04_src_count": int(str(m.evaluate(sym["src_count"](sym["gm_map"]["GM_2D_3D_BL04"])))),
            "GM_2D_3D_BL04_dst_count": int(str(m.evaluate(sym["dst_count"](sym["gm_map"]["GM_2D_3D_BL04"])))),
            "GM_3D_CAE_BL04_src_count": int(str(m.evaluate(sym["src_count"](sym["gm_map"]["GM_3D_CAE_BL04"])))),
            "GM_3D_CAE_BL04_dst_count": int(str(m.evaluate(sym["dst_count"](sym["gm_map"]["GM_3D_CAE_BL04"])))),
            "ASN_CAE_BL04_CALC_holder": str(m.evaluate(sym["asn_authority_holder"](sym["a_map"]["ASN_CAE_BL04_CALC"]))),
            "ASN_CAE_BL03_HIST_status": str(m.evaluate(sym["asn_status"](sym["a_map"]["ASN_CAE_BL03_HIST"]))),
            "PKG_BL04_FRESH_promoted": str(
                m.evaluate(
                    sym["promoted_to_calc"](
                        sym["pkg_map"]["PKG_BL04_FRESH"],
                        sym["a_map"]["ASN_CAE_BL04_CALC"],
                        sym["cfg_map"]["CFG_BL_04"],
                    )
                )
            ),
            "cae_node_in_potential_impact": str(m.evaluate(sym["cae_node_in_potential_impact"])),
        }

    # (b) 9 negative violation queries (all expected unsat under normal mode)
    violation_results: List[Dict[str, Any]] = []
    all_unsat = True
    for vid, desc, v_expr in violations:
        sv = z3.Solver(ctx=ctx)
        sv.set("smt.macro_finder", True)
        for name, expr in axioms.items():
            sv.assert_and_track(expr, name)
        sv.assert_and_track(v_expr, f"VIOLATION_{vid}")
        res = str(sv.check())
        core = sorted(str(c) for c in sv.unsat_core()) if res == "unsat" else []
        passed = res == "unsat"
        all_unsat = all_unsat and passed
        violation_results.append(
            {
                "id": vid,
                "description": desc,
                "expected": "unsat",
                "actual": res,
                "unsat_core": core,
                "passed": passed,
            }
        )

    ablation_results: List[Dict[str, Any]] = []
    ablation_ok = True
    if include_ablation and not fault_inject:
        ablation_results = run_ablation_checks()
        ablation_ok = all(r["independent_contribution_confirmed"] for r in ablation_results)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    overall_ok = (sat_res == "sat") and all_unsat and ablation_ok

    report = {
        "document_id": "UEOT-DATA-BASE-2D3D-CAE-Z3-R3-20261216",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "z3_version": z3.get_version_string(),
        "fault_inject_mode": fault_inject,
        "elapsed_ms": elapsed_ms,
        "redlines": REDLINES,
        "alignment_notes": ALIGNMENT_NOTES,
        "axiom_count": len(axioms),
        "axiom_names": list(axioms.keys()),
        "joint_consistency_with_pump_witness": {
            "expected": "sat",
            "actual": sat_res,
            "passed": sat_res == "sat",
            "witness": witness_summary,
        },
        "violation_checks": violation_results,
        "violations_passed": sum(1 for v in violation_results if v["passed"]),
        "violations_total": len(violation_results),
        "ablation_checks": ablation_results,
        "ablation_passed": sum(1 for r in ablation_results if r["independent_contribution_confirmed"]),
        "ablation_total": len(ablation_results),
        "overall_status": (
            "LOCAL_Z3_550_EXTENDED_CONSISTENCY_9_VIOLATIONS_AND_7_ABLATIONS_VERIFIED"
            if overall_ok
            else "FAILED"
        ),
    }
    return overall_ok, report


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT-V1.1-EXT 2D/3D/CAE 本地 Z3 5.5.0 扩展一致性与违例校验（R3 补全版）")
    parser.add_argument("--json", dest="json_out", help="输出 JSON 结果文件路径")
    parser.add_argument(
        "--fault-inject",
        action="store_true",
        help="开启故障注入（削弱 EXT-05 移除输入快照锁，精确打穿 V-04 使其变为 sat，预期返回退出码 1；V-03 受 AX-07+AX-12 纵深保护仍保持 unsat）",
    )
    args = parser.parse_args()

    overall_ok, report = run_z3_checks(fault_inject=args.fault_inject, include_ablation=not args.fault_inject)

    print(f"[UEOT-2D3D-CAE-Z3-R3] Z3 Version: {report['z3_version']}")
    print(f"[UEOT-2D3D-CAE-Z3-R3] Fault Inject: {args.fault_inject}")
    jc = report["joint_consistency_with_pump_witness"]
    print(f"  - Joint Consistency + Pump Witness: {jc['actual']} (expected {jc['expected']}) -> {'PASS' if jc['passed'] else 'FAIL'}")
    for v in report["violation_checks"]:
        print(f"  - {v['id']}: {v['actual']} (expected {v['expected']}) -> {'PASS' if v['passed'] else 'FAIL'} | core={v['unsat_core']}")
    if report["ablation_checks"]:
        print("  - Extension Axiom Ablation (Non-Redundancy):")
        for ab in report["ablation_checks"]:
            status = "PASS" if ab["independent_contribution_confirmed"] else "FAIL"
            extra = (
                f", {ab['secondary_target_violation']}={ab['secondary_actual']}"
                if "secondary_target_violation" in ab
                else ""
            )
            print(f"      * drop {ab['dropped_axiom']} -> {ab['target_violation']}={ab['actual']}{extra} (expected {ab['expected_without_axiom']}) -> {status}")

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[UEOT-2D3D-CAE-Z3-R3] JSON written to: {out_path}")

    if not overall_ok:
        print("[UEOT-2D3D-CAE-Z3-R3] VERIFICATION FAILED (expected under --fault-inject). Exiting with code 1.", file=sys.stderr)
        return 1

    print(f"[UEOT-2D3D-CAE-Z3-R3] Overall: {report['overall_status']} (elapsed {report['elapsed_ms']} ms)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
