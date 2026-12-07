import re
import csv
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import openpyxl
from inat_scraper.models import SupplementaryItem

# Regular expressions for external supplementary repositories
SUPPLEMENTARY_URL_PATTERNS = [
    re.compile(r'https?://(?:www\.)?zenodo\.org/records?/\d+', re.IGNORECASE),
    re.compile(r'https?://(?:www\.)?doi\.org/10\.5281/zenodo\.\d+', re.IGNORECASE),
    re.compile(r'https?://(?:www\.)?datadryad\.org/(?:stash/dataset/)?doi:[^\s"\'<>]+', re.IGNORECASE),
    re.compile(r'https?://(?:www\.)?doi\.org/10\.5061/dryad\.[^\s"\'<>]+', re.IGNORECASE),
    re.compile(r'https?://(?:www\.)?figshare\.com/(?:articles|s)/[^\s"\'<>]+', re.IGNORECASE),
    re.compile(r'https?://(?:www\.)?doi\.org/10\.6084/m9\.figshare\.[^\s"\'<>]+', re.IGNORECASE),
    re.compile(r'https?://(?:www\.)?osf\.io/[a-z0-9]+', re.IGNORECASE),
    re.compile(r'https?://(?:www\.)?github\.com/[\w-]+/[\w.-]+', re.IGNORECASE),
    re.compile(r'https?://[^\s"\'<>]+\.supplementary[^\s"\'<>]*', re.IGNORECASE),
    re.compile(r'https?://[^\s"\'<>]+\.(?:xlsx|csv|tsv|zip|tar\.gz)', re.IGNORECASE),
]

SUPPLEMENTARY_PHRASE_PATTERNS = [
    re.compile(r'\bsupplementary\s+(?:data|material|materials|file|files|table|tables|information|dataset)\b', re.IGNORECASE),
    re.compile(r'\belectronic\s+supplementary\s+material\b', re.IGNORECASE),
    re.compile(r'\bsupporting\s+information\b', re.IGNORECASE),
    re.compile(r'\bappendix\s+[a-z0-9]+\b', re.IGNORECASE),
]

# Patterns for iNaturalist observation IDs inside cells
INAT_ID_PATTERN = re.compile(r'(?:inaturalist\.org/observations/|inat\.org/obs/|urn:catalog:iNaturalist:observations:)?(\d{7,10})\b')

COMMON_USER_STOPWORDS = {
    'the', 'and', 'for', 'with', 'from', 'each', 'all', 'our', 'their', 'this', 'that', 'these', 'those',
    'both', 'many', 'some', 'any', 'multiple', 'several', 'other', 'using', 'used', 'trained', 'expert',
    'experts', 'volunteer', 'volunteers', 'community', 'citizen', 'science', 'scientists', 'researchers',
    'study', 'author', 'authors', 'table', 'figure', 'paper', 'data', 'inaturalist', 'observer', 'observers',
    'animals', 'collection', 'having', 'slowly', 'anyone', 'global', 'deter', 'five', 'survey', 'sampling',
    'walking', 'comparing', 'visiting', 'slu', 'megachile', 'shutterbee', 'professionals', 'participatory', 'social'
}

class SupplementaryParser:
    @staticmethod
    def find_supplementary_links_in_text(text: str) -> List[str]:
        links = set()
        # Also test text with soft-hyphen / line-wrapped URLs joined
        normalized = re.sub(r'-\s*\n\s*', '', text)
        for source in (text, normalized):
            for pattern in SUPPLEMENTARY_URL_PATTERNS:
                for match in pattern.finditer(source):
                    clean_url = match.group(0).rstrip('.,;)]}')
                    links.add(clean_url)
        return sorted(links)

    @staticmethod
    def find_supplementary_mentions_in_text(text: str) -> List[str]:
        mentions = set()
        for pattern in SUPPLEMENTARY_PHRASE_PATTERNS:
            for match in pattern.finditer(text):
                mentions.add(match.group(0).strip())
        return sorted(mentions)

    @staticmethod
    def parse_file(file_path: str) -> SupplementaryItem:
        path = Path(file_path)
        ext = path.suffix.lower()

        if ext in ['.xlsx', '.xlsm', '.xltx']:
            return SupplementaryParser._parse_excel(path)
        elif ext in ['.csv', '.tsv', '.txt']:
            return SupplementaryParser._parse_csv_tsv(path, delimiter=',' if ext == '.csv' else '\t')
        elif ext in ['.docx', '.doc']:
            return SupplementaryParser._parse_docx(path)
        elif ext == '.pdf':
            return SupplementaryParser._parse_pdf(path)
        else:
            return SupplementaryItem(
                filename_or_url=path.name,
                type="other",
                observation_count=0
            )

    @staticmethod
    def _parse_excel(path: Path) -> SupplementaryItem:
        obs_ids = set()
        contributors = set()

        try:
            wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
            for sheetname in wb.sheetnames:
                ws = wb[sheetname]
                header = None
                id_col_indices = []
                user_col_indices = []

                for row_idx, row in enumerate(ws.iter_rows(values_only=True)):
                    if not row or all(v is None for v in row):
                        continue

                    str_row = [str(v or '').strip() for v in row]

                    if header is None:
                        # Check if this row looks like a header
                        for c_idx, val in enumerate(str_row):
                            lower_val = val.lower()
                            if any(k in lower_val for k in ['inat', 'observation', 'obs_id', 'occurrencedid', 'catalognumber']):
                                id_col_indices.append(c_idx)
                            if any(k in lower_val for k in ['observer', 'contributor', 'user', 'photographer']):
                                user_col_indices.append(c_idx)

                        if id_col_indices or user_col_indices:
                            header = str_row
                            continue

                    # If specific columns were identified, read from them
                    if id_col_indices:
                        for idx in id_col_indices:
                            if idx < len(str_row):
                                val = str_row[idx]
                                match = INAT_ID_PATTERN.search(val)
                                if match:
                                    try:
                                        obs_ids.add(int(match.group(1)))
                                    except ValueError:
                                        pass
                    else:
                        # Fallback: scan all cells for iNat links/IDs
                        for val in str_row:
                            if 'inaturalist' in val.lower() or 'inat' in val.lower():
                                match = INAT_ID_PATTERN.search(val)
                                if match:
                                    try:
                                        obs_ids.add(int(match.group(1)))
                                    except ValueError:
                                        pass

                    # Extract usernames
                    if user_col_indices:
                        for idx in user_col_indices:
                            if idx < len(str_row) and str_row[idx]:
                                u = str_row[idx].strip('@ ')
                                if len(u) >= 3 and ' ' not in u:
                                    contributors.add(u)

            wb.close()
        except Exception as e:
            print(f"Error parsing Excel file {path.name}: {e}")

        return SupplementaryItem(
            filename_or_url=path.name,
            type="excel",
            observation_count=len(obs_ids),
            observations_extracted=list(obs_ids),
            contributors_extracted=list(contributors)
        )

    @staticmethod
    def _parse_csv_tsv(path: Path, delimiter: str = ',') -> SupplementaryItem:
        obs_ids = set()
        contributors = set()

        try:
            with open(path, mode='r', encoding='utf-8', errors='ignore') as f:
                reader = csv.reader(f, delimiter=delimiter)
                header = None
                id_col_indices = []
                user_col_indices = []

                for row in reader:
                    if not row:
                        continue
                    if header is None:
                        for c_idx, val in enumerate(row):
                            lower_val = val.lower().strip()
                            if any(k in lower_val for k in ['inat', 'observation', 'obs_id', 'occurrencedid', 'catalognumber']):
                                id_col_indices.append(c_idx)
                            if any(k in lower_val for k in ['observer', 'contributor', 'user', 'photographer']):
                                user_col_indices.append(c_idx)
                        if id_col_indices or user_col_indices:
                            header = row
                            continue

                    if id_col_indices:
                        for idx in id_col_indices:
                            if idx < len(row):
                                match = INAT_ID_PATTERN.search(row[idx])
                                if match:
                                    try:
                                        obs_ids.add(int(match.group(1)))
                                    except ValueError:
                                        pass
                    else:
                        for val in row:
                            if 'inaturalist' in val.lower() or 'inat' in val.lower():
                                match = INAT_ID_PATTERN.search(val)
                                if match:
                                    try:
                                        obs_ids.add(int(match.group(1)))
                                    except ValueError:
                                        pass

                    if user_col_indices:
                        for idx in user_col_indices:
                            if idx < len(row) and row[idx]:
                                u = row[idx].strip('@ ')
                                if len(u) >= 3 and ' ' not in u:
                                    contributors.add(u)
        except Exception as e:
            print(f"Error reading CSV {path.name}: {e}")

        return SupplementaryItem(
            filename_or_url=path.name,
            type="csv" if delimiter == ',' else "tsv",
            observation_count=len(obs_ids),
            observations_extracted=list(obs_ids),
            contributors_extracted=list(contributors)
        )

    @staticmethod
    def _parse_docx(path: Path) -> SupplementaryItem:
        obs_ids = set()
        contributors = set()

        try:
            import docx
            doc = docx.Document(path)

            # 1. Check embedded hyperlinks in document relationships
            try:
                for rel_id, rel in doc.part.rels.items():
                    if hasattr(rel, 'target_ref') and rel.target_ref:
                        target = str(rel.target_ref)
                        if 'inaturalist.org' in target.lower() or 'inat.org' in target.lower():
                            for m in INAT_ID_PATTERN.finditer(target):
                                try:
                                    obs_ids.add(int(m.group(1)))
                                except ValueError:
                                    pass
            except Exception as e:
                print(f"Notice: could not inspect docx relationships: {e}")

            # 2. Check paragraphs
            user_pattern = re.compile(r'(?<![a-zA-Z0-9._%+-])@([a-zA-Z0-9_-]{3,30})(?!\.[a-zA-Z]{2,})\b')
            user_context_pattern = re.compile(r'(?i)(?:observer|contributor|photographer|user)\s*(?:name|handle|id|account)?\s*[:=]\s*@?([a-zA-Z0-9_-]{3,30})')
            user_via_inat = re.compile(r'(?i)(?:user|observer|photographer|courtesy of)\s+@?([a-zA-Z0-9_-]{3,30})\s+(?:on|via)\s+inat')
            url_obs_pattern = re.compile(r'(?:(?:https?://)?(?:www\.)?inaturalist\.org/observations/|inat\.org/(?:obs/)?|urn:catalog:iNaturalist:observations:)(\d{7,10})', re.IGNORECASE)
            text_obs_pattern = re.compile(r'(?i)\binat(?:uralist)?\b[^\d]{0,15}(\d{7,10})')
            obs_cite_pattern = re.compile(r'(?i)\b(?:inat|observation|obs)\.?\s*(?:id|no\.?|#)\s*[:#]?\s*(\d{7,10})\b')

            for p in doc.paragraphs:
                text = p.text
                if not text:
                    continue
                lower = text.lower()
                if 'inat' in lower or 'obs' in lower:
                    for m in url_obs_pattern.finditer(text):
                        try:
                            obs_ids.add(int(m.group(1)))
                        except ValueError:
                            pass
                    for m in text_obs_pattern.finditer(text):
                        try:
                            obs_ids.add(int(m.group(1)))
                        except ValueError:
                            pass
                    for m in obs_cite_pattern.finditer(text):
                        try:
                            obs_ids.add(int(m.group(1)))
                        except ValueError:
                            pass

                for m in user_pattern.finditer(text):
                    u = m.group(1).lower()
                    if u not in COMMON_USER_STOPWORDS:
                        contributors.add(m.group(1))
                for m in user_context_pattern.finditer(text):
                    u = m.group(1).strip('@ ')
                    if len(u) >= 3 and ' ' not in u and u.lower() not in COMMON_USER_STOPWORDS:
                        contributors.add(u)
                for m in user_via_inat.finditer(text):
                    u = m.group(1).strip('@ ')
                    if len(u) >= 3 and ' ' not in u and u.lower() not in COMMON_USER_STOPWORDS:
                        contributors.add(u)

            # 3. Check tables
            for table in doc.tables:
                header = None
                id_col_indices = []
                user_col_indices = []

                for row in table.rows:
                    row_vals = [cell.text.strip() for cell in row.cells]
                    if not any(row_vals):
                        continue

                    if header is None:
                        for c_idx, val in enumerate(row_vals):
                            lv = val.lower()
                            if any(k in lv for k in ['inat', 'observation', 'obs_id', 'occurrencedid', 'catalognumber', 'specimen']):
                                id_col_indices.append(c_idx)
                            if any(k in lv for k in ['observer', 'contributor', 'user', 'photographer', 'collector']):
                                user_col_indices.append(c_idx)

                        if id_col_indices or user_col_indices:
                            header = row_vals
                            continue

                    if id_col_indices:
                        for idx in id_col_indices:
                            if idx < len(row_vals):
                                val = row_vals[idx]
                                match = INAT_ID_PATTERN.search(val)
                                if match:
                                    try:
                                        obs_ids.add(int(match.group(1)))
                                    except ValueError:
                                        pass
                    else:
                        for val in row_vals:
                            if 'inaturalist' in val.lower() or 'inat' in val.lower():
                                match = INAT_ID_PATTERN.search(val)
                                if match:
                                    try:
                                        obs_ids.add(int(match.group(1)))
                                    except ValueError:
                                        pass

                    if user_col_indices:
                        for idx in user_col_indices:
                            if idx < len(row_vals) and row_vals[idx]:
                                u = row_vals[idx].strip('@ ')
                                if len(u) >= 3 and ' ' not in u and u.lower() not in COMMON_USER_STOPWORDS:
                                    contributors.add(u)

        except Exception as e:
            print(f"Error parsing Word document {path.name}: {e}")

        return SupplementaryItem(
            filename_or_url=path.name,
            type="docx",
            observation_count=len(obs_ids),
            observations_extracted=list(obs_ids),
            contributors_extracted=list(contributors)
        )

    @staticmethod
    def _parse_pdf(path: Path) -> SupplementaryItem:
        obs_ids = set()
        contributors = set()

        try:
            import pypdfium2 as pdfium
            import pypdfium2.raw as raw
            import ctypes

            pdf_doc = pdfium.PdfDocument(str(path))
            user_pattern = re.compile(r'(?<![a-zA-Z0-9._%+-])@([a-zA-Z0-9_-]{3,30})(?!\.[a-zA-Z]{2,})\b')
            user_context_pattern = re.compile(r'(?i)(?:observer|contributor|photographer|user)\s*(?:name|handle|id|account)?\s*[:=]\s*@?([a-zA-Z0-9_-]{3,30})')
            user_via_inat = re.compile(r'(?i)(?:user|observer|photographer|courtesy of)\s+@?([a-zA-Z0-9_-]{3,30})\s+(?:on|via)\s+inat')
            url_obs_pattern = re.compile(r'(?:(?:https?://)?(?:www\.)?inaturalist\.org/observations/|inat\.org/(?:obs/)?|urn:catalog:iNaturalist:observations:)(\d{7,10})', re.IGNORECASE)
            text_obs_pattern = re.compile(r'(?i)\binat(?:uralist)?\b[^\d]{0,15}(\d{7,10})')
            obs_cite_pattern = re.compile(r'(?i)\b(?:inat|observation|obs)\.?\s*(?:id|no\.?|#)\s*[:#]?\s*(\d{7,10})\b')

            for page_idx in range(len(pdf_doc)):
                page = pdf_doc[page_idx]
                tp = page.get_textpage()
                page_text = tp.get_text_range() or ""

                # 1. Inspect embedded hyperlinks on the page
                try:
                    wl = raw.FPDFLink_LoadWebLinks(tp)
                    if wl:
                        try:
                            count = raw.FPDFLink_CountWebLinks(wl)
                            for i in range(count):
                                buf = (ctypes.c_ushort * 1024)()
                                n = raw.FPDFLink_GetURL(wl, i, buf, 1024)
                                if n > 1:
                                    url = ''.join(chr(c) for c in buf[:n-1])
                                    if 'inaturalist.org' in url.lower() or 'inat.org' in url.lower():
                                        for m in url_obs_pattern.finditer(url):
                                            try:
                                                obs_ids.add(int(m.group(1)))
                                            except ValueError:
                                                pass
                        finally:
                            raw.FPDFLink_CloseWebLinks(wl)
                except Exception:
                    pass

                # 2. Extract from page text
                if page_text:
                    for m in url_obs_pattern.finditer(page_text):
                        try:
                            obs_ids.add(int(m.group(1)))
                        except ValueError:
                            pass
                    for m in text_obs_pattern.finditer(page_text):
                        try:
                            obs_ids.add(int(m.group(1)))
                        except ValueError:
                            pass
                    for m in obs_cite_pattern.finditer(page_text):
                        try:
                            obs_ids.add(int(m.group(1)))
                        except ValueError:
                            pass

                    for m in user_pattern.finditer(page_text):
                        u = m.group(1).lower()
                        if u not in COMMON_USER_STOPWORDS:
                            contributors.add(m.group(1))
                    for m in user_context_pattern.finditer(page_text):
                        u = m.group(1).strip('@ ')
                        if len(u) >= 3 and ' ' not in u and u.lower() not in COMMON_USER_STOPWORDS:
                            contributors.add(u)
                    for m in user_via_inat.finditer(page_text):
                        u = m.group(1).strip('@ ')
                        if len(u) >= 3 and ' ' not in u and u.lower() not in COMMON_USER_STOPWORDS:
                            contributors.add(u)

            pdf_doc.close()
        except Exception as e:
            print(f"Error parsing PDF supplementary file {path.name}: {e}")

        return SupplementaryItem(
            filename_or_url=path.name,
            type="pdf",
            observation_count=len(obs_ids),
            observations_extracted=list(obs_ids),
            contributors_extracted=list(contributors)
        )
