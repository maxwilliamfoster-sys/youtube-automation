# Experiments: @buriedcasefiles (TikTok)

These rules come from `Projects/Content-Bots/growth-lab` (README, EXPERIMENT_TEMPLATE, growth_stats.py).
- Judge with `python analytics/compare.py`, which scores every video at 72h on average % watched.
- Guardrails: views@72h and likes per 1k.
- Each arm needs at least 15 and at most 30 posts. At 15 per arm, watch % can detect a lift of about 1.49x; views would need about 1.67x.
- Findings and the changelog stay in QUALITY_LOG.md. This file holds the pre-registrations.
- Nothing live changes without the owner's yes.

**From now on: one variable per test, assigned per post at random** (an `exp` JSON column in posts_log.csv; compare.py already reads it). No more before/after format bundles.

## T1 / v4 cohort review (before/after; legacy)         status: running
- What: `v3-calm-world` (T1, from 10-09) was followed on 10-13 by `v4-mood-visuals`, before T1 was judged.
- Primary metric: median avg % watched at 72h. Guardrails: views@72h, likes per 1k.
- Caveat: these are date cohorts, so time effects are mixed in. Treat the result as direction only.
- Judge: ~2026-10-24, once each cohort has ≥8 videos past 72h (QUALITY_LOG gate).
- Result: —

## E1: case-specific comment question                    status: planned (after the T1/v4 review)
- Hypothesis: A question tied to the specific case, instead of the generic "What do you think? Comment below", raises comments per 1k (currently 0.11%) without hurting watch %.
- Variable: the CTA line only. Arms: per-post coin flip p=0.5, recorded in posts_log `exp`.
- Primary metric: comments per 1k views at 72h. Guardrail: avg % watched.
- Min/max n per arm: 15 / 30.

## E-recent: cases a court finished in the last 2 years        status: queued 2026-11-29 (after the length tests; not built yet)
- Why: autopilot review 2026-11-29 (analytics-check/autopilot/reviews/2026-11-29_buried.md). Stage 3: 7 weeks without a new high, every post lands at ~650-730 views. Both UK rivals' biggest posts this fortnight are cases that were just in the news: Charley Bourne's Carla Georgescu (Preston, 471K vs ~110K typical) and Matthew Perry (419K); Caitlyn's Chloe Watson (302K, about 3x her median). Our picker draws only from an old Wikipedia pool (971 of 1,082 left), mostly 1970s-2000s.
- Variable: the case pool only. On a per-post coin flip (p=0.5, posts_log `exp.case_recent`), the case comes from cases whose FINAL court outcome (sentence passed, or acquittal) is dated in the last 24 months. Same script, cartoon, voice and gates.
- Legal (never weakened): no case with live proceedings (charged, on trial, awaiting sentence, appeal reported as pending; UK contempt rules); the legal, compliance and fact-check gates run unchanged; outcome stated plainly ("was convicted of", "was found not guilty").
- Primary metric: views at 72h (topic changes who TikTok shows it to, not how long they watch). Guardrails: avg % watched, likes per 1k.
- Min/max n per arm: 15 / 30.
- Build first: a recent-case source (Wikipedia articles with a sentencing date in the last 24 months, checked against the article text), the live-proceedings filter with tests, then a never-posted sample checked with the kit.

## Queue (research 2026-10-15, growth-lab/research/reports/TikTok growth and testing methods.md)
1. A spoken cold open ("[place], [year], [odd fact]") with word-by-word captions vs the 3.6s boxed hook card (E3).
2. Narrator 15–25% faster (Scary Interesting speaks at 3.9–4.2 words/s).
3. End on the payoff line, with no outro.
4. Case mix weighted toward strange historical deaths with no living suspects.
5. Planned 2-part series with a pinned link from Part 1.

**First, at no cost:** in TikTok Studio, check the lowest-view posts for a "not eligible for For You" notice. The ~300 floor might be that, not the hook.
