import UEOT.Core
import UEOT.GranMap
import UEOT.Promotion
import UEOT.Propagation
import UEOTBridge.GeneratedSpec

/-!
# UEOT Lean 4.37.0 Machine-Proved Equivalence Theorems (`UEOTBridge.EquivalenceProofs`)

Proves logical equivalence (`↔`) in Lean 4.37.0 between EVERY specification
mechanically emitted from `ueot_axiom_ir.json` into `UEOTBridge.Generated` and
the corresponding semantic definitions / theorems in the read-only baseline
`UEOT-LEAN4-FORMALIZATION-R3`.

Zero `sorry`, zero warnings, pure Lean 4 standard kernel axioms only.
-/

namespace UEOTBridge.Equivalence

open UEOT
open UEOTBridge.Generated

/-! ## 1. EXT-01: Representation Class Disjointness -/

theorem thm_bridge_ext01_iff
    {Rep : Type} (classOf : Rep → UEOT.RepClass) (r : Rep) :
    gen_EXT01_repClassDisjoint classOf r ↔
      (¬ (classOf r = UEOT.RepClass.rep2D ∧ classOf r = UEOT.RepClass.rep3D) ∧
       ¬ (classOf r = UEOT.RepClass.rep3D ∧ classOf r = UEOT.RepClass.repCAE) ∧
       ¬ (classOf r = UEOT.RepClass.rep2D ∧ classOf r = UEOT.RepClass.repCAE)) := by
  unfold gen_EXT01_repClassDisjoint
  exact Iff.rfl

theorem thm_bridge_ext01_holds
    {Rep : Type} (classOf : Rep → UEOT.RepClass) (r : Rep) :
    gen_EXT01_repClassDisjoint classOf r := by
  rw [thm_bridge_ext01_iff]
  exact UEOT.thm_ext01_rep_class_disjoint classOf r

/-! ## 2. EXT-02: Cross-Object CAE Replay Prevention -/

theorem thm_bridge_ext02_binding_iff
    {UEO Rep Cfg Actor PropKey Val Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → UEOT.RepClass)
    (pkg : UEOT.CAEPackageCore UEO Rep Cfg Hash)
    (asn : UEOT.AssertionCore UEO Actor PropKey Val Cfg) :
    gen_EXT02_validCAEPromotionBinding anchorOf classOf pkg asn ↔
      UEOT.ValidCAEPromotionBinding anchorOf classOf pkg asn := by
  unfold gen_EXT02_validCAEPromotionBinding UEOT.ValidCAEPromotionBinding
  exact Iff.rfl

theorem thm_bridge_ext02_no_replay
    {UEO Rep Cfg Actor PropKey Val Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → UEOT.RepClass)
    (pkg : UEOT.CAEPackageCore UEO Rep Cfg Hash)
    (asn : UEOT.AssertionCore UEO Actor PropKey Val Cfg)
    (h_mismatch :
      asn.subjectUeo ≠ anchorOf pkg.repCae ∨
      pkg.pkgUeo ≠ anchorOf pkg.repCae ∨
      classOf pkg.repCae ≠ UEOT.RepClass.repCAE) :
    ¬ gen_EXT02_validCAEPromotionBinding anchorOf classOf pkg asn := by
  rw [thm_bridge_ext02_binding_iff]
  exact UEOT.thm_ext02_no_cross_object_replay anchorOf classOf pkg asn h_mismatch

/-! ## 3. EXT-03: Cross-Representation Parameter Mismatch -/

theorem thm_bridge_ext03_mismatch_iff
    {Rep PropKey Val : Type}
    (reps : List Rep)
    (paramVal : Rep → PropKey → Option Val)
    (p : PropKey) :
    gen_EXT03_hasParamMismatch reps paramVal p ↔
      UEOT.HasParamMismatch reps paramVal p := by
  unfold gen_EXT03_hasParamMismatch UEOT.HasParamMismatch
  exact Iff.rfl

/-! ## 4. EXT-04 & EXT-05: CAE Promotion Gating & Operational Evaluator -/

theorem thm_bridge_ext04_ext05_promotion_iff
    {UEO Rep Cfg Actor Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → UEOT.RepClass)
    (req : UEOT.PromotionRequest UEO Rep Cfg Actor Hash) :
    gen_EXT04_EXT05_canPromoteCalculated anchorOf classOf req ↔
      UEOT.CanPromoteCalculated anchorOf classOf req := by
  unfold gen_EXT04_EXT05_canPromoteCalculated UEOT.CanPromoteCalculated
  exact Iff.rfl

theorem thm_bridge_ext04_ext05_eval_iff
    {UEO Rep Cfg Actor Hash : Type}
    [DecidableEq UEO] [DecidableEq Cfg] [DecidableEq Hash]
    (anchorOf : Rep → UEO)
    (classOf : Rep → UEOT.RepClass)
    (req : UEOT.PromotionRequest UEO Rep Cfg Actor Hash) :
    gen_EXT04_EXT05_canPromoteCalculated anchorOf classOf req ↔
      UEOT.evaluatePromotion anchorOf classOf req = UEOT.PromotionOutcome.promotedCalculated := by
  rw [thm_bridge_ext04_ext05_promotion_iff]
  exact (UEOT.evaluatePromotion_eq_promoted_iff anchorOf classOf req).symm

/-! ## 5. EXT-06 & AX-11: Unbounded Path-Level Impact Propagation -/

theorem thm_bridge_ext06_unblocked_typed_iff
    {V : Type} (G : UEOT.ImpactGraph V) (u w : V) :
    gen_EXT06_unblockedTypedEdge G u w ↔ G.unblockedTypedEdge u w := by
  unfold gen_EXT06_unblockedTypedEdge UEOT.ImpactGraph.unblockedTypedEdge
  exact Iff.rfl

theorem thm_bridge_ext06_unblocked_confirmed_iff
    {V : Type} (G : UEOT.ImpactGraph V) (u w : V) :
    gen_EXT06_unblockedConfirmedEdge G u w ↔ G.unblockedConfirmedEdge u w := by
  unfold gen_EXT06_unblockedConfirmedEdge UEOT.ImpactGraph.unblockedConfirmedEdge
  exact Iff.rfl

theorem thm_bridge_ext06_unblocked_path_iff
    {V : Type} (G : UEOT.ImpactGraph V) (u v : V)
    (verts : List V) (edges : List (V × V)) :
    gen_EXT06_unblockedTypedPath G u v verts edges ↔
      UEOT.UnblockedTypedPath G u v verts edges := by
  unfold gen_EXT06_unblockedTypedPath UEOT.UnblockedTypedPath
  exact Iff.rfl

theorem thm_bridge_ext06_potential_impact_iff
    {V : Type} (G : UEOT.ImpactGraph V) (u v : V) :
    (∃ verts edges, gen_EXT06_unblockedTypedPath G u v verts edges) ↔
      UEOT.PotentialImpact G u v := by
  constructor
  · rintro ⟨verts, edges, h⟩
    rw [UEOT.potentialImpact_iff_exists_unblocked_path]
    exact ⟨verts, edges, (thm_bridge_ext06_unblocked_path_iff G u v verts edges).mp h⟩
  · intro hP
    rcases (UEOT.potentialImpact_iff_exists_unblocked_path G u v).mp hP with ⟨verts, edges, h⟩
    exact ⟨verts, edges, (thm_bridge_ext06_unblocked_path_iff G u v verts edges).mpr h⟩

/-! ## 6. EXT-07: GranMap Cardinality & Well-Formedness -/

theorem thm_bridge_ext07_cardinality_iff
    (c : UEOT.Cardinality) (srcLen dstLen : Nat) :
    gen_EXT07_cardinalitySatisfies c srcLen dstLen ↔ c.satisfies srcLen dstLen := by
  unfold gen_EXT07_cardinalitySatisfies UEOT.Cardinality.satisfies
  cases c <;> simp

theorem thm_bridge_ext07_granmap_iff
    {UEO Rep Cfg PropKey ActorId : Type}
    (anchorOf : Rep → UEO)
    (cfgOf : Rep → Cfg)
    (classOf : Rep → UEOT.RepClass)
    (gm : UEOT.GranMap UEO Rep Cfg PropKey ActorId) :
    gen_EXT07_validGranMap anchorOf cfgOf classOf gm ↔
      UEOT.ValidGranMap anchorOf cfgOf classOf gm := by
  unfold gen_EXT07_validGranMap UEOT.ValidGranMap UEOT.GranMap.WellFormed UEOT.ListsDisjoint
  constructor
  · rintro ⟨h1, h2, h3, h4, h5, h6, h7, h8, h9⟩
    exact ⟨h1, h2, h3, h4, h5,
           (thm_bridge_ext07_cardinality_iff gm.cardinality gm.srcReps.length gm.dstReps.length).mp h6,
           h7, h8, h9⟩
  · rintro ⟨h1, h2, h3, h4, h5, h6, h7, h8, h9⟩
    exact ⟨h1, h2, h3, h4, h5,
           (thm_bridge_ext07_cardinality_iff gm.cardinality gm.srcReps.length gm.dstReps.length).mpr h6,
           h7, h8, h9⟩

/-! ## 7. AX-02 Bidirectional `occupies` Relation -/

theorem thm_bridge_ax02_occupies_bidir_iff
    {Entity : Type}
    (isUeo isFp : Entity → Prop)
    (occupies fpOccupiedBy : Entity → Entity → Prop) :
    gen_AX02_occupiesBidir isUeo isFp occupies fpOccupiedBy ↔
      (∀ u fp, (occupies u fp → isUeo u ∧ isFp fp) ∧ (fpOccupiedBy fp u ↔ occupies u fp)) := by
  unfold gen_AX02_occupiesBidir
  exact Iff.rfl

theorem thm_bridge_fol_ax02_occupies_iff
    {Entity Config Snapshot Assertion CAEPackage : Type}
    (env : FOLEnv Entity Config Snapshot Assertion CAEPackage) :
    fol_AX_02_OCCUPIES env ↔
      gen_AX02_occupiesBidir env.is_ueo env.is_functional_position env.occupies env.fp_occupied_by := by
  unfold fol_AX_02_OCCUPIES gen_AX02_occupiesBidir
  exact Iff.rfl

/-! ## 8. AX-06 Bitemporal Visibility & AX-09 Three-Constructor AssertionStatus (`L4-R2-L1`) -/

theorem thm_bridge_ax06_visibleAt_iff
    {UEO Cfg PropKey Val : Type}
    (a : UEOT.BitemporalAssertion UEO Cfg PropKey Val) (tValid tAsOf : Int) :
    gen_AX06_visibleAt a tValid tAsOf ↔ UEOT.VisibleAt a tValid tAsOf := by
  unfold gen_AX06_visibleAt UEOT.VisibleAt UEOT.HalfOpenInterval.contains
  exact Iff.rfl

theorem thm_bridge_ax09_queryable_iff
    {RecId UEO Cfg PropKey Val : Type}
    (e : UEOT.LedgerEntry RecId UEO Cfg PropKey Val) :
    gen_AX09_historicallyQueryable e ↔ e.historicallyQueryable := by
  unfold gen_AX09_historicallyQueryable UEOT.LedgerEntry.historicallyQueryable
  exact Iff.rfl

theorem thm_bridge_ax09_deleted_not_queryable
    {RecId UEO Cfg PropKey Val : Type}
    (e : UEOT.LedgerEntry RecId UEO Cfg PropKey Val)
    (hDel : e.assertion.status = UEOT.AssertionStatus.deleted) :
    ¬ gen_AX09_historicallyQueryable e := by
  rw [thm_bridge_ax09_queryable_iff]
  exact UEOT.thm_l4r2l1_deleted_not_queryable.1 e hDel

/-! ## 9. Strong Kleene `Kleene3` Gate Conjunction Equivalence -/

theorem thm_bridge_kleene_andK_T_iff (a b : UEOT.Kleene3) :
    gen_Kleene3_andK_isT a b ↔ UEOT.Kleene3.andK a b = UEOT.Kleene3.T := by
  unfold gen_Kleene3_andK_isT
  exact (UEOT.Kleene3.thm_kleene_and_eq_T_iff a b).symm

/-! ## 10. Direct FOL-Layer Mirror Theorems (Compiled from Identical `fol_axioms` AST as SMT-LIB2) -/

theorem thm_bridge_fol_ax09_status3_deleted_excludes_queryable
    {Entity Config Snapshot Assertion CAEPackage : Type}
    (env : FOLEnv Entity Config Snapshot Assertion CAEPackage)
    (hAx : fol_AX_09_STATUS3 env)
    (a : Assertion)
    (hDel : env.asn_status3 a = AssertionStatus3.AS3_DELETED) :
    ¬ env.asn_hist_queryable3 a := by
  intro hQ
  have hRhs := (hAx a).mp hQ
  rcases hRhs with ⟨_, hAct | hSup⟩
  · rw [hDel] at hAct; cases hAct
  · rw [hDel] at hSup; cases hSup

end UEOTBridge.Equivalence
