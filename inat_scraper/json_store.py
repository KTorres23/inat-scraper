import hashlib
import json
import re
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from inat_scraper.models import ScanResult

DATA_DIR = Path("data")
PAPERS_DIR = DATA_DIR / "papers"
CONTRIBUTIONS_DIR = DATA_DIR / "contributions"


def slugify_paper_id(paper_id: str) -> str:
    """Convert a DOI or paper ID into a safe filename slug."""
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "_", paper_id.strip())
    return slug.strip("_") or "unknown_paper"


def compute_file_sha256(file_path: Path) -> Optional[str]:
    """Compute SHA-256 hex digest of a file for duplicate PDF detection."""
    if not file_path.exists() or not file_path.is_file():
        return None
    h = hashlib.sha256()
    with file_path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _normalize_title(title: Optional[str]) -> str:
    if not title:
        return ""
    return re.sub(r"[^a-z0-9]+", "", title.lower())


def list_all_indexed_papers(base_dir: Path = DATA_DIR) -> List[Tuple[Path, Dict[str, Any]]]:
    """Return all (year_file_path, paper_dict) entries across data/papers/*.json."""
    papers_dir = base_dir / "papers"
    if not papers_dir.exists():
        return []
    entries: List[Tuple[Path, Dict[str, Any]]] = []
    for year_file in sorted(papers_dir.glob("*.json")):
        try:
            items = json.loads(year_file.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    entries.append((year_file, item))
    return entries


def find_existing_paper_matches(
    paper_id: str,
    doi: Optional[str] = None,
    article_url: Optional[str] = None,
    title: Optional[str] = None,
    year: Optional[int] = None,
    pdf_sha256: Optional[str] = None,
    source_pdf: Optional[str] = None,
    base_dir: Path = DATA_DIR,
) -> List[Dict[str, Any]]:
    """
    Find existing indexed papers matching by id, DOI, article_url, PDF SHA-256,
    source PDF path, or normalized title (+ year when present).
    """
    norm_doi = doi.strip().lower() if doi else None
    norm_url = article_url.strip().rstrip("/").lower() if article_url else None
    norm_title = _normalize_title(title)
    norm_source = source_pdf.replace("\\", "/").lower() if source_pdf else None

    matches: List[Dict[str, Any]] = []
    for year_file, entry in list_all_indexed_papers(base_dir):
        reasons: List[str] = []
        if entry.get("id") == paper_id:
            reasons.append("id")
        if norm_doi and entry.get("doi") and str(entry["doi"]).strip().lower() == norm_doi:
            reasons.append("doi")
        if norm_url and entry.get("article_url") and str(entry["article_url"]).strip().rstrip("/").lower() == norm_url:
            reasons.append("article_url")
        if pdf_sha256 and entry.get("pdf_sha256") and entry["pdf_sha256"] == pdf_sha256:
            reasons.append("pdf_sha256")
        if norm_source and entry.get("source_pdf") and str(entry["source_pdf"]).replace("\\", "/").lower() == norm_source:
            reasons.append("source_pdf")

        entry_title = _normalize_title(entry.get("title"))
        if norm_title and len(norm_title) >= 20 and entry_title == norm_title:
            entry_year = entry.get("year")
            if not year or not entry_year or int(year) == int(entry_year):
                reasons.append("title")

        if reasons:
            matches.append({
                "year_file": year_file,
                "entry": entry,
                "reasons": reasons,
            })
    return matches


def _remove_stale_paper_entries(
    matches: List[Dict[str, Any]],
    keep_slug: str,
    base_dir: Path,
) -> None:
    """Remove matched stale/duplicate entries across year files and orphan JSONs."""
    if not matches:
        return

    ids_to_remove = {m["entry"].get("id") for m in matches if m["entry"].get("id")}
    slugs_to_remove = {m["entry"].get("slug") for m in matches if m["entry"].get("slug")}

    by_year_file: Dict[Path, List[Dict[str, Any]]] = {}
    for m in matches:
        by_year_file.setdefault(m["year_file"], []).append(m)

    for year_file in by_year_file:
        try:
            items = json.loads(year_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        if not isinstance(items, list):
            continue
        filtered = [
            p for p in items
            if p.get("id") not in ids_to_remove and p.get("slug") not in slugs_to_remove
        ]
        if filtered:
            year_file.write_text(json.dumps(filtered, indent=2, ensure_ascii=False), encoding="utf-8")
        else:
            year_file.unlink(missing_ok=True)

    for old_slug in slugs_to_remove:
        if old_slug and old_slug != keep_slug:
            (base_dir / "contributions" / f"{old_slug}.json").unlink(missing_ok=True)
            (base_dir / "diagnostics" / f"{old_slug}.json").unlink(missing_ok=True)


def determine_paper_status(result: ScanResult) -> str:
    """
    Classify paper status:
    - 'needs_doi_input': Neither DOI nor journal article URL was resolved
    - 'needs_review_supplementary': No citizen scientists credited, but unanalyzed supplementary material exists
    - 'inat_usage_only': No citizen scientists credited and no unanalyzed supplementary material
    - 'verified': Citizen scientists credited and verified
    """
    if not result.paper.doi and not result.paper.article_url:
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


def save_scan_result_to_json(
    result: ScanResult,
    base_dir: Path = DATA_DIR,
    source_pdf: Optional[str] = None,
    pdf_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Save ScanResult into:
    1. data/papers/<year>.json (index of papers for that year)
    2. data/contributions/<paper_slug>.json (per-paper citizen scientist contributions)
    3. data/diagnostics/<paper_slug>.json (stage diagnostics for static Review Stages UI)
    Automatically deduplicates and removes stale entries (e.g., unknown.json -> resolved year).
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

    if not pdf_sha256 and result.paper.pdf_path:
        pdf_sha256 = compute_file_sha256(Path(result.paper.pdf_path))

    rel_source_pdf = source_pdf
    if not rel_source_pdf and result.paper.pdf_path:
        try:
            rel_source_pdf = str(Path(result.paper.pdf_path).resolve().relative_to(Path.cwd().resolve())).replace("\\", "/")
        except ValueError:
            rel_source_pdf = Path(result.paper.pdf_path).name

    # Check for existing / duplicate entries across all years before writing
    existing_matches = find_existing_paper_matches(
        paper_id=result.paper.id,
        doi=result.paper.doi,
        article_url=result.paper.article_url,
        title=result.paper.title,
        year=result.paper.year,
        pdf_sha256=pdf_sha256,
        source_pdf=rel_source_pdf,
        base_dir=base_dir,
    )
    replaced_entries = [
        {
            "id": m["entry"].get("id"),
            "slug": m["entry"].get("slug"),
            "status": m["entry"].get("status"),
            "reasons": m["reasons"],
        }
        for m in existing_matches
    ]
    _remove_stale_paper_entries(existing_matches, keep_slug=paper_slug, base_dir=base_dir)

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
        "article_url": result.paper.article_url,
        "title": result.paper.title,
        "year": result.paper.year,
        "journal": result.paper.journal,
        "status": status,
        "source_pdf": rel_source_pdf,
        "pdf_sha256": pdf_sha256,
        "replaced_entries": replaced_entries,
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
        "article_url": result.paper.article_url,
        "title": result.paper.title,
        "authors": result.paper.authors,
        "journal": result.paper.journal,
        "year": result.paper.year,
        "status": status,
        "contributors_count": len(result.contributors),
        "observations_count": len(result.observations),
        "source_pdf": rel_source_pdf,
        "pdf_sha256": pdf_sha256,
        "contributions_file": f"data/contributions/{paper_slug}.json",
        "diagnostics_file": diagnostics_file_rel,
    }

    updated = [p for p in existing_papers if p.get("id") != result.paper.id and p.get("slug") != paper_slug]
    updated.append(paper_summary)
    year_path.write_text(json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8")

    # 4. Rebuild static data/index.json manifest for frontend discovery
    index_path = rebuild_data_index(base_dir)

    return {
        "year_file": year_path,
        "contributions_file": contrib_path,
        "diagnostics_file": diag_path,
        "index_file": index_path,
        "replaced_entries": replaced_entries,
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
