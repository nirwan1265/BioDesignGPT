#' Generate a randomized design layout
#'
#' Thin, standardized wrapper over agricolae. Every design returns a data.frame
#' with at least `plot`, `rep`, `block`, `treatment`, so downstream code
#' (power, metadata templates) never depends on agricolae's column naming.
#'
#' @param design One of "crd", "rcbd", "alpha", "split", "factorial", "augmented".
#' @param treatments Character vector of treatments (genotypes). For "split",
#'   these are the whole-plot levels; for "augmented", the new entries.
#' @param reps Replicates (blocks for rcbd/split/factorial/augmented).
#' @param block_size Incomplete block size k (alpha only).
#' @param treatments2 Subplot levels (split only).
#' @param factor_levels Named list of factor levels (factorial only),
#'   e.g. list(water = c("WW","WS"), genotype = c("A","B","C")).
#' @param checks Check entries (augmented only).
#' @param seed Randomization seed (recorded in the output).
#' @export
make_design <- function(design = c("crd", "rcbd", "alpha", "split", "factorial", "factorial_crd", "augmented"),
                        treatments = NULL, reps, block_size = NULL, treatments2 = NULL,
                        factor_levels = NULL, checks = NULL, seed = 42) {
  # agricolae's design functions set the session to the Super-Duper generator; put the caller's generator and
  # stream back afterwards so later draws (simulations, resampling) are not changed by building a layout
  old_kind <- RNGkind()
  old_seed <- if (exists(".Random.seed", envir = globalenv(), inherits = FALSE)) get(".Random.seed", envir = globalenv()) else NULL
  on.exit({
    RNGkind(old_kind[1], old_kind[2], old_kind[3])
    if (is.null(old_seed)) { if (exists(".Random.seed", envir = globalenv(), inherits = FALSE)) rm(".Random.seed", envir = globalenv()) }
    else assign(".Random.seed", old_seed, envir = globalenv())
  }, add = TRUE)
  design <- match.arg(design)
  quiet <- function(expr) {
    out <- NULL
    utils::capture.output(out <- expr)
    out
  }

  book <- switch(design,
    crd = {
      b <- agricolae::design.crd(treatments, r = reps, seed = seed)$book
      data.frame(plot = b$plots, rep = b$r, block = 1L, treatment = b[[3]])
    },
    rcbd = {
      b <- agricolae::design.rcbd(treatments, r = reps, seed = seed)$book
      data.frame(plot = b$plots, rep = b$block, block = b$block, treatment = b[[3]])
    },
    alpha = {
      if (is.null(block_size)) stop("alpha design needs block_size.", call. = FALSE)
      n <- length(treatments)
      if (n %% block_size != 0) {
        stop(sprintf("alpha: %d treatments not divisible by block_size %d. Try block_size in {%s}.",
                     n, block_size, paste(.divisors(n), collapse = ", ")), call. = FALSE)
      }
      res <- quiet(agricolae::design.alpha(treatments, k = block_size, r = reps, seed = seed))
      if (!is.list(res) || is.null(res$book)) {
        stop(sprintf(paste0("agricolae could not build an alpha design for %d entries, k = %d, r = %d ",
                            "(it needs s = n/k >= k for r = 2, and stricter conditions for more reps)."),
                     n, block_size, reps), call. = FALSE)
      }
      b <- res$book
      data.frame(plot = b$plots, rep = b$replication, block = b$block,
                 col = b$cols, treatment = b[[4]])
    },
    split = {
      if (is.null(treatments2)) stop("split design needs treatments2 (subplot levels).", call. = FALSE)
      b <- agricolae::design.split(treatments, treatments2, r = reps,
                                   design = "rcbd", seed = seed)$book
      data.frame(plot = b$plots, subplot = b$splots, rep = b$block, block = b$block,
                 main = b[[4]], sub = b[[5]],
                 treatment = paste(b[[4]], b[[5]], sep = ":"),
                 treatment_combination = paste(b[[4]], b[[5]], sep = ":"))
    },
    factorial_crd = {
      if (is.null(factor_levels) || is.null(names(factor_levels))) stop("factorial design needs a named list factor_levels.", call. = FALSE)
      b <- agricolae::design.ab(lengths(factor_levels), r = reps, design = "crd", seed = seed)$book
      out <- data.frame(plot = b$plots, rep = b$r)
      for (i in seq_along(factor_levels)) out[[names(factor_levels)[i]]] <- factor_levels[[i]][as.integer(b[[2 + i]])]
      out$treatment_combination <- do.call(paste, c(out[names(factor_levels)], sep = ":"))
      if (!"treatment" %in% names(factor_levels)) out$treatment <- out$treatment_combination
      out
    },
    factorial = {
      if (is.null(factor_levels) || is.null(names(factor_levels))) {
        stop("factorial design needs a named list factor_levels.", call. = FALSE)
      }
      b <- agricolae::design.ab(lengths(factor_levels), r = reps,
                                design = "rcbd", seed = seed)$book
      out <- data.frame(plot = b$plots, rep = b$block, block = b$block)
      for (i in seq_along(factor_levels)) {
        out[[names(factor_levels)[i]]] <- factor_levels[[i]][as.integer(b[[2 + i]])]
      }
      # the joined levels go to treatment_combination; treatment holds them too unless a factor is itself
      # called treatment, whose own column must not be overwritten
      out$treatment_combination <- do.call(paste, c(out[names(factor_levels)], sep = ":"))
      if (!"treatment" %in% names(factor_levels)) out$treatment <- out$treatment_combination
      out
    },
    augmented = {
      if (is.null(checks)) stop("augmented design needs checks.", call. = FALSE)
      b <- agricolae::design.dau(checks, treatments, r = reps, seed = seed)$book
      data.frame(plot = b$plots, rep = b$block, block = b$block, treatment = b$trt,
                 is_check = b$trt %in% checks)
    }
  )
  book$treatment <- as.character(book$treatment)
  attr(book, "design") <- design
  attr(book, "seed") <- seed
  book
}

.divisors <- function(n) {
  d <- seq_len(n)
  d[n %% d == 0 & d > 1 & d < n]
}

#' Write the design package to disk
#'
#' @param book Output of make_design().
#' @param spec StudySpec list (see new_spec()).
#' @param outdir Output directory.
#' @param audit Optional unit_audit() result.
#' @param power Optional power result or sensitivity data.frame.
#' @return Character vector of written file paths.
#' @export
write_design_package <- function(book, spec, outdir = "studyforge_run",
                                 audit = NULL, power = NULL) {
  dir.create(outdir, showWarnings = FALSE, recursive = TRUE)
  paths <- character()
  layout <- file.path(outdir, "field_layout.csv")
  utils::write.csv(book, layout, row.names = FALSE)
  # a selfing scheme: the generation-by-generation plan that makes the lines in the layout
  pp <- population_plan(spec)
  if (!is.null(pp)) utils::write.csv(pp, file.path(outdir, "population_plan.csv"), row.names = FALSE)
  paths <- c(paths, layout)

  meta <- book
  # a time to event is recorded on every subsample (each seed has its own germination time): one row per subsample,
  # numbered within its unit; the unit is the cluster (analysis.survival.cluster)
  nsub <- suppressWarnings(as.integer(spec$subsamples_per_unit %||% 1))
  if (identical(spec$primary_outcome$type, "survival") && !is.na(nsub) && nsub > 1) {
    meta <- meta[rep(seq_len(nrow(meta)), each = nsub), , drop = FALSE]
    meta$subsample <- rep(seq_len(nsub), times = nrow(book)); rownames(meta) <- NULL
  }
  meta$sample_id <- sprintf("SF_%s_%04d", attr(book, "design") %||% "x", seq_len(nrow(meta)))
  meta$date_measured <- NA
  meta$primary_outcome <- NA
  # secondary outcomes (correlation): one column each, named in secondary_outcomes[].column
  for (so in spec$secondary_outcomes %||% list()) if (nzchar(so$column %||% "")) meta[[so$column]] <- NA
  # covariates: one blank column each (measured per unit; not part of the randomized layout)
  for (cv in spec$analysis$covariates %||% list()) if (nzchar(cv$column %||% "") && is.null(meta[[cv$column]])) meta[[cv$column]] <- NA
  meta$notes <- NA
  mpath <- file.path(outdir, "sample_metadata_template.tsv")
  utils::write.table(meta, mpath, sep = "\t", row.names = FALSE, quote = FALSE, na = "")
  paths <- c(paths, mpath)

  spec$design$randomization_seed <- attr(book, "seed")
  spec$design$chosen <- attr(book, "design")
  # the analysis model that matches the chosen design (design_catalog.json), so Bioana and Simitall read it
  # from the spec instead of looking it up; y is the primary outcome, terms are the layout's columns
  cat_d <- Filter(function(d) identical(d$id, spec$design$chosen), load_registry("design_catalog")$designs)
  if (length(cat_d)) {
    spec$analysis$model <- cat_d[[1]]$model
    if (!is.null(cat_d[[1]]$analysis_note)) spec$analysis$note <- cat_d[[1]]$analysis_note
    spec$analysis$terms <- .sf_model_terms(spec, book, cat_d[[1]]$model)
    # the same units measured at every level of an occasion factor: the unit is a random effect, whatever the layout
    rep_f <- unlist(spec$repeated_factors)
    if (isTRUE(spec$analysis$terms$paired))
      spec$analysis$note <- paste(c(spec$analysis$note, sprintf("the same %s at every %s level: each block is one %s (paired design); no extra random effect",
        spec$experimental_unit %||% "unit", paste(rep_f, collapse = "/"), spec$experimental_unit %||% "unit")), collapse = "; ")
    else if (length(rep_f) && !grepl("(1 | unit)", cat_d[[1]]$model, fixed = TRUE))
      spec$analysis$note <- paste(c(spec$analysis$note, sprintf("the same %s is measured at every %s level: add (1 | unit)",
        spec$experimental_unit %||% "unit", paste(rep_f, collapse = "/"))), collapse = "; ")
    if (length(attr(book, "layout_notes"))) spec$design$layout_notes <- as.list(attr(book, "layout_notes"))
    # analysis goals for this model (R/goals.R): goals, primary_goal, goal_terms, goal_effect, power for the goal
    spec <- .sf_fill_goals(spec)
  }
  spec$handoff_version <- load_registry("study_spec.schema")$version
  spath <- file.path(outdir, "study_spec.json")
  jsonlite::write_json(spec, spath, auto_unbox = TRUE, pretty = TRUE, null = "null")
  paths <- c(paths, spath)

  if (!is.null(audit)) {
    apath <- file.path(outdir, "unit_audit.json")
    jsonlite::write_json(audit, apath, auto_unbox = TRUE, pretty = TRUE)
    paths <- c(paths, apath)
  }
  if (!is.null(power)) {
    ppath <- file.path(outdir, "power_sensitivity.tsv")
    p <- if (is.data.frame(power)) power else as.data.frame(power[c("power", "mcse")])
    utils::write.table(p, ppath, sep = "\t", row.names = FALSE, quote = FALSE)
    paths <- c(paths, ppath)
  }
  paths
}

`%||%` <- function(a, b) if (is.null(a)) b else a

# What each generic model term stands for in this study (design_catalog.json model_terms), as layout columns where
# they exist: treatment and treatment2 are the first two randomized factors, time the time factor, block the block
# column, unit the experimental unit. Factors in the layout that the model does not hold are listed in
# uncovered_factors so Bioana can add them as fixed effects (e.g. a third factor, or tissue measured within units).
.sf_model_terms <- function(spec, book = NULL, model = NULL) {
  rf <- .sf_randomized_factors(spec)
  # a split plot: the main-plot factor is "treatment", the subplot factors follow (treatment2, treatment3)
  mp <- vapply(spec$factors %||% list(), function(f) identical(f$applied_to, "main_plot"), logical(1))
  mpn <- vapply(spec$factors %||% list(), function(f) f$name %||% "", "")[mp]
  if (length(mpn)) rf <- c(intersect(mpn, rf), setdiff(rf, mpn))
  allf <- vapply(spec$factors %||% list(), function(x) x$name %||% "", "")
  mv <- if (!is.null(model)) all.vars(stats::as.formula(model)) else character()
  # the generic term "time" is the first occasion factor present (rules.tsv occasion_factor: time, then stage, age)
  occ <- utils::head(intersect(.sf_list("occasion_factor"), allf), 1)
  out <- list(treatment = rf[1], treatment2 = rf[2], treatment3 = if ("treatment3" %in% mv) rf[3], time = if (length(occ)) occ, unit = spec$experimental_unit,
              block = unlist(spec$blocking_factors)[1] %||% (if (!is.null(book) && "block" %in% names(book)) "block"))
  if (length(occ) && "time" %in% mv && identical(out$treatment, occ)) out$treatment <- setdiff(rf, occ)[1]
  if (length(occ) && "time" %in% mv && identical(out$treatment2, occ)) out$treatment2 <- setdiff(rf, c(occ, out$treatment))[1]
  out <- Filter(function(v) length(v) && !is.na(v), out)
  if (length(mv)) out <- out[intersect(names(out), c(mv, "unit"))]
  # model terms that are layout columns themselves (rep, block, row, col, period, sequence, check) map to that column
  if (!is.null(book)) for (v in setdiff(intersect(mv, names(book)), c("y", names(out)))) out[[v]] <- v
  if (!is.null(spec$genetics$unit)) out$genetic_unit <- spec$genetics$unit
  if (!is.null(spec$repeated_factors)) out$repeated_factors <- as.list(unlist(spec$repeated_factors))
  if ("subject" %in% mv && is.null(out$subject)) out$subject <- spec$experimental_unit %||% "unit"
  # the layout column that identifies one experimental unit (its rows repeat across within-unit levels); when the
  # repeated occasion is the only factor it is the treatment and each block is one unit (a paired design), so the
  # unit is the block column and no extra random effect is needed
  if (!is.null(book)) {
    paired <- length(unlist(spec$repeated_factors)) && !length(setdiff(.sf_randomized_factors(spec), unlist(spec$repeated_factors))) &&
      !is.null(out$block) && out$block %in% names(book)
    out$unit_column <- if (paired) out$block else intersect(c("plot", "unit", "pot", "cage"), names(book))[1]
    if (paired) out$paired <- TRUE
  }
  envc <- if (!is.null(book)) intersect(c("location", "season"), names(book)) else character()
  if (length(envc) && "env" %in% mv) out$env <- paste(envc, collapse = ":")
  if (!is.null(book)) {
    used <- unlist(out[setdiff(names(out), c("unit", "env", "genetic_unit"))])
    out$uncovered_factors <- setdiff(intersect(c(allf, if (!"env" %in% mv) envc), names(book)), used)
    out$layout_columns <- intersect(c(used, envc), names(book))
  }
  out
}

#' Build the randomized layout straight from a StudySpec
#'
#' Keeps every factor in the spec. Factors randomized to units are crossed (factorial, or split when one is applied
#' to main plots); factors measured within a unit (rules.tsv within_unit_factor, e.g. tissue) repeat each unit's row.
#' The design is the spec's chosen design, else the first candidate make_design() can build whose catalog model holds
#' the factor structure. Level labels come from `levels` in the spec, else `name_1..name_n`.
#'
#' @param spec A StudySpec (e.g. `studyforge_ask(q)$spec`).
#' @param seed Randomization seed.
#' @return The layout data.frame, with attributes `design`, `seed` and `layout_notes` (every default it used);
#'   an error naming the missing spec field when it cannot build one.
#' @export
layout_from_spec <- function(spec, seed = 42) {
  # several locations or seasons: an independent randomization in each environment, labelled by location/season
  nloc <- as.integer(spec$design$locations %||% 1); nsea <- as.integer(spec$design$seasons %||% 1)
  if (nloc > 1 || nsea > 1) {
    env <- expand.grid(season = paste0("season_", seq_len(nsea)), location = paste0("location_", seq_len(nloc)),
                       stringsAsFactors = FALSE)
    one <- spec; one$design$locations <- NULL; one$design$seasons <- NULL
    parts <- lapply(seq_len(nrow(env)), function(i) {
      b <- layout_from_spec(one, seed = seed + i - 1)
      if (nloc > 1) b$location <- env$location[i]
      if (nsea > 1) b$season <- env$season[i]
      b
    })
    book <- do.call(rbind, parts)
    attr(book, "design") <- attr(parts[[1]], "design"); attr(book, "seed") <- seed
    attr(book, "layout_notes") <- c(attr(parts[[1]], "layout_notes"),
      sprintf("%d environments (%d location(s) x %d season(s)), each randomized separately (seeds %d-%d)",
              nrow(env), nloc, nsea, seed, seed + nrow(env) - 1))
    return(book)
  }
  notes <- character()
  f <- Filter(function(x) nzchar(x$name %||% ""), spec$factors %||% list())
  # one group: no treatment compared (a ratio, a correlation, agreement between raters): the units in order
  one_group <- !is.null(spec$analysis$expected_ratio) || !is.null(spec$analysis$correlation) || !is.null(spec$analysis$agreement) ||
    length(spec$analysis$covariates) > 0
  if (!length(f) && one_group) {
    if (is.null(spec$design$reps)) stop("layout_from_spec: no unit count (missing: design.reps).", call. = FALSE)
    book <- data.frame(plot = seq_len(as.integer(spec$design$reps)), rep = 1L, block = 1L)
    # measured predictors and nothing randomized: a regression design (catalog regression)
    attr(book, "design") <- if (length(spec$analysis$covariates)) "regression" else "single_group"; attr(book, "seed") <- seed
    attr(book, "layout_notes") <- sprintf("one group of %d units (no treatment)", nrow(book))
    return(book)
  }
  if (!length(f)) stop("layout_from_spec: the spec has no factors (missing: factors).", call. = FALSE)
  lv <- lapply(f, function(x) {
    if (length(x$levels)) return(as.character(unlist(x$levels)))
    if (is.null(x$n_levels)) return(NULL)
    paste0(x$name, "_", seq_len(as.integer(x$n_levels)))
  })
  names(lv) <- vapply(f, `[[`, "", "name")
  if (any(vapply(lv, is.null, logical(1))))
    stop(sprintf("layout_from_spec: no level count for %s (missing: factors.n_levels).",
                 paste(names(lv)[vapply(lv, is.null, logical(1))], collapse = ", ")), call. = FALSE)
  reps <- spec$design$reps
  within <- intersect(names(lv), .sf_within_factors(spec))
  rand <- setdiff(names(lv), within)
  if (!length(rand) && one_group) {
    # only factors within the unit (raters): one group of units, each repeated per level
    book <- data.frame(plot = seq_len(as.integer(reps %||% stop("layout_from_spec: no unit count (missing: design.reps).", call. = FALSE))), rep = 1L, block = 1L)
    attr(book, "design") <- "single_group"; attr(book, "seed") <- seed
    notes <- c(notes, sprintf("one group of %d units (no treatment)", nrow(book)))
    rand <- character()
  } else if (!length(rand)) { rand <- within[1]; within <- within[-1]; notes <- c(notes, sprintf("%s is the only factor, so it is randomized to units", rand)) }
  if (length(rand)) {
  buildable <- eval(formals(make_design)$design)
  cand <- unlist(c(spec$design$chosen, spec$design$type, spec$design$candidates, .sf_candidates(spec)))
  cand <- intersect(cand, buildable)
  applied <- setNames(lapply(f, function(x) x$applied_to %||% ""), names(lv))
  design <- if (length(rand) >= 2) {
    if (any(unlist(applied[rand]) %in% "main_plot") && "split" %in% c(cand, "split")) "split"
    else if (length(cand) && cand[1] %in% c("crd", "factorial_crd")) "factorial_crd" else "factorial"
  } else (utils::head(setdiff(cand, c("split", "factorial")), 1) %||% "rcbd")
  if (!length(design) || is.na(design)) design <- "rcbd"
  if (is.null(reps) && design != "augmented") stop("layout_from_spec: no replicate count (missing: design.reps).", call. = FALSE)
  if (length(rand) >= 2 && !design %in% cand[1]) notes <- c(notes, sprintf("%d randomized factors (%s): %s design keeps them all", length(rand), paste(rand, collapse = ", "), design))
  book <- switch(design,
    factorial = make_design("factorial", factor_levels = lv[rand], reps = reps, seed = seed),
    factorial_crd = make_design("factorial_crd", factor_levels = lv[rand], reps = reps, seed = seed),
    split = {
      mp <- rand[unlist(applied[rand]) %in% "main_plot"][1]; sp <- setdiff(rand, mp)
      if (length(sp) > 1) notes <- c(notes, sprintf("split plot holds two factors; %s crossed into the subplot", paste(sp, collapse = " x ")))
      sub <- do.call(paste, c(expand.grid(lv[sp], stringsAsFactors = FALSE), sep = ":"))
      b <- make_design("split", treatments = lv[[mp]], treatments2 = sub, reps = reps, seed = seed)
      b[[mp]] <- as.character(b$main); parts <- do.call(rbind, strsplit(as.character(b$sub), ":", fixed = TRUE))
      for (i in seq_along(sp)) b[[sp[i]]] <- parts[, i]
      if (length(sp) > 1) attr(b, "design") <- "split_plot_factorial"   # subplot factors crossed: catalog model with treatment3
      b
    },
    alpha = {
      # block size: the spec's, else divisors of the entry count from the square root down (agricolae needs n/k >= k)
      n <- length(lv[[rand]]); d <- .divisors(n)
      ks <- unique(c(spec$design$block_size, rev(d[d <= sqrt(n)]), d))
      b <- NULL
      for (k in ks) { b <- tryCatch(make_design("alpha", treatments = lv[[rand]], reps = reps, block_size = k, seed = seed),
                                    error = function(e) NULL); if (!is.null(b)) break }
      if (is.null(b)) {
        notes <- c(notes, sprintf("no alpha lattice exists for %d entries x %d reps; complete blocks (rcbd) used instead (add filler entries or use row-column for incomplete blocks)", n, reps))
        b <- make_design("rcbd", treatments = lv[[rand]], reps = reps, seed = seed)
      } else if (!identical(k, spec$design$block_size)) notes <- c(notes, sprintf("block size %d for %d entries (spec has no usable design.block_size)", k, n))
      b[[rand]] <- b$treatment; b
    },
    augmented = {
      ck <- spec$design$checks
      if (is.null(ck)) {
        ck <- as.integer(.sf_layout_default("design.checks", spec) %||% 4)
        notes <- c(notes, sprintf("%d check entries assumed (rules.tsv layout_default design.checks; spec has no design.checks)", ck))
      }
      ck <- if (is.numeric(ck) && length(ck) == 1) paste0("check_", seq_len(ck)) else as.character(unlist(ck))
      n <- length(lv[[rand]])
      nb <- reps %||% max(2, ceiling(n / as.numeric(.sf_layout_default("design.entries_per_block", spec) %||% 20)))
      if (is.null(reps)) notes <- c(notes, sprintf("%d blocks for %d unreplicated entries (spec has no design.reps)", nb, n))
      b <- make_design("augmented", treatments = lv[[rand]], checks = ck, reps = nb, seed = seed); b[[rand]] <- b$treatment; b
    },
    { b <- make_design(design, treatments = lv[[rand]], reps = reps, seed = seed); b[[rand]] <- b$treatment; b })
  }
  if (length(within)) {
    grid <- expand.grid(lv[within], stringsAsFactors = FALSE)
    idx <- rep(seq_len(nrow(book)), each = nrow(grid))
    book2 <- book[idx, , drop = FALSE]
    for (w in within) book2[[w]] <- rep(grid[[w]], times = nrow(book))
    rownames(book2) <- NULL
    attr(book2, "design") <- attr(book, "design"); attr(book2, "seed") <- attr(book, "seed")
    notes <- c(notes, sprintf("%s measured within each unit: one row per unit and level", paste(within, collapse = " x ")))
    # the same units at every time/stage level: the design is the repeated-measures form of the layout built
    # (rules.tsv repeated_variant: rcbd -> randomized_complete_block_repeated, crd -> repeated_measures, ...)
    rep_f <- intersect(within, unlist(spec$repeated_factors))
    rv <- tryCatch(.sf_rules_rows("repeated_variant"), error = function(e) NULL)
    if (length(rep_f) && NROW(rv) && attr(book, "design") %in% rv$term) {
      v <- rv$pattern[rv$term == attr(book, "design")][1]
      notes <- c(notes, sprintf("%s repeated on the same units: %s model (%s randomized to units)", paste(rep_f, collapse = ", "), v, paste(rand, collapse = " x ")))
      attr(book2, "design") <- v
    }
    book <- book2
  }
  attr(book, "layout_notes") <- notes
  book
}

# The stated default for a layout field (rules.tsv layout_default), most specific first: factor:NAME@ASSAY,
# factor:NAME, factor:*; or a design.* field.
.sf_layout_default <- function(field, spec = NULL) {
  r <- .sf_rules_rows("layout_default")
  if (!NROW(r)) return(NULL)
  keys <- c(paste0(field, "@", unlist(spec$assays)), field)
  if (startsWith(field, "factor:")) keys <- c(keys, "factor:*")
  hit <- r$pattern[match(keys, r$term)]
  hit <- hit[!is.na(hit)]
  if (length(hit)) hit[1] else NULL
}

#' Fill the numbers a layout needs with stated defaults, each flagged as an assumption
#'
#' Only for fields the user left open after being asked: a factor without a level count, and the check entries of
#' an augmented design. Values come from rules.tsv `layout_default`; each one is written to `spec$assumptions` as
#' "assumed default (rules.tsv layout_default)" so it is never mistaken for something the user said. Replicates are
#' not defaulted unless `reps = TRUE` (the "use defaults" path of an app): then a missing replicate count is the
#' a-priori power answer (`power.n_per_group`) when there is one, else the published-practice median for the
#' organism and assay when `practice` has one, else rules.tsv
#' `layout_default design.reps[@ASSAY]`, recorded in `spec$assumptions` with its source.
#' @param spec A StudySpec.
#' @param reps `TRUE` also fills a missing replicate count.
#' @param practice Optional published-practice object (`studyforge_ask()`'s `$practice`).
#' @return The spec with defaults filled.
#' @export
fill_layout_defaults <- function(spec, reps = FALSE, practice = NULL) {
  tag <- "assumed default (rules.tsv layout_default)"
  # a selfing scheme (population_plan): the final inbred lines are the entries, replicated as line trials usually are
  spec <- .sf_lines_as_entries(spec)
  if (isTRUE(reps) && is.null(spec$design$reps) && !is.null(population_plan(spec))) {
    v <- .sf_layout_default("design.reps@breeding_lines", spec)
    if (!is.null(v)) { spec$design$reps <- as.integer(v); spec$assumptions[["design.reps"]] <- "assumed default: 2 replicates per line (rules.tsv layout_default design.reps@breeding_lines)" }
  }
  if (isTRUE(reps) && is.null(spec$design$reps)) {
    med <- suppressWarnings(as.numeric(practice$summary$reps_median))
    npg <- suppressWarnings(as.numeric(spec$power$n_per_group))
    if (length(npg) == 1 && !is.na(npg) && npg >= 2) {
      # n per level of the compared factor; crossed factors share those units, so each cell needs n / their levels
      cw <- Filter(function(f) (f$name %||% "") %in% unlist(spec$power$crossed_with), spec$factors %||% list())
      other <- prod(vapply(cw, function(f) as.numeric(f$n_levels %||% max(1, length(f$levels))), 1))
      spec$design$reps <- as.integer(max(2, ceiling(npg / other)))
      spec$assumptions[["design.reps"]] <- sprintf("assumed default: n per group from a-priori power (%s, %s %s = %s, power %s)",
                                                   spec$power$method %||% "", spec$power$source %||% "", spec$power$effect_size_name %||% "",
                                                   spec$power$effect_size %||% "", spec$power$power %||% "")
    } else if (length(med) == 1 && !is.na(med) && med >= 2) {
      spec$design$reps <- as.integer(ceiling(med))
      spec$assumptions[["design.reps"]] <- sprintf("assumed default: median replicates of %s published %s studies of %s",
                                                   practice$summary$n_with_reps %||% "", practice$technique %||% "", practice$organism %||% "")
    } else {
      v <- .sf_layout_default("design.reps", spec)
      if (!is.null(v)) {
        spec$design$reps <- as.integer(v)
        spec$assumptions[["design.reps"]] <- tag
      }
    }
  }
  for (i in seq_along(spec$factors)) {
    f <- spec$factors[[i]]
    if (nzchar(f$name %||% "") && is.null(f$n_levels) && !length(f$levels)) {
      v <- .sf_layout_default(paste0("factor:", f$name), spec)
      if (!is.null(v)) {
        spec$factors[[i]]$n_levels <- as.integer(v)
        spec$assumptions[[paste0("factors.", f$name, ".n_levels")]] <- tag
      }
    }
  }
  if (identical(spec$design$chosen %||% spec$design$type, "augmented") && is.null(spec$design$checks)) {
    spec$design$checks <- as.integer(.sf_layout_default("design.checks", spec) %||% 4)
    spec$assumptions[["design.checks"]] <- tag
  }
  spec
}
