#!/usr/bin/env python3
"""
UEOT Phase 1 SQLite 持久化双时态双账本与审计哈希链引擎（ueot_db_engine.py）

严格证据与治理红线声明：
  - 本模块为 UEOT-V1.1-EXT 候选扩展的 Phase 1 持久化数据底座工程原型，
    全部示例与验证严格标注为 `SYNTHETIC_OPEN_FORMAT_SAMPLE_ONLY`，
    不构成真实核电/工业生产环境验收证据。
  - UEOT-V1.0 = READ_ONLY | MAJOR_REVISION / NO_GO | theory_PASS = 0
  - Industrial Validation = NOT_RUN | CL-010a / CL-010b = UNPROVEN
  - global_originality_claim = NOT_CLAIMED

相对 R3 内存原型的核心工程演进：
  1. SQLite 持久化双时态双账本（标准库 sqlite3，零第三方依赖），跨连接重开一致。
  2. 消除 R3-L1：所有读接口均从 SQLite 反序列化构造全新冻结对象，不与存储层共享内存实例身份。
  3. 追加式审计哈希链（audit_ledger）：每次关键写入在同一事务中追加 SHA-256 哈希链记录，
     并提供 verify_audit_chain() 独立校验函数，可精确检出对数据库行的直接篡改。
  4. 完整保留 R1/R2/R3 全部高/中危防线（D-H1..H5, R2-H1..H4, R2-M1..M7）。
  5. 补齐 4 项留待项：
     - D-M4：occupies(fp_ueo_id, phys_ueo_id, cfg, [t_from, t_to)) 关系表与跨层表示一致性核查；
     - D-L4：CAE 裕量不足时显式允许记录 NCR_DEGRADED 事实并拒绝升格为 Calculated（保持 fail-closed）；
     - D-L5：三值强 Kleene T / F / U，证据待定/缺失时真实产出 U 并阻断升格（区分 F 与 U）；
     - D-L6：DIS-L1-001 路径传播同时计算 R_sigma、P_sigma（潜在影响集）与 C_sigma（确定影响集），
             保证 C_sigma ⊆ P_sigma ⊆ R_sigma。
"""

from __future__ import annotations

import copy
import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple, Union

EVIDENCE_TAG = "SYNTHETIC_OPEN_FORMAT_SAMPLE_ONLY"

REDLINES: Mapping[str, Any] = MappingProxyType(
    {
        "UEOT-V1.0": "READ_ONLY",
        "Extension_Status": "UEOT-V1.1-EXT_CANDIDATE_ONLY",
        "Phase": "PHASE1_R2_REMEDIATION_PENDING_SUNNY_REVIEW",
        "Evidence_Tag": EVIDENCE_TAG,
        "theory_PASS": 0,
        "Baseline_Update": "NO_GO",
        "MAJOR_REVISION": "YES",
        "Industrial_Validation": "NOT_RUN",
        "Global_Originality_Claim": "NOT_CLAIMED",
        "CL-010a": "UNPROVEN",
        "CL-010b": "UNPROVEN",
    }
)

GENESIS_HASH = "0" * 64

# P1-H1: 纳入审计状态交叉绑定的全部核心业务表与账本表（按主键严格有序）
AUDITED_STATE_TABLES: Tuple[Tuple[str, str], ...] = (
    ("actors", "actor_id"),
    ("ueos", "uid"),
    ("representations", "rep_id"),
    ("gran_maps", "mid"),
    ("occupies", "occ_id"),
    ("cfg_snapshots", "id"),
    ("assertions", "aid"),
    ("cae_packages", "pkg_id"),
    ("impact_edges", "edge_id"),
    ("block_set", "id"),
    ("historical_ledger", "id"),
    ("recalc_ledger", "id"),
)

VALID_REP_CLASSES = frozenset({"REP_2D_TOPOLOGY", "REP_3D_GEOMETRY", "REP_CAE_MODEL"})
VALID_UEO_KINDS = frozenset({"FUNCTIONAL_POSITION", "PHYSICAL_INSTANCE"})
VALID_VALUE_ROLES = frozenset({"Required", "Design", "Calculated", "Tested", "NCR_DEGRADED"})
EXTERNAL_WRITABLE_ROLES = frozenset({"Required", "Design", "Tested"})
VALID_CARDINALITIES = frozenset({"1:1", "1:N", "N:1"})
VALID_ACTOR_TYPES = frozenset({"HUMAN_GOVERNED_AUTHORITY", "AI_OR_TOOL"})
VALID_PKG_STATUSES = frozenset({"RAW_TOOL_OUTPUT", "PROMOTED", "STALE_INPUT", "NCR_DEGRADED"})
PENDING_MARKERS = frozenset({"PENDING", "UNKNOWN", "TBD", "UNVERIFIED"})

PROTOTYPE_TO_AX08_GATE_MAP: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        "I_identity": MappingProxyType(
            {
                "ax08_gate": "g1_applicability (subject & rep anchor binding)",
                "layer_note": "对象/表示锚定校验（含 D-H3 防跨对象重放），对应 AX-03/EXT-02",
            }
        ),
        "M_semantic_match": MappingProxyType(
            {
                "ax08_gate": "g5_governance / g8_disposition_compat",
                "layer_note": "属性与量纲语义完整性校验",
            }
        ),
        "C_context_cfg": MappingProxyType(
            {
                "ax08_gate": "g1_applicability (configuration context)",
                "layer_note": "目标配置基线匹配校验",
            }
        ),
        "B_baseline_snapshot": MappingProxyType(
            {
                "ax08_gate": "g6_config_consistency",
                "layer_note": "CAE 输入快照哈希锁校验（EXT-04/EXT-05）",
            }
        ),
        "T_bitemporal": MappingProxyType(
            {
                "ax08_gate": "g1_applicability (bitemporal validity)",
                "layer_note": "双时态半开区间与记录边界校验（AX-06）",
            }
        ),
        "E_evidence_closure": MappingProxyType(
            {
                "ax08_gate": "g2_evidence",
                "layer_note": "求解收敛/版本/网格/边界证据闭包校验（支持强 Kleene T/F/U）",
            }
        ),
        "A_human_authority": MappingProxyType(
            {
                "ax08_gate": "g3_authority",
                "layer_note": "注册人类治理权威签核校验（AX-12 / EXT-05，支持待签核 U 态）",
            }
        ),
        "P_policy_margin": MappingProxyType(
            {
                "ax08_gate": "g4_assurance / g7_no_blocking_conflict",
                "layer_note": "工程安全裕量与无阻断冲突校核（支持 D-L4 NCR 降级与 U 态）",
            }
        ),
    }
)


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and len(val.strip()) > 0


def _is_pending_marker(val: Any) -> bool:
    if val is None:
        return True
    if isinstance(val, str) and val.strip().upper() in PENDING_MARKERS:
        return True
    return False


def _freeze_value(obj: Any) -> Any:
    if isinstance(obj, Mapping):
        return MappingProxyType({k: _freeze_value(v) for k, v in obj.items()})
    if isinstance(obj, (list, tuple)):
        return tuple(_freeze_value(v) for v in obj)
    if isinstance(obj, (set, frozenset)):
        return frozenset(_freeze_value(v) for v in obj)
    return copy.deepcopy(obj)


def _thaw_value(obj: Any) -> Any:
    if isinstance(obj, Mapping):
        return {k: _thaw_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_thaw_value(v) for v in obj]
    if isinstance(obj, (set, frozenset)):
        return [_thaw_value(v) for v in obj]
    return copy.deepcopy(obj)


def _normalize_str_tuple(val: Any, field_name: str) -> Tuple[str, ...]:
    if isinstance(val, (str, bytes, bytearray)) or not isinstance(val, (list, tuple, set, frozenset)):
        raise ValueError(f"{field_name} must be a sequence of strings, got {type(val).__name__}")
    return tuple(val)


def canonical_json(payload: Any) -> str:
    return json.dumps(_thaw_value(payload), sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def stable_hash(payload: Any) -> str:
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def strong_kleene_and(values: Sequence[str]) -> str:
    """8-way Strong Kleene conjunction over {T, F, U}."""
    for v in values:
        if v not in ("T", "F", "U"):
            raise ValueError(f"Invalid Kleene truth value: {v}")
    if any(v == "F" for v in values):
        return "F"
    if all(v == "T" for v in values):
        return "T"
    return "U"


@dataclass(frozen=True)
class Actor:
    actor_id: str
    actor_type: str  # HUMAN_GOVERNED_AUTHORITY | AI_OR_TOOL
    role: str


@dataclass(frozen=True)
class UEO:
    uid: str
    kind: str  # FUNCTIONAL_POSITION | PHYSICAL_INSTANCE
    obj_type: str
    role: str
    function: str


@dataclass(frozen=True)
class Representation:
    rep_id: str
    rep_class: str  # REP_2D_TOPOLOGY | REP_3D_GEOMETRY | REP_CAE_MODEL
    anchor_ueo: str
    cfg: str
    params: Mapping[str, Any]
    source_uri: str

    def __post_init__(self) -> None:
        if not isinstance(self.params, Mapping):
            raise ValueError("Representation params must be a mapping")
        object.__setattr__(self, "params", _freeze_value(dict(self.params)))


@dataclass(frozen=True)
class GranularityMapping:
    mid: str
    src_reps: Tuple[str, ...]
    dst_reps: Tuple[str, ...]
    cardinality: str  # 1:1 | 1:N | N:1
    ueo_scope: str
    invariant_params: Tuple[str, ...]
    cfg: str
    approved: bool
    authority_ref: str

    def __post_init__(self) -> None:
        object.__setattr__(self, "src_reps", _normalize_str_tuple(self.src_reps, "src_reps"))
        object.__setattr__(self, "dst_reps", _normalize_str_tuple(self.dst_reps, "dst_reps"))
        object.__setattr__(self, "invariant_params", _normalize_str_tuple(self.invariant_params, "invariant_params"))
        object.__setattr__(self, "approved", bool(self.approved))


@dataclass(frozen=True)
class OccupiesRelation:
    """D-M4：功能位置（FP）与物理实例（PhysicalInstance）的带时态占用关系。"""

    occ_id: str
    fp_ueo_id: str
    phys_ueo_id: str
    cfg: str
    t_from: int
    t_to: int
    authority_ref: str
    status: str = "ACTIVE"


@dataclass(frozen=True)
class QualifiedAssertion:
    aid: str
    ueo_id: str
    prop: str
    value: Any
    unit: str
    value_role: str  # Required | Design | Calculated | Tested | NCR_DEGRADED
    context: str
    cfg: str
    t_from: int
    t_to: int
    recorded_at: int
    provenance: Mapping[str, Any]
    authority_holder: str
    is_human_authority: bool
    status: str = "ACTIVE"  # ACTIVE | SUPERSEDED
    deleted: bool = False
    is_false: bool = False
    historically_queryable: bool = True
    supersedes: Optional[str] = None

    def __post_init__(self) -> None:
        if not isinstance(self.provenance, Mapping):
            raise ValueError("QualifiedAssertion provenance must be a mapping")
        object.__setattr__(self, "value", _freeze_value(self.value))
        object.__setattr__(self, "provenance", _freeze_value(dict(self.provenance)))
        object.__setattr__(self, "is_human_authority", bool(self.is_human_authority))
        object.__setattr__(self, "deleted", bool(self.deleted))
        object.__setattr__(self, "is_false", bool(self.is_false))
        object.__setattr__(self, "historically_queryable", bool(self.historically_queryable))

    def to_dict(self) -> Dict[str, Any]:
        return {
            "aid": self.aid,
            "ueo_id": self.ueo_id,
            "prop": self.prop,
            "value": _thaw_value(self.value),
            "unit": self.unit,
            "value_role": self.value_role,
            "context": self.context,
            "cfg": self.cfg,
            "t_from": self.t_from,
            "t_to": self.t_to,
            "recorded_at": self.recorded_at,
            "provenance": _thaw_value(self.provenance),
            "authority_holder": self.authority_holder,
            "is_human_authority": self.is_human_authority,
            "status": self.status,
            "deleted": self.deleted,
            "is_false": self.is_false,
            "historically_queryable": self.historically_queryable,
            "supersedes": self.supersedes,
        }


@dataclass(frozen=True)
class CAEPackageView:
    """R3-L1 消除：从 SQLite 反序列化返回的全新只读冻结 CAEPackage 视图。"""

    pkg_id: str
    rep_cae_id: str
    ueo_id: str
    prop: str
    calc_value: float
    unit: str
    target_cfg: str
    input_snapshot_hash: str
    solver_ver: Optional[str]
    mesh_fingerprint: Optional[str]
    bc_hash: Optional[str]
    converged: Optional[bool]
    margin_ok: Optional[bool]
    status: str


class CAEPackage:
    """
    CAE 分析包输入契约：
      - 外部构造一律强制以 RAW_TOOL_OUTPUT 起步；
      - status 只读，仅可由所绑定的控制面通过私有凭证迁移；
      - 支持 converged / margin_ok / solver_ver / mesh_fingerprint / bc_hash 为 None 或 PENDING，
        以驱动 D-L5 三值强 Kleene 的 UNKNOWN (U) 语义。
    """

    def __init__(
        self,
        pkg_id: str,
        rep_cae_id: str,
        ueo_id: str,
        prop: str,
        calc_value: float,
        unit: str,
        target_cfg: str,
        input_snapshot_hash: str,
        solver_ver: Optional[str],
        mesh_fingerprint: Optional[str],
        bc_hash: Optional[str],
        converged: Optional[bool],
        margin_ok: Optional[bool],
        status: str = "RAW_TOOL_OUTPUT",
    ) -> None:
        if status != "RAW_TOOL_OUTPUT":
            raise ValueError(
                f"D-M7/B-07 violation: CAEPackage must initialize with status='RAW_TOOL_OUTPUT', got '{status}'"
            )
        self.pkg_id = pkg_id
        self.rep_cae_id = rep_cae_id
        self.ueo_id = ueo_id
        self.prop = prop
        self.calc_value = calc_value
        self.unit = unit
        self.target_cfg = target_cfg
        self.input_snapshot_hash = input_snapshot_hash
        self.solver_ver = solver_ver
        self.mesh_fingerprint = mesh_fingerprint
        self.bc_hash = bc_hash
        self.converged = converged
        self.margin_ok = margin_ok
        self._status = "RAW_TOOL_OUTPUT"
        self.__owner_token: Optional[object] = None

    @property
    def status(self) -> str:
        return self._status

    def _bind_control_plane(self, owner_token: object) -> None:
        if self.__owner_token is None:
            self.__owner_token = owner_token
        elif self.__owner_token is not owner_token:
            raise PermissionError("R2-M3/B-02 violation: CAEPackage is already bound to a different control plane")

    def _transition_status(self, new_status: str, token: object) -> None:
        if self.__owner_token is None or token is not self.__owner_token:
            raise PermissionError("D-M7/R2-M3 violation: external status mutation on CAEPackage is forbidden")
        if new_status not in VALID_PKG_STATUSES:
            raise ValueError(f"Invalid CAEPackage status: {new_status}")
        self._status = new_status


@dataclass(frozen=True)
class ImpactEdge:
    edge_id: str
    src: str
    dst: str
    rel_type: str
    typed: bool
    ruled: bool
    stopped: bool
    confirmed: bool = False  # D-L6：是否为经核验/必经约束边，用于计算 C_sigma
    reason: str = ""


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS actors (
    actor_id TEXT PRIMARY KEY,
    actor_type TEXT NOT NULL,
    role TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ueos (
    uid TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    obj_type TEXT NOT NULL,
    role TEXT NOT NULL,
    function TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS representations (
    rep_id TEXT PRIMARY KEY,
    rep_class TEXT NOT NULL,
    anchor_ueo TEXT NOT NULL,
    cfg TEXT NOT NULL,
    params_json TEXT NOT NULL,
    source_uri TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS gran_maps (
    mid TEXT PRIMARY KEY,
    src_reps_json TEXT NOT NULL,
    dst_reps_json TEXT NOT NULL,
    cardinality TEXT NOT NULL,
    ueo_scope TEXT NOT NULL,
    invariant_params_json TEXT NOT NULL,
    cfg TEXT NOT NULL,
    approved INTEGER NOT NULL,
    authority_ref TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS occupies (
    occ_id TEXT PRIMARY KEY,
    fp_ueo_id TEXT NOT NULL,
    phys_ueo_id TEXT NOT NULL,
    cfg TEXT NOT NULL,
    t_from INTEGER NOT NULL,
    t_to INTEGER NOT NULL,
    authority_ref TEXT NOT NULL,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cfg_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cfg TEXT NOT NULL,
    version INTEGER NOT NULL,
    snapshot_hash TEXT NOT NULL,
    status TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS assertions (
    aid TEXT PRIMARY KEY,
    ueo_id TEXT NOT NULL,
    prop TEXT NOT NULL,
    value_json TEXT NOT NULL,
    unit TEXT NOT NULL,
    value_role TEXT NOT NULL,
    context TEXT NOT NULL,
    cfg TEXT NOT NULL,
    t_from INTEGER NOT NULL,
    t_to INTEGER NOT NULL,
    recorded_at INTEGER NOT NULL,
    provenance_json TEXT NOT NULL,
    authority_holder TEXT NOT NULL,
    is_human_authority INTEGER NOT NULL,
    status TEXT NOT NULL,
    deleted INTEGER NOT NULL,
    is_false INTEGER NOT NULL,
    historically_queryable INTEGER NOT NULL,
    supersedes TEXT
);

CREATE TABLE IF NOT EXISTS cae_packages (
    pkg_id TEXT PRIMARY KEY,
    rep_cae_id TEXT NOT NULL,
    ueo_id TEXT NOT NULL,
    prop TEXT NOT NULL,
    calc_value REAL NOT NULL,
    unit TEXT NOT NULL,
    target_cfg TEXT NOT NULL,
    input_snapshot_hash TEXT NOT NULL,
    solver_ver TEXT,
    mesh_fingerprint TEXT,
    bc_hash TEXT,
    converged INTEGER,
    margin_ok INTEGER,
    status TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS impact_edges (
    edge_id TEXT PRIMARY KEY,
    src TEXT NOT NULL,
    dst TEXT NOT NULL,
    rel_type TEXT NOT NULL,
    typed INTEGER NOT NULL,
    ruled INTEGER NOT NULL,
    stopped INTEGER NOT NULL,
    confirmed INTEGER NOT NULL,
    reason TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS block_set (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    reason TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS historical_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recalc_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    event TEXT NOT NULL,
    detail_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_ledger (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    timestamp_utc TEXT NOT NULL,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    payload_json TEXT NOT NULL,
    state_hash TEXT NOT NULL,
    prev_hash TEXT NOT NULL,
    entry_hash TEXT NOT NULL
);
"""


class UEOTSQLiteEngine:
    """
    Phase 1 SQLite 持久化双时态双账本 + 追加式审计哈希链引擎。
    所有只读查询均从 SQLite 反序列化返回全新不可变对象，彻底消除 R3-L1。
    """

    def __init__(
        self,
        db_path: Union[str, Path],
        fault_inject_skip_human_signoff: bool = False,
    ) -> None:
        self.db_path = str(db_path)
        self.fault_inject_skip_human_signoff = fault_inject_skip_human_signoff
        self.__status_token = object()
        self.__calc_capability = object()
        self.__ncr_capability = object()
        if self.db_path != ":memory:":
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._conn.executescript(SCHEMA_SQL)
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "UEOTSQLiteEngine":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        self.close()

    # ------------------------------------------------------------------
    # 审计哈希链与业务表状态交叉绑定（P1-H1: audit_ledger + state_hash）
    # ------------------------------------------------------------------
    def _compute_state_hash(self, cur: Optional[sqlite3.Cursor] = None) -> str:
        """计算全部受审计核心业务表与账本表的规范化 SHA-256 状态摘要。"""
        runner = cur if cur is not None else self._conn
        state_snapshot: Dict[str, List[Dict[str, Any]]] = {}
        for table_name, order_col in AUDITED_STATE_TABLES:
            rows = runner.execute(f"SELECT * FROM {table_name} ORDER BY {order_col} ASC").fetchall()
            state_snapshot[table_name] = [{col: r[col] for col in r.keys()} for r in rows]
        return stable_hash(state_snapshot)

    def compute_state_hash(self) -> str:
        """公开只读接口：现场重算当前数据库全部受审计业务表的规范化状态摘要。"""
        return self._compute_state_hash(None)

    def _append_audit_in_tx(
        self,
        cur: sqlite3.Cursor,
        action: str,
        entity_type: str,
        entity_id: str,
        payload: Dict[str, Any],
    ) -> str:
        row = cur.execute(
            "SELECT seq, entry_hash FROM audit_ledger ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        if row is None:
            prev_hash = GENESIS_HASH
            next_seq = 1
        else:
            prev_hash = str(row["entry_hash"])
            next_seq = int(row["seq"]) + 1

        ts = _utc_now_iso()
        payload_json = canonical_json(payload)
        state_hash = self._compute_state_hash(cur)
        entry_hash = stable_hash(
            {
                "seq": next_seq,
                "timestamp_utc": ts,
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "payload_json": payload_json,
                "state_hash": state_hash,
                "prev_hash": prev_hash,
            }
        )
        cur.execute(
            """
            INSERT INTO audit_ledger (
                seq, timestamp_utc, action, entity_type, entity_id, payload_json, state_hash, prev_hash, entry_hash
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (next_seq, ts, action, entity_type, entity_id, payload_json, state_hash, prev_hash, entry_hash),
        )
        return entry_hash

    def verify_audit_chain(
        self,
        expected_head_hash: Optional[str] = None,
        expected_min_seq: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        P1-H1 升级版审计核验：
          (a) 逐条重算 audit_ledger 哈希链并校验 seq 从 1 严格连续递增；
          (b) 现场重算全部核心业务表当前 state_hash 并与最新审计记录的 state_hash 交叉比对
              （可立即检出对 assertions/cfg_snapshots 等任意业务表的直接 UPDATE/DELETE/INSERT，
               以及仅删除 audit_ledger 尾部行的截断篡改）；
          (c) 支持外部检查点锚点 expected_head_hash / expected_min_seq，
              可检出“同步回滚业务表 + 截断审计链尾”的联合篡改。
        """
        rows = self._conn.execute(
            "SELECT seq, timestamp_utc, action, entity_type, entity_id, payload_json, state_hash, prev_hash, entry_hash "
            "FROM audit_ledger ORDER BY seq ASC"
        ).fetchall()
        expected_prev = GENESIS_HASH
        expected_seq = 1
        last_state_hash: Optional[str] = None

        for row in rows:
            seq = int(row["seq"])
            if seq != expected_seq:
                return {
                    "valid": False,
                    "checked_entries": expected_seq - 1,
                    "total_entries": len(rows),
                    "head_seq": len(rows),
                    "head_hash": expected_prev,
                    "first_broken_seq": seq,
                    "reason": f"NON_CONTIGUOUS_SEQ:expected_{expected_seq}_got_{seq}",
                }
            if str(row["prev_hash"]) != expected_prev:
                return {
                    "valid": False,
                    "checked_entries": seq - 1,
                    "total_entries": len(rows),
                    "head_seq": len(rows),
                    "head_hash": expected_prev,
                    "first_broken_seq": seq,
                    "reason": "PREV_HASH_MISMATCH",
                }
            row_state_hash = str(row["state_hash"])
            recomputed = stable_hash(
                {
                    "seq": seq,
                    "timestamp_utc": str(row["timestamp_utc"]),
                    "action": str(row["action"]),
                    "entity_type": str(row["entity_type"]),
                    "entity_id": str(row["entity_id"]),
                    "payload_json": str(row["payload_json"]),
                    "state_hash": row_state_hash,
                    "prev_hash": str(row["prev_hash"]),
                }
            )
            if recomputed != str(row["entry_hash"]):
                return {
                    "valid": False,
                    "checked_entries": seq - 1,
                    "total_entries": len(rows),
                    "head_seq": len(rows),
                    "head_hash": expected_prev,
                    "first_broken_seq": seq,
                    "reason": "ENTRY_HASH_TAMPERED",
                }
            expected_prev = recomputed
            last_state_hash = row_state_hash
            expected_seq += 1

        current_state_hash = self.compute_state_hash()
        if not rows:
            empty_state_hash = stable_hash({t: [] for t, _ in AUDITED_STATE_TABLES})
            if current_state_hash != empty_state_hash:
                return {
                    "valid": False,
                    "checked_entries": 0,
                    "total_entries": 0,
                    "head_seq": 0,
                    "head_hash": GENESIS_HASH,
                    "expected_state_hash": empty_state_hash,
                    "actual_state_hash": current_state_hash,
                    "first_broken_seq": 0,
                    "reason": "UNAUDITED_BUSINESS_STATE_OR_AUDIT_WIPED",
                }
        else:
            if current_state_hash != last_state_hash:
                return {
                    "valid": False,
                    "checked_entries": len(rows),
                    "total_entries": len(rows),
                    "head_seq": len(rows),
                    "head_hash": expected_prev,
                    "expected_state_hash": last_state_hash,
                    "actual_state_hash": current_state_hash,
                    "first_broken_seq": len(rows),
                    "reason": "BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED",
                }

        if expected_min_seq is not None and len(rows) < int(expected_min_seq):
            return {
                "valid": False,
                "checked_entries": len(rows),
                "total_entries": len(rows),
                "head_seq": len(rows),
                "head_hash": expected_prev,
                "state_hash": current_state_hash,
                "expected_min_seq": int(expected_min_seq),
                "first_broken_seq": len(rows),
                "reason": f"AUDIT_TAIL_TRUNCATED_BELOW_MIN_SEQ:expected_at_least_{int(expected_min_seq)}_got_{len(rows)}",
            }

        if expected_head_hash is not None and expected_prev != str(expected_head_hash):
            return {
                "valid": False,
                "checked_entries": len(rows),
                "total_entries": len(rows),
                "head_seq": len(rows),
                "head_hash": expected_prev,
                "state_hash": current_state_hash,
                "expected_head_hash": str(expected_head_hash),
                "first_broken_seq": len(rows),
                "reason": "EXTERNAL_CHECKPOINT_HEAD_HASH_MISMATCH",
            }

        return {
            "valid": True,
            "checked_entries": len(rows),
            "total_entries": len(rows),
            "head_seq": len(rows),
            "head_hash": expected_prev,
            "state_hash": current_state_hash,
            "first_broken_seq": None,
            "reason": "OK",
        }

    def export_audit_checkpoint(self) -> Dict[str, Any]:
        """导出外部审计检查点锚点，用于后续检出“同步回滚业务表 + 截断审计链尾”的联合篡改。"""
        status = self.verify_audit_chain()
        if not status["valid"]:
            raise ValueError(f"Cannot export audit checkpoint from invalid chain: {status['reason']}")
        return {
            "checkpoint_version": "UEOT_PHASE1_R2_AUDIT_CHECKPOINT_V1",
            "exported_at_utc": _utc_now_iso(),
            "head_seq": status["head_seq"],
            "head_hash": status["head_hash"],
            "state_hash": status["state_hash"],
            "audited_tables": [t for t, _ in AUDITED_STATE_TABLES],
        }

    def get_audit_entries(self, limit: Optional[int] = None) -> List[Dict[str, Any]]:
        sql = (
            "SELECT seq, timestamp_utc, action, entity_type, entity_id, payload_json, state_hash, prev_hash, entry_hash "
            "FROM audit_ledger ORDER BY seq ASC"
        )
        if limit is not None:
            sql += " LIMIT ?"
            rows = self._conn.execute(sql, (int(limit),)).fetchall()
        else:
            rows = self._conn.execute(sql).fetchall()
        return [
            {
                "seq": int(r["seq"]),
                "timestamp_utc": str(r["timestamp_utc"]),
                "action": str(r["action"]),
                "entity_type": str(r["entity_type"]),
                "entity_id": str(r["entity_id"]),
                "payload": json.loads(r["payload_json"]),
                "state_hash": str(r["state_hash"]),
                "prev_hash": str(r["prev_hash"]),
                "entry_hash": str(r["entry_hash"]),
            }
            for r in rows
        ]

    # ------------------------------------------------------------------
    # R3-L1 消除：全只读查询均从 SQLite 反序列化返回全新冻结实例
    # ------------------------------------------------------------------
    def _row_to_actor(self, r: sqlite3.Row) -> Actor:
        return Actor(actor_id=str(r["actor_id"]), actor_type=str(r["actor_type"]), role=str(r["role"]))

    def _row_to_ueo(self, r: sqlite3.Row) -> UEO:
        return UEO(
            uid=str(r["uid"]),
            kind=str(r["kind"]),
            obj_type=str(r["obj_type"]),
            role=str(r["role"]),
            function=str(r["function"]),
        )

    def _row_to_rep(self, r: sqlite3.Row) -> Representation:
        return Representation(
            rep_id=str(r["rep_id"]),
            rep_class=str(r["rep_class"]),
            anchor_ueo=str(r["anchor_ueo"]),
            cfg=str(r["cfg"]),
            params=json.loads(r["params_json"]),
            source_uri=str(r["source_uri"]),
        )

    def _row_to_gran_map(self, r: sqlite3.Row) -> GranularityMapping:
        return GranularityMapping(
            mid=str(r["mid"]),
            src_reps=tuple(json.loads(r["src_reps_json"])),
            dst_reps=tuple(json.loads(r["dst_reps_json"])),
            cardinality=str(r["cardinality"]),
            ueo_scope=str(r["ueo_scope"]),
            invariant_params=tuple(json.loads(r["invariant_params_json"])),
            cfg=str(r["cfg"]),
            approved=bool(r["approved"]),
            authority_ref=str(r["authority_ref"]),
        )

    def _row_to_occupies(self, r: sqlite3.Row) -> OccupiesRelation:
        return OccupiesRelation(
            occ_id=str(r["occ_id"]),
            fp_ueo_id=str(r["fp_ueo_id"]),
            phys_ueo_id=str(r["phys_ueo_id"]),
            cfg=str(r["cfg"]),
            t_from=int(r["t_from"]),
            t_to=int(r["t_to"]),
            authority_ref=str(r["authority_ref"]),
            status=str(r["status"]),
        )

    def _row_to_assertion(self, r: sqlite3.Row) -> QualifiedAssertion:
        return QualifiedAssertion(
            aid=str(r["aid"]),
            ueo_id=str(r["ueo_id"]),
            prop=str(r["prop"]),
            value=json.loads(r["value_json"]),
            unit=str(r["unit"]),
            value_role=str(r["value_role"]),
            context=str(r["context"]),
            cfg=str(r["cfg"]),
            t_from=int(r["t_from"]),
            t_to=int(r["t_to"]),
            recorded_at=int(r["recorded_at"]),
            provenance=json.loads(r["provenance_json"]),
            authority_holder=str(r["authority_holder"]),
            is_human_authority=bool(r["is_human_authority"]),
            status=str(r["status"]),
            deleted=bool(r["deleted"]),
            is_false=bool(r["is_false"]),
            historically_queryable=bool(r["historically_queryable"]),
            supersedes=r["supersedes"],
        )

    def _row_to_cae_pkg_view(self, r: sqlite3.Row) -> CAEPackageView:
        return CAEPackageView(
            pkg_id=str(r["pkg_id"]),
            rep_cae_id=str(r["rep_cae_id"]),
            ueo_id=str(r["ueo_id"]),
            prop=str(r["prop"]),
            calc_value=float(r["calc_value"]),
            unit=str(r["unit"]),
            target_cfg=str(r["target_cfg"]),
            input_snapshot_hash=str(r["input_snapshot_hash"]),
            solver_ver=r["solver_ver"],
            mesh_fingerprint=r["mesh_fingerprint"],
            bc_hash=r["bc_hash"],
            converged=None if r["converged"] is None else bool(r["converged"]),
            margin_ok=None if r["margin_ok"] is None else bool(r["margin_ok"]),
            status=str(r["status"]),
        )

    def _row_to_impact_edge(self, r: sqlite3.Row) -> ImpactEdge:
        return ImpactEdge(
            edge_id=str(r["edge_id"]),
            src=str(r["src"]),
            dst=str(r["dst"]),
            rel_type=str(r["rel_type"]),
            typed=bool(r["typed"]),
            ruled=bool(r["ruled"]),
            stopped=bool(r["stopped"]),
            confirmed=bool(r["confirmed"]),
            reason=str(r["reason"]),
        )

    @property
    def actors(self) -> Mapping[str, Actor]:
        rows = self._conn.execute("SELECT * FROM actors").fetchall()
        return MappingProxyType({str(r["actor_id"]): self._row_to_actor(r) for r in rows})

    @property
    def ueos(self) -> Mapping[str, UEO]:
        rows = self._conn.execute("SELECT * FROM ueos").fetchall()
        return MappingProxyType({str(r["uid"]): self._row_to_ueo(r) for r in rows})

    @property
    def reps(self) -> Mapping[str, Representation]:
        rows = self._conn.execute("SELECT * FROM representations").fetchall()
        return MappingProxyType({str(r["rep_id"]): self._row_to_rep(r) for r in rows})

    @property
    def gran_maps(self) -> Mapping[str, GranularityMapping]:
        rows = self._conn.execute("SELECT * FROM gran_maps").fetchall()
        return MappingProxyType({str(r["mid"]): self._row_to_gran_map(r) for r in rows})

    @property
    def occupies(self) -> Mapping[str, OccupiesRelation]:
        rows = self._conn.execute("SELECT * FROM occupies").fetchall()
        return MappingProxyType({str(r["occ_id"]): self._row_to_occupies(r) for r in rows})

    @property
    def assertions(self) -> Mapping[str, QualifiedAssertion]:
        rows = self._conn.execute("SELECT * FROM assertions").fetchall()
        return MappingProxyType({str(r["aid"]): self._row_to_assertion(r) for r in rows})

    @property
    def cae_packages(self) -> Mapping[str, CAEPackageView]:
        rows = self._conn.execute("SELECT * FROM cae_packages").fetchall()
        return MappingProxyType({str(r["pkg_id"]): self._row_to_cae_pkg_view(r) for r in rows})

    @property
    def impact_edges(self) -> Tuple[ImpactEdge, ...]:
        rows = self._conn.execute("SELECT * FROM impact_edges ORDER BY edge_id ASC").fetchall()
        return tuple(self._row_to_impact_edge(r) for r in rows)

    @property
    def cfg_snapshots(self) -> Mapping[str, str]:
        rows = self._conn.execute(
            "SELECT cfg, snapshot_hash FROM cfg_snapshots WHERE status = 'ACTIVE'"
        ).fetchall()
        return MappingProxyType({str(r["cfg"]): str(r["snapshot_hash"]) for r in rows})

    @property
    def block_set(self) -> Tuple[Dict[str, Any], ...]:
        rows = self._conn.execute("SELECT id, reason, detail_json, created_at FROM block_set ORDER BY id ASC").fetchall()
        out: List[Dict[str, Any]] = []
        for r in rows:
            item = json.loads(r["detail_json"])
            item["id"] = int(r["id"])
            item["reason"] = str(r["reason"])
            item["created_at"] = str(r["created_at"])
            out.append(item)
        return tuple(out)

    @property
    def historical_ledger(self) -> Tuple[Dict[str, Any], ...]:
        rows = self._conn.execute(
            "SELECT id, event, detail_json, created_at FROM historical_ledger ORDER BY id ASC"
        ).fetchall()
        return tuple(
            {"id": int(r["id"]), "event": str(r["event"]), "created_at": str(r["created_at"]), **json.loads(r["detail_json"])}
            for r in rows
        )

    @property
    def recalc_ledger(self) -> Tuple[Dict[str, Any], ...]:
        rows = self._conn.execute(
            "SELECT id, event, detail_json, created_at FROM recalc_ledger ORDER BY id ASC"
        ).fetchall()
        return tuple(
            {"id": int(r["id"]), "event": str(r["event"]), "created_at": str(r["created_at"]), **json.loads(r["detail_json"])}
            for r in rows
        )

    def get_actor(self, actor_id: str) -> Optional[Actor]:
        r = self._conn.execute("SELECT * FROM actors WHERE actor_id = ?", (actor_id,)).fetchone()
        return None if r is None else self._row_to_actor(r)

    def get_ueo(self, uid: str) -> Optional[UEO]:
        r = self._conn.execute("SELECT * FROM ueos WHERE uid = ?", (uid,)).fetchone()
        return None if r is None else self._row_to_ueo(r)

    def get_rep(self, rep_id: str) -> Optional[Representation]:
        r = self._conn.execute("SELECT * FROM representations WHERE rep_id = ?", (rep_id,)).fetchone()
        return None if r is None else self._row_to_rep(r)

    def get_assertion(self, aid: str) -> Optional[QualifiedAssertion]:
        r = self._conn.execute("SELECT * FROM assertions WHERE aid = ?", (aid,)).fetchone()
        return None if r is None else self._row_to_assertion(r)

    def get_cae_package(self, pkg_id: str) -> Optional[CAEPackageView]:
        r = self._conn.execute("SELECT * FROM cae_packages WHERE pkg_id = ?", (pkg_id,)).fetchone()
        return None if r is None else self._row_to_cae_pkg_view(r)

    # ------------------------------------------------------------------
    # 注册接口（全部持久化 + 审计哈希链 + 防覆盖）
    # ------------------------------------------------------------------
    def _is_verified_human_authority(self, actor_id: Optional[str], claimed_is_human: Optional[bool]) -> bool:
        if claimed_is_human is not True or not _non_empty_str(actor_id):
            return False
        actor = self.get_actor(str(actor_id))
        if actor is None:
            return False
        return actor.actor_type == "HUMAN_GOVERNED_AUTHORITY"

    def register_actor(self, actor: Actor) -> None:
        if not isinstance(actor, Actor):
            raise TypeError("actor must be an Actor instance")
        if not _non_empty_str(actor.actor_id):
            raise ValueError("Actor ID must be a non-empty string")
        if actor.actor_type not in VALID_ACTOR_TYPES:
            raise ValueError(f"Invalid actor_type: {actor.actor_type}")
        if self.get_actor(actor.actor_id) is not None:
            raise ValueError(
                f"R2-M4/B-07 violation: actor_id '{actor.actor_id}' is already registered and cannot be overwritten"
            )
        cur = self._conn.cursor()
        cur.execute(
            "INSERT INTO actors (actor_id, actor_type, role) VALUES (?, ?, ?)",
            (actor.actor_id, actor.actor_type, actor.role),
        )
        self._append_audit_in_tx(
            cur,
            "REGISTER_ACTOR",
            "Actor",
            actor.actor_id,
            {"actor_id": actor.actor_id, "actor_type": actor.actor_type, "role": actor.role},
        )
        self._conn.commit()

    def register_ueo(self, ueo: UEO) -> None:
        if not isinstance(ueo, UEO):
            raise TypeError("ueo must be a UEO instance")
        if not _non_empty_str(ueo.uid):
            raise ValueError("UEO uid must be a non-empty string")
        if ueo.kind not in VALID_UEO_KINDS:
            raise ValueError(f"Invalid UEO kind: {ueo.kind}")
        if self.get_ueo(ueo.uid) is not None:
            raise ValueError(f"UEO uid '{ueo.uid}' is already registered and cannot be overwritten")
        cur = self._conn.cursor()
        cur.execute(
            "INSERT INTO ueos (uid, kind, obj_type, role, function) VALUES (?, ?, ?, ?, ?)",
            (ueo.uid, ueo.kind, ueo.obj_type, ueo.role, ueo.function),
        )
        self._append_audit_in_tx(
            cur,
            "REGISTER_UEO",
            "UEO",
            ueo.uid,
            {"uid": ueo.uid, "kind": ueo.kind, "obj_type": ueo.obj_type, "role": ueo.role, "function": ueo.function},
        )
        self._conn.commit()

    def register_rep(self, rep: Representation) -> None:
        if not isinstance(rep, Representation):
            raise TypeError("rep must be a Representation instance")
        if not _non_empty_str(rep.rep_id):
            raise ValueError("Representation rep_id must be a non-empty string")
        if self.get_rep(rep.rep_id) is not None:
            raise ValueError(f"Representation rep_id '{rep.rep_id}' is already registered and cannot be overwritten")
        if rep.rep_class not in VALID_REP_CLASSES:
            raise ValueError(f"Invalid representation class: {rep.rep_class}")
        if not _non_empty_str(rep.cfg):
            raise ValueError("Representation cfg must be a non-empty string")
        if self.get_ueo(rep.anchor_ueo) is None or rep.anchor_ueo == rep.rep_id:
            raise ValueError(f"Representation {rep.rep_id} must anchor to a distinct registered UEO")
        params_json = canonical_json(rep.params)
        cur = self._conn.cursor()
        cur.execute(
            "INSERT INTO representations (rep_id, rep_class, anchor_ueo, cfg, params_json, source_uri) VALUES (?, ?, ?, ?, ?, ?)",
            (rep.rep_id, rep.rep_class, rep.anchor_ueo, rep.cfg, params_json, rep.source_uri),
        )
        self._append_audit_in_tx(
            cur,
            "REGISTER_REP",
            "Representation",
            rep.rep_id,
            {
                "rep_id": rep.rep_id,
                "rep_class": rep.rep_class,
                "anchor_ueo": rep.anchor_ueo,
                "cfg": rep.cfg,
                "params": _thaw_value(rep.params),
                "source_uri": rep.source_uri,
            },
        )
        self._conn.commit()

    def _validate_gran_map(self, gm: GranularityMapping) -> Tuple[bool, str]:
        if not isinstance(gm, GranularityMapping):
            return False, "INVALID_GRAN_MAP_OBJECT"
        if not _non_empty_str(gm.mid):
            return False, "INVALID_GRAN_MAP_ID"
        if not _non_empty_str(gm.ueo_scope) or self.get_ueo(gm.ueo_scope) is None:
            return False, f"UNKNOWN_UEO_SCOPE:{gm.ueo_scope}"
        if not _non_empty_str(gm.cfg):
            return False, "INVALID_GRAN_MAP_CFG"
        if gm.cardinality not in VALID_CARDINALITIES:
            return False, f"INVALID_CARDINALITY:{gm.cardinality}"
        if not gm.src_reps or not gm.dst_reps:
            return False, "EMPTY_SRC_OR_DST_REPS"
        if len(set(gm.src_reps)) != len(gm.src_reps) or len(set(gm.dst_reps)) != len(gm.dst_reps):
            return False, "DUPLICATE_REP_IDS_IN_GRAN_MAP"
        if set(gm.src_reps).intersection(set(gm.dst_reps)):
            return False, "OVERLAPPING_SRC_AND_DST_REPS"

        n_src, n_dst = len(gm.src_reps), len(gm.dst_reps)
        if gm.cardinality == "1:1" and not (n_src == 1 and n_dst == 1):
            return False, f"CARDINALITY_MISMATCH:expected_1:1_got_{n_src}:{n_dst}"
        if gm.cardinality == "1:N" and not (n_src == 1 and n_dst >= 2):
            return False, f"CARDINALITY_MISMATCH:expected_1:N(N>=2)_got_{n_src}:{n_dst}"
        if gm.cardinality == "N:1" and not (n_src >= 2 and n_dst == 1):
            return False, f"CARDINALITY_MISMATCH:expected_N:1(N>=2)_got_{n_src}:{n_dst}"

        src_classes: Set[str] = set()
        dst_classes: Set[str] = set()
        for rid in gm.src_reps:
            rep = self.get_rep(rid)
            if rep is None:
                return False, f"UNKNOWN_SRC_REP:{rid}"
            if rep.anchor_ueo != gm.ueo_scope or rep.cfg != gm.cfg:
                return False, f"SRC_REP_SCOPE_MISMATCH:{rid}"
            src_classes.add(rep.rep_class)
        for rid in gm.dst_reps:
            rep = self.get_rep(rid)
            if rep is None:
                return False, f"UNKNOWN_DST_REP:{rid}"
            if rep.anchor_ueo != gm.ueo_scope or rep.cfg != gm.cfg:
                return False, f"DST_REP_SCOPE_MISMATCH:{rid}"
            dst_classes.add(rep.rep_class)

        if len(src_classes) != 1 or len(dst_classes) != 1 or src_classes == dst_classes:
            return False, "GRAN_MAP_MUST_BRIDGE_TWO_DISTINCT_REP_CLASSES"
        if not gm.invariant_params or any(not _non_empty_str(p) for p in gm.invariant_params):
            return False, "INVALID_OR_EMPTY_INVARIANT_PARAMS"
        if gm.approved and not self._is_verified_human_authority(gm.authority_ref, True):
            return False, f"UNVERIFIED_GRAN_MAP_AUTHORITY:{gm.authority_ref}"
        return True, "OK"

    def register_gran_map(self, gm: GranularityMapping) -> None:
        ok, reason = self._validate_gran_map(gm)
        if not ok:
            raise ValueError(f"D-H2/D-L3 GranMap validation failed ({getattr(gm, 'mid', '<unknown>')}): {reason}")
        exists = self._conn.execute("SELECT 1 FROM gran_maps WHERE mid = ?", (gm.mid,)).fetchone()
        if exists is not None:
            raise ValueError(f"R2-H1/R2-H2 violation: GranMap mid '{gm.mid}' already exists and cannot be overwritten")
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO gran_maps (mid, src_reps_json, dst_reps_json, cardinality, ueo_scope, invariant_params_json, cfg, approved, authority_ref)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                gm.mid,
                canonical_json(list(gm.src_reps)),
                canonical_json(list(gm.dst_reps)),
                gm.cardinality,
                gm.ueo_scope,
                canonical_json(list(gm.invariant_params)),
                gm.cfg,
                1 if gm.approved else 0,
                gm.authority_ref,
            ),
        )
        self._append_audit_in_tx(
            cur,
            "REGISTER_GRAN_MAP",
            "GranularityMapping",
            gm.mid,
            {
                "mid": gm.mid,
                "src_reps": list(gm.src_reps),
                "dst_reps": list(gm.dst_reps),
                "cardinality": gm.cardinality,
                "ueo_scope": gm.ueo_scope,
                "invariant_params": list(gm.invariant_params),
                "cfg": gm.cfg,
                "approved": bool(gm.approved),
                "authority_ref": gm.authority_ref,
            },
        )
        self._conn.commit()

    # ------------------------------------------------------------------
    # D-M4：occupies(fp_ueo_id, phys_ueo_id, cfg, [t_from, t_to))
    # ------------------------------------------------------------------
    def register_occupies(
        self,
        occ_id: str,
        fp_ueo_id: str,
        phys_ueo_id: str,
        cfg: str,
        t_from: int,
        t_to: int,
        authority_ref: str,
    ) -> OccupiesRelation:
        if not _non_empty_str(occ_id) or not _non_empty_str(cfg):
            raise ValueError("occ_id and cfg must be non-empty strings")
        if t_from >= t_to:
            raise ValueError("D-M4/AX-06 violation: occupies t_from must be strictly less than t_to")
        if self._conn.execute("SELECT 1 FROM occupies WHERE occ_id = ?", (occ_id,)).fetchone() is not None:
            raise ValueError(f"D-M4 violation: occ_id '{occ_id}' already exists and cannot be overwritten")
        fp = self.get_ueo(fp_ueo_id)
        phys = self.get_ueo(phys_ueo_id)
        if fp is None or fp.kind != "FUNCTIONAL_POSITION":
            raise ValueError(f"D-M4 violation: '{fp_ueo_id}' must be a registered FUNCTIONAL_POSITION")
        if phys is None or phys.kind != "PHYSICAL_INSTANCE":
            raise ValueError(f"D-M4 violation: '{phys_ueo_id}' must be a registered PHYSICAL_INSTANCE")
        if not self._is_verified_human_authority(authority_ref, True):
            raise PermissionError(f"D-M4/AX-12 violation: occupies authority '{authority_ref}' is not verified human authority")

        # 防止同一功能位置或物理实例在同一 cfg 有效时间区间内多重并发占用
        overlaps = self._conn.execute(
            """
            SELECT occ_id FROM occupies
            WHERE cfg = ? AND status = 'ACTIVE'
              AND (fp_ueo_id = ? OR phys_ueo_id = ?)
              AND (? < t_to AND t_from < ?)
            """,
            (cfg, fp_ueo_id, phys_ueo_id, t_from, t_to),
        ).fetchall()
        if overlaps:
            cur = self._conn.cursor()
            conflict = {
                "occ_id": occ_id,
                "fp_ueo_id": fp_ueo_id,
                "phys_ueo_id": phys_ueo_id,
                "cfg": cfg,
                "interval": [t_from, t_to],
                "conflicting_occ_ids": [str(r["occ_id"]) for r in overlaps],
            }
            cur.execute(
                "INSERT INTO block_set (reason, detail_json, created_at) VALUES (?, ?, ?)",
                ("OVERLAPPING_OCCUPIES_RELATION", canonical_json(conflict), _utc_now_iso()),
            )
            self._append_audit_in_tx(cur, "RECORD_BLOCK_SET", "OccupiesRelation", occ_id, conflict)
            self._conn.commit()
            raise ValueError(f"D-M4 BLOCK_SET conflict: overlapping occupies relation with {conflict['conflicting_occ_ids']}")

        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO occupies (occ_id, fp_ueo_id, phys_ueo_id, cfg, t_from, t_to, authority_ref, status)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'ACTIVE')
            """,
            (occ_id, fp_ueo_id, phys_ueo_id, cfg, t_from, t_to, authority_ref),
        )
        self._append_audit_in_tx(
            cur,
            "REGISTER_OCCUPIES",
            "OccupiesRelation",
            occ_id,
            {
                "occ_id": occ_id,
                "fp_ueo_id": fp_ueo_id,
                "phys_ueo_id": phys_ueo_id,
                "cfg": cfg,
                "t_from": t_from,
                "t_to": t_to,
                "authority_ref": authority_ref,
            },
        )
        self._conn.commit()
        return OccupiesRelation(
            occ_id=occ_id,
            fp_ueo_id=fp_ueo_id,
            phys_ueo_id=phys_ueo_id,
            cfg=cfg,
            t_from=t_from,
            t_to=t_to,
            authority_ref=authority_ref,
            status="ACTIVE",
        )

    def get_occupies(
        self,
        fp_ueo_id: Optional[str] = None,
        phys_ueo_id: Optional[str] = None,
        cfg: Optional[str] = None,
        t_valid: Optional[int] = None,
    ) -> List[OccupiesRelation]:
        clauses = ["status = 'ACTIVE'"]
        params: List[Any] = []
        if fp_ueo_id is not None:
            clauses.append("fp_ueo_id = ?")
            params.append(fp_ueo_id)
        if phys_ueo_id is not None:
            clauses.append("phys_ueo_id = ?")
            params.append(phys_ueo_id)
        if cfg is not None:
            clauses.append("cfg = ?")
            params.append(cfg)
        if t_valid is not None:
            clauses.append("t_from <= ? AND ? < t_to")
            params.extend([t_valid, t_valid])
        sql = "SELECT * FROM occupies WHERE " + " AND ".join(clauses) + " ORDER BY occ_id ASC"
        rows = self._conn.execute(sql, tuple(params)).fetchall()
        return [self._row_to_occupies(r) for r in rows]

    def check_occupies_cross_layer_consistency(
        self,
        fp_ueo_id: str,
        cfg: str,
        key_params: Any,
        t_valid: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        D-M4 跨层表示一致性核查：
        检查功能位置 fp_ueo_id 的表示（如 2D P&ID）与其在 cfg / t_valid 下所承载的
        物理实例 phys_ueo_id 的表示（如 3D/CAE）之间的关键参数一致性。
        """
        if not _non_empty_str(fp_ueo_id) or not _non_empty_str(cfg):
            return {"status": "BLOCK_SET", "reason": "INVALID_FP_OR_CFG", "fp_ueo_id": fp_ueo_id, "cfg": cfg}
        if (
            key_params is None
            or isinstance(key_params, (str, bytes, bytearray))
            or not isinstance(key_params, (list, tuple, set, frozenset))
            or not list(key_params)
            or any(not _non_empty_str(p) for p in key_params)
        ):
            return {"status": "BLOCK_SET", "reason": "INVALID_KEY_PARAMS_TYPE", "fp_ueo_id": fp_ueo_id, "cfg": cfg}

        occ_list = self.get_occupies(fp_ueo_id=fp_ueo_id, cfg=cfg, t_valid=t_valid)
        if not occ_list:
            return {
                "status": "BLOCK_SET",
                "reason": "NO_ACTIVE_OCCUPIES_RELATION",
                "fp_ueo_id": fp_ueo_id,
                "cfg": cfg,
                "t_valid": t_valid,
            }

        normalized_params = [p.strip() for p in key_params]
        all_reps = list(self.reps.values())
        checked_occupies: List[Dict[str, Any]] = []
        all_conflicts: List[Dict[str, Any]] = []
        missing_rep_occupies: List[Dict[str, Any]] = []
        failed_occ_ids: List[str] = []
        all_fp_rep_ids: List[str] = []
        all_phys_rep_ids: List[str] = []

        # P1-M2: 当 t_valid=None 时遍历并核查全部有效 occupies 记录，而非仅 occ_list[0]
        for occ in occ_list:
            fp_reps = [r for r in all_reps if r.anchor_ueo == occ.fp_ueo_id and r.cfg == cfg]
            phys_reps = [r for r in all_reps if r.anchor_ueo == occ.phys_ueo_id and r.cfg == cfg]
            for r in fp_reps:
                if r.rep_id not in all_fp_rep_ids:
                    all_fp_rep_ids.append(r.rep_id)
            for r in phys_reps:
                if r.rep_id not in all_phys_rep_ids:
                    all_phys_rep_ids.append(r.rep_id)

            if not fp_reps or not phys_reps:
                failed_occ_ids.append(occ.occ_id)
                miss_detail = {
                    "occ_id": occ.occ_id,
                    "fp_ueo_id": occ.fp_ueo_id,
                    "phys_ueo_id": occ.phys_ueo_id,
                    "fp_rep_count": len(fp_reps),
                    "phys_rep_count": len(phys_reps),
                }
                missing_rep_occupies.append(miss_detail)
                checked_occupies.append(
                    {
                        "occ_id": occ.occ_id,
                        "phys_ueo_id": occ.phys_ueo_id,
                        "interval": [occ.t_from, occ.t_to],
                        "status": "BLOCK_SET",
                        "reason": "MISSING_CROSS_LAYER_REPRESENTATIONS",
                        "conflicts": [],
                    }
                )
                continue

            occ_conflicts: List[Dict[str, Any]] = []
            for param in normalized_params:
                fp_vals = {r.params[param] for r in fp_reps if param in r.params}
                phys_vals = {r.params[param] for r in phys_reps if param in r.params}
                if not fp_vals or not phys_vals or fp_vals != phys_vals:
                    conflict_item = {
                        "occ_id": occ.occ_id,
                        "phys_ueo_id": occ.phys_ueo_id,
                        "param": param,
                        "fp_values": sorted(list(fp_vals)),
                        "phys_values": sorted(list(phys_vals)),
                    }
                    occ_conflicts.append(conflict_item)
                    all_conflicts.append(conflict_item)

            if occ_conflicts:
                failed_occ_ids.append(occ.occ_id)
                checked_occupies.append(
                    {
                        "occ_id": occ.occ_id,
                        "phys_ueo_id": occ.phys_ueo_id,
                        "interval": [occ.t_from, occ.t_to],
                        "status": "BLOCK_SET",
                        "reason": "OCCUPIES_CROSS_LAYER_PARAM_MISMATCH",
                        "conflicts": occ_conflicts,
                    }
                )
            else:
                checked_occupies.append(
                    {
                        "occ_id": occ.occ_id,
                        "phys_ueo_id": occ.phys_ueo_id,
                        "interval": [occ.t_from, occ.t_to],
                        "status": "CONSISTENT",
                        "reason": "OCCUPIES_CROSS_LAYER_CONSISTENT",
                        "conflicts": [],
                    }
                )

        checked_occ_ids = [o.occ_id for o in occ_list]
        if all_conflicts or missing_rep_occupies:
            first_fail_occ = next(o for o in occ_list if o.occ_id == failed_occ_ids[0])
            reason = (
                "OCCUPIES_CROSS_LAYER_PARAM_MISMATCH"
                if all_conflicts
                else "MISSING_CROSS_LAYER_REPRESENTATIONS"
            )
            return {
                "status": "BLOCK_SET",
                "reason": reason,
                "occ_id": first_fail_occ.occ_id,
                "fp_ueo_id": fp_ueo_id,
                "phys_ueo_id": first_fail_occ.phys_ueo_id,
                "cfg": cfg,
                "t_valid": t_valid,
                "checked_occ_ids": checked_occ_ids,
                "failed_occ_ids": failed_occ_ids,
                "conflicts": all_conflicts,
                "missing_rep_occupies": missing_rep_occupies,
                "checked_occupies": checked_occupies,
            }

        return {
            "status": "CONSISTENT",
            "reason": "OCCUPIES_CROSS_LAYER_CONSISTENT",
            "occ_id": occ_list[0].occ_id,
            "fp_ueo_id": fp_ueo_id,
            "phys_ueo_id": occ_list[0].phys_ueo_id,
            "cfg": cfg,
            "t_valid": t_valid,
            "checked_occ_ids": checked_occ_ids,
            "checked_count": len(occ_list),
            "fp_rep_ids": all_fp_rep_ids,
            "phys_rep_ids": all_phys_rep_ids,
            "checked_params": normalized_params,
            "conflicts": [],
            "checked_occupies": checked_occupies,
        }

    # ------------------------------------------------------------------
    # CAEPackage / Snapshot / Assertion
    # ------------------------------------------------------------------
    def register_cae_package(self, pkg: CAEPackage) -> None:
        if not isinstance(pkg, CAEPackage):
            raise TypeError("pkg must be a CAEPackage instance")
        if pkg.status != "RAW_TOOL_OUTPUT":
            raise ValueError(f"D-M7/B-07 violation: cannot register CAEPackage in status '{pkg.status}'")
        if self.get_cae_package(pkg.pkg_id) is not None:
            raise ValueError(f"CAEPackage pkg_id '{pkg.pkg_id}' is already registered")
        pkg._bind_control_plane(self.__status_token)
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO cae_packages (
                pkg_id, rep_cae_id, ueo_id, prop, calc_value, unit, target_cfg,
                input_snapshot_hash, solver_ver, mesh_fingerprint, bc_hash, converged, margin_ok, status
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                pkg.pkg_id,
                pkg.rep_cae_id,
                pkg.ueo_id,
                pkg.prop,
                float(pkg.calc_value),
                pkg.unit,
                pkg.target_cfg,
                pkg.input_snapshot_hash,
                pkg.solver_ver,
                pkg.mesh_fingerprint,
                pkg.bc_hash,
                None if pkg.converged is None else (1 if pkg.converged else 0),
                None if pkg.margin_ok is None else (1 if pkg.margin_ok else 0),
                "RAW_TOOL_OUTPUT",
            ),
        )
        self._append_audit_in_tx(
            cur,
            "REGISTER_CAE_PACKAGE",
            "CAEPackage",
            pkg.pkg_id,
            {
                "pkg_id": pkg.pkg_id,
                "rep_cae_id": pkg.rep_cae_id,
                "ueo_id": pkg.ueo_id,
                "prop": pkg.prop,
                "target_cfg": pkg.target_cfg,
                "input_snapshot_hash": pkg.input_snapshot_hash,
                "status": "RAW_TOOL_OUTPUT",
            },
        )
        self._conn.commit()

    def freeze_cfg_snapshot(self, cfg: str, snapshot_payload: Mapping[str, Any]) -> str:
        if not _non_empty_str(cfg):
            raise ValueError("cfg must be a non-empty string")
        if not isinstance(snapshot_payload, Mapping):
            raise ValueError("snapshot_payload must be a mapping")
        payload_copy = copy.deepcopy(dict(snapshot_payload))
        h = stable_hash({"cfg": cfg, "payload": payload_copy})
        cur = self._conn.cursor()
        cur.execute("UPDATE cfg_snapshots SET status = 'SUPERSEDED' WHERE cfg = ? AND status = 'ACTIVE'", (cfg,))
        row = cur.execute("SELECT COUNT(*) AS cnt FROM cfg_snapshots WHERE cfg = ?", (cfg,)).fetchone()
        version = int(row["cnt"]) + 1
        cur.execute(
            """
            INSERT INTO cfg_snapshots (cfg, version, snapshot_hash, status, payload_json, created_at)
            VALUES (?, ?, ?, 'ACTIVE', ?, ?)
            """,
            (cfg, version, h, canonical_json(payload_copy), _utc_now_iso()),
        )
        self._append_audit_in_tx(
            cur,
            "FREEZE_CFG_SNAPSHOT",
            "CfgSnapshot",
            f"{cfg}@v{version}",
            {"cfg": cfg, "version": version, "snapshot_hash": h},
        )
        self._conn.commit()
        return h

    def get_cfg_snapshot_history(self, cfg: str) -> List[Dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT version, cfg, snapshot_hash, status, payload_json, created_at "
            "FROM cfg_snapshots WHERE cfg = ? ORDER BY version ASC",
            (cfg,),
        ).fetchall()
        return [
            {
                "version": int(r["version"]),
                "cfg": str(r["cfg"]),
                "snapshot_hash": str(r["snapshot_hash"]),
                "status": str(r["status"]),
                "payload": json.loads(r["payload_json"]),
                "created_at": str(r["created_at"]),
            }
            for r in rows
        ]

    def _validate_and_insert_assertion_in_tx(
        self,
        cur: sqlite3.Cursor,
        asn: QualifiedAssertion,
        ledger: str,
        *,
        _capability: Optional[object] = None,
        record_overlap_block_and_commit: bool = False,
    ) -> Dict[str, Any]:
        """在调用方事务内校验并写入断言与账本行（不主动 commit，除非独立写入触发重叠阻断）。"""
        if not isinstance(asn, QualifiedAssertion):
            raise TypeError("asn must be a QualifiedAssertion instance")
        if asn.value_role not in VALID_VALUE_ROLES:
            raise ValueError(f"Invalid value_role: {asn.value_role}")
        if asn.value_role == "Calculated" and _capability is not self.__calc_capability:
            raise PermissionError(
                "D-H4/R2-M2 violation: value_role='Calculated' can only be issued via promote_cae_output()"
            )
        if asn.value_role == "NCR_DEGRADED" and _capability is not self.__ncr_capability:
            raise PermissionError(
                "D-L4 violation: value_role='NCR_DEGRADED' can only be issued via promote_cae_output(allow_ncr_degrade=True)"
            )
        if not _non_empty_str(asn.aid):
            raise ValueError("Assertion aid must be a non-empty string")
        if cur.execute("SELECT 1 FROM assertions WHERE aid = ?", (asn.aid,)).fetchone() is not None:
            raise ValueError(f"Assertion aid '{asn.aid}' already exists and cannot be overwritten")
        if not _non_empty_str(asn.ueo_id) or cur.execute("SELECT 1 FROM ueos WHERE uid = ?", (asn.ueo_id,)).fetchone() is None:
            raise ValueError(f"Unknown UEO for assertion: {asn.ueo_id}")
        if not _non_empty_str(asn.prop) or not _non_empty_str(asn.unit) or not _non_empty_str(asn.cfg):
            raise ValueError("Assertion prop, unit, and cfg must be non-empty strings")
        if not (asn.t_from < asn.t_to):
            raise ValueError("AX-06 violation: t_from must be strictly less than t_to")
        if not self.fault_inject_skip_human_signoff:
            if not self._is_verified_human_authority(asn.authority_holder, asn.is_human_authority):
                raise PermissionError(
                    f"AX-12/D-M8 violation: authority_holder '{asn.authority_holder}' is not a verified human governed authority"
                )

        if asn.status == "ACTIVE" and asn.value_role != "NCR_DEGRADED":
            overlaps = cur.execute(
                """
                SELECT aid FROM assertions
                WHERE aid != ? AND status = 'ACTIVE' AND deleted = 0
                  AND ueo_id = ? AND prop = ? AND cfg = ? AND value_role = ?
                  AND (? < t_to AND t_from < ?)
                """,
                (asn.aid, asn.ueo_id, asn.prop, asn.cfg, asn.value_role, asn.t_from, asn.t_to),
            ).fetchall()
            if overlaps:
                conflict_record = {
                    "candidate_aid": asn.aid,
                    "ueo_id": asn.ueo_id,
                    "prop": asn.prop,
                    "cfg": asn.cfg,
                    "value_role": asn.value_role,
                    "candidate_interval": [asn.t_from, asn.t_to],
                    "conflicting_aids": [str(r["aid"]) for r in overlaps],
                }
                if record_overlap_block_and_commit:
                    cur.execute(
                        "INSERT INTO block_set (reason, detail_json, created_at) VALUES (?, ?, ?)",
                        ("OVERLAPPING_ACTIVE_ASSERTION", canonical_json(conflict_record), _utc_now_iso()),
                    )
                    self._append_audit_in_tx(cur, "RECORD_BLOCK_SET", "Assertion", asn.aid, conflict_record)
                    self._conn.commit()
                raise ValueError(
                    f"D-H5/C-05 BLOCK_SET conflict: overlapping ACTIVE assertion for "
                    f"({asn.ueo_id}, {asn.prop}, {asn.cfg}, {asn.value_role}) with {conflict_record['conflicting_aids']}"
                )

        cur.execute(
            """
            INSERT INTO assertions (
                aid, ueo_id, prop, value_json, unit, value_role, context, cfg,
                t_from, t_to, recorded_at, provenance_json, authority_holder,
                is_human_authority, status, deleted, is_false, historically_queryable, supersedes
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                asn.aid,
                asn.ueo_id,
                asn.prop,
                canonical_json(asn.value),
                asn.unit,
                asn.value_role,
                asn.context,
                asn.cfg,
                asn.t_from,
                asn.t_to,
                asn.recorded_at,
                canonical_json(asn.provenance),
                asn.authority_holder,
                1 if asn.is_human_authority else 0,
                asn.status,
                1 if asn.deleted else 0,
                1 if asn.is_false else 0,
                1 if asn.historically_queryable else 0,
                asn.supersedes,
            ),
        )
        ledger_entry = {
            "aid": asn.aid,
            "cfg": asn.cfg,
            "role": asn.value_role,
            "value": _thaw_value(asn.value),
        }
        table = "historical_ledger" if ledger == "historical" else "recalc_ledger"
        cur.execute(
            f"INSERT INTO {table} (event, detail_json, created_at) VALUES (?, ?, ?)",
            ("ASSERTION_RECORDED", canonical_json(ledger_entry), _utc_now_iso()),
        )
        return ledger_entry

    def _validate_and_commit_assertion(
        self,
        asn: QualifiedAssertion,
        ledger: str,
        *,
        _capability: Optional[object] = None,
    ) -> None:
        cur = self._conn.cursor()
        try:
            ledger_entry = self._validate_and_insert_assertion_in_tx(
                cur,
                asn,
                ledger=ledger,
                _capability=_capability,
                record_overlap_block_and_commit=True,
            )
            self._append_audit_in_tx(cur, "RECORD_ASSERTION", "Assertion", asn.aid, ledger_entry)
            self._conn.commit()
        except Exception:
            if self._conn.in_transaction:
                self._conn.rollback()
            raise

    def add_assertion(self, asn: QualifiedAssertion, ledger: str = "historical") -> None:
        self._validate_and_commit_assertion(asn, ledger=ledger, _capability=None)

    def _supersede_assertion_in_tx(
        self,
        cur: sqlite3.Cursor,
        old_aid: str,
        reason: str,
        ledger: str = "recalc",
    ) -> Dict[str, Any]:
        if cur.execute("SELECT 1 FROM assertions WHERE aid = ?", (old_aid,)).fetchone() is None:
            raise KeyError(f"Unknown assertion aid: {old_aid}")
        cur.execute(
            "UPDATE assertions SET status = 'SUPERSEDED', deleted = 0, is_false = 0, historically_queryable = 1 WHERE aid = ?",
            (old_aid,),
        )
        table = "historical_ledger" if ledger == "historical" else "recalc_ledger"
        detail = {"aid": old_aid, "reason": reason}
        cur.execute(
            f"INSERT INTO {table} (event, detail_json, created_at) VALUES (?, ?, ?)",
            ("ASSERTION_SUPERSEDED", canonical_json(detail), _utc_now_iso()),
        )
        return detail

    def supersede_assertion(self, old_aid: str, reason: str, ledger: str = "recalc") -> None:
        cur = self._conn.cursor()
        try:
            detail = self._supersede_assertion_in_tx(cur, old_aid, reason=reason, ledger=ledger)
            self._append_audit_in_tx(cur, "SUPERSEDE_ASSERTION", "Assertion", old_aid, detail)
            self._conn.commit()
        except Exception:
            if self._conn.in_transaction:
                self._conn.rollback()
            raise

    # ------------------------------------------------------------------
    # 2D / 3D / CAE 跨粒度一致性校验
    # ------------------------------------------------------------------
    def check_2d3d_cae_consistency(self, ueo_id: str, cfg: str, key_params: Any) -> Dict[str, Any]:
        if not _non_empty_str(ueo_id) or self.get_ueo(ueo_id) is None:
            return {
                "status": "BLOCK_SET",
                "reason": "INVALID_OR_UNKNOWN_UEO",
                "ueo_id": ueo_id,
                "cfg": cfg,
                "rep_counts": {},
                "uncovered_reps": [],
                "conflicts": [],
            }
        if not _non_empty_str(cfg):
            return {
                "status": "BLOCK_SET",
                "reason": "INVALID_CFG",
                "ueo_id": ueo_id,
                "cfg": cfg,
                "rep_counts": {},
                "uncovered_reps": [],
                "conflicts": [],
            }
        if (
            key_params is None
            or isinstance(key_params, (str, bytes, bytearray))
            or not isinstance(key_params, (list, tuple, set, frozenset))
            or any(not isinstance(p, str) for p in key_params)
        ):
            return {
                "status": "BLOCK_SET",
                "reason": "INVALID_KEY_PARAMS_TYPE",
                "ueo_id": ueo_id,
                "cfg": cfg,
                "rep_counts": {},
                "uncovered_reps": [],
                "conflicts": [],
            }

        scoped_reps = [r for r in self.reps.values() if r.anchor_ueo == ueo_id and r.cfg == cfg]
        if not scoped_reps:
            return {
                "status": "BLOCK_SET",
                "reason": "EMPTY_REPRESENTATION_SET",
                "ueo_id": ueo_id,
                "cfg": cfg,
                "rep_counts": {},
                "uncovered_reps": [],
                "conflicts": [],
            }

        by_class: Dict[str, List[Representation]] = {k: [] for k in VALID_REP_CLASSES}
        for r in scoped_reps:
            by_class[r.rep_class].append(r)
        counts = {cls: len(items) for cls, items in by_class.items() if items}

        active_maps: List[GranularityMapping] = []
        invalid_maps: List[Dict[str, str]] = []
        for gm in self.gran_maps.values():
            if gm.ueo_scope == ueo_id and gm.cfg == cfg and gm.approved:
                valid, v_reason = self._validate_gran_map(gm)
                if valid:
                    active_maps.append(gm)
                else:
                    invalid_maps.append({"mid": gm.mid, "reason": v_reason})

        if invalid_maps:
            return {
                "status": "BLOCK_SET",
                "reason": "INVALID_GRAN_MAP",
                "ueo_id": ueo_id,
                "cfg": cfg,
                "rep_counts": counts,
                "invalid_maps": invalid_maps,
                "uncovered_reps": [r.rep_id for r in scoped_reps],
                "conflicts": [],
            }

        covered_rep_ids: Set[str] = set()
        for gm in active_maps:
            covered_rep_ids.update(gm.src_reps)
            covered_rep_ids.update(gm.dst_reps)

        has_cross_class = len(counts) > 1
        multi_granularity = len(set(counts.values())) > 1
        uncovered = [r.rep_id for r in scoped_reps if r.rep_id not in covered_rep_ids] if has_cross_class else []

        effective_params: List[str] = []
        seen_params: Set[str] = set()
        for p in key_params:
            if _non_empty_str(p) and p.strip() not in seen_params:
                seen_params.add(p.strip())
                effective_params.append(p.strip())
        for gm in active_maps:
            for p in gm.invariant_params:
                if _non_empty_str(p) and p.strip() not in seen_params:
                    seen_params.add(p.strip())
                    effective_params.append(p.strip())

        if not effective_params:
            return {
                "status": "BLOCK_SET",
                "reason": "EMPTY_KEY_PARAMS",
                "ueo_id": ueo_id,
                "cfg": cfg,
                "rep_counts": counts,
                "uncovered_reps": uncovered,
                "conflicts": [],
            }

        conflicts: List[Dict[str, Any]] = []
        for param in effective_params:
            observed: Dict[str, Set[Any]] = {}
            for r in scoped_reps:
                if param in r.params:
                    observed.setdefault(r.rep_class, set()).add(r.params[param])
            all_vals = {v for vals in observed.values() for v in vals}
            if len(all_vals) > 1:
                conflicts.append(
                    {
                        "param": param,
                        "values_by_class": {k: sorted(list(v)) for k, v in observed.items()},
                    }
                )

        if conflicts or uncovered:
            return {
                "status": "BLOCK_SET",
                "reason": "CROSS_REP_MISMATCH" if conflicts else "UNCOVERED_GRANULARITY_DIFF",
                "ueo_id": ueo_id,
                "cfg": cfg,
                "rep_counts": counts,
                "effective_params": effective_params,
                "uncovered_reps": uncovered,
                "conflicts": conflicts,
            }

        reason = (
            "VALID_GRANULARITY_ABSTRACTION"
            if multi_granularity
            else ("VALID_EXPLICIT_1_TO_1_MAP" if has_cross_class else "SINGLE_REP_CLASS_CONSISTENT")
        )
        return {
            "status": "CONSISTENT",
            "reason": reason,
            "ueo_id": ueo_id,
            "cfg": cfg,
            "rep_counts": counts,
            "effective_params": effective_params,
            "approved_maps": [gm.mid for gm in active_maps],
            "conflicts": [],
        }

    # ------------------------------------------------------------------
    # 四步升格门控 + 8 路强 Kleene（T/F/U）+ D-L4 NCR 降级
    # ------------------------------------------------------------------
    def _eval_evidence_gate(self, pkg: Union[CAEPackage, CAEPackageView], pkg_state_ok: bool) -> str:
        """D-L5：区分明确失败 F（未收敛/空白串/非法包状态）与待定证据 U（None 或 PENDING）。"""
        if not pkg_state_ok:
            return "F"
        if pkg.converged is False:
            return "F"
        fields = (pkg.solver_ver, pkg.mesh_fingerprint, pkg.bc_hash)
        # 空白字符串（如 "   "）属于 D-M6 明确违例 -> F
        for f in fields:
            if isinstance(f, str) and len(f.strip()) == 0:
                return "F"
        if pkg.converged is None or any(_is_pending_marker(f) for f in fields):
            return "U"
        return "T"

    def _eval_authority_gate(self, signer_id: Optional[str], signer_is_human: Optional[bool]) -> str:
        """D-L5：待签核（signer_id is None 且 signer_is_human is None）-> U；AI/Bot 或未注册签核 -> F；合法人类 -> T。"""
        if self.fault_inject_skip_human_signoff:
            return "T"
        if signer_id is None and signer_is_human is None:
            return "U"
        return "T" if self._is_verified_human_authority(signer_id, signer_is_human) else "F"

    def _eval_margin_gate(self, margin_ok: Optional[bool], has_overlap: bool) -> str:
        if has_overlap:
            return "F"
        if margin_ok is None:
            return "U"
        return "T" if margin_ok else "F"

    def promote_cae_output(
        self,
        pkg: Union[CAEPackage, str],
        target_cfg: str,
        t_valid: int,
        signer_id: Optional[str],
        signer_is_human: Optional[bool],
        new_aid: str,
        t_from: int,
        t_to: int,
        recorded_at: int,
        supersedes_aid: Optional[str] = None,
        ledger: str = "recalc",
        allow_ncr_degrade: bool = False,
        ncr_aid: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        四步升格门控 + 8 路强 Kleene (T/F/U) + D-L4 NCR 降级路径。
        支持传入 CAEPackage 实例或已持久化在 SQLite 中的 pkg_id 字符串。
        """
        pkg_obj: Optional[CAEPackage] = pkg if isinstance(pkg, CAEPackage) else None
        pkg_id = pkg.pkg_id if isinstance(pkg, CAEPackage) else str(pkg)
        stored_pkg = self.get_cae_package(pkg_id)

        binding_ok = True
        if pkg_obj is not None:
            try:
                pkg_obj._bind_control_plane(self.__status_token)
            except PermissionError:
                binding_ok = False
            if stored_pkg is None and binding_ok:
                # 若尚未入库，按受控路径入库
                if pkg_obj.status == "RAW_TOOL_OUTPUT":
                    self.register_cae_package(pkg_obj)
                    stored_pkg = self.get_cae_package(pkg_id)
                else:
                    binding_ok = False

        if stored_pkg is None:
            return {
                "promoted": False,
                "decision": "REJECT",
                "kleene_verdict": "F",
                "failed_gates": ["E_evidence_closure"],
                "unknown_gates": [],
                "gates": {},
                "reason": f"UNKNOWN_OR_UNBOUND_CAE_PACKAGE:{pkg_id}",
                "pkg_status": pkg_obj.status if pkg_obj is not None else "UNKNOWN",
            }

        effective_pkg_status = stored_pkg.status
        if pkg_obj is not None and pkg_obj.status != stored_pkg.status:
            binding_ok = False

        current_snap = self.cfg_snapshots.get(target_cfg)
        rep_cae = self.get_rep(stored_pkg.rep_cae_id)
        identity_ok = (
            _non_empty_str(stored_pkg.ueo_id)
            and self.get_ueo(stored_pkg.ueo_id) is not None
            and rep_cae is not None
            and rep_cae.rep_class == "REP_CAE_MODEL"
            and rep_cae.anchor_ueo == stored_pkg.ueo_id
        )

        pkg_state_ok = binding_ok and (effective_pkg_status == "RAW_TOOL_OUTPUT")
        p1_snapshot_ok = (
            _non_empty_str(target_cfg)
            and (stored_pkg.target_cfg == target_cfg)
            and (current_snap is not None)
            and (stored_pkg.input_snapshot_hash == current_snap)
        )

        overlaps = self._conn.execute(
            """
            SELECT aid FROM assertions
            WHERE aid != ? AND (aid != ? OR ? IS NULL)
              AND status = 'ACTIVE' AND deleted = 0
              AND ueo_id = ? AND prop = ? AND cfg = ? AND value_role = 'Calculated'
              AND (? < t_to AND t_from < ?)
            """,
            (new_aid, supersedes_aid, supersedes_aid, stored_pkg.ueo_id, stored_pkg.prop, target_cfg, t_from, t_to),
        ).fetchall()
        has_overlap = len(overlaps) > 0
        if has_overlap:
            conflict_detail = {
                "candidate_aid": new_aid,
                "ueo_id": stored_pkg.ueo_id,
                "prop": stored_pkg.prop,
                "cfg": target_cfg,
                "value_role": "Calculated",
                "candidate_interval": [t_from, t_to],
                "conflicting_aids": [str(r["aid"]) for r in overlaps],
            }
            cur = self._conn.cursor()
            cur.execute(
                "INSERT INTO block_set (reason, detail_json, created_at) VALUES (?, ?, ?)",
                ("OVERLAPPING_ACTIVE_ASSERTION", canonical_json(conflict_detail), _utc_now_iso()),
            )
            self._append_audit_in_tx(cur, "RECORD_BLOCK_SET", "CAEPackage", pkg_id, conflict_detail)
            self._conn.commit()

        bitemporal_ok = (t_from < t_to) and (t_from <= t_valid < t_to) and (recorded_at < t_to)

        mark_stale = (not p1_snapshot_ok) and binding_ok

        gates = {
            "I_identity": "T" if identity_ok else "F",
            "M_semantic_match": "T" if (_non_empty_str(stored_pkg.prop) and _non_empty_str(stored_pkg.unit)) else "F",
            "C_context_cfg": "T" if (_non_empty_str(target_cfg) and stored_pkg.target_cfg == target_cfg) else "F",
            "B_baseline_snapshot": "T" if p1_snapshot_ok else "F",
            "T_bitemporal": "T" if bitemporal_ok else "F",
            "E_evidence_closure": self._eval_evidence_gate(stored_pkg, pkg_state_ok),
            "A_human_authority": self._eval_authority_gate(signer_id, signer_is_human),
            "P_policy_margin": self._eval_margin_gate(stored_pkg.margin_ok, has_overlap),
        }
        kleene_verdict = strong_kleene_and(list(gates.values()))
        failed_gates = [k for k, v in gates.items() if v == "F"]
        unknown_gates = [k for k, v in gates.items() if v == "U"]

        if kleene_verdict != "T":
            # D-L4：仅当其余 7 门全 T、仅 P_policy_margin=F 且为纯裕量不足（非重叠冲突）且显式允许 NCR 降级时
            other_gates_all_t = all(v == "T" for k, v in gates.items() if k != "P_policy_margin")
            if (
                allow_ncr_degrade
                and other_gates_all_t
                and gates["P_policy_margin"] == "F"
                and (stored_pkg.margin_ok is False)
                and not has_overlap
            ):
                resolved_ncr_aid = ncr_aid or f"NCR_{new_aid}"
                ncr_asn = QualifiedAssertion(
                    aid=resolved_ncr_aid,
                    ueo_id=stored_pkg.ueo_id,
                    prop=stored_pkg.prop,
                    value=stored_pkg.calc_value,
                    unit=stored_pkg.unit,
                    value_role="NCR_DEGRADED",
                    context=f"CAE_NCR_Degraded_{target_cfg}",
                    cfg=target_cfg,
                    t_from=t_from,
                    t_to=t_to,
                    recorded_at=recorded_at,
                    provenance={
                        "pkg_id": stored_pkg.pkg_id,
                        "solver_ver": stored_pkg.solver_ver,
                        "mesh_fingerprint": stored_pkg.mesh_fingerprint,
                        "bc_hash": stored_pkg.bc_hash,
                        "input_snapshot_hash": stored_pkg.input_snapshot_hash,
                        "degraded_reason": "MARGIN_INSUFFICIENT_FAIL_CLOSED_NO_CALCULATED_ISSUED",
                    },
                    authority_holder=signer_id or "FAULT_INJECTED_UNSIGNED",
                    is_human_authority=bool(signer_is_human),
                    status="ACTIVE",
                    supersedes=None,
                )
                # P1-M3: NCR 降级状态迁移、block_set、NCR 断言与审计链放入同一个原子事务
                cur = self._conn.cursor()
                try:
                    cur.execute("UPDATE cae_packages SET status = 'NCR_DEGRADED' WHERE pkg_id = ?", (pkg_id,))
                    cur.execute(
                        "INSERT INTO block_set (reason, detail_json, created_at) VALUES (?, ?, ?)",
                        (
                            "CAE_MARGIN_FAIL_NCR_DEGRADED",
                            canonical_json({"pkg_id": pkg_id, "ncr_aid": resolved_ncr_aid, "target_cfg": target_cfg}),
                            _utc_now_iso(),
                        ),
                    )
                    self._validate_and_insert_assertion_in_tx(
                        cur,
                        ncr_asn,
                        ledger=ledger,
                        _capability=self.__ncr_capability,
                        record_overlap_block_and_commit=False,
                    )
                    self._append_audit_in_tx(
                        cur,
                        "PROMOTE_CAE_NCR_DEGRADED",
                        "CAEPackage",
                        pkg_id,
                        {"pkg_id": pkg_id, "ncr_aid": resolved_ncr_aid, "gates": gates},
                    )
                    self._conn.commit()
                except Exception:
                    if self._conn.in_transaction:
                        self._conn.rollback()
                    raise

                if pkg_obj is not None and binding_ok:
                    pkg_obj._transition_status("NCR_DEGRADED", self.__status_token)

                return {
                    "promoted": False,
                    "decision": "NCR_DEGRADED_REJECT_PROMOTION",
                    "kleene_verdict": kleene_verdict,
                    "failed_gates": failed_gates,
                    "unknown_gates": unknown_gates,
                    "gates": gates,
                    "ax08_gate_mapping": _thaw_value(PROTOTYPE_TO_AX08_GATE_MAP),
                    "ncr_aid": resolved_ncr_aid,
                    "pkg_status": "NCR_DEGRADED",
                }

            decision = "HOLD_UNKNOWN_EVIDENCE" if kleene_verdict == "U" else "REJECT"
            audit_action = "PROMOTE_CAE_HOLD_UNKNOWN" if kleene_verdict == "U" else "PROMOTE_CAE_REJECTED"
            cur = self._conn.cursor()
            try:
                if mark_stale:
                    cur.execute("UPDATE cae_packages SET status = 'STALE_INPUT' WHERE pkg_id = ?", (pkg_id,))
                    effective_pkg_status = "STALE_INPUT"
                self._append_audit_in_tx(
                    cur,
                    audit_action,
                    "CAEPackage",
                    pkg_id,
                    {
                        "pkg_id": pkg_id,
                        "decision": decision,
                        "kleene_verdict": kleene_verdict,
                        "failed_gates": failed_gates,
                        "unknown_gates": unknown_gates,
                        "pkg_status": effective_pkg_status,
                    },
                )
                self._conn.commit()
            except Exception:
                if self._conn.in_transaction:
                    self._conn.rollback()
                raise

            if mark_stale and pkg_obj is not None:
                pkg_obj._transition_status("STALE_INPUT", self.__status_token)

            return {
                "promoted": False,
                "decision": decision,
                "kleene_verdict": kleene_verdict,
                "failed_gates": failed_gates,
                "unknown_gates": unknown_gates,
                "gates": gates,
                "ax08_gate_mapping": _thaw_value(PROTOTYPE_TO_AX08_GATE_MAP),
                "pkg_status": effective_pkg_status,
            }

        # P1-M3: 8 路全 T 升格 — 包状态迁移、可选替代、Calculated 断言写入与审计追加全部放入同一原子事务
        asn = QualifiedAssertion(
            aid=new_aid,
            ueo_id=stored_pkg.ueo_id,
            prop=stored_pkg.prop,
            value=stored_pkg.calc_value,
            unit=stored_pkg.unit,
            value_role="Calculated",
            context=f"CAE_Verification_{target_cfg}",
            cfg=target_cfg,
            t_from=t_from,
            t_to=t_to,
            recorded_at=recorded_at,
            provenance={
                "pkg_id": stored_pkg.pkg_id,
                "solver_ver": stored_pkg.solver_ver,
                "mesh_fingerprint": stored_pkg.mesh_fingerprint,
                "bc_hash": stored_pkg.bc_hash,
                "input_snapshot_hash": stored_pkg.input_snapshot_hash,
            },
            authority_holder=signer_id or "FAULT_INJECTED_UNSIGNED",
            is_human_authority=bool(signer_is_human),
            status="ACTIVE",
            supersedes=supersedes_aid,
        )
        cur = self._conn.cursor()
        try:
            cur.execute("UPDATE cae_packages SET status = 'PROMOTED' WHERE pkg_id = ?", (pkg_id,))
            if supersedes_aid and cur.execute("SELECT 1 FROM assertions WHERE aid = ?", (supersedes_aid,)).fetchone() is not None:
                self._supersede_assertion_in_tx(
                    cur,
                    supersedes_aid,
                    reason=f"Superseded by {new_aid} under {target_cfg}",
                    ledger=ledger,
                )
            self._validate_and_insert_assertion_in_tx(
                cur,
                asn,
                ledger=ledger,
                _capability=self.__calc_capability,
                record_overlap_block_and_commit=False,
            )
            self._append_audit_in_tx(
                cur,
                "PROMOTE_CAE_APPROVED",
                "CAEPackage",
                pkg_id,
                {
                    "pkg_id": pkg_id,
                    "aid": new_aid,
                    "target_cfg": target_cfg,
                    "supersedes_aid": supersedes_aid,
                    "gates": gates,
                },
            )
            self._conn.commit()
        except Exception:
            if self._conn.in_transaction:
                self._conn.rollback()
            raise

        if pkg_obj is not None:
            pkg_obj._transition_status("PROMOTED", self.__status_token)

        return {
            "promoted": True,
            "decision": "SUPPORTED_AND_AUTHORIZED_CALCULATED_ASSERTION",
            "kleene_verdict": kleene_verdict,
            "failed_gates": [],
            "unknown_gates": [],
            "gates": gates,
            "ax08_gate_mapping": _thaw_value(PROTOTYPE_TO_AX08_GATE_MAP),
            "aid": new_aid,
            "pkg_status": "PROMOTED",
        }

    # ------------------------------------------------------------------
    # 双时态回放查询
    # ------------------------------------------------------------------
    def query_historical_replay(
        self,
        ueo_id: str,
        prop: str,
        cfg: str,
        t_valid: int,
        t_as_of: int,
        allow_prospective: bool = False,
    ) -> List[Dict[str, Any]]:
        if not allow_prospective and t_valid > t_as_of:
            return []
        rows = self._conn.execute(
            """
            SELECT * FROM assertions
            WHERE ueo_id = ? AND prop = ? AND cfg = ?
              AND t_from <= ? AND ? < t_to
              AND recorded_at <= ?
              AND deleted = 0 AND is_false = 0 AND historically_queryable = 1
            ORDER BY recorded_at ASC, aid ASC
            """,
            (ueo_id, prop, cfg, t_valid, t_valid, t_as_of),
        ).fetchall()
        return [self._row_to_assertion(r).to_dict() for r in rows]

    # ------------------------------------------------------------------
    # 影响边持久化 + DIS-L1-001 路径级变更传播（含 D-L6 C_sigma）
    # ------------------------------------------------------------------
    def register_impact_edge(self, edge: ImpactEdge) -> None:
        if not isinstance(edge, ImpactEdge):
            raise TypeError("edge must be an ImpactEdge instance")
        if not _non_empty_str(edge.edge_id):
            raise ValueError("edge_id must be a non-empty string")
        if self._conn.execute("SELECT 1 FROM impact_edges WHERE edge_id = ?", (edge.edge_id,)).fetchone() is not None:
            raise ValueError(f"ImpactEdge edge_id '{edge.edge_id}' already exists and cannot be overwritten")
        cur = self._conn.cursor()
        cur.execute(
            """
            INSERT INTO impact_edges (edge_id, src, dst, rel_type, typed, ruled, stopped, confirmed, reason)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                edge.edge_id,
                edge.src,
                edge.dst,
                edge.rel_type,
                1 if edge.typed else 0,
                1 if edge.ruled else 0,
                1 if edge.stopped else 0,
                1 if edge.confirmed else 0,
                edge.reason,
            ),
        )
        self._append_audit_in_tx(
            cur,
            "REGISTER_IMPACT_EDGE",
            "ImpactEdge",
            edge.edge_id,
            {
                "edge_id": edge.edge_id,
                "src": edge.src,
                "dst": edge.dst,
                "rel_type": edge.rel_type,
                "typed": edge.typed,
                "ruled": edge.ruled,
                "stopped": edge.stopped,
                "confirmed": edge.confirmed,
            },
        )
        self._conn.commit()

    def propagate_change_from_db(
        self,
        start_node: str,
        confirmed_nodes: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        return self.propagate_change_path_level(
            start_node=start_node,
            edges=list(self.impact_edges),
            confirmed_nodes=confirmed_nodes,
        )

    @staticmethod
    def propagate_change_path_level(
        start_node: str,
        edges: Sequence[ImpactEdge],
        confirmed_nodes: Optional[Sequence[str]] = None,
    ) -> Dict[str, Any]:
        """
        DIS-L1-001 路径级影响传播算子（补齐 D-L6 C_sigma 确定影响集）：
          - R_sigma: 忽略 StopRule 的图可达节点集合（不含起点）
          - P_sigma: 至少存在一条全前缀满足 typed & ruled & ¬stopped 的潜在影响节点集合
          - C_sigma: 确定/确认影响集 = 经全前缀满足 typed & ruled & ¬stopped & confirmed 的
                     确定约束边可达节点 ∪ (显式人工核验确认节点 ∩ P_sigma)
          - 严格不变量：C_sigma ⊆ P_sigma ⊆ R_sigma。
        """
        adj_all: Dict[str, List[ImpactEdge]] = {}
        adj_valid: Dict[str, List[ImpactEdge]] = {}
        adj_confirmed: Dict[str, List[ImpactEdge]] = {}
        for e in edges:
            adj_all.setdefault(e.src, []).append(e)
            if e.typed and e.ruled and not e.stopped:
                adj_valid.setdefault(e.src, []).append(e)
                if e.confirmed:
                    adj_confirmed.setdefault(e.src, []).append(e)

        def bfs(adj: Dict[str, List[ImpactEdge]]) -> Set[str]:
            visited: Set[str] = set()
            queue = [start_node]
            while queue:
                cur = queue.pop(0)
                for edge in adj.get(cur, []):
                    if edge.dst not in visited and edge.dst != start_node:
                        visited.add(edge.dst)
                        queue.append(edge.dst)
            return visited

        r_set = bfs(adj_all)
        p_set = bfs(adj_valid)
        c_set = bfs(adj_confirmed)
        if confirmed_nodes:
            c_set.update(set(confirmed_nodes).intersection(p_set))

        r_sigma = sorted(r_set)
        p_sigma = sorted(p_set)
        c_sigma = sorted(c_set)
        stopped_edges = [e.edge_id for e in edges if e.stopped]
        confirmed_edges = [e.edge_id for e in edges if e.typed and e.ruled and not e.stopped and e.confirmed]
        return {
            "start_node": start_node,
            "R_sigma_reachable": r_sigma,
            "P_sigma_potential_impact": p_sigma,
            "C_sigma_confirmed_impact": c_sigma,
            "stopped_edges": stopped_edges,
            "confirmed_edges": confirmed_edges,
            "subset_invariant_C_subseteq_P": c_set.issubset(p_set),
            "subset_invariant_P_subseteq_R": p_set.issubset(r_set),
            "subset_invariant_chain_C_P_R": c_set.issubset(p_set) and p_set.issubset(r_set),
        }

    def get_summary(self) -> Dict[str, Any]:
        audit_check = self.verify_audit_chain()
        return {
            "db_path": self.db_path,
            "redlines": dict(REDLINES),
            "counts": {
                "actors": len(self.actors),
                "ueos": len(self.ueos),
                "representations": len(self.reps),
                "gran_maps": len(self.gran_maps),
                "occupies": len(self.occupies),
                "assertions": len(self.assertions),
                "cae_packages": len(self.cae_packages),
                "impact_edges": len(self.impact_edges),
                "block_set": len(self.block_set),
                "historical_ledger": len(self.historical_ledger),
                "recalc_ledger": len(self.recalc_ledger),
                "audit_ledger": audit_check["total_entries"],
            },
            "audit_chain": audit_check,
        }
