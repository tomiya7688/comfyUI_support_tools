# Page layout and reading order (Stage 1 details)

[日本語](../../manga_creator/page_layout.md)

## Summary

This is the specification of pure logic that validates page layouts (panel placement) and dialogue data, and decides the reading order. It does no image generation or drawing. The implementation is in `shared/manga_creator/page_model.py` (value models) and `shared/manga_creator/reading_order.py` (reading order). The same input always returns the same result.

## Coordinate system

- Normalized coordinates where the page width and height are 1. The origin is the top-left; x increases to the right and y increases downward.
- Does not depend on pixel counts or physical page size. A scale is applied separately at output time.
- Coordinates are finite `float` values. `bool` is not accepted as a number.
- The tolerance is `COORDINATE_TOLERANCE = 1e-9`, so that floating-point error at a shared edge does not make touching panels look overlapping.

## PanelRect (panel)

| Field | Meaning | Condition |
| --- | --- | --- |
| `panel_id` | Panel identifier | Not blank; unique within the page |
| `x`, `y` | Top-left coordinate | 0 or greater |
| `width`, `height` | Width and height | Greater than 0 |

- `x + width` and `y + height` must be 1 or less (a panel cannot extend beyond the page).
- Derived values: `right` (x + width) and `bottom` (y + height).

## PageLayout (page layout)

| Field | Meaning | Condition |
| --- | --- | --- |
| `page_id` | Page identifier | Not blank |
| `reading_direction` | Reading direction | `rtl` (right to left) or `ltr` (left to right) |
| `panels` | Panels | One or more. A list is accepted and normalized to a tuple |

Validation rules:

1. Panel `panel_id` values are unique.
2. No pair of panels overlaps with positive area. A pair counts as overlapping when it overlaps by more than the tolerance in both the horizontal and vertical directions. Panels that only touch at an edge are allowed.

Overlap is checked pairwise. The number of panels on one page is small, so the cost is not a concern.

## Reading order (reading_order)

Algorithm (deterministic):

1. Sort panels by top edge y, then left edge x, then `panel_id`.
2. Going from the top, a panel whose top edge is above the bottom of the current row joins that row. The row bottom is updated to the largest bottom among the panels in the row. This keeps a tall panel and the panels beside it in one row.
3. Within a row, sort by the reading direction.
   - `rtl`: the panel with the larger right edge comes first. For equal right edges, the higher panel (smaller y) comes first, then `panel_id`.
   - `ltr`: the panel with the smaller left edge comes first. For equal left edges, the higher panel comes first, then `panel_id`.
4. Concatenate the rows from top to bottom and return a tuple of `panel_id` values.

To absorb comparison error, x, y, and right are rounded to six decimal places before comparison.

### Examples

- 2x2 grid (`rtl`): top-right → top-left → bottom-right → bottom-left.
- One tall panel on the right and two stacked panels on the left (`rtl`): tall right → top left → bottom left. The tall panel is treated as part of the row.
- Four panels stacked as full-width rows: top to bottom, regardless of the reading direction.

### Limits (Stage 1)

- The order within a row is an approximation based on simple comparison of right or left edges. Diagonal splits, complex arrangements across rows, and full-bleed panels may not be read correctly.
- Visual confirmation of the reading order is done in evaluation from Stage 5 onward (unverified).

## DialogueLine (dialogue)

| Field | Meaning | Condition |
| --- | --- | --- |
| `line_id` | Dialogue identifier | Not blank; unique within the project (checked when sorting) |
| `panel_id` | Panel that contains the line | Not blank; checked against the page layout when sorting |
| `speaker` | Speaker | A string; may be empty for narration, etc. |
| `text` | Body | Not blank |
| `balloon_type` | Balloon type | One of `normal` / `thought` / `shout` / `whisper` / `narration` / `caption` / `off_panel` / `electronic` |
| `sequence` | Speaking order within the panel | Integer 0 or greater |

## Ordering dialogue (order_dialogue_lines)

1. Reject duplicate `line_id` values.
2. Reject a `panel_id` that does not exist in the page layout.
3. Sort key: the panel's position in the reading order, then `sequence`, then `line_id`.

The result is returned as a tuple. The input `DialogueLine` objects are not modified.

## Not handled in Stage 1

- Speaker inference and text analysis of dialogue (the Story Planner in Stage 2).
- Balloon position, tail direction, and placement that avoids faces and bodies (Stage 5).
- Vertical text, line-break rules, and fonts (Stage 5).
- Storage format and loading of page layouts (save and resume in Stage 6).
- Gutter, bleed, and per-panel importance (to be considered from Stage 3 onward).

## Tests

`tests/test_manga_creator_layout.py` checks the following:

- Rejection of out-of-page rectangles, zero or negative width/height, non-finite values, and bool coordinates.
- Rejection of overlaps with positive area, and acceptance of panels that only touch at an edge.
- Rejection of duplicate panel IDs, zero panels, and unknown reading directions.
- RTL and LTR reading order for a 2x2 grid, a row with a tall panel, and four stacked panels.
- Dialogue ordering (panel order, then speaking order), and rejection of unknown panel references and duplicate line IDs.
- Validation of balloon type, text, and speaking order.

Real images and rendered results are not checked (unverified).
