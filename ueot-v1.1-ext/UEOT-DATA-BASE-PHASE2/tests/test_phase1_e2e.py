#!/usr/bin/env python3
"""
UEOT Phase 1 端到端测试与故障注入套件（tests/test_phase1_e2e.py）

用法：
  正常模式：PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_e2e.py --json phase1_e2e_results.json
  故障注入：PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_e2e.py --fault-inject   (预期退出码 1)
"""

from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any, Callable, Dict, List, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from adapters.cae_result_adapter import ingest_cae_result_file, parse_cae_result_file
from adapters.dexpi_pid_adapter import ingest_dexpi_pid_file, parse_dexpi_pid_file
from adapters.step_ap242_adapter import ingest_step_ap242_file, parse_step_ap242_file
from ueot_db_engine import (
    Actor,
    CAEPackage,
    EVIDENCE_TAG,
    GranularityMapping,
    QualifiedAssertion,
    REDLINES,
    Representation,
    UEO,
    UEOTSQLiteEngine,
)
from ueot_http_api import start_api_server

SAMPLES_DIR = ROOT_DIR / "samples"


def _http_json(url: str, method: str = "GET", body: Dict[str, Any] = None) -> Tuple[int, Dict[str, Any]]:
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def _bootstrap_base_db(db_path: Path, fault_inject: bool = False) -> Tuple[str, Dict[str, Any]]:
    with UEOTSQLiteEngine(db_path, fault_inject_skip_human_signoff=fault_inject) as eng:
        eng.register_actor(Actor("ACTOR_HumanChiefEngineer", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))
        eng.register_actor(Actor("ACTOR_CAE_SOLVER_BOT", "AI_OR_TOOL", "ThermalHydraulicsSolverBot"))

        dexpi_res = ingest_dexpi_pid_file(eng, SAMPLES_DIR / "ssc001_pid_dexpi.xml")
        step_res = ingest_step_ap242_file(eng, SAMPLES_DIR / "ssc001_3d_ap242.stp")
        snap_hash = eng.freeze_cfg_snapshot(
            "CFG_BL_03",
            {"pid": "ssc001_pid_dexpi.xml", "cad": "ssc001_3d_ap242.stp", "rated_flow": 500, "dn": 200},
        )
        cae_res = ingest_cae_result_file(
            eng,
            SAMPLES_DIR / "ssc001_cae_result.json",
            override_snapshot_hash=snap_hash,
        )

        eng.register_gran_map(
            GranularityMapping(
                mid="GM_2D_TO_3D_BL03",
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
                authority_ref="ACTOR_HumanChiefEngineer",
            )
        )
        eng.register_gran_map(
            GranularityMapping(
                mid="GM_3D_TO_CAE_BL03",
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
                authority_ref="ACTOR_HumanChiefEngineer",
            )
        )
        return snap_hash, {"dexpi": dexpi_res, "step": step_res, "cae": cae_res}


def run_all_tests(fault_inject: bool = False) -> Tuple[bool, Dict[str, Any]]:
    results: Dict[str, Dict[str, Any]] = {}

    def run_case(cid: str, title: str, fn: Callable[[], Dict[str, Any]]) -> None:
        try:
            detail = fn()
            passed = bool(detail.pop("passed", True))
            results[cid] = {"title": title, "passed": passed, "detail": detail}
        except Exception as exc:
            results[cid] = {"title": title, "passed": False, "error": f"{type(exc).__name__}: {exc}"}

    with tempfile.TemporaryDirectory(prefix="ueot_phase1_e2e_") as tmpdir:
        tmp = Path(tmpdir)

        # T-P1-01: SQLite 持久化跨连接重开一致性
        def t_p1_01() -> Dict[str, Any]:
            db = tmp / "t01.db"
            snap_hash, info = _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng2:
                summary = eng2.get_summary()
                assert summary["counts"]["actors"] == 2
                assert summary["counts"]["ueos"] == 5
                assert summary["counts"]["representations"] == 10
                assert summary["counts"]["gran_maps"] == 2
                assert summary["counts"]["cae_packages"] == 1
                assert summary["counts"]["impact_edges"] == 4
                assert eng2.cfg_snapshots["CFG_BL_03"] == snap_hash
                assert summary["audit_chain"]["valid"] is True
                return {"passed": True, "counts": summary["counts"], "audit_head": summary["audit_chain"]["head_hash"]}

        # T-P1-02: 消除 R3-L1（所有读接口返回全新不可变冻结实例，不共享存储层引用）
        def t_p1_02() -> Dict[str, Any]:
            db = tmp / "t02.db"
            _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                a1, a2 = eng.get_actor("ACTOR_HumanChiefEngineer"), eng.get_actor("ACTOR_HumanChiefEngineer")
                u1, u2 = eng.get_ueo("UEO_SSC_001"), eng.get_ueo("UEO_SSC_001")
                r1, r2 = eng.get_rep("REP_2D_PID_PUMP_001"), eng.get_rep("REP_2D_PID_PUMP_001")
                gm1, gm2 = eng.gran_maps["GM_2D_TO_3D_BL03"], eng.gran_maps["GM_2D_TO_3D_BL03"]
                pkg1, pkg2 = eng.get_cae_package("CAE_PKG_BL03_PASS"), eng.get_cae_package("CAE_PKG_BL03_PASS")
                assert a1 is not a2 and a1 == a2
                assert u1 is not u2 and u1 == u2
                assert r1 is not r2 and r1 == r2
                assert gm1 is not gm2 and gm1 == gm2
                assert pkg1 is not pkg2 and pkg1 == pkg2

                frozen_ok = True
                for obj, attr, val in [
                    (a1, "actor_type", "AI_OR_TOOL"),
                    (gm1, "approved", False),
                    (pkg1, "status", "PROMOTED"),
                ]:
                    try:
                        setattr(obj, attr, val)
                        frozen_ok = False
                    except FrozenInstanceError:
                        pass
                assert frozen_ok is True
                return {"passed": True, "distinct_instance_identity_verified": True, "frozen_immutable_verified": True}

        # T-P1-03: 追加式审计哈希链完整性与数据库行/业务表/链尾截断篡改检出（含 P1-H1）
        def t_p1_03() -> Dict[str, Any]:
            import shutil

            db = tmp / "t03.db"
            _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PASS",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_T03_CALC",
                    t_from=100,
                    t_to=300,
                    recorded_at=125,
                )
                before = eng.verify_audit_chain()
                assert before["valid"] is True and before["total_entries"] > 10

            # 复制两份干净库分别测试：业务表直接 UPDATE 与 audit_ledger 尾部 DELETE
            db_biz = tmp / "t03_biz_tamper.db"
            db_tail = tmp / "t03_tail_trunc.db"
            shutil.copy2(db, db_biz)
            shutil.copy2(db, db_tail)

            # (1) 直接篡改 audit_ledger 第 3 行 payload_json
            raw_conn = sqlite3.connect(str(db))
            raw_conn.execute("UPDATE audit_ledger SET payload_json = '{\"tampered\":true}' WHERE seq = 3")
            raw_conn.commit()
            raw_conn.close()
            with UEOTSQLiteEngine(db) as eng:
                after = eng.verify_audit_chain()
                assert after["valid"] is False
                assert after["first_broken_seq"] == 3
                assert after["reason"] == "ENTRY_HASH_TAMPERED"

            # (2) P1-H1: 直接 UPDATE 业务表 assertions
            raw_biz = sqlite3.connect(str(db_biz))
            raw_biz.execute("UPDATE assertions SET value_json = '1.0' WHERE aid = 'ASN_T03_CALC'")
            raw_biz.commit()
            raw_biz.close()
            with UEOTSQLiteEngine(db_biz) as eng_biz:
                biz_res = eng_biz.verify_audit_chain()
                assert biz_res["valid"] is False
                assert biz_res["reason"] == "BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED"

            # (3) P1-H1: 直接 DELETE audit_ledger 尾部行
            raw_tail = sqlite3.connect(str(db_tail))
            raw_tail.execute("DELETE FROM audit_ledger WHERE seq = (SELECT MAX(seq) FROM audit_ledger)")
            raw_tail.commit()
            raw_tail.close()
            with UEOTSQLiteEngine(db_tail) as eng_tail:
                tail_res = eng_tail.verify_audit_chain()
                assert tail_res["valid"] is False
                assert tail_res["reason"] == "BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED"

            return {
                "passed": True,
                "before_valid": before["valid"],
                "tamper_detected": after["reason"],
                "business_table_tamper_detected": biz_res["reason"],
                "tail_truncation_detected": tail_res["reason"],
            }

        # T-P1-04: 三类开放格式样本解析与 SYNTHETIC_OPEN_FORMAT_SAMPLE 核验
        def t_p1_04() -> Dict[str, Any]:
            p_dexpi = parse_dexpi_pid_file(SAMPLES_DIR / "ssc001_pid_dexpi.xml")
            p_step = parse_step_ap242_file(SAMPLES_DIR / "ssc001_3d_ap242.stp")
            p_cae = parse_cae_result_file(SAMPLES_DIR / "ssc001_cae_result.json")
            assert p_dexpi["synthetic_sample_confirmed"] is True
            assert p_step["synthetic_sample_confirmed"] is True
            assert p_cae["synthetic_sample_confirmed"] is True
            assert len(p_step["representations"]) == 4
            assert len(p_dexpi["impact_edges"]) == 4
            return {
                "passed": True,
                "dexpi_reps": len(p_dexpi["representations"]),
                "step_3d_parts": len(p_step["representations"]),
                "step_entities": p_step["entity_count"],
                "cae_pkg_id": p_cae["package_spec"]["pkg_id"],
            }

        # T-P1-05: 2D/3D/CAE 一致性 + R1/R2/R3 高中危防线回归（D-H1, D-H2, R2-M1, R2-H1/H2, R2-M4）
        def t_p1_05() -> Dict[str, Any]:
            db = tmp / "t05.db"
            _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                # 正常 1:4 + 4:1 一致
                res_ok = eng.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_BL_03", ["rated_flow"])
                assert res_ok["status"] == "CONSISTENT"
                assert "dn" in res_ok["effective_params"]  # D-H1 自动并入 invariant_params

                # R2-M1: key_params=None 或裸 str 必须 fail-closed
                res_none = eng.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_BL_03", None)
                res_str = eng.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_BL_03", "rated_flow")
                assert res_none["status"] == "BLOCK_SET" and res_none["reason"] == "INVALID_KEY_PARAMS_TYPE"
                assert res_str["status"] == "BLOCK_SET" and res_str["reason"] == "INVALID_KEY_PARAMS_TYPE"

                # R2-M4: 禁止覆盖已注册 Actor
                actor_overwrite_blocked = False
                try:
                    eng.register_actor(Actor("ACTOR_CAE_SOLVER_BOT", "HUMAN_GOVERNED_AUTHORITY", "Escalated"))
                except ValueError:
                    actor_overwrite_blocked = True
                assert actor_overwrite_blocked

                # D-H2: cardinality 与实际数量不匹配被拒
                bad_card_blocked = False
                try:
                    eng.register_gran_map(
                        GranularityMapping(
                            mid="GM_BAD_CARD",
                            src_reps=("REP_2D_PID_PUMP_001",),
                            dst_reps=("REP_3D_CAD_PART_01_CASING",),
                            cardinality="1:N",
                            ueo_scope="UEO_SSC_001",
                            invariant_params=("dn",),
                            cfg="CFG_BL_03",
                            approved=True,
                            authority_ref="ACTOR_HumanChiefEngineer",
                        )
                    )
                except ValueError:
                    bad_card_blocked = True
                assert bad_card_blocked
                return {"passed": True, "consistency_reason": res_ok["reason"], "r2_m1_m4_dh1_dh2": "PASS"}

        # T-P1-06: D-M4 occupies(FP, PhysicalInstance, cfg) 关系与跨层表示一致性核查
        def t_p1_06() -> Dict[str, Any]:
            db = tmp / "t06.db"
            _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                occ = eng.register_occupies(
                    occ_id="OCC_FP001_SSC001_BL03",
                    fp_ueo_id="FP_001",
                    phys_ueo_id="UEO_SSC_001",
                    cfg="CFG_BL_03",
                    t_from=100,
                    t_to=500,
                    authority_ref="ACTOR_HumanChiefEngineer",
                )
                assert occ.occ_id == "OCC_FP001_SSC001_BL03"

                # 正常跨层一致（FP_001 的 2D 表示与 UEO_SSC_001 的 2D/3D/CAE 表示 rated_flow=500, dn=200 一致）
                ok_check = eng.check_occupies_cross_layer_consistency("FP_001", "CFG_BL_03", ["rated_flow", "dn"], t_valid=200)
                assert ok_check["status"] == "CONSISTENT"

                # 重叠占用区间必须进入 BLOCK_SET 并抛 ValueError
                eng.register_ueo(UEO("UEO_SSC_002", "PHYSICAL_INSTANCE", "CentrifugalPump", "SparePump", "SafetyInjectionFunction"))
                overlap_blocked = False
                try:
                    eng.register_occupies(
                        occ_id="OCC_OVERLAP_TEST",
                        fp_ueo_id="FP_001",
                        phys_ueo_id="UEO_SSC_002",
                        cfg="CFG_BL_03",
                        t_from=200,
                        t_to=600,
                        authority_ref="ACTOR_HumanChiefEngineer",
                    )
                except ValueError:
                    overlap_blocked = True
                assert overlap_blocked

                # 跨层参数失配必须返回 BLOCK_SET
                eng.register_ueo(UEO("FP_MISMATCH", "FUNCTIONAL_POSITION", "PumpPosition", "TestPos", "TestFunc"))
                eng.register_rep(Representation("REP_2D_FP_MISMATCH", "REP_2D_TOPOLOGY", "FP_MISMATCH", "CFG_BL_03", {"dn": 250}, "dexpi://mismatch"))
                eng.register_rep(Representation("REP_3D_SSC002", "REP_3D_GEOMETRY", "UEO_SSC_002", "CFG_BL_03", {"dn": 200}, "step://mismatch"))
                eng.register_occupies("OCC_MISMATCH", "FP_MISMATCH", "UEO_SSC_002", "CFG_BL_03", 100, 300, "ACTOR_HumanChiefEngineer")
                bad_check = eng.check_occupies_cross_layer_consistency("FP_MISMATCH", "CFG_BL_03", ["dn"], t_valid=150)
                assert bad_check["status"] == "BLOCK_SET" and bad_check["reason"] == "OCCUPIES_CROSS_LAYER_PARAM_MISMATCH"
                return {"passed": True, "consistent_check": ok_check["reason"], "mismatch_check": bad_check["reason"]}

        # T-P1-07: 四步 CAE 升格门控 + 过期快照 + 跨对象重放 + 外部禁写 Calculated + AI 阻断（含故障注入探测点）
        def t_p1_07() -> Dict[str, Any]:
            db = tmp / "t07.db"
            snap_hash, _ = _bootstrap_base_db(db, fault_inject=fault_inject)
            with UEOTSQLiteEngine(db, fault_inject_skip_human_signoff=fault_inject) as eng:
                # 1) 外部禁止直接写入 Calculated (D-H4 / R2-M2)
                calc_blocked = False
                try:
                    eng.add_assertion(
                        QualifiedAssertion(
                            aid="ASN_ILLEGAL_CALC",
                            ueo_id="UEO_SSC_001",
                            prop="peak_casing_stress",
                            value=148.5,
                            unit="MPa",
                            value_role="Calculated",
                            context="BYPASS",
                            cfg="CFG_BL_03",
                            t_from=100,
                            t_to=300,
                            recorded_at=120,
                            provenance={},
                            authority_holder="ACTOR_HumanChiefEngineer",
                            is_human_authority=True,
                        )
                    )
                except PermissionError:
                    calc_blocked = True
                assert calc_blocked

                # 2) AI/Bot 尝试升格必须被阻断（故障注入模式下此处将故意放行并触发断言失败 -> 退出码 1）
                bot_promo = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PASS",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_CAE_SOLVER_BOT",
                    signer_is_human=True,  # 故意冒充人类
                    new_aid="ASN_BOT_ATTEMPT",
                    t_from=100,
                    t_to=300,
                    recorded_at=125,
                )
                assert bot_promo["promoted"] is False and bot_promo["gates"]["A_human_authority"] == "F", (
                    "FAULT_INJECTED_OR_REGRESSION: AI/Bot was allowed to promote Calculated assertion!"
                )

                # 3) 合法人类权威升格成功
                ok_promo = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PASS",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_CALC_BL03_001",
                    t_from=100,
                    t_to=300,
                    recorded_at=125,
                )
                assert ok_promo["promoted"] is True and ok_promo["pkg_status"] == "PROMOTED"

                # 4) 过期快照样本阻断并标 STALE_INPUT
                ingest_cae_result_file(eng, SAMPLES_DIR / "ssc001_cae_stale_snap.json")
                stale_promo = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_STALE_SNAP",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_STALE_001",
                    t_from=100,
                    t_to=300,
                    recorded_at=126,
                )
                assert stale_promo["promoted"] is False
                assert stale_promo["gates"]["B_baseline_snapshot"] == "F"
                assert stale_promo["pkg_status"] == "STALE_INPUT"

                # 5) 跨对象重放（D-H3）阻断
                replay_pkg = CAEPackage(
                    pkg_id="CAE_PKG_CROSS_UEO",
                    rep_cae_id="REP_CAE_LUMPED_PUMP_001",  # 锚定在 UEO_SSC_001
                    ueo_id="UEO_VALVE_001",  # 跨对象冒充阀门
                    prop="peak_casing_stress",
                    calc_value=120.0,
                    unit="MPa",
                    target_cfg="CFG_BL_03",
                    input_snapshot_hash=snap_hash,
                    solver_ver="SyntheticFEA-2026.1",
                    mesh_fingerprint="m1",
                    bc_hash="b1",
                    converged=True,
                    margin_ok=True,
                )
                cross_promo = eng.promote_cae_output(
                    pkg=replay_pkg,
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_CROSS_UEO",
                    t_from=100,
                    t_to=300,
                    recorded_at=127,
                )
                assert cross_promo["promoted"] is False and cross_promo["gates"]["I_identity"] == "F"
                return {
                    "passed": True,
                    "human_promoted_aid": ok_promo["aid"],
                    "stale_pkg_status": stale_promo["pkg_status"],
                    "cross_ueo_gate_I": cross_promo["gates"]["I_identity"],
                }

        # T-P1-08: D-L4 NCR 降级路径（拒绝升格为 Calculated，显式允许时记录 NCR_DEGRADED 事实）
        def t_p1_08() -> Dict[str, Any]:
            db = tmp / "t08.db"
            snap_hash, _ = _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                ingest_cae_result_file(
                    eng,
                    SAMPLES_DIR / "ssc001_cae_margin_fail.json",
                    override_snapshot_hash=snap_hash,
                )
                # 默认严格 REJECT，不写入任何断言
                strict_res = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_MARGIN_FAIL",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_MARGIN_FAIL_STRICT",
                    t_from=100,
                    t_to=300,
                    recorded_at=125,
                    allow_ncr_degrade=False,
                )
                assert strict_res["promoted"] is False and strict_res["decision"] == "REJECT"
                assert eng.get_assertion("ASN_MARGIN_FAIL_STRICT") is None

                # 显式 allow_ncr_degrade=True：仍拒绝 Calculated，写入 NCR_DEGRADED 事实
                ncr_res = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_MARGIN_FAIL",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_MARGIN_FAIL_TRY",
                    t_from=100,
                    t_to=300,
                    recorded_at=126,
                    allow_ncr_degrade=True,
                    ncr_aid="NCR_SSC001_STRESS_001",
                )
                assert ncr_res["promoted"] is False
                assert ncr_res["decision"] == "NCR_DEGRADED_REJECT_PROMOTION"
                assert ncr_res["pkg_status"] == "NCR_DEGRADED"
                ncr_asn = eng.get_assertion("NCR_SSC001_STRESS_001")
                assert ncr_asn is not None and ncr_asn.value_role == "NCR_DEGRADED"
                assert eng.get_assertion("ASN_MARGIN_FAIL_TRY") is None
                return {"passed": True, "ncr_aid": ncr_asn.aid, "value_role": ncr_asn.value_role, "promoted": ncr_res["promoted"]}

        # T-P1-09: D-L5 三值强 Kleene T / F / U（证据待定与待签核产出 U 并阻断升格，明确区分 F 与 U）
        def t_p1_09() -> Dict[str, Any]:
            db = tmp / "t09.db"
            snap_hash, _ = _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                ingest_cae_result_file(
                    eng,
                    SAMPLES_DIR / "ssc001_cae_missing_evidence.json",
                    override_snapshot_hash=snap_hash,
                )
                u_evidence = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PENDING_EVIDENCE",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_PENDING_EVID",
                    t_from=100,
                    t_to=300,
                    recorded_at=125,
                )
                assert u_evidence["promoted"] is False
                assert u_evidence["kleene_verdict"] == "U"
                assert u_evidence["decision"] == "HOLD_UNKNOWN_EVIDENCE"
                assert u_evidence["gates"]["E_evidence_closure"] == "U"
                assert u_evidence["failed_gates"] == []
                assert u_evidence["unknown_gates"] == ["E_evidence_closure"]

                # 待人工签核（signer_id=None, signer_is_human=None）-> A_human_authority == U
                u_signer = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PASS",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id=None,
                    signer_is_human=None,
                    new_aid="ASN_PENDING_SIGNER",
                    t_from=100,
                    t_to=300,
                    recorded_at=126,
                )
                assert u_signer["promoted"] is False
                assert u_signer["kleene_verdict"] == "U"
                assert u_signer["gates"]["A_human_authority"] == "U"

                # 同时存在 U 和 F 时，强 Kleene 语义 F 支配 U -> verdict == F
                f_dominates_u = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PENDING_EVIDENCE",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_CAE_SOLVER_BOT",
                    signer_is_human=False,
                    new_aid="ASN_F_DOM_U",
                    t_from=100,
                    t_to=300,
                    recorded_at=127,
                )
                assert f_dominates_u["kleene_verdict"] == "F"
                assert f_dominates_u["gates"]["E_evidence_closure"] == "U"
                assert f_dominates_u["gates"]["A_human_authority"] == "F"
                return {
                    "passed": True,
                    "u_evidence_verdict": u_evidence["kleene_verdict"],
                    "u_signer_verdict": u_signer["kleene_verdict"],
                    "f_dominates_u_verdict": f_dominates_u["kleene_verdict"],
                }

        # T-P1-10: D-H5 重叠 ACTIVE 冲突吸收 + 双时态历史回放与前瞻默认禁止（D-M9）
        def t_p1_10() -> Dict[str, Any]:
            db = tmp / "t10.db"
            _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                eng.add_assertion(
                    QualifiedAssertion(
                        aid="ASN_DESIGN_01",
                        ueo_id="UEO_SSC_001",
                        prop="rated_flow",
                        value=500,
                        unit="m3/h",
                        value_role="Design",
                        context="PID_BL03",
                        cfg="CFG_BL_03",
                        t_from=100,
                        t_to=300,
                        recorded_at=110,
                        provenance={"src": "ssc001_pid_dexpi.xml"},
                        authority_holder="ACTOR_HumanChiefEngineer",
                        is_human_authority=True,
                    )
                )
                # 重叠 ACTIVE 冲突必须被吸收进 block_set
                overlap_caught = False
                try:
                    eng.add_assertion(
                        QualifiedAssertion(
                            aid="ASN_DESIGN_02_OVERLAP",
                            ueo_id="UEO_SSC_001",
                            prop="rated_flow",
                            value=520,
                            unit="m3/h",
                            value_role="Design",
                            context="PID_BL03",
                            cfg="CFG_BL_03",
                            t_from=150,
                            t_to=350,
                            recorded_at=120,
                            provenance={"src": "conflict_test"},
                            authority_holder="ACTOR_HumanChiefEngineer",
                            is_human_authority=True,
                        )
                    )
                except ValueError:
                    overlap_caught = True
                assert overlap_caught
                assert any(b["reason"] == "OVERLAPPING_ACTIVE_ASSERTION" for b in eng.block_set)

                # 默认禁止有效时间前瞻（t_valid=200 > t_as_of=150 -> 空）
                prospective_blocked = eng.query_historical_replay("UEO_SSC_001", "rated_flow", "CFG_BL_03", t_valid=200, t_as_of=150)
                assert prospective_blocked == []
                # 显式 allow_prospective=True 可查
                prospective_allowed = eng.query_historical_replay(
                    "UEO_SSC_001", "rated_flow", "CFG_BL_03", t_valid=200, t_as_of=150, allow_prospective=True
                )
                assert len(prospective_allowed) == 1

                # 替代后仍可历史回放
                eng.supersede_assertion("ASN_DESIGN_01", "Updated in BL04")
                replay_after = eng.query_historical_replay("UEO_SSC_001", "rated_flow", "CFG_BL_03", t_valid=120, t_as_of=130)
                assert len(replay_after) == 1 and replay_after[0]["status"] == "SUPERSEDED"
                return {"passed": True, "overlap_blocked": True, "prospective_blocked": True, "superseded_replay_count": len(replay_after)}

        # T-P1-11: D-L6 DIS-L1-001 路径传播（R_sigma / P_sigma / C_sigma 语义区分与子集不变量）
        def t_p1_11() -> Dict[str, Any]:
            db = tmp / "t11.db"
            _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                prop_res = eng.propagate_change_from_db("UEO_SSC_001")
                assert prop_res["R_sigma_reachable"] == ["UEO_HX_001", "UEO_NOZZLE_001", "UEO_VALVE_001"]
                assert prop_res["P_sigma_potential_impact"] == ["UEO_HX_001", "UEO_NOZZLE_001"]
                assert prop_res["C_sigma_confirmed_impact"] == ["UEO_HX_001"]
                assert prop_res["subset_invariant_chain_C_P_R"] is True
                assert prop_res["C_sigma_confirmed_impact"] != prop_res["P_sigma_potential_impact"]
                return {
                    "passed": True,
                    "R_sigma": prop_res["R_sigma_reachable"],
                    "P_sigma": prop_res["P_sigma_potential_impact"],
                    "C_sigma": prop_res["C_sigma_confirmed_impact"],
                }

        # T-P1-12: 本地 HTTP API 端到端请求与干净关闭
        def t_p1_12() -> Dict[str, Any]:
            db = tmp / "t12.db"
            _bootstrap_base_db(db)
            with UEOTSQLiteEngine(db) as eng:
                eng.register_occupies("OCC_API_01", "FP_001", "UEO_SSC_001", "CFG_BL_03", 100, 500, "ACTOR_HumanChiefEngineer")

            server, thread, base_url = start_api_server(db, host="127.0.0.1", port=0)
            try:
                c_health, j_health = _http_json(f"{base_url}/health")
                assert c_health == 200 and j_health["status"] == "OK"

                c_cons, j_cons = _http_json(f"{base_url}/consistency?ueo_id=UEO_SSC_001&cfg=CFG_BL_03&params=rated_flow,dn")
                assert c_cons == 200 and j_cons["status"] == "CONSISTENT"

                c_occ, j_occ = _http_json(f"{base_url}/occupies/check?fp_ueo_id=FP_001&cfg=CFG_BL_03&params=rated_flow,dn&t_valid=200")
                assert c_occ == 200 and j_occ["status"] == "CONSISTENT"

                c_prop, j_prop = _http_json(f"{base_url}/propagate?start_node=UEO_SSC_001")
                assert c_prop == 200 and j_prop["C_sigma_confirmed_impact"] == ["UEO_HX_001"]

                # 受控写入：拒绝通过 /assertions 伪造 Calculated (403)
                c_forbid, _ = _http_json(
                    f"{base_url}/assertions",
                    method="POST",
                    body={
                        "aid": "ASN_API_ILLEGAL_CALC",
                        "ueo_id": "UEO_SSC_001",
                        "prop": "peak_casing_stress",
                        "value": 100.0,
                        "unit": "MPa",
                        "value_role": "Calculated",
                        "cfg": "CFG_BL_03",
                        "t_from": 100,
                        "t_to": 300,
                        "recorded_at": 120,
                        "authority_holder": "ACTOR_HumanChiefEngineer",
                        "is_human_authority": True,
                    },
                )
                assert c_forbid == 403

                # 受控升格：POST /cae/promote
                c_prom, j_prom = _http_json(
                    f"{base_url}/cae/promote",
                    method="POST",
                    body={
                        "pkg_id": "CAE_PKG_BL03_PASS",
                        "target_cfg": "CFG_BL_03",
                        "signer_id": "ACTOR_HumanChiefEngineer",
                        "signer_is_human": True,
                        "new_aid": "ASN_API_PROMOTED_01",
                    },
                )
                assert c_prom == 200 and j_prom["promoted"] is True

                c_rep, j_rep = _http_json(
                    f"{base_url}/replay?ueo_id=UEO_SSC_001&prop=peak_casing_stress&cfg=CFG_BL_03&t_valid=120&t_as_of=130"
                )
                assert c_rep == 200 and j_rep["count"] == 1

                c_audit, j_audit = _http_json(f"{base_url}/audit/verify")
                assert c_audit == 200 and j_audit["valid"] is True
                return {
                    "passed": True,
                    "base_url": base_url,
                    "forbidden_calc_status": c_forbid,
                    "promote_status": c_prom,
                    "audit_entries": j_audit["total_entries"],
                }
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

        run_case("T-P1-01", "SQLite persistence across reconnect", t_p1_01)
        run_case("T-P1-02", "R3-L1 eliminated: fresh frozen objects per read", t_p1_02)
        run_case("T-P1-03", "Audit SHA-256 hash chain & tamper detection", t_p1_03)
        run_case("T-P1-04", "Open-format DEXPI/STEP/CAE parsers & synthetic markers", t_p1_04)
        run_case("T-P1-05", "2D/3D/CAE 1:4+4:1 consistency & R1/R2/R3 regression", t_p1_05)
        run_case("T-P1-06", "D-M4 occupies(FP, PhysicalInstance, cfg) & cross-layer check", t_p1_06)
        run_case("T-P1-07", "4-step CAE promotion, stale snap, cross-UEO, AI block (fault-inject target)", t_p1_07)
        run_case("T-P1-08", "D-L4 NCR_DEGRADED path (fail-closed, no Calculated issued)", t_p1_08)
        run_case("T-P1-09", "D-L5 3-valued Strong Kleene T/F/U (HOLD_UNKNOWN_EVIDENCE)", t_p1_09)
        run_case("T-P1-10", "D-H5 overlapping ACTIVE conflict & bitemporal replay/prospective guard", t_p1_10)
        run_case("T-P1-11", "D-L6 DIS-L1-001 path propagation (C_sigma ⊆ P_sigma ⊆ R_sigma)", t_p1_11)
        run_case("T-P1-12", "Local HTTP API E2E read/write & clean shutdown", t_p1_12)

    all_passed = all(v["passed"] for v in results.values())
    payload = {
        "suite": "UEOT_PHASE1_E2E",
        "evidence_tag": EVIDENCE_TAG,
        "fault_inject": fault_inject,
        "redlines": dict(REDLINES),
        "all_passed": all_passed,
        "passed_count": sum(1 for v in results.values() if v["passed"]),
        "total_count": len(results),
        "tests": results,
    }
    return all_passed, payload


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT Phase 1 E2E & Fault-Injection Test Suite")
    parser.add_argument("--json", dest="json_out", default=None, help="Optional output JSON path")
    parser.add_argument("--fault-inject", action="store_true", help="Enable fault injection (expected exit code 1)")
    args = parser.parse_args()

    all_passed, payload = run_all_tests(fault_inject=args.fault_inject)
    for cid, rec in payload["tests"].items():
        status = "PASS" if rec["passed"] else "FAIL"
        extra = f" | {rec['error']}" if not rec["passed"] and "error" in rec else ""
        print(f"[{status}] {cid}: {rec['title']}{extra}")
    print(
        f"SUMMARY: {payload['passed_count']}/{payload['total_count']} PASS "
        f"(fault_inject={args.fault_inject}, evidence_tag={EVIDENCE_TAG})"
    )

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
