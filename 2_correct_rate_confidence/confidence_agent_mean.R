library(dplyr)
library(readr)
library(ggplot2)
library(patchwork)
library(emmeans)
library(afex)

# Agent list, colours and helpers (Human, GPT, and any added models).
source("0_config.R")

# ----------------------------------------------
# Load confidence for every configured agent that has data
# ----------------------------------------------
CONF_LONG <- load_agent_long("confidence") %>%
  set_cond_factor()

# Agent-level mean
al_conf <- CONF_LONG %>%
  group_by(Agent, Cond, AgentID) %>%
  summarise(Mean_conf = mean(Confidence), .groups = "drop")

al_conf_stat <- al_conf %>%
  group_by(Agent, Cond) %>%
  summarise(mean_al = mean(Mean_conf), sd_al = sd(Mean_conf), .groups = "drop")

# Question-level mean
ql_conf <- CONF_LONG %>%
  group_by(Agent, Cond, Qnum) %>%
  summarise(Mean_conf = mean(Confidence), .groups = "drop")

ql_conf_stat <- ql_conf %>%
  group_by(Agent, Cond) %>%
  summarise(mean_ql = mean(Mean_conf), sd_ql = sd(Mean_conf), .groups = "drop")

# ----------------------------------------------
# Save for reuse by later analyses
# ----------------------------------------------
agent_mean_long <- al_conf
write_csv(agent_mean_long, "2_correct_rate_confidence/derived_data/agent_level/confidence_long.csv")
write_csv(al_conf_stat,    "2_correct_rate_confidence/derived_data/agent_level/confidence_mean_sd.csv")
write_csv(ql_conf,         "2_correct_rate_confidence/derived_data/question_level/confidence_long.csv")
write_csv(ql_conf_stat,    "2_correct_rate_confidence/derived_data/question_level/confidence_mean_sd.csv")

# -------------------------------------------------
# Box + jitter graph, one panel per agent
# -------------------------------------------------
keys <- agents_present(agent_mean_long$Agent)

make_panel <- function(k) {
  ggplot(agent_mean_long %>% filter(Agent == k), aes(x = Cond, y = Mean_conf)) +
    geom_boxplot(outlier.shape = NA) +
    geom_jitter(width = 0.12, alpha = 0.3, size = 1) +
    labs(x = "Condition", y = "Confidence") +
    theme_minimal() +
    coord_cartesian(ylim = c(0, 100)) +
    annotate("text", x = 2, y = 10, label = AGENT_LABEL_BY_KEY[[k]], size = 5)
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
  "2_correct_rate_confidence/figures/confidence_agent_mean.png",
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


confidence_anova_output <- function(data, type){
  aov_result <- aov_ez(
    id = "AgentID2",
    dv = "Mean_conf",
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
confidence_anova_output(test_data, "confidence")
