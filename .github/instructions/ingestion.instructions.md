---
applyTo: "assistant/ingestion/**,assistant/corpus/**,assistant/store/**,assistant/ingest.py"
---

# Ingestion: what Copilot must not get wrong

- **Docling options are frozen for the whole team** (`ConversionOptions`): `do_ocr=False`, `do_table_structure=True` (ACCURATE), no page or picture images, and `heading_hierarchy_options=HeadingHierarchyOptions(enabled=True, use_bookmarks=True)`. Changing any of them means everyone re-converts.
- **Convert once and cache** as `build/docling/<stem>.docling.json` plus `.manifest.json`. Never commit them; share them through the team channel.
- **Pages:**
  - Docling's `prov.page_no` is already 1-based. pypdf's `reader.pages[i]` is 0-based, so the PDF page is `i + 1`.
  - Printed labels come from `reader.page_labels`. A printed label can occur twice (cover and body), so printed→PDF takes the *last* occurrence.
- **Message catalogues** (`ikjm100`, `f54mc00`): one message entry per chunk, and every chunk carries `message_id`.
  - Docling's reading order can move a message's text (on the same line, to the right of its ID) to the end of the column. `MessageSplitter.reattach_message_text` fixes it by bounding box. Keep that logic.
- **Command names** come from bookmark titles. Strip "Chapter N." first: `$ADD LOGON(nn) - Add a logon` gives `$ADD LOGON`, and `DISP parameter` gives `DISP`.
- **Metadata:**
  - Every chunk has the brief's required fields (`REQUIRED_METADATA`).
  - Chroma metadata are scalars only: lists become `|A|B|`, and empty optional fields are left out.
- **Tokens:**
  - Size chunks with bge-small's tokenizer at the pinned revision (`Settings.embedding_model_revision`); never call `from_pretrained` without a revision.
  - Keep embedded text under 512 tokens.
- **The store:** a full ingest calls `ChunkStore.rebuild()` (delete, then create: no orphans); a partial ingest calls `replace_documents()`. The BM25 index is saved as gzipped JSON, never pickle.
- **Boilerplate** (Contents, Notices, Accessibility, Index, Summary of changes) is *tagged* by `chunk_type`, not deleted, so excluding it can be measured.
