# Amendment Activation Timeline Model

Pinned postfiatd commit: `0085a1ff885d6a446369cf73a4430f75af22be55`
Companion outputs: `scripts/outputs/timeline_scenarios.txt`
(sha256 `e036c705d3534a7fb0646d2f677e59d0823d98e77fcc5df34b59e1bf4ff4d1e3`).

## 1. The activation sequence, traced to code

The sequence below is the only path from proposal to enabled in the pinned
code. Each step cites the source; nothing here is asserted from memory.

| Step | When | What happens | Source |
|---|---|---|---|
| 0. Proposal | Any time | An amendment is known to a node (compiled in, or learned from the network); the operator configures a vote (up/down/veto) or accepts the code default. | `AmendmentTable.cpp:813-838` (`doValidation`); xrpl.org: operators configure votes per amendment |
| 1. Vote collection | Voting ledgers only (sampling); tally at flag ledgers only | Validators attach their amendment votes to validation messages for voting ledgers (ledger F-1, `(seq + 1) % FLAG_LEDGER_INTERVAL == 0`, `Ledger.cpp:977`); each node's AmendmentTable record is updated only when `recordVotes` runs inside `doVoting` at a flag-ledger tally, sampling the F-1 validations — votes are *attached* at voting ledgers and *recorded* only at flag-ledger tallies. A vote change therefore takes effect at the next tally, with a 24h expiry evaluated at the same call. | `AmendmentTable.cpp:153-260` (`recordVotes`; `expiresAfter = 24h`, `:172`; runs inside `doVoting`, `:861`); `RCLConsensus.cpp:898-915` (votes attached at voting ledgers) |
| 2. Tally | Flag ledgers only (every 256th ledger) | If the previous ledger was a flag ledger F and the negative-UNL-filtered trusted validations for F's parent are `>= quorum`, `doVoting` tallies the recorded votes and recomputes the threshold from the current N. The sampled votes are the validations for the voting ledger F-1. Two different counts: the quorum gate uses the current filtered validation-set size; the threshold uses N = cached records with a live timeout. | `RCLConsensus.cpp:364-375` (gate `:371`); `Ledger.h:426` (`FLAG_LEDGER_INTERVAL = 256`); `Ledger.cpp:970-973`; `AmendmentTable.cpp:266-284` (`getVotes`), `:343-357` (`AmendmentSet`) |
| 3. Majority recorded | First flag ledger at which the tally passes | `doVoting` proposes `tfGotMajority` for ledger F+1; when that pseudo-transaction executes, the majority is recorded with `sfCloseTime = parentCloseTime` = close(F). That timestamp is the majority-clock start (T0) — not the close of the executing ledger F+1. | `AmendmentTable.cpp:905-910`; `Change.cpp:340-347` |
| 4. Hold | T0 .. T0 + hold | At every subsequent flag ledger the tally must still pass. A tally below the required count proposes `tfLostMajority`; when applied, the on-ledger majority entry is removed and the clock restarts from zero at the next passing tally. A round skipped for quorum failure leaves the on-ledger timestamp unchanged — wall-clock time keeps passing; only evaluation is delayed. | `AmendmentTable.cpp:911-915, 916-924`; `Change.cpp:308-360, 374-379`; `RCLConsensus.cpp:364-375` |
| 5. Enable decision | First flag ledger G whose parent G-1 closed at or after T0 + hold | `doVoting` (building ledger G+1) is passed `closeTime = parentCloseTime(G) = close(G-1)` and sees `(majorityTime + majorityTime_) <= close(G-1)`, then emits action `0` (no flags). | `AmendmentTable.cpp:918`; `AmendmentTable.h:154-170` |
| 6. Enable pseudo-transaction | Next ledger (G+1) | The no-flag `EnableAmendment` pseudo-transaction is included in ledger G+1 and executes when G+1 closes; the amendment is added to the enabled set. | `Change.cpp:308-360` (no-flags branch); xrpl.org: "Flag Ledger +1" |
| 7. Applies | Following ledger (G+2) | Enabled amendments apply to transactions from this ledger onward. | xrpl.org: "Flag Ledger +2" |

## 2. Holding-period countdown

The hold is a wall-clock duration, not a ledger count:

- Default: `defaultAmendmentMajorityTime = weeks{2}` = **1,209,600 seconds**
  (`SystemParameters.h:88`).
- Configurable per node via `[amendment_majority_time]`, minimum 15 minutes
  (`Config.cpp:872-897`; `Config.h:248`). The default hold is exactly two
  weeks only under the stated default configuration.
- The clock is checked only at flag ledgers, and the check uses the
  deciding flag ledger's **parent close time**: the enable decision lands
  on the first flag ledger G whose parent G-1 closed at or after
  T0 + hold (`AmendmentTable.cpp:918`; `AmendmentTable.h:154-170`). The
  overshoot of close(G-1) past T0 + hold is at most one flag interval —
  conditional on an eligible evaluation round occurring (quorum met) and
  the enable pseudo-transaction being included; a skipped round delays
  the decision to the next eligible round, so no bound holds under
  skipped rounds.

Flag-ledger spacing (the only cadence input this model uses): xrpl.org
states flag ledgers are "typically about 15 minutes apart". This model
adopts **~15 minutes (≈900 s) per flag interval as an approximation from
that statement**, not a measured value. Consequences, labelled as derived:

- Flag ledgers inside a two-week hold: 1,209,600 / 900 = **1,344**.
- Earliest activation, anchored at T0 (close of the first flag ledger whose
  parent's validations show majority): **14 days + 0..~15 min (wait for
  the deciding flag ledger) + 2 ledger closes** (G and G+1; the amendment
  applies from G+2).
- Earliest activation, anchored at support onset S (the moment support
  first reaches the required count): **14 days + 0..~30 min + 3 ledger
  closes** (F, G, G+1; the amendment applies from G+2) — the extra
  ~15 min is the sampling wait, and the third close is F itself (see the
  derivation below). Both totals are conditional on the initial-recording
  and deciding-round conditions in §2a.

## 2a. Ledger-indexed derivation of the S-anchored total

The F-1 → F step is one ledger close and the two ~15 min waits are each
bounded separately — the joint bound is derived, not asserted. Worked
example (computed by `scripts/threshold_sim.py`, `ledger_schedule()`;
full schedule in `scripts/outputs/timeline_scenarios.txt`), with the
flag ledger F at seq 2560. The timestamp schedule is synthetic and exact:
close(i) = (i − 2560) · 900/256 s, so flag ledgers are exactly 900 s apart
and T0 = close(2560) = 0 s. It demonstrates the source inequality; it is
not a measured cadence.

| Origin | Ledger seq | Relative time | Event |
|---|---|---|---|
| S | — | −sampling wait | Support first reaches the required count |
| F-1 | 2559 | S + sampling wait (at most ~900 s) | Voting ledger; validations carry the votes |
| T0 / F | 2560 | sample + 1 ledger close | Flag ledger; T0 = close(F) |
| F+1 | 2561 | T0 + 1 ledger close | `tfGotMajority` executes; majority recorded, stamp T0 |
| D | — | T0 + 1,209,600 s | Hold deadline (T0 + hold) |
| G-1 | 346879 | D + 57375/64 s (computed, ≈896.48 s) | First parent close at/after D |
| G | 346880 | G-1 + 1 ledger close | Deciding flag ledger; `doVoting` proposes no-flag enable |
| G+1 | 346881 | G + 1 ledger close | `EnableAmendment` executes; amendment enabled |
| G+2 | 346882 | G+1 + 1 ledger close | First governed ledger (applies from G+2) |

- **The deciding flag is found by search, not by division.** G = 346880
  is the first flag ledger whose parent closed at or after D:
  close(346879) = D + 57375/64 s. The preceding flag, 346624, FAILS the
  test — close(346623) = D − 225/64 s (3.52 s short) — so 346880 is
  genuinely the first qualifying flag. The old two-candidate framing
  (346624 or 346880) was wrong: under this schedule only 346880
  qualifies. The search checks the source inequality
  (`AmendmentTable.cpp:918`: `(majorityTime + majorityTime_) <=
  close(G-1)`) for each flag ledger in increasing order, and verifies
  the preceding flag's parent fails it.
- **Sampling wait (S → F-1 sample).** S falls somewhere in a flag
  interval; let φ be the fraction elapsed since the previous
  voting-ledger sample (seq 2303). The wait to the next sample is
  (1−φ)·900 s ∈ [0, 900 s). For S just after a sample (φ approaches 0
  from above) the wait approaches a full flag interval (~15 min).
- **T0 follows by another close.** T0 = close(F) is one ledger close
  after the F-1 sample. The S → T0 leg is therefore the sampling wait
  **plus one ledger close (F)** — that close is counted in the
  S-anchored total, not folded silently into the "~15 min".
- **Evaluation wait (D → first parent close ≥ D).** Parent closes of
  flag ledgers sit ~one flag interval apart; the first at/after D
  overshoots D by ψ·900 s ∈ [0, 900 s), where ψ depends on D's position
  relative to flag-ledger parent closes. Under the synthetic schedule
  the overshoot is a single computed value, 57375/64 s ≈ 896.48 s — the
  [0, 900 s) figure is the bound over possible alignments, not a second
  candidate. Sensitivity (same search, different flag spacings): 899 s
  → first G = 347136, overshoot 115325/256 s ≈ 450.49 s; 901 s → first
  G = 346368, overshoot 112507/256 s ≈ 439.48 s. The deciding flag
  moves with the cadence; the overshoot stays below one flag interval.
  The deciding flag is therefore 1,345 flag intervals after F in this
  schedule.
- **Joint bound.** Sampling wait and evaluation wait are each bounded
  separately ([0, 900 s) each), so their sum is in [0, 1800 s) =
  [0, ~30 min). No independence between them is claimed or needed for
  that bound: the sum of two separately bounded quantities is bounded
  by the sum of the bounds regardless of dependence. (In a fixed
  periodic cadence, fixed hold and F determine the evaluation phase;
  changing S within the preceding sample interval changes the sampling
  wait but not that phase.) The S-anchored total is therefore hold +
  0..~30 min + **3 ledger closes (F, G, G+1)**; the T0-anchored total
  is hold + 0..~15 min + **2 ledger closes (G, G+1)**, because F has
  already closed at T0. The F+1 close (majority recording) falls inside
  the hold and adds nothing; the G+2 close is not counted — the
  amendment applies from G+2 once the enable has executed in G+1.
- **Conditions.** The envelope holds only if (initial recording)
  support is sampled at the first voting ledger and tallied at the
  first eligible flag-ledger round (quorum met), the resulting
  `tfGotMajority` pseudo-transaction is included in the agreed set and
  applied in F+1, and no intervening `tfLostMajority` is applied; and
  (deciding round) the quorum gate is met at the deciding flag-ledger
  round and the no-flag enable pseudo-transaction is included in the
  agreed set and applied in G+1. Without the initial recording, S can
  precede T0 by arbitrarily many rounds. A skipped round delays the
  decision to the next eligible round, so no bound holds under skipped
  rounds. The headline in `README.md` and `index.html` is stated under
  exactly these conditions (see the cross-reference there).

No per-ledger close-time claim is made anywhere in this pack.

## 3. Vote-collection windows

Three different windows matter, and they must not be confused:

- **Vote attachment is per voting ledger, recording is per flag-ledger
  tally**: a validator's amendment votes travel in its validation for
  ledger F-1 (the ledger before a flag ledger, `(seq + 1) %
  FLAG_LEDGER_INTERVAL == 0`, `Ledger.cpp:977`). The AmendmentTable
  record (`recordVotes`) is updated only inside `doVoting` at flag
  ledgers, so a vote change takes effect at the next tally and expiry is
  evaluated only at flag-ledger tallies.
- **Vote attachment is per voting ledger**: a validator's amendment votes
  travel in its validation for ledger F-1 (the ledger before a flag
  ledger). The tally at flag ledger F samples exactly those validations
  (`RCLConsensus.cpp:898-915`).
- **Vote tallying is discrete** (flag ledgers only): the threshold is
  recomputed and `passes()` evaluated only when `doVoting` runs — once
  per 256 ledgers, and only if the quorum gate is met. A validator that
  flips its vote mid-interval changes nothing until the next flag ledger.
  The quorum gate counts the **current** negative-UNL-filtered validation
  set; the threshold counts **cached** records with a live timeout — two
  different numbers.
- **Vote expiry is 24 hours, evaluated discretely**: a validator unheard
  from for 24h has its record's timeout reset and its up-votes cleared at
  the next eligible `recordVotes` call (strict `closeTime > timeout`),
  and the record then leaves **both** the vote count and N
  (`AmendmentTable.cpp:172, 240-246, 266-284`). Cached silence before
  expiry has no effect on the tally, and there is no absolute "at most
  24h" removal time independent of tally/quorum availability. Expiry is
  strictly less harmful than a fixed-N dissent at the same vote loss: at
  the minimal passing count, one supporter flipping to "no" breaks the
  majority in both branches at every N, while one supporter expiring
  breaks it only at some N (see `midvote_sensitivity.txt` Part C — e.g.
  post-fix N = 5 survives, 3 of 4 still passing).

## 4. Worked scenarios

All three scenarios assume continuous support at the required count from
T0, the default two-week hold, and the quorum gate met at every flag
ledger. The earliest total is the same shape in all three — the hold
dominates — but the required vote count differs by branch, which is the
point: the branch, not the calendar, is what a scheduler must get right.
Support onset S precedes T0 by the sampling wait (up to ~one flag
interval) plus one ledger close (F-1 → F; see §2a); totals below are
anchored at T0, with the from-S total in parentheses. The from-S totals
additionally assume the support was sampled and tallied in the first
eligible round and the resulting `tfGotMajority` was included in the
agreed set and applied in F+1, with no intervening applied loss (see
§2a Conditions); without that, S can precede T0 by arbitrarily many
rounds.

### Scenario A — small network, N = 5

- Required votes: pre-fix **3 of 5 (60.0%)**, post-fix **4 of 5 (80.0%)**.
- S .. T0: support is sampled in the validations for the next voting
  ledger F-1; majority recorded with T0 = close(F).
- T0 .. T0+14d: support must hold at every flag-ledger tally; a tally
  below the required count proposes `tfLostMajority` and, when applied,
  the on-ledger entry is removed and the clock restarts.
- T0+14d: first flag ledger G whose parent G-1 closed at or after T0+14d
  decides enablement.
- G+1: `EnableAmendment` (no flags) executes. G+2: applies.
- **Earliest total from T0: 14 days + 0..~15 min + 2 ledger closes**
  (from S: 14 days + 0..~30 min + 3 ledger closes (F, G, G+1)).
- Scheduling note: on the post-fix branch this network needs 4 of 5 — one
  validator flipping to "no" stalls activation; on the pre-fix branch 3
  of 5 suffices. Note the asymmetry: one supporter *expiring* breaks the
  majority pre-fix (2 of 4) but not post-fix (3 of 4 still passes).

### Scenario B — medium network, N = 20

- Required votes: pre-fix **15 of 20 (75.0%)**, post-fix **14 of 20
  (70.0%)**.
- Same sequence as Scenario A. At the minimal passing count, one supporter
  flipping to "no" breaks the majority in both branches; at full support
  the fixed-N dissent slack is 5 votes (pre) / 6 votes (post). One
  supporter expiring breaks it pre-fix (14 of 19) but not post-fix
  (13 of 19 still passes).
- **Earliest total from T0: 14 days + 0..~15 min + 2 ledger closes**
  (from S: 14 days + 0..~30 min + 3 ledger closes (F, G, G+1)).
- Scheduling note: this is the crossover region where the branches are
  close (1-vote gap) but still disagree — an amendment at exactly 14
  supporting validators has a majority post-fix and does not pre-fix.

### Scenario C — large network, N = 35

- Required votes: pre-fix **27 of 35 (77.1%)**, post-fix **24 of 35
  (68.6%)**.
- Same sequence as Scenario A. At the minimal passing count, one supporter
  flipping to "no" breaks the majority in both branches; at full support
  the fixed-N dissent slack is 8 votes (pre) / 11 votes (post). One
  supporter expiring breaks it pre-fix (26 of 34) but not post-fix
  (23 of 34 still passes).
- **Earliest total from T0: 14 days + 0..~15 min + 2 ledger closes**
  (from S: 14 days + 0..~30 min + 3 ledger closes (F, G, G+1)).
- Scheduling note: the 3-vote gap is the largest in the N = 1..35 range
  after N = 34 (4 votes, 27 vs 23). An amendment with 24–26 supporting
  validators activates post-fix and stalls pre-fix — the branch
  determination (§6) is decisive for any schedule at this size.

### Variant — minimum configured hold (15 minutes)

With `[amendment_majority_time]` set to 15 minutes, the same sequence
collapses to **T0 + 15 min + 57375/64 s (≈896.48 s) evaluation overshoot
in the worked schedule + 2 ledger closes** (from S:
**15 min + 0..~30 min + 3 ledger closes (F, G, G+1)**). The deciding
flag ledger is 2 flag intervals after F in the worked schedule (G = 3072;
the preceding flag, 2816, fails: its parent closed 225/64 s before the
deadline). The hold floor is node-local configuration: this variant is a
property of a single node's config, not of the network, and the pack does
not assert any network uses it.

## 5. Assumptions and unknowns

Assumptions (labelled, not measured):

- Flag-ledger spacing ~15 minutes (xrpl.org wording). All calendar
  conversions of flag-ledger counts inherit this approximation; the
  14-day hold itself is exact code.
- The quorum gate is met at every flag ledger in the scenarios; the
  initial `tfGotMajority` pseudo-transaction is included in the agreed
  set and applied in F+1, no intervening `tfLostMajority` is applied,
  and the no-flag enable pseudo-transaction is included in the agreed
  set and applied in G+1. If validations fall below quorum, `doVoting`
  does not run and no majority can be recorded that round
  (`RCLConsensus.cpp:371`) — see `failure-modes.md`. A skipped round
  leaves the on-ledger majority timestamp unchanged; wall-clock time
  keeps passing, so enablement can occur at the first eligible round
  after the deadline. The earliest-activation envelope is conditional
  on all of these assumptions: under skipped rounds, or if either
  pseudo-transaction is not included or applied, activation is delayed
  and no bound holds. Without the initial recording, support onset S
  can precede T0 by arbitrarily many rounds.
- Validator set and votes are constant during the hold in the
  earliest-activation path. Changes are covered by
  `scripts/outputs/midvote_sensitivity.txt` and `failure-modes.md`.

Unknowns (not determined by this pack):

- Which majority branch is live on any given network (see §6).
- The live-network quorum value (depends on UNL composition and
  configuration; the full `calculateQuorum` structure — command-line
  override, publisher-availability failure branch, default calculated
  branch with its 60%-of-original-UNL floor — is verified at
  `ValidatorList.cpp:1845-1935`).
- Ledger-close cadence (not measured; only the flag-ledger spacing
  approximation is used).
- Whether a specific amendment will reach and hold a majority — that
  depends on operators' votes and validator liveness, not on code.

## 6. Branch-determination procedure

Do not infer the live branch from the "80%" documentation phrasing — it
matches neither branch. Determine it from the network itself:

1. **Read the enabled-amendments set.** From the ledger `Amendments`
   entry or the `feature` admin method, check whether
   `fixAmendmentMajorityCalc` is enabled. Enabled ⇒ post-fix branch
   (threshold 67/100, strict `>`); not enabled ⇒ pre-fix branch
   (threshold 204/256, `>=`). This is the authoritative check.
2. **Cross-check against observed behaviour.** At a flag ledger, compare
   the counted votes for a known amendment against the two candidate
   thresholds (see `scripts/outputs/threshold_table.txt` for the exact
   required counts at the network's N). The branch whose rule matches the
   emitted `tfGotMajority` / `tfLostMajority` outcome is the live one.
   A single observation at a disagreeing N (e.g. N = 20 with exactly 14
   supporting validators: majority post-fix, no majority pre-fix) settles
   it.
3. **Re-check after any network upgrade.** Enabling
   `fixAmendmentMajorityCalc` is itself an amendment activation, so the
   branch can change mid-vote for other amendments; a determination is
   only valid as of the ledger at which it was made.
