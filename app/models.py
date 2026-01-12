from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Set

class RiskLevel(Enum):
    CRITICAL = "🔴 CRITICAL"
    HIGH = "🟠 HIGH"
    MEDIUM = "🟡 MEDIUM"
    LOW = "🟢 LOW"

class AIProvider(Enum):
    OPENAI = "OpenAI"
    ANTHROPIC = "Anthropic"
    COHERE = "Cohere"
    GOOGLE = "Google AI"
    AZURE_OPENAI = "Azure OpenAI"
    HUGGINGFACE = "HuggingFace"
    UNKNOWN = "Unknown"

@dataclass
class AIUsage:
    """A detected AI usage in code."""
    repo_name: str
    file_path: str
    provider: AIProvider
    detection_type: str  # "import", "api_call", "api_key", "dependency"
    line_number: Optional[int] = None
    code_snippet: Optional[str] = None
    model_name: Optional[str] = None
    last_commit_author: Optional[str] = None
    last_commit_date: Optional[str] = None
    is_public_repo: bool = False
    risk_level: RiskLevel = RiskLevel.LOW
    risk_reason: Optional[str] = None

@dataclass
class AIService:
    """A clustered AI service (group of related usages)."""
    service_id: str
    name: str
    repo_name: str
    provider: AIProvider
    models_used: Set[str]
    file_count: int
    owner: Optional[str] = None
    last_updated: Optional[str] = None
    risk_level: RiskLevel = RiskLevel.LOW
    estimated_monthly_cost: str = "Unknown"
    usages: List[AIUsage] = None

    def __post_init__(self):
        if self.usages is None:
            self.usages = []
