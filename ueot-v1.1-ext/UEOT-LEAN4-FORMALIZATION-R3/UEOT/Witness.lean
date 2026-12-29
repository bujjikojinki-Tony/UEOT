import UEOT.Core
import UEOT.GranMap
import UEOT.Promotion
import UEOT.Propagation

/-!
# UEOT Constructive Consistency Witness (`thm_model_consistent`, R3)

Constructs an explicit synthetic witness model (`SSC-001` safety injection pump
piping blueprint, with a distinct second object `SSC-002` in the universe)
satisfying ALL strengthened R3 `UEOT-V1.1-EXT` unbounded invariants simultaneously:
- Disjoint 2D / 3D / CAE representations (`EXT-01`);
- Valid cross-object CAE binding (`EXT-02`);
- Well-formed `1:2` (2D → 3D) and `2:1` (3D → CAE) `GranMap` contracts with
  `humanGoverned` authority (`EXT-07`, `L4-L4`);
- Consistent non-missing invariant parameters (`EXT-03`, `L4-L2`);
- Valid human-governed, fresh-snapshot, non-empty 8-gate-`T` CAE promotion
  (`EXT-04`, `EXT-05`, `D-L4`, `D-L5`, `L4-L1`);
- Non-overlapping bitemporal ledger (`D-H5`);
- Unbounded `HistoricalLedger` with three-constructor `AssertionStatus`
  (`active | superseded | deleted`, `L4-R2-L1`) and legal `supersede` transition
  preserving historical records without deletion or entering `AssertionStatus.deleted`
  (`AX-09` / `V-05`, `L4-M2`, `L4-R2-L1`);
- Diamond propagation graph with vertex-level and edge-level stop rules,
  confirmed path, and parallel bypass preserved under BOTH vertex stop and
  edge stop (`EXT-06`, `DIS-L1-001`, `D-L6`, `L4-M1`).

Proves `thm_model_consistent : ∃ M : UEOTModel, WellFormedModel M`, demonstrating
non-vacuity and internal mathematical consistency of the strengthened R3 axiom system.

Note: This is a synthetic mathematical witness (`SYNTHETIC_WITNESS_ONLY`), NOT
industrial nuclear validation (`Industrial Validation = NOT_RUN`).
-/

namespace UEOT

/-- Bundled R3 model signature combining all strengthened `UEOT-V1.1-EXT` components. -/
structure UEOTModel where
  UEO : Type
  Rep : Type
  Cfg : Type
  Actor : Type
  PropKey : Type
  Val : Type
  Hash : Type
  RecId : Type
  [decRecId : DecidableEq RecId]
  V : Type
  anchorOf : Rep → UEO
  cfgOf : Rep → Cfg
  classOf : Rep → RepClass
  gm2D3D : GranMap UEO Rep Cfg PropKey Actor
  gm3DCAE : GranMap UEO Rep Cfg PropKey Actor
  reps : List Rep
  paramVal : Rep → PropKey → Option Val
  promReq : PromotionRequest UEO Rep Cfg Actor Hash
  promAsn : AssertionCore UEO Actor PropKey Val Cfg
  ledger : List (BitemporalAssertion UEO Cfg PropKey Val)
  histLedger0 : HistoricalLedger RecId UEO Cfg PropKey Val
  histLedger1 : HistoricalLedger RecId UEO Cfg PropKey Val
  graph : ImpactGraph V
  srcNode : V
  branchStopNode : V
  bypassNode : V
  caeTargetNode : V

attribute [instance] UEOTModel.decRecId

/-- Joint R3 well-formedness predicate asserting all strengthened `UEOT-V1.1-EXT`
    invariants hold simultaneously on model `M`. -/
def WellFormedModel (M : UEOTModel) : Prop :=
  -- EXT-07 & L4-L4: well-formed 1:N and N:1 GranMaps with humanGoverned authority
  ValidGranMap M.anchorOf M.cfgOf M.classOf M.gm2D3D ∧
  ValidGranMap M.anchorOf M.cfgOf M.classOf M.gm3DCAE ∧
  -- EXT-03 & L4-L2: consistent non-missing invariant parameters
  ValidConsistencyJudgment M.reps [] [M.gm2D3D, M.gm3DCAE] M.paramVal ConsistencyOutcome.consistent ∧
  -- EXT-02: valid cross-object CAE binding
  ValidCAEPromotionBinding M.anchorOf M.classOf M.promReq.pkg M.promAsn ∧
  -- EXT-04 / EXT-05 / D-L4 / D-L5 / L4-L1: valid non-empty-gate promotion
  CanPromoteCalculated M.anchorOf M.classOf M.promReq ∧
  -- D-H5: bitemporal active non-overlap ledger invariant
  LedgerNonOverlapping M.ledger ∧
  -- AX-09 / V-05 / L4-M2 / L4-R2-L1: legal historical ledger transition preserving history
  LegalLedgerTransition M.histLedger0 M.histLedger1 ∧
  -- EXT-06 / D-L6 / L4-M1: confirmed path + parallel bypass under vertex stop AND edge stop
  ConfirmedImpact M.graph M.srcNode M.caeTargetNode ∧
  PotentialImpact (M.graph.withAdditionalStop M.branchStopNode) M.srcNode M.caeTargetNode ∧
  PotentialImpact (M.graph.withAdditionalStopEdge M.srcNode M.branchStopNode) M.srcNode M.caeTargetNode

/-! ### Explicit Synthetic Witness (`SSC-001` Pump Piping Blueprint, R3) -/

namespace PumpWitness

inductive WUEO where
  | ssc001
  | ssc002
  deriving DecidableEq, Repr

inductive WRep where
  | rep2DPid
  | rep3DCad1
  | rep3DCad2
  | repCaeNode
  deriving DecidableEq, Repr

inductive WCfg where
  | bl04
  deriving DecidableEq, Repr

inductive WActor where
  | chiefEngineer
  | aiAgent
  deriving DecidableEq, Repr

inductive WProp where
  | designPressure
  deriving DecidableEq, Repr

inductive WNode where
  | pidChange
  | branchA
  | branchB
  | caeDownstream
  deriving DecidableEq, Repr

def wChiefAuthority : ActorRecord WActor where
  actorId := .chiefEngineer
  actorType := .humanGoverned

def wAnchorOf : WRep → WUEO
  | _ => .ssc001

def wCfgOf : WRep → WCfg
  | _ => .bl04

def wClassOf : WRep → RepClass
  | .rep2DPid   => .rep2D
  | .rep3DCad1  => .rep3D
  | .rep3DCad2  => .rep3D
  | .repCaeNode => .repCAE

def wGm2D3D : GranMap WUEO WRep WCfg WProp WActor where
  srcReps := [.rep2DPid]
  dstReps := [.rep3DCad1, .rep3DCad2]
  cardinality := .oneToMany
  ueoScope := .ssc001
  cfg := .bl04
  invariantParams := [.designPressure]
  authority := wChiefAuthority
  approved := true

def wGm3DCAE : GranMap WUEO WRep WCfg WProp WActor where
  srcReps := [.rep3DCad1, .rep3DCad2]
  dstReps := [.repCaeNode]
  cardinality := .manyToOne
  ueoScope := .ssc001
  cfg := .bl04
  invariantParams := [.designPressure]
  authority := wChiefAuthority
  approved := true

def wParamVal : WRep → WProp → Option Nat
  | _, .designPressure => some 500

def wPkg : CAEPackageCore WUEO WRep WCfg String where
  pkgUeo := .ssc001
  repCae := .repCaeNode
  targetCfg := .bl04
  inputSnapHash := "sha256-bl04-fresh"

def wPromReq : PromotionRequest WUEO WRep WCfg WActor String where
  pkg := wPkg
  targetCfg := .bl04
  activeSnapHash := "sha256-bl04-fresh"
  signer := .chiefEngineer
  signerType := .humanGoverned
  marginOk := true
  gates := [.T, .T, .T, .T, .T, .T, .T, .T]

def wPromAsn : AssertionCore WUEO WActor WProp Nat WCfg where
  subjectUeo := .ssc001
  prop := .designPressure
  val := 500
  role := .calculated
  cfg := .bl04
  holder := .chiefEngineer
  status := .active

def wIntervalHist : HalfOpenInterval where
  tFrom := 100
  tTo := 200
  valid_bounds := by omega

def wIntervalCurr : HalfOpenInterval where
  tFrom := 200
  tTo := 300
  valid_bounds := by omega

def wAsnHist : BitemporalAssertion WUEO WCfg WProp Nat where
  ueo := .ssc001
  prop := .designPressure
  cfg := .bl04
  role := .calculated
  val := 490
  validTime := wIntervalHist
  recordedAt := 105
  status := .active

def wAsnCurr : BitemporalAssertion WUEO WCfg WProp Nat where
  ueo := .ssc001
  prop := .designPressure
  cfg := .bl04
  role := .calculated
  val := 500
  validTime := wIntervalCurr
  recordedAt := 205
  status := .active

def wLedger : List (BitemporalAssertion WUEO WCfg WProp Nat) :=
  [ wAsnCurr,
    { wAsnHist with status := .superseded } ]

def wEntry0 : LedgerEntry Nat WUEO WCfg WProp Nat where
  recId := 1
  assertion := wAsnHist
  deleted := false

def wEntry1 : LedgerEntry Nat WUEO WCfg WProp Nat where
  recId := 2
  assertion := wAsnCurr
  deleted := false

private theorem wEntry1_status_not_deleted :
    wEntry1.assertion.status ≠ AssertionStatus.deleted := by
  decide

def wHistLedger0 : HistoricalLedger Nat WUEO WCfg WProp Nat where
  entries := [wEntry0]
  noDeleted := by
    intro e he
    simp at he
    subst he
    rfl
  noDeletedStatus := by
    intro e he
    simp at he
    subst he
    decide

def wHistLedger1 : HistoricalLedger Nat WUEO WCfg WProp Nat :=
  wHistLedger0.supersede 1 wEntry1 rfl wEntry1_status_not_deleted

def wEdge : WNode → WNode → Prop
  | .pidChange, .branchA       => True
  | .pidChange, .branchB       => True
  | .branchA,   .caeDownstream => True
  | .branchB,   .caeDownstream => True
  | _,          _              => False

def wGraph : ImpactGraph WNode where
  edge := wEdge
  typedEdge := wEdge
  confirmedEdge := wEdge
  stopped := fun _ => False
  stopEdge := fun _ _ => False
  typed_sub_edge := fun _ _ h => h
  confirmed_sub_typed := fun _ _ h => h

def pumpWitnessModel : UEOTModel where
  UEO := WUEO
  Rep := WRep
  Cfg := WCfg
  Actor := WActor
  PropKey := WProp
  Val := Nat
  Hash := String
  RecId := Nat
  V := WNode
  anchorOf := wAnchorOf
  cfgOf := wCfgOf
  classOf := wClassOf
  gm2D3D := wGm2D3D
  gm3DCAE := wGm3DCAE
  reps := [.rep2DPid, .rep3DCad1, .rep3DCad2, .repCaeNode]
  paramVal := wParamVal
  promReq := wPromReq
  promAsn := wPromAsn
  ledger := wLedger
  histLedger0 := wHistLedger0
  histLedger1 := wHistLedger1
  graph := wGraph
  srcNode := .pidChange
  branchStopNode := .branchA
  bypassNode := .branchB
  caeTargetNode := .caeDownstream

private theorem wBypassPath :
    UnblockedTypedPath wGraph WNode.pidChange WNode.caeDownstream
      [WNode.pidChange, WNode.branchB, WNode.caeDownstream]
      [(WNode.pidChange, WNode.branchB), (WNode.branchB, WNode.caeDownstream)] := by
  refine ⟨TypedPath.cons trivial (TypedPath.cons trivial (TypedPath.refl WNode.caeDownstream)), ?_, ?_⟩
  · intro x _ h; exact h
  · intro e _ h; exact h

theorem pumpWitnessModel_wellFormed : WellFormedModel pumpWitnessModel := by
  dsimp only [WellFormedModel, pumpWitnessModel]
  refine ⟨?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_, ?_⟩
  · -- EXT-07 & L4-L4: wGm2D3D well-formed with humanGoverned authority
    refine ⟨rfl, rfl, by simp [wGm2D3D], by simp [wGm2D3D], ?_, ?_, ?_, ?_, ?_⟩
    · intro x hx hy
      simp [wGm2D3D] at hx hy
      subst hx
      rcases hy with h | h <;> cases h
    · simp [wGm2D3D, Cardinality.satisfies]
    · intro r hr; simp [wGm2D3D] at hr; subst hr; exact ⟨rfl, rfl⟩
    · intro r hr; simp [wGm2D3D] at hr; rcases hr with rfl | rfl <;> exact ⟨rfl, rfl⟩
    · intro rs hrs rd hrd
      simp [wGm2D3D] at hrs hrd
      subst hrs
      rcases hrd with rfl | rfl <;> decide
  · -- EXT-07 & L4-L4: wGm3DCAE well-formed with humanGoverned authority
    refine ⟨rfl, rfl, by simp [wGm3DCAE], by simp [wGm3DCAE], ?_, ?_, ?_, ?_, ?_⟩
    · intro x hx hy
      simp [wGm3DCAE] at hx hy
      subst hy
      rcases hx with h | h <;> cases h
    · simp [wGm3DCAE, Cardinality.satisfies]
    · intro r hr; simp [wGm3DCAE] at hr; rcases hr with rfl | rfl <;> exact ⟨rfl, rfl⟩
    · intro r hr; simp [wGm3DCAE] at hr; subst hr; exact ⟨rfl, rfl⟩
    · intro rs hrs rd hrd
      simp [wGm3DCAE] at hrs hrd
      subst hrd
      rcases hrs with rfl | rfl <;> decide
  · -- EXT-03 & L4-L2: consistent non-missing invariant parameters
    refine ⟨by simp, ?_⟩
    intro p _ hMis
    rcases hMis with ⟨r, _, hNone⟩ | ⟨r1, r2, v1, v2, _, _, hv1, hv2, hne⟩
    · cases p
      simp [wParamVal] at hNone
    · cases p
      simp [wParamVal] at hv1 hv2
      exact hne (hv1.symm.trans hv2)
  · -- EXT-02: valid cross-object CAE binding
    exact ⟨rfl, rfl, rfl, rfl⟩
  · -- EXT-04 / EXT-05 / D-L4 / D-L5 / L4-L1: valid non-empty-gate promotion
    exact ⟨rfl, rfl, rfl, rfl, rfl, rfl, by simp [wPromReq], rfl⟩
  · -- D-H5: bitemporal active non-overlap
    dsimp only [LedgerNonOverlapping, wLedger]
    refine List.Pairwise.cons ?_ (List.Pairwise.cons ?_ List.Pairwise.nil)
    · intro b hb _ _ hActB
      simp at hb
      subst hb
      cases hActB
    · intro b hb
      simp at hb
  · -- AX-09 / V-05 / L4-M2 / L4-R2-L1: legal supersede transition
    exact LegalLedgerTransition.stepSupersede 1 wEntry1 rfl wEntry1_status_not_deleted
      (LegalLedgerTransition.refl wHistLedger0)
  · -- D-L6 / L4-M1: full-prefix unblocked confirmed impact path
    exact ConfirmedImpact.step
      (u := WNode.pidChange) (w := WNode.branchB) (v := WNode.caeDownstream)
      ⟨trivial, fun h => h, fun h => h, fun h => h⟩
      (ConfirmedImpact.step
        (u := WNode.branchB) (w := WNode.caeDownstream) (v := WNode.caeDownstream)
        ⟨trivial, fun h => h, fun h => h, fun h => h⟩
        (ConfirmedImpact.refl (fun h => h)))
  · -- EXT-06 / L4-M1: parallel bypass preserved under vertex stop at branchA
    have hAvoids : WNode.branchA ∉ [WNode.pidChange, WNode.branchB, WNode.caeDownstream] := by decide
    exact thm_parallel_bypass_preserved wGraph WNode.branchA WNode.pidChange WNode.caeDownstream
      [WNode.pidChange, WNode.branchB, WNode.caeDownstream]
      [(WNode.pidChange, WNode.branchB), (WNode.branchB, WNode.caeDownstream)]
      wBypassPath hAvoids
  · -- EXT-06 / L4-M1: parallel bypass preserved under edge stop on (pidChange, branchA)
    have hAvoidsEdge : (WNode.pidChange, WNode.branchA) ∉
        [(WNode.pidChange, WNode.branchB), (WNode.branchB, WNode.caeDownstream)] := by decide
    exact thm_parallel_bypass_preserved_edge wGraph WNode.pidChange WNode.branchA
      WNode.pidChange WNode.caeDownstream
      [WNode.pidChange, WNode.branchB, WNode.caeDownstream]
      [(WNode.pidChange, WNode.branchB), (WNode.branchB, WNode.caeDownstream)]
      wBypassPath hAvoidsEdge

end PumpWitness

/-- Constructive consistency theorem (R3): there exists an explicit model satisfying
    all strengthened `UEOT-V1.1-EXT` R3 unbounded invariants simultaneously. -/
theorem thm_model_consistent : ∃ M : UEOTModel, WellFormedModel M :=
  ⟨PumpWitness.pumpWitnessModel, PumpWitness.pumpWitnessModel_wellFormed⟩

end UEOT
