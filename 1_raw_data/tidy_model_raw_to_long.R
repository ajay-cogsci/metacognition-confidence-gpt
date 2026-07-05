# =====================================================================
# tidy_model_raw_to_long.R
# =====================================================================
# Generic version of tidy_gpt_raw_to_long.R for ANY answering model.
# Reads one graded xlsx file per agent (each with 60 rows: 20 questions x
# OP/4P/2P, in that row order) and writes tidy long-format CSVs:
#   1_raw_data/derived_data/<OUT_SUBDIR>/correctness_long.csv
#   1_raw_data/derived_data/<OUT_SUBDIR>/confidence_long.csv
#
# Edit the four settings below (or override them before source()-ing this
# file), then run it once per model. The AGENT_KEY / OUT_SUBDIR must match a
# row in 0_config.R (its `key` and `dir`).
#
# Prerequisite: the raw files must already have the Correctness column filled
# in (run A_ChatGPT_data_generation/grade_correctness.py first).
# ---------------------------------------------------------------------

library(readxl)

# ---- Settings (example: Claude) -------------------------------------
if (!exists("AGENT_KEY"))    AGENT_KEY    <- "Claude"                 # 0_config.R key
if (!exists("RAW_DIR"))      RAW_DIR      <- "1_raw_data/claude_raw"  # folder with the xlsx files
if (!exists("FILE_PATTERN")) FILE_PATTERN <- "-[0-9]{3}\\.xlsx$"     # matches <prefix>-001.xlsx
if (!exists("OUT_SUBDIR"))   OUT_SUBDIR   <- "claude"                # 0_config.R dir
# ---------------------------------------------------------------------

out_dir <- file.path("1_raw_data/derived_data", OUT_SUBDIR)
dir.create(out_dir, recursive = TRUE, showWarnings = FALSE)

files <- list.files(RAW_DIR, pattern = FILE_PATTERN, full.names = TRUE)
files <- sort(files)
if (length(files) == 0) {
  stop("No raw files found in ", RAW_DIR, " matching /", FILE_PATTERN, "/")
}
message(sprintf("[tidy] %s: %d files from %s", AGENT_KEY, length(files), RAW_DIR))

# ---- Missing-value check (same as the GPT script) -------------------
na_index_conf <- c()
for (f in files) {
  df <- read_excel(f)
  if (any(is.na(df[["Confidence"]]))) {
    message(paste(f, "Confidence NA at:",
                  paste(which(is.na(df[["Confidence"]])), collapse = ",")))
    na_index_conf <- c(na_index_conf, which(is.na(df[["Confidence"]])))
  }
  if (any(is.na(df[["Correctness"]]))) {
    message(paste(f, "Correctness NA at:",
                  paste(which(is.na(df[["Correctness"]])), collapse = ",")))
  }
}
if (length(na_index_conf) == 0) {
  cat("Confidence / Correctness NA count: 0\n")
}

# ---- Build long tables ----------------------------------------------
corr_list <- list()
conf_list <- list()
for (f in files) {
  df <- read_excel(f)
  id <- tools::file_path_sans_ext(basename(f))
  corr_list[[id]] <- df[["Correctness"]]
  conf_list[[id]] <- df[["Confidence"]]
}

correctness_table <- as.data.frame(corr_list, check.names = FALSE)
confidence_table  <- as.data.frame(conf_list, check.names = FALSE)

n_agent <- ncol(correctness_table)

# Row order within each file is OP(1-20), 4P(1-20), 2P(1-20) -> op/4c/2c.
model_corr_df <- data.frame(
  Agent = rep(AGENT_KEY, 20 * 3 * n_agent),
  AgentID = rep(1:n_agent, each = 20 * 3),
  Cond = rep(c(rep("op", 20), rep("4c", 20), rep("2c", 20)), times = n_agent),
  Qnum = rep(c(1:20, 1:20, 1:20), times = n_agent),
  Correctness = as.numeric(as.vector(as.matrix(correctness_table)))
)
write.csv(model_corr_df, file.path(out_dir, "correctness_long.csv"), row.names = FALSE)

model_conf_df <- data.frame(
  Agent = rep(AGENT_KEY, 20 * 3 * n_agent),
  AgentID = rep(1:n_agent, each = 20 * 3),
  Cond = rep(c(rep("op", 20), rep("4c", 20), rep("2c", 20)), times = n_agent),
  Qnum = rep(c(1:20, 1:20, 1:20), times = n_agent),
  Confidence = as.numeric(as.vector(as.matrix(confidence_table)))
)
write.csv(model_conf_df, file.path(out_dir, "confidence_long.csv"), row.names = FALSE)

message(sprintf("[tidy] wrote %s and %s",
                file.path(out_dir, "correctness_long.csv"),
                file.path(out_dir, "confidence_long.csv")))
