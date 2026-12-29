# UEOT Phase 1 R2 数据底座工程架构与实跑手册（持久化 + 开放格式接入 + 状态交叉绑定审计链）

- **交付目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-PHASE1-R2/`
- **只读基线（零改动）**：
  - Phase 1 R1：`UEOT-DATA-BASE-PHASE1/`（20/20 `OK`）
  - R1：`UEOT-DATA-BASE-2D3D-CAE/`（9/9 `OK`）
  - R2：`UEOT-DATA-BASE-2D3D-CAE-R2/`（13/13 `OK`）
  - R3：`UEOT-DATA-BASE-2D3D-CAE-R3/`（16/16 `OK`）
- **日期**：2026-12-16（UTC+08:00）
- **当前状态**：`PHASE1_R2_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（**未自标 `CLOSED`**，待 Sunny 独立复测裁决）

> **强制维持的硬红线（零放宽）**
> - `UEOT-V1.0 = READ_ONLY` | `Extension_Status = UEOT-V1.1-EXT_CANDIDATE_ONLY`
> - `MAJOR_REVISION / NO_GO` | `theory_PASS = 0` | `Industrial Validation = NOT_RUN`
> - `CL-010a / CL-010b = UNPROVEN` | `global_originality_claim = NOT_CLAIMED`
> - 样本与证据标签：`SYNTHETIC_OPEN_FORMAT_SAMPLE_ONLY`（所有 XML / STEP / JSON 样本均为合成开放格式样本，绝不冒充真实核电厂生产 CAD/CAE 数据）

---

## 一、目录与模块清单

| 路径 | 职责 |
|---|---|
| `ueot_db_engine.py` | SQLite 持久化双时态双账本引擎、与业务表 `state_hash` 交叉绑定的 SHA-256 审计哈希链、外部检查点导出/校验、`occupies` 全量遍历、`promote_cae_output` 单事务原子化、R1/R2/R3 全部防线 |
| `adapters/dexpi_pid_adapter.py` | Proteus/DEXPI XML 2D P&ID 解析与入库适配器（含 `P1-M1` 空合式文档 `ValueError` fail-closed） |
| `adapters/step_ap242_adapter.py` | ISO 10303-21（STEP P21 AP242）明文实体解析与入库适配器（含 `P1-M1` 空 `DATA` / 无装配关系 `ValueError` fail-closed） |
| `adapters/cae_result_adapter.py` | CAE 求解结果包 JSON 解析、入库与四步升格门控驱动适配器 |
| `samples/` | 6 个合成开放格式样本（全部标注 `SYNTHETIC_OPEN_FORMAT_SAMPLE`） |
| `ueot_cli.py` | 纯标准库命令行工具（覆盖全生命周期 15 步操作，并新增 `export-checkpoint` 及 `verify-audit --expected-head-hash / --expected-min-seq`） |
| `ueot_http_api.py` | 纯标准库轻量本地 HTTP API（含 `P1-L1` 非法/非对象 JSON 返回 `400 Bad Request`、`/audit/checkpoint` 与带锚点参数的 `/audit/verify`） |
| `tests/test_phase1_e2e.py` | 12 项端到端测试与 `--fault-inject` 故障注入套件（`T-P1-03` 已扩编覆盖业务表 `UPDATE` 与链尾 `DELETE`） |
| `tests/test_phase1_r2_remediation.py` | Phase 1 R2 专项回归套件（全覆盖 `P1-H1`、`P1-M1`、`P1-M2`、`P1-M3`、`P1-L1`） |
| `REMEDIATION_PHASE1_R2_NOTES.md` | 面向 Sunny `INDEPENDENT_REVIEW_PHASE1.md` 的逐项整改说明与验收映射 |

---

## 二、SQLite 数据库 Schema 与不可变防线

### 2.1 核心数据表（`SCHEMA_SQL`，WAL 模式）
- **受审计核心业务表与账本表（共 12 张，均纳入 `state_hash`）**：
  `actors`、`ueos`、`representations`、`gran_maps`、`occupies`、`cfg_snapshots`、`assertions`、`cae_packages`、`impact_edges`、`block_set`、`historical_ledger`、`recalc_ledger`
- **审计链账本表**：`audit_ledger`（新增 `state_hash TEXT NOT NULL` 字段）

### 2.2 追加式审计哈希链与诚实安全边界（`P1-H1`）
- 创世前驱哈希：`GENESIS_HASH = "0" * 64`
- 每次写入在同一 SQLite 事务内完成业务表修改后，立即按主键有序扫描全部 12 张受审计表并计算规范化摘要 `state_hash = SHA256(canonical_json(all_12_tables))`，并将其纳入 `entry_hash`：
  `entry_hash = SHA256(canonical_json({seq, timestamp_utc, action, entity_type, entity_id, payload_json, state_hash, prev_hash}))`
- **精确安全边界声明（杜绝过度宣称）**：
  1. **仅靠库内自检 `verify_audit_chain()` 可精确检出的篡改范围**：
     - 对 `audit_ledger` 任意行的字段篡改（`ENTRY_HASH_TAMPERED`）、链指针篡改（`PREV_HASH_MISMATCH`）或中段删除/序号跳号（`NON_CONTIGUOUS_SEQ`）；
     - 对上述 12 张核心业务表与账本表任意行的直接 `UPDATE` / `DELETE` / `INSERT`（包括篡改 `assertions.value_json`、`cfg_snapshots.snapshot_hash` 等，立即返回 `BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED`）；
     - 仅删除 `audit_ledger` 尾部行而不回滚业务表（`BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED`），或清空 `audit_ledger` 而业务表非空（`UNAUDITED_BUSINESS_STATE_OR_AUDIT_WIPED`）。
  2. **必须依赖外部检查点锚定才能检出的联合篡改**：
     - 若对手拥有整个 SQLite 文件的系统级写权限，并将**业务表与 `audit_ledger` 尾部同步回滚到某个历史合法前缀**（例如用旧版数据库文件整体覆盖），则该旧前缀在库内本身完全自洽，无外部信息时任何库内自检均无法区分“历史旧状态”与“被回滚的当前状态”。
     - 对此类联合回滚/尾部截断，必须通过 `export_audit_checkpoint()` 将 `(head_seq, head_hash, state_hash)` 持久化至库外受信任介质，并在核验时调用 `verify_audit_chain(expected_head_hash=..., expected_min_seq=...)`，从而立即检出 `AUDIT_TAIL_TRUNCATED_BELOW_MIN_SEQ` 或 `EXTERNAL_CHECKPOINT_HEAD_HASH_MISMATCH`。

### 2.3 R2 整改项与既有能力对照

| 编号 | 能力/整改说明 | 实现要点 | 实跑验证 |
|---|---|---|---|
| **P1-H1** | 审计链业务表交叉绑定 + 链尾截断检出 + 外部检查点 | `state_hash` 纳入 `entry_hash`；`verify_audit_chain()` 现场重算 12 表状态摘要比对；新增 `export_audit_checkpoint()` 与外部锚点参数 | `T-P1-03`, `T-R2-H1a`, `T-R2-H1b` |
| **P1-M1** | 空合式 DEXPI / STEP 文档 fail-closed | 有效 `Equipment` 数为 0 或 STEP 实体 / `NEXT_ASSEMBLY_USAGE_OCCURRENCE` 数为 0 时抛 `ValueError` | `T-R2-M1` |
| **P1-M2** | `occupies` 跨层核查全量遍历 | `t_valid=None` 时遍历目标 FP/cfg 下全部 ACTIVE `occupies` 记录，任一失配均返回 `BLOCK_SET` | `T-R2-M2` |
| **P1-M3** | `promote_cae_output` 单事务原子性 | `PROMOTED` 与 `NCR_DEGRADED` 路径将包状态迁移、替代、断言写入、账本与审计追加合并为单事务，失败全回滚 | `T-R2-M3` |
| **P1-L1** | HTTP API 非法/非对象 JSON 状态码 | 引入 `BadRequestJSONError`（不继承 `ValueError`），畸形/非对象 JSON 返回 HTTP `400 Bad Request` | `T-R2-L1` |
| **P1-L2** | 冻结 dataclass 语义边界声明 | 冻结（`frozen=True`）是 API 契约与常规属性写防线，并非 CPython 对象模型绝对不可变；但因每次读取均从 SQLite 反序列化全新副本，对副本调用 `object.__setattr__` 不会写回存储 | `T-P1-02` |

---

## 三、复现命令

全部命令均需携带 `PYTHONDONTWRITEBYTECODE=1` 与 `-B` 以保证目录内零 `__pycache__` / `*.pyc`：

```bash
# 1. 全量端到端测试（预期 12/12 PASS，退出码 0）
PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_e2e.py --json phase1_e2e_results.json

# 2. 故障注入验证（预期仅 T-P1-07 FAIL，退出码 1）
PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_e2e.py --fault-inject

# 3. Phase 1 R2 专项回归测试（预期 6/6 PASS，退出码 0）
PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_r2_remediation.py --json phase1_r2_remediation_results.json

# 4. CLI 审计检查点导出与锚定校验示例
PYTHONDONTWRITEBYTECODE=1 python3 -B ueot_cli.py --db /tmp/ueot_demo.db export-checkpoint
PYTHONDONTWRITEBYTECODE=1 python3 -B ueot_cli.py --db /tmp/ueot_demo.db verify-audit --expected-min-seq 1
```

---

## 四、诚实边界与未解决事项声明

1. **合成样本边界**：`samples/` 下的 DEXPI XML、STEP AP242 P21 与 CAE JSON 均为最小化合成开放格式子集（`SYNTHETIC_OPEN_FORMAT_SAMPLE`），仅验证解析入库与治理闭环，不代表对完整工业级 DEXPI 1.3 / ISO 10303-242 / AP209 全量实体的生产级兼容。
2. **未运行与待验收项**：`Industrial Validation = NOT_RUN`；未运行 Lean 4 无界证明；未打开付费 ISO/IEC 正文；未进行多进程并发写入与断电崩溃恢复压测；本轮 Phase 1 R2 交付尚未经 Sunny 独立复测裁决，保持 `PENDING_SUNNY_INDEPENDENT_REVIEW` 状态，不得自标 `CLOSED`。
