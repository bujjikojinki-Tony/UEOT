# 统一工程对象理论（UEOT）修订候选稿：`UEOT-V1.1-EXT` 规范文本

- **文档版本**：`UEOT-V1.1-EXT-CANDIDATE-20261217`（基于只读基线 `UEOT-V1.0` 与 `UEOT-V1.1` 正交核心修订撰写）
- **修订日期**：2026-12-17（UTC+08:00）
- **基线关系声明**：本文件为**候选理论修订规范**，严格保持原基线 **`UEOT-V1.0 = READ_ONLY`**（零修改）。在完成真实核电工业试点（`WP011-F`）与 6 项付费 ISO/IEC 正文核验并获正式裁决前，**不构成正式基线更新**（`Baseline Update = NO_GO`、`MAJOR_REVISION / NO_GO`、`theory_PASS = 0`、`Industrial Validation = NOT_RUN`、`CL-010a/b = UNPROVEN`、`global_originality_claim = NOT_CLAIMED`）。
- **机器验证溯源**：
  - 无界形式化证明（Lean 4.37.0，31/31 定理，0 `sorry`）：`UEOT-LEAN4-FORMALIZATION-R2/`（`SHA256SUMS.txt`: `b57a42ed885dc9fdbd973b0f6d4ec7aabd9ef08ad09078ee87931a5588f35859`）
  - 有限域 SMT 独立消融（Z3 5.5.0，12 正交核心 + 7 扩展，9/9 `unsat`）：`UEOT-L1-THEORY-DERIVATION-V11/` 与 `UEOT-DATA-BASE-2D3D-CAE-R3/`（`23c094271bdc85e16eb8b8e17be56cac0671fdd3489b55e2e2a325c6b8068a6a`）
  - 持久化数据底座工程原型（SQLite WAL + 审计哈希链）：`UEOT-DATA-BASE-PHASE1-R2/`（`51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae`）

---

## 零、相对 `UEOT-V1.0` 的核心理论修订清单

本次修订严格吸收了前期 Z3 5.5.0 正交化推导、Lean 4.37.0 无界证明以及多轮独立对抗测试中暴露的全部理论与边界缺陷，共形成 **6 项核心理论升级**：

| 修订项 | `UEOT-V1.0` 原状 / 暴露问题 | `UEOT-V1.1-EXT` 修订内容 | 对应验证锚点 |
|---|---|---|---|
| **R-01｜核心公理正交化（闭合 `DIS-L1-002`）** | 原 `AX-07` 与 `AX-06` 重复包含 $t_{\text{from}} < t_{\text{to}}$，导致 `AX-07 ⊨ AX-06`（仅 11/12 独立） | 将区间非空与配置/时间适用性归口至 `AX-06`，`AX-07` 聚焦五项正交限定元数据，实现 12/12 严格独立且保守蕴含 V1.0 | Z3 5.5.0（12/12 独立，12/12 保守蕴含 `unsat`） |
| **R-02｜多表征互斥与跨粒度映射契约（`EXT-01`, `EXT-03`, `EXT-07`）** | 未形式化 2D P&ID / 3D CAD / CAE 之间的 1:N / N:1 跨粒度一致性与参数缺测语义 | 引入互斥表示类 `Rep2D \| Rep3D \| RepCAE`、显式受人类治理的 `GranMap(1:1/1:N/N:1)` 与强制并集 `invariantParams`（含 `none` 缺失即阻断） | Lean 4（`GranMap.lean`）+ Z3（`V-01/02/07/09`） |
| **R-03｜功能位置与物理实例占用绑定（`D-M4`）** | 缺少功能位置（FP）与物理实例（Phys）之间的显式占用关系约束 | 新增受双时态约束的 `occupies(fp, phys, cfg, [t_from, t_to))` 关系，禁止同配置下同一功能位置或同一物理实例的时间重叠有效占用，并要求全量跨层参数核查 | Phase 1 R2（`P1-M2` 闭合） |
| **R-04｜CAE 四步升格与强 Kleene 三值门控（`EXT-02`, `EXT-04`, `EXT-05`, `D-L4`, `D-L5`）** | CAE 计算输出如何合法进入工程权威值体系、证据缺失如何区别于明确违例未闭环 | 确立 `ToolOutput` 默认非权威原则：晋升 `Calculated` 须同时满足同对象绑定（禁跨对象重放）、最新配置快照锁、人类治理权威签核、裕量达标及非空 8 路强 Kleene 全 `T`；任一门控为 `U` 即挂起阻断；裕量不足仅可记入 `NCR_DEGRADED` 事实，绝不升格 `Calculated` | Lean 4（`Promotion.lean`）+ Z3（`V-03/04/08`）+ Phase 1 R2 |
| **R-05｜无界任意图路径级变更传播（`DIS-L1-001`, `EXT-06`, `D-L6`）** | 原边级传播在菱形并行路径上存在单支止损误杀下游（CE-15）的缺陷，且未区分 $C_\sigma$ 与 $P_\sigma$ | 在任意无界有向图 $G=(V,E)$ 上归纳定义可达集 $R_\sigma$、潜在影响集 $P_\sigma$ 与确认影响集 $C_\sigma$，采用**全前缀顶点 + 边级 `stopEdge` 止损**，保证 $C_\sigma \subseteq P_\sigma \subseteq R_\sigma$、并联旁路保活与割集阻断完备 | Lean 4（`Propagation.lean` 任意图证明）+ Z3（`V-06`） |
| **R-06｜双时态双账本与可验证审计锚定（`AX-06`, `AX-09`, `D-H5`, `P1-H1`）** | 需严格隔离历史回放与事后重算，并防止业务表被旁路篡改而审计链未检出 | 确立“历史账本只增不删、替代不置假（`SUPERSEDED`）、默认禁止有效时间前瞻、同键 `ACTIVE` 区间禁止重叠”，并在工程实现层要求审计链与全业务表规范化 `state_hash` 同事务绑定及外部检查点锚定 | Lean 4（`AX-06`/`AX-09`）+ Phase 1 R2（`P1-H1` 闭合） |

---

## 一、本体论域与核心代数签名（Core Ontology & Signature）

UEOT 旨在为复杂安全关键工程（如核电厂 SSC 系统）提供跨专业、跨表示、跨生命周期的**单一语义治理底座**，而非用单一超级数据库取代专业 CAD/CAE 工具。

### 1.1 基本实体论域（无界类型）
- **统一工程对象（$\mathrm{UEO}$）**：承载跨生命周期唯一工程身份的抽象核心实体，按本体角色区分为**功能位置（Functional Position, $\mathrm{FP}$）**与**物理实例（Physical Instance, $\mathrm{Phys}$）**。
- **工程表示（$\mathrm{Rep}$）**：专业工具生成的视图或模型载体，由归纳和类型严格划分为三类互斥表示：
  $$\mathrm{RepClass} ::= \mathrm{Rep2D} \mid \mathrm{Rep3D} \mid \mathrm{RepCAE}$$
  > **诚实注记（对应 `L4-L3`）**：在 Lean 4 形式化中，三类表示的互斥性直接由归纳和类型的构造子互斥性在类型系统层保证；在 Z3 一阶编码与关系数据库中则以显式互斥约束/枚举检查实现。
- **配置基线（$\mathrm{Cfg}$）与不可变快照（$\mathrm{Snapshot}$）**：标识工程受控构型及冻结时刻的内容指纹（SHA-256）。
- **治理主体（$\mathrm{Actor}$）**：严格区分为两类互斥主体：
  $$\mathrm{ActorType} ::= \mathrm{HumanGoverned} \mid \mathrm{AIOrTool}$$
- **断言值角色（$\mathrm{ValueRole}$）与状态（$\mathrm{AssertionStatus}$）**：
  $$\mathrm{ValueRole} ::= \mathrm{Design} \mid \mathrm{Calculated} \mid \mathrm{Measured} \mid \mathrm{ToolOutput} \mid \mathrm{NCRDegraded}$$
  $$\mathrm{AssertionStatus} ::= \mathrm{Active} \mid \mathrm{Superseded}$$
- **强 Kleene 三值逻辑（$\mathrm{Kleene3}$）**：
  $$\mathrm{Kleene3} ::= \mathbf{T} \mid \mathbf{F} \mid \mathbf{U}$$
  其合取算子 $\land_K$ 满足交换律、结合律、$\mathbf{F}$ 支配律，且 $\forall a, b.\; (a \land_K b = \mathbf{T}) \iff (a = \mathbf{T} \land b = \mathbf{T})$。
- **双时态时间模型**：每条限定断言携带半开**有效时间区间** $[t_{\mathrm{from}}, t_{\mathrm{to}})$（要求 $t_{\mathrm{from}} < t_{\mathrm{to}}$）与**事务记录时间** $t_{\mathrm{rec}}$（要求写入时满足 $t_{\mathrm{rec}} < t_{\mathrm{to}}$）。

---

## 二、`UEOT-V1.1` 正交 12 公理核心（Orthogonal Core Axioms）

在保留 `UEOT-V1.0` 全部安全语义的前提下，通过消除 `AX-07` 对 `AX-06` 的冗余蕴含（`DIS-L1-002`），确立以下 12 条严格正交的候选核心公理：

1. **`AX-01`（对象身份唯一与存在性）**：每个 $\mathrm{UEO}$ 具有全局唯一、不可变、跨表示共享的逻辑标识符，且与具体表示载体实例严格分离。
2. **`AX-02`（功能位置与物理实例分离及占用约束，含 `D-M4`）**：功能位置（$\mathrm{FP}$）与物理实例（$\mathrm{Phys}$）本体互斥；二者通过受配置与有效时间约束的关系 $\mathrm{occupies}(\mathrm{fp}, \mathrm{phys}, \mathrm{cfg}, [t_{\mathrm{from}}, t_{\mathrm{to}}))$ 绑定；同一配置下禁止同一 $(\mathrm{fp}, \mathrm{cfg})$ 或同一 $(\mathrm{phys}, \mathrm{cfg})$ 存在时间重叠的有效占用（即同一功能位置不可同时被两个物理实例占用，且同一物理实例不可同时占用两个功能位置），且跨层一致性核查须遍历目标下全部有效占用记录。
3. **`AX-03`（表示锚定纯洁性）**：任意工程表示 $r \in \mathrm{Rep}$ 必须锚定至唯一目标 $\mathrm{anchor}(r) \in \mathrm{UEO}$，且禁止自锚定（$\mathrm{anchor}(r) \neq r$）或锚定至另一表示/投影/纯分类节点。
4. **`AX-04`（业务投影派生性）**：任意业务投影（BOM、系统清单、审评视图）仅为 $\mathrm{UEO}$ 及限定断言的只读派生视图，不得反向篡改核心对象身份。
5. **`AX-05`（类型/角色/功能与实体正交）**：分类标签（Type）、工程角色（Role）与功能描述（Function）不得取代 $\mathrm{UEO}$ 身份成为表示锚点。
6. **`AX-06`（配置适用性与双时态无前瞻）**：
   - 区间非空：$\forall a.\; t_{\mathrm{from}}(a) < t_{\mathrm{to}}(a)$；
   - 配置与时间适用性：$\mathrm{applicable}(a, c, t) \iff \mathrm{cfg}(a) = c \land t_{\mathrm{from}}(a) \le t < t_{\mathrm{to}}(a)$；
   - **无前瞻原则（No-Lookahead）**：在任意截点 $t_{\mathrm{as\_of}}$ 下的历史回放中，若 $t_{\mathrm{as\_of}} < t_{\mathrm{rec}}(a)$，则断言 $a$ 不可见；默认回放（`allow_prospective = false`）同时要求 $t_{\mathrm{valid}} \le t_{\mathrm{as\_of}}$。
7. **`AX-07`（断言五元正交限定）**：任意合格断言必须显式限定五项元数据：$\langle \mathrm{ValueRole}, \mathrm{Context}, \mathrm{Cfg}, \mathrm{Provenance}, \mathrm{AuthorityHolder} \rangle$，禁止无上下文、无溯源的裸值进入权威账本。
8. **`AX-08`（八路治理门控完备性）**：任意受控升格或签发决定必须经由完整非空门控向量（身份 $I$、边界/映射 $M$、配置/快照 $C$、业务/裕量 $B$、双时态 $T$、证据闭包 $E$、人类权威 $A$、传播/冲突 $P$）按强 Kleene 三值逻辑求值，仅当全为 $\mathbf{T}$ 时放行。
9. **`AX-09`（历史不可变与替代不删）**：工程断言一经写入历史账本，**永不物理删除、永不原地置假或覆盖篡改**；设计演化必须以新断言替代旧断言（旧断言迁移为 `Superseded`），并在任意有限步合法账本迁移（`supersede` / `recalc`）后保持历史可查。
10. **`AX-10`（冲突吸收与阻断优先，含 `D-H5`）**：同一 $(\mathrm{ueo}, \mathrm{prop}, \mathrm{cfg}, \mathrm{value\_role})$ 上若出现有效时间区间重叠的 `Active` 断言，或跨表征不变量失配，系统必须 **fail-closed** 拒绝静默并存并记入受控冲突集 `BLOCK_SET`。
11. **`AX-11`（治理关系与阻断隔离）**：仅显式类型化、受规则治理且未被阻断的工程关系可参与影响传播；无类型关系或阻断边不得渗透至确认影响集。
12. **`AX-12`（人类治理权威闭包）**：任何合格工程权威断言（`Design`、`Calculated`、已批准 `GranMap`）的最终权威持有者必须为 $\mathrm{HumanGoverned}$；AI 模型、求解器或自动化脚本（$\mathrm{AIOrTool}$）永不得越权充当最终签核权威。

> **由核心公理直接派生的五条高阶元定理（M1–M5，Z3 5.5.0 已机械化验证）**：
> - **M1（AI/工具非权威闭包）**：由 `AX-07 + AX-12` 推出所有合格断言权威必为人类。
> - **M2（锚定本体纯洁性）**：由 `AX-01 + AX-03 + AX-04 + AX-05` 推出表示与投影永不自锚定或坍缩。
> - **M3（衔接区间零重叠与历史兼容共存）**：由 `AX-06 + AX-09` 推出相邻半开区间无边界重叠且 `Superseded`/`Active` 无矛盾共存。
> - **M4（确认影响单调收缩）**：由 `AX-11` 推出 $C_\sigma \subseteq P_\sigma$ 且阻断/未类型化边被绝对隔离。
> - **M5（并行路径传播良态性）**：由 `DIS-L1-001` 路径算子保证并行旁路保活与单调性（已在 Lean 4 推广至无界任意图）。

---

## 三、面向二三维与计算分析一体化的扩展公理（`EXT-01`–`EXT-07`）

为解决工业现场 P&ID（2D）、三维装配（3D）与多物理场分析（CAE）割裂的痛点，在 12 公理核心之上增设 7 条正交候选扩展公理：

### `EXT-01`（三类工程表示严格互斥）
$$\forall r \in \mathrm{Rep}.\; \neg(\mathrm{is2D}(r) \land \mathrm{is3D}(r)) \land \neg(\mathrm{is3D}(r) \land \mathrm{isCAE}(r)) \land \neg(\mathrm{is2D}(r) \land \mathrm{isCAE}(r))$$
禁止将同一工程表示实例同时宣称为不同专业表示类（例如将 2D 原理图符号冒充 CAE 求解模型）。

### `EXT-02`（跨对象 CAE 升格重放阻断）
$$\forall p \in \mathrm{CAEPackage}, r \in \mathrm{Rep}.\; \mathrm{PromoteSuccess}(p, r) \implies \mathrm{isCAE}(r) \land \mathrm{ueo}(p) = \mathrm{anchor}(r)$$
CAE 分析包只能晋升至其关联 CAE 表示所锚定的同一 $\mathrm{UEO}$，严禁将对象 $A$ 的分析证据跨对象重放挂接到对象 $B$。

### `EXT-03`（跨表征不变量失配强制阻断，含缺失即阻断 `L4-L2`）
对于任意已批准的跨粒度映射 $m \in \mathrm{GranMap}$ 及其声明的不变量参数集合 $\mathrm{invariantParams}(m)$：
1. 一致性检查**必须强制并入**全部已批准映射的 $\mathrm{invariantParams}(m)$，禁止调用方通过传入缩小的子集参数或空参数绕过检查；
2. 对任意 $k \in \mathrm{invariantParams}(m)$ 与任意跨端表示对 $(r_1, r_2)$，参数匹配定义为：
   $$\mathrm{ParamMatch}(v_1, v_2) \iff \exists x.\; v_1 = \mathrm{some}(x) \land v_2 = \mathrm{some}(x)$$
   即参数值不等，或任一端/两端缺失（`none`），均构成失配并强制进入 `BLOCK_SET`。

### `EXT-04`（输入配置快照有效性与不可覆盖历史锁）
$$\mathrm{SnapshotValid}(p, c) \iff \mathrm{snapHash}(p) = \mathrm{activeSnapHash}(c) \land \neg\mathrm{superseded}(\mathrm{snapHash}(p))$$
配置快照采取追加式历史链存储；一旦新快照冻结，旧快照标记为 `SUPERSEDED` 且保留历史哈希，基于旧快照生成的 CAE 求解包立即判定为 `STALE_INPUT` 而不可升格。

### `EXT-05`（CAE `ToolOutput → Calculated` 四步原子升格与降级规则）
外部接口禁止直接写入 `value_role = Calculated`。任意 `ToolOutput` 升格为权威 `Calculated` 断言，必须在一个**原子不可分割事务**中同时满足四步门控：
1. **P1（身份与快照锁）**：满足 `EXT-02`（同对象）与 `EXT-04`（最新快照匹配）；
2. **P2（证据闭包）**：求解器版本、载荷工况、网格/模型摘要与输入文件哈希全部非空非空白；
3. **P3（工程裕量与 NCR 降级，`D-L4`）**：若 `margin_ok = false`，**绝不可产出 `Calculated`**；仅在显式允许记录 NCR 时写入 `NCRDegraded` 事实并保持阻断；
4. **P4（人类治理签核与非空强 Kleene 全 `T`，`L4-L1` / `D-L5`）**：签核主体经注册表核验为 $\mathrm{HumanGoverned}$，门控列表非空（`gates ≠ []`），且强 Kleene 折叠结果为 $\mathbf{T}$；任一门控为 $\mathbf{U}$ 时返回 `HOLD_UNKNOWN_EVIDENCE` 阻断升格。

### `EXT-06`（无界一般有向图路径级变更传播，`DIS-L1-001` + `D-L6` + `L4-M1`）
在任意无界有向图 $G = (V, E, \mathrm{typed}, \mathrm{confirmed}, \mathrm{stopped}, \mathrm{stopEdge})$ 上（其中 $\mathrm{confirmed}(u,v) \implies \mathrm{typed}(u,v) \implies E(u,v)$），归纳定义：
- **拓扑可达集 $R_\sigma(u, v)$**：存在从 $u$ 到 $v$ 的有向边路径；
- **潜在影响集 $P_\sigma(u, v)$**：存在从 $u$ 到 $v$ 的类型化路径，且**路径上全部顶点（含源点 $u$、所有中间点、终点 $v$）均不命中 $\mathrm{stopped}$，路径上每条边均不命中 $\mathrm{stopEdge}$**；
- **确认影响集 $C_\sigma(u, v)$**：满足与 $P_\sigma$ 相同的全前缀顶点与边级止损条件，且路径上每条边均满足 $\mathrm{confirmed}(x, y)$。

已在 Lean 4.37.0 对**任意无界图 $V : \mathrm{Type}$** 机器证明四条核心定理：
1. **单调包含链**：$\forall u, v.\; C_\sigma(u, v) \implies P_\sigma(u, v) \implies R_\sigma(u, v)$；
2. **并行旁路保活**：当从 $u$ 到 $v$ 存在一条未被阻断的有效并行路径时，阻断另一条替代分支（顶点或边）不消除 $P_\sigma(u, v)$；
3. **端点与边级止损有效性**：源点或终点命中 $\mathrm{stopped}$，或单跳必经边命中 $\mathrm{stopEdge}$，必然推出 $\neg P_\sigma(u, v)$；
4. **割集阻断完备性**：若从 $u$ 到 $v$ 的所有有效路径均被某顶点/边割集截断，则 $\neg P_\sigma(u, v)$。

### `EXT-07`（显式跨粒度映射基数与人类治理契约，`D-M11` + `L4-L4`）
多表示类（含 1:1 等计数及 1:N / N:1 跨粒度）间的一致性放行必须依托**显式、已批准、由人类治理权威签批的 `GranMap`**，并强制满足：
1. **非空且互不相交**：$\mathrm{srcReps} \neq \emptyset$，$\mathrm{dstReps} \neq \emptyset$，且 $\mathrm{srcReps} \cap \mathrm{dstReps} = \emptyset$；
2. **严格基数匹配**：`1:1` 要求 $|\mathrm{src}|=1 \land |\mathrm{dst}|=1$；`1:N` 要求 $|\mathrm{src}|=1 \land |\mathrm{dst}| \ge 2$；`N:1` 要求 $|\mathrm{src}| \ge 2 \land |\mathrm{dst}|=1$；
3. **作用域与权威闭合**：全部引用表示存在且锚定于同一 $(\mathrm{ueo\_scope}, \mathrm{cfg})$，且 `authority.actorType = HumanGoverned`；注册后对象不可变，禁止覆盖既有映射 ID。

---

## 四、工程落地与数据底座架构原则（L0–L3 与审计链契约）

为防止 UEOT 在工程实践中异化为“试图吞并所有 CAD/CAE 几何内核的超级数据库”，`UEOT-V1.1-EXT` 规定四层轻量治理架构：

- **L0（专业工具与开放格式适配层）**：保留原生 P&ID（DEXPI/Proteus XML）、3D CAD（STEP AP242）与 CAE 求解工具；适配器对空合式文档或畸形输入必须 **fail-closed** 拒收。
- **L1（不可变标识与双时态持久化存储层）**：以关系型 ACID 事务库（Phase 1 原型为 SQLite WAL）持久化核心实体、对象关系与双时态断言，读接口返回全新冻结反序列化对象以隔离存储状态。
- **L2（治理内核与冲突吸收层）**：执行 8 路强 Kleene 门控、单事务原子 CAE 升格、`GranMap`/`occupies` 跨层核查、`DIS-L1-001` 传播计算与 `BLOCK_SET` 冲突吸收。
- **L3（可验证审计哈希链与外部锚定层，`P1-H1`）**：每次关键写入在**同一数据库事务**内计算全部受审计业务表的规范化状态摘要 `state_hash`（SHA-256），并写入追加式 `audit_ledger`（`prev_hash → entry_hash`）。库内自检可检出任何单表篡改、增删行或仅截断审计链尾；防“整库同步回滚+链尾联合截断”则必须配合外部只读检查点（`export_audit_checkpoint()`）锚定校验。

---

## 五、非空真见证、诚实边界与未验证事项

1. **构造性非空真见证**：在 `UEOT/Witness.lean` 中已基于合成安全注入泵管系（`SSC-001`）构造显式模型，机器证明 `thm_model_consistent : ∃ M, WellFormedModel M`（证明本候选公理系统无内部矛盾）。
2. **已知低级别残留（如实保留，不隐藏）**：
   - 形式化层：`L4-R2-L1`（`AssertionStatus` 仅两构造子）、`Lean 4 ↔ Z3` 编码翻译双射尚未机械证明；
   - 工程原型层：单进程 CPython 内存副本反射边界（`R3-L1`/`R3-L2`/`P1-L2`）、审计链整库替换依赖外部锚点（`P1-R2-I1`）。
3. **正式升格前必须完成的外部验证**：
   - 真实核电脱敏 SSC 变更包 + 独立核电 SME 盲评 + 正/零/负净收益对称度量（解锁 `CL-010a/b` 与 `Industrial Validation`）；
   - 6 项付费 ISO/IEC 标准正文逐条比对（解锁 `UNKNOWN` 合规状态）；
   - 多进程高并发与 WAL 断电崩溃恢复生产级压测。
