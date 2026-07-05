library(readr)
library(dplyr)
#install.packages('Epi')
library('Epi')
library(ggplot2)
library(emmeans)
library(afex)

# Agent list, colours and helpers (Human, GPT, and any added models).
source("0_config.R")

corr_conf <- read_csv("4_conf_correct_vs_incorrect/derived_data/all_correctness_confidence_long.csv")


calc_auc_by_agent <- function(df, agent_value, cond_value) {
  df %>%
    filter(Agent == agent_value, Cond == cond_value) %>%
    group_by(AgentID) %>%
    group_modify(~{
      temp <- .x %>%
        group_by(Correctness, Cond, Qnum) %>%
        summarise(conf_mean = mean(Confidence, na.rm = TRUE), .groups = "drop") %>%
        filter(!is.na(conf_mean)) %>%
        mutate(Correctness = as.integer(Correctness))

      if (dplyr::n_distinct(temp$Correctness) < 2 || var(temp$conf_mean) == 0) {
        return(tibble(AUC = NA_real_))
      }

      roc <- ROC(test = temp$conf_mean, stat = temp$Correctness, plot = "n")
      tibble(AUC = roc$AUC)
    }) %>%
    ungroup() %>%
    mutate(Agent = agent_value, Cond = cond_value) %>%
    select(Agent, Cond, AgentID, AUC)
}

# One AUROC per (present agent) x (condition).
agent_keys <- agents_present(corr_conf$Agent)
conds <- c("2C", "4C", "OP")
combos <- expand.grid(agent = agent_keys, cond = conds, stringsAsFactors = FALSE)

auc_all <- bind_rows(lapply(seq_len(nrow(combos)), function(i) {
  calc_auc_by_agent(corr_conf, combos$agent[i], combos$cond[i])
}))

auc_all <- bind_rows(
  auc_all,
  auc_all %>%
    filter(Cond %in% conds) %>%
    mutate(Cond = "ALL")
) %>%
  mutate(Cond = factor(Cond, levels = c("ALL", "2C", "4C", "OP"))) %>%
  mutate(Agent = to_agent_factor(Agent)) %>%
  arrange(Agent, Cond)


auc_all_mean <- auc_all %>%
  group_by(Agent, Cond) %>%
  summarise(
    n = sum(!is.na(AUC)),
    AUC_mean = mean(AUC, na.rm = TRUE),
    AUC_sd   = sd(AUC, na.rm = TRUE),
    .groups = "drop"
  ) %>%
  mutate(Cond = factor(Cond, levels = c("ALL", "2C", "4C", "OP"))) %>%
  arrange(Agent, Cond)

write_csv(auc_all_mean, "5_AUROC/derived_data/mean_sd.csv")



p_AUROC <- ggplot(auc_all, aes(x = Cond, y = AUC, fill = Agent)) +
  geom_boxplot(na.rm = TRUE, outlier.shape = NA) +
  geom_jitter(
    position = position_jitterdodge(jitter.width = 0.15, dodge.width = 0.75),
    alpha = 0.25,
    size = 1,
    na.rm = TRUE
  ) +
  scale_y_continuous(limits = c(0, 1)) +
  agent_fill_scale() +
  labs(x = "Condition", y = "AUROC2") +
  theme_classic() +
  theme(
    legend.title = element_blank(),
    legend.position = c(0.8, 0.02),
    legend.justification = c(0.5, 0),
    legend.background = element_rect(fill = "white", color = NA)
  )
p_AUROC
#ggsave("5_AUROC/figures/AUROC_box_bar_agent-level.png",
#       p_AUROC, dpi = 300, width = 85, height = 85, units = "mm")




# ------------------------------------------------
# AUROC values analysed with a mixed ANOVA:
#   Agent (between), Condition 2C/4C/OP (within).
# ------------------------------------------------

auc_test <- auc_all %>%
  filter(Cond %in% c("2C", "4C", "OP")) %>%
  mutate(
    Cond = droplevels(Cond),
    AgentID2 = interaction(Agent, AgentID, drop = TRUE)
  )


auc_anova_output <- function(data, sink_flag){

  aov_auc <- aov_ez(
    id = "AgentID2",
    dv = "AUC",
    data = data,
    within = "Cond",
    between = "Agent",
    type = 3
  )

  if (sink_flag) {
    print("sink flag: ON")
    filename <- "anova_pairs.txt"
    sink(file.path("5_AUROC/derived_data", filename))
    on.exit(sink(), add = TRUE)
  }

  print(aov_auc)
  print("p.value - - - - ")
  print( aov_auc$anova_table$`Pr(>F)` )
  print(" - - - - ")
  anova_auc_df <- as.data.frame(aov_auc$anova_table)
  anova_auc_df <- cbind(
    Term = rownames(anova_auc_df),
    anova_auc_df
  )
  rownames(anova_auc_df) <- NULL
  csv_path <- paste0("5_AUROC/derived_data/anova_", "auc", ".csv")
  write_csv(anova_auc_df, csv_path)

  # Post-hoc multiple comparisons
  cat("\n\n## multiple comparisons --- \n")
  cat("# Cond (within) main effect\n")
  pairs_I <- pairs(emmeans(aov_auc, ~ Cond), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Agent (between)
  cat("\n# Agent (between)\n")
  pairs_I <- pairs(emmeans(aov_auc, ~ Agent), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Cond within each Agent
  cat("\n# Cond within each Agent\n")
  pairs_I <- pairs(emmeans(aov_auc, ~ Cond | Agent), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Agent within each Cond
  cat("\n# Agent within each Cond\n")
  pairs_I <- pairs(emmeans(aov_auc, ~ Agent | Cond), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
}


auc_anova_output(auc_test, TRUE)
