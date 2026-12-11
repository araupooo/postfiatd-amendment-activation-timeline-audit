# Amendment Activation Failure Modes

Pinned postfiatd commit: `0085a1ff885d6a446369cf73a4430f75af22be55`
Companion outputs: `scripts/outputs/midvote_sensitivity.txt`
(sha256 `b05f547c946d0f7f05c54bd989752d92b4f80a3a570da8821abbd02e083964e5`),
`scripts/outputs/edge_cases.txt`
(sha256 `714702e5b53bf052955e8b2bcf1242cecb39d826acea34d3eab62dc26d16ec29`).

Each case is anchored to pinned code or a primary source, or labelled
"not determined". No case below is asserted from memory.

## FM-1 — Stalled validations (a validator stops validating)

**Mechanism.** A trusted validator that stops sending validations does not
vanish from the tally immediately. Its last recorded vote is kept until it
expires: `TrustedVotes::recordVotes` sets a 24h timeout on every recorded
vote (`expiresAfter = 24h`, `AmendmentTable.cpp:172`). The comment at
`:163-170` states the intent: the 24h timeout exists to avoid flapping of
amendment votes when a validator goes offline. Expiry is evaluated on a
subsequent eligible `recordVotes` call — inside `doVoting` at a flag
ledger, when the quorum gate passes — using strict `closeTime > timeout`.
When a record expires, its timeout is reset AND its up-votes are cleared
(`:240-246`), so the validator leaves **both** the vote count and N:
`getVotes` counts a validator in `available`/N only if its record has a
timeout (`:266-284`). Cached silence before expiry has **no effect** on the
tally: the last recorded vote still counts until the timeout is passed at
an eligible tally. There is therefore no absolute "at most 24h" removal
time independent of tally/quorum availability.

**Effect on activation.** Two distinct cases, which must not be confused:

- **Fixed-N dissent** (a supporter flips its vote to "no"; N unchanged):
  at the minimal passing count, one lost supporter breaks the majority in
  both branches at every N. The Part B slack column of
  `midvote_sensitivity.txt` (`N - required` at full support) is exactly
  the number of simultaneous fixed-N dissents each N tolerates.
- **Expiry** (a supporter goes silent past its timeout; N shrinks by one
  together with the vote count): at the minimal passing count, one
  supporter expiring breaks the majority only at some N — pre-fix at
  N = 1, 2, 5, 10, 15, 20, 25, 30, 35; post-fix at N = 1, 4, 7, 10, 13,
  16, 19, 22, 25, 28, 31, 34 — and keeps it everywhere else. A
  non-supporter expiring never breaks it in either branch. Counterexample:
  post-fix N = 5, 4 of 5 passes; when one supporter expires, 3 of 4
  still passes (threshold 2, 3 > 2). Expiry is therefore strictly less
  harmful than dissent at the same vote loss.

**Quantified.** At the minimal passing count, **one** supporter flipping to
"no" breaks the majority in both branches at every N (pre: `votes >=
threshold` fails at `threshold - 1`; post: `votes > threshold` fails at
`threshold`). At full support the fixed-N dissent tolerance is `N -
required`: e.g. N = 20 tolerates 5 (pre) / 6 (post) simultaneous
supporters flipping to "no"; N = 35 tolerates 8 (pre) / 11 (post). For
expiry, see `midvote_sensitivity.txt` Part C.

**Detection.** The validator's validations stop appearing; the node's
`recordVotes` debug log notes the timeout ("Timeout: Clearing votes from
…", `AmendmentTable.cpp:243-246`). Whether the majority is lost depends
on the tally outcome after expiry: at the minimal passing count, one
supporter expiring breaks the majority only at the N in the Part C
break sets (pre-fix: 1, 2, 5, 10, 15, 20, 25, 30, 35; post-fix: 1, 4, 7,
10, 13, 16, 19, 22, 25, 28, 31, 34) — at every other N the shrunken
tally still passes (e.g. post-fix N = 5 survives, 3 of 4 still passing),
and a non-supporter expiring never breaks it. When the tally does fail,
the loss becomes ledger state only when the resulting `tfLostMajority`
proposal is included in the agreed set and applied in a closed ledger
(the proposal targets the next ledger, `AmendmentTable.h:162-185`; the
majority removal becomes persistent state on execution,
`Change.cpp:374-379`). Two waits, kept separate: up to ~one flag interval
for the next eligible tally plus up to 24h of stale-vote grace before the
loss is even *proposed*, and then one further ledger close for the
proposal to be *applied* once included. The on-ledger envelope is
therefore conditional on inclusion and successful application: an omitted
or unapplied loss transaction extends it even without skipped quorum
rounds, and quorum failures skipping tallies extend it further. All
figures here are approximate cadence, not a hard wall-clock maximum.

## FM-2 — Validator-set shrinkage (validators leave the trusted set)

**Mechanism.** When the trusted set changes, `trustChanged` rebuilds the
recorded-votes map: validators still trusted keep their recorded votes;
new validators start with no votes; validators no longer trusted have
their records destroyed immediately (`AmendmentTable.cpp:120-145`). The
`AmendmentSet` is then built fresh from the new set at the next tally, and
`computeThreshold` recomputes from the new N (`AmendmentTable.cpp:343-357`).

**Effect on activation.** Two opposing effects, both immediate at the next
flag ledger:

- The threshold **falls** when N falls (fewer validators need fewer votes
  in absolute terms), which can *preserve* a majority that would otherwise
  have broken — e.g. at N = 20 pre-fix, 15 votes pass; if N drops to 18
  and the 15 supporters remain, the new requirement is 14, so the
  majority holds.
- The vote count **falls** if the departing validators were supporters.
  If the departing validators were the ones carrying the majority, the
  count can fall below the new threshold and the clock resets.

**Quantified.** `midvote_sensitivity.txt` Part A evaluates every
realizable N change of −2..+2 (staying inside 0..35) at the old minimal
passing vote count, with an explicit departing-supporter model: when d
validators leave, s of them were supporters (every feasible s), so the new
vote count is old_req − s and the new N is N − d; when a validators join
and are heard not voting up, the vote count is unchanged and N grows by a.
Across all realizable transitions, the clock keeps running in 151 of 234
(pre) / 138 of 229 (post) and resets in 83 (pre) / 91 (post). Split:
shrinkage keeps 143 / resets 24 (pre) and keeps 127 / resets 35 (post);
growth keeps 8 / resets 59 (pre) and keeps 11 / resets 56 (post).
Shrinkage is not uniformly harmful, and the composition of the departures
decides it: when ALL departing validators were non-supporters (s = 0) the
majority ALWAYS keeps running (65/65 pre, 61/61 post — the falling
threshold more than compensates for the smaller N); when at least one
departing validator was a supporter (s >= 1) the majority USUALLY STILL
keeps running (keeps 78 / resets 24 pre; keeps 66 / resets 35 post).
Resets happen only when enough supporters leave to drop below the
recomputed threshold. Growth at the minimal count usually resets the
majority, because new validators heard voting no raise N without raising
the vote count.

**What the code does not say.** Whether the trusted set can shrink below
the quorum gate mid-vote is a configuration/network question, not a code
question; if trusted validations fall below quorum, `doVoting` does not
run at all that round (`RCLConsensus.cpp:371`) and no majority can be
recorded or lost that round. A skipped round leaves the on-ledger majority
timestamp unchanged — wall-clock time keeps passing, so enablement can
occur at the first eligible round after the deadline. Labelled: **not
determined** for any specific network.

## FM-3 — Mid-vote fixAmendmentMajorityCalc transition

**Mechanism.** `fixAmendmentMajorityCalc` is itself an amendment: it
activates through the same process (majority + two-week hold), and from
the ledger after its activation the fixed branch governs every other
amendment's tally (`AmendmentTable.cpp:325-341, 372-376`). The branch
selection is re-evaluated at every `AmendmentSet` construction, so a
transition takes effect at the next flag-ledger tally after the fix
activates — mid-vote for any other amendment currently holding a majority.

**Effect on activation.** The transition changes both the threshold and
the comparison operator, with no validator changing its vote:

- For N = 2, 3, 5, 6 the post-fix branch is **stricter** (it demands
  unanimity at N = 2, 3). An amendment holding a majority pre-fix at
  N = 5 with 3 supporters loses it at the first flag-ledger tally after
  the fix activates (post-fix requires 4); when the resulting
  `tfLostMajority` proposal is applied, the on-ledger majority entry is
  removed.
- For every disagreeing N >= 13 the pre-fix branch is **stricter**. An
  amendment stalled pre-fix can *gain* a majority at the transition:
  e.g. at N = 35, 24 supporters are a majority post-fix (24 > 23) but
  not pre-fix (24 < 27) — the amendment's clock starts when the
  `tfGotMajority` pseudo-transaction proposed by the first flag-ledger
  tally after the fix activates is applied in ledger F+1 (T0 = close of
  that flag ledger, the flag ledger whose parent's validations carried
  the majority), even though no vote changed.
- The majority clock is **not** carried across a lost majority: if the
  transition breaks the majority, the on-ledger majority entry is removed
  when the resulting `tfLostMajority` proposal is applied
  (`Change.cpp:314-338, 374-379`), and the two-week hold restarts from
  zero — with a new T0 = close of the flag ledger whose passing tally
  re-records the majority — when (and if) support reaches the new
  requirement.
- Conversely, if the transition *creates* a majority, the clock starts
  with T0 = close of that flag ledger (stamped when `tfGotMajority`
  executes in F+1) — the amendment does not inherit any partial hold
  time from before the transition, because no majority was recorded
  under the old branch.

**Quantified.** The branches disagree at 26 of 35 values of N
(`disagreement.txt`); the vote-count gaps are +1 (post stricter, small N)
to −4 (pre stricter, N = 34: 27 vs 23), spanning 1–4 votes.

**Scheduling implication.** Any activation schedule computed before the
fix activates is invalid after it activates, in either direction. The
branch-determination procedure in `timeline-model.md` §6 must be re-run
after the transition, and timelines recomputed from the new required
counts.

## FM-4 — Quorum failure (validations below quorum at a flag ledger)

**Mechanism.** `doVoting` for amendments runs only when the previous
ledger was a flag ledger **and** `validations.size() >=
app_.validators().quorum()` (`RCLConsensus.cpp:364-375`, gate at `:371`).
The quorum value comes from `ValidatorList::calculateQuorum`
(`ValidatorList.cpp:1845-1935`), in order: an explicitly configured
minimum quorum (`--quorum` command-line option, `Main.cpp:373-375`;
`:1851-1856`); `size_t::max()` (quorum disabled) if too many configured
publisher lists are unavailable (`:1859-1895`); otherwise the default
calculated branch `max(ceil(effectiveUnlSize * 0.67), ceil(unlSize *
0.6))` (`:1930-1934`), with a comment (`:1898-1900`) stating the original
XRPL uses 80% but this fork uses 67% for devnet/testnet and that mainnet
should revert to 80%. The 67%/60% figures are the default calculated
branch only.

**Effect on activation.** If validations fall below quorum at a flag
ledger, no amendment vote is tallied that round: no majority is recorded,
none is lost, and the on-ledger majority timestamp (if any) is unchanged.
Wall-clock time keeps passing while evaluation is delayed, so a skipped
round does not pause the hold — after recovery, a passing eligible tally
may enable the amendment immediately if the original deadline has elapsed.
Repeated quorum failures delay majority recording (step 3 of the timeline)
and delay the enable decision (step 5), stretching the calendar time to
activation beyond the modelled 14 days + ~15 min even under continuous
validator support for the amendment itself. A support dip during skipped
rounds is not necessarily observed or recorded as a loss.

**Labelled not determined:** the live-network quorum value (UNL- and
configuration-dependent) and the frequency of quorum failures on any
given network. The simulator does not compute quorum.

## FM-5 — Majority lost at the enablement boundary

**Mechanism.** The enable decision is evaluated per node at a flag ledger
(`AmendmentTable.cpp:916-924`): the ledger must hold a majority *and*
`(majorityTime + majorityTime_) <= closeTime` *and* the local vote must
be up. If a node's tally finds support below the threshold at that same
flag ledger, the `!hasValMajority && hasLedgerMajority` branch fires
instead (`:911-915`) and that node proposes `tfLostMajority` rather than
an enable action. Different nodes can reach different conclusions in the
same round (their tallies depend on the validations each has seen), so the
consensus set can contain both a `tfLostMajority` pseudo-transaction and
a no-flag enable pseudo-transaction for the same amendment. The xrpl.org
documentation describes this race: an amendment can lose support "on the
same ledger it reaches the required two-week period", in which case
pseudo-transactions for both scenarios are added and "the amendment is
ultimately enabled" — a claim about the *ledger's* resolution of the
competing pseudo-transactions. The conditional resolution of that race
IS determined from the pinned code (see below); what this pack does not
determine is whether both competing pseudo-transactions enter the agreed
transaction set in one consensus round, and the order in which the ledger
processes/attempts them if both are included. (xrpl.org amendments doc, "Amendment
Process", verified 2026-12-12:
`https://xrpl.org/docs/concepts/networks-and-servers/amendments`.)

**What the pinned code does say about the two orderings.** Conditional on
both a loss and an enable pseudo-transaction being included in the agreed
set and processed (attempted) by the ledger (whether both enter the
agreed transaction set is a separate, not-determined question),
`Change::applyAmendment` (`Change.cpp:300-304, 308-360, 374-379`) shows: if the loss
transaction is processed first, it removes the majority entry, and a later
no-flag enable transaction still enables the amendment (the entry is gone,
so the loss-first path does not bar subsequent enablement); if the enable
transaction is processed first, the amendment is in the enabled set, and a
later loss transaction returns `tefALREADY` (the enabled-set check at the
top of `applyAmendment`, `:300-304`) — it is attempted but does not apply
a loss. So loss-first does not bar a subsequent no-flag enablement, while
enable-first makes a later loss an error return rather than a loss — but
which of the two the ledger processes first is consensus behaviour
outside the scope of this pack's source trace.

**Labelled not determined:** whether both competing pseudo-transactions
enter the agreed transaction set in the same consensus round, and the
order in which the ledger processes them if both do. Conditional on both
being included and processed/attempted, the outcome IS determined by the pinned code (see above):
loss-first does not bar a later no-flag enablement, and enable-first makes
a later loss return `tefALREADY` (`Change.cpp:300-304` enabled-set check,
`:337-338` loss-without-majority, `:355` no-flags enable, `:374-379`
persistence). What the source trace does not determine is set inclusion
and processing order — that is consensus behaviour outside this pack's
scope. The pinned `Change.cpp` rejects a single transaction carrying both
flags (`temINVALID_FLAG`, `:311-312`) and a duplicate `tfGotMajority`
for an existing majority (`tefALREADY`, `:325-326`).

## FM-6 — Unsupported amendment reaches majority (operator warning)

**Mechanism.** When an amendment the node does not support reaches
majority, `doValidatedLedger` records `firstUnsupportedExpected_ =
earliest unsupported majority time + majorityTime_`
(`AmendmentTable.cpp:958-989`), and the node logs "Upgrade before
\<date\> to prevent your server from becoming amendment blocked"
(`LedgerMaster.cpp:315-340`). The date shown is the earliest time the
unsupported amendment could enable.

**Effect.** This is a warning path, not an activation failure, and the
warning predicts a *potential* unsupported deadline — it does not
guarantee network-wide activation on schedule. Whether and when the
amendment activates network-wide still depends on support, quorum, and
consensus; the warning date is simply the earliest unsupported majority
time plus the hold. The failure mode for the operator is running a build
without the amendment's code: once enabled, the server becomes
amendment-blocked and can no longer validate ledgers, process
transactions, or vote (xrpl.org, "Amendment Blocked Servers" —
`https://xrpl.org/docs/concepts/networks-and-servers/amendments`,
verified 2026-12-12: "When an amendment is enabled, servers running
earlier versions of xrpld without the amendment's source code no longer
understand the rules of the network. Rather than guess and misinterpret
ledger data, these servers become amendment blocked"). The mitigation is
to upgrade before the warned date — which is exactly T0 + hold for the
earliest unsupported majority.

## Summary table

| Case | Trigger | Clock effect | Anchored |
|---|---|---|---|
| FM-1 stalled validations | Validator silent > 24h | Cached vote kept until expiry at an eligible tally; expiry removes the validator from votes AND N (fixed-N dissent breaks a minimal majority always; expiry only at some N) | `AmendmentTable.cpp:172, 240-246, 266-284` |
| FM-2 set shrinkage | Trusted set loses validators | Threshold recomputed; clock survives or resets depending on which validators left (Part A shrinkage-only: pre 143 keep / 24 reset of 167; post 127 keep / 35 reset of 162; combined shrinkage+growth: pre 151 / 83 of 234, post 138 / 91 of 229) | `AmendmentTable.cpp:120-145, 343-357` |
| FM-3 fix transition | `fixAmendmentMajorityCalc` activates mid-vote | Majority gained or lost with no vote change; clock restarts if lost (when the `tfLostMajority` proposal is applied) | `AmendmentTable.cpp:325-341, 372-376` |
| FM-4 quorum failure | Validations < quorum at a flag ledger | Round skipped (timestamp unchanged, wall-clock time passes); activation delayed | `RCLConsensus.cpp:371`; `ValidatorList.cpp:1845-1935` |
| FM-5 boundary loss | Support drops at the enablement flag ledger | Competing loss/enable proposals; conditional outcome determined (loss-first does not bar a later no-flag enablement; enable-first makes a later loss tefALREADY — conditional on both being included and processed/attempted); only set inclusion/processing order not determined | `AmendmentTable.cpp:911-924`; `Change.cpp:300-304, 308-360, 374-379` |
| FM-6 unsupported majority | Unknown amendment reaches majority | Warning with a predicted enablement date; operator must upgrade before it | `AmendmentTable.cpp:955-989`; `LedgerMaster.cpp:315-340` |
