# UEOT-V1.1-EXT 纯 Lean 4.37.0 无界形式化证明报告（R3 升级版）

- **工程目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-LEAN4-FORMALIZATION-R3/`
- **工具链版本**：
  - `lean`：`Lean (version 4.37.0, arm64-apple-darwin24.6.0, commit 8ace68f13a4e75a6379035dc8cb6366221ca8c1d, Release)`
  - `lake`：`Lake version 5.0.0-src+8ace68f (Lean version 4.37.0)`
- **外部依赖**：无（纯 Lean 4.37.0 内置标准库，不依赖 Mathlib，全离线 `lake clean && lake build` 编译）
- **状态标签**：`LEAN4_R3_REMEDIATION_SUBMITTED_PENDING_SUNNY_AUDIT`（不自标 `CLOSED`）

---

## 一、强制硬红线与诚实边界声明（零放宽）

1. **`UEOT-V1.0 = READ_ONLY`**、`Baseline Update = NO_GO`、`MAJOR_REVISION / NO_GO`、`theory_PASS = 0`、`Industrial Validation = NOT_RUN`、`CL-010a / CL-010b = UNPROVEN`、`global_originality_claim = NOT_CLAIMED`；
2. **形式化证明边界**：本工程仅证明候选扩展公理系统 **`UEOT-V1.1-EXT`（R3 强化版）的数学内部无矛盾性与无界全称推导性质**；
3. **跨工具双射诚实边界（`Lean_Z3_Bijection = NOT_MECHANIZED`）**：
   - 配套 [`LEAN4_TO_Z3_TRANSLATION_MAP.md`](LEAN4_TO_Z3_TRANSLATION_MAP.md) 为人工逐项核对的结构对应规范，**不构成**机械化跨工具翻译双射证明；
   - 本轮未重跑 Z3 5.5.0（对应表基于只读 `UEOT-DATA-BASE-2D3D-CAE-R3/run_2d3d_cae_z3_check.py` 源码的静态核对）；
4. **关于 `L4-L3`（`EXT-01` 编码方式）的诚实说明**：
   - 在 Lean 4 中，`EXT-01` 表示类互斥（`2D` / `3D` / `CAE`）由归纳和类型 `RepClass` 的**构造子互斥性在类型系统层直接保证**，而非像 Z3 那样以三个独立一阶谓词（`is_rep_2d`、`is_rep_3d`、`is_rep_cae`）外加独立互斥公理编码；
5. **非实证声明**：
   - 本工程**不等于**真实核电或复杂装备工程现场验收（`Industrial Validation = NOT_RUN`）；
   - 本工程**不证明** `CL-010a/b` 的工业实证净收益；
   - `UEOT/Witness.lean` 中的 `SSC-001` 安全注入泵管系构造仅作为**合成数学非空真见证（`SYNTHETIC_WITNESS_ONLY`）**，用以证明 R3 强化公理系统本身无矛盾（`∃ M, WellFormedModel M`）；
   - 本工程提交后须由 **Sunny 独立审验**，不自行标为 `CLOSED`。

---

## 二、R3 定点升级摘要（闭合 `L4-R2-L1`）

针对 R2 遗留的 **`L4-R2-L1`**（`AssertionStatus` 仅含 `active | superseded` 两构造子，导致 `historicallyQueryable` 退化为 `deleted = false` 的二构造子同义反复）：

1. **`UEOT/Core.lean`**：将 `AssertionStatus` 扩展为三构造子 `active | superseded | deleted`，在类型层显式区分活跃态、历史替代态与物理删除态；
2. **`UEOT/Promotion.lean`**：
   - 强化 `HistoricalLedger` 不变式，同时强制 `noDeleted : ∀ e ∈ entries, e.deleted = false` 与 `noDeletedStatus : ∀ e ∈ entries, e.assertion.status ≠ AssertionStatus.deleted`；
   - 新增 **`UEOT.thm_l4r2l1_deleted_not_queryable`**（公理依赖 `∅`）：证明任意 `status = AssertionStatus.deleted` 的账本条目均不可历史查询（即使 `deleted = false`），并构造性证明对任意有效载荷类型均存在 `deleted = false ∧ status = .deleted ∧ ¬ historicallyQueryable` 的非可查状态实例，彻底排除空真/二构造子退化；
   - 重证 **`UEOT.thm_ax09_supersede_preserves_history`** 与 **`UEOT.thm_v05_no_historical_deletion`**：证明在任意有限步合法账本迁移（`LegalLedgerTransition`：`supersede` / `recalc`）下，既有历史断言永不进入 `AssertionStatus.deleted` 态、永不置 `deleted = true`，且始终保持 `historicallyQueryable` 与双时态可见性；
3. **`UEOT/Witness.lean` & `UEOT/AxiomAudit.lean`**：同步升级合成见证模型与公理审计清单至 **32 条已审计定理**；
4. **`LEAN4_TO_Z3_TRANSLATION_MAP.md`**：新增 Lean 4 R3 ↔ Z3 5.5.0 R3 逐项结构翻译对应表，并明确标注 `Lean_Z3_Bijection = NOT_MECHANIZED`。

---

## 三、模块结构与无界定理清单（32 条已审计定理：23 条 R1 + 8 条 R2 + 1 条 R3 新增）

全部 7 个 Lean 源码文件（`UEOT.lean`、`UEOT/Core.lean`、`UEOT/GranMap.lean`、`UEOT/Promotion.lean`、`UEOT/Propagation.lean`、`UEOT/Witness.lean`、`UEOT/AxiomAudit.lean`）均通过零禁用词源码扫描（0 处 `sorry`、`admit`、自定义 `axiom`、`unsafe`、`native_decide`、`implemented_by`）。

| 模块 | 定理名 | 覆盖范围与升级要点 | 公理依赖（`#print axioms`） |
|---|---|---|---|
| `UEOT/Core.lean` | `UEOT.thm_ext01_rep_class_disjoint` | `EXT-01`（`L4-L3` 诚实标注：由归纳和类型 `RepClass` 构造子互斥性在类型系统层直接保证） | `∅` |
| `UEOT/Core.lean` | `UEOT.thm_ext01_representation_record_disjoint` | `EXT-01`：`Representation UEO Rep Cfg` 记录级推论（同上类型系统层编码） | `∅` |
| `UEOT/Core.lean` | `UEOT.thm_ext02_no_cross_object_replay` | `EXT-02`：任意类型下跨对象 CAE 升格重放不可成立 | `∅` |
| `UEOT/Core.lean` | `UEOT.thm_ext02_promoted_subject_matches_package` | `EXT-02`：合法升格必然满足 `asn.subjectUeo = pkg.pkgUeo` | `∅` |
| `UEOT/GranMap.lean` | `UEOT.thm_ext07_cardinality_soundness` | `EXT-07`：任意长度列表 `srcReps`/`dstReps` 的非空、互不相交与 `1:1`/`1:N`/`N:1` 基数双向健全性 | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/GranMap.lean` | `UEOT.thm_l4l4_granmap_requires_human_authority` | `L4-L4` / `EXT-07`：`ValidGranMap` 强制要求 `gm.authority.actorType = ActorType.humanGoverned` | `∅` |
| `UEOT/GranMap.lean` | `UEOT.thm_ext03_mismatch_forces_block` | `EXT-03`：任意已批准 `GranMap` 的 `invariantParams` 失配（含缺失）必然导致 `blockSet` | `∅` |
| `UEOT/GranMap.lean` | `UEOT.thm_l4l2_missing_param_blocks` | `L4-L2` / `EXT-03`：任意表示缺失必需 `invariantParams`（`none`）均判为 `HasParamMismatch` 并强制 `blockSet` | `∅` |
| `UEOT/Promotion.lean` | `UEOT.Kleene3.thm_kleene_and_comm` | 强 Kleene 合取交换律 | `[propext, Classical.choice]` |
| `UEOT/Promotion.lean` | `UEOT.Kleene3.thm_kleene_and_assoc` | 强 Kleene 合取结合律 | `[propext, Classical.choice]` |
| `UEOT/Promotion.lean` | `UEOT.Kleene3.thm_kleene_and_false_dom_left` | 强 Kleene 左 `F` 支配律 | `[propext, Classical.choice]` |
| `UEOT/Promotion.lean` | `UEOT.Kleene3.thm_kleene_and_false_dom_right` | 强 Kleene 右 `F` 支配律 | `[propext, Classical.choice]` |
| `UEOT/Promotion.lean` | `UEOT.Kleene3.thm_kleene_and_eq_T_iff` | `andK a b = T ↔ a = T ∧ b = T` | `[propext, Classical.choice]` |
| `UEOT/Promotion.lean` | `UEOT.Kleene3.thm_kleene_list_eq_T_iff` | 任意长度门控列表合取为 `T` 当且仅当逐项为 `T` | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/Promotion.lean` | `UEOT.Kleene3.thm_kleene_list_unknown_not_T` | 任意长度门控列表含任一 `U` 即不为 `T` | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/Promotion.lean` | `UEOT.thm_l4l1_empty_gates_rejected` | `L4-L1`：空门控列表 `req.gates = []` 既不可满足 `CanPromoteCalculated`，亦被 `evaluatePromotion` 拒绝 | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/Promotion.lean` | `UEOT.thm_ext05_promotion_requires_human_and_fresh_snapshot` | `EXT-04` / `EXT-05` / `L4-L1`：升格必具 `humanGoverned`、配置与最新快照哈希匹配、`marginOk = true`、`req.gates ≠ []` 及全门控 `T` | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/Promotion.lean` | `UEOT.thm_dl4_margin_fail_blocks_calculated` | `D-L4`：裕量不足绝不产出 `Calculated`，其余条件满足时仅降级为 `ncrDegraded` | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/Promotion.lean` | `UEOT.thm_dl5_unknown_gate_blocks_promotion` | `D-L5`：任意长度门控中任一门控为 `U` 即阻断升格 | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/Promotion.lean` | `UEOT.thm_bitemporal_no_lookahead` | `AX-06` 双时态无前瞻（独立标注，不混作 `V-05`）：`t_as_of < recorded_at` 必不可见 | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/Promotion.lean` | `UEOT.thm_active_non_overlap` | `D-H5`：任意长度账本同键重叠 `ACTIVE` 断言写入阻断与归纳保持性 | `∅` |
| `UEOT/Promotion.lean` | **`UEOT.thm_l4r2l1_deleted_not_queryable`** | **`L4-R2-L1`（R3 新增）**：三构造子 `AssertionStatus` 下 `deleted` 态永不可历史查询，且显式存在 `deleted = false ∧ status = .deleted ∧ ¬ historicallyQueryable` 非可查态见证（排除空真/退化） | **`∅`** |
| `UEOT/Promotion.lean` | **`UEOT.thm_ax09_supersede_preserves_history`** | **`AX-09`（R3 重证，`L4-M2`/`L4-R2-L1`）**：单步合法 `supersede` 将目标记为 `superseded`，保证 `deleted = false`、`status ≠ .deleted`、`historicallyQueryable` 与双时态可见性 | `[propext, Quot.sound]` |
| `UEOT/Promotion.lean` | **`UEOT.thm_v05_no_historical_deletion`** | **`V-05` / `AX-09`（R3 重证，`L4-M2`/`L4-R2-L1`）**：任意有限步合法 `supersede` / `recalc` 迁移序列绝不使既有或新增条目进入 `deleted` 态或置 `deleted = true`，始终保持 `historicallyQueryable`，且账本条数单调不减 | `[propext, Classical.choice, Quot.sound]` |
| `UEOT/Propagation.lean` | `UEOT.thm_confirmed_subset_potential` | `D-L6` / `M5`：任意无界有向图 `V : Type` 上 `∀ u v, C_σ u v → P_σ u v` | `∅` |
| `UEOT/Propagation.lean` | `UEOT.thm_potential_subset_reachable` | `M5`：任意无界有向图 `V : Type` 上 `∀ u v, P_σ u v → R_σ u v` | `∅` |
| `UEOT/Propagation.lean` | `UEOT.thm_parallel_bypass_preserved` | `EXT-06` / `DIS-L1-001`：存在避开 `b` 的全前缀无阻断路径时，顶点止损 `b` 不消除 `P_σ` | `[propext]` |
| `UEOT/Propagation.lean` | `UEOT.thm_parallel_bypass_preserved_edge` | `EXT-06` / `DIS-L1-001`（`L4-M1`）：存在避开边 `(a, b)` 的全前缀无阻断路径时，边级止损 `stopEdge a b` 不消除 `P_σ` | `[propext]` |
| `UEOT/Propagation.lean` | `UEOT.thm_cut_set_blocks_impact` | `DIS-L1-001`（`L4-M1`）：全顶点+边级割集完备性 | `[propext]` |
| `UEOT/Propagation.lean` | `UEOT.thm_stop_endpoint_blocks_propagation` | `L4-M1`：源点或终点命中 `stopped`（含自反 `u = v`）同时阻断 `P_σ u v` 与 `C_σ u v` | `[propext]` |
| `UEOT/Propagation.lean` | `UEOT.thm_stopped_edge_blocks_propagation` | `L4-M1`：止损边永不出现在任何 `UnblockedTypedPath` 中；若所有 typed 路径均经过止损边，则同时阻断 `P_σ u v` 与 `C_σ u v` | `[propext]` |
| `UEOT/Witness.lean` | `UEOT.thm_model_consistent` | 显式构造满足 R3 全部强化不变式的合成模型见证 `∃ M, WellFormedModel M`（`SYNTHETIC_WITNESS_ONLY`） | `[propext, Classical.choice, Quot.sound]` |

---

## 四、实跑验证证据（可一键复现）

执行命令：
```bash
./verify_lean_proofs.sh
```

实际运行结果摘要：
1. **源码纯净度扫描**：`PURITY SCAN PASSED: 0 forbidden tokens across 7 Lean source files.`（退出码 `0`）；
2. **全量冷编译（`lake clean && lake build`）**：`Build completed successfully (17 jobs).`（退出码 `0`，`BUILD WARNING CHECK PASSED: 0 warnings.`，原始日志见 [`lean4_build.log`](lean4_build.log)）；
3. **公理审计（`lake env lean UEOT/AxiomAudit.lean`）**：`AXIOM AUDIT PASSED: 32 theorems verified; only standard Lean 4 kernel axioms used.`（退出码 `0`，原始日志见 [`lean4_axiom_audit.log`](lean4_axiom_audit.log)）；
4. **跨工具对照**：完整结构对应规范见 [`LEAN4_TO_Z3_TRANSLATION_MAP.md`](LEAN4_TO_Z3_TRANSLATION_MAP.md)（`Lean_Z3_Bijection = NOT_MECHANIZED`）；
5. **完整性校验**：`SHA256SUMS.txt` 覆盖全部 15 个 R3 交付文件（排除 `.lake/` 构建缓存临时目录），支持 `shasum -a 256 -c SHA256SUMS.txt` 一键自检。
