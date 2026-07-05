library(ggplot2)
library(dplyr)
library(patchwork)
library(colorspace)   # desaturate()

# Agent list, colours and helpers.
source("0_config.R")

conf_corr_all_long <- read.csv("4_conf_correct_vs_incorrect/derived_data/all_correctness_confidence_long.csv")

fxp_df <- conf_corr_all_long %>%
  mutate(
    Cond = factor(Cond, levels = c("2C", "4C", "OP"), labels = c("2C", "4C", "OP"))
  ) %>%
  group_by(Agent, Cond, Qnum) %>%
  summarise(correct_rate = mean(Correctness), .groups = "drop") %>%
  mutate(correct_rate_adj = case_when(
    Cond == "2C" ~ (correct_rate - 0.5)  / (1 - 0.5),
    Cond == "4C" ~ (correct_rate - 0.25) / (1 - 0.25),
    Cond == "OP" ~ correct_rate
  )) %>%
  group_by(Agent) %>%
  mutate(
    # Split the unique adjusted correct-rates into 4 discriminability bins.
    correct_rate_bin4 =
      {
        u <- sort(unique(correct_rate_adj))
        bin_u <- ntile(u, 4)
        bin_u[match(correct_rate_adj, u)]
      }
  ) %>%
  ungroup() %>%
  arrange(Agent, correct_rate_adj)


discriminability <- conf_corr_all_long %>%
  mutate(
    Cond = factor(Cond, levels = c("2C", "4C", "OP"), labels = c("2C", "4C", "OP"))
  ) %>%
  left_join(
    fxp_df %>% select(Agent, Cond, Qnum, correct_rate_bin4),
    by = c("Agent", "Cond", "Qnum")
  )


fxp_summary <- function(agent_key) {
  discriminability %>%
    filter(Agent == agent_key) %>%
    group_by(Correctness, correct_rate_bin4) %>%
    summarise(
      conf_mean = mean(Confidence),
      conf_median = median(Confidence),
      conf_sd = sd(Confidence),
      q1 = quantile(Confidence, 0.25),
      q3 = quantile(Confidence, 0.75),
      .groups = "drop"
    )
}

# graph
fxp_graph <- function(data, base_col, title_label){
  col_map <- c(
    "Correct"   = base_col,
    "Incorrect" = desaturate(base_col, amount = 0.8)
  )
  lt_map <- c("Correct" = "solid", "Incorrect" = "longdash")

  data <- data %>%
    mutate(Correctness = factor(Correctness, levels = c(1, 0),
                                labels = c("Correct", "Incorrect")))
  ggplot(data,
         aes(x = correct_rate_bin4, y = conf_mean,
             color = Correctness, linetype = Correctness, group = Correctness)) +
    geom_line(linewidth = 1) +
    geom_point(size = 4) +
    coord_cartesian(ylim = c(0, 100)) +
    scale_color_manual(values = col_map, name = NULL) +
    scale_linetype_manual(values = lt_map, name = NULL) +
    labs(title = title_label, x = "Discriminability", y = "Confidence [%]",
         color = "Correctness") +
    guides(color = guide_legend(title = NULL, nrow = 2)) +
    theme_minimal() +
    theme(
      legend.position = c(0.98, 0.02),
      legend.justification = c(1, 0),
      legend.direction = "horizontal",
      legend.background = element_rect(fill = NA, color = NA),
      legend.box.background = element_rect(fill = NA, color = NA),
      legend.key = element_rect(fill = NA, color = NA),
      plot.title = element_text(hjust = 0.5, color = "grey50", size = 14),
      axis.title.x = element_text(size = 14),
      axis.title.y = element_text(size = 14),
      axis.text.x = element_text(size = 12),
      axis.text.y = element_text(size = 12),
      legend.text = element_text(size = 12),
      legend.key.width = unit(2.2, "lines")
    )
}

keys <- agents_present(discriminability$Agent)
panels <- lapply(keys, function(k) {
  fxp_graph(fxp_summary(k), AGENT_COLOR_BY_KEY[[k]], AGENT_LABEL_BY_KEY[[k]])
})

#-------------------------------------------------------------
# combine
#-------------------------------------------------------------
p_combined <- wrap_plots(panels, nrow = 1) +
  plot_annotation(tag_levels = "A")
p_combined

dir.create("7_folded-x/figures/tiff", recursive = TRUE, showWarnings = FALSE)
ggsave("7_folded-x/figures/mean_no_errorbar.png",
       p_combined, dpi = 300, width = 90 * length(keys), units = "mm")
ggsave("7_folded-x/figures/tiff/mean_no_errorbar.tiff",
       p_combined, dpi = 300, width = 90 * length(keys), units = "mm")


#-------------------------------------------------------------
# Confidence distribution per discriminability bin
#-------------------------------------------------------------
plot_conf_hist <- function(discriminability, agent_type, incor_cor_b){
  CorInc <- c("Incorrect", "Correct")
  discriminability %>%
    filter(Agent == agent_type, Correctness == incor_cor_b) %>%
    ggplot(aes(x = Confidence,
               color = factor(correct_rate_bin4),
               fill  = factor(correct_rate_bin4))) +
    geom_histogram(position = "identity", alpha = 0.3, bins = 20) +
    coord_cartesian(ylim = c(1, 4000)) +
    scale_y_log10(limits = c(1, NA)) +
    labs(
      title = paste(AGENT_LABEL_BY_KEY[[agent_type]], "-", CorInc[incor_cor_b + 1]),
      x = "Confidence", y = "Count",
      color = "Discriminability bin", fill = "Discriminability bin"
    ) +
    theme_minimal() +
    theme(
      legend.position = c(0.05, 0.98),
      legend.justification = c(0, 1),
      legend.background = element_rect(fill = NA, color = NA),
      legend.box.background = element_rect(fill = NA, color = NA),
      legend.key = element_rect(fill = NA, color = NA),
      legend.text = element_text(size = 8),
      legend.title = element_text(size = 8),
      legend.key.size = unit(0.4, "lines")
    ) + guides(
      color = guide_legend(title = NULL, nrow = 1),
      fill  = guide_legend(title = NULL, nrow = 1)
    )
}

# One row per agent: (Correct | Incorrect).
hist_rows <- lapply(keys, function(k) {
  plot_conf_hist(discriminability, k, 1) | plot_conf_hist(discriminability, k, 0)
})
p_hist_combined <- wrap_plots(hist_rows, ncol = 1) +
  plot_annotation(
    caption = "The y-axis is currently capped at 4000."
  )
p_hist_combined
ggsave("7_folded-x/figures/hist_discriminability_ylog.png",
       p_hist_combined, dpi = 300, width = 180,
       height = 85 * length(keys), units = "mm")
