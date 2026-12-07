# 🌿 iNat in Science: Academic Citation Scraper & Contributor Showcase

An end-to-end local AI toolchain that scrapes research paper PDFs, extracts **iNaturalist observation IDs**, **usernames**, and **supplementary contributor tables**, and curates them into an interactive contributor showcase website.

Built with **IBM Docling** + **Qwen 2.5 (via Ollama on NVIDIA RTX 4060 Ti)** + **iNaturalist API v1 Ground Truth Verification**.

---

## 🚀 Key Features

1. **Wonky-Free PDF Layout Extraction (IBM Docling)**:
   - Uses deep learning layout models to overcome academic two-column text flow, hyphenated URLs, and multi-page tables.
2. **Context & Attributions Reasoning (Qwen 2.5 via Ollama)**:
   - Evaluates figure captions, acknowledgments, and body paragraphs to extract observation IDs and contributor usernames with verbatim quotes of how they were used (e.g. *morphological voucher*, *photo credit*, *range expansion*).
3. **Supplementary Material Parser**:
   - Ingests linked or uploaded `.xlsx`, `.csv`, `.tsv` supplementary tables and detects external repositories (Zenodo, Dryad, Figshare).
4. **Zero-Hallucination iNaturalist Ground Truth**:
   - Queries the official [iNaturalist API v1](https://api.inaturalist.org/v1/) to confirm observation IDs and observer usernames exist, pulling high-res taxon photos and profile details.
5. **Academic Metadata Resolution (Crossref API)**:
   - Automatically detects paper DOIs and resolves official title, author lists, journal, and publication year.
6. **Contributor Showcase Web Platform**:
   - **Check My Impact**: Search any iNaturalist `@username` to view personal scientific citations, photo vouchers, and paper excerpts.
   - **Paper Directory**: Browse indexed publications by year, journal, and citizen science impact.
   - **PDF Drag & Drop Scanner**: Upload papers directly in the browser with live stage progress.
   - **Dynamic SVG Badges**: Embeddable badges for personal websites, GitHub, or iNaturalist bios.

---

## 🛠️ Quickstart

### 1. Requirements
- Python 3.10+
- [Ollama](https://ollama.com) running locally with `qwen2.5:7b` (`ollama pull qwen2.5:7b`)
- Installed packages:
  ```powershell
  pip install docling pydantic requests openpyxl ollama fastapi uvicorn python-multipart
  ```

### 2. Launching the Web Platform
Start the showcase server:
```powershell
python -m inat_scraper.cli serve --port 8000
```
Open your browser to: **`http://localhost:8000`**

### 3. Scanning a Research Paper via CLI
Scan a PDF:
```powershell
python -m inat_scraper.cli scan path/to/paper.pdf
```

Scan a PDF with an accompanying supplementary Excel table:
```powershell
python -m inat_scraper.cli scan path/to/paper.pdf --supplementary path/to/table_s1.xlsx
```

### 4. Searching Contributor Impact via CLI
```powershell
python -m inat_scraper.cli user-impact kueda
```

View global statistics:
```powershell
python -m inat_scraper.cli stats
```

---

## 📂 Project Structure

```
inat-scraper/
├── inat_scraper/
│   ├── config.py              # Ollama, database, and API configuration
│   ├── models.py              # Pydantic schemas (Paper, Contributor, Observation, CitationLink)
│   ├── database.py            # SQLite database with relational indexing
│   ├── inat_client.py         # Official iNaturalist API client with batching
│   ├── crossref_client.py     # Crossref & DOI resolver
│   ├── supplementary.py       # Excel/CSV parser and external repository link detector
│   ├── pdf_parser.py          # IBM Docling layout & table parser
│   ├── extractor.py           # Local Qwen 2.5 structured LLM extractor
│   ├── pipeline.py            # Orchestrator connecting all components
│   ├── cli.py                 # Terminal interface (scan, serve, user-impact, stats)
│   └── web/
│       ├── app.py             # FastAPI backend REST API
│       └── static/            # Frontend single-page app (HTML/CSS/JS)
├── seed_sample_data.py        # Seeds initial real-world papers & citations
└── data/                      # SQLite database storage
```

---

## 🌿 The Verification Guarantee
No LLM output is trusted unconditionally. Every single candidate observation ID and username extracted by Qwen 2.5 is cross-referenced against `api.inaturalist.org`. If an observation ID does not exist on iNaturalist, it is discarded immediately.
