from langchain_community.embeddings import FastEmbedEmbeddings

_text_embeddings_model: FastEmbedEmbeddings | None = None


def get_text_embeddings_model() -> FastEmbedEmbeddings:
    """Lazily loads the FastEmbed ONNX model on first use instead of at boot,
    so a memory-constrained host isn't forced to load it before it's needed."""
    global _text_embeddings_model
    if _text_embeddings_model is None:
        _text_embeddings_model = FastEmbedEmbeddings()
    return _text_embeddings_model
