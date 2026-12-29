import UEOT.Core
import UEOT.GranMap
import UEOT.Promotion
import UEOT.Propagation
import UEOT.Witness

/-!
# UEOT Kernel Purity & Axiom Audit (R3)

Prints the exact Lean 4 kernel axiom dependencies for every core theorem in
`UEOT-V1.1-EXT` (R3, 32 theorems total: 23 R1 theorems + 8 R2 theorems + 1 R3 theorem).
Expected dependencies: only Lean 4 standard kernel foundations
(`propext`, `Classical.choice`, `Quot.sound`, or empty set).
-/

-- Core (EXT-01, EXT-02)
#print axioms UEOT.thm_ext01_rep_class_disjoint
#print axioms UEOT.thm_ext01_representation_record_disjoint
#print axioms UEOT.thm_ext02_no_cross_object_replay
#print axioms UEOT.thm_ext02_promoted_subject_matches_package

-- GranMap (EXT-07, EXT-03, L4-L4, L4-L2)
#print axioms UEOT.thm_ext07_cardinality_soundness
#print axioms UEOT.thm_l4l4_granmap_requires_human_authority
#print axioms UEOT.thm_ext03_mismatch_forces_block
#print axioms UEOT.thm_l4l2_missing_param_blocks

-- Promotion, Strong Kleene, Bitemporal AX-06, D-H5, and AX-09/V-05 (L4-L1, L4-M2, L4-R2-L1)
#print axioms UEOT.Kleene3.thm_kleene_and_comm
#print axioms UEOT.Kleene3.thm_kleene_and_assoc
#print axioms UEOT.Kleene3.thm_kleene_and_false_dom_left
#print axioms UEOT.Kleene3.thm_kleene_and_false_dom_right
#print axioms UEOT.Kleene3.thm_kleene_and_eq_T_iff
#print axioms UEOT.Kleene3.thm_kleene_list_eq_T_iff
#print axioms UEOT.Kleene3.thm_kleene_list_unknown_not_T
#print axioms UEOT.thm_l4l1_empty_gates_rejected
#print axioms UEOT.thm_ext05_promotion_requires_human_and_fresh_snapshot
#print axioms UEOT.thm_dl4_margin_fail_blocks_calculated
#print axioms UEOT.thm_dl5_unknown_gate_blocks_promotion
#print axioms UEOT.thm_bitemporal_no_lookahead
#print axioms UEOT.thm_active_non_overlap
#print axioms UEOT.thm_l4r2l1_deleted_not_queryable
#print axioms UEOT.thm_ax09_supersede_preserves_history
#print axioms UEOT.thm_v05_no_historical_deletion

-- Unbounded Graph Propagation (EXT-06, DIS-L1-001, D-L6, L4-M1)
#print axioms UEOT.thm_confirmed_subset_potential
#print axioms UEOT.thm_potential_subset_reachable
#print axioms UEOT.thm_parallel_bypass_preserved
#print axioms UEOT.thm_parallel_bypass_preserved_edge
#print axioms UEOT.thm_cut_set_blocks_impact
#print axioms UEOT.thm_stop_endpoint_blocks_propagation
#print axioms UEOT.thm_stopped_edge_blocks_propagation

-- Constructive Consistency Witness (R3)
#print axioms UEOT.thm_model_consistent
