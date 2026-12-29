# UEOT 数据底座 + 二三维 + 计算分析一体化 R3 不可变冻结加固与 Z3 EXT-07 补全说明

- **整改目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-2D3D-CAE-R3/`
- **依据的独立评审报告（只读）**：Sunny `INDEPENDENT_REVIEW_2D3D_CAE_R2.md`（SHA-256 `8cc859943293779e4cf6dadb7b731110f9d040cc18b1baba8c26aa2b50a14dfe`）
- **原 R1 只读基线（零改动）**：`UEOT-DATA-BASE-2D3D-CAE/`（`SHA256SUMS.txt` SHA-256 `1da30d54b22c3c064fe994e1c01d42b66dce94d8147e0baa9a06ffd817b69b13`，执行前后均核验 `9/9 OK`）
- **原 R2 只读基线（零改动）**：`UEOT-DATA-BASE-2D3D-CAE-R2/`（`SHA256SUMS.txt` SHA-256 `605e41e13072fe41890fe5f916bf3a3b5b8b1c4be9c67649eb18ccc150c7e027`，执行前后均核验 `13/13 OK`）
- **日期**：2026-12-16（UTC+08:00）
- **当前状态**：`R3_IMMUTABILITY_AND_EXT07_SUBMITTED_PENDING_SUNNY_INDEPENDENT_RETEST`（**未自标 `CLOSED`**，待 Sunny R3 独立复测裁决）

> **强制维持的硬红线（零放宽）**
> - `UEOT-V1.0 = READ_ONLY` | `Extension_Status = UEOT-V1.1-EXT_CANDIDATE_ONLY`
> - `MAJOR_REVISION / NO_GO` | `theory_PASS = 0` | `Industrial Validation = NOT_RUN`
> - `CL-010a / CL-010b = UNPROVEN` | `global_originality_claim = NOT_CLAIMED`
> - 原型证据标签：`SYNTHETIC_PROTOTYPE_MATCH_ONLY`
> - Z3 证据标签：`LOCAL_Z3_550_EXTENDED_VERIFIED_FINITE_DOMAIN_ONLY`

---

## 一、逐项缺陷整改对照表

### 1.1 原型 4 项新 HIGH 缺陷（`R2-H1..R2-H4` — 全面不可变冻结）

| 缺陷编号 | 对应探针 | 修改位置 | R2 缺陷行为 | R3 整改后行为 | 实跑验证 |
|---|---|---|---|---|---|
| **R2-H1** | `R2-A07` | `ueot_2d3d_cae_prototype.py` `GranularityMapping` / `register_gran_map` | 可变 dataclass，注册未批映射后可就地翻转 `gm.approved = True` 获得覆盖 | `GranularityMapping` 改为 `frozen=True`，内部 `src_reps`/`dst_reps`/`invariant_params` 规范化为 `tuple`；`register_gran_map` 禁止覆盖既有 `mid` 并入库不可变副本；翻转 `approved` 抛 `FrozenInstanceError` | `test_r3_immutability.py::T-R3-01` **PASS** |
| **R2-H2** | `R2-C10` | `ueot_2d3d_cae_prototype.py` `GranularityMapping` / `register_gran_map` | 注册 CFG_A 映射后可原地篡改 `cfg`/`src_reps`/`dst_reps` 劫持 CFG_B | `GranularityMapping` 全面冻结，修改 `cfg`/`src_reps`/`dst_reps` 均抛 `FrozenInstanceError`；CFG_B 仍返回 `BLOCK_SET / UNCOVERED_GRANULARITY_DIFF` | `test_r3_immutability.py::T-R3-02` **PASS** |
| **R2-H3** | `R2-B04` | `ueot_2d3d_cae_prototype.py` `QualifiedAssertion` / `supersede_assertion` / `query_historical_replay` | 写入 `Design` 后可原地改 `asn.value_role = "Calculated"`，回放可见 `Calculated` | `QualifiedAssertion` 改为 `frozen=True`，`value` 与 `provenance` 递归冻结并深拷贝隔离；原地改 `value_role` 抛 `FrozenInstanceError`；`supersede_assertion` 生成新不可变记录替换而非原地修改；回放返回深拷贝 | `test_r3_immutability.py::T-R3-03` **PASS** |
| **R2-H4** | `R2-B08` | `ueot_2d3d_cae_prototype.py` `Actor` / `register_actor` | 可变 dataclass，注册后可将 `Actor.actor_type` 从 `AI_OR_TOOL` 改成 `HUMAN_GOVERNED_AUTHORITY` 实现升格 | `Actor` 改为 `frozen=True` 不可变对象，原地改 `actor_type` 抛 `FrozenInstanceError`；BOT 升格继续被 `A_human_authority` 拒绝 | `test_r3_immutability.py::T-R3-04` **PASS** |

### 1.2 原型 7 项新 MEDIUM 缺陷（`R2-M1..R2-M7` — 封装、凭证与深拷贝收口）

| 缺陷编号 | 对应探针 | 修改位置 | R2 缺陷行为 | R3 整改后行为 | 实跑验证 |
|---|---|---|---|---|---|
| **R2-M1** | `R2-A02` | `ueot_2d3d_cae_prototype.py` `check_2d3d_cae_consistency` | `key_params=None` 抛出未捕获 `TypeError` | 对 `None`、裸 `str`/`bytes`、非字符串序列或含非字符串元素统一 fail-closed 返回 `BLOCK_SET / INVALID_KEY_PARAMS_TYPE` | `T-R3-05` **PASS** |
| **R2-M2** | `R2-B01` | `ueot_2d3d_cae_prototype.py` `UEOTSemanticControlPlane` | `_record_assertion_internal(..., allow_calculated=True)` 仍为可调用入口 | 彻底移除 `_record_assertion_internal` 与任何 `allow_calculated` 布尔开关；仅 `promote_cae_output` 持每实例私有凭证 `self.__calc_capability` 在 8 路全 `T` 后签发 `Calculated` | `T-R3-06` **PASS** |
| **R2-M3** | `R2-B02` | `ueot_2d3d_cae_prototype.py` `CAEPackage` / `UEOTSemanticControlPlane` | 模块级 `_INTERNAL_STATUS_TOKEN` 可被外部 `import` 用于伪造 `status=PROMOTED` | 移除模块级 `_INTERNAL_STATUS_TOKEN`；改为每实例私有凭证 `self.__status_token` 绑定 `CAEPackage`；未绑定或外部假令牌预绑定的包均被拒绝 | `T-R3-07` **PASS** |
| **R2-M4** | `R2-B07` | `ueot_2d3d_cae_prototype.py` `register_actor` | 同 `actor_id` 重复注册 last-write-wins，可将 BOT 覆盖为 HUMAN | `register_actor` 禁止覆盖已注册的同 `actor_id`（重复注册抛 `ValueError`） | `T-R3-04` **PASS** |
| **R2-M5** | `R2-B10` | `ueot_2d3d_cae_prototype.py` `UEOTSemanticControlPlane` 只读属性 | 内部字典/列表直接公开，外部可直接写 `cp.assertions[...]` 插入 `Calculated` | 全部内部存储私有化（`_assertions` 等），对外属性返回 `MappingProxyType` 或深拷贝 `tuple` 视图，直接赋值抛 `TypeError` | `T-R3-06` **PASS** |
| **R2-M6** | `R2-C04` | `ueot_2d3d_cae_prototype.py` `get_cfg_snapshot_history` / `query_historical_replay` | 浅拷贝返回历史记录，外部可将 `SUPERSEDED` 改回 `ACTIVE` | `get_cfg_snapshot_history` 与 `query_historical_replay` 均返回独立深拷贝，外部修改返回值不影响内部账本 | `T-R3-08` & `T-R3-03` **PASS** |
| **R2-M7** | `R2-C05` | `ueot_2d3d_cae_prototype.py` `freeze_cfg_snapshot` | `payload` 按引用存储，外部修改入参导致账本内容与哈希分叉 | `freeze_cfg_snapshot` 立即深拷贝 `snapshot_payload` 后再计算哈希并存储，外部修改入参不影响存储内容与哈希一致性 | `T-R3-08` **PASS** |

### 1.3 Z3 5.5.0 补全 `D-M11`（`EXT-07` Cardinality 与 1:N 集合编码）

| 整改项 | 修改位置 | R2 状态（Sunny 裁决） | R3 补全实现 | 实跑验证 |
|---|---|---|---|---|
| **D-M11（完整闭合）** | `run_2d3d_cae_z3_check.py`（`gm_has_src`, `gm_has_dst`, `src_count`, `dst_count`, `EXT-07`, `V-07`, `V-09`） | **PARTIAL**：一元 `gm_src_rep`/`gm_dst_rep`，无 cardinality 与 1:N 集合编码 | 升级为显式有限域成员关系 `gm_has_src(m, r)` 与 `gm_has_dst(m, r)`，编码非空（`|src|>=1, |dst|>=1`）、`src∩dst=∅`、精确基数（`1:1`、`1:N(N>=2)`、`N:1(N>=2)`）、作用域锚定、人类签批与跨成员参数失配阻断；泵参考见证包含 `1:2`（`GM_2D_3D_BL04`）与 `2:1`（`GM_3D_CAE_BL04`）；新增负向查询 `V-09` | 联合一致性 **sat**；`V-01..V-09` **9/9 unsat**（`V-09` 核 `EXT-07`）；`EXT-01..EXT-07` **7/7 消融非冗余**（移除 `EXT-07` 后 `V-07=sat` 且 `V-09=sat`）；`T-R3-09` **PASS** |

---

## 二、R3 实跑验证总览（全部实跑于 2026-12-16）

| 验证项 | 执行命令（`PYTHONDONTWRITEBYTECODE=1`） | 退出码 | 实跑结果摘要 | 日志 / JSON |
|---|---|---|---|---|
| 原型正常模式 | `python3 -B ueot_2d3d_cae_prototype.py --json prototype_results.json` | **0** | SC-01..06 **6/6 PASS** (`SYNTHETIC_PROTOTYPE_ALL_6_SCENARIOS_MATCHED`) | `prototype_run.log`, `prototype_results.json` |
| 原型故障注入 | `python3 -B ueot_2d3d_cae_prototype.py --fault-inject` | **1** | SC-03 FAIL + SC-05 FAIL，按预期退出码 1 | `prototype_fault_injection.log` |
| Z3 5.5.0 正常模式 | `.venv_z3/bin/python -B run_2d3d_cae_z3_check.py --json z3_2d3d_cae_results.json` | **0** | 联合一致性 **sat**；V-01..V-09 **9/9 unsat**；EXT-01..07 **7/7 消融非冗余 PASS**（1418.58 ms） | `z3_2d3d_cae_run.log`, `z3_2d3d_cae_results.json` |
| Z3 5.5.0 故障注入 | `.venv_z3/bin/python -B run_2d3d_cae_z3_check.py --fault-inject` | **1** | **V-04 = sat (FAIL)**；V-03 = unsat（核 `AX-07, AX-12`），V-09 = unsat（核 `EXT-07`），按预期退出码 1 | `z3_2d3d_cae_fault_injection.log` |
| R2 回归测试（全量） | `.venv_z3/bin/python -B test_r2_remediation.py --json r2_regression_results.json` | **0** | T-R2-01..T-R2-07 **7/7 PASS** | `r2_regression_run.log`, `r2_regression_results.json` |
| R2 回归测试（Python 3.13） | `python3 -B test_r2_remediation.py --prototype-only` | **0** | T-R2-01..T-R2-06 **6/6 PASS** | 同命令标准输出 |
| R3 不可变专项（全量） | `.venv_z3/bin/python -B test_r3_immutability.py --json r3_immutability_results.json` | **0** | T-R3-01..T-R3-09 **9/9 PASS** | `r3_immutability_run.log`, `r3_immutability_results.json` |
| R3 不可变专项（Python 3.13） | `python3 -B test_r3_immutability.py --prototype-only` | **0** | T-R3-01..T-R3-08 **8/8 PASS** | 同命令标准输出 |

---

## 三、明确未变更 / 留待后续的范围项（诚实声明）

以下 Sunny 报告中的非阻断范围项/GAP 在本轮 R3 中仍保持明确标注、未做越界宣称：
- **D-M4 (`A-10`)**：尚未实现带时态的 `occupies(UEO, FP, [t_from, t_to))` 跨层表示解析（已在文档 §2.1.1 标明边界）。
- **D-L4 (`B-11` GAP)**：裕量失败仍采用严格 `REJECT` 策略，未实现自动降级记 NCR 事实。
- **D-L5 (`B-12` GAP)**：强 Kleene 三值 `U` 保留在算子中供未来未知证据态扩展，当前原型门控产生 `T/F`。
- **D-L6 (`C-04` GAP)**：路径传播实现了 $R_\sigma$ 与 $P_\sigma$ 及其子集不变量，未实现人工确认集 $C_\sigma$。
- **未运行项**：仍未运行 Lean 4 无界证明、未接入真实 DEXPI/AP242/AP209 工业文件、未打开 6 项付费 ISO/IEC 正文；待 Sunny R3 独立复测裁决。
