#library(ARTool)
library(dplyr)
library(ggplot2)
library(patchwork)
#install.packages("afex")
library(afex)
library(readr)
library(emmeans)
library(colorspace)   # desaturate()

# Agent list, colours and helpers (Human, GPT, and any added models).
source("0_config.R")

#-------------------------------------------------------------
# Load data for every configured agent that has data and merge
# correctness with confidence on (Agent, AgentID, Cond, Qnum).
#-------------------------------------------------------------
all_correctness <- full_join(
  load_agent_long("correctness"),
  load_agent_long("confidence"),
  by = c("Agent", "AgentID", "Cond", "Qnum")
)

all_correctness$Cond <- factor(all_correctness$Cond,
                               levels = c("2c", "4c", "op"),
                               labels = c("2C", "4C", "OP"))

# This combined long file is consumed by folders 5, 6 and 7.
write.csv(all_correctness, "4_conf_correct_vs_incorrect/derived_data/all_correctness_confidence_long.csv")


#-------------------------------------------------------------
# Confidence for correct and incorrect responses (agent mean)
#-------------------------------------------------------------
plot_df_a <- all_correctness %>%
  group_by(Agent, AgentID, Correctness, Cond) %>%
  summarise(conf_mean = mean(Confidence), .groups = "drop") %>%
  group_by(Agent, Cond, Correctness) %>%
  summarise(
    mean = mean(conf_mean),
    sd   = sd(conf_mean),
    se   = sd(conf_mean) / sqrt(n()),
    n    = n(),
    .groups = "drop"
  ) %>%
  mutate(
    Correctness = factor(Correctness, levels = c(1, 0),
                         labels = c("Correct", "Incorrect")),
    AgentLabel = AGENT_LABEL_BY_KEY[Agent]
  )

box_bar_plot <- function(data, title, base_col){

  col_map <- c(
    "Correct"   = base_col,
    "Incorrect" = desaturate(base_col, amount = 0.8)
  )

  ggplot(data, aes(x = Cond, y = mean, fill = Correctness)) +
    geom_col(position = position_dodge(width = 0.8)) +
    geom_errorbar(
      aes(ymin = mean - sd, ymax = mean + sd),
      width = 0.2,
      position = position_dodge(width = 0.8)
    ) +
    facet_grid(. ~ Correctness) +
    coord_cartesian(ylim = c(0, 100)) +
    scale_fill_manual(values = col_map, name = NULL) +
    labs(x = "Condition", y = "Confidence", title = title) +
    theme(legend.position = "none",
          axis.title.x = element_text(size = 14),
          axis.title.y = element_text(size = 14),
          axis.text.x = element_text(size = 12),
          axis.text.y = element_text(size = 12),
          strip.text = element_text(size = 12),
          plot.title = element_text(hjust = 0.5, color = "grey50", size = 14))
}

keys <- agents_present(all_correctness$Agent)
panels <- lapply(keys, function(k) {
  box_bar_plot(
    plot_df_a %>% filter(Agent == k),
    AGENT_LABEL_BY_KEY[[k]],
    AGENT_COLOR_BY_KEY[[k]]
  )
})

p_combined <- wrap_plots(panels, nrow = 1) +
  plot_annotation(tag_levels = "A")
p_combined

ggsave("4_conf_correct_vs_incorrect/figures/agent_mean.tiff",
       p_combined, dpi = 300, width = 90 * length(keys), units = "mm")
ggsave("4_conf_correct_vs_incorrect/figures/agent_mean.png",
       p_combined, dpi = 300, width = 90 * length(keys), units = "mm")


#-------------------------------------------------------------
# means output
#-------------------------------------------------------------
plot_df_a_aligned <- plot_df_a %>%
  arrange(Agent, Correctness) %>%
  select(Agent, Correctness, Cond, everything())

write.csv(plot_df_a_aligned, "4_conf_correct_vs_incorrect/derived_data/mean_sd_se_agent_mean.csv")


#-------------------------------------------------------------
# ANOVA - agent mean
#   Agent       : between (Human, GPT, ...)
#   Cond        : within (2C, 4C, OP)
#   Correctness : within (Correct, Incorrect)
#-------------------------------------------------------------
anova_df <- all_correctness %>%
  group_by(Agent, Cond, Correctness, AgentID) %>%
  summarise(conf_mean = mean(Confidence), .groups = "drop") %>%
  mutate(
    Agent = to_agent_factor(Agent),
    Correctness = factor(Correctness, levels = c(1, 0),
                         labels = c("Correct", "Incorrect")),
    AgentID = factor(AgentID),
    AgentID2 = interaction(Agent, AgentID, drop = TRUE),
    grp = interaction(Agent, Cond, Correctness, sep = ".", drop = TRUE)
  )

aov_res <- aov_ez(
  id = "AgentID2",
  dv = "conf_mean",
  data = anova_df,
  within = c("Correctness", "Cond"),
  between = "Agent",
  type = 3
)
aov_res

conf_anova_output <- function(aov_res){

  txt_path <- paste0("4_conf_correct_vs_incorrect/derived_data/anova_pairs.txt")
  sink(txt_path)

  print(aov_res)
  anova_res_df <- as.data.frame(aov_res$anova_table)
  anova_res_df <- cbind(
    Term = rownames(anova_res_df),
    anova_res_df
  )
  rownames(anova_res_df) <- NULL
  csv_path <- paste0("4_conf_correct_vs_incorrect/derived_data/anova_.csv")
  write_csv(anova_res_df, csv_path)

  cat("\n\n## multiple comparisons --- \n")
  cat("# A) all cells (Agent x Cond x Correctness)\n")
  emm_all <- emmeans(aov_res, ~ Agent * Cond * Correctness)
  pairs <- pairs(emm_all, adjust = "bonferroni")
  print(pairs)
  cat("p-value: ", as.data.frame(pairs)[,"p.value"], "\n")

  cat("\n\n# B) Agent differences within each Cond x Correctness cell\n")
  emm_agent_in_cells <- emmeans(aov_res, ~ Agent | Cond * Correctness)
  pairs <- pairs(emm_agent_in_cells, adjust = "bonferroni")
  print(pairs)
  cat("p-value: ", as.data.frame(pairs)[,"p.value"], "\n")

  cat("\n\n# C) Cond differences within each Agent x Correctness group\n")
  emm_cond_in_groups <- emmeans(aov_res, ~ Cond | Agent * Correctness)
  pairs <- pairs(emm_cond_in_groups, adjust = "bonferroni")
  print(pairs)
  cat("p-value: ", as.data.frame(pairs)[,"p.value"], "\n")

  cat("\n\n# D) Correct vs Incorrect within each Agent x Cond group\n")
  emm_corr_in_groups <- emmeans(aov_res, ~ Correctness | Agent * Cond)
  pairs <- pairs(emm_corr_in_groups, adjust = "bonferroni")
  print(pairs)
  cat("p-value: ", as.data.frame(pairs)[,"p.value"], "\n")

  sink()
}
conf_anova_output(aov_res)
