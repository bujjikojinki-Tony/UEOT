import UEOT.Core

/-!
# UEOT Promotion Gating (`EXT-04`, `EXT-05`, `D-L4`, `D-L5`, `L4-L1`), Strong Kleene `Kleene3`, Bitemporal No-Lookahead (`AX-06`), and Historical Ledger Immutability (`AX-09` / `V-05`, `L4-M2`, `L4-R2-L1`)

R2 fixes retained:
- `L4-L1`: Enforced `req.gates ≠ []` in both `CanPromoteCalculated` and
  `evaluatePromotion`, proving `thm_l4l1_empty_gates_rejected`.
- `L4-M2`: Formalized unbounded `HistoricalLedger` with `supersede` and `recalc`
  transitions (`LegalLedgerTransition`) and machine-proved
  `thm_ax09_supersede_preserves_history` and `thm_v05_no_historical_deletion`,
  cleanly separated from `thm_bitemporal_no_lookahead` (`AX-06`).

R3 upgrade (`L4-R2-L1`):
- `AssertionStatus` now has three constructors (`active | superseded | deleted`).
- `HistoricalLedger` enforces both `e.deleted = false` and
  `e.assertion.status ≠ AssertionStatus.deleted`.
- Proves `thm_l4r2l1_deleted_not_queryable`: any entry in `AssertionStatus.deleted`
  is NOT `historicallyQueryable` (even when `deleted = false`), and an explicit
  non-queryable entry with `deleted = false` exists, ruling out vacuity /
  two-constructor tautology.
- Re-proves `thm_ax09_supersede_preserves_history` and
  `thm_v05_no_historical_deletion` over arbitrary finite `LegalLedgerTransition`
  sequences, proving existing historical assertions NEVER enter
  `AssertionStatus.deleted` and always remain `historicallyQueryable`.
-/

namespace UEOT

namespace Kleene3

/-- Strong Kleene conjunction: `F` dominates, `T ∧ T = T`, otherwise `U`. -/
def andK (a b : Kleene3) : Kleene3 :=
  match a, b with
  | .F, _  => .F
  | _,  .F => .F
  | .T, .T => .T
  | _,  _  => .U

theorem thm_kleene_and_comm (a b : Kleene3) : andK a b = andK b a := by
  cases a <;> cases b <;> rfl

theorem thm_kleene_and_assoc (a b c : Kleene3) :
    andK (andK a b) c = andK a (andK b c) := by
  cases a <;> cases b <;> cases c <;> rfl

theorem thm_kleene_and_false_dom_left (a : Kleene3) : andK .F a = .F := by
  cases a <;> rfl

theorem thm_kleene_and_false_dom_right (a : Kleene3) : andK a .F = .F := by
  cases a <;> rfl

theorem thm_kleene_and_eq_T_iff (a b : Kleene3) :
    andK a b = .T ↔ a = .T ∧ b = .T := by
  cases a <;> cases b <;> simp [andK]

/-- Arbitrary-length strong Kleene conjunction over a list of gates. -/
def andKList : List Kleene3 → Kleene3
  | []      => .T
  | g :: gs => andK g (andKList gs)

theorem thm_kleene_list_eq_T_iff (gs : List Kleene3) :
    andKList gs = .T ↔ ∀ g, g ∈ gs → g = .T := by
  induction gs with
  | nil =>
      simp [andKList]
  | cons g rest ih =>
      simp only [andKList, thm_kleene_and_eq_T_iff, ih, List.mem_cons]
      constructor
      · intro ⟨hg, hrest⟩ x hx
        rcases hx with rfl | hx
        · exact hg
        · exact hrest x hx
      · intro hall
        exact ⟨hall g (Or.inl rfl), fun x hx => hall x (Or.inr hx)⟩

theorem thm_kleene_list_unknown_not_T (gs : List Kleene3)
    (hU : ∃ g, g ∈ gs ∧ g = .U) : andKList gs ≠ .T := by
  intro hT
  have hall := (thm_kleene_list_eq_T_iff gs).mp hT
  rcases hU with ⟨g, hmem, hEq⟩
  have hGT := hall g hmem
  rw [hEq] at hGT
  cases hGT

end Kleene3

/-- Promotion outcome classification for a CAE analysis package. -/
inductive PromotionOutcome where
  | promotedCalculated
  | ncrDegraded
  | rejectedStaleInput
  | rejectedAuthority
  | rejectedGateBlocked
  deriving DecidableEq, Repr

/-- Unbounded promotion request carrying package, target configuration,
    active snapshot hash, signing authority, margin status, and a gate vector. -/
structure PromotionRequest (UEO Rep Cfg Actor Hash : Type) where
  pkg : CAEPackageCore UEO Rep Cfg Hash
  targetCfg : Cfg
  activeSnapHash : Hash
  signer : Actor
  signerType : ActorType
  marginOk : Bool
  gates : List Kleene3
  deriving Repr

/-- Exact necessary and sufficient condition for promoting a `CAEPackage` to a
    `Calculated` engineering assertion (`EXT-02`, `EXT-04`, `EXT-05`, `D-L4`,
    `D-L5`, `L4-L1`). Requires non-empty `req.gates ≠ []` in addition to
    `Kleene3.andKList req.gates = Kleene3.T`. -/
def CanPromoteCalculated
    {UEO Rep Cfg Actor Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (req : PromotionRequest UEO Rep Cfg Actor Hash) : Prop :=
  req.pkg.pkgUeo = anchorOf req.pkg.repCae ∧
  classOf req.pkg.repCae = RepClass.repCAE ∧
  req.signerType = ActorType.humanGoverned ∧
  req.pkg.targetCfg = req.targetCfg ∧
  req.pkg.inputSnapHash = req.activeSnapHash ∧
  req.marginOk = true ∧
  req.gates ≠ [] ∧
  Kleene3.andKList req.gates = Kleene3.T

/-- Deterministic operational promotion evaluator returning `PromotionOutcome`.
    Rejects empty gate lists (`L4-L1`) with `rejectedGateBlocked`. -/
def evaluatePromotion
    {UEO Rep Cfg Actor Hash : Type}
    [DecidableEq UEO] [DecidableEq Cfg] [DecidableEq Hash]
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (req : PromotionRequest UEO Rep Cfg Actor Hash) : PromotionOutcome :=
  if req.pkg.targetCfg ≠ req.targetCfg ∨ req.pkg.inputSnapHash ≠ req.activeSnapHash then
    .rejectedStaleInput
  else if req.signerType ≠ ActorType.humanGoverned then
    .rejectedAuthority
  else if req.pkg.pkgUeo ≠ anchorOf req.pkg.repCae ∨ classOf req.pkg.repCae ≠ RepClass.repCAE then
    .rejectedGateBlocked
  else if req.gates = [] ∨ Kleene3.andKList req.gates ≠ Kleene3.T then
    .rejectedGateBlocked
  else if req.marginOk = false then
    .ncrDegraded
  else
    .promotedCalculated

theorem evaluatePromotion_eq_promoted_iff
    {UEO Rep Cfg Actor Hash : Type}
    [DecidableEq UEO] [DecidableEq Cfg] [DecidableEq Hash]
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (req : PromotionRequest UEO Rep Cfg Actor Hash) :
    evaluatePromotion anchorOf classOf req = .promotedCalculated ↔
    CanPromoteCalculated anchorOf classOf req := by
  unfold evaluatePromotion CanPromoteCalculated
  by_cases h1 : req.pkg.targetCfg ≠ req.targetCfg ∨ req.pkg.inputSnapHash ≠ req.activeSnapHash
  · simp [h1]
    intro _ _ _ hCfg hSnap _ _ _
    rcases h1 with hne | hne
    · exact hne hCfg
    · exact hne hSnap
  · simp only [h1, ↓reduceIte]
    have hCfg : req.pkg.targetCfg = req.targetCfg :=
      Classical.byContradiction (fun hn => h1 (Or.inl hn))
    have hSnap : req.pkg.inputSnapHash = req.activeSnapHash :=
      Classical.byContradiction (fun hn => h1 (Or.inr hn))
    by_cases h2 : req.signerType ≠ ActorType.humanGoverned
    · simp [h2]
    · simp only [h2, ↓reduceIte]
      have hHum : req.signerType = ActorType.humanGoverned :=
        Classical.byContradiction h2
      by_cases h3 : req.pkg.pkgUeo ≠ anchorOf req.pkg.repCae ∨ classOf req.pkg.repCae ≠ RepClass.repCAE
      · simp [h3]
        intro hUeo hCls _ _ _ _ _ _
        rcases h3 with hne | hne
        · exact hne hUeo
        · exact hne hCls
      · simp only [h3, ↓reduceIte]
        have hUeo : req.pkg.pkgUeo = anchorOf req.pkg.repCae :=
          Classical.byContradiction (fun hn => h3 (Or.inl hn))
        have hCls : classOf req.pkg.repCae = RepClass.repCAE :=
          Classical.byContradiction (fun hn => h3 (Or.inr hn))
        by_cases h4 : req.gates = [] ∨ Kleene3.andKList req.gates ≠ Kleene3.T
        · simp [h4]
          intro _ _ _ _ _ _ hNe hT
          rcases h4 with hEq | hNeT
          · exact hNe hEq
          · exact hNeT hT
        · simp only [h4, ↓reduceIte]
          have hNe : req.gates ≠ [] := fun hEq => h4 (Or.inl hEq)
          have hGates : Kleene3.andKList req.gates = Kleene3.T :=
            Classical.byContradiction (fun hn => h4 (Or.inr hn))
          cases hM : req.marginOk with
          | false =>
              simp
          | true =>
              simp [hUeo, hCls, hHum, hCfg, hSnap, hNe, hGates]

/-- `L4-L1` (Unbounded): An empty gate list (`req.gates = []`) can NEVER satisfy
    `CanPromoteCalculated` and is ALWAYS rejected by `evaluatePromotion`, preventing
    vacuous promotion when no gates are evaluated. -/
theorem thm_l4l1_empty_gates_rejected
    {UEO Rep Cfg Actor Hash : Type}
    [DecidableEq UEO] [DecidableEq Cfg] [DecidableEq Hash]
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (req : PromotionRequest UEO Rep Cfg Actor Hash)
    (hEmpty : req.gates = []) :
    ¬ CanPromoteCalculated anchorOf classOf req ∧
    evaluatePromotion anchorOf classOf req ≠ .promotedCalculated := by
  have hNotCan : ¬ CanPromoteCalculated anchorOf classOf req := by
    intro hCan
    rcases hCan with ⟨_, _, _, _, _, _, hNe, _⟩
    exact hNe hEmpty
  refine ⟨hNotCan, ?_⟩
  intro hEq
  exact hNotCan ((evaluatePromotion_eq_promoted_iff anchorOf classOf req).mp hEq)

/-- `EXT-05` (Unbounded): Promoting any `CAEPackage` to `Calculated` strictly
    requires `humanGoverned` authority, matching `targetCfg` and fresh
    `activeSnapHash`, `marginOk = true`, non-empty `req.gates ≠ []`, and every
    gate in `req.gates` equal to `T`. -/
theorem thm_ext05_promotion_requires_human_and_fresh_snapshot
    {UEO Rep Cfg Actor Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (req : PromotionRequest UEO Rep Cfg Actor Hash)
    (hProm : CanPromoteCalculated anchorOf classOf req) :
    req.signerType = ActorType.humanGoverned ∧
    req.pkg.targetCfg = req.targetCfg ∧
    req.pkg.inputSnapHash = req.activeSnapHash ∧
    req.marginOk = true ∧
    req.gates ≠ [] ∧
    (∀ g, g ∈ req.gates → g = Kleene3.T) := by
  rcases hProm with ⟨_, _, hHum, hCfg, hSnap, hMargin, hNe, hGates⟩
  exact ⟨hHum, hCfg, hSnap, hMargin, hNe, (Kleene3.thm_kleene_list_eq_T_iff req.gates).mp hGates⟩

/-- `D-L4` (Unbounded): Insufficient engineering margin (`marginOk = false`)
    NEVER produces `Calculated` and, when all other prerequisites hold (including
    non-empty all-`T` gates), degrades exclusively to `NCRDegraded`. -/
theorem thm_dl4_margin_fail_blocks_calculated
    {UEO Rep Cfg Actor Hash : Type}
    [DecidableEq UEO] [DecidableEq Cfg] [DecidableEq Hash]
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (req : PromotionRequest UEO Rep Cfg Actor Hash)
    (hFail : req.marginOk = false) :
    ¬ CanPromoteCalculated anchorOf classOf req ∧
    evaluatePromotion anchorOf classOf req ≠ .promotedCalculated ∧
    ((req.pkg.pkgUeo = anchorOf req.pkg.repCae ∧
      classOf req.pkg.repCae = RepClass.repCAE ∧
      req.signerType = ActorType.humanGoverned ∧
      req.pkg.targetCfg = req.targetCfg ∧
      req.pkg.inputSnapHash = req.activeSnapHash ∧
      req.gates ≠ [] ∧
      Kleene3.andKList req.gates = Kleene3.T) →
      evaluatePromotion anchorOf classOf req = .ncrDegraded) := by
  have hNotCan : ¬ CanPromoteCalculated anchorOf classOf req := by
    intro hCan
    rcases hCan with ⟨_, _, _, _, _, hM, _, _⟩
    rw [hFail] at hM
    cases hM
  refine ⟨hNotCan, ?_, ?_⟩
  · intro hEq
    exact hNotCan ((evaluatePromotion_eq_promoted_iff anchorOf classOf req).mp hEq)
  · intro ⟨hUeo, hCls, hHum, hCfg, hSnap, hNe, hGates⟩
    unfold evaluatePromotion
    simp [hUeo, hCls, hHum, hCfg, hSnap, hNe, hGates, hFail]

/-- `D-L5` (Unbounded): Any single `U` (Unknown) gate in an arbitrary-length
    gate list blocks promotion to `Calculated`. -/
theorem thm_dl5_unknown_gate_blocks_promotion
    {UEO Rep Cfg Actor Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (req : PromotionRequest UEO Rep Cfg Actor Hash)
    (hUnknown : ∃ g, g ∈ req.gates ∧ g = Kleene3.U) :
    ¬ CanPromoteCalculated anchorOf classOf req := by
  intro hCan
  rcases hCan with ⟨_, _, _, _, _, _, _, hGates⟩
  exact Kleene3.thm_kleene_list_unknown_not_T req.gates hUnknown hGates

/-! ### Bitemporal Visibility (`AX-06`) & Active Non-Overlap Ledger Invariants (`D-H5`) -/

/-- Unbounded bitemporal qualified assertion record. -/
structure BitemporalAssertion (UEO Cfg PropKey Val : Type) where
  ueo : UEO
  prop : PropKey
  cfg : Cfg
  role : ValueRole
  val : Val
  validTime : HalfOpenInterval
  recordedAt : Int
  status : AssertionStatus
  deriving Repr

/-- Same semantic key predicate `(ueo, prop, cfg, role)`. -/
def BitemporalAssertion.sameKey
    {UEO Cfg PropKey Val : Type}
    (a b : BitemporalAssertion UEO Cfg PropKey Val) : Prop :=
  a.ueo = b.ueo ∧ a.prop = b.prop ∧ a.cfg = b.cfg ∧ a.role = b.role

/-- Non-prospective bitemporal historical visibility (`AX-06`, `allow_prospective = false`):
    visible at `(tValid, tAsOf)` iff `tValid ∈ validTime`, `recordedAt ≤ tAsOf`,
    and `tValid ≤ tAsOf`. -/
def VisibleAt
    {UEO Cfg PropKey Val : Type}
    (a : BitemporalAssertion UEO Cfg PropKey Val)
    (tValid tAsOf : Int) : Prop :=
  a.validTime.contains tValid ∧ a.recordedAt ≤ tAsOf ∧ tValid ≤ tAsOf

/-- `AX-06` Bitemporal no-lookahead theorem: any assertion recorded strictly after
    `tAsOf` (`tAsOf < recordedAt`) is never visible at `tAsOf`. -/
theorem thm_bitemporal_no_lookahead
    {UEO Cfg PropKey Val : Type}
    (a : BitemporalAssertion UEO Cfg PropKey Val)
    (tValid tAsOf : Int)
    (hFuture : tAsOf < a.recordedAt) :
    ¬ VisibleAt a tValid tAsOf := by
  intro ⟨_, hRec, _⟩
  omega

/-- Ledger invariant (`D-H5`): no two distinct entries in the ledger with the same
    `(ueo, prop, cfg, role)` key may both be `ACTIVE` with overlapping valid-time
    intervals. -/
def LedgerNonOverlapping
    {UEO Cfg PropKey Val : Type}
    (ledger : List (BitemporalAssertion UEO Cfg PropKey Val)) : Prop :=
  List.Pairwise
    (fun a b =>
      a.sameKey b →
      a.status = AssertionStatus.active →
      b.status = AssertionStatus.active →
      ¬ a.validTime.overlaps b.validTime)
    ledger

/-- Admission guard for appending a candidate `ACTIVE` assertion. -/
def CanAppendActive
    {UEO Cfg PropKey Val : Type}
    (ledger : List (BitemporalAssertion UEO Cfg PropKey Val))
    (cand : BitemporalAssertion UEO Cfg PropKey Val) : Prop :=
  ∀ existing, existing ∈ ledger →
    cand.sameKey existing →
    existing.status = AssertionStatus.active →
    ¬ cand.validTime.overlaps existing.validTime

/-- `D-H5` (Unbounded): Same-key overlapping `ACTIVE` assertions are prohibited
    by the ledger invariant, blocked at append time, and the invariant is
    inductively preserved across arbitrary-length ledgers. -/
theorem thm_active_non_overlap
    {UEO Cfg PropKey Val : Type}
    (ledger : List (BitemporalAssertion UEO Cfg PropKey Val))
    (cand : BitemporalAssertion UEO Cfg PropKey Val) :
    ((∃ existing, existing ∈ ledger ∧
        cand.sameKey existing ∧
        existing.status = AssertionStatus.active ∧
        cand.validTime.overlaps existing.validTime) →
      ¬ CanAppendActive ledger cand) ∧
    (LedgerNonOverlapping ledger →
      CanAppendActive ledger cand →
      LedgerNonOverlapping (cand :: ledger)) := by
  constructor
  · rintro ⟨existing, hMem, hKey, hAct, hOv⟩ hGuard
    exact hGuard existing hMem hKey hAct hOv
  · intro hLedger hGuard
    exact List.Pairwise.cons
      (fun existing hMem hKey _ hActB => hGuard existing hMem hKey hActB)
      hLedger

/-! ### `AX-09` / `V-05` Unbounded Historical Ledger Immutability (`L4-M2`, `L4-R2-L1`) -/

/-- Unbounded historical ledger entry pairing a record identity, its bitemporal
    assertion payload, and an explicit deletion flag (`AX-09`). -/
structure LedgerEntry (RecId UEO Cfg PropKey Val : Type) where
  recId : RecId
  assertion : BitemporalAssertion UEO Cfg PropKey Val
  deleted : Bool
  deriving Repr

/-- Immutable historical core equality between two ledger entries: identical
    `recId`, subject, property, configuration, role, value, valid-time interval,
    and recording timestamp (allowing only lifecycle status transition
    `active → superseded`). -/
def LedgerEntry.sameHistoricalCore
    {RecId UEO Cfg PropKey Val : Type}
    (e1 e2 : LedgerEntry RecId UEO Cfg PropKey Val) : Prop :=
  e1.recId = e2.recId ∧
  e1.assertion.ueo = e2.assertion.ueo ∧
  e1.assertion.prop = e2.assertion.prop ∧
  e1.assertion.cfg = e2.assertion.cfg ∧
  e1.assertion.role = e2.assertion.role ∧
  e1.assertion.val = e2.assertion.val ∧
  e1.assertion.validTime = e2.assertion.validTime ∧
  e1.assertion.recordedAt = e2.assertion.recordedAt

theorem LedgerEntry.sameHistoricalCore_refl
    {RecId UEO Cfg PropKey Val : Type}
    (e : LedgerEntry RecId UEO Cfg PropKey Val) :
    e.sameHistoricalCore e :=
  ⟨rfl, rfl, rfl, rfl, rfl, rfl, rfl, rfl⟩

theorem LedgerEntry.sameHistoricalCore_trans
    {RecId UEO Cfg PropKey Val : Type}
    {e1 e2 e3 : LedgerEntry RecId UEO Cfg PropKey Val}
    (h12 : e1.sameHistoricalCore e2)
    (h23 : e2.sameHistoricalCore e3) :
    e1.sameHistoricalCore e3 := by
  rcases h12 with ⟨a1, a2, a3, a4, a5, a6, a7, a8⟩
  rcases h23 with ⟨b1, b2, b3, b4, b5, b6, b7, b8⟩
  exact ⟨a1.trans b1, a2.trans b2, a3.trans b3, a4.trans b4,
         a5.trans b5, a6.trans b6, a7.trans b7, a8.trans b8⟩

theorem LedgerEntry.sameHistoricalCore_preserves_visibleAt
    {RecId UEO Cfg PropKey Val : Type}
    {e1 e2 : LedgerEntry RecId UEO Cfg PropKey Val}
    (hCore : e1.sameHistoricalCore e2)
    (tValid tAsOf : Int) :
    VisibleAt e1.assertion tValid tAsOf → VisibleAt e2.assertion tValid tAsOf := by
  rcases hCore with ⟨_, _, _, _, _, _, hVt, hRec⟩
  intro ⟨hCont, hRecLe, hValidLe⟩
  refine ⟨?_, ?_, hValidLe⟩
  · rw [← hVt]; exact hCont
  · rw [← hRec]; exact hRecLe

/-- Historical queryability predicate (`AX-09` / `V-05`, `L4-R2-L1`): an entry is
    historically queryable iff its deletion flag is `false` AND its lifecycle
    status is `active` or `superseded` (strictly excluding `AssertionStatus.deleted`). -/
def LedgerEntry.historicallyQueryable
    {RecId UEO Cfg PropKey Val : Type}
    (e : LedgerEntry RecId UEO Cfg PropKey Val) : Prop :=
  e.deleted = false ∧
  (e.assertion.status = AssertionStatus.active ∨
   e.assertion.status = AssertionStatus.superseded)

/-- Helper lemma: under three-constructor `AssertionStatus`, `deleted = false`
    together with `status ≠ AssertionStatus.deleted` implies `historicallyQueryable`. -/
theorem LedgerEntry.historicallyQueryable_of_not_deleted
    {RecId UEO Cfg PropKey Val : Type}
    (e : LedgerEntry RecId UEO Cfg PropKey Val)
    (hDel : e.deleted = false)
    (hStatus : e.assertion.status ≠ AssertionStatus.deleted) :
    e.historicallyQueryable := by
  refine ⟨hDel, ?_⟩
  cases h : e.assertion.status with
  | active => exact Or.inl rfl
  | superseded => exact Or.inr rfl
  | deleted => exact False.elim (hStatus h)

/-- `L4-R2-L1` (Unbounded, non-vacuity / non-degeneracy of `AssertionStatus`):
    1. Any ledger entry whose lifecycle status is `AssertionStatus.deleted` is NOT
       `historicallyQueryable`, even when its boolean flag `deleted = false`;
    2. For any payload `(recId, ueo, prop, cfg, role, val, validTime, recordedAt)`,
       there explicitly exists a `LedgerEntry` with `deleted = false` and
       `status = AssertionStatus.deleted` that is NOT `historicallyQueryable`,
       proving `historicallyQueryable` is strictly stronger than `deleted = false`
       and does not collapse into a two-constructor tautology. -/
theorem thm_l4r2l1_deleted_not_queryable
    {RecId UEO Cfg PropKey Val : Type} :
    (∀ e : LedgerEntry RecId UEO Cfg PropKey Val,
      e.assertion.status = AssertionStatus.deleted →
      ¬ e.historicallyQueryable) ∧
    (RecId → UEO → PropKey → Cfg → ValueRole → Val → HalfOpenInterval → Int →
      ∃ e : LedgerEntry RecId UEO Cfg PropKey Val,
        e.deleted = false ∧
        e.assertion.status = AssertionStatus.deleted ∧
        ¬ e.historicallyQueryable) := by
  constructor
  · intro e hDel hQ
    rcases hQ with ⟨_, hAct | hSup⟩
    · rw [hDel] at hAct; cases hAct
    · rw [hDel] at hSup; cases hSup
  · intro recId ueo prop cfg role val vt recAt
    let e : LedgerEntry RecId UEO Cfg PropKey Val := {
      recId := recId
      assertion := {
        ueo := ueo
        prop := prop
        cfg := cfg
        role := role
        val := val
        validTime := vt
        recordedAt := recAt
        status := AssertionStatus.deleted
      }
      deleted := false
    }
    refine ⟨e, rfl, rfl, ?_⟩
    rintro ⟨_, hAct | hSup⟩
    · cases hAct
    · cases hSup

/-- Unbounded historical ledger maintaining the `AX-09` / `L4-R2-L1` non-deletion
    invariants (`deleted = false` AND `status ≠ AssertionStatus.deleted`) across
    arbitrary-length record histories. -/
structure HistoricalLedger (RecId UEO Cfg PropKey Val : Type) where
  entries : List (LedgerEntry RecId UEO Cfg PropKey Val)
  noDeleted : ∀ e, e ∈ entries → e.deleted = false
  noDeletedStatus : ∀ e, e ∈ entries → e.assertion.status ≠ AssertionStatus.deleted

/-- Legal `supersede` transition (`AX-09`, `L4-R2-L1`): transitions matching
    `targetId` entries to `AssertionStatus.superseded` WITHOUT entering
    `AssertionStatus.deleted`, setting `deleted = true`, or mutating any
    immutable historical field, and prepends the new non-deleted replacement. -/
def HistoricalLedger.supersede
    {RecId UEO Cfg PropKey Val : Type} [DecidableEq RecId]
    (L : HistoricalLedger RecId UEO Cfg PropKey Val)
    (targetId : RecId)
    (replacement : LedgerEntry RecId UEO Cfg PropKey Val)
    (hNotDel : replacement.deleted = false)
    (hStatusNotDel : replacement.assertion.status ≠ AssertionStatus.deleted) :
    HistoricalLedger RecId UEO Cfg PropKey Val where
  entries :=
    replacement ::
      L.entries.map (fun e =>
        if e.recId = targetId then
          { e with assertion := { e.assertion with status := AssertionStatus.superseded } }
        else e)
  noDeleted := by
    intro e he
    rcases List.mem_cons.mp he with rfl | hMap
    · exact hNotDel
    · rcases List.mem_map.mp hMap with ⟨orig, hOrigMem, rfl⟩
      by_cases hEq : orig.recId = targetId
      · simp [hEq, L.noDeleted orig hOrigMem]
      · simp [hEq, L.noDeleted orig hOrigMem]
  noDeletedStatus := by
    intro e he
    rcases List.mem_cons.mp he with rfl | hMap
    · exact hStatusNotDel
    · rcases List.mem_map.mp hMap with ⟨orig, hOrigMem, rfl⟩
      by_cases hEq : orig.recId = targetId
      · simp [hEq]
      · simp [hEq, L.noDeletedStatus orig hOrigMem]

/-- Legal `recalc` transition (`AX-09`, `L4-R2-L1`): appends a recalculated
    non-deleted assertion entry (with `status ≠ .deleted`) while keeping all
    existing historical entries untouched. -/
def HistoricalLedger.recalc
    {RecId UEO Cfg PropKey Val : Type}
    (L : HistoricalLedger RecId UEO Cfg PropKey Val)
    (recalcEntry : LedgerEntry RecId UEO Cfg PropKey Val)
    (hNotDel : recalcEntry.deleted = false)
    (hStatusNotDel : recalcEntry.assertion.status ≠ AssertionStatus.deleted) :
    HistoricalLedger RecId UEO Cfg PropKey Val where
  entries := recalcEntry :: L.entries
  noDeleted := by
    intro e he
    rcases List.mem_cons.mp he with rfl | hOld
    · exact hNotDel
    · exact L.noDeleted e hOld
  noDeletedStatus := by
    intro e he
    rcases List.mem_cons.mp he with rfl | hOld
    · exact hStatusNotDel
    · exact L.noDeletedStatus e hOld

/-- Arbitrary finite sequence of legal ledger transitions (`supersede` / `recalc`). -/
inductive LegalLedgerTransition
    {RecId UEO Cfg PropKey Val : Type} [DecidableEq RecId] :
    HistoricalLedger RecId UEO Cfg PropKey Val →
    HistoricalLedger RecId UEO Cfg PropKey Val → Prop where
  | refl (L : HistoricalLedger RecId UEO Cfg PropKey Val) :
      LegalLedgerTransition L L
  | stepSupersede
      {L1 L2 : HistoricalLedger RecId UEO Cfg PropKey Val}
      (targetId : RecId)
      (replacement : LedgerEntry RecId UEO Cfg PropKey Val)
      (hNotDel : replacement.deleted = false)
      (hStatusNotDel : replacement.assertion.status ≠ AssertionStatus.deleted)
      (hPrev : LegalLedgerTransition L1 L2) :
      LegalLedgerTransition L1 (L2.supersede targetId replacement hNotDel hStatusNotDel)
  | stepRecalc
      {L1 L2 : HistoricalLedger RecId UEO Cfg PropKey Val}
      (recalcEntry : LedgerEntry RecId UEO Cfg PropKey Val)
      (hNotDel : recalcEntry.deleted = false)
      (hStatusNotDel : recalcEntry.assertion.status ≠ AssertionStatus.deleted)
      (hPrev : LegalLedgerTransition L1 L2) :
      LegalLedgerTransition L1 (L2.recalc recalcEntry hNotDel hStatusNotDel)

/-- `AX-09` (Unbounded, `L4-M2`, `L4-R2-L1`): Any legal `supersede` operation
    preserves every prior record in the ledger without deletion or mutation of
    its historical core (`recId`, `ueo`, `prop`, `cfg`, `role`, `val`,
    `validTime`, `recordedAt`), guarantees `deleted = false` AND
    `status ≠ AssertionStatus.deleted`, keeps it `historicallyQueryable`,
    preserves its bitemporal visibility, and marks the superseded target record
    with `status = .superseded`. -/
theorem thm_ax09_supersede_preserves_history
    {RecId UEO Cfg PropKey Val : Type} [DecidableEq RecId]
    (L : HistoricalLedger RecId UEO Cfg PropKey Val)
    (targetId : RecId)
    (replacement : LedgerEntry RecId UEO Cfg PropKey Val)
    (hNotDel : replacement.deleted = false)
    (hStatusNotDel : replacement.assertion.status ≠ AssertionStatus.deleted)
    (e : LedgerEntry RecId UEO Cfg PropKey Val)
    (hMem : e ∈ L.entries) :
    ∃ e', e' ∈ (L.supersede targetId replacement hNotDel hStatusNotDel).entries ∧
      e.sameHistoricalCore e' ∧
      e'.deleted = false ∧
      e'.assertion.status ≠ AssertionStatus.deleted ∧
      e'.historicallyQueryable ∧
      (e.recId = targetId → e'.assertion.status = AssertionStatus.superseded) ∧
      (∀ tValid tAsOf, VisibleAt e.assertion tValid tAsOf → VisibleAt e'.assertion tValid tAsOf) := by
  let f : LedgerEntry RecId UEO Cfg PropKey Val → LedgerEntry RecId UEO Cfg PropKey Val :=
    fun x => if x.recId = targetId then
      { x with assertion := { x.assertion with status := AssertionStatus.superseded } }
    else x
  have hIn : f e ∈ (L.supersede targetId replacement hNotDel hStatusNotDel).entries := by
    apply List.mem_cons_of_mem
    exact List.mem_map.mpr ⟨e, hMem, rfl⟩
  have hOrigNotDel : e.deleted = false := L.noDeleted e hMem
  have hOrigStatusNotDel : e.assertion.status ≠ AssertionStatus.deleted := L.noDeletedStatus e hMem
  have hFeNotDel : (f e).deleted = false := by
    by_cases hEq : e.recId = targetId
    · simp [f, hEq, hOrigNotDel]
    · simp [f, hEq, hOrigNotDel]
  have hFeStatusNotDel : (f e).assertion.status ≠ AssertionStatus.deleted := by
    by_cases hEq : e.recId = targetId
    · simp [f, hEq]
    · simp [f, hEq, hOrigStatusNotDel]
  refine ⟨f e, hIn, ?_, hFeNotDel, hFeStatusNotDel,
          LedgerEntry.historicallyQueryable_of_not_deleted (f e) hFeNotDel hFeStatusNotDel,
          ?_, ?_⟩
  · by_cases hEq : e.recId = targetId
    · simp [f, hEq, LedgerEntry.sameHistoricalCore]
    · simp only [f, hEq, ↓reduceIte]
      exact LedgerEntry.sameHistoricalCore_refl e
  · intro hEq
    simp [f, hEq]
  · intro tValid tAsOf hVis
    have hCore : e.sameHistoricalCore (f e) := by
      by_cases hEq : e.recId = targetId
      · simp [f, hEq, LedgerEntry.sameHistoricalCore]
      · simp only [f, hEq, ↓reduceIte]
        exact LedgerEntry.sameHistoricalCore_refl e
    exact LedgerEntry.sameHistoricalCore_preserves_visibleAt hCore tValid tAsOf hVis

/-- `V-05` / `AX-09` (Unbounded, `L4-M2`, `L4-R2-L1`): Across ANY finite sequence
    of legal `supersede` and `recalc` transitions from `L0` to `L1`:
    1. Every historical record `e ∈ L0.entries` is retained in `L1.entries` with
       identical immutable historical core, `deleted = false`,
       `status ≠ AssertionStatus.deleted`, `historicallyQueryable`, and preserved
       bitemporal visibility;
    2. No entry in `L1.entries` is ever flagged deleted or enters
       `AssertionStatus.deleted`, and every entry remains `historicallyQueryable`;
    3. The ledger entry count never shrinks (`L1.entries.length ≥ L0.entries.length`). -/
theorem thm_v05_no_historical_deletion
    {RecId UEO Cfg PropKey Val : Type} [DecidableEq RecId]
    {L0 L1 : HistoricalLedger RecId UEO Cfg PropKey Val}
    (hTrans : LegalLedgerTransition L0 L1) :
    (∀ e, e ∈ L0.entries →
      ∃ e', e' ∈ L1.entries ∧
        e.sameHistoricalCore e' ∧
        e'.deleted = false ∧
        e'.assertion.status ≠ AssertionStatus.deleted ∧
        e'.historicallyQueryable ∧
        (∀ tValid tAsOf, VisibleAt e.assertion tValid tAsOf → VisibleAt e'.assertion tValid tAsOf)) ∧
    (∀ e, e ∈ L1.entries →
      e.deleted = false ∧
      e.assertion.status ≠ AssertionStatus.deleted ∧
      e.historicallyQueryable) ∧
    L1.entries.length ≥ L0.entries.length := by
  induction hTrans with
  | refl =>
      refine ⟨?_, ?_, Nat.le_refl _⟩
      · intro e hMem
        have hDel := L0.noDeleted e hMem
        have hSt := L0.noDeletedStatus e hMem
        exact ⟨e, hMem, LedgerEntry.sameHistoricalCore_refl e, hDel, hSt,
               LedgerEntry.historicallyQueryable_of_not_deleted e hDel hSt,
               fun _ _ h => h⟩
      · intro e hMem
        have hDel := L0.noDeleted e hMem
        have hSt := L0.noDeletedStatus e hMem
        exact ⟨hDel, hSt, LedgerEntry.historicallyQueryable_of_not_deleted e hDel hSt⟩
  | @stepSupersede L2 targetId replacement hNotDel hStatusNotDel _ ih =>
      rcases ih with ⟨hRetain, _, hLen⟩
      let Lnext := L2.supersede targetId replacement hNotDel hStatusNotDel
      refine ⟨?_, ?_, ?_⟩
      · intro e hMem
        rcases hRetain e hMem with ⟨eMid, hMidMem, hCore1, _, _, _, hVis1⟩
        rcases thm_ax09_supersede_preserves_history L2 targetId replacement hNotDel hStatusNotDel eMid hMidMem with
          ⟨eFin, hFinMem, hCore2, hFinDel, hFinSt, hFinQ, _, hVis2⟩
        exact ⟨eFin, hFinMem,
          LedgerEntry.sameHistoricalCore_trans hCore1 hCore2,
          hFinDel, hFinSt, hFinQ,
          fun tV tA hV => hVis2 tV tA (hVis1 tV tA hV)⟩
      · intro e hMem
        have hDel := Lnext.noDeleted e hMem
        have hSt := Lnext.noDeletedStatus e hMem
        exact ⟨hDel, hSt, LedgerEntry.historicallyQueryable_of_not_deleted e hDel hSt⟩
      · simp only [HistoricalLedger.supersede, List.length_cons, List.length_map]
        omega
  | @stepRecalc L2 recalcEntry hNotDel hStatusNotDel _ ih =>
      rcases ih with ⟨hRetain, _, hLen⟩
      let Lnext := L2.recalc recalcEntry hNotDel hStatusNotDel
      refine ⟨?_, ?_, ?_⟩
      · intro e hMem
        rcases hRetain e hMem with ⟨eMid, hMidMem, hCore, hDel, hSt, hQ, hVis⟩
        exact ⟨eMid, List.mem_cons_of_mem recalcEntry hMidMem, hCore, hDel, hSt, hQ, hVis⟩
      · intro e hMem
        have hDel := Lnext.noDeleted e hMem
        have hSt := Lnext.noDeletedStatus e hMem
        exact ⟨hDel, hSt, LedgerEntry.historicallyQueryable_of_not_deleted e hDel hSt⟩
      · simp only [HistoricalLedger.recalc, List.length_cons]
        omega

end UEOT
