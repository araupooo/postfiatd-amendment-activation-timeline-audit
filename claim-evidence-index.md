# Claim–Evidence Index

Pinned postfiatd commit: `0085a1ff885d6a446369cf73a4430f75af22be55`

Every claim in this pack, the evidence that supports it, and the permalink
template for resolving it without cloning. Permalink templates use
`<REPO>` for the publication repository URL and `<COMMIT>` for the
immutable pack commit; both are filled in `PERMALINKS.md` when the
repository exists. Postfiatd source permalinks point at the pinned
commit. Ten postfiatd blobs were verified to resolve via the GitHub API
on 2026-12-12 (contents endpoint, `?ref=0085a1f`, HTTP 200 for each):
`SystemParameters.h`,
`AmendmentTable.cpp`, `AmendmentTable.h`, `Change.cpp`,
`RCLConsensus.cpp`, `Ledger.h`, `Ledger.cpp`, `ValidatorList.cpp`,
`Main.cpp`, `Config.cpp` — every returned blob SHA matches
`git hash-object` on the local checkout at the pinned commit (blob SHAs
listed in `PERMALINKS.md`). The full JSON responses are retained in the
pack's working research notes, `research/github-api-20261212/`, which is
scratch and not part of the published pack; the JSON responses themselves
are NOT shipped in the pack — the blob SHA table in `PERMALINKS.md` is
the retained snapshot of those responses. Any other source permalink follows the same
pattern and is to be confirmed on publication.

## Rule claims

| # | Claim | Evidence | Permalink template |
|---|---|---|---|
| C-1 | Pre-fix threshold constant is `ratio<204, 256>` (79.6875%) | `SystemParameters.h:83` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/include/xrpl/protocol/SystemParameters.h#L83` |
| C-2 | Post-fix threshold constant is `ratio<67, 100>` (67%) | `SystemParameters.h:85` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/include/xrpl/protocol/SystemParameters.h#L85` |
| C-3 | Default holding period is two weeks | `SystemParameters.h:88` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/include/xrpl/protocol/SystemParameters.h#L88` |
| C-4 | Threshold = `max(1, floor(N * num / den))`, branch-selected | `AmendmentTable.cpp:325-341` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L325-L341` |
| C-5 | Legacy branch passes iff `votes >= threshold`; fixed branch iff `votes > threshold`; N = 1 exception uses `>=` | `AmendmentTable.cpp:372-376` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L372-L376` |
| C-6 | Stale comment: "slightly less than 80%" + "One validator is an exception" | `AmendmentTable.cpp:367-371` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L367-L371` |
| C-7 | Threshold recomputed fresh from current N at every vote | `AmendmentTable.cpp:343-357` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L343-L357` |
| C-8 | Silent validator's votes expire after 24h AND the record leaves N (timeout reset + up-votes cleared; `getVotes` counts available only with a timeout); expiry evaluated on a subsequent eligible `recordVotes` call, strict `closeTime > timeout` | `AmendmentTable.cpp:172` (`expiresAfter = 24h`); `:240-246` (removal); `:266-284` (`getVotes`) | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L172` and `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L240-L284` |
| C-9 | Validators leaving the trusted set lose their recorded votes immediately | `AmendmentTable.cpp:120-145` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L120-L145` |
| C-10 | `doValidation` collects supported, up-voted, non-vetoed, not-yet-enabled amendments | `AmendmentTable.cpp:813-838` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L813-L838` |
| C-11 | `doVoting` emits `tfGotMajority` / `tfLostMajority` / enable (action 0) per the three branches | `AmendmentTable.cpp:905-924` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L905-L924` |
| C-12 | Enable requires `(majorityTime + majorityTime_) <= closeTime` | `AmendmentTable.cpp:918` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L918` |
| C-13 | `tfGotMajority` records majority with `sfCloseTime = parentCloseTime`; no flags enables; both flags rejected | `Change.cpp:300-304` (enabled-set check → `tefALREADY`), `:308-360` (`applyAmendment`), `:374-379` (majority persistence) | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/tx/detail/Change.cpp#L300-L379` |
| C-14 | Amendment voting runs only at flag ledgers and only when validations `>= quorum` | `RCLConsensus.cpp:364-375` (gate `:371`) | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/consensus/RCLConsensus.cpp#L364-L375` |
| C-15 | Flag ledger iff `seq % 256 == 0`; `FLAG_LEDGER_INTERVAL = 256` | `Ledger.cpp:970-973`; `Ledger.h:426` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/ledger/Ledger.cpp#L970-L973` |
| C-16 | Hold is node-local config: default 2 weeks, `[amendment_majority_time]` override, 15-minute floor | `Config.h:248`; `Config.cpp:872-897`; `Application.cpp:1286-1292` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/core/detail/Config.cpp#L872-L897` |
| C-17 | Unsupported-amendment warning: `firstUnsupportedExpected_ = earliest majority time + hold` | `AmendmentTable.cpp:955-989`; `LedgerMaster.cpp:315-340` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/AmendmentTable.cpp#L955-L989` |
| C-18 | Quorum is the default calculated branch `max(ceil(effectiveUnlSize * 0.67), ceil(unlSize * 0.6))` unless overridden or disabled (see C-21); comment says original XRPL uses 80%, this fork 67% for devnet/testnet | `ValidatorList.cpp:1898-1900, 1930-1934` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/ValidatorList.cpp#L1898-L1900` |
| C-19 | xrpl.org states "more than 80% support for two weeks" and flag ledgers "typically about 15 minutes apart"; Flag Ledger −1 / 0 / +1 / +2 steps; "Amendment Blocked Servers" consequences | xrpl.org amendments doc, fetched 2026-12-11, passages re-verified 2026-12-12 | `https://xrpl.org/docs/concepts/networks-and-servers/amendments` |
| C-20 | F-1 sample / F decision / F+1 transaction sequence: votes attached to validations at voting ledger F-1; `doVoting` (building F+1) passed `parentCloseTime` of flag ledger F; majority stamped with parent close time close(F); hold check uses the deciding flag ledger's parent close time | `RCLConsensus.cpp:898-915`; `AmendmentTable.h:154-170`; `Change.cpp:340-347`; `AmendmentTable.cpp:918` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/AmendmentTable.h#L154-L170` |
| C-21 | Quorum override and failure branch: `--quorum` command-line option returns the configured minimum first; too many unavailable publisher lists disable quorum (`size_t::max()`) | `Main.cpp:373-375`; `Config.h:208`; `Application.cpp:432-438`; `ValidatorList.cpp:1851-1856, 1859-1895` | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/misc/detail/ValidatorList.cpp#L1851-L1895` |
| C-22 | Loss-first does not bar a subsequent no-flag enablement; enable-first makes a later loss return `tefALREADY` (conditional on both pseudo-transactions being included in the agreed set and processed/attempted by the ledger) | `Change.cpp:300-304` (enabled-set check → `tefALREADY`), `:337-338` (loss with no majority → `tefALREADY`), `:340-347` (majority stamp), `:355` (no-flags enable), `:374-379` (persistence) | `https://github.com/postfiatorg/postfiatd/blob/0085a1ff885d6a446369cf73a4430f75af22be55/src/xrpld/app/tx/detail/Change.cpp#L300-L379` |

## Computed claims (simulator outputs)

| # | Claim | Evidence (file + sha256) | Permalink template |
|---|---|---|---|
| D-1 | Threshold table N = 0..35, both branches | `scripts/outputs/threshold_table.txt`, sha256 `e42d8345616822b804d920d6af02b071d2ab73bc41de08db99e26e8fd1b9d068` | `<REPO>/blob/<COMMIT>/scripts/outputs/threshold_table.txt` (raw: `<REPO>/raw/<COMMIT>/scripts/outputs/threshold_table.txt`) |
| D-2 | Branches disagree at 26 of 35 N values; direction flips at N >= 13 | `scripts/outputs/disagreement.txt`, sha256 `2d3e72257418cb83bf4aefb0bded812a840c76d291286a3a3ec46c211bc75eaa` | `<REPO>/blob/<COMMIT>/scripts/outputs/disagreement.txt` |
| D-3 | Mid-vote N changes (explicit departing-supporter model): pre branch keeps the clock in 151/234 realizable transitions, resets in 83; post keeps in 138/229, resets in 91 | `scripts/outputs/midvote_sensitivity.txt`, sha256 `b05f547c946d0f7f05c54bd989752d92b4f80a3a570da8821abbd02e083964e5` | `<REPO>/blob/<COMMIT>/scripts/outputs/midvote_sensitivity.txt` |
| D-4 | Earliest activation from T0: 14 days + 0..~15 min + 2 ledger closes; from support onset: 14 days + 0..~30 min + 3 ledger closes (F, G, G+1); scenarios N = 5 / 20 / 35; ledger-indexed derivation (S, F-1, T0/F, G-1, G, G+1, G+2) in `timeline-model.md` §2a, with the deciding flag G found by searching the synthetic fixed-cadence schedule for the first flag whose parent closed at or after T0 + hold (G = 346880 in the worked example). Conditional on the support being sampled and tallied in the first eligible round, the resulting `tfGotMajority` being included in the agreed set and applied in F+1, no intervening `tfLostMajority` being applied, the quorum gate being met at the deciding flag-ledger round, and the enable pseudo-transaction being included in the agreed set and applied in G+1; without the initial recording, S can precede T0 by arbitrarily many rounds; no bound holds under skipped rounds | `scripts/outputs/timeline_scenarios.txt`, sha256 `e036c705d3534a7fb0646d2f677e59d0823d98e77fcc5df34b59e1bf4ff4d1e3` | `<REPO>/blob/<COMMIT>/scripts/outputs/timeline_scenarios.txt` |
| D-5 | Edge cases: N = 0 never passes; N = 1 unanimous; quorum gate (override + publisher-failure + default branch); 24h expiry removes votes and N; 15-min hold floor | `scripts/outputs/edge_cases.txt`, sha256 `714702e5b53bf052955e8b2bcf1242cecb39d826acea34d3eab62dc26d16ec29` | `<REPO>/blob/<COMMIT>/scripts/outputs/edge_cases.txt` |
| D-6 | Determinism: two neutral runs, exit 0, identical output digests | `scripts/outputs/run_all_run1.log` (sha256 `c12baf1f1ceb7702dd0e7545c932c22d56415d283c6f8e1f622885acc9ce2f2b`), `run_all_run2.log` (sha256 `1e24d4d7bb6c369d1e07df6c922a3e7f0048d511374da6807998244f53d8d1f6`), `two-run-comparison.txt` | `<REPO>/blob/<COMMIT>/scripts/outputs/run_all_run1.log`, `<REPO>/blob/<COMMIT>/scripts/outputs/run_all_run2.log` |
| D-7 | Manifest of deterministic-output digests | `scripts/outputs/SHA256SUMS` | `<REPO>/blob/<COMMIT>/scripts/outputs/SHA256SUMS` |

## Findings (report §7)

| # | Finding | Evidence |
|---|---|---|
| F-1 [High] | "80%" rule is not a universal rule under either branch (pre 100% at N = 1, 50.0–79.4% for N = 2..35; post 100% at N = 1, 2, 3, 80.0% exactly at N = 5, 83.3% at N = 6, 67.6–77.8% for 7 <= N <= 35; outside the table the range does not hold, e.g. N = 40 needs 27 of 40, 67.5%) | D-1 |
| F-2 [High] | Branches disagree at 26/35 N; mid-vote fix transition gains/loses majority with no vote change | D-2, D-3 |
| F-3 [Medium] | Pre-fix small-N weakness (N = 2: 50%; N = 5: 60%) | D-1 |
| F-4 [Medium] | Post-fix small-N strictness (N = 2, 3: unanimity) | D-1 |
| F-5 [Medium] | Quorum gate's default calculated branch in this fork is max(67% of the effective UNL, 60% of the original UNL) — the 67% term is subject to a 60%-of-original-UNL floor — not 80% (override and publisher-failure branches exist; live-network value not determined) | C-18, C-21, C-14 |
| F-6 [Low] | Hold is node-local config (default 2 weeks, floor 15 min) | C-16 |
| F-7 [Low] | Votes expire after 24h silence, leaving both the vote count and N; one supporter flipping to "no" breaks a minimal majority always, one supporter expiring only at some N | C-8, D-3 |

## Not determined (explicit unknowns)

| # | Item | Why |
|---|---|---|
| U-1 | Which branch is live on any given network | Depends on whether `fixAmendmentMajorityCalc` is enabled in that network's rules; procedure in `timeline-model.md` §6 |
| U-2 | Live-network quorum value | Depends on UNL composition and configuration; formula verified (C-18) |
| U-3 | Ledger-close cadence | Not measured; only the xrpl.org flag-ledger spacing approximation (~15 min) is used |
| U-4 | Whether both competing `EnableAmendment` pseudo-transactions enter the agreed transaction set in one consensus round, and their application order | Conditional on both being included and processed/attempted, the outcome is determined (C-22 / FM-5); set inclusion and processing order are consensus behaviour outside the pinned-code trace |
| U-5 | Whether a specific amendment will activate | Depends on operators' votes, validator liveness, and the quorum gate |
