# Study reading status — 2026-12-03

**Decision:** Pause teacher labelling and student training. Do not build or integrate the proposed structural reader. The existing r3 intent model, Biodes rules and the user-confirmed replicate panel remain the app path; the panel's user answers, rather than teacher unit labels, determine the replicate explanation. No new GPU run or bulk paper labelling is authorized. The owner's separately held fresh human test has not been opened.

## Gates and observed outcomes

| Check (saved job) | Result | Decision |
| --- | --- | --- |
| Full reading, 0.1.2 decoder (`2174509`) | Enforcement failed before generation; 0.1.3 projection addressed the decoder mismatch | No teacher result from this job |
| Full reading prep2 (`2182158`), prep3 (`2188328`), prep4 (`2193493`) | 0/2, 0/6, 0/6 canonically valid, respectively | Full-output route stopped; prep4 triggered the smaller first-stage reading |
| First-stage 32B (`2200530`), paired 72B comparison (`2226170`) | 0/6 canonical on the same six questions for each | 72B was retained as a candidate because its semantic reading improved; neither result passed the mechanical gate |
| Stage-one 0.2 fresh (`2228196`) | 2/6 hard-error-free; 4/6 meaning accepted | Joint bar missed |
| Stage-one 0.3 fresh (`2229724`) | 5/6 hard-error-free after one retry; 3/6 meaning accepted (bars 5/6 and 4/6) | Meaning bar missed |
| Stage-one 0.4 fresh (`2234088`) | 2/6 hard-error-free; 4/6 meaning accepted (same bars) | Validation bar missed |
| Stage-one 0.5 fresh (`2234353`) | 8/12 hard-error-free after retry; 6/12 meaning accepted (bars 10/12 and 8/12) | Both bars missed; the predeclared owner rule sent meaning ≥6/12 to a 60-question pilot |
| Stage-one 0.5 pilot (`2243813`) | 24/60 first-pass, 50/60 final validator-passing; 11/15 sampled kept labels meaning-correct, Wilson 95% 0.48–0.89 (gate 12/15) | **No bulk labelling or training** |
| Structural extraction feasibility (`2272677`) | 18/24 first-pass, 23/24 final mechanically valid; 10/24 meaning-correct, **9/24 both mechanically and meaning-correct** (bar 21/24); 2 invented relations among 12 challenges (bar zero) | **Failed both predeclared bars; no structural reader** |

The meaning calls above are **delegated AI reviews**, labelled as such in the saved review files, not owner biology sign-off. Mechanical validity checks JSON, evidence and links; it does not establish correct experimental meaning. The structural failures repeatedly confused biological replicates with pooling or nesting, treated time courses or assay pairs as repeated sampling, or omitted factors/levels. Saved scores are not retroactively changed.

## Frozen and reusable

- [Stage-one 0.5](stage1_v015/README.md), its [60-question pilot](pilot_stage1_v015/README.md), and the [test-only structural extraction harness](unit_structure_feasibility/README.md): schemas, prompts, synthetic examples, SHA-256 selections, validators, XGrammar gates, one-feedback-attempt protocol, token checks, attributed review tools and raw attempts. Do not edit frozen input files or use these development questions as fresh tests.
- [Pilot run and delegated review](../reading_runs/reading_pilot_stage1_0.5_2243813/) and [structural run and delegated review](../reading_runs/reading_unit_structure_feasibility_1_2272677/) preserve the observed results. An earlier structural job `2256820` is a saved run, not an additional independent evaluation.
- [Corpus screening](../training/corpus/README.md) has 33,449 **candidate** papers from 41,950 screened (8,416 screened out; 85 invalid outputs), with its [summary](../corpus_runs/candidates_v1/summary.json). These are paper candidates, **not correct study-reading labels**. Deduplicate and exclude prior development/test papers before any future labelling proposal.
- The deployed r3 goal reader is a separate component. Biodes `explain_replication()` (`df66fe7`) and BioCore's replicate panel (`576584e`) provide the current user-confirmed path; this status does not assert a new deployment.

## If a stronger open teacher becomes available

1. Select and pin a licensed model and revision. Verify that its quantization, context and memory fit one available 96 GB GPU under the offline vLLM setup; cache weights on the login node. Record the model, tokenizer, licence, decoding mode and hardware. Do not replace frozen 72B results.
2. Make a **new versioned copy** of the relevant extraction harness and synthetic examples. Set its teacher/revision and model-specific load options, then regenerate its input-hash manifest. Keep the previous schemas, prompts, selections, outputs and review decisions unchanged. Run its synthetic tests, token gate and schema-enforcement gate before generation.
3. Before inference, pin unused `dev`/`dev2` questions from distinct papers with prompt/source hashes and predeclared mechanical and meaning bars. Exclude every question and paper used in earlier development, the 60-question pilot and the structural test; never read the protected test splits or the owner's hidden test. Saved questions may support a **paired diagnostic comparison only**, not a fresh generalization claim.
4. Run the new folder's tests locally, then on the cluster submit **its** versioned job from the BioDesignGPT root (the owner runs `sbatch`):

   ```bash
   python -m unittest discover -s reading/<new_version>/tests -v
   git pull --ff-only
   mkdir -p logs
   sbatch reading/<new_version>/prepare.slurm
   ```

   Replace `<new_version>` with the committed folder built in step 2. Its outputs must include the new version and SLURM job ID and use exclusive creation. Copy the entire run folder and both logs back to the Mac; commit results separately. Do not submit the frozen 0.5 or feasibility scripts as if they tested a different teacher.
5. Run the new version's attributed review scorer on **every** final answer:

   ```bash
   python reading/<new_version>/review.py --run-dir <copied_run_folder> --job-id <SLURM_JOB_ID> --decisions <filled_review.json> --review-id review1
   ```

   Report first-pass and after-feedback validity separately, pending items, full semantic accuracy and invented relations. Seek an owner decision before any student training or app integration. Questions gathered through **Report a problem** should be kept as independent real-user evaluation material, not prompt-tuning examples.

A future model choice and new versioned run script are required before there can be a literal `sbatch` command for that model. This document records the rerun sequence; it does not schedule one.
