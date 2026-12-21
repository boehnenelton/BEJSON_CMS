- **Domains**: `[global, document, data_bejson, branding, libraries_104]`
---
Name: BKS-1_Rule_Book-V103.md
Description: The rules only: job, value, write, gate, BookType, render, publish, conformance and error codes of BKS-1, numbered and exact. Schemas are in BKS-1_Official_Job_and_Writing_Schemas_and_Rules-V103.md.
Version: 1.0.3 (schema bks-1.0.0)
Date Created: 2026-12-05
Author: Elton Boehnen · boehnenelton2024@gmail.com · boehnenelton2024.pages.dev · github.com/boehnenelton
RELATIONAL_ID: 7e3b0c52-4a91-4d68-8f2d-1c5a9e6b3047
---

# BKS-1 Rule Book

MUST means required. A system that stores or publishes book content follows every rule below. Rule ids are stable: cite them (for example "violates W2" or "PUB1").

## How the rules are grouped

| Group | Ids | Covers |
|---|---|---|
| Job | J1 to J6 | the plan (JobMaker job) |
| Value | V1 to V11 | names, nulls, timestamps, ids, paths, derived values, hash |
| Outline and status | section C.2 | order, parents, chapter and book states |
| Write | W1 to W8 | how a book is created and changed |
| Gate | section C.4 | what a chapter must pass |
| BookType | section C.5 | type files |
| Render | R1 to R6 | exports |
| Publish | PUB1 to PUB6 | anything that goes live |
| Conformance | C1 to C4, P, L | what a stored file must pass |
| Errors | 500 to 541 | the codes |

---

## Job rules (J1 to J6)

| # | Rule |
|--:|---|
| J1 | The plan is derived from the Book Document and is **never parsed back**. Only `task_completed`, `audit_passed`, `audit_fail_reason`, `Job_Complete` and `Completion_Date` flow back (sync). |
| J2 | Plan files do not run Core's stage-0 validator (Core rejects `array` inside 104a). They are checked by the plan check **P** below. This is the only scoped exception in the standard. |
| J3 | A runner's output is **staging only**: `runs/<job slug>/<task id slug>.md` (task id lowercased, non-alphanumerics to `_`). It enters the book only through the gated ingest step. |
| J4 | Ingest: for each task that is `task_completed`, whose chapter is not yet `accepted`, and whose staged file exists: run the BookType gate; record a Generation (provider `jobrunner`); accepted or rejected as in W2; on failure set the task back to `task_completed = false`; sync; the caller commits. |
| J5 | An empty reply never completes a task, with or without an audit. No shell command is ever run for a book. A plan with a `test_cmd` column is not conforming; a legacy plan is read with `plan_normalize_legacy` (drops `Target_File` and an empty `test_cmd`, refuses a non-empty one). |
| J6 | Plan check **P**: `Records_Type` and the 11 fields exact; every row as wide as `Fields`; header set exact (keys starting `_` ignored) with the types and values above; `Creation_Date` and `Completion_Date` are `YYYY-MM-DD` (`Completion_Date` empty until complete); cell types exact (null is not accepted); `task_id` UUID and unique; `task_order` 1..N; `task_name` and the brief non-empty; context entries have exactly the keys `ref`, `text_based`, `chunks`, and references are relative; `Job_Complete` and `Completion_Date` agree with the tasks; with the Book Document supplied, task ids and order equal its writable chapters. |

---


## Value rules (V1 to V11)

| # | Rule |
|--:|---|
| V1 | Names are `snake_case` with one entity prefix (`book_`, `chapter_`, `generation_`, `export_`, `author_`, `category_`, `booktype_`, `context_`, `registry_`). |
| V2 | Suffixes: `_uuid` key, `_uuid_fk` foreign key, `_at` UTC timestamp, `_text` string, `_md` Markdown, `_flag` boolean, `_count`/`_index` integer, `_value` number, `_list` array, `_path_text` relative path, `_sha256_text` lowercase hex, `_hex` colour. |
| V3 | Absence is `null`; an empty string is an error (513). |
| V4 | Timestamps are exactly `YYYY-MM-DDTHH:MM:SSZ` (UTC). |
| V5 | UUIDs are canonical lowercase hyphenated. Keys are UUIDv4, or UUIDv5 where a stable id is needed (`uuid5(book_uuid, "part:" + title)` for parts). |
| V6 | Stored paths are relative to the project root, use `/`, never contain `..`, a drive letter or a leading slash. |
| V7 | Foreign keys end `_fk`, point at the parent's UUID and never dangle. Generations are append-only history. |
| V8 | Body normalisation: `\r\n` and `\r` to `\n`; trailing whitespace of the whole body stripped. |
| V9 | Word count: remove fenced code blocks, count whitespace-separated tokens. A fence is a line that starts with three backticks after at most three spaces (inline triple backticks and four-space indented code are counted; a four-backtick fence is a fence). |
| V10 | Derived values are recomputed on every commit and never trusted from callers: `chapter_word_count`, `book_chapter_count` (nodes that are not `part`), `book_word_count`, `book_content_sha256_text`. |
| V11 | `book_schema_version_text` and `booktype_schema_version_text` are `bks-1.0.0`; readers accept any `bks-1.*`. |

**Content hash (exact):**

```
text  = "BKS1\n" + NFC(book_title_text) + "\n"
for each Chapter row, ALL kinds including parts, in chapter_order_index order:
    text += "\x1e" + chapter_uuid + "\x1f" + (chapter_parent_uuid_fk or "") + "\x1f" + chapter_kind_text
          + "\x1f" + NFC(chapter_title_text) + "\x1f" + NFC(normalise(chapter_body_md) or "") + "\n"
book_content_sha256_text = lowercase hex SHA-256 of UTF-8(text)
```

Test vector 1 (the kit's worked example) = `87f04e7df99c0984309d5c920a4af92bacb8fccc4a51c37533865c8c301b29bd`. Not hashed: status, version, timestamps, briefs, audit fields, generations, exports.

## C.2 Outline and status

- `chapter_order_index` is one global reading order 1..N over all rows (parts included).
- Parents: `part`, `front`, `back` have none; `chapter` has none or a `part`; `section` has a `chapter`. The parent graph is a tree (checked with Core's list validator on `id`/`parent_id`). Parts are structure only and are never written.
- Chapter status: `planned` (no body) → `drafted` (body, no gate) → `accepted` (body; if audit enabled the gate passed; points at an accepted Generation for this chapter) or `rejected` (body kept, `audit_passed = false`, reason present). Parts are always `accepted` with no body.
- Book status: `draft` (no Export rows allowed) → `complete` (every writable node accepted) → `final` (hash required and correct) → `archived`.

## C.3 Write rules

| # | Rule |
|--:|---|
| W1 | The Book Document, with its full outline, exists before the first model call. |
| W2 | Every model attempt is a Generation. The gate runs in process on the staged text. Pass: `accepted`. Fail: `rejected` with the reason. A failed or empty attempt never overwrites an accepted body; a provider error is a `failed` Generation and leaves the chapter unchanged. |
| W3 | One commit path: recompute derived values, validate (C3; C4 when Export rows exist), lock, atomic replace. An invalid document is never written. |
| W4 | Resume needs only the Book Document: the next chapter is the first writable node not `accepted`. |
| W5 | The Book Document wins; plans and publications are rewritten from it, never the reverse. |
| W6 | Plans, `runs/` files and exports are derived and may be rebuilt. |
| W7 | Editing a `complete` or `final` book sets it to `draft`, bumps the patch version and deletes its Export rows. |
| W8 | Writers take the file lock and write atomically. There is no second writer. |

## C.4 Gates (in-process, declarative, never a shell)

| Rule | Meaning |
|---|---|
| `min_words` / `max_words` | word count at least / at most N |
| `must_include` | list of Markdown heading texts that must appear (case-insensitive); a heading may be indented up to three spaces and a heading inside a fenced code block does not count |
| `no_placeholders` | fails on `TODO`, `TBD`, `FIXME`, `lorem ipsum`, `[insert ...]`, `[...]` |
| `md_wellformed` | code fences balanced |

Profiles: `none` (no gate), `standard` (`min_words` + `no_placeholders`), `strict` (standard + `md_wellformed` + `must_include` the type's required sections). An unknown rule or profile is refused (537). `chapter_audit_enabled_flag = false` skips the gate.

## C.5 BookType rules

`1 <= min_chapters <= default_chapters <= max_chapters`; `required_sections` and `default_exports` are lists of non-empty strings; each default export is a valid export format; each outline item has a non-empty `title` and a `kind` of `front`, `chapter`, `section` or `back` (optional `brief`, `part`); `booktype_plan_instruction_text` contains `{chapter_count}`. Chapter limits apply when a plan is made. The outline template is a starting point (truncated, never padded).

## C.6 Render and export rules

| # | Rule |
|--:|---|
| R1 | Deterministic: same document and options give identical bytes. |
| R2 | A renderer reads only the Book Document, which must conform at C3. |
| R3 | A `draft` book is refused (539) unless a preview is requested; a preview is marked DRAFT and writes no Export row. |
| R4 | The renderer owns headings and numbering; a leading body heading that duplicates the node title is dropped; body headings are shifted under their node. |
| R5 | HTML escapes all text before adding markup; only headings, paragraphs, lists, blockquotes, fenced code, bold, italic and inline code are rendered; links are never live; no scripts, no external resources. |
| R6 | An export is rendered, written atomically, recorded as an Export row and the book committed at C4 as one operation. Re-exporting the same format and path replaces its row. An app may pass a `slug` to keep exports of same-titled books apart. |

Formats: `md`, `md_zip` (`<slug>/book.bks.bejson`, `metadata.json`, `chapters/NNN-title.md`), `html`, `txt`, `json`, `bejson`. Export path `exports/<slug>/<slug><ext>`.

## C.7 Publish rules (added in 1.0.2, from the CMS audit)

These apply to any application that publishes book content to a live target (a CMS page, a site, a feed).

| # | Rule |
|--:|---|
| PUB1 | Publish only from a book whose writable nodes are **all `accepted`**. Partial, drafted or rejected content is never published. A preview of unfinished content must be marked as unpublishable. |
| PUB2 | Model-generated and edited text is **untrusted**. Before it is stored or converted for a live target: escape raw HTML outside code, limit link and image destinations to `http`, `https`, `mailto`, anchors and relative paths (everything else becomes `#`), and re-check the converted output for blocked tags, event-handler attributes and `javascript:`/`vbscript:`/`data:` URLs, refusing to publish if any remain. The Book Document keeps the original text. |
| PUB3 | **Finalize and export (C4) before touching the live target.** Any failure aborts with an error and leaves the target unchanged; a failure must never be only logged. |
| PUB4 | Published content derives only from the book's accepted bodies. An override (text not produced by the book) is allowed only if it is escaped under PUB2 and recorded as `approved_override`. |
| PUB5 | When an accepted part changes after publication, the publication state becomes `stale`. |
| PUB6 | A provider failure never reuses a BKS error code in `generation_error_code`; use `null` or an application code (550 to 579). |

## C.8 Conformance levels

| Level | Checks |
|---|---|
| C1 Structure | Core validator passes; `Fields`/`Records_Type` equal the registry; one Book row; schema version; required fields; enumerations; timestamps, UUIDs, relative paths; no empty strings |
| C2 Integrity | keys unique; foreign keys resolve; order 1..N; tree; parent kinds; derived values correct |
| C3 Lifecycle | statuses agree with data; audit gate passed for accepted audited chapters; accepted chapters have an accepted Generation; hash correct (required when final) |
| C4 Release | exports only on complete, final or archived books; no export rendered from older content |
| P Plan | A.4 rule J6 |
| L Library file | Core validator; BEJSON 104 with the registry columns; per-row rules; C.5 |

Levels stack. Everything a system stores passes C3 (C4 once it has exports).

## C.9 Error codes (500 to 549; 550 to 579 are reserved for applications)

| Code | Name | Meaning |
|--:|---|---|
| 500 | `E_BKS_STRUCTURE` | Core validator rejected the document |
| 501 | `E_BKS_SCHEMA_MISMATCH` | Fields/Records_Type differ from the registry |
| 502 | `E_BKS_VERSION_UNSUPPORTED` | schema version not bks-1.* |
| 503 | `E_BKS_BOOK_COUNT` | not exactly one Book row |
| 510 | `E_BKS_REQUIRED_NULL` | required field is null |
| 511 | `E_BKS_ENUM_INVALID` | value outside its enumeration |
| 512 | `E_BKS_TIMESTAMP_INVALID` | not a UTC timestamp |
| 513 | `E_BKS_EMPTY_STRING` | empty string stored (use null) |
| 514 | `E_BKS_UUID_INVALID` | not a canonical UUID |
| 515 | `E_BKS_PATH_INVALID` | not a relative forward-slash path |
| 520 | `E_BKS_PK_DUPLICATE` | duplicate primary key |
| 521 | `E_BKS_FK_DANGLING` | foreign key does not resolve |
| 522 | `E_BKS_ORDER_INVALID` | order is not 1..N |
| 523 | `E_BKS_OUTLINE_INVALID` | parent graph is not a tree |
| 524 | `E_BKS_PARENT_KIND` | kind does not fit parent kind |
| 525 | `E_BKS_DERIVED_MISMATCH` | derived value wrong |
| 526 | `E_BKS_STATUS_INCONSISTENT` | status contradicts data |
| 527 | `E_BKS_GATE_NOT_PASSED` | audited chapter accepted without a passed gate |
| 528 | `E_BKS_PROVENANCE_MISSING` | accepted chapter lacks an accepted Generation |
| 529 | `E_BKS_HASH_MISMATCH` | content hash wrong or missing on a final book |
| 530 | `E_BKS_EXPORT_NOT_ALLOWED` | Export row on a book that may not have exports |
| 531 | `E_BKS_EXPORT_STALE` | Export rendered from older content |
| 532 | `E_BKS_PLAN_NOT_JOBTASK` | plan is not the 11-field JobTask schema |
| 533 | `E_BKS_PLAN_HEADER` | plan header missing/extra/mistyped, or Job_Type/Subtype not writing/book |
| 535 | `E_BKS_PLAN_CELL_SHAPE` | plan context/reference cell not an array of runner shapes |
| 536 | `E_BKS_PLAN_LINK` | plan tasks do not match the book's writable chapters |
| 537 | `E_BKS_GATE_UNKNOWN` | unknown gate rule or profile |
| 538 | `E_BKS_IMPORT_UNSUPPORTED` | import source unsupported (reserved) |
| 539 | `E_BKS_RENDER_FAILED` | renderer refused or failed |
| 540 | `E_BKS_MIGRATION_FAILED` | migration failed (reserved) |
| 541 | `E_BKS_BOOKTYPE_LIMITS` | BookType limits/outline/exports inconsistent |
| 534 | *retired* | formerly `E_BKS_TEST_CMD_FORBIDDEN`; never reused |

---

*Elton Boehnen · boehnenelton2024@gmail.com · boehnenelton2024.pages.dev · github.com/boehnenelton*
