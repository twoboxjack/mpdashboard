"""Fireflies.ai GraphQL API client for fetching call transcripts."""
import httpx
from typing import Optional
from .config import FIREFLIES_API_KEY

GRAPHQL_URL = "https://api.fireflies.ai/graphql"

TRANSCRIPTS_QUERY = """
query GetTranscripts($limit: Int, $skip: Int) {
  transcripts(limit: $limit, skip: $skip) {
    id
    title
    date
    duration
    organizer_email
    participants
    fireflies_users
    sentences {
      index
      speaker_id
      speaker_name
      text
      raw_text
      start_time
      end_time
    }
    summary {
      overview
      action_items
      outline
      keywords
      themes
    }
    meeting_attendees {
      displayName
      email
    }
  }
}
"""


async def fetch_transcripts(limit: int = 50, skip: int = 0) -> list[dict]:
    """Fetch transcripts from Fireflies GraphQL API."""
    if not FIREFLIES_API_KEY:
        raise ValueError("FIREFLIES_API_KEY not set in environment.")

    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            GRAPHQL_URL,
            headers={
                "Authorization": f"Bearer {FIREFLIES_API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "query": TRANSCRIPTS_QUERY,
                "variables": {"limit": limit, "skip": skip},
            },
        )
        response.raise_for_status()
        data = response.json()

    if "errors" in data:
        raise ValueError(f"Fireflies API errors: {data['errors']}")

    return data.get("data", {}).get("transcripts", [])


async def fetch_all_transcripts(max_count: int = 200) -> list[dict]:
    """Fetch all transcripts up to max_count, handling pagination."""
    all_transcripts = []
    batch_size = 50
    skip = 0

    while len(all_transcripts) < max_count:
        batch = await fetch_transcripts(limit=batch_size, skip=skip)
        if not batch:
            break
        all_transcripts.extend(batch)
        skip += len(batch)
        if len(batch) < batch_size:
            break  # No more pages

    return all_transcripts[:max_count]


def format_transcript_text(transcript: dict) -> str:
    """Format a transcript's sentences into readable text with speakers and timestamps."""
    sentences = transcript.get("sentences") or []

    if sentences:
        lines = []
        for sentence in sentences:
            speaker = sentence.get("speaker_name") or sentence.get("speaker_id") or "Unknown"
            text = sentence.get("text") or sentence.get("raw_text") or ""
            start = sentence.get("start_time", 0)

            if not text.strip():
                continue

            # Format timestamp as M:SS
            minutes = int(start // 60)
            seconds = int(start % 60)
            timestamp = f"{minutes}:{seconds:02d}"
            lines.append(f"[{speaker}] ({timestamp}): {text.strip()}")

        if lines:
            return "\n".join(lines)

    # Fall back to summary if no sentences
    summary = transcript.get("summary") or {}
    parts = []
    if summary.get("overview"):
        parts.append(f"Overview:\n{summary['overview']}")
    if summary.get("outline"):
        parts.append(f"Outline:\n{summary['outline']}")
    if summary.get("action_items"):
        parts.append(f"Action Items:\n{summary['action_items']}")
    if parts:
        return "\n\n".join(parts)

    return "No transcript content available."


def get_transcript_date_str(transcript: dict) -> str:
    """Convert Fireflies date (ms epoch) to ISO date string."""
    date_val = transcript.get("date")
    if not date_val:
        return "Unknown"
    try:
        import datetime
        # Fireflies returns milliseconds
        ts = int(date_val) / 1000
        return datetime.datetime.utcfromtimestamp(ts).strftime("%Y-%m-%d")
    except Exception:
        return str(date_val)
