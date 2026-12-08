# Future Setup & Self-Hosted Runner Guide

A quick reference for setting up **iNat in Science** on a new machine or GitHub repository.

---

## 1. Local Prerequisites (Windows PC)
1. **Python 3.10+** and project dependencies:
   ```powershell
   pip install docling pydantic requests openpyxl python-docx pypdfium2 ollama fastapi uvicorn python-multipart
   ```
2. **Ollama + Qwen 2.5**:
   - Install [Ollama](https://ollama.com) and make sure it is running (`ollama serve` or tray app).
   - Pull the model:
     ```powershell
     ollama pull qwen2.5:7b
     ```
3. **Allow PowerShell scripts for the runner**:
   GitHub Actions runs `shell: powershell` steps via temporary `.ps1` scripts. Enable local scripts once:
   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
   ```
   *(If running the runner service under `NETWORK SERVICE` or `SYSTEM`, run PowerShell **as Administrator** with `-Scope LocalMachine`.)*

---

## 2. Self-Hosted GitHub Actions Runner (Windows)
1. On GitHub, open **Settings → Actions → Runners → New self-hosted runner** and choose **Windows**.
2. Download and extract the runner zip into a folder (for example, `C:\actions-runner` or `C:\Users\<you>\actions-runner`), then navigate into it:
   ```powershell
   cd C:\actions-runner
   ```
3. Run the `./config.cmd ...` command shown by GitHub (includes your one-time token):
   - Accept defaults for runner group and labels (`self-hosted, Windows, X64`).
   - Answer **`Y`** when asked *"Would you like to run the runner as a service?"* (recommended so it runs automatically in the background).
   - Use your Windows user account so the service can see your `python`, CUDA GPU, and `ollama` installation.
4. **If not running as a Windows service** (or whenever you want to start it manually in a terminal):
   ```powershell
   cd C:\actions-runner
   .\run.cmd
   ```
   *(Keep that PowerShell window open while processing jobs.)*
5. Verify the runner shows **Idle** (green) under **Settings → Actions → Runners**.

---

## 3. GitHub Repository Settings Checklist

### A. GitHub Pages
- Ensure the repo is **Public** (required for GitHub Pages on free plans).
- **Settings → Pages → Build and deployment → Source**: **Deploy from a branch** → **`main`** / **`/ (root)`** → **Save**.
- Root `index.html` and `.nojekyll` serve the site directly without a separate Pages deploy Action.

### B. Actions Permissions & Policies
- **Settings → Actions → General**:
  - **Actions permissions**: **Allow all actions and reusable workflows**.
  - **Fork pull request workflows**: **Require approval for all outside collaborators**.
  - **Workflow permissions**: **Read and write permissions** + check **"Allow GitHub Actions to create and approve pull requests"** (needed for automated `reeval/` PRs).
- **Settings → Actions → Policies** (only if you want the `evaluate` PR label to auto-trigger on a public repo):
  - GitHub blocks `pull_request_target` on public repos by default. Add a **workflow execution policy** with an **Event rule** allowing `pull_request_target`, scoped via **workflow file targeting** strictly to `.github/workflows/evaluate-paper.yml`.
  - *(Alternative: leave `pull_request_target` blocked and trigger evaluations manually via **Actions → Evaluate Submitted Paper → Run workflow**.)*

### C. Branch Protection (`main`)
- **Settings → Branches** → add a rule/ruleset for `main`:
  - **Require a pull request before merging** (keeps submissions in PRs—even for maintainers).
  - **Block force pushes** and **Restrict deletions**.
  - *(Optional)* **Require status checks to pass**: add `evaluate` so PRs flagged `needs_doi_input`, `needs_review_supplementary`, or `duplicate_paper` cannot merge until resolved.

---

## 4. Day-to-Day Usage Quick Reference
- **Submit a paper**: Upload PDF (and any supplementary files) to `submissions/` on a new PR branch.
- **Evaluate an open PR**:
  - Add the **`evaluate`** label (if `pull_request_target` policy is enabled), **or**
  - Go to **Actions → Evaluate Submitted Paper → Run workflow** and enter `pr_number`.
- **If a PR is blocked**:
  - `needs_doi_input`: Add `Submitted DOI: 10.xxxx/yyyy` or `Article URL: https://...` to the PR description or a comment, then re-run.
  - `needs_review_supplementary`: Upload the supplementary file (`.xlsx`, `.csv`, `.docx`, or supplementary `.pdf`) to `submissions/` on the PR and re-run.
  - `duplicate_paper`: Paper is already indexed on `main`.
- **Re-evaluate already-merged papers**:
  - Via Actions: **Run workflow** with `pr_number` blank and `rescan_pdf` (e.g. `submissions/paper.pdf`) or `rescan_status` (`needs_doi_input`, `needs_review_supplementary`, or `all`).
  - Or locally: `python -m inat_scraper.cli rescan --pdf submissions/paper.pdf` (with optional `--doi`, `--url`, `--supplementary`).
