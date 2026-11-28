# What today's rules read as the goal of each question: the baseline the intent model must beat, and a second
# opinion for the review queue.
#   Rscript intent/rules_baseline.R training/paper_questions/splits/dev.jsonl intent/labels/rules_dev.tsv
# Columns: id, rules_goals (all goals the text cues), rules_goal (the first; "none_stated" when none),
# rules_goal_final / rules_goal_source (what the pipeline uses when the text cues nothing: a default),
# rules_terms (interaction: the two factors the rules pick; otherwise the factor names), rules_factors.
args <- commandArgs(trailingOnly = TRUE)
stopifnot(length(args) == 2)
suppressMessages({
  if (requireNamespace("devtools", quietly = TRUE) && file.exists("DESCRIPTION")) devtools::load_all(quiet = TRUE) else library(studyforge)
})
rows <- lapply(readLines(args[1], warn = FALSE), jsonlite::fromJSON, simplifyVector = FALSE)
one <- function(r) {
  q <- r$prompt
  sp <- tryCatch(suppressWarnings(suppressMessages(studyforge_ask(q)$spec)), error = function(e) NULL)
  if (is.null(sp)) return(data.frame(id = r$id, rules_goals = "", rules_goal = "error", rules_goal_final = "error", rules_goal_source = "error", rules_terms = "", rules_factors = ""))
  g <- unlist(sp$analysis$goals)
  fac <- vapply(sp$factors %||% list(), function(f) f$name %||% "", "")
  terms <- if ("interaction" %in% g) (studyforge:::.sf_interaction_factors(q) %||% fac) else fac
  # what the pipeline ends up using when the text cues no goal: the data-type default, else treatment_effect
  dflt <- if (length(g)) character() else studyforge:::.sf_goals_by_default(sp)
  final <- if (length(g)) g[1] else if (length(dflt)) dflt[1] else if (length(fac)) "treatment_effect" else "none_stated"
  data.frame(id = r$id, rules_goals = paste(g, collapse = ","), rules_goal = if (length(g)) g[1] else "none_stated",
             rules_goal_final = final, rules_goal_source = if (length(g)) "text" else if (length(dflt)) "data-type default" else if (length(fac)) "fallback default" else "none",
             rules_terms = paste(sort(unique(terms)), collapse = ","), rules_factors = paste(fac, collapse = ","))
}
out <- do.call(rbind, lapply(rows, one))
dir.create(dirname(args[2]), showWarnings = FALSE, recursive = TRUE)
utils::write.table(out, args[2], sep = "\t", quote = FALSE, row.names = FALSE)
cat(nrow(out), "questions ->", args[2], "\n")
cat("goal read from the text:\n"); print(sort(table(out$rules_goal), decreasing = TRUE))
cat("goal the pipeline uses, by source:\n"); print(table(out$rules_goal_final, out$rules_goal_source))
