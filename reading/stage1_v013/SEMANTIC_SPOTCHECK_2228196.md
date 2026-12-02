# Stage-one 0.2 job 2228196: independent spot-check

This reads the six saved `dev` questions and raw outputs. It is a technical
assessment, **not** Nirwan's formal owner-meaning review. No saved score or
human-review template is changed.

Commit `4557383` separately records Claude's delegated AI review: 4/6 meanings
accepted, with `pq_0261` and `pq_1446` also hard-error-free. Its reviewer
field states that it is not an owner review. This spot-check notes additional
concerns without changing Claude's decisions.

- `pq_0260`: flask and cell nesting, infection and both assays are present.
  The unknown requested flask count is invented as zero, and `treatment` is
  cited although that word is absent. The label is not usable as written.
- `pq_0261`: the 283-genotype total and question about trees and years are
  present. The answer calls `genotype` the experimental unit and puts trees
  inside it as observation units. A genotype is an identity/group; the tree is
  the physical replicate. This distinction needs owner review even though
  the answer has no validator hard error.
- `pq_0318`: the stage contrast and assay are present, but no unit or request
  is recorded; `observed_on` points to an undeclared `samples` unit.
- `pq_1251`: the grouping factor is present, but rapid/normal/sluggish are not
  listed as its three named levels, and the unknown rat count is zero.
- `pq_1446`: the genotype-by-surgery contrast and mice are present. Whether
  genotype should be `grouping` rather than `applied`, and how treatment is
  assigned, need owner review. There is no validator hard error.
- `pq_1532`: one depot factor is split into duplicate factors; depot is
  completely confounded with animal because the two depots come from
  different steers. The answer does not record that limitation.

These examples show that a hard-error-free answer may still be wrong about
experimental units, factors or confounding. The proposed feedback step only
addresses validator-visible errors. The fresh six-case owner meaning bar is
therefore essential; neither a 2/6 mechanical score nor an estimated 4/6
meaning score is a formal acceptance.
