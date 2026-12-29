# `UEOT-V1.1-EXT` 全链路候选技术档案（UEOT_V1_1_EXT_CANDIDATE_DOSSIER）

- **档案版本**：`v1.1-RC-R3`（路线 C R3｜`RC-R2-L1` 定点加固与全链路证据整合）
- **落盘目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-PILOT-AND-SYNTHESIS-R3/`
- **日期**：2026-12-17（UTC+08:00）
- **裁决状态**：`ROUTE_C_R3_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（**严禁自标 `CLOSED`**，待 Sunny R3 独立审验裁决）

> **强制维持的硬红线（零放宽）**
> - `UEOT-V1.0 = READ_ONLY` | `Baseline Update = NO_GO` | `MAJOR_REVISION / NO_GO`
> - `theory_PASS = 0` | `Industrial Validation = NOT_RUN`
> - `CL-010a = UNPROVEN` | `CL-010b = UNPROVEN` | `global_originality_claim = NOT_CLAIMED`
> - `PRE_PILOT_TEMPLATE_NOT_RUN` | `SYNTHETIC_DRY_RUN_ONLY`
> - 本档案汇总的所有数学证明、有限域 SMT 核验与合成开放格式预演，**均不构成**真实核电工业现场验收证据；任何越界升格均被显式禁止。

---

## 一、三条已审验主线与路线 C 整合架构总览

`UEOT-V1.1-EXT` 候选扩展围绕“工程对象跨 2D/3D/CAE 语义一致性、4 步 CAE 升格门控、路径级变更传播（`DIS-L1-001`）与双时态不可篡改审计”四项核心机制，由三条独立迭代并经 Sunny 独立审验的主线，以及路线 C 工业试点准备包（R1 只读基线与本目录 R2 定点整改）共同构成：

| 主线 | 最新只读交付目录 | 核心职责与技术栈 | 最新实跑与独立审验状态 |
|---|---|---|---|
| **主线 1｜合成原型 + Z3 有限域核验** | `UEOT-DATA-BASE-2D3D-CAE-R3/` | Python 3 不可变冻结原型 + Z3 5.5.0 有限域一阶模型（`EXT-01`..`EXT-07`、`V-01`..`V-09`、7/7 消融非冗余） | 16/16 文件 `OK`；Sunny R3 独立复核报告已归档（余 LOW 级 `R3-L1`、INFO 级 `R3-L2`） |
| **主线 2｜路线 A：SQLite 数据底座工程原型** | `UEOT-DATA-BASE-PHASE1-R2/` | SQLite WAL 持久化、12 业务表 `state_hash` 交叉绑定审计链、外部检查点、DEXPI/STEP/CAE 开放格式适配器、CLI 与 HTTP API | 24/24 文件 `OK`；Sunny Phase 1 R2 独立复核报告已归档（余 INFO 级 `P1-R2-I1`、`P1-R2-I2` 及文档化 INFO `P1-L2`） |
| **主线 3｜路线 B：纯 Lean 4.37.0 无界形式化证明** | `UEOT-LEAN4-FORMALIZATION-R2/` | Lean 4.37.0 / Lake 5.0.0 离线冷编译（零 Mathlib、零 `sorry`/自定义 `axiom`/warning）、31/31 条公理审计通过的无界定理 | 15/15 文件 `OK`；Sunny Lean 4 R2 独立复核报告已归档（余 LOW 级 `L4-R2-L1` 及 Lean↔Z3 翻译双射未证） |
| **路线 C R1｜只读基线** | `UEOT-PILOT-AND-SYNTHESIS/` | 初版 SSC 试点准备包与全链路候选档案（10/10 `OK`） | Sunny 路线 C 独立审计发现 2 项 MEDIUM（`RC-M1`/`RC-M2`）、1 项 LOW（`RC-L1`）、2 项 INFO（`RC-I1`/`RC-I2`），保持只读零改动 |
| **路线 C R2｜只读基线** | `UEOT-PILOT-AND-SYNTHESIS-R2/` | 闭合 `RC-M1`/`RC-M2`/`RC-L1`/`RC-I1`/`RC-I2`（13/13 `OK`） | Sunny 路线 C R2 独立复核确认 5 项闭合，余 1 项 LOW 级残余 `RC-R2-L1`（红线正则未覆盖 `Current Verdict` 变体），保持只读零改动 |
| **路线 C R3｜定点整改交付（本目录）** | `UEOT-PILOT-AND-SYNTHESIS-R3/` | 闭合 `RC-R2-L1`：加固红线正则拦截 `Current Verdict` / `Verdict` / `Current Status` 赋值为闭环态的各类变体（不误伤单项缺陷编号），扩充负向自检至 6/6 blocked，并核验全部 9 个历史只读目录零改动 | 本轮提交，`ROUTE_C_R3_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW` |

---

## 二、全链路定理 / 防线 / 试点维度对齐矩阵

| 公理/防线编号 | 核心语义约束 | Z3 5.5.0（R3 有限域） | Phase 1 R2（SQLite 工程原型） | Lean 4.37.0（R2 无界证明） | 路线 C 试点维度（`WP011-F`） |
|---|---|---|---|---|---|
| **`EXT-01`** | 2D / 3D / CAE 三类表示互斥 | `V-01`（unsat，三独立谓词互斥） | `representations.rep_class` 强枚举约束 | `thm_ext01_rep_class_disjoint`、`thm_ext01_representation_record_disjoint`（`L4-L3` 诚实标注：类型系统层构造子互斥） | `P-01`（跨系统身份一致性） |
| **`EXT-02` / `D-H3`** | 禁止跨对象 CAE 升格重放 | `V-08`（unsat） | `promote_cae_output` `I_identity` 门控校验 | `thm_ext02_no_cross_object_replay`、`thm_ext02_promoted_subject_matches_package` | `P-01`、`P-05` |
| **`EXT-03` / `L4-L2`** | 已批 `GranMap` 不变量失配（含缺测）强制阻断 | `V-02`（unsat） | `check_2d3d_cae_consistency` 强制并入 `invariant_params` 并检出缺失/失配 | `thm_ext03_mismatch_forces_block`、`thm_l4l2_missing_param_blocks` | `P-01`、`P-03` |
| **`EXT-04` / `EXT-05` / `AX-12` / `L4-L1`** | CAE 升格须满足人类治理权威 + 最新快照哈希 + 裕量 + 非空全 `T` 门控 | `V-03`、`V-04`（unsat） | `promote_cae_output` 8 路强 Kleene 门控 + 单事务原子化（`P1-M3`） | `thm_ext05_promotion_requires_human_and_fresh_snapshot`、`thm_l4l1_empty_gates_rejected` | `P-03`、`P-05` |
| **`EXT-06` / `DIS-L1-001` / `L4-M1` / `D-L6`** | 路径级变更传播：`C_σ ⊆ P_σ ⊆ R_σ`，全前缀顶点+边级止损且保留并联旁路 | `V-06`（unsat，4 节点菱形图） | `propagate_change_from_db` 输出 `R_sigma` / `P_sigma` / `C_sigma` 与子集不变量 | `thm_confirmed_subset_potential`、`thm_potential_subset_reachable`、`thm_parallel_bypass_preserved(_edge)`、`thm_cut_set_blocks_impact`、`thm_stop_endpoint_blocks_propagation`、`thm_stopped_edge_blocks_propagation` | `P-04`（设计变更传播） |
| **`EXT-07` / `D-M11` / `L4-L4`** | `GranMap` 1:1 / 1:N / N:1 非空、不相交基数 + 人类治理权威 | `V-07`、`V-09`（unsat，含 `1:2` 与 `2:1` 集合成员编码） | `register_gran_map` 基数、作用域与人类权威校验 | `thm_ext07_cardinality_soundness`、`thm_l4l4_granmap_requires_human_authority` | `P-01`、`P-03` |
| **`AX-06`** | 双时态无前瞻（`t_as_of < recorded_at` 不可见） | 双时态查询模型约束 | `query_historical_replay(allow_prospective=False)` | `thm_bitemporal_no_lookahead` | `P-06`（历史回放） |
| **`AX-09` / `V-05` / `L4-M2`** | 历史不可变与替代不删，保持 `historicallyQueryable` | `V-05`（unsat） | `supersede_assertion`、`historical_ledger`、`recalc_ledger` + `audit_ledger` 12 表 `state_hash` 绑定（`P1-H1`） | `thm_ax09_supersede_preserves_history`、`thm_v05_no_historical_deletion` | `P-02`、`P-07`（R2 预演已实跑 `supersede_assertion` + 历史回放保留） |
| **`D-H5` / `D-M4` / `D-L4` / `D-L5`** | 同键 `ACTIVE` 不重叠、`occupies` 全量跨层核查、裕量降级 `NCR_DEGRADED`、强 Kleene `U` 阻断 | R2/R3 回归验证 | `P1-M2` 全量 `occupies` 遍历、`NCR_DEGRADED` 单事务、`U` 态阻断 | `thm_active_non_overlap`、`thm_dl4_margin_fail_blocks_calculated`、`thm_dl5_unknown_gate_blocks_promotion` | `P-01`、`P-02`、`P-05` |
| **联合一致性** | 公理系统本身非空无矛盾（合成见证） | `Joint Consistency = sat`（合成泵见证） | 合成开放格式端到端 12/12 + R2 6/6 PASS | `thm_model_consistent`（`UEOT/Witness.lean`，`SYNTHETIC_WITNESS_ONLY`） | 合成预演 `run_pilot_dry_run.py`（`SYNTHETIC_DRY_RUN_ONLY`） |

---

## 三、全链路 SHA-256 证据链（9 个只读历史目录 + 4 份 Sunny 独立复核报告）

### 3.1 9 个只读历史证据目录（零改动基线）

以下 9 个历史目录（7 个上游主线目录 + 路线 C R1 / R2 基线目录）均保持**严格只读零改动**，并由本目录 `validate_pilot_package.py` 在运行时动态重算校验：

| 序号 | 目录名 | 阶段/版本 | 内部文件数 | `SHA256SUMS.txt` SHA-256 |
|---|---|---|---|---|
| 1 | `UEOT-DATA-BASE-2D3D-CAE/` | CAE 原型 + Z3 R1 | 9/9 `OK` | `1da30d54b22c3c064fe994e1c01d42b66dce94d8147e0baa9a06ffd817b69b13` |
| 2 | `UEOT-DATA-BASE-2D3D-CAE-R2/` | CAE 原型 + Z3 R2 | 13/13 `OK` | `605e41e13072fe41890fe5f916bf3a3b5b8b1c4be9c67649eb18ccc150c7e027` |
| 3 | `UEOT-DATA-BASE-2D3D-CAE-R3/` | CAE 原型 + Z3 R3 | 16/16 `OK` | `23c094271bdc85e16eb8b8e17be56cac0671fdd3489b55e2e2a325c6b8068a6a` |
| 4 | `UEOT-DATA-BASE-PHASE1/` | 路线 A Phase 1 R1 | 20/20 `OK` | `0b4045fb958a6ff9e346db490b7f9a0beb71231e04ca271576ad20f1e319a1fa` |
| 5 | `UEOT-DATA-BASE-PHASE1-R2/` | 路线 A Phase 1 R2 | 24/24 `OK` | `51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae` |
| 6 | `UEOT-LEAN4-FORMALIZATION/` | 路线 B Lean 4 R1 | 14/14 `OK` | `d7e2e09d9aa9a6c8ba39b360636e1d1fc1ad3eb26e5180722b57ae1e1dbb973e` |
| 7 | `UEOT-LEAN4-FORMALIZATION-R2/` | 路线 B Lean 4 R2 | 15/15 `OK` | `b57a42ed885dc9fdbd973b0f6d4ec7aabd9ef08ad09078ee87931a5588f35859` |
| 8 | `UEOT-PILOT-AND-SYNTHESIS/` | 路线 C R1 只读基线 | 10/10 `OK` | `57a4ed51c18b7b2542acfb83a2b66336858e1c723458c4830695a578dc811e65` |
| 9 | `UEOT-PILOT-AND-SYNTHESIS-R2/` | 路线 C R2 只读基线 | 13/13 `OK` | `4b0f78edf1fb645bcd10c3d23fb2b11ef5657b3e14a9c1bc6ccaa08ac277a8cc` |

### 3.2 Sunny 独立复核报告溯源哈希（只读引用）

| 评审轮次 | 报告文件名 | SHA-256 哈希 | 对应目录 |
|---|---|---|---|
| CAE R3 独立复核 | `INDEPENDENT_REVIEW_2D3D_CAE_R3.md` | `81c2f93e5d953cd6d8c3ff20d450f213d386ab6bef1482f224eac42bf8ff5bff` | `UEOT-DATA-BASE-2D3D-CAE-R3/` |
| Phase 1 R2 独立复核 | `INDEPENDENT_REVIEW_PHASE1_R2.md` | `9a3f256dd9030a10cf161c58cb7d20798177368ad3400fa40296c413733518b2` | `UEOT-DATA-BASE-PHASE1-R2/` |
| Lean 4 R2 独立复核 | `INDEPENDENT_REVIEW_LEAN4_R2.md` | `eb656bdba72e6fbf1ce0af2873b76f7e9f662446a06f365dc8762c5d1e9d6d74` | `UEOT-LEAN4-FORMALIZATION-R2/` |
| 路线 C R1 独立复核 | `INDEPENDENT_REVIEW_ROUTE_C.md` | `29e09a28dbfa40e4f5b076d65f19b2d82b700dec3c6b44b97968c2b70d5a2aeb` | `UEOT-PILOT-AND-SYNTHESIS/` |

---

## 四、跨主线已闭合缺陷汇总与截至路线 C R3 冻结日的诚实残留/未验证清单

### 4.1 跨主线已闭合缺陷汇总（严格对齐 Sunny 前序裁决）

1. **CAE 原型 + Z3 R3（`UEOT-DATA-BASE-2D3D-CAE-R3/`）**：
   - 闭合 4 项 HIGH（`R2-H1`..`R2-H4`：`GranularityMapping`、`QualifiedAssertion`、`Actor` 全面 `frozen=True` 不可变冻结与深拷贝隔离）；
   - 闭合 7 项 MEDIUM（`R2-M1`..`R2-M7`：`key_params` fail-closed、移除 `_record_assertion_internal` 与全局令牌改为每实例私有凭证、禁止重复注册覆盖 `Actor`、内部字典返回只读代理/深拷贝、冻结快照立即深拷贝防入参篡改）；
   - 闭合 `D-M11`（Z3 5.5.0 `EXT-07` 显式成员关系 `gm_has_src`/`gm_has_dst`、`1:2`/`2:1` 基数与 `V-09` 负向核验，7/7 消融非冗余）。
2. **路线 A Phase 1 R2（`UEOT-DATA-BASE-PHASE1-R2/`）**：
   - 闭合 `P1-H1`（`audit_ledger` 纳入 12 张受审计业务表的全表 `state_hash`，并新增外部检查点导出 `export_audit_checkpoint()` 与锚定校验）；
   - 闭合 `P1-M1`（空但合式 DEXPI XML / STEP AP242 文档 fail-closed 抛 `ValueError`）；
   - 闭合 `P1-M2`（`check_occupies_cross_layer_consistency` 全量遍历全部有效 `occupies` 记录）；
   - 闭合 `P1-M3`（`promote_cae_output` 的 `PROMOTED` 与 `NCR_DEGRADED` 路径合并为单 SQLite 原子事务，失败全回滚）；
   - 闭合 `P1-L1`（HTTP API 非法/非对象 JSON 返回 `400 Bad Request`）；
   - 关于 `P1-L2`（修正 `RC-I2`）：`P1-L2` 并非代码级“已闭合”，而是 **CPython 内存副本残留与 `frozen=True` 反序列化边界的文档化说明**，Sunny 在 Phase 1 R2 独立复核中维持为文档化 `INFO`、不重开功能缺陷（同步列入下表 §4.2）。
3. **路线 B Lean 4 R2（`UEOT-LEAN4-FORMALIZATION-R2/`）**：
   - 闭合 `L4-M1`（`Propagation.lean` 升级为全前缀顶点 + 边级 `stopEdge` 止损与割集完备性）；
   - 闭合 `L4-M2`（`Promotion.lean` 新增 `HistoricalLedger`、`AX-09` 与 `V-05` 任意有限步迁移不删不改定理，并修正报告映射）；
   - 闭合 `L4-L1`（空门控列表 `req.gates = []` 不可真空满足 `CanPromoteCalculated`）；
   - 闭合 `L4-L2`（`HasParamMismatch` 覆盖缺失值 `none` 强制阻断）；
   - 闭合 `L4-L4`（`GranMap` 增加 `authority : ActorRecord` 强制人类治理权威）；
   - 诚实说明 `L4-L3`（`EXT-01` 互斥由归纳和类型 `RepClass` 构造子互斥性在类型系统层直接保证）。

### 4.2 截至路线 C R3 冻结日的诚实残留与未验证清单

下表汇总截至路线 C R3 冻结日，经各轮 Sunny 独立复核报告明确记录的全部残留项与未验证边界（均未回改任何历史只读目录）：

| 残留 / 未验证项标识 | 来源与级别 | 诚实说明与当前处置边界 |
|---|---|---|
| **`R3-L1`** | Sunny `INDEPENDENT_REVIEW_2D3D_CAE_R3.md`（LOW，非阻断） | 保留记录于 CAE R3 复核档案，未回改只读目录 `UEOT-DATA-BASE-2D3D-CAE-R3/`；列为后续 Phase 2 演进参考项 |
| **`R3-L2`** | Sunny `INDEPENDENT_REVIEW_2D3D_CAE_R3.md`（INFO，非阻断） | Python name-mangle 凭证边界（如 `__calc_capability` 在同进程内经名称改写可被反射读取的语言级可见性边界）；保留记录于 R3 复核档案，未回改只读目录 |
| **`P1-R2-I1`** | Sunny `INDEPENDENT_REVIEW_PHASE1_R2.md`（INFO，非阻断） | 审计链末条哈希（`head_hash`）防整库替换/篡改须依赖外部只读锚点（通过 `export_audit_checkpoint()` 导出并外部锚定）；仅凭库内自检不足以抵御整库重放替换 |
| **`P1-R2-I2`** | Sunny `INDEPENDENT_REVIEW_PHASE1_R2.md`（INFO，非阻断） | `ueot_db_engine.py` L17 模块 docstring 口径短于手册说明；保留记录于 Phase 1 R2 复核档案，未回改只读目录 |
| **`P1-L2`** | Sunny `INDEPENDENT_REVIEW_PHASE1_R2.md`（文档化 INFO，非阻断） | CPython 内存副本残留与 `frozen=True` 反序列化隔离边界；已在 Phase 1 R2 手册文档化界定，Sunny 维持 INFO、未重开功能缺陷，**不标为代码级“已闭合”** |
| **`L4-R2-L1`** | Sunny `INDEPENDENT_REVIEW_LEAN4_R2.md`（LOW，非阻断） | 保留记录于 Lean 4 R2 复核档案，未回改只读目录 `UEOT-LEAN4-FORMALIZATION-R2/`；不阻断当前 31/31 公理审计结论 |
| **Lean↔Z3 编码翻译双射未证** | Sunny `INDEPENDENT_REVIEW_LEAN4_R2.md` §八第 2 条（未验证边界） | 尚未形式化证明 Lean 4 顶点+边编码与 Z3 5.5.0 有限域边编码之间的形式翻译双射；二者分别作为独立形式化证据，严禁宣称已完成跨工具机械等价证明 |
| **`UEOT-V1.0` 实体未改** | 强制只读基线约束 | `UEOT-V1.0 = READ_ONLY`、`Baseline Update = NO_GO`，未对原基线文件作任何修改 |
| **6 项付费 ISO/IEC 标准正文 `UNKNOWN`** | 标准合规前置项 | `ISO/IEC 21838-2:2021`、`ISO/IEC 9075-2:2023`、`ISO 10007:2017`、`IEC 81346-1:2022 & ISO 81346-10:2022`、`ISO 15926` 系列、`ISO 23726-3` 均未打开付费正文，严禁条款级合规宣称（见 [`PILOT_PROTOCOL_SSC_CHANGE.md`](pilot_package/PILOT_PROTOCOL_SSC_CHANGE.md) §六） |
| **高并发与 SQLite WAL 崩溃恢复压测 `NOT_RUN`** | 工程部署前置项 | 多进程并发写入、SIGKILL 断电恢复与大规模 `state_hash` 延迟基线尚未实测（见 [`PILOT_PROTOCOL_SSC_CHANGE.md`](pilot_package/PILOT_PROTOCOL_SSC_CHANGE.md) §七） |
| **真实工业试点与净收益未验证** | 工业实证红线 | `Industrial Validation = NOT_RUN`、`CL-010a/b = UNPROVEN`、`global_originality_claim = NOT_CLAIMED`；待外部授权脱敏数据与独立核电 SME 到位后按路线 C 预登记方案执行 |

---

## 五、已证明 vs 未证明诚实边界矩阵（核心裁决参考）

为杜绝将形式化证明或合成原型误读为工业实证，下表严格区分四个证据层级：

| 证据层级 | 具体内容 | 当前状态 | 证据载体 | **绝不能外推宣称的事项** |
|---|---|---|---|---|
| **层级 1：数学内部无矛盾与无界全称推导** | `UEOT-V1.1-EXT` 候选公理系统在任意无界类型/图规模下的健全性、止损割集完备性、历史不删与非空模型存在性 | **已机器验证（31/31 定理，0 `sorry`，仅标准内核公理）** | `UEOT-LEAN4-FORMALIZATION-R2/` | 不证明 Lean↔Z3 编码翻译双射；不证明工程需求建模完备性；不证明真实核电厂合规；不等于 `theory_PASS > 0` 或工业验收 |
| **层级 2：有限域 SMT 一致性与留一法消融** | `EXT-01`..`EXT-07` 与 `V-01`..`V-09` 在有限枚举域上的联合 `sat`、9/9 负向 `unsat` 及 7/7 消融非冗余 | **已机器验证（Z3 5.5.0 R3）** | `UEOT-DATA-BASE-2D3D-CAE-R3/` | 仅覆盖有限域模型；不替代无界证明，未证与 Lean 编码双射，也不代表真实工程数据验证 |
| **层级 3：合成开放格式持久化与试点流水线预演** | SQLite 持久化、12 表 `state_hash` 审计链、外部检查点、`P-07` `supersede` 历史回放保留、DEXPI/STEP/CAE 合成样本接入及试点流水线贯通 | **已实跑预演（`SYNTHETIC_OPEN_FORMAT_SAMPLE_ONLY` / `SYNTHETIC_DRY_RUN_ONLY`）** | `UEOT-DATA-BASE-PHASE1-R2/`、`pilot_package/run_pilot_dry_run.py` | 不代表全量工业级 DEXPI 1.3 / AP242 / AP209 兼容；不代表多进程高并发与断电恢复通过；**不等于真实核电试点通过** |
| **层级 4：真实核电工业现场验收与净收益实证** | 获授权脱敏核电 SSC 变更包 + 独立 SME 双盲对照 + 传统基线配对计时 + `CL-010a/b` 正/零/负收益实证 | **`NOT_RUN` / `UNPROVEN`** | 仅完成预登记准备包（`PRE_PILOT_TEMPLATE_NOT_RUN`） | 在独立盲评与外部数据授权完成前，**永久保持 `Industrial Validation = NOT_RUN`** |
