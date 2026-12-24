# Cluener

## Standalone community tools

**[Synthic Sound-B Community v0.1.0](releases/synthic-sound-b-community/v0.1.0/README.md)** — Local, operator-enabled one-shot cue board for user-authorized short WAV recordings, with CLI and MCP interfaces. Source-only starter; no recordings included. Eight native tests and simulated browser cue flow passed. [Download ZIP](https://raw.githubusercontent.com/mitty93-lang/Cluener/4693be21a788110c1f47084a7c37f9a5cc7cbae7/releases/synthic-sound-b-community/Synthic-Sound-B-Community-v0.1.0.zip) · [Release index](publication/index.json).

---

The one and only Cluener - A live AI model cloner from Synthicsoft Labs LLC

**Created by Adam Joseph Rivers, Founder & CEO of [Synthicsoft Labs](https://synthicsoftlabs.com)**

> *Cluener* = “get a clue” + *cloner* — a tongue-in-cheek name for a serious, AI model replication tool.

Open-source **free enterprise** tool.  
**Attribution to Synthicsoft Labs and Adam Joseph Rivers is required** and must remain **publicly prominent** in every use, copy, and derivative work.

---

## What it does

Cluener makes **exact copies** of supported AI models and their files. (byte-for-byte when the format allows)

It is built so that **one engine failing does not stop the job**: the launcher can run more than one internal engine and fall back automatically.

---

## The three engines

| File | Role |
|------|------|
| `Clue-ner.py` | Live in-memory model → GGUF writer |
| `Clue-ner-v2.py` | GGUF extract / extrapolate / clone / remote |
| `CluenerTest.py` | Multi-format replicator (GGUF, SafeTensors, zip, NumPy, ONNX, …) |

`run_system.py` wires these three together.

---

## Requirements

- Python 3.8+ recommended  
- `numpy` (for some paths)  
- `requests` (for download / remote)

```bash
pip install numpy requests
```

---

## Quick start

Open a terminal in the downloaded or cloned folder, then:

**Copy a model you already have for example**

```bash
python run_system.py copy path/to/model.gguf
```

**Copy into a folder you choose**

```bash
python run_system.py copy path/to/model.gguf path/to/output_folder
```

**Download a model from a URL, then copy**

```bash
python run_system.py download https://example.com/model.gguf
```

**Inspect only (no file written)**

```bash
python run_system.py inspect path/to/model.gguf
```

**Interactive menu (least technical)**

```bash
python run_system.py menu
```

**Help**

```bash
python run_system.py --help
python run_system.py --help-full
python run_system.py --attribution
```

---

## Advanced / component pass-through

```bash
python run_system.py clue-ner
python run_system.py clue-ner-v2 model.gguf out.gguf
python run_system.py clue-ner-v2 --remote https://.../model.gguf
python run_system.py cluener model.safetensors out.safetensors
python run_system.py cluener --inspect model.gguf
python run_system.py all-local model.gguf output_dir
```

---

## Supported formats so far

- GGUF  
- SafeTensors  
- PyTorch zip (`.pt` / `.pth` / `.bin` / checkpoints)  
- NumPy `.npy` / `.npz`  
- Keras zip  
- ONNX / protobuf  
- Generic zip / binary block fallback  

---

## Reliability design

- **Redundant engines** on `copy` / `all-local` / `download`: primary multi-format engine, then GGUF-oriented fallback.  
- **Clear messages** on missing files, permission issues, and engine failures.  
- **No silent success**: exit codes report whether continuity was verified.  
- **Attribution** printed on normal completion and on failure paths.

Exit codes:

| Code | Meaning |
|------|---------|
| 0 | Success |
| 1 | Usage / user error |
| 2 | Attempted but continuity not verified |
| 3 | All engines failed |

---

## Attribution (required)

```
Cluener · Synthicsoft Labs · https://synthicsoftlabs.com
Created by Adam Joseph Rivers, Founder & CEO
Open-source free enterprise tool — attribution required and must remain
publicly prominent in all use, copies, and derivative works.
```

Removing or obscuring this attribution is not permitted under the terms of use of this project.

See also: `ATTRIBUTION.txt`

---

## Project layout

```
unified_replicator/
  Clue-ner.py          ← original engine (unchanged)
  Clue-ner-v2.py       ← original engine (unchanged)
  CluenerTest.py       ← original engine (unchanged)
  run_system.py        ← launcher / wiring only
  README.md            ← this guide
  ATTRIBUTION.txt      ← required attribution notice
  LICENSE.txt          ← license + attribution terms
  fixtures/            ← optional small test files
  output/              ← default output directory
```

---

## License & terms

See `LICENSE.txt`. In short: free to use for enterprise and other purposes, provided that **attribution to Synthicsoft Labs and Adam Joseph Rivers remains in place and publicly prominent** at all times.

---

*Synthicsoft Labs · Adam Joseph Rivers · https://synthicsoftlabs.com*
