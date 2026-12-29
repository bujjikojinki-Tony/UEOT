#!/usr/bin/env python3
"""
ISO 10303-21 (STEP P21 AP242) 3D 装配与零件开放格式适配器（adapters/step_ap242_adapter.py）

解析标准 STEP Part 21 明文实体文件（HEADER / DATA）：
  - FILE_DESCRIPTION / FILE_NAME / FILE_SCHEMA（含 SYNTHETIC_OPEN_FORMAT_SAMPLE 标识校验）
  - PRODUCT / PRODUCT_DEFINITION_FORMATION / PRODUCT_DEFINITION
  - NEXT_ASSEMBLY_USAGE_OCCURRENCE（抽取装配体与 4 个子零件父子关系）
  - PROPERTY_DEFINITION + DESCRIPTIVE_REPRESENTATION_ITEM（抽取锚定 UEO、cfg 与关键工程参数）
  - 将 4 个子零件入库为 REP_3D_GEOMETRY 表示（支撑 2D 1:4 3D 跨粒度映射）
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Tuple, Union

from ueot_db_engine import Representation, UEOTSQLiteEngine

SAMPLE_MARKER = "SYNTHETIC_OPEN_FORMAT_SAMPLE"

ENTITY_RE = re.compile(r"^#(\d+)\s*=\s*([A-Z0-9_]+)\s*\((.*)\)\s*;$")


def _split_step_args(arg_str: str) -> List[str]:
    """按顶层逗号切分 STEP P21 参数（尊重单引号字符串与嵌套括号）。"""
    args: List[str] = []
    buf: List[str] = []
    depth = 0
    in_str = False
    i = 0
    while i < len(arg_str):
        ch = arg_str[i]
        if ch == "'":
            in_str = not in_str
            buf.append(ch)
        elif not in_str:
            if ch == "(":
                depth += 1
                buf.append(ch)
            elif ch == ")":
                depth -= 1
                buf.append(ch)
            elif ch == "," and depth == 0:
                args.append("".join(buf).strip())
                buf = []
            else:
                buf.append(ch)
        else:
            buf.append(ch)
        i += 1
    if buf:
        args.append("".join(buf).strip())
    return args


def _unquote(token: str) -> str:
    t = token.strip()
    if len(t) >= 2 and t[0] == "'" and t[-1] == "'":
        return t[1:-1].replace("''", "'")
    return t


def _coerce_param(val: str) -> Any:
    s = val.strip()
    try:
        if "." in s:
            f = float(s)
            return int(f) if f.is_integer() else f
        return int(s)
    except ValueError:
        return s


def parse_step_ap242_file(stp_path: Union[str, Path]) -> Dict[str, Any]:
    path = Path(stp_path)
    text = path.read_text(encoding="utf-8")
    if "ISO-10303-21;" not in text or "END-ISO-10303-21;" not in text:
        raise ValueError(f"Not a valid ISO 10303-21 STEP P21 file: {path}")

    header_match = re.search(r"HEADER;(.*?)ENDSEC;", text, flags=re.S)
    data_match = re.search(r"DATA;(.*?)ENDSEC;", text, flags=re.S)
    if not header_match or not data_match:
        raise ValueError(f"STEP P21 file missing HEADER or DATA section: {path}")

    header_text = header_match.group(1)
    sample_confirmed = SAMPLE_MARKER in header_text
    schema_match = re.search(r"FILE_SCHEMA\s*\(\s*\(\s*'([^']+)'\s*\)\s*\)", header_text)
    schema_name = schema_match.group(1) if schema_match else "UNKNOWN"

    entities: Dict[str, Tuple[str, List[str]]] = {}
    for raw_line in data_match.group(1).splitlines():
        line = raw_line.strip()
        if not line or line.startswith("/*"):
            continue
        m = ENTITY_RE.match(line)
        if m:
            eid = f"#{m.group(1)}"
            etype = m.group(2)
            args = _split_step_args(m.group(3))
            entities[eid] = (etype, args)

    # 解析 PRODUCT -> PRODUCT_DEFINITION_FORMATION -> PRODUCT_DEFINITION
    products: Dict[str, Dict[str, str]] = {}
    pdf_to_prod: Dict[str, str] = {}
    pdef_to_prod: Dict[str, str] = {}

    for eid, (etype, args) in entities.items():
        if etype == "PRODUCT" and len(args) >= 3:
            products[eid] = {
                "step_id": eid,
                "product_id": _unquote(args[0]),
                "name": _unquote(args[1]),
                "description": _unquote(args[2]),
            }
        elif etype == "PRODUCT_DEFINITION_FORMATION" and len(args) >= 3:
            pdf_to_prod[eid] = args[2].strip()
        elif etype == "PRODUCT_DEFINITION" and len(args) >= 3:
            pdef_to_prod[eid] = args[2].strip()

    def resolve_product_from_pdef(pdef_ref: str) -> Dict[str, str]:
        pdf_ref = pdef_to_prod.get(pdef_ref, "")
        prod_ref = pdf_to_prod.get(pdf_ref, "")
        return products.get(prod_ref, {})

    # 解析装配关系 NEXT_ASSEMBLY_USAGE_OCCURRENCE
    assembly_links: List[Dict[str, str]] = []
    for eid, (etype, args) in entities.items():
        if etype == "NEXT_ASSEMBLY_USAGE_OCCURRENCE" and len(args) >= 5:
            parent_prod = resolve_product_from_pdef(args[3].strip())
            child_prod = resolve_product_from_pdef(args[4].strip())
            assembly_links.append(
                {
                    "nauo_id": eid,
                    "occurrence_id": _unquote(args[0]),
                    "name": _unquote(args[1]),
                    "parent_product_id": parent_prod.get("product_id", ""),
                    "child_product_id": child_prod.get("product_id", ""),
                    "child_pdef": args[4].strip(),
                }
            )

    # 解析挂接在 PRODUCT_DEFINITION 上的 PROPERTY_DEFINITION 键值对（"k=v;k2=v2"）
    pdef_props: Dict[str, Dict[str, Any]] = {}
    for eid, (etype, args) in entities.items():
        if etype == "PROPERTY_DEFINITION" and len(args) >= 3:
            prop_name = _unquote(args[0])
            prop_desc = _unquote(args[1])
            target_pdef = args[2].strip()
            bucket = pdef_props.setdefault(target_pdef, {})
            if "=" in prop_desc:
                for pair in prop_desc.split(";"):
                    if "=" in pair:
                        k, v = pair.split("=", 1)
                        bucket[k.strip()] = _coerce_param(v)
            else:
                bucket[prop_name] = _coerce_param(prop_desc)

    reps_3d: List[Dict[str, Any]] = []
    for link in assembly_links:
        child_pdef = link["child_pdef"]
        child_prod = resolve_product_from_pdef(child_pdef)
        raw_props = dict(pdef_props.get(child_pdef, {}))
        anchor_ueo = str(raw_props.pop("anchor_ueo", "UEO_SSC_001"))
        cfg = str(raw_props.pop("cfg", "CFG_BL_03"))
        rep_id = child_prod.get("product_id", link["occurrence_id"])
        raw_props["step_entity"] = link["nauo_id"]
        raw_props["part_name"] = child_prod.get("name", link["name"])
        reps_3d.append(
            {
                "rep_id": rep_id,
                "rep_class": "REP_3D_GEOMETRY",
                "anchor_ueo": anchor_ueo,
                "cfg": cfg,
                "params": raw_props,
                "source_uri": f"step://{path.name}{child_pdef}",
            }
        )

    if not entities:
        raise ValueError(
            f"P1-M1 fail-closed: STEP AP242 file '{path}' contains 0 valid STEP P21 entities in DATA section"
        )
    if not assembly_links or not reps_3d:
        raise ValueError(
            f"P1-M1 fail-closed: STEP AP242 file '{path}' contains 0 valid NEXT_ASSEMBLY_USAGE_OCCURRENCE / 3D part representations"
        )

    return {
        "adapter": "step_ap242_adapter",
        "source_file": str(path),
        "schema_name": schema_name,
        "sample_classification": SAMPLE_MARKER if sample_confirmed else "UNSPECIFIED",
        "synthetic_sample_confirmed": sample_confirmed,
        "entity_count": len(entities),
        "assembly_links": assembly_links,
        "representations": reps_3d,
    }


def ingest_step_ap242_file(
    engine: UEOTSQLiteEngine,
    stp_path: Union[str, Path],
    skip_existing: bool = True,
) -> Dict[str, Any]:
    parsed = parse_step_ap242_file(stp_path)
    ingested_reps: List[str] = []
    for r in parsed["representations"]:
        if skip_existing and engine.get_rep(r["rep_id"]) is not None:
            continue
        engine.register_rep(Representation(**r))
        ingested_reps.append(r["rep_id"])

    return {
        "adapter": "step_ap242_adapter",
        "schema_name": parsed["schema_name"],
        "sample_classification": parsed["sample_classification"],
        "entity_count": parsed["entity_count"],
        "ingested_reps": ingested_reps,
    }
