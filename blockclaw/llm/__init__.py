from blockclaw.llm.base import LLMClient, LLMResponse, Message, ToolCall

__all__ = ["LLMClient", "LLMResponse", "Message", "ToolCall", "create_llm_client"]


def create_llm_client(config=None):
    """Factory: create the appropriate LLM client based on config.llm_provider.

    Returns an object satisfying the LLMClient protocol.
    """
    from blockclaw.config import BlockClawConfig

    config = config or BlockClawConfig()
    client_type = config.llm_client_type

    if client_type == "anthropic":
        from blockclaw.llm.anthropic_client import AnthropicClient

        return AnthropicClient(config)
    elif client_type == "google":
        from blockclaw.llm.google_client import GoogleClient

        return GoogleClient(config)
    else:
        from blockclaw.llm.openai_client import OpenAIClient

        return OpenAIClient(config)
