# UEOT Phase 1 R2 SQLite WAL 压测独立复核报告（Sunny）

> **独立复核裁决**：`PASS_WITH_MINOR_SYNC`  
> **复核对象提交状态（Indigo 原文，未改写）**：`PHASE1_BENCH_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（未自标 `CLOSED`）  
> **证据标签**：`SYNTHETIC_BENCHMARK_ONLY`  
> **本轮是否将 Phase 1 Bench / 工业验证标为 CLOSED**：否  
> **硬红线**：零越界  
> **新缺陷分级**：HIGH = 0，MEDIUM = 0，LOW = 2，INFO = 6  
> **整轮强制维持**：`UEOT-V1.0 = READ_ONLY` · `Baseline Update = NO_GO` · `Current Verdict = MAJOR_REVISION / NO_GO` · `theory_PASS = 0` · `Industrial Validation = NOT_RUN` · `CL-010a/b = UNPROVEN` · `global_originality_claim = NOT_CLAIMED`

---

## 0. 总裁决（先结论）

1. **官方夹具可复现。** 在隔离工作目录完整复跑 `run_wal_benchmark.py --seed 20261217`（未使用 `--quick`），B1 竞态漏拦 / `BEGIN IMMEDIATE` 归零、B2 超线性写入退化与 `verify_audit_chain()` 近似 \(O(N)\)、B3 checkpoint + 三类回滚零漂移，三项核心结论全部复现。
2. **报告与原始 JSON/日志在核心指标上一致。** 发现 1 处次级延迟转写错误（8 进程 `retry_backoff_only` 的写/读 P95/P99），不改变 B1–B3 结论。
3. **被测 R2 基线零改动。** 复核前、复跑后均为 `24/24 OK`，两目录零 `__pycache__` / `*.pyc`。
4. **无 HIGH / MEDIUM。** 测试偏置未推翻核心结论；B2.2 批量构建器为 Schema 等价而非逐条原生审计语义等价（INFO）。
5. **治理红线维持 NO_GO。** 本基准是合成负载，不构成工业验证 PASS，不授权基线更新。

---

## 1. 范围、材料与方法

### 1.1 只读审验对象（本轮零写入）

| 对象 | 绝对路径 | `SHA256SUMS.txt` SHA-256 | 核验 |
|---|---|---|---|
| 待复核基准目录 | `/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-PHASE1-BENCH/` | `bd9c259ab23718f10a86be869d5faf3842d38fd699e02819ff1c01530353a741` | 前/后 `4/4 OK` |
| 被测 R2 基线 | `/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-PHASE1-R2/` | `51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae` | 前/后 `24/24 OK` |

### 1.2 独立复跑环境（实测，非转述）

| 项目 | 取值 |
|---|---|
| 选用解释器 | 系统 `/usr/bin/python3`（与原报告 Python 3.9.6 / SQLite 3.51.0 一致）。PATH 上的 `python3` 为 3.13.5 / SQLite 3.45.3，**未采用**。 |
| 命令 | `PYTHONDONTWRITEBYTECODE=1 /usr/bin/python3 -B run_wal_benchmark.py --seed 20261217`（完整跑，无 `--quick`） |
| 开始 / 结束（UTC） | `2026-12-17T03:34:12Z` – `2026-12-17T03:35:46Z`（墙钟约 94 s，exit 0） |
| 硬件 | Apple M2，8 cores，16.0 GB，arm64，`macOS-26.7.3` |
| 隔离方式 | 将脚本复制到本任务目录；R2 以只读符号链接引用，输出全部写入本任务目录 |
| 复跑产物 | `independent_rerun_sandbox/UEOT-DATA-BASE-PHASE1-BENCH/independent_benchmark_results.json` 与 `independent_benchmark_run.log` |

测试方案与执行结果分开记录：上文为方案；第 4 节为实际运行结果。未运行的项见第 7 节，不声称通过。

---

## 2. 完整性与报告—原始数据一致性

### 2.1 事实：前后完整性

- BENCH：`4/4 OK`，无额外文件，零 `__pycache__` / `*.pyc`。
- R2：`24/24 OK`，零 `__pycache__` / `*.pyc`。复跑后哈希与复核前逐位相同。
- 隔离沙箱亦零 `__pycache__` / `*.pyc`。

### 2.2 事实：报告数字 vs `benchmark_results.json` / `benchmark_run.log`

逐项对照 B1 六组、B2.1 四档、B2.2 三档、B3 checkpoint/回滚。除下列 LOW-1 外，核心字段与 JSON 在四舍五入到报告位数后一致；日志中的 overall P50/P95/P99、`ax02_leaks`、`integrity`、`audit_valid` 与 JSON 一致。

**LOW-1（转写错误，不改结论）**  
位置：`BENCHMARK_REPORT_PHASE1_WAL.md` §2.1 表，8 进程 `retry_backoff_only` 写/读延迟列。

| 字段 | 报告 | JSON | 日志（仅 overall） |
|---|---:|---:|---|
| 写 P50/P95/P99 (ms) | 11.55 / 113.02 / 305.58 | **10.8 / 128.361 / 338.643** | 未单列 |
| 读 P95/P99 (ms) | 0.054 / 0.111 | **0.065 / 0.124** | 未单列 |
| overall P50/P95/P99 | 7.48 / 73.78 / 181.86 | 7.478 / 73.776 / 181.862 | 7.478/73.776/181.862（一致） |
| AX-02 / occupies | 560 对，160/0 | 560，160/0 | `ax02_leaks=560` |

依据：JSON `b1_concurrency_wal[4]`。影响：次级延迟被看低约 12–10%；AX-02、吞吐、overall 延迟未受影响。修正：按 JSON 回写该行写/读分位，或删除该行写/读列、只保留 overall。

其余已核对一致的要点（抽样）：

- B1 4p/8p `bare_r2` 与 `retry_plus_immediate_tx` 全列匹配（含 120/560 对、20/60、20/140、audit 381/701）。
- B2.1：200/500/1000/4163、60.0211 s、末 50 条 28.437 ms、`verify` 4.22/10.36/22.05/88.93。
- B2.1 比率：500/200 = 5.966（报告 5.97×），1000/500 = 3.779（报告 3.78×），末/初 = 106.5×（报告 >100×）。
- B2.2：`verify` 均值 71.376 / 320.45 / 653.155，每千 UEO 71.38 / 64.09 / 65.32；`state_hash` 占比 67.8% / 76.6% / 75.4%。
- B3：WAL `3135352 → 0` B，DB `4096 → 196608` B，hash `4d5a2a22…d1c073`，`head_seq=161`，三场景 `zero_drift=true`。
- 写锁最大延迟报告 714.7 ms = JSON 8p `bare_r2` write `max_ms=714.708`。

未发现系统性夸大 AX-02 漏拦、吞吐或“归零”结论。

---

## 3. 代码审计（测试偏置 / 吞异常 / Schema 等价）

审读 `run_wal_benchmark.py`（1283 行）与 R2 `ueot_db_engine.py` 相关路径。区分事实与推断。

### 3.1 事实：B1 TOCTOU 机制与对照设计

- R2 `sqlite3.connect(...)` 使用默认 `isolation_level=""`（L578，隐式而非显式参数）：SELECT 不加写锁，DML 才开 DEFERRED 事务。
- `register_occupies()` L1251–L1301：先 `SELECT ... occupies` 查重叠，再 `INSERT` + `commit`。多进程可同时读到空冲突集后依次写入。
- 三种模式对照诚实：`bare_r2` 裸调；`retry_backoff_only` 只加 BUSY 退避（无法修 TOCTOU）；`retry_plus_immediate_tx` 在**同一连接**上先 `BEGIN IMMEDIATE`，引擎内部 `commit()` 提交该事务，故 SELECT+INSERT 落在 RESERVED 锁内。这是外层包装，不是改 R2 源码。
- B1 冲突槽 20 个（10 FP + 10 PHYS），区间均为 `[100, 200)`，`multiprocessing.Barrier` 同步抢注。组合数 \(20 \times \binom{n}{2}\) 与实测 120 / 560 对完全吻合。
- AX-02 成对计数 SQL 含时间重叠谓词，是有效度量。槽位失守 SQL 未加时间重叠（INFO-2），本负载下全部同区间，与成对计数同向。

### 3.2 事实：B2

- B2.1 逐条 `register_ueo()`，每写走 `_append_audit_in_tx` → `_compute_state_hash()` 全 12 表扫描；60 s 硬截断在写前检查，超时标记诚实。
- B2.2 `_batch_seed_r2_scale_db()` 一次事务 `executemany` 插入与 R2 相同列的业务行，最后一条 `audit_ledger.state_hash` 调用 R2 `_compute_state_hash(cur)`；中间 `seq` 的 `state_hash` 为 `sha256("intermediate-{seq}")` 占位。`verify_audit_chain()` 只把**链头** `state_hash` 与当前 12 表交叉比对，故仍返回 `valid=True`。这是 **Schema + 链头绑定等价**，不是逐条原生审计语义等价（INFO-1）。
- `SCHEMA_SQL` 无任何 `CREATE INDEX`（除主键），与报告“无二级索引”一致。
- `check_occupies_cross_layer_consistency()` L1372 `all_reps = list(self.reps.values())` 属实；N≥5000 时交叉查询迭代被 cap 到 30（代码注释，报告未写样本量变化 → INFO-3）。

### 3.3 事实：B3

- `PRAGMA wal_checkpoint(TRUNCATE)` 前后比对文件大小、`state_hash`、重开 `integrity_check`。
- 场景 1：显式 `ROLLBACK`；场景 2：未提交 `close()`；场景 3：重复 `aid` 的 `ValueError` + 未注册主体 `PermissionError`。均为应用层，不是内核崩溃/拔电。
- checkpoint 返回 `(0,0,0)` 与 WAL 从 3.1 MB 截断到 0 同时出现：推断（非反证）为 `verify_audit_chain()` 已触发被动 checkpoint，TRUNCATE 只截断文件（INFO-4）。文件大小与 hash 零漂移仍成立。

### 3.4 未构成结果造假的实现点

- B1 将非冲突 `Exception` 记为 `ERROR` 并采样进 `sample_errors`，原跑与复跑均为空列表，没有吞掉 AX-02 结果。
- `collect_env_info` 对 `sysctl` 失败静默，不影响压测数字。
- 子进程若崩溃，`q.get()` 可能永久阻塞（INFO-5）。本轮 6 组均返回完整 worker 结果。

---

## 4. 独立复跑实测结果（执行记录）

命令与环境见 §1.2。下列数字来自本轮 `independent_benchmark_results.json` / `independent_benchmark_run.log`，不是原报告转抄。

### 4.1 B1 并发竞态 — **复现**

| 进程 | 模式 | ops | 墙钟 (s) | 吞吐 | AX-02 成对 | occupies 成功/拦截 | block_set | integrity / audit |
|---:|---|---:|---:|---:|---:|---|---:|---|
| 4 | `bare_r2` | 400 | 1.0231 | 390.98 | **120** | 80 / 0 | 0 | ok / True (381) |
| 4 | `retry_backoff_only` | 400 | 1.0295 | 388.54 | **120** | 80 / 0 | 0 | ok / True (381) |
| 4 | `retry_plus_immediate_tx` | 400 | 1.0033 | 398.69 | **0** | **20 / 60** | 60 | ok / True (381) |
| 8 | `bare_r2` | 800 | 3.2667 | 244.90 | **560** | 160 / 0 | 0 | ok / True (701) |
| 8 | `retry_backoff_only` | 800 | 3.3299 | 240.25 | **560** | 160 / 0 | 0 | ok / True (701) |
| 8 | `retry_plus_immediate_tx` | 800 | 3.3345 | 239.92 | **0** | **20 / 140** | 140 | ok / True (701) |

原跑与复跑在 AX-02 成对、occupies 成功/拦截、`block_set`、audit 条数上**逐位相同**。吞吐因机器瞬时负载有 4–8% 波动，方向一致。6 组 `SQLITE_BUSY=0`（原跑亦为 0）。

**结论（事实）**：裸调 R2 `register_occupies()` 在多进程 WAL 下 AX-02 TOCTOU 漏拦可稳定复现；仅 BUSY 重试不能修；外层 `BEGIN IMMEDIATE` 可将冲突违例降至 0。

### 4.2 B2 规模退化 — **方向复现**

**B2.1 原生逐条 `register_ueo()`（60 s 截断）**

| 目标 | 原跑完成 / 耗时 / 末50均值 | 复跑完成 / 耗时 / 末50均值 |
|---:|---|---|
| 200 | 200 / 0.1528 s / 1.254 ms | 200 / 0.2023 s / 1.703 ms |
| 500 | 500 / 0.9116 s / 3.386 ms | 500 / 0.9188 s / 3.514 ms |
| 1,000 | 1,000 / 3.4445 s / 6.516 ms | 1,000 / 3.723 s / 6.712 ms |
| 5,000 | **4,163** / 60.0211 s / **28.437 ms**（截断） | **4,127** / 60.0126 s / **28.515 ms**（截断） |

- 复跑 500/200 耗时比 = 4.54×（原跑 5.97×）：N=200 档受启动噪声影响，**不能**单独当作 \(O(N^2)\) 斜率。
- 复跑 1000/500 = 4.05×（对 2.0× 规模，平方参考 4.00×）；末 50 / 初 50 ≈ 101×（原跑 106×）。这两项支持“单写 \(O(N)\) → 批量超线性” 。
- 5,000 档两次均在 60 s 截断，完成量 4127 vs 4163（差 <1%）。

**B2.2 查询与审计（批量 Schema 库，`verify_audit_chain()==True`）**

| N | 原跑 verify 均值 / 每千 UEO / cross P50 | 复跑 verify 均值 / 每千 UEO / cross P50 |
|---:|---|---|
| 1,000 | 71.38 ms / 71.38 / 7.886 | 63.43 ms / 63.43 / 7.936 |
| 5,000 | 320.45 ms / 64.09 / 40.043 | 326.04 ms / 65.21 / 43.549 |
| 10,000 | 653.15 ms / 65.32 / 82.589 | 643.22 ms / 64.32 / 82.337 |

斜率稳定在约 63–71 ms / 1k UEO。DB 体积两次均为 900 / 4060 / 8016 KB。`state_hash` 仍占核验时间约 68–78%。

**结论（事实）**：原生逐条写入显著超线性退化可复现；`verify_audit_chain()` 呈近似 \(O(N)\)。10,000 级原生逐条“约 340+ s”为原报告推断，本轮未实测。

### 4.3 B3 恢复一致性 — **复现**

| 项 | 原跑 | 复跑 |
|---|---|---|
| Checkpoint 前 WAL | 3,135,352 B | **3,135,352 B**（字节级相同） |
| Checkpoint 后 WAL / DB | 0 B / 196,608 B | 0 B / 196,608 B |
| `consistent` | True | True |
| 三场景 `zero_drift` | True/True/True | True/True/True |
| `head_seq` | 161 | 161 |
| `state_hash`（跑内前后） | `4d5a2a22…d1c073` 零漂移 | `67332e85…051ca6` 零漂移 |

跨两次运行的 `state_hash` 不同是因为审计时间戳走 `utc_now_iso()`，**不**构成漂移失败。跑内 checkpoint 前后与三类回滚后 hash/行数一致。

**结论（事实）**：WAL `TRUNCATE` 与应用层异常回滚后 `state_hash` / 审计链零漂移可复现。OS 级硬断电未测。

---

## 5. 缺陷分级

### LOW

**LOW-1 — 报告 8 进程 `retry_backoff_only` 写/读分位与 JSON 不一致**  
位置：`BENCHMARK_REPORT_PHASE1_WAL.md` §2.1 表该行。依据：§2.2。影响：次级延迟被看低。修正：按 JSON 回写，或删写/读列。

**LOW-2 — `add_assertion()` 多进程 TOCTOU 被写成与 occupies 同等“验证证据”**  
位置：报告 §3.1 标题与正文。依据：B1 只对 `register_occupies()` 做 Barrier 抢注；`add_assertion()` 的 SELECT→INSERT（`ueot_db_engine.py` ~L1630–L1655）是**源码类比推断**，本套件未跑断言竞态。影响：读者会以为 D-H5 并发漏拦已被压测证明。修正：把 `add_assertion` 标为“源码同构推断，B1 未直接复现”，或补一对断言冲突槽。

### INFO（不阻挡 PASS）

1. **INFO-1** B2.2 中间审计 `state_hash` 为占位哈希，仅链头绑定真实 12 表状态。报告“严格等价 R2 Schema”表述可接受，不得读成逐条原生审计成本。
2. **INFO-2** 失守槽位 SQL 未加时间重叠谓词；本负载无害。
3. **INFO-3** N≥5000 时跨层查询迭代 cap=30，报告未标样本量。
4. **INFO-4** checkpoint pragma 返回 `(0,0,0)` 与 3.1 MB WAL 截断并存，更像被动 checkpoint 后再 TRUNCATE；文件大小才是主证据。
5. **INFO-5** worker 崩溃时 `Queue.get()` 无超时。
6. **INFO-6** 日志落盘发生在最后两行 `Saved JSON/LOG` 之前，故 `.log` 比 stdout 少这两行。

无 HIGH / MEDIUM。未发现吞掉失败以制造“归零”、或破坏 R2 文件/Schema 定义的实现。

---

## 6. 硬红线与诚实边界

Indigo 报告文首、脚本 `BENCH_REDLINES`、JSON `redlines` 均明确：

| 红线 | 报告 / JSON / 脚本 | 本复核 |
|---|---|---|
| `SYNTHETIC_BENCHMARK_ONLY` | 有 | 维持 |
| `PHASE1_BENCH_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW` | 有，且写明严禁自标 `CLOSED` | 不改为 CLOSED |
| `UEOT-V1.0 = READ_ONLY` | 有 | 维持 |
| `Baseline Update = NO_GO` | 有 | 维持 |
| `MAJOR_REVISION / NO_GO` | 有 | 维持 |
| `theory_PASS = 0` | 有 | 维持 |
| `Industrial Validation = NOT_RUN` | 有 | 维持 |
| `CL-010a/b = UNPROVEN` | 有 | 维持 |
| `global_originality_claim = NOT_CLAIMED` | 有 | 维持 |

报告 §五已声明：工业/核电生产数据未测、硬断电未测、默认 5 s timeout 下 `SQLITE_BUSY` 未饱和。与复跑一致。

---

## 7. 未验证事项

1. 未用 Python 3.13 / 其他 SQLite 版本复跑（有意对齐原环境）。
2. 未跑 `--quick` 对照（完整跑已覆盖 B1–B3）。
3. 未对 `add_assertion` / `promote_cae_output` / `register_gran_map` 做独立多进程竞态。
4. 未测 NFS/网络盘、容器多节点、真实 BOM/P&ID/STEP/CAE 库。
5. 未测 `SIGKILL` / 拔电 / 内核崩溃 WAL 恢复。
6. 未把 `busy_timeout` 降到可稳定打出 `SQLITE_BUSY` 的阈值。
7. 未实测 10,000 级原生逐条写入墙钟（双方均用 60 s 截断推断）。

---

## 8. 强制维持的整轮治理状态

```
UEOT-V1.0                 = READ_ONLY
Baseline Update           = NO_GO
Current Verdict           = MAJOR_REVISION / NO_GO
theory_PASS               = 0
Industrial Validation     = NOT_RUN
CL-010a                   = UNPROVEN
CL-010b                   = UNPROVEN
global_originality_claim  = NOT_CLAIMED
Evidence Tag              = SYNTHETIC_BENCHMARK_ONLY
Phase 1 Bench 提交        = 独立复核完成，但不自标 CLOSED，不升级为工业验证
```

---

## 9. 产物位置

| 产物 | 绝对路径 |
|---|---|
| 本报告 | `/Users/maolei/.openmausbot/task-workspaces/6fd0e1b3-d9c7-4c99-bbf9-7d4bc53f2aa3/1cbd15e4-7381-4734-8529-b265198d16b6/INDEPENDENT_REVIEW_PHASE1_BENCH.md` |
| 本轮 SHA256SUMS | `/Users/maolei/.openmausbot/task-workspaces/6fd0e1b3-d9c7-4c99-bbf9-7d4bc53f2aa3/1cbd15e4-7381-4734-8529-b265198d16b6/SHA256SUMS_INDEPENDENT_PHASE1_BENCH.txt` |
| 复跑脚本副本 | `.../independent_rerun_sandbox/UEOT-DATA-BASE-PHASE1-BENCH/run_wal_benchmark.py` |
| 复跑 JSON | `.../independent_rerun_sandbox/UEOT-DATA-BASE-PHASE1-BENCH/independent_benchmark_results.json` |
| 复跑日志 | `.../independent_rerun_sandbox/UEOT-DATA-BASE-PHASE1-BENCH/independent_benchmark_run.log` |

可执行后续：Indigo 按 JSON 修正 LOW-1 表行，并将 LOW-2 的 `add_assertion` 降为源码推断或补竞态用例。不授权基线更新。
