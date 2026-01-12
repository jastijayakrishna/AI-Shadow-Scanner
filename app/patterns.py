import json
import os
import logging
from typing import Dict, List, Any
from app.models import AIProvider

logger = logging.getLogger(__name__)

class AIPatterns:
    """Pattern definitions for detecting AI usage."""

    def __init__(self, patterns_file: str = "patterns.json"):
        self.patterns_file = patterns_file
        self.API_KEY_PATTERNS = {}
        self.IMPORT_PATTERNS = {}
        self.API_CALL_PATTERNS = {}
        self.DEPENDENCY_PATTERNS = {}
        self.MODEL_PATTERNS = {}

        self._load_patterns()

    def _load_patterns(self):
        """Load patterns from JSON file."""
        if not os.path.exists(self.patterns_file):
            # Fallback to current directory absolute path if relative fails
            current_dir = os.path.dirname(os.path.abspath(__file__))
            alternative_path = os.path.join(current_dir, self.patterns_file)
            if os.path.exists(alternative_path):
                self.patterns_file = alternative_path
            else:
                logger.error(f"Patterns file not found: {self.patterns_file}")
                return

        try:
            with open(self.patterns_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            self.API_KEY_PATTERNS = self._map_providers(data.get('api_keys', {}))
            self.IMPORT_PATTERNS = self._map_providers(data.get('imports', {}))
            self.API_CALL_PATTERNS = self._map_providers(data.get('api_calls', {}))
            self.DEPENDENCY_PATTERNS = self._map_providers(data.get('dependencies', {}))
            
            # Models need special handling
            model_data = data.get('models', {})
            self.MODEL_PATTERNS = {}
            for model_name, info in model_data.items():
                provider_str = info.get('provider')
                try:
                    provider = AIProvider(provider_str)
                except ValueError:
                    provider = AIProvider.UNKNOWN
                
                self.MODEL_PATTERNS[model_name] = {
                    'provider': provider,
                    'cost': info.get('cost', 'unknown')
                }

        except Exception as e:
            logger.error(f"Error loading patterns: {e}")

    def _map_providers(self, data: Dict[str, List[str]]) -> Dict[AIProvider, List[str]]:
        """Map string provider names to Enum."""
        mapped = {}
        for provider_name, patterns in data.items():
            try:
                # Find enum by value (e.g. "OpenAI" -> AIProvider.OPENAI)
                provider = AIProvider(provider_name)
                mapped[provider] = patterns
            except ValueError:
                logger.warning(f"Unknown provider in patterns: {provider_name}")
        return mapped
