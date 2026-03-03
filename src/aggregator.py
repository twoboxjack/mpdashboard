"""Aggregate and synthesize per-transcript insights into dashboard data using Claude."""
import json
from typing import Optional
from pydantic import BaseModel, Field
import anthropic

from .config import ANTHROPIC_API_KEY, EXTRACTION_MODEL, INSIGHTS_FILE

client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

AGGREGATION_SYSTEM = """You are a senior GTM strategist synthesizing intelligence from multiple sales calls.
Your output will directly inform messaging, positioning, content strategy, and digital presence decisions.
Be specific, actionable, and precise. Use language that resonates with buyers, not internal jargon."""

AGGREGATION_PROMPT = """You are synthesizing GTM intelligence from {n} sales call analyses.

Your task is to aggregate these per-call insights into a unified, actionable dashboard.

For **themes**, **pain_points**, **jobs_to_be_done**, **current_tools**, and **competitors**:
- Group semantically similar items under a single, clear label
- Use specific, concrete language (prospect voice where possible)
- Count how many calls mention each cluster
- Include 2-3 example verbatim items that represent each cluster
- Sort by frequency (highest first)

For **attribution_sources** (how_found_us):
- Group similar sources (e.g., "LinkedIn post", "LinkedIn ad" → "LinkedIn")
- Count occurrences, calculate percentage of all attributed calls
- Note: many calls may have null attribution — only count calls where attribution was mentioned

For **featured_quotes**:
- Select 15-25 of the most compelling, diverse quotes across all calls
- Prioritize quotes that: (1) capture pain vividly, (2) express a JTBD clearly, (3) would resonate with similar buyers
- Include the call title and date for attribution

For **synthesis**:
- Write 3-4 paragraphs summarizing the key patterns, most urgent pains, common buyer profiles, and strategic implications for messaging and content
- Be specific and actionable — this is for the GTM team to act on

RAW INSIGHTS FROM {n} CALLS:
{raw_insights}"""


class ClusterItem(BaseModel):
    label: str = Field(description="Unified label for this cluster of similar items")
    count: int = Field(description="Number of calls mentioning items in this cluster")
    examples: list[str] = Field(description="2-3 verbatim example items from transcripts")


class AttributionSource(BaseModel):
    source: str = Field(description="Attribution source, e.g., 'LinkedIn', 'Referral', 'Google Search'")
    count: int = Field(description="Number of calls mentioning this source")
    percentage: float = Field(description="Percentage of attributed calls (not total calls)")


class FeaturedQuote(BaseModel):
    text: str = Field(description="Verbatim quote from the prospect")
    speaker: str = Field(description="Speaker name or role")
    context: str = Field(description="Why this quote matters for GTM")
    call_title: str = Field(description="Title of the call this quote came from")
    call_date: str = Field(description="Date of the call")


class AggregatedInsights(BaseModel):
    themes: list[ClusterItem] = Field(description="Top discussion themes, clustered and ranked")
    pain_points: list[ClusterItem] = Field(description="Top pain points, clustered and ranked")
    jobs_to_be_done: list[ClusterItem] = Field(description="Top jobs to be done, clustered and ranked")
    attribution_sources: list[AttributionSource] = Field(description="How prospects are finding us")
    current_tools: list[ClusterItem] = Field(description="Tools/platforms prospects currently use")
    competitors: list[ClusterItem] = Field(description="Competitors and alternatives mentioned")
    featured_quotes: list[FeaturedQuote] = Field(description="Most compelling quotes for messaging/positioning")
    synthesis: str = Field(description="3-4 paragraph executive summary of patterns and strategic implications")


def aggregate_insights(analyzed_transcripts: list[dict]) -> AggregatedInsights:
    """Synthesize all per-transcript insights into aggregated dashboard data."""
    n = len(analyzed_transcripts)

    # Build compact representation of all insights for Claude
    compact = []
    for t in analyzed_transcripts:
        insights = t.get("insights", {})
        entry = {
            "call_id": t.get("id"),
            "title": t.get("title"),
            "date": t.get("date_str", ""),
            "themes": insights.get("themes", []),
            "pain_points": insights.get("pain_points", []),
            "jobs_to_be_done": insights.get("jobs_to_be_done", []),
            "how_found_us": insights.get("how_found_us"),
            "current_tools": insights.get("current_tools", []),
            "competitors_mentioned": insights.get("competitors_mentioned", []),
            "key_quotes": insights.get("key_quotes", []),
        }
        compact.append(entry)

    raw_insights_str = json.dumps(compact, indent=2)

    # Truncate if needed (very unlikely to exceed context window)
    max_chars = 180_000
    if len(raw_insights_str) > max_chars:
        raw_insights_str = raw_insights_str[:max_chars] + "\n... [truncated]"

    prompt = AGGREGATION_PROMPT.format(n=n, raw_insights=raw_insights_str)

    response = client.messages.parse(
        model=EXTRACTION_MODEL,
        max_tokens=8192,
        thinking={"type": "adaptive"},
        system=AGGREGATION_SYSTEM,
        messages=[{"role": "user", "content": prompt}],
        output_format=AggregatedInsights,
    )

    return response.parsed_output


def save_insights(aggregated: AggregatedInsights, meta: dict) -> None:
    """Save aggregated insights to the insights file."""
    data = {
        "meta": meta,
        "insights": aggregated.model_dump(),
    }
    INSIGHTS_FILE.write_text(json.dumps(data, indent=2))


def load_insights() -> Optional[dict]:
    """Load aggregated insights from disk."""
    if INSIGHTS_FILE.exists():
        return json.loads(INSIGHTS_FILE.read_text())
    return None
