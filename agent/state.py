from typing import TypedDict, List, Dict, Any, Optional
from pydantic import BaseModel, Field

# ----------------- STATE DEFINITION -----------------
class LeadState(TypedDict):
    target_niche: str
    num_searches: int
    company_list: List[Dict[str, Any]]
    current_lead: Dict[str, Any]
    executive_hierarchy: List[Dict[str, Any]]
    industry: str
    description: str
    status: str
    retry_count: int

# ----------------- HELPER MODELS -----------------
class ExtractedExecutive(BaseModel):
    name: str = Field(description="Full name of the executive")
    role: str = Field(description="Role or title (e.g., CEO, CTO, CFO, Founder)")
    linkedin_url: Optional[str] = Field(description="LinkedIn URL if available")

class EntityExtractionParams(BaseModel):
    company_name: str = Field(description="Name of the company")
    executives: List[ExtractedExecutive] = Field(description="List of extracted C-suite executives")
    industry: str = Field(description="The primary industry or market category for this company")
    description: str = Field(description="A concise 2-3 sentence overview of what the company does")
