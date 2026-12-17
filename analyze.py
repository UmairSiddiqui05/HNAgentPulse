"""
analyze.py

Reads the outputs of process.py and answers the two questions:
  1. Did the share of Hacker News stories about AI agents rise from July 18 to
     October 15, 2026?
  2. Do agent stories get more points and comments than other stories?

    python analyze.py                  # writes analysis/stats.json and analysis/fig_*.png
    python analyze.py --check-sheet    # writes analysis/check_sheet.csv (titles, for hand labeling)

Inputs: dataset.csv, slice_counts.csv, quality_audit.json, and (if present)
manual_check.csv, the hand labels used to measure the keyword rule's precision
and recall. --check-sheet also reads raw/ to look up titles for the stories it
lists; titles are not written anywhere else.
"""

import argparse
import glob
import json
import logging
import math
import os
import random

import matplotlib

matplotlib.use("Agg")
logging.getLogger("matplotlib.font_manager").setLevel(logging.ERROR)
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import statsmodels.api as sm  # noqa: E402
from scipy import stats  # noqa: E402
from statsmodels.stats.proportion import proportion_confint, proportions_ztest  # noqa: E402

ORANGE = "#E85D00"
GRAY = "#8A8A80"
INK = "#222222"
MUTE = "#6B6B6B"
GRID = "#E2E0D6"
CHECK_SEED = 2211


def wilson(k, n):
    lo, hi = proportion_confint(k, n, method="wilson")
    return float(lo), float(hi)


def rank_biserial(u, n1, n2):
    return 1 - 2 * u / (n1 * n2)


def engagement(df, a_mask, b_mask, label_a, label_b):
    out = {}
    for col in ("points", "num_comments"):
        a = df.loc[a_mask, col].dropna()
        b_ = df.loc[b_mask, col].dropna()
        u, p = stats.mannwhitneyu(a, b_, alternative="two-sided")
        out[col] = {
            f"n_{label_a}": int(len(a)), f"n_{label_b}": int(len(b_)),
            f"median_{label_a}": float(a.median()), f"median_{label_b}": float(b_.median()),
            f"mean_{label_a}": round(float(a.mean()), 2), f"mean_{label_b}": round(float(b_.mean()), 2),
            "mannwhitney_u": float(u), "p_value": float(p),
            # positive = group a tends to have the larger values
            "rank_biserial": round(-rank_biserial(u, len(a), len(b_)), 4),
            "prob_a_greater": round(float(u / (len(a) * len(b_))), 4),
        }
    for thr in (10, 100):
        out[f"share_points_ge_{thr}"] = {
            label_a: round(float((df.loc[a_mask, "points"] >= thr).mean()), 4),
            label_b: round(float((df.loc[b_mask, "points"] >= thr).mean()), 4),
        }
    out["share_any_comment"] = {
        label_a: round(float((df.loc[a_mask, "num_comments"] > 0).mean()), 4),
        label_b: round(float((df.loc[b_mask, "num_comments"] > 0).mean()), 4),
    }
    return out


def trend_sample(df, col):
    y = df[col].astype(int)
    X = sm.add_constant(df["slice"].astype(float))
    fit = sm.Logit(y, X).fit(disp=0)
    b, se = fit.params["slice"], fit.bse["slice"]
    first = df[df.slice <= 15][col]
    last = df[df.slice >= 16][col]
    z, pz = proportions_ztest([int(last.sum()), int(first.sum())], [len(last), len(first)])
    return {
        "logit_slope_per_slice": round(float(b), 5),
        "odds_ratio_per_30_days": round(float(math.exp(10 * b)), 3),
        "or30_ci": [round(float(math.exp(10 * (b - 1.96 * se))), 3), round(float(math.exp(10 * (b + 1.96 * se))), 3)],
        "logit_p": float(fit.pvalues["slice"]),
        "first_45d_k": int(first.sum()), "first_45d_n": int(len(first)),
        "last_45d_k": int(last.sum()), "last_45d_n": int(len(last)),
        "first_45d_share": round(float(first.mean()), 4), "last_45d_share": round(float(last.mean()), 4),
        "first_45d_ci": [round(x, 4) for x in wilson(int(first.sum()), len(first))],
        "last_45d_ci": [round(x, 4) for x in wilson(int(last.sum()), len(last))],
        "two_prop_z": round(float(z), 3), "two_prop_p": float(pz),
    }


def trend_population(sc, num, den="stories"):
    share = sc[num] / sc[den]
    x = sc["slice"].astype(float)
    ols = sm.OLS(share, sm.add_constant(x)).fit()
    slope, se = ols.params["slice"], ols.bse["slice"]
    rho, prho = stats.spearmanr(x, share)
    first = sc[sc.slice <= 15]
    last = sc[sc.slice >= 16]
    k1, n1, k2, n2 = int(first[num].sum()), int(first[den].sum()), int(last[num].sum()), int(last[den].sum())
    # Binomial GLM on slice counts, with a quasi-binomial (Pearson) scale for overdispersion
    endog = np.column_stack([sc[num], sc[den] - sc[num]])
    base = sm.GLM(endog, sm.add_constant(x), family=sm.families.Binomial()).fit()
    phi = max(1.0, float(base.pearson_chi2 / base.df_resid))
    glm = sm.GLM(endog, sm.add_constant(x), family=sm.families.Binomial()).fit(scale=phi)
    gb, gse = glm.params["slice"], glm.bse["slice"]
    # Same model with the number of weekend days in the slice as a control (weekends post less, and differently)
    Xw = sm.add_constant(pd.DataFrame({"slice": x, "weekend_days": sc["weekend_days"].astype(float)}))
    base_w = sm.GLM(endog, Xw, family=sm.families.Binomial()).fit()
    phi_w = max(1.0, float(base_w.pearson_chi2 / base_w.df_resid))
    glm_w = sm.GLM(endog, Xw, family=sm.families.Binomial()).fit(scale=phi_w)
    wb, wse = glm_w.params["slice"], glm_w.bse["slice"]
    by_period = []
    for p in range(6):
        part = sc[(sc.slice > p * 5) & (sc.slice <= (p + 1) * 5)]
        k, n = int(part[num].sum()), int(part[den].sum())
        by_period.append({"period": p + 1, "start": part.slice_start.iloc[0], "end": part.slice_end.iloc[-1],
                          "k": k, "n": n, "share": round(k / n, 4)})
    return {
        "overall_share": round(float(sc[num].sum() / sc[den].sum()), 4),
        "first_45d_share": round(k1 / n1, 4), "last_45d_share": round(k2 / n2, 4),
        "first_45d": [k1, n1], "last_45d": [k2, n2],
        "relative_change_pct": round(100 * ((k2 / n2) / (k1 / n1) - 1), 1),
        "ols_slope_pp_per_30_days": round(float(slope * 10 * 100), 3),
        "ols_slope_ci_pp_per_30_days": [round(float((slope - 1.96 * se) * 1000), 3),
                                        round(float((slope + 1.96 * se) * 1000), 3)],
        "ols_p": float(ols.pvalues["slice"]),
        "spearman_rho": round(float(rho), 3), "spearman_p": float(prho),
        "quasibinomial_or_per_30_days": round(float(math.exp(10 * gb)), 3),
        "quasibinomial_or_ci": [round(float(math.exp(10 * (gb - 1.96 * gse))), 3),
                                round(float(math.exp(10 * (gb + 1.96 * gse))), 3)],
        "quasibinomial_p": float(glm.pvalues["slice"]), "dispersion": round(phi, 3),
        "weekend_adjusted_or_per_30_days": round(float(math.exp(10 * wb)), 3),
        "weekend_adjusted_or_ci": [round(float(math.exp(10 * (wb - 1.96 * wse))), 3),
                                   round(float(math.exp(10 * (wb + 1.96 * wse))), 3)],
        "weekend_adjusted_p": float(glm_w.pvalues["slice"]),
        "weekend_days_or_per_day": round(float(math.exp(glm_w.params["weekend_days"])), 3),
        "min_slice_share": round(float(share.min()), 4), "max_slice_share": round(float(share.max()), 4),
        "by_period": by_period,
    }


RULES = ("is_agent", "is_agent_v1", "is_agent_broad")


def classifier_check(df, path):
    """Precision and recall of each keyword rule against my hand labels.

    The check sheet has three strata of the 3,000-story sample: W (every title with an agent word),
    A (AI-related titles without an agent word) and R (a random 200 of everything else). W and A are
    labeled in full; R's counts are scaled up to the size of R in the sample.
    """
    mc = pd.read_csv(path)
    mc = mc.merge(df[["story_id", *RULES, "is_ai"]], on="story_id", how="left", validate="1:1")
    sizes = {"W_agent_word": None, "A_ai_no_agent_word": None}
    n_r_total = int(len(df)) - int((mc.stratum != "R_rest").sum())
    n_r_labeled = int((mc.stratum == "R_rest").sum())
    mc["w"] = np.where(mc.stratum == "R_rest", n_r_total / n_r_labeled if n_r_labeled else 0, 1.0)
    out = {"n_labeled": int(len(mc)), "strata": {s: int((mc.stratum == s).sum()) for s in sorted(mc.stratum.unique())},
           "rest_stratum_size_in_sample": n_r_total,
           "hand_agent_found": {s: int(mc[mc.stratum == s].hand_agent.sum()) for s in sorted(mc.stratum.unique())},
           "estimated_true_agent_stories_in_sample": round(float((mc.hand_agent * mc.w).sum()), 1)}
    for r in RULES:
        pred = mc[r].astype(bool); truth = mc.hand_agent.astype(bool)
        tp = float((mc.w * (pred & truth)).sum()); fp = float((mc.w * (pred & ~truth)).sum())
        fn = float((mc.w * (~pred & truth)).sum())
        out[r] = {"tp": round(tp, 1), "fp": round(fp, 1), "fn_estimated": round(fn, 1),
                  "precision": round(tp / (tp + fp), 4) if tp + fp else None,
                  "recall": round(tp / (tp + fn), 4) if tp + fn else None,
                  "f1": round(2 * tp / (2 * tp + fp + fn), 4) if tp else None}
    # Does the final rule's recall differ between the first and last 45 days? (differential error check)
    mc = mc.merge(df[["story_id", "slice"]], on="story_id", how="left")
    halves = {}
    for name, part in (("first_45d", mc[mc.slice <= 15]), ("last_45d", mc[mc.slice >= 16])):
        n_half = 1500
        r_lab = part[part.stratum == "R_rest"]
        r_total = int(len(df[(df.slice <= 15) if name == "first_45d" else (df.slice >= 16)])) - int((part.stratum != "R_rest").sum())
        w = np.where(part.stratum == "R_rest", r_total / len(r_lab) if len(r_lab) else 0, 1.0)
        truth = part.hand_agent.astype(bool); pred = part.is_agent.astype(bool)
        tp = float((w * (pred & truth)).sum()); fn = float((w * (~pred & truth)).sum())
        true_k = float((w * truth).sum())
        halves[name] = {"est_true_agent": round(true_k, 1), "est_true_share": round(true_k / n_half, 4),
                        "rule_share": round(float(pred.sum()) / n_half, 4), "recall_is_agent": round(tp / (tp + fn), 4),
                        "r_labeled": int(len(r_lab)), "r_found": int(r_lab.hand_agent.sum())}
    out["by_half"] = halves
    if "hand_ai" in mc.columns:
        pred = mc.is_ai.astype(bool); truth = mc.hand_ai.astype(bool)
        tp = float((mc.w * (pred & truth)).sum()); fp = float((mc.w * (pred & ~truth)).sum())
        fn = float((mc.w * (~pred & truth)).sum())
        out["is_ai"] = {"tp": round(tp, 1), "fp": round(fp, 1), "fn_estimated": round(fn, 1),
                        "precision": round(tp / (tp + fp), 4), "recall": round(tp / (tp + fn), 4)}
    return out


def check_sheet(df, raw_dir, out_path):
    from process import label, norm_title  # same normalization and rules as process.py

    ids = set(df.story_id)
    titles = {}
    for p in sorted(glob.glob(os.path.join(raw_dir, "slice*_*.json"))):
        if p.endswith("_count.json"):
            continue
        with open(p, encoding="utf-8") as f:
            for h in json.load(f).get("hits", []):
                sid = int(h["objectID"])
                if sid in ids and sid not in titles:
                    titles[sid] = norm_title(h.get("title"))
    d = df[["story_id", "is_ai", "is_agent_broad"]].copy()
    d["title"] = d.story_id.map(titles)
    d["any_agent_word"] = d.title.str.contains(r"agent", case=False, regex=True)
    W = d[d.any_agent_word].story_id.tolist()
    A = d[~d.any_agent_word & (d.is_ai | d.is_agent_broad)].story_id.tolist()
    rest = sorted(d[~d.any_agent_word & ~d.is_ai & ~d.is_agent_broad].story_id.tolist())
    R = random.Random(CHECK_SEED).sample(rest, min(200, len(rest)))
    rows = [(s, "W_agent_word") for s in W] + [(s, "A_ai_no_agent_word") for s in A] + [(s, "R_rest") for s in R]
    sheet = pd.DataFrame(rows, columns=["story_id", "stratum"])
    sheet["title"] = sheet.story_id.map(titles)
    sheet["hand_agent"] = ""
    sheet["hand_ai"] = ""
    sheet.to_csv(out_path, index=False)
    print(f"check sheet: {len(W)} with an agent word, {len(A)} AI without one, {len(R)} of {len(rest)} rest -> {out_path}")


def style(ax, bg):
    ax.set_facecolor(bg)
    for side in ("top", "right", "left"):
        ax.spines[side].set_visible(False)
    ax.spines["bottom"].set_color(GRID)
    ax.tick_params(colors=MUTE, length=0, labelsize=10)
    ax.yaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def fig_share(df, sc, out_path, bg, font, show_sample=True, size=(8, 3.9), fs=10):
    """Agent share per 3-day slice: every story (census line), 15-day averages, and optionally the sample."""
    plt.rcParams["font.family"] = font
    start = pd.to_datetime(sc.slice_start)
    mid = start + pd.Timedelta(hours=36)
    pop = 100 * sc.agent_stories / sc.stories
    fig, ax = plt.subplots(figsize=size, dpi=200)
    fig.patch.set_facecolor(bg)
    style(ax, bg)
    ax.tick_params(labelsize=fs)
    top = 10.0
    if show_sample:
        samp = df.groupby("slice").is_agent.agg(["sum", "count"]).reindex(sc.slice)
        s_share = 100 * samp["sum"] / samp["count"]
        ci = np.array([wilson(int(k), int(n)) for k, n in zip(samp["sum"], samp["count"])]) * 100
        ax.vlines(mid, ci[:, 0], ci[:, 1], color=GRAY, linewidth=1.1, alpha=0.5, zorder=1)
        ax.scatter(mid, s_share, s=20, color=GRAY, edgecolor=bg, linewidth=1.2, zorder=2,
                   label="My sample (100 stories per slice) with 95% interval")
        top = float(np.nanmax(ci[:, 1]))
    ax.plot(mid, pop, color=ORANGE, linewidth=2.2, solid_capstyle="round", solid_joinstyle="round", zorder=3,
            label="All stories in the slice (census)")
    for p in range(6):
        part = sc[(sc.slice > p * 5) & (sc.slice <= (p + 1) * 5)]
        share = 100 * part.agent_stories.sum() / part.stories.sum()
        x0 = pd.to_datetime(part.slice_start.iloc[0]); x1 = x0 + pd.Timedelta(days=15)
        ax.hlines(share, x0, x1, color=INK, linewidth=1.6, zorder=4,
                  label="15-day average" if p == 0 else None)
        if p in (0, 5):
            ax.annotate(f"{share:.1f}%", ((x0 + (x1 - x0) / 2), share), xytext=(0, -16 if p == 0 else 9),
                        textcoords="offset points", ha="center", color=INK, fontsize=fs, fontweight="bold",
                        bbox=dict(boxstyle="round,pad=0.15", fc=bg, ec="none", alpha=0.9), zorder=5)
    ax.set_ylim(0, top * 1.1)
    ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(5 if show_sample else 2))
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
    ax.xaxis.set_major_locator(mdates.MonthLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %-d"))
    ax.set_xlim(pd.Timestamp("2026-07-16"), pd.Timestamp("2026-10-18"))
    ax.set_ylabel("Share of stories about AI agents", color=MUTE, fontsize=fs)
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, frameon=False, fontsize=fs - 1,
              labelcolor=INK, handlelength=1.6, columnspacing=1.4)
    fig.tight_layout()
    fig.savefig(out_path, facecolor=bg)
    plt.close(fig)


def fig_engagement(audit, out_path, bg, font):
    """Census: share of stories reaching 10+ points, by group, separately for link posts and Show HN."""
    plt.rcParams["font.family"] = font
    e = audit["population"]["engagement_by_group"]
    groups = [("AI-agent stories", "agent", ORANGE), ("Other AI stories", "other_ai", "#3B6EA8"),
              ("Non-AI stories", "non_ai", GRAY)]
    fig, axes = plt.subplots(1, 2, figsize=(8, 2.5), dpi=200, sharey=True)
    fig.patch.set_facecolor(bg)
    for ax, (t, name) in zip(axes, (("link", "Link posts"), ("show_hn", "Show HN posts"))):
        style(ax, bg)
        ax.yaxis.grid(False)
        ax.xaxis.grid(True, color=GRID, linewidth=0.8)
        vals = [100 * e[g][f"{t}_share_points_ge_10"] for _, g, _ in groups]
        ys = np.arange(len(groups))[::-1]
        ax.barh(ys, vals, height=0.52, color=[c for _, _, c in groups], zorder=2)
        for y, v in zip(ys, vals):
            ax.text(v + 0.4, y, f"{v:.1f}%", va="center", color=INK, fontsize=10)
        ax.set_yticks(ys, [f"{lab}" for lab, _, _ in groups], color=INK, fontsize=10)
        ax.set_xlim(0, 21)
        ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v:.0f}%"))
        ax.set_title(name, loc="left", color=INK, fontsize=11, fontweight="bold")
        ax.set_xlabel("Share of stories that reached 10+ points", color=MUTE, fontsize=9.5)
    fig.tight_layout()
    fig.savefig(out_path, facecolor=bg)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", default=".")
    ap.add_argument("--raw-dir", default="raw")
    ap.add_argument("--out-dir", default="analysis")
    ap.add_argument("--check-sheet", action="store_true")
    args = ap.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)

    df = pd.read_csv(os.path.join(args.data_dir, "dataset.csv"))
    sc = pd.read_csv(os.path.join(args.data_dir, "slice_counts.csv"))
    with open(os.path.join(args.data_dir, "quality_audit.json"), encoding="utf-8") as f:
        audit = json.load(f)
    for c in ("is_ai", "is_agent", "is_agent_v1", "is_agent_broad", "is_repost"):
        df[c] = df[c].astype(bool)

    if args.check_sheet:
        check_sheet(df, args.raw_dir, os.path.join(args.out_dir, "check_sheet.csv"))
        return

    sc["ai_not_agent"] = sc.ai_stories - sc.agent_stories
    res = {
        "n_records": int(len(df)), "n_fields": int(df.shape[1]),
        "per_slice_sample": {int(k): int(v) for k, v in df.slice.value_counts().sort_index().items()},
        "largest_slice_share_of_dataset": round(float(df.slice.value_counts(normalize=True).max()), 4),
        "population_stories": int(sc.stories.sum()),
        "population_per_slice": {"min": int(sc.stories.min()), "max": int(sc.stories.max()),
                                 "median": float(sc.stories.median())},
        "sample_shares": {c: round(float(df[c].mean()), 4) for c in ("is_ai", "is_agent", "is_agent_v1", "is_agent_broad")},
        "trend_sample": {c: trend_sample(df, c) for c in ("is_agent", "is_agent_v1", "is_agent_broad", "is_ai")},
        "trend_sample_no_reposts": trend_sample(df[~df.is_repost], "is_agent"),
        "trend_population": {
            "agent": trend_population(sc, "agent_stories"),
            "agent_v1": trend_population(sc, "agent_v1_stories"),
            "agent_broad": trend_population(sc, "agent_broad_stories"),
            "ai": trend_population(sc, "ai_stories"),
            "agent_among_ai": trend_population(sc, "agent_stories", den="ai_stories"),
        },
        "engagement": {
            "agent_vs_all_other": engagement(df, df.is_agent, ~df.is_agent, "agent", "other"),
            "agent_vs_other_ai": engagement(df, df.is_agent, df.is_ai & ~df.is_agent, "agent", "other_ai"),
            "ai_vs_non_ai": engagement(df, df.is_ai, ~df.is_ai, "ai", "non_ai"),
        },
        "sample_vs_census_agent_share": {
            "sample": round(float(df.is_agent.mean()), 4),
            "census": round(float(sc.agent_stories.sum() / sc.stories.sum()), 4),
            "census_equal_slice_weight": round(float((sc.agent_stories / sc.stories).mean()), 4),
            "sample_ci": [round(x, 4) for x in wilson(int(df.is_agent.sum()), len(df))],
        },
        "agent_story_types": {k: int(v) for k, v in df[df.is_agent].story_type.value_counts().items()},
        "other_story_types": {k: int(v) for k, v in df[~df.is_agent].story_type.value_counts().items()},
        "points_overall": {"median": float(df.points.median()), "mean": round(float(df.points.mean()), 2),
                           "p90": float(df.points.quantile(0.9)), "max": int(df.points.max()),
                           "share_le_2": round(float((df.points <= 2).mean()), 4)},
        "comments_overall": {"median": float(df.num_comments.median()),
                             "share_zero": round(float((df.num_comments == 0).mean()), 4)},
        "weekend": {
            "corr_weekend_days_vs_stories": round(float(np.corrcoef(sc.weekend_days, sc.stories)[0, 1]), 3),
            "corr_weekend_days_vs_agent_share": round(float(np.corrcoef(sc.weekend_days, sc.agent_stories / sc.stories)[0, 1]), 3),
            "agent_share_by_weekend_days": {int(k): round(float(g.agent_stories.sum() / g.stories.sum()), 4)
                                            for k, g in sc.groupby("weekend_days")},
            "mean_stories_by_weekend_days": {int(k): round(float(v), 1)
                                             for k, v in sc.groupby("weekend_days").stories.mean().items()},
        },
        "audit": audit,
    }
    mc_path = os.path.join(args.data_dir, "manual_check.csv")
    if os.path.exists(mc_path):
        res["classifier_check"] = classifier_check(df, mc_path)

    with open(os.path.join(args.out_dir, "stats.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)

    serif_report = ["Times New Roman", "Liberation Serif", "DejaVu Serif"]
    serif_slides = ["Georgia", "Gelasio", "DejaVu Serif"]
    fig_share(df, sc, os.path.join(args.out_dir, "fig1_agent_share.png"), "white", serif_report)
    fig_share(df, sc, os.path.join(args.out_dir, "fig1_agent_share_slides.png"), "#F6F6EF", serif_slides,
              show_sample=False, size=(8, 4.2), fs=14)
    fig_engagement(audit, os.path.join(args.out_dir, "fig2_engagement.png"), "white", serif_report)
    print(json.dumps({k: res[k] for k in ("n_records", "sample_shares")}, indent=1))
    print("population agent trend:", json.dumps(res["trend_population"]["agent"], indent=1)[:600])


if __name__ == "__main__":
    main()
