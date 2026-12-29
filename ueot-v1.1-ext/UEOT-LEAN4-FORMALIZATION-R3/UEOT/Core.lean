/-!
# UEOT Core Algebraic Types & EXT-01 / EXT-02 Unbounded Formalization (R3)

Unbounded formalization of the `UEOT-V1.1-EXT` candidate core types,
representation class disjointness (`EXT-01`), actor authority records (`L4-L4`),
three-constructor assertion lifecycle (`L4-R2-L1`), and cross-object CAE replay
prevention (`EXT-02`), using only the Lean 4.37.0 standard library.

R3 upgrade (`L4-R2-L1`):
- `AssertionStatus` is extended from two constructors (`active | superseded`) to
  three constructors (`active | superseded | deleted`) so that historical
  queryability (`active` or `superseded`, strictly excluding `deleted`) is a
  genuine non-vacuous property rather than a two-constructor tautology equivalent
  to `deleted = false`.

Honesty boundary (`L4-L3`):
- `EXT-01` disjointness is enforced directly at the Lean type-system level via
  constructor disjointness of the inductive sum type `RepClass`, rather than as
  an independently falsifiable first-order predicate set.

Governance redlines:
- `UEOT-V1.0 = READ_ONLY`
- `UEOT-V1.1-EXT` candidate mathematical formalization only
- `Industrial Validation = NOT_RUN`, `CL-010a/b = UNPROVEN`
-/

namespace UEOT

/-- Three mutually disjoint engineering representation classes (`EXT-01`). -/
inductive RepClass where
  | rep2D
  | rep3D
  | repCAE
  deriving DecidableEq, Repr

/-- Four strictly separated engineering value roles. -/
inductive ValueRole where
  | required
  | design
  | calculated
  | tested
  deriving DecidableEq, Repr

/-- Actor authority categories for governance sign-off (`AX-07`, `AX-12`, `EXT-05`, `EXT-07`). -/
inductive ActorType where
  | humanGoverned
  | aiAssistant
  | caeTool
  | externalSystem
  deriving DecidableEq, Repr

/-- Actor record pairing an arbitrary identity type `ActorId` with its governance
    authority classification (`L4-L4`, `EXT-05`, `EXT-07`). -/
structure ActorRecord (ActorId : Type) where
  actorId : ActorId
  actorType : ActorType
  deriving DecidableEq, Repr

/-- Strong Kleene three-valued logic (`T` = True, `F` = False, `U` = Unknown). -/
inductive Kleene3 where
  | T
  | F
  | U
  deriving DecidableEq, Repr

/-- Three-constructor assertion lifecycle status (`AX-09`, `L4-R2-L1`):
    distinguishes `active`, preserved historical `superseded`, and physically
    `deleted` states so that `historicallyQueryable` is non-degenerate. -/
inductive AssertionStatus where
  | active
  | superseded
  | deleted
  deriving DecidableEq, Repr

/-- Half-open bitemporal valid-time interval `[tFrom, tTo)` with `tFrom < tTo`. -/
structure HalfOpenInterval where
  tFrom : Int
  tTo : Int
  valid_bounds : tFrom < tTo
  deriving Repr

namespace HalfOpenInterval

/-- Membership of timestamp `t` in the half-open interval `[tFrom, tTo)`. -/
def contains (iv : HalfOpenInterval) (t : Int) : Prop :=
  iv.tFrom ≤ t ∧ t < iv.tTo

/-- Two half-open intervals `[a1, b1)` and `[a2, b2)` overlap iff `a1 < b2 ∧ a2 < b1`. -/
def overlaps (a b : HalfOpenInterval) : Prop :=
  a.tFrom < b.tTo ∧ b.tFrom < a.tTo

theorem overlaps_symm (a b : HalfOpenInterval) :
    a.overlaps b ↔ b.overlaps a := by
  constructor <;> intro ⟨h1, h2⟩ <;> exact ⟨h2, h1⟩

theorem overlaps_of_common_point (a b : HalfOpenInterval) (t : Int)
    (ha : a.contains t) (hb : b.contains t) : a.overlaps b := by
  exact ⟨Int.lt_of_le_of_lt ha.1 hb.2, Int.lt_of_le_of_lt hb.1 ha.2⟩

end HalfOpenInterval

/-- Unbounded representation record parameterized over arbitrary `UEO`, `Rep`, `Cfg`. -/
structure Representation (UEO Rep Cfg : Type) where
  repId : Rep
  repClass : RepClass
  anchorUeo : UEO
  cfg : Cfg
  deriving Repr

/-- Unbounded CAE analysis package metadata (`EXT-02`, `EXT-04`). -/
structure CAEPackageCore (UEO Rep Cfg Hash : Type) where
  pkgUeo : UEO
  repCae : Rep
  targetCfg : Cfg
  inputSnapHash : Hash
  deriving Repr

/-- Unbounded qualified assertion core metadata. -/
structure AssertionCore (UEO Actor PropKey Val Cfg : Type) where
  subjectUeo : UEO
  prop : PropKey
  val : Val
  role : ValueRole
  cfg : Cfg
  holder : Actor
  status : AssertionStatus
  deriving Repr

/-- `EXT-01` (Type-system encoding): For any representation type `Rep` and any
    classification function `classOf : Rep → RepClass`, all three pairwise overlaps
    (`2D ∧ 3D`, `3D ∧ CAE`, `2D ∧ CAE`) are impossible by constructor disjointness
    of the inductive sum type `RepClass` (`L4-L3`). -/
theorem thm_ext01_rep_class_disjoint
    {Rep : Type} (classOf : Rep → RepClass) (r : Rep) :
    ¬ (classOf r = RepClass.rep2D ∧ classOf r = RepClass.rep3D) ∧
    ¬ (classOf r = RepClass.rep3D ∧ classOf r = RepClass.repCAE) ∧
    ¬ (classOf r = RepClass.rep2D ∧ classOf r = RepClass.repCAE) := by
  refine ⟨?_, ?_, ?_⟩
  · rintro ⟨h1, h2⟩; rw [h1] at h2; cases h2
  · rintro ⟨h1, h2⟩; rw [h1] at h2; cases h2
  · rintro ⟨h1, h2⟩; rw [h1] at h2; cases h2

/-- `EXT-01` corollary directly on `Representation` records over arbitrary types. -/
theorem thm_ext01_representation_record_disjoint
    {UEO Rep Cfg : Type} (rec : Representation UEO Rep Cfg) :
    ¬ (rec.repClass = RepClass.rep2D ∧ rec.repClass = RepClass.rep3D) ∧
    ¬ (rec.repClass = RepClass.rep3D ∧ rec.repClass = RepClass.repCAE) ∧
    ¬ (rec.repClass = RepClass.rep2D ∧ rec.repClass = RepClass.repCAE) :=
  thm_ext01_rep_class_disjoint (fun _ : Unit => rec.repClass) ()

/-- `EXT-02` Cross-object identity binding constraint for CAE promotion:
    a promoted `Calculated` assertion must share the exact same UEO as the
    CAE package and the anchor UEO of its `repCAE` representation. -/
def ValidCAEPromotionBinding
    {UEO Rep Cfg Actor PropKey Val Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (pkg : CAEPackageCore UEO Rep Cfg Hash)
    (asn : AssertionCore UEO Actor PropKey Val Cfg) : Prop :=
  asn.role = ValueRole.calculated ∧
  classOf pkg.repCae = RepClass.repCAE ∧
  pkg.pkgUeo = anchorOf pkg.repCae ∧
  asn.subjectUeo = anchorOf pkg.repCae

/-- `EXT-02` (Unbounded): Cross-object CAE replay is impossible.
    If the assertion subject differs from the CAE representation's anchored UEO,
    or the package UEO differs from the anchor, or the representation is not `repCAE`,
    then no valid CAE promotion binding exists. -/
theorem thm_ext02_no_cross_object_replay
    {UEO Rep Cfg Actor PropKey Val Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (pkg : CAEPackageCore UEO Rep Cfg Hash)
    (asn : AssertionCore UEO Actor PropKey Val Cfg)
    (h_mismatch :
      asn.subjectUeo ≠ anchorOf pkg.repCae ∨
      pkg.pkgUeo ≠ anchorOf pkg.repCae ∨
      classOf pkg.repCae ≠ RepClass.repCAE) :
    ¬ ValidCAEPromotionBinding anchorOf classOf pkg asn := by
  intro hvalid
  rcases hvalid with ⟨_, hClass, hPkg, hSubj⟩
  rcases h_mismatch with h1 | h2 | h3
  · exact h1 hSubj
  · exact h2 hPkg
  · exact h3 hClass

/-- `EXT-02` direct consequence: any valid CAE promotion forces `asn.subjectUeo = pkg.pkgUeo`. -/
theorem thm_ext02_promoted_subject_matches_package
    {UEO Rep Cfg Actor PropKey Val Hash : Type}
    (anchorOf : Rep → UEO)
    (classOf : Rep → RepClass)
    (pkg : CAEPackageCore UEO Rep Cfg Hash)
    (asn : AssertionCore UEO Actor PropKey Val Cfg)
    (hvalid : ValidCAEPromotionBinding anchorOf classOf pkg asn) :
    asn.subjectUeo = pkg.pkgUeo := by
  rcases hvalid with ⟨_, _, hPkg, hSubj⟩
  exact hSubj.trans hPkg.symm

end UEOT
