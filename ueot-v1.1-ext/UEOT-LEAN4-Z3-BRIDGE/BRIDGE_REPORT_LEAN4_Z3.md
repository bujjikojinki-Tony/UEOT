# UEOT-V1.1-EXT Lean 4.37.0 ↔ Z3 5.5.0 单一事实源机械桥接原型报告

- **项目目录**：`UEOT-LEAN4-Z3-BRIDGE/`
- **状态标签**：**`BRIDGE_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`**（严禁自标 `CLOSED`）
- **信任基分级（TCB Classification）**：**`PARTIALLY_MECHANIZED_SSOT_WITH_EXPLICIT_TCB`**（明确**不声称** `FULL_FORMAL_BIJECTION_PROVEN` 或消除全部 TCB）
- **工具链版本**：Lean 4.37.0 / Lake 5.0.0（纯标准库）、Z3 5.5.0（Python 绑定）
- **只读基线**：
  - `UEOT-LEAN4-FORMALIZATION-R3/`（`SHA256SUMS.txt` SHA-256：`426ca65cd55a603338c40d7dcb698a050fe6c77f483029e503a23c0adc5606e4`，复核 `15/15 OK`，零修改）
  - `UEOT-DATA-BASE-2D3D-CAE-R3/`（`SHA256SUMS.txt` SHA-256：`23c094271bdc85e16eb8b8e17be56cac0671fdd3489b55e2e2a325c6b8068a6a`，复核 `16/16 OK`，零修改、零 `__pycache__`）

---

## 0. 强制硬红线声明（零放宽）

| 治理项 | 当前锁定状态 |
|---|---|
| `UEOT-V1.0` | `READ_ONLY` |
| `Baseline Update` | `NO_GO` |
| `Current Verdict` | `MAJOR_REVISION / NO_GO` |
| `theory_PASS` | `0` |
| `Industrial Validation` | `NOT_RUN` |
| `CL-010a` / `CL-010b` | `UNPROVEN` / `UNPROVEN` |
| `global_originality_claim` | `NOT_CLAIMED` |
| `Lean_Z3_Bridge_Status` | `PARTIALLY_MECHANIZED_SSOT_WITH_EXPLICIT_TCB`（由 `NOT_MECHANIZED` 升级为显式 TCB 单源机械桥接原型） |

---

## 1. 架构概览与四项交付（M1–M4）

```
                   ueot_axiom_ir.json (M1: 单一事实源声明式 FOL AST)
                                        │
                        generate_bridge.py (M2: 确定性双端生成器)
                       ┌────────────────┴────────────────┐
                       ▼                                 ▼
      lean_bridge/UEOTBridge/GeneratedSpec.lean   z3_bridge/ueot_generated_axioms.smt2
                       │                          z3_bridge/verify_z3_bridge.py
                       ▼                                 │
      EquivalenceProofs.lean (↔ 机器证明 vs R3)          ▼
      ModelCrossCheck.lean (Decidable 可执行判定器)  Z3 5.5.0 双向 unsat 等价 vs CAE R3
      AxiomAudit.lean (#print axioms 23 定理)       + V-01..V-09 & EXT-01..07 7/7 消融
                       └────────────────┬────────────────┘
                                        ▼
                  cross_check/run_model_crosscheck.py (M3: 13 模型 × 11 性质 = 143 项 100% 一致)
```

### M1：单一事实源声明式 IR（`ueot_axiom_ir.json`）
- 以统一递归一阶逻辑 AST（`forall`、`exists`、`and`、`or`、`not`、`implies`、`iff`、`eq`、`neq`、`lt`、`le`、`ge`、`app`、`var`、`const`、`mem`、`count_finite`、`forall_finite`）声明：
  - **14 个 Sort**（含 CAE R3 全量有限枚举、`AssertionStatus3` 三构造子 `AS3_ACTIVE | AS3_SUPERSEDED | AS3_DELETED`、`Kleene3` 三值门控 `K3_T | K3_F | K3_U`），每项携带 `domain_annotation`；
  - **77 个函数/谓词签名**（含 `occupies` / `fp_occupied_by`、`asn_status3` / `asn_hist_queryable3`）；
  - **21 条一阶公理**：`AX-01..AX-12`、`EXT-01..EXT-07`、`AX-02-OCCUPIES`（双向 `occupies`）、`AX-09-STATUS3`（三构造子历史可查询充要条件）；
  - **13 条无界多态 Lean 4 规范**：覆盖 `EXT-01..EXT-07`、`AX-02-OCCUPIES`、`AX-06` `VisibleAt`、`AX-09` 三构造子 `historicallyQueryable`、`Kleene3` `andK` 与 `Promotion/Propagation` 核心安全性质；
  - **9 项违例负向查询**（`V-01..V-09`）与 **7 项扩展公理消融目标**（`EXT-01..EXT-07`，含 `EXT-07` 次级目标 `V-09`）。

### M2：确定性双端机械生成器（`generate_bridge.py`）
- **重复生成字节确定性**：连续两轮生成并通过外部 `shasum -a 256` 逐字节比对，差异 **0 字节**（日志见 `logs/determinism_check.log`）：
  - `lean_bridge/UEOTBridge/GeneratedSpec.lean`：`577f49e95ef6a747b5ac689630c7c060cd98101445a91ac043bb1d9c25e00fd5`
  - `z3_bridge/ueot_generated_axioms.smt2`：`dda798ea6bebb92f017f1feb0e4cb285b77838109e92b85cb0211bf431b5e402`
  - `z3_bridge/verify_z3_bridge.py`：`e13672b34a788d1e1fe1a4a1092e93e82b698f0c6e32d6e887c08e6ee87fa3ed`
- **Lean 4 侧冷编译与公理审计**（`logs/lean4_bridge_build.log`、`logs/lean4_bridge_axiom_audit.log`）：
  - `lake clean && lake build` 完整冷编译 **30/30 jobs 通过，0 warnings，0 `sorry`**；
  - 共机器证明 **23 条定理**（20 条生成版 ↔ `UEOT-LEAN4-FORMALIZATION-R3` 语义等价/安全定理 + 3 条 `Decidable` 判定器可靠性定理）；
  - 全部 23 条定理 `#print axioms` 仅依赖 Lean 4 标准内核公理（空集、`propext`、`Classical.choice`、`Quot.sound`），零 `sorryAx`、零自定义公理。

### M3：Z3 双向语义等价、消融与双端有限模型交叉验证
1. **Z3 5.5.0 生成版 ↔ 手写版（CAE R3）双向语义等价**（`z3_bridge/z3_bridge_results.json`、`logs/z3_bridge_run.log`）：
   - 对 `AX-01..AX-12` 与 `EXT-01..EXT-07` 全部 **19/19 条公理**，在共享 `z3.Context` 中逐条验证 `(Generated ∧ ¬Handwritten)` 与 `(¬Generated ∧ Handwritten)` 均为 **`unsat`**；
   - 19 条公理联合合取双向检验亦为 **`unsat` / `unsat`**；
   - 生成的 `z3_bridge/ueot_generated_axioms.smt2`（21 条命名断言）经 `z3.parse_smt2_file` 解析并求解为 **`sat`**；
   - 桥接扩展项：`AX-02-OCCUPIES` 双向违例为 **`unsat`**；`AX-09-STATUS3`（`AS3_DELETED ∧ asn_hist_queryable3`）为 **`unsat`**，且非退化见证（`¬asn_deleted ∧ AS3_DELETED ∧ ¬asn_hist_queryable3`）为 **`sat`**。
2. **生成版全量违例与 7/7 消融复跑**：
   - 全部 21 条生成公理联合一致性：**`sat`**；
   - `V-01..V-09`：**9/9 `unsat`**；
   - `EXT-01..EXT-07` 逐条留一消融：**7/7 `sat`**（移除 `EXT-07` 后 `V-07 = sat` 且 `V-09 = sat`）。
3. **Lean 4.37.0 ↔ Z3 5.5.0 有限模型级交叉验证**（`cross_check/model_crosscheck_results.json`、`cross_check/model_crosscheck.log`）：
   - 构造 **13 个具体有限模型**（1 个全满足正例 `M01_POS_ALL_VALID` + 12 个单公理违例负例 `M02..M13`，逐一精准击穿 `EXT-01..EXT-07`、`AX-02-OCCUPIES`、`AX-09-STATUS3`、`PROM-GATES`（含空门控 `L4-L1` 与三值未知门控 `D-L5`）、`PROP-UNBLOCKED`（止损边阻断 `L4-M1`））；
   - 每个模型在 Lean 4 编译版 `ueot_crosscheck`（`Decidable` 判定器）与 Z3 5.5.0 上分别对 11 项性质求值，共 **143 项布尔真假判定**；
   - 结果：**143/143（100.00%）完全一致，0 失配**（耗时 4678.87 ms）。

---

## 2. 诚实信任基（TCB）边界划分

### 2.1 已机械化证明 / 核验的部分
1. **单源确定性编译**：Lean 4 规范、SMT-LIB2 约束与 Z3 校验器均由同一 `ueot_axiom_ir.json` 确定性生成（0 字节漂移）；
2. **Lean 4 侧内部语义等价**：生成版 `GeneratedSpec.lean` 与只读基线 `UEOT-LEAN4-FORMALIZATION-R3` 之间的 `↔` 逻辑等价由 Lean 4.37.0 内核机器证明（23 条定理，零 `sorry`）；
3. **Z3 侧内部语义等价**：生成版 Z3 公理与只读基线 `UEOT-DATA-BASE-2D3D-CAE-R3` 手写公理之间的双向等价由 Z3 5.5.0 求解器证明（19/19 + 联合合取全 `unsat`/`unsat`）；
4. **跨端有限模型一致性**：13 个正/负有限合成模型上的 143 项真假判定在 Lean 4 与 Z3 5.5.0 之间 100% 一致。

### 2.2 仍属未机械化信任基（Explicit TCB）的部分
1. **Python 代码发射器未形式化验证**：`generate_bridge.py` 及其 AST 编译逻辑（`compile_ast_lean`、`compile_ast_smt2`、`compile_ast_to_z3`）由人工编写，未在 Lean 4 中建立元理论语义保持证明（certified compiler）；
2. **无界域 Lean 4 ↔ 有界域 Z3 的结构性非双射仍存在**：
   - `EXT-01`：Lean 4 通过归纳和类型 `RepClass` 构造子互斥实现，Z3 通过三个可消融一阶谓词实现；
   - `EXT-03`：Lean 4 覆盖任意 `PropKey` 与 `Option Val`（含 `none` 缺失阻断），Z3 为全函数 `rep_param_flow : Entity → Int`；
   - `EXT-06`：Lean 4 覆盖无界一般有向图 `ImpactGraph V`，Z3 仅编码 4 节点菱形有限图实例；
   - `EXT-07`：Lean 4 覆盖任意长度 `List Rep`，Z3 依赖有限域 `Entity`（16 元素）展开求和 `count_finite`；
   - `AX-08`：Lean 4 为任意非空长度 `Kleene3` 三值门控，Z3 为 8 门控二值合取格；
   - `AX-09`：CAE R3 原始 Z3 为二构造子 `LifecycleStatus`；本桥接新增 `AX-09-STATUS3`（三构造子 `AssertionStatus3`）弥合该差异，但未修改 CAE R3 只读基线；
3. **有限差分测试 ≠ 全称语义双射**：143 项模型级交叉验证仅覆盖 13 个有限合成模型，不构成对所有无限/任意结构模型的全称语义双射证明；
4. **外部工具链 TCB**：Lean 4.37.0 内核、Z3 5.5.0 求解器及 Python 运行时仍属于标准外部信任基；
5. **待独立复核**：本交付尚未经过 Sunny 独立复核与源码审计，状态维持 `BRIDGE_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`。
