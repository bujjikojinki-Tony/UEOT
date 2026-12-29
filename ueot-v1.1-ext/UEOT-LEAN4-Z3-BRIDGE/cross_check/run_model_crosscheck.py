#!/usr/bin/env python3
"""
UEOT-V1.1-EXT Lean 4.37.0 <-> Z3 5.5.0 Model-Level Cross-Check (M3)

Evaluates 13 identical concrete finite models (1 positive pump-piping model +
12 targeted single-axiom counterexamples) against 11 core axioms/properties
(143 total boolean truth judgments) on BOTH:
  1. Lean 4.37.0 compiled `Decidable` executable (`lean_bridge/.lake/build/bin/ueot_crosscheck`)
  2. Z3 5.5.0 solver (`z3.Solver`) evaluating ground instances of the IR-generated constraints

Verifies 100% agreement (143/143) between Lean 4 and Z3 5.5.0.
"""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

sys.dont_write_bytecode = True

import z3

CROSS_DIR = Path(__file__).resolve().parent
BRIDGE_ROOT = CROSS_DIR.parent
LEAN_EXE = BRIDGE_ROOT / "lean_bridge" / ".lake" / "build" / "bin" / "ueot_crosscheck"
IR_PATH = BRIDGE_ROOT / "ueot_axiom_ir.json"

# Ensure z3_bridge is importable without writing bytecode
sys.path.insert(0, str(BRIDGE_ROOT / "z3_bridge"))
import verify_z3_bridge as vzb  # noqa: E402


BASE_POSITIVE_MODEL: Dict[str, Any] = {
    "model_id": "M01_POS_ALL_VALID",
    "rep2d": True, "rep3d": False, "repCae": False, "isRep": True,
    "promoted": True, "asnSubject": 1, "pkgRepAnchor": 1,
    "r1Is2d": True, "r2Is3d": True, "r1Anchor": 1, "r2Anchor": 1,
    "r1Cfg": 4, "r2Cfg": 4, "r1Flow": 510, "r2Flow": 510, "crossRepBlocked": False,
    "pkgRepIsCae": True, "pkgTargetCfg": 4, "targetCfg": 4,
    "pkgInputSnap": 4, "activeCfgSnap": 4, "pkgSnapValid": True,
    "pkgEvidenceClosed": True, "pkgMarginOk": True,
    "asnRole": "VR_CALCULATED", "asnCfg": 4,
    "holderIsHuman": True, "holderIsAiOrTool": False,
    "e2d3dOk": True, "e3dCaeOk": False, "e2dProcOk": True, "eProcCaeOk": True,
    "caeInPotImpact": True,
    "gmApproved": True, "gmCard": "CARD_1_N",
    "gmSrcCount": 1, "gmDstCount": 2, "gmDisjoint": True,
    "gmScopeAnchorOk": True, "gmHumanAuth": True, "gmParamMismatch": False,
    "occupiesUFp": True, "fpOccupiedByFpU": True, "uIsUeo": True, "fpIsFp": True,
    "asnDeletedFlag": False, "asnStatus3": "AS3_SUPERSEDED", "asnHistQueryable3": True,
    "promGates": ["K3_T", "K3_T", "K3_T"],
    "edgeTyped": True, "srcStopped": False, "dstStopped": False, "edgeStopped": False, "edgeUnblocked": True,
}


def make_model(model_id: str, **overrides: Any) -> Dict[str, Any]:
    m = dict(BASE_POSITIVE_MODEL)
    m["model_id"] = model_id
    m.update(overrides)
    return m


TEST_MODELS: List[Dict[str, Any]] = [
    make_model("M01_POS_ALL_VALID"),
    make_model("M02_NEG_EXT01_OVERLAP", rep2d=True, rep3d=True),
    make_model("M03_NEG_EXT02_REPLAY", promoted=True, asnSubject=2, pkgRepAnchor=1),
    make_model("M04_NEG_EXT03_MISMATCH_UNBLOCKED", r1Flow=510, r2Flow=490, crossRepBlocked=False),
    make_model("M05_NEG_EXT04_STALE_SNAP_CLAIMED_VALID", pkgInputSnap=3, activeCfgSnap=4, pkgSnapValid=True),
    make_model("M06_NEG_EXT05_AI_SIGNER", holderIsHuman=False, holderIsAiOrTool=True),
    make_model("M07_NEG_EXT06_BYPASS_MISSED", caeInPotImpact=False),
    make_model("M08_NEG_EXT07_CARD_VIOLATION", gmCard="CARD_1_N", gmSrcCount=1, gmDstCount=1),
    make_model("M09_NEG_AX02_OCCUPIES_ASYM", occupiesUFp=True, fpOccupiedByFpU=False),
    make_model("M10_NEG_AX09_DELETED_QUERYABLE", asnDeletedFlag=False, asnStatus3="AS3_DELETED", asnHistQueryable3=True),
    make_model("M11_NEG_PROM_EMPTY_GATES", promGates=[]),
    make_model("M12_NEG_PROM_UNKNOWN_GATE", promGates=["K3_T", "K3_U", "K3_T"]),
    make_model("M13_NEG_PROP_STOPPED_EDGE", edgeStopped=True, edgeUnblocked=True),
]


def _check_sat(ctx: z3.Context, constraints: List[z3.BoolRef]) -> bool:
    sv = z3.Solver(ctx=ctx)
    sv.add(*constraints)
    return str(sv.check()) == "sat"


def eval_model_in_z3(ir: Dict[str, Any], m: Dict[str, Any]) -> Dict[str, bool]:
    """Evaluate all 11 properties on concrete model `m` using Z3 5.5.0 and IR-generated formulas."""
    res: Dict[str, bool] = {}

    # Helper to build fresh IR Z3 environment
    def fresh() -> Dict[str, Any]:
        return vzb.build_from_ir(ir)

    # 1. EXT-01 (IR-generated formula instantiated on REP_2D_PID_PUMP)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    ent = c["Entity"]["REP_2D_PID_PUMP"]
    res["EXT-01"] = _check_sat(b["ctx"], [
        b["axioms"]["EXT-01"],
        f["is_rep_2d"](ent) == z3.BoolVal(m["rep2d"], ctx=b["ctx"]),
        f["is_rep_3d"](ent) == z3.BoolVal(m["rep3d"], ctx=b["ctx"]),
        f["is_rep_cae"](ent) == z3.BoolVal(m["repCae"], ctx=b["ctx"]),
        f["is_representation"](ent) == z3.BoolVal(m["isRep"], ctx=b["ctx"]),
    ])

    # 2. EXT-02 (IR-generated formula)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    ueo_map = {1: c["Entity"]["UEO_SSC_001"], 2: c["Entity"]["UEO_SSC_002"]}
    pkg = c["CAEPackage"]["PKG_BL04_FRESH"]
    asn = c["Assertion"]["ASN_CAE_BL04_CALC"]
    cfg = c["Config"]["CFG_BL_04"]
    rep = c["Entity"]["REP_CAE_NODE_PUMP"]
    res["EXT-02"] = _check_sat(b["ctx"], [
        b["axioms"]["EXT-02"],
        f["promoted_to_calc"](pkg, asn, cfg) == z3.BoolVal(m["promoted"], ctx=b["ctx"]),
        f["pkg_rep_cae"](pkg) == rep,
        f["anchor_ueo"](rep) == ueo_map[m["pkgRepAnchor"]],
        f["asn_subject"](asn) == ueo_map[m["asnSubject"]],
    ])

    # 3. EXT-03 (IR-generated formula)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    ueo_map = {1: c["Entity"]["UEO_SSC_001"], 2: c["Entity"]["UEO_SSC_002"]}
    cfg_map = {3: c["Config"]["CFG_BL_03"], 4: c["Config"]["CFG_BL_04"]}
    r1 = c["Entity"]["REP_2D_PID_PUMP"]
    r2 = c["Entity"]["REP_3D_CAD_PUMP"]
    res["EXT-03"] = _check_sat(b["ctx"], [
        b["axioms"]["EXT-03"],
        f["is_rep_2d"](r1) == z3.BoolVal(m["r1Is2d"], ctx=b["ctx"]),
        f["is_rep_3d"](r2) == z3.BoolVal(m["r2Is3d"], ctx=b["ctx"]),
        f["anchor_ueo"](r1) == ueo_map[m["r1Anchor"]],
        f["anchor_ueo"](r2) == ueo_map[m["r2Anchor"]],
        f["rep_cfg"](r1) == cfg_map[m["r1Cfg"]],
        f["rep_cfg"](r2) == cfg_map[m["r2Cfg"]],
        f["rep_param_flow"](r1) == z3.IntVal(m["r1Flow"], ctx=b["ctx"]),
        f["rep_param_flow"](r2) == z3.IntVal(m["r2Flow"], ctx=b["ctx"]),
        f["cross_rep_blocked"](ueo_map[m["r1Anchor"]], cfg_map[m["r1Cfg"]]) == z3.BoolVal(m["crossRepBlocked"], ctx=b["ctx"]),
    ])

    # 4. EXT-04 (IR-generated formula)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    cfg_map = {3: c["Config"]["CFG_BL_03"], 4: c["Config"]["CFG_BL_04"]}
    snap_map = {3: c["Snapshot"]["SNAP_BL_03"], 4: c["Snapshot"]["SNAP_BL_04"]}
    pkg = c["CAEPackage"]["PKG_BL04_FRESH"]
    rep = c["Entity"]["REP_CAE_NODE_PUMP"]
    res["EXT-04"] = _check_sat(b["ctx"], [
        b["axioms"]["EXT-04"],
        f["pkg_rep_cae"](pkg) == rep,
        f["is_rep_cae"](rep) == z3.BoolVal(m["pkgRepIsCae"], ctx=b["ctx"]),
        f["pkg_target_cfg"](pkg) == cfg_map[m["pkgTargetCfg"]],
        f["pkg_input_snap"](pkg) == snap_map[m["pkgInputSnap"]],
        f["active_cfg_snap"](cfg_map[m["targetCfg"]]) == snap_map[m["activeCfgSnap"]],
        f["pkg_snapshot_valid"](pkg, cfg_map[m["targetCfg"]]) == z3.BoolVal(m["pkgSnapValid"], ctx=b["ctx"]),
    ])

    # 5. EXT-05 (IR-generated formula)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    cfg_map = {3: c["Config"]["CFG_BL_03"], 4: c["Config"]["CFG_BL_04"]}
    pkg = c["CAEPackage"]["PKG_BL04_FRESH"]
    asn = c["Assertion"]["ASN_CAE_BL04_CALC"]
    holder = c["Entity"]["ACTOR_HumanChiefEngineer"]
    res["EXT-05"] = _check_sat(b["ctx"], [
        b["axioms"]["EXT-05"],
        f["promoted_to_calc"](pkg, asn, cfg_map[m["targetCfg"]]) == z3.BoolVal(m["promoted"], ctx=b["ctx"]),
        f["pkg_snapshot_valid"](pkg, cfg_map[m["targetCfg"]]) == z3.BoolVal(m["pkgSnapValid"], ctx=b["ctx"]),
        f["pkg_evidence_closed"](pkg) == z3.BoolVal(m["pkgEvidenceClosed"], ctx=b["ctx"]),
        f["pkg_margin_ok"](pkg) == z3.BoolVal(m["pkgMarginOk"], ctx=b["ctx"]),
        f["asn_value_role"](asn) == c["ValueRole"][m["asnRole"]],
        f["asn_config"](asn) == cfg_map[m["asnCfg"]],
        f["asn_authority_holder"](asn) == holder,
        f["is_human_governed_authority"](holder) == z3.BoolVal(m["holderIsHuman"], ctx=b["ctx"]),
        f["is_ai_or_tool"](holder) == z3.BoolVal(m["holderIsAiOrTool"], ctx=b["ctx"]),
    ])

    # 6. EXT-06 (IR-generated 4-node diamond formula)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    edge_flags = [
        ("E_2D_3D", m["e2d3dOk"]),
        ("E_3D_CAE_STOPPED", m["e3dCaeOk"]),
        ("E_2D_PROC", m["e2dProcOk"]),
        ("E_PROC_CAE", m["eProcCaeOk"]),
    ]
    c_ext06 = [
        b["axioms"]["EXT-06"],
        f["cae_node_in_potential_impact"] == z3.BoolVal(m["caeInPotImpact"], ctx=b["ctx"]),
    ]
    for ename, ok in edge_flags:
        ev = c["RelEdge"][ename]
        c_ext06.extend([
            f["edge_reachable"](ev) == z3.BoolVal(True, ctx=b["ctx"]),
            f["edge_typed"](ev) == z3.BoolVal(True, ctx=b["ctx"]),
            f["edge_ruled"](ev) == z3.BoolVal(True, ctx=b["ctx"]),
            f["edge_stopped"](ev) == z3.BoolVal(not ok, ctx=b["ctx"]),
        ])
    res["EXT-06"] = _check_sat(b["ctx"], c_ext06)

    # 7. EXT-07 (IR-generated GranMap formula with exact finite src/dst sets)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    gm = c["GranMap"]["GM_2D_3D_BL04"]
    all_ents = list(c["Entity"].values())
    src_pool = [c["Entity"]["REP_2D_PID_PUMP"], c["Entity"]["REP_3D_CAD_PUMP"]]
    dst_pool = [c["Entity"]["REP_3D_CAD_PUMP_2"], c["Entity"]["REP_CAE_NODE_PUMP"]]
    src_set = set(src_pool[:m["gmSrcCount"]])
    dst_set = set(dst_pool[:m["gmDstCount"]])
    if not m["gmDisjoint"] and src_set:
        dst_set.add(next(iter(src_set)))
    c_ext07 = [
        b["axioms"]["EXT-07"],
        f["gm_approved"](gm) == z3.BoolVal(m["gmApproved"], ctx=b["ctx"]),
        f["gm_card"](gm) == c["Cardinality"][m["gmCard"]],
        f["gm_ueo_scope"](gm) == c["Entity"]["UEO_SSC_001"],
        f["gm_cfg"](gm) == c["Config"]["CFG_BL_04"],
        f["is_ueo"](c["Entity"]["UEO_SSC_001"]) == z3.BoolVal(True, ctx=b["ctx"]),
        f["gm_authority"](gm) == c["Entity"]["ACTOR_HumanChiefEngineer"],
        f["is_human_governed_authority"](c["Entity"]["ACTOR_HumanChiefEngineer"]) == z3.BoolVal(m["gmHumanAuth"], ctx=b["ctx"]),
        f["is_ai_or_tool"](c["Entity"]["ACTOR_HumanChiefEngineer"]) == z3.BoolVal(not m["gmHumanAuth"], ctx=b["ctx"]),
        f["cross_rep_blocked"](c["Entity"]["UEO_SSC_001"], c["Config"]["CFG_BL_04"]) == z3.BoolVal(m["crossRepBlocked"], ctx=b["ctx"]),
    ]
    for ent in all_ents:
        c_ext07.append(f["gm_has_src"](gm, ent) == z3.BoolVal(ent in src_set, ctx=b["ctx"]))
        c_ext07.append(f["gm_has_dst"](gm, ent) == z3.BoolVal(ent in dst_set, ctx=b["ctx"]))
        if ent in src_set or ent in dst_set:
            c_ext07.append(f["is_representation"](ent) == z3.BoolVal(True, ctx=b["ctx"]))
            c_ext07.append(f["anchor_ueo"](ent) == (c["Entity"]["UEO_SSC_001"] if m["gmScopeAnchorOk"] else c["Entity"]["UEO_SSC_002"]))
            c_ext07.append(f["rep_cfg"](ent) == c["Config"]["CFG_BL_04"])
            flow_val = 510 if (ent in src_set or not m["gmParamMismatch"]) else 490
            c_ext07.append(f["rep_param_flow"](ent) == z3.IntVal(flow_val, ctx=b["ctx"]))
    res["EXT-07"] = _check_sat(b["ctx"], c_ext07)

    # 8. AX-02-OCCUPIES (IR-generated bidirectional occupies)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    u = c["Entity"]["UEO_SSC_001"]
    fp = c["Entity"]["FP_001"]
    res["AX-02-OCCUPIES"] = _check_sat(b["ctx"], [
        b["axioms"]["AX-02-OCCUPIES"],
        f["occupies"](u, fp) == z3.BoolVal(m["occupiesUFp"], ctx=b["ctx"]),
        f["fp_occupied_by"](fp, u) == z3.BoolVal(m["fpOccupiedByFpU"], ctx=b["ctx"]),
        f["is_ueo"](u) == z3.BoolVal(m["uIsUeo"], ctx=b["ctx"]),
        f["is_functional_position"](fp) == z3.BoolVal(m["fpIsFp"], ctx=b["ctx"]),
    ])

    # 9. AX-09-STATUS3 (IR-generated 3-constructor AssertionStatus3)
    b = fresh()
    f, c = b["funcs"], b["consts"]
    a = c["Assertion"]["ASN_CAE_BL03_HIST"]
    res["AX-09-STATUS3"] = _check_sat(b["ctx"], [
        b["axioms"]["AX-09-STATUS3"],
        f["asn_deleted"](a) == z3.BoolVal(m["asnDeletedFlag"], ctx=b["ctx"]),
        f["asn_status3"](a) == c["AssertionStatus3"][m["asnStatus3"]],
        f["asn_hist_queryable3"](a) == z3.BoolVal(m["asnHistQueryable3"], ctx=b["ctx"]),
    ])

    # 10. PROM-GATES (Strong Kleene non-empty gate conjunction in Z3)
    ctx_k = z3.Context()
    K3, k3_consts = z3.EnumSort("Kleene3", ["K3_T", "K3_F", "K3_U"], ctx=ctx_k)
    k3_map = {x.decl().name(): x for x in k3_consts}
    gates = m["promGates"]
    if len(gates) == 0:
        res["PROM-GATES"] = _check_sat(ctx_k, [z3.BoolVal(False, ctx=ctx_k)])
    else:
        g_vars = [z3.Const(f"g_{i}", K3) for i in range(len(gates))]
        c_k = [g_vars[i] == k3_map[gates[i]] for i in range(len(gates))]
        # Strong Kleene conjunction equals K3_T iff every gate equals K3_T
        c_k.append(z3.And(*[gv == k3_map["K3_T"] for gv in g_vars]))
        res["PROM-GATES"] = _check_sat(ctx_k, c_k)

    # 11. PROP-UNBLOCKED (full-prefix vertex + edge stop semantics in Z3)
    ctx_p = z3.Context()
    et = z3.Bool("edge_typed", ctx=ctx_p)
    su = z3.Bool("src_stopped", ctx=ctx_p)
    sv_ = z3.Bool("dst_stopped", ctx=ctx_p)
    se = z3.Bool("edge_stopped", ctx=ctx_p)
    eu = z3.Bool("edge_unblocked", ctx=ctx_p)
    res["PROP-UNBLOCKED"] = _check_sat(ctx_p, [
        eu == z3.And(et, z3.Not(su), z3.Not(sv_), z3.Not(se)),
        et == z3.BoolVal(m["edgeTyped"], ctx=ctx_p),
        su == z3.BoolVal(m["srcStopped"], ctx=ctx_p),
        sv_ == z3.BoolVal(m["dstStopped"], ctx=ctx_p),
        se == z3.BoolVal(m["edgeStopped"], ctx=ctx_p),
        eu == z3.BoolVal(m["edgeUnblocked"], ctx=ctx_p),
    ])

    return res


def main() -> int:
    t0 = time.perf_counter()
    ir = json.loads(IR_PATH.read_text(encoding="utf-8"))

    # 1. Run compiled Lean 4 Decidable evaluator
    proc = subprocess.run([str(LEAN_EXE)], capture_output=True, text=True, check=True)
    lean_results: Dict[str, Dict[str, bool]] = json.loads(proc.stdout)

    # 2. Run Z3 5.5.0 evaluator on identical 13 models
    z3_results: Dict[str, Dict[str, bool]] = {}
    for m in TEST_MODELS:
        z3_results[m["model_id"]] = eval_model_in_z3(ir, m)

    # 3. Cross-compare all (model, property) judgments
    comparisons: List[Dict[str, Any]] = []
    total = 0
    agreements = 0
    mismatches: List[Dict[str, Any]] = []

    for m in TEST_MODELS:
        mid = m["model_id"]
        l_row = lean_results[mid]
        z_row = z3_results[mid]
        assert set(l_row.keys()) == set(z_row.keys()), f"Key mismatch for {mid}"
        row_matches = True
        for prop in sorted(l_row.keys()):
            total += 1
            lv = l_row[prop]
            zv = z_row[prop]
            if lv == zv:
                agreements += 1
            else:
                row_matches = False
                mismatches.append({"model_id": mid, "property": prop, "lean4": lv, "z3": zv})
        comparisons.append({
            "model_id": mid,
            "lean4": l_row,
            "z3": z_row,
            "all_properties_match": row_matches,
        })

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    passed = (agreements == total) and (len(mismatches) == 0)

    report = {
        "ir_id": ir["ir_id"],
        "tcb_classification": ir["tcb_classification"],
        "status": ir["status"],
        "redlines": ir["redlines"],
        "z3_version": z3.get_version_string(),
        "models_tested": len(TEST_MODELS),
        "properties_per_model": len(lean_results["M01_POS_ALL_VALID"]),
        "total_judgments": total,
        "agreements": agreements,
        "mismatches_count": len(mismatches),
        "agreement_rate": f"{(100.0 * agreements / total):.2f}%",
        "elapsed_ms": elapsed_ms,
        "mismatches": mismatches,
        "comparisons": comparisons,
        "overall_passed": passed,
    }

    out_path = CROSS_DIR / "model_crosscheck_results.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    print(f"[UEOT-MODEL-CROSSCHECK] Models: {len(TEST_MODELS)} | Properties/Model: {report['properties_per_model']} | Total Judgments: {total}")
    print(f"[UEOT-MODEL-CROSSCHECK] Agreements: {agreements}/{total} ({report['agreement_rate']}) | Mismatches: {len(mismatches)} | Elapsed: {elapsed_ms} ms")
    for comp in comparisons:
        failed_props = [k for k, v in comp["lean4"].items() if not v]
        tag = "ALL_TRUE" if not failed_props else f"VIOLATED={failed_props}"
        print(f"  - {comp['model_id']}: match={comp['all_properties_match']} | {tag}")
    print(f"[UEOT-MODEL-CROSSCHECK] JSON written to: {out_path}")
    print(f"[UEOT-MODEL-CROSSCHECK] Overall: {'PASS' if passed else 'FAIL'}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
