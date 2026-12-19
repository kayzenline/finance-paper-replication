# Optional local cross-check from the 800 stocks in each iFinD rebalance.
suppressPackageStartupMessages(library(rdrobust))
read_csv <- function(path) read.csv(path, fileEncoding="UTF-8-BOM", check.names=FALSE,
                                    stringsAsFactors=FALSE, colClasses=c(code="character",review_code="character"))
pool <- read_csv("outputs/成分股复算/current_800.csv")
csv <- function(file) read.csv(paste0("output/tables/", file, ".csv"), fileEncoding="UTF-8-BOM")
ref <- read.csv("data/reference/table1.csv")
stopifnot(nrow(pool)==12000, all(table(pool$period)==800), !anyDuplicated(pool[c("period","code")]))
run_case <- function(case) {
    p <- pool
    is_joint <- case == "joint"
    p$size <- if(is_joint) p$mv_joint else p$mv_base
    p <- p[order(p$period, -p$size, p$review_code),]
    p$r <- rep(1:800, 15)
    a <- p[p$r>=201 & p$r<=400,]
    stopifnot(nrow(a)==3000, all(a$r==if(is_joint) a$rank_joint else a$rank))
    num <- switch(case,
                  broad_free = a$broad,
                  em_listed = a$em_passive,
                  em_free = a$em_passive,
                  em_broad_free = a$em_broad,
                  a$passive)
    den <- if(grepl("free", case)) a$free else a$listed_a
    keep <- !is.na(num) & !is.na(den) & den > 0
    a <- a[keep,]
    y <- 100 * num[keep] / den[keep]
    d <- as.integer(a$post==300)
    x <- 300-a$r
    graph <- rdplot(y=y, x=x, c=0, p=3, h=100, kernel="tri", nbins=c(10,10),
                    binselect="es", masspoints="adjust", hide=TRUE)
    dots <- rev(graph$vars_bins$rdplot_mean_y)
    jump <- graph$coef[1,2]-graph$coef[1,1]
    if(is_joint) x <- x+(x>=0)
    v <- as.numeric(scale(log(a$size)))
    f <- as.numeric(scale(log(a$float_lag)))
    cov <- cbind(v, v^2, v^3, f)
    fe <- model.matrix(~factor(period), data=a)[,-1,drop=FALSE]
    controls <- list(NULL, cov, cbind(cov, fe))
    fits <- lapply(1:3, function(j) {
        fit <- rdrobust(y=y, x=x, c=0, fuzzy=d, p=3, q=4, kernel="tri", h=ref$h[j],
                        covs=controls[[j]], cluster=a$code, vce="cr1", masspoints="adjust")
        data.frame(col=j, eff_n=sum(fit$N_h), A=fit$tau_T[1], A_z=fit$z_T[1],
                   B=fit$coef[1], B_z=fit$z[1], row.names=NULL)
    })
    results <- do.call(rbind, fits)
    expected <- csv("table1")
    expected <- expected[expected$case==case & expected$rule=="published_h", names(results)]
    points <- csv("figure1_points")
    specs <- csv("cleaning")
    error <- max(abs(results-expected), abs(jump-specs$jump[specs$case==case]),
                 abs(dots-points$holding[points$case==case]))
    cat(sprintf("%-14s Figure jump %.8f   max difference %.3g\n", case, jump, error))
    print(results, digits=8, row.names=FALSE)
    stopifnot(error < 1e-7)
}
for(case in c("base","free","broad_free","em_listed","em_free","em_broad_free","joint")) run_case(case)
