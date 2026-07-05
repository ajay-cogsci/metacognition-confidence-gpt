#install.packages("tidyverse")
library(dplyr)
library(readr)
library(emmeans)
library(afex)
library(tidyr)
library(ggplot2)
library(patchwork)

# Agent list, colours and helpers.
source("0_config.R")

max_meta_I_table <- read_csv("6_meta_I/derived_data/max_meta_I_table.csv")

keys <- agents_present(max_meta_I_table$Agent)


# -------------------------------------------------------
# meta_I histograms, one panel per agent
# -------------------------------------------------------
breaks <- seq(0, 0.8, by = 0.05)

make_hist <- function(k) {
  ggplot(max_meta_I_table %>% filter(Agent == k),
         aes(x = meta_I, fill = Cond)) +
    geom_histogram(breaks = breaks, alpha = 0.4, position = "identity") +
    coord_cartesian(ylim = c(0, 50)) +
    labs(title = AGENT_LABEL_BY_KEY[[k]], x = "meta-I", y = "Count",
         fill = "Condition")
}

g_hist <- wrap_plots(lapply(keys, make_hist), nrow = 1)
g_hist
#ggsave(
#  filename = file.path("6_meta_I/figures", "meta_I_histogram.png"),
#  plot = g_hist,  width = 90 * length(keys),  height = 85,  units = "mm", dpi = 300
#)


# -------------------------------------------------------
# meta_I summary
# -------------------------------------------------------

# meta-I == 0 check
max_meta_I_table %>%
  filter(meta_I == 0 | is.na(meta_I)) %>%
  arrange(Cond)

meta_I_mean <- max_meta_I_table %>%
  mutate(
    Cond = factor(Cond, levels = c("All", "2C", "4C", "OP")),
    Agent = factor(Agent, levels = keys)
  ) %>%
  arrange(Cond) %>%
  group_by(Agent, Cond) %>%
  summarise(
    n = sum(!is.na(meta_I)),
    n2 = sum(!is.na(meta_Ir2)),
    mI_mean = mean(meta_I, na.rm = TRUE),
    mI_sd = sd(meta_I, na.rm = TRUE),
    mIr2_mean = mean(meta_Ir2, na.rm = TRUE),
    mIr2_sd = sd(meta_Ir2, na.rm = TRUE),
    .groups = "drop"
  )

#write_csv(meta_I_mean, "6_meta_I/derived_data/meta_I_mean.csv")

mIm <- meta_I_mean %>%
  select(Agent, Cond, mI_mean, mIr2_mean) %>%
  pivot_wider(
    names_from  = Agent,
    values_from = c(mI_mean, mIr2_mean)
  )

# -------------------------------------------------------
# meta_I across conditions
# -------------------------------------------------------

p_metaI <- ggplot(max_meta_I_table %>%
        mutate(
          Cond = factor(Cond, levels = c("All", "2C", "4C", "OP")),
          Agent = to_agent_factor(Agent)
        ) %>%
        arrange(Cond),
        aes(x = Cond, y = meta_I, fill = Agent)) +
  geom_boxplot(na.rm = TRUE, outlier.shape = NA) +
  geom_jitter(
    position = position_jitterdodge(jitter.width = 0.15, dodge.width = 0.75),
    alpha = 0.4, size = 1, na.rm = TRUE
  ) +
  scale_y_continuous(limits = c(0, 1)) +
  agent_fill_scale() +
  labs(title = "meta-I", x = "Condition", y = "meta-I") +
  theme_minimal() +
  theme(
    legend.title = element_blank(),
    legend.position = c(0.2, 0.75),
    legend.justification = c(0.5, 0),
    legend.background = element_rect(fill = "white", color = NA)
  )
p_metaI

#ggsave(
#  filename = file.path("6_meta_I/figures", "boxbar_meta_I.png"),
#  plot = p_metaI,  width = 100,  height = 85,  units = "mm", dpi = 300
#)

p_metaIr2 <- ggplot(max_meta_I_table %>%
                mutate(Cond = factor(Cond, levels = c("All", "2C", "4C", "OP")),
                       Agent = to_agent_factor(Agent)
              ) %>%
              arrange(Cond),
              aes(x = Cond, y = meta_Ir2, fill = Agent)) +
  geom_boxplot(na.rm = TRUE, outlier.shape = NA) +
  geom_jitter(
    position = position_jitterdodge(jitter.width = 0.15, dodge.width = 0.75),
    alpha = 0.4, size = 1, na.rm = TRUE
  ) +
  scale_y_continuous(limits = c(0, 1)) +
  agent_fill_scale() +
  labs(title = "meta-Ir2", x = "Condition", y = "meta-Ir2") +
  theme_classic() +
  theme(
    legend.title = element_blank(),
    legend.position = c(0.2, 0.75),
    legend.justification = c(0.5, 0),
    legend.background = element_rect(fill = scales::alpha("white", 0.2), color = NA)
  )
p_metaIr2

#ggsave(
#  filename = file.path("6_meta_I/fig", "boxbar_meta_Ir2.png"),
#  plot = p_metaIr2,  width = 100,  height = 85,  units = "mm", dpi = 300
#)



# ------------------------------------------------
# meta-I analysed with a mixed ANOVA:
#   Agent (between), Condition 2C/4C/OP (within).
# ------------------------------------------------

meta_I_test <- max_meta_I_table %>%
  filter(Cond %in% c("2C", "4C", "OP")) %>%
  mutate(
    Agent = to_agent_factor(Agent),
    Cond  = factor(Cond, levels = c("2C", "4C", "OP")),
    AgentID2 = interaction(Agent, AgentID, drop = TRUE)
  )

meta_I_anova_output <- function(data, meta_I_type){
  aov_metaI <- aov_ez(
    id = "AgentID2",
    dv = meta_I_type,
    data = data,
    within = "Cond",
    between = "Agent",
    type = 3
  )

  txt_path <- paste0("6_meta_I/derived_data/anova_pairs_", meta_I_type, ".txt")
  sink(txt_path)

  print(aov_metaI)
  anova_metaI_df <- as.data.frame(aov_metaI$anova_table)
  anova_metaI_df <- cbind(
    Term = rownames(anova_metaI_df),
    anova_metaI_df
  )
  rownames(anova_metaI_df) <- NULL
  csv_path <- paste0("6_meta_I/derived_data/anova_", meta_I_type, ".csv")
  write_csv(anova_metaI_df, csv_path)

  # Post-hoc multiple comparisons
  cat("\n\n## multiple comparisons --- \n")
  cat("# Cond (within) main effect\n")
  pairs_I <- pairs(emmeans(aov_metaI, ~ Cond), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Agent (between)
  cat("\n# Agent (between)\n")
  pairs_I <- pairs(emmeans(aov_metaI, ~ Agent), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Cond within each Agent
  cat("\n# Cond within each Agent\n")
  pairs_I <- pairs(emmeans(aov_metaI, ~ Cond | Agent), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  # Agent within each Cond
  cat("\n# Agent within each Cond\n")
  pairs_I <- pairs(emmeans(aov_metaI, ~ Agent | Cond), adjust = "bonferroni")
  print(pairs_I)
  cat("p-value: ", as.data.frame(pairs_I)[,"p.value"], "\n")
  sink()
}


meta_I_anova_output(meta_I_test, "meta_I")
meta_I_anova_output(meta_I_test, "meta_Ir2")
