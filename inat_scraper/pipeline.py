import os
from pathlib import Path
from typing import Optional, List, Dict, Any

from inat_scraper.pdf_parser import DoclingPdfParser
from inat_scraper.extractor import OllamaExtractor
from inat_scraper.supplementary import SupplementaryParser
from inat_scraper.inat_client import InatClient
from inat_scraper.crossref_client import CrossrefClient, find_doi_in_text
from inat_scraper.database import Database
from inat_scraper.json_store import save_scan_result_to_json, compute_file_sha256
from inat_scraper.models import (
    Paper, Contributor, Observation, CitationLink, SupplementaryItem, ScanResult, CitationRole
)

class Pipeline:
    def __init__(self, db: Optional[Database] = None):
        self.db = db or Database()
        self.docling_parser = DoclingPdfParser()
        self.llm_extractor = OllamaExtractor()
        self.inat_client = InatClient()
        self.crossref_client = CrossrefClient()

    def process_paper(
        self,
        pdf_path: str,
        supplementary_paths: Optional[List[str]] = None,
        save_to_db: bool = True,
        override_doi: Optional[str] = None,
        override_url: Optional[str] = None
    ) -> ScanResult:
        """
        Executes the full extraction and curation pipeline for a research paper PDF.
        """
        pdf_file = Path(pdf_path)
        if not pdf_file.exists():
            raise FileNotFoundError(f"PDF not found at {pdf_path}")

        print(f"\n=======================================================")
        print(f"[*] Starting Pipeline for: {pdf_file.name}")
        print(f"=======================================================")

        # Step 1: Parse PDF with IBM Docling
        parsed_doc = self.docling_parser.parse_pdf(str(pdf_file))
        full_text = parsed_doc["full_markdown"]
        tables = parsed_doc["tables_markdown"]
        quick_ids = set(parsed_doc["quick_extracted_ids"])

        # Step 2: Check for supplementary material links and mentions in text
        detected_supp_links = SupplementaryParser.find_supplementary_links_in_text(full_text)
        detected_supp_mentions = SupplementaryParser.find_supplementary_mentions_in_text(full_text)
        if detected_supp_links:
            print(f"[*] Detected {len(detected_supp_links)} potential external supplementary link(s) in paper.")

        # Step 3: Parse supplementary files if provided or found next to the PDF
        supp_items: List[SupplementaryItem] = []
        supp_obs_ids = set()
        supp_contributors = set()

        all_supp_paths = list(supplementary_paths or [])
        # Check if there are .xlsx / .csv / .docx / .pdf files in the same directory with matching names
        for sibling in pdf_file.parent.glob(f"{pdf_file.stem}*"):
            if sibling.resolve() != pdf_file.resolve() and sibling.suffix.lower() in [".xlsx", ".csv", ".tsv", ".docx", ".doc", ".pdf"]:
                if str(sibling) not in all_supp_paths:
                    all_supp_paths.append(str(sibling))

        for sp in all_supp_paths:
            print(f"[*] Parsing supplementary file: {Path(sp).name}...")
            supp_item = SupplementaryParser.parse_file(sp)
            supp_items.append(supp_item)
            supp_obs_ids.update(supp_item.observations_extracted)
            supp_contributors.update(supp_item.contributors_extracted)

        # Step 4: Extract semantic mentions and context via Local LLM (Qwen 2.5 via Ollama)
        llm_findings = self.llm_extractor.extract_from_paper(
            full_text=full_text,
            tables=tables,
            acknowledgments=parsed_doc.get("acknowledgments"),
            materials=parsed_doc.get("materials_examined")
        )

        # Step 5: Resolve Paper Metadata (Crossref / DOI / Journal Article URL)
        # Always prioritize header DOI from raw PDF header text (including marginalia) or first 4000 chars over LLM guesses
        raw_header = parsed_doc.get("raw_header_text") or ""
        header_doi = find_doi_in_text(raw_header) or find_doi_in_text(full_text[:4000])
        article_url = override_url.strip() if override_url else None
        if override_doi and override_doi.strip().startswith(("http://", "https://")) and not find_doi_in_text(override_doi):
            article_url = article_url or override_doi.strip()
            override_doi = None

        doi = override_doi or header_doi or llm_findings.get("doi")
        paper_meta = {}
        if doi:
            print(f"[*] Resolving academic metadata for DOI: {doi}...")
            paper_meta = self.crossref_client.resolve_doi(doi) or {}
        elif llm_findings.get("title"):
            print(f"[*] No DOI found in text; querying Crossref by extracted title...")
            paper_meta = self.crossref_client.search_by_title(
                llm_findings["title"],
                year=llm_findings.get("year")
            ) or {}
            if paper_meta.get("doi"):
                doi = paper_meta["doi"]
                print(f"[+] Matched Crossref DOI from title: {doi}")

        if not doi and article_url:
            print(f"[*] Resolving article metadata from journal URL: {article_url}...")
            url_meta = self.crossref_client.resolve_article_url(article_url) or {}
            if url_meta.get("doi"):
                doi = url_meta["doi"]
            paper_meta = {k: v for k, v in url_meta.items() if v} if url_meta else paper_meta

        paper_id = doi or article_url or pdf_file.stem
        llm_title = llm_findings.get("title")
        if llm_title == "Extracted Paper":
            llm_title = None
        title = paper_meta.get("title") or llm_title or pdf_file.stem.replace("_", " ").title()
        authors = paper_meta.get("authors") or llm_findings.get("authors") or []
        journal = paper_meta.get("journal") or llm_findings.get("journal")
        year = paper_meta.get("year") or llm_findings.get("year")
        abstract = paper_meta.get("abstract")

        # Combine regex-detected URLs, LLM-extracted supplementary references, and explicit supplementary mentions
        llm_supp_refs = [
            str(r).strip() for r in (llm_findings.get("supplementary_references") or [])
            if isinstance(r, str) and r.strip()
        ]
        all_supp_links = list(dict.fromkeys(detected_supp_links + llm_supp_refs))
        if not all_supp_links and detected_supp_mentions:
            all_supp_links = [f"Text mention: {m}" for m in detected_supp_mentions[:3]]

        paper = Paper(
            id=paper_id,
            doi=doi,
            article_url=article_url,
            title=title,
            authors=authors,
            journal=journal,
            year=year,
            abstract=abstract,
            pdf_path=str(pdf_file.resolve()),
            supplementary_links=all_supp_links
        )

        # Step 6: Consolidate Candidate Observation IDs and Contributors
        candidate_obs_map: Dict[int, Dict[str, Any]] = {}
        
        # From quick regex
        for qid in quick_ids:
            candidate_obs_map[qid] = {
                "role": CitationRole.DISTRIBUTION_RECORD,
                "context": "Direct observation citation in paper text or embedded hyperlink",
                "source": "main_paper"
            }

        # From LLM (guard against counts like "1276 observations" by requiring >= 7 digits or explicit URL)
        for obs in llm_findings.get("observations", []):
            try:
                oid = int(obs.get("id"))
                has_explicit_url = (
                    f"observations/{oid}" in full_text
                    or f"obs/{oid}" in full_text
                    or oid in quick_ids
                )
                if oid < 1_000_000 and not has_explicit_url:
                    print(f"[!] Ignoring short numeric candidate {oid} (no explicit iNat observation URL in text).")
                    continue
                candidate_obs_map[oid] = {
                    "role": obs.get("role", CitationRole.DISTRIBUTION_RECORD),
                    "context": obs.get("context", "Cited in paper"),
                    "source": "main_paper"
                }
            except (ValueError, TypeError):
                continue

        # From supplementary files
        for soid in supp_obs_ids:
            if soid not in candidate_obs_map:
                candidate_obs_map[soid] = {
                    "role": CitationRole.DISTRIBUTION_RECORD,
                    "context": "Listed in supplementary dataset table",
                    "source": "supplementary_table"
                }

        # Step 7: Ground-Truth Validation via iNaturalist API
        print(f"[*] Validating {len(candidate_obs_map)} candidate observation(s) with iNaturalist API...")
        verified_obs_data = self.inat_client.get_observations_batch(list(candidate_obs_map.keys()))
        
        verified_observations: List[Observation] = []
        contributors_dict: Dict[str, Contributor] = {}
        citations: List[CitationLink] = []

        for oid, (obs, contributor) in verified_obs_data.items():
            verified_observations.append(obs)
            contributors_dict[contributor.username.lower()] = contributor
            
            meta = candidate_obs_map[oid]
            citations.append(CitationLink(
                paper_id=paper.id,
                paper_title=paper.title,
                observation_id=oid,
                contributor_username=contributor.username,
                citation_role=meta["role"],
                context_snippet=meta["context"],
                confidence_score=1.0,
                verified=True,
                source=meta["source"]
            ))

        # Also validate candidate usernames found in acknowledgments or credits
        candidate_usernames = set()
        for c in llm_findings.get("contributors", []):
            u = c.get("username", "").strip("@ ")
            if u and len(u) >= 3 and u.lower() not in contributors_dict:
                candidate_usernames.add((u, c.get("context", "Acknowledged in paper"), c.get("role", CitationRole.ACKNOWLEDGED_CONTRIBUTOR)))

        for u in supp_contributors:
            if u.lower() not in contributors_dict:
                candidate_usernames.add((u, "Listed as observer in supplementary table", CitationRole.ACKNOWLEDGED_CONTRIBUTOR))

        for uname, context_str, role_str in candidate_usernames:
            print(f"[*] Validating contributor handle '@{uname}' with iNaturalist API...")
            user_obj = self.inat_client.get_user(uname)
            if user_obj:
                contributors_dict[user_obj.username.lower()] = user_obj
                citations.append(CitationLink(
                    paper_id=paper.id,
                    paper_title=paper.title,
                    observation_id=None,
                    contributor_username=user_obj.username,
                    citation_role=role_str,
                    context_snippet=context_str,
                    confidence_score=0.9,
                    verified=True,
                    source="acknowledgments"
                ))

        # Build comprehensive stage diagnostics for human review
        rejected_obs_ids = [oid for oid in candidate_obs_map.keys() if oid not in verified_obs_data]
        rejected_usernames_list = [u[0] for u in candidate_usernames if u[0].lower() not in contributors_dict]

        stage_diagnostics = {
            "step_1_docling": {
                "name": "1. IBM Docling Layout & Text Extraction",
                "status": "success",
                "page_count": parsed_doc.get("page_count"),
                "total_text_chars": len(full_text),
                "header_preview": full_text[:1400],
                "detected_header_doi": header_doi,
                "tables_count": len(tables),
                "tables_preview": [t[:400] for t in tables[:2]],
                "quick_regex_observation_ids": list(quick_ids),
                "acknowledgments_found": bool(parsed_doc.get("acknowledgments")),
                "acknowledgments_preview": (parsed_doc.get("acknowledgments") or "")[:600],
                "materials_examined_found": bool(parsed_doc.get("materials_examined")),
                "materials_examined_preview": (parsed_doc.get("materials_examined") or "")[:600]
            },
            "step_2_supplementary": {
                "name": "2. Supplementary Material & External Repositories",
                "status": "success",
                "files_parsed": [Path(s.filename_or_url).name for s in supp_items],
                "detected_external_links": all_supp_links,
                "detected_text_mentions": detected_supp_mentions,
                "observations_from_supp": list(supp_obs_ids),
                "contributors_from_supp": list(supp_contributors)
            },
            "step_3_llm": {
                "name": "3. Local Qwen 2.5 Structured Reasoning (Ollama)",
                "status": "success",
                "model": self.llm_extractor.model,
                "raw_output": llm_findings,
                "candidate_observations": llm_findings.get("observations", []),
                "candidate_contributors": llm_findings.get("contributors", []),
                "llm_doi": llm_findings.get("doi"),
                "llm_title": llm_findings.get("title")
            },
            "step_4_crossref": {
                "name": "4. DOI & Academic Metadata Resolution (Crossref)",
                "status": "success" if paper_meta else "fallback",
                "header_doi": header_doi,
                "llm_doi": llm_findings.get("doi"),
                "selected_doi": doi,
                "doi_source": "Header (First Page - Priority)" if doi == header_doi else ("LLM Extraction" if doi == llm_findings.get("doi") else "PDF Filename"),
                "crossref_resolved": bool(paper_meta),
                "title": title,
                "authors": authors,
                "journal": journal,
                "year": year,
                "doi_url": f"https://doi.org/{doi}" if doi else None
            },
            "step_5_inat_ground_truth": {
                "name": "5. iNaturalist API Ground Truth Verification",
                "status": "success",
                "total_candidate_obs": len(candidate_obs_map),
                "verified_observations": [
                    {
                        "id": obs.id,
                        "taxon": obs.taxon_scientific_name,
                        "common_name": obs.taxon_common_name,
                        "observer": obs.contributor_username,
                        "photo_url": obs.photo_url,
                        "quality_grade": obs.quality_grade
                    } for obs in verified_observations
                ],
                "rejected_observation_ids": rejected_obs_ids,
                "candidate_usernames_checked": [u[0] for u in candidate_usernames],
                "verified_usernames": [c.username for c in contributors_dict.values()],
                "rejected_usernames": rejected_usernames_list
            },
            "step_6_curated_citations": {
                "name": "6. Curated Citations & Database Ingestion",
                "status": "success",
                "total_citations": len(citations),
                "citations": [
                    {
                        "contributor": c.contributor_username,
                        "observation_id": c.observation_id,
                        "role": c.citation_role,
                        "context": c.context_snippet,
                        "source": c.source
                    } for c in citations
                ],
                "saved_to_db": save_to_db
            }
        }

        paper.diagnostics = stage_diagnostics

        result = ScanResult(
            paper=paper,
            observations=verified_observations,
            contributors=list(contributors_dict.values()),
            citations=citations,
            supplementary_items=supp_items,
            diagnostics=stage_diagnostics
        )

        # Step 8: Save to Database & JSON Store
        if save_to_db:
            print(f"[*] Saving verified findings to database...")
            self.db.save_scan_result(result)

        pdf_sha256 = compute_file_sha256(pdf_file)
        json_paths = save_scan_result_to_json(result, pdf_sha256=pdf_sha256)
        if json_paths.get("replaced_entries"):
            print(f"[*] Replaced/deduplicated {len(json_paths['replaced_entries'])} existing paper entry(s).")
        print(f"[*] Saved JSON outputs: {json_paths['year_file']}, {json_paths['contributions_file']}")

        print(f"[+] Scan Complete!")
        print(f"    - Paper: {paper.title} ({paper.year or 'N/A'})")
        print(f"    - Verified Observations: {len(verified_observations)}")
        print(f"    - Verified Contributors: {len(contributors_dict)}")
        print(f"    - Citations Created: {len(citations)}")
        return result
