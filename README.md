# HNAgentPulse: Are AI Agents Taking Over Hacker News?

A reproducible data pipeline that collects **every Hacker News story posted over 90 days** (July 18 – October 15, 2026; 89,582 stories), labels which ones are about AI agents, audits data quality, and tests two questions:

1. Did the share of stories about AI agents rise over the quarter?
2. Do agent stories get more points and comments than everything else?

## Key findings

| Question | Result |
|---|---|
| Agent share of all stories | **6.4%** (5,728 of 89,582) |
| Did it rise? | **Yes, slightly.** From 6.1% in the first 45 days to 6.7% in the last 45 (+10% relative). The full-population trend is +0.4 percentage points per 30 days (95% CI 0.14–0.66, p = 0.005). |
| Can a 3,000-story sample see that trend? | **No.** The sample can only detect a ~3-point change, so the trend test uses the full census. |
| Do agent stories get more engagement? | **No, slightly less.** Median 2 points vs. 3 for other stories (Mann-Whitney p = 0.0015). |
| How good is the keyword labeler? | 100% precision, 76% recall against 995 reference labels; 93% agreement (κ = 0.79) with 110 blind human labels. |

![Agent share over time](analysis/fig1_agent_share.png)

## How it works

```
Algolia HN Search API ──► collect.py ──► raw/ (390 untouched JSON responses)
                                             │
                                        process.py  (deterministic, seeded)
                                             │
                     dataset.csv · slice_counts.csv · quality_audit.json
                                             │
                     analyze.py ──► analysis/stats.json + figures
                     validate_labels.py ──► analysis/label_validation.json
```

- **Collection (`collect.py`).** Splits the window into thirty 3-day slices and queries each in 6-hour windows (1,000-hit cap, auto-splits if a window overflows). Retries with backoff on HTTP 429/5xx, logs every request, and never overwrites an earlier run. A per-slice count request verifies that nothing was missed: collected = reported in all 30 slices.
- **Processing (`process.py`).** No clock, no network, sorted reads, fixed seed. Rebuilds `dataset.csv` byte for byte from `raw/` (SHA-256 `c1b69509…ed670`). Normalizes titles (HTML entities, Unicode NFKC), rebuilds story type from tags + title + URL, flags reposts, and draws a stratified sample of 100 stories per slice.
- **Labeling.** Three keyword rules (`is_agent`, a stricter `is_agent_v1`, and a broader `is_agent_broad`) so results can be checked for sensitivity to the definition.
- **Validation (`validate_labels.py`).** Three rounds of blind human labeling with agreement and Cohen's κ, measured against a pre-set bar (90% / κ ≥ 0.80).
- **Analysis (`analyze.py`).** Census trend (OLS + Spearman), sample trend (logistic regression), engagement comparison (Mann-Whitney U, rank-biserial), and a weekend-effect check.

## Quick start

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python process.py           # rebuild dataset.csv from raw/ (seconds)
python analyze.py           # statistics + figures into analysis/
python validate_labels.py   # label agreement checks
python collect.py           # optional: fresh collection (~8 min, writes raw_rerun1/)
```

No API key is needed. Optionally set `HN_USER_AGENT` to identify your requests.

## Repository contents

| Path | What it is |
|---|---|
| `dataset.csv` | 3,000 sampled stories, 15 fields |
| `slice_counts.csv` | Full-population counts for every slice |
| `raw/` | Every API response exactly as received, plus the collection log |
| `manual_check.csv`, `human_labels.csv` | Reference and blind human labels |
| `quality_audit.json` | Numbers behind the data-quality audit |
| `analysis/` | `stats.json` (every reported number) and figures |
| `DATASHEET.md` | Full dataset documentation (motivation, collection, limitations, license) |
| `report.pdf` | Written report |

## Lessons learned

- **API tags lie.** Algolia tags every URL-less post as `ask_hn`, including "Tell HN" posts, so story type had to be rebuilt.
- **The first labeling rule missed most agent stories** (37% recall). Dropping the "AI term nearby" requirement and blocking non-AI phrases ("federal agents") instead raised recall to 76% with no loss of precision.
- **Definitions need to be frozen before testing.** Two rounds of blind checks failed the agreement bar until edge cases (MCP tools, agent tooling) were settled; the third round, with the definition frozen in advance, passed at κ = 0.92.
- **Counts drift.** Stories get deleted after posting, so re-running collection returns slightly different totals. That's why `raw/` is kept and processing is deterministic.

## Tech

Python · requests · pandas · NumPy · SciPy · statsmodels · matplotlib
