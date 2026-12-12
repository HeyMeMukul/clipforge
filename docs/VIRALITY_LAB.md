# The Virality Lab

This is how we get better every week without lying to ourselves about "the algorithm".

## 1. What can and cannot be reverse engineered

**You cannot extract the recommender from the app.** YouTube and Instagram rank server-side. The
client ships telemetry names, UI experiments, and player events; it does not ship the ranking
function. The ranking changes constantly and is trained on data we will never see.

**What the client can tell us:** which events exist (`viewed`, `swiped away`, `watch time`, `share`,
`save`), which surfaces exist (Home, Suggested, Search, Profile), and which UI experiments are
running. That is product archaeology, not an algorithm.

**What actually works:** treat the platform as a black box and run controlled experiments on **your
own** accounts. The input is the clip; the output is the metric. That is a legitimate reverse
engineering of behaviour, and it is the only one that generalises to your channel.

**What we will not do:** scrape Instagram, automate the apps, reverse engineer private APIs, buy
views, or use engagement pods. Those risk the accounts and violate the terms. The juice is not worth
the squeeze.

## 2. The metrics that matter

| Platform | First signal | Retention | Distribution signal |
|---|---|---|---|
| YouTube Shorts | viewed vs swiped away (1-2s) | average view duration / % | shares, subscribers gained |
| Instagram Reels | 3s hold | watch time | sends per reach, saves |
| TikTok | 1s hold | completion | shares, rewatch |

Derived numbers we track per clip:

- **hook rate** = 2-second hold (or 3-second on IG)
- **retention** = average view duration / clip duration
- **share rate** = shares per 1,000 views
- **follow rate** = follows per 1,000 views
- **comment rate** = comments per 1,000 views

A clip with low views but high retention is a **distribution** problem. A clip with high impressions
but low retention is a **hook** problem. High retention but low shares is a **payoff** problem.

## 3. The data loop

```
rank -> render -> extract features -> publish -> track -> lab -> coach -> next experiment
```

- `clipforge features --all` extracts pre-publish features for every clip.
- `clipforge track` pulls views, likes, comments, shares, average view %, follows.
- `clipforge lab` groups outcomes by hook type, length, layout, style profile, published variant
  (captions vs motion), face, campaign, platform.
- `clipforge coach` sends the dataset to the local OpenCode agent for a diagnosis and 1-2 next
  experiments.

The feature extractor is deterministic and local. The interpretation is the agent's job.

## 4. Feature schema

Stored in `clip_features` as JSON:

| Feature | Why it matters |
|---|---|
| `duration_s` | completion and payout per view |
| `words_per_minute` | density; too slow loses, too fast confuses |
| `hook_chars`, `hook_words` | on-screen readability |
| `hook_type` | one of the 12 archetypes in `config/hooks.yaml` |
| `hook_question`, `hook_number`, `hook_you`, `hook_negation`, `hook_curiosity` | testable hook flags |
| `sentences`, `avg_sentence_words` | complexity |
| `exclamations`, `questions`, `laughs` | emotional signal |
| `filler_ratio` | dead weight |
| `title_chars`, `title_question` | packaging |
| `lufs`, `silence_starts` | technical quality |
| `face_ratio`, `layout` | framing |
| `scene_changes` | pace / visual variety |

The first 10-20 posts are a baseline, not a model. Do not fit a machine-learning model on 15 rows.
Use medians and experiments until you have 50+ posts.

## 5. Hook archetypes

The 12 archetypes live in `config/hooks.yaml`: curiosity gap, contradiction, stakes, confession,
direct address, negation, number, reaction, before/after, social proof, pattern interrupt, list.

Rules:

- The hook must be true to the clip. A lie gets the swipe and the report.
- One idea per hook. Maximum 3 lines. No emoji.
- Do not use a hook that only works with context the viewer does not have.
- Do not reuse the same archetype five times in a row; the audience habituates.

## 6. Retention diagnostic tree

```
Low views?
├─ Low impressions -> distribution/packaging/posting time, not the edit
└─ High impressions
   ├─ Low 2s hold -> hook (first frame, first line, text)
   ├─ Good 2s hold, low AVD -> mid-clip pacing (dead air, repeated setup)
   ├─ High AVD, low shares -> payoff not strong enough / not relatable
   └─ High shares, low follows -> channel identity is unclear
```

Run the diagnosis on medians, not on one post.

## 7. Experiment protocol

1. **One variable per experiment.** Hook type, length, cover, caption style, or posting window.
2. **10 posts minimum per variant.** Under 10, it is a vibe, not a result.
3. **Wait 72 hours** before judging. Shorts can spike on day 3-7.
4. **Compare medians**, not averages, and not the best post.
5. **Same campaign and platform** inside one comparison.
6. **Never post the same clip twice** to test hooks. That violates campaign rules. Generate three
   hook variants, pick the best one *before* posting, then test the winning archetype on the next
   clips.
7. **Log the experiment** in `docs/EXPERIMENTS.md` (copy the template below).

Template:

```
## Experiment: <name>
- Variable:
- Hypothesis:
- Start / end:
- Clips:
- Median views:
- Hook rate / retention / shares:
- Decision: keep / kill / retest
- Notes:
```

## 8. 30-day experiment calendar

| Week | Variable | What you learn |
|---|---|---|
| 1 | Hook archetype | which opening style your audience stops for |
| 2 | Length (<=20s vs 21-35s vs 36-50s) | completion vs payout trade-off |
| 3 | Cover / first frame | whether the grid and the first frame matter |
| 4 | Posting window (morning / midday / evening) | your channel's best slot |

Do not change two variables in the same week. You will learn nothing.

## 9. Commands

```bash
.venv/bin/clipforge features --all
.venv/bin/clipforge lab
.venv/bin/clipforge track
.venv/bin/clipforge coach
```

`lab` works with zero posts (it tells you so). `coach` needs published metrics.

## 10. What not to do

- Do not buy views, followers, likes, or comments.
- Do not use engagement pods or "comment for comment".
- Do not post the same edit twice on one account.
- Do not scrape Instagram or automate the apps.
- Do not reverse engineer the recommender and pretend a client bundle is the ranking function.
- Do not fit a model on 15 posts and call it a strategy.
- Do not chase a million views as a plan. Chase a repeatable median first; outliers follow.

## 11. "Proof of virality"

Public leaderboards are survivorship bias: they show the outliers, not the median. A screenshot is
not evidence. The only auditable proof is:

1. your own post URL,
2. views pulled from the platform API,
3. the campaign's CPM and approval status,
4. the payout.

That is why the pipeline stores post IDs, metrics snapshots, and Vyro submissions. If a clip pops,
you can prove it and get paid. If a program promises virality, ask for the median and the churn.

Manual competitive review is allowed: watch 20 top clips a week in your niche, log the hook type,
length, caption style, and first frame in a sheet. Do not scrape; just observe. Patterns will show up
faster than any "algorithm hack".

### What to check in a paid clipping program

- Is the rate per 1M views or per 1K? What is the actual CPM after fees?
- Is the budget stated, and is it refreshed? A $2k campaign is a finite pool.
- What is the approval rate, and what are the top rejection reasons?
- Does it require the live link **and** the source file?
- When do views start counting, and what is the clawback policy?
- Does the leaderboard show the median or only the top 0.1%?
- Is there a follower minimum, an exclusivity clause, or a paid-boost restriction?
- How and when do payouts clear (minimum, cadence, processor)?

A leaderboard is marketing, not an audit. Ask for the median and the churn.
