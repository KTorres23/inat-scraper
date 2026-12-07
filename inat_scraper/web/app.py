import os
import shutil
import tempfile
from pathlib import Path
from typing import Optional, List
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from inat_scraper.database import Database
from inat_scraper.pipeline import Pipeline
from inat_scraper.config import DATA_DIR

app = FastAPI(
    title="iNat in Science - Contributor Showcase",
    description="Discover how citizen science on iNaturalist powers academic research",
    version="1.0.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

db = Database()
_pipeline = None

def get_pipeline() -> Pipeline:
    global _pipeline
    if _pipeline is None:
        _pipeline = Pipeline(db=db)
    return _pipeline

STATIC_DIR = Path(__file__).resolve().parent / "static"
STATIC_DIR.mkdir(parents=True, exist_ok=True)
ROOT_DIR = Path(__file__).resolve().parent.parent.parent

# API Endpoints
@app.get("/api/stats")
def get_stats():
    return db.get_stats()

@app.get("/api/contributors/{username}")
def get_contributor(username: str):
    data = db.get_contributor_impact(username)
    if not data:
        # Try fetching from iNat API to see if user exists on iNat even if not yet cited
        user_info = get_pipeline().inat_client.get_user(username)
        if user_info:
            return {
                "id": user_info.id,
                "username": user_info.username,
                "name": user_info.name,
                "icon_url": user_info.icon_url,
                "inat_url": user_info.inat_url,
                "total_papers": 0,
                "total_citations": 0,
                "observations": [],
                "citations": []
            }
        raise HTTPException(status_code=404, detail="User not found")
    return data

@app.get("/api/papers")
def list_papers(limit: int = 50, offset: int = 0):
    return db.list_papers(limit=limit, offset=offset)

@app.get("/api/papers/{paper_id:path}")
def get_paper(paper_id: str):
    data = db.get_paper_details(paper_id)
    if not data:
        raise HTTPException(status_code=404, detail="Paper not found")
    return data

@app.post("/api/scan")
async def scan_paper(
    pdf: UploadFile = File(...),
    supplementary: Optional[UploadFile] = File(None)
):
    """
    Uploads a research paper PDF and optional supplementary file to run through
    the local Docling + Ollama pipeline and iNat verification.
    """
    temp_dir = tempfile.mkdtemp(prefix="inat_scan_")
    try:
        pdf_path = Path(temp_dir) / pdf.filename
        with open(pdf_path, "wb") as f:
            shutil.copyfileobj(pdf.file, f)

        supp_paths = []
        if supplementary and supplementary.filename:
            supp_path = Path(temp_dir) / supplementary.filename
            with open(supp_path, "wb") as f:
                shutil.copyfileobj(supplementary.file, f)
            supp_paths.append(str(supp_path))

        result = get_pipeline().process_paper(
            pdf_path=str(pdf_path),
            supplementary_paths=supp_paths,
            save_to_db=True
        )

        return {
            "status": "success",
            "paper": result.paper,
            "observations_count": len(result.observations),
            "contributors_count": len(result.contributors),
            "citations_count": len(result.citations),
            "citations": result.citations,
            "observations": result.observations,
            "contributors": result.contributors,
            "diagnostics": result.diagnostics
        }

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # Note: In production clean up or retain PDF in data dir
        pass

@app.get("/api/badge/{username}.svg")
def generate_badge(username: str):
    data = db.get_contributor_impact(username)
    papers_count = data["total_papers"] if data else 0
    obs_count = len(data["observations"]) if data else 0
    
    # SVG Badge
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="310" height="60" viewBox="0 0 310 60" fill="none">
        <rect width="310" height="60" rx="10" fill="#062e1e"/>
        <rect x="1" y="1" width="308" height="58" rx="9" stroke="#10b981" stroke-opacity="0.3"/>
        <circle cx="28" cy="30" r="14" fill="#10b981" fill-opacity="0.2"/>
        <path d="M28 20C25 24 22 28 28 36C34 28 31 24 28 20Z" fill="#10b981"/>
        <text fill="#A7F3D0" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="10" font-weight="600" letter-spacing="0.08em" x="52" y="22">INATURALIST IN SCIENCE</text>
        <text fill="#FFFFFF" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="13" font-weight="700" x="52" y="42">@{username}</text>
        <rect x="200" y="12" width="96" height="36" rx="6" fill="#0a4630"/>
        <text fill="#34D399" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="11" font-weight="700" x="248" y="27" text-anchor="middle">{papers_count} PAPERS</text>
        <text fill="#6EE7B7" font-family="-apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif" font-size="9" x="248" y="40" text-anchor="middle">{obs_count} OBS CITED</text>
    </svg>"""
    return Response(content=svg, media_type="image/svg+xml")

# Serve the static single page application
@app.get("/", response_class=HTMLResponse)
def index_page():
    root_index = ROOT_DIR / "index.html"
    if root_index.exists():
        return HTMLResponse(content=root_index.read_text(encoding="utf-8"))
    index_file = STATIC_DIR / "index.html"
    if index_file.exists():
        return HTMLResponse(content=index_file.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>iNat in Science Web App Loading...</h1>")

if DATA_DIR.exists():
    app.mount("/data", StaticFiles(directory=str(DATA_DIR)), name="data")

app.mount("/inat_scraper/web/static", StaticFiles(directory=str(STATIC_DIR)), name="repo_static")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
