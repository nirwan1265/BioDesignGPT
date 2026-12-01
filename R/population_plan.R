# Inbreeding plans: lines made homozygous by selfing (single seed descent) for several generations, then the last
# generation evaluated in a field or greenhouse trial (design_catalog "inbreeding_plan").

#' Generation-by-generation plan for inbred lines made by selfing
#'
#' For a breeding study that selfs (or sib-mates) for several generations: how many plants to grow in each
#' generation so the wanted number of lines survives, what to do (bag before flowering, harvest one seed per
#' plant), the filial label and the expected homozygosity (1 - 0.5^g after g selfings from an F1). Values not in
#' the spec use rules.tsv `layout_default population.*` and are listed in `attr(, "assumptions")`.
#'
#' @param spec A StudySpec with `population.generations` (and optionally `population.lines`,
#'   `population.start` "F1" or "S0", `population.loss_per_generation`).
#' @return A data frame, one row per generation, or NULL when the spec has no selfing scheme.
#' @export
population_plan <- function(spec) {
  pop <- spec$population %||% list()
  g <- suppressWarnings(as.integer(pop$generations %||% NA))
  if (is.na(g) || g < 1) return(NULL)
  if (!identical(pop$mating %||% "selfing", "selfing") && !identical(pop$mating, "sib_mating")) return(NULL)
  asm <- character()
  dflt <- function(k, cast) {
    v <- pop[[k]]
    if (!is.null(v)) return(cast(v))
    d <- .sf_layout_default(paste0("population.", k), spec)
    asm[[paste0("population.", k)]] <<- sprintf("assumed default: %s (rules.tsv layout_default population.%s)", d, k)
    cast(d)
  }
  lines <- dflt("lines", as.integer); start <- toupper(dflt("start", as.character)); loss <- dflt("loss_per_generation", as.numeric)
  sib <- identical(pop$mating, "sib_mating")
  # plants needed at each generation so `lines` survive to the end: grow extra for the expected loss
  need <- ceiling(lines / (1 - loss)^(g - seq_len(g) + 1))
  f0 <- if (startsWith(start, "F")) suppressWarnings(as.integer(sub("F", "", start))) else NA
  lab <- function(i) if (!is.na(f0)) sprintf("F%d plants -> F%d seed", f0 + i - 1, f0 + i) else sprintf("S%d plants -> S%d seed", i - 1, i)
  het <- if (sib) {   # full-sib mating: heterozygosity falls by the recurrence h_t = h_{t-1}/2 + h_{t-2}/4
    h <- c(1, 1); for (i in seq_len(g)) h <- c(h, h[length(h)] / 2 + h[length(h) - 1] / 4); h[-(1:2)]
  } else 0.5^seq_len(g)
  out <- data.frame(
    generation = seq_len(g),
    grow = vapply(seq_len(g), lab, ""),
    plants_to_grow = c(if (!is.na(f0) && f0 == 1) sprintf("a few F1 plants, enough for %d F2 seeds", need[1]) else as.character(need[1]),
                       as.character(need[-1])),
    what_to_do = c(if (!is.na(f0) && f0 == 1) sprintf("Grow the F1 of the cross; self it (bag before flowering) and harvest at least %d F2 seeds.", need[1])
                   else sprintf("Grow %d plants of the starting genotype/population; bag before flowering and keep seed of each plant separately.", need[1]),
                   rep(if (sib) "Grow each line as a pair; mate the two sibs (bagged) and harvest one pod/panicle per line."
                       else "Grow one plant per line; bag before flowering; harvest one seed per plant (single seed descent) and keep a reserve.", g - 1)),
    expected_homozygosity = sprintf("%.1f%%", 100 * (1 - het)),
    stringsAsFactors = FALSE)
  attr(out, "lines") <- lines
  attr(out, "assumptions") <- asm
  attr(out, "note") <- sprintf("%d generations of %s from %s; %d lines reach the last generation and go to the evaluation trial; %s outcrossing can reintroduce heterozygosity, so bag every generation.",
                               g, if (sib) "sib mating" else "selfing", start, lines, if (sib) "unplanned" else "natural")
  out
}

# a selfing scheme with no compared treatment: the final lines are the entries of the evaluation trial
.sf_lines_as_entries <- function(spec) {
  p <- population_plan(spec)
  if (is.null(p)) return(spec)
  for (k in names(attr(p, "assumptions"))) if (is.null(spec$assumptions[[k]])) spec$assumptions[[k]] <- attr(p, "assumptions")[[k]]
  pop <- spec$population; pop$lines <- pop$lines %||% attr(p, "lines"); spec$population <- pop
  nm <- vapply(spec$factors %||% list(), function(f) f$name %||% "", "")
  # factors that only describe the scheme (generation, genotype without levels) are not compared in the trial
  keep <- Filter(function(f) !(f$name %in% c("generation", "inbreeding", "selfing")) && (length(f$levels) || !identical(f$name, "genotype")), spec$factors %||% list())
  if (!"line" %in% nm) {
    keep <- c(list(list(name = "line", n_levels = as.integer(attr(p, "lines")))), keep)
    spec$assumptions[["factors.line"]] <- sprintf("the %d inbred lines of the last generation are the entries of the evaluation trial", attr(p, "lines"))
  }
  spec$factors <- keep
  # a trial of new lines with no goal stated: rank the lines (the model or the user can say QTL mapping or heritability)
  if (!length(spec$analysis$goals)) {
    spec$analysis$goals <- list("ranking")
    spec$assumptions[["analysis.goals"]] <- "assumed default: ranking the inbred lines (no goal stated; say 'map QTL' or 'heritability' otherwise)"
  }
  spec$design$candidates <- unique(c("inbreeding_plan", "alpha", unlist(spec$design$candidates)))
  spec
}
