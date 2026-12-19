# 在项目根目录运行 Rscript reestimate.R --check
# 第一次使用需在 R 里安装 install.packages("rdrobust")。测试版本 4.1.3。
# 只用 sample_3000.csv 估计。--check 在估计完成后才读取 Python 结果。
library(rdrobust)
source_dir <- file.path("output", "tables")
dest <- file.path("output", "diagnostics")
dir.create(dest, recursive=TRUE, showWarnings=FALSE)
read_table <- function(name)
    read.csv(file.path(source_dir, paste0(name, ".csv")), fileEncoding="UTF-8-BOM",
             stringsAsFactors=FALSE, check.names=FALSE)
a <- read_table("sample_3000")
stopifnot(nrow(a)==3000L, !anyDuplicated(a[c("period","symbol")]),
          all(a$tradable>0 & a$tradable<=a$ashares & a$ashares<=a$total),
          all(as.Date(a$share_event_date)<=as.Date(a$period)), all(a$mv>0), all(a$float_lag>0))
Y <- 100*a$unique_passive/a$tradable
stopifnot(max(abs(Y-a$holding)) < 1e-8)
D <- as.integer(a$index_code=="399300.SZ")
x <- 300-a$rank
mv <- as.numeric(scale(log(a$mv)))
fl <- as.numeric(scale(log(a$float_lag)))
C <- cbind(mv, mv^2, mv^3, fl)
FE <- model.matrix(~factor(period), data=a)[,-1L,drop=FALSE]
controls <- list(NULL, C, cbind(C, FE))
widths <- c(40.696, 49.149, 44.985)

# 三种控制项，分别使用原文和自动带宽。每个排名在 15 期中反复出现。
# rdrobust 会提示离散取值，保留默认的 masspoints="adjust"。
estimate <- function(j, rule, y=Y) {
    h <- if (rule=="fixed") widths[j] else NULL
    r <- rdrobust(y=y, x=x, c=0, fuzzy=D, p=3, q=4, kernel="tri", h=h,
                  covs=controls[[j]], cluster=a$symbol, vce="cr1",
                  bwselect="mserd", masspoints="adjust", stdvars=TRUE)
    data.frame(col=j, rule=rule, h=r$bws[1,1], b=r$bws[2,1], eff_n=sum(r$N_h),
               A=r$tau_T[1], A_se=r$se_T[1], A_z=r$z_T[1], A_p=r$pv_T[1],
               B=r$coef[1], B_se=r$se[1], B_z=r$z[1], B_p=r$pv[1],
               A_rb=r$tau_T[3], A_rb_se=r$se_T[3], B_rb=r$coef[3], B_rb_se=r$se[3],
               row.names=NULL)
}
tab <- do.call(rbind, lapply(1:3, function(j) rbind(estimate(j, "fixed"), estimate(j, "mserd"))))
print(tab[c("col","rule","h","eff_n","A","A_z","B","B_z","B_p")], digits=7, row.names=FALSE)
write.csv(tab, file.path(dest, "table1_R.csv"), row.names=FALSE)

# 先在原始 x 上作断点分组，再镜像横轴，保留排名第 300 名的侧别。
g <- rdplot(y=Y, x=x, c=0, p=3, h=100, kernel="tri", nbins=c(10,10),
            binselect="es", masspoints="adjust", hide=TRUE)
bins <- g$vars_bins[20:1,]
dots <- data.frame(bin=1:20, x=-bins$rdplot_mean_bin, n=bins$rdplot_N,
                   base=bins$rdplot_mean_y)
line <- function(side, xx, j) {
    fit <- outer(-xx, 0:3, "^") %*% g$coef[,j]
    data.frame(side=side,x=xx,base=as.numeric(fit))
}
curves <- rbind(line("left",seq(-99,0,length.out=301),2),
                line("right",seq(0,100,length.out=301),1))
write.csv(dots, file.path(dest,"figure1_points_R.csv"), row.names=FALSE)
write.csv(curves, file.path(dest,"figure1_curves_R.csv"), row.names=FALSE)
cat(sprintf("Figure 1, left minus right = %.8f pp\n",g$coef[1,2]-g$coef[1,1]))

if ("--check" %in% commandArgs(trailingOnly=TRUE)) {
    check <- function(actual, name, labels, tol) {
        expected <- read_table(name)
        stopifnot(nrow(actual)==nrow(expected))
        for (key in labels) stopifnot(all(actual[[key]]==expected[[key]]))
        fields <- setdiff(names(actual), labels)
        errors <- abs(as.matrix(actual[fields]) - as.matrix(expected[fields]))
        cat(sprintf("%s, max absolute difference %.3g\n", name, max(errors)))
        stopifnot(max(errors) < tol)
    }
    # Pair each firm's two ratios in the same regression so the covariance is retained.
    pairs <- read.csv(file.path(dest, "denominator_paired.csv"), fileEncoding="UTF-8-BOM")
    stopifnot(nrow(pairs)==9L)
    for (i in seq_len(nrow(pairs))) {
        q <- pairs[i,]
        d <- 100*a$unique_passive / a[[q$alternative]] - 100*a$unique_passive / a[[q$baseline]]
        fit <- estimate(q$col, "fixed", d)
        stopifnot(abs(fit$B-q$delta_B)<1e-7,abs(fit$B_se-q$delta_se)<1e-7,abs(fit$B_p-q$delta_p)<1e-7)
    }
    cat("All 9 paired denominator contrasts verified in R.\n")
    check(tab, "table1", c("col","rule"), 1e-5)
    check(dots, "figure1_points", "bin", 1e-8)
    check(curves, "figure1_curves", "side", 1e-8)
}
