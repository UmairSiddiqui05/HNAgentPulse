"""
validate_labels.py

Blind human check of the hand labels in manual_check.csv.

The 995 labels in manual_check.csv were made with AI assistance. To check them, Umair labeled a
proportional stratified random sample of 50 of those titles (15 the AI labeled "agent" and 35
"not agent", matching the 29% agent share in the 995), shown one at a time, titles only, with the
AI's labels hidden. His answers are in human_labels.csv.

Decision rule, fixed before labeling: the AI-assisted labels stand if observed agreement is at least
90% AND Cohen's kappa is at least 0.80. Otherwise the disagreements are reviewed and every estimate
that uses the labels is recomputed.

Round 1 (50 titles) missed the bar. Umair then settled the gray areas (codebook v2: MCP titles count;
clear actions taken by an AI count; capability or feature news does not), the new rules were applied
to all 995 labels (hand_agent; the originals are kept as hand_agent_round1), and round 2 checked 30
new titles against the revised labels (hand_agent_v2). Round 2 also missed the bar; every remaining
disagreement was a tool built around agents. Umair's final rule (codebook v3): such tools count only
when the title itself says "agent". That rule was applied to all 995 labels (hand_agent, final).
Round 3 then tested the final labels on 30 new titles with the definition frozen in advance; its result is
reported whatever it is.

The keyword rule used in every result (is_agent) is also compared with Umair's 80 blind labels.
human_labels.csv has a `round` column.

    python validate_labels.py      # writes analysis/label_validation.json
"""

import json
import os

import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

SEED = 221
B = 10000


def kappa(a, b):
    a = np.asarray(a, bool); b = np.asarray(b, bool)
    po = float((a == b).mean())
    pe = float(a.mean() * b.mean() + (1 - a.mean()) * (1 - b.mean()))
    return (po - pe) / (1 - pe) if pe < 1 else float("nan")


def check(d, ref_col):
    ai, hu = d[ref_col].astype(bool).values, d.human_agent.astype(bool).values
    n = len(d)
    agree = int((ai == hu).sum())
    lo, hi = proportion_confint(agree, n, method="wilson")
    k = kappa(ai, hu)
    rng = np.random.default_rng(SEED)
    boots = []
    for _ in range(B):
        idx = rng.integers(0, n, n)
        kb = kappa(ai[idx], hu[idx])
        if not np.isnan(kb):
            boots.append(kb)
    k_lo, k_hi = np.percentile(boots, [2.5, 97.5])
    rules = {}
    for r in ("is_agent", "is_agent_v1", "is_agent_broad"):
        p = d[r].astype(bool).values
        tp, fp, fn = int((p & hu).sum()), int((p & ~hu).sum()), int((~p & hu).sum())
        rules[r] = {"agree_with_human": round(float((p == hu).mean()), 4), "tp": tp, "fp": fp, "fn": fn}
    return {
        "n": n, "reference_labels": ref_col,
        "labels_agent_in_sample": int(ai.sum()), "human_agent_in_sample": int(hu.sum()),
        "agreement": {"k": agree, "n": n, "share": round(agree / n, 4), "wilson_95ci": [round(lo, 4), round(hi, 4)]},
        "cohens_kappa": {"value": round(k, 4), "bootstrap_95ci": [round(float(k_lo), 4), round(float(k_hi), 4)],
                         "bootstrap_reps": B, "seed": SEED},
        "confusion": {"both_agent": int((ai & hu).sum()), "both_not": int((~ai & ~hu).sum()),
                      "labels_agent_human_not": int((ai & ~hu).sum()), "labels_not_human_agent": int((~ai & hu).sum())},
        "disagreements": d.loc[ai != hu, ["story_id", "stratum", ref_col, "human_agent", "hard_call"]].to_dict("records"),
        "hard_calls": int(d.hard_call.sum()),
        "rules_vs_human_labels": rules,
        "passed": bool(agree / n >= 0.90 and k >= 0.80),
    }


def main():
    h = pd.read_csv("human_labels.csv")
    mc = pd.read_csv("manual_check.csv")
    df = pd.read_csv("dataset.csv")
    d = h.merge(mc, on="story_id", how="left", validate="1:1").merge(
        df[["story_id", "is_agent", "is_agent_v1", "is_agent_broad"]], on="story_id", how="left", validate="1:1")
    out = {"decision_rule": "labels stand if agreement >= 0.90 and Cohen's kappa >= 0.80 (set before labeling)"}
    # Round 1: 50 titles, compared with the original AI-assisted labels (hand_agent_round1)
    out["round1"] = check(d[d["round"] == 1], "hand_agent_round1")
    out["round1"]["design"] = "50 titles, proportional stratified random sample of the 995 (15 agent, 35 not), blind"
    # After round 1 the definition was tightened (codebook v2) and applied to all 995 labels (hand_agent)
    out["codebook_v2_changes"] = int((mc.hand_agent_v2 != mc.hand_agent_round1).sum())
    out["codebook_v3_changes"] = int((mc.hand_agent != mc.hand_agent_v2).sum())
    out["final_agent_labels_of_995"] = int(mc.hand_agent.sum())
    if (d["round"] == 2).any():
        out["round2"] = check(d[d["round"] == 2], "hand_agent_v2")
        out["round2"]["design"] = "30 new titles, proportional stratified by codebook-v2 label (9 agent, 21 not), blind"
    if (d["round"] == 3).any():
        out["round3"] = check(d[d["round"] == 3], "hand_agent")
        out["round3"]["design"] = ("final validation: 30 new titles, proportional stratified by final (codebook v3) "
                                   "label (8 agent, 22 not), blind, definition frozen before labeling")
    # The dataset's own label (rule v2, is_agent) against all of Umair's blind labels
    out["rule_vs_human_all_rounds"] = check(d.assign(rule=d.is_agent.astype(int)), "rule")
    os.makedirs("analysis", exist_ok=True)
    with open("analysis/label_validation.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    for r in ("round1", "round2", "round3", "rule_vs_human_all_rounds"):
        if r in out:
            print(r, out[r]["agreement"], out[r]["cohens_kappa"]["value"], out[r]["cohens_kappa"]["bootstrap_95ci"],
                  "passed" if out[r]["passed"] else "not passed")


if __name__ == "__main__":
    main()
