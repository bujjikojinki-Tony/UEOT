# 统一工程对象理论（UEOT）深化优化与“数据底座 + 二三维 + 计算分析一体化”工程实践建设总方案（R3 不可变冻结加固版）

- **文档编号**：`UEOT-DATA-BASE-2D3D-CAE-R3-20261216-001`
- **版本与定位**：`UEOT-V1.1-EXT` 候选理论扩展与工程实践建设架构方案（**R3 不可变冻结与 Z3 EXT-07 基数补全版，待独立复测裁决**）
- **日期**：`2026-12-16`（UTC+08:00）
- **依据的只读基线与评审输入**：
  - 白皮书母版：`UEOT-V1.0`（`whitepaper_v10_extracted.txt`，`.docx` SHA-256 `1ad7502609cf0b7b780b44803750f934c611ead2c60ffdd488538cc33238ae2d`，严格只读）
  - L1 正交公理核心与元定理：`UEOT-L1-THEORY-DERIVATION-V11/UEOT_L1_V11_ORTHOGONAL_AND_THEOREMS_REPORT.md`（闭合 `DIS-L1-002`、高阶元定理 `M1–M5`）
  - 论文诚实修订稿：`UEOT-PAPER-V3.2/统一工程对象论文_诚实修订稿_V3_2.md`（四维积格 $\mathcal{L}=L_K\times L_E\times L_A\times L_B$、`PO-01`～`PO-08`、8 路强 Kleene 门控、`DIS-L1-001` 路径级影响算子）
  - R1 只读基线：`UEOT-DATA-BASE-2D3D-CAE/`（`SHA256SUMS.txt` SHA-256 `1da30d54b22c3c064fe994e1c01d42b66dce94d8147e0baa9a06ffd817b69b13`，9/9 `OK`，严格只读零改动）
  - R2 只读基线：`UEOT-DATA-BASE-2D3D-CAE-R2/`（`SHA256SUMS.txt` SHA-256 `605e41e13072fe41890fe5f916bf3a3b5b8b1c4be9c67649eb18ccc150c7e027`，13/13 `OK`，严格只读零改动）
  - 独立评审报告：Sunny `INDEPENDENT_REVIEW_2D3D_CAE_R2.md`（SHA-256 `8cc859943293779e4cf6dadb7b731110f9d040cc18b1baba8c26aa2b50a14dfe`）

> **严格治理红线与诚实证据边界声明（零放宽）**
> 1. **`UEOT-V1.0 = READ_ONLY`**：本文提出的优化 A/B/C 均严格标定为 **`UEOT-V1.1-EXT` 候选扩展**，仅作为方法层与工程语义控制面的增量深化提案，绝不修改只读基线 `UEOT-V1.0`、R1 基线或 R2 基线。
> 2. **阶段性裁决保持不变**：`MAJOR_REVISION / NO_GO`、`theory_PASS = 0`、`Baseline Update = NO_GO`、`Industrial Validation = NOT_RUN`、`Global Originality Claim = NOT_CLAIMED`、`CL-010a / CL-010b = UNPROVEN`。本版为 R3 不可变冻结加固提交，**不得自行标为 `CLOSED`**，须由 Sunny R3 独立复测裁决。
> 3. **严格区分三类证据**：
>    - 本目录配套的 Python 合成原型实跑、R2 回归测试与 R3 不可变专项测试结果严格标注为 **`SYNTHETIC_PROTOTYPE_MATCH_ONLY`**；本地 **Z3 5.5.0** 有限域扩展一致性、违例与消融校验结果严格标注为 **`LOCAL_Z3_550_EXTENDED_VERIFIED_FINITE_DOMAIN_ONLY`**，**不等于 Lean 4 无界全称证明**；
>    - **真实核电/复杂装备工业现场验收尚未执行**（`Industrial Validation = NOT_RUN`），合成安全注入泵管系（`SSC-001`）仅作架构推演蓝本，不得冒充真实工业试点或安全审评通过；
>    - **6 项付费 ISO/IEC 国际标准正文仍为 `UNKNOWN`**（`ISO/IEC 21838-2:2021`、`ISO/IEC 9075-2:2023`、`ISO 10007:2017`、`IEC 81346-1:2022 & ISO 81346-10:2022`、`ISO 15926` 系列、`ISO 23726-3`），本文仅基于公开题录与公开工业协议讨论接口边界，**不作任何条款级合规宣称**。

---

## 一、理论定位与边界守恒：工程语义控制面而非超级数据库

承接《UEOT 白皮书 V1.0》第 2 章（Object Primacy 与“UEOT 不是什么”）与第 3.2 节（Semantic Anchor），面向“数据底座 + 二三维 + 计算分析一体化”实践建设的第一原则是**边界守恒**：

1. **UEOT 数据底座不是超级数据库**：
   - 不试图将 P&ID 原理图、3D B-Rep 实体模型、CAE 有限元/流体网格与海量求解场数据（`.step`、`.msh`、`.cas`、`.rst` 等）集中搬迁至单一集中式数据库；
   - 不替代既有权威业务系统（P&ID 工具、3D CAD/BIM 平台、CAE 求解器、MBSE、PDM/PLM、资产与运行系统）。
2. **UEOT 数据底座的真实定位——不可变只追加的对象为中心工程语义控制面（Engineering Semantic Control Plane）**：
   - 权威原生模型、几何细节与仿真大文件继续驻留在各专业权威源系统中（按版本/快照 URI 与内容哈希寻址）；
   - UEOT 数据底座只托管并强制治理六类高价值跨专业语义资产：**持久 UEO 语义身份锚点（区分功能位置 `FP` 与物理实例 `UEO`）与不可变权威主体注册表**、**不可变跨表示锚定与多粒度映射契约**、**不可变受限定工程断言（`Qualified Assertion`）与 `ValueRole` 分层**、**双时态生效区间与配置基线解析规则**、**深拷贝冻结的 CAE 输入快照锁与升格签核账本**、以及**类型化路径级影响传播图与拒答证据包**。
3. **R3 不可变冻结原则（闭合注册后原地变异面）**：
   - 任何写入语义控制面的受治理实体（`Actor`、`UEO`、`Representation`、`GranularityMapping`、`QualifiedAssertion`）均须为**不可变冻结记录**，禁止注册后原地篡改状态、权威类型、配置作用域或值角色；
   - 控制面内部存储一律私有化封装，对外只暴露只读视图（`MappingProxyType`）或深拷贝快照（`tuple` / `deepcopy`），杜绝通过持有对象引用或返回值浅拷贝绕过门控。

---

## 二、三项 UEOT 理论深化优化（`UEOT-V1.1-EXT` 候选扩展 · R3 对齐版）

在只读 `UEOT-V1.0` 12 公理与 `UEOT-V1.1` 正交 12 公理核心（12/12 严格独立，闭合 `DIS-L1-002`）及高阶元定理 `M1–M5` 基础上，围绕“二三维协同”与“设计-计算一体化”提出三项结构化理论扩展，并在 R3 中补齐不可变冻结语义与 Z3 `EXT-07` 基数集合编码。

### 2.1 优化 A：多表示跨粒度锚定与二三维一致性契约

#### 2.1.1 三类互斥工程表示与本体锚定纯洁性
承接 `AX-03`（$R_i(O) \neq O$）、`AX-04` 与元定理 `M2`（锚定本体纯洁性），将传统泛化的 `Representation` 进一步细分为三类互不相交的工程表示子域：
- **`REP_2D_TOPOLOGY`**：P&ID 管道仪表流程图、工艺流程原理图、电气单线图等二维逻辑与拓扑表示；
- **`REP_3D_GEOMETRY`**：3D CAD 装配体、BIM 构件、管道轴测/空间布置模型等三维几何与空间表示；
- **`REP_CAE_MODEL`**：有限元/CFD/系统热工水力分析模型、网格划分、边界条件集与求解工况模型。

形式化互斥约束（在 `run_2d3d_cae_z3_check.py` 中编码为 `EXT-01`，`V-01` 覆盖全部三对两两互斥 `2D∧3D`、`2D∧CAE`、`3D∧CAE`）：
$$\forall r.\; \text{Rep2D}(r) \lor \text{Rep3D}(r) \lor \text{RepCAE}(r) \implies \text{Rep}(r)$$
$$\forall r.\; \neg(\text{Rep2D}(r) \land \text{Rep3D}(r)) \land \neg(\text{Rep2D}(r) \land \text{RepCAE}(r)) \land \neg(\text{Rep3D}(r) \land \text{RepCAE}(r))$$
注（消融对齐，`D-M14`）：表示非自锚定（$\text{anchor}(r) \neq r$）已由核心公理 `AX-03` 与 `EXT-01` 逻辑蕴含，属于推论而非独立公理；`EXT-02` 编码 **CAE 跨对象证据重放阻断公理**（见 §2.2.3）。

同时，表示可分别锚定至功能位置或物理实例，二者切换须经带时态的 `occupies(UEO, FP, [t_from, t_to))` 关系解析（当前轻量原型尚未实现 `occupies()` 跨层解析，列为已知范围边界 `D-M4`）。

#### 2.1.2 显式跨粒度映射（1:1 / 1:N 聚合 / N:1 集总）与不可变冻结
真实工程中 2D、3D 与 CAE 存在 1:1、1:N（如 1 个 2D 符号 ↔ 4 个 3D 零件）和 N:1（如 4 个 3D 零件 ↔ 1 个 CAE 集总节点）粒度差异。定义显式受治理且**不可变冻结**的**跨粒度映射契约（Granularity Mapping Contract）**：
$$\text{GranMap} = \langle \text{mid}, r_{\text{src}}, r_{\text{dst}}, \text{card} \in \{1{:}1, 1{:}N, N{:}1\}, \text{ueoScope}, \text{invariantParams}, \text{cfg}, \text{approved}, \text{authorityRef} \rangle$$

R2 + R3 强制结构与治理契约（原型 `register_gran_map` / `check_2d3d_cae_consistency` 与 Z3 `EXT-07` / `V-07` / `V-09` 双重编码）：
1. **不可变冻结与禁止覆盖（`R2-H1` / `R2-H2`）**：`GranularityMapping` 为 `frozen=True` 不可变对象，内部集合字段（`src_reps`、`dst_reps`、`invariant_params`）一律规范化为 `tuple`，禁止注册后原地翻转 `approved` 或篡改 `cfg/src_reps/dst_reps` 劫持其他配置；`register_gran_map` 禁止覆盖既有 `mid`，入库存储不可变副本；
2. **显式有限域成员与基数约束（`D-H2` / `D-L3` / `D-M11` R3 完整补全）**：原型与 Z3 `EXT-07`（基于 `gm_has_src(m, r)` 与 `gm_has_dst(m, r)` 有限域成员关系）均显式强制：
   - 非空且互不相交：$|src| \ge 1 \land |dst| \ge 1 \land src \cap dst = \emptyset$；
   - 基数精确匹配：`1:1` $\Rightarrow |src|=1 \land |dst|=1$，`1:N` $\Rightarrow |src|=1 \land |dst|\ge 2$，`N:1` $\Rightarrow |src|\ge 2 \land |dst|=1$；
   - Z3 新增负向基数违例查询 `V-09`（验证 `unsat`，核心 `EXT-07`，移除 `EXT-07` 后 `V-07` 与 `V-09` 均变为 `sat`）；
3. **存在性与作用域校验**：所有引用的表示 ID 必须已注册、跨越两类不同表示类，且全部锚定在同一 `ueoScope` 与配置 `cfg` 下；
4. **显式 1:1 覆盖要求（`D-M1`）**：只要同一 `(ueo, cfg)` 下存在 $\ge 2$ 类表示，**即使数量 1:1 相等，也必须具备显式已批准的 `GranMap` 覆盖**；
5. **不变量强制并入与 Fail-Closed（`D-H1` / `D-M2` / `D-M3` / `D-L1` / `R2-M1`）**：一致性检查必须强制并入所有已批准 `GranMap` 声明的 `invariantParams`；对 `key_params=None`、裸字符串/字节串、非字符串序列、空/不存在 `ueo_id`、空表示集或空有效参数集一律 fail-closed 进入 `BLOCK_SET`。

#### 2.1.3 合法粒度抽象 vs 跨表示冲突（`BLOCK_SET`）判据
- **合法跨表示粒度抽象（`VALID_GRANULARITY_ABSTRACTION`）或显式 1:1 映射（`VALID_EXPLICIT_1_TO_1_MAP`）**：全部跨类表示均被合法且已批准的 `GranMap` 覆盖，共享配置 `cfg` 一致，且并入全部 `invariantParams` 后的关键参数无冲突 → `CONSISTENT`（对应原型 `SC-01`）。
- **跨表示冲突、未覆盖或非法输入（`BLOCK_SET`）**：任一关键参数或不变量参数存在跨表示取值冲突（`CROSS_REP_MISMATCH`），或存在未被已批准 `GranMap` 覆盖的跨类表示（`UNCOVERED_GRANULARITY_DIFF`），或输入作用域/参数非法或为空 → 进入 `BLOCK_SET` 阻断（对应原型 `SC-02`、Z3 `V-02` / `V-07` / `V-09`）。

---

### 2.2 优化 B：计算分析一体化与 `ToolOutput → EngineeringAssertion` 升格治理闭环

#### 2.2.1 `ValueRole` 四层严格分离、不可变断言与 `Calculated` 独占通道
强制区分 `Required`、`Design`、`Calculated`、`Tested` 四类不可互代的值角色。R2 + R3 加固（`D-H4` / `D-M7` / `R2-H3` / `R2-M2` / `R2-M3` / `R2-M5`）：
- **断言不可变冻结（`R2-H3`）**：`QualifiedAssertion` 为 `frozen=True` 不可变对象，其 `value` 与 `provenance` 入库递归冻结并深拷贝隔离，禁止写入 `Design` 后原地篡改 `value_role="Calculated"`；状态切换（`ACTIVE -> SUPERSEDED`）仅由内部 `supersede_assertion` 生成新的不可变记录替换；
- **彻底移除外部 `allow_calculated=True` 后门（`R2-M2`）**：通用写入接口 `add_assertion` 严禁写入 `Calculated`，内部仅凭每实例私有的不可导出能力凭证在 `promote_cae_output` 8 路全 `T` 后签发 `Calculated`；
- **内部存储封装（`R2-M5`）**：控制面全部内部注册表与账本私有化，只读属性返回 `MappingProxyType` 或深拷贝 `tuple`，禁止外部直接向 `assertions` 字典注入记录；
- **每实例私有凭证保护 `CAEPackage.status`（`D-M7` / `R2-M3`）**：移除模块级 `_INTERNAL_STATUS_TOKEN`，`CAEPackage` 状态转换仅受绑定至特定控制面实例的私有凭证保护，外部无法通过 import 伪造 `PROMOTED`。

#### 2.2.2 CAE 分析包冻结契约与深拷贝隔离快照历史
$$\text{CAEPackage} = \langle \text{pkgId}, \text{repCae}, \text{ueoId}, \text{inputSnapshotHash}, \text{targetCfg}, \text{solverNameVer}, \text{meshFingerprint}, \text{bcHash}, \text{rawToolOutput}, \text{status} \rangle$$
R2 + R3 加固（`D-M5` / `D-M6` / `R2-M6` / `R2-M7`）：
- **深拷贝隔离的追加式配置快照历史**：`freeze_cfg_snapshot` 对入参 `snapshot_payload` 立即深拷贝并计算哈希，旧快照标记 `SUPERSEDED` 永久保留；`get_cfg_snapshot_history` 与 `query_historical_replay` 全部返回独立深拷贝，确保外部修改入参或返回值绝不影响账本内容与哈希一致性；
- **非空白证据闭包**：`solver_ver`、`mesh_fingerprint`、`bc_hash` 及属性/单位字段拒绝纯空白字符串通过证据闭包门控。

#### 2.2.3 `ToolOutput → EngineeringAssertion` 四步升格门控与不可变权威注册表
仅当四步升格门控与 8 路强 Kleene 门控全部返回 `T` 时，`ToolOutput` 方可升格为 `Calculated` 断言：
1. **门控 P1 — 输入基线与快照一致性**：`pkg.target_cfg == target_cfg` 且 `pkg.input_snapshot_hash == active_cfg_snap(target_cfg)`；否则拒绝并转入 `STALE_INPUT`（对应原型 `SC-04`、Z3 `V-04`）；
2. **门控 P2 — 求解与网格证据闭包**：`converged=True`、非空白的 `solver_ver / mesh_fingerprint / bc_hash`、`pkg.status == RAW_TOOL_OUTPUT` 且控制面绑定校验通过；
3. **门控 P3 — 工程裕量校核**：`margin_ok=True`（且无重叠冲突）；
4. **门控 P4 — 不可变注册人类治理权威签核（`D-M8` / `R2-H4` / `R2-M4`）**：`Actor` 为 `frozen=True` 不可变对象，且 `register_actor` 禁止覆盖已注册同 `actor_id`（重复注册抛 `ValueError`）；仅已注册且 `actor_type == HUMAN_GOVERNED_AUTHORITY` 的主体可通过签核门控；
5. **跨对象身份绑定（`D-H3` / Z3 `EXT-02` / `V-08`）**：门控 `I_identity` 强制要求 `pkg.ueo_id == reps[pkg.rep_cae_id].anchor_ueo` 且 `rep_class == REP_CAE_MODEL`，彻底阻断跨对象分析证据重放。

#### 2.2.4 原型 8 路强 Kleene 门控与 Z3 `AX-08` 的严格分层映射表（`D-M10`）
明确声明：原型升格门控向量 `(I, M, C, B, T, E, A, P)` 属于**工程操作层门控实现**，而 Z3 `AX-08` 的 `(g1..g8)` 属于**抽象受理格谓词**；二者是跨层映射关系，而非同一句法谓词：

| 原型 8 路强 Kleene 门控 | 工程校验语义（`promote_cae_output`） | 对应 Z3 `AX-08` 抽象门控 | 对应公理 / 扩展约束 |
|---|---|---|---|
| `I_identity` | `ueo_id` 已注册、`rep_cae_id` 为 `REP_CAE_MODEL` 且 `anchor_ueo == pkg.ueo_id` | `g1_applicability`（对象与表示锚定前置） | `AX-03`, `EXT-01`, `EXT-02` |
| `M_semantic_match` | 非空属性名 `prop` 与量纲 `unit` 语义完整性 | `g5_governance` / `g8_disposition_compat` | `AX-07` |
| `C_context_cfg` | `pkg.target_cfg == target_cfg` 配置上下文匹配 | `g1_applicability`（配置上下文） | `AX-06`, `EXT-04` |
| `B_baseline_snapshot` | `pkg.input_snapshot_hash == active_cfg_snap(target_cfg)` | `g6_config_consistency` | `EXT-04`, `EXT-05` |
| `T_bitemporal` | `t_from < t_to`、`t_from <= t_valid < t_to` 且 `recorded_at < t_to` | `g1_applicability`（双时态有效域） | `AX-06` |
| `E_evidence_closure` | 收敛标志、非空白求解器/网格/边界指纹、`RAW_TOOL_OUTPUT` 状态与控制面绑定 | `g2_evidence` | `AX-07`, `EXT-05` |
| `A_human_authority` | 不可变注册表核验 `actor_type == HUMAN_GOVERNED_AUTHORITY` | `g3_authority` | `AX-07`, `AX-12`, `EXT-05` |
| `P_policy_margin` | 工程安全裕量校核（且无重叠冲突进入 `BLOCK_SET`） | `g4_assurance` / `g7_no_blocking_conflict` | `EXT-05`, `EXT-03` |

---

### 2.3 优化 C：跨 2D/3D/CAE 变更影响传播与双时态配置协同

#### 2.3.1 端到端数字线程与路径级影响算子（承接 `DIS-L1-001` 与 `M5`）
- 严格区分三层集合：$C_\sigma \subseteq P_\sigma \subseteq R_\sigma$（确认影响 $\subseteq$ 已有支持的潜在影响 $\subseteq$ 图可达对象；当前原型实现了 $R_\sigma$ 与 $P_\sigma$ 及其子集不变量 $P_\sigma \subseteq R_\sigma$，$C_\sigma$ 人工确认集合留待后续扩展 `D-L6`）；
- 落地 `DIS-L1-001` 路径级修正算子：单条分支命中 `StopRule` 仅否定该分支贡献，绝不抹除经另一并行有效路径可达的下游 CAE 节点（对应原型 `SC-06`）。
- **诚实边界说明（`D-M12`）**：Z3 脚本中的 `EXT-06` 与 `V-06` 是对 **4 节点菱形有限图实例的见证编码（finite-graph instance witness encoding）**，不构成对无界一般有向图的通用形式证明（留待 Lean 4）。

#### 2.3.2 双时态配置协同、重叠冲突吸收与历史/重算双账本隔离
- **重叠 `ACTIVE` 断言冲突吸收（`D-H5`）**：在同一 `(ueo_id, prop, cfg, value_role)` 上，任何 `valid_time` 半开区间与已有 `ACTIVE` 断言发生重叠（$a_1 < b_2 \land a_2 < b_1$）的新 `ACTIVE` 写入请求，均被拦截并记入 `BLOCK_SET`；
- **双时态查询与写入边界（`D-M9` / `D-L2`）**：有效时间半开 $t_{\text{from}} < t_{\text{to}}$；历史回放默认 `allow_prospective=False` 强制 $t_{\text{valid}} \le t_{\text{as\_of}}$；升格要求 $t_{\text{recorded}} < t_{\text{to}}$；
- **失效保留（`AX-09`）与双账本隔离（`PO-05`）**：旧断言经 `supersede_assertion` 生成新的不可变 `SUPERSEDED` 记录替换，不删除、不置假、保持历史可查；历史账本与重算账本严格隔离且对外返回深拷贝。

---

## 三、基于 UEOT 数据底座的工程实践总体架构

### 3.1 四层工程实践架构图

```mermaid
flowchart TB
    subgraph L3["L3 工程实践工作台与审查接口"]
        UI1["二三维联动定位与失配审查台"]
        UI2["设计-计算闭环与签核升格看板"]
        UI3["跨专业变更影响与拒答证据审查器"]
    end

    subgraph L2["L2 一体化协同治理引擎"]
        E1["2D/3D 跨粒度一致性校核引擎 (Fail-Closed)"]
        E2["CAE 输入快照冻结与四步升格门控引擎"]
        E3["路径级变更影响传播引擎 (DIS-L1-001)"]
        E4["8 路强 Kleene 门控与冲突吸收器 (BLOCK_SET)"]
    end

    subgraph L1["L1 UEOT 不可变对象语义数据底座 (Semantic Control Plane)"]
        D1["不可变 UEO 与防覆盖 Actor 注册表 (FP vs 物理实例)"]
        D2["不可变表示锚定与冻结跨粒度映射表 (1:1 / 1:N / N:1)"]
        D3["不可变受限定断言与深拷贝双时态账本 (Valid / System Time)"]
        D4["配置基线解析器与深拷贝追加式 CAE 快照历史库"]
    end

    subgraph L0["L0 异构权威源系统与轻量语义适配器 (数据原地驻留)"]
        S1["P&ID / 原理图系统 (DEXPI / SVG / XML 适配器)"]
        S2["3D CAD / BIM 平台 (STEP AP242 / 轻量提取器)"]
        S3["CAE 求解器集群 (AP209 / FMI-SSP / 溯源提取器)"]
        S4["PDM / PLM / 变更与签核系统 (OSLC / 配置适配器)"]
    end

    L3 --> L2
    L2 --> L1
    L1 <--> L0
```

### 3.2 各层核心职责与数据契约

| 架构层 | 核心模块 | 关键输入 / 输出 | 治理硬约束 |
|---|---|---|---|
| **L0 异构权威源与轻量适配器** | P&ID、3D CAD、CAE、PDM 适配器 | 读取原生模型元数据/端口/参数/快照哈希 → 输出标准化的 `Representation` 与 `ToolOutput` 登记事件 | **只读提取、不反向侵入源工具内核**；大文件与几何体保留在源库，底座仅存 URI 与 SHA-256 指纹 |
| **L1 不可变对象语义数据底座** | UEO/Actor 注册表、冻结 `GranMap`、不可变双时态断言账本、深拷贝快照库 | 维护 `Actor`、`UEO`、`FP`、`GranMap`、`QualifiedAssertion`、`CAEPackage`、`Baseline` | 强制 `Rep ≠ UEO`、全实体不可变冻结与防覆盖、只读视图/深拷贝封装、快照与历史断言只追加不删改 |
| **L2 一体化协同治理引擎** | 2D/3D 一致性引擎、CAE 升格门控、路径级影响引擎、8 路强 Kleene 门控与 `BLOCK_SET` | 接收发布/校核/变更查询 $q$ → 输出 `SupportedAnswer` / `Conflict(BLOCK_SET)` / `REJECT` / `PotentialImpactSet` | 未注册/非人签核零容忍阻断；跨对象重放阻断；过期快照拒绝；重叠 `ACTIVE` 冲突吸收；菱形并行路径阻断不漏报下游 |
| **L3 实践工作台与审查接口** | 二三维联动视图、计算升格看板、影响与拒答审查器 | 面向设计师、分析工程师、主任审批人展示可追溯证据包与签署入口 | 严禁 LLM 或仪表盘将 `SupportedAnswer` 改写为 `AuthorizedDecision`；拒答时按访问策略防信息泄露 |

---

## 四、权威工业标准对接边界（诚实标注：公开协议复用 vs 付费正文 `UNKNOWN`）

| 工业标准 / 协议 | 本方案接口定位与复用能力 | 当前正文核验状态 | 诚实合规边界声明 |
|---|---|---|---|
| **DEXPI（P&ID 数据交换规范）** | L0 P&ID 适配器首选逻辑拓扑交换格式，提取至 `REP_2D_TOPOLOGY` | 公开工业联盟规范 | 仅作架构接口选型，尚未完成工业级真实 DEXPI 文件导入压测 |
| **STEP AP242（ISO 10303-242）** | L0 3D CAD 适配器接口，承接装配树与配置标识至 `REP_3D_GEOMETRY` | 仅核验官方题录与公开范围 | 不作 AP242 全条款合规宣称，待真实 CAD 导出包适配测试 |
| **STEP AP209（ISO 10303-209）** | L0 CAE 适配器接口，承接离散分析模型元数据至 `REP_CAE_MODEL` | 公开范围参考 | 求解器原始二进制场文件仍留原地 |
| **FMI / SSP** | L0/L2 联合仿真参数化与快照绑定封装为 `CAEPackage` | 公开标准（Modelica Association） | 不替代仿真协同调度引擎 |
| **OSLC** | L0–L1 跨系统联邦链接协议 | OASIS 公开标准 | 语义强门控仍由 L2 UEOT 引擎执行 |
| **ISO 15926 系列 & ISO 23726-3（IDO）** | 过程装置概念模型与工业数据本体参考 | **付费正文 `UNKNOWN`** | **不作条款级合规宣称**，也不作标准能力缺失结论 |
| **IEC 81346-1:2022 & ISO 81346-10:2022** | 多视角参考标识与投影/功能位置映射参考 | **付费正文 `UNKNOWN`** | **不作条款级合规宣称** |
| **ISO 10007:2017、ISO/IEC 21838-2:2021、ISO/IEC 9075-2:2023** | 配置管理、BFO 顶层本体、SQL 双时态基础 | **付费正文 `UNKNOWN`** | **不作条款级合规宣称**；待外部采购正版正文后逐条比对 |

---

## 五、核电/复杂装备安全注入泵管系（`SSC-001`）端到端实践蓝本

> **声明**：`SSC-001` 为**合成架构推演蓝本（`SYNTHETIC_PROTOTYPE_MATCH_ONLY`）**，不代表真实核电厂项目数据或工业验收。

对应 `ueot_2d3d_cae_prototype.py` 中的 `SC-01`～`SC-06`（R3 全部保留且不弱化断言）：
1. **`SC-01` 多粒度合法锚定**：1:4（2D→3D）+ 4:1（3D→CAE）显式已批准不可变 `GranMap` + 一致不变量参数 → `CONSISTENT / VALID_GRANULARITY_ABSTRACTION`；
2. **`SC-02` 2D/3D 关键设计参数失配阻断**：BL-04 下 2D=510 vs 3D=500（即使已建 1:1 映射）→ `BLOCK_SET / CROSS_REP_MISMATCH`；
3. **`SC-03` CAE 未签核 `ToolOutput` 阻断**：`ACTOR_CAE_SOLVER_BOT` 尝试升格 → `REJECT (A_human_authority)`；
4. **`SC-04` CAE 输入快照过期失效与历史保留**：BL-03 分析包试图用于 BL-04 → `REJECT (B_baseline_snapshot)` + `STALE_INPUT`，旧断言替换为不可变 `SUPERSEDED` 且历史可回放；
5. **`SC-05` 合法重算与人类签核升格闭环**：BL-04 新快照 + 注册人类主任工程师签核 → 8 路全 `T` 升格为不可变 `Calculated` 断言；
6. **`SC-06` 菱形并行变更传播与双账本隔离**：路径 A 止损不抹除路径 B 下游 CAE 节点，历史账本哈希零变更。

---

## 六、配套可执行验证资产与独立复核指引（R3）

本目录（`UEOT-DATA-BASE-2D3D-CAE-R3/`）配套四套自包含可执行验证脚本（全部以 `PYTHONDONTWRITEBYTECODE=1` 与 `-B` 运行）：

1. **可执行合成参考原型（R3）**：`ueot_2d3d_cae_prototype.py`
   - 正常模式：`PYTHONDONTWRITEBYTECODE=1 python3 -B ueot_2d3d_cae_prototype.py --json prototype_results.json`（退出码 `0`）；
   - 故障注入：`PYTHONDONTWRITEBYTECODE=1 python3 -B ueot_2d3d_cae_prototype.py --fault-inject`（关闭人类签核门控，精准打穿 `SC-03` 并因 D-H5 联动拦截 `SC-05`，退出码 `1`）。
2. **本地 Z3 5.5.0 形式化扩展一致性、违例与消融校验（R3）**：`run_2d3d_cae_z3_check.py`
   - 正常模式：`PYTHONDONTWRITEBYTECODE=1 .venv_z3/bin/python -B run_2d3d_cae_z3_check.py --json z3_2d3d_cae_results.json`（验证联合一致性 `sat`（含 1:2 与 2:1 `GranMap` 见证）+ `V-01..V-09` 9/9 `unsat` + `EXT-01..EXT-07` 7/7 消融非冗余，退出码 `0`）；
   - 故障注入：`PYTHONDONTWRITEBYTECODE=1 .venv_z3/bin/python -B run_2d3d_cae_z3_check.py --fault-inject`（削弱 `EXT-05` 移除输入快照锁，精确打穿 `V-04` 使其变为 `sat`，`V-03` 仍由 `AX-07 + AX-12` 保持 `unsat`，退出码 `1`）。
3. **R2 回归测试（兼容全通）**：`test_r2_remediation.py`（`T-R2-01..T-R2-07` 7/7 PASS，退出码 `0`）。
4. **R3 不可变冻结与 Z3 EXT-07 基数专项测试**：`test_r3_immutability.py`（`T-R3-01..T-R3-09` 9/9 PASS，覆盖 `R2-H1..H4`、`R2-M1..M7` 与 Z3 `D-M11 / V-09`，退出码 `0`）。
5. **整改对照说明与完整性清单**：`REMEDIATION_R3_NOTES.md` 与 `SHA256SUMS.txt`（支持 `shasum -a 256 -c SHA256SUMS.txt` 一键复核）。
