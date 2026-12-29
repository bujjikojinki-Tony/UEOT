#!/usr/bin/env python3
"""
UEOT Phase 1 R2 数据底座高并发 WAL 压测与规模化性能基准套件（run_wal_benchmark.py）

严格治理与证据红线声明：
  - 本脚本严格标注为 `SYNTHETIC_BENCHMARK_ONLY`，所有压测数据均为合成数据，
    不构成真实工业/核电生产环境性能认证或 `Industrial Validation = PASS`。
  - 只读引用 `UEOT-DATA-BASE-PHASE1-R2/`，全程使用 `PYTHONDONTWRITEBYTECODE=1 python3 -B`
    并强制 `sys.dont_write_bytecode = True`，绝不修改 R2 内任何文件或产生 `__pycache__`。
  - UEOT-V1.0 = READ_ONLY | Baseline Update = NO_GO | Current Verdict = MAJOR_REVISION / NO_GO
  - theory_PASS = 0 | Industrial Validation = NOT_RUN | CL-010a = UNPROVEN | CL-010b = UNPROVEN
  - global_originality_claim = NOT_CLAIMED
  - Status = PHASE1_BENCH_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import multiprocessing
import os
import platform
import random
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.dont_write_bytecode = True
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"

BENCH_DIR = Path(__file__).resolve().parent
R2_DIR = BENCH_DIR.parent / "UEOT-DATA-BASE-PHASE1-R2"

if str(R2_DIR) not in sys.path:
    sys.path.insert(0, str(R2_DIR))

from ueot_db_engine import (  # noqa: E402
    AUDITED_STATE_TABLES,
    GENESIS_HASH,
    Actor,
    OccupiesRelation,
    QualifiedAssertion,
    Representation,
    UEO,
    UEOTSQLiteEngine,
    canonical_json,
    stable_hash,
)

BENCH_REDLINES: Dict[str, Any] = {
    "Evidence_Tag": "SYNTHETIC_BENCHMARK_ONLY",
    "UEOT-V1.0": "READ_ONLY",
    "Baseline_Update": "NO_GO",
    "Current_Verdict": "MAJOR_REVISION / NO_GO",
    "theory_PASS": 0,
    "Industrial_Validation": "NOT_RUN",
    "CL-010a": "UNPROVEN",
    "CL-010b": "UNPROVEN",
    "global_originality_claim": "NOT_CLAIMED",
    "Submission_Status": "PHASE1_BENCH_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW",
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def percentile(values: Sequence[float], p: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    if len(s) == 1:
        return float(s[0])
    k = (len(s) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(s[int(k)])
    return float(s[f] + (s[c] - s[f]) * (k - f))


def latency_stats_ms(samples_ms: Sequence[float]) -> Dict[str, Any]:
    if not samples_ms:
        return {"count": 0, "min_ms": 0.0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "max_ms": 0.0, "mean_ms": 0.0}
    return {
        "count": len(samples_ms),
        "min_ms": round(min(samples_ms), 3),
        "p50_ms": round(percentile(samples_ms, 50), 3),
        "p95_ms": round(percentile(samples_ms, 95), 3),
        "p99_ms": round(percentile(samples_ms, 99), 3),
        "max_ms": round(max(samples_ms), 3),
        "mean_ms": round(sum(samples_ms) / len(samples_ms), 3),
    }


def collect_env_info() -> Dict[str, Any]:
    cpu_brand = "unknown"
    mem_bytes = 0
    try:
        cpu_brand = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
    except Exception:
        pass
    try:
        mem_bytes = int(subprocess.check_output(["sysctl", "-n", "hw.memsize"], text=True).strip())
    except Exception:
        pass
    return {
        "timestamp_utc": utc_now_iso(),
        "python_version": sys.version.replace("\n", " "),
        "sqlite3_version": sqlite3.sqlite_version,
        "platform": platform.platform(),
        "machine": platform.machine(),
        "cpu_brand": cpu_brand,
        "cpu_count": os.cpu_count(),
        "memory_gb": round(mem_bytes / (1024 ** 3), 2) if mem_bytes else None,
        "r2_baseline_dir": str(R2_DIR),
        "bench_output_dir": str(BENCH_DIR),
    }


def is_sqlite_busy_error(exc: BaseException) -> bool:
    if not isinstance(exc, sqlite3.OperationalError):
        return False
    msg = str(exc).lower()
    return ("locked" in msg) or ("busy" in msg)


def check_db_integrity_and_ax02(db_path: str) -> Dict[str, Any]:
    eng = UEOTSQLiteEngine(db_path)
    try:
        integrity_rows = eng._conn.execute("PRAGMA integrity_check;").fetchall()
        integrity_val = str(integrity_rows[0][0]) if integrity_rows else "UNKNOWN"
        audit_res = eng.verify_audit_chain()

        # AX-02 overlap check across all ACTIVE occupies rows
        overlaps = eng._conn.execute(
            """
            SELECT a.occ_id AS occ_a, b.occ_id AS occ_b, a.cfg,
                   a.fp_ueo_id AS fp_a, b.fp_ueo_id AS fp_b,
                   a.phys_ueo_id AS phys_a, b.phys_ueo_id AS phys_b,
                   a.t_from AS a_from, a.t_to AS a_to,
                   b.t_from AS b_from, b.t_to AS b_to
            FROM occupies a
            JOIN occupies b
              ON a.occ_id < b.occ_id
             AND a.cfg = b.cfg
             AND a.status = 'ACTIVE'
             AND b.status = 'ACTIVE'
             AND (a.fp_ueo_id = b.fp_ueo_id OR a.phys_ueo_id = b.phys_ueo_id)
             AND (a.t_from < b.t_to AND b.t_from < a.t_to)
            ORDER BY a.occ_id ASC, b.occ_id ASC
            """
        ).fetchall()
        overlap_list = [dict(r) for r in overlaps]

        # Count distinct contested (fp/phys) slots that ended up with >1 ACTIVE overlapping row
        violated_fp_slots = eng._conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT cfg, fp_ueo_id FROM occupies WHERE status = 'ACTIVE'
                GROUP BY cfg, fp_ueo_id HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]
        violated_phys_slots = eng._conn.execute(
            """
            SELECT COUNT(*) FROM (
                SELECT cfg, phys_ueo_id FROM occupies WHERE status = 'ACTIVE'
                GROUP BY cfg, phys_ueo_id HAVING COUNT(*) > 1
            )
            """
        ).fetchone()[0]

        # Count rows in key tables
        counts = {}
        for tbl, _ in AUDITED_STATE_TABLES:
            counts[tbl] = int(eng._conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0])
        counts["audit_ledger"] = int(eng._conn.execute("SELECT COUNT(*) FROM audit_ledger").fetchone()[0])

        return {
            "pragma_integrity_check": integrity_val,
            "audit_chain_valid": bool(audit_res["valid"]),
            "audit_chain_reason": audit_res["reason"],
            "audit_total_entries": audit_res["total_entries"],
            "audit_head_seq": audit_res["head_seq"],
            "audit_head_hash": audit_res["head_hash"],
            "state_hash": audit_res.get("state_hash") or eng.compute_state_hash(),
            "ax02_overlap_violation_count": len(overlap_list),
            "ax02_violated_fp_slots": int(violated_fp_slots),
            "ax02_violated_phys_slots": int(violated_phys_slots),
            "ax02_overlap_samples": overlap_list[:10],
            "table_counts": counts,
        }
    finally:
        eng.close()


# ======================================================================
# B1: Multi-process SQLite WAL Concurrency & Lock Contention
# ======================================================================
def _b1_exec_with_mode(
    eng: UEOTSQLiteEngine,
    mode: str,
    is_write: bool,
    fn,
    rng: random.Random,
    max_retries: int = 25,
) -> Tuple[str, float, int, int, Optional[str]]:
    """
    Execute fn() under one of 3 modes:
      - 'bare_r2': direct call to R2 engine, no retry, no extra BEGIN IMMEDIATE
      - 'retry_backoff_only': direct call to R2 engine, retry with exponential backoff on SQLITE_BUSY
      - 'retry_plus_immediate_tx': BEGIN IMMEDIATE before write + exponential backoff retry on SQLITE_BUSY
    Returns: (outcome, latency_ms, busy_triggers, retries_used, error_msg)
      outcome in {'OK', 'EXPECTED_CONFLICT', 'BUSY_EXHAUSTED', 'ERROR'}
    """
    t0 = time.perf_counter()
    busy_triggers = 0
    retries_used = 0
    attempts = 1 if mode == "bare_r2" else max_retries

    for attempt in range(attempts):
        used_immediate = False
        try:
            if mode == "retry_plus_immediate_tx" and is_write:
                eng._conn.execute("BEGIN IMMEDIATE")
                used_immediate = True
            fn()
            if used_immediate and eng._conn.in_transaction:
                eng._conn.commit()
            return ("OK", (time.perf_counter() - t0) * 1000.0, busy_triggers, retries_used, None)
        except ValueError as ve:
            if eng._conn.in_transaction:
                eng._conn.rollback()
            msg = str(ve)
            if "BLOCK_SET conflict" in msg or "already exists" in msg:
                return ("EXPECTED_CONFLICT", (time.perf_counter() - t0) * 1000.0, busy_triggers, retries_used, msg)
            return ("ERROR", (time.perf_counter() - t0) * 1000.0, busy_triggers, retries_used, f"ValueError: {msg}")
        except sqlite3.OperationalError as oe:
            if eng._conn.in_transaction:
                try:
                    eng._conn.rollback()
                except Exception:
                    pass
            if is_sqlite_busy_error(oe):
                busy_triggers += 1
                if mode == "bare_r2" or attempt == attempts - 1:
                    return ("BUSY_EXHAUSTED", (time.perf_counter() - t0) * 1000.0, busy_triggers, retries_used, str(oe))
                retries_used += 1
                # Exponential backoff with jitter (2ms .. 120ms)
                sleep_s = min(0.12, 0.002 * (1.6 ** min(attempt, 10))) + rng.uniform(0.0005, 0.004)
                time.sleep(sleep_s)
                continue
            return ("ERROR", (time.perf_counter() - t0) * 1000.0, busy_triggers, retries_used, f"OperationalError: {oe}")
        except Exception as ex:
            if eng._conn.in_transaction:
                try:
                    eng._conn.rollback()
                except Exception:
                    pass
            return ("ERROR", (time.perf_counter() - t0) * 1000.0, busy_triggers, retries_used, f"{type(ex).__name__}: {ex}")

    return ("BUSY_EXHAUSTED", (time.perf_counter() - t0) * 1000.0, busy_triggers, retries_used, "max_retries_exceeded")


def _b1_worker_proc(
    worker_id: int,
    n_procs: int,
    db_path: str,
    mode: str,
    seed: int,
    n_writes_per_worker: int,
    n_reads_per_worker: int,
    n_race_slots_fp: int,
    n_race_slots_phys: int,
    barrier: Any,
    out_queue: Any,
) -> None:
    sys.dont_write_bytecode = True
    rng = random.Random(seed + worker_id * 1009)
    eng = UEOTSQLiteEngine(db_path)
    if mode == "retry_plus_immediate_tx":
        eng._conn.execute("PRAGMA busy_timeout=15000;")
    elif mode == "retry_backoff_only":
        eng._conn.execute("PRAGMA busy_timeout=5000;")

    stats: Dict[str, Any] = {
        "worker_id": worker_id,
        "latencies_ms": {"write": [], "read": [], "occupies_race": []},
        "outcomes": {
            "write": {"OK": 0, "EXPECTED_CONFLICT": 0, "BUSY_EXHAUSTED": 0, "ERROR": 0},
            "read": {"OK": 0, "EXPECTED_CONFLICT": 0, "BUSY_EXHAUSTED": 0, "ERROR": 0},
            "occupies_race": {"OK": 0, "EXPECTED_CONFLICT": 0, "BUSY_EXHAUSTED": 0, "ERROR": 0},
        },
        "busy_triggers": 0,
        "retries_used": 0,
        "retry_recovered": 0,
        "errors": [],
    }

    try:
        # Phase 1: Synchronized start for mixed concurrent writes + reads
        barrier.wait()
        t_start = time.perf_counter()

        # Interleave writes (UEO + Assertion) and cross-layer reads
        ops_plan: List[Tuple[str, int]] = []
        for i in range(n_writes_per_worker):
            ops_plan.append(("write_ueo_asn", i))
        for i in range(n_reads_per_worker):
            ops_plan.append(("read_mix", i))
        rng.shuffle(ops_plan)

        for kind, idx in ops_plan:
            if kind == "write_ueo_asn":
                uid = f"FP-W{worker_id}-{idx:04d}"
                aid = f"ASN-W{worker_id}-{idx:04d}"

                def do_write_ueo() -> None:
                    eng.register_ueo(UEO(uid, "FUNCTIONAL_POSITION", "Valve", "Control", "Isolation"))

                out, lat, bcnt, rcnt, err = _b1_exec_with_mode(eng, mode, True, do_write_ueo, rng)
                stats["latencies_ms"]["write"].append(lat)
                stats["outcomes"]["write"][out] += 1
                stats["busy_triggers"] += bcnt
                stats["retries_used"] += rcnt
                if bcnt > 0 and out in ("OK", "EXPECTED_CONFLICT"):
                    stats["retry_recovered"] += 1
                if err and out in ("ERROR", "BUSY_EXHAUSTED"):
                    stats["errors"].append(f"write_ueo({uid}): {err}")

                if out == "OK":
                    def do_write_asn() -> None:
                        eng.add_assertion(
                            QualifiedAssertion(
                                aid=aid,
                                ueo_id=uid,
                                prop="design_pressure",
                                value=15.5 + (idx % 5) * 0.1,
                                unit="MPa",
                                value_role="Design",
                                context="B1_WAL_BENCH",
                                cfg="CFG-BENCH",
                                t_from=0,
                                t_to=1000,
                                recorded_at=10,
                                provenance={"worker": worker_id, "idx": idx},
                                authority_holder="ENG-LEAD-01",
                                is_human_authority=True,
                            )
                        )

                    out2, lat2, bcnt2, rcnt2, err2 = _b1_exec_with_mode(eng, mode, True, do_write_asn, rng)
                    stats["latencies_ms"]["write"].append(lat2)
                    stats["outcomes"]["write"][out2] += 1
                    stats["busy_triggers"] += bcnt2
                    stats["retries_used"] += rcnt2
                    if bcnt2 > 0 and out2 in ("OK", "EXPECTED_CONFLICT"):
                        stats["retry_recovered"] += 1
                    if err2 and out2 in ("ERROR", "BUSY_EXHAUSTED"):
                        stats["errors"].append(f"write_asn({aid}): {err2}")
            else:
                seed_idx = idx % 10

                def do_read() -> None:
                    if idx % 2 == 0:
                        eng.query_historical_replay(
                            f"FP-SEED-{seed_idx:03d}", "design_pressure", "CFG-BENCH", t_valid=50, t_as_of=100
                        )
                    else:
                        eng.get_occupies(fp_ueo_id=f"FP-SEED-{seed_idx:03d}", cfg="CFG-BENCH", t_valid=50)

                out, lat, bcnt, rcnt, err = _b1_exec_with_mode(eng, mode, False, do_read, rng)
                stats["latencies_ms"]["read"].append(lat)
                stats["outcomes"]["read"][out] += 1
                stats["busy_triggers"] += bcnt
                stats["retries_used"] += rcnt
                if bcnt > 0 and out == "OK":
                    stats["retry_recovered"] += 1
                if err and out in ("ERROR", "BUSY_EXHAUSTED"):
                    stats["errors"].append(f"read({idx}): {err}")

        # Phase 2: Synchronized AX-02 occupies conflict race (same FP, overlapping [100, 200))
        for slot in range(n_race_slots_fp):
            barrier.wait()
            fp_id = f"FP-RACE-{slot:03d}"
            phys_id = f"PHYS-RACE-FP-{slot:03d}-W{worker_id}"
            occ_id = f"OCC-RACE-FP-{slot:03d}-W{worker_id}"

            def do_race_fp() -> None:
                eng.register_occupies(occ_id, fp_id, phys_id, "CFG-RACE", 100, 200, "ENG-LEAD-01")

            out, lat, bcnt, rcnt, err = _b1_exec_with_mode(eng, mode, True, do_race_fp, rng)
            stats["latencies_ms"]["occupies_race"].append(lat)
            stats["outcomes"]["occupies_race"][out] += 1
            stats["busy_triggers"] += bcnt
            stats["retries_used"] += rcnt
            if bcnt > 0 and out in ("OK", "EXPECTED_CONFLICT"):
                stats["retry_recovered"] += 1
            if err and out in ("ERROR", "BUSY_EXHAUSTED"):
                stats["errors"].append(f"race_fp({occ_id}): {err}")

        # Phase 3: Synchronized AX-02 occupies conflict race (same PHYS, overlapping [100, 200))
        for slot in range(n_race_slots_phys):
            barrier.wait()
            fp_id = f"FP-RACE-PHYS-{slot:03d}-W{worker_id}"
            phys_id = f"PHYS-RACE-SHARED-{slot:03d}"
            occ_id = f"OCC-RACE-PHYS-{slot:03d}-W{worker_id}"

            def do_race_phys() -> None:
                eng.register_occupies(occ_id, fp_id, phys_id, "CFG-RACE", 100, 200, "ENG-LEAD-01")

            out, lat, bcnt, rcnt, err = _b1_exec_with_mode(eng, mode, True, do_race_phys, rng)
            stats["latencies_ms"]["occupies_race"].append(lat)
            stats["outcomes"]["occupies_race"][out] += 1
            stats["busy_triggers"] += bcnt
            stats["retries_used"] += rcnt
            if bcnt > 0 and out in ("OK", "EXPECTED_CONFLICT"):
                stats["retry_recovered"] += 1
            if err and out in ("ERROR", "BUSY_EXHAUSTED"):
                stats["errors"].append(f"race_phys({occ_id}): {err}")

        stats["elapsed_s"] = round(time.perf_counter() - t_start, 4)
    finally:
        eng.close()
        out_queue.put(stats)


def run_b1_single_case(
    n_procs: int,
    mode: str,
    seed: int,
    n_writes_per_worker: int,
    n_reads_per_worker: int,
    n_race_slots_fp: int,
    n_race_slots_phys: int,
    log_fn,
) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix=f"ueot_b1_{mode}_{n_procs}p_") as td:
        db_path = os.path.join(td, "b1_wal.db")
        eng = UEOTSQLiteEngine(db_path)
        eng.register_actor(Actor("ENG-LEAD-01", "HUMAN_GOVERNED_AUTHORITY", "Lead Engineer"))

        # Seed baseline objects for concurrent reads
        for i in range(10):
            fp = f"FP-SEED-{i:03d}"
            ph = f"PHYS-SEED-{i:03d}"
            eng.register_ueo(UEO(fp, "FUNCTIONAL_POSITION", "Pump", "Cooling", "Circulation"))
            eng.register_ueo(UEO(ph, "PHYSICAL_INSTANCE", "PumpUnit", "Installed", "Circulation"))
            eng.register_occupies(f"OCC-SEED-{i:03d}", fp, ph, "CFG-BENCH", 0, 1000, "ENG-LEAD-01")
            eng.add_assertion(
                QualifiedAssertion(
                    aid=f"ASN-SEED-{i:03d}",
                    ueo_id=fp,
                    prop="design_pressure",
                    value=12.0,
                    unit="MPa",
                    value_role="Design",
                    context="SEED",
                    cfg="CFG-BENCH",
                    t_from=0,
                    t_to=1000,
                    recorded_at=1,
                    provenance={"seed": True},
                    authority_holder="ENG-LEAD-01",
                    is_human_authority=True,
                )
            )

        # Seed targets for same-FP race
        for slot in range(n_race_slots_fp):
            eng.register_ueo(UEO(f"FP-RACE-{slot:03d}", "FUNCTIONAL_POSITION", "Valve", "Safety", "Relief"))
            for w in range(n_procs):
                eng.register_ueo(
                    UEO(f"PHYS-RACE-FP-{slot:03d}-W{w}", "PHYSICAL_INSTANCE", "ValveUnit", "Candidate", "Relief")
                )

        # Seed targets for same-PHYS race
        for slot in range(n_race_slots_phys):
            eng.register_ueo(UEO(f"PHYS-RACE-SHARED-{slot:03d}", "PHYSICAL_INSTANCE", "MotorUnit", "Shared", "Drive"))
            for w in range(n_procs):
                eng.register_ueo(
                    UEO(f"FP-RACE-PHYS-{slot:03d}-W{w}", "FUNCTIONAL_POSITION", "MotorSlot", "Candidate", "Drive")
                )

        eng.close()

        ctx = multiprocessing.get_context("spawn")
        barrier = ctx.Barrier(n_procs)
        q = ctx.Queue()
        procs = []
        t0 = time.perf_counter()
        for w in range(n_procs):
            p = ctx.Process(
                target=_b1_worker_proc,
                args=(
                    w,
                    n_procs,
                    db_path,
                    mode,
                    seed,
                    n_writes_per_worker,
                    n_reads_per_worker,
                    n_race_slots_fp,
                    n_race_slots_phys,
                    barrier,
                    q,
                ),
            )
            p.start()
            procs.append(p)

        worker_results = [q.get() for _ in range(n_procs)]
        for p in procs:
            p.join()
        wall_s = time.perf_counter() - t0

        # Aggregate metrics
        all_lat: List[float] = []
        lat_by_op: Dict[str, List[float]] = {"write": [], "read": [], "occupies_race": []}
        outcomes_total: Dict[str, Dict[str, int]] = {
            "write": {"OK": 0, "EXPECTED_CONFLICT": 0, "BUSY_EXHAUSTED": 0, "ERROR": 0},
            "read": {"OK": 0, "EXPECTED_CONFLICT": 0, "BUSY_EXHAUSTED": 0, "ERROR": 0},
            "occupies_race": {"OK": 0, "EXPECTED_CONFLICT": 0, "BUSY_EXHAUSTED": 0, "ERROR": 0},
        }
        busy_triggers = 0
        retries_used = 0
        retry_recovered = 0
        sample_errors: List[str] = []

        for wr in worker_results:
            busy_triggers += wr["busy_triggers"]
            retries_used += wr["retries_used"]
            retry_recovered += wr["retry_recovered"]
            for op in ("write", "read", "occupies_race"):
                lat_by_op[op].extend(wr["latencies_ms"][op])
                all_lat.extend(wr["latencies_ms"][op])
                for k, v in wr["outcomes"][op].items():
                    outcomes_total[op][k] += v
            sample_errors.extend(wr["errors"][:3])

        total_ops = len(all_lat)
        total_busy_exhausted = sum(outcomes_total[op]["BUSY_EXHAUSTED"] for op in outcomes_total)
        ops_hitting_busy = retry_recovered + total_busy_exhausted
        retry_success_rate = round(retry_recovered / ops_hitting_busy, 4) if ops_hitting_busy > 0 else 1.0

        post_check = check_db_integrity_and_ax02(db_path)

        res = {
            "n_procs": n_procs,
            "mode": mode,
            "wall_time_s": round(wall_s, 4),
            "total_ops": total_ops,
            "throughput_ops_per_s": round(total_ops / wall_s, 2) if wall_s > 0 else 0.0,
            "latency_overall_ms": latency_stats_ms(all_lat),
            "latency_by_op_ms": {op: latency_stats_ms(vals) for op, vals in lat_by_op.items()},
            "outcomes": outcomes_total,
            "sqlite_busy_trigger_count": busy_triggers,
            "retries_used": retries_used,
            "ops_hitting_busy": ops_hitting_busy,
            "retry_recovered_ops": retry_recovered,
            "busy_exhausted_ops": total_busy_exhausted,
            "retry_success_rate": retry_success_rate,
            "contested_slots_total": n_race_slots_fp + n_race_slots_phys,
            "occupies_race_succeeded": outcomes_total["occupies_race"]["OK"],
            "occupies_race_blocked_conflict": outcomes_total["occupies_race"]["EXPECTED_CONFLICT"],
            "sample_errors": sample_errors[:8],
            "post_verification": post_check,
        }
        log_fn(
            f"[B1] procs={n_procs} mode={mode:<24s} ops={total_ops} wall={wall_s:.2f}s "
            f"tput={res['throughput_ops_per_s']:.1f} ops/s "
            f"P50/P95/P99={res['latency_overall_ms']['p50_ms']}/{res['latency_overall_ms']['p95_ms']}/{res['latency_overall_ms']['p99_ms']}ms "
            f"BUSY={busy_triggers} exhausted={total_busy_exhausted} retry_ok={retry_success_rate:.2%} "
            f"integrity={post_check['pragma_integrity_check']} audit_valid={post_check['audit_chain_valid']} "
            f"ax02_leaks={post_check['ax02_overlap_violation_count']}"
        )
        return res


# ======================================================================
# B2: Scale Curve (1,000 / 5,000 / 10,000 UEOs)
# ======================================================================
def run_b2_native_api_ingest_probe(
    scales: Sequence[int],
    timeout_s: float,
    log_fn,
) -> List[Dict[str, Any]]:
    """
    Measure R2's unmodified per-commit API ingest time (where every write recomputes
    12-table state_hash -> O(N^2) total build time). Enforces `timeout_s` cutoff honestly.
    """
    results: List[Dict[str, Any]] = []
    for n_ueos in scales:
        with tempfile.TemporaryDirectory(prefix=f"ueot_b2_native_{n_ueos}_") as td:
            db_path = os.path.join(td, "native.db")
            eng = UEOTSQLiteEngine(db_path)
            eng.register_actor(Actor("ENG-SCALE-01", "HUMAN_GOVERNED_AUTHORITY", "Lead"))
            t0 = time.perf_counter()
            completed_ueos = 0
            completed_writes = 1  # actor
            timed_out = False
            per_write_samples_ms: List[float] = []

            for i in range(n_ueos):
                if time.perf_counter() - t0 > timeout_s:
                    timed_out = True
                    break
                kind = "FUNCTIONAL_POSITION" if i % 2 == 0 else "PHYSICAL_INSTANCE"
                uid = f"UEO-{i:06d}"
                tw0 = time.perf_counter()
                eng.register_ueo(UEO(uid, kind, "Component", "Role", "Func"))
                tw1 = time.perf_counter()
                per_write_samples_ms.append((tw1 - tw0) * 1000.0)
                completed_ueos += 1
                completed_writes += 1

            elapsed_s = time.perf_counter() - t0
            audit_t0 = time.perf_counter()
            audit_res = eng.verify_audit_chain()
            audit_ms = (time.perf_counter() - audit_t0) * 1000.0
            eng.close()

            db_bytes = os.path.getsize(db_path) if os.path.exists(db_path) else 0
            wal_path = db_path + "-wal"
            wal_bytes = os.path.getsize(wal_path) if os.path.exists(wal_path) else 0

            first_50_mean = round(sum(per_write_samples_ms[:50]) / max(1, len(per_write_samples_ms[:50])), 3)
            last_50_mean = round(sum(per_write_samples_ms[-50:]) / max(1, len(per_write_samples_ms[-50:])), 3)

            item = {
                "target_ueos": n_ueos,
                "completed_ueos": completed_ueos,
                "completed_writes": completed_writes,
                "timed_out_at_cutoff_s": timed_out,
                "cutoff_s": timeout_s,
                "elapsed_s": round(elapsed_s, 4),
                "first_50_writes_mean_ms": first_50_mean,
                "last_50_writes_mean_ms": last_50_mean,
                "db_size_kb": round(db_bytes / 1024.0, 2),
                "wal_size_kb": round(wal_bytes / 1024.0, 2),
                "verify_audit_chain_ms": round(audit_ms, 2),
                "audit_valid": bool(audit_res["valid"]),
            }
            results.append(item)
            log_fn(
                f"[B2-NativeAPI] target={n_ueos} completed={completed_ueos} timed_out={timed_out} "
                f"elapsed={elapsed_s:.2f}s first50={first_50_mean:.2f}ms last50={last_50_mean:.2f}ms "
                f"verify_audit={audit_ms:.1f}ms valid={audit_res['valid']}"
            )
    return results


def _batch_seed_r2_scale_db(db_path: str, n_ueos: int, n_cfgs: int = 5) -> Dict[str, Any]:
    """
    Construct a 100% schema-identical, audit-valid R2 SQLite database at scale N UEOs:
      - N/2 FUNCTIONAL_POSITION + N/2 PHYSICAL_INSTANCE (= N UEOs)
      - N representations (1 REP_2D_TOPOLOGY per FP, 1 REP_3D_GEOMETRY per PHYS)
      - N/2 occupies relations (FP_k <-> PHYS_k under CFG-(k % n_cfgs), [0, 1000))
      - N assertions (1 Design assertion per UEO)
      - N/2 historical_ledger entries
      - N audit_ledger entries with valid hash chain and final entry bound to exact 12-table state_hash
    So that R2's own `verify_audit_chain()` and all R2 read/query APIs run unmodified and pass 100%.
    """
    t0 = time.perf_counter()
    eng = UEOTSQLiteEngine(db_path)
    cur = eng._conn.cursor()
    cur.execute("BEGIN IMMEDIATE")

    cur.execute(
        "INSERT INTO actors (actor_id, actor_type, role) VALUES (?, ?, ?)",
        ("ENG-SCALE-01", "HUMAN_GOVERNED_AUTHORITY", "Chief Engineer"),
    )

    n_pairs = n_ueos // 2
    ueo_rows = []
    rep_rows = []
    occ_rows = []
    asn_rows = []
    hist_rows = []
    now_iso = utc_now_iso()

    for k in range(n_pairs):
        cfg = f"CFG-{k % n_cfgs}"
        fp_id = f"FP-{k:06d}"
        ph_id = f"PHYS-{k:06d}"
        dn_val = 100 + (k % 8) * 25
        pn_val = 16 + (k % 4) * 4

        ueo_rows.append((fp_id, "FUNCTIONAL_POSITION", "Valve", "Control", "Isolation"))
        ueo_rows.append((ph_id, "PHYSICAL_INSTANCE", "ValveBody", "Installed", "Isolation"))

        params_json = canonical_json({"DN": dn_val, "PN": pn_val, "material": "SS316L"})
        rep_rows.append((f"REP2D-{k:06d}", "REP_2D_TOPOLOGY", fp_id, cfg, params_json, f"pid://{fp_id}"))
        rep_rows.append((f"REP3D-{k:06d}", "REP_3D_GEOMETRY", ph_id, cfg, params_json, f"step://{ph_id}"))

        occ_rows.append((f"OCC-{k:06d}", fp_id, ph_id, cfg, 0, 1000, "ENG-SCALE-01", "ACTIVE"))

        prov_json = canonical_json({"batch": "B2_SCALE", "pair": k})
        asn_rows.append(
            (
                f"ASN-FP-{k:06d}",
                fp_id,
                "design_pressure",
                canonical_json(float(pn_val)),
                "bar",
                "Design",
                "SCALE_BENCH",
                cfg,
                0,
                1000,
                10,
                prov_json,
                "ENG-SCALE-01",
                1,
                "ACTIVE",
                0,
                0,
                1,
                None,
            )
        )
        asn_rows.append(
            (
                f"ASN-PH-{k:06d}",
                ph_id,
                "design_pressure",
                canonical_json(float(pn_val)),
                "bar",
                "Design",
                "SCALE_BENCH",
                cfg,
                0,
                1000,
                10,
                prov_json,
                "ENG-SCALE-01",
                1,
                "ACTIVE",
                0,
                0,
                1,
                None,
            )
        )
        hist_rows.append(
            (
                "ASSERTION_RECORDED",
                canonical_json({"aid": f"ASN-FP-{k:06d}", "cfg": cfg, "role": "Design", "value": float(pn_val)}),
                now_iso,
            )
        )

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
    cur.executemany("INSERT INTO historical_ledger (event, detail_json, created_at) VALUES (?, ?, ?)", hist_rows)

    # Compute exact final 12-table state_hash using R2's own method
    final_state_hash = eng._compute_state_hash(cur)

    # Populate N audit_ledger entries forming a valid SHA-256 chain ending in final_state_hash
    prev_hash = GENESIS_HASH
    audit_rows = []
    for seq in range(1, n_ueos + 1):
        entity_id = f"FP-{(seq - 1) // 2:06d}" if seq % 2 == 1 else f"PHYS-{(seq - 1) // 2:06d}"
        payload_json = canonical_json({"uid": entity_id, "scale_seed": True})
        st_hash = final_state_hash if seq == n_ueos else hashlib.sha256(f"intermediate-{seq}".encode()).hexdigest()
        entry_hash = stable_hash(
            {
                "seq": seq,
                "timestamp_utc": now_iso,
                "action": "REGISTER_UEO",
                "entity_type": "UEO",
                "entity_id": entity_id,
                "payload_json": payload_json,
                "state_hash": st_hash,
                "prev_hash": prev_hash,
            }
        )
        audit_rows.append((seq, now_iso, "REGISTER_UEO", "UEO", entity_id, payload_json, st_hash, prev_hash, entry_hash))
        prev_hash = entry_hash

    cur.executemany(
        """
        INSERT INTO audit_ledger (
            seq, timestamp_utc, action, entity_type, entity_id, payload_json, state_hash, prev_hash, entry_hash
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        audit_rows,
    )
    eng._conn.commit()
    build_s = time.perf_counter() - t0
    eng.close()

    db_bytes = os.path.getsize(db_path) if os.path.exists(db_path) else 0
    wal_path = db_path + "-wal"
    wal_bytes = os.path.getsize(wal_path) if os.path.exists(wal_path) else 0
    return {
        "batch_build_time_s": round(build_s, 4),
        "db_size_kb": round(db_bytes / 1024.0, 2),
        "wal_size_kb": round(wal_bytes / 1024.0, 2),
        "total_business_rows": 1 + len(ueo_rows) + len(rep_rows) + len(occ_rows) + len(asn_rows) + len(hist_rows),
        "audit_entries": len(audit_rows),
    }


def run_b2_scale_curve(
    scales: Sequence[int],
    seed: int,
    n_query_iters: int,
    n_verify_iters: int,
    log_fn,
) -> List[Dict[str, Any]]:
    rng = random.Random(seed + 42)
    results: List[Dict[str, Any]] = []

    for n_ueos in scales:
        n_pairs = n_ueos // 2
        with tempfile.TemporaryDirectory(prefix=f"ueot_b2_scale_{n_ueos}_") as td:
            db_path = os.path.join(td, f"scale_{n_ueos}.db")
            build_info = _batch_seed_r2_scale_db(db_path, n_ueos)

            eng = UEOTSQLiteEngine(db_path)
            try:
                # 1. Query by cfg (historical replay)
                q_cfg_ms: List[float] = []
                for _ in range(n_query_iters):
                    k = rng.randrange(n_pairs)
                    cfg = f"CFG-{k % 5}"
                    t0 = time.perf_counter()
                    rows = eng.query_historical_replay(f"FP-{k:06d}", "design_pressure", cfg, t_valid=500, t_as_of=600)
                    q_cfg_ms.append((time.perf_counter() - t0) * 1000.0)
                    assert len(rows) == 1

                # 2. Occupies conflict / lookup query
                q_occ_ms: List[float] = []
                for _ in range(n_query_iters):
                    k = rng.randrange(n_pairs)
                    cfg = f"CFG-{k % 5}"
                    t0 = time.perf_counter()
                    occs = eng.get_occupies(fp_ueo_id=f"FP-{k:06d}", cfg=cfg, t_valid=500)
                    q_occ_ms.append((time.perf_counter() - t0) * 1000.0)
                    assert len(occs) == 1

                # 3. Cross-layer consistency trace (uses R2's check_occupies_cross_layer_consistency)
                # Note: R2 loads all representations into Python per call -> cap iters if N=10000 to stay responsive
                cross_iters = min(n_query_iters, 30 if n_ueos >= 5000 else n_query_iters)
                q_cross_ms: List[float] = []
                for _ in range(cross_iters):
                    k = rng.randrange(n_pairs)
                    cfg = f"CFG-{k % 5}"
                    t0 = time.perf_counter()
                    chk = eng.check_occupies_cross_layer_consistency(f"FP-{k:06d}", cfg, ["DN", "PN"], t_valid=500)
                    q_cross_ms.append((time.perf_counter() - t0) * 1000.0)
                    assert chk["status"] == "CONSISTENT"

                # 4. verify_audit_chain() (includes 12-table full state_hash recomputation)
                v_audit_ms: List[float] = []
                v_state_only_ms: List[float] = []
                last_audit_valid = False
                for _ in range(n_verify_iters):
                    t0 = time.perf_counter()
                    ares = eng.verify_audit_chain()
                    v_audit_ms.append((time.perf_counter() - t0) * 1000.0)
                    last_audit_valid = bool(ares["valid"])
                    assert last_audit_valid, f"Audit chain invalid at N={n_ueos}: {ares}"

                    ts0 = time.perf_counter()
                    _ = eng.compute_state_hash()
                    v_state_only_ms.append((time.perf_counter() - ts0) * 1000.0)

                # Also check WAL checkpointed DB size
                ckpt = eng._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);").fetchone()
            finally:
                eng.close()

            post_ckpt_db_kb = round(os.path.getsize(db_path) / 1024.0, 2)
            post_ckpt_wal_kb = round(os.path.getsize(db_path + "-wal") / 1024.0, 2) if os.path.exists(db_path + "-wal") else 0.0

            item = {
                "n_ueos": n_ueos,
                "n_pairs": n_pairs,
                "build_info": build_info,
                "post_checkpoint_db_size_kb": post_ckpt_db_kb,
                "post_checkpoint_wal_size_kb": post_ckpt_wal_kb,
                "checkpoint_result": list(ckpt) if ckpt is not None else None,
                "query_by_cfg_replay_ms": latency_stats_ms(q_cfg_ms),
                "query_occupies_lookup_ms": latency_stats_ms(q_occ_ms),
                "query_cross_layer_trace_ms": latency_stats_ms(q_cross_ms),
                "verify_audit_chain_ms": latency_stats_ms(v_audit_ms),
                "compute_state_hash_only_ms": latency_stats_ms(v_state_only_ms),
                "verify_audit_chain_valid": last_audit_valid,
                "verify_ms_per_1k_ueos": round(latency_stats_ms(v_audit_ms)["mean_ms"] / (n_ueos / 1000.0), 3),
            }
            results.append(item)
            log_fn(
                f"[B2-Scale] N={n_ueos:5d} rows={build_info['total_business_rows']:5d} "
                f"build={build_info['batch_build_time_s']:.3f}s db={post_ckpt_db_kb:.1f}KB "
                f"q_cfg(P50/P95/P99)={item['query_by_cfg_replay_ms']['p50_ms']}/{item['query_by_cfg_replay_ms']['p95_ms']}/{item['query_by_cfg_replay_ms']['p99_ms']}ms "
                f"q_occ(P50/P95/P99)={item['query_occupies_lookup_ms']['p50_ms']}/{item['query_occupies_lookup_ms']['p95_ms']}/{item['query_occupies_lookup_ms']['p99_ms']}ms "
                f"q_cross(P50/P95)={item['query_cross_layer_trace_ms']['p50_ms']}/{item['query_cross_layer_trace_ms']['p95_ms']}ms "
                f"verify_audit={item['verify_audit_chain_ms']['mean_ms']:.2f}ms (state_hash={item['compute_state_hash_only_ms']['mean_ms']:.2f}ms, valid={last_audit_valid})"
            )
    return results


# ======================================================================
# B3: WAL Checkpoint & Rollback / Exception Recovery Consistency
# ======================================================================
def run_b3_checkpoint_and_rollback(log_fn) -> Dict[str, Any]:
    with tempfile.TemporaryDirectory(prefix="ueot_b3_ckpt_") as td:
        db_path = os.path.join(td, "b3_recovery.db")
        wal_path = db_path + "-wal"
        shm_path = db_path + "-shm"

        eng = UEOTSQLiteEngine(db_path)
        eng.register_actor(Actor("ENG-B3-01", "HUMAN_GOVERNED_AUTHORITY", "Lead"))
        for i in range(40):
            fp = f"FP-B3-{i:03d}"
            ph = f"PHYS-B3-{i:03d}"
            eng.register_ueo(UEO(fp, "FUNCTIONAL_POSITION", "Valve", "Control", "Isolation"))
            eng.register_ueo(UEO(ph, "PHYSICAL_INSTANCE", "ValveBody", "Installed", "Isolation"))
            eng.register_occupies(f"OCC-B3-{i:03d}", fp, ph, "CFG-B3", 0, 1000, "ENG-B3-01")
            eng.add_assertion(
                QualifiedAssertion(
                    aid=f"ASN-B3-{i:03d}",
                    ueo_id=fp,
                    prop="design_temp",
                    value=320.0 + i * 0.5,
                    unit="C",
                    value_role="Design",
                    context="B3_TEST",
                    cfg="CFG-B3",
                    t_from=0,
                    t_to=1000,
                    recorded_at=5,
                    provenance={"b3": i},
                    authority_holder="ENG-B3-01",
                    is_human_authority=True,
                )
            )

        # Snapshot BEFORE checkpoint
        before_ckpt_files = {
            "db_bytes": os.path.getsize(db_path) if os.path.exists(db_path) else 0,
            "wal_bytes": os.path.getsize(wal_path) if os.path.exists(wal_path) else 0,
            "shm_bytes": os.path.getsize(shm_path) if os.path.exists(shm_path) else 0,
        }
        before_ckpt_audit = eng.verify_audit_chain()
        before_ckpt_state_hash = before_ckpt_audit["state_hash"]

        # Execute PRAGMA wal_checkpoint(TRUNCATE)
        t_ck0 = time.perf_counter()
        ckpt_row = eng._conn.execute("PRAGMA wal_checkpoint(TRUNCATE);").fetchone()
        ckpt_ms = (time.perf_counter() - t_ck0) * 1000.0
        ckpt_tuple = {"busy": int(ckpt_row[0]), "log_frames": int(ckpt_row[1]), "checkpointed_frames": int(ckpt_row[2])}

        after_ckpt_files = {
            "db_bytes": os.path.getsize(db_path) if os.path.exists(db_path) else 0,
            "wal_bytes": os.path.getsize(wal_path) if os.path.exists(wal_path) else 0,
            "shm_bytes": os.path.getsize(shm_path) if os.path.exists(shm_path) else 0,
        }
        after_ckpt_audit = eng.verify_audit_chain()
        eng.close()

        # Re-open fresh connection to verify durability & zero drift
        reopen_check = check_db_integrity_and_ax02(db_path)
        checkpoint_consistent = (
            reopen_check["pragma_integrity_check"] == "ok"
            and reopen_check["audit_chain_valid"] is True
            and reopen_check["state_hash"] == before_ckpt_state_hash
            and reopen_check["audit_head_hash"] == before_ckpt_audit["head_hash"]
            and after_ckpt_files["wal_bytes"] == 0
        )

        # Now test B3.2: Rollback / Mid-Transaction Exception Recovery
        pre_rb_check = check_db_integrity_and_ax02(db_path)

        # Scenario 1: Explicit mid-transaction exception & ROLLBACK across multiple tables
        sc1_caught = False
        conn1 = sqlite3.connect(db_path)
        try:
            conn1.execute("BEGIN IMMEDIATE")
            conn1.execute(
                "INSERT INTO ueos (uid, kind, obj_type, role, function) VALUES (?, ?, ?, ?, ?)",
                ("FP-ROGUE-ROLLBACK-01", "FUNCTIONAL_POSITION", "Valve", "Rogue", "Crash"),
            )
            conn1.execute(
                """
                INSERT INTO assertions (
                    aid, ueo_id, prop, value_json, unit, value_role, context, cfg,
                    t_from, t_to, recorded_at, provenance_json, authority_holder,
                    is_human_authority, status, deleted, is_false, historically_queryable, supersedes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    "ASN-ROGUE-01", "FP-ROGUE-ROLLBACK-01", "p", "999", "MPa", "Design", "CRASH",
                    "CFG-B3", 0, 100, 1, "{}", "ENG-B3-01", 1, "ACTIVE", 0, 0, 1, None,
                ),
            )
            raise RuntimeError("SIMULATED_MID_TX_CRASH_BEFORE_COMMIT")
        except RuntimeError:
            sc1_caught = True
            conn1.rollback()
        finally:
            conn1.close()

        post_sc1_check = check_db_integrity_and_ax02(db_path)
        sc1_zero_drift = (
            sc1_caught
            and post_sc1_check["pragma_integrity_check"] == "ok"
            and post_sc1_check["audit_chain_valid"] is True
            and post_sc1_check["state_hash"] == pre_rb_check["state_hash"]
            and post_sc1_check["audit_head_hash"] == pre_rb_check["audit_head_hash"]
            and post_sc1_check["table_counts"] == pre_rb_check["table_counts"]
        )

        # Scenario 2: Uncommitted connection abrupt close (simulating process crash mid-tx)
        conn2 = sqlite3.connect(db_path)
        conn2.execute("BEGIN IMMEDIATE")
        conn2.execute(
            "INSERT INTO ueos (uid, kind, obj_type, role, function) VALUES (?, ?, ?, ?, ?)",
            ("FP-UNCOMMITTED-CLOSE-02", "FUNCTIONAL_POSITION", "Pipe", "Crash", "AbruptClose"),
        )
        conn2.close()  # Close without commit -> SQLite auto-rollbacks

        post_sc2_check = check_db_integrity_and_ax02(db_path)
        sc2_zero_drift = (
            post_sc2_check["pragma_integrity_check"] == "ok"
            and post_sc2_check["audit_chain_valid"] is True
            and post_sc2_check["state_hash"] == pre_rb_check["state_hash"]
            and post_sc2_check["audit_head_hash"] == pre_rb_check["audit_head_hash"]
            and post_sc2_check["table_counts"] == pre_rb_check["table_counts"]
        )

        # Scenario 3: Engine API-level validation failure mid-operation (duplicate aid + unverified actor)
        eng3 = UEOTSQLiteEngine(db_path)
        api_errors_caught = 0
        try:
            eng3.add_assertion(
                QualifiedAssertion(
                    aid="ASN-B3-000",  # duplicate
                    ueo_id="FP-B3-000",
                    prop="design_temp",
                    value=999.0,
                    unit="C",
                    value_role="Design",
                    context="DUP",
                    cfg="CFG-B3",
                    t_from=0,
                    t_to=1000,
                    recorded_at=6,
                    provenance={},
                    authority_holder="ENG-B3-01",
                    is_human_authority=True,
                )
            )
        except ValueError:
            api_errors_caught += 1
        try:
            eng3.add_assertion(
                QualifiedAssertion(
                    aid="ASN-UNAUTH-999",
                    ueo_id="FP-B3-000",
                    prop="design_temp",
                    value=999.0,
                    unit="C",
                    value_role="Design",
                    context="UNAUTH",
                    cfg="CFG-B3",
                    t_from=0,
                    t_to=1000,
                    recorded_at=6,
                    provenance={},
                    authority_holder="BOT-UNREGISTERED",
                    is_human_authority=False,
                )
            )
        except PermissionError:
            api_errors_caught += 1
        eng3.close()

        post_sc3_check = check_db_integrity_and_ax02(db_path)
        sc3_zero_drift = (
            api_errors_caught == 2
            and post_sc3_check["pragma_integrity_check"] == "ok"
            and post_sc3_check["audit_chain_valid"] is True
            and post_sc3_check["state_hash"] == pre_rb_check["state_hash"]
            and post_sc3_check["audit_head_hash"] == pre_rb_check["audit_head_hash"]
            and post_sc3_check["table_counts"] == pre_rb_check["table_counts"]
        )

        res = {
            "wal_checkpoint_truncate": {
                "before_files": before_ckpt_files,
                "after_files": after_ckpt_files,
                "checkpoint_ms": round(ckpt_ms, 3),
                "checkpoint_pragma_result": ckpt_tuple,
                "before_state_hash": before_ckpt_state_hash,
                "after_state_hash": reopen_check["state_hash"],
                "after_reopen_integrity": reopen_check["pragma_integrity_check"],
                "after_reopen_audit_valid": reopen_check["audit_chain_valid"],
                "consistent": checkpoint_consistent,
            },
            "rollback_recovery": {
                "pre_state_hash": pre_rb_check["state_hash"],
                "pre_head_seq": pre_rb_check["audit_head_seq"],
                "pre_table_counts": pre_rb_check["table_counts"],
                "scenario_1_explicit_mid_tx_rollback": {
                    "exception_caught": sc1_caught,
                    "post_state_hash": post_sc1_check["state_hash"],
                    "post_audit_valid": post_sc1_check["audit_chain_valid"],
                    "zero_drift": sc1_zero_drift,
                },
                "scenario_2_uncommitted_abrupt_close": {
                    "post_state_hash": post_sc2_check["state_hash"],
                    "post_audit_valid": post_sc2_check["audit_chain_valid"],
                    "zero_drift": sc2_zero_drift,
                },
                "scenario_3_api_rejection_rollback": {
                    "api_errors_caught": api_errors_caught,
                    "post_state_hash": post_sc3_check["state_hash"],
                    "post_audit_valid": post_sc3_check["audit_chain_valid"],
                    "zero_drift": sc3_zero_drift,
                },
                "all_scenarios_zero_drift": sc1_zero_drift and sc2_zero_drift and sc3_zero_drift,
            },
        }
        log_fn(
            f"[B3] checkpoint(TRUNCATE)={ckpt_ms:.2f}ms wal: {before_ckpt_files['wal_bytes']}B -> {after_ckpt_files['wal_bytes']}B "
            f"ckpt_consistent={checkpoint_consistent} | "
            f"rollback zero_drift: sc1={sc1_zero_drift}, sc2={sc2_zero_drift}, sc3={sc3_zero_drift}"
        )
        return res


def check_r2_untouched() -> Dict[str, Any]:
    pycache_hits = [str(p) for p in R2_DIR.rglob("__pycache__")]
    sha_file = R2_DIR / "SHA256SUMS.txt"
    sha_digest = hashlib.sha256(sha_file.read_bytes()).hexdigest()
    proc = subprocess.run(
        ["shasum", "-a", "256", "-c", "SHA256SUMS.txt"],
        cwd=str(R2_DIR),
        capture_output=True,
        text=True,
    )
    ok_lines = [ln for ln in proc.stdout.splitlines() if ln.endswith(": OK")]
    return {
        "r2_sha256sums_sha256": sha_digest,
        "expected_r2_sha256sums_sha256": "51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae",
        "r2_sha256sums_match": sha_digest == "51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae",
        "r2_files_verified_ok": len(ok_lines),
        "r2_check_returncode": proc.returncode,
        "r2_pycache_count": len(pycache_hits),
        "r2_pycache_paths": pycache_hits,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT Phase 1 R2 WAL Concurrency & Scale Benchmark Suite")
    parser.add_argument("--quick", action="store_true", help="Run reduced iterations for quick smoke verification")
    parser.add_argument("--seed", type=int, default=20261217, help="Deterministic random seed")
    parser.add_argument("--out-json", type=str, default=str(BENCH_DIR / "benchmark_results.json"))
    parser.add_argument("--out-log", type=str, default=str(BENCH_DIR / "benchmark_run.log"))
    args = parser.parse_args()

    log_lines: List[str] = []

    def log(msg: str) -> None:
        line = f"[{utc_now_iso()}] {msg}"
        print(line, flush=True)
        log_lines.append(line)

    log("=== UEOT Phase 1 R2 WAL Concurrency & Scale Benchmark Suite START ===")
    log(f"Evidence Tag: {BENCH_REDLINES['Evidence_Tag']} | quick={args.quick} | seed={args.seed}")
    env_info = collect_env_info()
    log(
        f"Env: Python {env_info['python_version'].split()[0]} | SQLite {env_info['sqlite3_version']} | "
        f"{env_info['cpu_brand']} ({env_info['cpu_count']} cores, {env_info['memory_gb']} GB)"
    )

    # B1 configuration
    n_writes = 8 if args.quick else 20
    n_reads = 16 if args.quick else 40
    n_race_fp = 5 if args.quick else 10
    n_race_phys = 5 if args.quick else 10

    b1_cases: List[Dict[str, Any]] = []
    for n_procs in (4, 8):
        for mode in ("bare_r2", "retry_backoff_only", "retry_plus_immediate_tx"):
            b1_cases.append(
                run_b1_single_case(
                    n_procs=n_procs,
                    mode=mode,
                    seed=args.seed,
                    n_writes_per_worker=n_writes,
                    n_reads_per_worker=n_reads,
                    n_race_slots_fp=n_race_fp,
                    n_race_slots_phys=n_race_phys,
                    log_fn=log,
                )
            )

    # B2 configuration
    native_scales = (200, 500, 1000) if args.quick else (200, 500, 1000, 5000)
    native_cutoff_s = 15.0 if args.quick else 60.0
    b2_native = run_b2_native_api_ingest_probe(native_scales, native_cutoff_s, log)

    scale_points = (1000, 3000) if args.quick else (1000, 5000, 10000)
    q_iters = 20 if args.quick else 60
    v_iters = 2 if args.quick else 5
    b2_scale = run_b2_scale_curve(scale_points, args.seed, q_iters, v_iters, log)

    # B3 configuration
    b3_res = run_b3_checkpoint_and_rollback(log)

    # Verify R2 read-only baseline untouched
    r2_check = check_r2_untouched()
    log(
        f"[R2-ReadOnly-Check] sha_match={r2_check['r2_sha256sums_match']} "
        f"ok={r2_check['r2_files_verified_ok']}/24 pycache={r2_check['r2_pycache_count']}"
    )

    payload = {
        "benchmark_suite": "UEOT_PHASE1_R2_WAL_BENCHMARK_V1",
        "redlines": BENCH_REDLINES,
        "run_config": {
            "quick": args.quick,
            "seed": args.seed,
            "b1_writes_per_worker": n_writes,
            "b1_reads_per_worker": n_reads,
            "b1_race_slots_fp": n_race_fp,
            "b1_race_slots_phys": n_race_phys,
            "b2_native_scales": list(native_scales),
            "b2_native_cutoff_s": native_cutoff_s,
            "b2_scale_points": list(scale_points),
            "b2_query_iters": q_iters,
            "b2_verify_iters": v_iters,
        },
        "environment": env_info,
        "b1_concurrency_wal": b1_cases,
        "b2_scale_curve": {
            "native_r2_api_ingest_probe": b2_native,
            "full_scale_query_and_audit_curve": b2_scale,
        },
        "b3_checkpoint_and_rollback": b3_res,
        "r2_readonly_integrity_check": r2_check,
    }

    Path(args.out_json).write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    Path(args.out_log).write_text("\n".join(log_lines) + "\n", encoding="utf-8")
    log(f"Saved JSON -> {args.out_json}")
    log(f"Saved LOG  -> {args.out_log}")
    log("=== UEOT Phase 1 R2 WAL Concurrency & Scale Benchmark Suite END ===")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
