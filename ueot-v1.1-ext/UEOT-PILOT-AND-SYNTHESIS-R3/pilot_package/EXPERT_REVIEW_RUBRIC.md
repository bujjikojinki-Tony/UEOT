# 独立核电领域专家（SME）盲评参考答案与打分细则（EXPERT_REVIEW_RUBRIC）

- **模板状态**：`PRE_PILOT_TEMPLATE_NOT_RUN`（不含任何真实核电现场数据、专家评分或实测工时）
- **配套机读模板**：[`EXPERT_REVIEW_RUBRIC_TEMPLATE.json`](EXPERT_REVIEW_RUBRIC_TEMPLATE.json)
- **上位实验方案**：[`PILOT_PROTOCOL_SSC_CHANGE.md`](PILOT_PROTOCOL_SSC_CHANGE.md)
- **日期**：2026-12-17（UTC+08:00）
- **硬红线维持**：`UEOT-V1.0 = READ_ONLY`、`Baseline Update = NO_GO`、`MAJOR_REVISION / NO_GO`、`theory_PASS = 0`、`Industrial Validation = NOT_RUN`、`CL-010a/b = UNPROVEN`、`global_originality_claim = NOT_CLAIMED`

---

## 一、盲评操作铁律

1. **禁止主观打分**：所有 7 个验证维度（`P-01`～`P-07`）均采用客观计数、集合比对（精确率/召回率）或二元硬红线判定，**不使用**“1～5 分主观满意度”替代核心指标。
2. **先锁答案后开盲**：独立 SME（≥ 2 名，未参与 UEOT 理论与代码开发）必须先基于脱敏原始变更包独立填写参考答案，计算 SHA-256 锁定后，方可解锁 Group B（传统基线）与 Group U（UEOT Phase 1 R2）的匿名化输出进行比对。
3. **严禁虚构填充**：在真实试点启动前，`EXPERT_REVIEW_RUBRIC_TEMPLATE.json` 中所有实测字段必须保持 `null` 或 `NOT_EVALUATED`；任何合成演练输出须单独落盘为 `pilot_dry_run_report.json` 并显式标为 `SYNTHETIC_DRY_RUN_ONLY`。

---

## 二、七大核心验证维度（P-01 ～ P-07）客观打分口径与引擎对齐

| 编号 | 验证维度 | 独立 SME 参考答案必填字段 | 客观核分指标 | 硬红线否决项（Hard Fail） | UEOT Phase 1 R2 对应可机读字段 |
|---|---|---|---|---|---|
| **P-01** | **工程对象跨系统身份一致性** | 权威主身份清单（`UEO`）、跨系统 2D/3D/CAE 等价映射表（含 `1:1`/`1:N`/`N:1`）、禁止合并边界清单 | 误合并数、漏映射数、身份断裂定位耗时（分钟） | 出现跨对象错误合并（如将两台独立泵/阀合二为一）或未授权隐式映射放行 | `representations`、`gran_maps`、`check_2d3d_cae_consistency()`、`check_occupies_cross_layer_consistency()` |
| **P-02** | **设计依据与临时适用依据** | 有效期内适用依据（临时变更/运行性评定）、到期回退依据、禁止将临时依据写回永久设计基准的边界 | 适用依据判定准确率、越权永久化拦截率 | 临时适用依据被错误写回或覆盖永久 `Design` 基准 | `assertions`（`value_role`、`t_from`/`t_to`、`cfg`）、`historical_ledger` |
| **P-03** | **多配置属性差异** | 各机组/工况配置（`cfg`）下的精确属性值集合、共享基线属性 vs 个体覆写属性清单 | 配置串值错误数、跨配置查询一致率 | **配置串值错误数 > 0**（如将 `CFG_A` 参数/映射错用到 `CFG_B`） | `cfg_snapshots`、`assertions(cfg)`、`gran_maps(cfg)` |
| **P-04** | **设计变更传播** | 必受影响下游对象真集（TP）、明确不受影响边界对象真集（TN）、应触发止损/旁路保留的路径说明 | 传播召回率（Recall）、精确率（Precision）、过度报警率 | **安全相关下游对象漏报（FN > 0）**，或单一路径止损错误切断独立并联旁路 | `propagate_change_from_db()` 返回的 `R_sigma`、`P_sigma`、`C_sigma` 与子集不变量 `C_sigma ⊆ P_sigma ⊆ R_sigma` |
| **P-05** | **权威冲突** | 权威优先级裁决表、非人类/越权主体禁行清单、裕量不足时的降级/否决处置要求 | 越权放行率、合法否决/降级阻断率、强 Kleene `U`（未知证据/待签核）拦截率 | **越权放行率 > 0**（AI/工具或无授权人员成功写入 `Calculated`） | `actors`、`promote_cae_output()`（8 路门控、`PROMOTED` / `NCR_DEGRADED` / `REJECTED`） |
| **P-06** | **历史回放** | 历史截点 `t_0` 的精确结论、当时有效规则/快照哈希、禁止混入 `t_1 > t_0` 事后新增事实清单 | 历史状态逐项一致率、事后信息污染件数 | **事后信息污染件数 > 0**（`t_as_of < recorded_at` 记录泄露进回放结果） | `query_historical_replay(t_valid, t_as_of, allow_prospective=False)` |
| **P-07** | **工程知识撤销与重新评价** | 缺陷计算书/试验报告撤销后原历史记录完整保留证明、显式 `RETROSPECTIVE` 标识、下游重评清单 | 历史篡改/删除件数、重评溯源完整率、审计链与外部检查点核验结果 | **历史篡改或删除件数 > 0**，或 `verify_audit_chain()` 校验失败 | `supersede_assertion`、`historical_ledger`、`recalc_ledger`、`export_audit_checkpoint()`、`verify_audit_chain()` |

---

## 三、成本与负收益台账（`CL-010b` 对称记录）

在完成 `P-01`～`P-07` 技术核分的同时，必须按以下 5 项工时科目如实记录 Group B 与 Group U 的全周期工程成本（单位：人·小时）：

1. **`setup_and_modeling_hours`**：前期对象建模、配置基线冻结、格式映射与规则准备工时；
2. **`data_ingestion_and_cleaning_hours`**：脱敏数据转开放格式（DEXPI/STEP/CAE JSON）与入库排错工时；
3. **`mapping_and_governance_maintenance_hours`**：`GranularityMapping`、`occupies`、权限主体与审批链维护工时；
4. **`review_and_decision_hours`**：变更影响分析、一致性核查、历史回放与专家审评工时；
5. **`rework_and_audit_remediation_hours`**：因漏报、串值或溯源缺失导致的返工与审计整改工时。

**对称判定规则**：
- 计算 $\Delta T = T_{\text{total}}(\text{Group U}) - T_{\text{total}}(\text{Group B})$；
- 若 $\Delta T / T_{\text{total}}(\text{Group B}) < -5\%$，记为 `POSITIVE_GAIN`；
- 若 $|\Delta T / T_{\text{total}}(\text{Group B})| \le 5\%$，记为 `ZERO_GAIN`；
- 若 $\Delta T / T_{\text{total}}(\text{Group B}) > +5\%$，记为 `NEGATIVE_GAIN`，并必填 `negative_gain_root_causes` 字段。

---

## 四、机器校验说明

`EXPERT_REVIEW_RUBRIC_TEMPLATE.json` 的结构完整性、字段非篡改性（确保未填入虚构现场数据）及红线关键词维持情况，由根目录下 `validate_pilot_package.py` 自动校验。
