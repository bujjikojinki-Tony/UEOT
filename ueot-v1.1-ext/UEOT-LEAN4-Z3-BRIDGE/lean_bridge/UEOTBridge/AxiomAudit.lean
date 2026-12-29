import UEOTBridge.EquivalenceProofs
import UEOTBridge.ModelCrossCheck

/-!
# UEOT Bridge Kernel Purity & Axiom Audit (`UEOTBridge.AxiomAudit`)

Prints the exact Lean 4.37.0 kernel axiom dependencies for every equivalence
theorem and decidable evaluator soundness theorem in `UEOTBridge` (23 theorems).
Expected dependencies: ONLY Lean 4 standard kernel foundations
(`propext`, `Classical.choice`, `Quot.sound`, or empty set; zero `sorryAx`).
-/

-- Equivalence proofs against UEOT-LEAN4-FORMALIZATION-R3 (20 theorems)
#print axioms UEOTBridge.Equivalence.thm_bridge_ext01_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext01_holds
#print axioms UEOTBridge.Equivalence.thm_bridge_ext02_binding_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext02_no_replay
#print axioms UEOTBridge.Equivalence.thm_bridge_ext03_mismatch_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext04_ext05_promotion_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext04_ext05_eval_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext06_unblocked_typed_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext06_unblocked_confirmed_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext06_unblocked_path_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext06_potential_impact_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext07_cardinality_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ext07_granmap_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ax02_occupies_bidir_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_fol_ax02_occupies_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ax06_visibleAt_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ax09_queryable_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_ax09_deleted_not_queryable
#print axioms UEOTBridge.Equivalence.thm_bridge_kleene_andK_T_iff
#print axioms UEOTBridge.Equivalence.thm_bridge_fol_ax09_status3_deleted_excludes_queryable

-- Decidable cross-check evaluator soundness theorems (3 theorems)
#print axioms UEOTBridge.ModelCrossCheck.thm_evalCardinality_iff_gen
#print axioms UEOTBridge.ModelCrossCheck.thm_evalAX09Status3_iff_gen
#print axioms UEOTBridge.ModelCrossCheck.thm_evalPromGates_iff_prop
