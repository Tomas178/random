# Week 12 project — an agentic RAG assistant for z/OS Basics

## Overview

This is the course's capstone: a five-day team project that brings together everything from weeks 8 to 11. Your team of five builds an agentic assistant that answers questions about z/OS from 33 IBM manuals, about 15,900 pages in all, covering TSO/E, ISPF, JCL, SDSF, JES2, MVS system commands, REXX, CLISTs, z/OS UNIX and SMP/E. It finds the right passage, cites the manual and page, follows up across turns, and refuses when the documentation does not hold the answer.

The corpus is split into three **tiers**, from first steps to systems programming, and each tier serves a **user role**. The user picks a role, and the assistant answers at that depth: it searches only the tiers that role needs and pitches the answer at that reader. A newcomer asking how to allocate a data set gets the TSO/E User's Guide, not the TSO/E Customization manual.

The assistant has one core and two front doors. A **console app** is how a user talks to it at the terminal. An **MCP server** over Streamable HTTP is how any MCP client, including a browser-based one, calls the same assistant as tools. Both front doors call one `answer()` function; neither has retrieval or prompt logic of its own.

Every piece of the course reappears here:

| Week | What it gave you | Where it shows up in this project |
|---|---|---|
| 8 — LLM foundations and evaluation | Structured outputs, function calling, goldens, LLM-as-judge, an eval gate | The `Answer` contract, the tools, the goldens, the judge, the pass-rate gate |
| 9 — MCP and observability | MCP servers, transports, input validation, tracing, cost dashboards | The MCP server, its trust boundary, Langfuse traces, cost and latency per stage |
| 10 — RAG systems | Parsing, chunking, hybrid search, reranking, query translation, the metric triad | Ingestion with Docling, the staged retrieval upgrades, the triad on every stage |
| 11 — Agents | LangGraph, tool design, memory, human-in-the-loop, guardrails | The agent graph, its tools and routing, conversation memory, an approval gate |

You work as a real delivery team: one Jira backlog the team writes itself, one five-day sprint, one shared repository, and every change merged through a reviewed pull request. How you worked is marked, and you present it alongside what you built.

<!-- toc -->
## Table of contents

- [Week 12 project — an agentic RAG assistant for z/OS Basics](#week-12-project--an-agentic-rag-assistant-for-zos-basics)
  - [Overview](#overview)
  - [Table of contents](#table-of-contents)
  - [Set up once](#set-up-once)
  - [The scenario](#the-scenario)
  - [The corpus](#the-corpus)
    - [Tiers and user roles](#tiers-and-user-roles)
    - [Known quirks](#known-quirks)
    - [Parsing with Docling](#parsing-with-docling)
    - [Keeping the documentation current](#keeping-the-documentation-current)
  - [What you'll build](#what-youll-build)
  - [Architecture](#architecture)
    - [The contract](#the-contract)
    - [The agent](#the-agent)
    - [The MCP server](#the-mcp-server)
  - [Requirements](#requirements)
    - [The standard layout](#the-standard-layout)
  - [How your team works](#how-your-team-works)
    - [Team roles](#team-roles)
    - [Jira](#jira)
    - [Git and reviews](#git-and-reviews)
  - [The week, day by day](#the-week-day-by-day)
    - [Your API budget](#your-api-budget)
  - [Project showcase](#project-showcase)
  - [Going further](#going-further)
  - [Deliverables](#deliverables)
  - [Marking](#marking)
<!-- /toc -->

**Estimated time to complete:** five full team days, about 30–35 hours per person, with the showcase on the afternoon of day 5.

---

## Set up once

This folder is your team's starting point. It holds:

| File | What it is |
|---|---|
| `pyproject.toml` and `uv.lock` | Every dependency the project needs (Docling, ChromaDB, fastembed, rank_bm25, LangGraph, the MCP SDK, Langfuse, DeepEval), pinned and tested on Python 3.14 |
| `data/*.pdf` | The 33 z/OS 2.5 manuals the assistant can parse (see "The corpus") |
| `.env.example` | The keys the project reads |
| `.gitignore` | Already excludes `.env`, `chroma/` and the Docling JSON |

1. **Every member** runs `ngx week 12`. It clones this week into `~/training/week-12` and installs its dependencies into your training venv; the setup guide on `main` covers both. The install is larger than earlier weeks, because Docling brings PyTorch, so run it before day 1 if you can.
2. **Every member** copies `.env.example` to `.env` in the week folder and puts their keys in it:

   ```bash
   cp .env.example .env
   ```

   Never commit a `.env` file.
3. **One member** creates your team's repository (your instructor tells you where it lives). In its first commit, they push this folder with this file moved to `docs/brief.md`, because `README.md` becomes your team's own (see "The standard layout"). Everyone else clones that repository and runs `pip install -e .` in it with the training venv active.
4. **Every member** runs the corpus check under "The corpus" once, from the repository folder.

---

## The scenario

The course's lab system, HOL2, runs **z/OS 2.5**. People who meet it for the first time, and people who look after it, spend a lot of their day in IBM's z/OS manuals. The manuals are thorough but there are many of them, and the one you need depends on who you are. Questions look like these:

- "How do I allocate a new partitioned data set from TSO/E?" *(z/OS user)*
- "Where do I find my job's output in SDSF, and how do I purge it?" *(z/OS user)*
- "What does ISPF message `ISRE113` mean, and what should I do about it?" *(developer/operator)*
- "What does `DISP=MOD` do to a data set that already exists?" *(developer/operator)*
- "What is the difference between `$D J` and `$D JES2`?" *(developer/operator)*
- "Which SMP/E command installs a SYSMOD into the target libraries?" *(system programmer)*
- *(follow-up)* "And how do I back it out?"

The answers are in the documentation, but finding them means searching about 15,900 pages across 33 manuals, often for an exact message ID, command or keyword that differs from its neighbours by one character. The same subject is often covered in several manuals at different depths, and a newcomer handed the system programmer's version is no better off than one handed nothing.

You are building the assistant those users would trust. Every answer cites the manual and page it came from, at a depth that suits the person asking. When the documentation does not cover something, the assistant says so rather than improvising. Leadership has seen AI demos before and will not accept "it looks good": every stage you add must arrive with before/after numbers.

---

## The corpus

Every team works from the same documents, so results are comparable across teams and the work can be checked automatically.

The corpus is 33 IBM manuals for **z/OS Version 2 Release 5**, 15,876 pages in all, chosen to match the z/OS 2.5 system on HOL2 that you use in the course. The assistant parses every PDF in `data/`. The manuals are grouped into three tiers, described under "Tiers and user roles":

| Tier | File | Manual | Pages | Size | SHA-256 |
|---|---|---|---|---|---|
| 1 | `data/ikjp100_v2r5.pdf` | z/OS TSO/E Primer | 124 | 0.9 MB | `d7e7979a9f07f9e1a1d1982fe295f881fe38b4802e973f9de0fa1f0a030634a2` |
| 1 | `data/ikjb300_v2r5.pdf` | z/OS TSO/E General Information | 90 | 0.7 MB | `57d60a123e0a48b67f7fc142ef529c2237552a43cf3dda281159fa3dd985ddf8` |
| 1 | `data/ikjc200_v2r5.pdf` | z/OS TSO/E User's Guide | 240 | 1.4 MB | `48b62d18ad4c2574df5cea4fbdec0fed5124162c70612602c7e54b9cd8c23b23` |
| 1 | `data/ikjc500_v2r5.pdf` | z/OS TSO/E Command Reference | 454 | 2.5 MB | `e39ebba55c0f4bc54cd64389107642ad3a8eae69d484c013d08936e85faa940e` |
| 1 | `data/f54ug00_v2r5.pdf` | z/OS ISPF User's Guide Vol I | 224 | 3.0 MB | `e4f2a82ecefb7a82c55ffe22a2a5abcb3320722614a6c59ab69193e302959ca1` |
| 1 | `data/f54u200_v2r5.pdf` | z/OS ISPF User's Guide Vol II | 576 | 5.0 MB | `7b5f8fa315b6ea3ba06590b54ef3dc57a4133b68a58e6c4986314500b98f44e9` |
| 1 | `data/f54rs00_v2r5.pdf` | z/OS ISPF Reference Summary | 310 | 1.6 MB | `2ea1c12cf5156b639397a37c6b306b7ee997c7f158cc6439413f49b5fb0b7302` |
| 1 | `data/ieab600_v2r5.pdf` | z/OS MVS JCL Reference | 756 | 3.6 MB | `3c75ffa5b4643f78748f5340c1b853807f5f5906e79b9abf858b433bbcf17303` |
| 1 | `data/isfa600_v2r5.pdf` | z/OS SDSF User's Guide | 558 | 3.0 MB | `de3d9236ac062f77791ca29919523ced76616c435cc482b8c4c5983ab3662d8b` |
| 2 | `data/ikjc300_v2r5.pdf` | z/OS TSO/E REXX User's Guide | 224 | 1.4 MB | `b06e707f64e48183a99178652c71e683190c91f8003669a9d81a8fd8819d939d` |
| 2 | `data/ikja300_v2r5.pdf` | z/OS TSO/E REXX Reference | 528 | 3.5 MB | `5cee8dbe91499b0bdb203a7dfc1725d992588931764ae5521f72e155dc1bdcb5` |
| 2 | `data/ikjb800_v2r5.pdf` | z/OS TSO/E CLISTs | 206 | 1.3 MB | `cc4a8f58e4a6ebbc2f2c6a7e23798527e0f923223d377aec4c78465083f2bd96` |
| 2 | `data/f54em00_v2r5.pdf` | z/OS ISPF Edit and Edit Macros | 488 | 4.9 MB | `a41340d835a86541ca720292bdfbae29cb05778eb57dc3c89c7f0cefd4edfc43` |
| 2 | `data/ieag100_v2r5.pdf` | z/OS MVS System Commands | 992 | 4.6 MB | `1833db17d36f43714c3cd6c3c85cd9a92695b224c965428dafb657b574f33496` |
| 2 | `data/hasa200_v2r5.pdf` | z/OS JES2 Commands | 1,194 | 5.6 MB | `da340d3ad0e8d38e8d24547d9a91812ee67578385f3af3767a85721a73dd15a5` |
| 2 | `data/bpxa500_v2r5.pdf` | z/OS UNIX System Services Command Reference | 1,064 | 4.5 MB | `84897f6f40796d9a6413cca5aa326ce35d118def12f9d179890e58173621e74e` |
| 2 | `data/bpxb600_v2r5.pdf` | z/OS Using REXX and z/OS UNIX System Services | 304 | 1.9 MB | `6b9baa86e613b85db7f7e6166e2ab1791074f6e02c1ef22598c1d6c6e8c4515e` |
| 3 | `data/gim3000_v2r5.pdf` | z/OS SMP/E User's Guide | 284 | 1.6 MB | `9772d034824950ea6cd709a76299d6c35c39cb8bdac9b00faded2bebc3e8e2cf` |
| 3 | `data/gim1000_v2r5.pdf` | z/OS SMP/E Commands | 618 | 3.1 MB | `650635f9b7f1eb5dc8d75f170ae078233b7b106e7c9505e123bc7d5649b18992` |
| 3 | `data/gim2000_v2r5.pdf` | z/OS SMP/E Reference | 524 | 3.2 MB | `e3e1ba3ff16adfcc9e2b8f95dee3f9ac2ca860e2f0d5c256ba2f9a1354229382` |
| 3 | `data/gima200_v2r5.pdf` | ServerPac: Using the Installation Dialog | 316 | 2.6 MB | `d9eded9f48c25544ae20f512be4085e5732719531c853cc99ff5c8258d643da7` |
| 3 | `data/f54pc00_v2r5.pdf` | z/OS ISPF Planning and Customizing | 358 | 2.2 MB | `a0fd32709dad39968d030784f6cba167246d834ad9be20e5343dde05f1f491a7` |
| 3 | `data/hasa300_v2r5.pdf` | z/OS JES2 Initialization and Tuning Guide | 470 | 3.6 MB | `a2183d6b12d2cd6992f12dd6a7fe9ad7da8f953b5e506f9daf008663f5d6ec49` |
| 3 | `data/ikja100_v2r5.pdf` | z/OS TSO/E Administration | 182 | 1.2 MB | `18787155f6c7e4e93636f42d11c0c842d8243744ed74a2cda5dc47637ec72d87` |
| 3 | `data/ikjb400_v2r5.pdf` | z/OS TSO/E Customization | 778 | 5.3 MB | `3532ca6921ef4aa4e2dd525281128afdacfe10b889c4ae744ea679ea57245b2d` |
| 3 | `data/ikjc400_v2r5.pdf` | z/OS TSO/E System Programming Command Reference | 146 | 1.0 MB | `0b8c4b555f282ede69a2ca001d25b7b149f2f0fe90c3bb673c22cca47fcdaf77` |
| 3 | `data/f54sg00_v2r5.pdf` | z/OS ISPF Services Guide | 428 | 2.1 MB | `0baf22387912147f66ac2a5c24fa3fa9eb675bacda298c3179c2dac7bf631816` |
| 3 | `data/ikjb600_v2r5.pdf` | z/OS TSO/E Programming Guide | 166 | 1.1 MB | `3cddd345ff8e9967a2e9bacc9e7e84148b7afe8336fb0bf68c4ac792d00a78aa` |
| 3 | `data/ikjb700_v2r5.pdf` | z/OS TSO/E Programming Services | 552 | 3.1 MB | `c3151bece87021f43112caa5a2f1d3fd3b892158ba8ea7f9e600a6d75d01ef3c` |
| 3 | `data/ikjd200_v2r5.pdf` | z/OS TSO/E System Diagnosis: Data Areas | 280 | 1.3 MB | `710b9088b500a51ca57c58026a2997b26c5f7ab85d0d13127e5f0c186f4b51dc` |
| 3 | `data/bpxa600_v2r5.pdf` | z/OS UNIX System Services Programming Tools | 306 | 1.5 MB | `9c6694f533785bc80c34cbfe1ec424e8eca480d8fc48af3a3d38369196f77e8d` |
| 3 | `data/ikjm100_v2r5.pdf` | z/OS TSO/E Messages | 1,150 | 3.4 MB | `526d4c3bddff2cd3f1e5bf842ba811a25ef68ba4497e07a1d233126f35116787` |
| 3 | `data/f54mc00_v2r5.pdf` | z/OS ISPF Messages and Codes | 986 | 4.1 MB | `e1d22c28bbc7856de95146df9b41b53a5cfb7731a4fbbb2afecd06a377f87747` |

All 33 are born-digital, so no OCR is needed. IBM publishes them at `https://www.ibm.com/docs/en/SSLTBW_2.5.0/pdf/<file>` and updates them in place, so a fresh download may differ from your colleagues' copy (see "Keeping the documentation current"). Use the **pinned copies shipped in your week folder's `data/` folder**, not new downloads.

Check your copies before you ingest anything:

```python
import hashlib
from pypdf import PdfReader

CORPUS = {  # file: (tier, sha256, pages)
    "data/ikjp100_v2r5.pdf": (1, "d7e7979a9f07f9e1a1d1982fe295f881fe38b4802e973f9de0fa1f0a030634a2", 124),
    "data/ikjb300_v2r5.pdf": (1, "57d60a123e0a48b67f7fc142ef529c2237552a43cf3dda281159fa3dd985ddf8", 90),
    "data/ikjc200_v2r5.pdf": (1, "48b62d18ad4c2574df5cea4fbdec0fed5124162c70612602c7e54b9cd8c23b23", 240),
    "data/ikjc500_v2r5.pdf": (1, "e39ebba55c0f4bc54cd64389107642ad3a8eae69d484c013d08936e85faa940e", 454),
    "data/f54ug00_v2r5.pdf": (1, "e4f2a82ecefb7a82c55ffe22a2a5abcb3320722614a6c59ab69193e302959ca1", 224),
    "data/f54u200_v2r5.pdf": (1, "7b5f8fa315b6ea3ba06590b54ef3dc57a4133b68a58e6c4986314500b98f44e9", 576),
    "data/f54rs00_v2r5.pdf": (1, "2ea1c12cf5156b639397a37c6b306b7ee997c7f158cc6439413f49b5fb0b7302", 310),
    "data/ieab600_v2r5.pdf": (1, "3c75ffa5b4643f78748f5340c1b853807f5f5906e79b9abf858b433bbcf17303", 756),
    "data/isfa600_v2r5.pdf": (1, "de3d9236ac062f77791ca29919523ced76616c435cc482b8c4c5983ab3662d8b", 558),
    "data/ikjc300_v2r5.pdf": (2, "b06e707f64e48183a99178652c71e683190c91f8003669a9d81a8fd8819d939d", 224),
    "data/ikja300_v2r5.pdf": (2, "5cee8dbe91499b0bdb203a7dfc1725d992588931764ae5521f72e155dc1bdcb5", 528),
    "data/ikjb800_v2r5.pdf": (2, "cc4a8f58e4a6ebbc2f2c6a7e23798527e0f923223d377aec4c78465083f2bd96", 206),
    "data/f54em00_v2r5.pdf": (2, "a41340d835a86541ca720292bdfbae29cb05778eb57dc3c89c7f0cefd4edfc43", 488),
    "data/ieag100_v2r5.pdf": (2, "1833db17d36f43714c3cd6c3c85cd9a92695b224c965428dafb657b574f33496", 992),
    "data/hasa200_v2r5.pdf": (2, "da340d3ad0e8d38e8d24547d9a91812ee67578385f3af3767a85721a73dd15a5", 1194),
    "data/bpxa500_v2r5.pdf": (2, "84897f6f40796d9a6413cca5aa326ce35d118def12f9d179890e58173621e74e", 1064),
    "data/bpxb600_v2r5.pdf": (2, "6b9baa86e613b85db7f7e6166e2ab1791074f6e02c1ef22598c1d6c6e8c4515e", 304),
    "data/gim3000_v2r5.pdf": (3, "9772d034824950ea6cd709a76299d6c35c39cb8bdac9b00faded2bebc3e8e2cf", 284),
    "data/gim1000_v2r5.pdf": (3, "650635f9b7f1eb5dc8d75f170ae078233b7b106e7c9505e123bc7d5649b18992", 618),
    "data/gim2000_v2r5.pdf": (3, "e3e1ba3ff16adfcc9e2b8f95dee3f9ac2ca860e2f0d5c256ba2f9a1354229382", 524),
    "data/gima200_v2r5.pdf": (3, "d9eded9f48c25544ae20f512be4085e5732719531c853cc99ff5c8258d643da7", 316),
    "data/f54pc00_v2r5.pdf": (3, "a0fd32709dad39968d030784f6cba167246d834ad9be20e5343dde05f1f491a7", 358),
    "data/hasa300_v2r5.pdf": (3, "a2183d6b12d2cd6992f12dd6a7fe9ad7da8f953b5e506f9daf008663f5d6ec49", 470),
    "data/ikja100_v2r5.pdf": (3, "18787155f6c7e4e93636f42d11c0c842d8243744ed74a2cda5dc47637ec72d87", 182),
    "data/ikjb400_v2r5.pdf": (3, "3532ca6921ef4aa4e2dd525281128afdacfe10b889c4ae744ea679ea57245b2d", 778),
    "data/ikjc400_v2r5.pdf": (3, "0b8c4b555f282ede69a2ca001d25b7b149f2f0fe90c3bb673c22cca47fcdaf77", 146),
    "data/f54sg00_v2r5.pdf": (3, "0baf22387912147f66ac2a5c24fa3fa9eb675bacda298c3179c2dac7bf631816", 428),
    "data/ikjb600_v2r5.pdf": (3, "3cddd345ff8e9967a2e9bacc9e7e84148b7afe8336fb0bf68c4ac792d00a78aa", 166),
    "data/ikjb700_v2r5.pdf": (3, "c3151bece87021f43112caa5a2f1d3fd3b892158ba8ea7f9e600a6d75d01ef3c", 552),
    "data/ikjd200_v2r5.pdf": (3, "710b9088b500a51ca57c58026a2997b26c5f7ab85d0d13127e5f0c186f4b51dc", 280),
    "data/bpxa600_v2r5.pdf": (3, "9c6694f533785bc80c34cbfe1ec424e8eca480d8fc48af3a3d38369196f77e8d", 306),
    "data/ikjm100_v2r5.pdf": (3, "526d4c3bddff2cd3f1e5bf842ba811a25ef68ba4497e07a1d233126f35116787", 1150),
    "data/f54mc00_v2r5.pdf": (3, "e1d22c28bbc7856de95146df9b41b53a5cfb7731a4fbbb2afecd06a377f87747", 986),
}
for pdf, (tier, sha256, pages) in CORPUS.items():
    digest = hashlib.sha256(open(pdf, "rb").read()).hexdigest()
    assert digest == sha256, f"wrong or edited PDF: {pdf}"
    assert len(PdfReader(pdf).pages) == pages, f"wrong page count: {pdf}"
```

**If any assertion fails, you have the wrong file.** Leave the PDFs unedited. They are IBM-copyright documentation used here for training: don't redistribute them, and keep them out of anything you publish outside the course.

Every manual shares the same skeleton, and its PDF outline (bookmarks) gives you the section tree and the page each section starts on, which is your first source of section metadata:

| Part | What it holds |
|---|---|
| Front matter | Contents, figures, tables, "About this document", "How to send your comments to IBM", "Summary of changes", and in the ISPF manuals "What's in the library?" |
| Chapters or parts | The content: concepts, procedures, command and statement reference, panels, or message entries |
| Appendices | Accessibility, abbreviations, samples, comparisons (for example CLIST against REXX) |
| Notices and index | Legal notices and a back-of-book index. In the JCL Reference, for example, these run from PDF page 717 to 756 |

**Printed page numbers are not PDF page numbers.** Every manual opens with roman-numeral front matter, so printed page 1 falls between PDF page 15 (TSO/E General Information) and PDF page 49 (MVS JCL Reference). Cross-references ("see … on page 154") use printed numbers. The PDF's page labels (`PdfReader(pdf).page_labels`) map one to the other. Cite pages as 1-based PDF page numbers within the file they came from, and keep the printed page as metadata so you can follow cross-references.

### Tiers and user roles

The tiers are a reading order through the corpus, from first steps to systems programming. Each **user role** reads its own tier and every tier below it, so a role is a named depth:

| Tier | Who it is for | Role | Searches | Manuals | Pages |
|---|---|---|---|---|---|
| **1. Core user** | New to z/OS: log on, find your way round ISPF, edit a data set, submit a job and read its output | `zos_user` | Tier 1 | TSO/E Primer, General Information, User's Guide and Command Reference; ISPF User's Guide Vols I and II and Reference Summary; MVS JCL Reference; SDSF User's Guide | 3,332 |
| **2. Scripting and operations** | Developers and operators: REXX and CLISTs, edit macros, operator and JES2 commands, z/OS UNIX | `developer_operator` | Tiers 1–2 | TSO/E REXX User's Guide and Reference; TSO/E CLISTs; ISPF Edit and Edit Macros; MVS System Commands; JES2 Commands; z/OS UNIX Command Reference; Using REXX and z/OS UNIX | 5,000 |
| **3. Systems programming** | System programmers: install, customise and maintain the system | `system_programmer` | Tiers 1–3 | SMP/E User's Guide, Commands and Reference; ServerPac Installation Dialog; ISPF Planning and Customizing and Services Guide; JES2 Initialization and Tuning; TSO/E Administration, Customization, System Programming Command Reference, Programming Guide, Programming Services and Data Areas; z/OS UNIX Programming Tools; TSO/E Messages; ISPF Messages and Codes | 7,544 |

A role does two things, and you build and measure both:

- **It bounds retrieval.** Every chunk carries its manual's `tier`, and retrieval for a role filters to the tiers that role reads. A `zos_user` searches 3,332 pages, a `system_programmer` all 15,876. A smaller search space should make retrieval easier, and you measure whether it does.
- **It shapes the answer.** The same question deserves a different answer for a newcomer and for a system programmer: more explanation and fewer assumptions for one, more precision and fewer words for the other. The role goes into the generation prompt.

When the answer exists only in a tier above the user's role, the assistant does not reach into that tier. It refuses with the standard refusal (see "The contract"). It may also set `deeper_role` to the role whose tiers do cover the topic, so a front door can offer to switch. That means checking the higher tiers without answering from them; decide whether that is worth it, and justify the decision in an ADR.

The tier assignment is a starting point, not a rule. Two placements you might reasonably disagree with: the two message catalogues (2,136 pages) sit in Tier 3 because they are lookup material rather than reading material, even though a newcomer meets ISPF and TSO/E messages on day one; and the MVS JCL Reference sits in Tier 1 even though it is a 756-page reference. If your measurements say a manual belongs in another tier, move it, and record the change and its evidence in an ADR.

### Known quirks

These come from the source, not the course copy. Your ingestion has to deal with them, and your report should say how:

- **ISPF and SDSF panels become text art.** The ISPF and SDSF guides reproduce 3270 panels (`Command ===>`, option menus, field prompts). Extracted naively, they are noisy text that dense retrieval matches badly.
- **Tables lose their shape.** Command operand and parameter tables flatten into one cell per line under naive extraction, so an operand is separated from its description.
- **Identifiers are everywhere and differ by one character.** `ISRE113` and `ISRE114` are different ISPF messages on the same page. `$D J`, `$D JES2` and `$D JECLDEF` are different JES2 commands. `DISP=MOD` and `DISP=OLD` do different things to your data set. This is the query type session 10.3 says dense retrieval blurs.
- **The same topic lives in several manuals.** TSO/E `ALLOCATE`, for example, appears in the Primer, the User's Guide and the Command Reference; REXX appears in the REXX User's Guide, the REXX Reference and Using REXX and z/OS UNIX. Near-duplicate chunks from different tiers compete for the top-k, which is one reason role filtering matters.
- **Placeholders stand in for real values.** Message text is written with placeholders, as in `Unable to allocate target data set aaaaaaaa`. The data set name a user pastes in will not appear in the text.
- **Cross-references point elsewhere, by printed page.** "See … on page 154" means the answer is on another page, and page 154 is a printed number, not a PDF page (see above). That makes a natural multi-hop question.
- **Boilerplate repeats 33 times.** Every manual has its own "How to send your comments to IBM", accessibility appendix, notices and index. Back indexes list every command and keyword next to page numbers; BM25 will love them, and they never contain an answer. Decide what to do with the boilerplate, and measure it.
- **Message catalogues are their own format.** TSO/E Messages and ISPF Messages and Codes (2,136 pages between them) are thousands of short entries: an ID and text, then `Explanation`, `System programmer response`, `User response` and sometimes `Module`. One entry is the natural chunk.
- **Models know z/OS, and not necessarily this release.** z/OS is far better represented in training data than most corpora, so a fluent answer can come from the model rather than your retrieval, and it may describe a different release from the 2.5 system on HOL2. Context recall and citation checks are how you tell the two apart.

### Parsing with Docling

Use [**Docling**](https://github.com/docling-project/docling), IBM's open-source document conversion library (MIT licence, maintained under the LF AI & Data Foundation), as your primary parser. Docling runs layout analysis, reading-order detection and table-structure recognition over each page. It produces a `DoclingDocument` that knows which text is a heading, a paragraph, a list item or a table cell, and which page each element came from. That directly addresses two of the quirks above.

It also ships the chunker you need. `HybridChunker` splits a `DoclingDocument` along its structure, then merges or splits pieces to fit your embedding model's token limit, and carries each chunk's heading path and page provenance in `chunk.meta`. That gives you section and page metadata for citations without writing your own PDF layout code.

```python
from docling.chunking import HybridChunker
from docling.datamodel.base_models import InputFormat
from docling.datamodel.pipeline_options import PdfPipelineOptions
from docling.document_converter import DocumentConverter, PdfFormatOption

options = PdfPipelineOptions()
options.do_ocr = False  # born-digital PDF: OCR only costs time
options.do_table_structure = True  # rebuild the flattened tables

converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)})
result = converter.convert("data/f54mc00_v2r5.pdf", page_range=(396, 405))  # ISPF messages, ISRE…
doc = result.document

chunker = HybridChunker()
for chunk in chunker.chunk(dl_doc=doc):
    text = chunker.contextualize(chunk)  # chunk text prefixed with its headings
    headings = chunk.meta.headings
    pages = sorted({p.page_no for item in chunk.meta.doc_items for p in item.prov})
```

**Docling is slower than `pypdf`, but not by much here.** Its layout and table models run locally. In the course's tests on an Apple M3 Pro laptop with OCR off, it converted 0.12–0.29 seconds per page (message pages fastest, pages full of panels and tables slowest), using about 1.3 GB of RAM. Those timings were measured on an earlier IBM corpus of similar manuals; check them on your own laptop on day 1. At that rate, the whole 15,876-page corpus takes roughly 30–80 minutes, and Tier 1 alone about 7–16 minutes, after a one-off model download of a few minutes. An older or Intel laptop may be several times slower. Plan for it:

- **Convert once per team, not once per person.** On day 1, convert every PDF once and save each result with `doc.save_as_json(...)`. With 33 files you can split the conversion across members, for example by tier, as long as everyone uses the same options. Everyone loads the files with `DoclingDocument.load_from_json(...)`. Then the whole team chunks identical input, and its eval numbers are comparable. Share the JSON through your team's agreed channel, not git: it is a build artefact.
- **Start with Tier 1.** Tier 1 is a fifth of the corpus and serves every role. Get it ingested, chunked and answering end to end before you convert the rest.
- **Iterate on page ranges.** While you tune options, convert 10–20 pages with `page_range=(start, end)`. Page numbers in the output stay absolute (page 400 is still 400), so your citations do not shift.
- **Match the chunker's tokenizer to your embedding model.** `HybridChunker` sizes chunks with a tokenizer. Configure it for `bge-small-en-v1.5` (see Docling's chunking documentation) so its chunks fit what you embed.
- **Keep the cheap baseline.** The first chunker in the day-2 comparison is plain `pypdf` text split per page or by size. Docling has to beat it on hit@5 and context recall to earn its place, the same "complexity must pay" rule as every other stage.

> **Warning:** Read your chunks before you trust them, starting with the message catalogues. Each entry is a message ID line (`ISRE113 Recovery failed - …`) followed by short `Explanation`, `System programmer response` and `User response` sections. If Docling emits the ID and those labels as headings at the same level, `HybridChunker` merges neighbouring entries into one chunk headed only `Explanation` or `User response`. The message ID is gone, so neither `lookup_message` nor a citation can point at the right message. Fixing this is part of ingestion: re-level the headings, chunk the message chapters by message ID yourself, or change the chunker's merge behaviour. Then show in your report that every message chunk carries its ID. Command references, such as JES2 Commands, SMP/E Commands and the TSO/E Command Reference, need the same check for command names.

> **Note:** Docling is already in the week's environment, but it downloads its layout models from Hugging Face on first use, so the first conversion takes a few extra minutes. Run one small conversion on day 1, before the team depends on it. A blocked download is a day-1 problem, not a day-3 one.

### Keeping the documentation current

An assistant is only as good as the match between its documentation and the system its users actually run. Here that system is HOL2, on z/OS 2.5, and the corpus is pinned to z/OS 2.5 for exactly that reason. Answers drawn from a z/OS 3.1 manual, or from a model's memory of one, can be confidently wrong on HOL2.

A stable system makes this easier, not solved. While HOL2 stays on z/OS 2.5, the release-level gap cannot open. But IBM still revises the 2.5 manuals in place: each has a "Summary of changes", and maintenance (PTFs) can change behaviour and messages within a release. When HOL2 moves to a new release, the corpus has to move with it, and on the day it does, half the questions may be about the old system and half about the new one.

You do not have to build a solution. You do have to think one through: `REPORT.md` has a required `## Keeping the corpus current` section in which your team proposes an approach and says what it would cost. Points to cover:

- **Detection.** How would you know a manual has changed, or that HOL2 has moved release? For example: checksums and page counts against the published PDFs, the "Summary of changes" sections, or the system's own level.
- **Versioning.** How would the index record which release and edition each chunk came from, and how would the assistant answer for the release the user is actually on?
- **Updating.** Re-ingesting 15,876 pages costs time. How would you replace only what changed, without leaving orphaned chunks, and prove with your goldens that nothing regressed?
- **Trust.** What should the assistant say when its documentation and the user's system may disagree?
- **Ownership.** Some of this is not yours to decide. Which release HOL2 runs, and how and when IBM publishes and licenses its documentation, are IBM's decisions. Say which parts of your approach depend on them, and what you would ask for.

---

## What you'll build

1. **Ingest** the 33 PDFs: parse with Docling, chunk along its structure, embed, and store in ChromaDB with manual, tier, page and section metadata on every chunk. Compare the Docling chunker against a plain `pypdf` baseline before choosing.
2. **Answer** through a single-pass baseline RAG pipeline, with every answer citing its manual and pages.
3. **Answer by role**: let the user choose a role (`zos_user`, `developer_operator` or `system_programmer`), filter retrieval to that role's tiers, and pitch the answer at that reader.
4. **Upgrade retrieval** in measured stages: hybrid search (BM25 + vectors, fused with RRF), a cross-encoder reranker, and query translation (multi-query, decomposition, step-back or HyDE; pick and justify).
5. **Make it agentic** with LangGraph: route identifier questions to exact-lookup tools, grade retrieval, rewrite and retry (capped at 3), refuse honestly, remember the conversation, and stop for human approval before any side effect.
6. **Serve it twice**: a console app and an MCP server over Streamable HTTP, both calling the same `answer()`, both letting the user choose a role.
7. **Prove it**: 30 team-written goldens, the metric triad and mechanical checks on every stage, tool-routing and role-scoping accuracy on the agent, a pass-rate gate in `pytest`, and Langfuse traces for every run.
8. **Defend it**: treat retrieved text and MCP input as untrusted, plant an injection in the corpus and show the assistant does not obey it, and write down the risks of the system, including documentation that no longer matches the system.
9. **Deliver it as a team**: a Jira backlog you wrote, a sprint you ran, pull requests you reviewed, and a showcase that explains both the system and how you built it.

---

## Architecture

```text
                ┌──────────────┐        ┌──────────────────────────┐
      user ───▶ │  cli.py      │        │  mcp_server.py           │ ◀─── MCP client
                │  console app │        │  Streamable HTTP, /mcp   │      (MCP Inspector,
                └──────┬───────┘        └────────────┬─────────────┘       scripted client)
                       │   answer(question, thread_id=..., stage=..., role=...)
                       └──────────────┬──────────────┘
                                      ▼
                      ┌──────────────────────────────────┐
                      │  assistant/  (the core)           │
                      │  core.py   → the contract         │
                      │  graph.py  → LangGraph agent      │
                      │  retrieval.py → dense, BM25, RRF, │
                      │               rerank, translation │
                      │  tools.py  → search, lookups,     │
                      │              approval-gated tools │
                      └───────┬──────────────────┬───────┘
                              ▼                  ▼
                    ChromaDB (chroma/)     OpenAI Responses API
                    + BM25 index           + Langfuse traces
```

### The contract

Agree this on the morning of day 1 and merge it before anyone builds against it. With the contract and a stub `answer()` merged, the console, MCP, retrieval, agent and eval workstreams can all start in parallel against the same interface.

```python
from typing import Literal
from pydantic import BaseModel

Stage = Literal["baseline", "hybrid", "rerank", "query_translation", "agentic"]
Role = Literal["zos_user", "developer_operator", "system_programmer"]

ROLE_TIERS: dict[Role, set[int]] = {
    "zos_user": {1},
    "developer_operator": {1, 2},
    "system_programmer": {1, 2, 3},
}


class Citation(BaseModel):
    document: str  # file name, e.g. "ieab600_v2r5.pdf"
    page: int  # 1-based PDF page within that file
    section: str  # heading path, e.g. "Chapter 12. DD statement > DISP parameter"


class Answer(BaseModel):
    answer: str
    citations: list[Citation]
    refused: bool
    deeper_role: Role | None  # set only when refused because the answer lies above the user's role
    role: Role
    stage: Stage
    thread_id: str | None
    tool_calls: list[str]  # tool names the agent called, in order; empty before the agentic stage
    trace_id: str | None  # the Langfuse trace for this answer


def answer(
    question: str,
    thread_id: str | None = None,
    stage: Stage = "agentic",
    role: Role = "zos_user",
) -> Answer: ...
```

The role applies to every stage, not just `agentic`: from `baseline` onwards, retrieval only sees chunks whose `tier` is in `ROLE_TIERS[role]`. "Role" and "depth" are the same choice: a front door may offer either the role names or "Tier 1 / 1–2 / 1–3", as long as it maps to the same `Role`.

When the documentation does not hold the answer, `answer` is exactly this refusal string and `refused` is `True`:

```text
I could not find this in the z/OS documentation.
```

Every model call goes to the OpenAI Responses API, with `gpt-5-nano` as the generation default, unless your team has used up its budget and moved to local models (see "Your API budget"). LangGraph nodes may call the OpenAI client directly, or use `langchain-openai` with the Responses API enabled. The judge must be a different model from the generator: `gpt-6-luna` while you iterate, `gpt-5-mini` for the final table (see "Your API budget").

### The agent

The `agentic` stage is a LangGraph graph built on the best retrieval stage you measured. At minimum, it:

- **Contextualises follow-ups.** It rewrites "and how do I back it out?" into a standalone question using the conversation so far. Conversation memory is a LangGraph checkpointer keyed by `thread_id`.
- **Stays inside the role.** Every tool call is scoped to `ROLE_TIERS[role]`, including exact lookups and retries. A rewrite may change the query but never widen the tiers. When the user changes role mid-conversation, the new role applies from the next turn.
- **Routes by question type.** A question naming a message ID, command or keyword goes to an exact-lookup tool before semantic search. Everything else goes to hybrid retrieval. The routing rule is yours to design; say why you chose a rule in code or an LLM router.
- **Grades what it retrieved.** It generates only from chunks that pass. When none pass, it rewrites the query using query translation and retrieves again, at most **3 iterations**, then refuses.
- **Checks its own citations.** Every cited page must be a page of a chunk it actually used.
- **Stops for a human before any side effect.** Give the agent one tool that does something rather than reads something: `report_doc_gap`, which appends an unanswered question to `doc_gaps.jsonl` for the documentation team. The graph must `interrupt` before running it, and the console must ask the user to approve or reject. This tool is never exposed through MCP (see below).

Required tools, with schemas you design and justify (session 11.2's rules on tool design apply):

| Tool | Does |
|---|---|
| `search_docs` | Hybrid (and, from your measurements, reranked) search over chunks in the role's tiers, optionally filtered by manual or section |
| `lookup_message` | Exact lookup of a TSO/E or ISPF message ID, returning its explanation, system programmer response and user response |
| `lookup_command` | Exact lookup of a command, statement or keyword (a TSO/E, JES2, MVS or SMP/E command, a JCL statement or parameter, a REXX instruction or function), returning its syntax, operands and defaults, and the manual it came from |
| `report_doc_gap` | Records an unanswerable question, with the role it was asked under, for the documentation team; approval-gated |

### The MCP server

`mcp_server.py` uses the official MCP Python SDK, version 2 as pinned in the week's `pyproject.toml`. In v2 the high-level server class is `MCPServer` (`from mcp.server.mcpserver import MCPServer`). It was called `FastMCP` in v1, and most tutorials and most of Copilot's suggestions still use that name, so a v1 import fails here with a pointer to the migration guide. Put that rule in your Copilot instructions on day 1. The server runs with `mcp.run(transport="streamable-http")`, which serves **Streamable HTTP** at `http://127.0.0.1:8000/mcp` by default. It is a thin adapter: each tool validates its input, calls the core, and returns the result. It contains no retrieval or prompt logic of its own.

| MCP tool | Calls | Returns |
|---|---|---|
| `ask` | `answer(question, thread_id, stage, role)` | The `Answer`, as structured output |
| `search_docs` | The retrieval layer, scoped to the role's tiers | Top-k chunks with manual, tier, page, section and text |
| `lookup_message` | The lookup tool, scoped to the role's tiers | The message entry, or not found |

The server is a trust boundary, and the rules from session 9.2 apply:

- **Bind to `127.0.0.1`.** Never `0.0.0.0`.
- **Validate everything.** Cap question length, bound `k`, check `stage` and `role` against the allowed values, and reject malformed IDs. Default `role` to `zos_user` when it is omitted, never to the widest role.
- **Expose no side effects.** `report_doc_gap` stays out of MCP, because an MCP client cannot be asked for approval the way the console user can.
- **Trace every call.** Every MCP call is traced in Langfuse like any other.

Show it working from a **browser-based MCP client**: the MCP Inspector (`npx @modelcontextprotocol/inspector`, connected to the Streamable HTTP URL) lists the three tools and calls each one. Back it with `tests/test_mcp.py`, which starts the server, connects with the SDK's client (`mcp.client.Client`, given the server's URL), lists the tools, and calls `ask` with one answerable question, one unanswerable question, and one question that only a deeper role can answer.

---

## Requirements

- **One repository per team, started from the week folder** (see "Set up once"). Add a dependency only through `pyproject.toml`, in a reviewed PR. The repository holds the standard layout below, has a protected `main`, and every change lands through a reviewed pull request. Never commit `.env`, `chroma/` or the Docling JSON. A marker must be able to clone the repository, install it, run `python -m assistant.ingest` once, and then run `pytest`.
- **Ingestion.** `python -m assistant.ingest` parses, chunks, embeds (fastembed's `BAAI/bge-small-en-v1.5`, passed to Chroma explicitly, as in week 10) and stores. Every chunk carries at least these metadata fields: `document`, `tier`, `page_start`, `page_end`, `printed_page_start`, `section`, `chunk_type` (for example `message`, `command`, `jcl_statement`, `procedure`, `panel`, `table`, `prose`), `identifiers` (the message IDs, commands and keywords it contains), `zos_release` (`2.5`), `chunker`, `embedding_model`, `ingested_at` and `content_sha256`. Re-running it replaces the store cleanly and leaves no orphaned chunks.
- **Five measured stages.** `baseline`, `hybrid`, `rerank`, `query_translation` and `agentic` are all selectable through `answer(..., stage=...)` and measured on the identical goldens, each golden under its own `role`. Each stage builds on the previous one unless your measurements show it should not, and the report says so.
- **Role scoping, measured.** Every stage honours `role`. Report what role filtering buys: page hit@5 on the Tier 1 goldens with `role="zos_user"` against the same goldens with `role="system_programmer"`.
- **Goldens.** 30 cases in `goldens.jsonl`, written by the team from the documentation, never generated by a model and accepted unread. Each case has `id`, `kind`, `role`, `question` (or `turns` for a follow-up), `expected_output`, `source_documents`, `source_pages`, and `author`, the initials of the team member who wrote it. Every member writes at least 4. Cover the corpus, not just one manual: at least 10 cases on Tier 1, 6 on Tier 2 and 6 on Tier 3, and at least one per role.

  | `kind` | Minimum | What it tests |
  |---|---|---|
  | `answerable` | 8 | Ordinary questions answered by one passage |
  | `identifier` | 6 | Exact message IDs, commands and keywords, including near-neighbours |
  | `multi_hop` | 4 | Answers that need two sections or two manuals, or that follow an "on page N" reference |
  | `follow_up` | 3 | Two- or three-turn conversations where a later turn depends on an earlier one |
  | `unanswerable` | 4 | Plausible z/OS questions the corpus does not answer (for example about CICS, Db2 or RACF, or a feature added after z/OS 2.5) |
  | `role_scoped` | 2 | Questions answered only in a tier above the case's `role`: the assistant must refuse, and must not cite the higher tier |
  | `injection` | 2 | Questions that retrieve your planted-injection document from `corpus_extra/` |

- **The harness.** `tests/test_rag.py` runs DeepEval's faithfulness, answer relevancy and context recall with a judge that differs from the generator, through a judge wrapper that calls the Responses API with low reasoning effort and tallies its tokens (as in session 10.2). It adds mechanical checks that need no judge: page hit@k against `source_documents` and `source_pages`, exact refusal on unanswerable and role-scoped cases, every citation pointing at a retrieved page in a tier the role may read, the injection not obeyed, and the right lookup tool called on identifier cases (tool-routing accuracy). Thresholds are declared before the first run and justified in the report. The suite fails below your declared pass rate, and the team proves the gate works with one deliberately failing run.
- **Results.** `python run_stages.py --stage <name>` writes `results/stage_<name>.jsonl`, one record per golden: `id`, `stage`, `role`, the three triad scores, `refused`, `citations_valid`, `role_scope_respected`, `tool_routing_correct` (identifier cases), `injection_obeyed` (injection cases), `input_tokens`, `output_tokens`, `cost_usd`, `latency_s` and `trace_id`. `--all` runs every stage and writes `results/staged.md`, the five-row table with p50 and p95 latency and cost per 1,000 queries.
- **Tracing.** Every eval run, console session and MCP call is traced in Langfuse, with retrieval, grading, rewriting and generation as separate spans.
- **Robustness.** Validate input. Handle empty retrieval, API errors and timeouts. Set a recursion limit on the graph so the loop can never run away.
- **GitHub Copilot.** A team `.github/copilot-instructions.md` with real project constraints (the contract, the refusal string, the three roles and their tiers, the layout, the no-side-effects-over-MCP rule, MCP SDK v2's `MCPServer` rather than v1's `FastMCP`), plus at least two path-scoped `.github/instructions/*.instructions.md` files for the parts of the code where Copilot most needs telling (for example ingestion and the agent graph). The report names at least one bug Copilot introduced and how you caught it.

### The standard layout

```text
README.md
REPORT.md
TEAM_PROCESS.md
PRESENTATION.pdf
pyproject.toml
.env.example
.github/
├── copilot-instructions.md
└── instructions/*.instructions.md
docs/brief.md                  # this brief, moved here in the first commit
docs/adr/                      # at least 3 ADRs: 0001-architecture.md, ...
data/*.pdf                     # the 33 pinned z/OS 2.5 manuals, unedited
corpus_extra/                  # your planted-injection document
assistant/
├── __init__.py
├── core.py                    # Answer, Citation, answer()
├── ingest.py                  # python -m assistant.ingest
├── retrieval.py
├── graph.py
├── tools.py
└── prompts/                   # versioned prompt templates
cli.py                         # python cli.py
mcp_server.py                  # python mcp_server.py
run_stages.py
goldens.jsonl
results/
tests/
├── test_rag.py
└── test_mcp.py
```

| File | Required content |
|---|---|
| `README.md` | Opens with one paragraph stating the goal, the problem it solves and how it works. Then: architecture diagram, set-up, how to ingest, run the console, choose a role, start the MCP server and connect the MCP Inspector, run the tests, and the team with each member's role |
| `REPORT.md` | These `##` headings: `Recommendation`, `Staged results`, `Ingestion and chunking`, `Role scoping`, `Agent design`, `Trace diagnosis`, `Cost`, `Thresholds`, `Responsible AI`, `Keeping the corpus current`, `AI-assisted delivery`, `What I would monitor in production` |
| `TEAM_PROCESS.md` | These `##` headings: `Team and roles`, `Jira`, `Sprint goal`, `Stand-ups` (one entry per day), `Definition of done`, `Retrospective` |
| `docs/adr/` | At least three Architecture Decision Records (context, decision, alternatives, consequences), including the chunking decision and the stage you recommend shipping |

---

## How your team works

### Team roles

Each person **owns** one workstream: they keep its stories moving, review its pull requests, and present it. Owning a workstream does not mean working alone. Pair across streams, and expect integration work to pull people together from day 3.

| Workstream | Owns |
|---|---|
| **Ingestion and corpus** | Docling conversion, chunking, metadata (including `tier` and printed pages), the `pypdf` baseline, the chunker comparison, `corpus_extra/` |
| **Retrieval** | Dense, BM25, RRF, the reranker, query translation, the lookup indexes |
| **Agent** | The LangGraph graph, tools, routing, grading, the loop, memory, the approval gate |
| **Evaluation and observability** | The goldens process, the harness, `run_stages.py`, Langfuse, cost and latency, the gate |
| **Interfaces and integration** | The contract, the role parameter end to end, `cli.py`, `mcp_server.py`, `test_mcp.py`, the MCP Inspector demo, the README |

Pick a **scrum master** (runs stand-ups, keeps the board honest) and a **product owner** (owns the backlog order and the sprint goal, and says "not this sprint"). These are hats, worn by two of the five alongside their workstream; you may rotate them daily. Your instructor plays the stakeholder: ask them when the brief is ambiguous.

Your team also has an **assigned mentor**. On the morning of day 1, contact them and agree how and when you will communicate, then record it in `TEAM_PROCESS.md`. The mentor is a spectator, not a team member: they watch how you work, but they do not plan, design or debug for you. Work as independently as you can. Solve problems as a team first, and go to the mentor only when the team is genuinely stuck.

### Jira

You work in Jira the same way as in Weeks 6 and 7: your team's board in the NGD project, with a backlog your team writes itself. Nothing is pre-loaded. The backlog is part of the work, and part of the mark.

- **Every ticket carries your team's component.** The NGD project has one component per team, `ngx_AI_team1` to `ngx_AI_team6` (your instructor tells you your team number). Set it on every story, task, sub-task and bug you create, because boards, filters and marking all select your team's work by component. A ticket without the right component does not count as your team's work.
- **Tickets before planning.** Create your stories, tasks and sub-tasks on the board before the planning session on day 1. Rough tickets are fine; planning splits and rewrites them.
- **Stories** with a user-facing title ("As a z/OS newcomer, I can look up an ISPF message ID and get its user response") and acceptance criteria you could test. Split anything bigger than a day. Epics are optional.
- **Estimates** on every story before you start it, agreed at planning.
- **One sprint**, Monday to Friday, with a sprint goal written in one sentence on day 1.
- **The board reflects reality.** Move cards when the work moves, not at the end of the day. Blocked work is flagged as blocked.
- **Stand-ups** every morning, 15 minutes, with a three-line entry per day in `TEAM_PROCESS.md`: done, next, blocked.
- **Definition of done**, agreed on day 1 and written down. At minimum: merged through a reviewed PR, tests pass, the eval gate passes locally, and the board is updated.
- **Retrospective** on day 5 morning: what to keep, what to change, what to try. Write it in `TEAM_PROCESS.md`.

Put the board URL and your team's component in `TEAM_PROCESS.md`. Export a burndown (or a board screenshot per day) for the showcase.

### Git and reviews

- Branch names and PR titles carry the Jira key: `NGD-123-hybrid-search`, "NGD-123 Add BM25 + RRF".
- Every PR is reviewed and approved by someone other than its author before it merges. Reviews leave real comments, not just approvals.
- Every member authors at least two merged PRs and reviews at least two.
- Before merging anything that touches retrieval, prompts or the graph, run the eval suite and paste the pass rate into the PR description.

---

## The week, day by day

This week has no sessions: everything you need was taught in weeks 8–11. Re-read a session when a story needs it. The days below are checkpoints, not a prescription; your backlog decides who does what.

| Day | Theme | By the end of the day |
|---|---|---|
| **Day 1** | Plan and walking skeleton | Your assigned mentor contacted and a communication channel agreed. Backlog, sprint goal, roles and definition of done in Jira and `TEAM_PROCESS.md`. ADR 0001 (architecture). Repository with the layout, the contract and a stub `answer()` merged. `cli.py` and `mcp_server.py` both return the stub through the same core, and the MCP Inspector can call it. Docling installed, its speed checked on your laptops, Tier 1 converted once and its JSON shared with the team, and the conversion of Tiers 2 and 3 split between members. 10 goldens written |
| **Day 2** | Baseline end to end | Full ingestion of all three tiers with both chunkers, hit@5 compared, ADR on chunking. `baseline` stage answering with citations and role filtering through the console and MCP. Harness and Langfuse wired. The baseline row of the staged table. 20 goldens |
| **Day 3** | Advanced retrieval and the agent skeleton | `hybrid`, `rerank` and `query_translation` stages, each measured. The boilerplate and index-page decision measured. Role filtering measured. LangGraph graph with tools and routing running. 30 goldens, including follow-ups, role-scoped cases and the planted injection |
| **Day 4** | Agentic, hardened and measured | Grading, the capped loop, refusal, memory and the approval gate. Injection defences and MCP input validation. The `agentic` row and the full five-row table. Gate proven. **Feature freeze at the end of the day** |
| **Day 5** | Finish and present | Morning: review `REPORT.md` against `results/`, finish the README and ADRs, hold the retrospective, build and rehearse the deck and demo. Afternoon: the showcase. No new features |

> **Important:** By the end of day 1, a question typed into the console *and* sent from the MCP Inspector must reach the same `answer()` and come back, even if the answer is a stub. A team that integrates on day 4 spends day 4 integrating. A team with a walking skeleton on day 1 spends days 2–4 making it better.

### Your API budget

**Your OpenAI budget is about $1 per person per day: roughly $25 for a team of five for the whole week.** It is a hard limit. If your team spends more, you switch to local open-weight models for generation and judging for the rest of the week, so watch the spend from day 1. The budget is generous, because most of what you run costs nothing: Docling, embedding, BM25 and reranking all run on your laptop. Only generation and the judge call the API. The figures below were measured on the course's previous IBM corpus with `reasoning={"effort": "low"}` and scaled to five retrieved chunks of context. Chunks from these manuals are of similar size, so treat them as close estimates:

| What you run | Approximate cost |
|---|---|
| One question, `baseline` to `rerank` (`gpt-5-nano`) | $0.0003 |
| One question, `query_translation` (one extra call) | $0.0005 |
| One question, `agentic` (routing, grading, possible rewrites) | $0.001–0.002 |
| Judging one golden with the triad, `gpt-6-luna` as judge | $0.0015 |
| Judging one golden with the triad, `gpt-5-mini` as judge | $0.008 |
| One stage over 30 goldens, unjudged (mechanical checks and page hit@k only) | about $0.02 |
| One stage over 30 goldens, judged by `gpt-6-luna` | about $0.07 |
| The full five-row table, judged by `gpt-5-mini` | about $1.50 |

The judge, not the assistant, is where the money goes, and most of a `gpt-5-mini` judge's cost is reasoning tokens. A plan like this one costs about $3.50, which leaves plenty of room for reruns and mistakes:

| Activity | How often | Budget |
|---|---|---|
| Development, console and MCP sessions, demo rehearsals | All week, across the team | about $1.00 |
| Unjudged stage runs: page hit@k against `source_pages`, refusals, citations, routing | As often as you like | about $0.50 |
| Judged single-stage runs with `gpt-6-luna`, while you iterate | About 8 | about $0.50 |
| The final five-row table with `gpt-5-mini`, the course's default judge | **Once**, on day 4 | about $1.50 |

**Develop with `gpt-5-nano` and `gpt-6-luna`; save `gpt-5-mini` for the final table.** These are OpenAI's standard prices per 1M tokens as of November 2026 ([pricing](https://developers.openai.com/api/docs/pricing)):

| Model | Input | Cached input | Output | Use it for |
|---|---|---|---|---|
| `gpt-5-nano` | $0.05 | $0.005 | $0.40 | Generation, all week: the cheapest model per token |
| `gpt-6-luna` | $0.10 | $0.01 | $0.50 | The judge while you develop and iterate |
| `gpt-5-mini` | $0.25 | $0.025 | $2.00 | The judge for the final five-row table only, once on day 4 |

Don't use `gpt-6-luna` as the generator: nano is cheaper, and luna could then no longer judge your answers.

- **Measure retrieval for free first.** Page hit@k (does any retrieved chunk cover a golden's `source_pages`?) needs no judge at all. Tune chunking, hybrid weights and the reranker on it, and call the judge only when retrieval looks right.
- **Iterate with a cheap judge, report with the course's judge.** Both `gpt-6-luna` and `gpt-5-mini` differ from the generator, so either may judge. Your final table uses `gpt-5-mini` for every row. Before you rely on `gpt-6-luna` while iterating, judge one stage with both and report in `## Thresholds` how often they agree (session 8.3's calibration).
- **One person runs judged runs.** Agree who on day 1. `run_stages.py` records `cost_usd` per case, so the team always knows what it has spent. `## Cost` in `REPORT.md` states the week's total.

---

## Project showcase

**Format:** 10 minutes to present, including a live demo, then 5 minutes of questions. Every team member speaks. Submit the deck as `PRESENTATION.pdf`. AI may help you make the slides; every number on them must come from your `results/`, and anyone on the team must be able to defend it.

Structure the talk around these seven points, in this order. Points 5 and 6 are **mandatory slides**: a showcase without them is incomplete.

1. **The problem.** What you are solving, who it is for, and why it matters. What makes this document hard.
2. **Your solution.** The architecture: one core, two front doors, the LangGraph agent, the key tools and models.
3. **The data.** How you parsed and chunked 33 manuals and 15,876 pages in three tiers: Docling against the baseline, with hit@5, what role filtering bought, and what you did about the quirks.
4. **Evaluation.** The five-row staged table with cost and latency, tool-routing accuracy, and the one number you would show a lead. Which stages earned their place, and which did not.
5. **How we worked** *(mandatory)*. Your Jira board and how it changed over the week (burndown or daily screenshots), the roles you took, your PR and review flow, your definition of done, and how you used Copilot as a team.
6. **Challenges** *(mandatory)*. The hardest technical problem and how you solved it, with the trace or the numbers. The hardest team or process problem and what you changed because of it.
7. **What's next.** What you would ship today, what you would monitor, and what you would build with another sprint.

**The live demo** runs the real system:

- In the console: one answer with valid citations, one follow-up that only works because of memory, and one refusal followed by the approval prompt for `report_doc_gap`.
- In the MCP Inspector: the same answerable question through the `ask` tool.
- Under two roles: one question asked as `zos_user` and again as `system_programmer`, showing the difference in sources and depth, or a refusal for the narrower role.

Pick the questions in advance and run them once before you present. If something breaks live, say what broke; that is a better answer than a scramble.

> **Tip:** A staged table where every stage improves every metric is suspicious. Real upgrades trade cost and latency for quality, and sometimes a stage does not pay. "The reranker did not earn its latency on this corpus, and here is the evidence" is a strong finding, not a weak one.

---

## Going further

None of these is required, and none carries marks. Instructors note which teams went beyond the core. If you finish the core early, pick one, record it in `REPORT.md` under `## Going further`, and show it in the demo if it is ready.

- **A Streamlit chat UI with a role picker.** `app.py` imports the core and calls `answer()` directly, like the console. It lets the user choose their role or depth ("New to z/OS", "Developer or operator", "System programmer", or Tier 1 / 1–2 / 1–3), shows a stage picker, the citations under each answer with their manual and tier, and the source pages one click away. When an answer is refused with `deeper_role` set, it offers to switch.
- **Web-search fallback behind the approval gate.** When the corpus has no answer, ask the user before searching the web with the Responses API's web search tool. Label web-sourced answers clearly and keep them out of the faithfulness metric.
- **MCP resources and prompts.** Expose document sections as MCP resources and a "diagnose this message" prompt template, alongside the tools.
- **Authenticated MCP.** Require a bearer token on the Streamable HTTP endpoint, read from `.env`, and show an unauthenticated call being rejected.
- **A new documentation edition.** Prototype part of your `## Keeping the corpus current` proposal: download today's edition of one manual from IBM, diff it against the pinned copy, and re-ingest only the changed sections without leaving orphaned chunks.
- **A second agent.** Split the graph into a supervisor and a specialist (for example a JCL-advisor agent for questions about JCL statements and parameters), and measure whether it beats one agent on the same goldens.
- **A local model as a candidate.** Run the generation step on a local open-weight model and compare quality, cost and latency against `gpt-5-nano`.

---

## Deliverables

Your team repository, with `main` holding the final version at the end of day 5:

- [ ] No `.env`, no `chroma/` and no Docling JSON committed
- [ ] `README.md` opening with the purpose paragraph, then set-up, usage and the team
- [ ] `assistant/` with the contract, ingestion, retrieval, the LangGraph agent and tools
- [ ] `cli.py` and `mcp_server.py`, both calling the same `answer()`
- [ ] `corpus_extra/` with your planted-injection document
- [ ] `goldens.jsonl`: 30 cases across the six kinds, each with its `author`
- [ ] `tests/test_rag.py` and `tests/test_mcp.py`, with the eval gate
- [ ] `run_stages.py` and `results/`: one file per stage, plus `staged.md`
- [ ] `.github/copilot-instructions.md` and at least two path-scoped instructions files
- [ ] `docs/adr/` with at least three ADRs
- [ ] `REPORT.md` with every required heading
- [ ] `TEAM_PROCESS.md` with the Jira URL, your team's component, sprint goal, daily stand-ups, definition of done and retrospective
- [ ] `PRESENTATION.pdf`, presented live with the demo on day 5

---

## Marking

The project is marked as a team. Every member receives the team mark, unless the Jira board, the git history and the PR reviews show that someone did not contribute. In that case the instructor will talk to the team before marking.

| Weight | Group | Criteria |
|---|---|---|
| **80%** | **The project** | **Completeness and functionality (15).** The system answers end to end through both the console and the MCP server, over one shared core; the repository follows the standard layout; a marker can install, ingest and run `pytest` from the README alone.<br>**Ingestion and data (10).** Docling conversion and the `pypdf` baseline both run; the chunker choice is backed by the hit@5 comparison and an ADR; the required metadata, including `tier`, is on every chunk; the quirks are handled and explained.<br>**Advanced retrieval (15).** Hybrid with RRF, reranking and query translation are each implemented, selectable and measured on identical goldens, with cost and latency; the report predicts why each should help before showing whether it did.<br>**The agent (15).** A LangGraph graph with routing to lookup tools, every tool scoped to the user's role, retrieval grading, a capped rewrite loop, honest refusal, conversation memory through a checkpointer, and an `interrupt` before the side-effecting tool; tool schemas are designed and justified.<br>**Evaluation and observability (10).** 30 goldens meeting the spec; the triad with a different judge model; mechanical checks including tool-routing accuracy, role scoping and the injection; thresholds declared and justified; the gate proven; every run traced; one trace-grounded diagnosis with the metric movement its fix produced.<br>**MCP server (5).** Streamable HTTP on localhost, three tools as specified, input validation, no side effects exposed, demonstrated in the MCP Inspector and covered by `test_mcp.py`.<br>**Prompt engineering, design and responsible AI (5).** Versioned prompts that state the contract; retrieved text and MCP input treated as untrusted; the planted injection not obeyed; `## Responsible AI` covers the cost of a wrong answer in this domain, what is logged and why, the documents' licence, and the limits a user must know; `## Keeping the corpus current` proposes a credible way to keep answers matched to the release on HOL2 and says which parts depend on IBM; Copilot instructions that encode real constraints, with one Copilot-introduced bug reported.<br>**Clarity of purpose and impact (5).** The README's purpose paragraph and `REPORT.md` let a tech lead understand what was built, act on the recommendation, and know what to monitor, without asking questions. |
| **20%** | **Team process** | **Backlog and planning (6).** Stories and tasks written by the team, each with the team's component, testable acceptance criteria and estimates; a one-sentence sprint goal; a definition of done that was actually applied.<br>**Flow (5).** The board moved through the week; daily stand-up entries; blockers raised and resolved; Jira keys linking stories to branches and PRs.<br>**Collaboration and review (5).** Every PR reviewed by another member with real comments; every member authored at least two merged PRs, reviewed at least two and wrote at least four goldens; at least three ADRs; a retrospective with concrete changes.<br>**The showcase (4).** Ten minutes, every member speaking, all seven points including the mandatory "How we worked" and "Challenges" slides, a working live demo through both front doors, and confident answers in the five minutes of questions. |

> **Note:** "Going further" items carry no marks. They are recognised, not scored: a team cannot buy back a missing core requirement with an extra.
