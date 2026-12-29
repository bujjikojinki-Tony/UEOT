# 路线 C R3 定点整改说明（REMEDIATION_ROUTE_C_R3_NOTES）

- **整改轮次**：路线 C R3（闭合 Sunny 路线 C R2 独立复核遗留的 LOW 级残余项 `RC-R2-L1`）
- **新建交付目录**：`/Users/maolei/.openmausbot/task-workspaces/73bc71da-4bc4-49af-8125-b70c11f4b50d/e244b828-115a-4edd-b576-2fdadaf8090d/UEOT-PILOT-AND-SYNTHESIS-R3/`
- **只读基线目录**：`UEOT-PILOT-AND-SYNTHESIS-R2/`（13/13 `OK`，`SHA256SUMS.txt` SHA-256 `4b0f78edf1fb645bcd10c3d23fb2b11ef5657b3e14a9c1bc6ccaa08ac277a8cc`）及全部其余 8 个历史只读目录
- **日期**：2026-12-17（UTC+08:00）
- **裁决状态**：`ROUTE_C_R3_SUBMITTED_PENDING_SUNNY_INDEPENDENT_REVIEW`（**严禁自标 `CLOSED`**，待 Sunny R3 独立审验裁决）

> **强制维持的硬红线（零放宽）**
> - `UEOT-V1.0 = READ_ONLY` | `Baseline Update = NO_GO` | `MAJOR_REVISION / NO_GO`
> - `theory_PASS = 0` | `Industrial Validation = NOT_RUN`
> - `CL-010a = UNPROVEN` | `CL-010b = UNPROVEN` | `global_originality_claim = NOT_CLAIMED`
> - `PRE_PILOT_TEMPLATE_NOT_RUN` | `SYNTHETIC_DRY_RUN_ONLY`

---

## 一、`RC-R2-L1` 定点整改与验证对照

| 缺陷编号 | 级别 | R2 残留问题 | R3 定点整改措施 | 落盘位置 | 实跑验证证据 |
|---|---|---|---|---|---|
| **`RC-R2-L1`** | LOW | R2 校验器正则未覆盖将 `Current Verdict` / `Verdict` / `Current Status` 赋值为 `CLOSED`（含 `=` / `:` 及 Markdown 加粗/反引号写法）且同文件并存 `MAJOR_REVISION / NO_GO` 的越界宣称变体 | 1. 加固 `validate_pilot_package.py` 中 `FORBIDDEN_CLAIM_PATTERNS` 的 `self_closed_verdict` 与 `self_closed_table_row` 正则，拦截 `Current Verdict` / `Final Verdict` / `Verdict` / `Current Status` / `Status` / `ROUTE_C_R*` / `Route C R*` / `路线 C R*` 等键被赋值为 `CLOSED`（含 `=` / `:` / `：`、Markdown 加粗与反引号及表格行写法），即使同文件并存 `MAJOR_REVISION / NO_GO` 仍立即 `FAIL` 返回非 0 退出码；<br>2. 保持对历史单项缺陷编号（如 `RC-M1` / `RC-M2` / `P1-H1` / `L4-M1` 标注已闭环）不误伤；<br>3. 扩充 `run_negative_self_tests()` 与 `test_validator_negative.py`，新增 `NEG-06_coexisting_current_verdict_closed` 端到端负向探针（与原有 5 项合计 6/6 blocked）及 10 项必拦变体 + 6 项不误伤缺陷编号正则边界核验；<br>4. 升级 `UPSTREAM_EXPECTED` 纳入 `UEOT-PILOT-AND-SYNTHESIS-R2/`，实现全部 9 个历史只读目录零改动自动化核验 | `validate_pilot_package.py`、`test_validator_negative.py`、`UEOT_V1_1_EXT_CANDIDATE_DOSSIER.md` | 1. 同次预演 `run_pilot_dry_run.py` 生成 `seq=33`、`head_hash=24da99b82a37f8b722efab444fc122b13b830e61ea8a824907ee08b108ecea2e`，`12/12 PASSED`、`historical_ledger=1`；<br>2. `validate_pilot_package.py --check-archived` 退出码 `0`（5/5 项检查 `PASS`，含 `docs=4`）；<br>3. `validate_pilot_package.py --self-test-negative` 退出码 `0`（6/6 blocked，`NEG-01`..`NEG-06` 均返回退出码 `1`）；<br>4. `test_validator_negative.py` 退出码 `0`（6/6 blocked，`must_block=10/10`，`must_allow_defect_ids=6/6`），落盘 `negative_self_test_report.json` |

---

## 二、全部 9 个历史只读目录零改动核验

本轮全部 Python 调用均强制 `PYTHONDONTWRITEBYTECODE=1` 与 `-B`，由 `validate_pilot_package.py` `[5] upstream_9_dirs_zero_diff` 逐文件实算核验：

1. `UEOT-DATA-BASE-2D3D-CAE/`：9/9 `OK`（`1da30d54b22c3c064fe994e1c01d42b66dce94d8147e0baa9a06ffd817b69b13`）
2. `UEOT-DATA-BASE-2D3D-CAE-R2/`：13/13 `OK`（`605e41e13072fe41890fe5f916bf3a3b5b8b1c4be9c67649eb18ccc150c7e027`）
3. `UEOT-DATA-BASE-2D3D-CAE-R3/`：16/16 `OK`（`23c094271bdc85e16eb8b8e17be56cac0671fdd3489b55e2e2a325c6b8068a6a`）
4. `UEOT-DATA-BASE-PHASE1/`：20/20 `OK`（`0b4045fb958a6ff9e346db490b7f9a0beb71231e04ca271576ad20f1e319a1fa`）
5. `UEOT-DATA-BASE-PHASE1-R2/`：24/24 `OK`（`51e451523e6a0de23b2a2269d3006dca3ff7b638c9674992aa9b75754d4931ae`）
6. `UEOT-LEAN4-FORMALIZATION/`：14/14 `OK`（`d7e2e09d9aa9a6c8ba39b360636e1d1fc1ad3eb26e5180722b57ae1e1dbb973e`）
7. `UEOT-LEAN4-FORMALIZATION-R2/`：15/15 `OK`（`b57a42ed885dc9fdbd973b0f6d4ec7aabd9ef08ad09078ee87931a5588f35859`）
8. `UEOT-PILOT-AND-SYNTHESIS/`：10/10 `OK`（`57a4ed51c18b7b2542acfb83a2b66336858e1c723458c4830695a578dc811e65`）
9. `UEOT-PILOT-AND-SYNTHESIS-R2/`：13/13 `OK`（`4b0f78edf1fb645bcd10c3d23fb2b11ef5657b3e14a9c1bc6ccaa08ac277a8cc`）

全部 9 个历史只读目录与本 R3 目录均零 `__pycache__` / `*.pyc`。

---

## 三、未验证与待外部裁决事项

1. **待 Sunny R3 独立审验裁决**：本 R3 目录自检通过不构成独立验收，路线 C 维持待审状态，不自标闭环。
2. **真实工业试点仍未执行**：`Industrial Validation = NOT_RUN`、`CL-010a/b = UNPROVEN`、`global_originality_claim = NOT_CLAIMED`、`PRE_PILOT_TEMPLATE_NOT_RUN`、`SYNTHETIC_DRY_RUN_ONLY`。
3. **上游既有未验证边界维持不变**：`UEOT-V1.0 = READ_ONLY`、`Baseline Update = NO_GO`、`MAJOR_REVISION / NO_GO`、`theory_PASS = 0`、6 项付费 ISO/IEC 正文 `UNKNOWN`、高并发/WAL 崩溃恢复压测 `NOT_RUN`、Lean↔Z3 编码翻译双射未证。
