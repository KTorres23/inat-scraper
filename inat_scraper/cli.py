import argparse
import sys
import json
from pathlib import Path

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

def main():
    parser = argparse.ArgumentParser(
        description="iNaturalist Research Citation Scraper & Contributor Showcase Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  # Scan a paper PDF
  python -m inat_scraper.cli scan paper.pdf

  # Scan a paper with an explicit supplementary Excel file
  python -m inat_scraper.cli scan paper.pdf --supplementary table_s1.xlsx

  # Search how an iNaturalist user's contributions are used in science
  python -m inat_scraper.cli user-impact leafhopper_fan

  # View platform statistics
  python -m inat_scraper.cli stats

  # Launch the showcase web platform
  python -m inat_scraper.cli serve --port 8000
        """
    )

    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # Scan command
    scan_parser = subparsers.add_parser("scan", help="Scan a research paper PDF for iNat citations")
    scan_parser.add_argument("pdf_path", type=str, help="Path to research paper PDF")
    scan_parser.add_argument("--supplementary", "-s", type=str, nargs="*", help="Optional supplementary spreadsheet/PDF files")
    scan_parser.add_argument("--doi", type=str, default=None, help="Optional manual DOI override when DOI is missing from PDF")
    scan_parser.add_argument("--url", "--article-url", dest="article_url", type=str, default=None, help="Optional journal article URL when paper has no DOI")
    scan_parser.add_argument("--no-save", action="store_true", help="Do not save to database, just print results")

    # Rescan command for already-merged / indexed papers
    rescan_parser = subparsers.add_parser("rescan", help="Re-evaluate already-merged papers and refresh JSONs")
    rescan_parser.add_argument("--pdf", type=str, nargs="*", help="Specific PDF path(s) to re-evaluate")
    rescan_parser.add_argument("--status", type=str, nargs="*", help="Re-evaluate indexed papers matching status(es), e.g. needs_doi_input")
    rescan_parser.add_argument("--all", action="store_true", help="Re-evaluate all indexed papers whose source PDF exists locally")
    rescan_parser.add_argument("--doi", type=str, default=None, help="Optional manual DOI override (for single --pdf rescan)")
    rescan_parser.add_argument("--url", "--article-url", dest="article_url", type=str, default=None, help="Optional journal article URL when paper has no DOI")
    rescan_parser.add_argument("--supplementary", "-s", type=str, nargs="*", help="Optional supplementary files to attach")

    # User impact command
    user_parser = subparsers.add_parser("user-impact", help="Check scientific papers citing an iNaturalist user")
    user_parser.add_argument("username", type=str, help="iNaturalist username/login")

    # List papers command
    subparsers.add_parser("list-papers", help="List all indexed research papers")

    # Stats command
    subparsers.add_parser("stats", help="Display global platform statistics")

    # Serve command
    serve_parser = subparsers.add_parser("serve", help="Launch the web application")
    serve_parser.add_argument("--port", type=int, default=8000, help="Port to run web server on (default: 8000)")
    serve_parser.add_argument("--host", type=str, default="127.0.0.1", help="Host interface (default: 127.0.0.1)")

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(0)

    from inat_scraper.database import Database
    db = Database()

    if args.command == "scan":
        from inat_scraper.pipeline import Pipeline
        pipeline = Pipeline(db=db)
        result = pipeline.process_paper(
            pdf_path=args.pdf_path,
            supplementary_paths=args.supplementary,
            save_to_db=not args.no_save,
            override_doi=args.doi,
            override_url=args.article_url
        )
        print("\n--- Summary of Citations ---")
        for cit in result.citations:
            obs_info = f"Observation #{cit.observation_id}" if cit.observation_id else "Acknowledged User"
            print(f"* @{cit.contributor_username} -> {obs_info} ({cit.citation_role}): \"{cit.context_snippet}\"")

    elif args.command == "rescan":
        from inat_scraper.pipeline import Pipeline
        from inat_scraper.json_store import list_all_indexed_papers

        pipeline = Pipeline(db=db)
        targets = []

        if args.pdf:
            for p in args.pdf:
                targets.append((p, args.doi, args.article_url))
        else:
            indexed = list_all_indexed_papers()
            for _, entry in indexed:
                st = entry.get("status")
                if not args.all and args.status and st not in args.status:
                    continue
                if not args.all and not args.status:
                    continue

                pdf_candidate = entry.get("source_pdf")
                if not pdf_candidate or not Path(pdf_candidate).exists():
                    # Try matching PDF inside submissions/ or samples/ by slug tokens
                    slug = entry.get("slug", "")
                    tokens = [t for t in slug.replace(".", "_").split("_") if len(t) >= 4]
                    matched_pdf = None
                    for folder in (Path("submissions"), Path("samples")):
                        if not folder.exists():
                            continue
                        for cand in folder.glob("*.pdf"):
                            name_l = cand.stem.lower()
                            if slug.lower() in name_l or (len(tokens) >= 2 and all(t.lower() in name_l for t in tokens[-2:])):
                                matched_pdf = str(cand)
                                break
                        if matched_pdf:
                            break
                    pdf_candidate = matched_pdf

                if pdf_candidate and Path(pdf_candidate).exists():
                    targets.append((pdf_candidate, args.doi or entry.get("doi"), args.article_url or entry.get("article_url")))
                else:
                    print(f"[!] Skipping '{entry.get('title')}' (no local PDF found for source_pdf={entry.get('source_pdf')}).")

        if not targets:
            print("No matching papers found to re-evaluate. Pass --pdf, --status <status>, or --all.")
            return

        for pdf_path, doi_override, url_override in targets:
            pipeline.process_paper(
                pdf_path=pdf_path,
                supplementary_paths=args.supplementary,
                save_to_db=True,
                override_doi=doi_override,
                override_url=url_override,
            )

    elif args.command == "user-impact":
        impact = db.get_contributor_impact(args.username)
        if not impact:
            print(f"No indexed citations found for user '@{args.username}'.")
            return
        
        print(f"\n=======================================================")
        print(f" Impact Report for @{impact['username']} ({impact.get('name') or 'N/A'})")
        print(f" Profile: {impact['inat_url']}")
        print(f" Total Papers Cited In: {impact['total_papers']}")
        print(f" Total Observation Citations: {impact['total_citations']}")
        print(f"=======================================================")

        for cit in impact["citations"]:
            print(f"\n[Paper] {cit['paper_title']} ({cit.get('paper_year') or 'N/A'})")
            print(f"   Journal: {cit.get('paper_journal') or 'N/A'} | DOI: {cit.get('doi') or 'N/A'}")
            print(f"   Role: {cit['citation_role']}")
            if cit.get('taxon_scientific_name'):
                print(f"   Organism: {cit['taxon_common_name']} ({cit['taxon_scientific_name']})")
                print(f"   Observation: {cit.get('obs_inat_url')}")
            print(f"   Context: \"{cit['context_snippet']}\"")

    elif args.command == "list-papers":
        papers = db.list_papers()
        print(f"\nIndexed Papers ({len(papers)} total):")
        for p in papers:
            print(f"* [{p.get('year') or 'N/A'}] {p['title']}")
            print(f"  DOI: {p.get('doi') or 'N/A'} | Contributors: {p.get('contributors_count', 0)} | Citations: {p.get('citations_count', 0)}")

    elif args.command == "stats":
        stats = db.get_stats()
        print("\n=== iNaturalist In Science Platform Stats ===")
        print(f"Papers Indexed:        {stats['total_papers']}")
        print(f"Contributors Honored:  {stats['total_contributors']}")
        print(f"Observations Cited:    {stats['total_observations']}")
        print(f"Total Citations:       {stats['total_citations']}")

    elif args.command == "serve":
        import uvicorn
        from inat_scraper.web.app import app
        print(f"\n🌿 Launching iNaturalist Contributor Showcase at http://{args.host}:{args.port}")
        uvicorn.run(app, host=args.host, port=args.port)

if __name__ == "__main__":
    main()
