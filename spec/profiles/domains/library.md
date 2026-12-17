# OAP Domain Profile: Books, Periodicals, Papers & Digital Libraries

**Profile ID:** `oap.library@0.5`  
**Requires:** `oap.core@0.5`  
**Recommended Companion Profiles:** `oap.http-sync@0.5`, `oap.blossom@1.0`, `oap.bt-canonical@1.1`  
**Catalog Domain Byte (`oap.bitcoin-opreturn@0.5`):** `0x02` (`library`) or `0x03` (`research`)  
**Status:** Working Draft  
**Date:** `2026-12-17`  
**Author:** `@xbtoshi`

---

## 1. Scope

This domain profile standardizes bibliographic identifiers (`metadata.external_ids`), edition/translation/series `relations`, single-file (`oap:blob`) vs. multi-format preservation pack (`oap:tree`) conventions, cover `previews`, and MARC21 / BibTeX / EPUB OPF metadata mappings under `metadata.extensions["org.openarchive.biblio"]`.

An institutional or community library can run a complete, standards-compliant federated catalog using only `oap.core@0.5` + `oap.http-sync@0.5` + `oap.library@0.5` over standard HTTPS.

---

## 2. Single-File `blob` vs. Multi-File `tree` Packaging

1. **Single-File Publications (`content.kind == "blob"`, RECOMMENDED Default for Standalone Works):**
   - Individual `.epub`, `.pdf`, `.djvu`, `.cbz`, or single-file `.m4b` audiobooks SHOULD be published as `oap:blob:<alg>:<hex>` (`blake3` or `sha256` for zero-download parity with existing open library SHA-256 catalogs and Blossom servers).
2. **Multi-File Preservation Packs, Periodical Volumes & Audiobooks (`content.kind == "tree"`):**
   - Multi-chapter `.flac`/`.mp3` audiobooks, full annual journal volumes, LaTeX + dataset research bundles, or multi-format preservation folders (`epub/`, `pdf/`, `ocr-abbyy/`, `marc.xml`) use `oap:tree:<alg>:<hex>`.
   - Multi-format preservation trees SHOULD expose format `slices` (e.g., `"slice_id": "epub"`, `"slice_id": "pdf"`) so readers can fetch a single `3 MiB` EPUB without pulling a `400 MiB` archival TIFF/PDF scan folder.

---

## 3. Standard Bibliographic `metadata.external_ids`

When known, manifests populate normalized identifiers inside `metadata.external_ids`:

```json
"external_ids": {
  "isbn_13": "9780262046305",
  "isbn_10": "026204630X",
  "doi": "10.1000/xyz123",
  "issn": "0028-0836",
  "arxiv": "2401.12345v2",
  "oclc": "1245678901",
  "lccn": "2021012345",
  "wikidata": "Q123456"
}
```

- ISBN-13 / ISBN-10 values MUST strip hyphens and spaces (`9780262046305`), preserving uppercase `X` check digits on ISBN-10 and ISSN.
- DOIs MUST be stored in lowercase prefix/suffix form without URL scheme prefixes (`10.xxxx/...`).

---

## 4. Bibliographic Lineage `relations`

`oap.library@0.5` standardizes three primary bibliographic `rel` verbs (alongside core `"part_of_collection"` and `"derived_from"`):

| `rel` Verb | Meaning |
| :--- | :--- |
| `"edition_of"` | Links a revised edition (e.g., 3rd Edition to 2nd Edition) OR links an alternative format manifestation (e.g., a newly typeset EPUB manifest to an archival PDF scan manifest of the same edition). |
| `"translation_of"` | Links a translated work to the `oap-manifest:...` or `oap-item:lib:...` of the source-language edition. |
| `"part_of_collection"` | Links a book volume to a multi-volume series, a journal article/issue to a periodical title, or an item to a curated institutional collection manifest. |

---

## 5. Cover Thumbnails (`metadata.previews`)

Library catalogs SHOULD include a `"role": "cover"` entry in `metadata.previews` (`oap.core@0.5` Section 6.2) containing:
- `"inline_blurhash"` ($\le 64$ ASCII chars) for immediate zero-latency shelf rendering; and
- `"blob_id": "oap:blob:sha256:<64-char-hex>"` (or `"tree_path": "cover.webp"` for `tree` releases) referencing an external cover image (`image/webp` or `image/jpeg`, recommended width `400–800 px`). Raw Base64 image data MUST NOT be inlined in the manifest.

---

## 6. `metadata.extensions["org.openarchive.biblio"]` Schema

```json
"extensions": {
  "org.openarchive.biblio": {
    "work_type": "monograph",
    "subtitle": "Foundations and Distributed Systems",
    "contributors": [
      {
        "name": "Lamport, Leslie",
        "role": "author",
        "orcid": "0000-0000-0000-0000"
      }
    ],
    "publisher_imprint": "MIT Press",
    "publication_year": 2024,
    "publication_date": "2024-09-15",
    "edition_statement": "2nd Revised Edition",
    "languages": ["en"],
    "original_language": "en",
    "series_name": "Distributed Computing Series",
    "series_position": "4",
    "volume": "1",
    "issue": "",
    "page_count": 512,
    "format": "epub",
    "file_extension": "epub",
    "subjects_bisac": ["COM020000"],
    "subjects_lcc": ["QA76.9.D5"],
    "bibtex_type": "book"
  }
}
```

- **`work_type`:** `"monograph"` | `"edited_volume"` | `"periodical_issue"` | `"journal_article"` | `"preprint"` | `"thesis"` | `"manual"` | `"audiobook"` | `"comic"`.
- **`contributors[].role`:** MARC relator lowercase tokens (`"author"`, `"editor"`, `"translator"`, `"narrator"`, `"illustrator"`).
- **`languages`:** BCP-47 language tags (`"en"`, `"ja"`, `"zh-Hans"`, `"de"`).
- **Crosswalk Compatibility:** Maps losslessly to/from EPUB 3.3 Package Document (`OPF` Dublin Core `dc:title`, `dc:creator`, `dc:identifier`, `dc:language`), BibTeX / CSL-JSON, and MARC21 (`020` ISBN, `022` ISSN, `100`/`700` contributors, `245` title, `250` edition, `264` publication, `300` physical extent).
