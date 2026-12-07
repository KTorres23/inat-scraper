import re
import requests
from typing import Optional, Dict, Any, List
from inat_scraper.config import CROSSREF_API_BASE, USER_AGENT
from inat_scraper.models import Paper

DOI_REGEX = re.compile(r'10\.\d{4,9}/[-._;()/:A-Za-z0-9]+')

def find_doi_in_text(text: str) -> Optional[str]:
    match = DOI_REGEX.search(text)
    if match:
        doi = match.group(0).rstrip('.,;)]}')
        return doi
    return None

class CrossrefClient:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT})

    def resolve_doi(self, doi: str) -> Optional[Dict[str, Any]]:
        clean_doi = doi.strip()
        match = DOI_REGEX.search(clean_doi)
        if match:
            clean_doi = match.group(0).rstrip('.,;)]}')
        elif clean_doi.startswith("https://doi.org/"):
            clean_doi = clean_doi.replace("https://doi.org/", "")
        elif clean_doi.startswith("http://doi.org/"):
            clean_doi = clean_doi.replace("http://doi.org/", "")

        url = f"{CROSSREF_API_BASE}/{clean_doi}"
        try:
            resp = self.session.get(url, timeout=10)
            if resp.status_code == 200:
                data = resp.json().get("message", {})
                
                title = "Untitled Research Paper"
                titles = data.get("title", [])
                if titles:
                    title = titles[0]

                authors = []
                for author in data.get("author", []):
                    given = author.get("given", "")
                    family = author.get("family", "")
                    full = f"{given} {family}".strip()
                    if full:
                        authors.append(full)

                journal = None
                containers = data.get("container-title", [])
                if containers:
                    journal = containers[0]

                year = None
                published = data.get("published") or data.get("published-print") or data.get("published-online")
                if published:
                    parts = published.get("date-parts", [[]])[0]
                    if parts:
                        year = parts[0]

                abstract = data.get("abstract")

                return {
                    "doi": clean_doi,
                    "title": title,
                    "authors": authors,
                    "journal": journal,
                    "year": year,
                    "abstract": abstract
                }
        except Exception as e:
            print(f"Error resolving DOI '{doi}' via Crossref: {e}")

        # Fallback to DataCite API (for Zenodo 10.5281, Figshare, Dryad, etc.)
        return self._resolve_datacite(clean_doi)

    def _resolve_datacite(self, clean_doi: str) -> Optional[Dict[str, Any]]:
        url = f"https://api.datacite.org/dois/{clean_doi}"
        try:
            resp = self.session.get(url, timeout=10)
            if resp.status_code != 200:
                return None
            attrs = resp.json().get("data", {}).get("attributes", {})
            titles = attrs.get("titles") or []
            title = titles[0].get("title") if titles else None
            authors = []
            for creator in attrs.get("creators") or []:
                name = creator.get("name") or f"{creator.get('givenName', '')} {creator.get('familyName', '')}".strip()
                if name:
                    authors.append(name)
            container = attrs.get("container") or {}
            journal = container.get("title") or attrs.get("publisher")
            year = attrs.get("publicationYear")
            descriptions = attrs.get("descriptions") or []
            abstract = descriptions[0].get("description") if descriptions else None
            if title or authors or year:
                return {
                    "doi": clean_doi,
                    "title": title or "Untitled Research Paper",
                    "authors": authors,
                    "journal": journal,
                    "year": int(year) if year else None,
                    "abstract": abstract
                }
        except Exception as e:
            print(f"Error resolving DOI '{clean_doi}' via DataCite: {e}")
        return None

    def search_by_title(self, title: str, year: Optional[int] = None) -> Optional[Dict[str, Any]]:
        """
        Fallback Crossref bibliographic lookup by title when no DOI is found in the PDF.
        Only accepts a strong title match (>= 75% word overlap).
        """
        if not title or len(title.strip()) < 10:
            return None
        try:
            params = {"query.title": title.strip(), "rows": 3}
            resp = self.session.get(CROSSREF_API_BASE, params=params, timeout=10)
            if resp.status_code != 200:
                return None
            items = resp.json().get("message", {}).get("items", [])
            query_words = {w for w in re.findall(r"[a-z0-9]+", title.lower()) if len(w) > 2}
            if not query_words:
                return None

            for item in items:
                cand_titles = item.get("title", [])
                if not cand_titles:
                    continue
                cand_title = cand_titles[0]
                cand_words = {w for w in re.findall(r"[a-z0-9]+", cand_title.lower()) if len(w) > 2}
                if not cand_words:
                    continue
                overlap = len(query_words & cand_words) / max(len(query_words), len(cand_words))
                if overlap >= 0.75 and item.get("DOI"):
                    if year:
                        pub = item.get("published") or item.get("published-print") or item.get("published-online") or {}
                        parts = pub.get("date-parts", [[]])[0]
                        if parts and abs(int(parts[0]) - int(year)) > 2:
                            continue
                    return self.resolve_doi(item["DOI"])
        except Exception as e:
            print(f"Error searching Crossref by title '{title}': {e}")
        return None
