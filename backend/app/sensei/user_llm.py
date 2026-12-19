"""Run the note writer and "Ask AI" chat on the signed-in user's own Gemini key.

Regular users don't pick from the server's providers (those hold the owner's keys).
Their jobs use the virtual provider ``sensei-gemini``: Gemini's OpenAI-compatible
endpoint with the key from ``app.sensei.context``.
"""

from typing import Optional, Tuple

from app.services.provider import ProviderService

USER_PROVIDER_ID = "sensei-gemini"
AUTO_MODEL = "auto"
GEMINI_OPENAI_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


def resolve_provider(provider_id: Optional[str], model_name: Optional[str]) -> Tuple[Optional[dict], Optional[str]]:
    """Like ProviderService.get_provider_by_id, plus the per-user Gemini provider."""
    if provider_id == USER_PROVIDER_ID:
        from app.sensei import gemini, settings

        key = settings.gemini_api_key()
        if not key:
            raise gemini.GeminiUnavailable("No Gemini API key: add yours in Sensei's settings")
        model = gemini.resolve_model() if not model_name or model_name == AUTO_MODEL else model_name
        return {
            "id": USER_PROVIDER_ID,
            "name": "Gemini (your key)",
            "type": "built-in",
            "api_key": key,
            "base_url": GEMINI_OPENAI_BASE_URL,
        }, model
    return ProviderService.get_provider_by_id(provider_id), model_name
