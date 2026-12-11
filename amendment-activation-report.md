# Postfiatd Amendment Activation — Rule Report

Pinned postfiatd commit: `0085a1ff885d6a446369cf73a4430f75af22be55`
Method: every file:line below was read from a local checkout of that commit
and re-verified with `grep -n` before citation. Process mechanics were
cross-checked against the xrpl.org amendments documentation (fetched
2026-12-11); where the documentation and the code disagree, this report says
so and follows the code.

## 1. The rule in one paragraph

An amendment activates when trusted validators hold a majority for it,
uninterrupted, for the configured holding period (default two weeks). The
majority test is computed fresh at every flag ledger (every 256th ledger)
from the currently counted trusted validations, under one of two branches
selected by whether the `fixAmendmentMajorityCalc` amendment is itself
enabled. The pre-fix branch requires `votes >= floor(N * 204/256)`; the
post-fix branch requires `votes > floor(N * 67/100)`, except that a single
trusted validator still passes with `>=`. Neither branch requires 80% as a
universal rule: pre-fix the requirement is 100% at N = 1 and 50.0–79.4% for
N = 2..35; post-fix it is 100% at N = 1, 2, 3, exactly 80.0% at N = 5,
83.3% at N = 6, and 67.6–77.8% for 7 <= N <= 35. "80%" is exact at exactly one
population in the N = 1..35 range (N = 5, post-fix) and wrong everywhere
else. The 67.6–77.8% range is a property of the N = 7..35 table, not a
general rule: outside the table it does not hold (N = 40 requires 27
votes, 67.5%).

## 2. Threshold formulas

| Item | Location | Text |
|---|---|---|
| Pre-fix threshold constant | `include/xrpl/protocol/SystemParameters.h:83` | `constexpr std::ratio<204, 256> preFixAmendmentMajorityCalcThreshold;` |
| Post-fix threshold constant | `include/xrpl/protocol/SystemParameters.h:85` | `constexpr std::ratio<67, 100> postFixAmendmentMajorityCalcThreshold;` |
| Threshold computation | `src/xrpld/app/misc/detail/AmendmentTable.cpp:325-341` | `threshold_ = !rules_.enabled(fixAmendmentMajorityCalc) ? max(1L, (trustedValidations_ * preFix…num) / preFix…den) : max(1L, (trustedValidations_ * postFix…num) / postFix…den)` |
| Majority test | `src/xrpld/app/misc/detail/AmendmentTable.cpp:372-376` | `if (!rules_.enabled(fixAmendmentMajorityCalc) \|\| trustedValidations_ == 1) return it->second >= threshold_; return it->second > threshold_;` |

Arithmetic, restated exactly:

- Pre-fix: `threshold = max(1, floor(N * 204 / 256))`, passes iff `votes >= threshold`.
  `204/256 = 79.6875%`, and the floor makes the effective requirement lower
  still at small N.
- Post-fix: `threshold = max(1, floor(N * 67 / 100))`, passes iff
  `votes > threshold` — i.e. the required vote count is `threshold + 1`.
- The `max(1, …)` floor means the threshold is never zero, even at N = 0.

Full computed table for N = 0..35 (both branches, required votes, effective
fractions): `scripts/outputs/threshold_table.txt`. Headline numbers:

- Pre-fix required fraction: **100% at N = 1**; for N = 2..35, **50.0%
  (N = 2) to 79.4% (N = 34)**. It never reaches 80% for any N in 2..35.
- Post-fix required fraction: **100% at N = 1, 2, 3**; exactly **80.0% at
  N = 5**; 83.3% at N = 6; **67.6% (N = 34) to 77.8% (N = 9)** for
  7 <= N <= 35. Outside the table the range does not hold: N = 40
  requires 27 votes (67.5%).
- The branches demand different vote counts at **26 of 35** values of N
  (N = 2, 3, 5, 6, 13, 14, 16–35). They agree only at
  N = 1, 4, 7, 8, 9, 10, 11, 12, 15. See
  `scripts/outputs/disagreement.txt`.

## 3. Comparison operators and the one-validator exception

`AmendmentTable.cpp:372-376` selects the operator by branch and by N:

- Legacy branch (`fixAmendmentMajorityCalc` not enabled): `>=`.
- Fixed branch: `>`, **except** `trustedValidations_ == 1`, where the
  comparison falls back to `>=`.
- Consequence at N = 1: both branches require 1 of 1 (100%). A lone
  trusted validator can pass any amendment it votes for, under either
  branch, after the holding period.

The `>=` in the legacy branch is exactly what the stale comment at
`AmendmentTable.cpp:367-371` describes (see §6).

## 4. Holding period

| Item | Location | Text |
|---|---|---|
| Default hold | `include/xrpl/protocol/SystemParameters.h:88` | `constexpr std::chrono::seconds const defaultAmendmentMajorityTime = std::chrono::weeks{2};` |
| Config default | `src/xrpld/core/Config.h:248` | `std::chrono::seconds AMENDMENT_MAJORITY_TIME = defaultAmendmentMajorityTime;` |
| Config override | `src/xrpld/core/detail/Config.cpp:872-897` | `[amendment_majority_time]` accepts `<n> minutes\|hours\|days\|weeks`; values below 15 minutes are rejected |
| Wired into the table | `src/xrpld/app/main/Application.cpp:1286-1292` | `make_AmendmentTable(*this, config().AMENDMENT_MAJORITY_TIME, …)` |
| Stored per node | `src/xrpld/app/misc/detail/AmendmentTable.cpp:422-423,542` | `std::chrono::seconds const majorityTime_;` / `majorityTime_(majorityTime)` |
| Hold test | `src/xrpld/app/misc/detail/AmendmentTable.cpp:918` | `((*majorityTime + majorityTime_) <= closeTime)` |

The hold is **node-local configuration**, not a network-wide constant: the
default is two weeks, the floor is 15 minutes, and any operator may set a
different value. The timeline model in `timeline-model.md` uses the two-week
default and states the assumption.

## 5. How votes are collected, tallied, and recorded

| Step | Location | Mechanism |
|---|---|---|
| Vote collection | `AmendmentTable.cpp:813-838` (`doValidation`) | Each node lists the amendments it supports, votes up, and has not vetoed and that are not already enabled. |
| Vote recording | `AmendmentTable.cpp:153-260` (`TrustedVotes`) | Each trusted validator's **latest** vote is recorded by `recordVotes`, which runs inside `doVoting` (`:861`) at flag ledgers. A validator unheard from for 24h has its record's timeout reset and its up-votes cleared (`expiresAfter = 24h`, `:172`; removal, `:240-246`) — evaluated on a subsequent eligible `recordVotes` call with strict `closeTime > timeout`. The record then leaves **both** the vote count and N: `getVotes` counts a validator in `available`/N only if its record has a timeout (`:266-284`). Cached silence before expiry has no effect on the tally. A validator removed from the trusted set loses its record immediately (`trustChanged`, `:120-145`). |
| Tally | `AmendmentTable.cpp:343-357` (`AmendmentSet` ctor) | `trustedValidations_` and per-amendment vote counts are taken from the current records; `computeThreshold` runs fresh from the current N **at every vote**. The threshold therefore tracks the live validator count, not the count at majority start. The sampled votes are the validations for the voting ledger F-1 (the ledger before the flag ledger), negative-UNL-filtered (`RCLConsensus.cpp:364-375`). Note the two different counts: the quorum gate uses the **current** filtered validation-set size, while the threshold uses N = cached records with a live timeout. |
| Voting cadence | `src/xrpld/app/consensus/RCLConsensus.cpp:364-375` | Amendment pseudo-transactions are added only when the previous ledger was a flag ledger **and** trusted validations `>= quorum` (`:371`). Votes are attached to validations at voting ledgers (`:898-915`: `isVotingLedger()`, i.e. `(seq + 1) % FLAG_LEDGER_INTERVAL == 0`, `Ledger.cpp:977` — ledger F-1 before flag ledger F). Amendment votes are therefore recorded only at flag-ledger tallies: `recordVotes` runs inside `doVoting` (`AmendmentTable.cpp:861`), sampling the F-1 validations; the threshold is evaluated only when `doVoting` runs at a flag ledger. |
| Flag ledgers | `src/xrpld/app/ledger/Ledger.h:426`; `src/xrpld/app/ledger/Ledger.cpp:970-973` | `FLAG_LEDGER_INTERVAL = 256`; a ledger is a flag ledger iff `seq % 256 == 0`. |
| Majority start | `AmendmentTable.cpp:905-910` (`doVoting`) | Validators hold a majority, ledger does not, local vote is up → action `tfGotMajority`. |
| Majority lost | `AmendmentTable.cpp:911-915` | Ledger holds a majority, validators do not → action `tfLostMajority`. |
| Majority held | `AmendmentTable.cpp:916-924` | Ledger holds a majority and `(majorityTime + majorityTime_) <= closeTime` and local vote is up → action `0` (enable). |
| On-ledger record | `src/xrpld/app/tx/detail/Change.cpp:300-304, 308-360, 374-379` (`Change::applyAmendment`) | `tfGotMajority` appends a majority entry stamped with `sfCloseTime = parentCloseTime` — that stamp is the majority-clock start. `tfLostMajority` removes the entry. No flags → the amendment is added to the enabled set. Both flags → `temINVALID_FLAG`. |
| Unsupported warning | `AmendmentTable.cpp:958-989` (`doValidatedLedger`); `src/xrpld/app/ledger/detail/LedgerMaster.cpp:315-340` | `firstUnsupportedExpected_ = earliest unsupported majority time + majorityTime_`; the node logs "Upgrade before \<date\> to prevent your server from becoming amendment blocked". |

The majority clock is therefore **ledger state**, not a local timer: it
starts at close(F), the close time of the flag ledger F whose parent's
validations carried the majority (the executing ledger F+1's
`parentCloseTime` — `Change.cpp:347`), it is checked only at flag ledgers
(against the parent close time of the deciding flag ledger,
`AmendmentTable.h:154-170`), and it is removed when a `tfLostMajority`
pseudo-transaction proposed by a failing flag-ledger tally is applied in a
closed ledger.

## 6. The outdated "80%" comment

`AmendmentTable.cpp:367-371`:

```
// Before this fix, it was possible for an amendment to activate with a
// percentage slightly less than 80% because we compared for "greater
// than or equal to" instead of strictly "greater than".
// One validator is an exception, otherwise it is not possible
// to gain majority.
```

Two things about this comment are wrong or misleading as documentation of
the current code:

1. **"Slightly less than 80%" understates the effect.** The comment frames
   the deviation as a rounding edge. The computed table shows the pre-fix
   requirement is 79.4% at best (N = 34) and falls to 50% at N = 2, 60% at
   N = 5, 66.7% at N = 3 and N = 6 — and is 100% at N = 1, the one
   population where the legacy branch is stricter than 80%. At small
   validator counts the legacy branch is not "slightly" below 80% — it is
   far below it (except at N = 1, where it is above it).
2. **The comment is attached to the fixed branch's test, but the "80%"
   framing lives on in the official documentation.** xrpl.org (fetched
   2026-12-11; passages re-verified 2026-12-12) states an amendment needs
   "more than 80% support for two weeks" and describes `tfGotMajority` as
   "more than 80% support" and `tfLostMajority` as "support … decreased
   to 80% or less". That wording matches neither branch: the pre-fix branch
   requires `>= floor(N * 204/256)` (100% at N = 1, at most 79.4% for
   N = 2..35, less at small N), and the post-fix branch requires
   `> floor(N * 67/100)` (67.6–77.8% for 7 <= N <= 35, 100% at N = 1, 2, 3,
   exactly 80.0% at N = 5, 83.3% at N = 6).

## 7. Findings

- **F-1 [High] — The "80%" rule is not a universal rule under either
  branch.** Pre-fix: 100% at N = 1, 50.0–79.4% for N = 2..35. Post-fix:
  100% at N = 1, 2, 3, exactly 80.0% at N = 5, 83.3% at N = 6, 67.6–77.8%
  for 7 <= N <= 35. Any schedule, checklist, or runbook that waits for "80%
  support" is measuring the wrong threshold on either branch except at the
  single population N = 5 post-fix. Evidence: `threshold_table.txt`.
- **F-2 [High] — The branches disagree at 26 of 35 validator counts.**
  For N = 2, 3, 5, 6 the post-fix branch is stricter (unanimity at N = 2,
  3); for every disagreeing N >= 13 the pre-fix branch is stricter (gap
  up to 4 votes at N = 34: 27 vs 23). A `fixAmendmentMajorityCalc`
  transition mid-vote can therefore gain or lose a majority with no
  validator changing its vote. Evidence: `disagreement.txt`,
  `midvote_sensitivity.txt`.
- **F-3 [Medium] — Pre-fix small-network weakness.** At N = 2, one
  validator (50%) passes an amendment; at N = 5, three of five (60%).
  Small test networks on the legacy branch have a much lower bar than
  their operators may assume from the "80%" framing. Evidence:
  `threshold_table.txt` rows N = 2, 5.
- **F-4 [Medium] — Post-fix small-network strictness.** At N = 2 and N = 3
  the fixed branch demands unanimity (100%). A two- or three-validator
  network that enables the fix can stall an amendment on a single
  dissenting validator — a validator flipping its recorded vote to "no"
  (fixed-N dissent). Silence is not dissent *in the tally arithmetic*:
  a silent validator's last recorded vote still counts until its 24h
  timeout is passed at an eligible tally, and when it does expire, N
  shrinks with the vote count — post-fix N = 2 (2 of 2 → 1 of 1) and
  N = 3 (3 of 3 → 2 of 2) still pass after one supporter expires (Part C
  break set excludes N = 2, 3 post-fix). So in a tally that runs, at
  post-fix N = 2, 3 only a recorded "no" stalls the amendment. That is a
  statement about the tally only: silence CAN stall the network another
  way, because the quorum gate is separate from the cached tally —
  `doVoting` does not run at all in a round where the current filtered
  validations fall below quorum (`RCLConsensus.cpp:371`), and expiry
  itself cannot be processed without an eligible call. Under the default
  calculated branch a two-validator UNL has quorum 2
  (`max(ceil(2 * 0.67), ceil(2 * 0.6))`), so one validator going silent
  can stop the gate while its cached vote still supports the amendment.
  Evidence: `threshold_table.txt` rows N = 2, 3;
  `midvote_sensitivity.txt` Part C; `ValidatorList.cpp:1930-1934`.
- **F-5 [Medium] — The quorum gate's default calculated branch in this
  fork is max(67% of the effective UNL, 60% of the original UNL), not 80%.** `calculateQuorum` (`ValidatorList.cpp:1845-1935`)
  returns, in order: an explicitly configured minimum quorum if one was
  given (`--quorum` command-line option, `Main.cpp:373-375`; `:1851-1856`);
  `size_t::max()` (quorum disabled) if too many configured publisher lists
  are unavailable (`:1859-1895`); otherwise the default calculated branch
  `max(ceil(effectiveUnlSize * 0.67), ceil(unlSize * 0.6))` (`:1930-1934`),
  with a comment (`:1898-1900`) that the original XRPL uses 80% but "this
  fork uses 67% for devnet/testnet" and that mainnet "should be reverted
  to 80%". The 67%/60% figures are the default calculated branch only, not
  an unconditional quorum rule; the live-network quorum value is not
  determined here. Amendment voting does not run at all in a round where
  trusted validations fall below quorum (`RCLConsensus.cpp:371`), so a
  network can fail to record a majority even while the counted votes would
  pass the threshold. Evidence: `edge_cases.txt` (E-3).
- **F-6 [Low] — The hold is node-local configuration.** Default two
  weeks, floor 15 minutes (`Config.cpp:872-897`). Nodes on the same
  network may enforce different holds; the two-week figure is a default,
  not a consensus rule. Evidence: §4.
- **F-7 [Low] — Votes expire after 24 hours of silence, leaving both the
  vote count and N.** `TrustedVotes::recordVotes` resets an expired
  record's timeout and clears its up-votes (`AmendmentTable.cpp:172,
  240-246`), and `getVotes` counts a validator in N only while its record
  has a timeout (`:266-284`). Expiry is therefore strictly less harmful
  than a fixed-N dissent at the same vote loss: at the minimal passing
  count, one supporter flipping to "no" (N unchanged) breaks the majority
  in both branches at every N, while one supporter expiring breaks it only
  at some N (pre-fix: N = 1, 2, 5, 10, 15, 20, 25, 30, 35; post-fix:
  N = 1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34 — e.g. post-fix N = 5
  survives, 3 of 4 still passing). A non-supporter expiring never breaks
  it. The slack at full support is `N - required` for fixed-N dissents
  (see `midvote_sensitivity.txt` Parts B and C).

## 8. What the rule does NOT say

- **Which branch is live on any network.** The branch is selected by
  whether `fixAmendmentMajorityCalc` is enabled in that network's rules.
  This pack does not assert an answer for any network; the procedure to
  determine it is in `timeline-model.md`.
- **The live-network quorum value.** The quorum formula is verified
  (`ValidatorList.cpp:1845-1935`), but its value depends on the UNL
  composition and configuration of the network in question.
- **Ledger-close cadence.** The pack makes no measured claim about
  per-ledger close time; flag-ledger spacing is taken from the xrpl.org
  statement that flag ledgers are "typically about 15 minutes apart"
  and is labelled an approximation wherever it is used.
- **Whether a given amendment will activate.** Activation also depends on
  operators' votes, validator liveness, and the quorum gate — none of
  which this pack can determine from code alone.

## 9. Primary sources

- postfiatd, pinned commit `0085a1ff885d6a446369cf73a4430f75af22be55`
  (local checkout; every line cited above verified with `grep -n`).
- xrpl.org, "Amendments" concept page, fetched 2026-12-11
  (`https://xrpl.org/docs/concepts/networks-and-servers/amendments`):
  "more than 80% support for two weeks"; flag ledgers "typically about
  15 minutes apart"; Flag Ledger −1 / 0 / +1 / +2 process steps.
- `scripts/outputs/threshold_table.txt`
  (sha256 `e42d8345616822b804d920d6af02b071d2ab73bc41de08db99e26e8fd1b9d068`),
  `disagreement.txt`
  (sha256 `2d3e72257418cb83bf4aefb0bded812a840c76d291286a3a3ec46c211bc75eaa`),
  `midvote_sensitivity.txt`
  (sha256 `b05f547c946d0f7f05c54bd989752d92b4f80a3a570da8821abbd02e083964e5`),
  `timeline_scenarios.txt`
  (sha256 `e036c705d3534a7fb0646d2f677e59d0823d98e77fcc5df34b59e1bf4ff4d1e3`),
  `edge_cases.txt`
  (sha256 `714702e5b53bf052955e8b2bcf1242cecb39d826acea34d3eab62dc26d16ec29`).
  Manifest: `scripts/outputs/SHA256SUMS`.
