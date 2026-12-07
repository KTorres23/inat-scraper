# Implementation Plan: Git-Backed JSON & GitHub Actions Architecture

## Overview
A static-first, Git-backed citizen science citation platform where research papers and contributor attributions are stored as structured JSON files, submitted via a web UI that opens GitHub Pull Requests, and evaluated via GitHub Actions using **IBM Docling**, **Qwen (via Ollama)**, and the **Crossref API**.

---

## 1. Data & Storage Layer (JSON-First)
- **Papers by Year (`data/papers/<year>.json` or `data/papers/<year>/<paper_slug>.json`)**:
  - Stores paper metadata (DOI, title, authors, journal, year, abstract), status flags, and summary counts.
- **Per-Paper Citizen Scientist Contributions (`data/contributions/<paper_slug>.json`)**:
  - Stores each credited contributor's **iNaturalist user ID** (`contributor_id`), username, and linked **observation IDs** (`observation_id`) with context/captions.
- **Paper Status & Review Flags**:
  - `inat_usage_only`: No citizen scientists credited, and no unanalyzed supplementary files exist.
  - `needs_review_supplementary`: No citizen scientists credited, but supplementary material is detected/linked and has not been analyzed yet (prompts reviewers to attach/upload supplementary files).
  - `needs_doi_input`: Crossref API lookup failed or no DOI was detected (prompts user/reviewer for manual DOI/metadata input).

---

## 2. Extraction & Evaluation Pipeline
1. **PDF Extraction (IBM Docling)**:
   - Parse uploaded PDF layout, body text, figure captions, and tables.
   - Detect external supplementary links (Zenodo, Dryad, Figshare, etc.) and local supplementary files.
2. **Local LLM Evaluation (Qwen via Ollama)**:
   - Evaluate extracted text and figure captions to identify candidate iNaturalist observation IDs, usernames, and attribution context.
3. **Metadata Resolution (Crossref API)**:
   - Extract DOI from paper text/header and query Crossref API for authoritative title, authors, journal, and year.
   - If DOI is missing or Crossref returns no match, flag the paper as `needs_doi_input`.
4. **Status Classification**:
   - If contributors/observations are found → write per-paper contribution JSON.
   - If none are found and unanalyzed supplementary material exists → mark `needs_review_supplementary`.
   - If none are found and no unanalyzed supplementary material exists → mark `inat_usage_only`.
5. **Output**:
   - Generate/update the year-indexed paper JSON and the per-paper contribution JSON.

---

## 3. Web UI (Static / Frontend-First)
- **Landing Page**:
  - Search and filter indexed papers (by title, year, journal, status) and citizen scientist contributions (by iNat user ID / username, observation ID, or paper).
  - Reads directly from the static JSON files (no live database server required).
- **Submit a Paper Flow**:
  - Drag-and-drop PDF (and optional supplementary files).
  - Submits the paper by creating a **GitHub Pull Request** (via GitHub API / OAuth or GitHub App) containing the PDF/submission payload.
  - Displays a link to the created PR and its evaluation status.

---

## 4. GitHub Actions Automation & Public-Repo Security Safeguards
- **Trigger**: `pull_request_target` with `types: [labeled]` — **only** runs when a maintainer applies the `evaluate` label (`if: github.event.label.name == 'evaluate'`).
- **Self-Hosted Runner**: Runs on the maintainer's local machine (registered as a Windows background service) so **Docling + Qwen (Ollama)** can use the local GPU.
- **Security Safeguards (Public Repo)**:
  1. **Trusted Code Only**: Checks out `main` (`github.event.pull_request.base.ref`), never the PR's untrusted branch.
  2. **Data-Only Fetch**: Only fetches submitted PDF/supplementary files from the PR's `submissions/` directory.
  3. **GitHub Repo Setting**: Enable *"Require approval for all outside collaborators"* under **Settings → Actions → General → Fork pull request workflows**.
- **Action Workflow** ([evaluate-paper.yml](file:///c:/Users/torre/repos/inat-scraper/.github/workflows/evaluate-paper.yml)):
  1. Runs the Docling + Qwen (Ollama) + Crossref pipeline on the submitted PDF.
  2. Writes the resulting year-indexed paper JSON and per-paper contribution JSON back to the PR branch (or posts a review summary/comment).
  3. Flags `needs_doi_input` or `needs_review_supplementary` in PR labels/comments if manual input or supplementary files are needed.
  4. Once merged, the updated JSONs are immediately live on the static web UI.

---

## Evaluation: How This Differs from the Current Implementation

| Dimension | Current Implementation | Proposed Plan |
| :--- | :--- | :--- |
| **Storage** | Local **SQLite** database (`inat_scraper/database.py`) | **Static JSON files**: papers grouped by year + separate per-paper contribution JSONs (`user_id` + `observation_id`). |
| **Web Architecture** | **FastAPI** backend (`inat_scraper/web/app.py`) serving API endpoints + static frontend | **Static web UI** reading JSONs directly; no persistent backend server needed for browsing/searching. |
| **Paper Submission** | Direct local PDF upload to FastAPI `/api/scan` endpoint, processed synchronously/locally | **GitHub PR-based submission**: UI opens a PR, triggering a **GitHub Action** to evaluate the paper. |
| **Compute / Execution** | Runs Docling + Qwen (Ollama) on the user's local machine/server | Runs Docling + Qwen (Ollama) inside a **GitHub Actions** workflow (note: requires a self-hosted runner or GPU-enabled runner for Ollama/Docling performance). |
| **No-Contributor Handling** | Stores paper with 0 citations; diagnostics track counts | Explicit status states: **`inat_usage_only`** vs **`needs_review_supplementary`** (when unanalyzed supplementary material exists). |
| **Missing DOI Handling** | Falls back to LLM-guessed title/year or filename | Explicitly flags **`needs_doi_input`** for manual user/reviewer input. |

### Key Trade-offs to Note
- **Hosting & Cost**: Moving from FastAPI + SQLite to static JSONs + GitHub Pages/static hosting eliminates server maintenance, and GitHub PRs give you built-in moderation/review history.
- **GitHub Actions + Ollama**: Standard GitHub-hosted runners are CPU-only and have limited RAM/disk, which can be slow for Docling + Qwen 2.5. You will likely want a **self-hosted runner** (e.g., your local machine with the RTX 4060 Ti) registered to the repo to run the Action's evaluation step.
