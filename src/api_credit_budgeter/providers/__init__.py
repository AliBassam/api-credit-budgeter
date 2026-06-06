from .base import ProviderAdapter, ProviderError
from .elevenlabs import ElevenLabsAdapter

__all__ = ["ProviderAdapter", "ProviderError", "ElevenLabsAdapter", "REGISTRY", "get_adapter"]


def get_adapter(name: str):
    from .elevenlabs import ElevenLabsAdapter
    from .anthropic import AnthropicAdapter
    from .openai import OpenAIAdapter

    registry = {
        "elevenlabs": ElevenLabsAdapter,
        "anthropic": AnthropicAdapter,
        "openai": OpenAIAdapter,
    }
    if name not in registry:
        raise KeyError(f"Unknown provider: {name}")
    return registry[name]


REGISTRY = ["elevenlabs", "anthropic", "openai"]
