import logging

from ...services.llm_service import LLMService

logger = logging.getLogger(__name__)

VISION_MODEL = "qwen/qwen3.6-27b"


async def identify_dish_from_image(llm: LLMService, image: str) -> str | None:
    """image may be a base64 data URI or a plain URL - both are valid values for
    an OpenAI-style image_url.url, so no branching is needed here."""
    content = [
        {
            "type": "text",
            "text": (
                "In one short phrase, name the dish/food item shown in this image "
                "(and any visible cuisine/spice cues). Do not describe the plate or background."
            ),
        },
        {"type": "image_url", "image_url": {"url": image}},
    ]
    try:
        response = await llm.groq_chat_completion(
            model=VISION_MODEL,
            messages=[{"role": "user", "content": content}],
            max_tokens=100,
        )
        text = response.choices[0].message.content
        return text.strip() if text else None
    except Exception:
        logger.warning("Image identification failed", exc_info=True)
        return None