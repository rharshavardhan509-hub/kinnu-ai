import base64
import httpx
from .config import settings


def generate_image(prompt: str) -> bytes:
    if not settings.openai_api_key:
        raise RuntimeError("Image generation is not configured. Kinnu can analyze images locally, but image creation needs an image-generation provider key.")
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    payload = {"model": settings.openai_image_model, "prompt": prompt, "size": "1024x1024", "n": 1}
    with httpx.Client(timeout=240) as client:
        r = client.post("https://api.openai.com/v1/images/generations", json=payload, headers=headers)
        r.raise_for_status()
        data = r.json()
    item = data["data"][0]
    if item.get("b64_json"):
        return base64.b64decode(item["b64_json"])
    if item.get("url"):
        with httpx.Client(timeout=120) as client:
            img = client.get(item["url"])
            img.raise_for_status()
            return img.content
    raise RuntimeError("The image provider did not return an image.")
