#!/usr/bin/env python3
"""
UEOT Phase 2 数据底座加固专项回归与安全验证套件（tests/test_phase2_hardening.py）

证据标签：SYNTHETIC_BENCHMARK_ONLY
治理红线：
  - Status = PHASE2_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW
  - UEOT-V1.0 = READ_ONLY | Baseline Update = NO_GO | Current Verdict = MAJOR_REVISION / NO_GO
  - theory_PASS = 0 | Industrial Validation = NOT_RUN | CL-010a / CL-010b = UNPROVEN
  - global_originality_claim = NOT_CLAIMED

覆盖 7 项核心加固测试：
  - T-P2-01: H2 O(1) 增量 12 表摘要与全表扫描重算逐位等价性
  - T-P2-02: H2 12/12 受审计表原生 SQL 静默篡改注入（INSERT/UPDATE/DELETE 共 36 场景）+ 摘要表自篡改检出
  - T-P2-03: H1 register_occupies() 裸调 4/8 进程 WAL 并发抢注（AX-02 并发违例 = 0）
  - T-P2-04: H1 add_assertion() 裸调 4/8 进程 WAL 并发竞态（同 aid 覆盖 + 重叠时间窗 D-H5 零漏拦）
  - T-P2-05: H1 低 busy_timeout 下 SQLITE_BUSY 指数退避重试真实触发与零失败恢复
  - T-P2-06: H3 复合二级索引 EXPLAIN QUERY PLAN 命中验证（零不必要全表 SCAN）
  - T-P2-07: WAL checkpoint(TRUNCATE) + 三类异常回滚恢复零漂移核验
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import shutil
import sqlite3
import sys
import tempfile
import time
import traceback
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ueot_db_engine import (  # noqa: E402
    AUDITED_STATE_TABLES,
    Actor,
    CAEPackage,
    GranularityMapping,
    ImpactEdge,
    QualifiedAssertion,
    REDLINES,
    Representation,
    UEO,
    UEOTSQLiteEngine,
)

BENCHMARK_EVIDENCE_TAG = "SYNTHETIC_BENCHMARK_ONLY"


# ----------------------------------------------------------------------
# 多进程 Worker（顶层函数，兼容 macOS spawn）
# ----------------------------------------------------------------------
def _worker_occupies_race(
    db_path: str,
    worker_id: int,
    n_slots: int,
    barrier: Any,
    out_queue: Any,
) -> None:
    eng = UEOTSQLiteEngine(db_path)
    ok_cnt = 0
    blocked_cnt = 0
    unexpected_errors: List[str] = []
    try:
        barrier.wait()
        for slot in range(n_slots):
            barrier.wait()
            if slot < n_slots // 2:
                fp_id = f"FP_RACE_{slot:02d}"
                phys_id = f"PHYS_UNIQ_{worker_id}_{slot:02d}"
            else:
                fp_id = f"FP_UNIQ_{worker_id}_{slot:02d}"
                phys_id = f"PHYS_RACE_{slot:02d}"
            occ_id = f"OCC_W{worker_id}_S{slot:02d}"
            try:
                eng.register_occupies(
                    occ_id=occ_id,
                    fp_ueo_id=fp_id,
                    phys_ueo_id=phys_id,
                    cfg="CFG-RACE",
                    t_from=100,
                    t_to=200,
                    authority_ref="H_ENG",
                )
                ok_cnt += 1
            except ValueError as exc:
                if "BLOCK_SET conflict" in str(exc):
                    blocked_cnt += 1
                else:
                    unexpected_errors.append(f"ValueError:{exc}")
            except Exception as exc:
                unexpected_errors.append(f"{type(exc).__name__}:{exc}")
        stats = eng.get_busy_stats()
    finally:
        eng.close()
    out_queue.put(
        {
            "worker_id": worker_id,
            "ok": ok_cnt,
            "blocked": blocked_cnt,
            "unexpected_errors": unexpected_errors,
            "busy_stats": stats,
        }
    )


def _worker_assertion_race(
    db_path: str,
    worker_id: int,
    n_slots: int,
    mode: str,  # "same_aid" | "overlap_window"
    barrier: Any,
    out_queue: Any,
) -> None:
    eng = UEOTSQLiteEngine(db_path)
    ok_cnt = 0
    rejected_cnt = 0
    unexpected_errors: List[str] = []
    try:
        barrier.wait()
        for slot in range(n_slots):
            barrier.wait()
            aid = f"ASN_SAME_{slot:02d}" if mode == "same_aid" else f"ASN_W{worker_id}_S{slot:02d}"
            asn = QualifiedAssertion(
                aid=aid,
                ueo_id=f"UEO_ASN_{slot:02d}",
                prop="design_pressure",
                value=15.5 + worker_id * 0.01,
                unit="MPa",
                value_role="Design",
                context="RACE_TEST",
                cfg="CFG-RACE",
                t_from=100,
                t_to=200,
                recorded_at=105,
                provenance={"worker": worker_id, "slot": slot},
                authority_holder="H_ENG",
                is_human_authority=True,
            )
            try:
                eng.add_assertion(asn, ledger="historical")
                ok_cnt += 1
            except ValueError as exc:
                msg = str(exc)
                if mode == "same_aid" and "already exists" in msg:
                    rejected_cnt += 1
                elif mode == "overlap_window" and "BLOCK_SET conflict" in msg:
                    rejected_cnt += 1
                else:
                    unexpected_errors.append(f"ValueError:{msg}")
            except Exception as exc:
                unexpected_errors.append(f"{type(exc).__name__}:{exc}")
        stats = eng.get_busy_stats()
    finally:
        eng.close()
    out_queue.put(
        {
            "worker_id": worker_id,
            "ok": ok_cnt,
            "rejected": rejected_cnt,
            "unexpected_errors": unexpected_errors,
            "busy_stats": stats,
        }
    )


def _worker_low_timeout_contention(
    db_path: str,
    worker_id: int,
    n_writes: int,
    barrier: Any,
    out_queue: Any,
) -> None:
    # 故意设置极低 busy_timeout_ms=1 以迫使引擎内建指数退避重试真实触发
    eng = UEOTSQLiteEngine(
        db_path,
        busy_timeout_ms=1,
        max_busy_retries=16,
        retry_base_delay_s=0.002,
        retry_max_delay_s=0.15,
    )
    ok_cnt = 0
    errors: List[str] = []
    try:
        barrier.wait()
        for i in range(n_writes):
            try:
                eng.register_ueo(
                    UEO(f"UEO_CONT_W{worker_id}_{i:03d}", "PHYSICAL_INSTANCE", "Pump", "Primary", "Coolant")
                )
                ok_cnt += 1
            except Exception as exc:
                errors.append(f"{type(exc).__name__}:{exc}")
        stats = eng.get_busy_stats()
    finally:
        eng.close()
    out_queue.put({"worker_id": worker_id, "ok": ok_cnt, "errors": errors, "busy_stats": stats})


# ----------------------------------------------------------------------
# 辅助：构建包含全部 12 张受审计表非空数据的完整数据库
# ----------------------------------------------------------------------
def _populate_all_12_tables(eng: UEOTSQLiteEngine) -> None:
    eng.register_actor(Actor("H_ENG", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))
    eng.register_actor(Actor("BOT_1", "AI_OR_TOOL", "SolverBot"))

    eng.register_ueo(UEO("FP_01", "FUNCTIONAL_POSITION", "PumpSlot", "Primary", "Coolant"))
    eng.register_ueo(UEO("PHYS_01", "PHYSICAL_INSTANCE", "Pump", "Primary", "Coolant"))
    eng.register_ueo(UEO("PHYS_02", "PHYSICAL_INSTANCE", "Valve", "Isolation", "Flow"))

    eng.register_rep(
        Representation("REP_2D_FP", "REP_2D_TOPOLOGY", "FP_01", "CFG-A", {"dn": 300, "pn": 16}, "pid://fp01")
    )
    eng.register_rep(
        Representation("REP_2D_P1", "REP_2D_TOPOLOGY", "PHYS_01", "CFG-A", {"dn": 300, "pn": 16}, "pid://p1")
    )
    eng.register_rep(
        Representation("REP_3D_P1", "REP_3D_GEOMETRY", "PHYS_01", "CFG-A", {"dn": 300, "pn": 16}, "step://p1")
    )
    eng.register_rep(
        Representation("REP_CAE_P1", "REP_CAE_MODEL", "PHYS_01", "CFG-A", {"dn": 300, "pn": 16}, "cae://p1")
    )

    eng.register_gran_map(
        GranularityMapping(
            mid="GM_01",
            src_reps=("REP_2D_P1",),
            dst_reps=("REP_3D_P1",),
            cardinality="1:1",
            ueo_scope="PHYS_01",
            invariant_params=("dn", "pn"),
            cfg="CFG-A",
            approved=True,
            authority_ref="H_ENG",
        )
    )

    eng.register_occupies("OCC_01", "FP_01", "PHYS_01", "CFG-A", 100, 300, "H_ENG")

    # 触发一次 block_set 写入（重叠 occupies 阻断）
    try:
        eng.register_occupies("OCC_CONFLICT", "FP_01", "PHYS_02", "CFG-A", 150, 250, "H_ENG")
    except ValueError:
        pass

    snap_v1 = eng.freeze_cfg_snapshot("CFG-A", {"rev": 1})
    snap_v2 = eng.freeze_cfg_snapshot("CFG-A", {"rev": 2})  # 触发 cfg_snapshots UPDATE (SUPERSEDED) + INSERT
    assert snap_v1 != snap_v2

    eng.add_assertion(
        QualifiedAssertion(
            aid="A_DES_01",
            ueo_id="PHYS_01",
            prop="design_pressure",
            value=17.5,
            unit="MPa",
            value_role="Design",
            context="BASE",
            cfg="CFG-A",
            t_from=100,
            t_to=300,
            recorded_at=105,
            provenance={"doc": "D1"},
            authority_holder="H_ENG",
            is_human_authority=True,
        ),
        ledger="historical",
    )

    pkg = CAEPackage(
        pkg_id="PKG_01",
        rep_cae_id="REP_CAE_P1",
        ueo_id="PHYS_01",
        prop="peak_stress",
        calc_value=142.0,
        unit="MPa",
        target_cfg="CFG-A",
        input_snapshot_hash=snap_v2,
        solver_ver="ANSYS-2025R1",
        mesh_fingerprint="MESH-01",
        bc_hash="BC-01",
        converged=True,
        margin_ok=True,
    )
    res = eng.promote_cae_output(
        pkg=pkg,
        target_cfg="CFG-A",
        t_valid=120,
        signer_id="H_ENG",
        signer_is_human=True,
        new_aid="A_CALC_01",
        t_from=100,
        t_to=300,
        recorded_at=125,
        ledger="recalc",
    )
    assert res["promoted"] is True

    eng.supersede_assertion("A_DES_01", reason="Design revision", ledger="recalc")
    eng.register_impact_edge(ImpactEdge("EDGE_01", "PHYS_01", "PHYS_02", "FLUID", True, True, False, True, "pipe"))


# ----------------------------------------------------------------------
# 测试用例 T-P2-01 .. T-P2-07
# ----------------------------------------------------------------------
def test_p2_01_incremental_hash_equivalence() -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="ueot_p2_t01_") as td:
        db = Path(td) / "t01.db"
        with UEOTSQLiteEngine(db) as eng:
            _populate_all_12_tables(eng)
            h_inc = eng.compute_state_hash(full_recompute=False)
            h_full = eng.compute_state_hash(full_recompute=True)
            assert h_inc == h_full, f"Mismatch: inc={h_inc} != full={h_full}"

            v_full = eng.verify_audit_chain(full_recompute=True)
            v_inc = eng.verify_audit_chain(full_recompute=False)
            assert v_full["valid"] is True, v_full
            assert v_inc["valid"] is True, v_inc
            assert v_full["state_hash"] == h_full == h_inc

            # 确认全部 12 张受审计表均有非空行
            counts = {}
            for t, _ in AUDITED_STATE_TABLES:
                c = int(eng._conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
                assert c >= 1, f"Table {t} unexpectedly empty"
                counts[t] = c
            return {
                "incremental_hash": h_inc,
                "full_recompute_hash": h_full,
                "bit_exact_match": True,
                "table_counts": counts,
                "head_seq": v_full["head_seq"],
            }


def test_p2_02_12_table_silent_tamper_detection() -> Dict[str, Any]:
    # 针对 12 张受审计表，每张表提供原生 SQL 的 INSERT / UPDATE / DELETE 三种静默篡改语句
    tamper_sql: Dict[str, Dict[str, str]] = {
        "actors": {
            "INSERT": "INSERT INTO actors (actor_id, actor_type, role) VALUES ('EVIL_ACTOR', 'HUMAN_GOVERNED_AUTHORITY', 'Root')",
            "UPDATE": "UPDATE actors SET role = 'TamperedRole' WHERE actor_id = 'H_ENG'",
            "DELETE": "DELETE FROM actors WHERE actor_id = 'BOT_1'",
        },
        "ueos": {
            "INSERT": "INSERT INTO ueos (uid, kind, obj_type, role, function) VALUES ('EVIL_UEO', 'PHYSICAL_INSTANCE', 'Pipe', 'R', 'F')",
            "UPDATE": "UPDATE ueos SET function = 'TamperedFunc' WHERE uid = 'PHYS_01'",
            "DELETE": "DELETE FROM ueos WHERE uid = 'PHYS_02'",
        },
        "representations": {
            "INSERT": "INSERT INTO representations (rep_id, rep_class, anchor_ueo, cfg, params_json, source_uri) VALUES ('EVIL_REP', 'REP_3D_GEOMETRY', 'PHYS_01', 'CFG-A', '{}', 'x')",
            "UPDATE": "UPDATE representations SET params_json = '{\"dn\":999}' WHERE rep_id = 'REP_3D_P1'",
            "DELETE": "DELETE FROM representations WHERE rep_id = 'REP_2D_FP'",
        },
        "gran_maps": {
            "INSERT": "INSERT INTO gran_maps (mid, src_reps_json, dst_reps_json, cardinality, ueo_scope, invariant_params_json, cfg, approved, authority_ref) VALUES ('EVIL_GM', '[]', '[]', '1:1', 'PHYS_01', '[]', 'CFG-A', 1, 'H_ENG')",
            "UPDATE": "UPDATE gran_maps SET approved = 0 WHERE mid = 'GM_01'",
            "DELETE": "DELETE FROM gran_maps WHERE mid = 'GM_01'",
        },
        "occupies": {
            "INSERT": "INSERT INTO occupies (occ_id, fp_ueo_id, phys_ueo_id, cfg, t_from, t_to, authority_ref, status) VALUES ('EVIL_OCC', 'FP_01', 'PHYS_02', 'CFG-A', 400, 500, 'H_ENG', 'ACTIVE')",
            "UPDATE": "UPDATE occupies SET t_to = 999 WHERE occ_id = 'OCC_01'",
            "DELETE": "DELETE FROM occupies WHERE occ_id = 'OCC_01'",
        },
        "cfg_snapshots": {
            "INSERT": "INSERT INTO cfg_snapshots (cfg, version, snapshot_hash, status, payload_json, created_at) VALUES ('CFG-A', 99, 'deadbeef', 'ACTIVE', '{}', '2026-01-01T00:00:00Z')",
            "UPDATE": "UPDATE cfg_snapshots SET snapshot_hash = 'deadbeef' WHERE version = 2",
            "DELETE": "DELETE FROM cfg_snapshots WHERE version = 1",
        },
        "assertions": {
            "INSERT": "INSERT INTO assertions (aid, ueo_id, prop, value_json, unit, value_role, context, cfg, t_from, t_to, recorded_at, provenance_json, authority_holder, is_human_authority, status, deleted, is_false, historically_queryable, supersedes) VALUES ('EVIL_A', 'PHYS_01', 'p', '1', 'u', 'Design', 'c', 'CFG-A', 1, 2, 1, '{}', 'H_ENG', 1, 'ACTIVE', 0, 0, 1, NULL)",
            "UPDATE": "UPDATE assertions SET value_json = '999.9' WHERE aid = 'A_CALC_01'",
            "DELETE": "DELETE FROM assertions WHERE aid = 'A_DES_01'",
        },
        "cae_packages": {
            "INSERT": "INSERT INTO cae_packages (pkg_id, rep_cae_id, ueo_id, prop, calc_value, unit, target_cfg, input_snapshot_hash, solver_ver, mesh_fingerprint, bc_hash, converged, margin_ok, status) VALUES ('EVIL_PKG', 'REP_CAE_P1', 'PHYS_01', 'p', 1.0, 'MPa', 'CFG-A', 'h', 'v', 'm', 'b', 1, 1, 'PROMOTED')",
            "UPDATE": "UPDATE cae_packages SET calc_value = 999.0 WHERE pkg_id = 'PKG_01'",
            "DELETE": "DELETE FROM cae_packages WHERE pkg_id = 'PKG_01'",
        },
        "impact_edges": {
            "INSERT": "INSERT INTO impact_edges (edge_id, src, dst, rel_type, typed, ruled, stopped, confirmed, reason) VALUES ('EVIL_E', 'PHYS_01', 'PHYS_02', 'X', 1, 1, 0, 0, 'x')",
            "UPDATE": "UPDATE impact_edges SET stopped = 1 WHERE edge_id = 'EDGE_01'",
            "DELETE": "DELETE FROM impact_edges WHERE edge_id = 'EDGE_01'",
        },
        "block_set": {
            "INSERT": "INSERT INTO block_set (reason, detail_json, created_at) VALUES ('EVIL', '{}', '2026-01-01T00:00:00Z')",
            "UPDATE": "UPDATE block_set SET reason = 'TAMPERED' WHERE id = 1",
            "DELETE": "DELETE FROM block_set WHERE id = 1",
        },
        "historical_ledger": {
            "INSERT": "INSERT INTO historical_ledger (event, detail_json, created_at) VALUES ('EVIL', '{}', '2026-01-01T00:00:00Z')",
            "UPDATE": "UPDATE historical_ledger SET event = 'TAMPERED' WHERE id = 1",
            "DELETE": "DELETE FROM historical_ledger WHERE id = 1",
        },
        "recalc_ledger": {
            "INSERT": "INSERT INTO recalc_ledger (event, detail_json, created_at) VALUES ('EVIL', '{}', '2026-01-01T00:00:00Z')",
            "UPDATE": "UPDATE recalc_ledger SET event = 'TAMPERED' WHERE id = 1",
            "DELETE": "DELETE FROM recalc_ledger WHERE id = 1",
        },
    }

    with tempfile.TemporaryDirectory(prefix="ueot_p2_t02_") as td:
        base_db = Path(td) / "base.db"
        with UEOTSQLiteEngine(base_db) as eng:
            _populate_all_12_tables(eng)
            eng._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
            assert eng.verify_audit_chain(full_recompute=True)["valid"] is True

        detected = 0
        total = 0
        per_table: Dict[str, Dict[str, Any]] = {}
        for table_name, ops in tamper_sql.items():
            per_table[table_name] = {}
            for op_name, sql in ops.items():
                total += 1
                copy_db = Path(td) / f"tamper_{table_name}_{op_name}.db"
                shutil.copy2(base_db, copy_db)
                raw = sqlite3.connect(str(copy_db))
                raw.execute(sql)
                raw.commit()
                raw.close()

                with UEOTSQLiteEngine(copy_db) as verify_eng:
                    res = verify_eng.verify_audit_chain(full_recompute=True)
                    assert res["valid"] is False, f"Tamper NOT detected on {table_name}.{op_name}!"
                    detected += 1
                    per_table[table_name][op_name] = {"detected": True, "reason": res["reason"]}

        # 额外：直接篡改 audit_state_digest 元数据表本身
        digest_db = Path(td) / "tamper_digest_meta.db"
        shutil.copy2(base_db, digest_db)
        raw = sqlite3.connect(str(digest_db))
        raw.execute("UPDATE audit_state_digest SET acc_hex = ? WHERE table_name = 'ueos'", ("f" * 64,))
        raw.commit()
        raw.close()
        with UEOTSQLiteEngine(digest_db) as verify_eng:
            res_meta = verify_eng.verify_audit_chain(full_recompute=True)
            assert res_meta["valid"] is False and "AUDIT_STATE_DIGEST_DRIFT" in res_meta["reason"], res_meta

        return {
            "tables_tested": len(tamper_sql),
            "total_tamper_cases": total,
            "detected_cases": detected,
            "detection_rate": f"{detected}/{total} (100%)",
            "digest_meta_tamper_detected": True,
            "digest_meta_reason": res_meta["reason"],
            "per_table": per_table,
        }


def test_p2_03_bare_occupies_multiprocess_race() -> Dict[str, Any]:
    ctx = mp.get_context("spawn")
    results: Dict[str, Any] = {}
    n_slots = 20

    for n_procs in (4, 8):
        with tempfile.TemporaryDirectory(prefix=f"ueot_p2_occ_{n_procs}p_") as td:
            db = str(Path(td) / "occ_race.db")
            with UEOTSQLiteEngine(db) as setup:
                setup.register_actor(Actor("H_ENG", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))
                for s in range(n_slots):
                    setup.register_ueo(UEO(f"FP_RACE_{s:02d}", "FUNCTIONAL_POSITION", "Slot", "R", "F"))
                    setup.register_ueo(UEO(f"PHYS_RACE_{s:02d}", "PHYSICAL_INSTANCE", "Pump", "R", "F"))
                    for w in range(n_procs):
                        setup.register_ueo(UEO(f"FP_UNIQ_{w}_{s:02d}", "FUNCTIONAL_POSITION", "Slot", "R", "F"))
                        setup.register_ueo(UEO(f"PHYS_UNIQ_{w}_{s:02d}", "PHYSICAL_INSTANCE", "Pump", "R", "F"))

            barrier = ctx.Barrier(n_procs)
            q: Any = ctx.Queue()
            procs = [
                ctx.Process(target=_worker_occupies_race, args=(db, w, n_slots, barrier, q))
                for w in range(n_procs)
            ]
            t0 = time.perf_counter()
            for p in procs:
                p.start()
            for p in procs:
                p.join(timeout=60)
                assert p.exitcode == 0, f"Worker {p.pid} exitcode={p.exitcode}"
            elapsed = time.perf_counter() - t0

            worker_res = [q.get(timeout=5) for _ in range(n_procs)]
            total_ok = sum(r["ok"] for r in worker_res)
            total_blocked = sum(r["blocked"] for r in worker_res)
            unexpected = [e for r in worker_res for e in r["unexpected_errors"]]
            assert not unexpected, f"Unexpected errors: {unexpected}"
            assert total_ok == n_slots, f"Expected {n_slots} winners, got {total_ok}"
            assert total_blocked == n_slots * (n_procs - 1), f"Expected {n_slots*(n_procs-1)} blocked, got {total_blocked}"

            with UEOTSQLiteEngine(db) as chk:
                ic = chk._conn.execute("PRAGMA integrity_check;").fetchone()[0]
                assert ic == "ok", ic
                # 直接查库验证 AX-02 并发重叠违例 = 0
                violations = chk._conn.execute(
                    """
                    SELECT COUNT(*) FROM occupies a JOIN occupies b
                      ON a.occ_id < b.occ_id
                     AND a.cfg = b.cfg AND a.status = 'ACTIVE' AND b.status = 'ACTIVE'
                     AND (a.fp_ueo_id = b.fp_ueo_id OR a.phys_ueo_id = b.phys_ueo_id)
                     AND (a.t_from < b.t_to AND b.t_from < a.t_to)
                    """
                ).fetchone()[0]
                assert int(violations) == 0, f"AX-02 violations={violations}"
                audit = chk.verify_audit_chain(full_recompute=True)
                assert audit["valid"] is True, audit

            results[f"{n_procs}_procs"] = {
                "n_procs": n_procs,
                "n_slots": n_slots,
                "total_attempts": n_procs * n_slots,
                "winners": total_ok,
                "blocked_into_block_set": total_blocked,
                "ax02_overlap_violations": 0,
                "integrity_check": "ok",
                "audit_valid": True,
                "head_seq": audit["head_seq"],
                "elapsed_s": round(elapsed, 4),
            }
    return results


def test_p2_04_bare_add_assertion_multiprocess_race() -> Dict[str, Any]:
    ctx = mp.get_context("spawn")
    results: Dict[str, Any] = {}
    n_slots = 20

    for mode in ("same_aid", "overlap_window"):
        for n_procs in (4, 8):
            with tempfile.TemporaryDirectory(prefix=f"ueot_p2_asn_{mode}_{n_procs}p_") as td:
                db = str(Path(td) / "asn_race.db")
                with UEOTSQLiteEngine(db) as setup:
                    setup.register_actor(Actor("H_ENG", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))
                    for s in range(n_slots):
                        setup.register_ueo(UEO(f"UEO_ASN_{s:02d}", "PHYSICAL_INSTANCE", "Valve", "R", "F"))

                barrier = ctx.Barrier(n_procs)
                q: Any = ctx.Queue()
                procs = [
                    ctx.Process(target=_worker_assertion_race, args=(db, w, n_slots, mode, barrier, q))
                    for w in range(n_procs)
                ]
                t0 = time.perf_counter()
                for p in procs:
                    p.start()
                for p in procs:
                    p.join(timeout=60)
                    assert p.exitcode == 0, f"Worker {p.pid} exitcode={p.exitcode}"
                elapsed = time.perf_counter() - t0

                worker_res = [q.get(timeout=5) for _ in range(n_procs)]
                total_ok = sum(r["ok"] for r in worker_res)
                total_rej = sum(r["rejected"] for r in worker_res)
                unexpected = [e for r in worker_res for e in r["unexpected_errors"]]
                assert not unexpected, f"Unexpected errors ({mode}, {n_procs}p): {unexpected}"
                assert total_ok == n_slots, f"Expected {n_slots} winners, got {total_ok}"
                assert total_rej == n_slots * (n_procs - 1), f"Expected {n_slots*(n_procs-1)} rejected, got {total_rej}"

                with UEOTSQLiteEngine(db) as chk:
                    ic = chk._conn.execute("PRAGMA integrity_check;").fetchone()[0]
                    assert ic == "ok", ic
                    asn_count = int(chk._conn.execute("SELECT COUNT(*) FROM assertions").fetchone()[0])
                    assert asn_count == n_slots, f"Expected {n_slots} rows in assertions, got {asn_count}"
                    overlaps = int(
                        chk._conn.execute(
                            """
                            SELECT COUNT(*) FROM assertions a JOIN assertions b
                              ON a.aid < b.aid
                             AND a.ueo_id = b.ueo_id AND a.prop = b.prop AND a.cfg = b.cfg
                             AND a.value_role = b.value_role AND a.status = 'ACTIVE' AND b.status = 'ACTIVE'
                             AND (a.t_from < b.t_to AND b.t_from < a.t_to)
                            """
                        ).fetchone()[0]
                    )
                    assert overlaps == 0, f"D-H5 assertion overlaps={overlaps}"
                    block_cnt = int(chk._conn.execute("SELECT COUNT(*) FROM block_set").fetchone()[0])
                    if mode == "overlap_window":
                        assert block_cnt == n_slots * (n_procs - 1), f"Expected {n_slots*(n_procs-1)} block_set, got {block_cnt}"
                    audit = chk.verify_audit_chain(full_recompute=True)
                    assert audit["valid"] is True, audit

                results[f"{mode}_{n_procs}p"] = {
                    "mode": mode,
                    "n_procs": n_procs,
                    "n_slots": n_slots,
                    "winners": total_ok,
                    "rejected": total_rej,
                    "block_set_rows": block_cnt,
                    "dh5_overlap_violations": 0,
                    "integrity_check": "ok",
                    "audit_valid": True,
                    "elapsed_s": round(elapsed, 4),
                }
    return results


def test_p2_05_low_timeout_busy_retry_recovery() -> Dict[str, Any]:
    ctx = mp.get_context("spawn")
    n_procs = 8
    n_writes = 25
    with tempfile.TemporaryDirectory(prefix="ueot_p2_busy_") as td:
        db = str(Path(td) / "busy_retry.db")
        with UEOTSQLiteEngine(db) as setup:
            setup.register_actor(Actor("H_ENG", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))

        barrier = ctx.Barrier(n_procs)
        q: Any = ctx.Queue()
        procs = [
            ctx.Process(target=_worker_low_timeout_contention, args=(db, w, n_writes, barrier, q))
            for w in range(n_procs)
        ]
        for p in procs:
            p.start()
        for p in procs:
            p.join(timeout=60)
            assert p.exitcode == 0, f"Worker exitcode={p.exitcode}"

        worker_res = [q.get(timeout=5) for _ in range(n_procs)]
        total_ok = sum(r["ok"] for r in worker_res)
        total_errors = [e for r in worker_res for e in r["errors"]]
        total_retries = sum(r["busy_stats"]["busy_retry_count"] for r in worker_res)
        total_exhausted = sum(r["busy_stats"]["busy_exhausted_count"] for r in worker_res)
        assert not total_errors, f"Errors under contention: {total_errors}"
        assert total_ok == n_procs * n_writes
        assert total_exhausted == 0

        with UEOTSQLiteEngine(db) as chk:
            audit = chk.verify_audit_chain(full_recompute=True)
            assert audit["valid"] is True, audit

        return {
            "n_procs": n_procs,
            "total_writes": total_ok,
            "busy_timeout_ms": 1,
            "total_busy_retries_triggered": total_retries,
            "total_busy_exhausted": total_exhausted,
            "audit_valid": True,
        }


def test_p2_06_explain_query_plan_indexes() -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="ueot_p2_idx_") as td:
        db = Path(td) / "idx.db"
        with UEOTSQLiteEngine(db) as eng:
            _populate_all_12_tables(eng)
            queries = {
                "occupies_overlap_fp": (
                    "SELECT occ_id FROM occupies WHERE cfg = 'CFG-A' AND status = 'ACTIVE' AND fp_ueo_id = 'FP_01' AND (120 < t_to AND t_from < 200)",
                    "idx_occupies_",
                ),
                "occupies_overlap_phys": (
                    "SELECT occ_id FROM occupies WHERE cfg = 'CFG-A' AND status = 'ACTIVE' AND phys_ueo_id = 'PHYS_01' AND (120 < t_to AND t_from < 200)",
                    "idx_occupies_",
                ),
                "get_occupies_by_fp_cfg": (
                    "SELECT * FROM occupies WHERE status = 'ACTIVE' AND fp_ueo_id = 'FP_01' AND cfg = 'CFG-A' ORDER BY occ_id ASC",
                    "idx_occupies_",
                ),
                "assertions_replay": (
                    "SELECT * FROM assertions WHERE ueo_id = 'PHYS_01' AND prop = 'design_pressure' AND cfg = 'CFG-A' AND t_from <= 150 AND 150 < t_to AND recorded_at <= 200 AND deleted = 0 AND is_false = 0 AND historically_queryable = 1",
                    "idx_assertions_replay",
                ),
                "assertions_active_overlap": (
                    "SELECT aid FROM assertions WHERE ueo_id = 'PHYS_01' AND prop = 'design_pressure' AND cfg = 'CFG-A' AND value_role = 'Design' AND status = 'ACTIVE' AND deleted = 0 AND (100 < t_to AND t_from < 200)",
                    "idx_assertions_active_overlap",
                ),
                "reps_by_anchor_cfg": (
                    "SELECT * FROM representations WHERE anchor_ueo = 'PHYS_01' AND cfg = 'CFG-A'",
                    "idx_reps_anchor_cfg",
                ),
                "gran_maps_by_scope_cfg": (
                    "SELECT * FROM gran_maps WHERE ueo_scope = 'PHYS_01' AND cfg = 'CFG-A' AND approved = 1",
                    "idx_gran_maps_scope_cfg_approved",
                ),
            }
            plans: Dict[str, Any] = {}
            for name, (sql, expected_idx) in queries.items():
                rows = eng._conn.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()
                detail = " | ".join(str(r["detail"]) for r in rows)
                assert "SCAN " not in detail, f"Unexpected full table SCAN for {name}: {detail}"
                assert "USING INDEX" in detail and expected_idx in detail, f"Plan for {name} missed {expected_idx}: {detail}"
                plans[name] = detail
            return {"verified_queries": len(plans), "plans": plans}


def test_p2_07_wal_checkpoint_and_rollback_recovery() -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="ueot_p2_wal_") as td:
        db = Path(td) / "wal_rec.db"
        with UEOTSQLiteEngine(db) as eng:
            _populate_all_12_tables(eng)
            base_hash = eng.compute_state_hash(full_recompute=True)
            base_audit = eng.verify_audit_chain(full_recompute=True)
            assert base_audit["valid"] is True

            # 1) WAL checkpoint(TRUNCATE)
            wal_path = Path(str(db) + "-wal")
            wal_before = wal_path.stat().st_size if wal_path.exists() else 0
            t0 = time.perf_counter()
            ckpt_row = eng._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);").fetchone()
            ckpt_ms = (time.perf_counter() - t0) * 1000.0
            wal_after = wal_path.stat().st_size if wal_path.exists() else 0
            assert wal_after == 0, f"WAL not truncated: {wal_after}"

            # 2) 显式事务中途异常 -> ROLLBACK 零漂移
            try:
                def _boom(cur: sqlite3.Cursor) -> None:
                    cur.execute("INSERT INTO ueos (uid, kind, obj_type, role, function) VALUES ('BOOM_1', 'PHYSICAL_INSTANCE', 'P', 'R', 'F')")
                    eng._record_row_added("ueos", ("BOOM_1", "PHYSICAL_INSTANCE", "P", "R", "F"))
                    raise RuntimeError("SIMULATED_MID_TX_CRASH")
                eng._run_write_tx(_boom)
            except RuntimeError:
                pass
            assert eng.compute_state_hash(full_recompute=True) == base_hash
            assert eng.compute_state_hash(full_recompute=False) == base_hash
            assert eng.verify_audit_chain(full_recompute=True)["valid"] is True

            # 3) 未提交连接突发关闭 -> 自动回滚零漂移
            rogue = sqlite3.connect(str(db), isolation_level=None)
            rogue.execute("BEGIN IMMEDIATE")
            rogue.execute("INSERT INTO ueos (uid, kind, obj_type, role, function) VALUES ('ROGUE_1', 'PHYSICAL_INSTANCE', 'P', 'R', 'F')")
            rogue.close()
            assert eng.compute_state_hash(full_recompute=True) == base_hash
            assert eng.verify_audit_chain(full_recompute=True)["valid"] is True

            # 4) API 校验拒绝（重复 uid & 非法主体）-> 零漂移
            try:
                eng.register_ueo(UEO("PHYS_01", "PHYSICAL_INSTANCE", "Pump", "R", "F"))
            except ValueError:
                pass
            assert eng.compute_state_hash(full_recompute=True) == base_hash
            assert eng.verify_audit_chain(full_recompute=True)["valid"] is True

        # 跨连接重开复核
        with UEOTSQLiteEngine(db) as reopened:
            assert reopened._conn.execute("PRAGMA integrity_check;").fetchone()[0] == "ok"
            assert reopened.compute_state_hash(full_recompute=True) == base_hash
            assert reopened.verify_audit_chain(full_recompute=True)["valid"] is True

        return {
            "wal_before_bytes": wal_before,
            "wal_after_bytes": wal_after,
            "checkpoint_ms": round(ckpt_ms, 3),
            "checkpoint_result": list(ckpt_row),
            "zero_drift_all_3_rollback_scenarios": True,
            "reopen_state_hash_exact_match": True,
        }


def run_suite(json_out: str = "") -> int:
    tests: List[Tuple[str, str, Callable[[], Dict[str, Any]]]] = [
        ("T-P2-01", "H2 O(1) incremental 12-table state_hash bit-exact equivalence", test_p2_01_incremental_hash_equivalence),
        ("T-P2-02", "H2 12/12 audited tables silent SQL tamper detection (36 cases + meta)", test_p2_02_12_table_silent_tamper_detection),
        ("T-P2-03", "H1 bare register_occupies() 4p/8p WAL race (AX-02 violations = 0)", test_p2_03_bare_occupies_multiprocess_race),
        ("T-P2-04", "H1 bare add_assertion() 4p/8p WAL race (same_aid + overlap D-H5 = 0)", test_p2_04_bare_add_assertion_multiprocess_race),
        ("T-P2-05", "H1 low busy_timeout SQLITE_BUSY exponential backoff retry recovery", test_p2_05_low_timeout_busy_retry_recovery),
        ("T-P2-06", "H3 composite secondary indexes EXPLAIN QUERY PLAN verification", test_p2_06_explain_query_plan_indexes),
        ("T-P2-07", "WAL checkpoint(TRUNCATE) + 3 rollback recovery zero-drift verification", test_p2_07_wal_checkpoint_and_rollback_recovery),
    ]

    passed = 0
    details: List[Dict[str, Any]] = []
    for tid, title, fn in tests:
        t0 = time.perf_counter()
        try:
            res = fn()
            elapsed = round(time.perf_counter() - t0, 4)
            passed += 1
            print(f"[PASS] {tid}: {title} ({elapsed}s)")
            details.append({"id": tid, "title": title, "status": "PASS", "elapsed_s": elapsed, "result": res})
        except Exception as exc:
            elapsed = round(time.perf_counter() - t0, 4)
            print(f"[FAIL] {tid}: {title} | {type(exc).__name__}: {exc}")
            traceback.print_exc()
            details.append({"id": tid, "title": title, "status": "FAIL", "elapsed_s": elapsed, "error": f"{type(exc).__name__}: {exc}"})

    print(f"SUMMARY: {passed}/{len(tests)} PASS (evidence_tag={BENCHMARK_EVIDENCE_TAG})")
    payload = {
        "suite": "UEOT_PHASE2_HARDENING",
        "evidence_tag": BENCHMARK_EVIDENCE_TAG,
        "redlines": dict(REDLINES),
        "passed": passed,
        "total": len(tests),
        "results": details,
    }
    if json_out:
        Path(json_out).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0 if passed == len(tests) else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT Phase 2 Hardening Verification Suite")
    parser.add_argument("--json", default="", help="Optional path to save JSON results")
    args = parser.parse_args()
    return run_suite(json_out=args.json)


if __name__ == "__main__":
    sys.exit(main())
