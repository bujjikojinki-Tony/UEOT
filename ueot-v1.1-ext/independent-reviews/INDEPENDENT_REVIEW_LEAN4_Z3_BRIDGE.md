# UEOT Lean 4 ↔ Z3 单一事实源机械桥接原型独立复核报告（Sunny）

> **独立复核裁决**：`PASS_WITH_MINOR_SYNC`  
> **复核对象提交状态（Indigo 原文，未改写）**：`BRIDGE_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（未自标 `CLOSED`）  
> **TCB 分级（Indigo 原文，未改写）**：`PARTIALLY_MECHANIZED_SSOT_WITH_EXPLICIT_TCB`（未宣称 `FULL_FORMAL_BIJECTION_PROVEN`）  
> **本轮是否将桥接 / 理论 / 工业验证标为 CLOSED**：否  
> **硬红线**：零越界  
> **新缺陷分级**：HIGH = 0，MEDIUM = 0，LOW = 2，INFO = 4  
> **整轮强制维持**：`UEOT-V1.0 = READ_ONLY` · `Baseline Update = NO_GO` · `Current Verdict = MAJOR_REVISION / NO_GO` · `theory_PASS = 0` · `Industrial Validation = NOT_RUN` · `CL-010a/b = UNPROVEN` · `global_originality_claim = NOT_CLAIMED`

---

## 0. 总裁决（先结论）

1. **隔离复跑可复现核心结论。** 生成器两轮字节 100% 确定（相对提交物 0 字节 diff）；Lean 4.37.0 清除 `.lake/` 后冷编译 `Build completed successfully (30 jobs)`，0 `warning:`、0 `sorry` / `sorryAx`；23 条 `#print axioms` 仅含空集 / `propext` / `Classical.choice` / `Quot.sound`。Z3 5.5.0：19/19 公理双向 `unsat`、联合合取 `unsat`/`unsat`、`V-01..V-09` 9/9 `unsat`、`EXT-01..EXT-07` 7/7 消融 `sat`、SMT-LIB2 21 断言 `sat`。交叉验证 13×11 = **143/143** 一致。
2. **`↔` 定理连接的是生成标识符与 R3 定义，不是空洞 `P ↔ P`。** `EquivalenceProofs.lean` 20 条定理中 11 条在 `unfold gen_*` 与 `UEOT.*` 后 `Iff.rfl`（定义相等）；其余引用 R3 已证定理或对 FOL 层做构造性推理。生成版与 R3 是两个独立命名的定义。
3. **反向边界用例 3/3 检出，交叉验证不是恒真。** 将 IR `EXT-01` 弱化为 `True` 后，对 CAE R3 双向等价在 `EXT-01` 上失败（`fwd=sat, bwd=unsat`，其余 18 条仍等价）。将 M01 的 `occupies` 改不对称、或将 `rep2d∧rep3d` 重叠，Lean 判定器与 Z3 均由 True→False；单边变异产生失配。
4. **两处 LOW 为机械化覆盖披露不足，不改复跑结论。** 11 项交叉性质中 `PROM-GATES` / `PROP-UNBLOCKED` 两侧均为手写编码（未走 `fol_axioms` AST）；11 个 Lean `Bool` 判定器仅 3 条内核 `↔`，且其中 `thm_evalAX09Status3_iff_gen` 的右侧是内联命题，不是 `gen_AX09_historicallyQueryable`。
5. **硬红线零越界。** 源目录前/后 `21/21`、`15/15`、`16/16` OK，零 `__pycache__` / `*.pyc`。不将本提交自标 `CLOSED`，不升级为 `FULL_FORMAL_BIJECTION_PROVEN`，整轮维持 `MAJOR_REVISION / NO_GO`，`theory_PASS = 0`。

---

## 1. 范围、材料与方法

### 1.1 只读审验对象（本轮对源目录零写入）

| 对象 | 绝对路径 | `SHA256SUMS.txt` SHA-256 | 核验 |
|---|---|---|---|
| 待复核 BRIDGE | `/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-LEAN4-Z3-BRIDGE/` | `23666a79e8e49859c11e71cf2d738d960843a3c988dc8184e1e8a221bfdcb21f` | 前/后 `21/21 OK` |
| 只读基线 Lean 4 R3 | `…/UEOT-LEAN4-FORMALIZATION-R3/` | `426ca65cd55a603338c40d7dcb698a050fe6c77f483029e503a23c0adc5606e4` | 前/后 `15/15 OK` |
| 只读基线 CAE R3 | `…/UEOT-DATA-BASE-2D3D-CAE-R3/` | `23c094271bdc85e16eb8b8e17be56cac0671fdd3489b55e2e2a325c6b8068a6a` | 前/后 `16/16 OK` |

源目录 `.lake/` 构建缓存不在 `SHA256SUMS.txt` 内，未计入交付哈希。本轮未修改源目录任何文件。

### 1.2 独立复跑环境（实测，非转述）

| 项目 | 取值 |
|---|---|
| Lean / Lake | Lean 4.37.0（`8ace68f13a4e75a6379035dc8cb6366221ca8c1d`，arm64-apple-darwin24.6.0）/ Lake 5.0.0 |
| Z3 | 5.5.0；解释器 `/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/94cdfb1a-570f-47d4-b6c5-42f1a8ec59d5/UEOT-L1-PO08-AUDIT/.venv_z3/bin/python -B` |
| 生成器 | 系统 `python3 -B`（不依赖 Z3） |
| 命令前缀 | `PYTHONDONTWRITEBYTECODE=1`；`PATH` 含 `$HOME/.elan/bin` |
| 隔离方式 | 三目录 `rsync` 到本任务 `independent_rerun_sandbox/`（排除 `.lake/`、`__pycache__`、`*.pyc`）；全部输出写入 `independent_rerun_sandbox/independent_outputs/` |
| 墙钟（UTC） | 生成器 `2026-12-17T06:26:17Z`；冷编译 `06:26:26Z`–`06:26:29Z`；Z3 `06:27:03Z`–`06:27:10Z`（7252.85 ms）；交叉验证 `06:27:10Z`–`06:27:16Z`（5728.62 ms）；边界 `06:27:16Z`–`06:27:18Z` |

测试方案与执行结果分开记录：本节为方案；第 4–5 节为实际运行结果。未运行的项见第 7 节，不声称通过。

### 1.3 本轮实际执行的命令

1. 源目录 `shasum -a 256 -c SHA256SUMS.txt`（三目录，复核前与复核后各一次）
2. 隔离副本 `python3 -B generate_bridge.py --verify-determinism`（连续两轮）并对三份生成物与提交字节做 diff
3. `rm -rf lean_bridge/.lake && lake build`（冷编译）
4. Z3 5.5.0：`verify_z3_bridge.py --json independent_z3_bridge_results.json`
5. `run_model_crosscheck.py`（使用刚冷编译的 `ueot_crosscheck`）
6. 独立边界套件 `independent_boundary_tests.py`（3 项）

---

## 2. 完整性与报告—原始数据一致性

### 2.1 事实：前后完整性

- BRIDGE：`21/21 OK`；FORMALIZATION-R3：`15/15 OK`；DATA-BASE-R3：`16/16 OK`。复核前/后 `SHA256SUMS.txt` 文件哈希不变。
- 源目录与隔离沙箱均零 `__pycache__` / `*.pyc`。
- 源目录 `model_crosscheck_results.json` 仍为提交值 `elapsed_ms=4678.87`、`agreements=143`（隔离复跑另写独立 JSON，未回写源）。
- IR / 报告 / 复跑 JSON 均标注 `BRIDGE_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`、`PARTIALLY_MECHANIZED_SSOT_WITH_EXPLICIT_TCB`；正文写明严禁自标 `CLOSED`、不声称 `FULL_FORMAL_BIJECTION_PROVEN`。
- 硬红线字段在 `ueot_axiom_ir.json`、`BRIDGE_REPORT_LEAN4_Z3.md`、Z3 JSON、交叉验证 JSON 四处一致：`UEOT-V1.0=READ_ONLY`，`Baseline_Update=NO_GO`，`Current_Verdict=MAJOR_REVISION / NO_GO`，`theory_PASS=0`，`Industrial_Validation=NOT_RUN`，`CL-010a/b=UNPROVEN`，`global_originality_claim=NOT_CLAIMED`。

### 2.2 事实：报告数字 vs 独立复跑 JSON

| 主张 | 提交 JSON / 报告 | 本轮隔离实测 | 判定 |
|---|---|---|---|
| 生成物 SHA-256（三文件） | `577f49e9…` / `dda798ea…` / `e13672b3…` | 相同，相对提交 0 字节 diff | 一致 |
| `lake build` | 30/30，0 warnings，0 `sorry` | 30/30，构建日志无 `warning:` / `sorry` | 一致 |
| `#print axioms` 23 条 | 仅标准内核公理 | 23 条，非标准公理 0，`sorryAx` 0 | 一致 |
| 公理双向等价 | 19/19 `unsat`/`unsat`，联合 `unsat`/`unsat` | 19/19，联合 `unsat`/`unsat` | 一致 |
| SMT-LIB2 | 21 断言 `sat`；AX-02-OCCUPIES 违例 `unsat`；AX-09-STATUS3 违例 `unsat` / 非空 `sat` | 相同 | 一致 |
| V-01..V-09 | 9/9 `unsat` | 9/9 | 一致 |
| EXT 消融 | 7/7 `sat` | 7/7 | 一致 |
| 交叉验证 | 13 模型 × 11 性质 = 143/143 | 143/143（100.00%） | 一致 |
| 耗时 | Z3 7806.6 ms；交叉 4678.87 ms | Z3 7252.85 ms；交叉 5728.62 ms | 机器噪声，不记缺陷 |

未发现核心结论被夸大。两处 LOW 见第 3.4 节。

---

## 3. 代码审计（事实 / 推断 / 建议分开）

审读 `generate_bridge.py`、`ueot_axiom_ir.json`、`GeneratedSpec.lean`、`EquivalenceProofs.lean`、`AxiomAudit.lean`、`ModelCrossCheck.lean`、`verify_z3_bridge.py`、`run_model_crosscheck.py`。源目录零写入。

### 3.1 单一事实源：FOL AST 机械双端生成 — **事实**

- `ueot_axiom_ir.json`：14 sort、77 函数、21 条 `fol_axioms`、13 条 `lean_unbounded_specs`、9 条 `violations`、7 条 `ablation_targets`。
- `fol_axioms` 含 **0** 个 `"op":"raw"` 节点。同一 AST 经 `compile_ast_smt2` / `compile_ast_to_z3` / `compile_ast_lean` 分别发射 SMT-LIB2、Z3 表达式与 Lean FOL 层。
- `emit_smt2` 遍历 `ir["fol_axioms"]`；`emit_lean_generated_spec` 的 Part 2 对 `fol_mirror_ids` 使用**同一** `ax["formula"]`。生成文件头写入 IR SHA-256 `bf3135945556a70fb5abf2c1827406e2336cec9e319ff0ed5bac19a29173d978`，与 `ueot_axiom_ir.json` 文件哈希一致。
- 隔离重跑 `generate_bridge.py --verify-determinism` 两轮，三份产物与提交字节逐位相同。

**推断**：Z3 侧与 SMT-LIB2 侧不是独立手写拼凑；它们由同一 FOL AST 编译。

### 3.2 Lean 无界规范层是平行 IR，含 `raw` 孔 — **事实**

- `lean_unbounded_specs` 含 **65** 个 `"op":"raw"`（Lean 字段访问、构造子、`UEOT.*` 标识符）。`compile_ast_lean` 对 `raw` 直接嵌入 `node["code"]`。
- FOL Lean 镜像只覆盖 8/21 条公理：`AX-02-OCCUPIES`、`AX-09-STATUS3`、`EXT-01..EXT-06`。`EXT-07` 与 `AX-01/03–08/10–12` 无 FOL 层 Lean 定义。
- `FOLEnv` 结构体字段在 `generate_bridge.py` 中硬编码，不是从 `ir["functions"]` 生成。
- `verify_z3_bridge.py` 主体是生成器内的 `VERIFY_Z3_TEMPLATE` 字符串，IR 只替换标识符/哈希；校验控制流本身属于 Python TCB。

此项与报告 §2.2「Python 代码发射器未形式化验证」一致，记 **INFO-1**。

### 3.3 `EquivalenceProofs`：非空洞同义反复 — **事实**

20 条 `theorem` 均把 `UEOTBridge.Generated.gen_*` / `fol_*` 连接到 `UEOT-LEAN4-FORMALIZATION-R3` 的 `UEOT.*`（或 FOL 层推论），两侧标识符不同。

| 类型 | 条数 | 例子 |
|---|---:|---|
| `unfold` 两侧后 `Iff.rfl`（定义相等） | 11 | `thm_bridge_ext02_binding_iff`：`gen_EXT02_validCAEPromotionBinding ↔ UEOT.ValidCAEPromotionBinding` |
| 引用 R3 已证定理 / `cases` / 存在量词包装 | 8 | `thm_bridge_ext04_ext05_eval_iff`、`thm_bridge_ext06_potential_impact_iff`、`thm_bridge_ext07_granmap_iff`、`thm_bridge_ext01_holds` |
| FOL 层实质推理（非 `Iff.rfl`） | 1 | `thm_bridge_fol_ax09_status3_deleted_excludes_queryable`：由 `fol_AX_09_STATUS3` 推出 `AS3_DELETED` 排除可查询 |

对照 R3 `UEOT/Core.lean`：`ValidCAEPromotionBinding` 的四合取与生成版 `gen_EXT02_validCAEPromotionBinding` 定义相等，故 `Iff.rfl` 是预期的最强连接，不是同一符号的 `P ↔ P`。

`thm_bridge_fol_ax02_occupies_iff` 把 FOL AST 编译的 `fol_AX_02_OCCUPIES` 与无界规范 `gen_AX02_occupiesBidir` 定义相等，是两层 IR 在该公理上的交叉钉。

**INFO-2**：Lean `EXT-01` 在归纳类型 `RepClass` 上由构造子互斥成立；Z3 `EXT-01` 是三个独立谓词。报告 TCB 已写明该结构性非双射。

### 3.4 交叉验证判定器覆盖 — **事实（LOW）**

Lean 侧 11 个 `eval*` 均为手写 `Bool` 函数，不是从 IR 生成。内核 `↔` 只有 3 条：

- `thm_evalCardinality_iff_gen`：真正连接到 `gen_EXT07_cardinalitySatisfies`
- `thm_evalAX09Status3_iff_gen`：名称含 `_iff_gen`，右侧却是 `ConcreteModel` 字段上的内联命题，**未**引用 `gen_AX09_historicallyQueryable`
- `thm_evalPromGates_iff_prop`：连接到内联 Kleene 命题，不是 FOL 公理

Z3 侧 9 项（`EXT-01..07`、`AX-02-OCCUPIES`、`AX-09-STATUS3`）实例化 IR 公理后做 `sat(公理 ∧ 事实)`。`PROM-GATES` 与 `PROP-UNBLOCKED` 在 `run_model_crosscheck.py` 内另建 `Context` 手写编码，**不读取** `fol_axioms`。

交叉语义是「公理与部分赋值是否可满足」，不是封闭有限模型上的全称求值。负例仍能造成 `unsat`；正例允许未约束函数被补全。报告 TCB 已声明「143 ≠ 全称双射」。

**LOW-1**  
位置：`cross_check/run_model_crosscheck.py` `eval_model_in_z3` 的 `PROM-GATES` / `PROP-UNBLOCKED`；`lean_bridge/UEOTBridge/ModelCrossCheck.lean` `evalPromGates` / `evalPropUnblocked`。  
依据：这两项在 Z3 侧不调用 `b["axioms"][...]`。  
影响：143 项中 2×13=26 项是双端手写算法一致，不是 SSOT IR 一致。不推翻其余 9 项 IR 实例化结果。  
建议：从 IR 发射这两项，或在报告 M3 明确标注 `HANDWRITTEN_DUAL_ENCODING`。

**LOW-2**  
位置：`ModelCrossCheck.lean` 11 个 `eval*` 与 3 条可靠性定理。  
依据：无 `evalEXT01`…`evalEXT06` / `evalAX02` / `evalPropUnblocked` 的内核 `↔ gen_*`；`thm_evalAX09Status3_iff_gen` 不引用生成定义。  
影响：143/143 不构成「Lean 判定器 = GeneratedSpec」的内核证明。  
建议：补全 `↔` 或把定理改名并在 TCB 列出未覆盖判定器。

**INFO-3**：报告「23 条定理 = 20 条等价 + 3 条判定器」计数正确，未声称 11/11 均有内核 `↔`。

**INFO-4**：`FOLEnv` 硬编码与 FOL 镜像 8/21 属于已声明的 Python TCB，不单列缺陷。

---

## 4. 隔离冷编译与公理审计（实测）

日志：`independent_rerun_sandbox/independent_outputs/lean4_bridge_build.log`、`lean4_bridge_axiom_audit.log`。

- 清除 `lean_bridge/.lake/` 后 `lake build`：`Build completed successfully (30 jobs)`。
- 构建日志无 `warning:`、无 `sorry`、无 `sorryAx`。`#print axioms` 以 `info:` 输出（与提交 `logs/lean4_bridge_build.log` 相同模式）。
- 23 条定理公理依赖：11 条空集，其余仅 `propext` / `Classical.choice` / `Quot.sound`。非标准公理 0。
- 产物：`lean_bridge/.lake/build/bin/ueot_crosscheck` 存在（隔离副本内）。

---

## 5. Z3 复跑、交叉验证与独立边界（实测）

### 5.1 Z3 5.5.0 官方夹具

日志 / JSON：`independent_outputs/z3_bridge_run.log`、`independent_z3_bridge_results.json`。  
总体：`overall_passed=true`，耗时 7252.85 ms。

| 项 | 结果 |
|---|---|
| SMT-LIB2 21 断言 | `sat` |
| AX-02-OCCUPIES 双向违例 | `unsat` |
| AX-09-STATUS3 `DELETED ∧ queryable` | `unsat` |
| AX-09-STATUS3 非空见证 | `sat` |
| 19 条 vs CAE R3 双向 | 19/19 `unsat`/`unsat` |
| 联合合取 | `unsat` / `unsat` |
| 21 公理联合一致 | `sat` |
| V-01..V-09 | 9/9 `unsat` |
| EXT-01..07 留一消融 | 7/7 `sat` |

### 5.2 模型交叉验证

日志 / JSON：`independent_outputs/model_crosscheck.log`、`independent_model_crosscheck_results.json`。  
`agreements=143` / `total_judgments=143`，`mismatches_count=0`，耗时 5728.62 ms。

负例各击中单性质：M02 `EXT-01` … M13 `PROP-UNBLOCKED`；M01 全 True。与提交日志一致。

### 5.3 独立反向 / 边界用例（本轮新增，3/3 PASS）

脚本：`independent_rerun_sandbox/independent_boundary_tests.py`  
JSON：`independent_outputs/independent_boundary_results.json`

| ID | 操作 | 实测 | 结论 |
|---|---|---|---|
| `IB-EQ-FAIL-EXT01-WEAKEN` | 内存中把 IR `EXT-01` 公式改为 `True`，重跑 vs CAE R3 双向 | `ext01.equivalent=False`，`fwd=sat`，`bwd=unsat`；其余 18 条仍等价；`all_equivalent=False` | 双向等价能检出 IR 被削弱，不是恒 `unsat` |
| `IB-XCHECK-DETECT-AX02-ASYM` | M01：`occupiesUFp=True`，`fpOccupiedByFpU=False` | 原 L/Z=`True`/`True`；变异 L/Z=`False`/`False`；单边变异失配=`True` | 交叉验证能检出 occupies 不对称 |
| `IB-XCHECK-DETECT-EXT01-OVERLAP` | M01：`rep2d=rep3d=True` | 原 L/Z=`True`/`True`；变异 L/Z=`False`/`False`；单边失配=`True` | 交叉验证能检出 EXT-01 重叠 |

---

## 6. TCB 评估与硬红线

### 6.1 同意的 TCB 边界（独立判断后交叉复核）

报告 §2.1 / §2.2 的划分成立：

1. 已机械化：FOL AST → SMT-LIB2 / Z3 / 8 条 Lean FOL 镜像的确定性编译；生成 Lean 无界规范 ↔ R3 的 20 条内核定理；Z3 生成公理 ↔ CAE R3 手写公理 19/19 双向 `unsat`；13 个合成模型上 143 项布尔一致。
2. 仍属 TCB：Python 发射器；`raw` 孔与硬编码 `FOLEnv`；无界 Lean vs 有界 Z3 的域差（EXT-01/03/06/07、AX-08/09）；143 项有限差分 ≠ 全称双射；Lean 4.37.0 / Z3 5.5.0 / Python 运行时。

独立补充（见 LOW-1/2）：11 项交叉性质并非全部从 IR 编译；判定器内核 `↔` 仅 3/11。这强化「部分机械化」判断，不构成越界宣称。

### 6.2 硬红线核查 — **事实**

| 治理项 | 锁定状态 | 本轮 |
|---|---|---|
| `UEOT-V1.0` | `READ_ONLY` | 维持 |
| `Baseline Update` | `NO_GO` | 维持 |
| `Current Verdict` | `MAJOR_REVISION / NO_GO` | 维持 |
| `theory_PASS` | `0` | 维持 |
| `Industrial Validation` | `NOT_RUN` | 维持 |
| `CL-010a` / `CL-010b` | `UNPROVEN` | 维持 |
| `global_originality_claim` | `NOT_CLAIMED` | 维持 |
| 桥接状态 | `PARTIALLY_MECHANIZED_SSOT_WITH_EXPLICIT_TCB` + `BRIDGE_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW` | 维持；**不**改为 `CLOSED`，**不**改为 `FULL_FORMAL_BIJECTION_PROVEN` |

---

## 7. 未验证事项

1. 未重跑 CAE R3 自身的 `run_2d3d_cae_z3_check.py` 全套（仅由其 `build_extended_model` 被桥接校验器只读导入）。
2. 未对 Lean R3 基线再次 `lake build`（桥接冷编译已按 `lakefile.toml` `path = ../../UEOT-LEAN4-FORMALIZATION-R3` 重建该库）。
3. 未证明 Python 发射器语义保持，未证明无界 Lean ↔ 有界 Z3 全称双射。
4. 未做工业数据 / 现场验证。
5. 未穷举 11 个判定器相对于 GeneratedSpec 的反例（仅对 AX-02 与 EXT-01 做了变异检出）。

---

## 8. 强制维持的整轮治理状态

```
UEOT-V1.0              = READ_ONLY
Baseline Update        = NO_GO
Current Verdict        = MAJOR_REVISION / NO_GO
theory_PASS            = 0
Industrial Validation  = NOT_RUN
CL-010a / CL-010b      = UNPROVEN / UNPROVEN
global_originality_claim = NOT_CLAIMED
Lean_Z3_Bridge_Status  = PARTIALLY_MECHANIZED_SSOT_WITH_EXPLICIT_TCB
Bridge submission      = BRIDGE_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW
Sunny verdict          = PASS_WITH_MINOR_SYNC
```

不将本提交自标 `CLOSED`。LOW-1 / LOW-2 建议写入报告 TCB / M3，不阻塞本原型作为「显式 TCB 的部分机械化单源桥」被接受。

---

## 9. 产物位置

| 产物 | 绝对路径 |
|---|---|
| 本报告 | `/Users/maolei/.openmausbot/task-workspaces/6fd0e1b3-d9c7-4c99-bbf9-7d4bc53f2aa3/e708a1e4-b0ae-4726-b7bf-8a45d29de7aa/INDEPENDENT_REVIEW_LEAN4_Z3_BRIDGE.md` |
| 本轮 SHA256 清单 | `…/SHA256SUMS_INDEPENDENT_LEAN4_Z3_BRIDGE.txt` |
| 隔离沙箱 | `…/independent_rerun_sandbox/` |
| 复跑日志与 JSON | `…/independent_rerun_sandbox/independent_outputs/` |
| 边界脚本 | `…/independent_rerun_sandbox/independent_boundary_tests.py` |
