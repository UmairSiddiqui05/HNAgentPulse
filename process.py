"""
process.py

Turns the raw API responses in raw/ into the processed dataset.

    python process.py                 # reads raw/, writes dataset.csv, slice_counts.csv, quality_audit.json
    python process.py --raw-dir raw_rerun --out-dir out_rerun

Deterministic: no clock, no network, sorted inputs and a fixed seed, so the same
raw/ always reproduces byte-identical outputs.

Steps
  1. Read every slice window response (sliceNN_lo_hi.json) in file-name order.
  2. Exact duplicates: the same story ID returned twice is kept once (first copy).
  3. Each story is assigned to a 3-day slice from its own created_at_i timestamp.
  4. Titles are normalized (HTML entities decoded, Unicode NFKC, whitespace
     collapsed) and labeled with the keyword rules below. Story type comes from
     the show_hn/launch_hn tags, the "Ask HN" title prefix and whether there is a URL.
  5. Near-duplicates (reposts): stories whose normalized URL, or for text posts
     normalized title, was already submitted earlier in the window are flagged
     is_repost. They are kept, because each is a separate submission.
  6. A seeded random sample of 100 stories per slice is drawn (seed 221).
  7. Outputs: dataset.csv (the sample), slice_counts.csv (every slice's full
     population counts) and quality_audit.json (the numbers behind the audit).

Titles and usernames are used here but are not written to any output (see the
datasheet: titles are user-written content with no clear redistribution license,
and usernames are persistent pseudonyms).
"""

import argparse
import csv
import glob
import html
import json
import os
import random
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime, timezone
from urllib.parse import parse_qsl, urlencode, urlparse

WINDOW_START = 1784332800  # 2026-07-18T00:00:00Z
SLICE_SECONDS = 3 * 24 * 3600
N_SLICES = 30
SAMPLE_PER_SLICE = 100
SEED = 221
HN_TITLE_LIMIT = 80

_AI_WORDS = (r"AI|LLMs?|GPT[-\w.]*|ChatGPT|machine learning|OpenAI|Anthropic|DeepMind|Claude|Codex|Gemini|"
             r"Copilot|Mistral|Llama|Grok|Qwen|DeepSeek|Kimi")
_ABBR_AI = r"(?<!\w)A\.I\.(?!\w)"  # "A.I." needs its own boundaries

# Rule v1, as planned in the midterm proposal: an agent word plus AI context in the same title,
# and not a common non-AI phrase. Kept for comparison (field is_agent_v1).
AGENT_V1 = re.compile(r"\b(multi-)?agent(s|ic)?\b", re.I)
AI_CONTEXT = re.compile(rf"\b({_AI_WORDS}|models?|ML)\b|{_ABBR_AI}", re.I)
BLOCK_V1 = re.compile(
    r"\b(federal|FBI|ICE|CIA|DEA|border|secret|special|undercover|double|travel|real[- ]estate|"
    r"insurance|talent|sports|free|user)[ -]agents?\b",
    re.I,
)

# Rule v2 (final, field is_agent). In 2026 Hacker News titles "agent" almost always means an AI agent,
# so v1's AI-context requirement missed stories like "A graph runner for coding agents". v2 was
# designed from titles OUTSIDE the 3,000-story sample, then evaluated on hand labels of the sample.
#   - software terms that are never AI agents are removed first (User-Agent header, ssh-agent, gpg-agent);
#   - a human-agent phrase (federal agents, travel agent, ...) makes the title negative unless the
#     title also has AI context ("AI travel agent" stays positive).
AGENT_V2 = re.compile(r"\b(multi-?|sub-?)?agent(s|ic)?\b", re.I)
HARD_BLOCK = re.compile(r"\buser[- ]agents?\b|\b(ssh|gpg)[- ]agent\b", re.I)
SOFT_BLOCK = re.compile(
    r"\b(federal|FBI|ICE|CIA|DEA|CBP|DHS|HSI|border( patrol)?|immigration|secret( service)?|special|"
    r"undercover|double|foreign|travel|real[- ]estate|insurance|talent|sports|free|sales|literary|"
    r"sleeper)[ -]agents?\b",
    re.I,
)

# "About AI" flag (is_ai): AI words without the generic "model(s)"/"ML", plus a few AI-only terms.
AI_STRICT = re.compile(
    rf"\b({_AI_WORDS}|agentic|vibe[- ]coding|neural network|chatbots?|generative)\b|{_ABBR_AI}", re.I
)
# Broad definition for the sensitivity check: rule v2 OR agent products and protocols named without "agent".
AGENT_PRODUCTS = re.compile(
    r"\b(Claude Code|Codex CLI|OpenAI Codex|Devin|Aider|OpenHands|Jules|AutoGPT|LangGraph|CrewAI|OpenClaw|"
    r"MCP|Model Context Protocol|A2A|computer[- ]use|browser[- ]use)\b",
    re.I,
)

TRACKING_PARAMS = re.compile(r"^(utm_.*|ref|ref_src|source|fbclid|gclid|mc_cid|mc_eid|s|si)$", re.I)

FIELDS = [
    "story_id", "created_at", "slice", "slice_start", "story_type", "url_domain",
    "points", "num_comments", "is_ai", "is_agent", "is_agent_v1", "is_agent_broad", "is_repost",
    "collected_at", "hn_url",
]


def norm_title(t):
    t = html.unescape(t or "")
    t = unicodedata.normalize("NFKC", t)
    return re.sub(r"\s+", " ", t).strip()


def label(title):
    """Returns is_ai, is_agent (v2), is_agent_v1, is_agent_broad, has_agent_word."""
    has_ai = bool(AI_CONTEXT.search(title))
    v1 = bool(AGENT_V1.search(title)) and has_ai and not BLOCK_V1.search(title)
    t2 = HARD_BLOCK.sub(" ", title)
    agent_word = bool(AGENT_V2.search(t2))
    v2 = agent_word and not (SOFT_BLOCK.search(t2) and not has_ai)
    broad = v2 or (bool(AGENT_PRODUCTS.search(t2)) and not (SOFT_BLOCK.search(t2) and not has_ai))
    is_ai = bool(AI_STRICT.search(title)) or v2 or broad
    return is_ai, v2, v1, broad, agent_word


def domain_of(url):
    try:
        host = (urlparse(url).hostname or "").lower()
    except ValueError:
        return None
    if host.startswith("www."):
        host = host[4:]
    return host or None


def norm_url(url):
    try:
        p = urlparse(url.strip())
    except ValueError:
        return None
    host = (p.hostname or "").lower()
    if host.startswith("www."):
        host = host[4:]
    if not host:
        return None
    q = [(k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not TRACKING_PARAMS.match(k)]
    path = p.path.rstrip("/")
    return f"{host}{path}" + (f"?{urlencode(sorted(q))}" if q else "")


def engagement_groups(rows):
    """Census-level engagement for agent (v2), other AI, and non-AI stories (stdlib only)."""
    groups = {"agent": [r for r in rows if r["is_agent"]],
              "other_ai": [r for r in rows if r["is_ai"] and not r["is_agent"]],
              "non_ai": [r for r in rows if not r["is_ai"]]}
    out = {}
    for g, rs in groups.items():
        pts = sorted(r["points"] for r in rs if r["points"] is not None)
        com = [r["num_comments"] for r in rs if r["num_comments"] is not None]
        n = len(rs)
        out[g] = {
            "n": n,
            "median_points": pts[len(pts) // 2] if pts else None,
            "share_points_ge_10": round(sum(p >= 10 for p in pts) / n, 4) if n else None,
            "share_points_ge_100": round(sum(p >= 100 for p in pts) / n, 4) if n else None,
            "share_any_comment": round(sum(c > 0 for c in com) / n, 4) if n else None,
            "share_show_hn": round(sum(r["story_type"] == "show_hn" for r in rs) / n, 4) if n else None,
            "share_github": round(sum(r["url_domain"] == "github.com" for r in rs) / n, 4) if n else None,
        }
        for t in ("show_hn", "link"):
            sub = [r for r in rs if r["story_type"] == t]
            out[g][f"{t}_n"] = len(sub)
            out[g][f"{t}_share_points_ge_10"] = (
                round(sum(r["points"] is not None and r["points"] >= 10 for r in sub) / len(sub), 4) if sub else None)
    return out


def iso(ts):
    return datetime.fromtimestamp(ts, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def b(x):
    return "true" if x else "false"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", default="raw")
    ap.add_argument("--out-dir", default=".")
    args = ap.parse_args()

    with open(os.path.join(args.raw_dir, "_collection_log.json"), encoding="utf-8") as f:
        clog = json.load(f)
    received = {}
    for e in clog["requests_log"]:
        if e.get("status") == 200 and "sha256" in e:
            received[e["file"]] = e["received_at"]

    window_files = sorted(
        p for p in glob.glob(os.path.join(args.raw_dir, "slice*_*.json")) if not p.endswith("_count.json")
    )
    count_files = sorted(glob.glob(os.path.join(args.raw_dir, "slice*_count.json")))
    api_count = {}
    for p in count_files:
        sl = int(os.path.basename(p)[5:7])
        with open(p, encoding="utf-8") as f:
            api_count[sl] = json.load(f).get("nbHits")

    audit = Counter()
    stories, seen = {}, set()
    field_missing = Counter()
    raw_keys = Counter()
    created_mismatch = 0
    for p in window_files:
        fname = os.path.basename(p)
        file_slice = int(fname[5:7])
        with open(p, encoding="utf-8") as f:
            data = json.load(f)
        for h in data.get("hits", []):
            audit["hits_total"] += 1
            for k in h:
                raw_keys[k] += 1
            sid = h.get("objectID")
            if sid in seen:
                audit["exact_duplicate_hits"] += 1
                continue
            seen.add(sid)
            for k in ("title", "url", "points", "num_comments", "author", "created_at", "created_at_i", "story_text"):
                v = h.get(k)
                if v is None or v == "":
                    field_missing[k] += 1
            ts = h.get("created_at_i")
            ca = h.get("created_at")
            if ca and ts is not None:
                parsed = int(datetime.strptime(ca[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp())
                if parsed != ts:
                    created_mismatch += 1
            sl = (ts - WINDOW_START) // SLICE_SECONDS + 1 if ts is not None else None
            if sl != file_slice:
                audit["slice_mismatch_file_vs_timestamp"] += 1
            if sl is None or not 1 <= sl <= N_SLICES:
                audit["outside_window"] += 1
                continue
            raw_title = h.get("title") or ""
            title = norm_title(raw_title)
            tags = h.get("_tags") or []
            url = h.get("url") or ""
            stories[sid] = {
                "story_id": int(sid),
                "ts": ts,
                "slice": sl,
                "title": title,
                "raw_title": raw_title,
                "tags": tags,
                "url": url,
                "author": h.get("author"),
                "points": h.get("points"),
                "num_comments": h.get("num_comments"),
                "collected_at": received.get(fname),
            }

    # Labels, types, domains, consistency checks
    type_counts = Counter()
    for s in stories.values():
        t, raw = s["title"], s["raw_title"]
        s["is_ai"], s["is_agent"], s["is_agent_v1"], s["is_agent_broad"], s["agent_word"] = label(t)
        # The API's ask_hn tag marks every text post without a URL (Tell HN, untitled text posts, ...),
        # not just "Ask HN:" posts, so the type is decided from the show_hn/launch_hn tags, the title
        # prefix and whether the story has a URL.
        is_show = "show_hn" in s["tags"]
        is_ask_tag = "ask_hn" in s["tags"]
        ask_prefix = t.lower().startswith("ask hn")
        if is_show:
            s["story_type"] = "show_hn"
        elif "launch_hn" in s["tags"]:
            s["story_type"] = "launch_hn"
        elif ask_prefix:
            s["story_type"] = "ask_hn"
        elif not s["url"]:
            s["story_type"] = "text"
        else:
            s["story_type"] = "link"
        type_counts[s["story_type"]] += 1
        if t.lower().startswith("show hn") != is_show:
            audit["show_hn_tag_vs_title_prefix_disagree"] += 1
        if is_ask_tag and not ask_prefix:
            audit["ask_hn_tag_without_ask_prefix"] += 1
        if ask_prefix and not is_ask_tag:
            audit["ask_prefix_without_ask_hn_tag"] += 1
        s["url_domain"] = domain_of(s["url"]) if s["url"] else None
        if s["url"] and not s["url_domain"]:
            audit["url_unparseable"] += 1
        if html.unescape(raw) != raw:
            audit["title_html_entities"] += 1
        if raw != raw.strip() or "  " in raw:
            audit["title_extra_whitespace"] += 1
        if unicodedata.normalize("NFKC", raw) != raw:
            audit["title_changed_by_nfkc"] += 1
        if any(ord(c) > 127 for c in t):
            audit["title_non_ascii"] += 1
        if re.search(r"[^\x00-\x7F -ɏ -⁯₠-⃏℀-⅏]", t):
            audit["title_non_latin_script"] += 1
        if "�" in raw or "Ã" in raw:
            audit["title_mojibake"] += 1
        if len(t) > HN_TITLE_LIMIT:
            audit["title_over_80_chars"] += 1
        if len(t) == HN_TITLE_LIMIT:
            audit["title_exactly_80_chars"] += 1
        if t.endswith(("...", "…")):
            audit["title_ends_with_ellipsis"] += 1
        for k in ("points", "num_comments"):
            v = s[k]
            if v is not None and not isinstance(v, int):
                audit[f"{k}_non_integer"] += 1
            if isinstance(v, int) and v < 0:
                audit[f"{k}_negative"] += 1
        if s["agent_word"] and not s["is_agent_v1"]:
            audit["agent_word_but_v1_negative"] += 1
        if s["agent_word"] and not s["is_agent"]:
            audit["agent_word_but_v2_negative"] += 1
        if HARD_BLOCK.search(t):
            audit["hard_block_phrase"] += 1

    # Near-duplicates (reposts within the window)
    keyed = defaultdict(list)
    for s in stories.values():
        key = norm_url(s["url"]) if s["url"] else None
        if key is None and not s["url"]:
            key = "title:" + re.sub(r"[^a-z0-9]+", " ", s["title"].lower()).strip()
        if key and key != "title:":
            keyed[key].append(s)
    for s in stories.values():
        s["is_repost"] = False
    repost_groups = 0
    for group in keyed.values():
        if len(group) > 1:
            repost_groups += 1
            group.sort(key=lambda x: (x["ts"], x["story_id"]))
            for s in group[1:]:
                s["is_repost"] = True

    # Seeded sample: 100 per slice
    by_slice = defaultdict(list)
    for s in stories.values():
        by_slice[s["slice"]].append(s)
    rng = random.Random(SEED)
    sample = []
    for sl in range(1, N_SLICES + 1):
        pool = sorted(by_slice.get(sl, []), key=lambda x: x["story_id"])
        k = min(SAMPLE_PER_SLICE, len(pool))
        sample.extend(rng.sample(pool, k))
    sample.sort(key=lambda x: (x["slice"], x["ts"], x["story_id"]))

    os.makedirs(args.out_dir, exist_ok=True)
    with open(os.path.join(args.out_dir, "dataset.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(FIELDS)
        for s in sample:
            start = WINDOW_START + (s["slice"] - 1) * SLICE_SECONDS
            w.writerow([
                s["story_id"], iso(s["ts"]), s["slice"], iso(start)[:10], s["story_type"],
                s["url_domain"] or "", "" if s["points"] is None else s["points"],
                "" if s["num_comments"] is None else s["num_comments"],
                b(s["is_ai"]), b(s["is_agent"]), b(s["is_agent_v1"]), b(s["is_agent_broad"]), b(s["is_repost"]),
                s["collected_at"] or "", f"https://news.ycombinator.com/item?id={s['story_id']}",
            ])

    sampled_ids = {s["story_id"] for s in sample}
    with open(os.path.join(args.out_dir, "slice_counts.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["slice", "slice_start", "slice_end", "api_count", "stories", "sampled",
                    "ai_stories", "agent_stories", "agent_v1_stories", "agent_broad_stories", "show_hn", "ask_hn",
                    "reposts", "weekend_days"])
        for sl in range(1, N_SLICES + 1):
            pool = by_slice.get(sl, [])
            start = WINDOW_START + (sl - 1) * SLICE_SECONDS
            days = [datetime.fromtimestamp(start + d * 86400, timezone.utc) for d in range(3)]
            w.writerow([
                sl, iso(start)[:10], iso(start + SLICE_SECONDS - 1)[:10], api_count.get(sl, ""), len(pool),
                sum(s["story_id"] in sampled_ids for s in pool),
                sum(s["is_ai"] for s in pool), sum(s["is_agent"] for s in pool),
                sum(s["is_agent_v1"] for s in pool), sum(s["is_agent_broad"] for s in pool),
                sum(s["story_type"] == "show_hn" for s in pool), sum(s["story_type"] == "ask_hn" for s in pool),
                sum(s["is_repost"] for s in pool), sum(d.weekday() >= 5 for d in days),
            ])

    def summarize(rows):
        n = len(rows)
        authors = Counter(r["author"] for r in rows if r["author"])
        domains = Counter(r["url_domain"] for r in rows if r["url_domain"])
        top10_auth = sum(c for _, c in authors.most_common(10))
        top10 = {a for a, _ in authors.most_common(10)}
        return {
            "n": n,
            "missing": {
                "url": sum(not r["url"] for r in rows),
                "url_by_type": dict(Counter(r["story_type"] for r in rows if not r["url"])),
                "points": sum(r["points"] is None for r in rows),
                "num_comments": sum(r["num_comments"] is None for r in rows),
                "collected_at": sum(r["collected_at"] is None for r in rows),
            },
            "types": dict(Counter(r["story_type"] for r in rows)),
            "ai": sum(r["is_ai"] for r in rows),
            "agent_by_top10_authors": sum(r["is_agent"] and r["author"] in top10 for r in rows),
            "agent": sum(r["is_agent"] for r in rows),
            "agent_v1": sum(r["is_agent_v1"] for r in rows),
            "agent_word": sum(r["agent_word"] for r in rows),
            "agent_broad": sum(r["is_agent_broad"] for r in rows),
            "reposts": sum(r["is_repost"] for r in rows),
            "distinct_authors": len(authors),
            "top10_authors_share": round(top10_auth / n, 4) if n else None,
            "top1_author_share": round(authors.most_common(1)[0][1] / n, 4) if authors else None,
            "distinct_domains": len(domains),
            "top_domains": domains.most_common(10),
            "points_zero_or_one": sum(r["points"] is not None and r["points"] <= 1 for r in rows),
            "engagement_by_group": engagement_groups(rows),
        }

    pop = list(stories.values())
    out = {
        "collection": {
            "run_started": clog.get("run_started"), "run_finished": clog.get("run_finished"),
            "status": clog.get("status"), "n_requests": clog.get("n_requests"),
            "requests_non_200": sum(1 for e in clog["requests_log"] if e.get("status") != 200),
            "retries": sum(1 for e in clog["requests_log"] if e.get("attempt", 1) > 1),
            "window_splits": sum("split in half" in i for i in clog.get("issues", [])),
            "issues": clog.get("issues", []),
            "window_files": len(window_files), "count_files": len(count_files),
        },
        "hits_total": audit["hits_total"],
        "exact_duplicate_hits": audit["exact_duplicate_hits"],
        "unique_stories": len(stories),
        "outside_window": audit["outside_window"],
        "slice_mismatch_file_vs_timestamp": audit["slice_mismatch_file_vs_timestamp"],
        "created_at_vs_created_at_i_mismatch": created_mismatch,
        "api_count_total": sum(v for v in api_count.values() if v is not None),
        "api_count_minus_collected_by_slice": {
            sl: (api_count.get(sl) or 0) - len(by_slice.get(sl, [])) for sl in range(1, N_SLICES + 1)
        },
        "raw_field_missing_unique_stories": dict(field_missing),
        "raw_key_presence": dict(raw_keys),
        "repost_groups": repost_groups,
        "consistency": {k: v for k, v in audit.items() if k not in
                        ("hits_total", "exact_duplicate_hits", "outside_window", "slice_mismatch_file_vs_timestamp")},
        "population": summarize(pop),
        "sample": summarize(sample),
    }
    with open(os.path.join(args.out_dir, "quality_audit.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1, sort_keys=True)

    print(f"unique stories {len(stories):,} from {audit['hits_total']:,} hits "
          f"({audit['exact_duplicate_hits']} exact duplicates removed); sampled {len(sample):,}")
    print(f"population: AI {out['population']['ai']:,}, agent {out['population']['agent']:,}; "
          f"sample: AI {out['sample']['ai']}, agent {out['sample']['agent']}")


if __name__ == "__main__":
    main()
