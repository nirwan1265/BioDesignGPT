#' Explain what counts as a replicate, from the user's own answers
#'
#' The statistical rules for replication, applied to what the user says about their study: which thing each
#' treatment is applied to on its own, how many of those per group, whether several things are measured or pooled
#' inside it, whether several of them are pooled together, and whether the same one is measured more than once.
#' No words are interpreted: the answers are taken as given and the rules decide the independent n, the unit the
#' analysis uses, and a plain explanation that teaches why. The returned `fix` writes those answers into a study
#' spec through [studyforge_ask()]'s `fix` argument.
#'
#' @param unit What each treatment is applied to on its own (for example "pot", "cage", "mouse", "chamber").
#' @param n_per_group How many of those each treatment group has.
#' @param sampling One of `"whole"` (one measurement per unit), `"subsamples"` (several things measured inside each
#'   unit), `"pool_within"` (several things inside each unit pooled into one sample) or `"pool_across"` (several
#'   units pooled together into one sample).
#' @param k Number of things measured or pooled inside each unit, or number of units per pool for `"pool_across"`.
#' @param inner What is measured or pooled inside the unit, as the user writes it (for example "plants", "leaves").
#' @param repeated `TRUE` when the same unit is measured more than once (over time, stages, before and after).
#' @param times How many times each unit is measured when `repeated`.
#' @param repeated_factor Name of the factor that the repeated measurements follow (for example "time"), if any.
#' @return A list: `n_independent` (replicates per group the analysis can use), `analysis_unit`, `lines` (the
#'   explanation, one sentence per element), `warnings` and `fix` (spec paths and values).
#' @export
#' @examples
#' explain_replication("chamber", 2, sampling = "subsamples", k = 20, inner = "plants")
#' explain_replication("pot", 12, sampling = "pool_across", k = 3)
explain_replication <- function(unit, n_per_group, sampling = c("whole", "subsamples", "pool_within", "pool_across"),
                                k = 1, inner = NULL, repeated = FALSE, times = 1, repeated_factor = NULL) {
  sampling <- match.arg(sampling)
  unit <- trimws(as.character(unit %||% ""))
  if (!nzchar(unit)) stop("say what each treatment is applied to (the unit)")
  n <- suppressWarnings(as.integer(n_per_group))
  if (is.na(n) || n < 1) stop("the number per group must be a whole number of at least 1")
  k <- suppressWarnings(as.integer(k)); if (is.na(k) || k < 1) k <- 1L
  times <- suppressWarnings(as.integer(times)); if (is.na(times) || times < 1) times <- 1L
  inner <- trimws(as.character(inner %||% "")); if (!nzchar(inner)) inner <- "samples"

  lines <- sprintf("Your replicate is the %s: it is what each treatment is applied to on its own. With %d per group (each one a %s), n = %d per group.",
                   unit, n, unit, n)
  warnings <- character()
  n_ind <- n
  analysis_unit <- unit
  fix <- list(experimental_unit = unit, design.reps = n, subsamples_per_unit = 1L, measurement_unit = unit)

  if (sampling == "subsamples" && k > 1) {
    lines <- c(lines, sprintf(paste("Measuring %d %s inside each %s does not add replicates: n stays %d. The %d measurements are",
                                    "averaged per %s, or %s goes in the model as a random effect. More %s per %s make each %s's",
                                    "value more precise; more %s units give more power."),
                              k, inner, unit, n, k, unit, unit, inner, unit, unit, unit))
    fix$subsamples_per_unit <- k
    fix$measurement_unit <- inner
  } else if (sampling == "pool_within" && k > 1) {
    lines <- c(lines, sprintf(paste("Pooling %d %s from each %s into one sample gives one sample per %s: n stays %d. Pooling evens",
                                    "out variation inside a %s but does not add replicates."), k, inner, unit, unit, n, unit))
    fix$measurement_unit <- sprintf("pooled %s (%d per %s)", inner, k, unit)
  } else if (sampling == "pool_across" && k > 1) {
    pools <- n %/% k
    lines <- c(lines, sprintf(paste("Pooling %d %s units into one sample leaves %d sample%s per group, so n = %d, not %d: once they",
                                    "are pooled, the %s units inside a pool can no longer be told apart. A pool counts as one",
                                    "replicate only if its %s units were treated independently of the other pools."),
                              k, unit, pools, if (pools == 1) "" else "s", pools, n, unit, unit))
    if (n %% k) warnings <- c(warnings, sprintf("%d per group does not divide into pools of %d; %d %s unit%s would be left over.",
                                                n, k, n %% k, unit, if (n %% k == 1) "" else "s"))
    n_ind <- pools
    analysis_unit <- sprintf("pool of %d %s", k, unit)
    fix$experimental_unit <- analysis_unit
    fix$design.reps <- pools
    fix$measurement_unit <- analysis_unit
  }

  if (isTRUE(repeated) && times > 1) {
    lines <- c(lines, sprintf(paste("Measuring each %s %d times does not multiply n: you still have %d per group, each measured %d",
                                    "times. The analysis keeps %s as a random effect (repeated measures), so change%s is tested",
                                    "within each %s."), unit, times, n_ind, times, unit,
                              if (!is.null(repeated_factor) && nzchar(repeated_factor)) paste0(" over ", repeated_factor) else "", unit))
    fix$repeated_factors <- if (!is.null(repeated_factor) && nzchar(repeated_factor)) list(repeated_factor) else list()
  } else if (identical(repeated, FALSE)) {
    fix$repeated_factors <- list()
  }

  if (n_ind < 2) {
    warnings <- c(warnings, sprintf(paste("With %d independent %s per group there is no replication: a difference between groups cannot",
                                          "be told apart from a difference between individual %s units."), n_ind, analysis_unit, unit))
  } else if (n_ind < 3) {
    warnings <- c(warnings, sprintf("With only %d per group the estimate of variation is very rough; aim for at least 3 and size it with the power section.", n_ind))
  }
  list(n_independent = n_ind, analysis_unit = analysis_unit, lines = lines, warnings = warnings, fix = fix)
}
