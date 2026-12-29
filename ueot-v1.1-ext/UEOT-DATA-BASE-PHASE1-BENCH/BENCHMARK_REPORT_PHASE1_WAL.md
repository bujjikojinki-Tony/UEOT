# UEOT Phase 1 R2 数据底座高并发 WAL 压测与规模化性能基准报告

> **状态（Submission Status）**：`PHASE1_BENCH_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（严禁自标 `CLOSED`）  
> **证据标签（Evidence Tag）**：`SYNTHETIC_BENCHMARK_ONLY`（全部压测数据均为合成负载，**不构成**工业级生产性能认证或 `Industrial Validation = PASS`）  
> **治理红线（严格维持，零越界）**：
> - `UEOT-V1.0 = READ_ONLY`
> - `Baseline Update = NO_GO`
> - `Current Verdict = MAJOR_REVISION / NO_GO`
> - `theory_PASS = 0`
> - `Industrial Validation = NOT_RUN`
> - `CL-010a = UNPROVEN`、`CL-010b = UNPROVEN`
> - `global_originality_claim = NOT_CLAIMED`

---

## 一、事实（实测环境、只读基线与可复现命令）

### 1.1 只读基线与隔离核验
- **被测只读基线目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-PHASE1-R2/`
- **基线 `SHA256SUMS.txt` SHA-256**：`51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae`
- **压测后复核结果**：`24/24 OK`、零文件修改、零 `__pycache__`（全程以 `PYTHONDONTWRITEBYTECODE=1 python3 -B` 运行）。
- **独立输出目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-DATA-BASE-PHASE1-BENCH/`

### 1.2 实测环境规格
| 项目 | 实测值 |
|---|---|
| 执行时间戳（UTC） | `2026-12-17T03:28:19Z` – `2026-12-17T03:29:52Z` |
| 硬件平台 | `Apple M2`（8 cores, `16.0 GB` RAM, `arm64`） |
| 操作系统 | `macOS-26.7.3-arm64-arm-64bit` |
| Python 版本 | `3.9.6`（`Clang 21.0.0`） |
| SQLite 版本 | `3.51.0`（WAL 模式，`PRAGMA journal_mode=WAL;`） |
| 随机种子 | `--seed 20261217`（完全可复现） |
| 可复现命令 | `PYTHONDONTWRITEBYTECODE=1 python3 -B run_wal_benchmark.py --seed 20261217` |

---

## 二、事实（B1–B3 实测数据汇总）

所有原始指标落盘于 `benchmark_results.json`，完整终端运行日志落盘于 `benchmark_run.log`。

### 2.1 B1：多进程 SQLite WAL 并发读写与锁竞争压测（4 进程 & 8 进程）

**负载设计**：每个工作进程执行 20 次 `register_ueo` + 20 次 `add_assertion`（40 写）、40 次跨层/双时态混合只读查询（`query_historical_replay` / `get_occupies`），并在 `multiprocessing.Barrier` 同步下对 **20 个冲突槽位**（10 个同 `fp_ueo_id` + 10 个同 `phys_ueo_id`，同 `cfg="CFG-RACE"`、重叠区间 `[100, 200)`）并发抢注 `register_occupies()`。4 进程共 `400 ops`（80 次冲突抢注），8 进程共 `800 ops`（160 次冲突抢注）。

为杜绝掩盖 R2 源码行为，采用三种对照模式分别实测：
1. **`bare_r2`**：直接裸调 R2 未修改引擎接口，无外层重试、无外层事务封装；
2. **`retry_backoff_only`**：仅在外层增加 `SQLITE_BUSY` 指数退避重试，不改变 R2 默认事务边界；
3. **`retry_plus_immediate_tx`**：在写操作前由外层显式开启 `BEGIN IMMEDIATE`（配合 `busy_timeout=15000` 与指数退避重试）。

| 并发进程 | 模式 | 总操作数 | 耗时 (s) | 吞吐 (ops/s) | 综合延迟 P50/P95/P99 (ms) | 写延迟 P50/P95/P99 (ms) | 读延迟 P50/P95/P99 (ms) | `SQLITE_BUSY` 触发 / 耗尽 | `integrity_check` | `verify_audit_chain()` | `occupies` 抢注成功 / 拦截 | **AX-02 并发重叠违例（成对 / 失守槽位）** |
|---:|---|---:|---:|---:|---|---|---|---|---|---|---|---:|
| 4 | `bare_r2` | 400 | 0.9655 | 414.29 | 4.17 / 19.90 / 53.32 | 5.56 / 24.87 / 57.90 | 0.028 / 0.047 / 0.094 | 0 / 0 | `ok` | `True` (381条) | 80 / 0 | **120 对（20/20 槽位全失守）** |
| 4 | `retry_backoff_only` | 400 | 0.9697 | 412.51 | 4.27 / 20.23 / 45.15 | 5.77 / 27.19 / 72.46 | 0.029 / 0.046 / 0.086 | 0 / 0 | `ok` | `True` (381条) | 80 / 0 | **120 对（20/20 槽位全失守）** |
| 4 | `retry_plus_immediate_tx` | 400 | 0.9490 | 421.49 | 3.97 / 18.41 / 36.53 | 5.00 / 19.45 / 82.97 | 0.028 / 0.045 / 0.094 | 0 / 0 | `ok` | `True` (381条) | **20 / 60** | **0 对（0/20 失守，零漏拦）** |
| 8 | `bare_r2` | 800 | 3.1332 | 255.33 | 7.55 / 68.81 / 235.56 | 11.03 / 114.97 / 313.94 | 0.030 / 0.057 / 0.112 | 0 / 0 | `ok` | `True` (701条) | 160 / 0 | **560 对（20/20 槽位全失守）** |
| 8 | `retry_backoff_only` | 800 | 3.2575 | 245.59 | 7.48 / 73.78 / 181.86 | 11.55 / 113.02 / 305.58 | 0.029 / 0.054 / 0.111 | 0 / 0 | `ok` | `True` (701条) | 160 / 0 | **560 对（20/20 槽位全失守）** |
| 8 | `retry_plus_immediate_tx` | 800 | 3.0960 | 258.40 | 8.51 / 70.60 / 153.71 | 13.17 / 111.44 / 317.09 | 0.029 / 0.053 / 0.105 | 0 / 0 | `ok` | `True` (701条) | **20 / 140** | **0 对（0/20 失守，零漏拦）** |

**B1 关键事实结论**：
1. WAL 并发下读延迟极低（P50 仅 `0.028–0.030 ms`，P99 `≤ 0.112 ms`），且全部 6 组用例的 `PRAGMA integrity_check = ok` 与 `verify_audit_chain() = True` 均完整通过、零断链。
2. **`bare_r2` 暴露真实严重并发竞态（TOCTOU）**：在 4 进程与 8 进程并发抢注同一 `(fp, cfg)` 或 `(phys, cfg)` 重叠时间窗 `[100, 200)` 时，裸调 R2 的 `register_occupies()` **未能拦截任何一条并发冲突**（4 进程 80/80 全部写入成功，产生 $20 \times \binom{4}{2} = 120$ 对 AX-02 违例；8 进程 160/160 全部写入成功，产生 $20 \times \binom{8}{2} = 560$ 对 AX-02 违例；`block_set = 0`）。
3. 仅在外层加 `SQLITE_BUSY` 退避重试（`retry_backoff_only`）**无法修复**该竞态（仍为 120 / 560 对违例）。
4. 在外层于写前显式执行 `BEGIN IMMEDIATE`（`retry_plus_immediate_tx`）后，**AX-02 并发违例归零**（4 进程 20 成功 / 60 阻断入 `block_set`；8 进程 20 成功 / 140 阻断入 `block_set`），且吞吐反略高于裸调（因冲突请求提前走阻断路径）。
5. 6 组用例 `SQLITE_BUSY` 均为 `0`，原因是 Python `sqlite3.connect()` 默认内置 `5,000 ms` busy timeout，而本轮单次写锁等待最大延迟为 `714.7 ms`（未触及 5 秒超时阈值），且裸调中 `SELECT` 未开启事务故未触发 WAL 读升写死锁（代价是牺牲了隔离性导致 TOCTOU 漏拦）。

---

### 2.2 B2：规模化图谱与审计链性能基准（Scale Curve）

#### B2.1 原生 R2 逐条 API 写入探针（60 秒硬超时截断）
逐条调用未修改的 `eng.register_ueo()`（每条写入均触发 `_append_audit_in_tx -> _compute_state_hash()` 全 12 表扫描）：

| 目标 UEO 数 | 实际完成 UEO 数 | 是否触发 60s 截断 | 总耗时 (s) | 前 50 条写均值 (ms) | 末 50 条写均值 (ms) | DB 体积 (KB) | `verify_audit_chain()` (ms) |
|---:|---:|---|---:|---:|---:|---:|---:|
| 200 | 200 | 否 | 0.1528 | 0.268 | 1.254 | 188.0 | 4.22 |
| 500 | 500 | 否 | 0.9116 | 0.359 | 3.386 | 324.0 | 10.36 |
| 1,000 | 1,000 | 否 | 3.4445 | 0.265 | 6.516 | 540.0 | 22.05 |
| **5,000** | **4,163** | **是（60.02s 截断）** | **60.0211** | 0.267 | **28.437** | 1,932.0 | 88.93 |

**量化规律**：从 200 → 500 → 1,000 条，规模增长 $2.5\times$ 和 $2.0\times$ 时，总耗时分别增长 $5.97\times$（$2.5^2=6.25$）与 $3.78\times$（$2.0^2=4.00$）；单条写入延迟从初始 `0.27 ms` 线性恶化至第 4,163 条时的 `28.44 ms`（**超过 100 倍退化**）。原因为单写 $O(N)$ 导致批量构建严格呈 **$O(N^2)$**；目标 5,000 级单轮在 60 秒截断线处仅完成 4,163 条（10,000 级原生逐条构建已可明确判定远超 60 秒，约需 340+ 秒，故不盲目空耗）。

#### B2.2 全规模（1,000 / 5,000 / 10,000 UEO）查询与审计核验曲线
为完整实测 `1,000` / `5,000` / `10,000` UEO 规模（含关联 `representations`、`occupies`、`assertions`、`historical_ledger` 共 `4,001` / `20,001` / `40,001` 业务行及 `1,000` / `5,000` / `10,000` 条完整 `audit_ledger` 记录）下的 R2 查询与审计核验曲线，使用严格等价 R2 Schema 的批量事务构建器生成数据库，并全部通过 R2 原生 `verify_audit_chain() == True` 校验：

| UEO 规模 ($N$) | 总业务行数 / 审计条数 | 批量构建耗时 (s) | Checkpoint 后 DB 体积 (KB) | 按配置回放查询 `query_historical_replay` P50/P95/P99 (ms) | 占用检索 `get_occupies` P50/P95/P99 (ms) | 跨层追溯 `check_occupies_cross_layer_consistency` P50/P95/P99 (ms) | `verify_audit_chain()` 均值 / P95 (ms) | 其中 `compute_state_hash()` 均值 (ms) | 每千 UEO 审计核验耗时 (ms/1k) |
|---:|---:|---:|---:|---|---|---|---|---|---:|
| **1,000** | 4,001 / 1,000 | 0.0891 | 900.0 | 0.052 / 0.057 / 0.099 | 0.039 / 0.040 / 0.055 | **7.886 / 8.450 / 9.339** | **71.38** / 96.81 | 48.41 (67.8%) | 71.38 |
| **5,000** | 20,001 / 5,000 | 0.4439 | 4,060.0 | 0.157 / 0.160 / 0.261 | 0.166 / 0.181 / 0.235 | **40.043 / 42.875 / 44.159** | **320.45** / 324.88 | 245.63 (76.6%) | 64.09 |
| **10,000** | 40,001 / 10,000 | 0.8840 | 8,016.0 | 0.295 / 0.313 / 0.477 | 0.322 / 0.339 / 0.404 | **82.589 / 85.947 / 86.584** | **653.15** / 706.49 | 492.40 (75.4%) | 65.32 |

**B2.2 量化规律**：
1. **`verify_audit_chain()` 严格呈 $O(N)$ 线性增长**：从 1,000 → 5,000 → 10,000 UEO，耗时从 `71.38 ms` → `320.45 ms` → `653.15 ms`（斜率稳定在 `~64–71 ms / 1,000 UEO`，约 `~16 ms / 1,000 业务行`），其中 `compute_state_hash()` 全 12 表扫描与 JSON 规范化哈希占总核验时间的 **68%–77%**。
2. **跨层追溯 `check_occupies_cross_layer_consistency()` 同样呈 $O(N)$ 线性退化**：从 `7.89 ms`（1k）→ `40.04 ms`（5k）→ `82.59 ms`（10k）。
3. **按配置回放与占用检索在无二级索引下亦呈线性全表扫描趋势**：P50 随规模由 `0.052 ms` → `0.157 ms` → `0.295 ms`（`query_historical_replay`）及 `0.039 ms` → `0.166 ms` → `0.322 ms`（`get_occupies`）；在 10,000 级仍处于亚毫秒级，但随规模升至百万级将线性恶化。

---

### 2.3 B3：WAL Checkpoint 与异常回滚恢复一致性测试

1. **`PRAGMA wal_checkpoint(TRUNCATE)` 实测**：
   - **Checkpoint 前**：`b3_recovery.db = 4,096 B`，`-wal = 3,135,352 B`（约 3.0 MB），`-shm = 32,768 B`。
   - **Checkpoint 执行**：耗时 `6.472 ms`，返回 `(busy=0, log_frames=0, checkpointed_frames=0)`。
   - **Checkpoint 后**：`b3_recovery.db = 196,608 B`（所有热页刷回主库），`-wal = 0 B`（成功截断），`-shm = 32,768 B`。
   - **跨连接重开核验**：`PRAGMA integrity_check = ok`，`verify_audit_chain() = True`，前后 `state_hash` 逐位一致（`4d5a2a224227ff5233932621435f21392146c0d0f0c2fe64a42c08f03fd1c073`）。
2. **三类异常/回滚恢复零漂移核验**（基线 `head_seq = 161`）：
   - **场景 1（显式多表事务中途异常 + `ROLLBACK`）**：在 `BEGIN IMMEDIATE` 中插入 `ueos` 与 `assertions` 后抛出 `RuntimeError` 并回滚 → 12 表行数、`state_hash`、`audit_ledger` 零漂移（`zero_drift = True`）。
   - **场景 2（未提交连接突发关闭模拟进程崩溃）**：`BEGIN IMMEDIATE` 写入 `ueos` 后直接 `close()` → SQLite 自动回滚，12 表行数、`state_hash`、`audit_ledger` 零漂移（`zero_drift = True`）。
   - **场景 3（引擎 API 校验拒绝：重复 `aid` + 未注册非人类主体）**：触发 `ValueError` 与 `PermissionError` → 12 表行数、`state_hash`、`audit_ledger` 零漂移（`zero_drift = True`）。

---

## 三、暴露的真实瓶颈（基于 R2 源码与实测证据）

1. **【严重 / 正确性缺陷】`register_occupies()` 与 `add_assertion()` 存在多进程 TOCTOU 并发竞态（AX-02 / D-H5 并发漏拦）**
   - **源码定位**：`ueot_db_engine.py:578` 使用默认 `isolation_level=""`（Python `sqlite3` 仅在 DML 时隐式开启事务，`SELECT` 不加锁）；`register_occupies()`（L1251–L1285）先执行 `SELECT ... FROM occupies` 检查重叠，再执行 `INSERT`。多进程并发到达时，所有进程在 `SELECT` 阶段均读到空冲突集，随后依次串行完成 `INSERT`，导致 4 进程下 120 对、8 进程下 560 对 AX-02 重叠冲突全部漏拦。
   - **验证证据**：B1 `bare_r2` 与 `retry_backoff_only` 均复现 20/20 槽位失守；仅外层改用 `BEGIN IMMEDIATE`（`retry_plus_immediate_tx`）后违例归零。
2. **【高 / 扩展性瓶颈】每次写入在事务内重算全 12 表 `state_hash`，导致单写 $O(N)$、批量构建 $O(N^2)$**
   - **源码定位**：`ueot_db_engine.py:597-652` `_append_audit_in_tx()` 每次调用均执行 `_compute_state_hash(cur)`，扫描全部 12 张表并做全量 Python 字典转换与 JSON 序列化。
   - **验证证据**：B2.1 实测 5,000 UEO 原生逐条写入在 60 秒超时截断仅完成 4,163 条，末 50 条写延迟升至 `28.44 ms`（较初始恶化 >100 倍）；同时在 B1 8 进程并发下，锁持有时间随表规模线性拉长，直接放大写尾延迟（P99 达 `317 ms`）。
3. **【中 / 查询瓶颈】`check_occupies_cross_layer_consistency()` 与 `check_2d3d_cae_consistency()` 全表加载 `representations` 至 Python 内存**
   - **源码定位**：`ueot_db_engine.py:1372` `all_reps = list(self.reps.values())` 在每次单点核查时反序列化整张 `representations` 表。
   - **验证证据**：B2.2 实测单次跨层追溯耗时随规模严格线性恶化（1k: `7.89 ms` → 5k: `40.04 ms` → 10k: `82.59 ms`）。
4. **【中 / 索引缺失】`SCHEMA_SQL` 缺少业务高频查询的复合二级索引**
   - **源码定位**：`ueot_db_engine.py:417-557` 除主键外无任何二级索引（如 `occupies(cfg, status, fp_ueo_id, t_from, t_to)`、`assertions(ueo_id, prop, cfg, t_from, t_to)`、`representations(anchor_ueo, cfg)`）。
   - **验证证据**：B2.2 中 `query_historical_replay` 与 `get_occupies` P50 延迟随 $N$ 从 1k→10k 线性增长约 6–8 倍。

---

## 四、推断与 Phase 2 工程演进建议

> 以下内容为基于上述实测事实的**工程推断与 Phase 2 建议**，尚未在 R2 中实现或验证。

1. **【P0 必改 — 消除 TOCTOU】在引擎内部强制 `BEGIN IMMEDIATE` + 统一退避重试包装 + 显式 `PRAGMA busy_timeout`**
   - 将所有含“先查冲突后写入”语义的写方法（`register_occupies`、`add_assertion`、`promote_cae_output`、`register_gran_map`）统一包裹在 `BEGIN IMMEDIATE` 原子事务中，避免多进程读快照竞态；同时在引擎连接初始化时显式配置 `PRAGMA busy_timeout=15000;` 与 `PRAGMA synchronous=NORMAL;`（WAL 推荐配置），并在写入口内置可配置抖动退避重试。
2. **【P0 必改 — 消除 $O(N^2)$ 写入瓶颈】将全表 `state_hash` 改为增量状态承诺（Incremental Merkle / 表级滚动哈希）或周期性检查点绑定**
   - 保留单条 `audit_ledger` 链式哈希（$O(1)$），将 12 表状态绑定由“每写全表扫描 $O(N)$”升级为“按主键/表分片增量 Merkle Root（$O(\log N)$）或批量提交周期性快照检查点”，既保持对直接 SQL 篡改的强检出能力，又使批量导入从 $O(N^2)$ 降至 $O(N \log N)$ 或 $O(N)$。
3. **【P1 必改 — 消除查询全表拉取并补齐复合索引】**
   - 将 `check_occupies_cross_layer_consistency()` 的 `self.reps.values()` 改为带参数化 `WHERE anchor_ueo IN (?, ?) AND cfg = ?` 的下推 SQL 查询，将单次跨层追溯从 $O(N)$ 降为 $O(1)$；
   - 为 `representations(anchor_ueo, cfg)`、`occupies(cfg, status, fp_ueo_id)`、`occupies(cfg, status, phys_ueo_id)`、`assertions(ueo_id, prop, cfg, status)` 增建复合索引。
4. **【P2 架构演进】多节点 / 高写并发场景迁移至 PostgreSQL（Serializable / Exclusion Constraint）**
   - 若 Phase 2 面向多服务实例并发写入（>100 write ops/s 持续负载），SQLite 单写者锁架构将成为硬上限；PostgreSQL 的 `EXCLUDE USING gist` 可在数据库内核层原生强制 AX-02 半开时间区间 `[t_from, t_to)` 不重叠不变量。

---

## 五、未验证事项（诚实边界）

1. **真实工业/核电大规模数据与网络存储 I/O 未验证**：本轮为单机 Apple M2 本地 SSD 上的合成压测（`SYNTHETIC_BENCHMARK_ONLY`），未在 NFS/网络盘、容器多节点或真实核电工程 BOM/P&ID/STEP/CAE 生产库上测试。
2. **操作系统级硬断电（`SIGKILL` / 拔电）未验证**：B3 仅验证了应用层异常回滚与连接未提交关闭，未覆盖操作系统内核崩溃或磁盘掉电场景下的 WAL 恢复。
3. **极端写超时触发 `SQLITE_BUSY` 恢复路径未在默认 5s timeout 下饱和触发**：因本机 M2 单写耗时远低于 5,000 ms，B1 中 6 组用例 `SQLITE_BUSY = 0`；在更低 `busy_timeout`、慢速磁盘或 >10,000 行全表哈希写锁持续阻塞下的重试恢复率仍待后续专项验证。
4. **独立评审待完成**：本轮全部产物与结论尚待 Sunny 独立复核与复跑（当前状态：`PHASE1_BENCH_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`）。
