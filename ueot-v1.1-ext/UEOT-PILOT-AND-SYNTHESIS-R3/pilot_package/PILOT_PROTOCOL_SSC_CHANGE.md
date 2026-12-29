# 核电 SSC 设计变更独立工业试点预登记实验方案（PILOT_PROTOCOL_SSC_CHANGE）

- **方案编号**：`UEOT-PILOT-SSC-2026-V1`（承接 `UEOT-011 / WP011-F`）
- **落盘位置**：`UEOT-PILOT-AND-SYNTHESIS/pilot_package/PILOT_PROTOCOL_SSC_CHANGE.md`
- **日期**：2026-12-17（UTC+08:00）
- **当前状态**：`PRE_PILOT_TEMPLATE_NOT_RUN`（预登记准备包，待 Sunny 独立审验；严禁自标 `CLOSED`）
- **被测候选引擎（只读引用）**：`UEOT-DATA-BASE-PHASE1-R2/`（`SHA256SUMS.txt` = `51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae`）

> **强制维持的硬红线（零放宽）**
> - `UEOT-V1.0 = READ_ONLY` | `Baseline Update = NO_GO` | `MAJOR_REVISION / NO_GO`
> - `theory_PASS = 0` | `Industrial Validation = NOT_RUN`
> - `CL-010a = UNPROVEN` | `CL-010b = UNPROVEN` | `global_originality_claim = NOT_CLAIMED`
> - `PRE_PILOT_TEMPLATE_NOT_RUN` | `SYNTHETIC_DRY_RUN_ONLY`
> - 本方案未包含任何真实核电厂现场数据、真实专家评分或实测工时；在满足第 5 节全部准入门槛并完成独立盲评归档前，`Industrial Validation` 必须永久维持 `NOT_RUN`。

---

## 一、试点目标与适用范围

本预登记实验方案用于在**外部获授权的真实/脱敏核电工程数据**与**独立核电领域专家（SME）**到位后，以可复现、防事后挑选（no p-hacking / no cherry-picking）的方式，客观检验 `UEOT-V1.1-EXT`（Phase 1 R2 数据底座原型）在核电安全重要构筑物、系统和部件（SSC）设计变更（ECN/DMR）场景下的实际工程表现。

1. **典型目标对象范围**：安全级流体/仪控联动子系统（例如安全注入、余热排出或主给水支路中的泵/电动隔离阀、相关管段、抗震支吊架、供电回路及 I&C 联锁逻辑节点）。
2. **核心检验命题**：
   - **`CL-010a`（一致性与变更治理有效性命题，当前 `UNPROVEN`）**：在跨 2D P&ID / 3D CAD / CAE / 构型基线的 SSC 设计变更中，UEOT 语义控制面相较传统台账/文档基线，是否显著降低跨层身份断裂、越权升格、漏报变更传播及历史回放污染。
   - **`CL-010b`（全生命周期净工程成本命题，当前 `UNPROVEN`）**：计入前期本体建模、`GranularityMapping`/`occupies` 维护、适配器校验与人员学习成本后，UEOT 在完整变更周期内是否产生净正向效率收益，抑或呈现零收益/负收益。

---

## 二、脱敏接入与数据安全规范

任何外部工程数据在进入试点环境前，必须完成以下 5 项脱敏与授权门控，缺一不可：

| 门控编号 | 脱敏与授权要求 | 验收凭证 | 失败处置 |
|---|---|---|---|
| **DES-01** | **数据来源书面授权**：由数据提供方（设计院/核电业主/科研院所）签署明确授权书，确认允许用于学术/技术试点验证 | 签字授权文件哈希存档 | **NO_GO（拒绝接入）** |
| **DES-02** | **受控信息剥离**：彻底剔除核安全敏感参数、出口管制技术细节、厂商专有求解器二进制与涉密图纸图签 | 数据提供方脱敏审查表 | **NO_GO（拒绝接入）** |
| **DES-03** | **位号与人员匿名化**：真实机组名、系统位号、设备编码及审批人姓名统一映射为匿名标识符（如 `SSC-ANON-001`、`SME-A`），映射表仅留存于提供方侧 | 匿名化对照核验清单 | **NO_GO（拒绝接入）** |
| **DES-04** | **开放格式边界核对**：2D P&ID 采用 DEXPI/Proteus XML 子集，3D CAD 采用 ISO 10303-21 STEP AP242 明文子集，CAE 输出采用带哈希指纹的结构化 JSON 摘要（求解器原始场文件留原地） | 适配器预检报告（零空文档静默通过，符合 `P1-M1`） | 退回补齐或记录格式不兼容项 |
| **DES-05** | **物理隔离运行**：试点 SQLite 数据库与外部审计检查点存放在独立隔离目录，严禁污染只读基线目录与 `UEOT-V1.0` | 独立工作目录哈希清单 | **NO_GO** |

---

## 三、传统基线 vs UEOT Phase 1 R2 配对盲评实验设计

### 3.1 对照组与实验组定义
- **对照组（Traditional Baseline, Group B）**：核电工程现行主流流程——静态文档/PDF 图纸 + 关系型设备台账（Excel/扁平 PLM 导出表） + 人工核对清单与会议纪要。
- **实验组（UEOT Phase 1 R2, Group U）**：`UEOT-DATA-BASE-PHASE1-R2/` SQLite 持久化引擎 + 开放格式适配器 + `GranularityMapping` / `occupies` 一致性核查 + 4 步 CAE 升格门控 + `DIS-L1-001` 路径级传播（$R_\sigma / P_\sigma / C_\sigma$）+ 双时态历史回放与状态绑定审计链。

### 3.2 独立 SME 资质与双盲隔离流程
1. **专家人数与利益隔离**：至少 **2 名**具备 5 年以上核电设计、构型管理（CM）或独立安全审评（IV&V）经验的独立工程师；不得参与过 UEOT 理论撰写、代码实现或历史评审。
2. **第一阶段（参考答案锁定）**：在未接触 UEOT 输出前，独立 SME 仅凭脱敏后的原始工程变更包，独立填写 `EXPERT_REVIEW_RUBRIC_TEMPLATE.json` 中的 `P-01`～`P-07` 参考答案（Ground Truth）；若两位 SME 存在分歧，记录分歧率并由第三位资深审评人仲裁；最终参考答案文件计算 SHA-256 并**永久锁定**。
3. **第二阶段（配对盲评执行）**：
   - 同一组脱敏变更任务（建议不少于 6 个覆盖 `P-01`～`P-07` 的变更包）分别在 Group B 与 Group U 上执行；
   - 采用 AB/BA 交叉平衡顺序（Counterbalanced Crossover）消除学习顺序偏差；
   - 输出结果去除系统来源标识后，交由独立 SME 对照已锁定的参考答案按客观口径逐项核分。
4. **不可篡改记录**：所有运行日志、输入输出包、外部审计检查点与打分 JSON 均纳入 SHA-256 归档。

---

## 四、对称双向收益度量协议（正收益 / 零收益 / 负收益）

为防止证实偏见并严格检验 `CL-010a` 与 `CL-010b`，本试点强制采用**对称三态判定（`POSITIVE_GAIN` / `ZERO_GAIN` / `NEGATIVE_GAIN`）**，必须同等详尽地记录零收益与负收益情景：

| 检验命题 | 客观度量指标 | 正收益（`POSITIVE_GAIN`）判据 | 零收益（`ZERO_GAIN`）判据 | 负收益（`NEGATIVE_GAIN`）判据 |
|---|---|---|---|---|
| **`CL-010a`（准确性与安全治理）** | `P-01`～`P-07` 漏报率、误报率、越权放行率、历史篡改率、配置串值错误数 | Group U 在安全红线指标上全为 0，且召回率/一致率显著高于 Group B（且过度报警率未恶化） | Group U 与 Group B 在 7 维核心指标上无统计/工程实质差异 | Group U 出现更高过度报警（疲劳告警）、格式解析丢项导致漏报，或任意安全红线项 > 0 |
| **`CL-010b`（全周期净工程成本）** | 总人时 $T_{\text{total}} = T_{\text{setup}} + T_{\text{ingest}} + T_{\text{mapping}} + T_{\text{review}} + T_{\text{rework}}$（单位：人·小时） | 含前期建模与维护成本在内，Group U 总人时低于 Group B（或返工工时节余严格大于建模开销） | $|T_{\text{total}}(U) - T_{\text{total}}(B)| / T_{\text{total}}(B) \le 5\%$ | Group U 前期建模、`GranMap` 维护、格式清洗与学习成本高于节省的核对/返工工时，导致净人时增加 |

> **强制诚实记录规则**：若实验出现 `ZERO_GAIN` 或 `NEGATIVE_GAIN`，**禁止**通过剔除异常样本、事后修改指标权重或缩窄任务集来改写结论；必须在最终报告中如实发布负收益根因分析（例如适配器覆盖不足、建模粒度过细或培训成本过高）。

---

## 五、Go / No-Go 准入与退出门槛

### 5.1 试点启动准入（Entry Gate，全部满足方可从 `NOT_RUN` 进入 `RUNNING`）
1. **数据授权与脱敏闭合**：`DES-01`～`DES-05` 全部通过并归档哈希。
2. **独立 SME 就位**：至少 2 名利益隔离的核电 SME 签署盲评协议并锁定参考答案哈希。
3. **前置技术压测闭合**：第 7 节“高并发写入与 SQLite WAL 崩溃恢复前置项”全部实测通过（若试点涉及多用户并发写入）。
4. **标准合规边界明确**：第 6 节“6 项付费 ISO/IEC 标准正文核对表”状态明确记录（未采购正文前，试点报告严禁作条款级标准合规宣称）。

### 5.2 试点退出与裁决门槛（Exit Gate）
- **安全硬红线（任一触发即直接 `NO_GO`）**：
  - `P-03` 配置串值错误数 > 0；
  - `P-04` 安全相关变更传播漏报（False Negative） > 0；
  - `P-05` 越权放行率 > 0（非人类/无授权主体成功升格 `Calculated`）；
  - `P-06` 历史回放混入 `t_1 > t_0` 事后信息 > 0；
  - `P-07` 历史账本记录被删除或原地篡改 > 0；
  - 审计哈希链与外部检查点核验失败 > 0。
- **工程收益判定**：
  - 仅当全部安全硬红线为 0 **且** `CL-010a` 达成 `POSITIVE_GAIN` 时，方可考虑将 `Industrial Validation` 从 `NOT_RUN` 更新为相应实证级别；
  - `CL-010b` 的 `POSITIVE_GAIN` / `ZERO_GAIN` / `NEGATIVE_GAIN` 结论独立报告，不与 `CL-010a` 混同；
  - 任何试点结论均不自动修改只读基线 `UEOT-V1.0`，基线升版须另行独立评审。

---

## 六、6 项付费 ISO/IEC 国际标准正文合规核对表（前置项）

截至 2026-12-17，以下 6 项付费国际标准正文**均未打开**，当前合规状态统一诚实标注为 **`UNKNOWN`**。在采购正版标准正文并由独立标准专家完成逐条核对前，严禁在任何试点材料或对外报告中作条款级合规宣称：

| 序号 | 标准编号 | 标准主题与 UEOT 对接点 | 当前正文状态 | 试点前/中待核对的具体条款范围 | 条款级合规宣称 |
|---|---|---|---|---|---|
| **ISO-01** | `ISO/IEC 21838-2:2021` | Basic Formal Ontology (BFO) 顶层本体对齐 | **`UNKNOWN`** | 连续体/发生体（Continuant / Occurrent）划分与 `UEO`/`occupies` 关系的公理一致性 | **禁止宣称** |
| **ISO-02** | `ISO/IEC 9075-2:2023` | SQL/Foundation 双时态表（Application-Time / System-Versioned） | **`UNKNOWN`** | `valid_from/valid_to` 与 `recorded_at` 双时态区间边界及 `WITHOUT OVERLAPS` 语义差异 | **禁止宣称** |
| **ISO-03** | `ISO 10007:2017` | 构型管理（Configuration Management）指南 | **`UNKNOWN`** | 基线冻结（`cfg_snapshots`）、变更控制委员会（CCB）签核与构型状态纪实（CSA）要求 | **禁止宣称** |
| **ISO-04** | `IEC 81346-1:2022 & ISO 81346-10:2022` | 工业系统参考标识与核电/电厂特定视角 | **`UNKNOWN`** | 功能视角（`=`）、产品视角（`-`）、位置视角（`+`）与 `FP_UEO`/`PhysicalInstance` 映射规范 | **禁止宣称** |
| **ISO-05** | `ISO 15926` 系列 | 过程工业全生命周期数据集成（含 DEXPI 底层参考数据库 RDL） | **`UNKNOWN`** | RDL 类别映射、时空部分（temporal part）与 `GranularityMapping` 粒度转换边界 | **禁止宣称** |
| **ISO-06** | `ISO 23726-3` | Industrial Data Ontology (IDO) 工业数据本体 | **`UNKNOWN`** | 工业资产角色/功能位置/物理对象三元区分与 UEOT 语义控制面的映射一致性 | **禁止宣称** |

---

## 七、高并发写入与 SQLite WAL 崩溃恢复前置项（工程准入压测）

Phase 1 R2 目前在单进程顺序写入下验证了 12 张业务表与 `audit_ledger` 的 `state_hash` 事务绑定（`P1-H1`）以及 `promote_cae_output` 单事务原子性（`P1-M3`），但**尚未进行多进程高并发写入与异常断电/崩溃恢复压测**。若试点部署需支持多工程师并行操作，启动前必须完成以下前置压测并归档证据：

| 前置项编号 | 压测目标 | 必须验证的故障与边界场景 | 合格判据 | 当前状态 |
|---|---|---|---|---|
| **PRE-CONC-01** | **多进程并发写入序列化** | 8～16 个独立进程同时调用 `promote_cae_output` / `freeze_cfg_snapshot` / `ingest_*`，验证 SQLite `BEGIN IMMEDIATE` + `busy_timeout` 下的锁竞争与重试行为 | 无 `database is locked` 未捕获崩溃；`audit_ledger.seq` 严格连续无跳号；`verify_audit_chain()` 返回 `valid = true` | **`NOT_RUN`** |
| **PRE-CONC-02** | **WAL 异常崩溃恢复（SIGKILL）** | 在事务提交前后随机注入 `SIGKILL` 强制终止进程，重启后执行 SQLite WAL recovery 与 `PRAGMA integrity_check` | 数据库无损坏；无半提交状态（如包为 `PROMOTED` 但无对应断言或无审计行）；重算 12 表 `state_hash` 与链尾完全一致 | **`NOT_RUN`** |
| **PRE-CONC-03** | **外部检查点落盘与回滚检测** | 模拟文件系统级整库回滚到历史快照，使用库外持久化检查点 `(head_seq, head_hash, state_hash)` 校验 | 100% 检出 `AUDIT_TAIL_TRUNCATED_BELOW_MIN_SEQ` 或 `EXTERNAL_CHECKPOINT_HEAD_HASH_MISMATCH` | 单进程逻辑已在 `T-R2-H1b` 验证；多进程外部存储集成 **`NOT_RUN`** |
| **PRE-CONC-04** | **大批量工程包吞吐与 `state_hash` 性能基线** | 在 10,000+ 表示对象与 50,000+ 断言规模下测量全表 `state_hash` 扫描延迟 | 明确给出单次事务延迟上限；若超过试点交互阈值（如 > 2s），需在 Phase 2 评估增量 Merkle 树替代全表扫描 | **`NOT_RUN`** |

> **降级运行约束**：在 `PRE-CONC-01`～`PRE-CONC-04` 全部实测闭合前，任何试点仅允许以**单写入者（Single-Writer）+ 定时库外检查点归档**模式受控运行，严禁用于多用户高并发生产环境。
