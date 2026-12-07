import json
import re
from typing import Dict, Any, List, Optional
import ollama
from inat_scraper.config import OLLAMA_HOST, OLLAMA_MODEL
from inat_scraper.crossref_client import find_doi_in_text

EXTRACTION_SYSTEM_PROMPT = """You are an expert scientific literature data extraction system specializing in biodiversity research and citizen science (specifically iNaturalist).

Your task is to analyze scientific paper text, tables, figure captions, and acknowledgments to find:
1. Academic paper metadata (DOI, title, authors, journal, year) of the MAIN SUBJECT PAPER described in the PAPER HEADER, NEVER for any cited reference papers or papers in the bibliography.
2. Explicit mentions or citations of iNaturalist observations (observation IDs or URLs) used in this study.
3. Explicit mentions or credits to iNaturalist observers, photographers, or contributors (usernames, real names, or handles).
4. Mentions of supplementary materials containing datasets, lists of observation IDs, or contributor information.
5. The specific context/quote explaining how each observation or contributor's data was used (e.g. morphological voucher, photo credit, distribution/occurrence record, molecular sequencing).

Return ONLY valid JSON matching this schema:
{
  "doi": "10.xxxx/real_doi_or_null",
  "title": "Exact Title of the main paper",
  "authors": ["Author 1", "Author 2"],
  "journal": "Journal name or null",
  "year": 2024,
  "observations": [],
  "contributors": [],
  "supplementary_references": []
}

CRITICAL RULES (PREVENT DUMMY PLACEHOLDERS & ZERO-HALLUCINATION REQUIREMENT):
1. If the paper discusses citizen science or iNaturalist in general, but does NOT cite specific numeric observation IDs (e.g. 143704890), you MUST return an empty list: "observations": []
2. If no specific iNaturalist observer usernames or photographers are credited, you MUST return an empty list: "contributors": []
3. If no supplementary dataset files/links are mentioned, return: "supplementary_references": []
4. NEVER return dummy or placeholder values like 12345678, 1234567, 0, "10.1007/...", or "inat_username_or_handle".
5. For "doi", only return the real DOI string if found in the text (e.g. "10.1007/s10531-025-03105-x"). If no valid DOI is in the text, return null.
"""

class OllamaExtractor:
    def __init__(self, model: str = OLLAMA_MODEL, host: str = OLLAMA_HOST):
        self.model = model
        self.host = host
        self.client = ollama.Client(host=self.host)

    def extract_from_paper(
        self,
        full_text: str,
        tables: List[str] = None,
        acknowledgments: Optional[str] = None,
        materials: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Sends the parsed paper sections and tables to the local Qwen model for structured extraction.
        """
        # Focus on the most information-dense sections to fit context window smoothly
        relevant_text = self._prepare_context(full_text, tables or [], acknowledgments, materials)
        
        prompt = f"""Analyze the following research paper excerpt and extract all iNaturalist citations, contributors, and metadata according to the instructions:

--- PAPER EXCERPT ---
{relevant_text}
--- END EXCERPT ---

Return ONLY the JSON object."""

        print(f"[Ollama] Calling local model '{self.model}' for structured citation extraction...")
        try:
            response = self.client.chat(
                model=self.model,
                messages=[
                    {"role": "system", "content": EXTRACTION_SYSTEM_PROMPT},
                    {"role": "user", "content": prompt}
                ],
                format="json",
                options={
                    "temperature": 0.1,  # Low temperature for strict factual extraction
                    "num_ctx": 16384     # Generous context window supported on RTX 4060 Ti
                }
            )

            raw_content = response["message"]["content"]
            parsed_json = json.loads(raw_content)
            if not isinstance(parsed_json, dict):
                parsed_json = {}

            # Post-process: Clean and validate DOI
            raw_doi = parsed_json.get("doi")
            if isinstance(raw_doi, str):
                if any(dummy in raw_doi for dummy in ["...", "xxxx", "real_doi", "example", "null"]):
                    parsed_json["doi"] = None
                else:
                    parsed_json["doi"] = find_doi_in_text(raw_doi)
            else:
                parsed_json["doi"] = None

            # Normalize observations (handle dict, int, or str entries from LLM)
            clean_obs = []
            for o in (parsed_json.get("observations") or []):
                if isinstance(o, dict):
                    raw_id = o.get("id")
                    obs_dict = o
                elif isinstance(o, (int, str)):
                    m = re.search(r'(\d{5,10})', str(o))
                    if not m:
                        continue
                    raw_id = m.group(1)
                    obs_dict = {"id": int(raw_id), "context": "Mentioned in paper text", "role": "distribution_record"}
                else:
                    continue

                try:
                    oid = int(raw_id)
                    if oid in [0, 1, 1234567, 12345678, 123456789, 99999999]:
                        continue
                    obs_dict["id"] = oid
                    clean_obs.append(obs_dict)
                except (ValueError, TypeError):
                    continue
            parsed_json["observations"] = clean_obs

            # Normalize contributors (handle dict or str entries from LLM)
            clean_contribs = []
            for c in (parsed_json.get("contributors") or []):
                if isinstance(c, dict):
                    u = str(c.get("username", "")).strip("@ ").lower()
                    c_dict = c
                elif isinstance(c, str):
                    u = c.strip("@ ").lower()
                    c_dict = {"username": u, "context": "Credited in paper text", "role": "acknowledged_contributor"}
                else:
                    continue

                if not u or u in ["inat_username_or_handle", "username", "handle", "actual_username", "none", "null"]:
                    continue
                c_dict["username"] = u
                clean_contribs.append(c_dict)
            parsed_json["contributors"] = clean_contribs

            return parsed_json

        except Exception as e:
            print(f"[Ollama] Error during model extraction: {e}")
            # Fallback with rule-based extraction
            return self._fallback_extraction(full_text)

    def _prepare_context(
        self,
        full_text: str,
        tables: List[str],
        acknowledgments: Optional[str] = None,
        materials: Optional[str] = None
    ) -> str:
        """
        Constructs a focused prompt containing the paper header, mentions of iNaturalist,
        acknowledgments, and relevant tables. Explicitly strips the reference list to avoid
        hallucinating cited papers as the main paper.
        """
        header = full_text[:3500]  # Title, authors, abstract, DOI

        # Strip bibliography / references list so cited papers aren't mistaken for the paper itself
        body_text = full_text
        for ref_heading in ["\n# References", "\n## References", "\nReferences\n", "\nLiterature Cited", "\nBibliography"]:
            ref_idx = body_text.rfind(ref_heading)
            if ref_idx != -1 and ref_idx > 3000:
                body_text = body_text[:ref_idx]
                break
        
        # Find paragraphs mentioning inat in main body only
        paragraphs = body_text.split("\n\n")
        mention_paragraphs = []
        for p in paragraphs:
            lower = p.lower()
            if any(term in lower for term in ["inaturalist", "inat", "citizen science", "gbif", "participatory"]):
                mention_paragraphs.append(p.strip())

        # Include tables mentioning inat
        relevant_tables = []
        for t in tables:
            if any(term in t.lower() for term in ["inat", "observation", "catalog", "specimen"]):
                relevant_tables.append(t[:2000])

        context_parts = [
            "=== PAPER HEADER & ABSTRACT (MAIN ARTICLE METADATA) ===",
            header,
            "\n=== MENTIONS & PARAGRAPHS CITING CITIZEN SCIENCE / iNATURALIST ===",
            "\n\n".join(mention_paragraphs[:15]),
        ]

        if relevant_tables:
            context_parts.append("\n=== RELEVANT TABLES ===")
            context_parts.append("\n\n".join(relevant_tables[:3]))

        # Include acknowledgments & materials examined
        if acknowledgments or materials:
            context_parts.append("\n=== ACKNOWLEDGMENTS & MATERIALS EXAMINED ===")
            if acknowledgments:
                context_parts.append(acknowledgments[:2500])
            if materials:
                context_parts.append(materials[:2500])
        else:
            # Fall back to end of body text before references
            context_parts.append("\n=== ACKNOWLEDGMENTS / DATA AVAILABILITY ===")
            context_parts.append(body_text[-3000:])

        combined = "\n".join(context_parts)
        # Cap at ~28,000 characters to stay well within local context
        return combined[:28000]

    def _fallback_extraction(self, text: str) -> Dict[str, Any]:
        """
        Heuristic fallback if LLM is unavailable or fails.
        """
        doi = find_doi_in_text(text)
        title = None
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("#"):
                candidate = stripped.lstrip("#").strip()
                if len(candidate) > 8:
                    title = candidate
                    break
        return {
            "doi": doi,
            "title": title,
            "authors": [],
            "journal": None,
            "year": None,
            "observations": [],
            "contributors": [],
            "supplementary_references": []
        }
