# Oakton College Climate Trend Analysis
# Station: O'Hare International Airport
# Date Range: 1969 - 2026
install.packages("tidyverse")
install.packages("lubridate")

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    TAVG_calc = (TMAX + TMIN) / 2
  )

annual <- df %>%
  group_by(YEAR) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE))

annual <- annual %>% filter(YEAR >= 1975 & YEAR < 2025)

print(annual, n = 20)

model <- lm(avg_temp ~ YEAR, data = annual)
summary(model)
cor(annual$YEAR, annual$avg_temp)

ggplot(annual, aes(x = YEAR, y = avg_temp)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "loess", se = TRUE, color = "firebrick") +
  labs(
    title = "Annual Average Temperature Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Average Temperature (F)"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - Annual Average Temperature (Linear)
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    TAVG_calc = (TMAX + TMIN) / 2
  )

annual <- df %>%
  group_by(YEAR) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE)) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

print(annual, n = 30)

model <- lm(avg_temp ~ YEAR, data = annual)
summary(model)

cor(annual$YEAR, annual$avg_temp)

ggplot(annual, aes(x = YEAR, y = avg_temp)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = TRUE, color = "firebrick") +
  labs(
    title = "Annual Average Temperature Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Average Temperature (F)"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - 25 Year Trend
# Station: O'Hare International Airport
# Date Range: 2000 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    TAVG_calc = (TMAX + TMIN) / 2
  )

annual_25 <- df %>%
  group_by(YEAR) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE)) %>%
  filter(YEAR >= 2000 & YEAR < 2026)

print(annual_25)

model_25 <- lm(avg_temp ~ YEAR, data = annual_25)
summary(model_25)

cor(annual_25$YEAR, annual_25$avg_temp)

ggplot(annual_25, aes(x = YEAR, y = avg_temp)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = TRUE, color = "firebrick") +
  labs(
    title = "Annual Average Temperature Near Oakton College (2000-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Average Temperature (F)"
  ) +
  theme_minimal()


# Oakton College Climate Trend Analysis - Post 2010 Linear Regression
# Station: O'Hare International Airport
# Date Range: 2010 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    TAVG_calc = (TMAX + TMIN) / 2
  )

annual_2010 <- df %>%
  group_by(YEAR) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE)) %>%
  filter(YEAR >= 2010 & YEAR < 2026)

print(annual_2010)

model_2010 <- lm(avg_temp ~ YEAR, data = annual_2010)
summary(model_2010)

cor(annual_2010$YEAR, annual_2010$avg_temp)

ggplot(annual_2010, aes(x = YEAR, y = avg_temp)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = TRUE, color = "firebrick") +
  labs(
    title = "Annual Average Temperature Near Oakton College (2010-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Average Temperature (F)"
  ) +
  theme_minimal()


# Oakton College Climate Trend Analysis - 2050 Temperature Projection
# Station: O'Hare International Airport
# Base Model: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    TAVG_calc = (TMAX + TMIN) / 2
  )

annual <- df %>%
  group_by(YEAR) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE)) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

model <- lm(avg_temp ~ YEAR, data = annual)
summary(model)

# Project out to 2050
projection <- predict(model, newdata = data.frame(YEAR = 2050))
print(paste("Projected 2050 average temperature:", round(projection, 2), "F"))

# Current fitted value for 2025
baseline <- predict(model, newdata = data.frame(YEAR = 2025))
print(paste("Fitted 2025 average temperature:", round(baseline, 2), "F"))

# Total projected warming 2025 to 2050
print(paste("Projected warming 2025 to 2050:", round(projection - baseline, 2), "F"))

# Plot with projection extended to 2050
annual_plot <- data.frame(YEAR = 1975:2050)
annual_plot$avg_temp <- predict(model, newdata = annual_plot)

ggplot() +
  geom_point(data = annual, aes(x = YEAR, y = avg_temp), color = "steelblue", size = 2) +
  geom_line(data = annual_plot, aes(x = YEAR, y = avg_temp), color = "firebrick", linetype = "dashed") +
  geom_vline(xintercept = 2025, linetype = "dotted", color = "gray50") +
  annotate("text", x = 2026, y = 49, label = "2025", color = "gray50", hjust = 0) +
  labs(
    title = "Annual Average Temperature Near Oakton College with 2050 Projection",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Average Temperature (F)"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - Annual Low Temperature
# Station: O'Hare International Airport
# Date Range: 1980 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  )

annual_low <- df %>%
  group_by(YEAR) %>%
  summarize(lowest_temp = min(TMIN, na.rm = TRUE))

annual_low <- annual_low %>% filter(YEAR >= 1980 & YEAR < 2026)

print(annual_low, n = 20)

model_low <- lm(lowest_temp ~ YEAR, data = annual_low)
summary(model_low)

cor(annual_low$YEAR, annual_low$lowest_temp)

ggplot(annual_low, aes(x = YEAR, y = lowest_temp)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "loess", se = TRUE, color = "firebrick") +
  labs(
    title = "Coldest Day of the Year Near Oakton College (1980-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Lowest Temperature (F)"
  ) +
  theme_minimal()


# Oakton College Climate Trend Analysis - Annual High Temperature
# Station: O'Hare International Airport
# Date Range: 1980 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  )

annual_high <- df %>%
  group_by(YEAR) %>%
  summarize(highest_temp = max(TMAX, na.rm = TRUE))

annual_high <- annual_high %>% filter(YEAR >= 1980 & YEAR < 2026)

print(annual_high, n = 20)

model_high <- lm(highest_temp ~ YEAR, data = annual_high)
summary(model_high)

cor(annual_high$YEAR, annual_high$highest_temp)

ggplot(annual_high, aes(x = YEAR, y = highest_temp)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = TRUE, color = "firebrick") +
  labs(
    title = "Hottest Day of the Year Near Oakton College (1980-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Highest Temperature (F)"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - 75th Percentile Heat Threshold
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  ) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

annual_heat75 <- df %>%
  group_by(YEAR) %>%
  summarize(heat_75 = quantile(TMAX, 0.75, na.rm = TRUE))

model_heat75 <- lm(heat_75 ~ YEAR, data = annual_heat75)
summary(model_heat75)
cor(annual_heat75$YEAR, annual_heat75$heat_75)

baseline <- predict(model_heat75, newdata = data.frame(YEAR = 2025))
proj2050 <- predict(model_heat75, newdata = data.frame(YEAR = 2050))

print(paste("2025 baseline:", round(baseline, 2), "F"))
print(paste("2050 projection:", round(proj2050, 2), "F"))
print(paste("Change:", round(proj2050 - baseline, 2), "F"))

ggplot(annual_heat75, aes(x = YEAR, y = heat_75)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = TRUE, linetype = "solid",
              linewidth = 1.0, color = "firebrick") +
  geom_smooth(method = "loess", se = FALSE, linetype = "dotted",
              linewidth = 1.2, color = "firebrick") +
  labs(
    title = "Annual 75th Percentile Heat Threshold Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Solid = Linear | Dotted = LOESS",
    x = "Year",
    y = "Temperature (F)"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - Annual Cold Threshold (5th Percentile)
# Station: O'Hare International Airport
# Date Range: 1980 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  )

annual_cold <- df %>%
  group_by(YEAR) %>%
  summarize(cold_threshold = quantile(TMIN, 0.05, na.rm = TRUE))

annual_cold <- annual_cold %>% filter(YEAR >= 1975 & YEAR < 2025)

print(annual_cold, n = 20)

model_cold <- lm(cold_threshold ~ YEAR, data = annual_cold)
summary(model_cold)

cor(annual_cold$YEAR, annual_cold$cold_threshold)

ggplot(annual_cold, aes(x = YEAR, y = cold_threshold)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = FALSE, color = "firebrick") +
  geom_smooth(method = "loess", se = FALSE, color = "darkgreen") +
  labs(
    title = "Annual Cold Threshold (5th Percentile) Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Temperature (F)",
    caption = "Red = Linear Regression | Green = LOESS"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - Cold Threshold 2050 Projection
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  )

annual_cold <- df %>%
  group_by(YEAR) %>%
  summarize(cold_threshold = quantile(TMIN, 0.05, na.rm = TRUE)) %>%
  filter(YEAR >= 1975 & YEAR < 2025)

model_cold <- lm(cold_threshold ~ YEAR, data = annual_cold)
summary(model_cold)

cor(annual_cold$YEAR, annual_cold$cold_threshold)

# 2050 projection values
projection_cold <- predict(model_cold, newdata = data.frame(YEAR = 2050))
baseline_cold <- predict(model_cold, newdata = data.frame(YEAR = 2025))

print(paste("Fitted 2025 cold threshold:", round(baseline_cold, 2), "F"))
print(paste("Projected 2050 cold threshold:", round(projection_cold, 2), "F"))
print(paste("Projected warming 2025 to 2050:", round(projection_cold - baseline_cold, 2), "F"))

# Plot with projection extended to 2050
cold_plot <- data.frame(YEAR = 1975:2050)
cold_plot$cold_threshold <- predict(model_cold, newdata = cold_plot)

ggplot() +
  geom_point(data = annual_cold, aes(x = YEAR, y = cold_threshold), color = "steelblue", size = 2) +
  geom_line(data = cold_plot, aes(x = YEAR, y = cold_threshold), color = "firebrick", linetype = "dashed") +
  geom_vline(xintercept = 2025, linetype = "dotted", color = "gray50") +
  annotate("text", x = 2026, y = min(annual_cold$cold_threshold), label = "2025", color = "gray50", hjust = 0) +
  labs(
    title = "Annual Cold Threshold Near Oakton College with 2050 Projection",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Temperature (F)"
  ) +
  theme_minimal()


# Oakton College Climate Trend Analysis - Annual Heat Threshold (95th Percentile)
# Station: O'Hare International Airport
# Date Range: 1980 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  )

annual_heat <- df %>%
  group_by(YEAR) %>%
  summarize(heat_threshold = quantile(TMAX, 0.95, na.rm = TRUE))

annual_heat <- annual_heat %>% filter(YEAR >= 1975 & YEAR < 2025)

print(annual_heat, n = 20)

model_heat <- lm(heat_threshold ~ YEAR, data = annual_heat)
summary(model_heat)

cor(annual_heat$YEAR, annual_heat$heat_threshold)

ggplot(annual_heat, aes(x = YEAR, y = heat_threshold)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "loess", se = TRUE, color = "firebrick") +
  geom_smooth(method = "lm", se = FALSE, color = "darkgreen") +
  labs(
    title = "Annual Heat Threshold (95th Percentile) Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Temperature (F)"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - Seasonal Breakdown
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    MONTH = month(DATE),
    TAVG_calc = (TMAX + TMIN) / 2,
    SEASON = case_when(
      MONTH %in% c(12, 1, 2)  ~ "Winter",
      MONTH %in% c(3, 4, 5)   ~ "Spring",
      MONTH %in% c(6, 7, 8)   ~ "Summer",
      MONTH %in% c(9, 10, 11) ~ "Fall"
    ),
    SEASON_YEAR = if_else(MONTH == 12, YEAR + 1, YEAR)
  )

seasonal <- df %>%
  filter(SEASON_YEAR >= 1975 & SEASON_YEAR < 2026) %>%
  group_by(SEASON_YEAR, SEASON) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE), .groups = "drop")

# Winter
winter <- seasonal %>% filter(SEASON == "Winter")
model_winter <- lm(avg_temp ~ SEASON_YEAR, data = winter)
cat("=== WINTER ===\n")
print(summary(model_winter))
cat("Correlation:", cor(winter$SEASON_YEAR, winter$avg_temp), "\n\n")

# Spring
spring <- seasonal %>% filter(SEASON == "Spring")
model_spring <- lm(avg_temp ~ SEASON_YEAR, data = spring)
cat("=== SPRING ===\n")
print(summary(model_spring))
cat("Correlation:", cor(spring$SEASON_YEAR, spring$avg_temp), "\n\n")

# Summer
summer <- seasonal %>% filter(SEASON == "Summer")
model_summer <- lm(avg_temp ~ SEASON_YEAR, data = summer)
cat("=== SUMMER ===\n")
print(summary(model_summer))
cat("Correlation:", cor(summer$SEASON_YEAR, summer$avg_temp), "\n\n")

# Fall
fall <- seasonal %>% filter(SEASON == "Fall")
model_fall <- lm(avg_temp ~ SEASON_YEAR, data = fall)
cat("=== FALL ===\n")
print(summary(model_fall))
cat("Correlation:", cor(fall$SEASON_YEAR, fall$avg_temp), "\n\n")

# 2050 projections
cat("=== 2050 PROJECTIONS ===\n")
for (s in list(list("Winter", model_winter), list("Spring", model_spring),
               list("Summer", model_summer), list("Fall", model_fall))) {
  baseline <- predict(s[[2]], newdata = data.frame(SEASON_YEAR = 2025))
  proj2050 <- predict(s[[2]], newdata = data.frame(SEASON_YEAR = 2050))
  cat(s[[1]], "- 2025:", round(baseline, 2), "F | 2050:", round(proj2050, 2), "F | Change:", round(proj2050 - baseline, 2), "F\n")
}
ggplot(seasonal, aes(x = SEASON_YEAR, y = avg_temp, color = SEASON)) +
  geom_point(size = 1.5, alpha = 0.6) +
  geom_smooth(method = "lm", se = FALSE, linetype = "solid", linewidth = 1.0) +
  geom_smooth(method = "loess", se = FALSE, linetype = "dotted", linewidth = 1.5) +
  scale_color_manual(values = c(
    "Winter" = "steelblue",
    "Spring" = "mediumseagreen",
    "Summer" = "firebrick",
    "Fall"   = "darkorange"
  )) +
  labs(
    title = "Seasonal Temperature Trends Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Solid = Linear | Dotted = LOESS",
    x = "Year",
    y = "Average Temperature (F)",
    color = "Season"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - Precipitation & Snow
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df_precip <- read_csv("/Users/bryanseiler/Downloads/4267026.csv")

df_precip <- df_precip %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    MONTH = month(DATE)
  ) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

# ── Annual total precipitation ──────────────────────────────────────────────
annual_precip <- df_precip %>%
  group_by(YEAR) %>%
  summarize(total_precip = sum(PRCP, na.rm = TRUE))

model_precip <- lm(total_precip ~ YEAR, data = annual_precip)
cat("=== ANNUAL TOTAL PRECIPITATION ===\n")
print(summary(model_precip))
cat("Correlation:", cor(annual_precip$YEAR, annual_precip$total_precip), "\n\n")

ggplot(annual_precip, aes(x = YEAR, y = total_precip)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = FALSE, linetype = "solid", linewidth = 1.0, color = "firebrick") +
  geom_smooth(method = "loess", se = FALSE, linetype = "dotted", linewidth = 1.5, color = "firebrick") +
  labs(
    title = "Annual Total Precipitation Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Solid = Linear | Dotted = LOESS",
    x = "Year",
    y = "Total Precipitation (inches)"
  ) +
  theme_minimal()

# ── Heavy precipitation events (days >= 1 inch) ──────────────────────────────
annual_heavy <- df_precip %>%
  group_by(YEAR) %>%
  summarize(heavy_days = sum(PRCP >= 1.0, na.rm = TRUE))

model_heavy <- lm(heavy_days ~ YEAR, data = annual_heavy)
cat("=== HEAVY PRECIPITATION DAYS (>= 1 inch) ===\n")
print(summary(model_heavy))
cat("Correlation:", cor(annual_heavy$YEAR, annual_heavy$heavy_days), "\n\n")

ggplot(annual_heavy, aes(x = YEAR, y = heavy_days)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = FALSE, linetype = "solid", linewidth = 1.0, color = "firebrick") +
  geom_smooth(method = "loess", se = FALSE, linetype = "dotted", linewidth = 1.5, color = "firebrick") +
  labs(
    title = "Annual Heavy Precipitation Days Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Days >= 1 inch | Solid = Linear | Dotted = LOESS",
    x = "Year",
    y = "Number of Days"
  ) +
  theme_minimal()

# ── Annual total snowfall ────────────────────────────────────────────────────
annual_snow <- df_precip %>%
  group_by(YEAR) %>%
  summarize(total_snow = sum(SNOW, na.rm = TRUE))

model_snow <- lm(total_snow ~ YEAR, data = annual_snow)
cat("=== ANNUAL TOTAL SNOWFALL ===\n")
print(summary(model_snow))
cat("Correlation:", cor(annual_snow$YEAR, annual_snow$total_snow), "\n\n")

ggplot(annual_snow, aes(x = YEAR, y = total_snow)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = FALSE, linetype = "solid", linewidth = 1.0, color = "firebrick") +
  geom_smooth(method = "loess", se = FALSE, linetype = "dotted", linewidth = 1.5, color = "firebrick") +
  labs(
    title = "Annual Total Snowfall Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Solid = Linear | Dotted = LOESS",
    x = "Year",
    y = "Total Snowfall (inches)"
  ) +
  theme_minimal()

# ── 2050 projections ─────────────────────────────────────────────────────────
cat("=== 2050 PROJECTIONS ===\n")
for (s in list(
  list("Total Precipitation", model_precip, annual_precip$total_precip),
  list("Heavy Precip Days",   model_heavy,  annual_heavy$heavy_days),
  list("Total Snowfall",      model_snow,   annual_snow$total_snow)
)) {
  baseline <- predict(s[[2]], newdata = data.frame(YEAR = 2025))
  proj2050 <- predict(s[[2]], newdata = data.frame(YEAR = 2050))
  cat(s[[1]], "- 2025:", round(baseline, 2), "| 2050:", round(proj2050, 2), "| Change:", round(proj2050 - baseline, 2), "\n")
}



# Oakton College Climate Trend Analysis - Annual Total Precipitation
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df_precip <- read_csv("/Users/bryanseiler/Downloads/4267026.csv")

df_precip <- df_precip %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  ) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

annual_precip <- df_precip %>%
  group_by(YEAR) %>%
  summarize(total_precip = sum(PRCP, na.rm = TRUE))

model_precip <- lm(total_precip ~ YEAR, data = annual_precip)
summary(model_precip)
cor(annual_precip$YEAR, annual_precip$total_precip)

ggplot(annual_precip, aes(x = YEAR, y = total_precip)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = TRUE, linetype = "solid", linewidth = 1.0, color = "firebrick") +
  geom_smooth(method = "loess", se = FALSE, linetype = "dotted", linewidth = 1.5, color = "firebrick") +
  labs(
    title = "Annual Total Precipitation Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Solid = Linear | Dotted = LOESS",
    x = "Year",
    y = "Total Precipitation (inches)"
  ) +
  theme_minimal()


# Oakton College Climate Trend Analysis - Dual Projection (50-year vs 25-year)
# Station: O'Hare International Airport

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    TAVG_calc = (TMAX + TMIN) / 2
  )

# 50-year model (1975-2025)
annual_50 <- df %>%
  group_by(YEAR) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE)) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

model_50 <- lm(avg_temp ~ YEAR, data = annual_50)

# 25-year model (2000-2025)
annual_25 <- df %>%
  group_by(YEAR) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE)) %>%
  filter(YEAR >= 2000 & YEAR < 2026)

model_25 <- lm(avg_temp ~ YEAR, data = annual_25)

# Print projections
baseline_50 <- predict(model_50, newdata = data.frame(YEAR = 2025))
proj_50     <- predict(model_50, newdata = data.frame(YEAR = 2050))

baseline_25 <- predict(model_25, newdata = data.frame(YEAR = 2025))
proj_25     <- predict(model_25, newdata = data.frame(YEAR = 2050))

cat("=== 50-YEAR MODEL ===\n")
cat("2025 baseline:", round(baseline_50, 2), "F\n")
cat("2050 projection:", round(proj_50, 2), "F\n")
cat("Change:", round(proj_50 - baseline_50, 2), "F\n\n")

cat("=== 25-YEAR MODEL ===\n")
cat("2025 baseline:", round(baseline_25, 2), "F\n")
cat("2050 projection:", round(proj_25, 2), "F\n")
cat("Change:", round(proj_25 - baseline_25, 2), "F\n\n")

# Build projection lines for both models
proj_data <- data.frame(YEAR = 1975:2050)
proj_data$proj_50 <- predict(model_50, newdata = proj_data)
proj_data$proj_25 <- predict(model_25, newdata = proj_data)

# Plot
ggplot() +
  geom_point(data = annual_50, aes(x = YEAR, y = avg_temp),
             color = "steelblue", size = 2) +
  geom_line(data = proj_data, aes(x = YEAR, y = proj_50, linetype = "50-Year Model"),
            color = "firebrick", linewidth = 1.0) +
  geom_line(data = proj_data, aes(x = YEAR, y = proj_25, linetype = "25-Year Model"),
            color = "darkorange", linewidth = 1.0) +
  geom_vline(xintercept = 2025, linetype = "dotted", color = "gray50") +
  annotate("text", x = 2026, y = 48, label = "2025", color = "gray50", hjust = 0) +
  scale_linetype_manual(values = c("50-Year Model" = "solid", "25-Year Model" = "dashed")) +
  labs(
    title = "Annual Average Temperature Near Oakton College with Dual 2050 Projection",
    subtitle = "Source: NOAA | Station: O'Hare International Airport",
    x = "Year",
    y = "Average Temperature (F)",
    linetype = "Projection"
  ) +
  theme_minimal()


# Oakton College Climate Trend Analysis - Seasonal Projections to 2050
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE),
    MONTH = month(DATE),
    TAVG_calc = (TMAX + TMIN) / 2,
    SEASON = case_when(
      MONTH %in% c(12, 1, 2)  ~ "Winter",
      MONTH %in% c(3, 4, 5)   ~ "Spring",
      MONTH %in% c(6, 7, 8)   ~ "Summer",
      MONTH %in% c(9, 10, 11) ~ "Fall"
    ),
    SEASON_YEAR = if_else(MONTH == 12, YEAR + 1, YEAR)
  )

seasonal <- df %>%
  filter(SEASON_YEAR >= 1975 & SEASON_YEAR < 2026) %>%
  group_by(SEASON_YEAR, SEASON) %>%
  summarize(avg_temp = mean(TAVG_calc, na.rm = TRUE), .groups = "drop")

# Run models and print stats for each season
seasons <- list("Winter", "Spring", "Summer", "Fall")

for (s in seasons) {
  sdata <- seasonal %>% filter(SEASON == s)
  model <- lm(avg_temp ~ SEASON_YEAR, data = sdata)
  baseline <- predict(model, newdata = data.frame(SEASON_YEAR = 2025))
  proj2050 <- predict(model, newdata = data.frame(SEASON_YEAR = 2050))
  
  cat("===", s, "===\n")
  print(summary(model))
  cat("Correlation:", cor(sdata$SEASON_YEAR, sdata$avg_temp), "\n")
  cat("2025 baseline:", round(baseline, 2), "F\n")
  cat("2050 projection:", round(proj2050, 2), "F\n")
  cat("Change:", round(proj2050 - baseline, 2), "F\n\n")
}

# Store models for plotting
winter <- seasonal %>% filter(SEASON == "Winter")
spring <- seasonal %>% filter(SEASON == "Spring")
summer <- seasonal %>% filter(SEASON == "Summer")
fall   <- seasonal %>% filter(SEASON == "Fall")

model_winter <- lm(avg_temp ~ SEASON_YEAR, data = winter)
model_spring <- lm(avg_temp ~ SEASON_YEAR, data = spring)
model_summer <- lm(avg_temp ~ SEASON_YEAR, data = summer)
model_fall   <- lm(avg_temp ~ SEASON_YEAR, data = fall)

# Build projection lines for each season
proj_years <- data.frame(SEASON_YEAR = 1975:2050)

winter_proj <- proj_years %>% mutate(avg_temp = predict(model_winter, proj_years), SEASON = "Winter")
spring_proj <- proj_years %>% mutate(avg_temp = predict(model_spring, proj_years), SEASON = "Spring")
summer_proj <- proj_years %>% mutate(avg_temp = predict(model_summer, proj_years), SEASON = "Summer")
fall_proj   <- proj_years %>% mutate(avg_temp = predict(model_fall,   proj_years), SEASON = "Fall")

all_proj <- bind_rows(winter_proj, spring_proj, summer_proj, fall_proj)

# Plot observed data + projection lines extended to 2050
ggplot() +
  geom_point(data = seasonal, aes(x = SEASON_YEAR, y = avg_temp, color = SEASON),
             size = 1.5, alpha = 0.6) +
  geom_line(data = all_proj %>% filter(SEASON_YEAR <= 2025),
            aes(x = SEASON_YEAR, y = avg_temp, color = SEASON),
            linetype = "solid", linewidth = 0.8) +
  geom_line(data = all_proj %>% filter(SEASON_YEAR >= 2025),
            aes(x = SEASON_YEAR, y = avg_temp, color = SEASON),
            linetype = "dashed", linewidth = 0.8) +
  geom_vline(xintercept = 2025, linetype = "dotted", color = "gray50") +
  annotate("text", x = 2026, y = 20, label = "2025", color = "gray50", hjust = 0) +
  scale_color_manual(values = c(
    "Winter" = "steelblue",
    "Spring" = "mediumseagreen",
    "Summer" = "firebrick",
    "Fall"   = "darkorange"
  )) +
  labs(
    title = "Seasonal Temperature Trends Near Oakton College with 2050 Projections",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Solid = Historical | Dashed = Projection",
    x = "Year",
    y = "Average Temperature (F)",
    color = "Season"
  ) +
  theme_minimal()


# Oakton College Climate Trend Analysis - Days Above Freezing Per Year
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  ) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

# Count days where TMIN is above 32F (never froze that day)
annual_freeze <- df %>%
  group_by(YEAR) %>%
  summarize(days_above_32 = sum(TMIN > 32, na.rm = TRUE))

model_freeze <- lm(days_above_32 ~ YEAR, data = annual_freeze)
summary(model_freeze)
cor(annual_freeze$YEAR, annual_freeze$days_above_32)

# 2050 projection
baseline <- predict(model_freeze, newdata = data.frame(YEAR = 2025))
proj2050 <- predict(model_freeze, newdata = data.frame(YEAR = 2050))

print(paste("2025 baseline:", round(baseline, 1), "days"))
print(paste("2050 projection:", round(proj2050, 1), "days"))
print(paste("Change:", round(proj2050 - baseline, 1), "days"))

# Plot
proj_data <- data.frame(YEAR = 1975:2050)
proj_data$days_above_32 <- predict(model_freeze, newdata = proj_data)

ggplot() +
  geom_point(data = annual_freeze, aes(x = YEAR, y = days_above_32),
             color = "steelblue", size = 2) +
  geom_smooth(data = annual_freeze, aes(x = YEAR, y = days_above_32),
              method = "loess", se = FALSE, linetype = "dotted",
              linewidth = 1.2, color = "firebrick") +
  geom_line(data = proj_data %>% filter(YEAR <= 2025),
            aes(x = YEAR, y = days_above_32),
            color = "firebrick", linetype = "solid", linewidth = 0.8) +
  geom_line(data = proj_data %>% filter(YEAR >= 2025),
            aes(x = YEAR, y = days_above_32),
            color = "firebrick", linetype = "dashed", linewidth = 0.8) +
  geom_vline(xintercept = 2025, linetype = "dotted", color = "gray50") +
  annotate("text", x = 2026, y = min(annual_freeze$days_above_32),
           label = "2025", color = "gray50", hjust = 0) +
  labs(
    title = "Annual Days Above Freezing Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Solid = Linear | Dotted = LOESS | Dashed = Projection",
    x = "Year",
    y = "Number of Days Where TMIN > 32°F"
  ) +
  theme_minimal()


# Oakton College Climate Trend Analysis - Days Above Freezing Per Year
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  ) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

annual_freeze <- df %>%
  group_by(YEAR) %>%
  summarize(days_above_32 = sum(TMIN > 32, na.rm = TRUE))

model_freeze <- lm(days_above_32 ~ YEAR, data = annual_freeze)
summary(model_freeze)
cor(annual_freeze$YEAR, annual_freeze$days_above_32)

ggplot(annual_freeze, aes(x = YEAR, y = days_above_32)) +
  geom_point(color = "steelblue", size = 2) +
  geom_smooth(method = "lm", se = TRUE, linetype = "solid",
              linewidth = 1.0, color = "firebrick") +
  geom_smooth(method = "loess", se = FALSE, linetype = "dotted",
              linewidth = 1.2, color = "firebrick") +
  labs(
    title = "Annual Days Above Freezing Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Solid = Linear | Dotted = LOESS",
    x = "Year",
    y = "Number of Days Where TMIN > 32°F"
  ) +
  theme_minimal()

# Oakton College Climate Trend Analysis - Heat Threshold by Decile
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

# Oakton College Climate Trend Analysis - All Deciles on One Chart
# Station: O'Hare International Airport
# Date Range: 1975 - 2025

library(tidyverse)
library(lubridate)

df <- read_csv("/Users/bryanseiler/Downloads/4264792.csv")

df <- df %>%
  mutate(
    DATE = ymd(DATE),
    YEAR = year(DATE)
  ) %>%
  filter(YEAR >= 1975 & YEAR < 2026)

deciles <- seq(0.1, 0.9, by = 0.1)

all_deciles <- map_dfr(deciles, function(d) {
  df %>%
    group_by(YEAR) %>%
    summarize(threshold = quantile(TMAX, d, na.rm = TRUE), .groups = "drop") %>%
    mutate(percentile = paste0(d * 100, "th"))
})

all_deciles$percentile <- factor(all_deciles$percentile,
                                 levels = paste0(seq(10, 90, by = 10), "th"))

# Print summary stats for each decile
for (d in deciles) {
  label <- paste0(d * 100, "th Percentile")
  data <- all_deciles %>% filter(percentile == paste0(d * 100, "th"))
  model <- lm(threshold ~ YEAR, data = data)
  s <- summary(model)
  cat("===", label, "===\n")
  cat("Slope:", round(coef(model)[2], 4),
      "| R²:", round(s$r.squared, 3),
      "| p-value:", round(s$coefficients[2, 4], 4),
      "| r:", round(cor(data$YEAR, data$threshold), 3), "\n\n")
}

ggplot(all_deciles, aes(x = YEAR, y = threshold, color = percentile)) +
  geom_point(size = 1, alpha = 0.4) +
  geom_smooth(method = "lm", se = FALSE, linewidth = 0.9) +
  scale_color_viridis_d(option = "plasma", name = "Percentile") +
  labs(
    title = "Daily High Temperature Deciles Near Oakton College (1975-2025)",
    subtitle = "Source: NOAA | Station: O'Hare International Airport | Lines = Linear Regression",
    x = "Year",
    y = "Temperature (F)"
  ) +
  theme_minimal()