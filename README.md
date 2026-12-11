# Postfiatd Amendment Activation Timeline Audit Pack

A pre-publication audit pack explaining and modelling postfiatd
amendment activation from proposal to enabled, under both
majority-calculation branches (pre/post `fixAmendmentMajorityCalc`).
The publication repository URL and immutable pack commit are not yet
assigned; they are filled in `PERMALINKS.md` on publication.

Pinned postfiatd commit: `0085a1ff885d6a446369cf73a4430f75af22be55`
(postfiatd repository: `https://github.com/postfiatorg/postfiatd`).

## Headline findings

- **The "80%" rule is not a universal rule under either branch.** Pre-fix,
  the required fraction is 100% at N = 1 and 50.0–79.4% for N = 2..35 — it
  never reaches 80% for any N in 2..35. Post-fix it is 100% at N = 1, 2, 3,
  exactly 80.0% at N = 5, 83.3% at N = 6, and 67.6–77.8% for 7 <= N <= 35
  (outside the table the range does not hold: N = 40 needs 27 of 40,
  67.5%). Any schedule waiting for "80% support" is measuring the wrong
  threshold on either branch except at N = 5 post-fix.
- **The branches disagree at 26 of 35 validator counts.** For N = 2, 3, 5,
  6 the post-fix branch is stricter (unanimity at N = 2, 3); for every
  disagreeing N >= 13 the pre-fix branch is stricter (gap 1–4 votes, up to
  4 votes at N = 34: 27 vs 23). A `fixAmendmentMajorityCalc` transition mid-vote
  can gain or lose a majority with no validator changing its vote.
- **Earliest activation from the recorded majority timestamp T0 is 14 days
  + 0..~15 min + 2 ledger closes** under continuous support at the default
  two-week hold — the same shape at N = 5, 20, and 35; from support onset
  it is 14 days + 0..~30 min + 3 ledger closes (F, G, G+1 — the third close
  is F itself: T0 = close(F) is one ledger close after the F-1 sample).
  The envelope holds only if the support is sampled and tallied in the
  first eligible round, the resulting `tfGotMajority` is included in the
  agreed set and applied in F+1, no intervening `tfLostMajority` is
  applied, and the quorum gate is met at the deciding flag-ledger round
  with the enable pseudo-transaction included in the agreed set and
  applied in G+1 (full conditions: `timeline-model.md` §2a; the
  ledger-indexed derivation is in `timeline-model.md` §2a and
  `scripts/outputs/timeline_scenarios.txt`). The branch, not the calendar,
  is what a scheduler must get right.
- **At the minimal passing vote count, one supporter flipping to "no"
  breaks the majority in both branches.** A validator unheard from for
  24h has its recorded votes cleared at the next eligible flag-ledger
  tally (timeout = close(F-1) + 24h: the closeTime supplied to
  `recordVotes` is the parent close time of the tallying flag ledger F,
  i.e. close of the voting ledger F-1 — plus 24h; strict
  `closeTime > timeout`) — but expiry removes the validator from both
  the vote count and N, so one supporter expiring breaks a minimal
  majority only at some N (e.g. post-fix N = 5 survives, 3 of 4 still
  passing).
- **The quorum gate's default calculated branch in this fork is
  max(67% of the effective UNL, 60% of the original UNL)** — the 67% term
  is subject to a 60%-of-original-UNL floor — not 80% (original XRPL:
  80%). A `--quorum` command-line override or a publisher-availability
  failure can replace or disable it. Amendment voting does not run at all
  in a round where trusted validations fall below quorum.

## Documents

| Document | Contents |
|---|---|
| `amendment-activation-report.md` | Rule report: threshold formulas, operators, one-validator exception, holding period, vote machinery, the outdated "80%" comment, findings F-1..F-7 — every claim traced to exact file:line at the pinned commit |
| `timeline-model.md` | Activation sequence, holding-period countdown, vote-collection windows, worked scenarios N = 5 / 20 / 35, minimum-hold variant, branch-determination procedure |
| `failure-modes.md` | Stalled validations, validator-set shrinkage, mid-vote fix transition, quorum failure, enablement-boundary loss, unsupported-amendment warning |
| `claim-evidence-index.md` | One row per claim: claim, evidence, permalink template; findings and explicit unknowns |
| `PERMALINKS.md` | Pack-file and postfiatd-source permalink templates (repo URL + commit marked as publication prerequisites) |
| `fresh-clone-repro.md` | Clone, check out the cited commit, re-run the simulator, verify digests |
| `index.html` | Landing page |

## Simulator

`scripts/threshold_sim.py` (Python 3 standard library only, deterministic)
mirrors `computeThreshold` and `passes()` from the pinned source exactly
and produces the five outputs in `scripts/outputs/`:

| Output | SHA-256 |
|---|---|
| `threshold_table.txt` | `e42d8345616822b804d920d6af02b071d2ab73bc41de08db99e26e8fd1b9d068` |
| `disagreement.txt` | `2d3e72257418cb83bf4aefb0bded812a840c76d291286a3a3ec46c211bc75eaa` |
| `midvote_sensitivity.txt` | `b05f547c946d0f7f05c54bd989752d92b4f80a3a570da8821abbd02e083964e5` |
| `timeline_scenarios.txt` | `e036c705d3534a7fb0646d2f677e59d0823d98e77fcc5df34b59e1bf4ff4d1e3` |
| `edge_cases.txt` | `714702e5b53bf052955e8b2bcf1242cecb39d826acea34d3eab62dc26d16ec29` |

Run and verify:

```
sh scripts/run_all.sh --verify-digests
```

Expected: exit 0, `run_all: ALL CHECKS PASSED`. The script first verifies
the committed output bytes against the committed
`scripts/outputs/SHA256SUMS` manifest (before any regeneration), then
regenerates the outputs into a temporary directory and verifies those
fresh bytes against the same manifest, and runs a negative tamper test
(a one-byte-changed output must fail verification). Two neutral-path
reference runs are committed as `run_all_run1.log` and `run_all_run2.log`
(see `two-run-comparison.txt`); both exit 0 with identical output digests.

## What this pack does NOT claim

- Which majority branch is live on any network (procedure to determine it:
  `timeline-model.md` §6).
- The live-network quorum value (formula verified; value depends on the
  network's UNL and configuration).
- Ledger-close cadence (not measured; only the xrpl.org flag-ledger
  spacing approximation of ~15 minutes is used, and it is labelled as
  such wherever it appears).
- Whether a specific amendment will activate (depends on operators'
  votes, validator liveness, and the quorum gate).

## Sources

- postfiatd, pinned commit `0085a1ff885d6a446369cf73a4430f75af22be55`
  (every cited line verified with `grep -n` on a local checkout; the
  GitHub API blob SHA for `SystemParameters.h` at that commit matches
  the checkout exactly).
- xrpl.org, "Amendments" concept page, fetched 2026-12-11.
