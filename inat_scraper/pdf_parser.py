import os
import re
from pathlib import Path
from typing import Dict, Any, List, Optional

# Fast regex for iNaturalist observation links & IDs (protocol optional)
INAT_OBS_REGEX = re.compile(r'(?:(?:https?://)?(?:www\.)?inaturalist\.org/observations/|inat\.org/(?:obs/)?|urn:catalog:iNaturalist:observations:)(\d{7,10})', re.IGNORECASE)
INAT_TEXT_MENTION_REGEX = re.compile(r'(?i)\binat(?:uralist)?\b[^\d]{0,15}(\d{7,10})')
INAT_USER_REGEX = re.compile(r'(?i)(?:user|observer|photographer|by|thanks to|courtesy of)\s+@?([a-zA-Z0-9_-]{3,30})\s+(?:on|via)\s+inat(?:uralist)?')

class DoclingPdfParser:
    def __init__(self):
        self._converter = None

    @property
    def converter(self):
        if self._converter is None:
            from docling.document_converter import DocumentConverter
            self._converter = DocumentConverter()
        return self._converter

    def parse_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """
        Converts the PDF into structured Markdown, extracted tables, and section chunks.
        """
        path = Path(pdf_path)
        if not path.exists():
            raise FileNotFoundError(f"PDF file not found: {pdf_path}")

        print(f"[Docling] Converting PDF '{path.name}' to structured document...")
        conversion_result = self.converter.convert(str(path))
        doc = conversion_result.document
        
        # Export full document as clean Markdown
        markdown_text = doc.export_to_markdown()

        # Extract structured tables
        tables_markdown = []
        for table in doc.tables:
            try:
                table_md = table.export_to_markdown()
                if table_md:
                    tables_markdown.append(table_md)
            except Exception as e:
                print(f"Warning: could not export table to markdown: {e}")

        # Extract fast heuristics from text directly
        quick_obs_ids = set()
        for match in INAT_OBS_REGEX.finditer(markdown_text):
            quick_obs_ids.add(int(match.group(1)))
        for match in INAT_TEXT_MENTION_REGEX.finditer(markdown_text):
            try:
                quick_obs_ids.add(int(match.group(1)))
            except ValueError:
                pass

        # Extract raw text from first 2 pages including running headers/marginalia via pypdfium2
        raw_header_text = ""
        try:
            import pypdfium2 as pdfium
            pdf_doc = pdfium.PdfDocument(str(path))
            for page_idx in range(min(2, len(pdf_doc))):
                raw_header_text += pdf_doc[page_idx].get_textpage().get_text_range() + "\n"
        except Exception as e:
            print(f"Notice: could not extract raw page text via pypdfium2: {e}")

        # Extract targeted sections like Acknowledgments and Materials Examined
        acknowledgments_text = self._extract_section(markdown_text, ["acknowledgments", "acknowledgements", "thanks"])
        materials_text = self._extract_section(markdown_text, ["materials examined", "specimens examined", "data availability", "supplementary", "methods"])

        return {
            "full_markdown": markdown_text,
            "raw_header_text": raw_header_text,
            "tables_markdown": tables_markdown,
            "acknowledgments": acknowledgments_text,
            "materials_examined": materials_text,
            "quick_extracted_ids": list(quick_obs_ids),
            "page_count": len(doc.pages) if hasattr(doc, "pages") else None
        }

    def _extract_section(self, text: str, keywords: List[str]) -> str:
        """
        Extracts sections matching specific header keywords.
        """
        lines = text.split("\n")
        section_lines = []
        capturing = False

        for line in lines:
            line_stripped = line.strip()
            # Check for header indicator (# or ## or uppercase)
            is_header = line_stripped.startswith("#") or (len(line_stripped) < 40 and line_stripped.isupper())
            
            if is_header:
                lower = line_stripped.lower()
                if any(kw in lower for kw in keywords):
                    capturing = True
                    section_lines.append(line)
                    continue
                elif capturing:
                    # Hit next header, stop capturing
                    break
            
            if capturing:
                section_lines.append(line)

        return "\n".join(section_lines)
