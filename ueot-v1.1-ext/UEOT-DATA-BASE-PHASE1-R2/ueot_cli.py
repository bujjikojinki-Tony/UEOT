#!/usr/bin/env python3
"""
UEOT Phase 1 命令行工具（ueot_cli.py，纯标准库实现）

支持子命令：
  init, register-actor, ingest-dexpi, ingest-step, ingest-cae, freeze-snapshot,
  register-gran-map, register-occupies, check-consistency, check-occupies,
  promote-cae, propagate, replay, verify-audit, summary
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from adapters.cae_result_adapter import ingest_cae_result_file
from adapters.dexpi_pid_adapter import ingest_dexpi_pid_file
from adapters.step_ap242_adapter import ingest_step_ap242_file
from ueot_db_engine import (
    Actor,
    GranularityMapping,
    REDLINES,
    UEOTSQLiteEngine,
)


def _print_json(data: Any) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def _csv_list(raw: Optional[str]) -> List[str]:
    if not raw:
        return []
    return [x.strip() for x in raw.split(",") if x.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="UEOT Phase 1 SQLite Data Base CLI")
    parser.add_argument("--db", required=True, help="Path to SQLite database file")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init", help="Initialize SQLite schema")
    p_init.add_argument("--with-default-actors", action="store_true", help="Register default human & bot actors")

    p_actor = sub.add_parser("register-actor", help="Register an immutable actor")
    p_actor.add_argument("--actor-id", required=True)
    p_actor.add_argument("--actor-type", required=True, choices=["HUMAN_GOVERNED_AUTHORITY", "AI_OR_TOOL"])
    p_actor.add_argument("--role", required=True)

    p_dexpi = sub.add_parser("ingest-dexpi", help="Ingest a DEXPI/Proteus XML 2D P&ID file")
    p_dexpi.add_argument("--file", required=True)

    p_step = sub.add_parser("ingest-step", help="Ingest an ISO 10303-21 STEP AP242 3D file")
    p_step.add_argument("--file", required=True)

    p_cae = sub.add_parser("ingest-cae", help="Ingest a CAE JSON solver package")
    p_cae.add_argument("--file", required=True)
    p_cae.add_argument("--use-live-snapshot", action="store_true", help="Bind package snapshot hash to active cfg snapshot")

    p_snap = sub.add_parser("freeze-snapshot", help="Freeze configuration baseline snapshot")
    p_snap.add_argument("--cfg", required=True)
    p_snap.add_argument("--payload-json", default="{}", help="JSON object payload")

    p_gm = sub.add_parser("register-gran-map", help="Register an explicit GranularityMapping")
    p_gm.add_argument("--mid", required=True)
    p_gm.add_argument("--src-reps", required=True, help="Comma-separated source rep IDs")
    p_gm.add_argument("--dst-reps", required=True, help="Comma-separated destination rep IDs")
    p_gm.add_argument("--cardinality", required=True, choices=["1:1", "1:N", "N:1"])
    p_gm.add_argument("--ueo-scope", required=True)
    p_gm.add_argument("--invariant-params", required=True, help="Comma-separated invariant parameter names")
    p_gm.add_argument("--cfg", required=True)
    p_gm.add_argument("--approved", action="store_true")
    p_gm.add_argument("--authority-ref", required=True)

    p_occ = sub.add_parser("register-occupies", help="Register D-M4 occupies(FP, PhysicalInstance, cfg)")
    p_occ.add_argument("--occ-id", required=True)
    p_occ.add_argument("--fp-ueo-id", required=True)
    p_occ.add_argument("--phys-ueo-id", required=True)
    p_occ.add_argument("--cfg", required=True)
    p_occ.add_argument("--t-from", type=int, required=True)
    p_occ.add_argument("--t-to", type=int, required=True)
    p_occ.add_argument("--authority-ref", required=True)

    p_cc = sub.add_parser("check-consistency", help="Check 2D/3D/CAE cross-granularity consistency")
    p_cc.add_argument("--ueo-id", required=True)
    p_cc.add_argument("--cfg", required=True)
    p_cc.add_argument("--params", required=True, help="Comma-separated key params")

    p_co = sub.add_parser("check-occupies", help="Check D-M4 occupies cross-layer consistency")
    p_co.add_argument("--fp-ueo-id", required=True)
    p_co.add_argument("--cfg", required=True)
    p_co.add_argument("--params", required=True, help="Comma-separated key params")
    p_co.add_argument("--t-valid", type=int, default=None)

    p_prom = sub.add_parser("promote-cae", help="Run 4-step CAE promotion gate on a registered pkg_id")
    p_prom.add_argument("--pkg-id", required=True)
    p_prom.add_argument("--target-cfg", required=True)
    p_prom.add_argument("--t-valid", type=int, default=120)
    p_prom.add_argument("--t-from", type=int, default=100)
    p_prom.add_argument("--t-to", type=int, default=300)
    p_prom.add_argument("--recorded-at", type=int, default=125)
    p_prom.add_argument("--signer-id", default=None)
    p_prom.add_argument("--signer-is-human", action="store_true")
    p_prom.add_argument("--pending-signer", action="store_true", help="Leave signer as None/None to test Kleene U")
    p_prom.add_argument("--new-aid", required=True)
    p_prom.add_argument("--supersedes-aid", default=None)
    p_prom.add_argument("--allow-ncr-degrade", action="store_true")
    p_prom.add_argument("--ncr-aid", default=None)

    p_prop = sub.add_parser("propagate", help="Run DIS-L1-001 path-level propagation (R_sigma / P_sigma / C_sigma)")
    p_prop.add_argument("--start-node", required=True)
    p_prop.add_argument("--confirmed-nodes", default="", help="Optional comma-separated human-confirmed nodes")

    p_rep = sub.add_parser("replay", help="Run bitemporal historical replay query")
    p_rep.add_argument("--ueo-id", required=True)
    p_rep.add_argument("--prop", required=True)
    p_rep.add_argument("--cfg", required=True)
    p_rep.add_argument("--t-valid", type=int, required=True)
    p_rep.add_argument("--t-as-of", type=int, required=True)
    p_rep.add_argument("--allow-prospective", action="store_true")

    p_va = sub.add_parser("verify-audit", help="Verify SHA-256 audit hash chain and business state binding")
    p_va.add_argument("--expected-head-hash", default=None, help="Optional external checkpoint head_hash anchor")
    p_va.add_argument("--expected-min-seq", type=int, default=None, help="Optional external checkpoint minimum seq anchor")
    sub.add_parser("export-checkpoint", help="Export external audit checkpoint anchor (head_seq, head_hash, state_hash)")
    sub.add_parser("summary", help="Print DB summary and audit status")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    with UEOTSQLiteEngine(args.db) as engine:
        if args.cmd == "init":
            registered = []
            if args.with_default_actors:
                defaults = [
                    Actor("ACTOR_HumanChiefEngineer", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"),
                    Actor("ACTOR_CAE_SOLVER_BOT", "AI_OR_TOOL", "ThermalHydraulicsSolverBot"),
                ]
                for a in defaults:
                    if engine.get_actor(a.actor_id) is None:
                        engine.register_actor(a)
                        registered.append(a.actor_id)
            _print_json({"status": "INITIALIZED", "db": str(Path(args.db)), "registered_actors": registered, "redlines": dict(REDLINES)})
            return 0

        if args.cmd == "register-actor":
            engine.register_actor(Actor(args.actor_id, args.actor_type, args.role))
            _print_json({"status": "OK", "actor_id": args.actor_id, "actor_type": args.actor_type, "role": args.role})
            return 0

        if args.cmd == "ingest-dexpi":
            res = ingest_dexpi_pid_file(engine, args.file)
            _print_json(res)
            return 0

        if args.cmd == "ingest-step":
            res = ingest_step_ap242_file(engine, args.file)
            _print_json(res)
            return 0

        if args.cmd == "ingest-cae":
            override_hash = None
            if args.use_live_snapshot:
                raw = json.loads(Path(args.file).read_text(encoding="utf-8"))
                cfg = raw.get("target_cfg")
                override_hash = engine.cfg_snapshots.get(cfg)
                if override_hash is None:
                    raise ValueError(f"No active cfg snapshot for '{cfg}'")
            res = ingest_cae_result_file(engine, args.file, override_snapshot_hash=override_hash)
            _print_json(res)
            return 0

        if args.cmd == "freeze-snapshot":
            payload = json.loads(args.payload_json)
            h = engine.freeze_cfg_snapshot(args.cfg, payload)
            _print_json({"status": "FROZEN", "cfg": args.cfg, "snapshot_hash": h})
            return 0

        if args.cmd == "register-gran-map":
            gm = GranularityMapping(
                mid=args.mid,
                src_reps=tuple(_csv_list(args.src_reps)),
                dst_reps=tuple(_csv_list(args.dst_reps)),
                cardinality=args.cardinality,
                ueo_scope=args.ueo_scope,
                invariant_params=tuple(_csv_list(args.invariant_params)),
                cfg=args.cfg,
                approved=bool(args.approved),
                authority_ref=args.authority_ref,
            )
            engine.register_gran_map(gm)
            _print_json({"status": "OK", "mid": gm.mid, "cardinality": gm.cardinality})
            return 0

        if args.cmd == "register-occupies":
            occ = engine.register_occupies(
                occ_id=args.occ_id,
                fp_ueo_id=args.fp_ueo_id,
                phys_ueo_id=args.phys_ueo_id,
                cfg=args.cfg,
                t_from=args.t_from,
                t_to=args.t_to,
                authority_ref=args.authority_ref,
            )
            _print_json({"status": "OK", "occ_id": occ.occ_id, "fp_ueo_id": occ.fp_ueo_id, "phys_ueo_id": occ.phys_ueo_id})
            return 0

        if args.cmd == "check-consistency":
            res = engine.check_2d3d_cae_consistency(args.ueo_id, args.cfg, _csv_list(args.params))
            _print_json(res)
            return 0 if res["status"] == "CONSISTENT" else 2

        if args.cmd == "check-occupies":
            res = engine.check_occupies_cross_layer_consistency(
                args.fp_ueo_id, args.cfg, _csv_list(args.params), t_valid=args.t_valid
            )
            _print_json(res)
            return 0 if res["status"] == "CONSISTENT" else 2

        if args.cmd == "promote-cae":
            signer_id = None if args.pending_signer else args.signer_id
            signer_is_human = None if args.pending_signer else bool(args.signer_is_human)
            res = engine.promote_cae_output(
                pkg=args.pkg_id,
                target_cfg=args.target_cfg,
                t_valid=args.t_valid,
                signer_id=signer_id,
                signer_is_human=signer_is_human,
                new_aid=args.new_aid,
                t_from=args.t_from,
                t_to=args.t_to,
                recorded_at=args.recorded_at,
                supersedes_aid=args.supersedes_aid,
                allow_ncr_degrade=bool(args.allow_ncr_degrade),
                ncr_aid=args.ncr_aid,
            )
            _print_json(res)
            return 0

        if args.cmd == "propagate":
            res = engine.propagate_change_from_db(args.start_node, confirmed_nodes=_csv_list(args.confirmed_nodes))
            _print_json(res)
            return 0

        if args.cmd == "replay":
            hits = engine.query_historical_replay(
                ueo_id=args.ueo_id,
                prop=args.prop,
                cfg=args.cfg,
                t_valid=args.t_valid,
                t_as_of=args.t_as_of,
                allow_prospective=bool(args.allow_prospective),
            )
            _print_json({"count": len(hits), "hits": hits})
            return 0

        if args.cmd == "verify-audit":
            res = engine.verify_audit_chain(
                expected_head_hash=args.expected_head_hash,
                expected_min_seq=args.expected_min_seq,
            )
            _print_json(res)
            return 0 if res["valid"] else 1

        if args.cmd == "export-checkpoint":
            ckpt = engine.export_audit_checkpoint()
            _print_json(ckpt)
            return 0

        if args.cmd == "summary":
            _print_json(engine.get_summary())
            return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
