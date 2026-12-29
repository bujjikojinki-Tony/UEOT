import UEOT.Core

/-!
# UEOT Unbounded Granularity Mapping (`EXT-07`, `L4-L4`) & Invariant Parameter Blocking (`EXT-03`, `L4-L2`)

R2 fixes applied:
- `L4-L4`: Added `authority : ActorRecord ActorId` to `GranMap` and enforced
  `gm.authority.actorType = ActorType.humanGoverned` in `GranMap.WellFormed`
  (`ValidGranMap`), proving `thm_l4l4_granmap_requires_human_authority`.
- `L4-L2`: Strengthened `HasParamMismatch` so that ANY missing required parameter
  (`paramVal r p = none`, covering `none` vs `some v`, `some v` vs `none`, and
  `none` vs `none`) is treated as a mismatch / fail-closed block, proving
  `thm_l4l2_missing_param_blocks`.
-/

namespace UEOT

/-- Supported cross-representation cardinality contracts (`EXT-07`). -/
inductive Cardinality where
  | oneToOne
  | oneToMany
  | manyToOne
  deriving DecidableEq, Repr

namespace Cardinality

/-- Exact unbounded cardinality matching predicate on arbitrary list lengths. -/
def satisfies (c : Cardinality) (srcLen dstLen : Nat) : Prop :=
  match c with
  | .oneToOne  => srcLen = 1 ∧ dstLen = 1
  | .oneToMany => srcLen = 1 ∧ dstLen ≥ 2
  | .manyToOne => srcLen ≥ 2 ∧ dstLen = 1

theorem satisfies_implies_pos (c : Cardinality) (srcLen dstLen : Nat)
    (h : c.satisfies srcLen dstLen) : srcLen ≥ 1 ∧ dstLen ≥ 1 := by
  cases c with
  | oneToOne =>
      rcases h with ⟨h1, h2⟩
      omega
  | oneToMany =>
      rcases h with ⟨h1, h2⟩
      omega
  | manyToOne =>
      rcases h with ⟨h1, h2⟩
      omega

end Cardinality

/-- Two lists over an arbitrary type are disjoint iff they share no element. -/
def ListsDisjoint {α : Type} (xs ys : List α) : Prop :=
  ∀ x, x ∈ xs → x ∉ ys

/-- Unbounded granularity mapping contract (`GranMap`) with explicit human
    governance authority (`L4-L4`, `EXT-07`). -/
structure GranMap (UEO Rep Cfg PropKey ActorId : Type) where
  srcReps : List Rep
  dstReps : List Rep
  cardinality : Cardinality
  ueoScope : UEO
  cfg : Cfg
  invariantParams : List PropKey
  authority : ActorRecord ActorId
  approved : Bool
  deriving Repr

/-- Well-formedness of an approved `GranMap` over unbounded types (`EXT-07`, `L4-L4`).
    Enforces `approved = true` AND `authority.actorType = ActorType.humanGoverned`. -/
def GranMap.WellFormed
    {UEO Rep Cfg PropKey ActorId : Type}
    (anchorOf : Rep → UEO)
    (cfgOf : Rep → Cfg)
    (classOf : Rep → RepClass)
    (gm : GranMap UEO Rep Cfg PropKey ActorId) : Prop :=
  gm.approved = true ∧
  gm.authority.actorType = ActorType.humanGoverned ∧
  gm.srcReps ≠ [] ∧
  gm.dstReps ≠ [] ∧
  ListsDisjoint gm.srcReps gm.dstReps ∧
  gm.cardinality.satisfies gm.srcReps.length gm.dstReps.length ∧
  (∀ r, r ∈ gm.srcReps → anchorOf r = gm.ueoScope ∧ cfgOf r = gm.cfg) ∧
  (∀ r, r ∈ gm.dstReps → anchorOf r = gm.ueoScope ∧ cfgOf r = gm.cfg) ∧
  (∀ rs, rs ∈ gm.srcReps → ∀ rd, rd ∈ gm.dstReps → classOf rs ≠ classOf rd)

/-- Alias for `GranMap.WellFormed`. -/
abbrev ValidGranMap := @GranMap.WellFormed

/-- `L4-L4` / `EXT-07` (Unbounded): Every valid `GranMap` strictly requires
    `authority.actorType = ActorType.humanGoverned`; any non-human authority
    (AI assistant, CAE tool, or external system) cannot form a valid `GranMap`
    even when `approved = true`. -/
theorem thm_l4l4_granmap_requires_human_authority
    {UEO Rep Cfg PropKey ActorId : Type}
    (anchorOf : Rep → UEO)
    (cfgOf : Rep → Cfg)
    (classOf : Rep → RepClass)
    (gm : GranMap UEO Rep Cfg PropKey ActorId) :
    (ValidGranMap anchorOf cfgOf classOf gm →
      gm.authority.actorType = ActorType.humanGoverned) ∧
    (gm.authority.actorType ≠ ActorType.humanGoverned →
      ¬ ValidGranMap anchorOf cfgOf classOf gm) := by
  constructor
  · intro hwf
    exact hwf.2.1
  · intro hNotHum hwf
    exact hNotHum hwf.2.1

/-- `EXT-07` (Unbounded): Every well-formed `GranMap` of arbitrary size `N`
    satisfies non-emptiness (`length ≥ 1`), src/dst disjointness, and exact
    cardinality matching; furthermore, empty lists, overlapping src/dst, or
    mismatched cardinalities can never satisfy `WellFormed`. -/
theorem thm_ext07_cardinality_soundness
    {UEO Rep Cfg PropKey ActorId : Type}
    (anchorOf : Rep → UEO)
    (cfgOf : Rep → Cfg)
    (classOf : Rep → RepClass)
    (gm : GranMap UEO Rep Cfg PropKey ActorId) :
    (gm.WellFormed anchorOf cfgOf classOf →
      gm.srcReps.length ≥ 1 ∧
      gm.dstReps.length ≥ 1 ∧
      ListsDisjoint gm.srcReps gm.dstReps ∧
      gm.cardinality.satisfies gm.srcReps.length gm.dstReps.length) ∧
    (gm.srcReps = [] ∨ gm.dstReps = [] ∨
      (∃ r, r ∈ gm.srcReps ∧ r ∈ gm.dstReps) ∨
      ¬ gm.cardinality.satisfies gm.srcReps.length gm.dstReps.length →
      ¬ gm.WellFormed anchorOf cfgOf classOf) := by
  constructor
  · intro hwf
    rcases hwf with ⟨_, _, _, _, hDisj, hCard, _, _, _⟩
    have hPos := Cardinality.satisfies_implies_pos gm.cardinality gm.srcReps.length gm.dstReps.length hCard
    exact ⟨hPos.1, hPos.2, hDisj, hCard⟩
  · intro hBad hwf
    rcases hwf with ⟨_, _, hSrcNe, hDstNe, hDisj, hCard, _, _, _⟩
    rcases hBad with hEmptySrc | hEmptyDst | ⟨r, hrSrc, hrDst⟩ | hCardBad
    · exact hSrcNe hEmptySrc
    · exact hDstNe hEmptyDst
    · exact hDisj r hrSrc hrDst
    · exact hCardBad hCard

/-- Consistency check outcome (`CONSISTENT` vs fail-closed `BLOCK_SET`). -/
inductive ConsistencyOutcome where
  | consistent
  | blockSet
  deriving DecidableEq, Repr

/-- Effective checked parameter set: mandatory union of caller-requested parameters
    and all `invariantParams` declared by every approved `GranMap` in scope. -/
def InEffectiveParams
    {UEO Rep Cfg PropKey ActorId : Type}
    (requestedParams : List PropKey)
    (maps : List (GranMap UEO Rep Cfg PropKey ActorId))
    (p : PropKey) : Prop :=
  p ∈ requestedParams ∨ ∃ gm, gm ∈ maps ∧ gm.approved = true ∧ p ∈ gm.invariantParams

/-- Cross-representation parameter mismatch or missing required parameter on key `p` (`L4-L2`):
    holds iff EITHER some representation in `reps` is missing `p` (`none` — covering
    `none` vs `some v`, `some v` vs `none`, and `none` vs `none`), OR two representations
    in `reps` carry distinct values (`some v1` vs `some v2`, `v1 ≠ v2`). -/
def HasParamMismatch
    {Rep PropKey Val : Type}
    (reps : List Rep)
    (paramVal : Rep → PropKey → Option Val)
    (p : PropKey) : Prop :=
  (∃ r, r ∈ reps ∧ paramVal r p = none) ∨
  (∃ r1 r2 v1 v2,
    r1 ∈ reps ∧ r2 ∈ reps ∧
    paramVal r1 p = some v1 ∧
    paramVal r2 p = some v2 ∧
    v1 ≠ v2)

/-- Fail-closed consistency judgment specification (`EXT-03`, `L4-L2`):
    `consistent` is permitted ONLY when `reps` is non-empty and NO parameter in
    `InEffectiveParams` is missing or mismatched across representations; otherwise
    the outcome MUST be `blockSet`. -/
def ValidConsistencyJudgment
    {UEO Rep Cfg PropKey ActorId Val : Type}
    (reps : List Rep)
    (requestedParams : List PropKey)
    (maps : List (GranMap UEO Rep Cfg PropKey ActorId))
    (paramVal : Rep → PropKey → Option Val)
    (outcome : ConsistencyOutcome) : Prop :=
  match outcome with
  | .consistent =>
      reps ≠ [] ∧
      ∀ p, InEffectiveParams requestedParams maps p → ¬ HasParamMismatch reps paramVal p
  | .blockSet =>
      reps = [] ∨
      ∃ p, InEffectiveParams requestedParams maps p ∧ HasParamMismatch reps paramVal p

/-- `EXT-03` (Unbounded): Any mismatch or missing required parameter on any
    `invariantParams` key of any approved `GranMap` forces the consistency judgment
    to be `ConsistencyOutcome.blockSet`, and can NEVER be bypassed by passing a
    subset (or empty list) of `requestedParams`. -/
theorem thm_ext03_mismatch_forces_block
    {UEO Rep Cfg PropKey ActorId Val : Type}
    (reps : List Rep)
    (requestedParams : List PropKey)
    (maps : List (GranMap UEO Rep Cfg PropKey ActorId))
    (paramVal : Rep → PropKey → Option Val)
    (gm : GranMap UEO Rep Cfg PropKey ActorId)
    (p : PropKey)
    (outcome : ConsistencyOutcome)
    (hGmIn : gm ∈ maps)
    (hGmAppr : gm.approved = true)
    (hParamIn : p ∈ gm.invariantParams)
    (hMismatch : HasParamMismatch reps paramVal p)
    (hJudge : ValidConsistencyJudgment reps requestedParams maps paramVal outcome) :
    outcome = ConsistencyOutcome.blockSet := by
  cases outcome with
  | blockSet => rfl
  | consistent =>
      rcases hJudge with ⟨_, hNoMismatch⟩
      have hEff : InEffectiveParams requestedParams maps p :=
        Or.inr ⟨gm, hGmIn, hGmAppr, hParamIn⟩
      exact False.elim (hNoMismatch p hEff hMismatch)

/-- `L4-L2` (Unbounded): If ANY representation `r ∈ reps` is missing a required
    `invariantParams` value (`paramVal r p = none` — covering `none` vs `some v`,
    `some v` vs `none`, and `none` vs `none`), then `HasParamMismatch` holds and
    any valid consistency judgment MUST return `ConsistencyOutcome.blockSet`. -/
theorem thm_l4l2_missing_param_blocks
    {UEO Rep Cfg PropKey ActorId Val : Type}
    (reps : List Rep)
    (requestedParams : List PropKey)
    (maps : List (GranMap UEO Rep Cfg PropKey ActorId))
    (paramVal : Rep → PropKey → Option Val)
    (gm : GranMap UEO Rep Cfg PropKey ActorId)
    (r : Rep)
    (p : PropKey)
    (outcome : ConsistencyOutcome)
    (hGmIn : gm ∈ maps)
    (hGmAppr : gm.approved = true)
    (hParamIn : p ∈ gm.invariantParams)
    (hRepIn : r ∈ reps)
    (hMissing : paramVal r p = none)
    (hJudge : ValidConsistencyJudgment reps requestedParams maps paramVal outcome) :
    HasParamMismatch reps paramVal p ∧ outcome = ConsistencyOutcome.blockSet := by
  have hMis : HasParamMismatch reps paramVal p := Or.inl ⟨r, hRepIn, hMissing⟩
  exact ⟨hMis, thm_ext03_mismatch_forces_block reps requestedParams maps paramVal gm p outcome
    hGmIn hGmAppr hParamIn hMis hJudge⟩

end UEOT
