# ADR 0002: Chunking, Docling along the structure vs the pypdf baseline

- Status: Proposed (day 2: decide from `results/chunker_comparison.md`)
- Deciders: ING with EVL

## Context

The brief requires Docling as the primary parser and asks it to beat a plain pypdf baseline on hit@5 and context recall ("complexity must pay"). Known traps:
- **Message catalogues:** Docling's flat headings merge neighbouring entries and lose the message ID.
- **Operand tables:** these flatten under naive extraction.
- **Panels:** 3270 panel art.
- **Boilerplate:** front matter and back indexes, repeated in all 33 manuals.
- **Printed vs PDF pages.**

## Options measured

| Chunker | Chunks |
|---|---|
| `pypdf-page-v1` (baseline) | pypdf text per page, ≤450 bge tokens, 50-token overlap, never crossing a page. Section path from the PDF bookmarks |
| `docling-hybrid-v1+messages-v1` (candidate) | Docling with OCR off, table structure on, and **heading levels from the PDF bookmarks** (off by default in Docling 2.150). `HybridChunker` sized with bge-small's tokenizer (≤450 tokens, pinned revision). Message chapters handled by a dedicated one-entry-per-chunk splitter |

Both chunkers embed `manual title > section path` plus the text, and both carry the same metadata.

## Evidence so far (offline, day 1–2)

- **Docling smoke test** (`f54mc00`, PDF pages 396–405):
  - 85 chunks, all `message`, and **85 of 85 carry their message ID**. The largest embedded chunk is 179 tokens.
  - A reading-order bug was found and fixed. On these two-column pages Docling moved some message texts to the end of the column, where they would have joined a later entry. The splitter now re-attaches them by position: text on the same line, to the right of its ID.
- **Docling speed:** about 0.44 s/page on an M5 Pro over 10 pages, including model loading.
- **pypdf Tier 1 ingest:**
  - 6,821 chunks: prose 4,018, boilerplate 1,761, panel 432, index 295, procedure 285, changes 30.
  - 7 chunks exceed 512 embedded tokens (a deep section path plus a 450-token window); the embedder truncates them.

## Results (fill in from `python run_stages.py --compare-chunkers`)

| Chunker | Hit@1 | Hit@3 | Hit@5 | Pages per chunk | Context recall (baseline stage) |
|---|---|---|---|---|---|
| pypdf dense | TBD | TBD | TBD | TBD | TBD |
| docling dense | TBD | TBD | TBD | TBD | TBD |

Report pages per chunk beside hit@k, because bigger chunks cover more pages and so hit more easily.

## Decision

TBD from the table above. The expectation to test: Docling wins on identifier and table cases because of the message splitter and Markdown tables, and pypdf may tie on prose.

## Consequences

TBD. Whichever chunker wins becomes `ZOS_CHUNKER` and feeds every later stage.
