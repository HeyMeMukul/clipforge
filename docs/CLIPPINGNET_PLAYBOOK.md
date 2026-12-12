# Clipping.net playbook

Their rules, decoded, and the exact workflow so a bounty actually pays.

## The rules that decide whether you get paid

1. **Every clip needs >1,000 views before any of its views count.** A 900-view clip is zero.
2. **The bounty has a total minimum.** Your counted views across that bounty must reach it before it
   pays. This is the biggest trap: three clips at 2,000 views = 6,000 counted views. If the bounty
   minimum is 50,000, you get **zero** even though the clips performed.
3. **Per-view or Pool.**
   - Per-view: your qualifying views × the rate. Predictable.
   - Pool: a fixed pot split by share of views. Only worth it if you can post early and take a
     disproportionate share.
4. **Views count from the moment you submit**, not from when you posted. Post → submit immediately.
5. **Only views on a linked and verified account count.** The account must be the one in the
   submission.
6. **YouTube counts engaged views — watch time, not impressions.** A hook with 10k impressions and
   1.2s average watch time loses to 4k impressions and 18s watch time.
7. **The post must stay public until the run closes.** Private, deleted, or edited-away clips can
   lose the payout.
8. **The campaign pays one method: PayPal or a crypto token/chain.** Add it in Payments before the
   run closes. Payments sent to the details on file cannot be resent — verify the PayPal email.
9. **Everything is reviewed after the run closes.** Quality and campaign rules can still reject it.
10. **Speed matters.** A bounty takes clips until the budget is claimed. Early clips get the budget.

## Bounty selection scorecard

Score each live bounty 1–5. Only join if the total is **20+**.

| Factor | What to look for |
|---|---|
| Platform | YouTube accepted |
| Payout | PayPal (you have it); avoid crypto-only |
| Budget | Funded and not nearly claimed |
| Minimum total | Reachable by you; 10k–100k is sane, 1M is not |
| Rate | At least ~$1 per 1K, or clearly worth the effort |
| Window | At least 3 days left |
| Category | Matches your account's category |
| Source | Full VOD/episode you can actually download |
| Rules | No weird restrictions that kill your edit style |

**Do the math before editing.** If the bounty minimum is 50,000 counted views and you expect 2,000
views per clip, you need 25 qualifying clips. That is usually a bad bounty. Pick one where 5–10 good
clips can clear the minimum.

## The 10-step workflow

1. **Add PayPal in Payments.** Confirm the email. Do this before you post anything.
2. **Pick one bounty** using the scorecard.
3. **Download the source** from the bounty's asset link.
4. **Configure the campaign** in `config/campaigns.yaml` (template below).
5. **Produce:** `clipforge run ./asset.mp4 --campaign <key> --top 3`
6. **Review:** `clipforge review` — hook match, payoff, captions, `#ad`.
7. **Export:** `clipforge export <clip_id>`
8. **Upload to YouTube** (manual until the API audit clears).
9. **Submit on Clipping.net immediately** after the upload. Copy the video URL into the bounty.
10. **Attach + track:** `clipforge attach <clip_id> <url>` then `clipforge track`.

Then leave the post alone. Do not edit, delete, repost, or change visibility until the run closes.

## Campaign config template

```yaml
campaigns:
  clippingnet-<slug>:
    name: "<bounty name>"
    platform_campaign: "<creator/brand>"
    program: clippingnet
    submission_url: "https://clipping.net/..."
    payout_per_million: 400          # $40 per 100K = $400 per 1M
    payout_method: paypal
    bounty_type: per_view            # or pool
    min_views_per_clip: 1000
    min_views_bounty: 50000          # copy the bounty's actual minimum
    post_window: "2026-11-18 to 2026-11-25"
    platforms: [youtube]
    min_views: 1000
    reframe: face                    # streamer/podcast; use blur for gameplay/film
    disclosure: "#ad"
    must_do:
      - "Use only the bounty's provided footage"
      - "Keep the clip public until the run closes"
    must_not:
      - "No reposts of another clipper's edit"
      - "No bot or purchased views"
```

`payout_per_million` is what the tool uses for the earnings estimate. Convert carefully:
- $40 per 100K views = $400 per 1M.
- $300 per 100K = $3,000 per 1M.

## What kills a payout

- A clip under 1,000 views (its views are not counted at all).
- Bounty total below the minimum (all clips on it can pay zero).
- Submitting late or outside the post window.
- Post private/deleted before the run closes.
- Account not linked/verified, or a different account than the one submitted.
- Category mismatch on a restricted bounty.
- Payment method missing or wrong at close.
- Reused/reposted content, low-quality edit, or rule violation in review.
- Bot views or engagement pods.

## YouTube specifically

Clipping.net counts **engaged views**. That means:

- Hook in the first 1.5 seconds.
- Cut dead air.
- Captions word-level, high contrast.
- 20–45 seconds unless the payoff needs longer.
- End on the payoff; loop back if possible.

Our `clipforge lab` tracks average view %, shares, and follows. Use it: after 10 posts, `clipforge lab`
tells you which hook type and length your audience actually watches. That is the same metric
Clipping.net is paying on.

## Daily loop

```bash
clipforge run ./asset.mp4 --campaign <bounty-key> --top 3
clipforge review
clipforge export <clip_id>
# upload in YouTube Studio
clipforge attach <clip_id> <youtube-url>
# submit the YouTube URL on Clipping.net immediately
clipforge track
```

## What to send me

1. The bounty URL or the full brief.
2. The source asset link or file.
3. The bounty's rate, type (per-view/pool), minimum per clip, minimum total, and end date.
4. Confirmation that PayPal is set in Payments.

I'll fill the campaign config, run the first asset, and hand you the export pack. You upload, submit,
and we track it.
