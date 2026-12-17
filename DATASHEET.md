---
pretty_name: Hacker News AI-Agent Stories, July–October 2026
language:
- en
license: cc-by-4.0
size_categories:
- 1K<n<10K
task_categories:
- text-classification
tags:
- hacker-news
- ai-agents
- time-series
- data-curation
---

# Hacker News AI-Agent Stories, July–October 2026 (Version 1.0)

## Summary

**Purpose.** This dataset measures how much of Hacker News, a news-sharing forum used mostly by software engineers, was about AI agents during one quarter, and how much attention those stories received. It was built to answer two questions: *Did the share of Hacker News stories about AI agents rise between July 18 and October 15, 2026? Do agent stories get more points and comments than other stories?*

**Scope.** Each record is one Hacker News **story** (a link, Show HN, Ask HN or other text post; comments are not included) submitted between 2026-07-18 00:00 and 2026-10-15 23:59 UTC. The window is split into thirty 3-day slices. The dataset is a seeded random sample of **100 stories per slice (3,000 records)**, drawn from the full population of 89,582 stories that the API returned for the window. `slice_counts.csv` gives the full population counts for every slice.

**Intended use.** Teaching and research on (a) how attention to a topic shifts over time on a single forum, (b) keyword-labeling error and its effect on trend estimates, and (c) sampling versus census estimates. Each record carries three keyword labels (`is_agent`, `is_agent_v1`, `is_agent_broad`) whose precision and recall were measured against 995 reference labels, which were themselves checked blind by a human (see *Collection process* and *Known limitations*).

**Not intended for:** estimating AI-agent adoption in the software industry, profiling or tracking individual users, ranking or optimizing titles for votes, or any commercial use.

**Files.** `dataset.csv` (the dataset), `slice_counts.csv` (per-slice population counts), `manual_check.csv` (reference labels by story ID), `human_labels.csv` (the 110 blind human labels), `quality_audit.json` and `analysis/` (audit, statistics and label-validation numbers), `raw/` (unmodified API responses, included for verification only; see *License*), plus `collect.py`, `process.py`, `analyze.py` and `validate_labels.py` that reproduce everything.

## Statistics

| | |
|---|---|
| Records | 3,000 (100 per slice) |
| Fields | 15 |
| Time span (source timestamps) | 2026-07-18 02:12 UTC to 2026-10-15 22:50 UTC (90 days) |
| Time slices | 30 slices of 3 days; largest slice is 3.3% of the dataset |
| Population behind the sample | 89,582 stories (every story the API returned for the window) |
| Collected | 2026-12-08, 07:18–07:26 UTC (390 requests, all HTTP 200) |
| Story types (sample) | 2,494 link, 387 Show HN, 76 Ask HN, 43 other text posts |
| AI-agent stories (sample, `is_agent`) | 210 (7.0%); census: 5,728 (6.4%) |
| AI-related stories (sample, `is_ai`) | 793 (26.4%); census: 23,046 (25.7%) |
| Points (sample) | median 3, mean 20.05, 90th percentile 18, max 1,988; 49% have 2 or fewer |
| Comments (sample) | median 0; 61% have none |
| Reposts (sample) | 337 (11.2%) |

**Per-slice counts.** Every slice contributes exactly 100 sampled records. Population sizes differ mainly by how many weekend days a slice contains.

| Slice | Dates (UTC) | Weekend days | All stories (census) | Sampled | Agent stories in census (share) |
|---:|---|---:|---:|---:|---:|
| 1 | Jul 18 – Jul 20 | 2 | 2,341 | 100 | 132 (5.6%) |
| 2 | Jul 21 – Jul 23 | 0 | 3,641 | 100 | 256 (7.0%) |
| 3 | Jul 24 – Jul 26 | 2 | 2,487 | 100 | 141 (5.7%) |
| 4 | Jul 27 – Jul 29 | 0 | 3,558 | 100 | 230 (6.5%) |
| 5 | Jul 30 – Aug 1 | 1 | 2,965 | 100 | 158 (5.3%) |
| 6 | Aug 2 – Aug 4 | 1 | 2,997 | 100 | 186 (6.2%) |
| 7 | Aug 5 – Aug 7 | 0 | 3,302 | 100 | 213 (6.5%) |
| 8 | Aug 8 – Aug 10 | 2 | 2,348 | 100 | 131 (5.6%) |
| 9 | Aug 11 – Aug 13 | 0 | 3,512 | 100 | 219 (6.2%) |
| 10 | Aug 14 – Aug 16 | 2 | 2,534 | 100 | 144 (5.7%) |
| 11 | Aug 17 – Aug 19 | 0 | 3,382 | 100 | 215 (6.4%) |
| 12 | Aug 20 – Aug 22 | 1 | 2,948 | 100 | 160 (5.4%) |
| 13 | Aug 23 – Aug 25 | 1 | 2,285 | 100 | 134 (5.9%) |
| 14 | Aug 26 – Aug 28 | 0 | 3,411 | 100 | 213 (6.2%) |
| 15 | Aug 29 – Aug 31 | 2 | 2,521 | 100 | 156 (6.2%) |
| 16 | Sep 1 – Sep 3 | 0 | 3,594 | 100 | 226 (6.3%) |
| 17 | Sep 4 – Sep 6 | 2 | 2,567 | 100 | 132 (5.1%) |
| 18 | Sep 7 – Sep 9 | 0 | 3,226 | 100 | 209 (6.5%) |
| 19 | Sep 10 – Sep 12 | 1 | 2,979 | 100 | 198 (6.6%) |
| 20 | Sep 13 – Sep 15 | 1 | 3,012 | 100 | 192 (6.4%) |
| 21 | Sep 16 – Sep 18 | 0 | 3,233 | 100 | 222 (6.9%) |
| 22 | Sep 19 – Sep 21 | 2 | 2,440 | 100 | 126 (5.2%) |
| 23 | Sep 22 – Sep 24 | 0 | 3,311 | 100 | 263 (7.9%) |
| 24 | Sep 25 – Sep 27 | 2 | 2,389 | 100 | 144 (6.0%) |
| 25 | Sep 28 – Sep 30 | 0 | 3,542 | 100 | 275 (7.8%) |
| 26 | Oct 1 – Oct 3 | 1 | 2,885 | 100 | 208 (7.2%) |
| 27 | Oct 4 – Oct 6 | 1 | 2,966 | 100 | 208 (7.0%) |
| 28 | Oct 7 – Oct 9 | 0 | 3,160 | 100 | 219 (6.9%) |
| 29 | Oct 10 – Oct 12 | 2 | 2,449 | 100 | 161 (6.6%) |
| 30 | Oct 13 – Oct 15 | 0 | 3,597 | 100 | 257 (7.1%) |
| **Total** | Jul 18 – Oct 15 | | **89,582** | **3,000** | **5,728 (6.4%)** |

## Fields

All timestamps are UTC in ISO 8601. Booleans are written `true`/`false`. Empty cells mean "not applicable" (only `url_domain` has them). The example column is one real record.

| Field | Type | Description | Example |
|---|---|---|---|
| `story_id` | integer | Hacker News item ID (`objectID` in the API) | `48964991` |
| `created_at` | string (datetime) | **Source timestamp**: when the story was submitted, from the API's `created_at_i` | `2026-07-19T04:31:36Z` |
| `slice` | integer, 1–30 | 3-day time slice, computed from `created_at` | `1` |
| `slice_start` | string (date) | First day of the slice | `2026-07-18` |
| `story_type` | category | `link`, `show_hn`, `ask_hn`, `launch_hn` or `text` (other text posts, e.g. "Tell HN"). Rebuilt from tags, title prefix and URL (see limitations) | `link` |
| `url_domain` | string or empty | Domain of the linked page, lowercase, `www.` removed; empty for text posts | `github.com` |
| `points` | integer | Points (upvotes) **at collection time** | `9` |
| `num_comments` | integer | Comment count **at collection time** | `5` |
| `is_ai` | boolean | Title is about AI (keyword list of AI terms, labs and products, or any agent label) | `true` |
| `is_agent` | boolean | **Main label.** Rule v2: title has an agent word (agent, agents, agentic, multi-agent, subagent), unless it is a software term (User-Agent, ssh-agent, gpg-agent) or a human-agent phrase (federal agents, travel agent, ...) with no AI term | `true` |
| `is_agent_v1` | boolean | Rule v1 as planned at the midterm: an agent word **and** an AI term in the same title, not a human-agent phrase | `false` |
| `is_agent_broad` | boolean | `is_agent` OR an agent product or protocol named without the word "agent" (Claude Code, Codex CLI, Devin, OpenHands, OpenClaw, MCP, A2A, computer use, ...) | `true` |
| `is_repost` | boolean | The same normalized URL (or, for text posts, the same normalized title) was submitted earlier in the window | `false` |
| `collected_at` | string (datetime) | When the API response containing this record was received | `2026-12-08T07:18:57.748Z` |
| `hn_url` | string | Link to the story on Hacker News | `https://news.ycombinator.com/item?id=48964991` |

The example is "Agentty ADE: reliable L2 multi-agent orchestrator". It shows why rule v1 was replaced: the title is about AI agents but has no AI term, so v1 misses it.

`slice_counts.csv` has one row per slice: `slice`, `slice_start`, `slice_end`, `api_count` (the API's own count), `stories` (stories collected), `sampled`, `ai_stories`, `agent_stories`, `agent_v1_stories`, `agent_broad_stories`, `show_hn`, `ask_hn` (counts of those `story_type` values), `reposts` and `weekend_days`.

`manual_check.csv` has `story_id`, `stratum`, `hand_agent_round1` (the first AI-assisted draft), `hand_agent_v2` (after the round 1 decisions), `hand_agent` (final reference label) and `hand_ai` (1 = yes) for the 995 reference-labeled records. `human_labels.csv` has `story_id`, `round`, `human_agent` and `hard_call` for the 110 blind human labels.

## Languages

English (`en`). Hacker News is an English-language forum. Of the 89,582 titles in the population, 92 (0.1%) contain characters from a non-Latin script. Most of the 12,188 titles with non-ASCII characters only have typographic punctuation (curly quotes, dashes). The labels were designed for English titles only.

## Collection process

**Source.** The Algolia HN Search API, `https://hn.algolia.com/api/v1/search_by_date`, filtered with `tags=story` and `numericFilters=created_at_i>=lo,created_at_i<hi`. No key is needed. Algolia limits each IP to 10,000 requests per hour and 1,000 hits per request.

**Sampling design: interval sampling (Design A).** The population is every story submitted in the 90-day window. The window is split into thirty 3-day slices. For each slice, `collect.py`

1. sends one count request to record how many stories the API says the slice holds;
2. pulls every story with twelve 6-hour queries (`hitsPerPage=1000`), splitting any window in half that reports more hits than it returned;
3. saves each response byte for byte in `raw/`, and logs time sent, time received, HTTP status and SHA-256 in `raw/_collection_log.json`.

`process.py` then removes exact duplicates, assigns each story to a slice by its own timestamp, labels titles, flags reposts, and draws **100 stories per slice with `random.Random(221)`** over story IDs in ascending order. Equal allocation gives every slice the same weight, regardless of how busy it was.

**Timeline.**

| Date (2026) | Step |
|---|---|
| Oct 19 | Feasibility probe of slices 1 and 30 (midterm) |
| Dec 8, 07:18–07:26 UTC | Full collection: 390 requests (30 count requests plus 360 window queries), 0 errors, 0 retries, 0 window splits; largest window 538 stories |
| Dec 8 | Processing, AI-assisted reference labels (995 titles), three blind human checks (50 + 30 + 30 titles), analysis |

**Completeness.** For all 30 slices, the stories collected equal the API's count exactly (89,582 in total). The stories were 53 to 143 days old at collection, so points and comments had mostly settled.

**Reference labels and their validation.** The 995 reference labels were drafted with AI assistance (Claude), from titles only, in three strata of the sample: all 213 titles containing "agent", all 582 other AI-related titles, and a seeded random 200 of the remaining 2,205 (seed 2211, counts scaled up). The dataset author then checked them **blind**: random titles shown one at a time, drafts hidden, against a bar set in advance (agreement ≥ 90% and Cohen's κ ≥ 0.80).

| Check | Titles | Agreement (95% CI) | Cohen's κ (95% CI) | Result |
|---|---:|---|---|---|
| Round 1: first drafts | 50 | 82% (69–90%) | 0.53 (0.23–0.77) | Below the bar; gray areas decided (11 labels changed) |
| Round 2: revised labels | 30 new | 87% (70–95%) | 0.64 (0.25–0.92) | Below the bar; tools around agents decided (33 labels changed) |
| **Round 3: final labels, definition frozen** | **30 new** | **97% (83–99%)** | **0.92 (0.71–1.00)** | **Passed** |
| `is_agent` rule vs. all blind labels | 110 | 93% (86–96%) | 0.79 (0.63–0.92) | The rule used in every result |

The samples were proportional stratified random draws by the current label, each excluding titles already shown. Rounds 1 and 2 developed the definition; round 3 tested the final labels with the definition frozen before labeling. Round 3's one disagreement was a tool built around coding agents whose title does not say "agent" ("Orchestrator, spawn and manage Claude Code instances remotely"). The final label was left as it was.

**Final definition (codebook v3).** An agent story is mainly about AI systems that act or use tools with some autonomy.
- *Counts:* titles using an agent word in the AI sense, including tools or runtimes that name agents; anything about MCP or A2A; news about agent products themselves (Claude Code, Codex, Devin, Muse, OpenClaw); clear actions taken by an AI on its own (attacking, hacking, a rogue act); AI automation of work.
- *Does not count:* tools, plugins, harnesses, frameworks or usage trackers built around agents whose title does not say "agent"; AI capability or feature news and vague "AI misbehaving" reports; general AI news, model releases, chatbots, AI business or policy; non-AI uses of "agent".

## Personal and sensitive information

- **In the raw responses:** each submitter's **username** (a persistent pseudonym), story titles, URLs, the text of text posts, and Algolia's highlight fields. Titles and text posts can mention real people, companies and events.
- **Removed from `dataset.csv`:** usernames, titles, full URLs, post text and highlight fields. Only IDs, timestamps, domains, counts, story type and derived labels remain.
- **Still possible:** `story_id` links each record to the public Hacker News item, including its author. The dataset is **pseudonymous, not anonymous**. Do not join it with usernames to profile individuals.
- **Aggregate only:** account concentration (the top 10 of 30,064 accounts posted 8.2% of stories) is reported as numbers, never as names.
- No sensitive categories (health, politics, etc.) are labeled or inferred.

## Known limitations

These agree with the quality audit in the report and `quality_audit.json`.

- **Keyword labels are imperfect.** Measured against the final reference labels on the sample:

  | Label | Precision | Recall |
  |---|---:|---:|
  | `is_agent` (v2, main) | 100% | 76% |
  | `is_agent_v1` (planned) | 100% | 37% |
  | `is_agent_broad` | 93% | 88% |
  | `is_ai` | 99% | 72% |

  About 9% of sampled stories are agent stories by the reference labels, against 7.0% by `is_agent`, so treat rule shares as floors. Recall of `is_agent` was lower in the second half of the window (73%) than the first (79%). Trend estimates from the rule are therefore probably conservative. Recall rests on only 1 agent story found among the 200 random "rest" titles, so it is uncertain.
- **The definition is fuzzy at the edges.** The first two blind checks reached only moderate agreement (κ = 0.53, then 0.64), with disagreements on MCP tools, AI incidents and tools built around agents. Once those were decided, the final check passed (κ = 0.92), but on only 30 titles (95% CI 0.71–1.00). Anyone drawing the line differently, for example counting all coding-agent tooling, will get a higher agent share. The rule `is_agent` agreed with the human's 110 blind labels 93% of the time (κ = 0.79).
- **The sample is too small for small changes.** The census shows the agent share rising from 6.08% to 6.70% between the first and last 45 days. The 3,000-record sample (6.9% vs. 7.1%, p = 0.89) cannot detect a change that small. Use `slice_counts.csv` for trends.
- **Snapshots.** `points` and `num_comments` are values on December 8, 2026. They are shaped by the front-page ranking, user flags and moderation, and they keep changing. Totals also drift: slice 1 had 2,342 stories at the October probe and 2,341 in December, and slice 30 went from 3,604 to 3,597. Stories deleted or killed before collection are missing.
- **Coverage skew.** Weekend-heavy slices hold fewer stories (2,453 on average with two weekend days, against 3,421 with none) and a lower agent share (5.7% vs. 6.8%). With equal allocation, weekend stories carry more weight per story. 10.1% of stories link to github.com. 28% of agent stories are Show HN posts, against about 12% of other stories.
- **Story type.** The API's `ask_hn` tag marks every text post (1,396 tagged stories do not start with "Ask HN"), so `story_type` is rebuilt from tags, title prefix and URL. 16 "Ask HN" titles without the tag are typed `ask_hn` by their prefix.
- **Titles.** 2,313 titles (2.6%) are exactly 80 characters, HN's limit, and may be truncated, which can hide label words. 237 titles go over 80 characters only because HN appends tags like `[pdf]` or `[video]`.
- **Reposts are window-relative.** `is_repost` only looks back to July 18. It flags 3.5% of slice 1 and 12.2% of slice 30, so do not compare it across time.
- **One community, one quarter.** The results describe an English-speaking, engineer-heavy forum over 90 days. They do not describe the software industry.

## License and redistribution

- **What the source permits.** Hacker News is run by Y Combinator. Its [terms of use](https://www.ycombinator.com/legal) say users own the content they post. Without YC's authorization, they prohibit copying, scraping, distributing or making derivative works of site content, and using the site commercially. The Algolia HN Search API is public and free, but it does not grant a redistribution license.
- **What is shared here.** `dataset.csv`, `slice_counts.csv` and `manual_check.csv` contain only factual metadata (IDs, timestamps, domains, counts) and my own derived labels. No titles, text or usernames are included. Anyone who needs titles can look them up from the story IDs through the API, under its terms.
- **`raw/`** holds the unmodified API responses so that the dataset can be verified and rebuilt. It is included for grading and verification only. **Do not republish it.**
- **What I permit.** My labels, the processed files and this documentation are released under **CC BY 4.0**. The code is released under the **MIT License**. Please use the dataset for non-commercial research and teaching. Underlying Hacker News content remains subject to Y Combinator's terms. This is my reading of the terms, not legal advice.

## Recommended citation

> Siddiqui, U. (2026). *Hacker News AI-Agent Stories, July–October 2026: A Time-Sampled Dataset* (Version 1.0) [Data set]. Collected December 8, 2026, from the Algolia HN Search API.

```bibtex
@misc{siddiqui2026hnagents,
  author       = {Siddiqui, Umair},
  title        = {Hacker News AI-Agent Stories, July--October 2026: A Time-Sampled Dataset},
  year         = {2026},
  version      = {1.0},
  note         = {Collected December 8, 2026, from the Algolia HN Search API}
}
```
