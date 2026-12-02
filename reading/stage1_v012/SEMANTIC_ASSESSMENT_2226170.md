# Independent reading of 72B job 2226170

This is a technical spot-check against the six saved `dev` question texts and
raw answers. It is **not** the named owner's formal human semantic review and
does not create training labels or alter either teacher's saved score.

| ID | What improved | Remaining meaning concern |
| --- | --- | --- |
| `pq_0842` | Rootstocks, iron, nitrate ratio and pot/plant hierarchy appear. | `ratio 1`/`ratio 2` are invented identities; biological replicates are made an experimental unit; treatment allocation is unspecified. |
| `pq_0861` | Vaccine, separate room and two birds per group appear. | The explicit question is kept under `missing`, while `request` names the vaccination rather than the concern about small n and room confounding. |
| `pq_0910` | The 39-genotype panel, 15 seeds each, two salinity conditions and four gardens appear. | Genotype identities are unknown and the repeated `saline` quote is ambiguous. Those must remain unresolved. |
| `pq_1057` | FSH/PBS and three replicates appear. | `treatment` is an invented quote; the fixed 24-hour exposure is made an applied time factor; granulosa cells are recorded as the response rather than the sampled material. |
| `pq_1082` | Piglets are the assignment unit and litter is blocking. | The applied weaning factor also has `observed_on`, and the unanswered piglet count is written as zero. |
| `pq_1185` | GWAS, accessions, plots, location blocking and replication question appear. | `location 1` and `location 2` are invented level identities; only the count of locations is stated. |

The 72B output reads several core relationships better than the 32B output,
but 4–5 fully accepted meanings should **not** be assumed from this spot-check.
The owner's six decisions, including whether a partial reading counts as
semantically accepted under the predeclared bar, remain pending. The new
contract specifically avoids generating unnamed level identities; it does
not cure other interpretation errors by itself.
