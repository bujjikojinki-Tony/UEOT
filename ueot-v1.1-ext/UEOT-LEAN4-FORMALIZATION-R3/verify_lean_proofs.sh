#!/usr/bin/env bash
set -euo pipefail

export PATH="$HOME/.elan/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

BUILD_LOG="$SCRIPT_DIR/lean4_build.log"
AUDIT_LOG="$SCRIPT_DIR/lean4_axiom_audit.log"

echo "=== [1/4] Toolchain Verification ==="
LEAN_VER="$(lean --version)"
LAKE_VER="$(lake --version)"
echo "lean: $LEAN_VER"
echo "lake: $LAKE_VER"

echo "=== [2/4] Kernel Purity Source Scan ==="
LEAN_FILES=(
  "UEOT.lean"
  "UEOT/Core.lean"
  "UEOT/GranMap.lean"
  "UEOT/Promotion.lean"
  "UEOT/Propagation.lean"
  "UEOT/Witness.lean"
  "UEOT/AxiomAudit.lean"
)

python3 -B - "${LEAN_FILES[@]}" <<'PY'
import re
import sys
from pathlib import Path

forbidden_patterns = [
    ("sorry", re.compile(r"\bsorry\b")),
    ("admit", re.compile(r"\badmit\b")),
    ("axiom_decl", re.compile(r"(?m)^\s*(?:private\s+|protected\s+)?axiom\b")),
    ("unsafe", re.compile(r"\bunsafe\b")),
    ("native_decide", re.compile(r"\bnative_decide\b")),
    ("implemented_by", re.compile(r"\bimplemented_by\b")),
]

violations = []
for f in sys.argv[1:]:
    text = Path(f).read_text(encoding="utf-8")
    for name, pat in forbidden_patterns:
        for m in pat.finditer(text):
            line_no = text.count("\n", 0, m.start()) + 1
            violations.append(f"{f}:{line_no}: forbidden token '{name}'")

if violations:
    print("PURITY SCAN FAILED:")
    for v in violations:
        print("  -", v)
    sys.exit(1)

print(f"PURITY SCAN PASSED: 0 forbidden tokens across {len(sys.argv)-1} Lean source files.")
PY

echo "=== [3/4] Clean Offline Lake Build ==="
{
  echo "# UEOT-LEAN4-FORMALIZATION-R3 Build Log"
  echo "# lean: $LEAN_VER"
  echo "# lake: $LAKE_VER"
  lake clean
  lake build
} > "$BUILD_LOG" 2>&1
BUILD_RC=$?
echo "lake build exit code: $BUILD_RC (log: $BUILD_LOG)"
if [ "$BUILD_RC" -ne 0 ]; then
  cat "$BUILD_LOG"
  exit "$BUILD_RC"
fi

if grep -E "warning:" "$BUILD_LOG" >/dev/null 2>&1; then
  echo "BUILD WARNING CHECK FAILED: warnings detected in $BUILD_LOG"
  grep -nE "warning:" "$BUILD_LOG"
  exit 1
fi
echo "BUILD WARNING CHECK PASSED: 0 warnings."

echo "=== [4/4] Axiom Audit Verification ==="
lake env lean UEOT/AxiomAudit.lean > "$AUDIT_LOG" 2>&1
AUDIT_RC=$?
echo "AxiomAudit exit code: $AUDIT_RC (log: $AUDIT_LOG)"
if [ "$AUDIT_RC" -ne 0 ]; then
  cat "$AUDIT_LOG"
  exit "$AUDIT_RC"
fi

python3 -B - "$AUDIT_LOG" <<'PY'
import re
import sys
from pathlib import Path

allowed_axioms = {"propext", "Classical.choice", "Quot.sound"}
lines = [ln.strip() for ln in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if ln.strip()]

if not lines:
    print("AXIOM AUDIT FAILED: empty audit output")
    sys.exit(1)

checked = 0
for ln in lines:
    m_none = re.fullmatch(r"'([^']+)' does not depend on any axioms", ln)
    if m_none:
        checked += 1
        continue
    m_some = re.fullmatch(r"'([^']+)' depends on axioms: \[([^\]]*)\]", ln)
    if m_some:
        thm = m_some.group(1)
        axs = [a.strip() for a in m_some.group(2).split(",") if a.strip()]
        bad = [a for a in axs if a not in allowed_axioms]
        if bad:
            print(f"AXIOM AUDIT FAILED: {thm} depends on disallowed axioms: {bad}")
            sys.exit(1)
        checked += 1
        continue
    print(f"AXIOM AUDIT FAILED: unexpected output line: {ln}")
    sys.exit(1)

if checked < 32:
    print(f"AXIOM AUDIT FAILED: expected >= 32 audited theorems, got {checked}")
    sys.exit(1)

print(f"AXIOM AUDIT PASSED: {checked} theorems verified; only standard Lean 4 kernel axioms used.")
PY

echo "=== ALL LEAN 4 R3 FORMALIZATION CHECKS PASSED (EXIT 0) ==="
