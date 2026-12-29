# UEOT Phase 1 R2 定点整改说明（REMEDIATION_PHASE1_R2_NOTES.md）

- **整改目标目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-PHASE1-R2/`
- **依据评审报告**：Sunny《独立评审：UEOT Phase 1 数据底座工程原型》（`INDEPENDENT_REVIEW_PHASE1.md`，SHA-256: `1377e6b9ed35c4b88c925fa1acef4fdcad6a1d7a7f1f44289c2293b23712f264`）
- **只读基线零改动**：
  - Phase 1 R1（`UEOT-DATA-BASE-PHASE1/`）：`SHA256SUMS.txt` = `0b4045fb958a6ff9e346db490b7f9a0beb71231e04ca271576ad20f1e319a1fa`（20/20 `OK`）
  - R1 / R2 / R3：9/9、13/13、16/16 `OK`
- **日期**：2026-12-16（UTC+08:00）
- **裁决状态**：`PENDING_SUNNY_INDEPENDENT_REVIEW`（严禁自标 `CLOSED`）
- **硬红线维持**：`UEOT-V1.0 = READ_ONLY`、`MAJOR_REVISION / NO_GO`、`theory_PASS = 0`、`Industrial Validation = NOT_RUN`、`CL-010a/b = UNPROVEN`、`global_originality_claim = NOT_CLAIMED`、`SYNTHETIC_OPEN_FORMAT_SAMPLE_ONLY`

---

## 一、逐项整改对照表

| 缺陷编号 | 严重度 | 原缺陷摘要 | R2 定点修改位置与内容 | 回归验证用例 |
|---|---|---|---|---|
| **P1-H1** | HIGH | `verify_audit_chain()` 仅校验 `audit_ledger` 自洽，未绑定业务表，且未检出尾部截断；手册过度宣称 | 1. `ueot_db_engine.py`：`audit_ledger` 增加 `state_hash` 列；`_append_audit_in_tx()` 在同事务内按主键有序扫描全部 12 张受审计表（`actors`, `ueos`, `representations`, `gran_maps`, `occupies`, `cfg_snapshots`, `assertions`, `cae_packages`, `impact_edges`, `block_set`, `historical_ledger`, `recalc_ledger`）计算规范化 `state_hash` 并纳入 `entry_hash`。<br>2. `verify_audit_chain(expected_head_hash=None, expected_min_seq=None)`：校验 `seq` 从 1 连续与哈希链后，现场重算 12 表当前 `state_hash` 与链尾比对，立即检出业务表直接 `UPDATE`/`DELETE`/`INSERT` 与仅删审计链尾/清空审计表；并通过外部锚点参数检出“同步回滚业务表 + 截断审计链尾”的联合篡改。<br>3. 新增 `export_audit_checkpoint()`（及 CLI `export-checkpoint`、HTTP `GET /audit/checkpoint`）。<br>4. 更新 `PHASE1_ARCHITECTURE_AND_RUNBOOK.md` §2.2，精确界定库内自检范围与外部锚定边界，删除过称句。 | `tests/test_phase1_e2e.py` (`T-P1-03`)<br>`tests/test_phase1_r2_remediation.py` (`T-R2-H1a`, `T-R2-H1b`) |
| **P1-M1** | MEDIUM | 空但语法合式的 DEXPI XML 与 STEP AP242 文件返回 0 实体成功 | 1. `adapters/dexpi_pid_adapter.py`：`parse_dexpi_pid_file()` 若有效 `Equipment` / `ueos` / `reps_2d` 为空，抛出 `ValueError`（fail-closed）。<br>2. `adapters/step_ap242_adapter.py`：`parse_step_ap242_file()` 若 `DATA` 实体数为 0 或 `NEXT_ASSEMBLY_USAGE_OCCURRENCE` / `reps_3d` 为 0，抛出 `ValueError`（fail-closed）。`ingest_*` 自动同步拒绝。 | `tests/test_phase1_r2_remediation.py` (`T-R2-M1`) |
| **P1-M2** | MEDIUM | `check_occupies_cross_layer_consistency(t_valid=None)` 只取 `occ_list[0]`，漏检多段占用中的后续物理实例 | `ueot_db_engine.py`：`check_occupies_cross_layer_consistency()` 改为全量遍历 `occ_list` 中全部有效 `occupies` 记录；任一占用物理实例缺跨层表示或存在参数失配均返回 `BLOCK_SET`，并输出 `checked_occ_ids`、`failed_occ_ids`、`conflicts` 与逐条 `checked_occupies`。 | `tests/test_phase1_r2_remediation.py` (`T-R2-M2`) |
| **P1-M3** | MEDIUM | `promote_cae_output()` 先提交 `PROMOTED`（或 `NCR_DEGRADED`）再插入断言，若 `aid` 冲突导致包卡死且无断言 | `ueot_db_engine.py`：抽取 `_validate_and_insert_assertion_in_tx()` 与 `_supersede_assertion_in_tx()`；在 `promote_cae_output()` 中将包状态更新、可选旧断言替代、断言校验与插入、账本与 `block_set`（NCR 路径）以及 `audit_ledger` 追加全部合并至**单个原子 SQLite 事务**，异常时整体 `rollback()` 且不迁移内存对象 `pkg.status`，包保持 `RAW_TOOL_OUTPUT`，重试合法 `aid` 可正常升格。 | `tests/test_phase1_r2_remediation.py` (`T-R2-M3`) |
| **P1-L1** | LOW | `ueot_http_api.py` 将非法或非对象 JSON 映射为 HTTP `409 Conflict` | `ueot_http_api.py`：新增独立异常 `BadRequestJSONError`（不继承 `ValueError`），在 `_read_json_body()` 中捕获 `json.JSONDecodeError` / `UnicodeDecodeError` / 非法 `Content-Length` 及非 JSON 对象并抛出该异常，在 `do_POST()` 中明确返回 HTTP `400 Bad Request`；业务规则 `ValueError` 仍返回 `409`，权限错误仍返回 `403`。 | `tests/test_phase1_r2_remediation.py` (`T-R2-L1`) |
| **P1-L2** | INFO/LOW | 冻结 dataclass 返回副本仍可被 `object.__setattr__` 改（不写回库） | 按 Sunny 评审建议，在 `PHASE1_ARCHITECTURE_AND_RUNBOOK.md` §2.3 明确写明：`frozen=True` 是 API 契约而非 CPython 对象模型绝对不可变，存储隔离由每次读取反序列化全新实例保障。 | `tests/test_phase1_e2e.py` (`T-P1-02`) |

---

## 二、未弱化既有断言声明

- `tests/test_phase1_e2e.py` 保留全部 12 项用例（`T-P1-01` .. `T-P1-12`），未删除或弱化任何既有断言；并在 `T-P1-03` 中新增了业务表直接 `UPDATE` 与 `audit_ledger` 尾部 `DELETE` 两个反例检查。
- `--fault-inject` 模式维持仅 `T-P1-07 FAIL`、退出码 `1` 的预期行为。
- 全部 R1/R2/R3 高中危防线与 D-M4/D-L4/D-L5/D-L6 能力无回退。
