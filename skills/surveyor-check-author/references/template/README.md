# team-checks

Our own readiness checks for Surveyor.

## Use

Install the package into the environment that runs Surveyor. The checks then appear in
`surveyor checks list` and run in every survey.

Settings go in `surveyor.toml`:

```toml
[checks."quality.allowed_range"]
limits = { age = [0, 120], unit_price = [0, 10000] }
```

## Checks

| ID | What it measures | Settings |
|---|---|---|
| `quality.allowed_range` | rows where a number lies outside the limits set for its column | `limits`, `bad_share` (default 0.05) |

## Tests

Run `python -m pytest` in this folder. Each check has tests that it finds a planted flaw, stays
quiet on clean data, and scores lower as the flaw grows.
