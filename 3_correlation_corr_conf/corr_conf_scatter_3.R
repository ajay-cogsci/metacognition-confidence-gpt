library(readxl)
library(dplyr)
library(ggplot2)
library(patchwork)

# Agent list, colours, shapes and helpers.
source("0_config.R")

sink_flag = TRUE

#-------------------------------------------------------------
# Stimulus-level (question-level) mean
#-------------------------------------------------------------
corr_rate_s <- read.csv("2_correct_rate_confidence/derived_data/question_level/correct_rate_long.csv", stringsAsFactors = FALSE)
conf_s <- read.csv("2_correct_rate_confidence/derived_data/question_level/confidence_long.csv", stringsAsFactors = FALSE)

merged_df_s <- full_join(corr_rate_s, conf_s, by = c("Agent", "Cond", "Qnum"))

write.csv(merged_df_s, "3_correlation_corr_conf/derived_data/correct_rate_conf/s_mean.csv")


#-------------------------------------------------------------
# Pearson correlation
#-------------------------------------------------------------
calc_pearson <- function(merged_df, s_or_a, sink_flag = FALSE){

  if (sink_flag) {
    print("sink flag: ON")
    filename <- paste0(s_or_a, "_mean.txt")
    sink(file.path("3_correlation_corr_conf/derived_data/pearson", filename))
    on.exit(sink(), add = TRUE)
  }

  print(paste0("## ", s_or_a, " mean"))
  for (agent in agents_present(merged_df$Agent)) {
    cr <- merged_df %>% filter(Agent == agent) %>% pull(Mean_CR)
    cf <- merged_df %>% filter(Agent == agent) %>% pull(Mean_conf)
    print(paste0("#", agent))
    cor <- cor.test(cr, cf)
    print(cor)
    print("p.value --- ")
    print(cor$p.value)
    print("- - - - - -")
  }
}

calc_pearson(merged_df_s, "s", sink_flag)


#-------------------------------------------------------------
# Slope test (does the correct-rate -> confidence slope differ?)
#-------------------------------------------------------------
calc_lm <- function(merged_df, s_or_a, sink_flag = FALSE){

  keys <- agents_present(merged_df$Agent)
  # Order Agent by the config (Human first) so the interaction model uses the
  # same reference level as the original analysis.
  merged_df$Agent <- factor(merged_df$Agent, levels = keys)

  if (sink_flag) {
    print("sink flag: ON")
    filename <- paste0(s_or_a, "_mean.txt")
    sink(file.path("3_correlation_corr_conf/derived_data/lm", filename))
    on.exit(sink(), add = TRUE)
  }

  print(paste0("## ", s_or_a, " mean"))
  print("# Interaction model: slope differences between agents")
  fit <- lm(Mean_conf ~ Mean_CR * Agent, data = merged_df)
  print(summary(fit))
  print(summary(fit)[[4]][, 4])

  betas <- setNames(numeric(length(keys)), keys)
  for (agent in keys) {
    print(paste0("# ", agent, ": slope vs 0"))
    fit_a <- lm(Mean_conf ~ Mean_CR, data = merged_df %>% filter(Agent == agent))
    print(summary(fit_a))
    print(summary(fit_a)[[4]][, 4])
    betas[[agent]] <- fit_a$coefficients[["Mean_CR"]]
  }
  return(betas)
}

beta_s <- calc_lm(merged_df_s, "s", sink_flag)

#-------------------------------------------------------------
# Plot
#-------------------------------------------------------------
plot_basic_scatter <- function(all_average, level){
  all_average <- all_average %>% mutate(AgentF = to_agent_factor(Agent))
  ggplot(all_average, aes(x = Mean_CR, y = Mean_conf)) +
    geom_point(aes(fill = AgentF, shape = AgentF),
               size = 2.7, stroke = 0.3, alpha = 0.4) +
    scale_shape_manual(values = AGENT_SHAPE_BY_LABEL, name = "") +
    agent_fill_scale(name = "") +
    scale_x_continuous(limits = c(0, 1)) +
    scale_y_continuous(limits = c(0, 100)) +
    labs(title = paste0(level, "-level mean"),
         x = "Correct rate", y = "Confidence [%]") +
    theme_minimal() +
    theme(
      plot.title = element_text(hjust = 0.5, color = "grey50", size = 14),
      aspect.ratio = 1,
      legend.position = c(0.95, 0.05),
      legend.justification = c("right", "bottom"),
      axis.title.x = element_text(size = 14),
      axis.title.y = element_text(size = 14),
      axis.text.x = element_text(size = 12),
      axis.text.y = element_text(size = 12),
      legend.text = element_text(size = 12)
    )
}

# Add per-agent regression lines and beta labels (stacked from x0/y0).
add_lm_line <- function(p, all_average, beta, x0, y0, dy = 12){
  all_average <- all_average %>% mutate(AgentF = to_agent_factor(Agent))
  keys <- names(beta)
  label_df <- data.frame(
    AgentF = to_agent_factor(keys),
    x = x0,
    y = y0 - dy * (seq_along(keys) - 1),
    lab = paste0("italic(beta) == '", sprintf("%.1f", as.numeric(beta)), "'"),
    stringsAsFactors = FALSE
  )

  p +
    geom_smooth(
      data = all_average,
      aes(x = Mean_CR, y = Mean_conf, color = AgentF),
      method = "lm", se = FALSE, linewidth = 0.8
    ) +
    geom_text(
      data = label_df,
      aes(x = x, y = y, label = lab, color = AgentF),
      inherit.aes = FALSE, hjust = 0, vjust = 1, size = 4,
      show.legend = FALSE, parse = TRUE
    ) +
    agent_color_scale(name = "") +
    guides(fill = "none", shape = "none")
}

p <- plot_basic_scatter(merged_df_s, "Stimulus")
p2_q_mean <- add_lm_line(p, merged_df_s, beta_s, x0 = 0.05, y0 = 95)
p2_q_mean

ggsave("3_correlation_corr_conf/figures/scatter_q_mean.png",
       p2_q_mean, dpi = 300, width = 85, height = 85, units = "mm")


#-------------------------------------------------------------
# Agent-level (subject-level) mean
#-------------------------------------------------------------
corr_rate_a <- read.csv("2_correct_rate_confidence/derived_data/agent_level/correct_rate_long.csv", stringsAsFactors = FALSE)
conf_a <- read.csv("2_correct_rate_confidence/derived_data/agent_level/confidence_long.csv", stringsAsFactors = FALSE)

merged_df_a <- full_join(corr_rate_a, conf_a, by = c("Agent", "Cond", "AgentID"))

write.csv(merged_df_a, "3_correlation_corr_conf/derived_data/correct_rate_conf/a_mean.csv")


calc_pearson(merged_df_a, "a", sink_flag)

beta_a <- calc_lm(merged_df_a, "a", sink_flag)

p_a <- plot_basic_scatter(merged_df_a, "Agent")
p2_a_mean <- add_lm_line(p_a, merged_df_a, beta_a, x0 = 0.02, y0 = 95)
p2_a_mean

ggsave("3_correlation_corr_conf/figures/scatter_a_mean.png",
       p2_a_mean, dpi = 300, width = 85, height = 85, units = "mm")


#-------------------------------------------------------------
# Combine
#-------------------------------------------------------------
p_combined <- (p2_q_mean | p2_a_mean) + plot_annotation(tag_levels = "A")
p_combined

dir.create("3_correlation_corr_conf/figures/tiff", recursive = TRUE, showWarnings = FALSE)
ggsave("3_correlation_corr_conf/figures/scatter_combined.png",
       p_combined, dpi = 300, width = 180, units = "mm")
ggsave("3_correlation_corr_conf/figures/tiff/scatter_combined.tiff",
       p_combined, dpi = 300, width = 180, units = "mm")
