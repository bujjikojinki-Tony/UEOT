# UEOT-V1.1-EXT Lean 4 (R3) ↔ Z3 5.5.0 (R3) 结构翻译对应表

- **对应基线（Lean 4 侧）**：`UEOT-LEAN4-FORMALIZATION-R3/`（Lean 4.37.0 / Lake 5.0.0，纯标准库，32 条已审计无界定理）
- **对应基线（Z3 侧）**：`UEOT-DATA-BASE-2D3D-CAE-R3/run_2d3d_cae_z3_check.py`（Z3 5.5.0，12 条核心公理 `AX-01..12` + 7 条扩展公理 `EXT-01..07` + 9 项违例查询 `V-01..09`，静态源码核对；本轮未重跑 Z3）
- **跨工具双射声明**：**`Lean_Z3_Bijection = NOT_MECHANIZED`**
- **状态标签**：`LEAN4_R3_TRANSLATION_MAP_DRAFTED_PENDING_SUNNY_AUDIT`（不自标 `CLOSED`）

---

## 0. 诚实边界与强制硬红线声明

1. **非机械双射声明（`Lean_Z3_Bijection = NOT_MECHANIZED`）**：
   - 本文件为**人工逐项核对的结构对应规范（Manual Structural Correspondence Specification）**，用于明确 Lean 4 无界类型论证明与 Z3 有限域一阶 SMT 校验之间的语义映射与结构差异；
   - 本文件**不构成**机械化的跨工具翻译双射证明（不存在 Lean 4 → SMT-LIB2 自动语义保持抽取器，亦不存在 Z3 → Lean 4 自动证明重构器）。
2. **强制硬红线（零放宽）**：
   - `UEOT-V1.0 = READ_ONLY`、`Baseline Update = NO_GO`、`MAJOR_REVISION / NO_GO`、`theory_PASS = 0`、`Industrial Validation = NOT_RUN`、`CL-010a / CL-010b = UNPROVEN`、`global_originality_claim = NOT_CLAIMED`；
   - 两套形式化工程仅共同提供候选扩展公理系统 `UEOT-V1.1-EXT` 的数学内部一致性与推导性质证据，不构成真实核电工业现场验证。

---

## 一、类型 / Sort 结构对照表

| Z3 5.5.0 R3 Sort（有限枚举 / 内置） | Lean 4.37.0 R3 类型（无界多态 / 归纳 / 结构体） | 对应关系与结构差异说明 |
|---|---|---|
| `Entity`（16 元素 `EnumSort`：含 UEO、FP、Type、Role、Func、Rep、Proj、ID、Actor、ToolOutput） | 多态类型参数 `UEO : Type`、`Rep : Type`、`Actor : Type` + `ActorRecord ActorId` + `Representation UEO Rep Cfg` | **无界多态 vs 单一有限域**：Z3 将所有本体对象压入单一 `Entity` 有限枚举并用一元谓词区分类别；Lean 4 以独立多态类型参数在类型层分离对象角色 |
| `is_rep_2d / is_rep_3d / is_rep_cae`（`Entity → Bool`） | `inductive RepClass \| rep2D \| rep3D \| repCAE`（`UEOT/Core.lean`） | **`L4-L3` 差异**：Z3 为三个独立一阶谓词外加 `EXT-01` 互斥公理（可留一法消融）；Lean 4 由归纳和类型构造子互斥性在类型系统层直接保证 |
| `Config`（2 元素 `EnumSort`：`CFG_BL_03, CFG_BL_04`） | 多态类型参数 `Cfg : Type` | Lean 4 对任意配置域全称成立 |
| `Snapshot`（2 元素 `EnumSort`：`SNAP_BL_03, SNAP_BL_04`） | 多态类型参数 `Hash : Type` | Lean 4 对任意快照哈希域全称成立 |
| `ValueRole`（4 元素 `EnumSort`：`VR_REQUIRED..VR_TESTED`） | `inductive ValueRole \| required \| design \| calculated \| tested` | 四构造子一一对应 |
| `LifecycleStatus`（2 元素 `EnumSort`：`ST_ACTIVE, ST_SUPERSEDED`）+ 独立谓词 `asn_deleted : Assertion → Bool` | `inductive AssertionStatus \| active \| superseded \| deleted`（`L4-R2-L1`）+ `LedgerEntry.deleted : Bool` | **`L4-R2-L1` 升级差异**：Lean 4 R3 将 `AssertionStatus` 扩展为三构造子，证明即使 `deleted = false`，`status = .deleted` 亦不可历史查询；Z3 仍为二构造子 `LifecycleStatus` 配合独立布尔标志 `asn_deleted` |
| `Assertion`（3 元素 `EnumSort`） | `AssertionCore` / `BitemporalAssertion` / `LedgerEntry` + `HistoricalLedger` | Lean 4 额外建模双时态 `recordedAt` 与无界历史账本 `HistoricalLedger` |
| `CAEPackage`（2 元素 `EnumSort`） | `CAEPackageCore` + `PromotionRequest` | Lean 4 将升格上下文打包为任意类型的 `PromotionRequest` |
| `DecisionContext`（2 元素 `EnumSort`）+ 8 个布尔门控 `g1..g8` | `Kleene3`（`T \| F \| U`）+ `req.gates : List Kleene3`（`req.gates ≠ []`） | **`D-M10` 差异**：Z3 编码二值抽象 8 门控合取格；Lean 4 编码任意非空长度的强 Kleene 三值门控向量（含 `U` 阻断与 `L4-L1` 非空约束） |
| `ThreadStep`（2 元素 `EnumSort`，用于 `AX-10`） | *未在 Lean 4 单独建模* | 仅 Z3 侧覆盖 `AX-10`（数字主线步骤锚定 UEO） |
| `RelEdge`（4 元素 `EnumSort` 菱形边） | `ImpactGraph V`（任意 `V : Type` 上的 `edge / typedEdge / confirmedEdge / stopped / stopEdge`） | **`D-M12` + `L4-M1` 差异**：Z3 仅编码 4 节点有限菱形图边级止损实例；Lean 4 推广至任意无界有向图并同时覆盖顶点级与边级全前缀止损 |
| `GranMap`（2 元素 `EnumSort`）+ `Cardinality`（3 元素 `EnumSort`） | `structure GranMap UEO Rep Cfg PropKey ActorId` + `inductive Cardinality \| oneToOne \| oneToMany \| manyToOne` | Z3 以有限域特征函数 `gm_has_src/gm_has_dst` + `z3.Sum` 计数；Lean 4 以任意长度列表 `srcReps/dstReps : List Rep` + `List.length` |
| `Int` / `Bool` | `Int` / `Nat` / `Bool` / `Prop` + `HalfOpenInterval` | Lean 4 将 `[tFrom, tTo)` 封装为携带 `tFrom < tTo` 证明项的依赖结构体 `HalfOpenInterval` |

---

## 二、核心函数与谓词对照表

| 领域 | Z3 5.5.0 R3 符号 | Lean 4.37.0 R3 符号 | 对应说明 |
|---|---|---|---|
| 表示与锚定 | `is_rep_2d(x), is_rep_3d(x), is_rep_cae(x)`, `anchor_ueo(x)`, `rep_cfg(x)` | `classOf : Rep → RepClass`, `anchorOf : Rep → UEO`, `cfgOf : Rep → Cfg`, `Representation` | 结构对应；`L4-L3` 类型层互斥 |
| 参数一致性 | `rep_param_flow(r)`, `cross_rep_blocked(u, c)` | `paramVal : Rep → PropKey → Option Val`, `HasParamMismatch`, `InEffectiveParams`, `ValidConsistencyJudgment` | Lean 4 推广至任意参数键 `PropKey`、任意值类型 `Val`，并显式覆盖 `none` 缺失值阻断（`L4-L2`） |
| 跨粒度映射 | `gm_has_src(m, r)`, `gm_has_dst(m, r)`, `src_count(m)`, `dst_count(m)`, `gm_ueo_scope(m)`, `gm_cfg(m)`, `gm_card(m)`, `gm_approved(m)`, `gm_authority(m)` | `GranMap.srcReps`, `GranMap.dstReps`, `Cardinality.satisfies`, `ListsDisjoint`, `GranMap.ueoScope`, `GranMap.cfg`, `GranMap.approved`, `GranMap.authority : ActorRecord ActorId`, `ValidGranMap` | 结构对应；Lean 4 增加 `src/dst` 跨表示类约束（`classOf rs ≠ classOf rd`）与无界列表长度 |
| 权威治理 | `is_human_governed_authority(x)`, `is_ai_or_tool(x)`, `has_engineering_authority(x)` | `ActorType`（`humanGoverned \| aiAssistant \| caeTool \| externalSystem`）, `ActorRecord` | Lean 4 要求 `signerType = .humanGoverned` 与 `gm.authority.actorType = .humanGoverned` |
| CAE 升格 | `pkg_rep_cae(p)`, `pkg_target_cfg(p)`, `pkg_input_snap(p)`, `active_cfg_snap(c)`, `pkg_snapshot_valid(p, c)`, `pkg_evidence_closed(p)`, `pkg_margin_ok(p)`, `promoted_to_calc(p, a, c)` | `CAEPackageCore`, `ValidCAEPromotionBinding`, `PromotionRequest`, `CanPromoteCalculated`, `evaluatePromotion`, `PromotionOutcome` | Lean 4 额外证明操作求值器 `evaluatePromotion` 与规范谓词 `CanPromoteCalculated` 的充要等价及 `ncrDegraded` 裕量降级分支 |
| 双时态与历史账本 | `asn_t_from(a)`, `asn_t_to(a)`, `applicable_pred(a, c, t)`, `asn_status(a)`, `asn_deleted(a)`, `asn_is_false(a)`, `asn_historically_queryable(a)` | `HalfOpenInterval`, `VisibleAt`, `LedgerNonOverlapping`, `CanAppendActive`, `LedgerEntry.sameHistoricalCore`, `LedgerEntry.historicallyQueryable`, `HistoricalLedger`, `LegalLedgerTransition`（`supersede` / `recalc`） | Lean 4 R3 新增三构造子 `AssertionStatus.deleted` 排除退化，并显式建模有限步迁移；Z3 的 `asn_is_false` 在 Lean 4 中通过 `sameHistoricalCore`（历史核心值不变）与 `VisibleAt` 保持来体现 |
| 变更影响传播 | `edge_reachable`, `edge_typed`, `edge_ruled`, `edge_stopped`, `potential_impact_edge`, `confirmed_impact_edge`, `cae_node_in_potential_impact` | `ImpactGraph V`, `Reachable` (`R_σ`), `PotentialImpact` (`P_σ`), `ConfirmedImpact` (`C_σ`), `TypedPath`, `UnblockedTypedPath`, `withAdditionalStop`, `withAdditionalStopEdge` | Lean 4 将有限 4 边菱形图推广至无界有向图全前缀顶点+边级止损语义 |

---

## 三、公理体系对照表（`AX-01..12` 与 `EXT-01..07`）

| 公理编号 | Z3 5.5.0 R3 编码范围 | Lean 4.37.0 R3 对应项 | 覆盖状态与结构差异 |
|---|---|---|---|
| `AX-01..05`, `AX-10` | 实体本体论分划（UEO/ID/FP/Type/Role/Func/Rep/Proj 互斥、锚定与 `ThreadStep`） | 未以一阶分划公理重复编码；核心角色通过多态类型参数 `UEO/Rep/Cfg/Actor` 分离 | **仅 Z3 侧显式覆盖**（Lean 4 聚焦无界扩展性质与代数不变式） |
| `AX-06` | 半开区间 `t_from < t_to` 与 `applicable_pred(a, c, t)` | `HalfOpenInterval.valid_bounds`、`VisibleAt`、`thm_bitemporal_no_lookahead`、`thm_active_non_overlap`（`D-H5`） | Lean 4 额外覆盖双时态无前瞻（`t_as_of < recordedAt`）与同键 `ACTIVE` 不重叠 |
| `AX-07` & `AX-12` | 断言资质与 AI/Tool 无工程权威、非人类不可签批 | `ActorType`、`ActorRecord`、`thm_ext05_promotion_requires_human_and_fresh_snapshot`、`thm_l4l4_granmap_requires_human_authority` | 纵深对应；Lean 4 在升格与 `GranMap` 两个入口同时强制 `humanGoverned` |
| `AX-08` | 8 门控二值合取 `acceptable(a, d)` | `Kleene3.andK`、`andKList`、`thm_kleene_*`（7 条）、`thm_dl5_unknown_gate_blocks_promotion`、`thm_l4l1_empty_gates_rejected` | **`D-M10` 分层对应**：抽象 8 门控二值格 vs 任意长度非空强 Kleene 三值门控向量 |
| `AX-09` | `ST_SUPERSEDED → ¬deleted ∧ ¬is_false ∧ historically_queryable` | `AssertionStatus`（三构造子）、`HistoricalLedger`、`LegalLedgerTransition`、`thm_l4r2l1_deleted_not_queryable`、`thm_ax09_supersede_preserves_history`、`thm_v05_no_historical_deletion` | **`L4-M2` + `L4-R2-L1`**：Lean 4 R3 将静态公理升级为任意有限步 `supersede`/`recalc` 迁移的归纳定理，并排除二构造子退化 |
| `AX-11` | 单边 `confirmed ⊆ potential ⊆ (reachable ∧ typed ∧ ruled ∧ ¬stopped)` | `thm_confirmed_subset_potential`、`thm_potential_subset_reachable` | Lean 4 推广至无界有向图路径级传递闭包 `C_σ ⊆ P_σ ⊆ R_σ` |
| `EXT-01` | `is_rep_2d/3d/cae` 归属与两两互斥 | `RepClass`、`thm_ext01_rep_class_disjoint`、`thm_ext01_representation_record_disjoint` | **`L4-L3`**：Z3 一阶可消融公理 vs Lean 4 归纳和类型构造子互斥 |
| `EXT-02` | `promoted_to_calc(p, a, c) → asn_subject(a) == anchor_ueo(pkg_rep_cae(p))` | `ValidCAEPromotionBinding`、`thm_ext02_no_cross_object_replay`、`thm_ext02_promoted_subject_matches_package` | 语义一致，Lean 4 推广至任意类型域 |
| `EXT-03` | 2D/3D 同 UEO 同配置参数不等触发 `cross_rep_blocked` | `InEffectiveParams`、`HasParamMismatch`、`ValidConsistencyJudgment`、`thm_ext03_mismatch_forces_block`、`thm_l4l2_missing_param_blocks` | Lean 4 推广至任意 `invariantParams` 与 `requestedParams` 子集，并补齐 `none` 缺失值阻断（`L4-L2`） |
| `EXT-04` | `is_rep_cae(pkg_rep_cae(p))` 与 `pkg_snapshot_valid(p, c)` 定义 | `CanPromoteCalculated`、`evaluatePromotion`、`thm_ext05_promotion_requires_human_and_fresh_snapshot` | 语义一致，Lean 4 推广至任意配置与哈希类型 |
| `EXT-05` | 升格门控（快照新鲜、证据闭包、裕量、Calculated、人类签核） | `CanPromoteCalculated`、`thm_ext05_promotion_requires_human_and_fresh_snapshot`、`thm_dl4_margin_fail_blocks_calculated`、`thm_dl5_unknown_gate_blocks_promotion`、`thm_l4l1_empty_gates_rejected` | Lean 4 额外形式化裕量不足降级 `ncrDegraded` 与空门控拒绝 |
| `EXT-06` | 4 节点有限菱形图 `cae_node_in_potential_impact == (path_a ∨ path_b)` | `thm_parallel_bypass_preserved`、`thm_parallel_bypass_preserved_edge`、`thm_cut_set_blocks_impact`、`thm_stop_endpoint_blocks_propagation`、`thm_stopped_edge_blocks_propagation` | **`D-M12` + `L4-M1`**：Z3 为有限 4 节点实例见证；Lean 4 为无界一般有向图顶点+边级全前缀止损与割集完备性定理 |
| `EXT-07` | 有限域 `gm_has_src/gm_has_dst` 非空、互不相交、`1:1/1:N/N:1` 基数、锚定、人类签批与不变量阻断 | `GranMap.WellFormed`（`ValidGranMap`）、`thm_ext07_cardinality_soundness`、`thm_l4l4_granmap_requires_human_authority`、`thm_ext03_mismatch_forces_block`、`thm_l4l2_missing_param_blocks` | **`D-M11` + `L4-L4`**：Lean 4 推广至任意长度列表，无有限域基数上限 |

---

## 四、Z3 检查项（`Joint Consistency` + `V-01..V-09`）与 Lean 4 R3 全部 32 条定理对照表

| # | Lean 4.37.0 R3 定理名 | 所属模块 | 对应 Z3 5.5.0 R3 检查项 | 对应类型 |
|---|---|---|---|---|
| 1 | `UEOT.thm_ext01_rep_class_disjoint` | `UEOT/Core.lean` | `V-01`（`EXT-01`） | 结构对应（`L4-L3` 类型层） |
| 2 | `UEOT.thm_ext01_representation_record_disjoint` | `UEOT/Core.lean` | `V-01`（`EXT-01`） | 结构对应（`L4-L3` 类型层） |
| 3 | `UEOT.thm_ext02_no_cross_object_replay` | `UEOT/Core.lean` | `V-08`（`EXT-02`） | 无界推广 |
| 4 | `UEOT.thm_ext02_promoted_subject_matches_package` | `UEOT/Core.lean` | `V-08`（`EXT-02`） | 无界推广推论 |
| 5 | `UEOT.thm_ext07_cardinality_soundness` | `UEOT/GranMap.lean` | `V-07`, `V-09`（`EXT-07`） | 无界推广 |
| 6 | `UEOT.thm_l4l4_granmap_requires_human_authority` | `UEOT/GranMap.lean` | `V-07`（`EXT-07` 权威项） | 无界推广（`L4-L4`） |
| 7 | `UEOT.thm_ext03_mismatch_forces_block` | `UEOT/GranMap.lean` | `V-02`, `V-07`（`EXT-03`/`EXT-07`） | 无界推广 |
| 8 | `UEOT.thm_l4l2_missing_param_blocks` | `UEOT/GranMap.lean` | `V-02`, `V-07`（扩展：缺测 `none` 阻断） | Lean 4 强化覆盖（`L4-L2`） |
| 9 | `UEOT.Kleene3.thm_kleene_and_comm` | `UEOT/Promotion.lean` | `AX-08`（强 Kleene 代数基础） | Lean 4 代数引理 |
| 10 | `UEOT.Kleene3.thm_kleene_and_assoc` | `UEOT/Promotion.lean` | `AX-08`（强 Kleene 代数基础） | Lean 4 代数引理 |
| 11 | `UEOT.Kleene3.thm_kleene_and_false_dom_left` | `UEOT/Promotion.lean` | `AX-08`（强 Kleene `F` 支配） | Lean 4 代数引理 |
| 12 | `UEOT.Kleene3.thm_kleene_and_false_dom_right` | `UEOT/Promotion.lean` | `AX-08`（强 Kleene `F` 支配） | Lean 4 代数引理 |
| 13 | `UEOT.Kleene3.thm_kleene_and_eq_T_iff` | `UEOT/Promotion.lean` | `AX-08`（合取全真充要） | Lean 4 代数引理 |
| 14 | `UEOT.Kleene3.thm_kleene_list_eq_T_iff` | `UEOT/Promotion.lean` | `AX-08`（任意长度门控全真） | 无界推广（`D-M10`） |
| 15 | `UEOT.Kleene3.thm_kleene_list_unknown_not_T` | `UEOT/Promotion.lean` | `AX-08`（含 `U` 非真） | Lean 4 强化覆盖（`D-L5`） |
| 16 | `UEOT.thm_l4l1_empty_gates_rejected` | `UEOT/Promotion.lean` | `V-03` / `AX-08`（防空门控空真升格） | Lean 4 强化覆盖（`L4-L1`） |
| 17 | `UEOT.thm_ext05_promotion_requires_human_and_fresh_snapshot` | `UEOT/Promotion.lean` | `V-03`, `V-04`（`EXT-04`/`EXT-05`） | 无界推广 |
| 18 | `UEOT.thm_dl4_margin_fail_blocks_calculated` | `UEOT/Promotion.lean` | `EXT-05`（`pkg_margin_ok` 项 + 降级分支） | Lean 4 强化覆盖（`D-L4`） |
| 19 | `UEOT.thm_dl5_unknown_gate_blocks_promotion` | `UEOT/Promotion.lean` | `AX-08` / `EXT-05`（三值 `U` 阻断） | Lean 4 强化覆盖（`D-L5`） |
| 20 | `UEOT.thm_bitemporal_no_lookahead` | `UEOT/Promotion.lean` | `AX-06`（独立双时态无前瞻，不混作 `V-05`） | Lean 4 强化覆盖 |
| 21 | `UEOT.thm_active_non_overlap` | `UEOT/Promotion.lean` | `AX-06` / `D-H5`（同键 `ACTIVE` 不重叠） | Lean 4 强化覆盖 |
| 22 | **`UEOT.thm_l4r2l1_deleted_not_queryable`** | `UEOT/Promotion.lean` | `V-05` / `AX-09`（R3 新增：三构造子非退化见证） | Lean 4 R3 强化覆盖（`L4-R2-L1`） |
| 23 | `UEOT.thm_ax09_supersede_preserves_history` | `UEOT/Promotion.lean` | `V-05`（`AX-09` 单步替代保史） | 无界推广 + R3 三构造子加强 |
| 24 | `UEOT.thm_v05_no_historical_deletion` | `UEOT/Promotion.lean` | `V-05`（`AX-09` 任意有限步迁移不删不改） | 无界推广 + R3 三构造子加强 |
| 25 | `UEOT.thm_confirmed_subset_potential` | `UEOT/Propagation.lean` | `AX-11` / `V-06`（`C_σ ⊆ P_σ`） | 无界一般图推广 |
| 26 | `UEOT.thm_potential_subset_reachable` | `UEOT/Propagation.lean` | `AX-11` / `V-06`（`P_σ ⊆ R_σ`） | 无界一般图推广 |
| 27 | `UEOT.thm_parallel_bypass_preserved` | `UEOT/Propagation.lean` | `V-06`（`EXT-06` 顶点止损旁路保持） | 无界一般图推广 |
| 28 | `UEOT.thm_parallel_bypass_preserved_edge` | `UEOT/Propagation.lean` | `V-06`（`EXT-06` 边级止损旁路保持） | 无界一般图推广（`L4-M1`） |
| 29 | `UEOT.thm_cut_set_blocks_impact` | `UEOT/Propagation.lean` | `V-06`（`DIS-L1-001` 顶点+边级割集完备） | 无界一般图推广（`L4-M1`） |
| 30 | `UEOT.thm_stop_endpoint_blocks_propagation` | `UEOT/Propagation.lean` | `V-06`（源/终点止损阻断） | 无界一般图推广（`L4-M1`） |
| 31 | `UEOT.thm_stopped_edge_blocks_propagation` | `UEOT/Propagation.lean` | `V-06`（止损边阻断） | 无界一般图推广（`L4-M1`） |
| 32 | `UEOT.thm_model_consistent` | `UEOT/Witness.lean` | `Joint Consistency (sat)`（合成泵管系模型见证） | 构造性存在证明（`SYNTHETIC_WITNESS_ONLY`） |

---

## 五、已知非双射结构差异清单（Honest Gap Ledger）

1. **`Lean_Z3_Bijection = NOT_MECHANIZED`**：两侧代码独立维护，无自动跨工具翻译或等价性机器证明；
2. **`L4-L3`（`EXT-01` 编码差异）**：Z3 使用三个独立一阶谓词外加可消融的互斥公理 `EXT-01`；Lean 4 使用归纳和类型 `RepClass` 在类型系统层直接保证互斥；
3. **`L4-R2-L1`（`AssertionStatus` 基数差异）**：Lean 4 R3 已升级为三构造子 `active | superseded | deleted` 并证明 `thm_l4r2l1_deleted_not_queryable` 排除退化；Z3 R3 仍为二构造子 `ST_ACTIVE | ST_SUPERSEDED` 搭配独立布尔谓词 `asn_deleted`；
4. **`D-M12`（图域规模差异）**：Z3 `EXT-06`/`V-06` 仅为 4 节点有限菱形图实例见证；Lean 4 `UEOT/Propagation.lean` 为任意无界有向图 `V : Type` 上的全前缀顶点+边级止损与割集完备性证明；
5. **`D-M10`（门控逻辑差异）**：Z3 `AX-08` 为 8 门控二值布尔合取；Lean 4 为任意非空长度的强 Kleene 三值（`T/F/U`）门控合取；
6. **`L4-L2`（参数缺测差异）**：Z3 `rep_param_flow : Entity → Int` 为全函数（无缺失值）；Lean 4 `paramVal : Rep → PropKey → Option Val` 显式区分缺失（`none`）与存在（`some v`）并证明缺失即阻断；
7. **一阶本体分划范围差异**：Z3 显式编码 `AX-01..05` 与 `AX-10`（UEO/ID/FP/Type/Role/Func/Rep/Proj/ThreadStep 一阶分划与消融）；Lean 4 将上述实体角色转化为多态类型参数，未另行编码一阶分划公理。
