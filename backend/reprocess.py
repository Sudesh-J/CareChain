"""
Reprocess failed/stuck reports and optionally delete orphaned records (empty file_path).
Run from the backend/ directory: python reprocess.py
"""
import asyncio
import sys
import os

# Load .env BEFORE importing any app modules so settings are populated
from dotenv import load_dotenv
load_dotenv(os.path.join(os.path.dirname(__file__), ".env"))

sys.path.insert(0, os.path.dirname(__file__))


async def main():
    from app.core.database import AsyncSessionLocal
    from app.models.report import Report
    from app.agents.orchestrator import Orchestrator
    from sqlalchemy import select

    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Report))
        all_reports = result.scalars().all()

    # Separate orphaned (empty file_path) from processable
    orphaned = [r for r in all_reports if not r.file_path]
    to_process = [r for r in all_reports if r.file_path and r.processing_status in ("failed", "processing")]

    print(f"Found {len(orphaned)} orphaned reports (empty file_path)")
    print(f"Found {len(to_process)} reports to reprocess")

    # Delete orphaned records
    if orphaned:
        print("\nDeleting orphaned records...")
        async with AsyncSessionLocal() as db:
            for r in orphaned:
                fresh = await db.get(Report, r.id)
                if fresh:
                    await db.delete(fresh)
            await db.commit()
        print(f"  Deleted {len(orphaned)} orphaned records.")

    # Reprocess valid reports
    for r in to_process:
        print(f"\nProcessing {r.id} ({r.file_path[-50:]})...")
        try:
            orch = Orchestrator()
            async with AsyncSessionLocal() as bg_db:
                res = await orch.process_document(str(r.id), str(r.user_id), db=bg_db)
                print(f"  Done: {res.get('status', 'ok')}")
        except Exception as e:
            print(f"  ERROR: {type(e).__name__}: {str(e)[:300]}")


asyncio.run(main())
