#!/usr/bin/env python3
"""
Proteus / DEXPI XML 2D P&ID 开放格式适配器（adapters/dexpi_pid_adapter.py）

支持解析 Proteus/DEXPI XML 风格 2D P&ID 文件：
  - PlantInformation 头部元数据与 SYNTHETIC_OPEN_FORMAT_SAMPLE 标记
  - Equipment（设备 Tag、UEO 类型/功能位置、GenericAttributes 工艺参数）
  - PipingNetworkSystem / PipingNetworkSegment（连接拓扑 -> ImpactEdge，含 confirmed/stopped 约束属性）
  - 入库为 UEO + REP_2D_TOPOLOGY 表示 + ImpactEdge（幂等跳过已存在 UEO/Rep 或严格报错可选）
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Union

from ueot_db_engine import ImpactEdge, Representation, UEO, UEOTSQLiteEngine

SAMPLE_MARKER = "SYNTHETIC_OPEN_FORMAT_SAMPLE"


def _coerce_value(val_str: str, value_type: str) -> Any:
    vt = value_type.strip().lower()
    if vt in ("int", "integer"):
        return int(val_str)
    if vt in ("float", "double", "real", "number"):
        f = float(val_str)
        return int(f) if f.is_integer() else f
    if vt in ("bool", "boolean"):
        return val_str.strip().lower() in ("true", "1", "yes")
    return val_str


def parse_dexpi_pid_file(xml_path: Union[str, Path]) -> Dict[str, Any]:
    path = Path(xml_path)
    tree = ET.parse(path)
    root = tree.getroot()
    if root.tag != "PlantModel":
        raise ValueError(f"Expected DEXPI/Proteus root tag 'PlantModel', got '{root.tag}'")

    plant_info = root.find("PlantInformation")
    schema_version = plant_info.attrib.get("SchemaVersion", "unknown") if plant_info is not None else "unknown"
    sample_classification = (
        plant_info.attrib.get("SampleClassification", "UNSPECIFIED") if plant_info is not None else "UNSPECIFIED"
    )
    cfg = plant_info.attrib.get("ConfigurationBaseline", "CFG_UNSPECIFIED") if plant_info is not None else "CFG_UNSPECIFIED"

    ueos: List[Dict[str, Any]] = []
    reps_2d: List[Dict[str, Any]] = []
    edges: List[Dict[str, Any]] = []

    for eq in root.findall("Equipment"):
        rep_id = eq.attrib["ID"]
        tag = eq.attrib["TagName"]
        ueo_id = eq.attrib.get("UEOID", tag)
        ueo_kind = eq.attrib.get("UEOKind", "PHYSICAL_INSTANCE")
        obj_type = eq.attrib.get("ComponentClass", "Equipment")
        role = eq.attrib.get("Role", obj_type)
        function = eq.attrib.get("Function", "ProcessFunction")
        fp_ueo_id = eq.attrib.get("FunctionalPositionUEO")

        params: Dict[str, Any] = {"tag_name": tag}
        for ga_group in eq.findall("GenericAttributes"):
            for ga in ga_group.findall("GenericAttribute"):
                name = ga.attrib["Name"]
                raw_val = ga.attrib["Value"]
                vtype = ga.attrib.get("Type", "string")
                params[name] = _coerce_value(raw_val, vtype)

        ueos.append(
            {
                "uid": ueo_id,
                "kind": ueo_kind,
                "obj_type": obj_type,
                "role": role,
                "function": function,
            }
        )
        if fp_ueo_id:
            ueos.append(
                {
                    "uid": fp_ueo_id,
                    "kind": "FUNCTIONAL_POSITION",
                    "obj_type": f"{obj_type}Position",
                    "role": f"{role}Position",
                    "function": function,
                }
            )
            reps_2d.append(
                {
                    "rep_id": f"{rep_id}_FP",
                    "rep_class": "REP_2D_TOPOLOGY",
                    "anchor_ueo": fp_ueo_id,
                    "cfg": cfg,
                    "params": dict(params),
                    "source_uri": f"dexpi://{path.name}#{rep_id}_FP",
                }
            )

        reps_2d.append(
            {
                "rep_id": rep_id,
                "rep_class": "REP_2D_TOPOLOGY",
                "anchor_ueo": ueo_id,
                "cfg": cfg,
                "params": params,
                "source_uri": f"dexpi://{path.name}#{rep_id}",
            }
        )

    for pns in root.findall("PipingNetworkSystem"):
        for seg in pns.findall("PipingNetworkSegment"):
            seg_id = seg.attrib["ID"]
            conn = seg.find("Connection")
            if conn is None:
                continue
            src = conn.attrib["FromUEO"]
            dst = conn.attrib["ToUEO"]
            rel_type = conn.attrib.get("RelationType", "HydraulicConnection")
            typed = conn.attrib.get("Typed", "true").lower() == "true"
            ruled = conn.attrib.get("Ruled", "true").lower() == "true"
            stopped = conn.attrib.get("Stopped", "false").lower() == "true"
            confirmed = conn.attrib.get("Confirmed", "false").lower() == "true"
            reason = conn.attrib.get("Reason", "")
            edges.append(
                {
                    "edge_id": seg_id,
                    "src": src,
                    "dst": dst,
                    "rel_type": rel_type,
                    "typed": typed,
                    "ruled": ruled,
                    "stopped": stopped,
                    "confirmed": confirmed,
                    "reason": reason,
                }
            )

    if not ueos or not reps_2d:
        raise ValueError(
            f"P1-M1 fail-closed: DEXPI/Proteus XML '{path}' contains 0 valid Equipment entities"
        )

    return {
        "adapter": "dexpi_pid_adapter",
        "source_file": str(path),
        "schema_version": schema_version,
        "sample_classification": sample_classification,
        "synthetic_sample_confirmed": sample_classification == SAMPLE_MARKER,
        "cfg": cfg,
        "ueos": ueos,
        "representations": reps_2d,
        "impact_edges": edges,
    }


def ingest_dexpi_pid_file(
    engine: UEOTSQLiteEngine,
    xml_path: Union[str, Path],
    skip_existing: bool = True,
) -> Dict[str, Any]:
    parsed = parse_dexpi_pid_file(xml_path)
    ingested_ueos: List[str] = []
    ingested_reps: List[str] = []
    ingested_edges: List[str] = []

    for u in parsed["ueos"]:
        if skip_existing and engine.get_ueo(u["uid"]) is not None:
            continue
        engine.register_ueo(UEO(**u))
        ingested_ueos.append(u["uid"])

    for r in parsed["representations"]:
        if skip_existing and engine.get_rep(r["rep_id"]) is not None:
            continue
        engine.register_rep(Representation(**r))
        ingested_reps.append(r["rep_id"])

    existing_edge_ids = {e.edge_id for e in engine.impact_edges}
    for e in parsed["impact_edges"]:
        if skip_existing and e["edge_id"] in existing_edge_ids:
            continue
        engine.register_impact_edge(ImpactEdge(**e))
        ingested_edges.append(e["edge_id"])

    return {
        "adapter": "dexpi_pid_adapter",
        "sample_classification": parsed["sample_classification"],
        "cfg": parsed["cfg"],
        "ingested_ueos": ingested_ueos,
        "ingested_reps": ingested_reps,
        "ingested_edges": ingested_edges,
    }
