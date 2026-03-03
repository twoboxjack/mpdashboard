"""Per-transcript GTM analysis using Claude with structured outputs."""
import json
from typing import Optional
from pydantic import BaseModel, Field
import anthropic

from .config import ANTHROPIC_API_KEY, EXTRACTION_MODEL
from .fireflies import format_transcript_text, get_transcript_date_str

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

SYSTEM_PROMPT = """You are a GTM (Go-to-Market) intelligence analyst specializing in extracting strategic insights from sales call transcripts.

Your role is to identify signals that inform:
- Messaging and positioning strategy
- Content strategy and SEO topics
- Digital presence and channel strategy
- ICP (Ideal Customer Profile) refinement

Extract insights with precision. Use the prospect's actual language wherever possible. Focus on what the PROSPECT says — not what our team says."""

ANALYSIS_PROMPT = """Analyze this sales call transcript and extract the following GTM intelligence:

**THEMES**: Major topics discussed (be specific, not generic). Instead of "technology problems", write "challenges integrating legacy ERP with modern SaaS tools". Aim for 3-8 themes.

**PAIN POINTS**: Specific problems, frustrations, or challenges the PROSPECT expressed. Use their language. Be concrete and specific. Do NOT include pains that our solution already solved — focus on what they currently struggle with.

**JOBS TO BE DONE**: The underlying goals the prospect is trying to accomplish. These are the "why" behind their surface-level pains. Examples: "become the single source of truth for revenue data", "reduce time spent on manual reporting", "give leadership real-time pipeline visibility".

**HOW THEY FOUND US**: How did the prospect discover us or why did they reach out? Look for phrases like "I found you through...", "a colleague mentioned...", "I saw your post...", "we were googling for...". Return null if not mentioned.

**CURRENT TOOLS**: Any specific technologies, platforms, vendors, or software systems the prospect currently uses or mentioned using. Be specific (e.g., "Salesforce", "HubSpot", "Notion", "Excel/Google Sheets").

**COMPETITORS MENTIONED**: Any competitors, alternative solutions, or workarounds the prospect mentioned evaluating, currently using for similar purposes, or considering. Include indirect competitors and DIY approaches.

**KEY QUOTES**: Compelling verbatim quotes from the PROSPECT (not from our team). Choose quotes that:
- Capture their pain in their own words
- Express what they're trying to achieve
- Reveal how they think about the problem space
- Would resonate with other prospects like them

Only extract real signals from this transcript. Leave arrays empty and fields null if not mentioned.

---

Call Title: {title}
Call Date: {date}
Participants: {participants}

TRANSCRIPT:
{transcript_text}"""


class Quote(BaseModel):
    text: str = Field(description="Verbatim quote from the prospect, word-for-word")
    speaker: str = Field(description="Name or role of the speaker (prospect only)")
    context: str = Field(description="1-sentence context explaining why this quote is significant for GTM")


class TranscriptInsights(BaseModel):
    themes: list[str] = Field(
        description="Major topics discussed, specific and concrete (not generic)"
    )
    pain_points: list[str] = Field(
        description="Specific current problems or frustrations expressed by the prospect"
    )
    jobs_to_be_done: list[str] = Field(
        description="Underlying goals the prospect is trying to accomplish"
    )
    how_found_us: Optional[str] = Field(
        default=None,
        description="How the prospect discovered us or why they reached out. Null if not mentioned."
    )
    current_tools: list[str] = Field(
        description="Specific technologies, platforms, or vendors the prospect currently uses"
    )
    competitors_mentioned: list[str] = Field(
        description="Competitors or alternative solutions mentioned"
    )
    key_quotes: list[Quote] = Field(
        description="Compelling verbatim quotes from the prospect for messaging/positioning use"
    )


def build_analysis_prompt(transcript: dict) -> str:
    """Build the analysis prompt for a transcript."""
    title = transcript.get("title") or "Untitled Call"
    date = get_transcript_date_str(transcript)

    # Build participants list
    participants = []
    attendees = transcript.get("meeting_attendees") or []
    for attendee in attendees:
        name = attendee.get("displayName") or attendee.get("email") or ""
        if name:
            participants.append(name)
    if not participants:
        raw_participants = transcript.get("participants") or []
        participants = raw_participants[:10]  # Limit to 10

    participants_str = ", ".join(participants) if participants else "Unknown"

    transcript_text = format_transcript_text(transcript)

    # Truncate extremely long transcripts to fit context (keep first 150K chars ~= 40K tokens)
    max_chars = 150_000
    if len(transcript_text) > max_chars:
        transcript_text = transcript_text[:max_chars] + "\n\n[Transcript truncated for length]"

    return ANALYSIS_PROMPT.format(
        title=title,
        date=date,
        participants=participants_str,
        transcript_text=transcript_text,
    )


def analyze_transcript(transcript: dict) -> TranscriptInsights:
    """Analyze a single transcript and return structured GTM insights."""
    prompt = build_analysis_prompt(transcript)

    response = client.messages.parse(
        model=EXTRACTION_MODEL,
        max_tokens=4096,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}],
        output_format=TranscriptInsights,
    )

    return response.parsed_output


def load_cached_analysis(transcript_id: str) -> Optional[dict]:
    """Load a previously cached analysis result."""
    from .config import ANALYZED_DIR
    path = ANALYZED_DIR / f"{transcript_id}.json"
    if path.exists():
        return json.loads(path.read_text())
    return None


def save_analysis(transcript_id: str, insights: TranscriptInsights, meta: dict) -> None:
    """Save analysis result to disk."""
    from .config import ANALYZED_DIR
    path = ANALYZED_DIR / f"{transcript_id}.json"
    data = {
        "id": transcript_id,
        "title": meta.get("title", ""),
        "date": meta.get("date", ""),
        "date_str": get_transcript_date_str(meta),
        "participants": meta.get("participants", []),
        "duration": meta.get("duration", 0),
        "insights": insights.model_dump(),
    }
    path.write_text(json.dumps(data, indent=2))
