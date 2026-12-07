# iNaturalist Research Citation Scraper & Contributor Showcase
## Brainstorming & Implementation Plan

---

### 1. Vision & Core Value Proposition

Every year, thousands of peer-reviewed papers use citizen science observations from **iNaturalist** for taxonomy, species distribution modeling, range expansions, phenology, and biodiversity tracking. However:
- **Contributors rarely know** their photos or observation records contributed to scientific discoveries.
- Papers cite iNaturalist in widely disparate ways: direct observation URLs, usernames in acknowledgments, tabular observation IDs in text, GBIF `occurrenceID`s (`urn:catalog:iNaturalist:observations:...`), or uploaded supplementary Excel/CSV datasets.

**Our Goal:**
Build an end-to-end toolchain that:
1. **Scrapes & Parses** research papers (PDFs + Supplementary files) to extract iNaturalist observation IDs, URLs, observer usernames, and mentions.
2. **Enriches** matches via the iNaturalist API and academic APIs (Crossref / OpenAlex / Semantic Scholar) to fetch photos, taxa, paper metadata, and citation context.
3. **Curates & Verifies** extracted links (automated heuristics + optional human-in-the-loop validation).
4. **Hosts a Contributor Showcase Website** where any iNaturalist user can search their handle, discover the scientific papers citing their observations, view photo showcases, and generate shareable badges.

---

### 2. Deep Dive: How Papers Cite iNaturalist (Brainstorming Patterns)

To design an effective scraper, we must understand the diverse citation patterns in academic literature:

| Citation Pattern | Example in Literature | Extraction Strategy |
| :--- | :--- | :--- |
| **Direct Observation URLs** | `https://www.inaturalist.org/observations/12345678` or `inat.org/obs/12345678` | Regex on PDF text & embedded PDF links (`pdf.get_links()`). |
| **Observation IDs in Tables/Text** | "iNaturalist observation #18492031", "iNat ID: 94827104" | Regex pattern matching `(?:inat(?:uralist)?|observation)[\s#:]*(\d{7,10})`. |
| **Darwin Core / GBIF occurrenceID** | `urn:catalog:iNaturalist:observations:12345678` | Regex on URN formats found in GBIF-backed papers. |
| **Observer Usernames in Acknowledgments** | "We thank iNaturalist users @leafhopper_fan and Jane Doe (janedoe92) for permissions..." | NLP / regex targeting acknowledgments section and "@" handles or phrases mentioning iNat users. |
| **Project URLs** | `https://www.inaturalist.org/projects/moths-of-ontario` | Regex for project slugs; query iNat API for observations in that project if referenced as dataset. |
| **Supplementary Spreadsheets (.xlsx, .csv, .tsv)** | Datasets containing columns like `iNat_ID`, `Observation_Number`, `URL`, `Observer` | Download paper supplements, parse tabular headers, extract matching columns. |
| **Photo Figure Credits** | "Figure 3. Specimen photographed by jsmith via iNaturalist." | Caption parser checking Figure/Plate captions for "iNaturalist" or "iNat". |

---

### 3. System Architecture

```mermaid
flowchart TD
    subgraph Ingestion ["1. Paper Ingestion & Parsing"]
        PDF[Research Paper PDF] --> PDFParser[PDF Text & Link Extractor\n(PyMuPDF / pdfplumber)]
        PDF --> SuppFinder[Supplementary Material Resolver\n(DOIs, Zenodo, Dryad, Publisher Links)]
        SuppFinder --> SuppParser[Spreadsheet / Table Parser\n(.xlsx, .csv, .tsv)]
    end

    subgraph Extractor ["2. Pattern Matching & NLP"]
        PDFParser --> RegexEngine[Pattern Matcher\nURLs, Obs IDs, URNs]
        SuppParser --> RegexEngine
        PDFParser --> AckParser[Section Parser: Acknowledgments & Captions]
        AckParser --> UserExtractor[Username & Credit Extractor]
    end

    subgraph Enrichment ["3. Metadata & API Enrichment"]
        RegexEngine & UserExtractor --> iNatAPI[iNaturalist API v1\n/observations/{id}, /users/{login}]
        PDF --> DOIResolver[Crossref / OpenAlex API\nTitle, Authors, Journal, Year, DOI]
        iNatAPI & DOIResolver --> Normalizer[Data Normalizer & Context Builder]
    end

    subgraph Storage ["4. Storage & Curation"]
        Normalizer --> DB[(Database: SQLite / PostgreSQL)]
        DB --> CurationUI[Curation & Review Dashboard]
    end

    subgraph Showcase ["5. Contributor Web Platform"]
        DB --> PublicAPI[REST API / Fast API]
        PublicAPI --> WebApp[Showcase Web Application]
        WebApp --> UserSearch[User Search: '@username']
        WebApp --> PaperDirectory[Browse Papers by Taxon & Year]
        WebApp --> BadgeGen[Shareable Profile Badges & Cards]
    end
```

---

### 4. Data Models

```typescript
// Core Entities
interface Paper {
  id: string;
  doi: string;
  title: string;
  authors: string[];
  journal: string;
  year: number;
  abstract?: string;
  pdfUrl?: string;
  supplementaryUrls: string[];
  created_at: string;
}

interface Contributor {
  id: string; // iNat user ID
  username: string; // iNat login
  name?: string; // Display name
  avatarUrl?: string;
  observationCountInScience: number;
  papersCount: number;
}

interface Observation {
  id: number; // iNat observation ID
  contributorId: string;
  taxonName: string;
  commonName?: string;
  photoUrl?: string;
  observedOn?: string;
  placeGuess?: string;
  latitude?: number;
  longitude?: number;
  qualityGrade: "research" | "needs_id" | "casual";
  inatUrl: string;
}

interface CitationLink {
  id: string;
  paperId: string;
  observationId?: number;
  contributorId: string;
  citationType: "direct_observation" | "photo_credit" | "acknowledgment" | "dataset_row";
  contextSnippet: string; // The sentence or table excerpt where it was mentioned
  confidenceScore: number; // 0.0 - 1.0
  verified: boolean;
}
```

---

### 5. Multi-Phase Implementation Plan

#### Phase 1: Core CLI Scraper Engine (Python)
- **PDF Extraction**:
  - Use `PyMuPDF` (`fitz`) for blazing fast text and embedded hyperlink extraction.
  - Extract observation URLs: `https?:\/\/(?:www\.)?inaturalist\.org\/observations\/(\d+)`
  - Extract iNat shortlinks: `inat\.org\/(?:obs\/)?(\d+)`
  - Extract Darwin Core / GBIF occurrence URNs: `urn:catalog:iNaturalist:observations:(\d+)`
  - Extract tabular and textual mentions: `(?i)(?:inaturalist|inat)\D{0,15}(\d{7,10})`
- **Supplementary Material Discovery & Parser**:
  - Scan PDF for supplementary URLs (e.g. Zenodo, Dryad, Figshare, Springer/Wiley/Elsevier supplement links).
  - Provide CLI flag to pass supplementary files directly: `--supplementary data.xlsx`.
  - Excel/CSV reader scanning table headers for `inat`, `observation`, `catalogNumber`, `occurrenceID`.
- **Acknowledgments & Captions Extraction**:
  - Target sections with headings like `Acknowledgments`, `Acknowledgements`, `Figure Captions`.
  - Extract observer usernames and names.

#### Phase 2: Metadata & API Enrichment
- **Paper Metadata**:
  - Extract DOI from PDF header/metadata.
  - Query Crossref API (`https://api.crossref.org/works/{doi}`) to fetch structured title, authors, journal, volume, year.
- **iNaturalist API Integration**:
  - Query `https://api.inaturalist.org/v1/observations/{id}` (respecting 60 req/min rate limits with batching `id=1,2,3...`).
  - Pull observation photo, taxon scientific name, common name, observer username, user profile info.
  - Verify if usernames extracted from text match real active iNaturalist accounts (`/v1/users/{login}`).

#### Phase 3: Curation Engine & Local Database
- Store raw extractions with **context snippets** (e.g. "Table 1, Row 4: Observation #8492031 used for genetic sequencing").
- Simple review status (`pending`, `verified`, `flagged`).
- SQLite storage with lightweight CLI curation (`inat-scraper review`) or Web Admin UI.

#### Phase 4: Contributor Showcase Web Application
- **Design & Aesthetics**:
  - Nature-inspired, modern high-tech visual language: deep forest greens, emerald accents, obsidian dark mode, crisp typography (e.g. Outfit or Inter font).
  - Visual cards with specimen photos, taxon badges, and direct links to both paper and iNat.
- **Key Features**:
  1. **Observer Profile Search**: Enter `@username` to view:
     - "Your observations have powered 5 scientific publications!"
     - Photo gallery of your cited organisms.
     - Papers listed with publication details, excerpt of how your observation was used, and paper links.
  2. **Paper Explorer**:
     - Browse all indexed papers by Year, Taxon/Kingdom (e.g. Insecta, Fungi, Plantae), and Journal.
     - Paper detail page showing all cited contributors and photos side-by-side.
  3. **Paper Submission / Scraper Web UI**:
     - Drag-and-drop a PDF to scan it in real-time and preview citations found.
  4. **Shareable Badges / Embed Cards**:
     - Dynamic SVG or embed code for personal blogs, GitHub, or iNat bios:
       `[iNat in Science: 12 Observations Cited across 4 Papers]`.

---

### 6. Creative Ideas & Brainstorming Extensions

1. **"CiteMyCritter" / "iNatImpact" Notification Service**:
   - Allow users to opt-in or enter their iNat username to get notified when a newly scanned paper cites one of their observations.
2. **Taxon Impact Maps**:
   - Map showing geographic spread of observations that have been utilized in scientific papers.
3. **Journal & Institutional Leaderboard**:
   - Which journals cite the most citizen science? (e.g., *Zootaxa*, *Check List*, *PhytoKeys*, *Biodiversity Data Journal*).
4. **Automated Feed & DOI Tracking**:
   - Hook into OpenAlex / Crossref / BioRxiv RSS feeds searching for the keyword `"inaturalist"` to automatically ingest new publications weekly!
5. **iNat Forum & Community Export**:
   - Provide a 1-click formatted markdown snippet for the user to post on the iNaturalist forum (e.g., in the popular thread *"iNaturalist in scientific papers"*).

---

### 7. Immediate Next Steps to Build

1. **Step 1**: Build the Python CLI tool (`inat_scraper`) with `PyMuPDF`, regex extractors, and iNaturalist API client.
2. **Step 2**: Create the supplementary file parser for `.xlsx`, `.csv`, `.tsv`.
3. **Step 3**: Build sample test cases using real open-access biodiversity papers (e.g. from *Check List* or *ZooKeys*).
4. **Step 4**: Build the full-stack web application (backend + interactive, beautiful frontend showcase).
