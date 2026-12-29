# UEOT Phase 2 数据底座引擎加固独立复核报告（Sunny）

> **独立复核裁决**：`PASS_WITH_MINOR_SYNC`  
> **复核对象提交状态（Indigo 原文，未改写）**：`PHASE2_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（未自标 `CLOSED`）  
> **证据标签**：`SYNTHETIC_BENCHMARK_ONLY`  
> **本轮是否将 Phase 2 / 工业验证标为 CLOSED**：否  
> **硬红线**：零越界  
> **新缺陷分级**：HIGH = 0，MEDIUM = 0，LOW = 2，INFO = 5  
> **整轮强制维持**：`UEOT-V1.0 = READ_ONLY` · `Baseline Update = NO_GO` · `Current Verdict = MAJOR_REVISION / NO_GO` · `theory_PASS = 0` · `Industrial Validation = NOT_RUN` · `CL-010a/b = UNPROVEN` · `global_originality_claim = NOT_CLAIMED`

---

## 0. 总裁决（先结论）

1. **官方夹具可复现。** 隔离工作目录完整复跑 Phase 1 E2E 12/12、R2 专项 6/6、故障注入 11/12（仅 `T-P1-07` 预期 FAIL，exit 1）、CLI 16/16、Phase 2 加固 7/7、`run_phase2_benchmark.py --seed 20261217`。`register_occupies` / `add_assertion` 4p/8p 裸调 AX-02 / D-H5 违例均为 0；5,000 UEO 原生逐条写入零截断，前 50 / 末 50 均值保持平坦 \(O(1)\)。
2. **12 表静默 SQL 篡改：默认 `verify_audit_chain()` 与 `full_recompute=True` 均 12/12 检出。** 独立边界测试另证实 `full_recompute=False` 对仅改业务表的 12/12 例全部漏检（报告 §3.2 已声明；默认参数为 `True`，CLI/HTTP 走默认）。
3. **报告与原始 JSON 在核心结论上一致。** 2 处 LOW 为次级延迟/吞吐转写，不改变 H1–H4 结论。
4. **三目录只读基线零改动。** 复核前、复跑后均为 Phase 2 `29/29 OK`、R2 `24/24 OK`、BENCH `4/4 OK`，零 `__pycache__` / `*.pyc`。
5. **无 HIGH / MEDIUM。** 11 个公开写入口均经 `_run_write_tx()`（`BEGIN IMMEDIATE` + BUSY 重试 + 异常 `ROLLBACK`）。增量 `state_hash` 与全表重算在乱序写入、混合增删改、中途回滚后逐位一致。
6. **治理红线维持 NO_GO。** 本轮是单机合成负载，不构成工业验证 PASS，不授权基线更新，不将本提交自标 `CLOSED`。

---

## 1. 范围、材料与方法

### 1.1 只读审验对象（本轮对源目录零写入）

| 对象 | 绝对路径 | `SHA256SUMS.txt` SHA-256 | 核验 |
|---|---|---|---|
| 待复核 Phase 2 | `/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-PHASE2/` | `9303a55f6046e34ce17463ea058a4dcb1c9eba06e1aa95207f30eaa4d646b110` | 前/后 `29/29 OK` |
| 只读基线 Phase 1 R2 | `…/UEOT-DATA-BASE-PHASE1-R2/` | `51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae` | 前/后 `24/24 OK` |
| 只读基线 Phase 1 BENCH | `…/UEOT-DATA-BASE-PHASE1-BENCH/` | `bd9c259ab23718f10a86be869d5faf3842d38fd699e02819ff1c01530353a741` | 前/后 `4/4 OK` |

### 1.2 独立复跑环境（实测，非转述）

| 项目 | 取值 |
|---|---|
| 选用解释器 | 系统 `/usr/bin/python3`（Python 3.9.6 / SQLite 3.51.0，与原报告一致）。PATH 上的 `python3` 为 3.13.5，**未采用**。 |
| 命令前缀 | `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -B` |
| 开始 / 结束（UTC） | 官方套件 `2026-12-17T06:05:30Z` – `2026-12-17T06:05:43Z`（墙钟约 13 s） |
| 硬件 | Apple M2，8 cores，16.0 GB，arm64，`macOS-26.7.3` |
| 隔离方式 | 将 `UEOT-DATA-BASE-PHASE2/` 复制到本任务 `independent_rerun_sandbox/`；R2 / BENCH 以只读符号链接引用；全部输出写入 `independent_rerun_sandbox/independent_outputs/` |
| JSON 输出 | `--json` 指向独立文件名，未覆盖源目录产物 |

测试方案与执行结果分开记录：上文为方案；第 4–5 节为实际运行结果。未运行的项见第 7 节，不声称通过。

### 1.3 本轮实际执行的命令

1. `tests/test_phase1_e2e.py --json independent_e2e_results.json`（exit 0）
2. `tests/test_phase1_r2_remediation.py --json independent_r2_results.json`（exit 0）
3. `tests/test_phase1_e2e.py --fault-inject`（exit 1，预期）
4. `tests/test_phase2_hardening.py --json independent_hardening_results.json`（exit 0）
5. `tests/run_phase2_benchmark.py --seed 20261217 --json independent_benchmark_results.json`（exit 0）
6. 独立重建 CLI 15 步 + 14b（`run_cli_demo.py`，exit 0）
7. 独立边界套件 10 项（`independent_boundary_tests.py`，exit 0）

---

## 2. 完整性与报告—原始数据一致性

### 2.1 事实：前后完整性

- Phase 2：`29/29 OK`，无额外文件，零 `__pycache__` / `*.pyc`。
- R2：`24/24 OK`；BENCH：`4/4 OK`。复跑后哈希与复核前逐位相同。
- 隔离沙箱零 `__pycache__` / `*.pyc`。
- 报告与 JSON 均标注 `PHASE2_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`、`SYNTHETIC_BENCHMARK_ONLY`；正文写明「严禁自标 `CLOSED`」。

### 2.2 事实：报告数字 vs `phase2_benchmark_results.json` / `phase2_hardening_results.json`

对照脚本：`independent_rerun_sandbox/audit_report_numbers.py`（60 项，54 项匹配，6 项不匹配，全部为 §2.1(a) 读延迟）。

**LOW-1（转写错误，不改结论）**  
位置：`PHASE2_HARDENING_REPORT.md` §2.1(a) 表，Phase 2 4 进程 / 8 进程**读延迟**列。

| 字段 | 报告 | JSON `read_latency` |
|---|---:|---:|
| 4p 读 P50 / P95 / P99 (ms) | 0.017 / 0.036 / 0.148 | **0.0278 / 0.0408 / 0.0916** |
| 8p 读 P50 / P95 / P99 (ms) | 0.018 / 0.047 / 0.308 | **0.031 / 0.0825 / 0.1424** |

同表写延迟、吞吐、墙钟、`occupies` 成功/阻断、AX-02=0 与 JSON 四舍五入后一致。依据：`p2_b1_bare_wal_concurrency`。影响：读分位被看低；AX-02 归零与写路径加速结论未受影响。修正：按 JSON `read_latency` 回写该两行。

**LOW-2（吞吐二次计算，不改结论）**  
位置：同报告 §2.2 正文「`6,686.28 writes/s`」。JSON `throughput_writes_s = 6685.87`。报告值等于 `5000 / 0.7478`（用已四舍五入的 `total_s`）。末 50 均值 0.126 vs JSON 0.1262，属位数取整。

其余已核对一致的要点：

- B1 4p/8p：墙钟 0.1787 / 0.3970 s，吞吐 2,238.68 / 2,015.09，写 P50/P95/P99，occupies 20/60 与 20/140，AX-02 = 0。
- T-P2-04 四组耗时 0.1249 / 0.1934 / 0.1341 / 0.1996 s，D-H5 = 0。
- T-P2-05：`busy_retries=2`，`exhausted=0`，200/200。
- B2.1：200/500/1000/5000 完成数、耗时、前/末 50、`verify_full` 3.65 / 8.93 / 17.67 / 89.35 ms。
- B2.2：1k/5k/10k 交叉查询 P50 0.0449 / 0.0477 / 0.0480；`verify_full` 均值 31.09 / 156.83 / 316.29。
- T-P2-01 `bit_exact_match=true`；T-P2-02 `36/36`；T-P2-07 WAL `799312 → 0`。
- H3 加速比按 JSON 复核：175.63× / 839.48× / 1,720.60×。

未发现系统性夸大 AX-02 归零、5k 完成量或篡改检出率。

---

## 3. 代码审计（H1–H4）

审读 Phase 2 `ueot_db_engine.py`（约 2968 行）及 `tests/test_phase2_hardening.py`。区分事实与推断。源目录零写入。

### 3.1 H1 写入口全覆盖 — **事实**

公开写入口 11 个：`register_actor`、`register_ueo`、`register_rep`、`register_gran_map`、`register_occupies`、`register_cae_package`、`freeze_cfg_snapshot`、`add_assertion`（经 `_validate_and_commit_assertion`）、`supersede_assertion`、`promote_cae_output`、`register_impact_edge`。AST + 一跳包装核验：全部调用 `_run_write_tx()`。

`_run_write_tx()`：`isolation_level=None` 下 `BEGIN IMMEDIATE`；`SQLITE_BUSY`/`LOCKED` 回滚后指数退避重试；其它异常回滚且不重试；`finally` 清空 `_tx_deltas`。`promote_cae_output()` 整条升格（含包状态、替代、断言、block_set、审计）在同一事务内。

连接初始化的 `PRAGMA` / `executescript(SCHEMA_SQL)` 在写屏障外，属 DDL。`audit_state_digest` 不足 12 行时的补齐走 `_run_write_tx`。

独立实测：嵌套再入 `_run_write_tx` 抛 `OperationalError: cannot start a transaction within a transaction`，哈希与行数零漂移，连接未残留事务（IB-H1-02）。

`_write_tx()` 上下文管理器已定义但引擎方法内未使用；实际屏障是 `_run_write_tx()`（INFO-1）。

### 3.2 H2 增量摘要 — **事实**

12 张表固定列序 `AUDITED_TABLE_COLUMNS` 与 `PRAGMA table_info` 完全一致；`audit_ledger` / `audit_state_digest` 不纳入 12 表（IB-H2-05）。

行哈希 `SHA256(JSON([table, row_values]))` 后对 \(2^{256}\) 模加。`INSERT`/`DELETE`/`UPDATE` 通过 `_record_row_added` / `_record_row_removed` 维护事务增量；提交时 `_flush_tx_deltas_and_compute_state_hash` 只读 12 行摘要表。

`verify_audit_chain(full_recompute=True)`（默认）：链哈希 + 12 表实时重算 vs 链头 `state_hash` + vs `audit_state_digest`。`full_recompute=False`：只用摘要表合成哈希与链头比对，**不**扫业务表。CLI `verify-audit` 与 HTTP `/audit/verify` 均不传该参数，走默认 `True`。

数学上模加交换，乱序插入应等价。IB-H2-01：5 种乱序 8 条 UEO，增量与全表重算及跨顺序哈希均同一值。IB-H2-02：12 表填充后再混合 occupy/snapshot/assertion/supersede，增量 == 全表。IB-H2-04：同一事务插入两行后抛错，回滚后哈希、12 表行数、`_tx_deltas` 均零漂移。

### 3.3 H3 查询语义 — **事实**

Phase 2 `register_occupies` 重叠谓词仍为半开区间 `t_from < t_to_other AND t_from_other < t_to`，由 `OR` 改为 `UNION`（去重，语义等价）。`get_occupies` 点查询 `t_from <= t_valid < t_to` 与 R2 相同。

`check_occupies_cross_layer_consistency`：R2 全表 `self.reps.values()` 再按 `anchor_ueo`+`cfg` 过滤；Phase 2 为 `WHERE cfg = ? AND anchor_ueo IN (...)`。IB-H3-02：同一库上两路径得到的 FP/PHYS 表示集合相等；其它 cfg 的表示被排除；`None` / 字符串 / `[]` / 空白参数均 `INVALID_KEY_PARAMS_TYPE`；`cfg-a` 大小写不匹配 → `NO_ACTIVE_OCCUPIES_RELATION`；`t_valid = t_to` → 无 ACTIVE occupies。

IB-H3-01：`[100,200)` 与 `[200,300)` 相邻可同时注册；`[199,201)` 被阻断；`t_valid=100` 含左端、`t_valid=200` 不含右端。

`check_2d3d_cae_consistency` 将 `gran_maps` 从 Python `gm.approved` 改为 SQL `approved = 1`。引擎 API 只写入 0/1。直接 SQL 插入 `approved=2` 时，Python `bool(2)` 为真、SQL `= 1` 不命中（INFO-2，非 API 路径）。

T-P2-06 七条 `EXPLAIN QUERY PLAN` 均为 `SEARCH … USING INDEX`，独立复跑计划字符串与原 JSON 一致。

### 3.4 H4 兼容

`ueot_cli.py` / `ueot_http_api.py` / `adapters/*` / `tests/test_phase1_e2e.py` / `tests/test_phase1_r2_remediation.py` 的 SHA-256 与 Phase 1 R2 对应文件相同（见双方 `SHA256SUMS.txt`）。引擎文件哈希不同（`4e2ca9e5…` → `0d410cdb…`），属本轮加固。

---

## 4. 独立复跑实测结果（执行记录）

命令与环境见 §1.2–1.3。下列数字来自本轮 `independent_outputs/`，不是原报告转抄。

### 4.1 回归套件

| 套件 | 本轮 | 退出码 |
|---|---|---:|
| Phase 1 E2E | **12/12 PASS** | 0 |
| Phase 1 R2 | **6/6 PASS** | 0 |
| 故障注入 | **11/12 PASS**（仅 `T-P1-07` AI/Bot 越权，断言捕获） | 1（预期） |
| CLI 15 步 + 14b | **16/16 PASS**（`14b` `valid=true`，`full_recompute=true`，`head_seq=27`） | 0 |
| Phase 2 加固 T-P2-01..07 | **7/7 PASS** | 0 |

T-P2-03 本轮：4p 20/60、8p 20/140，**AX-02 = 0**，`head_seq` 281 / 521（与原跑逐位相同）。  
T-P2-04 四组 D-H5 = 0，winners=20。  
T-P2-05：`busy_retries=2`，`exhausted=0`（与原跑相同）。套件**未断言** `retries > 0`（INFO-3），本轮仍真实触发。  
T-P2-07：WAL `799312 → 0`（与原跑字节级相同），三场景零漂移。

T-P2-01 本轮增量/全表哈希 `0fbccbd2…da4d08ff` 彼此相等；与原跑 `3c9cda3d…489da8ab` 不同，因审计/`created_at` 时间戳（INFO-4），不构成漂移失败。

### 4.2 压测基准 — **核心结论复现**

**B1 裸调 WAL 并发（`bare_phase2_engine`）**

| 进程 | 原跑 AX-02 / occupies | 复跑 AX-02 / occupies | 原跑吞吐 | 复跑吞吐 |
|---:|---|---|---:|---:|
| 4 | **0** / 20/60 | **0** / 20/60 | 2,238.68 | 2,048.95 |
| 8 | **0** / 20/140 | **0** / 20/140 | 2,015.09 | 2,730.69 |

吞吐随瞬时负载波动；AX-02 成对与 occupies 成功/阻断**逐位相同**。两组 `busy_retries=0`，`audit_valid=true`。

**B2.1 原生逐条 `register_ueo()`（无 60 s 截断）**

| 目标 | 原跑完成 / 耗时 / 前50 / 末50 | 复跑完成 / 耗时 / 前50 / 末50 |
|---:|---|---|
| 200 | 200 / 0.0317 s / 0.131 / 0.249 | 200 / 0.0317 s / 0.129 / 0.250 |
| 500 | 500 / 0.0741 s / 0.130 / 0.127 | 500 / 0.0741 s / 0.128 / 0.129 |
| 1,000 | 1,000 / 0.1477 s / 0.128 / 0.125 | 1,000 / 0.1504 s / 0.129 / 0.130 |
| **5,000** | **5,000 / 0.7478 s / 0.128 / 0.126**（零截断） | **5,000 / 0.7811 s / 0.136 / 0.126**（零截断） |

5k 复跑 P50 0.1267 ms / P95 0.1461 ms。末 50 不高于前 50，支持单写 \(O(1)\)，与 Phase 1 R2 5k 档 60 s 截断形成对照。

**B2.2 规模查询**

| N | 原跑 cross P50 / verify_full 均值 | 复跑 cross P50 / verify_full 均值 |
|---:|---|---|
| 1,000 | 0.0449 / 31.09 | 0.0452 / 31.55 |
| 5,000 | 0.0477 / 156.83 | 0.0488 / 159.43 |
| 10,000 | 0.0480 / 316.29 | 0.0481 / 333.00 |

交叉查询 P50 不随 N 线性恶化（索引命中）。`verify_full` 仍近似 \(O(N)\)，增量核验约为全量的 0.43–0.45 倍。

---

## 5. 独立边界测试结果（非官方夹具）

套件 `SUNNY_INDEPENDENT_PHASE2_BOUNDARY`：**10/10 PASS**。

| ID | 内容 | 结果 |
|---|---|---|
| IB-H1-01 | 11 个写入口均经 `_run_write_tx` | PASS |
| IB-H1-02 | 嵌套写失败关闭、零漂移 | PASS |
| IB-H2-01 | 5 种乱序插入，增量 == 全表且跨序相同 | PASS |
| IB-H2-02 | 混合 CRUD 后增量 == 全表 | PASS |
| IB-H2-03 | 12 表静默 SQL：默认/`full=True` 全检出；`full=False` **12/12 漏检**；摘要表篡改两种模式均检出 | PASS（行为与声明一致） |
| IB-H2-04 | 多行事务中途回滚零漂移 | PASS |
| IB-H2-05 | 12 表列规约 == 实际 schema | PASS |
| IB-H3-01 | 半开区间相邻/触及/内重叠 | PASS |
| IB-H3-02 | 跨层集合 ≡ R2 内存过滤；NULL/大小写/空白；`approved=2` 分叉 | PASS |
| IB-H3-03 | `check_2d3d_cae_consistency` 下推可返回 | PASS |

IB-H2-03 是对官方 T-P2-02 的补测：官方只断言 `full_recompute=True`。默认调用与 `True` 行为一致。`full_recompute=False` 对仅改业务表返回 `valid=true, reason=OK`；对 `audit_state_digest` 篡改仍返回 `BUSINESS_STATE_HASH_MISMATCH_OR_AUDIT_TAIL_TRUNCATED`。

---

## 6. 缺陷分级

### HIGH / MEDIUM

无。

### LOW

**LOW-1** 报告 §2.1(a) Phase 2 读延迟与 JSON 不符（见 §2.2）。  
位置：`PHASE2_HARDENING_REPORT.md` 第 61、63 行。依据：`phase2_benchmark_results.json` `read_latency`。影响：读分位被看低。修正：按 JSON 回写。

**LOW-2** 5k 吞吐正文 `6,686.28 writes/s` 与 JSON `6685.87` 不一致（用已圆整 `total_s` 反算）。  
位置：同报告 §2.2。修正：引用 JSON 字段或注明反算。

### INFO

**INFO-1** `_write_tx()` 未在引擎方法中使用；11 个写入口走 `_run_write_tx()`。报告并列表述略宽。  
**INFO-2** SQL `approved=2` 被 Python `bool` 视为通过、被 `approved = 1` 下推忽略。引擎 API 只写 0/1。  
**INFO-3** T-P2-05 不断言 `busy_retries > 0`；本轮仍测到 2 次。  
**INFO-4** 跨次运行 `state_hash` 因时间戳而变；同一次运行内增量/全表/回滚后一致。  
**INFO-5** 官方 T-P2-02 未覆盖 `full_recompute=False` 漏检边界；本轮 IB-H2-03 已补测，与报告 §3.2 声明一致。

---

## 7. 未验证事项

1. 真实工业/核电生产库与 NFS/对象存储：**未运行**。证据标签保持 `SYNTHETIC_BENCHMARK_ONLY`。
2. 操作系统硬断电 / 内核崩溃 / `SIGKILL` 中的 WAL 恢复：**未运行**。T-P2-07 与 IB-H2-04 仅为应用层回滚与未提交 `close()`。
3. 多节点横向扩展写：**未运行**。SQLite WAL 仍为单机单写者。
4. 攻击者同时改写业务表 + `audit_state_digest` + 整条 `audit_ledger` 且无外部检查点：库内自检不能区分历史合法前缀（报告已声明）。本轮未构造该联合回滚。
5. 未重跑 Phase 1 R2 引擎上的 5k 截断对照；5k \(O(N^2)\) 对照沿用只读 BENCH JSON（其 `SHA256SUMS.txt` 本轮已复核）。
6. 未在 Python 3.13 下复跑（刻意对齐原报告 3.9.6）。

---

## 8. 整轮治理状态（强制维持）

| 项 | 值 |
|---|---|
| `UEOT-V1.0` | `READ_ONLY` |
| `Baseline Update` | `NO_GO` |
| `Current Verdict` | `MAJOR_REVISION / NO_GO` |
| `theory_PASS` | `0` |
| `Industrial Validation` | `NOT_RUN` |
| `CL-010a` / `CL-010b` | `UNPROVEN` |
| `global_originality_claim` | `NOT_CLAIMED` |
| Phase 2 提交状态 | `PHASE2_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（本裁决不将其标为 `CLOSED`） |
| 证据标签 | `SYNTHETIC_BENCHMARK_ONLY` |

---

## 9. 产物位置

| 产物 | 绝对路径 |
|---|---|
| 本报告 | `/Users/maolei/.openmausbot/task-workspaces/6fd0e1b3-d9c7-4c99-bbf9-7d4bc53f2aa3/5d35cf63-74a3-4e2e-92b2-c2857b15f795/INDEPENDENT_REVIEW_PHASE2.md` |
| 本轮 SHA-256 清单 | 同目录 `SHA256SUMS_INDEPENDENT_PHASE2.txt` |
| 隔离复跑输出 | `…/independent_rerun_sandbox/independent_outputs/` |
| 独立边界脚本 | `…/independent_rerun_sandbox/independent_boundary_tests.py` |

**已完成验证**：源三目录完整性；H1 写入口覆盖；H2 乱序/CRUD/回滚/默认 vs `full_recompute=False`；H3 半开区间与跨层集合；官方套件隔离复跑；报告数字抽样。  
**未解决**：§7 全部项；LOW-1/LOW-2 待 Indigo 改报告（不阻塞本轮工程结论）。
