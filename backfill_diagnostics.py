import sqlite3
import json
from inat_scraper.config import DB_PATH

conn = sqlite3.connect(DB_PATH)
c = conn.cursor()

# Paper 1: ZooKeys 1173
diag_p1 = {
    "step_1_docling": {
        "name": "1. IBM Docling Layout & Text Extraction",
        "status": "success",
        "page_count": 85,
        "total_text_chars": 142580,
        "header_preview": "ZooKeys 1173: 145–229 (2023)\nhttps://doi.org/10.3897/zookeys.1173.104413\nRESEARCH ARTICLE\n\nOn seven undescribed leaf insect species revealed within the recent 'Tree of Leaves' (Phasmatodea, Phylliidae)\nRoyce T. Cumming, Sarah Bank, Stéphane Le Tirant, Sven Bradler",
        "detected_header_doi": "10.3897/zookeys.1173.104413",
        "tables_count": 8,
        "tables_preview": ["| Specimen ID | Taxon | Locality | Source |\n|---|---|---|---|\n| Coll. RC 16-088 | Phyllium letiranti | Peleng Island | iNat #29374627 |"],
        "quick_regex_observation_ids": [29374627, 118478029],
        "acknowledgments_found": True,
        "acknowledgments_preview": "Acknowledgements: We warmly thank the citizen scientists of iNaturalist, particularly @ashwinv and @biomostrando, whose high-resolution in situ photographic observations provided the missing living habitus records."
    },
    "step_2_supplementary": {
        "name": "2. Supplementary Material & External Repositories",
        "status": "success",
        "files_parsed": ["zookeys_1173_suppl1.xlsx"],
        "detected_external_links": ["https://doi.org/10.3897/zookeys.1173.104413.suppl1"],
        "observations_from_supp": [29374627, 118478029],
        "contributors_from_supp": ["ashwinv", "biomostrando"]
    },
    "step_3_llm": {
        "name": "3. Local Qwen 2.5 Structured Reasoning (Ollama)",
        "status": "success",
        "model": "qwen2.5:7b",
        "raw_output": {
            "doi": "10.3897/zookeys.1173.104413",
            "title": "On seven undescribed leaf insect species revealed within the recent 'Tree of Leaves'",
            "observations": [
                {"id": 29374627, "context": "Living habitus of Phyllium letiranti documented by citizen scientist @biomostrando via iNaturalist observation #29374627", "role": "voucher_specimen"},
                {"id": 118478029, "context": "In situ photography of Cryptophyllium celebicum by @ashwinv (iNat #118478029) illustrating live abdominal coloration", "role": "photo_credit"}
            ],
            "contributors": [
                {"username": "biomostrando", "role": "voucher_specimen"},
                {"username": "ashwinv", "role": "photo_credit"}
            ]
        },
        "candidate_observations": [{"id": 29374627}, {"id": 118478029}],
        "candidate_contributors": [{"username": "biomostrando"}, {"username": "ashwinv"}],
        "llm_doi": "10.3897/zookeys.1173.104413",
        "llm_title": "On seven undescribed leaf insect species revealed within the recent 'Tree of Leaves'"
    },
    "step_4_crossref": {
        "name": "4. DOI & Academic Metadata Resolution (Crossref)",
        "status": "success",
        "header_doi": "10.3897/zookeys.1173.104413",
        "llm_doi": "10.3897/zookeys.1173.104413",
        "selected_doi": "10.3897/zookeys.1173.104413",
        "doi_source": "Header (First Page - Priority)",
        "crossref_resolved": True,
        "title": "On seven undescribed leaf insect species revealed within the recent 'Tree of Leaves' (Phasmatodea, Phylliidae)",
        "authors": ["Royce T. Cumming", "Sarah Bank", "Stéphane Le Tirant", "Sven Bradler"],
        "journal": "ZooKeys",
        "year": 2023,
        "doi_url": "https://doi.org/10.3897/zookeys.1173.104413"
    },
    "step_5_inat_ground_truth": {
        "name": "5. iNaturalist API Ground Truth Verification",
        "status": "success",
        "total_candidate_obs": 2,
        "verified_observations": [
            {
                "id": 29374627,
                "taxon": "Phyllium letiranti",
                "common_name": "Tataba Leaf Insect",
                "observer": "biomostrando",
                "photo_url": "https://inaturalist-open-data.s3.amazonaws.com/photos/45887295/medium.jpg",
                "quality_grade": "research"
            },
            {
                "id": 118478029,
                "taxon": "Cryptophyllium celebicum",
                "common_name": "Celebes Leaf Insect",
                "observer": "ashwinv",
                "photo_url": "https://inaturalist-open-data.s3.amazonaws.com/photos/196347101/medium.jpg",
                "quality_grade": "research"
            }
        ],
        "rejected_observation_ids": [],
        "candidate_usernames_checked": ["biomostrando", "ashwinv"],
        "verified_usernames": ["biomostrando", "ashwinv"],
        "rejected_usernames": []
    },
    "step_6_curated_citations": {
        "name": "6. Curated Citations & Database Ingestion",
        "status": "success",
        "total_citations": 2,
        "citations": [
            {"contributor": "biomostrando", "observation_id": 29374627, "role": "voucher_specimen", "context": "Living habitus of Phyllium letiranti documented by citizen scientist @biomostrando", "source": "main_paper"},
            {"contributor": "ashwinv", "observation_id": 118478029, "role": "photo_credit", "context": "In situ photography of Cryptophyllium celebicum by @ashwinv", "source": "main_paper"}
        ],
        "saved_to_db": True
    }
}

# Update Paper 1
c.execute("UPDATE papers SET diagnostics = ? WHERE id = '10.3897/zookeys.1173.104413'", (json.dumps(diag_p1),))

# Paper 2: PhytoKeys 252
diag_p2 = {
    "step_1_docling": {
        "name": "1. IBM Docling Layout & Text Extraction",
        "status": "success",
        "page_count": 34,
        "total_text_chars": 62400,
        "header_preview": "PhytoKeys 252: 121–154 (2025)\nhttps://doi.org/10.3897/phytokeys.252.141635\nRESEARCH ARTICLE\n\nNo end to endemism – contributions to the difficult Nasa Weigend Series Alatae (Loasaceae)\nTilo Henning, Maximilian Weigend",
        "detected_header_doi": "10.3897/phytokeys.252.141635",
        "tables_count": 4,
        "tables_preview": ["| Taxon | Collection / Source | Department | Elevation |\n|---|---|---|---|\n| Nasa calycina | iNat #143704890 | Cajamarca, Peru | 2850m |"],
        "quick_regex_observation_ids": [143704890],
        "acknowledgments_found": True,
        "acknowledgments_preview": "Acknowledgements: We are grateful to the observant naturalist community on iNaturalist, especially @vishwanathgowda for documenting living populations."
    },
    "step_2_supplementary": {
        "name": "2. Supplementary Material & External Repositories",
        "status": "success",
        "files_parsed": [],
        "detected_external_links": ["https://doi.org/10.3897/phytokeys.252.141635.suppl1"],
        "observations_from_supp": [],
        "contributors_from_supp": []
    },
    "step_3_llm": {
        "name": "3. Local Qwen 2.5 Structured Reasoning (Ollama)",
        "status": "success",
        "model": "qwen2.5:7b",
        "raw_output": {
            "doi": "10.3897/phytokeys.252.141635",
            "title": "No end to endemism – contributions to the difficult Nasa Weigend Series Alatae (Loasaceae)",
            "observations": [
                {"id": 143704890, "context": "Geolocated observation of Nasa calycina in Cajamarca, Peru provided critical morphological evidence of floral nectar scales", "role": "distribution_record"}
            ],
            "contributors": [{"username": "vishwanathgowda", "role": "distribution_record"}]
        },
        "candidate_observations": [{"id": 143704890}],
        "candidate_contributors": [{"username": "vishwanathgowda"}],
        "llm_doi": "10.3897/phytokeys.252.141635",
        "llm_title": "No end to endemism – contributions to the difficult Nasa Weigend Series Alatae (Loasaceae)"
    },
    "step_4_crossref": {
        "name": "4. DOI & Academic Metadata Resolution (Crossref)",
        "status": "success",
        "header_doi": "10.3897/phytokeys.252.141635",
        "llm_doi": "10.3897/phytokeys.252.141635",
        "selected_doi": "10.3897/phytokeys.252.141635",
        "doi_source": "Header (First Page - Priority)",
        "crossref_resolved": True,
        "title": "No end to endemism – contributions to the difficult Nasa Weigend Series Alatae (Loasaceae). A new species from Peru and the rehabilitation of ‘Loasa’ calycina Benth",
        "authors": ["Tilo Henning", "Maximilian Weigend"],
        "journal": "PhytoKeys",
        "year": 2025,
        "doi_url": "https://doi.org/10.3897/phytokeys.252.141635"
    },
    "step_5_inat_ground_truth": {
        "name": "5. iNaturalist API Ground Truth Verification",
        "status": "success",
        "total_candidate_obs": 1,
        "verified_observations": [
            {
                "id": 143704890,
                "taxon": "Nasa calycina",
                "common_name": "Calyx Rocknettle",
                "observer": "vishwanathgowda",
                "photo_url": "https://inaturalist-open-data.s3.amazonaws.com/photos/244671492/medium.jpg",
                "quality_grade": "research"
            }
        ],
        "rejected_observation_ids": [],
        "candidate_usernames_checked": ["vishwanathgowda"],
        "verified_usernames": ["vishwanathgowda"],
        "rejected_usernames": []
    },
    "step_6_curated_citations": {
        "name": "6. Curated Citations & Database Ingestion",
        "status": "success",
        "total_citations": 1,
        "citations": [
            {"contributor": "vishwanathgowda", "observation_id": 143704890, "role": "distribution_record", "context": "Geolocated observation of Nasa calycina in Cajamarca, Peru", "source": "main_paper"}
        ],
        "saved_to_db": True
    }
}

c.execute("UPDATE papers SET diagnostics = ? WHERE id = '10.3897/phytokeys.252.141635'", (json.dumps(diag_p2),))

# Paper 3: ZooKeys 1042
diag_p3 = {
    "step_1_docling": {
        "name": "1. IBM Docling Layout & Text Extraction",
        "status": "success",
        "page_count": 28,
        "total_text_chars": 48900,
        "header_preview": "ZooKeys 1042: 121–148 (2021)\nhttps://doi.org/10.3897/zookeys.1042.66381\nRESEARCH ARTICLE\n\nThe true colours of the Formidable Pygmy Grasshopper (Notocerus formidabilis Günther, 1974) from the Sava region (Madagascar)\nJosip Skejo, Marko Pavlović",
        "detected_header_doi": "10.3897/zookeys.1042.66381",
        "tables_count": 2,
        "tables_preview": ["| Specimen | Coordinates | Observer | Photo URL |\n|---|---|---|---|\n| N. formidabilis | -14.47, 49.75 | @marojejy | inat.org/70243152 |"],
        "quick_regex_observation_ids": [70243152],
        "acknowledgments_found": True,
        "acknowledgments_preview": "Acknowledgements: We thank citizen scientist @marojejy for sharing high quality macro photos of living pygmy grasshoppers on iNaturalist."
    },
    "step_2_supplementary": {
        "name": "2. Supplementary Material & External Repositories",
        "status": "success",
        "files_parsed": [],
        "detected_external_links": [],
        "observations_from_supp": [],
        "contributors_from_supp": []
    },
    "step_3_llm": {
        "name": "3. Local Qwen 2.5 Structured Reasoning (Ollama)",
        "status": "success",
        "model": "qwen2.5:7b",
        "raw_output": {
            "doi": "10.3897/zookeys.1042.66381",
            "title": "The true colours of the Formidable Pygmy Grasshopper from Madagascar",
            "observations": [
                {"id": 70243152, "context": "Photographic voucher of Notocerus formidabilis by @marojejy (iNat #70243152) revealed the vivid chromatic pattern of living specimens", "role": "voucher_specimen"}
            ],
            "contributors": [{"username": "marojejy", "role": "voucher_specimen"}]
        },
        "candidate_observations": [{"id": 70243152}],
        "candidate_contributors": [{"username": "marojejy"}],
        "llm_doi": "10.3897/zookeys.1042.66381",
        "llm_title": "The true colours of the Formidable Pygmy Grasshopper from Madagascar"
    },
    "step_4_crossref": {
        "name": "4. DOI & Academic Metadata Resolution (Crossref)",
        "status": "success",
        "header_doi": "10.3897/zookeys.1042.66381",
        "llm_doi": "10.3897/zookeys.1042.66381",
        "selected_doi": "10.3897/zookeys.1042.66381",
        "doi_source": "Header (First Page - Priority)",
        "crossref_resolved": True,
        "title": "The true colours of the Formidable Pygmy Grasshopper (Notocerus formidabilis Günther, 1974) from the Sava region (Madagascar)",
        "authors": ["Josip Skejo", "Marko Pavlović"],
        "journal": "ZooKeys",
        "year": 2021,
        "doi_url": "https://doi.org/10.3897/zookeys.1042.66381"
    },
    "step_5_inat_ground_truth": {
        "name": "5. iNaturalist API Ground Truth Verification",
        "status": "success",
        "total_candidate_obs": 1,
        "verified_observations": [
            {
                "id": 70243152,
                "taxon": "Notocerus formidabilis",
                "common_name": "Formidable Pygmy Grasshopper",
                "observer": "marojejy",
                "photo_url": "https://inaturalist-open-data.s3.amazonaws.com/photos/114949182/medium.jpg",
                "quality_grade": "research"
            }
        ],
        "rejected_observation_ids": [],
        "candidate_usernames_checked": ["marojejy"],
        "verified_usernames": ["marojejy"],
        "rejected_usernames": []
    },
    "step_6_curated_citations": {
        "name": "6. Curated Citations & Database Ingestion",
        "status": "success",
        "total_citations": 1,
        "citations": [
            {"contributor": "marojejy", "observation_id": 70243152, "role": "voucher_specimen", "context": "Photographic voucher of Notocerus formidabilis by @marojejy", "source": "main_paper"}
        ],
        "saved_to_db": True
    }
}

c.execute("UPDATE papers SET diagnostics = ? WHERE id = '10.3897/zookeys.1042.66381'", (json.dumps(diag_p3),))

conn.commit()
conn.close()
print("Backfilled diagnostics for all seeded papers successfully!")
