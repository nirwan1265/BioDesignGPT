# The intent model: a small fine-tuned language model (intent/ in this repository; packed as GGUF and served by
# llama.cpp) that reads what the question asks for: the analysis goal, the factors in it and their roles.
# It is the authority for analysis.goals and the interaction factors; the rules still read everything else
# (organism, units, factors, levels, assays, design, defaults, hazards). Its answer is checked against the spec:
# a goal Biodes does not know is ignored, a goal term must name a factor of the design, and when no model is
# reachable the rules decide as before.
#
# Where the model is: BIODES_INTENT_URL, either
#   - the Hugging Face Space (https://nirwan1265-biodes-intent.hf.space; Gradio, ZeroGPU), which holds the prompt
#     itself; HF_TOKEN (optional) sends the request under that account's GPU quota, or
#   - a llama-server running the GGUF (e.g. http://127.0.0.1:8080), sent the prompt it was trained with:
#     BIODES_INTENT_PROMPT (the prompt.json shipped with the model), else the copy in inst/intent/.

.sf_intent_prompt <- function(path = Sys.getenv("BIODES_INTENT_PROMPT")) {
  if (!nzchar(path)) {
    f <- sort(list.files(system.file("intent", package = "studyforge"), "^prompt_v[0-9]+\\.json$", full.names = TRUE))
    if (!length(f)) return(NULL)
    path <- utils::tail(f, 1)
  }
  jsonlite::fromJSON(path, simplifyVector = FALSE)
}

.sf_http_get <- function(url, headers = character(), timeout = 120) {
  if (requireNamespace("curl", quietly = TRUE)) {
    h <- curl::new_handle(timeout = timeout)
    if (length(headers)) curl::handle_setheaders(h, .list = as.list(headers))
    r <- curl::curl_fetch_memory(url, handle = h)
    return(list(status = r$status_code, text = rawToChar(r$content)))
  }
  hdr <- unlist(lapply(names(headers), function(k) c("-H", shQuote(paste0(k, ": ", headers[[k]])))))
  out <- system2("curl", c("-s", "-m", timeout, "-w", shQuote("\n%{http_code}"), hdr, shQuote(url)), stdout = TRUE, stderr = FALSE)
  list(status = as.integer(utils::tail(out, 1)), text = paste(utils::head(out, -1), collapse = "\n"))
}

# the Space's Gradio API: POST the question, then GET the result stream ("event: complete" / "data: [<answer>]")
.sf_intent_gradio <- function(question, url, token, timeout) {
  hdr <- if (nzchar(token)) c(Authorization = paste("Bearer", token)) else character()
  for (base in c("/gradio_api/call/read_intent", "/call/read_intent")) {
    r <- .sf_http_post_json(paste0(url, base), list(data = list(question)), headers = hdr, timeout = timeout)
    if (identical(as.integer(r$status), 404L)) next
    if (!identical(as.integer(r$status), 200L)) return(r)
    id <- jsonlite::fromJSON(r$text)$event_id
    g <- .sf_http_get(paste0(url, base, "/", id), headers = hdr, timeout = timeout)
    lines <- strsplit(g$text, "\n", fixed = TRUE)[[1]]
    k <- which(trimws(lines) == "event: complete")
    if (!length(k)) return(list(status = 0L, text = substr(g$text, 1, 300)))
    d <- sub("^data:\\s*", "", lines[k[1] + 1])
    return(list(status = 200L, answer = jsonlite::fromJSON(d, simplifyVector = FALSE)[[1]]))
  }
  list(status = 404L, text = "no read_intent API at this address")
}

#' Read what a question asks for with the Biodes intent model
#'
#' Asks the Biodes intent model (`nirwan1265/biodes-intent-1.5b-*` on Hugging
#' Face) what the question asks for and returns its JSON answer:
#' `analysis_goal`, `secondary_goals`, `evidence_status`, `goal_terms` (factor,
#' role, levels, evidence), `response`, `missing`. The model is either the
#' Hugging Face Space (Gradio) or a llama.cpp server running the GGUF. Returns
#' NULL with a message when no model is reachable, so callers fall back to the
#' rules.
#'
#' @param question Text.
#' @param url Model address; default BIODES_INTENT_URL. "gemini" uses Google's Gemini API with the round-5
#'   instructions (key GEMINI_API_KEY, model BIODES_GEMINI_MODEL).
#' @param timeout Seconds.
#' @param token Hugging Face token for the Space (optional); default HF_TOKEN.
#' @return A list, or NULL.
#' @export
read_intent <- function(question, url = Sys.getenv("BIODES_INTENT_URL"), timeout = 120, token = Sys.getenv("HF_TOKEN")) {
  if (!nzchar(url %||% "")) return(NULL)
  url <- sub("/+$", "", url)
  gradio <- grepl("\\.hf\\.space", url) || identical(Sys.getenv("BIODES_INTENT_KIND"), "gradio")
  if (identical(url, "gemini")) {
    # Google's Gemini API with the round-5 instructions and schema (inst/intent/prompt_v5.json); the answer goes
    # through the same checks as the student's (.sf_apply_intent): evidence in the question, numbers stated
    r <- .sf_intent_gemini(question, timeout)
    out <- r$answer
  } else if (gradio) {
    r <- tryCatch(.sf_intent_gradio(question, url, token %||% "", timeout), error = function(e) list(status = 0L, text = conditionMessage(e)))
    out <- r$answer
  } else {
    p <- .sf_intent_prompt()
    if (is.null(p)) { message("intent model: no prompt.json found; using rules."); return(NULL) }
    body <- list(
      messages = list(list(role = "system", content = p$system), list(role = "user", content = question)),
      temperature = p$decoding$temperature %||% 0, max_tokens = p$decoding$max_tokens %||% 700,
      response_format = list(type = "json_schema", json_schema = list(name = "intent", schema = p$schema)))
    r <- tryCatch(.sf_http_post_json(paste0(url, "/v1/chat/completions"), body, timeout = timeout),
                  error = function(e) list(status = 0L, text = conditionMessage(e)))
    out <- NULL
    if (identical(as.integer(r$status), 200L)) {
      txt <- jsonlite::fromJSON(r$text, simplifyVector = FALSE)$choices[[1]]$message$content
      out <- tryCatch(jsonlite::fromJSON(sub("^[^{]*", "", txt), simplifyVector = FALSE), error = function(e) NULL)
      if (!is.null(out)) out$instructions_version <- p$instructions_version
    }
  }
  if (!identical(as.integer(r$status), 200L)) {
    message("intent model at ", url, " did not answer (", r$status, "): ", substr(r$text %||% "", 1, 200), "; using rules.")
    return(NULL)
  }
  if (is.null(out$analysis_goal)) { message("intent model: answer was not the expected JSON; using rules."); return(NULL) }
  out
}

# Gemini (generateContent): key from GEMINI_API_KEY, model from BIODES_GEMINI_MODEL (default gemini-flash-latest).
# The schema is sent as responseJsonSchema; if the model or endpoint refuses it (HTTP 400), the request is repeated
# asking for JSON only, with the schema still in the instructions. Returns list(status, text, answer).
.sf_intent_gemini <- function(question, timeout = 120) {
  key <- Sys.getenv("GEMINI_API_KEY")
  if (!nzchar(key)) return(list(status = 0L, text = "GEMINI_API_KEY is not set"))
  p <- .sf_intent_prompt(system.file("intent", "prompt_v5.json", package = "studyforge"))
  model <- Sys.getenv("BIODES_GEMINI_MODEL", "gemini-flash-latest")
  url <- sprintf("https://generativelanguage.googleapis.com/v1beta/models/%s:generateContent", model)
  body <- function(schema) list(
    systemInstruction = list(parts = list(list(text = p$system))),
    contents = list(list(role = "user", parts = list(list(text = question)))),
    generationConfig = c(list(temperature = 0, maxOutputTokens = p$decoding$max_tokens %||% 900, responseMimeType = "application/json"),
                         if (schema) list(responseJsonSchema = p$schema)))
  post <- function(schema) tryCatch(.sf_http_post_json(url, body(schema), headers = c("x-goog-api-key" = key), timeout = timeout),
                                    error = function(e) list(status = 0L, text = conditionMessage(e)))
  r <- post(TRUE)
  if (identical(as.integer(r$status), 400L)) r <- post(FALSE)
  if (!identical(as.integer(r$status), 200L)) return(r)
  txt <- tryCatch(jsonlite::fromJSON(r$text, simplifyVector = FALSE)$candidates[[1]]$content$parts[[1]]$text, error = function(e) NULL)
  ans <- tryCatch(jsonlite::fromJSON(sub("^[^{]*", "", txt %||% ""), simplifyVector = FALSE), error = function(e) NULL)
  if (!is.null(ans)) ans$instructions_version <- paste0(p$instructions_version, " (", model, ")")
  c(r, list(answer = ans))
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
# evidence copied from the question, as a whole or as pieces joined by vs / and / or / commas (the same test the
# training labels pass, intent/common.py in_question)
.sf_in_question <- function(evidence, question) {
  norm <- function(x) trimws(gsub("\\s+", " ", tolower(x %||% "")))
  e <- norm(evidence); q <- norm(question)
  if (!nzchar(e)) return(FALSE)
  if (grepl(e, q, fixed = TRUE)) return(TRUE)
  pieces <- trimws(strsplit(e, "\\s+(?:vs\\.?|versus|and|or|compared (?:to|with)|relative to|against)\\s+|[,;]\\s*", perl = TRUE)[[1]], whitespace = "[ .;:()]")
  pieces <- pieces[nchar(pieces) >= 2]
  length(pieces) > 0 && all(vapply(pieces, function(x) grepl(x, q, fixed = TRUE), logical(1)))
}

# the number n written in the evidence, in digits or as a number word (intent/common.py number_in)
.sf_number_in <- function(n, evidence) {
  t <- tolower(evidence %||% "")
  d <- suppressWarnings(as.numeric(gsub(",", "", regmatches(t, gregexpr("(?<![a-z])[0-9][0-9,]*", t, perl = TRUE))[[1]])))
  if (n %in% d) return(TRUE)
  w <- c(one = 1, two = 2, three = 3, four = 4, five = 5, six = 6, seven = 7, eight = 8, nine = 9, ten = 10, eleven = 11, twelve = 12,
         thirteen = 13, fourteen = 14, fifteen = 15, sixteen = 16, seventeen = 17, eighteen = 18, nineteen = 19, twenty = 20,
         thirty = 30, forty = 40, fifty = 50, sixty = 60, seventy = 70, eighty = 80, ninety = 90, hundred = 100, dozen = 12, thousand = 1000)
  any(vapply(names(w)[w == n], function(x) grepl(sprintf("\\b%s\\b", x), t, perl = TRUE), logical(1)))
}

# the population block of a v5 reading, as spec$population (mating, parents, generations, offspring), each part kept
# only when its evidence is in the question and states its number; recorded as read by the intent model
.sf_intent_population <- function(spec, question, pop) {
  if (!is.list(pop) || !length(pop)) return(spec)
  num <- function(x) if (is.list(x) && is.numeric(x$n) && .sf_in_question(x$evidence, question) && .sf_number_in(x$n, x$evidence)) x else NULL
  put <- function(spec, key, value, evidence) {
    if (is.null(spec$population[[key]])) {
      spec$population[[key]] <- value
      spec$assumptions[[paste0("population.", key)]] <- sprintf("read by the intent model from \"%s\"", evidence)
    }
    spec
  }
  if (!is.null(f <- num(pop$founders))) spec <- put(spec, "parents", as.integer(f$n), f$evidence)
  if (!is.null(g <- num(pop$generations))) spec <- put(spec, "generations", as.integer(g$n), g$evidence)
  if (!is.null(i <- num(pop$individuals))) spec <- put(spec, "offspring_phenotyped", as.integer(i$n), i$evidence)
  m <- pop$mating
  if (is.list(m) && nzchar(m$type %||% "") && .sf_in_question(m$evidence, question)) spec <- put(spec, "mating", m$type, m$evidence)
  spec
}

.sf_apply_intent <- function(spec, question, intent) {
  reg <- names(.sf_goal_registry())
  g <- intent$analysis_goal
  # a term whose evidence is not in the question was not read from it: dropped, and said so
  given <- intent$goal_terms %||% list()
  keep <- vapply(given, function(t) .sf_in_question(t$evidence, question), logical(1))
  if (any(!keep)) spec$analysis$note <- paste(c(spec$analysis$note, sprintf("intent model term %s dropped: its words are not in the question",
    paste(vapply(given[!keep], function(t) t$factor %||% "?", ""), collapse = ", "))), collapse = "; ")
  intent$goal_terms <- given[keep]
  if (!is.null(intent$response) && !.sf_in_question(intent$response$evidence, question)) intent$response <- NULL
  spec <- .sf_intent_population(spec, question, intent$population)
  terms <- lapply(intent$goal_terms %||% list(), function(t) c(t, list(spec_factor = .sf_intent_factor(t, spec))))
  spec$analysis$intent <- list(source = "model", instructions_version = intent$instructions_version,
                               analysis_goal = g, evidence_status = intent$evidence_status,
                               secondary_goals = intent$secondary_goals, goal_terms = terms,
                               response = intent$response, missing = intent$missing,
                               unsupported_label = intent$unsupported_label, population = intent$population)
  rules_goals <- unlist(spec$analysis$goals)
  # a factor the rules read from a word that also sits inside the response the model read ("nitrogen" in
  # "nitrogen efficiency") can be read two ways: measured (part of the response) or applied (a compared factor).
  # Nothing is decided by word lists: both readings are kept (analysis.readings) and the user picks one. The one
  # used first follows the model: when the word appears nowhere else in the question, the measured reading.
  rv <- tolower(intent$response$evidence %||% "")
  if (nzchar(rv) && length(spec$factors)) {
    qt <- tolower(question)
    esc <- function(x) gsub("([][{}()+*^$|\\?.])", "\\\\\\1", x)
    for (k in rev(seq_along(spec$factors))) {
      f <- spec$factors[[k]]; w <- tolower(f$name %||% "")
      if (!nzchar(w) || length(unlist(f$levels)) || !grepl(sprintf("\\b%s\\b", esc(w)), rv, perl = TRUE)) next
      n_all <- lengths(regmatches(qt, gregexpr(sprintf("\\b%s\\b", esc(w)), qt, perl = TRUE)))
      n_in <- lengths(regmatches(qt, gregexpr(rv, qt, fixed = TRUE)))
      measured_first <- n_all <= n_in
      spec$analysis$readings <- c(spec$analysis$readings, list(list(
        factor = f, response = intent$response$evidence, used = if (measured_first) "measured" else "applied",
        measured = sprintf("%s is part of what you measure (%s); it is not varied", f$name, intent$response$evidence),
        applied = sprintf("%s is varied on purpose (%s levels) and %s is compared between them", f$name, f$n_levels %||% "?", intent$response$evidence))))
      if (measured_first) spec$factors <- spec$factors[-k]
    }
  }
  # the rules found no factors ("testing a new gene for pregnancy"): the factors the model reads become the design's
  # factors (the vocabulary's name when it has one, else the model's word; levels when it copied them), and the
  # response it reads becomes the primary outcome when the rules found none; each is listed as read by the model
  if (!length(spec$factors)) {
    # in a comparison (not association or prediction), a gene or line tagged as a marker is the compared factor
    roles <- c("treatment", "dose", "modifier", "group", "time",
               if ((g %||% "") %in% c("treatment_effect", "interaction", "trend", "survival", "time_course")) "marker")
    for (t in terms) {
      if (!(t$role %||% "") %in% roles) next
      w <- tolower(trimws(t$factor %||% "")); if (!nzchar(w)) next
      v <- .sf_find_all(tolower(paste(w, t$evidence %||% "")), "factor")
      nm <- if (length(v)) v[1] else w
      if (nm %in% vapply(spec$factors %||% list(), function(f) f$name %||% "", "")) next
      f <- list(name = nm)
      lv <- unique(trimws(unlist(t$levels))); lv <- lv[nzchar(lv)]
      if (length(lv) >= 2) { f$levels <- as.list(lv); f$n_levels <- length(lv) }
      spec$factors <- c(spec$factors %||% list(), list(f))
      spec$assumptions[[paste0("factors.", nm)]] <- sprintf("read by the intent model from \"%s\"", t$evidence %||% w)
    }
    terms <- lapply(terms, function(t) { t$spec_factor <- .sf_intent_factor(t, spec); t })
    spec$analysis$intent$goal_terms <- terms
  }
  rn <- intent$response$name %||% ""
  if (nzchar(rn) && !nzchar(spec$primary_outcome$name %||% "")) {
    spec$primary_outcome$name <- rn
    spec$assumptions[["primary_outcome.name"]] <- sprintf("read by the intent model from \"%s\"", intent$response$evidence %||% rn)
  }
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
  # the factor the model calls the treatment (or dose) leads: it becomes the design's "treatment" term, so the
  # simulation plants the goal on it and the analysis reports it first ("phosphorus" over "field condition")
  lead <- unique(stats::na.omit(vapply(Filter(function(t) (t$role %||% "") %in% c("treatment", "dose"), terms), `[[`, "", "spec_factor")))
  if (length(lead) && length(spec$factors) > 1) {
    nm <- vapply(spec$factors, function(f) f$name %||% "", "")
    ord <- c(which(nm %in% lead), which(!nm %in% lead))
    if (!identical(ord, seq_along(nm))) {
      spec$factors <- spec$factors[ord]
      spec$assumptions[["factors.order"]] <- sprintf("%s first: the intent model reads it as the treatment", paste(lead, collapse = ", "))
    }
  }
  # levels the question names that the rules did not read ("low phosphorus and high phosphorus"): written as the
  # model copied them, when the factor has no level names and the count agrees
  for (t in terms) {
    lv <- unique(trimws(unlist(t$levels))); lv <- lv[nzchar(lv)]
    if (is.na(t$spec_factor) || length(lv) < 2) next
    k <- which(vapply(spec$factors, function(f) identical(f$name, t$spec_factor), logical(1)))[1]
    f <- spec$factors[[k]]
    if (length(unlist(f$levels)) || (!is.null(f$n_levels) && f$n_levels != length(lv))) next
    f$levels <- as.list(lv); f$n_levels <- length(lv)
    spec$factors[[k]] <- f
    spec$assumptions[[paste0("factors.", f$name, ".levels")]] <- sprintf("%s: as the question names them (read by the intent model)", paste(lv, collapse = ", "))
  }
  unmatched <- vapply(terms, function(t) if (is.na(t$spec_factor)) t$factor %||% "" else "", "")
  unmatched <- unmatched[nzchar(unmatched)]
  if (length(unmatched)) spec$analysis$note <- paste(c(spec$analysis$note, sprintf("intent model named %s, not a factor of this design",
    paste(unmatched, collapse = ", "))), collapse = "; ")
  spec
}
