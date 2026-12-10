# 9. numpy in the geometry of parts

Date: 2026-12-10

## Status

Accepted. Changes ADR 0008, which kept numpy to the structure checks.

## Context

ADR 0008 made numpy and scipy dependencies and had only the structure checks import them, so that `lc validate` and the site build load neither.

`lc check` took 3.6 to 13.5 s a model on 2026-12-10, 56.5 s for the seven models one after another. A profile puts that time in arithmetic on one vertex at a time in `geometry.py` (43.6% of plane 1's run: moving every vertex of every placed part, rays, spans along a line), in the track check's test of every vertex against every link (42.4% of tank 5's) and in the ground clearance of every triangle. The solver of the structure checks is under 4%. Importing numpy costs 0.12 s and scipy another 0.43 s.

Three other ways were looked at. A rewrite in Rust would also bring start-up down from 0.3 s, but the checks change daily (94 commits to `src/` in 30 days), the manuals wait on LeoCAD for 69% of their time, WeasyPrint and fontTools have no counterpart to move to, and the measuring script and one-off scripts import `Shapes` and `placement.joints`. A Rust extension for the geometry alone keeps that interface but adds a second toolchain to every install and to CI. Keeping tuples in `geometry.py` and using numpy only inside the checks that `lc check` alone runs leaves `lc insertions` and `lc validate` as they are and keeps the vertex transforms, the largest share, in Python.

## Decision

`geometry.py` keeps the vertices and triangles of parts as numpy arrays and moves, bounds and intersects them with numpy; any module may import numpy. The tuples that `Shapes.points`, `Shapes.triangles`, `Solid.points` and `Solid.triangles` return stay, made from the arrays.

scipy stays with the structure checks: `check` imports `structure` only when a check needs it, and `lc validate` and the site build do not load scipy.

A result computed with numpy is the float the tuple code gave: a coordinate is summed in the order `apply` sums it, and the seven models' `lc check`, `lc validate` and `lc insertions` output is compared before and after a change of this kind.

The package sets `OPENBLAS_NUM_THREADS` to 1 in its `__init__`, before any module loads numpy.

No part of `lc` moves to Rust. That is looked at again when a check still takes seconds after its loops are arrays, or when start-up time matters more than it does at 0.4 s.

## Consequences

- Every `lc` command loads numpy: `lc --help` goes from 0.32 to 0.42 s, `lc validate` of a small model from 0.39 to 0.49 s.
- With the geometry alone as arrays, `lc insertions` of plane 1 goes from 4.12 to 1.02 s and `lc check` from 13.51 to 8.96 s; `lc validate` of excavator 1 from 2.32 to 2.16 s.
- The same data has two forms. Code on a hot path reads the array; the tuples are for everything else.
- The arrays are cached and shared between copies of a part, so they are read-only.
- The test that `lc validate` loads neither library now holds it to scipy.
