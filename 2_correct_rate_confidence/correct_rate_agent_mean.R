library(dplyr)
library(readr)
library(ggplot2)
library(patchwork)
library(emmeans)
library(afex)

# Agent list, colours and helpers (Human, GPT, and any added models).
source("0_config.R")

# ----------------------------------------------
# Load correctness for every configured agent that has data
# ----------------------------------------------
CORR_LONG <- load_agent_long("correctness") %>%
  set_cond_factor()

# Agent-level mean (per participant / per agent run)
al_corr <- CORR_LONG %>%
  group_by(Agent, Cond, AgentID) %>%
  summarise(Mean_CR = mean(Correctness), .groups = "drop")

al_corr_stat <- al_corr %>%
  group_by(Agent, Cond) %>%
  summarise(mean_al = mean(Mean_CR), sd_al = sd(Mean_CR), .groups = "drop")

# Question-level mean (per stimulus)
ql_corr <- CORR_LONG %>%
  group_by(Agent, Cond, Qnum) %>%
  summarise(Mean_CR = mean(Correctness), .groups = "drop")

ql_corr_stat <- ql_corr %>%
  group_by(Agent, Cond) %>%
  summarise(mean_ql = mean(Mean_CR), sd_ql = sd(Mean_CR), .groups = "drop")

# ----------------------------------------------
# Save for reuse by later analyses
# ----------------------------------------------
agent_mean_long <- al_corr
write_csv(agent_mean_long, "2_correct_rate_confidence/derived_data/agent_level/correct_rate_long.csv")
write_csv(al_corr_stat,    "2_correct_rate_confidence/derived_data/agent_level/correct_rate_mean_sd.csv")
write_csv(ql_corr,         "2_correct_rate_confidence/derived_data/question_level/correct_rate_long.csv")
write_csv(ql_corr_stat,    "2_correct_rate_confidence/derived_data/question_level/correct_rate_mean_sd.csv")

# -------------------------------------------------
# Box + jitter graph, one panel per agent
# -------------------------------------------------
keys <- agents_present(agent_mean_long$Agent)

make_panel <- function(k) {
  ggplot(agent_mean_long %>% filter(Agent == k), aes(x = Cond, y = Mean_CR)) +
    geom_boxplot(outlier.shape = NA) +
    geom_jitter(width = 0.12, alpha = 0.3, size = 1) +
    labs(x = "Condition", y = "Correct rate") +
    theme_minimal() +
    coord_cartesian(ylim = c(0, 1)) +
    annotate("text", x = 2, y = 0.10, label = AGENT_LABEL_BY_KEY[[k]], size = 5)
}

gcombined <- wrap_plots(lapply(keys, make_panel), nrow = 1) +
  plot_annotation(
    tag_levels = "A",
    title = "Agent mean",
    caption = "",
    theme = theme(plot.tag = element_text(size = 14, face = "bold"))
  )
gcombined
ggsave(
  "2_correct_rate_confidence/figures/correctrate_agent_mean.png",
  gcombined,
  width = 3 * length(keys),
  height = 3,
  dpi = 300
)

# -------------------------------------------------
# ANOVA (mixed: Cond within, Agent between)
# -------------------------------------------------
test_data <- agent_mean_long %>%
  mutate(
    Agent = to_agent_factor(Agent),
    AgentID2 = interaction(Agent, AgentID, drop = TRUE)
  )


correct_rate_anova_output <- function(data, type){
  aov_result <- aov_ez(
    id = "AgentID2",
    dv = "Mean_CR",
    data = data,
    within = "Cond",
    between = "Agent",
    type = 3
  )

  txt_path <- paste0("2_correct_rate_confidence/derived_data/anova/pairs_", type, ".txt")
  sink(txt_path)

  print(aov_result)
  anova_result_df <- as.data.frame(aov_result$anova_table)
  anova_result_df <- cbind(
    Term = rownames(anova_result_df),
    anova_result_df
  )
  rownames(anova_result_df) <- NULL
  print(anova_result_df)
  csv_path <- paste0("2_correct_rate_confidence/derived_data/anova/anova_", type, ".csv")
  write_csv(anova_result_df, csv_path)


  # Post-hoc multiple comparisons
  cat("\n\n## multiple comparisons --- \n")
  cat("# Cond (within) main effect\n")
  pairs_I <- pairs(emmeans(aov_result, ~ Cond), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Agent (between)
  cat("\n# Agent (between)\n")
  pairs_I <- pairs(emmeans(aov_result, ~ Agent), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Cond within each Agent (if interaction is significant)
  cat("\n# Cond within each Agent\n")
  pairs_I <- pairs(emmeans(aov_result, ~ Cond | Agent), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Agent within each Cond
  cat("\n# Agent within each Cond\n")
  pairs_I <- pairs(emmeans(aov_result, ~ Agent | Cond), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  sink()
}
correct_rate_anova_output(test_data, "correct_rate")
