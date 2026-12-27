# Run with Rscript. The default input is station_data.csv beside this script.
# To use a different input file, supply its path as the first argument.
# Only base R is required. Temperatures are in Fahrenheit; precipitation and
# snow are in inches. Dates and source flags were processed before export.

file_flag <- grep("^--file=", commandArgs(), value = TRUE)
script_dir <- if (length(file_flag)) {
  dirname(normalizePath(sub("^--file=", "", file_flag[1])))
} else {
  getwd()
}
args <- commandArgs(trailingOnly = TRUE)
input <- if (length(args)) args[1] else file.path(script_dir, "station_data.csv")
weather <- read.csv(input, colClasses = c(DATE = "character", STATION = "character",
                    TMAX = "numeric", TMIN = "numeric", PRCP = "numeric", SNOW = "numeric"),
                    na.strings = c("", "NA"))
stopifnot(nrow(weather) > 0, "STATION" %in% names(weather), all(weather$STATION == station_id))
weather$DATE <- as.Date(weather$DATE)
weather$year <- as.integer(format(weather$DATE, "%Y"))
weather$month <- as.integer(format(weather$DATE, "%m"))

years <- seq.int(start_year, end_year)
recent_start <- end_year - (end_year - start_year) %/% 2
projection_year <- end_year + 25L

days_in_year <- function(y) {
  as.integer(as.Date(sprintf("%04d-01-01", y + 1L)) -
             as.Date(sprintf("%04d-01-01", y)))
}

complete_years <- function(columns) {
  valid <- complete.cases(weather[columns])
  counts <- table(factor(weather$year[valid], levels = years),
                  factor(weather$month[valid], levels = 1:12))
  years[rowSums(counts) >= min_day_share * days_in_year(years) &
        apply(counts, 1L, min) >= min_month_days]
}

coverage <- function(column) {
  good <- complete_years(column)
  reason <- sprintf("%d of %d years are complete", length(good), length(years))
  enough_years <- length(good) >= min_year_share * length(years)
  enough_at_ends <- sum(good >= end_year - 9L) >= 8L &&
                    sum(good <= start_year + 9L) >= 8L
  if (enough_years && !enough_at_ends) {
    reason <- paste0(reason, ", but too many gaps fall at one end of the record")
  }
  list(years = good, usable = enough_years && enough_at_ends, reason = reason)
}

by_year <- function(values, year, summary) {
  tapply(values, year, summary)
}

percentile <- function(values, probability) {
  quantile(values, probability, type = 7, names = FALSE)
}

temp_years <- complete_years(c("TMAX", "TMIN"))
daily <- weather[complete.cases(weather[c("TMAX", "TMIN")]), ]
annual_daily <- daily[daily$year %in% temp_years, ]
annual <- by_year((annual_daily$TMAX + annual_daily$TMIN) / 2, annual_daily$year, mean)
frost_share <- by_year(annual_daily$TMIN > 32, annual_daily$year, mean)
series <- list(
  annual = annual,
  recent = annual[as.integer(names(annual)) >= recent_start],
  cold = by_year(annual_daily$TMIN, annual_daily$year, function(v) percentile(v, .05)),
  heat = by_year(annual_daily$TMAX, annual_daily$year, function(v) percentile(v, .95)),
  frost_free = frost_share * days_in_year(as.integer(names(frost_share)))
)
for (decile in seq.int(10L, 90L, by = 10L)) {
  series[[paste0("decile_", decile)]] <- by_year(
    annual_daily$TMAX, annual_daily$year, function(v) percentile(v, decile / 100)
  )
}

# December is grouped with the following January and February.
blocks <- list(c(12L, 1L, 2L), 3:5, 6:8, 9:11)
seasons <- if (southern_hemisphere) {
  c("Summer", "Fall", "Winter", "Spring")
} else {
  c("Winter", "Spring", "Summer", "Fall")
}
season_year <- daily$year + (daily$month == 12L)
for (i in seq_along(blocks)) {
  keep <- daily$month %in% blocks[[i]] & season_year %in% years
  day_counts <- table(season_year[keep])
  averages <- by_year((daily$TMAX[keep] + daily$TMIN[keep]) / 2, season_year[keep], mean)
  series[[paste0("season_", seasons[i])]] <-
    averages[day_counts[names(averages)] >= min_day_share * 90]
}

rain <- coverage("PRCP")
snow <- coverage("SNOW")
if (rain$usable) {
  wet <- weather[weather$year %in% rain$years, ]
  series$precip <- by_year(wet$PRCP, wet$year, function(v) sum(v, na.rm = TRUE))
  series$heavy <- by_year(wet$PRCP, wet$year, function(v) sum(v >= 1, na.rm = TRUE))
}
if (snow$usable) {
  snowy <- weather[weather$year %in% snow$years, ]
  series$snow <- by_year(snowy$SNOW, snowy$year, function(v) sum(v, na.rm = TRUE))
}

fit_trend <- function(metric) {
  values <- series[[metric]]
  year <- as.integer(names(values))
  if (length(values) < 3L) stop("Insufficient years for ", metric)
  if (length(unique(values)) == 1L) {
    stats <- c(slope = 0, intercept = values[[1]], r = 0, r2 = 0, p = 1, stderr = 0)
  } else {
    model <- lm(as.numeric(values) ~ year)
    info <- suppressWarnings(summary(model))
    stats <- c(slope = coef(model)[[2]], intercept = coef(model)[[1]],
               r = cor(year, values), r2 = info$r.squared,
               p = info$coefficients[2, 4], stderr = info$coefficients[2, 2])
  }
  data.frame(metric, as.list(stats), years = length(values),
             value_start = stats[["intercept"]] + stats[["slope"]] * min(year),
             value_end = stats[["intercept"]] + stats[["slope"]] * end_year,
             value_projected = stats[["intercept"]] + stats[["slope"]] * projection_year)
}

fits <- do.call(rbind, lapply(names(series), fit_trend))
observations <- do.call(rbind, lapply(names(series), function(metric) {
  data.frame(metric, year = as.integer(names(series[[metric]])), value = as.numeric(series[[metric]]))
}))
coverage_summary <- data.frame(metric = c("precip", "snow"), reason = c(rain$reason, snow$reason))

results_dir <- file.path(script_dir, "r_results")
dir.create(results_dir, showWarnings = FALSE)
write.csv(fits, file.path(results_dir, "trends.csv"), row.names = FALSE)
write.csv(observations, file.path(results_dir, "annual_series.csv"), row.names = FALSE)
write.csv(coverage_summary, file.path(results_dir, "coverage.csv"), row.names = FALSE)
message(sprintf("Analyzed %s using station %s (%d–%d). Results: %s",
                site_name, station_id, start_year, end_year, results_dir))
