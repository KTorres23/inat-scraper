import sqlite3
import json
from typing import List, Optional, Dict, Any
from pathlib import Path
from inat_scraper.config import DB_PATH
from inat_scraper.models import Paper, Contributor, Observation, CitationLink, ScanResult

def get_connection(db_path: str = DB_PATH) -> sqlite3.Connection:
    Path(db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn

def init_db(db_path: str = DB_PATH):
    with get_connection(db_path) as conn:
        cursor = conn.cursor()
        
        # Papers table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS papers (
            id TEXT PRIMARY KEY,
            doi TEXT,
            title TEXT NOT NULL,
            authors TEXT,  -- JSON list
            journal TEXT,
            year INTEGER,
            abstract TEXT,
            pdf_path TEXT,
            supplementary_links TEXT,  -- JSON list
            diagnostics TEXT,          -- JSON dict for pipeline stage human review
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # Migration for existing databases
        try:
            cursor.execute("ALTER TABLE papers ADD COLUMN diagnostics TEXT")
        except sqlite3.OperationalError:
            pass

        # Contributors table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS contributors (
            id INTEGER PRIMARY KEY,  -- iNat user ID
            username TEXT UNIQUE NOT NULL,
            name TEXT,
            icon_url TEXT,
            inat_url TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # Observations table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS observations (
            id INTEGER PRIMARY KEY,  -- iNat observation ID
            contributor_username TEXT NOT NULL,
            contributor_id INTEGER,
            taxon_scientific_name TEXT,
            taxon_common_name TEXT,
            iconic_taxon_name TEXT,
            photo_url TEXT,
            observed_on TEXT,
            place_guess TEXT,
            latitude REAL,
            longitude REAL,
            quality_grade TEXT,
            inat_url TEXT NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """)

        # Citations table
        cursor.execute("""
        CREATE TABLE IF NOT EXISTS citations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            paper_id TEXT NOT NULL,
            observation_id INTEGER,
            contributor_username TEXT NOT NULL,
            citation_role TEXT NOT NULL,
            context_snippet TEXT,
            confidence_score REAL DEFAULT 1.0,
            verified INTEGER DEFAULT 1,
            source TEXT DEFAULT 'main_paper',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (paper_id) REFERENCES papers(id),
            FOREIGN KEY (observation_id) REFERENCES observations(id)
        )
        """)

        # Create indexes
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_citations_contributor ON citations(contributor_username);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_citations_paper ON citations(paper_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_citations_obs ON citations(observation_id);")
        cursor.execute("CREATE INDEX IF NOT EXISTS idx_observations_contributor ON observations(contributor_username);")
        conn.commit()

class Database:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        init_db(self.db_path)

    def save_scan_result(self, result: ScanResult):
        with get_connection(self.db_path) as conn:
            cursor = conn.cursor()
            p = result.paper
            
            # 1. Insert or update Paper
            cursor.execute("""
            INSERT INTO papers (id, doi, title, authors, journal, year, abstract, pdf_path, supplementary_links, diagnostics)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                doi=excluded.doi,
                title=excluded.title,
                authors=excluded.authors,
                journal=excluded.journal,
                year=excluded.year,
                abstract=excluded.abstract,
                pdf_path=excluded.pdf_path,
                supplementary_links=excluded.supplementary_links,
                diagnostics=excluded.diagnostics
            """, (
                p.id,
                p.doi,
                p.title,
                json.dumps(p.authors),
                p.journal,
                p.year,
                p.abstract,
                p.pdf_path,
                json.dumps(p.supplementary_links),
                json.dumps(p.diagnostics or result.diagnostics or {})
            ))

            # 2. Insert Contributors
            for c in result.contributors:
                cursor.execute("""
                INSERT INTO contributors (id, username, name, icon_url, inat_url)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(username) DO UPDATE SET
                    name=excluded.name,
                    icon_url=excluded.icon_url,
                    inat_url=excluded.inat_url
                """, (c.id, c.username, c.name, c.icon_url, c.inat_url))

            # 3. Insert Observations
            for o in result.observations:
                cursor.execute("""
                INSERT INTO observations (
                    id, contributor_username, contributor_id, taxon_scientific_name,
                    taxon_common_name, iconic_taxon_name, photo_url, observed_on,
                    place_guess, latitude, longitude, quality_grade, inat_url
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    taxon_scientific_name=excluded.taxon_scientific_name,
                    taxon_common_name=excluded.taxon_common_name,
                    iconic_taxon_name=excluded.iconic_taxon_name,
                    photo_url=excluded.photo_url,
                    observed_on=excluded.observed_on,
                    place_guess=excluded.place_guess,
                    latitude=excluded.latitude,
                    longitude=excluded.longitude,
                    quality_grade=excluded.quality_grade
                """, (
                    o.id, o.contributor_username, o.contributor_id, o.taxon_scientific_name,
                    o.taxon_common_name, o.iconic_taxon_name, o.photo_url, o.observed_on,
                    o.place_guess, o.latitude, o.longitude, o.quality_grade, o.inat_url
                ))

            # 4. Insert Citations
            for cit in result.citations:
                # Check for duplicate
                cursor.execute("""
                SELECT id FROM citations 
                WHERE paper_id = ? AND contributor_username = ? AND (observation_id = ? OR (observation_id IS NULL AND ? IS NULL))
                """, (cit.paper_id, cit.contributor_username, cit.observation_id, cit.observation_id))
                exists = cursor.fetchone()
                if not exists:
                    cursor.execute("""
                    INSERT INTO citations (
                        paper_id, observation_id, contributor_username, citation_role,
                        context_snippet, confidence_score, verified, source
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        cit.paper_id, cit.observation_id, cit.contributor_username, cit.citation_role,
                        cit.context_snippet, cit.confidence_score, 1 if cit.verified else 0, cit.source
                    ))
            
            conn.commit()

    def get_contributor_impact(self, username: str) -> Optional[Dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM contributors WHERE LOWER(username) = LOWER(?)", (username,))
            row = cursor.fetchone()
            if not row:
                return None
            contributor = dict(row)

            # Get citations and joined papers & observations
            cursor.execute("""
            SELECT 
                c.id as citation_id,
                c.citation_role,
                c.context_snippet,
                c.source,
                c.created_at as cited_at,
                p.id as paper_id,
                p.doi,
                p.title as paper_title,
                p.authors as paper_authors,
                p.journal as paper_journal,
                p.year as paper_year,
                o.id as obs_id,
                o.taxon_scientific_name,
                o.taxon_common_name,
                o.iconic_taxon_name,
                o.photo_url,
                o.observed_on,
                o.place_guess,
                o.inat_url as obs_inat_url
            FROM citations c
            JOIN papers p ON c.paper_id = p.id
            LEFT JOIN observations o ON c.observation_id = o.id
            WHERE LOWER(c.contributor_username) = LOWER(?)
            ORDER BY p.year DESC, c.id DESC
            """, (username,))

            citations_raw = cursor.fetchall()
            citations = []
            papers_set = set()
            observations_dict = {}

            for r in citations_raw:
                d = dict(r)
                if d["paper_authors"]:
                    try:
                        d["paper_authors"] = json.loads(d["paper_authors"])
                    except:
                        d["paper_authors"] = [d["paper_authors"]]
                papers_set.add(d["paper_id"])
                if d["obs_id"]:
                    observations_dict[d["obs_id"]] = {
                        "id": d["obs_id"],
                        "scientific_name": d["taxon_scientific_name"],
                        "common_name": d["taxon_common_name"],
                        "iconic_taxon": d["iconic_taxon_name"],
                        "photo_url": d["photo_url"],
                        "observed_on": d["observed_on"],
                        "place": d["place_guess"],
                        "url": d["obs_inat_url"]
                    }
                citations.append(d)

            contributor["total_papers"] = len(papers_set)
            contributor["total_citations"] = len(citations)
            contributor["observations"] = list(observations_dict.values())
            contributor["citations"] = citations
            return contributor

    def list_papers(self, limit: int = 50, offset: int = 0) -> List[Dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("""
            SELECT p.*, 
                   COUNT(DISTINCT c.contributor_username) as contributors_count,
                   COUNT(c.id) as citations_count
            FROM papers p
            LEFT JOIN citations c ON p.id = c.paper_id
            GROUP BY p.id
            ORDER BY p.year DESC, p.created_at DESC
            LIMIT ? OFFSET ?
            """, (limit, offset))
            rows = cursor.fetchall()
            papers = []
            for r in rows:
                d = dict(r)
                if d["authors"]:
                    try:
                        d["authors"] = json.loads(d["authors"])
                    except:
                        d["authors"] = [d["authors"]]
                if d["supplementary_links"]:
                    try:
                        d["supplementary_links"] = json.loads(d["supplementary_links"])
                    except:
                        d["supplementary_links"] = []
                papers.append(d)
            return papers

    def get_paper_details(self, paper_id: str) -> Optional[Dict[str, Any]]:
        with get_connection(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM papers WHERE id = ?", (paper_id,))
            paper_row = cursor.fetchone()
            if not paper_row:
                return None
            paper = dict(paper_row)
            if paper["authors"]:
                try:
                    paper["authors"] = json.loads(paper["authors"])
                except:
                    paper["authors"] = [paper["authors"]]
            if paper["supplementary_links"]:
                try:
                    paper["supplementary_links"] = json.loads(paper["supplementary_links"])
                except:
                    paper["supplementary_links"] = []
            if paper.get("diagnostics"):
                try:
                    paper["diagnostics"] = json.loads(paper["diagnostics"])
                except:
                    paper["diagnostics"] = None

            # Fetch citations and observations
            cursor.execute("""
            SELECT 
                c.*,
                o.taxon_scientific_name,
                o.taxon_common_name,
                o.iconic_taxon_name,
                o.photo_url,
                o.observed_on,
                o.place_guess,
                o.inat_url as obs_inat_url,
                u.name as contributor_name,
                u.icon_url as contributor_icon
            FROM citations c
            LEFT JOIN observations o ON c.observation_id = o.id
            LEFT JOIN contributors u ON LOWER(c.contributor_username) = LOWER(u.username)
            WHERE c.paper_id = ?
            ORDER BY c.id ASC
            """, (paper_id,))
            paper["citations"] = [dict(r) for r in cursor.fetchall()]
            return paper

    def get_stats(self) -> Dict[str, Any]:
        with get_connection(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) FROM papers")
            papers_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM contributors")
            contributors_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM observations")
            observations_count = cursor.fetchone()[0]
            cursor.execute("SELECT COUNT(*) FROM citations")
            citations_count = cursor.fetchone()[0]
            return {
                "total_papers": papers_count,
                "total_contributors": contributors_count,
                "total_observations": observations_count,
                "total_citations": citations_count
            }
