#install.packages("tidyverse")
library(dplyr)
library(readr)

# Agent list, cond_list, cond_label and helpers.
source("0_config.R")

# -------------------------------------------------------
# Read the swept CSVs and collect the max meta_I per
# (agent, id, condition set).
# -------------------------------------------------------

# Use the same agents / participant ids as the sweep step.
CORRECTNESS_CONF <- read.csv("4_conf_correct_vs_incorrect/derived_data/all_correctness_confidence_long.csv")
agent_keys <- agents_present(CORRECTNESS_CONF$Agent)

input_list <- list()
for (a_type in agent_keys) {
  ids <- sort(unique(CORRECTNESS_CONF$AgentID[CORRECTNESS_CONF$Agent == a_type]))
  for (id in ids) {
    for (c_set in cond_list) {
      c_type <- cond_label(c_set)

      input_dir <- "6_meta_I/derived_data/meta_I_cutoff_sweep"
      input_dir <- file.path(input_dir, a_type, c_type)
      filename <- sprintf("%03d.csv", id)
      fpath <- file.path(input_dir, filename)
      if (!file.exists(fpath)) {
        message("skip missing: ", fpath)
        next
      }
      df <- readr::read_csv(fpath, show_col_types = FALSE)

      meta_I_Ir2 <- data.frame(
        Agent = a_type,
        AgentID = id,
        Cond = c_type,
        meta_I = max(df$meta_I.meta_I),
        meta_Ir2 = max(df$meta_I.meta_Ir2)
      )
      input_list[[length(input_list) + 1L]] <- meta_I_Ir2
    }
  }
}

max_meta_I_table <- dplyr::bind_rows(input_list)

write_csv(max_meta_I_table, "6_meta_I/derived_data/max_meta_I_table.csv")

max_meta_I_table %>%
  filter(meta_I == 0) %>%
  arrange(Cond)
