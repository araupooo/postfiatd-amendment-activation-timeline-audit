#!/bin/sh
# run_all.sh — run the amendment threshold simulator and verify digests.
#
#   sh scripts/run_all.sh [--verify-digests] [--update-digests]
#
# Default mode: run threshold_sim.py (writes the five deterministic outputs
# to scripts/outputs/ in place) and print their full SHA-256 values.
#
# --verify-digests: FIRST verify the committed output bytes in
# scripts/outputs/ against the committed scripts/outputs/SHA256SUMS
# manifest — before any regeneration, so a tampered committed file is
# rejected rather than silently healed. THEN regenerate the outputs into
# a temporary directory and verify those fresh bytes against the same
# manifest (the manifest is fixed: this mode never regenerates it). A
# mismatch at either step fails the run. A negative test then proves a
# tampered output fails verification (a copy with one byte changed must
# NOT match the manifest).
#
# --update-digests: regenerate the outputs in place, then regenerate the
# manifest from the freshly produced outputs. Use only when the simulator
# itself changed intentionally; never during verification.
#
# The run ID is UTC date + PID (e.g. 20261212T020000Z-12345). It is printed in
# the transcript only; no run ID, timestamp, or absolute path is written into
# the deterministic outputs, so they are byte-identical across runs.
#
# Exit 0 on success; non-zero on any failure.
set -eu

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
SCRIPTS="$ROOT/scripts"
OUT="$SCRIPTS/outputs"
MANIFEST="$OUT/SHA256SUMS"
RUN_ID="$(date -u +%Y%m%dT%H%M%SZ)-$$"

MODE="run"
for arg in "$@"; do
    case "$arg" in
        --verify-digests) MODE="verify" ;;
        --update-digests) MODE="update" ;;
        *) echo "run_all: unknown argument: $arg" >&2; exit 2 ;;
    esac
done

echo "run_all: run_id $RUN_ID"
echo "run_all: mode $MODE"

command -v python3 >/dev/null 2>&1 || {
    echo "run_all: python3 not found" >&2; exit 1; }
python3 --version

if [ ! -f "$MANIFEST" ]; then
    echo "run_all: manifest $MANIFEST missing" >&2; exit 1; fi

case "$MODE" in
    update)
        echo "run_all: running threshold simulator"
        python3 "$SCRIPTS/threshold_sim.py" --out "$OUT"
        echo "run_all: deterministic outputs"
        (cd "$OUT" && sha256sum threshold_table.txt disagreement.txt \
            midvote_sensitivity.txt timeline_scenarios.txt edge_cases.txt)
        echo "run_all: regenerating manifest $MANIFEST"
        (cd "$OUT" && sha256sum threshold_table.txt disagreement.txt \
            midvote_sensitivity.txt timeline_scenarios.txt edge_cases.txt \
            > SHA256SUMS)
        echo "run_all: manifest updated (do not use during verification)"
        ;;
    verify)
        echo "run_all: verifying COMMITTED output bytes against the manifest (before any regeneration)"
        (cd "$OUT" && sha256sum -c "$MANIFEST")
        echo "run_all: committed digests OK"
        echo "run_all: regenerating fresh outputs into a temporary directory"
        TMPD="$(mktemp -d)"
        trap 'rm -rf "$TMPD"' EXIT INT TERM
        python3 "$SCRIPTS/threshold_sim.py" --out "$TMPD/out" >/dev/null
        echo "run_all: verifying FRESH output digests against the manifest"
        (cd "$TMPD/out" && sha256sum -c "$MANIFEST")
        echo "run_all: fresh digests OK"
        echo "run_all: deterministic outputs"
        (cd "$TMPD/out" && sha256sum threshold_table.txt disagreement.txt \
            midvote_sensitivity.txt timeline_scenarios.txt edge_cases.txt)
        echo "run_all: negative tamper test"
        NTMPD="$(mktemp -d)"
        cp "$TMPD/out/threshold_table.txt" "$TMPD/out/disagreement.txt" \
            "$TMPD/out/midvote_sensitivity.txt" \
            "$TMPD/out/timeline_scenarios.txt" \
            "$TMPD/out/edge_cases.txt" "$NTMPD/"
        cp "$MANIFEST" "$NTMPD/SHA256SUMS"
        printf 'X' >> "$NTMPD/threshold_table.txt"
        if (cd "$NTMPD" && sha256sum -c SHA256SUMS >/dev/null 2>&1); then
            echo "run_all: ERROR: tampered output passed verification" >&2
            rm -rf "$NTMPD"
            exit 1
        fi
        rm -rf "$NTMPD"
        echo "run_all: negative test OK (tampered threshold_table.txt fails verification)"
        ;;
    *)
        echo "run_all: running threshold simulator"
        python3 "$SCRIPTS/threshold_sim.py" --out "$OUT"
        echo "run_all: deterministic outputs"
        (cd "$OUT" && sha256sum threshold_table.txt disagreement.txt \
            midvote_sensitivity.txt timeline_scenarios.txt edge_cases.txt)
        echo "run_all: outputs written (no digest verification in run mode)"
        ;;
esac

echo "run_all: ALL CHECKS PASSED"
