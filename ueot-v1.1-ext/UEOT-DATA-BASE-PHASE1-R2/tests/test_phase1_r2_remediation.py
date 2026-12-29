#!/usr/bin/env python3
"""
UEOT Phase 1 R2 定点整改专项回归测试套件（tests/test_phase1_r2_remediation.py）

全覆盖 Sunny 独立评审报告（INDEPENDENT_REVIEW_PHASE1.md）中的 5 项整改要求：
  - P1-H1 (HIGH)   : 审计哈希链与全部核心业务表 state_hash 交叉绑定 + 尾部截断检出 + 外部检查点锚定
  - P1-M1 (MEDIUM) : 空但合式 DEXPI XML / STEP AP242 文件 fail-closed (ValueError)
  - P1-M2 (MEDIUM) : check_occupies_cross_layer_consistency(t_valid=None) 全量遍历所有有效 occupies
  - P1-M3 (MEDIUM) : promote_cae_output 单事务原子性（PROMOTED 与 NCR_DEGRADED 失败全回滚，零半提交卡死）
  - P1-L1 (LOW)    : HTTP API 畸形或非对象 JSON 请求体返回 400 Bad Request（非 409）

用法：
  PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_r2_remediation.py --json phase1_r2_remediation_results.json
"""

from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import sys
import tempfile
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Callable, Dict, Tuple

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from adapters.cae_result_adapter import ingest_cae_result_file
from adapters.dexpi_pid_adapter import ingest_dexpi_pid_file, parse_dexpi_pid_file
from adapters.step_ap242_adapter import ingest_step_ap242_file, parse_step_ap242_file
from ueot_db_engine import (
    Actor,
    EVIDENCE_TAG,
    QualifiedAssertion,
    REDLINES,
    Representation,
    UEO,
    UEOTSQLiteEngine,
)
from ueot_http_api import start_api_server

SAMPLES_DIR = ROOT_DIR / "samples"


def _http_raw(url: str, method: str = "GET", raw_body: bytes | None = None) -> Tuple[int, Dict[str, Any]]:
    headers = {"Content-Type": "application/json"} if raw_body is not None else {}
    req = urllib.request.Request(url, data=raw_body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        return err.code, json.loads(err.read().decode("utf-8"))


def _bootstrap_db(db_path: Path) -> str:
    with UEOTSQLiteEngine(db_path) as eng:
        eng.register_actor(Actor("ACTOR_HumanChiefEngineer", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))
        eng.register_actor(Actor("ACTOR_CAE_SOLVER_BOT", "AI_OR_TOOL", "ThermalHydraulicsSolverBot"))
        ingest_dexpi_pid_file(eng, SAMPLES_DIR / "ssc001_pid_dexpi.xml")
        ingest_step_ap242_file(eng, SAMPLES_DIR / "ssc001_3d_ap242.stp")
        snap_hash = eng.freeze_cfg_snapshot(
            "CFG_BL_03",
            {"pid": "ssc001_pid_dexpi.xml", "cad": "ssc001_3d_ap242.stp", "rated_flow": 500, "dn": 200},
        )
        ingest_cae_result_file(eng, SAMPLES_DIR / "ssc001_cae_result.json", override_snapshot_hash=snap_hash)
        return snap_hash


def run_all_r2_tests() -> Tuple[bool, Dict[str, Any]]:
    results: Dict[str, Dict[str, Any]] = {}

    def run_case(cid: str, title: str, fn: Callable[[], Dict[str, Any]]) -> None:
        try:
            detail = fn()
            passed = bool(detail.pop("passed", True))
            results[cid] = {"title": title, "passed": passed, "detail": detail}
        except Exception as exc:
            results[cid] = {"title": title, "passed": False, "error": f"{type(exc).__name__}: {exc}"}

    with tempfile.TemporaryDirectory(prefix="ueot_phase1_r2_") as tmpdir:
        tmp = Path(tmpdir)

        # ------------------------------------------------------------------
        # P1-H1: 审计哈希链与业务表状态交叉绑定 + 链尾截断检出 + 外部检查点
        # ------------------------------------------------------------------
        def t_r2_h1_business_table_tamper() -> Dict[str, Any]:
            db_base = tmp / "h1_base.db"
            _bootstrap_db(db_base)
            with UEOTSQLiteEngine(db_base) as eng:
                eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PASS",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_CALC_FOR_TAMPER",
                    t_from=100,
                    t_to=300,
                    recorded_at=125,
                )
                assert eng.verify_audit_chain()["valid"] is True

            # (1) 直接 UPDATE assertions
            db1 = tmp / "h1_upd_assertions.db"
            shutil.copy2(db_base, db1)
            c1 = sqlite3.connect(str(db1))
            c1.execute("UPDATE assertions SET value_json = '1.0' WHERE aid = 'ASN_CALC_FOR_TAMPER'")
            c1.commit()
            c1.close()
            with UEOTSQLiteEngine(db1) as e1:
                r1 = e1.verify_audit_chain()
                assert r1["valid"] is False
                assert r1["reason"] == "BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED"

            # (2) 直接 UPDATE cfg_snapshots
            db2 = tmp / "h1_upd_snap.db"
            shutil.copy2(db_base, db2)
            c2 = sqlite3.connect(str(db2))
            c2.execute("UPDATE cfg_snapshots SET snapshot_hash = ? WHERE cfg = 'CFG_BL_03'", ("0" * 64,))
            c2.commit()
            c2.close()
            with UEOTSQLiteEngine(db2) as e2:
                r2 = e2.verify_audit_chain()
                assert r2["valid"] is False
                assert r2["reason"] == "BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED"

            # (3) 直接 INSERT 业务表 ueos
            db3 = tmp / "h1_ins_ueo.db"
            shutil.copy2(db_base, db3)
            c3 = sqlite3.connect(str(db3))
            c3.execute(
                "INSERT INTO ueos (uid, kind, obj_type, role, function) VALUES ('UEO_ROGUE', 'PHYSICAL_INSTANCE', 'Valve', 'Rogue', 'None')"
            )
            c3.commit()
            c3.close()
            with UEOTSQLiteEngine(db3) as e3:
                r3 = e3.verify_audit_chain()
                assert r3["valid"] is False
                assert r3["reason"] == "BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED"

            # (4) 直接 DELETE 业务表 impact_edges
            db4 = tmp / "h1_del_edge.db"
            shutil.copy2(db_base, db4)
            c4 = sqlite3.connect(str(db4))
            c4.execute("DELETE FROM impact_edges WHERE edge_id = (SELECT edge_id FROM impact_edges LIMIT 1)")
            c4.commit()
            c4.close()
            with UEOTSQLiteEngine(db4) as e4:
                r4 = e4.verify_audit_chain()
                assert r4["valid"] is False
                assert r4["reason"] == "BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED"

            return {
                "passed": True,
                "assertions_update_detected": r1["reason"],
                "cfg_snapshots_update_detected": r2["reason"],
                "ueos_insert_detected": r3["reason"],
                "impact_edges_delete_detected": r4["reason"],
            }

        def t_r2_h1_tail_truncation_and_checkpoint() -> Dict[str, Any]:
            db = tmp / "h1_ckpt.db"
            _bootstrap_db(db)

            # 在升格前拍一份旧库副本（模拟攻击者事后“同步回滚业务表 + 截断审计链尾”）
            db_older_snapshot = tmp / "h1_older_copy.db"
            shutil.copy2(db, db_older_snapshot)

            with UEOTSQLiteEngine(db) as eng:
                eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PASS",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_CALC_CKPT",
                    t_from=100,
                    t_to=300,
                    recorded_at=125,
                )
                ckpt = eng.export_audit_checkpoint()
                assert ckpt["head_seq"] > 10
                assert eng.verify_audit_chain(
                    expected_head_hash=ckpt["head_hash"],
                    expected_min_seq=ckpt["head_seq"],
                )["valid"] is True

            # (1) 仅删除 audit_ledger 尾部行 -> 库内自检立即检出 INVALID
            db_tail_only = tmp / "h1_tail_only.db"
            shutil.copy2(db, db_tail_only)
            ct = sqlite3.connect(str(db_tail_only))
            ct.execute("DELETE FROM audit_ledger WHERE seq = (SELECT MAX(seq) FROM audit_ledger)")
            ct.commit()
            ct.close()
            with UEOTSQLiteEngine(db_tail_only) as et:
                res_tail = et.verify_audit_chain()
                assert res_tail["valid"] is False
                assert res_tail["reason"] == "BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED"

            # (2) 清空全部 audit_ledger 但保留业务表 -> 库内自检立即检出 INVALID
            db_wiped = tmp / "h1_wiped.db"
            shutil.copy2(db, db_wiped)
            cw = sqlite3.connect(str(db_wiped))
            cw.execute("DELETE FROM audit_ledger")
            cw.commit()
            cw.close()
            with UEOTSQLiteEngine(db_wiped) as ew:
                res_wiped = ew.verify_audit_chain()
                assert res_wiped["valid"] is False
                assert res_wiped["reason"] == "UNAUDITED_BUSINESS_STATE_OR_AUDIT_WIPED"

            # (3) 同步回滚业务表 + 截断审计链尾（用旧库替换）：库内自检本身一致，但外部检查点锚定立即检出 INVALID
            with UEOTSQLiteEngine(db_older_snapshot) as eo:
                in_db_only = eo.verify_audit_chain()
                assert in_db_only["valid"] is True  # 诚实边界：无外部锚点时旧前缀本身自洽
                by_min_seq = eo.verify_audit_chain(expected_min_seq=ckpt["head_seq"])
                assert by_min_seq["valid"] is False
                assert by_min_seq["reason"].startswith("AUDIT_TAIL_TRUNCATED_BELOW_MIN_SEQ")
                by_head = eo.verify_audit_chain(expected_head_hash=ckpt["head_hash"])
                assert by_head["valid"] is False
                assert by_head["reason"] == "EXTERNAL_CHECKPOINT_HEAD_HASH_MISMATCH"

            return {
                "passed": True,
                "tail_delete_in_db_detected": res_tail["reason"],
                "audit_wipe_detected": res_wiped["reason"],
                "joint_rollback_detected_by_min_seq": by_min_seq["reason"],
                "joint_rollback_detected_by_head_hash": by_head["reason"],
            }

        # ------------------------------------------------------------------
        # P1-M1: 空但合式 DEXPI / STEP 文件 fail-closed
        # ------------------------------------------------------------------
        def t_r2_m1_empty_wellformed_adapters() -> Dict[str, Any]:
            empty_dexpi = tmp / "empty_wellformed.xml"
            empty_dexpi.write_text(
                '<?xml version="1.0" encoding="UTF-8"?>\n'
                '<PlantModel><PlantInformation SchemaVersion="3.3.3" '
                'SampleClassification="SYNTHETIC_OPEN_FORMAT_SAMPLE" '
                'ConfigurationBaseline="CFG_BL_03"/></PlantModel>\n',
                encoding="utf-8",
            )
            empty_step_no_entities = tmp / "empty_data.stp"
            empty_step_no_entities.write_text(
                "ISO-10303-21;\n"
                "HEADER;\n"
                "FILE_DESCRIPTION(('SYNTHETIC_OPEN_FORMAT_SAMPLE'),'2;1');\n"
                "FILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF'));\n"
                "ENDSEC;\n"
                "DATA;\n"
                "ENDSEC;\n"
                "END-ISO-10303-21;\n",
                encoding="utf-8",
            )
            empty_step_no_nauo = tmp / "no_nauo.stp"
            empty_step_no_nauo.write_text(
                "ISO-10303-21;\n"
                "HEADER;\n"
                "FILE_DESCRIPTION(('SYNTHETIC_OPEN_FORMAT_SAMPLE'),'2;1');\n"
                "FILE_SCHEMA(('AP242_MANAGED_MODEL_BASED_3D_ENGINEERING_MIM_LF'));\n"
                "ENDSEC;\n"
                "DATA;\n"
                "#1 = PRODUCT('P1','Dummy','Desc',(#2));\n"
                "ENDSEC;\n"
                "END-ISO-10303-21;\n",
                encoding="utf-8",
            )

            db = tmp / "m1.db"
            with UEOTSQLiteEngine(db) as eng:
                for label, fn in [
                    ("parse_dexpi_empty", lambda: parse_dexpi_pid_file(empty_dexpi)),
                    ("ingest_dexpi_empty", lambda: ingest_dexpi_pid_file(eng, empty_dexpi)),
                    ("parse_step_empty_data", lambda: parse_step_ap242_file(empty_step_no_entities)),
                    ("ingest_step_empty_data", lambda: ingest_step_ap242_file(eng, empty_step_no_entities)),
                    ("parse_step_no_nauo", lambda: parse_step_ap242_file(empty_step_no_nauo)),
                    ("ingest_step_no_nauo", lambda: ingest_step_ap242_file(eng, empty_step_no_nauo)),
                ]:
                    raised = False
                    try:
                        fn()
                    except ValueError:
                        raised = True
                    assert raised, f"{label} should raise ValueError (fail-closed)"

            return {"passed": True, "all_6_empty_wellformed_cases_rejected": True}

        # ------------------------------------------------------------------
        # P1-M2: occupies 跨层核查 t_valid=None 时全量遍历所有有效占用
        # ------------------------------------------------------------------
        def t_r2_m2_occupies_full_traversal() -> Dict[str, Any]:
            db = tmp / "m2.db"
            _bootstrap_db(db)
            with UEOTSQLiteEngine(db) as eng:
                # 第 1 段占用 [100, 200): UEO_SSC_001 与 FP_001 一致（rated_flow=500, dn=200）
                eng.register_occupies(
                    "OCC_01_GOOD", "FP_001", "UEO_SSC_001", "CFG_BL_03", 100, 200, "ACTOR_HumanChiefEngineer"
                )
                # 第 2 段相邻占用 [200, 400): UEO_SSC_002 参数失配（dn=250 != 200）
                eng.register_ueo(
                    UEO("UEO_SSC_002", "PHYSICAL_INSTANCE", "CentrifugalPump", "ReplacementPump", "SafetyInjectionFunction")
                )
                eng.register_rep(
                    Representation(
                        "REP_3D_SSC002_BAD",
                        "REP_3D_GEOMETRY",
                        "UEO_SSC_002",
                        "CFG_BL_03",
                        {"rated_flow": 500, "dn": 250},
                        "step://replacement_mismatch",
                    )
                )
                eng.register_occupies(
                    "OCC_02_BAD", "FP_001", "UEO_SSC_002", "CFG_BL_03", 200, 400, "ACTOR_HumanChiefEngineer"
                )

                # t_valid=150 仅落在第 1 段 -> CONSISTENT
                r_first = eng.check_occupies_cross_layer_consistency("FP_001", "CFG_BL_03", ["rated_flow", "dn"], t_valid=150)
                assert r_first["status"] == "CONSISTENT" and r_first["checked_occ_ids"] == ["OCC_01_GOOD"]

                # t_valid=None 必须遍历全部 2 段并检出第 2 段失配 -> BLOCK_SET
                r_all = eng.check_occupies_cross_layer_consistency("FP_001", "CFG_BL_03", ["rated_flow", "dn"], t_valid=None)
                assert r_all["status"] == "BLOCK_SET"
                assert r_all["reason"] == "OCCUPIES_CROSS_LAYER_PARAM_MISMATCH"
                assert r_all["checked_occ_ids"] == ["OCC_01_GOOD", "OCC_02_BAD"]
                assert r_all["failed_occ_ids"] == ["OCC_02_BAD"]
                assert any(c["occ_id"] == "OCC_02_BAD" and c["param"] == "dn" for c in r_all["conflicts"])

                return {
                    "passed": True,
                    "t_valid_150": r_first["status"],
                    "t_valid_none_status": r_all["status"],
                    "checked_occ_ids": r_all["checked_occ_ids"],
                    "failed_occ_ids": r_all["failed_occ_ids"],
                }

        # ------------------------------------------------------------------
        # P1-M3: promote_cae_output 单事务原子性（PROMOTED 与 NCR 路径失败全回滚）
        # ------------------------------------------------------------------
        def t_r2_m3_promote_atomicity() -> Dict[str, Any]:
            db = tmp / "m3.db"
            snap_hash = _bootstrap_db(db)
            with UEOTSQLiteEngine(db) as eng:
                # 预置一个 Design 断言用于制造 aid 主键冲突
                eng.add_assertion(
                    QualifiedAssertion(
                        aid="ASN_COLLIDE",
                        ueo_id="UEO_SSC_001",
                        prop="rated_flow",
                        value=500,
                        unit="m3/h",
                        value_role="Design",
                        context="PRE_EXISTING",
                        cfg="CFG_BL_03",
                        t_from=100,
                        t_to=300,
                        recorded_at=105,
                        provenance={"src": "seed"},
                        authority_holder="ACTOR_HumanChiefEngineer",
                        is_human_authority=True,
                    )
                )
                # 预置一个可被 supersedes 的旧断言，验证事务回滚时也不会被误标 SUPERSEDED
                eng.add_assertion(
                    QualifiedAssertion(
                        aid="ASN_OLD_TARGET",
                        ueo_id="UEO_SSC_001",
                        prop="peak_casing_stress",
                        value=160.0,
                        unit="MPa",
                        value_role="Design",
                        context="OLD_ESTIMATE",
                        cfg="CFG_BL_03",
                        t_from=100,
                        t_to=300,
                        recorded_at=106,
                        provenance={"src": "seed"},
                        authority_holder="ACTOR_HumanChiefEngineer",
                        is_human_authority=True,
                    )
                )

                # (1) PROMOTED 路径碰撞 aid -> 抛 ValueError 且整笔事务回滚
                audit_before = eng.verify_audit_chain()
                collided = False
                try:
                    eng.promote_cae_output(
                        pkg="CAE_PKG_BL03_PASS",
                        target_cfg="CFG_BL_03",
                        t_valid=120,
                        signer_id="ACTOR_HumanChiefEngineer",
                        signer_is_human=True,
                        new_aid="ASN_COLLIDE",
                        t_from=100,
                        t_to=300,
                        recorded_at=125,
                        supersedes_aid="ASN_OLD_TARGET",
                    )
                except ValueError:
                    collided = True
                assert collided is True
                assert eng.get_cae_package("CAE_PKG_BL03_PASS").status == "RAW_TOOL_OUTPUT"
                assert eng.get_assertion("ASN_OLD_TARGET").status == "ACTIVE"
                assert sum(1 for a in eng.assertions.values() if a.value_role == "Calculated") == 0
                audit_after_fail = eng.verify_audit_chain()
                assert audit_after_fail["valid"] is True
                assert audit_after_fail["total_entries"] == audit_before["total_entries"]

                # 重试合法 new_aid -> 正常升格成功（包未卡死）
                retry_ok = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_PASS",
                    target_cfg="CFG_BL_03",
                    t_valid=120,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_CALC_FRESH_01",
                    t_from=100,
                    t_to=300,
                    recorded_at=125,
                    supersedes_aid="ASN_OLD_TARGET",
                )
                assert retry_ok["promoted"] is True
                assert eng.get_cae_package("CAE_PKG_BL03_PASS").status == "PROMOTED"
                assert eng.get_assertion("ASN_OLD_TARGET").status == "SUPERSEDED"
                assert eng.get_assertion("ASN_CALC_FRESH_01") is not None

                # (2) NCR_DEGRADED 路径碰撞 ncr_aid -> 同样整笔回滚，包保持 RAW_TOOL_OUTPUT（使用不重叠区间 [300, 500)）
                ingest_cae_result_file(
                    eng, SAMPLES_DIR / "ssc001_cae_margin_fail.json", override_snapshot_hash=snap_hash
                )
                block_before = len(eng.block_set)
                ncr_collided = False
                try:
                    eng.promote_cae_output(
                        pkg="CAE_PKG_BL03_MARGIN_FAIL",
                        target_cfg="CFG_BL_03",
                        t_valid=350,
                        signer_id="ACTOR_HumanChiefEngineer",
                        signer_is_human=True,
                        new_aid="ASN_TRY_NCR",
                        t_from=300,
                        t_to=500,
                        recorded_at=360,
                        allow_ncr_degrade=True,
                        ncr_aid="ASN_COLLIDE",
                    )
                except ValueError:
                    ncr_collided = True
                assert ncr_collided is True
                assert eng.get_cae_package("CAE_PKG_BL03_MARGIN_FAIL").status == "RAW_TOOL_OUTPUT"
                assert len(eng.block_set) == block_before
                assert eng.verify_audit_chain()["valid"] is True

                # 重试合法 ncr_aid -> 正常完成 NCR 降级
                ncr_ok = eng.promote_cae_output(
                    pkg="CAE_PKG_BL03_MARGIN_FAIL",
                    target_cfg="CFG_BL_03",
                    t_valid=350,
                    signer_id="ACTOR_HumanChiefEngineer",
                    signer_is_human=True,
                    new_aid="ASN_TRY_NCR",
                    t_from=300,
                    t_to=500,
                    recorded_at=360,
                    allow_ncr_degrade=True,
                    ncr_aid="NCR_FRESH_01",
                )
                assert ncr_ok["promoted"] is False and ncr_ok["pkg_status"] == "NCR_DEGRADED"
                assert eng.get_assertion("NCR_FRESH_01").value_role == "NCR_DEGRADED"
                assert eng.verify_audit_chain()["valid"] is True

                return {
                    "passed": True,
                    "promoted_rollback_then_retry": "PASS",
                    "ncr_rollback_then_retry": "PASS",
                }

        # ------------------------------------------------------------------
        # P1-L1: HTTP API 畸形与非对象 JSON 返回 400 Bad Request + 检查点端点
        # ------------------------------------------------------------------
        def t_r2_l1_http_bad_json_400() -> Dict[str, Any]:
            db = tmp / "l1.db"
            _bootstrap_db(db)
            server, thread, base_url = start_api_server(db, host="127.0.0.1", port=0)
            try:
                c_malformed, j_malformed = _http_raw(f"{base_url}/assertions", method="POST", raw_body=b"{not json")
                assert c_malformed == 400, f"Expected 400 for malformed JSON, got {c_malformed}"

                c_array, j_array = _http_raw(f"{base_url}/assertions", method="POST", raw_body=b"[1, 2, 3]")
                assert c_array == 400, f"Expected 400 for JSON array, got {c_array}"

                c_str, _ = _http_raw(f"{base_url}/actors", method="POST", raw_body=b'"hello"')
                assert c_str == 400, f"Expected 400 for JSON string, got {c_str}"

                # 业务冲突（重复 actor_id）仍为 409 Conflict
                dup_body = json.dumps(
                    {"actor_id": "ACTOR_HumanChiefEngineer", "actor_type": "HUMAN_GOVERNED_AUTHORITY", "role": "Dup"}
                ).encode("utf-8")
                c_conflict, _ = _http_raw(f"{base_url}/actors", method="POST", raw_body=dup_body)
                assert c_conflict == 409

                # 外部检查点导出与锚定核验端点
                c_ckpt, ckpt = _http_raw(f"{base_url}/audit/checkpoint", method="GET")
                assert c_ckpt == 200 and ckpt["head_seq"] > 0
                c_ver_ok, ver_ok = _http_raw(
                    f"{base_url}/audit/verify?expected_head_hash={ckpt['head_hash']}&expected_min_seq={ckpt['head_seq']}",
                    method="GET",
                )
                assert c_ver_ok == 200 and ver_ok["valid"] is True
                c_ver_bad, ver_bad = _http_raw(
                    f"{base_url}/audit/verify?expected_min_seq={ckpt['head_seq'] + 10}",
                    method="GET",
                )
                assert c_ver_bad == 409 and ver_bad["valid"] is False

                return {
                    "passed": True,
                    "malformed_json_status": c_malformed,
                    "array_json_status": c_array,
                    "string_json_status": c_str,
                    "duplicate_actor_conflict_status": c_conflict,
                    "checkpoint_endpoint_status": c_ckpt,
                }
            finally:
                server.shutdown()
                server.server_close()
                thread.join(timeout=2)

        run_case("T-R2-H1a", "P1-H1: Direct UPDATE/INSERT/DELETE on business tables detected as INVALID", t_r2_h1_business_table_tamper)
        run_case("T-R2-H1b", "P1-H1: Audit tail DELETE, wipe & external checkpoint joint-rollback detection", t_r2_h1_tail_truncation_and_checkpoint)
        run_case("T-R2-M1", "P1-M1: Well-formed empty DEXPI/STEP files fail-closed with ValueError", t_r2_m1_empty_wellformed_adapters)
        run_case("T-R2-M2", "P1-M2: occupies cross-layer check (t_valid=None) traverses ALL active links", t_r2_m2_occupies_full_traversal)
        run_case("T-R2-M3", "P1-M3: promote_cae_output single-transaction atomicity (PROMOTED & NCR)", t_r2_m3_promote_atomicity)
        run_case("T-R2-L1", "P1-L1: HTTP API malformed/non-object JSON returns 400 + checkpoint endpoints", t_r2_l1_http_bad_json_400)

    all_passed = all(v["passed"] for v in results.values())
    payload = {
        "suite": "UEOT_PHASE1_R2_REMEDIATION",
        "evidence_tag": EVIDENCE_TAG,
        "redlines": dict(REDLINES),
        "all_passed": all_passed,
        "passed_count": sum(1 for v in results.values() if v["passed"]),
        "total_count": len(results),
        "tests": results,
    }
    return all_passed, payload


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT Phase 1 R2 Remediation Regression Suite")
    parser.add_argument("--json", dest="json_out", default=None, help="Optional output JSON path")
    args = parser.parse_args()

    all_passed, payload = run_all_r2_tests()
    for cid, rec in payload["tests"].items():
        status = "PASS" if rec["passed"] else "FAIL"
        extra = f" | {rec['error']}" if not rec["passed"] and "error" in rec else ""
        print(f"[{status}] {cid}: {rec['title']}{extra}")
    print(
        f"SUMMARY: {payload['passed_count']}/{payload['total_count']} PASS "
        f"(evidence_tag={EVIDENCE_TAG})"
    )

    if args.json_out:
        Path(args.json_out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    return 0 if all_passed else 1


if __name__ == "__main__":
    sys.exit(main())
