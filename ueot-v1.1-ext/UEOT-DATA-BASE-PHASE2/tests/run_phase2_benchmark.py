#!/usr/bin/env python3
"""
UEOT Phase 2 数据底座加固版性能压测与规模化基准（tests/run_phase2_benchmark.py）

证据标签：SYNTHETIC_BENCHMARK_ONLY
治理红线：
  - Status = PHASE2_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW
  - UEOT-V1.0 = READ_ONLY | Baseline Update = NO_GO | Current Verdict = MAJOR_REVISION / NO_GO
  - theory_PASS = 0 | Industrial Validation = NOT_RUN | CL-010a / CL-010b = UNPROVEN
  - global_originality_claim = NOT_CLAIMED

可复现命令：
  PYTHONDONTWRITEBYTECODE=1 python3 -B tests/run_phase2_benchmark.py --seed 20261217 \
      --json phase2_benchmark_results.json
"""

from __future__ import annotations

import argparse
import json
import math
import multiprocessing as mp
import os
import platform
import random
import sqlite3
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ueot_db_engine import (  # noqa: E402
    AUDITED_STATE_TABLES,
    AUDITED_TABLE_COLUMNS,
    Actor,
    GENESIS_HASH,
    MOD_2_256,
    QualifiedAssertion,
    REDLINES,
    Representation,
    UEO,
    UEOTSQLiteEngine,
    _finalize_state_hash,
    _row_digest_int,
    _utc_now_iso,
    canonical_json,
    stable_hash,
)

BENCHMARK_EVIDENCE_TAG = "SYNTHETIC_BENCHMARK_ONLY"
PHASE1_BENCH_JSON = (
    ROOT_DIR.parent / "UEOT-DATA-BASE-PHASE1-BENCH" / "benchmark_results.json"
)


def _percentile(values: List[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return round(s[int(k)], 4)
    return round(s[f] * (c - k) + s[c] * (k - f), 4)


def _latency_stats_ms(values_ms: List[float]) -> Dict[str, float]:
    if not values_ms:
        return {"count": 0, "mean_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0}
    return {
        "count": len(values_ms),
        "mean_ms": round(sum(values_ms) / len(values_ms), 4),
        "p50_ms": _percentile(values_ms, 50),
        "p95_ms": _percentile(values_ms, 95),
        "p99_ms": _percentile(values_ms, 99),
        "max_ms": round(max(values_ms), 4),
    }


# ----------------------------------------------------------------------
# P2-B1: 裸调 Phase 2 引擎多进程 WAL 并发压测（与 Phase 1 B1 同负载口径）
# ----------------------------------------------------------------------
def _b1_worker(
    db_path: str,
    worker_id: int,
    seed: int,
    n_race_slots: int,
    barrier: Any,
    out_queue: Any,
) -> None:
    rng = random.Random(seed + worker_id * 1009)
    eng = UEOTSQLiteEngine(db_path)
    write_ms: List[float] = []
    read_ms: List[float] = []
    all_ms: List[float] = []
    occ_ok = 0
    occ_blocked = 0
    unexpected_errors: List[str] = []

    try:
        barrier.wait()
        # 1) 20 次 register_ueo + 20 次 add_assertion + 40 次混合读（交错执行）
        for i in range(20):
            uid = f"UEO_W{worker_id}_{i:03d}"
            t0 = time.perf_counter()
            eng.register_ueo(UEO(uid, "PHYSICAL_INSTANCE", "Pump", "Primary", "Coolant"))
            dt = (time.perf_counter() - t0) * 1000.0
            write_ms.append(dt)
            all_ms.append(dt)

            asn = QualifiedAssertion(
                aid=f"ASN_W{worker_id}_{i:03d}",
                ueo_id=uid,
                prop="design_pressure",
                value=16.0 + i * 0.1,
                unit="MPa",
                value_role="Design",
                context="B1_BENCH",
                cfg="CFG-B1",
                t_from=100,
                t_to=500,
                recorded_at=110,
                provenance={"w": worker_id, "i": i},
                authority_holder="H_ENG",
                is_human_authority=True,
            )
            t0 = time.perf_counter()
            eng.add_assertion(asn, ledger="historical")
            dt = (time.perf_counter() - t0) * 1000.0
            write_ms.append(dt)
            all_ms.append(dt)

            # 2 次只读查询
            for _ in range(2):
                t0 = time.perf_counter()
                if rng.random() < 0.5:
                    eng.query_historical_replay(uid, "design_pressure", "CFG-B1", 150, 200)
                else:
                    eng.get_occupies(cfg="CFG-RACE", t_valid=150)
                dt = (time.perf_counter() - t0) * 1000.0
                read_ms.append(dt)
                all_ms.append(dt)

        # 2) Barrier 同步下对 20 个冲突槽位裸调并发抢注 register_occupies()
        for slot in range(n_race_slots):
            barrier.wait()
            if slot < n_race_slots // 2:
                fp_id = f"FP_RACE_{slot:02d}"
                phys_id = f"PHYS_UNIQ_{worker_id}_{slot:02d}"
            else:
                fp_id = f"FP_UNIQ_{worker_id}_{slot:02d}"
                phys_id = f"PHYS_RACE_{slot:02d}"
            occ_id = f"OCC_W{worker_id}_S{slot:02d}"
            t0 = time.perf_counter()
            try:
                eng.register_occupies(occ_id, fp_id, phys_id, "CFG-RACE", 100, 200, "H_ENG")
                occ_ok += 1
            except ValueError as exc:
                if "BLOCK_SET conflict" in str(exc):
                    occ_blocked += 1
                else:
                    unexpected_errors.append(f"ValueError:{exc}")
            except Exception as exc:
                unexpected_errors.append(f"{type(exc).__name__}:{exc}")
            dt = (time.perf_counter() - t0) * 1000.0
            write_ms.append(dt)
            all_ms.append(dt)

        busy_stats = eng.get_busy_stats()
    finally:
        eng.close()

    out_queue.put(
        {
            "worker_id": worker_id,
            "write_ms": write_ms,
            "read_ms": read_ms,
            "all_ms": all_ms,
            "occ_ok": occ_ok,
            "occ_blocked": occ_blocked,
            "unexpected_errors": unexpected_errors,
            "busy_stats": busy_stats,
        }
    )


def run_p2_b1(seed: int) -> Dict[str, Any]:
    ctx = mp.get_context("spawn")
    n_race_slots = 20
    out: Dict[str, Any] = {}

    for n_procs in (4, 8):
        with tempfile.TemporaryDirectory(prefix=f"ueot_p2_b1_{n_procs}p_") as td:
            db = str(Path(td) / "b1.db")
            with UEOTSQLiteEngine(db) as setup:
                setup.register_actor(Actor("H_ENG", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))
                for s in range(n_race_slots):
                    setup.register_ueo(UEO(f"FP_RACE_{s:02d}", "FUNCTIONAL_POSITION", "Slot", "R", "F"))
                    setup.register_ueo(UEO(f"PHYS_RACE_{s:02d}", "PHYSICAL_INSTANCE", "Pump", "R", "F"))
                    for w in range(n_procs):
                        setup.register_ueo(UEO(f"FP_UNIQ_{w}_{s:02d}", "FUNCTIONAL_POSITION", "Slot", "R", "F"))
                        setup.register_ueo(UEO(f"PHYS_UNIQ_{w}_{s:02d}", "PHYSICAL_INSTANCE", "Pump", "R", "F"))

            barrier = ctx.Barrier(n_procs)
            q: Any = ctx.Queue()
            procs = [
                ctx.Process(target=_b1_worker, args=(db, w, seed, n_race_slots, barrier, q))
                for w in range(n_procs)
            ]
            t0 = time.perf_counter()
            for p in procs:
                p.start()
            for p in procs:
                p.join(timeout=120)
                assert p.exitcode == 0, f"B1 worker exitcode={p.exitcode}"
            wall_s = time.perf_counter() - t0

            worker_res = [q.get(timeout=5) for _ in range(n_procs)]
            all_ms = [v for r in worker_res for v in r["all_ms"]]
            write_ms = [v for r in worker_res for v in r["write_ms"]]
            read_ms = [v for r in worker_res for v in r["read_ms"]]
            occ_ok = sum(r["occ_ok"] for r in worker_res)
            occ_blocked = sum(r["occ_blocked"] for r in worker_res)
            unexpected = [e for r in worker_res for e in r["unexpected_errors"]]
            retries = sum(r["busy_stats"]["busy_retry_count"] for r in worker_res)
            exhausted = sum(r["busy_stats"]["busy_exhausted_count"] for r in worker_res)
            assert not unexpected, f"B1 unexpected errors: {unexpected}"

            with UEOTSQLiteEngine(db) as chk:
                ic = chk._conn.execute("PRAGMA integrity_check;").fetchone()[0]
                violations = int(
                    chk._conn.execute(
                        """
                        SELECT COUNT(*) FROM occupies a JOIN occupies b
                          ON a.occ_id < b.occ_id
                         AND a.cfg = b.cfg AND a.status = 'ACTIVE' AND b.status = 'ACTIVE'
                         AND (a.fp_ueo_id = b.fp_ueo_id OR a.phys_ueo_id = b.phys_ueo_id)
                         AND (a.t_from < b.t_to AND b.t_from < a.t_to)
                        """
                    ).fetchone()[0]
                )
                audit = chk.verify_audit_chain(full_recompute=True)
                assert ic == "ok" and violations == 0 and audit["valid"] is True

            total_ops = len(all_ms)
            entry = {
                "n_procs": n_procs,
                "mode": "bare_phase2_engine",
                "total_ops": total_ops,
                "wall_s": round(wall_s, 4),
                "throughput_ops_s": round(total_ops / wall_s, 2),
                "all_latency": _latency_stats_ms(all_ms),
                "write_latency": _latency_stats_ms(write_ms),
                "read_latency": _latency_stats_ms(read_ms),
                "busy_retries": retries,
                "busy_exhausted": exhausted,
                "occupies_winners": occ_ok,
                "occupies_blocked": occ_blocked,
                "ax02_overlap_violations": violations,
                "integrity_check": ic,
                "audit_valid": audit["valid"],
                "audit_head_seq": audit["head_seq"],
            }
            out[f"{n_procs}_procs"] = entry
            print(
                f"[P2-B1 {n_procs}p bare_phase2] ops={total_ops} wall={wall_s:.4f}s "
                f"thr={entry['throughput_ops_s']:.2f} ops/s "
                f"write_p50/p95/p99={entry['write_latency']['p50_ms']}/{entry['write_latency']['p95_ms']}/{entry['write_latency']['p99_ms']} ms "
                f"occ_win/blk={occ_ok}/{occ_blocked} ax02_violations={violations} audit={audit['valid']}"
            )
    return out


# ----------------------------------------------------------------------
# P2-B2.1: 原生逐条 eng.register_ueo() 写入探针（200 / 500 / 1,000 / 5,000 UEO）
# ----------------------------------------------------------------------
def run_p2_b2_native_writes() -> List[Dict[str, Any]]:
    targets = [200, 500, 1000, 5000]
    results: List[Dict[str, Any]] = []

    for n in targets:
        with tempfile.TemporaryDirectory(prefix=f"ueot_p2_b21_{n}_") as td:
            db = Path(td) / f"native_{n}.db"
            lat_ms: List[float] = []
            with UEOTSQLiteEngine(db) as eng:
                t_start = time.perf_counter()
                for i in range(n):
                    t0 = time.perf_counter()
                    eng.register_ueo(UEO(f"UEO_NAT_{i:05d}", "PHYSICAL_INSTANCE", "Pump", "Primary", "Coolant"))
                    lat_ms.append((time.perf_counter() - t0) * 1000.0)
                total_s = time.perf_counter() - t_start

                eng._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                db_kb = round(db.stat().st_size / 1024.0, 2)

                t0 = time.perf_counter()
                v_full = eng.verify_audit_chain(full_recompute=True)
                verify_full_ms = round((time.perf_counter() - t0) * 1000.0, 3)

                t0 = time.perf_counter()
                v_inc = eng.verify_audit_chain(full_recompute=False)
                verify_inc_ms = round((time.perf_counter() - t0) * 1000.0, 3)

                assert v_full["valid"] is True and v_inc["valid"] is True
                assert v_full["state_hash"] == v_inc["state_hash"]

            first50 = round(sum(lat_ms[:50]) / min(50, len(lat_ms)), 4)
            last50 = round(sum(lat_ms[-50:]) / min(50, len(lat_ms)), 4)
            row = {
                "target_ueos": n,
                "completed_ueos": n,
                "truncated_60s": False,
                "total_s": round(total_s, 4),
                "throughput_writes_s": round(n / total_s, 2),
                "first_50_mean_ms": first50,
                "last_50_mean_ms": last50,
                "latency": _latency_stats_ms(lat_ms),
                "db_size_kb": db_kb,
                "verify_full_recompute_ms": verify_full_ms,
                "verify_incremental_ms": verify_inc_ms,
                "audit_valid": True,
            }
            results.append(row)
            print(
                f"[P2-B2.1 native {n}] completed={n} total={total_s:.4f}s "
                f"first50={first50:.3f}ms last50={last50:.3f}ms "
                f"p50/p95/p99={row['latency']['p50_ms']}/{row['latency']['p95_ms']}/{row['latency']['p99_ms']}ms "
                f"verify_full={verify_full_ms:.2f}ms db={db_kb}KB"
            )
    return results


# ----------------------------------------------------------------------
# P2-B2.2: 1,000 / 5,000 / 10,000 UEO 规模查询与审计核验曲线（与 Phase 1 B2.2 同口径）
# ----------------------------------------------------------------------
def _bulk_build_phase2_db(db_path: Path, n_ueos: int) -> Tuple[float, float]:
    """
    以严格等价于 Phase 1 B2.2 的数据结构批量构建 Phase 2 数据库：
      - 1 个 actor
      - n_ueos 个 UEO（偶数索引 FUNCTIONAL_POSITION，奇数索引 PHYSICAL_INSTANCE）
      - n_ueos 条 representations（每 UEO 1 条，含 dn/pn 参数）
      - n_ueos // 2 条 occupies（每对 FP + PHYS 一条）
      - n_ueos 条 assertions + n_ueos 条 historical_ledger
      - n_ueos 条完整 audit_ledger（末条绑定精确 12 表 state_hash）+ 完整 audit_state_digest
    """
    t0 = time.perf_counter()
    eng = UEOTSQLiteEngine(db_path)
    try:
        cur = eng._conn.cursor()
        cur.execute("BEGIN IMMEDIATE")
        digests: Dict[str, List[int]] = {t: [0, 0] for t, _ in AUDITED_STATE_TABLES}

        def _add(table: str, vals: Tuple[Any, ...]) -> None:
            digests[table][0] = (digests[table][0] + _row_digest_int(table, vals)) % MOD_2_256
            digests[table][1] += 1

        ts = _utc_now_iso()
        actor_row = ("H_ENG", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer")
        cur.execute("INSERT INTO actors (actor_id, actor_type, role) VALUES (?, ?, ?)", actor_row)
        _add("actors", actor_row)

        ueo_rows = []
        rep_rows = []
        occ_rows = []
        asn_rows = []
        hl_rows = []

        for i in range(n_ueos):
            kind = "FUNCTIONAL_POSITION" if (i % 2 == 0) else "PHYSICAL_INSTANCE"
            uid = f"UEO_S_{i:05d}"
            u_row = (uid, kind, "PumpSlot" if i % 2 == 0 else "Pump", "Primary", "Coolant")
            ueo_rows.append(u_row)
            _add("ueos", u_row)

            rep_cls = "REP_2D_TOPOLOGY" if (i % 2 == 0) else "REP_3D_GEOMETRY"
            params_json = canonical_json({"dn": 300, "pn": 16, "material": "316L"})
            r_row = (f"REP_S_{i:05d}", rep_cls, uid, "CFG-SCALE", params_json, f"uri://{uid}")
            rep_rows.append(r_row)
            _add("representations", r_row)

            if i % 2 == 1:
                fp_uid = f"UEO_S_{i-1:05d}"
                o_row = (f"OCC_S_{i//2:05d}", fp_uid, uid, "CFG-SCALE", 100, 500, "H_ENG", "ACTIVE")
                occ_rows.append(o_row)
                _add("occupies", o_row)

            aid = f"ASN_S_{i:05d}"
            val_json = canonical_json(15.0 + (i % 50) * 0.1)
            prov_json = canonical_json({"batch": "scale"})
            a_row = (
                aid, uid, "design_pressure", val_json, "MPa", "Design", "SCALE", "CFG-SCALE",
                100, 500, 110, prov_json, "H_ENG", 1, "ACTIVE", 0, 0, 1, None,
            )
            asn_rows.append(a_row)
            _add("assertions", a_row)

            hl_id = i + 1
            hl_detail = canonical_json({"aid": aid, "cfg": "CFG-SCALE", "role": "Design", "value": 15.0 + (i % 50) * 0.1})
            h_row = (hl_id, "ASSERTION_RECORDED", hl_detail, ts)
            hl_rows.append(h_row)
            _add("historical_ledger", h_row)

        cur.executemany("INSERT INTO ueos (uid, kind, obj_type, role, function) VALUES (?, ?, ?, ?, ?)", ueo_rows)
        cur.executemany(
            "INSERT INTO representations (rep_id, rep_class, anchor_ueo, cfg, params_json, source_uri) VALUES (?, ?, ?, ?, ?, ?)",
            rep_rows,
        )
        cur.executemany(
            "INSERT INTO occupies (occ_id, fp_ueo_id, phys_ueo_id, cfg, t_from, t_to, authority_ref, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            occ_rows,
        )
        cur.executemany(
            """
            INSERT INTO assertions (
                aid, ueo_id, prop, value_json, unit, value_role, context, cfg,
                t_from, t_to, recorded_at, provenance_json, authority_holder,
                is_human_authority, status, deleted, is_false, historically_queryable, supersedes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            asn_rows,
        )
        cur.executemany(
            "INSERT INTO historical_ledger (id, event, detail_json, created_at) VALUES (?, ?, ?, ?)",
            hl_rows,
        )

        # 写入 audit_state_digest
        final_digests = {t: (digests[t][0], digests[t][1]) for t, _ in AUDITED_STATE_TABLES}
        final_state_hash = _finalize_state_hash(final_digests)
        for t, _ in AUDITED_STATE_TABLES:
            cur.execute(
                """
                INSERT INTO audit_state_digest (table_name, row_count, acc_hex)
                VALUES (?, ?, ?)
                ON CONFLICT(table_name) DO UPDATE SET row_count=excluded.row_count, acc_hex=excluded.acc_hex
                """,
                (t, final_digests[t][1], f"{final_digests[t][0]:064x}"),
            )

        # 写入 n_ueos 条合法连续 audit_ledger（末条绑定 final_state_hash）
        audit_rows = []
        prev_hash = GENESIS_HASH
        for seq in range(1, n_ueos + 1):
            sh = final_state_hash if seq == n_ueos else stable_hash({"seq": seq, "scale": n_ueos})
            payload_json = canonical_json({"seq": seq, "uid": f"UEO_S_{seq-1:05d}"})
            eh = stable_hash(
                {
                    "seq": seq,
                    "timestamp_utc": ts,
                    "action": "BULK_SCALE_SEED",
                    "entity_type": "UEO",
                    "entity_id": f"UEO_S_{seq-1:05d}",
                    "payload_json": payload_json,
                    "state_hash": sh,
                    "prev_hash": prev_hash,
                }
            )
            audit_rows.append((seq, ts, "BULK_SCALE_SEED", "UEO", f"UEO_S_{seq-1:05d}", payload_json, sh, prev_hash, eh))
            prev_hash = eh

        cur.executemany(
            """
            INSERT INTO audit_ledger (
                seq, timestamp_utc, action, entity_type, entity_id, payload_json, state_hash, prev_hash, entry_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            audit_rows,
        )
        cur.execute("COMMIT")
        eng._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
        eng._conn.execute("ANALYZE;")
    finally:
        eng.close()

    build_s = round(time.perf_counter() - t0, 4)
    db_kb = round(db_path.stat().st_size / 1024.0, 2)
    return build_s, db_kb


def run_p2_b2_scale_curve(seed: int) -> List[Dict[str, Any]]:
    scales = [1000, 5000, 10000]
    rng = random.Random(seed)
    results: List[Dict[str, Any]] = []

    for n in scales:
        with tempfile.TemporaryDirectory(prefix=f"ueot_p2_scale_{n}_") as td:
            db = Path(td) / f"scale_{n}.db"
            build_s, db_kb = _bulk_build_phase2_db(db, n)

            with UEOTSQLiteEngine(db) as eng:
                # 先校验完整通过
                v0 = eng.verify_audit_chain(full_recompute=True)
                assert v0["valid"] is True, v0
                v0_inc = eng.verify_audit_chain(full_recompute=False)
                assert v0_inc["valid"] is True and v0_inc["state_hash"] == v0["state_hash"]

                n_queries = 100
                replay_ms: List[float] = []
                occ_ms: List[float] = []
                cross_ms: List[float] = []

                for _ in range(n_queries):
                    idx = rng.randrange(0, n)
                    uid = f"UEO_S_{idx:05d}"
                    fp_idx = (idx // 2) * 2
                    fp_uid = f"UEO_S_{fp_idx:05d}"

                    t0 = time.perf_counter()
                    hits = eng.query_historical_replay(uid, "design_pressure", "CFG-SCALE", 150, 200)
                    replay_ms.append((time.perf_counter() - t0) * 1000.0)
                    assert len(hits) == 1

                    t0 = time.perf_counter()
                    occs = eng.get_occupies(fp_ueo_id=fp_uid, cfg="CFG-SCALE", t_valid=150)
                    occ_ms.append((time.perf_counter() - t0) * 1000.0)
                    assert len(occs) == 1

                    t0 = time.perf_counter()
                    cc = eng.check_occupies_cross_layer_consistency(fp_uid, "CFG-SCALE", ["dn", "pn"], t_valid=150)
                    cross_ms.append((time.perf_counter() - t0) * 1000.0)
                    assert cc["status"] == "CONSISTENT", cc

                # 5 次 verify_audit_chain(full_recompute=True) & full_recompute=False
                v_full_ms: List[float] = []
                v_inc_ms: List[float] = []
                hash_full_ms: List[float] = []
                for _ in range(5):
                    t0 = time.perf_counter()
                    vr = eng.verify_audit_chain(full_recompute=True)
                    v_full_ms.append((time.perf_counter() - t0) * 1000.0)
                    assert vr["valid"] is True

                    t0 = time.perf_counter()
                    vr2 = eng.verify_audit_chain(full_recompute=False)
                    v_inc_ms.append((time.perf_counter() - t0) * 1000.0)
                    assert vr2["valid"] is True

                    t0 = time.perf_counter()
                    _ = eng.compute_state_hash(full_recompute=True)
                    hash_full_ms.append((time.perf_counter() - t0) * 1000.0)

                biz_rows = sum(
                    int(eng._conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0])
                    for t, _ in AUDITED_STATE_TABLES
                )

            row = {
                "n_ueos": n,
                "total_business_rows": biz_rows,
                "audit_entries": n,
                "bulk_build_s": build_s,
                "db_size_kb": db_kb,
                "query_historical_replay": _latency_stats_ms(replay_ms),
                "get_occupies": _latency_stats_ms(occ_ms),
                "check_occupies_cross_layer": _latency_stats_ms(cross_ms),
                "verify_audit_full_recompute": _latency_stats_ms(v_full_ms),
                "verify_audit_incremental": _latency_stats_ms(v_inc_ms),
                "compute_state_hash_full": _latency_stats_ms(hash_full_ms),
            }
            results.append(row)
            print(
                f"[P2-B2.2 scale {n}] biz_rows={biz_rows} db={db_kb}KB "
                f"replay_p50/p95/p99={row['query_historical_replay']['p50_ms']}/{row['query_historical_replay']['p95_ms']}/{row['query_historical_replay']['p99_ms']}ms "
                f"occ_p50/p95/p99={row['get_occupies']['p50_ms']}/{row['get_occupies']['p95_ms']}/{row['get_occupies']['p99_ms']}ms "
                f"cross_p50/p95/p99={row['check_occupies_cross_layer']['p50_ms']}/{row['check_occupies_cross_layer']['p95_ms']}/{row['check_occupies_cross_layer']['p99_ms']}ms "
                f"verify_full_mean={row['verify_audit_full_recompute']['mean_ms']}ms verify_inc_mean={row['verify_audit_incremental']['mean_ms']}ms"
            )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT Phase 2 Hardening Benchmark Suite")
    parser.add_argument("--seed", type=int, default=20261217)
    parser.add_argument("--json", default="phase2_benchmark_results.json")
    args = parser.parse_args()

    started_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    print(f"=== UEOT Phase 2 Hardening Benchmark (seed={args.seed}, evidence_tag={BENCHMARK_EVIDENCE_TAG}) ===")
    b1 = run_p2_b1(args.seed)
    b21 = run_p2_b2_native_writes()
    b22 = run_p2_b2_scale_curve(args.seed)
    finished_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # 只读参考 Phase 1 基准数据（若存在）用于对照汇总
    p1_ref: Optional[Dict[str, Any]] = None
    if PHASE1_BENCH_JSON.exists():
        p1_ref = json.loads(PHASE1_BENCH_JSON.read_text(encoding="utf-8"))

    payload = {
        "suite": "UEOT_PHASE2_BENCHMARK",
        "evidence_tag": BENCHMARK_EVIDENCE_TAG,
        "redlines": dict(REDLINES),
        "seed": args.seed,
        "started_utc": started_utc,
        "finished_utc": finished_utc,
        "environment": {
            "platform": platform.platform(),
            "machine": platform.machine(),
            "python_version": platform.python_version(),
            "sqlite_version": sqlite3.sqlite_version,
            "cpu_count": os.cpu_count(),
        },
        "p2_b1_bare_wal_concurrency": b1,
        "p2_b21_native_writes": b21,
        "p2_b22_scale_curve": b22,
        "phase1_baseline_present": p1_ref is not None,
    }
    Path(args.json).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"=== Phase 2 Benchmark DONE -> {args.json} ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
