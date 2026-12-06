#!/usr/bin/env Rscript
# search_papers.R -- open-access papers found by a Europe PMC search, one target (a species or an analysis) per run.
#
# harvest_evidence.R + enrich_evidence.R reach papers only through sequencing datasets, so studies that never
# deposit reads (field trials, GWAS phenotyping, survival, dose response, heritability, feeding trials ...) and
# species with little sequencing are thin. This searches Europe PMC methods sections instead, for one target of
# search_targets.tsv, fetches each open-access full text, keeps its methods section and writes the same files
# build_index.py reads:
#   <out>/<key>/methods_text/PMC*.txt   methods sections (local cache, not for redistribution)
#   <out>/<key>/papers.tsv              pmcid, pmid, doi, year, title, journal
#   <out>/<key>/by_study.tsv            one row per paper: study_group = pmcid, technique = the target's label
#   <out>/<key>/study_methods.tsv       methods fields per paper (extract_method_fields, as enrich_evidence.R)
# Papers already in --have (the existing evidence folder) are skipped, so nothing is fetched twice.
#
# Usage (login node, needs internet; resumable: run again and it continues; never overwrites a methods file)
#   Rscript search_papers.R --list
#   Rscript search_papers.R --count all                      # hits per target, no download (quick check)
#   Rscript search_papers.R --target field_trial --out /gpfs_common/share01/maize/ntanduk/design/evidence_search \
#                           --have /gpfs_common/share01/maize/ntanduk/design/evidence
#   bash search_overnight.sh                                 # every target, one tmux window each
#   Away from the cluster (e.g. a laptop): list the PMCIDs already held on the cluster once,
#     ls /gpfs_common/share01/maize/ntanduk/design/evidence/*/methods_text/ | grep '^PMC' | sed 's/.txt$//' > have_pmcids.txt
#   copy have_pmcids.txt over, and pass --have-list have_pmcids.txt (search_overnight.sh: HAVE_LIST=have_pmcids.txt)
local({
  here <- tryCatch(dirname(normalizePath(sub("^--file=", "", grep("^--file=", commandArgs(FALSE), value = TRUE)[1]))),
                   error = function(e) ".")
  if (!file.exists(file.path(here, "search_targets.tsv"))) here <- getwd()
  f <- file.path(here, "enrich_evidence.R")
  if (!file.exists(f)) f <- "enrich_evidence.R"
  source(f)
  assign("HERE", here, envir = globalenv())
})

BATCH <- as.integer(Sys.getenv("PMC_BATCH", "50"))

# NCBI efetch for many PMC papers in one request; returns a list of article XML strings named by PMCID
pmc_batch <- function(ids) {
  x <- NULL
  for (try in 1:4) {
    x <- tryCatch(eu_get("efetch.fcgi", paste0("db=pmc&retmode=xml&id=", paste(sub("^PMC", "", ids), collapse = ","))),
                  error = function(e) NULL)
    if (!is.null(x) && grepl("<pmc-articleset", x, fixed = TRUE)) break
    x <- NULL; Sys.sleep(5 * try)
  }
  if (is.null(x)) return(list())
  arts <- regmatches(x, gregexpr("(?s)<article[\\s>].*?</article>", x, perl = TRUE))[[1]]
  id <- sub(".*>(?:PMC)?([0-9]+)<.*", "PMC\\1",
            regmatches(arts, regexpr("<article-id pub-id-type=\"pmc(?:id)?\">(?:PMC)?[0-9]+<", arts, perl = TRUE)), perl = TRUE)
  if (length(id) != length(arts)) return(list())       # an article without a PMC id: use Europe PMC for this batch
  setNames(as.list(arts), id)
}

read_targets <- function() {
  t <- utils::read.delim(file.path(HERE, "search_targets.tsv"), quote = "", stringsAsFactors = FALSE, check.names = FALSE)
  t$max <- as.integer(t$max)
  t
}

epmc_query <- function(q) paste0("(", q, ") AND OPEN_ACCESS:y AND HAS_FT:y AND SRC:MED")

epmc_count <- function(q) {
  u <- sprintf("%s/search?query=%s&format=json&pageSize=1&resultType=idlist", EPMC, utils::URLencode(epmc_query(q), reserved = TRUE))
  x <- fetch_once(u)
  if (is.null(x) || identical(x, "404")) return(NA_integer_)
  as.integer(jsonlite::fromJSON(x)$hitCount)
}

# newest first, up to n hits with a PMCID
epmc_search <- function(q, n) {
  out <- list(); cursor <- "*"; got <- 0
  while (got < n) {
    u <- sprintf("%s/search?query=%s&format=json&pageSize=1000&resultType=lite&sort=P_PDATE_D%%20desc&cursorMark=%s",
                 EPMC, utils::URLencode(epmc_query(q), reserved = TRUE), utils::URLencode(cursor, reserved = TRUE))
    j <- NULL
    for (try in 1:6) {                      # a throttled reply can be an error or a non-JSON page: wait and retry
      x <- fetch_once(u)
      if (identical(x, "404")) break
      if (!is.null(x)) j <- tryCatch(jsonlite::fromJSON(x, simplifyVector = FALSE), error = function(e) NULL)
      if (!is.null(j)) break
      Sys.sleep(10 * try)
    }
    if (is.null(j)) break
    res <- j$resultList$result
    if (!length(res)) break
    for (r in res) if (!is.null(r$pmcid) && got < n) {
      got <- got + 1
      out[[got]] <- data.frame(pmcid = r$pmcid, pmid = r$pmid %||% "", doi = r$doi %||% "", year = r$pubYear %||% "",
                               title = to_ascii(r$title %||% ""), journal = to_ascii(r$journalTitle %||% ""), stringsAsFactors = FALSE)
    }
    nxt <- j$nextCursorMark
    if (is.null(nxt) || identical(nxt, cursor)) break
    cursor <- nxt
    Sys.sleep(0.5)
  }
  if (!length(out)) return(data.frame(pmcid = character(), pmid = character(), doi = character(), year = character(),
                                      title = character(), journal = character()))
  unique(do.call(rbind, out))
}

`%||%` <- function(a, b) if (is.null(a)) b else a

have_pmcids <- function(roots) {
  roots <- roots[nzchar(roots) & dir.exists(roots)]
  if (!length(roots)) return(character())
  sub("\\.txt$", "", basename(c(character(), unlist(lapply(roots, function(r) Sys.glob(file.path(r, "*", "methods_text", "PMC*.txt")))))))
}

run_target <- function(t, out_root, have_roots) {
  dir <- file.path(out_root, t$key); cache <- file.path(dir, "methods_text")
  dir.create(cache, recursive = TRUE, showWarnings = FALSE)
  message("== ", t$key, " (", t$kind, "): ", t$label)
  pf <- file.path(dir, "papers.tsv")
  if (file.exists(pf)) {
    p <- read_tsv_file(pf); message("  search: done earlier (", nrow(p), " papers listed)")
  } else {
    message("  search: ", epmc_count(t$query), " open-access hits; taking up to ", t$max * 2, " newest")
    p <- epmc_search(t$query, t$max * 2)
    if (!nrow(p)) stop("the search returned no papers (Europe PMC may be refusing requests); nothing written, run again later")
    write_tsv(p, pf)
  }
  others <- setdiff(list.dirs(out_root, recursive = FALSE), dir)          # the other targets of this download
  in_others <- sub("\\.txt$", "", basename(c(character(), unlist(lapply(others, function(o) Sys.glob(file.path(o, "methods_text", "PMC*.txt")))))))
  skip <- unique(c(have_pmcids(have_roots), in_others, get0("HAVE_LIST", ifnotfound = character())))
  miss_f <- file.path(cache, "_unavailable.txt")
  miss <- if (file.exists(miss_f)) readLines(miss_f) else character()
  ids <- setdiff(p$pmcid, skip)
  done <- ids[file.exists(file.path(cache, paste0(ids, ".txt")))]
  todo <- setdiff(ids, c(done, miss))
  need <- max(0, t$max - length(done))
  message(sprintf("  full text: %d listed, %d already elsewhere, %d here, fetching up to %d more", nrow(p), length(intersect(p$pmcid, skip)), length(done), need))
  n_new <- 0
  save_one <- function(id, x) {                    # x: an article's XML, "404", or NULL (transient: next run)
    if (is.null(x)) return(invisible())
    sec <- if (identical(x, "404")) NA_character_ else extract_methods_section(x)
    if (is.na(sec)) { cat(id, file = miss_f, sep = "\n", append = TRUE); return(invisible()) }
    f <- file.path(cache, paste0(id, ".txt"))
    if (!file.exists(f)) { writeLines(sec, f); n_new <<- n_new + 1 }
  }
  # 50 papers per request from NCBI PMC (same JATS XML as Europe PMC); a paper PMC does not return with a body
  # (publisher withholds XML, or the request failed) is fetched from Europe PMC one at a time as before
  for (b in batches(todo, BATCH)) {
    if (n_new >= need) break
    arts <- pmc_batch(b)
    for (id in b) {
      if (n_new >= need) break
      a <- arts[[id]]
      if (!is.null(a) && grepl("<body", a, fixed = TRUE)) save_one(id, a)
      else { save_one(id, fetch_once(sprintf("%s/%s/fullTextXML", EPMC, id))); Sys.sleep(0.3) }
    }
    message("    ", n_new, " / ", need)
  }
  have <- p$pmcid[file.exists(file.path(cache, paste0(p$pmcid, ".txt")))]
  if (!length(have)) { message("  no open-access methods sections"); return(invisible()) }
  mx <- do.call(rbind, lapply(have, function(id)
    cbind(pmcid = id, extract_method_fields(cut_backmatter(paste(readLines(file.path(cache, paste0(id, ".txt")), warn = FALSE), collapse = " "))),
          stringsAsFactors = FALSE)))
  pp <- p[p$pmcid %in% have, ]
  write_tsv(data.frame(study_group = pp$pmcid, technique = t$label, target = t$key, kind = t$kind, stringsAsFactors = FALSE),
            file.path(dir, "by_study.tsv"))
  sm <- merge(data.frame(study_group = pp$pmcid, pmcid = pp$pmcid, pmid = pp$pmid, doi = pp$doi, year = pp$year,
                         confidence = "search", stringsAsFactors = FALSE), mx, by = "pmcid")
  write_tsv(sm, file.path(dir, "study_methods.tsv"))
  message(sprintf("  %s: %d methods sections (%d new this run)", t$key, length(have), n_new))
}

main_search <- function() {
  a <- commandArgs(trailingOnly = TRUE)
  t <- read_targets()
  arg <- function(k, d = "") { i <- match(k, a); if (is.na(i) || i == length(a)) d else a[i + 1] }
  if ("--list" %in% a) { print(t[, c("key", "kind", "label", "max")], row.names = FALSE); return(invisible()) }
  if ("--count" %in% a) {
    keys <- arg("--count", "all"); sel <- if (keys == "all") t else t[t$key %in% strsplit(keys, ",")[[1]], ]
    for (i in seq_len(nrow(sel))) { message(sprintf("%-22s %8s open-access hits", sel$key[i], epmc_count(sel$query[i]))); Sys.sleep(0.3) }
    return(invisible())
  }
  key <- arg("--target"); out <- arg("--out", "evidence_search"); have <- strsplit(arg("--have", ""), ",")[[1]]
  hl <- arg("--have-list")              # a text file of PMCIDs already held (one per line), for runs away from the cluster
  if (nzchar(hl)) assign("HAVE_LIST", unique(trimws(readLines(hl, warn = FALSE))), envir = globalenv())
  if (!nzchar(key) || !key %in% t$key) stop("give --target, one of: ", paste(t$key, collapse = ", "))
  run_target(t[t$key == key, ], out, have)
}

if (sys.nframe() == 0) main_search()
