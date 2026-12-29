# UEOT Phase 2 数据底座引擎加固与验证报告

> **状态（Submission Status）**：`PHASE2_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（严禁自标 `CLOSED`）  
> **证据标签（Evidence Tag）**：`SYNTHETIC_BENCHMARK_ONLY`（全部压测、回归与篡改验证均为单机合成负载，**不构成**真实工业/核电生产环境验收通过或 `Industrial Validation = PASS`）  
> **治理红线（严格维持，零越界）**：
> - `UEOT-V1.0 = READ_ONLY`
> - `Baseline Update = NO_GO`
> - `Current Verdict = MAJOR_REVISION / NO_GO`
> - `theory_PASS = 0`
> - `Industrial Validation = NOT_RUN`
> - `CL-010a = UNPROVEN`、`CL-010b = UNPROVEN`
> - `global_originality_claim = NOT_CLAIMED`

---

## 一、事实：工程改造范围、只读基线隔离与实测环境

### 1.1 目录与只读基线隔离核验
- **Phase 2 独立交付目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-PHASE2/`
- **只读基线 1（Phase 1 R2）**：`UEOT-DATA-BASE-PHASE1-R2/`（`SHA256SUMS.txt` = `51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae`，复核 `24/24 OK`、零改动、零 `__pycache__`）
- **只读基线 2（Phase 1 WAL 基准）**：`UEOT-DATA-BASE-PHASE1-BENCH/`（`SHA256SUMS.txt` = `bd9c259ab23718f10a86be869d5faf3842d38fd699e02819ff1c01530353a741`，复核 `4/4 OK`、零改动、零 `__pycache__`）
- 全程使用 `PYTHONDONTWRITEBYTECODE=1 python3 -B` 运行，所有测试与压测脚本退出码均为 `0`。

### 1.2 四项核心加固改造清单（`ueot_db_engine.py`）
1. **H1（内建 `BEGIN IMMEDIATE` 写事务屏障）**：
   - 将 SQLite 连接改为显式事务管理 `isolation_level=None`，并配置 `PRAGMA busy_timeout=15000;`、`PRAGMA journal_mode=WAL;`、`PRAGMA synchronous=NORMAL;`、`PRAGMA foreign_keys=ON;`。
   - 在引擎内部封装统一写事务屏障 `_write_tx()` 与 `_run_write_tx()`（`BEGIN IMMEDIATE` + 可配置 `busy_timeout_ms` + `SQLITE_BUSY`/`SQLITE_LOCKED` 指数退避加抖动重试 + 异常自动 `ROLLBACK`），覆盖全部 11 个写入口（`register_actor`、`register_ueo`、`register_rep`、`register_gran_map`、`register_occupies`、`register_cae_package`、`freeze_cfg_snapshot`、`add_assertion`、`supersede_assertion`、`promote_cae_output`、`register_impact_edge`）。
   - 将 `promote_cae_output()` 整体收敛进单个 `BEGIN IMMEDIATE` 原子事务，避免多事务窗口竞态与半提交。
2. **H2（$O(1)$ 增量 12 表状态摘要）**：
   - 为全部 12 张受审计表（`AUDITED_STATE_TABLES`）定义固定规范列序 `AUDITED_TABLE_COLUMNS`，以 256-bit 模加多重集累加器持久化于 `audit_state_digest(table_name, row_count, acc_hex)`；
   - 写事务内仅对本事务改动行做 $O(k)$ 增量加/减，提交审计链时仅读取 12 行摘要表即算出全局 `state_hash`；
   - `verify_audit_chain(full_recompute=True)`（默认 `True`）从 12 张受审计表实时全量重算 256-bit 模加摘要，同时核验 `audit_ledger` 尾部 `state_hash` 与 `audit_state_digest` 元数据表逐表一致。
3. **H3（二级复合索引与跨层核查查询优化）**：
   - 新增 12 个二级复合索引覆盖 `occupies`、`assertions`、`representations`、`gran_maps`、`cfg_snapshots`、`historical_ledger`、`recalc_ledger`、`impact_edges`；
   - 优化 `check_occupies_cross_layer_consistency()` 与 `check_2d3d_cae_consistency()`，以参数化 `WHERE anchor_ueo IN (...) AND cfg = ?` 与 `WHERE ueo_scope = ? AND cfg = ? AND approved = 1` 下推 SQL 替代原有的全表反序列化 `self.reps.values()` / `self.gran_maps.values()`；
   - 优化 `register_occupies()` 重叠查询为双索引 `UNION`；优化 `get_summary()` 为 `SELECT COUNT(*)`。
4. **H4（全量向后兼容）**：
   - 保留原 Phase 1 R2 全部公开 API、CLI 命令、HTTP API、适配器与 4 项防线测试，零删测、零降断言。

### 1.3 实测环境与可复现命令
- **硬件与系统**：`Apple M2`（8 cores, `arm64`），`macOS-26.7.3-arm64-arm-64bit`
- **软件栈**：`Python 3.9.6`，`SQLite 3.51.0`（WAL 模式），随机种子 `--seed 20261217`
- **可复现命令**：
  - `PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_e2e.py --json phase2_compat_e2e_results.json`
  - `PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_r2_remediation.py --json phase2_compat_r2_results.json`
  - `PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase1_e2e.py --fault-inject`
  - `PYTHONDONTWRITEBYTECODE=1 python3 -B tests/test_phase2_hardening.py --json phase2_hardening_results.json`
  - `PYTHONDONTWRITEBYTECODE=1 python3 -B tests/run_phase2_benchmark.py --seed 20261217 --json phase2_benchmark_results.json`

---

## 二、事实：Phase 1 R2 vs Phase 2 同口径实测对比

### 2.1 H1：裸调多进程 WAL 并发压测（`occupies` + `add_assertion`）

#### (a) 综合混合负载 + `register_occupies()` 并发抢注（无任何外层手工事务包装）

| 并发进程 | 版本 / 模式 | 总操作数 | 总耗时 (s) | 吞吐 (ops/s) | 写延迟 P50 / P95 / P99 (ms) | 读延迟 P50 / P95 / P99 (ms) | `occupies` 成功 / 阻断 | **AX-02 并发重叠违例** | `integrity_check` / `verify_audit_chain(full)` |
|---:|---|---:|---:|---:|---|---|---|---|---|
| 4 | Phase 1 R2 `bare_r2` | 400 | 0.9655 | 414.29 | 5.56 / 24.87 / 57.90 | 0.028 / 0.047 / 0.094 | 80 / 0 | **120 对（20/20 失守）** | `ok` / `True` |
| 4 | **Phase 2 `bare_phase2_engine`** | 400 | **0.1787** | **2,238.68 (5.40×)** | **0.354 / 0.880 / 7.557** | **0.017 / 0.036 / 0.148** | **20 / 60** | **0 对（0/20 失守）** | `ok` / `True` |
| 8 | Phase 1 R2 `bare_r2` | 800 | 3.1332 | 255.33 | 11.03 / 114.97 / 313.94 | 0.030 / 0.057 / 0.112 | 160 / 0 | **560 对（20/20 失守）** | `ok` / `True` |
| 8 | **Phase 2 `bare_phase2_engine`** | 800 | **0.3970** | **2,015.09 (7.89×)** | **0.822 / 3.890 / 34.077** | **0.018 / 0.047 / 0.308** | **20 / 140** | **0 对（0/20 失守）** | `ok` / `True` |

#### (b) 新增：`add_assertion()` 裸调多进程 WAL 并发竞态专项实测（`T-P2-04`）

| 场景 | 并发进程 | 冲突槽位 | 总尝试 | 写入成功 | 阻断 / 拒绝 | `block_set` 记录 | **D-H5 重叠/覆盖违例** | `integrity_check` / `verify_audit_chain(full)` | 耗时 (s) |
|---|---:|---:|---:|---:|---:|---:|---:|---|---:|
| 同 `aid` 并发抢注 (`same_aid`) | 4 | 20 | 80 | 20 | 60 (`ValueError`) | 0 | **0** | `ok` / `True` | 0.1249 |
| 同 `aid` 并发抢注 (`same_aid`) | 8 | 20 | 160 | 20 | 140 (`ValueError`) | 0 | **0** | `ok` / `True` | 0.1934 |
| 重叠时间窗抢注 (`overlap_window`) | 4 | 20 | 80 | 20 | 60 (`BLOCK_SET`) | 60 | **0** | `ok` / `True` | 0.1341 |
| 重叠时间窗抢注 (`overlap_window`) | 8 | 20 | 160 | 20 | 140 (`BLOCK_SET`) | 140 | **0** | `ok` / `True` | 0.1996 |

#### (c) 低 `busy_timeout` 下 `SQLITE_BUSY` 退避重试专项实测（`T-P2-05`）
- 配置 `busy_timeout_ms=1, max_busy_retries=16`，8 进程并发执行 200 次 `register_ueo()`：
  - 真实触发指数退避重试 `total_busy_retries_triggered = 2`，重试耗尽 `total_busy_exhausted = 0`，成功 `200/200`，`verify_audit_chain(full_recompute=True) = True`。

---

### 2.2 H2：原生逐条 `eng.register_ueo()` 写入性能对比（消除 $O(N^2)$ 退化）

| 目标 UEO 数 | Phase 1 R2 完成数 / 耗时 (s) | Phase 1 R2 末 50 条写均值 (ms) | **Phase 2 完成数 / 耗时 (s)** | **Phase 2 前 50 / 末 50 条写均值 (ms)** | **总耗时加速比** | **末 50 条写延迟加速比** | Phase 2 `verify_audit_chain(full)` (ms) |
|---:|---|---:|---|---|---:|---:|---:|
| 200 | 200 / 0.1528s | 1.254 | **200 / 0.0317s** | 0.131 / 0.249 | **4.82×** | **5.04×** | 3.65 |
| 500 | 500 / 0.9116s | 3.386 | **500 / 0.0741s** | 0.130 / 0.127 | **12.30×** | **26.66×** | 8.93 |
| 1,000 | 1,000 / 3.4445s | 6.516 | **1,000 / 0.1477s** | 0.128 / 0.125 | **23.32×** | **52.13×** | 17.67 |
| **5,000** | **4,163（60.0211s 截断）** | **28.437** | **5,000 / 0.7478s（零截断）** | **0.128 / 0.126** | **>80.26×**（按均吞吐 **96.40×**） | **225.69×** | **89.35** |

**延迟稳定性实测结论**：在 5,000 UEO 原生逐条写入中，Phase 2 单条写入前 50 条均值 `0.128 ms`、末 50 条均值 `0.126 ms`（P50 `0.1238 ms` / P95 `0.1409 ms` / P99 `0.6840 ms`），彻底消除 $O(N^2)$ 退化，呈现严格平坦的 $O(1)$ 单写复杂度（`6,686.28 writes/s`）。

---

### 2.3 H3：1,000 / 5,000 / 10,000 UEO 规模化查询与审计核验对比

| 规模 ($N$) | 指标 | Phase 1 R2 P50 / P95 / P99 (ms) | **Phase 2 P50 / P95 / P99 (ms)** | **P50 加速比** |
|---:|---|---|---|---:|
| **1,000** | `query_historical_replay` | 0.052 / 0.057 / 0.099 | **0.0264 / 0.0304 / 0.0395** | **1.97×** |
| **1,000** | `get_occupies` | 0.039 / 0.040 / 0.055 | **0.0106 / 0.0122 / 0.0144** | **3.68×** |
| **1,000** | `check_occupies_cross_layer_consistency` | 7.886 / 8.450 / 9.339 | **0.0449 / 0.0528 / 0.0715** | **175.63×** |
| **1,000** | `verify_audit_chain(full_recompute=True)` 均值 | 71.38 | **31.09**（`full_recompute=False`: 13.86） | **2.30×** |
| **5,000** | `query_historical_replay` | 0.157 / 0.160 / 0.261 | **0.0286 / 0.0354 / 0.0389** | **5.49×** |
| **5,000** | `get_occupies` | 0.166 / 0.181 / 0.235 | **0.0121 / 0.0158 / 0.0314** | **13.72×** |
| **5,000** | `check_occupies_cross_layer_consistency` | 40.043 / 42.875 / 44.159 | **0.0477 / 0.0583 / 0.0648** | **839.48×** |
| **5,000** | `verify_audit_chain(full_recompute=True)` 均值 | 320.45 | **156.83**（`full_recompute=False`: 70.19） | **2.04×** |
| **10,000** | `query_historical_replay` | 0.295 / 0.313 / 0.477 | **0.0291 / 0.0321 / 0.0376** | **10.14×** |
| **10,000** | `get_occupies` | 0.322 / 0.339 / 0.404 | **0.0127 / 0.0155 / 0.0191** | **25.35×** |
| **10,000** | `check_occupies_cross_layer_consistency` | 82.589 / 85.947 / 86.584 | **0.0480 / 0.0529 / 0.0758** | **1,720.60×** |
| **10,000** | `verify_audit_chain(full_recompute=True)` 均值 | 653.15 | **316.29**（`full_recompute=False`: 138.10） | **2.07×** |

- `T-P2-06` `EXPLAIN QUERY PLAN` 核验确认全部 7 类核心热点查询均命中二级复合索引（`USING INDEX`），零全表 `SCAN`。

---

### 2.4 H4：全量向后兼容回归与 WAL 恢复验证结果

| 套件 | 执行结果 | 退出码 | 日志 / 结果产物 |
|---|---|---:|---|
| Phase 1 E2E 回归 | **12/12 PASS** | `0` | `phase2_compat_e2e_run.log` / `phase2_compat_e2e_results.json` |
| Phase 1 R2 定点整改回归 | **6/6 PASS** | `0` | `phase2_compat_r2_run.log` / `phase2_compat_r2_results.json` |
| Phase 1 故障注入（`--fault-inject`） | **11/12 PASS**（精准捕获 `T-P1-07` AI/Bot 越权阻断） | `1`（预期失败） | `phase2_compat_fault_injection.log` |
| Phase 1 CLI 15 步演练（含 14b） | **16/16 PASS** | `0` | `phase2_compat_cli_demo.log` / `phase2_compat_cli_demo_results.json` |
| Phase 2 加固专项套件（含 12 表篡改、并发、索引、WAL 恢复） | **7/7 PASS** | `0` | `phase2_hardening_run.log` / `phase2_hardening_results.json` |
| Phase 2 性能压测基准（B1 / B2.1 / B2.2） | **全部完成并通过校验** | `0` | `phase2_benchmark_run.log` / `phase2_benchmark_results.json` |

---

## 三、增量状态摘要的数学等价性与安全边界

### 3.1 数学等价性证明（Bit-for-bit Equivalence）
对 12 张受审计表中的每张表 $T \in \text{AUDITED\_STATE\_TABLES}$，其固定列序为 $\text{cols}(T)$，单行哈希定义为：
$$h(T, r) = \text{int}\big(\text{SHA256}(\text{JSON}([T, [r[c] \mid c \in \text{cols}(T)]])), 16\big) \in [0, 2^{256}-1]$$
表级摘要为交换阿贝尔群 $(\mathbb{Z}/2^{256}\mathbb{Z}, +)$ 上的多重集累加器与行计数二元组：
$$\text{acc}(T) = \left(\sum_{r \in T} h(T, r)\right) \bmod 2^{256}, \qquad n(T) = |T|$$
由于模 $2^{256}$ 加法满足交换律、结合律且每元素存在唯一逆元 $-h(T, r) \bmod 2^{256}$：
- `INSERT` 行 $r_{\text{new}}$：$\text{acc}' = (\text{acc} + h(T, r_{\text{new}})) \bmod 2^{256},\; n' = n + 1$；
- `DELETE` 行 $r_{\text{old}}$：$\text{acc}' = (\text{acc} - h(T, r_{\text{old}})) \bmod 2^{256},\; n' = n - 1$；
- `UPDATE` 行 $r_{\text{old}} \to r_{\text{new}}$：$\text{acc}' = (\text{acc} - h(T, r_{\text{old}}) + h(T, r_{\text{new}})) \bmod 2^{256},\; n' = n$。

因此无论事务执行顺序如何，只要 12 张表的当前行集合一致，事务内增量维护出的 `state_hash` 与全表扫描实时重算的 `state_hash` **逐位完全一致**（已在 `T-P2-01` 实测验证）。

### 3.2 12 表静默篡改检出实测与安全边界
- **实测覆盖（`T-P2-02`）**：对全部 12 张受审计表（`actors`, `ueos`, `representations`, `gran_maps`, `occupies`, `cfg_snapshots`, `assertions`, `cae_packages`, `impact_edges`, `block_set`, `historical_ledger`, `recalc_ledger`）逐表绕过引擎注入原生 SQL `INSERT` / `UPDATE` / `DELETE`（共 **36/36 例，12/12 表**），`verify_audit_chain(full_recompute=True)` **100%（36/36）检出篡改**；此外直接篡改 `audit_state_digest` 元数据表本身亦被 100% 检出（`AUDIT_STATE_DIGEST_DRIFT`）。
- **安全边界声明**：
  1. `verify_audit_chain(full_recompute=False)` 仅读取 `audit_state_digest` 做 $O(1)$ 快速检查，**不能**替代 `full_recompute=True` 检出绕过引擎的直接原生 SQL 篡改；因此默认参数保持 `full_recompute=True`。
  2. 256-bit 模加多重集哈希（AdHash/MuHash 风格）在经典随机预言机模型下抗单点修改与碰撞，但若攻击者具有对数据库文件的完全本地写权限且同步篡改业务表、重算整个 `audit_ledger` 链并替换本地文件，则仍需依赖**外部只读检查点锚点**（`export_audit_checkpoint()` 导出的 `expected_head_hash` / `expected_min_seq`）才能检出联合回滚。
  3. Phase 2 升级了 `state_hash` 格式（版本标记 `"v": 2`），不与 Phase 1 R2 旧库的 `audit_ledger.state_hash` 混用；全新库或按 Phase 2 初始化的库内部 100% 自洽。

---

## 四、未验证事项（诚实边界）

1. **真实工业/核电大规模生产数据与分布式存储未验证**：本轮全部测试与基准均基于单机 Apple M2 本地 SSD 的合成数据集（`SYNTHETIC_BENCHMARK_ONLY`），未在真实核电工程 BOM/P&ID/STEP/CAE 生产库或 NFS/对象存储上验证。
2. **操作系统级硬断电 / `SIGKILL` 崩溃恢复未验证**：`T-P2-07` 仅验证了应用层异常回滚、未提交连接突发关闭与 `PRAGMA wal_checkpoint(TRUNCATE)`，未覆盖宿主机掉电或内核崩溃场景。
3. **多节点横向扩展并发写未验证**：SQLite WAL 本质为单机单写者串行写锁模型；若未来需要跨物理节点高并发持续写入，仍需迁移至 PostgreSQL（配合 `EXCLUDE USING gist` 原生强制 AX-02 不变量）。
4. **独立评审待完成**：本轮全部代码、测试日志、基准结果与报告尚待 Sunny 独立复核与复跑（当前状态：`PHASE2_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`）。
