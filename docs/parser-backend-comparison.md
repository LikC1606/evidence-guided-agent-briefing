# Parser Backend Comparison

This note records the current parser-backend design for `evidence-guided-agent-briefing` and a real smoke-test comparison on a public scientific PDF.

## Decision

Use both parsers, but route them differently:

- `MinerU` remains the default scientific-PDF parser.
- `Docling` is added as the broad-format parser, fallback parser, and optional cross-check parser.
- `scripts/parse_retained_doc.sh` is the preferred entry point for agent workflows.

## Routing policy

| Input / situation | Preferred parser | Reason |
|---|---|---|
| Scientific PDF | `mineru` | Stronger default fit for formulas, tables, scanned pages, multi-column papers. |
| Image or scanned PDF | `mineru` | MinerU is tuned around document OCR and scientific-paper layout. |
| HTML, Markdown, AsciiDoc, LaTeX | `docling` | Docling supports these as first-class broad-format inputs. |
| CSV, XML, JATS, XBRL | `docling` | Docling has structured-source backends. |
| DOCX, PPTX, XLSX | `docling` or `auto` | Docling is the broad-format default; MinerU can still be tested if quality matters. |
| Audio, video, WebVTT | `docling` | Docling has ASR / subtitle-oriented paths. |
| Important retained paper | `both` | Cross-check parser disagreements before trusting notes. |
| Primary parser failure | fallback | `auto` falls back to the other parser. |

## Real smoke test

PDF:

- `Attention Is All You Need`, NeurIPS 2017
- Source: `tmp/mineru-smoke/source/attention-is-all-you-need.pdf`

Command:

```bash
scripts/parse_retained_doc.sh \
  tmp/mineru-smoke/source/attention-is-all-you-need.pdf \
  /tmp/litboot-both-smoke/parsed_docs/attention \
  both
```

Comparison is now generated automatically by `both` mode. It can also be refreshed manually with:

```bash
scripts/compare_parser_outputs.sh /tmp/litboot-both-smoke/parsed_docs/attention
```

# Parser Output Comparison

- Parsed doc dir: `/tmp/litboot-both-smoke/parsed_docs/attention`

| Parser | Status | Files | Markdown/Text | JSON | Images | PDFs | Primary Lines | Headings | Table Lines |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `mineru` | present | 18 | 1 | 4 | 10 | 3 | 287 | 24 | 0 |
| `docling` | present | 2 | 1 | 1 | 0 | 0 | 286 | 25 | 44 |

## Primary Markdown Files

- `mineru`: `mineru/attention-is-all-you-need/auto/attention-is-all-you-need.md`
- `docling`: `docling/attention-is-all-you-need.md`

## Heading Preview

### mineru

- # Attention Is All You Need
- ## Abstract
- ## 1 Introduction
- ## 2 Background
- ## 3 Model Architecture
- ## 3.1 Encoder and Decoder Stacks
- ## 3.2 Attention
- ## 3.2.1 Scaled Dot-Product Attention
- ## 3.2.2 Multi-Head Attention
- ## 3.2.3 Applications of Attention in our Model
- ## 3.3 Position-wise Feed-Forward Networks
- ## 3.4 Embeddings and Softmax
- ## 3.5 Positional Encoding
- ## 4 Why Self-Attention
- ## 5 Training
- ## 5.1 Training Data and Batching
- ## 5.2 Hardware and Schedule
- ## 5.3 Optimizer
- ## 5.4 Regularization
- ## 6 Results

### docling

- ## Attention Is All You Need
- ## Abstract
- ## 1 Introduction
- ## 2 Background
- ## 3 Model Architecture
- ## 3.1 Encoder and Decoder Stacks
- ## 3.2 Attention
- ## 3.2.1 Scaled Dot-Product Attention
- ## Scaled Dot-Product Attention
- ## 3.2.2 Multi-Head Attention
- ## 3.2.3 Applications of Attention in our Model
- ## 3.3 Position-wise Feed-Forward Networks
- ## 3.4 Embeddings and Softmax
- ## 3.5 Positional Encoding
- ## 4 Why Self-Attention
- ## 5 Training
- ## 5.1 Training Data and Batching
- ## 5.2 Hardware and Schedule
- ## 5.3 Optimizer
- ## 5.4 Regularization


## Observations from this PDF

- MinerU produced a richer artifact bundle: Markdown, JSON variants, layout/span PDFs, origin PDF copy, and extracted images.
- Docling produced a compact two-file bundle: Markdown and JSON.
- Docling represented the author block as a Markdown table, which is useful structurally but introduced a duplicated author cell in this example.
- MinerU preserved a cleaner top-level title and fewer table-like lines in Markdown.
- Docling generated a much larger JSON file, which may be useful for downstream structured processing.
- Both parsers recovered the main section structure well enough for `paper_notes` drafting.

## Practical recommendation

- Use `auto` for normal workflows.
- Use `both` for papers that will influence baseline choice, benchmark interpretation, or method design.
- Prefer MinerU's Markdown as the primary text for scientific PDF notes when both parsers are present.
- Inspect Docling JSON when structure, tables, or downstream RAG/chunking are important.
- Never treat either parser output as verified evidence without checking the source document.

## Manifest contract

`parse_retained_doc.sh` writes `parser_manifest.json` on every successful run. This is the machine-readable companion to `parser_comparison.md` and should be used by downstream UI or agent stages to discover parser outputs.
