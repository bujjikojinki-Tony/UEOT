/-!
# UEOT Unbounded Path-Level Change Impact Propagation (`DIS-L1-001`, `EXT-06`, `D-L6`, `L4-M1`)

R2 fix (`L4-M1`):
Aligns Lean 4 propagation semantics with Z3 R3 and Phase 1 path-level stop rules:
- Supports BOTH vertex-level stop rules (`stopped : V → Prop`) AND edge-level
  stop rules (`stopEdge : V → V → Prop`, matching `StopForClosure(e)`);
- Enforces full-prefix stop semantics across EVERY vertex (including source `u`,
  all intermediate vertices, and target `v`) and EVERY traversed directed edge `(x, y)`
  along the path;
- Eliminates the R1 gap where stopping source `u`, target `v`, or a direct edge
  `(u, v)` could still satisfy `PotentialImpact G u v`.

Proves over arbitrary unbounded `V : Type`:
1. `thm_confirmed_subset_potential`: `∀ u v, C_σ u v → P_σ u v`;
2. `thm_potential_subset_reachable`: `∀ u v, P_σ u v → R_σ u v`;
3. `thm_parallel_bypass_preserved`: adding a vertex stop at `b` preserves `P_σ u v`
   whenever an unblocked typed path avoiding `b` exists;
4. `thm_parallel_bypass_preserved_edge`: adding an edge stop at `(a, b)` preserves
   `P_σ u v` whenever an unblocked typed path avoiding edge `(a, b)` exists;
5. `thm_cut_set_blocks_impact`: full vertex + edge cut-set completeness;
6. `thm_stop_endpoint_blocks_propagation`: stopping either source `u` or target `v`
   blocks both `P_σ u v` and `C_σ u v` (including `u = v`);
7. `thm_stopped_edge_blocks_propagation`: a stopped edge `(a, b)` can never appear
   on any unblocked typed path, and if every typed path from `u` to `v` traverses
   a stopped edge, both `P_σ u v` and `C_σ u v` are blocked.
-/

namespace UEOT

/-- Unbounded directed impact graph over an arbitrary vertex type `V : Type`,
    equipped with both vertex-level (`stopped`) and edge-level (`stopEdge`)
    stop rules (`L4-M1`). -/
structure ImpactGraph (V : Type) where
  /-- Raw structural/topological directed edges. -/
  edge : V → V → Prop
  /-- Typed engineering dependency edges eligible for potential propagation. -/
  typedEdge : V → V → Prop
  /-- Human/evidence-confirmed propagation edges. -/
  confirmedEdge : V → V → Prop
  /-- Vertex-level stop-rule predicate: blocks propagation at source, intermediate, or target. -/
  stopped : V → Prop
  /-- Edge-level stop-rule predicate (`StopForClosure(e)`): blocks propagation across `(u, v)`. -/
  stopEdge : V → V → Prop
  /-- Every typed edge is a raw edge. -/
  typed_sub_edge : ∀ u v, typedEdge u v → edge u v
  /-- Every confirmed edge is a typed edge. -/
  confirmed_sub_typed : ∀ u v, confirmedEdge u v → typedEdge u v

/-- An edge `(u, w)` is unblocked for typed propagation iff it is typed,
    neither endpoint is vertex-stopped, and the edge itself is not edge-stopped. -/
def ImpactGraph.unblockedTypedEdge {V : Type} (G : ImpactGraph V) (u w : V) : Prop :=
  G.typedEdge u w ∧ ¬ G.stopped u ∧ ¬ G.stopped w ∧ ¬ G.stopEdge u w

/-- An edge `(u, w)` is unblocked for confirmed propagation iff it is confirmed,
    neither endpoint is vertex-stopped, and the edge itself is not edge-stopped. -/
def ImpactGraph.unblockedConfirmedEdge {V : Type} (G : ImpactGraph V) (u w : V) : Prop :=
  G.confirmedEdge u w ∧ ¬ G.stopped u ∧ ¬ G.stopped w ∧ ¬ G.stopEdge u w

/-- `R_σ`: Raw reachability in an unbounded directed graph. -/
inductive Reachable {V : Type} (G : ImpactGraph V) : V → V → Prop where
  | refl (u : V) : Reachable G u u
  | step {u w v : V} : G.edge u w → Reachable G w v → Reachable G u v

/-- `P_σ`: Potential impact along a full-prefix unblocked typed dependency path
    (`DIS-L1-001`, `L4-M1`). Every vertex (source, intermediates, target) must be
    non-stopped and every traversed edge must be non-`stopEdge`. -/
inductive PotentialImpact {V : Type} (G : ImpactGraph V) : V → V → Prop where
  | refl {u : V} : ¬ G.stopped u → PotentialImpact G u u
  | step {u w v : V} :
      G.unblockedTypedEdge u w → PotentialImpact G w v → PotentialImpact G u v

/-- `C_σ`: Confirmed impact along a full-prefix unblocked confirmed-edge path
    (`D-L6`, `L4-M1`). Every vertex (source, intermediates, target) must be
    non-stopped and every traversed edge must be non-`stopEdge`. -/
inductive ConfirmedImpact {V : Type} (G : ImpactGraph V) : V → V → Prop where
  | refl {u : V} : ¬ G.stopped u → ConfirmedImpact G u u
  | step {u w v : V} :
      G.unblockedConfirmedEdge u w → ConfirmedImpact G w v → ConfirmedImpact G u v

/-- Explicit typed path recording its full sequence of visited vertices `verts`
    (from source `u` through all intermediates to target `v`) and its full
    sequence of traversed directed edges `edges`. -/
inductive TypedPath {V : Type} (G : ImpactGraph V) :
    V → V → List V → List (V × V) → Prop where
  | refl (u : V) : TypedPath G u u [u] []
  | cons {u w v : V} {verts : List V} {edges : List (V × V)} :
      G.typedEdge u w →
      TypedPath G w v verts edges →
      TypedPath G u v (u :: verts) ((u, w) :: edges)

theorem TypedPath.head_mem {V : Type} {G : ImpactGraph V}
    {u v : V} {verts : List V} {edges : List (V × V)}
    (hPath : TypedPath G u v verts edges) : u ∈ verts := by
  cases hPath with
  | refl _ => exact List.mem_cons_self ..
  | cons _ _ => exact List.mem_cons_self ..

theorem TypedPath.last_mem {V : Type} {G : ImpactGraph V}
    {u v : V} {verts : List V} {edges : List (V × V)}
    (hPath : TypedPath G u v verts edges) : v ∈ verts := by
  induction hPath with
  | refl _ => exact List.mem_cons_self ..
  | cons _ _ ih => exact List.mem_cons_of_mem _ ih

/-- A typed path is full-prefix unblocked iff NO visited vertex (source,
    intermediate, or target) is vertex-stopped AND NO traversed edge is
    edge-stopped (`L4-M1`). -/
def UnblockedTypedPath {V : Type} (G : ImpactGraph V)
    (u v : V) (verts : List V) (edges : List (V × V)) : Prop :=
  TypedPath G u v verts edges ∧
  (∀ x, x ∈ verts → ¬ G.stopped x) ∧
  (∀ e, e ∈ edges → ¬ G.stopEdge e.1 e.2)

/-- Exact equivalence between `PotentialImpact G u v` and existence of a
    full-prefix unblocked typed path from `u` to `v`. -/
theorem potentialImpact_iff_exists_unblocked_path
    {V : Type} (G : ImpactGraph V) (u v : V) :
    PotentialImpact G u v ↔ ∃ verts edges, UnblockedTypedPath G u v verts edges := by
  constructor
  · intro hP
    induction hP with
    | refl hNotStop =>
        refine ⟨[_], [], TypedPath.refl _, ?_, ?_⟩
        · intro x hx
          simp at hx
          subst hx
          exact hNotStop
        · intro _ he
          exact False.elim (List.not_mem_nil he)
    | step hUnbEdge _ ih =>
        rcases hUnbEdge with ⟨hTyped, hNotStopU, _, hNotStopEdge⟩
        rcases ih with ⟨verts, edges, hPath, hVerts, hEdges⟩
        refine ⟨_ :: verts, (_, _) :: edges, TypedPath.cons hTyped hPath, ?_, ?_⟩
        · intro x hx
          rcases List.mem_cons.mp hx with rfl | hxRest
          · exact hNotStopU
          · exact hVerts x hxRest
        · intro e he
          rcases List.mem_cons.mp he with rfl | heRest
          · exact hNotStopEdge
          · exact hEdges e heRest
  · rintro ⟨verts, edges, hPath, hVerts, hEdges⟩
    induction hPath with
    | refl a =>
        exact PotentialImpact.refl (hVerts a (List.mem_cons_self ..))
    | cons hTyped hRest ih =>
        have hNotStopU : ¬ G.stopped _ := hVerts _ (List.mem_cons_self ..)
        have hNotStopW : ¬ G.stopped _ :=
          hVerts _ (List.mem_cons_of_mem _ (TypedPath.head_mem hRest))
        have hNotStopEdge : ¬ G.stopEdge _ _ := hEdges (_, _) (List.mem_cons_self ..)
        have hRestP : PotentialImpact G _ _ :=
          ih (fun x hx => hVerts x (List.mem_cons_of_mem _ hx))
             (fun e he => hEdges e (List.mem_cons_of_mem _ he))
        exact PotentialImpact.step ⟨hTyped, hNotStopU, hNotStopW, hNotStopEdge⟩ hRestP

/-- `D-L6` / `M5` (Unbounded): Confirmed impact is always a subset of potential impact:
    `∀ u v, C_σ u v → P_σ u v`. -/
theorem thm_confirmed_subset_potential
    {V : Type} (G : ImpactGraph V) :
    ∀ u v, ConfirmedImpact G u v → PotentialImpact G u v := by
  intro u v hC
  induction hC with
  | refl hNotStop =>
      exact PotentialImpact.refl hNotStop
  | step hUnb _ ih =>
      rcases hUnb with ⟨hConf, hu, hw, hEdge⟩
      exact PotentialImpact.step ⟨G.confirmed_sub_typed _ _ hConf, hu, hw, hEdge⟩ ih

/-- `M5` (Unbounded): Potential impact is always a subset of raw reachability:
    `∀ u v, P_σ u v → R_σ u v`. -/
theorem thm_potential_subset_reachable
    {V : Type} (G : ImpactGraph V) :
    ∀ u v, PotentialImpact G u v → Reachable G u v := by
  intro u v hP
  induction hP with
  | refl _ =>
      exact Reachable.refl _
  | step hUnb _ ih =>
      exact Reachable.step (G.typed_sub_edge _ _ hUnb.1) ih

/-- Graph transformation that adds a vertex `StopRule` to node `b`
    while keeping all edges and edge stops unchanged. -/
def ImpactGraph.withAdditionalStop {V : Type} (G : ImpactGraph V) (b : V) : ImpactGraph V where
  edge := G.edge
  typedEdge := G.typedEdge
  confirmedEdge := G.confirmedEdge
  stopped := fun x => G.stopped x ∨ x = b
  stopEdge := G.stopEdge
  typed_sub_edge := G.typed_sub_edge
  confirmed_sub_typed := G.confirmed_sub_typed

/-- Graph transformation that adds an edge `StopForClosure(a, b)`
    while keeping all edges and vertex stops unchanged (`L4-M1`). -/
def ImpactGraph.withAdditionalStopEdge {V : Type} (G : ImpactGraph V) (a b : V) : ImpactGraph V where
  edge := G.edge
  typedEdge := G.typedEdge
  confirmedEdge := G.confirmedEdge
  stopped := G.stopped
  stopEdge := fun x y => G.stopEdge x y ∨ (x = a ∧ y = b)
  typed_sub_edge := G.typed_sub_edge
  confirmed_sub_typed := G.confirmed_sub_typed

private theorem typedPath_withAdditionalStop
    {V : Type} (G : ImpactGraph V) (b u v : V)
    (verts : List V) (edges : List (V × V))
    (hPath : TypedPath G u v verts edges) :
    TypedPath (G.withAdditionalStop b) u v verts edges := by
  induction hPath with
  | refl a => exact TypedPath.refl a
  | cons hE _ ih => exact TypedPath.cons hE ih

private theorem typedPath_withAdditionalStopEdge
    {V : Type} (G : ImpactGraph V) (a b u v : V)
    (verts : List V) (edges : List (V × V))
    (hPath : TypedPath G u v verts edges) :
    TypedPath (G.withAdditionalStopEdge a b) u v verts edges := by
  induction hPath with
  | refl x => exact TypedPath.refl x
  | cons hE _ ih => exact TypedPath.cons hE ih

/-- `EXT-06` / `DIS-L1-001` (Unbounded, vertex stop): Parallel bypass preservation
    on arbitrary unbounded directed graphs. If an unblocked typed path from `u` to `v`
    avoids vertex `b` (`b ∉ verts`), adding a vertex stop at `b` does NOT eliminate
    `PotentialImpact (G.withAdditionalStop b) u v`. -/
theorem thm_parallel_bypass_preserved
    {V : Type} (G : ImpactGraph V) (b u v : V)
    (verts : List V) (edges : List (V × V))
    (hBypass : UnblockedTypedPath G u v verts edges)
    (hAvoidsB : b ∉ verts) :
    PotentialImpact (G.withAdditionalStop b) u v := by
  rw [potentialImpact_iff_exists_unblocked_path]
  refine ⟨verts, edges, typedPath_withAdditionalStop G b u v verts edges hBypass.1, ?_, hBypass.2.2⟩
  intro x hx hStop'
  rcases hStop' with hStop | hEq
  · exact hBypass.2.1 x hx hStop
  · subst hEq
    exact hAvoidsB hx

/-- `EXT-06` / `DIS-L1-001` (Unbounded, edge stop, `L4-M1`): Parallel bypass
    preservation under edge-level stop `StopForClosure(a, b)`. If an unblocked
    typed path from `u` to `v` avoids edge `(a, b)` (`(a, b) ∉ edges`), adding an
    edge stop on `(a, b)` does NOT eliminate `PotentialImpact`. -/
theorem thm_parallel_bypass_preserved_edge
    {V : Type} (G : ImpactGraph V) (a b u v : V)
    (verts : List V) (edges : List (V × V))
    (hBypass : UnblockedTypedPath G u v verts edges)
    (hAvoidsEdge : (a, b) ∉ edges) :
    PotentialImpact (G.withAdditionalStopEdge a b) u v := by
  rw [potentialImpact_iff_exists_unblocked_path]
  refine ⟨verts, edges, typedPath_withAdditionalStopEdge G a b u v verts edges hBypass.1, hBypass.2.1, ?_⟩
  intro e he hStopE'
  rcases hStopE' with hStopE | ⟨h1, h2⟩
  · exact hBypass.2.2 e he hStopE
  · cases e with
    | mk x y =>
        dsimp at h1 h2
        subst h1
        subst h2
        exact hAvoidsEdge he

/-- `DIS-L1-001` Full Vertex + Edge Cut-Set Completeness (Unbounded, `L4-M1`):
    If every typed path from `u` to `v` hits at least one stopped vertex
    (source, intermediate, or target) OR at least one stopped edge, then
    `¬ PotentialImpact G u v`. -/
theorem thm_cut_set_blocks_impact
    {V : Type} (G : ImpactGraph V) (u v : V)
    (hCut : ∀ verts edges, TypedPath G u v verts edges →
      (∃ x, x ∈ verts ∧ G.stopped x) ∨ (∃ e, e ∈ edges ∧ G.stopEdge e.1 e.2)) :
    ¬ PotentialImpact G u v := by
  intro hP
  rcases (potentialImpact_iff_exists_unblocked_path G u v).mp hP with ⟨verts, edges, hPath, hVerts, hEdges⟩
  rcases hCut verts edges hPath with ⟨x, hMem, hStop⟩ | ⟨e, hMem, hStopE⟩
  · exact hVerts x hMem hStop
  · exact hEdges e hMem hStopE

/-- `L4-M1` Endpoint Stop Blocking (Unbounded): If either the source vertex `u`
    or the target vertex `v` is stopped (`G.stopped u ∨ G.stopped v`), then
    BOTH `PotentialImpact G u v` and `ConfirmedImpact G u v` are blocked
    (including the reflexive case `u = v`). -/
theorem thm_stop_endpoint_blocks_propagation
    {V : Type} (G : ImpactGraph V) (u v : V)
    (hEndpointStopped : G.stopped u ∨ G.stopped v) :
    ¬ PotentialImpact G u v ∧ ¬ ConfirmedImpact G u v := by
  have hNotP : ¬ PotentialImpact G u v := by
    apply thm_cut_set_blocks_impact G u v
    intro verts edges hPath
    rcases hEndpointStopped with hStopU | hStopV
    · exact Or.inl ⟨u, TypedPath.head_mem hPath, hStopU⟩
    · exact Or.inl ⟨v, TypedPath.last_mem hPath, hStopV⟩
  exact ⟨hNotP, fun hC => hNotP (thm_confirmed_subset_potential G u v hC)⟩

/-- `L4-M1` Edge-Level Stop Blocking (Unbounded):
    1. A stopped edge `(a, b)` can NEVER appear in any `UnblockedTypedPath`;
    2. If every typed path from `u` to `v` traverses at least one stopped edge,
       then BOTH `PotentialImpact G u v` and `ConfirmedImpact G u v` are blocked. -/
theorem thm_stopped_edge_blocks_propagation
    {V : Type} (G : ImpactGraph V) (u v : V) :
    (∀ a b verts edges,
      UnblockedTypedPath G u v verts edges →
      G.stopEdge a b →
      (a, b) ∉ edges) ∧
    ((∀ verts edges, TypedPath G u v verts edges →
        ∃ e, e ∈ edges ∧ G.stopEdge e.1 e.2) →
      ¬ PotentialImpact G u v ∧ ¬ ConfirmedImpact G u v) := by
  constructor
  · intro a b verts edges hUnb hStopEdge hMem
    exact hUnb.2.2 (a, b) hMem hStopEdge
  · intro hAllEdgeCut
    have hNotP : ¬ PotentialImpact G u v :=
      thm_cut_set_blocks_impact G u v (fun verts edges hPath => Or.inr (hAllEdgeCut verts edges hPath))
    exact ⟨hNotP, fun hC => hNotP (thm_confirmed_subset_potential G u v hC)⟩

end UEOT
