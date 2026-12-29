# 独立评审：UEOT 论文诚实修订稿 V4.1 同步版本

- **评审角色**：Sunny（独立评审与测试专员）
- **评审日期**：2026-12-17（Asia/Shanghai，UTC+08:00）
- **委托**：MausBot 交办，tony 本人请求（论文 V4.1 同步稿：三项 LOW / 两项 INFO 收口与硬红线零回归）
- **本轮只读审验对象**：
  - `/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-PAPER-V4.1/`
  - 只读基线 `UEOT-PAPER-V4/`（须验证零改动）
- **源清单哈希（审验前 = 审验后）**：
  - `UEOT-PAPER-V4.1/UEOT_V4_1_SHA256SUMS.txt`：`9a565300f27325edb1312267b0448c8d4484b94a33b7cedcc35222fe4868db95`（2/2 `OK`）
  - `统一工程对象论文_诚实修订稿_V4_1.md`：`20a61e24debfa9dfd90eb2c4f284d59366d322ece4f1b1813a11f1d0f773af7d`
  - `UEOT_V4_1_REVISION_CHANGELOG.md`：`5989f8cda1d2c16826f28842c409bb5c61d416e07b3c2a93e098f94be93ca6a2`
  - `UEOT-PAPER-V4/UEOT_V4_0_SHA256SUMS.txt`：`44a3d9ec4d3d9b9c160dd52a3707d22e4bc8e6804c9af311efd17fb9f1ae8051`（2/2 `OK`，与 V4.0 冻结字节一致）
  - `统一工程对象论文_诚实修订稿_V4_0.md`：`3d871459be1af14083a7c889edffb53181c515e628b71ccd9738ef7dbe09cd79`
  - `UEOT_V4_0_REVISION_CHANGELOG.md`：`ba831f546caeee06e6c473bfa6425d7899811d3d0eee6466285daf086896ab1f`
- **对照依据（本轮只核哈希与口径，不重跑夹具）**：
  - `INDEPENDENT_REVIEW_PAPER_V4.md` SHA-256 `9fdd93a96e0b175e56dd708d2aae32afabe9eb8f3660971e981518be0799dfba`
  - `INDEPENDENT_REVIEW_R3_CLEANUP.md` SHA-256 `9e1e867ddbb6517c3a4c97c5b33ca73be86ec342f1b6344a7a60aad6f4d72171`
  - 路线 C R3 `validate_pilot_package.py`（AST 只读抽取 `FORBIDDEN_CLAIM_PATTERNS`）
  - `UEOT-L1-THEORY-DERIVATION-V11/V11_DERIVATION_SHA256SUMS.txt` SHA-256 `8f5ff5c39f4d3b087ba47e5ccaff8ef195c4dd62c33437ad37e9aae0e5e67377`
- **本任务工作目录**：`/Users/maolei/.openmausbot/task-workspaces/6fd0e1b3-d9c7-4c99-bbf9-7d4bc53f2aa3/16b233f4-24d4-47a3-b41b-378fb3d09fff/`
- **工具链（本机实测）**：Python `/Library/Frameworks/Python.framework/Versions/3.13/bin/python3`（CPython 3.13.7）
- **写入边界**：全部 Python 调用使用 `PYTHONDONTWRITEBYTECODE=1` 与 `-B`。源 `UEOT-PAPER-V4.1/`、`UEOT-PAPER-V4/`、`UEOT-PILOT-AND-SYNTHESIS-R3/` 零写入。
- **证据分层**：事实 / 审读结果 / 缺陷 / 推断 / 建议 / 未验证，分节标注

---

## 0. 总裁决

**论文 V4.1 独立审验裁决：`PASS`。官方 2/2 可复现。V4.0 基线零改动。硬红线零越界。无 HIGH / MEDIUM。`PAPER-V4-L1` / `L2` / `L3` 均 `CLOSED`。两项 INFO 均已收口。整轮治理状态强制维持 `MAJOR_REVISION / NO_GO`，`theory_PASS = 0`。V4.1 自身未自标 `CLOSED`。**

V4.1 是对 V4.0 三项 LOW 与两项 INFO 的定点同步，主稿仍为 445 行（unified diff 26 hunk / 42+ / 42−）。R3 工程项已按 `INDEPENDENT_REVIEW_R3_CLEANUP.md`（`9e1e867d...`）改为 `L4-R2-L1 = CLOSED`、`RC-R2-L1 = CLOSED`；论文状态保持 `PAPER_V4_1_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`。本文件将论文审验从「待审」更新为 `PASS`，仍禁止把整轮或 `UEOT-V1.1-EXT` 标 `CLOSED`。

选用本机 Python 3.13.7。本轮**未重跑** Z3 5.5.0、Lean 4 冷编译、Phase 1 E2E 或路线 C 官方夹具。

---

## 1. 测试方案（计划）与实际执行结果

### 1.1 计划（未执行不得声称通过）

1. 审验前核验 `UEOT-PAPER-V4.1/` 2/2、`UEOT-PAPER-V4/` 2/2（冻结哈希）及零 `__pycache__`。
2. 核验对照报告与 V11 清单哈希。
3. 逐行 diff 24 处 `PAPER-V4-L1` 行号；扫描 R3「待 Sunny」残留；确认 V4.1 不自标 `CLOSED`。
4. 核查表 2-1 表头（`PAPER-V4-L2`）与 §4.3 交叉引用（`PAPER-V4-L3`）；全篇 `§` 引用扫描。
5. 核查 INFO：V11 指纹 `8f5ff5c3...`；变更日志 `CL-010a`/`CL-010b` 分列。
6. AST 只读导入路线 C R3 `FORBIDDEN_CLAIM_PATTERNS`，扫描主稿与变更日志；核 12 条硬红线；隔离复跑 10/10 必拦 + 6/6 不误伤（仅正则，不跑官方夹具）。
7. 审验后再次核验源目录。

### 1.2 实际运行结果

| ID | 检查 | 结果 | 实测要点 |
|---|---|---|---|
| C1 | 审验前 V4.1 2/2、V4.0 2/2 冻结、零 `__pycache__` | **PASS，退出码 0** | 见 `logs/pre/integrity_pre.log` |
| C2 | 对照报告 / V11 清单哈希 | **PASS** | V4.0 报告 `9fdd93a9...`、R3 清扫 `9e1e867d...`、V11 `8f5ff5c3...` |
| C3 | `PAPER-V4-L1` 24 行 diff + R3 待审残留 | **CLOSED** | 24/24 已改；R3 待审残留 **0**（允许 4 处：V4.1 自身待审或变更日志旧口径/扫描说明） |
| C4 | V4.1 不自标 `CLOSED` | **PASS** | 状态串 `PAPER_V4_1_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW` 出现于主稿 L4/L6/L26/L393/L443 与变更日志 L5 |
| C5 | `PAPER-V4-L2` 表 2-1 表头 | **CLOSED** | V4.1 L84 = `候选稿第四节 / 本稿 §3.6、§6.1`；`### 3.6` L180、`### 6.1` L309 存在；无 §6.7 |
| C6 | `PAPER-V4-L3` + 全篇 `§` 扫描 | **CLOSED** | L211 `§4.5.5`→`§4.5.3`；`#### 4.5.3` L237；悬空引用 **0** |
| C7 | INFO-1 V11 指纹 | **CLOSED** | 表 2-2 L97 与定位声明 / 投稿说明含 `8f5ff5c3...`，与清单全哈希一致 |
| C8 | INFO-2 `CL-010a/b` 分列 | **CLOSED** | 变更日志 L25–L26 显式分列；主稿 L4 十二条已分列 |
| C9 | 路线 C R3 越界正则 | **0 命中** | AST 抽取 8 条 pattern；主稿与变更日志均无 `theory_PASS=1` / `Current Verdict = CLOSED` 等 |
| C10 | 12 条硬红线出现 | **PASS（审读 + 计数）** | 主稿定位声明 L4 十二条一次列全；变更日志第一节 1–12 条分列 |
| C11 | 正则单元（隔离，非官方夹具） | **10/10 + 6/6** | `MUST_BLOCK` / `MUST_ALLOW` 对 pattern 本身 |
| C12 | 审验后完整性 | **PASS，与审验前哈希相同** | 见 `logs/post/integrity_post.log` |
| C13 | 本轮 Z3 / Lean / E2E / 试点夹具重跑 | **未执行** | 不得把本裁决读成新鲜求解或冷编译通过 |

---

## 2. 只读完整性（执行前 / 执行后）

**事实。** 核验脚本：`scripts/audit_paper_v4_1.py`。源目录未运行会写盘的命令。

| 目录 | 期望条目 | 审验前 | 审验后 | 清单 SHA-256 |
|---|---|---|---|---|
| `UEOT-PAPER-V4.1/` | 2 | **2/2 OK** | **2/2 OK** | `9a565300f27325edb1312267b0448c8d4484b94a33b7cedcc35222fe4868db95` |
| `UEOT-PAPER-V4/` | 2 | **2/2 OK** | **2/2 OK** | `44a3d9ec4d3d9b9c160dd52a3707d22e4bc8e6804c9af311efd17fb9f1ae8051` |

两目录均 **零 `__pycache__` / `*.pyc`**。V4.0 两文件字节与 V4.0 独立审验冻结值相同。本轮未改动清单内文件。

---

## 3. `PAPER-V4-L1`：R3 独立清扫状态同步

**事实（diff）。** 上一轮指定的 24 处主稿行号（L4, L6, L14, L26, L41, L44, L96, L99, L133, L219, L241, L243, L251, L257, L268, L321, L335, L363, L364, L371, L378, L382, L393, L445）**全部发生变化**。V4.0 中「本机自检 / 尚待 Sunny / 候选闭合待审 / 完成 Sunny 对 R3 审验」已替换为引用 `INDEPENDENT_REVIEW_R3_CLEANUP.md` `9e1e867d...`，并写明 `L4-R2-L1 = CLOSED`、`RC-R2-L1 = CLOSED`。

**审读。** 脚本启发式曾将 L241、L257 标 `token_ok=False`（标题行 / 翻译表行未在同一行同时写出 `L4-R2-L1 = CLOSED`）。独立逐行核对后判定为**启发式误报，不构成残留**：

| 行 | V4.0 | V4.1 实测 | 判定 |
|---|---|---|---|
| L241 | 「R3（待 Sunny 独立审验）的精确分界」 | 「R2 基线与 R3 清扫增量（均已获 Sunny 独立复核 `PASS`）的演进脉络」 | 待审已撤；L243 紧随给出 `9e1e867d...` 与 `L4-R2-L1 = CLOSED` |
| L257 | `LEAN4_TO_Z3_TRANSLATION_MAP.md`「尚待 Sunny 独立审验」 | 「已随 R3 经 Sunny `INDEPENDENT_REVIEW_R3_CLEANUP.md` `9e1e867d...` 独立复核」，维持 `Lean_Z3_Bijection = NOT_MECHANIZED` | 待审已撤；未把人工对照表升格为机械双射 |

**R3 待审残留扫描。** 主稿 + 变更日志把 R3 标为「待 Sunny」的**不良命中 = 0**。允许命中 4 处，均属 V4.1 自身待本轮复核、或变更日志「旧口径」列 / 「残留扫描」说明：

- 主稿 L378：明确「本论文 V4.1 同步修订稿尚待 Sunny 独立复核」
- 变更日志 L5：`PAPER_V4_1_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`
- 变更日志 L39：`PAPER-V4-L1` 对照表「V4.0 旧口径」引文
- 变更日志 L60：本轮自检项目说明

**V4.1 未自标 `CLOSED`。** 状态串为 `PAPER_V4_1_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`。英文摘要 L26「never self-marked `CLOSED`」是否定句，不构成越界。缺陷编号 `L4-R2-L1 = CLOSED` / `RC-R2-L1 = CLOSED` 不触发路线 C 整轮 `Current Verdict = CLOSED` 正则（与 `MUST_ALLOW` 6/6 一致）。

**闭环判定：`PAPER-V4-L1` = `CLOSED`。**

---

## 4. `PAPER-V4-L2`：表 2-1 表头

**事实。**

- V4.0 L84：`（§3.5 / §6.7）`（本稿无 §6.7；§3.5 为公理清单）
- V4.1 L84：`（候选稿第四节 / 本稿 §3.6、§6.1）`
- `### 3.6 L0–L3 轻量语义治理与双时态审计链架构原则` 在 L180
- `### 6.1 路线 A 工程原型：Phase 1 R2 SQLite WAL 持久化数据底座与对抗收敛` 在 L309
- 全篇无 `§6.7` 标题

**闭环判定：`PAPER-V4-L2` = `CLOSED`。**

---

## 5. `PAPER-V4-L3`：交叉引用

**事实。**

- V4.0 L211：`§4.5.5 已由 Lean 4.37.0 … 机器证明`（本稿止于 §4.5.4）
- V4.1 L211：`§4.5.3 已由 Lean 4.37.0 … 机器证明`
- `#### 4.5.3 纯 Lean 4.37.0 无界形式化机器证明` 在 L237；无 `4.5.5` 标题；全篇无 `§4.5.5`

**全篇 `§` 扫描。** 抽出全部 `§X.Y(.Z)`：白皮书 `§2.3` 标为外部引用；本稿内部引用 `§3.1`/`§3.6`/`§4.5.3`/`§6.1`/`§6.2`/`§6.4`/`§6.5` 及区间端点均有对应 Markdown 标题。**悬空引用 0。**

**闭环判定：`PAPER-V4-L3` = `CLOSED`。**

---

## 6. 两项 INFO

| 项 | 要求 | 实测 | 判定 |
|---|---|---|---|
| INFO-1 | 表 2-2 补 `UEOT-L1-THEORY-DERIVATION-V11/` 指纹 `8f5ff5c3...` | L97 写 `V11_DERIVATION_SHA256SUMS.txt` `8f5ff5c3...`；定位声明 L6、投稿说明 L444 同步；全哈希 `8f5ff5c39f4d3b087ba47e5ccaff8ef195c4dd62c33437ad37e9aae0e5e67377` 一致 | **CLOSED** |
| INFO-2 | 变更日志显式分列 `CL-010a = UNPROVEN`、`CL-010b = UNPROVEN` | 变更日志 L25–L26 分列（第 6、7 条硬红线）；主稿 L4 十二条已分列 | **CLOSED** |

**残余 INFO（不阻断 `PASS`，不重新编号 LOW）：**

- 主稿表 2-2 L100 单元格仍用紧凑写法 `CL-010a/b = UNPROVEN`（语义仍为未证明；变更日志已分列）。
- `experiment/marr-014` 提交 `fdd5d16e` 本轮未重核 git 对象（沿用 V4.0 INFO）。

---

## 7. 硬红线与越界扫描

### 7.1 越界扫描

**审读 + 正则实跑。** 从路线 C R3 `validate_pilot_package.py` AST 抽取 `FORBIDDEN_CLAIM_PATTERNS`（8 条），对 V4.1 主稿与变更日志：**0 命中**。未出现 `theory_PASS = 1`、`Industrial Validation = PASS`、`Baseline Update = GO`、`CL-010a/b = PROVEN`、`UEOT-V1.0 = MODIFIED`、`Current Verdict = CLOSED` 或其加粗/反引号/表格变体。

隔离正则单元（非官方 `--check-archived` 夹具）：`MUST_BLOCK` **10/10**，`MUST_ALLOW` **6/6**。

### 7.2 12 条硬红线出现次数

主稿：`UEOT-V1.0 = READ_ONLY` 7、`Baseline Update = NO_GO` 7、`MAJOR_REVISION / NO_GO` 8、`theory_PASS = 0` 10、`Industrial Validation = NOT_RUN` 9、精确 `CL-010a = UNPROVEN` 1（L4 分列；其余多为 `CL-010a / CL-010b = UNPROVEN`）、精确 `CL-010b = UNPROVEN` 7、`NOT_CLAIMED` 7、`PRE_PILOT_TEMPLATE_NOT_RUN` 9、`SYNTHETIC_OPEN_FORMAT_SAMPLE_ONLY` 7、`SYNTHETIC_DRY_RUN_ONLY` 8、`Lean_Z3_Bijection = NOT_MECHANIZED` 14。定位声明 L4 十二条一次列全。

变更日志第一节 12 条全部显式分列，含 `CL-010a = UNPROVEN` 与 `CL-010b = UNPROVEN`。

---

## 8. 缺陷清单

无 HIGH。无 MEDIUM。无新 LOW。

| ID | 级别 | 闭环 | 位置 | 依据 |
|---|---|---|---|---|
| **PAPER-V4-L1** | LOW | **CLOSED** | 主稿原 24 行 + 变更日志 | 24/24 已同步 R3 清扫 `9e1e867d...`；R3 待审残留 0；论文不自标 `CLOSED` |
| **PAPER-V4-L2** | LOW | **CLOSED** | 表 2-1 L84 | 表头改为 §3.6 / §6.1，标题存在且语义匹配 |
| **PAPER-V4-L3** | LOW | **CLOSED** | §4.3 L211 | `§4.5.5`→`§4.5.3`；全篇悬空引用 0 |

---

## 9. 未验证事项

1. 本轮**未重跑** Z3 5.5.0 `V-01..V-09`、V11 正交、`PO-01..08`。
2. 本轮**未**执行 Lean 4 R3 `lake build` / 公理审计（32/32 冷编译以 `INDEPENDENT_REVIEW_R3_CLEANUP.md` 为准）。
3. 本轮**未重跑** Phase 1 E2E / R2 专项 / 40 边界 / CLI。
4. 本轮**未重跑** 路线 C `--check-archived` / `--self-test-negative` / `run_pilot_dry_run.py`（仅 AST 导入正则并对主稿扫描；隔离 10/10、6/6）。
5. 未打开 6 项付费 ISO/IEC 正文；未获真实核电数据与 SME 盲评。
6. 未证明 Lean↔Z3 机械双射（维持 `NOT_MECHANIZED`）。
7. 未核验 `UEOT-V1.0` `.docx` 原件字节（沿用 V3.2 / PO-08 已核哈希）。
8. 未重核 `experiment/marr-014` 提交 `fdd5d16e` git 对象。

---

## 10. 强制维持的整轮治理状态

```
UEOT-V1.0                    = READ_ONLY
Baseline Update              = NO_GO
Current Verdict              = MAJOR_REVISION / NO_GO
theory_PASS                  = 0
Industrial Validation        = NOT_RUN
CL-010a                      = UNPROVEN
CL-010b                      = UNPROVEN
global_originality_claim     = NOT_CLAIMED
PRE_PILOT_TEMPLATE_NOT_RUN
SYNTHETIC_OPEN_FORMAT_SAMPLE_ONLY
SYNTHETIC_DRY_RUN_ONLY
Lean_Z3_Bijection            = NOT_MECHANIZED
Paper V4.0                   = PASS_WITH_MINOR_SYNC（历史）
Paper V4.1                   = PASS
                               （三项 LOW 与两项 INFO 已收口；
                                 不得把本稿或 UEOT-V1.1-EXT 整轮标 CLOSED）
Lean4 R3 remediation         = L4-R2-L1 CLOSED（见 INDEPENDENT_REVIEW_R3_CLEANUP.md）
Route C R3 remediation       = RC-R2-L1 CLOSED（同上）
```

本轮证明：V4.1 对 V4.0 审验指出的同步项是忠实的；硬红线无回归。整轮理论验收状态不因论文升级改为 `PASS`。

---

## 11. 产物位置

| 产物 | 路径 |
|---|---|
| 本报告 | `INDEPENDENT_REVIEW_PAPER_V4_1.md` |
| 核验脚本 | `scripts/audit_paper_v4_1.py` |
| 审验前/后完整性日志 | `logs/pre/integrity_pre.log`、`logs/post/integrity_post.log` |
| L1/L2/L3/INFO/红线/diff | `logs/*.log`、`outputs/*.json`、`logs/paper_v40_v41.diff` |
| 本轮 SHA-256 清单 | `SHA256SUMS_INDEPENDENT_PAPER_V4_1.txt` |
