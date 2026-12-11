#!/usr/bin/env python3
"""Deterministic threshold simulator for postfiatd amendment activation.

Mirrors the pinned postfiatd rule (commit 0085a1ff885d6a446369cf73a4430f75af22be55)
exactly, using integer arithmetic only:

  include/xrpl/protocol/SystemParameters.h:83
      constexpr std::ratio<204, 256> preFixAmendmentMajorityCalcThreshold;
  include/xrpl/protocol/SystemParameters.h:85
      constexpr std::ratio<67, 100> postFixAmendmentMajorityCalcThreshold;
  src/xrpld/app/misc/detail/AmendmentTable.cpp:325-341 (computeThreshold)
      threshold_ = max(1, (trustedValidations * num) / den)   [integer division]
  src/xrpld/app/misc/detail/AmendmentTable.cpp:372-376 (passes)
      legacy branch or trustedValidations == 1: votes >= threshold_
      fixed branch otherwise:                   votes >  threshold_

C++ integer division truncates toward zero; all quantities here are
non-negative, so truncation equals floor division, which Python's //
implements for non-negative operands. No floats, no randomness, no clock,
no environment input: the outputs are byte-for-byte deterministic.

Outputs (written to the directory given by --out, default scripts/outputs):
  threshold_table.txt     N = 0..35, thresholds and required votes, both branches
  disagreement.txt        every N where the branches demand different vote counts
  midvote_sensitivity.txt threshold recomputation when N changes mid-vote
                          (explicit departing-supporter model), fixed-N
                          dissent fragility, and 24h vote-expiry margins
                          (votes and N modelled together)
  timeline_scenarios.txt  worked earliest-activation timelines, N = 5 / 20 / 35
  edge_cases.txt          N = 0, N = 1, quorum gate, vote expiry, config hold

Usage: python3 threshold_sim.py [--out DIR]
Exit code 0 on success; non-zero on any internal consistency failure.
"""

import argparse
import os
import sys
from fractions import Fraction

PRE_NUM, PRE_DEN = 204, 256
POST_NUM, POST_DEN = 67, 100
N_MAX = 35
HOLD_SECONDS = 14 * 24 * 3600          # defaultAmendmentMajorityTime = weeks{2}
HOLD_MIN_SECONDS = 15 * 60             # Config.cpp:895 minimum hold
FLAG_LEDGERS_PER_HOLD = None           # derived in the timeline section
FLAG_INTERVAL_SECONDS = 15 * 60        # xrpl.org: flag ledgers "typically about
                                       # 15 minutes apart" (approximation, stated)


def compute_threshold(n, branch):
    """Mirror AmendmentTable.cpp:325-341 computeThreshold."""
    if branch == "pre":
        num, den = PRE_NUM, PRE_DEN
    elif branch == "post":
        num, den = POST_NUM, POST_DEN
    else:
        raise ValueError("branch must be 'pre' or 'post'")
    return max(1, (n * num) // den)


def passes(votes, n, branch):
    """Mirror AmendmentTable.cpp:372-376 passes()."""
    thr = compute_threshold(n, branch)
    if branch == "pre" or n == 1:
        return votes >= thr
    return votes > thr


def required(n, branch):
    """Smallest vote count in 0..n that passes, or None if none can."""
    for v in range(0, n + 1):
        if passes(v, n, branch):
            return v
    return None


def frac(v, n):
    return "  --  " if n == 0 or v is None else "%5.1f%%" % (100.0 * v / n)


def fmt_req(v):
    return "--" if v is None else str(v)


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def table():
    lines = []
    lines.append("Amendment threshold table — postfiatd 0085a1f")
    lines.append("pre-fix:  threshold = max(1, floor(N*204/256)), passes iff votes >= threshold")
    lines.append("post-fix: threshold = max(1, floor(N*67/100)),  passes iff votes >  threshold")
    lines.append("          (N == 1 exception: passes iff votes >= threshold, both branches)")
    lines.append("")
    lines.append("  N  thr_pre req_pre  frac_pre  thr_post req_post frac_post  agree?")
    for n in range(0, N_MAX + 1):
        tpre = compute_threshold(n, "pre")
        tpost = compute_threshold(n, "post")
        rpre = required(n, "pre")
        rpost = required(n, "post")
        agree = "agree" if rpre == rpost else "DISAGREE"
        lines.append(
            "%3d  %7d %7s %8s  %8d %8s %8s  %s"
            % (n, tpre, fmt_req(rpre), frac(rpre, n),
               tpost, fmt_req(rpost), frac(rpost, n), agree)
        )
    lines.append("")
    lines.append("Notes:")
    lines.append("- N is the number of trusted validations counted at a flag "
                 "ledger (AmendmentSet, AmendmentTable.cpp:343-357). N counts "
                 "records with a live timeout (getVotes, :266-284): an "
                 "expired validator leaves N as well as the vote count.")
    lines.append("- N = 0: threshold computes to 1 in both branches, but no "
                 "votes exist, so passes() can never return true; doVoting "
                 "additionally requires validations >= quorum "
                 "(RCLConsensus.cpp:371). No majority is possible at N = 0.")
    lines.append("- N = 1: both branches require 1 of 1 (100%) — the "
                 "one-validator exception makes the fixed branch identical "
                 "to the legacy branch here.")
    lines.append("- The \"80%\" rule is not a universal rule under either "
                 "branch. Pre-fix, the required fraction is 100% at N = 1 "
                 "and 50.0%..79.4% for N = 2..35 (maximum 79.4% at N = 34); "
                 "it never reaches 80% for any N in 2..35. Post-fix, the "
                 "required fraction is 100% at N = 1, 2, 3, exactly 80.0% "
                 "at N = 5, 83.3% at N = 6, and 67.6%..77.8% for "
                 "7 <= N <= 35. So \"80%\" is exact at exactly one "
                 "population in this range (N = 5, post-fix) and wrong "
                 "everywhere else.")
    lines.append("- The 67.6%..77.8% range is a property of the "
                 "N = 7..35 table, not a general rule: outside this table "
                 "it does not hold (e.g. N = 40 requires 27 votes, "
                 "67.5%, below the table minimum). Every percentage range "
                 "in this pack is scoped to its table population.")
    return "\n".join(lines) + "\n"


def disagreement():
    dis = []
    for n in range(1, N_MAX + 1):
        rpre = required(n, "pre")
        rpost = required(n, "post")
        if rpre != rpost:
            dis.append((n, rpre, rpost))
    lines = []
    lines.append("Branch disagreements — N where the two branches demand different vote counts")
    lines.append("")
    lines.append("Disagreeing N: %d of 35 (N = 1..35)" % len(dis))
    lines.append("Agreeing N:    %d of 35" % (N_MAX - len(dis)))
    lines.append("")
    lines.append("  N  req_pre req_post  gap  direction")
    for (n, rpre, rpost) in dis:
        direction = ("post stricter (+%d votes)" % (rpost - rpre)
                     if rpost > rpre else
                     "pre stricter (+%d votes)" % (rpre - rpost))
        lines.append("%3d  %7d %8d  %+d  %s"
                     % (n, rpre, rpost, rpost - rpre, direction))
    lines.append("")
    lines.append("Agreeing N: " +
                 ", ".join(str(n) for n in range(1, N_MAX + 1)
                           if required(n, "pre") == required(n, "post")))
    lines.append("")
    lines.append("Reading:")
    lines.append("- For N = 2, 3, 5, 6 the post-fix branch is STRICTER: it "
                 "demands unanimity or near-unanimity (N = 2: 2 of 2, N = 3: "
                 "3 of 3) where the legacy branch demands 1, 2, 3, 4 votes.")
    lines.append("- For N >= 13 the pre-fix branch is STRICTER at every "
                 "disagreeing N: the legacy rule demands 1-4 more votes "
                 "than the fixed rule (gap 1 at N = 13, 14, 16, 17, 18, 20, "
                 "21; gap 2 at N = 19, 22, 23, 24, 25, 26, 27, 30; gap 3 at "
                 "N = 28, 29, 31, 32, 33, 35; largest gap: 4 votes at "
                 "N = 34, 27 vs 23).")
    lines.append("- The branches agree at N = 1, 4, 7, 8, 9, 10, 11, 12, 15.")
    lines.append("- Consequence: an amendment that has majority under one "
                 "branch may not have it under the other. A fixAmendmentMajorityCalc "
                 "transition mid-vote can therefore gain or lose a majority "
                 "without any validator changing its vote (see "
                 "midvote_sensitivity.txt).")
    return "\n".join(lines) + "\n"


def part_a_rows():
    """Realizable mid-vote N changes, explicit departing-supporter model.

    Shrinkage (N -> N-d, d in {1,2}): d validators leave the trusted set;
    their records are destroyed (trustChanged, AmendmentTable.cpp:120-145).
    Of the d departing, s were supporters, where
    max(0, d-(N-v_old)) <= s <= min(d, v_old): the departing non-supporters
    cannot exceed the non-supporters that exist. New votes v' = v_old - s,
    new N' = N - d, so v' <= N' by construction — no impossible population.

    Growth (N -> N+a, a in {1,2}): a validators join the trusted set. New
    validators start with no votes and no timeout (trustChanged), so they
    do not count in N until first heard. Evaluated here once heard and not
    voting up on this amendment (the majority-hostile case): v' = v_old,
    N' = N + a. Before they are heard they do not affect N at all; if they
    vote up, the majority trivially survives.

    Returns a list of (n, n2, branch, s_or_None, v_new, still_passes).
    """
    rows = []
    for n in range(1, N_MAX + 1):
        for delta in (-2, -1, 1, 2):
            n2 = n + delta
            if n2 < 0 or n2 > N_MAX:
                continue
            for branch in ("pre", "post"):
                v_old = required(n, branch)
                if delta < 0:
                    d = -delta
                    s_lo = max(0, d - (n - v_old))
                    s_hi = min(d, v_old)
                    for s in range(s_lo, s_hi + 1):
                        v2 = v_old - s
                        assert 0 <= v2 <= n2
                        rows.append((n, n2, branch, s, v2,
                                     passes(v2, n2, branch)))
                else:
                    rows.append((n, n2, branch, None, v_old,
                                 passes(v_old, n2, branch)))
    return rows


def expiry_rows():
    """One validator expires at the minimal passing count.

    Expiry (recordVotes, AmendmentTable.cpp:240-246) resets the record's
    timeout AND clears its up-votes, so the validator leaves BOTH the vote
    count and N (getVotes counts available only for records with a timeout,
    :266-284). Modelled here as v' = req-1 (supporter expires) or
    v' = req (non-supporter expires), with N' = N-1 in both cases.

    Returns a list of (n, branch, req, sup_expires_passes,
    nonsup_expires_passes_or_None).
    """
    rows = []
    for n in range(1, N_MAX + 1):
        for branch in ("pre", "post"):
            r = required(n, branch)
            sup = passes(r - 1, n - 1, branch)
            nonsup = passes(r, n - 1, branch) if r < n else None
            rows.append((n, branch, r, sup, nonsup))
    return rows


def midvote():
    lines = []
    lines.append("Mid-vote sensitivity — threshold recomputation when N changes")
    lines.append("")
    lines.append("Mechanism (AmendmentTable.cpp:343-357): the AmendmentSet is "
                 "built fresh at every doVoting call from the currently "
                 "counted trusted validations, so the threshold is recomputed "
                 "from the current N at every flag ledger. A vote count that "
                 "passed under the old N keeps the majority clock running only "
                 "if it still passes under the new N; otherwise doVoting "
                 "proposes tfLostMajority and, when that pseudo-transaction is "
                 "applied in a closed ledger, the on-ledger majority entry is "
                 "removed (Change.cpp:314-338, 374-379), resetting the two-week clock.")
    lines.append("")
    lines.append("Part A — N changes by -2..+2 (staying inside 0..35), evaluated "
                 "at the old minimal passing vote count, with an explicit "
                 "departing-supporter model:")
    lines.append("  Shrinkage: d validators leave the trusted set; s of them "
                 "were supporters (s ranges over every feasible value — the "
                 "departing non-supporters cannot exceed the non-supporters "
                 "that exist). New votes = old_req - s, new N = N - d.")
    lines.append("  Growth: a validators join and are heard not voting up on "
                 "this amendment (majority-hostile case); new votes = old_req, "
                 "new N = N + a. Before they are heard they do not count in N; "
                 "if they vote up, the majority trivially survives.")
    lines.append("  A tally outcome below is a local tally result: a lost tally "
                 "proposes tfLostMajority; the on-ledger entry is removed only "
                 "when that proposal is applied in a closed ledger. Quorum and "
                 "proposal-inclusion assumptions: the tally runs (validations "
                 ">= quorum at the flag ledger, RCLConsensus.cpp:371) and the "
                 "resulting pseudo-transaction is included in the agreed set.")
    lines.append("  N -> N'  branch  depart_sup  old_req new_votes new_req  "
                 "still pass?  clock")
    rows = part_a_rows()
    surv = {"pre": [0, 0], "post": [0, 0]}   # [keeps, resets]
    split = {"pre": {"shrink": [0, 0], "grow": [0, 0]},
             "post": {"shrink": [0, 0], "grow": [0, 0]}}
    # Departure composition splits (computed from the same rows, not prose):
    # sup_dep = shrinkage rows where at least one departing validator was a
    # supporter (s >= 1); nonsup = shrinkage rows where all departing
    # validators were non-supporters (s = 0).
    depsplit = {"pre": {"sup": [0, 0], "nonsup": [0, 0]},
                "post": {"sup": [0, 0], "nonsup": [0, 0]}}
    for (n, n2, branch, s, v2, still) in rows:
        surv[branch][0 if still else 1] += 1
        kind = "shrink" if n2 < n else "grow"
        split[branch][kind][0 if still else 1] += 1
        if n2 < n:
            key = "sup" if (s is not None and s >= 1) else "nonsup"
            depsplit[branch][key][0 if still else 1] += 1
        lines.append("%3d -> %2d  %-6s  %-10s  %7d %9d %7s  %-12s  %s"
                     % (n, n2, branch,
                        ("s=%d" % s) if s is not None else "-",
                        required(n, branch), v2,
                        fmt_req(required(n2, branch)),
                        "yes" if still else "no",
                        "keeps running" if still
                        else "RESETS (tfLostMajority)"))
    lines.append("")
    lines.append("Part A summary (realizable transitions evaluated: %d pre, "
                 "%d post):"
                 % (sum(surv["pre"]), sum(surv["post"])))
    for branch in ("pre", "post"):
        lines.append("- %s branch: clock keeps running in %d transitions, "
                     "resets in %d transitions "
                     "(shrinkage: %d keep / %d reset; growth: %d keep / %d reset)."
                     % (branch, surv[branch][0], surv[branch][1],
                        split[branch]["shrink"][0], split[branch]["shrink"][1],
                        split[branch]["grow"][0], split[branch]["grow"][1]))
    lines.append("- Shrinkage is not uniformly harmful, and the composition "
                 "of the departures decides it: when ALL departing "
                 "validators were non-supporters (s = 0) the majority "
                 "ALWAYS keeps running (%d/%d pre, %d/%d post — the falling "
                 "threshold more than compensates for the smaller N); when "
                 "at least one departing validator was a supporter "
                 "(s >= 1) the majority USUALLY STILL keeps running "
                 "(keeps %d / resets %d pre; keeps %d / resets %d post). "
                 "Resets happen only when enough supporters leave to drop "
                 "below the recomputed threshold. The outcome depends on "
                 "WHICH validators leave, not only on how many."
                 % (depsplit["pre"]["nonsup"][0],
                    sum(depsplit["pre"]["nonsup"]),
                    depsplit["post"]["nonsup"][0],
                    sum(depsplit["post"]["nonsup"]),
                    depsplit["pre"]["sup"][0], depsplit["pre"]["sup"][1],
                    depsplit["post"]["sup"][0], depsplit["post"]["sup"][1]))
    lines.append("- Growth is usually harmful at the minimal passing count: "
                 "new validators heard voting no raise N without raising the "
                 "vote count, so the old minimal count fails the recomputed "
                 "threshold in most cases.")
    lines.append("- The earlier constant-votes model (hold old votes, change "
                 "N) is the s = 0 slice of this model only. It also produced "
                 "12 impossible transitions (4 pre-fix, 8 post-fix) with old "
                 "votes greater than the new N; those are excluded here "
                 "because v' <= N' holds by construction for every row above.")
    lines.append("")
    lines.append("Part B — single-vote fragility at the minimal passing count "
                 "(fixed-N dissent):")
    lines.append("A supporter flips its vote to \"no\" while N is unchanged. "
                 "At the minimal passing vote count, losing ONE supporting "
                 "vote breaks the majority in BOTH branches at every N "
                 "(pre: votes >= threshold fails at threshold - 1; post: "
                 "votes > threshold fails at threshold). Slack exists only "
                 "above the minimum: at full support (all N validators "
                 "voting up) the slack is N - required votes. This is the "
                 "fixed-N case — it is NOT the expiry case (Part C), where "
                 "N shrinks together with the vote count.")
    lines.append("  N  req_pre slack_pre@full  req_post slack_post@full")
    for n in range(1, N_MAX + 1):
        rpre = required(n, "pre")
        rpost = required(n, "post")
        lines.append("%3d  %7d %13d  %8d %15d"
                     % (n, rpre, n - rpre, rpost, n - rpost))
    lines.append("")
    lines.append("Part C — 24h vote expiry (TrustedVotes::recordVotes, "
                 "AmendmentTable.cpp:172,240-246,266-284):")
    lines.append("Expiry is evaluated on a subsequent eligible recordVotes "
                 "call — inside doVoting at a flag ledger, when the quorum "
                 "gate passes — using strict closeTime > timeout, where "
                 "timeout = (the closeTime supplied to recordVotes) + 24h. "
                 "That supplied closeTime IS the close time of the voting "
                 "ledger F-1 whose validations carried the vote: doVoting "
                 "is passed lastClosedLedger->parentCloseTime() "
                 "(AmendmentTable.h:154-170), the last closed ledger here "
                 "is the flag ledger F, and a ledger's parentCloseTime is "
                 "its parent's close time (Ledger.h:128, parentCloseTime "
                 "== previous.closeTime; Ledger.cpp:306), so "
                 "parentCloseTime(F) = close(F-1). In short: timeout = "
                 "close(F-1) + 24h, assigned during the eligible call "
                 "that builds ledger F+1. The call's execution ledger "
                 "(F+1, being built) and the timestamp's ledger origin "
                 "(F-1) are different concepts — the timeout is stamped "
                 "from the sampled voting ledger, not from the ledger "
                 "being built. When a record expires, its timeout is "
                 "reset AND its up-votes are cleared, so the validator leaves "
                 "BOTH the vote count and N: getVotes increments available/N "
                 "only for a record with a timeout. Cached silence before "
                 "expiry has NO effect on the tally: the last recorded vote "
                 "still counts until the timeout is passed at an eligible "
                 "tally. There is therefore no absolute \"at most 24h\" "
                 "removal time independent of tally/quorum availability.")
    lines.append("At the minimal passing count, one validator expires "
                 "(N' = N - 1):")
    lines.append("  N  req_pre  sup-exp?  nonsup-exp?  req_post  sup-exp?  "
                 "nonsup-exp?")
    for n in range(1, N_MAX + 1):
        cells = {}
        for branch in ("pre", "post"):
            r = required(n, branch)
            cells[branch] = (r,
                             "keeps" if passes(r - 1, n - 1, branch) else "BREAKS",
                             ("keeps" if passes(r, n - 1, branch) else "BREAKS")
                             if r < n else "--")
        lines.append("%3d  %7d  %-9s  %-11s  %8d  %-9s  %-11s"
                     % (n, cells["pre"][0], cells["pre"][1], cells["pre"][2],
                        cells["post"][0], cells["post"][1], cells["post"][2]))
    lines.append("")
    lines.append("Part C summary:")
    lines.append("- One SUPPORTER expiring at the minimal passing count "
                 "BREAKS the majority pre-fix at N = 1, 2, 5, 10, 15, 20, "
                 "25, 30, 35 and keeps it everywhere else; post-fix it "
                 "BREAKS at N = 1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, "
                 "34 and keeps it everywhere else. Counterexample to the old "
                 "claim: post-fix N = 5, 4 of 5 passes; when one supporter "
                 "expires, 3 of 4 still passes (threshold 2, 3 > 2).")
    lines.append("- One NON-SUPPORTER expiring at the minimal passing count "
                 "NEVER breaks the majority in either branch at any N: the "
                 "falling threshold more than compensates for the smaller N.")
    lines.append("- At full support, expiry of any proper subset of "
                 "supporters leaves a unanimous remaining set (v' = N'), "
                 "which always passes in both branches; expiry of ALL "
                 "supporters leaves N' = 0, which never passes.")
    lines.append("- Expiry is therefore strictly less harmful than fixed-N "
                 "dissent at the same vote loss: dissent keeps N fixed while "
                 "expiry shrinks it. The Part B slack column counts "
                 "simultaneous fixed-N dissents tolerated at full support, "
                 "not expiries.")
    return "\n".join(lines) + "\n"


FLAG_INTERVAL_SECONDS = 15 * 60        # xrpl.org: flag ledgers "typically about
                                       # 15 minutes apart" (approximation, stated)
FLAG_LEDGER_INTERVAL = 256             # Ledger.h:426


def fmt_frac_seconds(fr):
    """Exact fraction of a second as 'num/den', or an integer string."""
    if fr.denominator == 1:
        return str(fr.numerator)
    return "%d/%d" % (fr.numerator, fr.denominator)


def close_time(seq, anchor_seq, anchor_time, per_ledger_seconds):
    """Close time of ledger `seq` under a synthetic fixed-cadence schedule.

    close(anchor_seq) = anchor_time; every ledger closes exactly
    per_ledger_seconds after the previous one. Exact rational
    arithmetic (fractions.Fraction) throughout — no floats.
    """
    return anchor_time + Fraction(seq - anchor_seq) * per_ledger_seconds


def first_deciding_flag(f, hold_seconds, per_ledger_seconds):
    """First flag ledger G whose parent closed at or after T0 + hold.

    Searches flag ledgers (seq % FLAG_LEDGER_INTERVAL == 0) in
    increasing order and returns (G, overshoot, prev_G, prev_shortfall),
    where overshoot = close(G-1) - (close(F) + hold) >= 0 and
    prev_shortfall = (close(F) + hold) - close(prev_G - 1) > 0. Also
    verifies the preceding flag ledger's parent closed BEFORE the
    deadline, so G is genuinely the first qualifying flag. This SOLVES
    the source inequality (AmendmentTable.cpp:918:
    (majorityTime + majorityTime_) <= closeTime, with closeTime =
    parentCloseTime(G) = close(G-1), AmendmentTable.h:154-170); it
    does not divide the hold by the flag spacing.
    """
    t0 = Fraction(0)  # close(F), the anchor
    deadline = t0 + hold_seconds
    k = f // FLAG_LEDGER_INTERVAL + 1
    while True:
        g = k * FLAG_LEDGER_INTERVAL
        parent_close = close_time(g - 1, f, t0, per_ledger_seconds)
        if parent_close >= deadline:
            prev = g - FLAG_LEDGER_INTERVAL
            prev_parent = close_time(prev - 1, f, t0, per_ledger_seconds)
            assert prev_parent < deadline, \
                "preceding flag parent must fail the deadline"
            return (g, parent_close - deadline, prev,
                    deadline - prev_parent)
        k += 1


def ledger_schedule(hold_seconds):
    """Ledger-indexed earliest-activation schedule (computed).

    Worked example with concrete ledger indices. Flag ledgers are
    seq 256*k; voting ledgers are seq 256*k - 1 (isVotingLedger:
    (seq + 1) % FLAG_LEDGER_INTERVAL == 0, Ledger.cpp:977). The
    example anchors F at seq 2560 (k = 10) so a previous voting ledger
    (2303) exists for the sampling-wait derivation.

    Origins: S (support onset), F-1 (voting-ledger sample), T0/F
    (flag ledger; majority-clock start), F+1 (tfGotMajority executes),
    D (hold deadline), G-1 (deciding flag ledger's parent), G
    (deciding flag ledger), G+1 (enable executes), G+2 (first governed
    ledger).

    Timestamp schedule (SYNTHETIC, exact): close(i) = (i - F) * 900/256 s,
    so flag ledgers are exactly 900 s apart and T0 = close(F) = 0 s.
    The schedule demonstrates the source inequality; it is not a
    measured cadence — the ~15 min flag spacing is the xrpl.org
    approximation, and the deciding flag G below is the result of
    SEARCHING that schedule for the first qualifying flag, not of
    dividing the hold by 900 s. Ledger closes are counted, not timed
    (the pack makes no per-ledger close-time claim).

    Returns (lines, facts); facts holds the computed indices and waits
    for reuse by the variant paragraph.
    """
    f = 10 * FLAG_LEDGER_INTERVAL
    f_minus_1 = f - 1
    f_plus_1 = f + 1
    prev_sample = f_minus_1 - FLAG_LEDGER_INTERVAL
    intervals = hold_seconds // FLAG_INTERVAL_SECONDS
    assert hold_seconds % FLAG_INTERVAL_SECONDS == 0
    assert hold_seconds == intervals * FLAG_INTERVAL_SECONDS
    assert f % FLAG_LEDGER_INTERVAL == 0
    assert (f_minus_1 + 1) % FLAG_LEDGER_INTERVAL == 0
    assert (prev_sample + 1) % FLAG_LEDGER_INTERVAL == 0
    # The deciding flag ledger, found by SEARCH: the first flag G with
    # close(G-1) >= T0 + hold, with the preceding flag's parent verified
    # to close before the deadline. Under the synthetic 900 s schedule
    # the search returns a single G (no early/late pair).
    per_ledger = Fraction(FLAG_INTERVAL_SECONDS, FLAG_LEDGER_INTERVAL)
    g, overshoot, g_prev, prev_shortfall = first_deciding_flag(
        f, hold_seconds, per_ledger)
    assert g % FLAG_LEDGER_INTERVAL == 0
    assert (g - f) // FLAG_LEDGER_INTERVAL == intervals + 1
    # Sensitivity: the same search under 899 s and 901 s flag spacings.
    # The deciding flag moves with the cadence; the overshoot stays
    # below one flag interval in every case.
    sensitivity = []
    for spacing in (899, 900, 901):
        gs, overs, _, _ = first_deciding_flag(
            f, hold_seconds, Fraction(spacing, FLAG_LEDGER_INTERVAL))
        sensitivity.append((spacing, gs, overs))
    hold_fmt = format(hold_seconds, ",")
    lines = []
    lines.append("Ledger-indexed schedule (computed — worked example, "
                 "flag ledger F = %d):" % f)
    lines.append("  Timestamp schedule (synthetic, exact): close(i) = "
                 "(i - %d) * 900/256 s, so flag ledgers are exactly 900 s "
                 "apart and T0 = close(F) = 0 s. The schedule demonstrates "
                 "the source inequality; it is not a measured cadence."
                 % f)
    lines.append("  origin   ledger seq   relative time                  event")
    lines.append("  S        —            -sampling wait                 "
                 "support first reaches the required count")
    lines.append("  F-1      %-10d S + sampling wait (at most ~900 s)   "
                 "voting ledger; validations carry the votes"
                 % f_minus_1)
    lines.append("  T0 / F   %-10d sample + 1 ledger close        "
                 "flag ledger; T0 = close(F)" % f)
    lines.append("  F+1      %-10d T0 + 1 ledger close            "
                 "tfGotMajority executes; majority recorded, stamp T0"
                 % f_plus_1)
    lines.append("  D        —            T0 + %s s               "
                 "hold deadline (T0 + hold)" % hold_fmt)
    lines.append("  G-1      %-10d D + %s s (computed)           "
                 "first parent close at/after D"
                 % (g - 1, fmt_frac_seconds(overshoot)))
    lines.append("  G        %-10d G-1 + 1 ledger close          "
                 "deciding flag ledger; doVoting proposes no-flag enable"
                 % g)
    lines.append("  G+1      %-10d G + 1 ledger close            "
                 "EnableAmendment executes; amendment enabled"
                 % (g + 1))
    lines.append("  G+2      %-10d G+1 + 1 ledger close          "
                 "first governed ledger (applies from G+2)"
                 % (g + 2))
    lines.append("  Search check: the preceding flag ledger %d FAILS the "
                 "test — close(%d) = D - %s s (%.2f s short) — so G = %d "
                 "is the FIRST qualifying flag ledger, found by searching "
                 "flag ledgers in increasing order for close(G-1) >= D, "
                 "not by dividing the hold by 900 s."
                 % (g_prev, g_prev - 1, fmt_frac_seconds(prev_shortfall),
                    float(prev_shortfall), g))
    lines.append("  Evaluation overshoot in this schedule: %s s = %.2f s. "
                 "Over possible alignments the overshoot is bounded by "
                 "one flag interval (~900 s): consecutive flag-parent "
                 "closes are ~one interval apart, so the first parent "
                 "close at/after D overshoots D by at most that spacing."
                 % (fmt_frac_seconds(overshoot), float(overshoot)))
    lines.append("  Sensitivity (same search, different flag spacings): "
                 + "; ".join(
                     "%d s -> first G = %d, overshoot %s s (%.2f s)"
                     % (sp, gs, fmt_frac_seconds(ov), float(ov))
                     for (sp, gs, ov) in sensitivity)
                 + ". The deciding flag moves with the cadence; the "
                 "overshoot stays below one flag interval.")
    lines.append("  Sampling wait (S -> F-1 sample): S falls somewhere in "
                 "a flag interval, so the wait to the next voting-ledger "
                 "sample is at most one flag interval (~900 s); for S just "
                 "after a sample it approaches a full interval. The "
                 "sampling wait and the evaluation overshoot are each "
                 "bounded separately ([0, 900 s) each), so their sum is in "
                 "[0, 1800 s) = [0, ~30 min). No independence between them "
                 "is claimed or needed for that bound: the sum of two "
                 "separately bounded quantities is bounded by the sum of "
                 "the bounds regardless of dependence. (In a fixed periodic "
                 "cadence, fixed hold and F determine the evaluation phase; "
                 "changing S within the preceding sample interval changes "
                 "the sampling wait but not that phase.)")
    lines.append("  Totals (this schedule; continuous support):")
    lines.append("    from T0: hold + evaluation wait + 2 ledger closes "
                 "(G, G+1) = %s s + %s s in this schedule (at most ~900 s "
                 "over alignments) + 2 closes"
                 % (hold_fmt, fmt_frac_seconds(overshoot)))
    lines.append("    from S:  hold + sampling wait + evaluation wait + 3 "
                 "ledger closes (F, G, G+1) = %s s + 0..~1,800 s + 3 closes"
                 % hold_fmt)
    lines.append("  The third close from S is F itself: T0 = close(F) is "
                 "one ledger close after the F-1 sample, so the "
                 "S-anchored total counts F, G and G+1, while the "
                 "T0-anchored total counts only G and G+1 (F has already "
                 "closed at T0). The F+1 close (tfGotMajority executes) "
                 "falls inside the hold and adds nothing; the G+2 close "
                 "is not counted — the amendment applies from G+2 once "
                 "the enable has executed in G+1.")
    lines.append("  Conditions: this envelope holds only if (initial "
                 "recording) support is sampled at the first voting "
                 "ledger and tallied at the first eligible flag-ledger "
                 "round (quorum met), the resulting tfGotMajority "
                 "pseudo-transaction is included in the agreed set and "
                 "applied in F+1, and no intervening tfLostMajority is "
                 "applied; and (deciding round) the quorum gate is met at "
                 "the deciding flag-ledger round and the no-flag enable "
                 "pseudo-transaction is included in the agreed set and "
                 "applied in G+1. Without the initial recording, S can "
                 "precede T0 by arbitrarily many rounds. A skipped round "
                 "delays the decision to the next eligible round, so no "
                 "bound holds under skipped rounds.")
    facts = {"f": f, "f_minus_1": f_minus_1, "f_plus_1": f_plus_1,
             "intervals": intervals, "g": g, "overshoot": overshoot,
             "g_prev": g_prev, "prev_shortfall": prev_shortfall,
             "sensitivity": sensitivity}
    return lines, facts


def timeline():
    lines = []
    lines.append("Activation timeline model — earliest activation under continuous support")
    lines.append("")
    lines.append("Mechanism (verified against pinned source):")
    lines.append("- Votes are attached to validations at voting ledgers: a "
                 "validator's validation for ledger F-1 ((seq + 1) % "
                 "FLAG_LEDGER_INTERVAL == 0, Ledger.cpp:977) carries its "
                 "amendment votes (RCLConsensus.cpp:898-915; "
                 "doValidation, AmendmentTable.cpp:813-838).")
    lines.append("- Tally at flag ledgers only: when the previous ledger was "
                 "a flag ledger F and the negative-UNL-filtered trusted "
                 "validations for F's parent are >= quorum, doVoting runs "
                 "(RCLConsensus.cpp:364-375, gate :371). recordVotes runs "
                 "inside doVoting (AmendmentTable.cpp:861); the AmendmentSet "
                 "is then built fresh from the cached records (getVotes, "
                 ":266-284; AmendmentSet ctor, :343-357). Two different "
                 "counts: the quorum gate uses the CURRENT filtered "
                 "validation-set size, while the threshold uses N = cached "
                 "records with a live timeout (which may include votes up to "
                 "24h old).")
    lines.append("- Majority start: when validators hold a majority but the "
                 "ledger does not, doVoting proposes tfGotMajority for "
                 "ledger F+1; when that pseudo-transaction executes, "
                 "Change::applyAmendment records the majority with "
                 "sfCloseTime = the parent ledger close time, i.e. close(F) "
                 "(Change.cpp:340-347). That timestamp T0 = close(F) is the "
                 "majority-clock start — NOT the close of the executing "
                 "ledger F+1.")
    lines.append("- Hold: at a later flag ledger G, doVoting (building G+1) "
                 "is passed closeTime = parentCloseTime(G) = close(G-1) "
                 "(AmendmentTable.h:154-170) and enables when "
                 "(majorityTime + majorityTime_) <= close(G-1) "
                 "(AmendmentTable.cpp:918). The enable decision therefore "
                 "lands on the first flag ledger G whose parent closed at or "
                 "after T0 + hold.")
    lines.append("- Enablement: the no-flag EnableAmendment pseudo-transaction "
                 "is proposed for ledger G+1 and executes when G+1 closes; "
                 "the amendment applies to transactions from ledger G+2 "
                 "(xrpl.org amendments doc: Flag Ledger +1 / +2).")
    lines.append("- Flag-ledger spacing: xrpl.org states flag ledgers are "
                 "\"typically about 15 minutes apart\". This model uses 15 minutes "
                 "as the flag interval and labels it an APPROXIMATION from the docs, "
                 "not a measured value; the two-week hold itself is exact (code).")
    lines.append("")
    sched_lines, _sched_facts = ledger_schedule(HOLD_SECONDS)
    lines.extend(sched_lines)
    lines.append("")
    lines.append("Earliest-activation arithmetic (continuous support, default 2-week hold):")
    lines.append("  Anchored at T0 (close of the first flag ledger whose "
                 "parent's validations show majority):")
    lines.append("    total = 14 days + (wait for the deciding flag ledger: "
                 "close(G-1) overshoots T0 + 14d by 0..~1 flag interval, "
                 "~0..15 min) + 2 ledger closes (G and G+1; applies from G+2)")
    lines.append("          = 1,209,600 s + 0..~900 s + 2 closes")
    lines.append("  Anchored at support onset S (the moment support first "
                 "reaches the required count): add the sampling wait — the "
                 "support must be present in the validations for the voting "
                 "ledger F-1, up to ~1 flag interval before T0 — plus the "
                 "one ledger close F-1 -> F (T0 = close(F)):")
    lines.append("    total = 14 days + 0..~30 min (two flag-interval waits: "
                 "sampling + evaluation, each at most ~one flag interval) "
                 "+ 3 ledger closes (F, G, G+1; applies from G+2)")
    lines.append("  flag ledgers inside the hold: 1,209,600 / 900 = 1344 flag ledgers")
    lines.append("  (the 1344 figure and the minute conversions inherit the "
                 "~15-minute approximation; the 14-day hold is exact code).")
    lines.append("")
    scenarios = [(5, "small test network"), (20, "medium network"),
                 (35, "large network")]
    for (n, label) in scenarios:
        rpre = required(n, "pre")
        rpost = required(n, "post")
        lines.append("Scenario %s — N = %d (%s):" % (label.split()[0].upper(), n, label))
        lines.append("  required votes: pre-fix %d of %d (%.1f%%), post-fix %d of %d (%.1f%%)"
                     % (rpre, n, 100.0 * rpre / n, rpost, n, 100.0 * rpost / n))
        lines.append("  S:            support first reaches the required count.")
        lines.append("  S .. T0:      support is sampled in the validations for "
                     "the next voting ledger F-1; the majority is recorded "
                     "with T0 = close(F) when the tfGotMajority "
                     "pseudo-transaction executes in ledger F+1.")
        lines.append("  T0 .. T0+14d: support must hold at every flag-ledger "
                     "tally; a tally below the required count proposes "
                     "tfLostMajority and, when applied, the on-ledger majority "
                     "entry is removed and the clock restarts from zero at "
                     "the next passing tally.")
        lines.append("  T0+14d:       first flag ledger G whose parent G-1 closed "
                     "at or after T0 + 14d decides enablement.")
        lines.append("  G+1:          EnableAmendment pseudo-transaction (no flags) "
                     "executes; amendment added to the enabled set.")
        lines.append("  G+2:          amendment applies to transactions.")
        lines.append("  earliest total from T0: 14 days + 0..~15 min + 2 ledger closes.")
        lines.append("  earliest total from S:  14 days + 0..~30 min + 3 ledger closes (F, G, G+1).")
        lines.append("")
    lines.append("Scenario fragility notes (fixed-N dissent vs expiry — see "
                 "midvote_sensitivity.txt Parts B and C):")
    lines.append("  N = 5:  at the minimal count, one supporter FLIPPING to no "
                 "breaks the majority in both branches (pre: 3-1 = 2 < 3; "
                 "post: 4-1 = 3, and 3 is not > threshold 3). One supporter "
                 "EXPIRING breaks it pre-fix (2 of 4, threshold 3) but NOT "
                 "post-fix (3 of 4 still passes, threshold 2).")
    lines.append("  N = 20: one supporter flipping to no breaks the majority "
                 "in both branches at the minimal count. One supporter "
                 "expiring breaks it pre-fix (14 of 19, threshold 15) but "
                 "NOT post-fix (13 of 19 still passes, threshold 12).")
    lines.append("  N = 35: one supporter flipping to no breaks the majority "
                 "in both branches at the minimal count. One supporter "
                 "expiring breaks it pre-fix (26 of 34, threshold 27) but "
                 "NOT post-fix (23 of 34 still passes, threshold 22).")
    lines.append("")
    lines.append("Variant — minimum configured hold (15 minutes, Config.cpp:895):")
    _min_sched, _min_facts = ledger_schedule(HOLD_MIN_SECONDS)
    lines.append("  With [amendment_majority_time] set to 15 minutes, the same "
                 "sequence collapses to T0 + 900 s + %s s evaluation "
                 "overshoot in the worked schedule (at most ~900 s over "
                 "alignments) + 2 ledger closes, or from support onset S: "
                 "15 min + 0..~30 min + 3 ledger closes (F, G, G+1). The "
                 "deciding flag ledger is %d flag intervals after F "
                 "(G = %d in the worked schedule; the preceding flag, %d, "
                 "fails: its parent closed %s s before the deadline). The "
                 "hold floor is a node-local configuration: different nodes "
                 "may hold different values, and the model does not assert "
                 "any network-wide value."
                 % (fmt_frac_seconds(_min_facts["overshoot"]),
                    (_min_facts["g"] - _min_facts["f"])
                    // FLAG_LEDGER_INTERVAL,
                    _min_facts["g"], _min_facts["g_prev"],
                    fmt_frac_seconds(_min_facts["prev_shortfall"])))
    lines.append("")
    lines.append("Branch-determination procedure (how to tell which branch is live "
                 "on a network, without asserting the answer):")
    lines.append("  1. Read the network's enabled-amendments set (ledger entry "
                 "Amendments / the `feature` admin method) and check whether "
                 "fixAmendmentMajorityCalc is enabled. Enabled => post-fix branch "
                 "(threshold 67/100, strict >); not enabled => pre-fix branch "
                 "(threshold 204/256, >=).")
    lines.append("  2. Cross-check against observed behaviour: at a flag ledger, "
                 "compare the counted votes for a known amendment against the "
                 "two candidate thresholds; the branch whose rule matches the "
                 "emitted tfGotMajority / tfLostMajority outcome is the live one.")
    lines.append("  3. Do NOT infer the branch from the \"80%\" documentation "
                 "phrasing: the docs describe the pre-fix rule as \"more than "
                 "80%\", which matches neither branch exactly (see "
                 "amendment-activation-report.md).")
    lines.append("")
    lines.append("Assumptions (labelled, not measured):")
    lines.append("- Flag-ledger spacing ~15 minutes (xrpl.org wording). All "
                 "calendar conversions of flag-ledger counts inherit this "
                 "approximation; the 14-day hold itself is exact.")
    lines.append("- Quorum is met at every flag ledger in the scenarios; "
                 "the initial tfGotMajority pseudo-transaction is included "
                 "in the agreed set and applied in F+1, no intervening "
                 "tfLostMajority is applied, and the no-flag enable "
                 "pseudo-transaction is included in the agreed set and "
                 "applied in G+1 (if validations < quorum, doVoting does "
                 "not run and no majority can be recorded that round — see "
                 "failure-modes.md). A skipped round leaves the on-ledger "
                 "majority timestamp unchanged; wall-clock time keeps "
                 "passing, so enablement can occur at the first eligible "
                 "round after the deadline. The earliest-activation envelope "
                 "above is conditional on all of these assumptions: under "
                 "skipped rounds, or if either pseudo-transaction is not "
                 "included or applied, activation is delayed and no bound "
                 "holds. Without the initial recording, support onset S can "
                 "precede T0 by arbitrarily many rounds.")
    lines.append("- Validator set and votes are constant during the hold in "
                 "the earliest-activation path; any change is covered by "
                 "midvote_sensitivity.txt and failure-modes.md.")
    return "\n".join(lines) + "\n"


def edge_cases():
    lines = []
    lines.append("Edge cases and explicit unknowns")
    lines.append("")
    lines.append("E-1  N = 0 (no trusted validations counted).")
    lines.append("     computeThreshold returns 1 in both branches, but "
                 "passes() can never return true: the votes map is empty, so "
                 "the lookup fails (AmendmentTable.cpp:360-365: votes_.find "
                 "then the votes_.end() check at :364-365). In addition, "
                 "doVoting is gated on validations >= quorum "
                 "(RCLConsensus.cpp:371), so no vote is tallied at all. "
                 "REQUIRED: none can pass. Status: verified from pinned code.")
    lines.append("")
    lines.append("E-2  N = 1 (single trusted validator).")
    lines.append("     Both branches require 1 of 1 (100%). The one-validator "
                 "exception (AmendmentTable.cpp:372-374: "
                 "trustedValidations_ == 1 => >=) makes the fixed branch "
                 "identical to the legacy branch here. A lone validator can "
                 "enable an amendment unilaterally after the hold. "
                 "Status: verified from pinned code.")
    lines.append("")
    lines.append("E-3  Quorum gate (validations < quorum).")
    lines.append("     doVoting runs only if the negative-UNL-filtered trusted "
                 "validations for the flag ledger's parent meet quorum "
                 "(RCLConsensus.cpp:364-375, gate :371). The quorum value "
                 "comes from ValidatorList::calculateQuorum "
                 "(ValidatorList.cpp:1845-1935), in order: (1) an explicitly "
                 "configured minimum quorum — the --quorum command-line "
                 "option (Main.cpp:373-375, \"Override the minimum validation "
                 "quorum\"), wired via config VALIDATION_QUORUM "
                 "(Config.h:208; Application.cpp:432-438) — is returned first "
                 "(:1851-1856); (2) if too many configured publisher lists "
                 "are unavailable, quorum is disabled by returning "
                 "size_t::max() (:1859-1895); (3) otherwise the DEFAULT "
                 "calculated branch applies: max(ceil(effectiveUnlSize * "
                 "0.67), ceil(unlSize * 0.6)) (:1930-1934), with a code "
                 "comment (:1898-1900) stating the original XRPL uses 80% "
                 "but this fork uses 67% for devnet/testnet and that mainnet "
                 "should revert to 80%. The 67%/60% figures are therefore "
                 "the default calculated branch only — not an unconditional "
                 "quorum rule. The quorum value is network- and "
                 "configuration-dependent; the simulator does not compute "
                 "it. Status: verified from pinned code; the live-network "
                 "quorum value is NOT determined here.")
    lines.append("")
    lines.append("E-4  Vote expiry (24h silence).")
    lines.append("     A trusted validator unheard from for 24h has its "
                 "recorded votes cleared AND its record removed from N: "
                 "recordVotes resets the record's timeout and clears its "
                 "up-votes (AmendmentTable.cpp:240-246; expiresAfter = 24h "
                 "at :172), and getVotes counts a validator in available/N "
                 "only if its record has a timeout (:266-284). The timeout "
                 "is close(F-1) + 24h: the closeTime supplied to "
                 "recordVotes is the tallying flag ledger F's "
                 "parentCloseTime, i.e. close of the voting ledger F-1 "
                 "(AmendmentTable.h:154-170; Ledger.h:128; Ledger.cpp:306), "
                 "assigned during the eligible call building F+1. Expiry is "
                 "evaluated only on a subsequent eligible recordVotes call "
                 "(inside doVoting at a flag ledger, quorum gate met) using "
                 "strict closeTime > timeout — there is no absolute \"at most "
                 "24h\" removal time independent of tally/quorum availability. "
                 "Cached silence before expiry has no effect on the tally. "
                 "At the minimal passing count, one supporter expiring breaks "
                 "the majority pre-fix at N = 1, 2, 5, 10, 15, 20, 25, 30, "
                 "35 and post-fix at N = 1, 4, 7, 10, 13, 16, 19, 22, 25, "
                 "28, 31, 34, and keeps it everywhere else; one "
                 "non-supporter expiring never breaks it in either branch "
                 "(see midvote_sensitivity.txt Part C). A validator removed "
                 "from the trusted set loses its record immediately "
                 "(trustChanged, AmendmentTable.cpp:120-145). Status: verified "
                 "from pinned code.")
    lines.append("")
    lines.append("E-5  Configurable hold (minimum 15 minutes).")
    lines.append("     [amendment_majority_time] accepts minutes/hours/days/weeks "
                 "(Config.cpp:872-897); values below 15 minutes are rejected. "
                 "The hold is node-local configuration, so different nodes may "
                 "enforce different holds. The default hold is exactly two "
                 "weeks only under the stated default configuration. Status: "
                 "verified from pinned code.")
    lines.append("")
    lines.append("E-6  Unsupported-amendment warning (firstUnsupportedExpected_).")
    lines.append("     When an amendment this node does not support reaches "
                 "majority, the node logs \"Upgrade before <majorityTime + "
                 "majorityTime_> to prevent your server from becoming amendment "
                 "blocked\" (LedgerMaster.cpp:315-340; doValidatedLedger, "
                 "AmendmentTable.cpp:955-989). The date shown is the earliest "
                 "unsupported majority time plus the hold — a predicted "
                 "deadline, not a guarantee of network-wide activation (which "
                 "still depends on support, quorum, and consensus). Status: "
                 "verified from pinned code.")
    lines.append("")
    lines.append("E-7  Which branch is live on a given network.")
    lines.append("     NOT determined. The pack documents the procedure to "
                 "determine it (timeline-model.md) and does not assert an "
                 "answer for any network.")
    lines.append("")
    lines.append("E-8  Ledger-close cadence.")
    lines.append("     NOT measured. The timeline model converts flag-ledger "
                 "counts to wall clock only via the xrpl.org statement that "
                 "flag ledgers are \"typically about 15 minutes apart\" (an "
                 "approximation). No per-ledger close-time claim is made.")
    return "\n".join(lines) + "\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default="scripts/outputs",
                    help="output directory (default: scripts/outputs)")
    args = ap.parse_args()

    outdir = args.out
    os.makedirs(outdir, exist_ok=True)

    files = {
        "threshold_table.txt": table(),
        "disagreement.txt": disagreement(),
        "midvote_sensitivity.txt": midvote(),
        "timeline_scenarios.txt": timeline(),
        "edge_cases.txt": edge_cases(),
    }

    # Internal consistency checks: the simulator must agree with itself.
    assert compute_threshold(0, "pre") == 1
    assert compute_threshold(0, "post") == 1
    assert required(0, "pre") is None and required(0, "post") is None
    assert required(1, "pre") == 1 and required(1, "post") == 1
    assert compute_threshold(35, "pre") == 27
    assert compute_threshold(35, "post") == 23
    assert required(35, "pre") == 27 and required(35, "post") == 24
    assert required(2, "pre") == 1 and required(2, "post") == 2
    assert not passes(0, 5, "pre") and passes(3, 5, "pre")
    assert not passes(3, 5, "post") and passes(4, 5, "post")
    # "80%" is exact at exactly one population in N = 1..35: N = 5 post-fix.
    assert required(5, "post") == 4 and 100.0 * 4 / 5 == 80.0
    assert required(6, "post") == 5  # 83.3%: post-fix can exceed 80%
    assert required(1, "pre") == 1 and required(1, "post") == 1  # 100% at N=1
    # Disagreement gaps span 1..4 votes; largest gap 4 at N = 34.
    gaps = [abs(required(n, "pre") - required(n, "post"))
            for n in range(1, N_MAX + 1)
            if required(n, "pre") != required(n, "post")]
    assert min(gaps) == 1 and max(gaps) == 4
    assert required(13, "pre") - required(13, "post") == 1
    # Part A realizable-transition totals (explicit departing-supporter model).
    rows_a = part_a_rows()
    for branch, (tot, keeps) in (("pre", (234, 151)), ("post", (229, 138))):
        br = [r for r in rows_a if r[2] == branch]
        assert len(br) == tot, (branch, len(br))
        assert sum(1 for r in br if r[5]) == keeps, (branch, keeps)
        assert all(0 <= r[4] <= r[1] for r in br)  # no impossible population
    # Departure-composition splits: supporter departures usually KEEP the
    # majority; non-supporter-only departures ALWAYS keep it.
    for branch, (sup_tot, sup_keep, ns_tot, ns_keep) in (
            ("pre", (102, 78, 65, 65)), ("post", (101, 66, 61, 61))):
        br = [r for r in rows_a if r[2] == branch and r[1] < r[0]]
        sup = [r for r in br if r[3] is not None and r[3] >= 1]
        ns = [r for r in br if r[3] == 0]
        assert len(sup) == sup_tot and sum(1 for r in sup if r[5]) == sup_keep
        assert len(ns) == ns_tot and sum(1 for r in ns if r[5]) == ns_keep
    # The 67.6%..77.8% post-fix range is scoped to the N = 7..35 table:
    # outside it the range does not hold (N = 40 needs 27 votes, 67.5%).
    assert required(40, "post") == 27 and abs(100.0 * 27 / 40 - 67.5) < 1e-9
    # Ledger-indexed schedule facts (default hold and minimum hold).
    # The solver SEARCHES for the first qualifying flag G; the values
    # below are regression checks on the search result, verified
    # independently by exact-rational arithmetic.
    for hold, intervals, g_expected in (
            (HOLD_SECONDS, 1344, 346880),
            (HOLD_MIN_SECONDS, 1, 3072)):
        _lines, facts = ledger_schedule(hold)
        assert facts["intervals"] == intervals
        assert facts["f"] == 2560 and facts["f_minus_1"] == 2559
        assert facts["g"] == g_expected, (hold, facts["g"])
        assert facts["overshoot"] == Fraction(57375, 64), \
            (hold, facts["overshoot"])
        assert facts["g_prev"] == g_expected - FLAG_LEDGER_INTERVAL
        assert facts["prev_shortfall"] == Fraction(225, 64)
    # Sensitivity: the same search under 899 s / 901 s flag spacings moves
    # the deciding flag; the overshoot stays below one flag interval.
    for spacing, g_expected, over_expected in (
            (899, 347136, Fraction(115325, 256)),
            (900, 346880, Fraction(57375, 64)),
            (901, 346368, Fraction(112507, 256))):
        gs, overs, _, _ = first_deciding_flag(
            2560, HOLD_SECONDS, Fraction(spacing, FLAG_LEDGER_INTERVAL))
        assert gs == g_expected and overs == over_expected, \
            (spacing, gs, overs)
    # Part C expiry break sets at the minimal passing count.
    rows_c = expiry_rows()
    pre_break = sorted(n for (n, b, r, s, ns) in rows_c
                       if b == "pre" and not s)
    post_break = sorted(n for (n, b, r, s, ns) in rows_c
                        if b == "post" and not s)
    assert pre_break == [1, 2, 5, 10, 15, 20, 25, 30, 35]
    assert post_break == [1, 4, 7, 10, 13, 16, 19, 22, 25, 28, 31, 34]
    assert all(ns is not False for (n, b, r, s, ns) in rows_c
               if ns is not None)  # non-supporter expiry never breaks
    # Expiry of any proper subset at full support always passes.
    for branch in ("pre", "post"):
        for n in range(1, N_MAX + 1):
            for k in range(1, n):
                assert passes(n - k, n - k, branch), (branch, n, k)

    import hashlib
    for name, text in files.items():
        path = os.path.join(outdir, name)
        write(path, text)
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        print("%s: sha256 %s (%d bytes)"
              % (name, digest, len(text.encode("utf-8"))))
    print("threshold_sim: wrote %d deterministic outputs to %s"
          % (len(files), os.path.relpath(outdir)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
