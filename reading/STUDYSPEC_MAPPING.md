# Proposed field-to-StudySpec mapping (reading 0.1.0)

This is a reviewable mapping, **not an implemented compiler**. Basis: Biodes'
`inst/registry/study_spec.schema.json` (0.6.8), `R/local_agent.R`, `R/designs.R`,
`R/regression.R`, `R/intent_model.R`, and `docs/SUITE_INTEGRATION.md`; Simitall's
`R/suite_genetics.R` and `inst/suite/{mating_schemes,simulator_parameters}.tsv`.
The local Biodes checkout at preparation was `4d242c7`; existing runtime code and
registries have not been changed. Recheck these mappings at implementation time.

Paths below are relative to a selected `readings[].study`, unless indicated.
`Existing` means a destination exists, not that a converter has been written or
that every existing consumer honors the proposed semantics.

| Reading field | StudySpec destination / handling | Status and conditions |
|---|---|---|
| `request` | `goal`; sample-size request also `power.solve_for` | Existing but request categories differ; translate deliberately, preserve original request |
| `organisms[].name` | `organism`, `organisms` | Existing; primary organism must be resolved, never inferred from species aliases in text |
| `organisms[].role` | Retained reading provenance | Contract extension for host/pathogen/other roles |
| `setting` | `system` | Existing; validate a structured canonical ID against supported systems; unknown values need review |
| `study_type` | `study_type` | Existing supported IDs; open reading text may require clarification |
| `factors[].id` | Stable compiler ID-to-column/term map | New metadata; IDs themselves are not model terms |
| `factors[].name`, `levels`, `n_levels` | `factors[].name`, `.levels`, `.n_levels` | Existing; derive count from complete names when appropriate, with provenance; preserve unnamed levels as unknown |
| `factors[].levels_complete` | Compiler validation/provenance | New metadata; partial level lists cannot be treated as complete |
| `factors[].scale`, `unit` | Numeric values -> `factors[].values`, `.unit`; measurement kind retained | Reading scale means categorical/numeric; existing `.scale` means transformations such as log10, so **not a direct copy** |
| `factors[].role` | Randomized factors, `blocking_factors`, `analysis.covariates`, or grouping factors | Structural translation required; do not copy these four roles into the existing adjustment-role field |
| `factors[].applied_to`, `observed_on` | Unit allocation; potentially `.applied_to: main_plot` and nested model terms | Partial support; arbitrary unit references need a contract extension, not string substitution |
| `factors[].within_unit` | `repeated_factors`, within-unit layout/model structure | Existing repeated-measure fields; classify the stated relationship, not a factor-name word list |
| `units[].name`, `.role` | `experimental_unit`, `measurement_unit` | Existing flattened destinations only when a unique assignment is established |
| `units[].organism`, `.parent` | Unit hierarchy and provenance | Contract extension for general nesting; preserve hierarchy, do not discard it |
| `responses[].name`, `.type`, `.unit` | `primary_outcome.*`, `secondary_outcomes` | Existing; choosing the primary requires explicit selection/recorded policy; validate runtime-supported types |
| `responses[].primary` | Primary/secondary assignment | No automatic first-response rule in extraction |
| `responses[].measured_on`, `.stage` | Measurement-unit and stage metadata | Partial/new; retain timing and level of observation |
| `assays[].name` | `assays`, optionally `assay_kinds` | Existing registry IDs after validation; unknown assay is reported, not rerouted |
| `assays[].sample_unit`, `.stage` | Assay sampling metadata | Contract extension for explicit unit/stage references |
| `counts[kind=replicates]` | `design.reps` | Only compatible independent replication per randomized treatment combination; do not equate total or per-first-factor counts |
| `counts[kind=units]` | Allocation/unit-count inputs | No universal direct assignment to `design.reps`; one-group handling differs |
| `counts[kind=subsamples]` | `subsamples_per_unit` | Only a uniform per-unit count with the correct denominator |
| `counts[kind=locations,seasons]` | `design.locations`, `design.seasons` | Existing, when scope and stage agree |
| `counts[kind=blocks]` | Design-specific block count | No universal assignment to reps or block size; retain until design is resolved |
| `counts[kind=lines,founders]` | Population count inputs below | Must agree with duplicate population facts for the same stage |
| `counts[].unit`, `.scope`, `.per`, `.at_levels`, `.stage` | Allocation constraints and provenance | Extension where existing layout cannot preserve unequal counts or stage-specific allocation; never average counts |
| `population.mating` | `population.mating` | Existing for registered schemes; `inbreeding_unspecified`/`other` must remain unresolved |
| `population.starting_material` | Proposed population starting-material metadata | Extension required; essential before applying current selfing-after-F1 route |
| `population.parents`, `n_founders` | `population.parents` | Simitall accepts a name list or a count; use names when complete, count when unnamed; preserve partial names separately |
| `population.n_lines` | Genotype factor level count and ultimately layout genotype levels | No current direct `population.n_lines` consumer; must establish genetic-unit semantics and align final line IDs with layout |
| `population.generations`, `.generation_basis` | `population.generations` only after meaning is resolved | Existing fallback may interpret it as selfing cycles; do not pass a bare ambiguous number |
| `population.self_generations` | `population.self_generations` | Existing; first-choice source for Simitall `self_generations` |
| `population.backcross_generations` | `population.backcross_generations` | Existing |
| `population.filial_generation` | `population.filial_generation` | Existing; converting to selfing cycles requires known origin and derived provenance |
| `population.advancement` | Existing scheme's SSD/SIB setting where compatible | No direct general StudySpec advancement consumer; do not equate all selfing with SSD |
| `population.stage`, `stages[]` | Proposed ordered stage metadata | Extension; no automatic generation factor or repeated observation rows |
| `analysis.goals[].goal`, `.id`, `analysis.primary_goal` | `analysis.goals`, `.primary_goal` | Resolve goal-ID reference to supported goal; do not assume first entry is primary |
| `analysis.goals[].terms` | `analysis.goal_terms`, generated model-term mapping | Translate factor IDs and roles after design is known; adjustment terms excluded from tested contrast |
| `analysis.goals[].response`, `.comparison` | Goal-to-response and contrast metadata | Existing support is partial; preserve requested comparison rather than guessing reference/control |
| `power_inputs[].name`, `.amount` | Matching `power.*` inputs | Names are semantic: `target_power` must be reconciled with current `power.target`/schema `target_power`; do not silently alias inconsistent consumers |
| `power_inputs[].unit`, `.scope` | Effect scale and target-factor/response metadata | Must agree with the selected goal; no reparsing question text in future power calculation |
| `constraints[].name`, `.description` | `constraints` where faithfully representable; otherwise retained request | Typed numeric resource constraints need a future extension; no executable values extracted from description here |
| `missing` | Clarification requests / validation status | Translate pointers; do not use this list to fill defaults |
| `unsupported` | Capability notes and blocked downstream actions | Preserve request; do not simulate a substitute |
| top-level `readings`, `ambiguities` | `analysis.readings` | Existing app only toggles applied/measured factors; general alternatives require an adapter and UI work later |
| `source`, `schema_version`, every fact's evidence/status | Proposed reading/provenance record | Preserve verbatim input and resolved spans; never mislabel a default as “from text” |

## Future precedence and compilation boundary

Proposed order: validate reading -> user selects interpretation -> apply recorded
user fixes -> validate resulting structured study -> deterministic design/model/
power/layout calculations -> explicitly accepted defaults, with assumptions.
User corrections win, but cannot bypass structural or design checks. A correction
is sourced to the user edit rather than falsely attributed to the original text.

No compiler is supplied in this phase. In particular, the reading wrapper objects
must **not** be written straight into current StudySpec fields. There is no change
to `studyforge_ask(fix=...)`, current defaults, analysis.readings or app behavior.

Before a future integration, test that the selected scheme reaches Simitall, its
line IDs match the layout, its generation counts preserve meaning, and its
synthetic founders are labelled synthetic. The current selfing route must not
silently invent an F1 for an unspecified starting population. The bridge may
need an explicit capability refusal or a separately reviewed extension, while
continuing to reuse Simitall's breeding implementation.
