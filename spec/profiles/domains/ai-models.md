# OAP Domain Profile: AI Models, Weights, Adapters & Datasets

**Profile ID:** `oap.ai-models@0.5`  
**Requires:** `oap.core@0.5`  
**Recommended Companion Profiles:** `oap.bt-canonical@1.1`, `oap.nostr@1.0`, `oap.blossom@1.0`  
**Catalog Domain Byte (`oap.bitcoin-opreturn@0.5`):** `0x01` (`ai_models`)  
**Status:** Working Draft  
**Date:** `2026-12-17`  
**Author:** `@xbtoshi`

---

## 1. Scope

This domain profile standardizes metadata extensions (`org.openarchive.ai`), upstream Git/Hugging Face commit provenance, multi-quantization `slices`, model/dataset lineage `relations`, and pre-download unsafe-deserialization warnings for AI model repositories, LoRA/QLoRA adapters, and training/evaluation datasets.

Per `oap.core@0.5` Guardrail #3, generic OAP indexers that do not load `oap.ai-models@0.5` still validate and store AI model manifests without error.

---

## 2. Upstream Repository `provenance` Convention

When archiving or witnessing an upstream Git/Git-LFS model or dataset repository (e.g., from Hugging Face, GitHub, or Gitea) at an exact immutable commit hash, manifests populate top-level `provenance`:

```json
"provenance": {
  "upstream_source": "huggingface",
  "upstream_owner": "meta-llama",
  "upstream_repo": "Llama-3.3-70B-Instruct",
  "upstream_revision": "6f6073b423013f6a7d4d9f39144961bfbfbc386b",
  "canonical_root_name": "meta-llama--Llama-3.3-70B-Instruct@6f6073b42301",
  "witnessed_at": 1797500000
}
```

- **`canonical_root_name`:** `<upstream_owner>--<upstream_repo>@<first-12-lowercase-hex-chars-of-revision>`. When paired with `oap.bt-canonical@1.1`, this string serves directly as deterministic `info.name` in the hybrid BitTorrent v1+v2 swarm.
- **`logical_item_id` Convention:** `oap-item:ai:<owner>/<repo>` (tracking revisions across `publish` / `new_version` lifecycle events).

---

## 3. Typed AI Lineage `relations`

`oap.ai-models@0.5` defines six standardized `rel` verbs for `manifest.relations` (`target_id` SHOULD reference an `oap:tree:...`, `oap-manifest:...`, or `oap-item:ai:...`):

| `rel` Verb | Meaning |
| :--- | :--- |
| `"quantization_of"` | Post-training quantized weights (GGUF, EXL2, AWQ, GPTQ, FP8) derived from target base/instruct weights. |
| `"fine_tune_of"` | Full-parameter or merged fine-tune trained starting from target model checkpoint. |
| `"adapter_for"` | Unmerged parameter-efficient adapter (LoRA, QLoRA, DoRA, ControlNet) requiring target base model at runtime. |
| `"variant_of"` | Format conversion (e.g., PyTorch `.bin` converted to `.safetensors`), MoE merge, or pruned variant of target model. |
| `"subset_of"` | Filtered, deduplicated, or shard-sampled subset of target parent dataset. |
| `"derived_from"` | General lineage edge (synthetic distillation, merged multi-parent Soup/SLERP checkpoint). |

---

## 4. Named Sub-Tree `slices` for Partial Quantization Pulls

Multi-quantization repositories frequently bundle `200+ GiB` of distinct GGUF/EXL2 folders under one repository tree while most end users only need one quantization tier (e.g., `Q4_K_M`) plus tokenizer/config files.

Producers SHOULD declare `content.slices` matching each self-contained runnable quantization subset:

```json
"slices": [
  {
    "slice_id": "Q4_K_M",
    "description": "4-bit K-quant medium GGUF + tokenizer & config",
    "include_paths": [
      "README.md",
      "config.json",
      "tokenizer.json",
      "tokenizer_config.json",
      "Q4_K_M/"
    ],
    "file_count": 6,
    "slice_size": 42519820160
  }
]
```

Clients verify downloaded slice files directly against the manifest's `FileTree` entries (`inline` or detached `oap-treeobj`), and partial seeders advertise `["s_oap", "Q4_K_M"]` / `"available_slices": ["Q4_K_M"]` in their `location` announcements.

---

## 5. `metadata.extensions["org.openarchive.ai"]` Schema

*(Per `oap.core@0.5` Section 7.1, all numeric fields use exact integers or strings—never JSON floats—so JCS canonicalization remains strictly integer-only across languages.)*

```json
"extensions": {
  "org.openarchive.ai": {
    "artifact_kind": "model",
    "task": "text-generation",
    "modalities": ["text"],
    "architecture": "LlamaForCausalLM",
    "parameter_count": 70553706496,
    "context_length": 131072,
    "tensor_formats": ["safetensors"],
    "quantization": "BF16",
    "code_execution_risk": "none",
    "unsafe_files": []
  }
}
```

- **`artifact_kind`:** `"model"` | `"adapter"` | `"dataset"` | `"space_bundle"`.
- **`tensor_formats`:** Subset of `["safetensors", "gguf", "exl2", "onnx", "mlx", "pytorch_pickle", "parquet", "jsonl", "webdataset"]`.
- **Mandatory Code-Execution Safety Labelling (`code_execution_risk`):**
  - `"none"` — Pure data/tensor formats (`safetensors`, `gguf`, `parquet`, `jsonl`) with no custom Python loader scripts.
  - `"custom_code_present"` — Repository includes `.py` modeling/configuration files (`trust_remote_code` scripts).
  - `"pickle_deserialization"` — Repository includes `.pkl`, `.pickle`, `.pt`, or `.bin` PyTorch pickle weights capable of arbitrary code execution on load; those relative paths MUST be listed in `"unsafe_files"` (and in `content.preview_entries` when `tree_mode == "detached"`).
