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
            print(f"Error resolving DOI '{doi}': {e}")
        return None
