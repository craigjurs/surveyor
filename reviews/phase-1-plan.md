# Phase 1 plan: Profile and quality

Spec: SPEC-01 1.1.0, with the changes from proposals 0004 to 0006.

## Order of work

1. Apply the accepted proposals to the specs, the scoring code and the CLI gate.
2. `io.py`: formats, encodings, repeated names. `core/schema.py` and `profile.py`: column types.
3. Report schema 1.1: column fields, warnings, overrides.
4. The seven checks, then remove the placeholder.
5. `surveyor profile` and `profile_data()`.
6. `with_outliers`, `with_constant` and `with_mixed_types` in the test kit.
7. Calibration entries, check reference pages, concept docs, decision records, review packet.

## Tests

Every check gets a no-false-alarm test on five seeds and a planted flaw. Missing values, duplicates
and outliers get ladders. The statistics are compared with scipy or the published formula. The
profiler gets one column per type, plus the awkward ones: postcodes, mixed dates, Y/N flags and
thousands separators.

## Spec questions

- The list of missing-value markers contradicts its own description (proposal 0007).
- Found while testing: whole-number columns in large files skip the outlier check (0009), and
  exported row numbers hide duplicates (0010).

None of them blocks the phase.
