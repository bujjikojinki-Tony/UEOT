#!/usr/bin/env python3
"""
CAE 求解包开放格式适配器（adapters/cae_result_adapter.py）

解析 JSON 格式 CAE 求解结果包（含 SYNTHETIC_OPEN_FORMAT_SAMPLE 标记）：
  - 注册 REP_CAE_MODEL 表示（若尚未存在）
  - 构造并注册 RAW_TOOL_OUTPUT 状态的 CAEPackage
  - 可选驱动 engine.promote_cae_output() 执行四步升格门控（支持 D-L4 NCR 降级与 D-L5 强 Kleene U 态）
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional, Union

from ueot_db_engine import CAEPackage, Representation, UEOTSQLiteEngine

SAMPLE_MARKER = "SYNTHETIC_OPEN_FORMAT_SAMPLE"


def parse_cae_result_file(json_path: Union[str, Path]) -> Dict[str, Any]:
    path = Path(json_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError("CAE result JSON root must be an object")
    required = ["pkg_id", "rep_cae_id", "ueo_id", "prop", "calc_value", "unit", "target_cfg", "input_snapshot_hash"]
    missing = [k for k in required if k not in data]
    if missing:
        raise ValueError(f"CAE result JSON missing required fields: {missing}")

    sample_cls = data.get("sample_classification", "UNSPECIFIED")
    return {
        "adapter": "cae_result_adapter",
        "source_file": str(path),
        "sample_classification": sample_cls,
        "synthetic_sample_confirmed": sample_cls == SAMPLE_MARKER,
        "rep_params": data.get("rep_params", {}),
        "package_spec": {
            "pkg_id": data["pkg_id"],
            "rep_cae_id": data["rep_cae_id"],
            "ueo_id": data["ueo_id"],
            "prop": data["prop"],
            "calc_value": float(data["calc_value"]),
            "unit": data["unit"],
            "target_cfg": data["target_cfg"],
            "input_snapshot_hash": data["input_snapshot_hash"],
            "solver_ver": data.get("solver_ver"),
            "mesh_fingerprint": data.get("mesh_fingerprint"),
            "bc_hash": data.get("bc_hash"),
            "converged": data.get("converged"),
            "margin_ok": data.get("margin_ok"),
        },
    }


def ingest_cae_result_file(
    engine: UEOTSQLiteEngine,
    json_path: Union[str, Path],
    *,
    override_snapshot_hash: Optional[str] = None,
    skip_existing_rep: bool = True,
    promote: bool = False,
    signer_id: Optional[str] = None,
    signer_is_human: Optional[bool] = None,
    new_aid: Optional[str] = None,
    t_valid: int = 120,
    t_from: int = 100,
    t_to: int = 300,
    recorded_at: int = 125,
    supersedes_aid: Optional[str] = None,
    allow_ncr_degrade: bool = False,
    ncr_aid: Optional[str] = None,
) -> Dict[str, Any]:
    parsed = parse_cae_result_file(json_path)
    spec = dict(parsed["package_spec"])
    if override_snapshot_hash is not None:
        spec["input_snapshot_hash"] = override_snapshot_hash

    rep_id = spec["rep_cae_id"]
    rep_ingested = False
    if not (skip_existing_rep and engine.get_rep(rep_id) is not None):
        engine.register_rep(
            Representation(
                rep_id=rep_id,
                rep_class="REP_CAE_MODEL",
                anchor_ueo=spec["ueo_id"],
                cfg=spec["target_cfg"],
                params=parsed["rep_params"],
                source_uri=f"cae://{Path(json_path).name}#{rep_id}",
            )
        )
        rep_ingested = True

    pkg = CAEPackage(**spec)
    engine.register_cae_package(pkg)

    result: Dict[str, Any] = {
        "adapter": "cae_result_adapter",
        "sample_classification": parsed["sample_classification"],
        "pkg_id": pkg.pkg_id,
        "rep_cae_id": rep_id,
        "rep_ingested": rep_ingested,
        "pkg_status": pkg.status,
    }

    if promote:
        promo = engine.promote_cae_output(
            pkg=pkg,
            target_cfg=spec["target_cfg"],
            t_valid=t_valid,
            signer_id=signer_id,
            signer_is_human=signer_is_human,
            new_aid=new_aid or f"ASN_{pkg.pkg_id}",
            t_from=t_from,
            t_to=t_to,
            recorded_at=recorded_at,
            supersedes_aid=supersedes_aid,
            allow_ncr_degrade=allow_ncr_degrade,
            ncr_aid=ncr_aid,
        )
        result["promotion"] = promo
        result["pkg_status"] = promo["pkg_status"]

    return result
