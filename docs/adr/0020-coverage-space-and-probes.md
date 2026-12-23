# ADR-0020: Readings of the coverage spec

**Status:** Accepted
**Date:** 2026-12-23

## Context

SPEC-03 defines the coverage space and seven checks. It leaves some details open. Changes to what
the spec defines are in proposals 0021 to 0026, not here.

## Decisions

- **Neighbour distances over distinct points.** `d_nn` is measured from each distinct point to the
  nearest other distinct point. With repeated rows the distance to the nearest row is 0, the ruler
  `tau` becomes 0 and every probe is a hole.
- **A column without a range is dropped.** If the 0.5% and 99.5% quantiles of a column are equal,
  it can't be scaled. Evidence lists it under `dropped_columns`. With fewer than two columns left,
  the checks that need the space are skipped with a reason.
- **Signs of the principal components are fixed.** The largest loading of each component is
  positive, so two runs and two machines give the same regions.
- **Component units.** With principal components, `ranges` of a region are raw component scores
  and `space` is `"pca"`. `center` is always converted back to original units.
- **Regions.** Hole probes are grouped with DBSCAN (`eps = 1.5 * tau`, `min_samples = 3`). Probes
  that join no group are counted in `hole_fraction` and are in no region.
- **Probes for pairs.** `coverage.pairwise` uses 1,024 probes and 64 directions for each pair. 30
  pairs with the full number would take most of the time budget of R-03.7.
- **Pairs are ranked** by mutual information with the target when there is one, else by variance
  of the scaled columns.
- **Reference rows are not clipped.** `coverage.reference` scales reference rows with the limits
  of the training data and doesn't clip them to [0, 1]. A clipped row would land on the edge of
  the training data and look covered.
- **Thin cells.** In `coverage.categorical`, a combination that is expected to have fewer than
  `min_cell` rows is "too thin to judge" and is counted, not scored.
- **`coverage.categorical` checks for its columns itself.** It has no `requires` entry, because a
  numeric column can be counted like a category (`coverage.counted_levels`, proposal 0021), which
  `categorical>=1` doesn't know. Without a column to count it is skipped with a reason, as before.
- **`coverage.density` needs 20 cells.** With fewer than 20 probes inside the outline, "the 5% of
  cells with the highest counts" is less than one cell and the comparison means nothing. The check
  is skipped with a reason. This happens with few rows in 7 or 8 dimensions.
- **`coverage.reference` takes at most 20,000 reference rows**, drawn once, for both the distance
  test and the count of unseen categories, so that the two can be combined row by row.
- **Group sizes** in `coverage.stratified` are counted in the rows of the coverage space, after
  sampling and after rows with missing values are dropped, because those are the rows that are
  mapped.
- **`with_cluster`** moves the chosen share of rows to a pile that is 5% of each column's standard
  deviation wide. The spec gives the share and the centre, not the width.
- **`reference` on both surfaces.** `survey(reference=)` takes a frame, a path or a table address,
  and `surveyor scan --reference` takes a path or a table address. R-09.21 asks that every command
  has a Python form with the same inputs. Before this, the reference could only be a frame, which
  the command line can't pass.
- **Speed.** The space holds at most `coverage.max_rows` (20,000) rows, drawn with `ctx.sample`.
  200,000 rows by 30 columns take 8 s on the build machine (limit 60 s).

## Consequences

- A reference dataset is loaded with the same loader as the data, so a Unity Catalog table works.
- Evidence of every coverage check that uses the space carries `dimension`, `pca_used`,
  `explained_variance`, the rows used, and any dropped or left-out columns (R-03.8).
