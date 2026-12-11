# Fresh-Clone Reproduction

Reproduce the pack's deterministic outputs from a clean checkout, without
trusting any committed output file.

## Prerequisites

- `git`, `python3` (3.8 or newer; standard library only — no packages),
  `sha256sum`, a POSIX shell.
- No network access is needed after cloning, except to fetch the postfiatd
  source for line verification (step 4, optional).

## 1. Clone the published repository

The publication repository URL and immutable pack commit are **publication
prerequisites** — they do not exist yet at the time this file was written,
and no commit hash has been invented here. Fill them in when the
repository is published:

```
# Repository URL: <REPO>   (to be filled on publication)
# Pack commit:    <COMMIT> (to be filled on publication)
git clone <REPO> amendment-activation-pack
cd amendment-activation-pack
git checkout <COMMIT>
git status   # must be clean
```

## 2. Run the simulator

```
sh scripts/run_all.sh --verify-digests
```

Expected: exit code 0 and the final line `run_all: ALL CHECKS PASSED`.
The script:

1. verifies the committed output bytes in `scripts/outputs/` against the
   committed `scripts/outputs/SHA256SUMS` manifest — before any
   regeneration, so a tampered committed file fails here rather than being
   silently healed;
2. regenerates the outputs a second time into a temporary directory and
   verifies each digest against the committed manifest (the manifest
   itself is never regenerated during verification);
3. runs a negative tamper test: a copy of an output with one byte appended
   must fail digest verification.

## 3. Check the digests match the published values

The subshell below keeps the working directory at the repository root for
step 4:

```
(cd scripts/outputs && sha256sum -c SHA256SUMS)
```

Expected: all five files `OK`. The committed digests are:

| File | SHA-256 |
|---|---|
| `threshold_table.txt` | `e42d8345616822b804d920d6af02b071d2ab73bc41de08db99e26e8fd1b9d068` |
| `disagreement.txt` | `2d3e72257418cb83bf4aefb0bded812a840c76d291286a3a3ec46c211bc75eaa` |
| `midvote_sensitivity.txt` | `b05f547c946d0f7f05c54bd989752d92b4f80a3a570da8821abbd02e083964e5` |
| `timeline_scenarios.txt` | `e036c705d3534a7fb0646d2f677e59d0823d98e77fcc5df34b59e1bf4ff4d1e3` |
| `edge_cases.txt` | `714702e5b53bf052955e8b2bcf1242cecb39d826acea34d3eab62dc26d16ec29` |

The two neutral-path reference runs are committed as
`run_all_run1.log` (run_id `20261211T202526Z-10742`) and
`run_all_run2.log` (run_id `20261211T202526Z-10759`); both exit 0 and
produce exactly the digests above. `two-run-comparison.txt` records the
comparison: the transcripts differ only in the run-id line.

## 4. (Optional) Verify the cited source lines

```
git clone https://github.com/postfiatorg/postfiatd.git postfiatd-0085a1f
cd postfiatd-0085a1f
git checkout 0085a1ff885d6a446369cf73a4430f75af22be55
git rev-parse HEAD   # must print 0085a1ff885d6a446369cf73a4430f75af22be55
grep -n "preFixAmendmentMajorityCalcThreshold;\|postFixAmendmentMajorityCalcThreshold;\|defaultAmendmentMajorityTime" include/xrpl/protocol/SystemParameters.h
# expected: lines 83, 85, 88
grep -n "computeThreshold\|slightly less than 80%\|trustedValidations_ == 1" src/xrpld/app/misc/detail/AmendmentTable.cpp
# expected: computeThreshold at 325-341; the comment at 367-371; the exception at 372-374
```

## 5. (Optional) Reproduce the CI run

The repository's GitHub Actions workflow (`.github/workflows/ci.yml`)
runs the same `run_all.sh --verify-digests` step on every push and pull
request, plus a pages deployment job. A green CI run on the published
commit is the independent check that the committed outputs reproduce
from a clean environment.
