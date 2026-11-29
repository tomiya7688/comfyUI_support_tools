# Outfit wildcard extraction

This page describes the design of a process that takes only the outfit tags from tagging results and builds an outfit wildcard for image generation.

## Summary

- The input is a text file with one image per line and comma-separated tags.
- Only tags classified as `outfit` by the existing `classify_character_tag` are kept.
- Duplicates within a line are removed, and the same outfit combination (including reordered ones) is kept once.
- The output is one outfit per line. Identity and context tags are not included.
- Stage 1 covers existing tagging results only. Frame extraction from videos is stage 2 (Issue #474).

## Implementation

- `scripts/backend/outfit_wildcard.py`: `parse_tag_line`, `extract_outfit_tags`, `build_outfit_wildcard`. Does not depend on Tkinter.
- Classification uses `character_tag_taxonomy.classify_character_tag`. Adding outfit terms there changes the extraction result.

## Not yet implemented

- Frame extraction from videos and tagging (stage 2).
- Running from the GUI.
