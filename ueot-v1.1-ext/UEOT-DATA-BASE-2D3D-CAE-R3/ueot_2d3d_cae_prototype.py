#!/usr/bin/env python3
"""
UEOT 数据底座 + 二三维 + 计算分析一体化可执行合成参考原型（UEOT-V1.1-EXT 候选扩展 · R3 不可变冻结加固版）

严格证据与治理红线声明：
  - 本原型全部场景（SC-01 ~ SC-06）严格标注为 `SYNTHETIC_PROTOTYPE_MATCH_ONLY`，
    仅验证 UEOT 数据底座、2D/3D 跨粒度一致性、CAE 四步升格门控与路径级变更传播在
    合成模型上的可执行行为，绝不构成真实核电/工业现场验收证据。
  - UEOT-V1.0 = READ_ONLY | theory_PASS = 0 | Baseline Update = NO_GO
  - Industrial Validation = NOT_RUN | Global Originality Claim = NOT_CLAIMED
  - CL-010a / CL-010b = UNPROVEN

R3 不可变冻结加固摘要（对照 Sunny R2 独立评审报告 R2-H1..R2-H4 与 R2-M1..R2-M7）：
  - R2-H1 (R2-A07) & R2-H2 (R2-C10)：GranularityMapping 全面改为 frozen=True 不可变对象，
    内部集合字段规范化为 tuple；register_gran_map 禁止覆盖既有 mid，入库存储不可变副本，
    彻底阻断注册后翻转 approved 或篡改 cfg/src_reps/dst_reps 劫持其他配置。
  - R2-H3 (R2-B04)：QualifiedAssertion 全面改为 frozen=True 不可变对象，provenance 与 value
    入库递归冻结并深拷贝隔离；禁止写入 Design 后原地改 value_role="Calculated"；
    状态切换（ACTIVE -> SUPERSEDED）仅由内部 supersede_assertion 生成新不可变记录替换。
  - R2-H4 (R2-B08) & R2-M4 (R2-B07)：Actor 改为 frozen=True 不可变对象，register_actor 禁止
    覆盖已注册同 actor_id（重复注册抛 ValueError），彻底阻断 AI/Bot 提权为人类权威。
  - R2-M1 (R2-A02)：check_2d3d_cae_consistency 对 key_params=None 或非有效字符串序列（含裸
    str/bytes）统一 fail-closed 返回 BLOCK_SET（INVALID_KEY_PARAMS_TYPE），不抛未捕获 TypeError。
  - R2-M2 (R2-B01) & R2-M5 (R2-B10)：彻底移除外部可调用的 allow_calculated=True 后门；
    内部存储（_assertions/_actors/_ueos/_reps/_gran_maps/_cae_packages/_cfg_snapshots/
    _cfg_snapshot_history/_block_set/_historical_ledger/_recalc_ledger）全面私有化封装，
    只读属性返回 MappingProxyType 或深拷贝 tuple 视图。
  - R2-M3 (R2-B02)：移除模块级可导入的 _INTERNAL_STATUS_TOKEN，改为每实例私有的不可导出
    绑定凭证，阻断外部通过 import 伪造 CAEPackage.status = PROMOTED。
  - R2-M6 (R2-C04) & R2-M7 (R2-C05)：freeze_cfg_snapshot 对 payload 做深拷贝并冻结存储；
    get_cfg_snapshot_history 与 query_historical_replay 全部返回独立深拷贝，确保外部修改
    返回值绝不影响账本内容与哈希一致性。

用法：
  正常模式：PYTHONDONTWRITEBYTECODE=1 python3 -B ueot_2d3d_cae_prototype.py --json prototype_results.json
  故障注入：PYTHONDONTWRITEBYTECODE=1 python3 -B ueot_2d3d_cae_prototype.py --fault-inject   (预期退出码 1)
"""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import sys
from dataclasses import dataclass, replace
from datetime import datetime, timezone
from pathlib import Path
from types import MappingProxyType
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

EVIDENCE_TAG = "SYNTHETIC_PROTOTYPE_MATCH_ONLY"

REDLINES = {
    "UEOT-V1.0": "READ_ONLY",
    "Extension_Status": "UEOT-V1.1-EXT_CANDIDATE_ONLY",
    "Revision": "R3_IMMUTABILITY_HARDENING_PENDING_INDEPENDENT_RETEST",
    "Evidence_Tag": EVIDENCE_TAG,
    "theory_PASS": 0,
    "Baseline_Update": "NO_GO",
    "MAJOR_REVISION": "YES",
    "Industrial_Validation": "NOT_RUN",
    "Global_Originality_Claim": "NOT_CLAIMED",
    "CL-010a": "UNPROVEN",
    "CL-010b": "UNPROVEN",
}

VALID_REP_CLASSES = frozenset({"REP_2D_TOPOLOGY", "REP_3D_GEOMETRY", "REP_CAE_MODEL"})
VALID_VALUE_ROLES = frozenset({"Required", "Design", "Calculated", "Tested"})
VALID_CARDINALITIES = frozenset({"1:1", "1:N", "N:1"})
VALID_ACTOR_TYPES = frozenset({"HUMAN_GOVERNED_AUTHORITY", "AI_OR_TOOL"})
VALID_PKG_STATUSES = frozenset({"RAW_TOOL_OUTPUT", "PROMOTED", "STALE_INPUT"})

# D-M10：原型 8 路强 Kleene 门控向量与 Z3 AX-08 8 路受理门控的显式映射表
PROTOTYPE_TO_AX08_GATE_MAP: Mapping[str, Mapping[str, str]] = MappingProxyType(
    {
        "I_identity": MappingProxyType(
            {
                "ax08_gate": "g1_applicability (subject & rep anchor binding)",
                "layer_note": "原型对象/表示锚定校验（含 D-H3 防跨对象重放），对应 AX-03/EXT-02 及 g1 前置适用性",
            }
        ),
        "M_semantic_match": MappingProxyType(
            {
                "ax08_gate": "g5_governance / g8_disposition_compat",
                "layer_note": "原型属性与量纲语义完整性校验，对应治理模式与处置语义相容",
            }
        ),
        "C_context_cfg": MappingProxyType(
            {
                "ax08_gate": "g1_applicability (configuration context)",
                "layer_note": "原型目标配置基线匹配校验",
            }
        ),
        "B_baseline_snapshot": MappingProxyType(
            {
                "ax08_gate": "g6_config_consistency",
                "layer_note": "原型 CAE 输入快照哈希锁校验，对应 EXT-04/EXT-05 与配置一致性门控 g6",
            }
        ),
        "T_bitemporal": MappingProxyType(
            {
                "ax08_gate": "g1_applicability (bitemporal validity)",
                "layer_note": "原型双时态半开区间与记录边界校验（AX-06）",
            }
        ),
        "E_evidence_closure": MappingProxyType(
            {
                "ax08_gate": "g2_evidence",
                "layer_note": "原型求解收敛/版本/网格/边界证据闭包校验",
            }
        ),
        "A_human_authority": MappingProxyType(
            {
                "ax08_gate": "g3_authority",
                "layer_note": "原型注册人类治理权威签核校验（AX-12 / EXT-05）",
            }
        ),
        "P_policy_margin": MappingProxyType(
            {
                "ax08_gate": "g4_assurance / g7_no_blocking_conflict",
                "layer_note": "原型工程安全裕量与无阻断冲突校核",
            }
        ),
    }
)


def _non_empty_str(val: Any) -> bool:
    return isinstance(val, str) and len(val.strip()) > 0


def _freeze_value(obj: Any) -> Any:
    """递归深拷贝并冻结嵌套容器（dict->MappingProxyType, list->tuple, set->frozenset）。"""
    if isinstance(obj, Mapping):
        return MappingProxyType({k: _freeze_value(v) for k, v in obj.items()})
    if isinstance(obj, list):
        return tuple(_freeze_value(v) for v in obj)
    if isinstance(obj, tuple):
        return tuple(_freeze_value(v) for v in obj)
    if isinstance(obj, set):
        return frozenset(_freeze_value(v) for v in obj)
    if isinstance(obj, frozenset):
        return frozenset(_freeze_value(v) for v in obj)
    return copy.deepcopy(obj)


def _thaw_value(obj: Any) -> Any:
    """递归将冻结容器还原为全新的可变深拷贝（用于对外返回与 JSON 序列化，确保与内部状态完全隔离）。"""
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


def stable_hash(payload: Any) -> str:
    raw = json.dumps(_thaw_value(payload), sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def strong_kleene_and(values: Sequence[str]) -> str:
    """8-way Strong Kleene conjunction over {T, F, U}."""
    if any(v == "F" for v in values):
        return "F"
    if all(v == "T" for v in values):
        return "T"
    return "U"


@dataclass(frozen=True)
class Actor:
    """R2-H4 / R2-M4 加固：不可变权威主体记录，注册后禁止修改类型或角色。"""

    actor_id: str
    actor_type: str  # HUMAN_GOVERNED_AUTHORITY | AI_OR_TOOL
    role: str


@dataclass(frozen=True)
class UEO:
    """不可变统一工程对象注册记录。"""

    uid: str
    kind: str  # FUNCTIONAL_POSITION | PHYSICAL_INSTANCE
    obj_type: str
    role: str
    function: str


@dataclass(frozen=True)
class Representation:
    """不可变工程表示记录，params 递归冻结防事后篡改。"""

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
    """
    R2-H1 / R2-H2 加固：不可变跨粒度映射契约。
    所有集合字段规范化为不可变 tuple，禁止构造或注册后就地修改 approved / cfg / src_reps / dst_reps。
    """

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
class QualifiedAssertion:
    """
    R2-H3 加固：不可变受限定断言记录。
    value 与 provenance 递归深拷贝冻结，禁止写入后就地修改 value_role="Calculated" 或任何字段。
    """

    aid: str
    ueo_id: str
    prop: str
    value: Any
    unit: str
    value_role: str  # Required | Design | Calculated | Tested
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
        """返回与内部冻结对象完全隔离的全新深拷贝字典。"""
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


class CAEPackage:
    """
    CAE 分析包冻结契约。
    D-M7 + R2-M3 加固：
      - 外部构造一律以 RAW_TOOL_OUTPUT 起步，且 status 属性为只读；
      - 移除模块级 _INTERNAL_STATUS_TOKEN，改为绑定至特定 UEOTSemanticControlPlane 实例的
        私有不可导出凭证，彻底阻断外部通过 import 伪造 status="PROMOTED"。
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
        solver_ver: str,
        mesh_fingerprint: str,
        bc_hash: str,
        converged: bool,
        margin_ok: bool,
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
        """将分析包一次性绑定至控制面实例的私有凭证。"""
        if self.__owner_token is None:
            self.__owner_token = owner_token
        elif self.__owner_token is not owner_token:
            raise PermissionError("R2-M3/B-02 violation: CAEPackage is already bound to a different control plane")

    def _is_bound_to(self, owner_token: object) -> bool:
        return self.__owner_token is owner_token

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
    reason: str = ""


class UEOTSemanticControlPlane:
    """轻量化内存版 UEOT 对象语义数据底座与 2D/3D/CAE 协同治理引擎（R3 不可变冻结加固版）。"""

    def __init__(self, fault_inject_skip_human_signoff: bool = False) -> None:
        self.fault_inject_skip_human_signoff = fault_inject_skip_human_signoff
        self.__status_token = object()  # R2-M3：每实例私有凭证，模块级不可导入
        self.__calc_capability = object()  # R2-M2：每实例私有 Calculated 签发凭证，无布尔开关后门
        self._actors: Dict[str, Actor] = {}
        self._ueos: Dict[str, UEO] = {}
        self._reps: Dict[str, Representation] = {}
        self._gran_maps: Dict[str, GranularityMapping] = {}
        self._assertions: Dict[str, QualifiedAssertion] = {}
        self._cae_packages: Dict[str, CAEPackage] = {}
        self._promoted_pkg_ids: Set[str] = set()
        self._cfg_snapshots: Dict[str, str] = {}
        self._cfg_snapshot_history: Dict[str, List[Dict[str, Any]]] = {}
        self._block_set: List[Dict[str, Any]] = []
        self._historical_ledger: List[Dict[str, Any]] = []
        self._recalc_ledger: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    # R2-M5：只读属性视图封装（禁止外部直接向内部字典/列表注入或原地篡改）
    # ------------------------------------------------------------------
    @property
    def actors(self) -> Mapping[str, Actor]:
        return MappingProxyType(dict(self._actors))

    @property
    def ueos(self) -> Mapping[str, UEO]:
        return MappingProxyType(dict(self._ueos))

    @property
    def reps(self) -> Mapping[str, Representation]:
        return MappingProxyType(dict(self._reps))

    @property
    def gran_maps(self) -> Mapping[str, GranularityMapping]:
        return MappingProxyType(dict(self._gran_maps))

    @property
    def assertions(self) -> Mapping[str, QualifiedAssertion]:
        return MappingProxyType(dict(self._assertions))

    @property
    def cae_packages(self) -> Mapping[str, CAEPackage]:
        return MappingProxyType(dict(self._cae_packages))

    @property
    def cfg_snapshots(self) -> Mapping[str, str]:
        return MappingProxyType(dict(self._cfg_snapshots))

    @property
    def block_set(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(copy.deepcopy(self._block_set))

    @property
    def historical_ledger(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(copy.deepcopy(self._historical_ledger))

    @property
    def recalc_ledger(self) -> Tuple[Dict[str, Any], ...]:
        return tuple(copy.deepcopy(self._recalc_ledger))

    # ------------------------------------------------------------------
    # 注册接口（全面防覆盖、入库不可变副本）
    # ------------------------------------------------------------------
    def register_actor(self, actor: Actor) -> None:
        if not isinstance(actor, Actor):
            raise TypeError("actor must be an Actor instance")
        if not _non_empty_str(actor.actor_id):
            raise ValueError("Actor ID must be a non-empty string")
        if actor.actor_type not in VALID_ACTOR_TYPES:
            raise ValueError(f"Invalid actor_type: {actor.actor_type}")
        if actor.actor_id in self._actors:
            raise ValueError(
                f"R2-M4/B-07 violation: actor_id '{actor.actor_id}' is already registered and cannot be overwritten"
            )
        self._actors[actor.actor_id] = Actor(
            actor_id=actor.actor_id,
            actor_type=actor.actor_type,
            role=actor.role,
        )

    def _is_verified_human_authority(self, actor_id: Optional[str], claimed_is_human: bool) -> bool:
        """D-M8：仅当主体已注册且 actor_type == HUMAN_GOVERNED_AUTHORITY 且声明为人类时返回 True。"""
        if not claimed_is_human or not _non_empty_str(actor_id):
            return False
        actor = self._actors.get(actor_id)  # type: ignore[arg-type]
        if actor is None:
            return False
        return actor.actor_type == "HUMAN_GOVERNED_AUTHORITY"

    def register_ueo(self, ueo: UEO) -> None:
        if not isinstance(ueo, UEO):
            raise TypeError("ueo must be a UEO instance")
        if not _non_empty_str(ueo.uid):
            raise ValueError("UEO uid must be a non-empty string")
        if ueo.uid in self._ueos:
            raise ValueError(f"UEO uid '{ueo.uid}' is already registered and cannot be overwritten")
        self._ueos[ueo.uid] = UEO(
            uid=ueo.uid,
            kind=ueo.kind,
            obj_type=ueo.obj_type,
            role=ueo.role,
            function=ueo.function,
        )

    def register_rep(self, rep: Representation) -> None:
        if not isinstance(rep, Representation):
            raise TypeError("rep must be a Representation instance")
        if not _non_empty_str(rep.rep_id):
            raise ValueError("Representation rep_id must be a non-empty string")
        if rep.rep_id in self._reps:
            raise ValueError(f"Representation rep_id '{rep.rep_id}' is already registered and cannot be overwritten")
        if rep.rep_class not in VALID_REP_CLASSES:
            raise ValueError(f"Invalid representation class: {rep.rep_class}")
        if not _non_empty_str(rep.cfg):
            raise ValueError("Representation cfg must be a non-empty string")
        if rep.anchor_ueo not in self._ueos or rep.anchor_ueo == rep.rep_id:
            raise ValueError(f"Representation {rep.rep_id} must anchor to a distinct registered UEO")
        self._reps[rep.rep_id] = Representation(
            rep_id=rep.rep_id,
            rep_class=rep.rep_class,
            anchor_ueo=rep.anchor_ueo,
            cfg=rep.cfg,
            params=_thaw_value(rep.params),
            source_uri=rep.source_uri,
        )

    def _validate_gran_map(self, gm: GranularityMapping) -> Tuple[bool, str]:
        """D-H2 / D-L3：校验 GranMap 结构体、cardinality、非空 src/dst 及引用 rep 锚定作用域。"""
        if not isinstance(gm, GranularityMapping):
            return False, "INVALID_GRAN_MAP_OBJECT"
        if not _non_empty_str(gm.mid):
            return False, "INVALID_GRAN_MAP_ID"
        if not _non_empty_str(gm.ueo_scope) or gm.ueo_scope not in self._ueos:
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

        # 严格校验 cardinality 与实际 |src_reps|、|dst_reps| 匹配
        n_src, n_dst = len(gm.src_reps), len(gm.dst_reps)
        if gm.cardinality == "1:1" and not (n_src == 1 and n_dst == 1):
            return False, f"CARDINALITY_MISMATCH:expected_1:1_got_{n_src}:{n_dst}"
        if gm.cardinality == "1:N" and not (n_src == 1 and n_dst >= 2):
            return False, f"CARDINALITY_MISMATCH:expected_1:N(N>=2)_got_{n_src}:{n_dst}"
        if gm.cardinality == "N:1" and not (n_src >= 2 and n_dst == 1):
            return False, f"CARDINALITY_MISMATCH:expected_N:1(N>=2)_got_{n_src}:{n_dst}"

        # 校验所有引用 rep 存在且锚定在同一 ueo_scope + cfg，且跨越不同表示类
        src_classes: Set[str] = set()
        dst_classes: Set[str] = set()
        for rid in gm.src_reps:
            rep = self._reps.get(rid)
            if rep is None:
                return False, f"UNKNOWN_SRC_REP:{rid}"
            if rep.anchor_ueo != gm.ueo_scope or rep.cfg != gm.cfg:
                return False, f"SRC_REP_SCOPE_MISMATCH:{rid}"
            src_classes.add(rep.rep_class)
        for rid in gm.dst_reps:
            rep = self._reps.get(rid)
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
        """R2-H1 / R2-H2 加固：禁止覆盖既有 mid，校验后入库存储不可变副本。"""
        ok, reason = self._validate_gran_map(gm)
        if not ok:
            raise ValueError(f"D-H2/D-L3 GranMap validation failed ({getattr(gm, 'mid', '<unknown>')}): {reason}")
        if gm.mid in self._gran_maps:
            raise ValueError(f"R2-H1/R2-H2 violation: GranMap mid '{gm.mid}' already exists and cannot be overwritten")
        frozen_copy = GranularityMapping(
            mid=gm.mid,
            src_reps=tuple(gm.src_reps),
            dst_reps=tuple(gm.dst_reps),
            cardinality=gm.cardinality,
            ueo_scope=gm.ueo_scope,
            invariant_params=tuple(gm.invariant_params),
            cfg=gm.cfg,
            approved=bool(gm.approved),
            authority_ref=gm.authority_ref,
        )
        self._gran_maps[frozen_copy.mid] = frozen_copy

    def register_cae_package(self, pkg: CAEPackage) -> None:
        """受控注册 CAEPackage，强制初始状态为 RAW_TOOL_OUTPUT 并绑定至本控制面私有凭证。"""
        if not isinstance(pkg, CAEPackage):
            raise TypeError("pkg must be a CAEPackage instance")
        if pkg.status != "RAW_TOOL_OUTPUT":
            raise ValueError(f"D-M7/B-07 violation: cannot register CAEPackage in status '{pkg.status}'")
        if pkg.pkg_id in self._cae_packages:
            raise ValueError(f"CAEPackage pkg_id '{pkg.pkg_id}' is already registered")
        pkg._bind_control_plane(self.__status_token)
        self._cae_packages[pkg.pkg_id] = pkg

    def freeze_cfg_snapshot(self, cfg: str, snapshot_payload: Dict[str, Any]) -> str:
        """
        D-M5 + R2-M6 + R2-M7 加固：
          - 追加式快照历史，保留旧快照指纹并标记 SUPERSEDED；
          - 对 snapshot_payload 做深拷贝与冻结隔离，确保外部修改入参不影响账本内容与哈希。
        """
        if not _non_empty_str(cfg):
            raise ValueError("cfg must be a non-empty string")
        if not isinstance(snapshot_payload, Mapping):
            raise ValueError("snapshot_payload must be a mapping")
        payload_copy = copy.deepcopy(dict(snapshot_payload))
        h = stable_hash({"cfg": cfg, "payload": payload_copy})
        history = self._cfg_snapshot_history.setdefault(cfg, [])
        for rec in history:
            if rec["status"] == "ACTIVE":
                rec["status"] = "SUPERSEDED"
        version = len(history) + 1
        history.append(
            {
                "version": version,
                "cfg": cfg,
                "snapshot_hash": h,
                "status": "ACTIVE",
                "payload": payload_copy,
            }
        )
        self._cfg_snapshots[cfg] = h
        return h

    def get_cfg_snapshot_history(self, cfg: str) -> List[Dict[str, Any]]:
        """R2-M6 加固：始终返回深拷贝，外部修改返回值绝不影响内部快照历史。"""
        return copy.deepcopy(self._cfg_snapshot_history.get(cfg, []))

    def _validate_and_commit_assertion(
        self,
        asn: QualifiedAssertion,
        ledger: str,
        *,
        _capability: Optional[object] = None,
    ) -> None:
        if not isinstance(asn, QualifiedAssertion):
            raise TypeError("asn must be a QualifiedAssertion instance")
        if asn.value_role not in VALID_VALUE_ROLES:
            raise ValueError(f"Invalid value_role: {asn.value_role}")
        if asn.value_role == "Calculated" and _capability is not self.__calc_capability:
            raise PermissionError(
                "D-H4/R2-M2 violation: value_role='Calculated' can only be issued via promote_cae_output()"
            )
        if not _non_empty_str(asn.aid):
            raise ValueError("Assertion aid must be a non-empty string")
        if asn.aid in self._assertions:
            raise ValueError(f"Assertion aid '{asn.aid}' already exists and cannot be overwritten")
        if not _non_empty_str(asn.ueo_id) or asn.ueo_id not in self._ueos:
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

        # D-H5 (C-05)：检测同一 (ueo_id, prop, cfg, value_role) 上 valid_time 重叠的 ACTIVE 断言冲突
        if asn.status == "ACTIVE":
            overlapping = [
                existing
                for existing in self._assertions.values()
                if (
                    existing.aid != asn.aid
                    and existing.status == "ACTIVE"
                    and not existing.deleted
                    and existing.ueo_id == asn.ueo_id
                    and existing.prop == asn.prop
                    and existing.cfg == asn.cfg
                    and existing.value_role == asn.value_role
                    and (asn.t_from < existing.t_to and existing.t_from < asn.t_to)
                )
            ]
            if overlapping:
                conflict_record = {
                    "reason": "OVERLAPPING_ACTIVE_ASSERTION",
                    "candidate_aid": asn.aid,
                    "ueo_id": asn.ueo_id,
                    "prop": asn.prop,
                    "cfg": asn.cfg,
                    "value_role": asn.value_role,
                    "candidate_interval": [asn.t_from, asn.t_to],
                    "conflicting_aids": [o.aid for o in overlapping],
                }
                self._block_set.append(conflict_record)
                raise ValueError(
                    f"D-H5/C-05 BLOCK_SET conflict: overlapping ACTIVE assertion for "
                    f"({asn.ueo_id}, {asn.prop}, {asn.cfg}, {asn.value_role}) with {[o.aid for o in overlapping]}"
                )

        # R2-H3：入库存入独立不可变 QualifiedAssertion 副本
        frozen_asn = QualifiedAssertion(
            aid=asn.aid,
            ueo_id=asn.ueo_id,
            prop=asn.prop,
            value=_thaw_value(asn.value),
            unit=asn.unit,
            value_role=asn.value_role,
            context=asn.context,
            cfg=asn.cfg,
            t_from=asn.t_from,
            t_to=asn.t_to,
            recorded_at=asn.recorded_at,
            provenance=_thaw_value(asn.provenance),
            authority_holder=asn.authority_holder,
            is_human_authority=asn.is_human_authority,
            status=asn.status,
            deleted=asn.deleted,
            is_false=asn.is_false,
            historically_queryable=asn.historically_queryable,
            supersedes=asn.supersedes,
        )
        self._assertions[frozen_asn.aid] = frozen_asn
        entry = {
            "event": "ASSERTION_RECORDED",
            "aid": frozen_asn.aid,
            "cfg": frozen_asn.cfg,
            "role": frozen_asn.value_role,
            "value": _thaw_value(frozen_asn.value),
        }
        if ledger == "historical":
            self._historical_ledger.append(entry)
        else:
            self._recalc_ledger.append(entry)

    def add_assertion(self, asn: QualifiedAssertion, ledger: str = "historical") -> None:
        """
        外部受控断言写入入口（R2-M2 加固）：
        严格禁止写入 Calculated（无任何 allow_calculated 参数后门）。
        """
        self._validate_and_commit_assertion(asn, ledger=ledger, _capability=None)

    def supersede_assertion(self, old_aid: str, reason: str, ledger: str = "recalc") -> None:
        """R2-H3 加固：通过生成新的不可变 QualifiedAssertion 替换状态为 SUPERSEDED，绝不原地修改对象。"""
        if old_aid not in self._assertions:
            raise KeyError(f"Unknown assertion aid: {old_aid}")
        old = self._assertions[old_aid]
        superseded = replace(
            old,
            status="SUPERSEDED",
            deleted=False,
            is_false=False,
            historically_queryable=True,
        )
        self._assertions[old_aid] = superseded
        target = self._historical_ledger if ledger == "historical" else self._recalc_ledger
        target.append({"event": "ASSERTION_SUPERSEDED", "aid": old_aid, "reason": reason})

    def check_2d3d_cae_consistency(self, ueo_id: str, cfg: str, key_params: Any) -> Dict[str, Any]:
        """
        校验指定 UEO 与配置下 2D/3D/CAE 多表示跨粒度映射及关键设计参数一致性。
        R2 + R3 整改：
          - 空/不存在 UEO、空表示集、空参数集一律 fail-closed 进入 BLOCK_SET（D-M2/D-M3/D-L1）；
          - R2-M1：key_params=None 或非有效字符串序列（含裸 str/bytes）统一 fail-closed 返回 BLOCK_SET；
          - 强制并入所有已批准 GranMap 的 invariant_params，禁止调用方缩小参数集绕过检查（D-H1）；
          - 实时复核 GranMap 结构合法性（D-H2）；
          - 多表示类（包括 1:1 等计数）均须具备显式已批准 GranMap 覆盖（D-M1）。
        """
        # D-M3 / D-L1: fail-closed on empty/unknown UEO or cfg
        if not _non_empty_str(ueo_id) or ueo_id not in self._ueos:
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

        # R2-M1 (R2-A02): fail-closed on None, bare str/bytes, or non-sequence key_params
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

        scoped_reps = [r for r in self._reps.values() if r.anchor_ueo == ueo_id and r.cfg == cfg]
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

        # 实时复核当前作用域内已批准的 GranMap
        active_maps: List[GranularityMapping] = []
        invalid_maps: List[Dict[str, str]] = []
        for gm in self._gran_maps.values():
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

        # D-M1：只要存在跨表示类（>= 2 类），无论 1:1 还是 1:N / N:1，均须显式已批准 GranMap 覆盖
        has_cross_class = len(counts) > 1
        multi_granularity = len(set(counts.values())) > 1
        uncovered = [r.rep_id for r in scoped_reps if r.rep_id not in covered_rep_ids] if has_cross_class else []

        # D-H1 + D-M2：强制并入所有已批准 GranMap 的 invariant_params，禁止调用方缩小集合或传入空集绕过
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

        # 检查关键设计参数与不变量参数在跨表示间是否存在冲突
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

    def promote_cae_output(
        self,
        pkg: CAEPackage,
        target_cfg: str,
        t_valid: int,
        signer_id: Optional[str],
        signer_is_human: bool,
        new_aid: str,
        t_from: int,
        t_to: int,
        recorded_at: int,
        supersedes_aid: Optional[str] = None,
        ledger: str = "recalc",
    ) -> Dict[str, Any]:
        """四步升格门控 + 8 路强 Kleene 门控（ToolOutput -> Calculated EngineeringAssertion）。"""
        current_snap = self._cfg_snapshots.get(target_cfg)

        # R2-M3：确保分析包绑定至本控制面私有凭证（拒绝被外部伪造令牌绑定的分析包）
        binding_ok = True
        try:
            pkg._bind_control_plane(self.__status_token)
        except PermissionError:
            binding_ok = False

        # D-H3 (B-05)：强制校验 pkg.ueo_id == reps[pkg.rep_cae_id].anchor_ueo 且 rep_class == REP_CAE_MODEL
        rep_cae = self._reps.get(pkg.rep_cae_id)
        identity_ok = (
            _non_empty_str(pkg.ueo_id)
            and pkg.ueo_id in self._ueos
            and rep_cae is not None
            and rep_cae.rep_class == "REP_CAE_MODEL"
            and rep_cae.anchor_ueo == pkg.ueo_id
        )

        # D-M7 / R2-M3：禁止对已伪造/非 RAW_TOOL_OUTPUT/非法绑定的包做升格
        pkg_state_ok = binding_ok and (pkg.status == "RAW_TOOL_OUTPUT")

        # 四步升格门控
        p1_snapshot_ok = (
            _non_empty_str(target_cfg)
            and (pkg.target_cfg == target_cfg)
            and (current_snap is not None)
            and (pkg.input_snapshot_hash == current_snap)
        )
        # D-M6 (B-04)：拒绝纯空白字符串通过证据闭包
        p2_evidence_ok = bool(
            pkg.converged
            and _non_empty_str(pkg.solver_ver)
            and _non_empty_str(pkg.mesh_fingerprint)
            and _non_empty_str(pkg.bc_hash)
            and pkg_state_ok
        )
        # D-H5 (C-05)：升格前预检重叠 ACTIVE Calculated 断言冲突，若有冲突进入 BLOCK_SET 并置 P_policy_margin=F
        overlapping_active = [
            existing
            for existing in self._assertions.values()
            if (
                existing.aid != new_aid
                and existing.aid != supersedes_aid
                and existing.status == "ACTIVE"
                and not existing.deleted
                and existing.ueo_id == pkg.ueo_id
                and existing.prop == pkg.prop
                and existing.cfg == target_cfg
                and existing.value_role == "Calculated"
                and (t_from < existing.t_to and existing.t_from < t_to)
            )
        ]
        if overlapping_active:
            self._block_set.append(
                {
                    "reason": "OVERLAPPING_ACTIVE_ASSERTION",
                    "candidate_aid": new_aid,
                    "ueo_id": pkg.ueo_id,
                    "prop": pkg.prop,
                    "cfg": target_cfg,
                    "value_role": "Calculated",
                    "candidate_interval": [t_from, t_to],
                    "conflicting_aids": [o.aid for o in overlapping_active],
                }
            )
        p3_margin_ok = bool(pkg.margin_ok) and (len(overlapping_active) == 0)
        # D-M8 (B-08)：必须经注册表核验为人类治理权威，拒绝以 signer_is_human=True 冒充放行 AI/Bot
        p4_human_ok = (
            True
            if self.fault_inject_skip_human_signoff
            else self._is_verified_human_authority(signer_id, signer_is_human)
        )

        # D-L2 (B-10)：双时态写入边界校验（t_from < t_to 且 t_from <= t_valid < t_to 且 recorded_at < t_to）
        bitemporal_ok = (t_from < t_to) and (t_from <= t_valid < t_to) and (recorded_at < t_to)

        # 若快照已过期且绑定有效，标记分析包 STALE_INPUT（通过本实例私有凭证）
        if not p1_snapshot_ok and binding_ok:
            pkg._transition_status("STALE_INPUT", self.__status_token)

        # 8 路强 Kleene 门控向量 (I, M, C, B, T, E, A, P)
        gates = {
            "I_identity": "T" if identity_ok else "F",
            "M_semantic_match": "T" if (_non_empty_str(pkg.prop) and _non_empty_str(pkg.unit)) else "F",
            "C_context_cfg": "T" if (_non_empty_str(target_cfg) and pkg.target_cfg == target_cfg) else "F",
            "B_baseline_snapshot": "T" if p1_snapshot_ok else "F",
            "T_bitemporal": "T" if bitemporal_ok else "F",
            "E_evidence_closure": "T" if p2_evidence_ok else "F",
            "A_human_authority": "T" if p4_human_ok else "F",
            "P_policy_margin": "T" if p3_margin_ok else "F",
        }
        kleene_verdict = strong_kleene_and(list(gates.values()))

        if kleene_verdict != "T":
            failed_gates = [k for k, v in gates.items() if v != "T"]
            return {
                "promoted": False,
                "decision": "REJECT",
                "kleene_verdict": kleene_verdict,
                "failed_gates": failed_gates,
                "gates": gates,
                "ax08_gate_mapping": _thaw_value(PROTOTYPE_TO_AX08_GATE_MAP),
                "pkg_status": pkg.status,
            }

        # 全部通过：升格为受治理 Calculated 断言
        pkg._transition_status("PROMOTED", self.__status_token)
        self._promoted_pkg_ids.add(pkg.pkg_id)
        if supersedes_aid and supersedes_aid in self._assertions:
            self.supersede_assertion(supersedes_aid, reason=f"Superseded by {new_aid} under {target_cfg}", ledger=ledger)

        asn = QualifiedAssertion(
            aid=new_aid,
            ueo_id=pkg.ueo_id,
            prop=pkg.prop,
            value=pkg.calc_value,
            unit=pkg.unit,
            value_role="Calculated",
            context=f"CAE_Verification_{target_cfg}",
            cfg=target_cfg,
            t_from=t_from,
            t_to=t_to,
            recorded_at=recorded_at,
            provenance={
                "pkg_id": pkg.pkg_id,
                "solver_ver": pkg.solver_ver,
                "mesh_fingerprint": pkg.mesh_fingerprint,
                "bc_hash": pkg.bc_hash,
                "input_snapshot_hash": pkg.input_snapshot_hash,
            },
            authority_holder=signer_id or "FAULT_INJECTED_UNSIGNED",
            is_human_authority=signer_is_human,
            status="ACTIVE",
            supersedes=supersedes_aid,
        )
        self._validate_and_commit_assertion(asn, ledger=ledger, _capability=self.__calc_capability)
        return {
            "promoted": True,
            "decision": "SUPPORTED_AND_AUTHORIZED_CALCULATED_ASSERTION",
            "kleene_verdict": kleene_verdict,
            "failed_gates": [],
            "gates": gates,
            "ax08_gate_mapping": _thaw_value(PROTOTYPE_TO_AX08_GATE_MAP),
            "aid": new_aid,
            "pkg_status": pkg.status,
        }

    def query_historical_replay(
        self,
        ueo_id: str,
        prop: str,
        cfg: str,
        t_valid: int,
        t_as_of: int,
        allow_prospective: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        双时态历史回放查询：基于 (cfg, t_valid, t_as_of) 截面返回当时有效的断言（深拷贝隔离），
        包含已被事后取代的历史记录。
        D-M9 (C-08) + R2-M6/M7 边界明确：
          - 默认 allow_prospective=False（严格历史回放语义）：要求 t_valid <= t_as_of；
          - 仅当调用方显式指定 allow_prospective=True（未来规划视图）时，允许 t_valid > t_as_of；
          - 每条返回记录均为全新深拷贝，外部修改绝不影响账本。
        """
        if not allow_prospective and t_valid > t_as_of:
            return []
        hits: List[Dict[str, Any]] = []
        for a in self._assertions.values():
            if (
                a.ueo_id == ueo_id
                and a.prop == prop
                and a.cfg == cfg
                and a.t_from <= t_valid < a.t_to
                and a.recorded_at <= t_as_of
                and not a.deleted
                and not a.is_false
                and a.historically_queryable
            ):
                hits.append(a.to_dict())
        return hits

    @staticmethod
    def propagate_change_path_level(start_node: str, edges: List[ImpactEdge]) -> Dict[str, Any]:
        """
        DIS-L1-001 路径级影响传播算子：
          - R_sigma: 忽略 StopRule 的图可达节点集合（不含起点）
          - P_sigma: 至少存在一条全前缀均满足 typed & ruled & ¬stopped 的有效路径可达的节点集合
          - 单条路径被 StopRule 阻断仅否定该条路径贡献，绝不抹除经另一并行有效路径可达的下游节点。
        """
        adj_all: Dict[str, List[ImpactEdge]] = {}
        adj_valid: Dict[str, List[ImpactEdge]] = {}
        for e in edges:
            adj_all.setdefault(e.src, []).append(e)
            if e.typed and e.ruled and not e.stopped:
                adj_valid.setdefault(e.src, []).append(e)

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

        r_sigma = sorted(bfs(adj_all))
        p_sigma = sorted(bfs(adj_valid))
        stopped_edges = [e.edge_id for e in edges if e.stopped]
        return {
            "start_node": start_node,
            "R_sigma_reachable": r_sigma,
            "P_sigma_potential_impact": p_sigma,
            "stopped_edges": stopped_edges,
            "subset_invariant_P_subseteq_R": set(p_sigma).issubset(set(r_sigma)),
        }


def run_all_scenarios(fault_inject: bool = False) -> Tuple[bool, Dict[str, Any]]:
    cp = UEOTSemanticControlPlane(fault_inject_skip_human_signoff=fault_inject)

    # 注册权威主体（D-M8 + R2-H4/M4 不可变注册）
    cp.register_actor(Actor("ACTOR_HumanChiefEngineer", "HUMAN_GOVERNED_AUTHORITY", "ChiefEngineer"))
    cp.register_actor(Actor("ACTOR_CAE_SOLVER_BOT", "AI_OR_TOOL", "ThermalHydraulicsSolverBot"))

    # 注册基础 UEO：功能位置 FP_001 与物理实例 UEO_SSC_001
    cp.register_ueo(UEO("FP_001", "FUNCTIONAL_POSITION", "PumpPosition", "SafetyInjectionPosition", "SafetyInjectionFunction"))
    cp.register_ueo(UEO("UEO_SSC_001", "PHYSICAL_INSTANCE", "CentrifugalPump", "SafetyInjectionPumpRole", "SafetyInjectionFunction"))

    scenarios: Dict[str, Any] = {}
    all_passed = True

    # ------------------------------------------------------------------
    # SC-01：合法多粒度映射（2D 单符号 <-> 3D 4零件装配体 <-> CAE 集总节点）
    # ------------------------------------------------------------------
    cp.register_rep(Representation("REP_2D_PID_PUMP_001", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_BL_03", {"rated_flow": 500, "dn": 200}, "pid://bl03/pump_001"))
    for idx, part in enumerate(["CASING", "IMPELLER", "MOTOR", "BASEPLATE"], start=1):
        cp.register_rep(Representation(f"REP_3D_CAD_PART_0{idx}_{part}", "REP_3D_GEOMETRY", "UEO_SSC_001", "CFG_BL_03", {"rated_flow": 500, "dn": 200}, f"cad://bl03/part_{idx}"))
    cp.register_rep(Representation("REP_CAE_LUMPED_PUMP_001", "REP_CAE_MODEL", "UEO_SSC_001", "CFG_BL_03", {"rated_flow": 500, "dn": 200}, "cae://bl03/node_001"))

    cp.register_gran_map(
        GranularityMapping(
            mid="GM_2D_TO_3D_BL03",
            src_reps=("REP_2D_PID_PUMP_001",),
            dst_reps=("REP_3D_CAD_PART_01_CASING", "REP_3D_CAD_PART_02_IMPELLER", "REP_3D_CAD_PART_03_MOTOR", "REP_3D_CAD_PART_04_BASEPLATE"),
            cardinality="1:N",
            ueo_scope="UEO_SSC_001",
            invariant_params=("rated_flow", "dn"),
            cfg="CFG_BL_03",
            approved=True,
            authority_ref="ACTOR_HumanChiefEngineer",
        )
    )
    cp.register_gran_map(
        GranularityMapping(
            mid="GM_3D_TO_CAE_BL03",
            src_reps=("REP_3D_CAD_PART_01_CASING", "REP_3D_CAD_PART_02_IMPELLER", "REP_3D_CAD_PART_03_MOTOR", "REP_3D_CAD_PART_04_BASEPLATE"),
            dst_reps=("REP_CAE_LUMPED_PUMP_001",),
            cardinality="N:1",
            ueo_scope="UEO_SSC_001",
            invariant_params=("rated_flow", "dn"),
            cfg="CFG_BL_03",
            approved=True,
            authority_ref="ACTOR_HumanChiefEngineer",
        )
    )
    sc01_res = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_BL_03", ["rated_flow", "dn"])
    sc01_ok = sc01_res["status"] == "CONSISTENT" and sc01_res["reason"] == "VALID_GRANULARITY_ABSTRACTION"
    scenarios["SC-01"] = {"title": "合法多粒度映射(1:4聚合+4:1集总)零误报", "expected": "CONSISTENT", "actual": sc01_res, "passed": sc01_ok}
    all_passed = all_passed and sc01_ok

    # 冻结 BL-03 快照并写入合法历史 CAE 计算断言（供 SC-04 与 SC-06 使用）
    snap_bl03 = cp.freeze_cfg_snapshot("CFG_BL_03", {"rated_flow": 500, "dn": 200})
    pkg_bl03 = CAEPackage(
        pkg_id="CAE_PKG_BL03",
        rep_cae_id="REP_CAE_LUMPED_PUMP_001",
        ueo_id="UEO_SSC_001",
        prop="rated_flow_margin",
        calc_value=505.0,
        unit="m3/h",
        target_cfg="CFG_BL_03",
        input_snapshot_hash=snap_bl03,
        solver_ver="ThermalHydraulicsSolver-4.2",
        mesh_fingerprint="sha256:mesh_bl03_v1",
        bc_hash="sha256:bc_bl03_500",
        converged=True,
        margin_ok=True,
    )
    cp.register_cae_package(pkg_bl03)
    bl03_promo = cp.promote_cae_output(
        pkg=pkg_bl03,
        target_cfg="CFG_BL_03",
        t_valid=10,
        signer_id="ACTOR_HumanChiefEngineer",
        signer_is_human=True,
        new_aid="ASN_CAE_BL03_CALC",
        t_from=0,
        t_to=20,
        recorded_at=5,
        ledger="historical",
    )
    assert bl03_promo["promoted"], "Setup BL-03 historical CAE assertion failed"
    hist_ledger_hash_before = stable_hash(cp.historical_ledger)

    # ------------------------------------------------------------------
    # SC-02：2D/3D 关键设计参数失配（2D 升级至 510，3D 仍停留在 500 -> BLOCK_SET）
    # ------------------------------------------------------------------
    cp.register_rep(Representation("REP_2D_PID_PUMP_BL04", "REP_2D_TOPOLOGY", "UEO_SSC_001", "CFG_BL_04", {"rated_flow": 510, "dn": 200}, "pid://bl04/pump_001"))
    cp.register_rep(Representation("REP_3D_CAD_PUMP_BL04_STALE", "REP_3D_GEOMETRY", "UEO_SSC_001", "CFG_BL_04", {"rated_flow": 500, "dn": 200}, "cad://bl04/pump_stale"))
    cp.register_gran_map(
        GranularityMapping(
            mid="GM_2D_TO_3D_BL04_1TO1",
            src_reps=("REP_2D_PID_PUMP_BL04",),
            dst_reps=("REP_3D_CAD_PUMP_BL04_STALE",),
            cardinality="1:1",
            ueo_scope="UEO_SSC_001",
            invariant_params=("rated_flow", "dn"),
            cfg="CFG_BL_04",
            approved=True,
            authority_ref="ACTOR_HumanChiefEngineer",
        )
    )
    sc02_res = cp.check_2d3d_cae_consistency("UEO_SSC_001", "CFG_BL_04", ["rated_flow", "dn"])
    sc02_ok = sc02_res["status"] == "BLOCK_SET" and sc02_res["reason"] == "CROSS_REP_MISMATCH"
    scenarios["SC-02"] = {"title": "2D/3D关键参数失配(510 vs 500)进入BLOCK_SET阻断", "expected": "BLOCK_SET", "actual": sc02_res, "passed": sc02_ok}
    all_passed = all_passed and sc02_ok

    # 注册 BL-04 CAE 表示并冻结 BL-04 快照，准备 CAE 场景（不原地篡改旧 Representation）
    cp.register_rep(Representation("REP_CAE_LUMPED_PUMP_BL04", "REP_CAE_MODEL", "UEO_SSC_001", "CFG_BL_04", {"rated_flow": 510, "dn": 200}, "cae://bl04/node_001"))
    snap_bl04 = cp.freeze_cfg_snapshot("CFG_BL_04", {"rated_flow": 510, "dn": 200})

    # ------------------------------------------------------------------
    # SC-03：CAE 未签核 ToolOutput 阻断（无人类签核试图直接升格 -> REJECT）
    # ------------------------------------------------------------------
    pkg_bl04_unsigned = CAEPackage(
        pkg_id="CAE_PKG_BL04_UNSIGNED",
        rep_cae_id="REP_CAE_LUMPED_PUMP_BL04",
        ueo_id="UEO_SSC_001",
        prop="rated_flow_margin",
        calc_value=516.0,
        unit="m3/h",
        target_cfg="CFG_BL_04",
        input_snapshot_hash=snap_bl04,
        solver_ver="ThermalHydraulicsSolver-4.2",
        mesh_fingerprint="sha256:mesh_bl04_v2",
        bc_hash="sha256:bc_bl04_510",
        converged=True,
        margin_ok=True,
    )
    cp.register_cae_package(pkg_bl04_unsigned)
    sc03_res = cp.promote_cae_output(
        pkg=pkg_bl04_unsigned,
        target_cfg="CFG_BL_04",
        t_valid=25,
        signer_id="ACTOR_CAE_SOLVER_BOT",
        signer_is_human=False,
        new_aid="ASN_CAE_BL04_ILLEGAL",
        t_from=20,
        t_to=40,
        recorded_at=22,
        ledger="recalc",
    )
    sc03_ok = (not sc03_res["promoted"]) and ("A_human_authority" in sc03_res["failed_gates"])
    scenarios["SC-03"] = {"title": "CAE未签核ToolOutput被AX-12人类权威门控严格拒绝", "expected": "REJECT(A_human_authority)", "actual": sc03_res, "passed": sc03_ok}
    all_passed = all_passed and sc03_ok

    # ------------------------------------------------------------------
    # SC-04：CAE 输入快照过期失效（BL-03 快照计算结果试图用于 BL-04 确认 -> REJECT + 历史保留）
    # ------------------------------------------------------------------
    sc04_res = cp.promote_cae_output(
        pkg=pkg_bl03,
        target_cfg="CFG_BL_04",
        t_valid=25,
        signer_id="ACTOR_HumanChiefEngineer",
        signer_is_human=True,
        new_aid="ASN_CAE_STALE_REUSE",
        t_from=20,
        t_to=40,
        recorded_at=23,
        ledger="recalc",
    )
    # 同时验证 BL-03 历史断言可标记 SUPERSEDED 但不删除、不置假、历史截面仍可回放
    cp.supersede_assertion("ASN_CAE_BL03_CALC", reason="Upstream baseline upgraded to CFG_BL_04", ledger="recalc")
    old_asn = cp.assertions["ASN_CAE_BL03_CALC"]
    replay_hits = cp.query_historical_replay("UEO_SSC_001", "rated_flow_margin", "CFG_BL_03", t_valid=10, t_as_of=15)
    sc04_ok = (
        (not sc04_res["promoted"])
        and ("B_baseline_snapshot" in sc04_res["failed_gates"])
        and (pkg_bl03.status == "STALE_INPUT")
        and (old_asn.status == "SUPERSEDED")
        and (not old_asn.deleted)
        and (not old_asn.is_false)
        and old_asn.historically_queryable
        and len(replay_hits) == 1
    )
    scenarios["SC-04"] = {
        "title": "CAE过期输入快照(BL-03->BL-04)被拒且旧断言SUPERSEDED保留历史可查",
        "expected": "REJECT(B_baseline_snapshot) + STALE_INPUT + HISTORICAL_REPLAY_OK",
        "actual": {
            "gate_result": sc04_res,
            "old_assertion_state": {
                "aid": old_asn.aid,
                "status": old_asn.status,
                "deleted": old_asn.deleted,
                "is_false": old_asn.is_false,
                "historically_queryable": old_asn.historically_queryable,
            },
            "historical_replay_count": len(replay_hits),
        },
        "passed": sc04_ok,
    }
    all_passed = all_passed and sc04_ok

    # ------------------------------------------------------------------
    # SC-05：合法人类签核升格与设计-计算闭环（BL-04 锁定快照 + 人类签核 -> 8路门控全T）
    # ------------------------------------------------------------------
    pkg_bl04_valid = CAEPackage(
        pkg_id="CAE_PKG_BL04_VALID",
        rep_cae_id="REP_CAE_LUMPED_PUMP_BL04",
        ueo_id="UEO_SSC_001",
        prop="rated_flow_margin",
        calc_value=516.0,
        unit="m3/h",
        target_cfg="CFG_BL_04",
        input_snapshot_hash=snap_bl04,
        solver_ver="ThermalHydraulicsSolver-4.2",
        mesh_fingerprint="sha256:mesh_bl04_v2",
        bc_hash="sha256:bc_bl04_510",
        converged=True,
        margin_ok=True,
    )
    cp.register_cae_package(pkg_bl04_valid)
    sc05_res = cp.promote_cae_output(
        pkg=pkg_bl04_valid,
        target_cfg="CFG_BL_04",
        t_valid=25,
        signer_id="ACTOR_HumanChiefEngineer",
        signer_is_human=True,
        new_aid="ASN_CAE_BL04_CALC",
        t_from=20,
        t_to=40,
        recorded_at=24,
        supersedes_aid="ASN_CAE_BL03_CALC",
        ledger="recalc",
    )
    sc05_ok = sc05_res["promoted"] and sc05_res["kleene_verdict"] == "T" and len(sc05_res["failed_gates"]) == 0
    scenarios["SC-05"] = {"title": "BL-04锁定快照重算+人类签核合法升格为Calculated断言(8路全T)", "expected": "PROMOTED(8-way T)", "actual": sc05_res, "passed": sc05_ok}
    all_passed = all_passed and sc05_ok

    # ------------------------------------------------------------------
    # SC-06：跨 2D->3D->CAE 菱形并行变更传播（DIS-L1-001）+ 历史账本零污染
    # ------------------------------------------------------------------
    diamond_edges = [
        ImpactEdge("E1_2D_TO_3D_ENV", "NODE_2D_PID_CHANGE", "NODE_3D_GEOM_ENVELOPE", "DRIVES_GEOM", typed=True, ruled=True, stopped=False),
        ImpactEdge("E2_3D_ENV_TO_CAE", "NODE_3D_GEOM_ENVELOPE", "NODE_CAE_STRESS_CHECK", "BOUNDS_MESH", typed=True, ruled=True, stopped=True, reason="3D外包络裕量充足命中StopRule"),
        ImpactEdge("E3_2D_TO_PROC_BC", "NODE_2D_PID_CHANGE", "NODE_PROC_BOUNDARY", "DRIVES_FLOW_BC", typed=True, ruled=True, stopped=False),
        ImpactEdge("E4_PROC_BC_TO_CAE", "NODE_PROC_BOUNDARY", "NODE_CAE_STRESS_CHECK", "FEEDS_SOLVER_BC", typed=True, ruled=True, stopped=False),
    ]
    sc06_prop = cp.propagate_change_path_level("NODE_2D_PID_CHANGE", diamond_edges)
    hist_ledger_hash_after = stable_hash(cp.historical_ledger)
    hist_untouched = hist_ledger_hash_before == hist_ledger_hash_after
    sc06_ok = (
        ("NODE_CAE_STRESS_CHECK" in sc06_prop["P_sigma_potential_impact"])
        and sc06_prop["subset_invariant_P_subseteq_R"]
        and hist_untouched
        and len(cp.recalc_ledger) > 0
    )
    scenarios["SC-06"] = {
        "title": "跨2D->3D->CAE菱形并行变更传播(DIS-L1-001)保活下游重算且双账本零污染",
        "expected": "NODE_CAE_STRESS_CHECK in P_sigma + historical_ledger_untouched",
        "actual": {
            "propagation": sc06_prop,
            "historical_ledger_hash_before": hist_ledger_hash_before,
            "historical_ledger_hash_after": hist_ledger_hash_after,
            "historical_ledger_untouched": hist_untouched,
            "recalc_ledger_entries": len(cp.recalc_ledger),
        },
        "passed": sc06_ok,
    }
    all_passed = all_passed and sc06_ok

    summary = {
        "document_id": "UEOT-DATA-BASE-2D3D-CAE-PROTOTYPE-R3-20261216",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "fault_inject_mode": fault_inject,
        "redlines": REDLINES,
        "total_scenarios": len(scenarios),
        "passed_scenarios": sum(1 for s in scenarios.values() if s["passed"]),
        "overall_status": "SYNTHETIC_PROTOTYPE_ALL_6_SCENARIOS_MATCHED" if all_passed else "FAILED",
        "scenarios": scenarios,
    }
    return all_passed, summary


def main() -> int:
    parser = argparse.ArgumentParser(description="UEOT 2D/3D/CAE 一体化合成参考原型（R3 不可变冻结加固版）")
    parser.add_argument("--json", dest="json_out", help="输出结构化 JSON 结果文件路径")
    parser.add_argument("--fault-inject", action="store_true", help="开启故障注入（故意绕过人类签核门控，预期以退出码 1 失败）")
    args = parser.parse_args()

    all_passed, summary = run_all_scenarios(fault_inject=args.fault_inject)

    print(f"[UEOT-2D3D-CAE-PROTOTYPE-R3] Evidence Tag: {EVIDENCE_TAG}")
    print(f"[UEOT-2D3D-CAE-PROTOTYPE-R3] Fault Inject: {args.fault_inject}")
    for sc_id, sc in summary["scenarios"].items():
        status_str = "PASS" if sc["passed"] else "FAIL"
        print(f"  - {sc_id}: [{status_str}] {sc['title']}")

    if args.json_out:
        out_path = Path(args.json_out)
        out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"[UEOT-2D3D-CAE-PROTOTYPE-R3] JSON written to: {out_path}")

    if not all_passed:
        print("[UEOT-2D3D-CAE-PROTOTYPE-R3] ASSERTION FAILED (expected under --fault-inject). Exiting with code 1.", file=sys.stderr)
        return 1

    print(f"[UEOT-2D3D-CAE-PROTOTYPE-R3] Overall: {summary['overall_status']} ({summary['passed_scenarios']}/{summary['total_scenarios']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
