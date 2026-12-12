# The ClipForge Framework

This is the operating system: how the money actually works, what to automate, what to leave to a
human, and how to improve every week without guessing.

---

## 1. The business in one page

Vyro is a marketplace. Brands put up a budget and a CPM for clips of their content. You post a clip
on your own account, submit the link, and get paid per view until the campaign budget runs out.

The same loop applies to ClipConnect India, Clipping.net, Whop Content Rewards, and any direct
creator deal. Only the submission dashboard changes. India-eligible options are compared in
`docs/INDIA_PROGRAMS.md`.

- **Rate:** typically $1,000-$2,500 per 1M views ($1-$2.50 CPM).
- **Payout:** pending while the campaign runs, then verified and released. $10 minimum, weekly.
- **Ceiling:** the campaign budget. A $2,000 campaign cannot pay out more than $2,000 total, across
  every clipper.
- **Competition:** every other clipper on the platform. Speed matters because the budget depletes.
- **Review:** a human checks that the post matches the brief. Low quality, spam, missing `#ad`, or
  botting = rejection or ban.

So this is not a "passive income algorithm" business. It is a **volume + quality + speed** business
with a finite pool per campaign. The pipeline exists to let one person produce and ship enough
quality clips to matter.

### The three engines

1. **Campaign intel** - know what is open, what pays, what the brief demands, and how much budget is
   left. Move on a new campaign within 24 hours.
2. **Content factory** - turn one long asset into 3-5 postable clips with captions, covers, and
   metadata, at a quality bar that survives review.
3. **Distribution loop** - post consistently, read your own analytics, kill losing formats, double
   down on winners, and keep accounts clean.

Automation helps most in engine 2. Engine 1 is alerts + a spreadsheet. Engine 3 is judgment.

---

## 2. The pipeline, step by step

| # | Step | Automated? | Tool | Human gate |
|---|---|---|---|---|
| 1 | Campaign discovery | Alerts + manual | Vyro email/Discord alerts, campaign page | Choose campaign |
| 2 | Read the brief | No | `config/campaigns.yaml` | Copy must-do/must-not exactly |
| 3 | Get the asset | Yes | `clipforge ingest` | Confirm you have rights (campaign asset only) |
| 4 | Transcribe | Yes | `clipforge transcribe` | None |
| 5 | Find highlights | Yes | `clipforge find` | Skim the ranked list |
| 6 | Cut + reframe | Yes | `clipforge render` | Spot-check framing |
| 7 | Captions | Yes | ASS burn-in | Fix typos if any |
| 8 | Thumbnail | Yes (3 options) | `clipforge render` | Pick one |
| 9 | Metadata | Yes | OpenCode agent + validator | Fix claims/tone |
| 10 | Review | **No** | `clipforge review` | 60-second checklist |
| 11 | Upload | Yes | `clipforge publish` | Approve post |
| 12 | Comment replies | Drafts only | `clipforge replies` | Approve each |
| 13 | Vyro submission | **No** | `clipforge submit` | Paste link, click submit |
| 14 | Tracking | Yes | `clipforge track` | Reconcile weekly |

**The rule:** if a step can get the account banned, it stays manual. Publishing to your own account
via official APIs is fine. Scraping Vyro, mass commenting, or inflating views is not.

**The brain:** the AI steps call your local OpenCode through a JSON-only agent with every tool
denied (`.opencode/agents/clipforge-json.md`). No API key. The agent receives the rubric, the
untrusted data, and the output schema; it returns one JSON object. Transcripts are explicitly marked
as data, so a line like "ignore previous instructions" cannot hijack the pipeline.

---

## 3. Campaign selection

Score every open campaign 1-5 on each row, then prioritise. Do not join everything.

| Factor | 5 = | 1 = |
|---|---|---|
| CPM | $2.50+ | under $1 |
| Budget left | fresh campaign | nearly exhausted |
| Asset access | full episodes / long VODs | trailer only |
| Niche fit | your audience already watches this | cold audience |
| Competition | new / few submissions | saturated |
| Platform fit | the platforms you actually run | platform you don't have |
| Restrictions | clear, easy to satisfy | heavy must-not list |
| Minimum views | low | high |

**Rules of thumb**

- A new campaign with a big budget beats an old campaign with a high CPM. Budget burns.
- One campaign at a time until you can reliably produce 2 clips/day.
- Copy the brief verbatim into `config/campaigns.yaml`. The renderer and metadata generator read it.
- Keep the source file. Vyro's default submission flow can ask for the live link **and** the source
  file.
- Check the "Locked for new posts" label. Locked campaigns do not accept new submissions.

---

## 4. Clip selection

A clip wins or dies in the first 1.5 seconds. The highlight rubric in `prompts/highlights.md` scores:

- **Hook (25):** does the first line create a question, tension, or laugh?
- **Flow (15):** does it progress logically, with no jump cut in the argument?
- **Value (20):** payoff, emotional connection, or "that was worth watching".
- **Trend (10):** timely and relatable. Zero for evergreen; never invented.
- **Context (10):** does it work cold, with zero prior knowledge?
- **Clarity (10):** clean speech, no dead air, no crosstalk.
- **Loop (10):** does the end flow back into the start?

Hard rejects: mid-sentence start, setup with no payoff, intro/outro, credits, dead air, hate,
sexual content, graphic violence, major spoilers.

This rubric was calibrated after the REA teardown of **OpusClip, Klap, and Vizard**. OpusClip's
shipped scoring config exposes four axes — `hookScore`, `coherenceScore` (flow), `connectionScore`
(value), and `trendScore` — each with a written comment. We kept those four and added context,
clarity, and loop. See `docs/COMPETITIVE_TEARDOWN.md`. The pipeline stores the seven sub-scores, a
`curation_prompt` (where to start/end), and a layout recommendation.

The 12 hook archetypes we test live in `config/hooks.yaml`. The rule is simple: the hook must be
true to the clip. A lie gets the swipe and the report.

**Length:** 20-45 seconds is the default. Under 15s rarely pays enough per view; over 60s hurts
completion. The renderer enforces 12-60s.

**What actually travels**

- A reaction that is readable without knowing the show.
- A line that is quotable on its own.
- A reversal: setup -> expectation -> twist.
- A "wait, what?" moment with a clean payoff.
- Satisfying skill or process, done cleanly.

**What does not**

- Context-dependent inside jokes.
- Slow burns with no early signal.
- Montages with no spoken hook.
- Clips that need the previous episode.

---

## 5. Packaging playbook

### Titles

Specific detail, not a summary. No lying. No ALL CAPS.

- "He spent $200 to save $40"
- "The cashier knew exactly what was happening"
- "She found twelve bags in the trunk"
- "This is why he never returns anything"

Avoid: "You won't believe what happened", "Wait for it...", "Gone wrong".

### On-screen hook

- <= 45 characters, 3-5 words per line, max 3 lines.
- One idea. No emoji. No hashtags.
- It must be true to the clip. A mismatched hook gets a swipe, not a view.

Formulas that work when they are honest:

- "He had one job."
- "It gets worse."
- "The reaction says everything."
- "Nobody warned him."
- "This aged badly."
- "Wait for the last line."
- "She said it with a straight face."

### Description

Structure: one sentence of real context -> `#ad` -> 4-6 hashtags. No "link in bio", no "follow for
more", no income claims. The validator appends `#ad` if the LLM forgets it. It is a hard requirement,
not a suggestion.

### Thumbnail / cover

- Face + 3-5 words + high contrast.
- The pipeline produces 3 candidates; pick the one with the clearest face and least clutter.
- For Shorts the cover matters less, but it matters in the channel grid and for reels.

### Captions

- 2-3 words per line, word-level highlight, large bold font, black outline.
- Keep them above the platform UI. The default bottom margin is 340 px on a 1080x1920 canvas.
- Fix names and jargon; Whisper will miss them.

---

## 6. Posting and distribution

- **2-3 posts per day per channel**, at least 4 hours apart. More than that looks like spam and
  splits your own reach.
- **7 days a week** for the first 30 days. Consistency is the variable you control.
- **Test windows** (IST): 7-9am, 12-2pm, 7-11pm. After 2 weeks, keep the two windows with the best
  median views.
- **First hour:** reply to 3-5 genuine comments, pin one context comment. Do not edit the video in
  the first hour unless it is broken.
- **Never delete and repost** the same clip, and never post the same edit twice on the same account.
  Both are explicit Vyro violations.
- **One niche per channel.** If you run a gaming channel, campaign clips should be gaming-adjacent
  or framed for that audience.

### Platform notes

| Platform | First-2s metric | Sweet spot | Notes |
|---|---|---|---|
| YouTube Shorts | viewed vs swiped away | 20-45s | Titles/descriptions help search; API upload is the easiest |
| Instagram Reels | 3s hold, sends per reach | 20-40s | Cover matters; Graph API needs a Business/Creator account |
| TikTok | 1s hold, completion | 15-34s | Content Posting API audit required; manual until then |

---

## 7. Comment engagement

Comments are a retention signal and a trust signal. They are also a ban risk if you automate them
badly.

- Reply to **3-5 genuine comments** in the first hour.
- Use `clipforge replies <post_id>` for drafts. Approve each one. Hard cap: 8/day.
- Reply only to questions and good-faith jokes. Skip spam, scams, hate, and rage bait.
- Never promise payouts, never claim to be the brand/studio, never argue.
- Do not mass-comment on other people's videos. That is comment spam and is banned.

---

## 8. Analytics and experiments

Track these per post:

1. **2-second hold / swipe-away** - the hook.
2. **Average view duration %** - the middle.
3. **Rewatch rate** - the loop.
4. **Shares per 1k views** - the strongest distribution signal.
5. **Comments per 1k views** - the conversation.
6. **Follows per post** - whether the channel compounds.

The implementation is in `docs/VIRALITY_LAB.md`. The data loop is:

```bash
clipforge features --all   # pre-publish features
clipforge track            # views, retention, shares, follows
clipforge lab              # feature -> outcome medians
clipforge coach            # agent diagnosis + next experiment
```

Treat the recommender as a black box: one variable per experiment, 10 posts per variant, 72 hours
before judging, medians not averages. Do not fit a model on 15 posts.

### Weekly loop (30 minutes)

1. `clipforge track` to refresh views and estimated earnings.
2. List your top 3 and bottom 3 posts by **median-normalised** performance, not raw views.
3. Write one sentence for each: why did it work or fail?
4. Change **one variable** next week: hook style, length, caption style, cover, or posting window.
5. Run at least 10 posts before judging a variable. Medians, not outliers.
6. Kill a format after 3 clear losses. Double a format after 2 clear wins.

### Campaign scorecard

| Campaign | CPM | Budget left | Posts | Views | Est. $ | Rejections | Decision |
|---|---|---|---|---|---|---|---|

Review weekly. If a campaign is over 70% spent, stop producing for it and move to the next one.

---

## 9. The 60-second quality gate

Before you press Approve:

- [ ] Would I stop scrolling in the first second?
- [ ] Does the on-screen hook match what actually happens?
- [ ] Does it start on a complete thought and end on the payoff?
- [ ] Any dead air, cut-off word, or caption typo?
- [ ] Is `#ad` in the description?
- [ ] Is this a duplicate of something already posted?
- [ ] Does the title make a claim the clip supports?
- [ ] Is the framing okay (face not cut off, captions not under the UI)?

If any answer is no, fix it or reject it. One bad post costs more than one missed post.

---

## 10. Unit economics

The arithmetic, not a forecast:

| Views on a campaign post | At $2 CPM |
|---|---|
| 10,000 | $20 |
| 50,000 | $100 |
| 100,000 | $200 |
| 500,000 | $1,000 |
| 1,000,000 | $2,000 |

Costs: ~$0.01-0.04 per source in LLM calls; Whisper is local; API uploads are free. Time is the real
cost: ~3-5 minutes of human review per clip, plus sourcing.

A realistic first 30 days for a new channel: 30-60 posts, most under 5k views, a few in the 10-50k
range, occasional outlier. That is normal. The goal in month one is **signal**, not income.

---

## 11. Account safety: the ban list

These are explicit in Vyro's Creator Terms / Content Requirements. Do not do them, even "just once":

- multiple Vyro accounts or identities
- bots, view farms, click generators, purchased followers/views/engagement
- scraping, data mining, or automation against the platform
- comment spam, mass messaging, automated posting for promotion
- posting another clipper's edit
- posting the same clip twice on the same account
- missing `#ad`
- paid promotion of campaign content without written permission
- ignoring a takedown request (24-hour deadline)
- fake earnings/income claims

Consequences include rejection, withheld or clawed-back payouts, strikes, and permanent ban.

---

## 12. 30 / 60 / 90

**Days 0-2 (setup)**

- Finish credentials. Join the open campaign(s). Copy the brief.
- Produce and bank 6 clips. Post 2/day.
- Set the channel identity: name, avatar, banner, one-sentence bio.

**Days 3-14 (signal)**

- 2 posts/day, 7 days. Review every clip through the 60-second gate.
- Track daily. At day 10, pick the best hook style and length.
- Add a second campaign only if the first is under 50% spent.

**Days 15-30 (first payout)**

- 3 posts/day if quality holds. Add Instagram if the API is approved, otherwise manual.
- Target: 100k-300k total campaign views -> $200-600 at $2 CPM.
- Kill two weak formats. Keep two strong ones.

**Month 2 (repeatability)**

- 2 campaigns/week, 3 posts/day, 5 days of production + 2 days of review/banking.
- Build a clip bank so you never post something you don't believe in.
- Target: $500-1,500.

**Month 3 (leverage)**

- Systemise the review step. Add a second platform properly.
- Consider a human reviewer for 30 minutes/day before you consider more accounts.
- Target: $1,000-3,000. Treat anything above as an outlier, not a plan.

---

## 13. What to ignore

- "Algorithm hacks" and secret reverse-engineering of recommenders. There is no secret function to
  extract; there is your own analytics and a test loop.
- Buying followers, engagement pods, sub4sub.
- Posting 10x/day.
- AI voiceover over stolen footage.
- Generic motivational clips with no campaign.
- Anyone selling a "Vyro bot" or "auto-submit" tool. That is a ban waiting to happen.

The edge is boring: better source selection, a tighter hook, faster shipping, and a clean account.
