# Phase 0 plan: Foundation

Spec: SPEC-00 1.2.1, with SPEC-CAL 1.0.0 (harness only).

## Order of work

1. Packaging, licence, tool settings.
2. `core/`: errors, random streams, task types, evidence cleaning, scoring, check contract,
   context, registry, runner.
3. `config.py`, then `report/` (models, JSON, schema, figures, HTML).
4. `api.py`, `describe.py` and the CLI with `--json` on every command.
5. `testing/` (generators, planted flaws, assertions).
6. `benchmarks/`, `scripts/trace.py`, CI.
7. Concept docs, decision records, review packet.

## Tests

Mostly unit tests on scoring, registry, runner and config. Integration tests drive the CLI through
`CliRunner`, plus one real subprocess to prove that stdout and stderr stay apart. A property test
covers privacy. The suite also runs on the oldest dependency versions the spec allows.

## Spec questions

- R-00.13 and R-00.23 conflict: exception messages can quote cell values (proposal 0004).
- R-00.35 needs per-check settings, which the contract doesn't have (proposal 0004).
- Gaps in the scoring rules (proposal 0005).
- Name clashes and schema numbers in later specs (proposal 0006).

None of them blocks the phase.
