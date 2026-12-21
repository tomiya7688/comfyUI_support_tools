# Dataset duplicate and diversity analysis (pure logic)

[日本語](../../dataset_diversity/analysis.md)

## Summary

This is pure logic that, from image feature vectors (numeric vectors supplied from outside), deterministically computes duplicate candidate pairs, duplicate groups, the unique count after collapsing groups, an effective dataset size estimate, and a diversity index. It does not load images, run model inference, provide a GUI, or do any I/O. The same input (ignoring input order) always gives the same result. The implementation is `shared/dataset_diversity/analysis.py`. This is the first stage of Issue #276; producing features from images is covered by later stages.

## Input

### ImageFeature

| Field | Type | Meaning |
| --- | --- | --- |
| `image_id` | str | Image identifier. A non-empty string, unique within one analysis |
| `vector` | numeric sequence | Feature vector. Non-empty, finite values only, norm greater than 0 |

### DiversityRequest

| Field | Type | Default | Range / meaning |
| --- | --- | --- | --- |
| `features` | sequence of ImageFeature | none | Inputs to analyze. An empty sequence is allowed |
| `duplicate_threshold` | float | 0.98 | Greater than 0 and at most 1. Lower bound of cosine similarity for a duplicate candidate |

All vectors must have the same dimension. Violations, duplicate identifiers, and an out-of-range threshold raise `ValueError`.

## Output: DiversityReport

| Field | Meaning |
| --- | --- |
| `image_count` | Number of images analyzed |
| `duplicate_pairs` | Pairs with cosine similarity at or above the threshold (`left_id` / `right_id` in ascending order, holds `similarity`) |
| `duplicate_groups` | Groups formed by transitively linking duplicate candidates, only those with 2 or more images. Each group is in ascending identifier order |
| `unique_count` | Number of images after collapsing each duplicate group to one representative |
| `effective_dataset_size` | Estimate of the effective dataset size |
| `diversity_index` | `effective_dataset_size` divided by the image count |

For empty input, the count, pairs, groups, and `unique_count` are 0, and `effective_dataset_size` and `diversity_index` are 0.0.

## Calculation rules

1. Sort the inputs by `image_id` in ascending order so the result does not depend on input order.
2. Normalize each vector to a unit vector, and build the similarity matrix `K` from the cosine similarity (dot product) of every pair. Diagonal entries are 1.
3. Upper-triangle pairs with `K_ij >= duplicate_threshold` are duplicate candidates.
4. Link duplicate candidates transitively with Union-Find and form groups of 2 or more images. The representative of each group is the smallest identifier, which keeps the output order deterministic.
5. `unique_count = image count - Σ(group size - 1)`.
6. The effective dataset size is `n^2 / Σ_ij K_ij^2` (`n` is the image count). `K` is the Gram matrix of unit vectors, so it is positive semidefinite, and the sum of squares of the eigenvalues of `K/n` equals `Σ K_ij^2 / n^2`. The reciprocal is the second-order Rényi-type effective number. No eigendecomposition is performed.
7. The diversity index is `effective dataset size / n`.

### Properties

- For a set of identical vectors, the effective dataset size is 1.
- For mutually orthogonal vectors, `K` is the identity matrix and the effective dataset size equals the image count `n`.
- Because `K` is positive semidefinite, the effective dataset size lies between 1 and `n`.

### Notes

- This value is a simplified estimate that is not the exact Vendi Score.
- The cost is `O(n^2 × d)` time (`n` is the image count, `d` is the dimension) and `O(n^2)` memory. Large datasets may need approximation in a later stage.
- The threshold 0.98 is only a default. The caller specifies it for each dataset.

## Boundaries and responsibilities

- Image loading, feature extraction (including model inference), saving results, and GUI display are not part of this module.
- The caller produces the features outside this module and passes them as a `DiversityRequest`.
- The only exception is input validation (`ValueError`). No I/O failure occurs here.

## Tests

`tests/test_dataset_diversity_analysis.py` checks the following.

- Identical vectors form a duplicate candidate and a duplicate group, and the unique count after collapsing is correct.
- Empty input gives empty values for all metrics.
- The same input, and the same input in reversed order, give the same result.
- The effective dataset size of orthogonal vectors equals the image count.
- Invalid features and thresholds raise `ValueError`.
