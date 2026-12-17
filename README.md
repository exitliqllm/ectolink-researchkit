# EctoLink ResearchKit

**0.1.0rc2 review candidate.** Targets Python 3.11–3.13; final release acceptance is pending.

A single installation for six independently maintained EctoLink tools, with one command namespace, an installed-version diagnostic and a combined bounded CSV comparison. No duplicated implementations of the six tools; six exact EctoLink dependencies and no additional runtime dependencies.

## Install and start

For a reviewed source checkout, use a fresh Python 3.11–3.13 virtual environment. Install the six published dependencies with `python -m pip install --require-hashes --only-binary=:all: -r dependencies.txt`, then install the checkout with `python -m pip install --no-deps .`. After this release is published, the exact version can also be installed from PyPI. For offline review, install all seven hash-verified wheels from a local directory.

```sh
researchkit doctor
researchkit dataguard --help
researchkit datarecon --help
researchkit schemascout --help
researchkit releaselineage --help
researchkit sqliteguard --help
researchkit researchrunner --help
```

`doctor` reports exact dependency version metadata and module presence, not functional qualification, integrity or authenticity. Commands refuse missing or mismatched pins. The tool routes forward original arguments and preserve exit codes; refer to each dependency's documentation, limitations and approvals. ResearchRunner executes trusted commands only with its own explicit `--trusted-jobs` flag. No sandbox, scheduler, automated recovery or network access is added by ResearchKit. Installation may contact the configured package index.

## Combined comparison

Create two fictional CSV files, `source.csv` and `target.csv`, with columns `region,period,amount`. For example, give North two periods `001` and `1` with amounts `12` and `8` in the source and `10` and `10` in the target.

```sh
researchkit compare source.csv target.csv --key region --metric amount
researchkit compare source.csv target.csv --key region --key period --metric amount
```

Both comparisons report `DIFFERENCES` because the bytes differ. The first reconciliation matches group totals and counts; the second exposes two differences. The JSON report includes observed byte counts and SHA-256, complete bounded structural reports, sampled schema signatures and exact grouped reconciliation. `--scale` selects the fixed decimal scale (0–12); `--sample` selects 1–1,000 sampled rows. Output is stdout only.

Exit 0: `CHECKS_MATCH` (captured bytes identical and selected checks match). Exit 1: `DIFFERENCES` (including byte-only changes). Exit 2: missing dependency, invalid input or incomplete comparison. A grouped or sampled-schema match is not row equality or full-file schema equivalence. An exact byte match is not evidence of source authenticity, reuse permission or analytical correctness.

Comparison reads both originals sequentially using DataGuard's pinned bounded reader, then uses temporary copies for all three checks. Each input is limited to 8 MiB, 100,000 rows and 256 fields, with the stricter limits of all three tools also applying. No original writes, no persistent report writes; temporary copies may remain following abrupt process termination. Captures are not atomic together; use trusted stationary local files and prevent concurrent writers. Do not share reports containing sensitive keys, columns or sums. No automatic certification, provenance creation, snapshot or job execution occurs during comparison.

## Development

After installing the reviewed source and dependencies in a fresh environment, run `python -I -m unittest discover -s tests -v`. Tests use synthetic local fixtures. The release candidate uses exact published dependency wheel hashes. Hosted cross-platform candidate acceptance and independent user acceptance are separate gates. Python compatibility does not establish immunity to SQLite engine defects: use a patched SQLite runtime for concurrent WAL activity, as described in the dependency documentation. Apache-2.0; see LICENSE and NOTICE.
