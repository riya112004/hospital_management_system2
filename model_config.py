import os


MODEL_DEFAULTS = {
    # Categorize appointment symptoms and suggest a medical specialty.
    "GEMINI_MODEL": "gemini-3.5-flash-lite",

    # Generate doctor-facing summaries of uploaded laboratory reports.
    "GROQ_MODEL": "openai/gpt-oss-120b",

    # Transcribe uploaded and live clinical audio.
    "WHISPER_MODEL_SIZE": "large-v3-turbo",

    # Optional fast model for provisional words during live transcription.
    "PARTIAL_MODEL_SIZE": "tiny",

    # Summarize completed clinical consultations from their transcripts.
    "CLINICAL_SUMMARY_MODEL": "qwen3:4b",
    
    # Generate structured discharge summaries.
    "OLLAMA_MODEL": "qwen3:0.6b",
}


def get_model(env_name: str, default: str | None = None) -> str:
    """Return a model setting, preserving its environment-variable override."""
    if default is None:
        default = MODEL_DEFAULTS[env_name]
    return os.environ.get(env_name, default)
