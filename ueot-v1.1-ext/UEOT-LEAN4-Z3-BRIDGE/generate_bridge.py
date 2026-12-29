#!/usr/bin/env python3
"""
UEOT-V1.1-EXT Deterministic Dual-Target Mechanical Bridge Generator (M2)

Reads the single-source-of-truth declarative FOL AST IR (`ueot_axiom_ir.json`)
and deterministically emits:
  1. `lean_bridge/UEOTBridge/GeneratedSpec.lean`  (Lean 4.37.0 Prop specs + FOL axioms)
  2. `z3_bridge/ueot_generated_axioms.smt2`       (Standard SMT-LIB2 assertions)
  3. `z3_bridge/verify_z3_bridge.py`              (Executable Z3 5.5.0 verifier)

Determinism guarantee:
  No timestamps, random seeds, or environment-dependent paths are embedded in
  generated outputs. Repeated invocations on the same `ueot_axiom_ir.json`
  produce 100% byte-identical files.

Honesty / TCB boundary:
  `tcb_classification = PARTIALLY_MECHANIZED_SSOT_WITH_EXPLICIT_TCB`.
  This Python emitter itself is part of the explicit Trusted Computing Base
  (TCB); its outputs are downstream verified by Lean 4.37.0 equivalence proofs,
  Z3 5.5.0 bidirectional unsat equivalence checks, and dual-side finite model
  cross-checks.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

sys.dont_write_bytecode = True

BRIDGE_ROOT = Path(__file__).resolve().parent
IR_PATH = BRIDGE_ROOT / "ueot_axiom_ir.json"


# =============================================================================
# 1. AST -> SMT-LIB2 Compiler
# =============================================================================

def compile_ast_smt2(node: Dict[str, Any], sort_map: Dict[str, List[str]]) -> str:
    op = node["op"]
    if op == "var":
        return node["name"]
    if op == "const":
        return node["name"]
    if op == "int":
        v = int(node["value"])
        return str(v) if v >= 0 else f"(- {-v})"
    if op == "bool":
        return "true" if node["value"] else "false"
    if op == "app":
        fn = node["fn"]
        args = [compile_ast_smt2(a, sort_map) for a in node["args"]]
        if not args:
            return fn
        return f"({fn} {' '.join(args)})"
    if op == "not":
        return f"(not {compile_ast_smt2(node['arg'], sort_map)})"
    if op == "and":
        args = [compile_ast_smt2(a, sort_map) for a in node["args"]]
        if len(args) == 1:
            return args[0]
        return f"(and {' '.join(args)})"
    if op == "or":
        args = [compile_ast_smt2(a, sort_map) for a in node["args"]]
        if len(args) == 1:
            return args[0]
        return f"(or {' '.join(args)})"
    if op == "implies":
        return f"(=> {compile_ast_smt2(node['lhs'], sort_map)} {compile_ast_smt2(node['rhs'], sort_map)})"
    if op == "iff":
        return f"(= {compile_ast_smt2(node['lhs'], sort_map)} {compile_ast_smt2(node['rhs'], sort_map)})"
    if op == "eq":
        return f"(= {compile_ast_smt2(node['lhs'], sort_map)} {compile_ast_smt2(node['rhs'], sort_map)})"
    if op == "neq":
        return f"(not (= {compile_ast_smt2(node['lhs'], sort_map)} {compile_ast_smt2(node['rhs'], sort_map)}))"
    if op == "lt":
        return f"(< {compile_ast_smt2(node['lhs'], sort_map)} {compile_ast_smt2(node['rhs'], sort_map)})"
    if op == "le":
        return f"(<= {compile_ast_smt2(node['lhs'], sort_map)} {compile_ast_smt2(node['rhs'], sort_map)})"
    if op == "ge":
        return f"(>= {compile_ast_smt2(node['lhs'], sort_map)} {compile_ast_smt2(node['rhs'], sort_map)})"
    if op == "gt":
        return f"(> {compile_ast_smt2(node['lhs'], sort_map)} {compile_ast_smt2(node['rhs'], sort_map)})"
    if op == "forall":
        binders = " ".join(f"({v} {s})" for v, s in node["vars"])
        return f"(forall ({binders}) {compile_ast_smt2(node['body'], sort_map)})"
    if op == "exists":
        binders = " ".join(f"({v} {s})" for v, s in node["vars"])
        return f"(exists ({binders}) {compile_ast_smt2(node['body'], sort_map)})"
    if op == "count_finite":
        pred = node["pred"]
        fixed = [compile_ast_smt2(a, sort_map) for a in node["fixed_args"]]
        dom_elems = sort_map[node["domain"]]
        terms = [f"(ite ({pred} {' '.join(fixed)} {elem}) 1 0)" for elem in dom_elems]
        return f"(+ {' '.join(terms)})"
    if op == "forall_finite":
        var_name, dom_name = node["var"]
        dom_elems = sort_map[dom_name]
        expanded = []
        for elem in dom_elems:
            inst = _subst_var(node["body"], var_name, {"op": "const", "sort": dom_name, "name": elem})
            expanded.append(compile_ast_smt2(inst, sort_map))
        return f"(and {' '.join(expanded)})"
    raise ValueError(f"Unsupported AST op for SMT-LIB2: {op}")


def _subst_var(node: Any, var_name: str, replacement: Dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if node.get("op") == "var" and node.get("name") == var_name:
            return replacement
        return {k: _subst_var(v, var_name, replacement) for k, v in node.items()}
    if isinstance(node, list):
        return [_subst_var(x, var_name, replacement) for x in node]
    return node


def emit_smt2(ir: Dict[str, Any], ir_sha256: str) -> str:
    sort_map = {s["name"]: s["constructors"] for s in ir["sorts"]}
    lines: List[str] = [
        "; =============================================================================",
        "; AUTO-GENERATED BY generate_bridge.py FROM ueot_axiom_ir.json (DO NOT EDIT)",
        f"; IR ID: {ir['ir_id']}",
        f"; IR SHA-256: {ir_sha256}",
        f"; TCB Classification: {ir['tcb_classification']}",
        "; =============================================================================",
        "(set-logic ALL)",
        "",
        "; --- Enum Datatype Sorts ---",
    ]
    for s in ir["sorts"]:
        ctors = " ".join(f"({c})" for c in s["constructors"])
        lines.append(f"; Domain annotation: {s['domain_annotation']}")
        lines.append(f"(declare-datatypes (({s['name']} 0)) (({ctors})))")
    lines.append("")
    lines.append("; --- Function & Predicate Declarations ---")
    for fn in ir["functions"]:
        params = " ".join(fn["params"])
        lines.append(f"(declare-fun {fn['name']} ({params}) {fn['ret']})")
    lines.append("")
    lines.append("; --- Declarative FOL Axioms (AX-01..12, EXT-01..07, AX-02-OCCUPIES, AX-09-STATUS3) ---")
    for ax in ir["fol_axioms"]:
        smt_expr = compile_ast_smt2(ax["formula"], sort_map)
        lines.append(f"; [{ax['id']}] ({ax['scope']}) {ax['description']}")
        lines.append(f"(assert (! {smt_expr} :named {ax['id']}))")
    lines.append("")
    return "\n".join(lines)


# =============================================================================
# 2. AST -> Lean 4 Compiler
# =============================================================================

def compile_ast_lean(node: Dict[str, Any], env_prefix: str = "") -> str:
    op = node["op"]
    if op == "raw":
        return f"({node['code']})"
    if op == "var":
        return node["name"]
    if op == "const":
        return f"{node['sort']}.{node['name']}"
    if op == "int":
        return str(int(node["value"]))
    if op == "bool":
        return "true" if node["value"] else "false"
    if op == "app":
        fn = node["fn"]
        if env_prefix and "." not in fn:
            fn = f"{env_prefix}.{fn}"
        args = [compile_ast_lean(a, env_prefix) for a in node["args"]]
        if not args:
            return fn
        return f"({fn} {' '.join(args)})"
    if op == "not":
        return f"(¬ {compile_ast_lean(node['arg'], env_prefix)})"
    if op == "and":
        parts = [compile_ast_lean(a, env_prefix) for a in node["args"]]
        return "(" + " ∧ ".join(parts) + ")"
    if op == "or":
        parts = [compile_ast_lean(a, env_prefix) for a in node["args"]]
        return "(" + " ∨ ".join(parts) + ")"
    if op == "implies":
        return f"({compile_ast_lean(node['lhs'], env_prefix)} → {compile_ast_lean(node['rhs'], env_prefix)})"
    if op == "iff":
        return f"({compile_ast_lean(node['lhs'], env_prefix)} ↔ {compile_ast_lean(node['rhs'], env_prefix)})"
    if op == "eq":
        return f"({compile_ast_lean(node['lhs'], env_prefix)} = {compile_ast_lean(node['rhs'], env_prefix)})"
    if op == "neq":
        return f"({compile_ast_lean(node['lhs'], env_prefix)} ≠ {compile_ast_lean(node['rhs'], env_prefix)})"
    if op == "lt":
        return f"({compile_ast_lean(node['lhs'], env_prefix)} < {compile_ast_lean(node['rhs'], env_prefix)})"
    if op == "le":
        return f"({compile_ast_lean(node['lhs'], env_prefix)} ≤ {compile_ast_lean(node['rhs'], env_prefix)})"
    if op == "ge":
        return f"({compile_ast_lean(node['lhs'], env_prefix)} ≥ {compile_ast_lean(node['rhs'], env_prefix)})"
    if op == "gt":
        return f"({compile_ast_lean(node['lhs'], env_prefix)} > {compile_ast_lean(node['rhs'], env_prefix)})"
    if op == "mem":
        return f"({compile_ast_lean(node['elem'], env_prefix)} ∈ {compile_ast_lean(node['list'], env_prefix)})"
    if op == "forall":
        binders = " ".join(f"({v} : {s})" for v, s in node["vars"])
        return f"(∀ {binders}, {compile_ast_lean(node['body'], env_prefix)})"
    if op == "exists":
        binders = " ".join(f"({v} : {s})" for v, s in node["vars"])
        return f"(∃ {binders}, {compile_ast_lean(node['body'], env_prefix)})"
    raise ValueError(f"Unsupported AST op for Lean 4: {op}")


def emit_lean_generated_spec(ir: Dict[str, Any], ir_sha256: str) -> str:
    lines: List[str] = [
        "import UEOT.Core",
        "import UEOT.GranMap",
        "import UEOT.Promotion",
        "import UEOT.Propagation",
        "",
        "/-!",
        "# AUTO-GENERATED BY `generate_bridge.py` FROM `ueot_axiom_ir.json` (DO NOT EDIT)",
        "",
        f"- IR ID: `{ir['ir_id']}`",
        f"- IR SHA-256: `{ir_sha256}`",
        f"- TCB Classification: `{ir['tcb_classification']}`",
        "-/",
        "",
        "namespace UEOTBridge.Generated",
        "",
        "/-! ## Part 1: Unbounded Polymorphic Lean 4 Specifications Compiled from SSOT IR AST -/",
        "",
    ]
    for spec in ir["lean_unbounded_specs"]:
        sid = spec["id"]
        tparams = spec["type_params"]
        tparam_str = f" {{{' '.join(tparams)} : Type}}" if tparams else ""
        params_str = " ".join(f"({p} : {ty})" for p, ty in spec["params"])
        body = compile_ast_lean(spec["formula"], env_prefix="")
        lines.append(f"/-- Generated from SSOT IR `{spec['axiom_ref']}` -> `{sid}`. -/")
        lines.append(f"def {sid}{tparam_str} {params_str} : {spec['ret']} :=")
        lines.append(f"  {body}")
        lines.append("")

    # Part 2: Direct FOL-Layer Mirror of Z3 Sorts & Key FOL Axioms (same AST as SMT-LIB2!)
    lines.extend([
        "/-! ## Part 2: Direct FOL-Layer Mirror Compiled from the Identical `fol_axioms` AST as SMT-LIB2 -/",
        "",
        "inductive ValueRole where",
        "  | VR_REQUIRED | VR_DESIGN | VR_CALCULATED | VR_TESTED",
        "  deriving DecidableEq, Repr",
        "",
        "inductive LifecycleStatus where",
        "  | ST_ACTIVE | ST_SUPERSEDED",
        "  deriving DecidableEq, Repr",
        "",
        "inductive AssertionStatus3 where",
        "  | AS3_ACTIVE | AS3_SUPERSEDED | AS3_DELETED",
        "  deriving DecidableEq, Repr",
        "",
        "inductive RelEdge where",
        "  | E_2D_3D | E_3D_CAE_STOPPED | E_2D_PROC | E_PROC_CAE",
        "  deriving DecidableEq, Repr",
        "",
        "structure FOLEnv (Entity Config Snapshot Assertion CAEPackage : Type) where",
        "  is_ueo : Entity → Prop",
        "  is_functional_position : Entity → Prop",
        "  is_representation : Entity → Prop",
        "  is_rep_2d : Entity → Prop",
        "  is_rep_3d : Entity → Prop",
        "  is_rep_cae : Entity → Prop",
        "  is_human_governed_authority : Entity → Prop",
        "  is_ai_or_tool : Entity → Prop",
        "  anchor_ueo : Entity → Entity",
        "  rep_cfg : Entity → Config",
        "  rep_param_flow : Entity → Int",
        "  cross_rep_blocked : Entity → Config → Prop",
        "  occupies : Entity → Entity → Prop",
        "  fp_occupied_by : Entity → Entity → Prop",
        "  asn_subject : Assertion → Entity",
        "  asn_config : Assertion → Config",
        "  asn_value_role : Assertion → ValueRole",
        "  asn_authority_holder : Assertion → Entity",
        "  asn_deleted : Assertion → Prop",
        "  asn_status3 : Assertion → AssertionStatus3",
        "  asn_hist_queryable3 : Assertion → Prop",
        "  active_cfg_snap : Config → Snapshot",
        "  pkg_rep_cae : CAEPackage → Entity",
        "  pkg_target_cfg : CAEPackage → Config",
        "  pkg_input_snap : CAEPackage → Snapshot",
        "  pkg_evidence_closed : CAEPackage → Prop",
        "  pkg_margin_ok : CAEPackage → Prop",
        "  pkg_snapshot_valid : CAEPackage → Config → Prop",
        "  promoted_to_calc : CAEPackage → Assertion → Config → Prop",
        "  edge_reachable : RelEdge → Prop",
        "  edge_typed : RelEdge → Prop",
        "  edge_ruled : RelEdge → Prop",
        "  edge_stopped : RelEdge → Prop",
        "  cae_node_in_potential_impact : Prop",
        "",
    ])

    fol_mirror_ids = [
        "AX-02-OCCUPIES",
        "AX-09-STATUS3",
        "EXT-01",
        "EXT-02",
        "EXT-03",
        "EXT-04",
        "EXT-05",
        "EXT-06",
    ]
    ax_by_id = {ax["id"]: ax for ax in ir["fol_axioms"]}
    for aid in fol_mirror_ids:
        ax = ax_by_id[aid]
        lean_id = "fol_" + aid.replace("-", "_")
        body = compile_ast_lean(ax["formula"], env_prefix="env")
        lines.append(f"/-- Direct FOL-layer compilation of `{aid}` from the exact same AST node as SMT-LIB2. -/")
        lines.append(
            f"def {lean_id} {{Entity Config Snapshot Assertion CAEPackage : Type}} "
            f"(env : FOLEnv Entity Config Snapshot Assertion CAEPackage) : Prop :="
        )
        lines.append(f"  {body}")
        lines.append("")

    lines.append("end UEOTBridge.Generated")
    lines.append("")
    return "\n".join(lines)


# =============================================================================
# 3. Emit Z3 5.5.0 Executable Verifier (`z3_bridge/verify_z3_bridge.py`)
# =============================================================================

VERIFY_Z3_TEMPLATE = '''#!/usr/bin/env python3
"""
AUTO-GENERATED BY generate_bridge.py FROM ueot_axiom_ir.json (DO NOT EDIT)
IR ID: __IR_ID__
IR SHA-256: __IR_SHA256__
TCB Classification: __TCB_CLASSIFICATION__

Executes:
  1. SMT-LIB2 syntax & satisfiability check on `ueot_generated_axioms.smt2`.
  2. Bidirectional semantic equivalence in Z3 5.5.0 between IR-generated axioms
     and handwritten CAE R3 axioms (`AX-01..12`, `EXT-01..07`, plus joint
     conjunction): verifies both `(Generated ∧ ¬Handwritten)` and
     `(¬Generated ∧ Handwritten)` are `unsat`.
  3. Bridge extension checks (`AX-02-OCCUPIES` bidirectional `occupies` and
     `AX-09-STATUS3` 3-constructor `AssertionStatus3` non-vacuity).
  4. Full generated-axiom verification suite: Joint Consistency + Pump Witness
     (`sat`), `V-01..V-09` (`unsat` 9/9), and `EXT-01..EXT-07` ablation (`sat` 7/7,
     including `EXT-07` secondary `V-09`).
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.dont_write_bytecode = True

import z3

Z3_BRIDGE_DIR = Path(__file__).resolve().parent
BRIDGE_ROOT = Z3_BRIDGE_DIR.parent
IR_PATH = BRIDGE_ROOT / "ueot_axiom_ir.json"
SMT2_PATH = Z3_BRIDGE_DIR / "ueot_generated_axioms.smt2"
CAE_R3_SCRIPT = BRIDGE_ROOT.parent / "UEOT-DATA-BASE-2D3D-CAE-R3" / "run_2d3d_cae_z3_check.py"


def load_ir() -> Dict[str, Any]:
    return json.loads(IR_PATH.read_text(encoding="utf-8"))


def _subst_var(node: Any, var_name: str, replacement: Dict[str, Any]) -> Any:
    if isinstance(node, dict):
        if node.get("op") == "var" and node.get("name") == var_name:
            return replacement
        return {k: _subst_var(v, var_name, replacement) for k, v in node.items()}
    if isinstance(node, list):
        return [_subst_var(x, var_name, replacement) for x in node]
    return node


def compile_ast_to_z3(
    node: Dict[str, Any],
    ctx: z3.Context,
    sorts: Dict[str, z3.SortRef],
    consts: Dict[str, Dict[str, z3.ExprRef]],
    funcs: Dict[str, Any],
    env: Dict[str, z3.ExprRef],
) -> Any:
    op = node["op"]
    if op == "var":
        return env[node["name"]]
    if op == "const":
        return consts[node["sort"]][node["name"]]
    if op == "int":
        return z3.IntVal(int(node["value"]), ctx=ctx)
    if op == "bool":
        return z3.BoolVal(bool(node["value"]), ctx=ctx)
    if op == "app":
        fn = funcs[node["fn"]]
        args = [compile_ast_to_z3(a, ctx, sorts, consts, funcs, env) for a in node["args"]]
        if not args:
            return fn
        return fn(*args)
    if op == "not":
        return z3.Not(compile_ast_to_z3(node["arg"], ctx, sorts, consts, funcs, env))
    if op == "and":
        return z3.And(*[compile_ast_to_z3(a, ctx, sorts, consts, funcs, env) for a in node["args"]])
    if op == "or":
        return z3.Or(*[compile_ast_to_z3(a, ctx, sorts, consts, funcs, env) for a in node["args"]])
    if op == "implies":
        return z3.Implies(
            compile_ast_to_z3(node["lhs"], ctx, sorts, consts, funcs, env),
            compile_ast_to_z3(node["rhs"], ctx, sorts, consts, funcs, env),
        )
    if op in ("iff", "eq"):
        return compile_ast_to_z3(node["lhs"], ctx, sorts, consts, funcs, env) == compile_ast_to_z3(
            node["rhs"], ctx, sorts, consts, funcs, env
        )
    if op == "neq":
        return compile_ast_to_z3(node["lhs"], ctx, sorts, consts, funcs, env) != compile_ast_to_z3(
            node["rhs"], ctx, sorts, consts, funcs, env
        )
    if op == "lt":
        return compile_ast_to_z3(node["lhs"], ctx, sorts, consts, funcs, env) < compile_ast_to_z3(
            node["rhs"], ctx, sorts, consts, funcs, env
        )
    if op == "le":
        return compile_ast_to_z3(node["lhs"], ctx, sorts, consts, funcs, env) <= compile_ast_to_z3(
            node["rhs"], ctx, sorts, consts, funcs, env
        )
    if op == "ge":
        return compile_ast_to_z3(node["lhs"], ctx, sorts, consts, funcs, env) >= compile_ast_to_z3(
            node["rhs"], ctx, sorts, consts, funcs, env
        )
    if op == "gt":
        return compile_ast_to_z3(node["lhs"], ctx, sorts, consts, funcs, env) > compile_ast_to_z3(
            node["rhs"], ctx, sorts, consts, funcs, env
        )
    if op in ("forall", "exists"):
        new_env = dict(env)
        bvars = []
        for vname, sname in node["vars"]:
            sv = z3.Const(vname, sorts[sname])
            new_env[vname] = sv
            bvars.append(sv)
        body = compile_ast_to_z3(node["body"], ctx, sorts, consts, funcs, new_env)
        return z3.ForAll(bvars, body) if op == "forall" else z3.Exists(bvars, body)
    if op == "count_finite":
        pred = funcs[node["pred"]]
        fixed = [compile_ast_to_z3(a, ctx, sorts, consts, funcs, env) for a in node["fixed_args"]]
        dom_elems = list(consts[node["domain"]].values())
        return z3.Sum([z3.If(pred(*fixed, elem), 1, 0, ctx=ctx) for elem in dom_elems])
    if op == "forall_finite":
        var_name, dom_name = node["var"]
        terms = []
        for cname in consts[dom_name].keys():
            inst = _subst_var(node["body"], var_name, {"op": "const", "sort": dom_name, "name": cname})
            terms.append(compile_ast_to_z3(inst, ctx, sorts, consts, funcs, env))
        return z3.And(*terms)
    raise ValueError(f"Unsupported AST op: {op}")


def build_from_ir(ir: Dict[str, Any], ctx: z3.Context | None = None) -> Dict[str, Any]:
    if ctx is None:
        ctx = z3.Context()
    sorts: Dict[str, z3.SortRef] = {"Bool": z3.BoolSort(ctx=ctx), "Int": z3.IntSort(ctx=ctx)}
    consts: Dict[str, Dict[str, z3.ExprRef]] = {}
    for s in ir["sorts"]:
        sort_ref, c_list = z3.EnumSort(s["name"], s["constructors"], ctx=ctx)
        sorts[s["name"]] = sort_ref
        consts[s["name"]] = {c.decl().name(): c for c in c_list}
    funcs: Dict[str, Any] = {}
    for fn in ir["functions"]:
        if not fn["params"]:
            if fn["ret"] == "Bool":
                funcs[fn["name"]] = z3.Bool(fn["name"], ctx=ctx)
            else:
                funcs[fn["name"]] = z3.Const(fn["name"], sorts[fn["ret"]])
        else:
            sig = [sorts[p] for p in fn["params"]] + [sorts[fn["ret"]]]
            funcs[fn["name"]] = z3.Function(fn["name"], *sig)

    axioms: Dict[str, z3.BoolRef] = {}
    axiom_scopes: Dict[str, str] = {}
    for ax in ir["fol_axioms"]:
        axioms[ax["id"]] = compile_ast_to_z3(ax["formula"], ctx, sorts, consts, funcs, {})
        axiom_scopes[ax["id"]] = ax["scope"]

    violations: List[Tuple[str, str, z3.BoolRef]] = []
    for v in ir["violations"]:
        sk_env = {sname: z3.Const(sname, sorts[ssort]) for sname, ssort in v["skolems"]}
        vexpr = compile_ast_to_z3(v["formula"], ctx, sorts, consts, funcs, sk_env)
        violations.append((v["id"], v["description"], vexpr))

    return {
        "ctx": ctx,
        "sorts": sorts,
        "consts": consts,
        "funcs": funcs,
        "axioms": axioms,
        "axiom_scopes": axiom_scopes,
        "violations": violations,
    }


def _collect_decls(expr: z3.ExprRef, out_funcs: Dict[str, Any], out_sorts: Dict[str, z3.SortRef]) -> None:
    if z3.is_quantifier(expr):
        for i in range(expr.num_vars()):
            vs = expr.var_sort(i)
            out_sorts[str(vs)] = vs
        _collect_decls(expr.body(), out_funcs, out_sorts)
        return
    if z3.is_app(expr):
        decl = expr.decl()
        name = decl.name()
        if decl.kind() == z3.Z3_OP_UNINTERPRETED:
            if decl.arity() == 0:
                out_funcs[name] = expr
            else:
                out_funcs[name] = decl
        s = expr.sort()
        out_sorts[str(s)] = s
        for ch in expr.children():
            _collect_decls(ch, out_funcs, out_sorts)


def check_bidirectional_equivalence_against_cae_r3(ir: Dict[str, Any]) -> Dict[str, Any]:
    """Import handwritten CAE R3 model (read-only, no bytecode) and prove bidirectional unsat."""
    spec = importlib.util.spec_from_file_location("cae_r3_readonly", str(CAE_R3_SCRIPT))
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    hw_bundle = mod.build_extended_model(fault_inject=False)
    ctx = hw_bundle["ctx"]
    hw_axioms: Dict[str, z3.BoolRef] = hw_bundle["axioms"]

    # Extract exact sort & function declarations from handwritten model's context
    sorts: Dict[str, z3.SortRef] = {"Bool": z3.BoolSort(ctx=ctx), "Int": z3.IntSort(ctx=ctx)}
    funcs: Dict[str, Any] = {}
    for expr in hw_axioms.values():
        _collect_decls(expr, funcs, sorts)
    for wf in hw_bundle["witness_facts"]:
        _collect_decls(wf, funcs, sorts)

    # Extract enum constants by sort
    consts: Dict[str, Dict[str, z3.ExprRef]] = {}
    for s in ir["sorts"]:
        sname = s["name"]
        if sname in sorts and isinstance(sorts[sname], z3.DatatypeSortRef):
            dt = sorts[sname]
            consts[sname] = {dt.constructor(i).name(): dt.constructor(i)() for i in range(dt.num_constructors())}

    per_axiom: List[Dict[str, Any]] = []
    gen_exprs: List[z3.BoolRef] = []
    hw_exprs: List[z3.BoolRef] = []

    for ax in ir["fol_axioms"]:
        if ax["scope"] not in ("cae_r3_core", "cae_r3_ext"):
            continue
        aid = ax["id"]
        gen_expr = compile_ast_to_z3(ax["formula"], ctx, sorts, consts, funcs, {})
        hw_expr = hw_axioms[aid]
        gen_exprs.append(gen_expr)
        hw_exprs.append(hw_expr)

        s_fwd = z3.Solver(ctx=ctx)
        s_fwd.add(gen_expr, z3.Not(hw_expr))
        res_fwd = str(s_fwd.check())

        s_bwd = z3.Solver(ctx=ctx)
        s_bwd.add(z3.Not(gen_expr), hw_expr)
        res_bwd = str(s_bwd.check())

        per_axiom.append({
            "axiom_id": aid,
            "scope": ax["scope"],
            "gen_and_not_hw": res_fwd,
            "not_gen_and_hw": res_bwd,
            "equivalent": (res_fwd == "unsat" and res_bwd == "unsat"),
        })

    # Joint conjunction bidirectional check
    s_j_fwd = z3.Solver(ctx=ctx)
    s_j_fwd.add(z3.And(*gen_exprs), z3.Not(z3.And(*hw_exprs)))
    j_fwd = str(s_j_fwd.check())

    s_j_bwd = z3.Solver(ctx=ctx)
    s_j_bwd.add(z3.Not(z3.And(*gen_exprs)), z3.And(*hw_exprs))
    j_bwd = str(s_j_bwd.check())

    all_eq = all(r["equivalent"] for r in per_axiom) and j_fwd == "unsat" and j_bwd == "unsat"
    return {
        "axioms_checked": len(per_axiom),
        "axioms_equivalent": sum(1 for r in per_axiom if r["equivalent"]),
        "joint_conjunction_gen_and_not_hw": j_fwd,
        "joint_conjunction_not_gen_and_hw": j_bwd,
        "all_equivalent": all_eq,
        "per_axiom": per_axiom,
    }


def check_smt2_file_and_extensions(ir: Dict[str, Any]) -> Dict[str, Any]:
    ctx = z3.Context()
    parsed = z3.parse_smt2_file(str(SMT2_PATH), ctx=ctx)
    sv = z3.Solver(ctx=ctx)
    sv.add(parsed)
    smt2_sat = str(sv.check())

    # Bridge extensions: AX-02-OCCUPIES & AX-09-STATUS3 non-vacuity checks
    b = build_from_ir(ir)
    bctx = b["ctx"]
    f = b["funcs"]
    c = b["consts"]
    ax = b["axioms"]

    # 1) AX-02-OCCUPIES: occupies(u, fp) ∧ ¬fp_occupied_by(fp, u) must be unsat
    u = z3.Const("u_chk", b["sorts"]["Entity"])
    fp = z3.Const("fp_chk", b["sorts"]["Entity"])
    s_occ = z3.Solver(ctx=bctx)
    s_occ.add(ax["AX-02-OCCUPIES"], f["occupies"](u, fp), z3.Not(f["fp_occupied_by"](fp, u)))
    occ_bidir_unsat = str(s_occ.check())

    # 2) AX-09-STATUS3: AS3_DELETED ∧ asn_hist_queryable3 must be unsat
    a_chk = z3.Const("a_chk", b["sorts"]["Assertion"])
    s_st3 = z3.Solver(ctx=bctx)
    s_st3.add(
        ax["AX-09-STATUS3"],
        f["asn_status3"](a_chk) == c["AssertionStatus3"]["AS3_DELETED"],
        f["asn_hist_queryable3"](a_chk),
    )
    st3_del_unsat = str(s_st3.check())

    # 3) AX-09-STATUS3 non-vacuity: ¬asn_deleted ∧ AS3_DELETED ∧ ¬asn_hist_queryable3 must be sat
    s_nv = z3.Solver(ctx=bctx)
    s_nv.add(
        ax["AX-09-STATUS3"],
        z3.Not(f["asn_deleted"](a_chk)),
        f["asn_status3"](a_chk) == c["AssertionStatus3"]["AS3_DELETED"],
        z3.Not(f["asn_hist_queryable3"](a_chk)),
    )
    st3_nonvac_sat = str(s_nv.check())

    return {
        "smt2_assertion_count": len(parsed),
        "smt2_satisfiability": smt2_sat,
        "ax02_occupies_bidir_violation": occ_bidir_unsat,
        "ax09_status3_deleted_queryable_violation": st3_del_unsat,
        "ax09_status3_non_vacuity_witness": st3_nonvac_sat,
        "passed": (
            smt2_sat == "sat"
            and occ_bidir_unsat == "unsat"
            and st3_del_unsat == "unsat"
            and st3_nonvac_sat == "sat"
        ),
    }


def run_generated_v01_v09_and_ablation(ir: Dict[str, Any]) -> Dict[str, Any]:
    """Run Joint Consistency, V-01..V-09, and EXT-01..EXT-07 7/7 ablation purely on IR-generated axioms."""
    b = build_from_ir(ir)
    ctx = b["ctx"]
    axioms = b["axioms"]
    violations = b["violations"]

    # Joint consistency check over all 21 generated axioms
    s_sat = z3.Solver(ctx=ctx)
    s_sat.set("smt.macro_finder", True)
    for aid, expr in axioms.items():
        s_sat.assert_and_track(expr, aid)
    joint_sat = str(s_sat.check())

    # V-01..V-09 on generated CAE R3 axioms (19 axioms: AX-01..12 + EXT-01..07)
    cae_axiom_ids = [ax["id"] for ax in ir["fol_axioms"] if ax["scope"] in ("cae_r3_core", "cae_r3_ext")]
    v_results: List[Dict[str, Any]] = []
    for vid, desc, vexpr in violations:
        sv = z3.Solver(ctx=ctx)
        sv.set("smt.macro_finder", True)
        for aid in cae_axiom_ids:
            sv.assert_and_track(axioms[aid], aid)
        sv.assert_and_track(vexpr, f"VIOLATION_{vid}")
        res = str(sv.check())
        core = sorted(str(x) for x in sv.unsat_core()) if res == "unsat" else []
        v_results.append({
            "id": vid,
            "description": desc,
            "expected": "unsat",
            "actual": res,
            "unsat_core": core,
            "passed": res == "unsat",
        })

    # EXT-01..EXT-07 7/7 ablation on generated axioms
    ablation_results: List[Dict[str, Any]] = []
    for ab in ir["ablation_targets"]:
        drop_ax = ab["drop"]
        target_v = ab["target"]
        b_ab = build_from_ir(ir)
        v_map = {vid: vexpr for vid, _, vexpr in b_ab["violations"]}
        sv = z3.Solver(ctx=b_ab["ctx"])
        sv.set("smt.macro_finder", True)
        for aid in cae_axiom_ids:
            if aid == drop_ax:
                continue
            sv.add(b_ab["axioms"][aid])
        sv.add(v_map[target_v])
        res = str(sv.check())
        entry: Dict[str, Any] = {
            "dropped_axiom": drop_ax,
            "target_violation": target_v,
            "expected": "sat",
            "actual": res,
            "passed": res == "sat",
        }
        if "secondary_target" in ab:
            sec_v = ab["secondary_target"]
            b_sec = build_from_ir(ir)
            v_map2 = {vid: vexpr for vid, _, vexpr in b_sec["violations"]}
            sv2 = z3.Solver(ctx=b_sec["ctx"])
            sv2.set("smt.macro_finder", True)
            for aid in cae_axiom_ids:
                if aid == drop_ax:
                    continue
                sv2.add(b_sec["axioms"][aid])
            sv2.add(v_map2[sec_v])
            res2 = str(sv2.check())
            entry["secondary_target_violation"] = sec_v
            entry["secondary_actual"] = res2
            entry["passed"] = (res == "sat") and (res2 == "sat")
        ablation_results.append(entry)

    return {
        "joint_consistency_all_21_axioms": joint_sat,
        "violations_passed": sum(1 for v in v_results if v["passed"]),
        "violations_total": len(v_results),
        "violations": v_results,
        "ablation_passed": sum(1 for a in ablation_results if a["passed"]),
        "ablation_total": len(ablation_results),
        "ablation": ablation_results,
        "all_passed": (
            joint_sat == "sat"
            and all(v["passed"] for v in v_results)
            and all(a["passed"] for a in ablation_results)
        ),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT Z3 5.5.0 Mechanical Bridge Verifier")
    parser.add_argument("--json", dest="json_out", default=str(Z3_BRIDGE_DIR / "z3_bridge_results.json"))
    args = parser.parse_args()

    t0 = time.perf_counter()
    ir = load_ir()

    smt2_ext = check_smt2_file_and_extensions(ir)
    equiv = check_bidirectional_equivalence_against_cae_r3(ir)
    gen_suite = run_generated_v01_v09_and_ablation(ir)

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    overall_ok = smt2_ext["passed"] and equiv["all_equivalent"] and gen_suite["all_passed"]

    report = {
        "ir_id": ir["ir_id"],
        "tcb_classification": ir["tcb_classification"],
        "status": ir["status"],
        "redlines": ir["redlines"],
        "z3_version": z3.get_version_string(),
        "elapsed_ms": elapsed_ms,
        "smt2_and_bridge_extensions": smt2_ext,
        "bidirectional_equivalence_vs_cae_r3": equiv,
        "generated_axiom_suite": gen_suite,
        "overall_passed": overall_ok,
    }

    out_path = Path(args.json_out)
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\\n", encoding="utf-8")

    print(f"[UEOT-Z3-BRIDGE] Z3 Version: {report['z3_version']} | elapsed {elapsed_ms} ms")
    print(f"  1) SMT-LIB2 file ({smt2_ext['smt2_assertion_count']} assertions): {smt2_ext['smt2_satisfiability']} | AX-02-OCCUPIES={smt2_ext['ax02_occupies_bidir_violation']} | AX-09-STATUS3={smt2_ext['ax09_status3_deleted_queryable_violation']} / nonvac={smt2_ext['ax09_status3_non_vacuity_witness']}")
    print(f"  2) Bidirectional Equivalence vs CAE R3: {equiv['axioms_equivalent']}/{equiv['axioms_checked']} axioms unsat/unsat | joint={equiv['joint_conjunction_gen_and_not_hw']}/{equiv['joint_conjunction_not_gen_and_hw']}")
    print(f"  3) Generated Axioms Suite: joint={gen_suite['joint_consistency_all_21_axioms']} | V-01..V-09={gen_suite['violations_passed']}/{gen_suite['violations_total']} unsat | Ablation={gen_suite['ablation_passed']}/{gen_suite['ablation_total']} sat")
    print(f"  4) JSON written to: {out_path}")
    print(f"[UEOT-Z3-BRIDGE] Overall: {'PASS' if overall_ok else 'FAIL'}")
    return 0 if overall_ok else 1


if __name__ == "__main__":
    sys.exit(main())
'''


def emit_verify_z3_bridge(ir: Dict[str, Any], ir_sha256: str) -> str:
    return (
        VERIFY_Z3_TEMPLATE
        .replace("__IR_ID__", ir["ir_id"])
        .replace("__IR_SHA256__", ir_sha256)
        .replace("__TCB_CLASSIFICATION__", ir["tcb_classification"])
    )


def generate_all(verify_determinism: bool = False) -> Dict[str, str]:
    ir_bytes = IR_PATH.read_bytes()
    ir_sha256 = hashlib.sha256(ir_bytes).hexdigest()
    ir = json.loads(ir_bytes.decode("utf-8"))

    outputs = {
        "lean_bridge/UEOTBridge/GeneratedSpec.lean": emit_lean_generated_spec(ir, ir_sha256),
        "z3_bridge/ueot_generated_axioms.smt2": emit_smt2(ir, ir_sha256),
        "z3_bridge/verify_z3_bridge.py": emit_verify_z3_bridge(ir, ir_sha256),
    }

    hashes_pass1: Dict[str, str] = {}
    for rel, content in outputs.items():
        p = BRIDGE_ROOT / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        hashes_pass1[rel] = hashlib.sha256(p.read_bytes()).hexdigest()

    if verify_determinism:
        outputs_pass2 = {
            "lean_bridge/UEOTBridge/GeneratedSpec.lean": emit_lean_generated_spec(ir, ir_sha256),
            "z3_bridge/ueot_generated_axioms.smt2": emit_smt2(ir, ir_sha256),
            "z3_bridge/verify_z3_bridge.py": emit_verify_z3_bridge(ir, ir_sha256),
        }
        for rel, content2 in outputs_pass2.items():
            h2 = hashlib.sha256(content2.encode("utf-8")).hexdigest()
            if h2 != hashes_pass1[rel]:
                raise RuntimeError(f"Non-deterministic output detected for {rel}: {hashes_pass1[rel]} != {h2}")
            print(f"[DETERMINISM OK] {rel}: sha256={h2} (pass1 == pass2)")

    return hashes_pass1


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT-V1.1-EXT Deterministic Dual-Target Bridge Generator")
    parser.add_argument("--verify-determinism", action="store_true", help="Run twice and verify 100% byte-identical output")
    args = parser.parse_args()
    hashes = generate_all(verify_determinism=args.verify_determinism)
    for rel, h in sorted(hashes.items()):
        print(f"[GENERATED] {rel} -> {h}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
