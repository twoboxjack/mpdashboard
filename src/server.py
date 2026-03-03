"""GTM Intelligence Dashboard — FastAPI server."""
import asyncio
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import (
    DATA_DIR, RAW_DIR, ANALYZED_DIR, INSIGHTS_FILE,
    STATUS_FILE, PUBLIC_DIR, FIREFLIES_API_KEY, ANTHROPIC_API_KEY
)
from .fireflies import fetch_all_transcripts, get_transcript_date_str
from .analyzer import analyze_transcript, load_cached_analysis, save_analysis
from .aggregator import aggregate_insights, save_insights, load_insights

app = FastAPI(title="GTM Intelligence Dashboard")


# ── Status helpers ────────────────────────────────────────────────────────────

def read_status() -> dict:
    if STATUS_FILE.exists():
        return json.loads(STATUS_FILE.read_text())
    return {"state": "idle", "message": "Ready", "progress": 0, "total": 0}


def write_status(state: str, message: str, progress: int = 0, total: int = 0, error: str = "") -> None:
    STATUS_FILE.write_text(json.dumps({
        "state": state,
        "message": message,
        "progress": progress,
        "total": total,
        "error": error,
        "updated_at": datetime.utcnow().isoformat(),
    }))


# ── Background tasks ──────────────────────────────────────────────────────────

async def run_sync(max_count: int) -> None:
    """Fetch transcripts from Fireflies and save raw data."""
    try:
        write_status("syncing", "Fetching transcripts from Fireflies...", 0, 0)
        transcripts = await fetch_all_transcripts(max_count=max_count)

        total = len(transcripts)
        write_status("syncing", f"Saving {total} transcripts...", 0, total)

        for i, transcript in enumerate(transcripts):
            tid = transcript.get("id")
            if tid:
                path = RAW_DIR / f"{tid}.json"
                path.write_text(json.dumps(transcript, indent=2))
            write_status("syncing", f"Saved {i+1}/{total} transcripts", i + 1, total)

        write_status("idle", f"Sync complete. {total} transcripts saved.", total, total)

    except Exception as e:
        write_status("error", "Sync failed", error=str(e))
        raise


async def run_analysis(force: bool) -> None:
    """Analyze all raw transcripts with Claude, then aggregate."""
    try:
        raw_files = list(RAW_DIR.glob("*.json"))
        total = len(raw_files)

        if total == 0:
            write_status("error", "No transcripts found. Run sync first.")
            return

        write_status("analyzing", f"Analyzing {total} transcripts with Claude...", 0, total)

        analyzed = []
        skipped = 0

        for i, raw_path in enumerate(raw_files):
            transcript_id = raw_path.stem
            write_status(
                "analyzing",
                f"Analyzing transcript {i+1}/{total}...",
                i, total,
            )

            # Check cache
            if not force:
                cached = load_cached_analysis(transcript_id)
                if cached:
                    analyzed.append(cached)
                    skipped += 1
                    write_status("analyzing", f"Transcript {i+1}/{total} (cached)", i + 1, total)
                    continue

            try:
                transcript = json.loads(raw_path.read_text())
                insights = analyze_transcript(transcript)
                save_analysis(transcript_id, insights, transcript)

                analyzed_data = json.loads((ANALYZED_DIR / f"{transcript_id}.json").read_text())
                analyzed.append(analyzed_data)

            except Exception as e:
                # Log and continue — don't fail the whole batch
                print(f"[WARN] Failed to analyze {transcript_id}: {e}")
                continue

            # Small delay to avoid rate limits
            await asyncio.sleep(0.5)

        if not analyzed:
            write_status("error", "No transcripts could be analyzed.")
            return

        # Aggregate
        write_status("aggregating", f"Synthesizing insights from {len(analyzed)} calls...", len(analyzed), total)

        # Build meta
        dates = [t.get("date_str", "") for t in analyzed if t.get("date_str")]
        dates_sorted = sorted(d for d in dates if d and d != "Unknown")

        meta = {
            "total_calls": len(analyzed),
            "skipped_cached": skipped,
            "date_range_start": dates_sorted[0] if dates_sorted else None,
            "date_range_end": dates_sorted[-1] if dates_sorted else None,
            "analyzed_at": datetime.utcnow().isoformat(),
        }

        aggregated = aggregate_insights(analyzed)
        save_insights(aggregated, meta)

        write_status(
            "complete",
            f"Analysis complete. {len(analyzed)} calls processed.",
            len(analyzed),
            total,
        )

    except Exception as e:
        write_status("error", "Analysis failed", error=str(e))
        raise


# ── API endpoints ─────────────────────────────────────────────────────────────

@app.get("/api/status")
def get_status():
    return read_status()


@app.post("/api/sync")
async def sync_transcripts(background_tasks: BackgroundTasks, max_count: int = 200):
    """Fetch transcripts from Fireflies and cache them locally."""
    if not FIREFLIES_API_KEY:
        raise HTTPException(400, detail="FIREFLIES_API_KEY not configured in .env")

    status = read_status()
    if status.get("state") in ("syncing", "analyzing", "aggregating"):
        raise HTTPException(409, detail="A job is already running. Check /api/status.")

    write_status("syncing", "Starting sync...", 0, 0)
    background_tasks.add_task(run_sync, max_count)
    return {"message": f"Sync started. Fetching up to {max_count} transcripts."}


@app.post("/api/analyze")
async def analyze_transcripts(background_tasks: BackgroundTasks, force: bool = False):
    """Analyze all synced transcripts with Claude and aggregate insights."""
    if not ANTHROPIC_API_KEY:
        raise HTTPException(400, detail="ANTHROPIC_API_KEY not configured in .env")

    status = read_status()
    if status.get("state") in ("syncing", "analyzing", "aggregating"):
        raise HTTPException(409, detail="A job is already running. Check /api/status.")

    raw_count = len(list(RAW_DIR.glob("*.json")))
    if raw_count == 0:
        raise HTTPException(400, detail="No transcripts synced. Run /api/sync first.")

    write_status("analyzing", "Starting analysis...", 0, raw_count)
    background_tasks.add_task(run_analysis, force)
    return {"message": f"Analysis started. Processing {raw_count} transcripts."}


@app.get("/api/insights")
def get_insights():
    """Return aggregated GTM insights."""
    data = load_insights()
    if not data:
        raise HTTPException(404, detail="No insights available. Run sync and analyze first.")
    return data


@app.get("/api/transcripts")
def list_transcripts():
    """List all analyzed transcripts with their metadata."""
    analyzed_files = sorted(ANALYZED_DIR.glob("*.json"), reverse=True)
    result = []
    for f in analyzed_files:
        try:
            data = json.loads(f.read_text())
            result.append({
                "id": data.get("id"),
                "title": data.get("title"),
                "date": data.get("date_str"),
                "duration": data.get("duration"),
                "participants": data.get("participants", []),
                "themes_count": len(data.get("insights", {}).get("themes", [])),
                "pains_count": len(data.get("insights", {}).get("pain_points", [])),
                "quotes_count": len(data.get("insights", {}).get("key_quotes", [])),
            })
        except Exception:
            continue
    return {"transcripts": result, "total": len(result)}


@app.get("/api/transcript/{transcript_id}")
def get_transcript_insights(transcript_id: str):
    """Return insights for a specific transcript."""
    cached = load_cached_analysis(transcript_id)
    if not cached:
        raise HTTPException(404, detail="Transcript not found or not yet analyzed.")
    return cached


@app.post("/api/reset")
def reset_status():
    """Reset status if stuck in an error or running state."""
    write_status("idle", "Ready")
    return {"message": "Status reset."}


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    raw_count = len(list(RAW_DIR.glob("*.json")))
    analyzed_count = len(list(ANALYZED_DIR.glob("*.json")))
    has_insights = INSIGHTS_FILE.exists()
    return {
        "status": "ok",
        "fireflies_key_set": bool(FIREFLIES_API_KEY),
        "anthropic_key_set": bool(ANTHROPIC_API_KEY),
        "transcripts_synced": raw_count,
        "transcripts_analyzed": analyzed_count,
        "insights_ready": has_insights,
    }


# ── Static files (serve dashboard last so API routes take priority) ──────────

if PUBLIC_DIR.exists():
    app.mount("/", StaticFiles(directory=str(PUBLIC_DIR), html=True), name="static")
