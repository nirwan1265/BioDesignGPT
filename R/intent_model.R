# The intent model: a small fine-tuned language model (intent/ in this repository; packed as GGUF and served by
# llama.cpp) that reads what the question asks for: the analysis goal, the factors in it and their roles.
# It is the authority for analysis.goals and the interaction factors; the rules still read everything else
# (organism, units, factors, levels, assays, design, defaults, hazards). Its answer is checked against the spec:
# a goal Biodes does not know is ignored, a goal term must name a factor of the design, and when no model is
# reachable the rules decide as before.
#
# Where the model is: BIODES_INTENT_URL (e.g. http://127.0.0.1:8080, a llama-server). The prompt it was trained
# with: BIODES_INTENT_PROMPT (the prompt.json shipped with the model), else the copy in inst/intent/.

.sf_intent_prompt <- function(path = Sys.getenv("BIODES_INTENT_PROMPT")) {
  if (!nzchar(path)) {
    f <- sort(list.files(system.file("intent", package = "studyforge"), "^prompt_v[0-9]+\\.json$", full.names = TRUE))
    if (!length(f)) return(NULL)
    path <- utils::tail(f, 1)
  }
  jsonlite::fromJSON(path, simplifyVector = FALSE)
}

#' Read what a question asks for with the Biodes intent model
#'
#' Sends the question to a llama.cpp server running the Biodes intent model
#' (`biodes-intent-1.5b-*` on Hugging Face) and returns its JSON answer:
#' `analysis_goal`, `secondary_goals`, `evidence_status`, `goal_terms` (factor,
#' role, levels, evidence), `response`, `missing`. Returns NULL with a message
#' when no model is reachable, so callers fall back to the rules.
#'
#' @param question Text.
#' @param url Server address; default BIODES_INTENT_URL.
#' @param timeout Seconds.
#' @return A list, or NULL.
#' @export
read_intent <- function(question, url = Sys.getenv("BIODES_INTENT_URL"), timeout = 120) {
  if (!nzchar(url %||% "")) return(NULL)
  p <- .sf_intent_prompt()
  if (is.null(p)) { message("intent model: no prompt.json found; using rules."); return(NULL) }
  body <- list(
    messages = list(list(role = "system", content = p$system), list(role = "user", content = question)),
    temperature = p$decoding$temperature %||% 0, max_tokens = p$decoding$max_tokens %||% 700,
    response_format = list(type = "json_schema", json_schema = list(name = "intent", schema = p$schema)))
  r <- tryCatch(.sf_http_post_json(paste0(sub("/+$", "", url), "/v1/chat/completions"), body, timeout = timeout),
                error = function(e) list(status = 0L, text = conditionMessage(e)))
  if (!identical(as.integer(r$status), 200L)) {
    message("intent model at ", url, " did not answer (", r$status, "): ", substr(r$text, 1, 200), "; using rules.")
    return(NULL)
  }
  txt <- jsonlite::fromJSON(r$text, simplifyVector = FALSE)$choices[[1]]$message$content
  out <- tryCatch(jsonlite::fromJSON(sub("^[^{]*", "", txt), simplifyVector = FALSE), error = function(e) NULL)
  if (is.null(out$analysis_goal)) { message("intent model: answer was not the expected JSON; using rules."); return(NULL) }
  out$instructions_version <- p$instructions_version
  out
}

# the spec factor a goal term names: its name, a level it lists, the factor vocabulary (rules.tsv aliases), a noun
# that counts genotypes ("hybrids", "cultivars"), or the occasion factor for a time term; NA when none
.sf_intent_factor <- function(term, spec) {
  fs <- spec$factors %||% list()
  nm <- vapply(fs, function(f) f$name %||% "", "")
  if (!length(nm)) return(NA_character_)
  w <- tolower(trimws(term$factor %||% ""))
  if (w %in% nm) return(w)
  lv <- tolower(unlist(term$levels))
  for (i in seq_along(fs)) if (length(lv) && any(lv %in% tolower(unlist(fs[[i]]$levels)))) return(nm[i])
  hit <- intersect(.sf_find_all(tolower(paste(w, paste(lv, collapse = " "), term$evidence %||% "")), "factor"), nm)
  if (length(hit)) return(hit[1])
  gn <- paste(.sf_list("genotype_count_noun"), collapse = "|")
  if ("genotype" %in% nm && nzchar(gn) && grepl(sprintf("\\b(?:%s)\\b", gn), w, perl = TRUE)) return("genotype")
  if (identical(term$role, "time") || w %in% c("time", "day", "days", "week", "weeks", "hour", "hours", "stage")) {
    occ <- intersect(.sf_list("occasion_factor"), nm)
    if (length(occ)) return(occ[1])
  }
  NA_character_
}

# write the model's answer into the spec: analysis.goals (primary then secondary goals Biodes knows), the two factors
# of an interaction when both are design factors, and analysis.intent (what the model said, for the record).
# none_stated clears goals the rules read from cue words, so the data-type default applies and the goal is asked.
.sf_apply_intent <- function(spec, question, intent) {
  reg <- names(.sf_goal_registry())
  g <- intent$analysis_goal
  terms <- lapply(intent$goal_terms %||% list(), function(t) c(t, list(spec_factor = .sf_intent_factor(t, spec))))
  spec$analysis$intent <- list(source = "model", instructions_version = intent$instructions_version,
                               analysis_goal = g, evidence_status = intent$evidence_status,
                               secondary_goals = intent$secondary_goals, goal_terms = terms,
                               response = intent$response, missing = intent$missing,
                               unsupported_label = intent$unsupported_label)
  rules_goals <- unlist(spec$analysis$goals)
  if (identical(g, "none_stated")) {
    spec$analysis$goals <- NULL; spec$analysis$sf_interaction_factors <- NULL
  } else if (identical(g, "unsupported") || !(g %in% reg)) {
    spec$analysis$note <- paste(c(spec$analysis$note, sprintf("the question asks for %s, which Biodes does not plan for; goals from the rules",
      intent$unsupported_label %||% g)), collapse = "; ")
    return(spec)
  } else {
    goals <- unique(c(g, intersect(unlist(intent$secondary_goals), reg)))
    spec$analysis$goals <- as.list(goals)
    spec$analysis$sf_interaction_factors <- NULL
    if ("interaction" %in% goals) {
      f <- unique(stats::na.omit(vapply(terms, `[[`, "", "spec_factor")))
      if (length(f) >= 2) spec$analysis$sf_interaction_factors <- as.list(f[1:2])
    }
    if (!identical(goals, rules_goals))
      spec$assumptions[["analysis.goals"]] <- sprintf("read by the intent model: %s (%s)", paste(goals, collapse = ", "),
                                                     intent$evidence_status %||% "")
  }
  unmatched <- vapply(terms, function(t) if (is.na(t$spec_factor)) t$factor %||% "" else "", "")
  unmatched <- unmatched[nzchar(unmatched)]
  if (length(unmatched)) spec$analysis$note <- paste(c(spec$analysis$note, sprintf("intent model named %s, not a factor of this design",
    paste(unmatched, collapse = ", "))), collapse = "; ")
  spec
}
