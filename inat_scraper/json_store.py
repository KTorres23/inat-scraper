import json
import re
from pathlib import Path
from typing import Dict, Any, List, Optional
from inat_scraper.models import ScanResult

DATA_DIR = Path("data")
PAPERS_DIR = DATA_DIR / "papers"
CONTRIBUTIONS_DIR = DATA_DIR / "contributions"


def slugify_paper_id(paper_id: str) -> str:
    """Convert a DOI or paper ID into a safe filename slug."""
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", paper_id.strip())
    return slug.strip("_") or "unknown_paper"


def determine_paper_status(result: ScanResult) -> str:
    """
    Classify paper status:
    - 'needs_doi_input': Crossref/DOI was not resolved
    - 'needs_review_supplementary': No citizen scientists credited, but unanalyzed supplementary material exists
    - 'inat_usage_only': No citizen scientists credited and no unanalyzed supplementary material
    - 'verified': Citizen scientists credited and verified
    """
    if not result.paper.doi:
        return "needs_doi_input"

    has_contributors = len(result.contributors) > 0 or len(result.citations) > 0
    if has_contributors:
        return "verified"

    has_unanalyzed_supp = any(
        item.type == "external_repository" or item.observation_count == 0
        for item in result.supplementary_items
    ) or len(result.paper.supplementary_links) > 0

    if has_unanalyzed_supp:
        return "needs_review_supplementary"

    return "inat_usage_only"


def save_scan_result_to_json(result: ScanResult, base_dir: Path = DATA_DIR) -> Dict[str, Path]:
    """
    Save ScanResult into:
    1. data/papers/<year>.json (index of papers for that year)
    2. data/contributions/<paper_slug>.json (per-paper citizen scientist contributions)
    """
    papers_dir = base_dir / "papers"
    contributions_dir = base_dir / "contributions"
    diagnostics_dir = base_dir / "diagnostics"
    papers_dir.mkdir(parents=True, exist_ok=True)
    contributions_dir.mkdir(parents=True, exist_ok=True)
    diagnostics_dir.mkdir(parents=True, exist_ok=True)

    status = determine_paper_status(result)
    year_key = str(result.paper.year) if result.paper.year else "unknown"
    paper_slug = slugify_paper_id(result.paper.id)

    # 1. Build per-paper contribution JSON
    contrib_by_username = {c.username: c for c in result.contributors}
    contributions_list: List[Dict[str, Any]] = []
    for cit in result.citations:
        contributor = contrib_by_username.get(cit.contributor_username)
        contributions_list.append({
            "inat_user_id": contributor.id if contributor else None,
            "inat_username": cit.contributor_username,
            "observation_id": cit.observation_id,
            "citation_role": cit.citation_role,
            "context_snippet": cit.context_snippet,
            "source": cit.source,
        })

    contrib_payload = {
        "paper_id": result.paper.id,
        "paper_slug": paper_slug,
        "doi": result.paper.doi,
        "title": result.paper.title,
        "year": result.paper.year,
        "journal": result.paper.journal,
        "status": status,
        "contributions": contributions_list,
    }
    contrib_path = contributions_dir / f"{paper_slug}.json"
    contrib_path.write_text(json.dumps(contrib_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # 2. Save per-paper stage diagnostics JSON for static Review Stages UI
    diagnostics_file_rel: Optional[str] = None
    diag_path: Optional[Path] = None
    if result.diagnostics:
        diag_path = diagnostics_dir / f"{paper_slug}.json"
        diag_payload = {
            "paper_id": result.paper.id,
            "paper_slug": paper_slug,
            "doi": result.paper.doi,
            "title": result.paper.title,
            "year": result.paper.year,
            "journal": result.paper.journal,
            "status": status,
            "diagnostics": result.diagnostics,
        }
        diag_path.write_text(json.dumps(diag_payload, indent=2, ensure_ascii=False), encoding="utf-8")
        diagnostics_file_rel = f"data/diagnostics/{paper_slug}.json"

    # 3. Update year-indexed papers JSON
    year_path = papers_dir / f"{year_key}.json"
    existing_papers: List[Dict[str, Any]] = []
    if year_path.exists():
        try:
            existing_papers = json.loads(year_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            existing_papers = []

    paper_summary = {
        "id": result.paper.id,
        "slug": paper_slug,
        "doi": result.paper.doi,
        "title": result.paper.title,
        "authors": result.paper.authors,
        "journal": result.paper.journal,
        "year": result.paper.year,
        "status": status,
        "contributors_count": len(result.contributors),
        "observations_count": len(result.observations),
        "contributions_file": f"data/contributions/{paper_slug}.json",
        "diagnostics_file": diagnostics_file_rel,
    }

    # Replace existing entry if same id, else append
    updated = [p for p in existing_papers if p.get("id") != result.paper.id]
    updated.append(paper_summary)
    year_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8")

    # 4. Rebuild static data/index.json manifest for frontend discovery
    index_path = rebuild_data_index(base_dir)

    return {
        "year_file": year_path,
        "contributions_file": contrib_path,
        "diagnostics_file": diag_path,
        "index_file": index_path,
    }


def rebuild_data_index(base_dir: Path = DATA_DIR) -> Path:
    """
    Rebuild data/index.json listing all available year JSON files and aggregate counts
    so a purely static web UI can discover and search all papers and contributions.
    """
    papers_dir = base_dir / "papers"
    papers_dir.mkdir(parents=True, exist_ok=True)

    years: List[str] = []
    total_papers = 0
    total_observations = 0
    status_counts: Dict[str, int] = {}

    for year_file in sorted(papers_dir.glob("*.json"), reverse=True):
        year_key = year_file.stem
        try:
            papers = json.loads(year_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            papers = []
        if not isinstance(papers, list):
            continue
        years.append(year_key)
        total_papers += len(papers)
        for p in papers:
            total_observations += int(p.get("observations_count") or 0)
            st = p.get("status") or "unknown"
            status_counts[st] = status_counts.get(st, 0) + 1

    index_payload = {
        "years": years,
        "year_files": {y: f"data/papers/{y}.json" for y in years},
        "total_papers": total_papers,
        "total_observations": total_observations,
        "status_counts": status_counts,
    }
    index_path = base_dir / "index.json"
    index_path.write_text(json.dumps(index_payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return index_path
