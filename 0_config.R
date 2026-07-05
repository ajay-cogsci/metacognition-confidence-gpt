# =====================================================================
# 0_config.R  --  Central configuration for the analysis pipeline
# =====================================================================
# Defines the set of "agents" (participant groups) that every analysis in
# folders 2..7 compares. "Human" and "GPT" reproduce the original study;
# add rows to AGENTS to include additional LLMs (Claude, Gemini, ...) as
# further agents. Nothing else in the pipeline hardcodes the agent list.
#
# Each agent:
#   key   : internal id stored in the "Agent" column of the long CSVs
#   label : name shown in figures and ANOVA output
#   color : fill/line colour in plots
#   dir   : subfolder of 1_raw_data/derived_data/<dir>/ that holds this
#           agent's correctness_long.csv and confidence_long.csv
#
# To add a model: generate + grade its data, run the generic tidy script
# (1_raw_data/tidy_model_raw_to_long.R) to create its derived_data folder,
# add a row here, then re-run folders 2..7 in order.
# ---------------------------------------------------------------------

AGENTS <- data.frame(
  key   = c("Human",   "GPT",     "Claude"),
  label = c("Humans",  "GPT-4",   "Claude"),
  color = c("#1f77b4", "#ff7f0e", "#2ca02c"),
  dir   = c("human",   "gpt",     "claude"),
  shape = c(21,        24,        22),        # fillable ggplot shapes (21-25)
  stringsAsFactors = FALSE
)

# Condition sets used by the meta-I sweep (folder 6). Kept here so scripts
# 1_sweep_cutoff.R and 2_select_max_meta_I.R share one definition.
cond_list <- list(c("2C"), c("4C"), c("OP"), c("2C", "4C", "OP"))

# Folder name for a condition set: the single condition, or "All" for the
# combined set. Shared by the meta-I scripts.
cond_label <- function(x) {
  if (length(x) == 1) x else "All"
}

# --- Derived helpers -------------------------------------------------

# Named colour vector keyed by plot label (extra entries are ignored by
# ggplot, so it is safe to include agents not present in a given dataset).
AGENT_COLOR_BY_LABEL <- stats::setNames(AGENTS$color, AGENTS$label)
AGENT_COLOR_BY_KEY   <- stats::setNames(AGENTS$color, AGENTS$key)
AGENT_LABEL_BY_KEY   <- stats::setNames(AGENTS$label, AGENTS$key)
AGENT_SHAPE_BY_LABEL <- stats::setNames(AGENTS$shape, AGENTS$label)

# Convert a vector of agent keys to a factor labelled for display, dropping
# any configured agents that are absent from the data.
to_agent_factor <- function(x) {
  droplevels(factor(x, levels = AGENTS$key, labels = AGENTS$label))
}

# Keys of configured agents that are actually present in a data frame's
# Agent column, in the configured order.
agents_present <- function(x) {
  AGENTS$key[AGENTS$key %in% unique(x)]
}

# ggplot scales that work for any subset of the configured agents.
agent_fill_scale  <- function(...) ggplot2::scale_fill_manual(values = AGENT_COLOR_BY_LABEL, ...)
agent_color_scale <- function(...) ggplot2::scale_color_manual(values = AGENT_COLOR_BY_LABEL, ...)

# Read and row-bind an agent's long CSVs across all configured agents whose
# files exist. kind is "correctness" or "confidence". Missing agents are
# skipped with a message so the pipeline runs before every model is generated.
load_agent_long <- function(kind, base = "1_raw_data/derived_data") {
  stopifnot(kind %in% c("correctness", "confidence"))
  # Keep only the standard columns so agents with extra helper columns (e.g.
  # the human confidence file carries a "row" column) bind cleanly.
  value_col <- if (kind == "correctness") "Correctness" else "Confidence"
  keep <- c("Agent", "AgentID", "Cond", "Qnum", value_col)
  parts <- list()
  for (i in seq_len(nrow(AGENTS))) {
    f <- file.path(base, AGENTS$dir[i], paste0(kind, "_long.csv"))
    if (file.exists(f)) {
      d <- utils::read.csv(f, stringsAsFactors = FALSE)
      missing <- setdiff(keep, names(d))
      if (length(missing)) {
        stop(sprintf("%s is missing column(s): %s", f, paste(missing, collapse = ", ")))
      }
      parts[[length(parts) + 1L]] <- d[, keep]
    } else {
      message(sprintf("[config] skipping agent '%s': %s not found",
                      AGENTS$key[i], f))
    }
  }
  if (length(parts) == 0L) {
    stop("No agent data found under ", base,
         ". Run the tidy scripts in 1_raw_data/ first.")
  }
  do.call(rbind, parts)
}

# Standardise the Cond column to ordered factor 2C < 4C < OP (raw keys are
# lowercase op/4c/2c in the long CSVs).
set_cond_factor <- function(df, levels = c("2c", "4c", "op"),
                            labels = c("2C", "4C", "OP")) {
  df$Cond <- factor(df$Cond, levels = levels, labels = labels)
  df
}

message(sprintf("[config] agents configured: %s",
                paste(AGENTS$key, collapse = ", ")))
