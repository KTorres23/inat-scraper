from typing import List, Optional, Literal
from pydantic import BaseModel, Field
from datetime import datetime

class Paper(BaseModel):
    id: str  # DOI, article URL, or slug
    doi: Optional[str] = None
    article_url: Optional[str] = None
    title: str
    authors: List[str] = []
    journal: Optional[str] = None
    year: Optional[int] = None
    abstract: Optional[str] = None
    pdf_path: Optional[str] = None
    supplementary_links: List[str] = []
    diagnostics: Optional[dict] = None
    created_at: datetime = Field(default_factory=datetime.utcnow)

class Contributor(BaseModel):
    id: int  # iNat user ID
    username: str  # iNat login handle
    name: Optional[str] = None  # Real/Display name
    icon_url: Optional[str] = None
    inat_url: str
    observations_count_in_science: int = 0
    papers_count: int = 0

class Observation(BaseModel):
    id: int  # iNaturalist observation ID
    contributor_username: str
    contributor_id: Optional[int] = None
    taxon_scientific_name: Optional[str] = None
    taxon_common_name: Optional[str] = None
    iconic_taxon_name: Optional[str] = None  # e.g., 'Insecta', 'Plantae', 'Aves', 'Fungi'
    photo_url: Optional[str] = None
    observed_on: Optional[str] = None
    place_guess: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    quality_grade: str = "research"
    inat_url: str

class CitationRole(str):
    VOUCHER_SPECIMEN = "voucher_specimen"
    PHOTO_CREDIT = "photo_credit"
    DISTRIBUTION_RECORD = "distribution_record"
    ECOLOGICAL_DATA = "ecological_data"
    ACKNOWLEDGED_CONTRIBUTOR = "acknowledged_contributor"
    GENERAL_MENTION = "general_mention"

class CitationLink(BaseModel):
    id: Optional[int] = None
    paper_id: str
    paper_title: Optional[str] = None
    observation_id: Optional[int] = None
    contributor_username: str
    citation_role: str = CitationRole.DISTRIBUTION_RECORD
    context_snippet: str
    confidence_score: float = 1.0
    verified: bool = True
    source: str = "main_paper"  # 'main_paper', 'supplementary_table', 'acknowledgments'
    created_at: datetime = Field(default_factory=datetime.utcnow)

class SupplementaryItem(BaseModel):
    filename_or_url: str
    type: Literal["excel", "csv", "tsv", "word", "docx", "pdf", "external_repository", "other"]
    observation_count: int = 0
    observations_extracted: List[int] = []
    contributors_extracted: List[str] = []

class ScanResult(BaseModel):
    paper: Paper
    observations: List[Observation] = []
    contributors: List[Contributor] = []
    citations: List[CitationLink] = []
    supplementary_items: List[SupplementaryItem] = []
    diagnostics: Optional[dict] = None
    scan_timestamp: datetime = Field(default_factory=datetime.utcnow)
