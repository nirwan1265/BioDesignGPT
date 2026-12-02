test_that("subsamples never add replicates", {
  r <- explain_replication("chamber", 2, sampling = "subsamples", k = 20, inner = "plants")
  expect_equal(r$n_independent, 2L)
  expect_equal(r$fix$subsamples_per_unit, 20L)
  expect_equal(r$fix$measurement_unit, "plants")
  expect_match(r$lines[2], "does not add replicates: n stays 2")
  expect_true(any(grepl("only 2 per group", r$warnings)))
})

test_that("pooling inside a unit keeps n; pooling across units divides it", {
  w <- explain_replication("pot", 6, sampling = "pool_within", k = 10, inner = "plants")
  expect_equal(w$n_independent, 6L)
  expect_equal(w$fix$design.reps, 6L)
  a <- explain_replication("pot", 12, sampling = "pool_across", k = 3)
  expect_equal(a$n_independent, 4L)
  expect_equal(a$fix$design.reps, 4L)
  expect_equal(a$analysis_unit, "pool of 3 pot")
  expect_match(a$lines[2], "n = 4, not 12")
  b <- explain_replication("fly vial", 10, sampling = "pool_across", k = 4)
  expect_true(any(grepl("left over", b$warnings)))
})

test_that("repeated measures do not multiply n and set the within-unit factor", {
  r <- explain_replication("cow", 5, repeated = TRUE, times = 4, repeated_factor = "day")
  expect_equal(r$n_independent, 5L)
  expect_equal(r$fix$repeated_factors, list("day"))
  expect_match(r$lines[2], "does not multiply n")
  expect_equal(explain_replication("cow", 5, repeated = FALSE)$fix$repeated_factors, list())
})

test_that("one unit per group is flagged as no replication, and bad input stops", {
  r <- explain_replication("tank", 1)
  expect_true(any(grepl("no replication", r$warnings)))
  expect_error(explain_replication("", 3), "unit")
  expect_error(explain_replication("pot", 0), "at least 1")
})
