import mimetypes
import os
import re
import tempfile

from google import genai
from google.genai import types
from pdf2image import convert_from_path

from utils.mapping import get_category_and_price

# Model can be swapped from the Render dashboard without a code change.
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

SYSTEM_PROMPT = (
    "You are an assistant that extracts only the vehicle registration number, make, "
    "model, and body/body type as plain values. Respond in this format only:\n"
    "Registration Number: <value>\n"
    "Make: <value>\n"
    "Model: <value>\n"
    "Body Type: <value>"
)

_client = None


def _get_client():
    """Create the Gemini client lazily so the app still boots if the key is missing."""
    global _client
    if _client is None:
        # Reads GEMINI_API_KEY (or GOOGLE_API_KEY) from the environment.
        _client = genai.Client()
    return _client


def _load_image(file_path):
    """Return (bytes, mime_type) for the uploaded logbook. PDFs use their first page."""
    mime_type, _ = mimetypes.guess_type(file_path)

    if mime_type == "application/pdf":
        with tempfile.TemporaryDirectory() as tempdir:
            images = convert_from_path(file_path, output_folder=tempdir, fmt="jpeg")
            image_path = os.path.join(tempdir, "page.jpg")
            images[0].save(image_path, "JPEG")
            with open(image_path, "rb") as f:
                return f.read(), "image/jpeg"

    with open(file_path, "rb") as f:
        return f.read(), mime_type or "image/jpeg"


def extract_vehicle_info(file_path):
    image_bytes, mime_type = _load_image(file_path)

    response = _get_client().models.generate_content(
        model=GEMINI_MODEL,
        contents=[
            types.Part.from_bytes(data=image_bytes, mime_type=mime_type),
            "Extract vehicle details from this image:",
        ],
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            temperature=0,
        ),
    )

    text = response.text or ""
    print("==== GEMINI OCR RESPONSE ====")
    print(text)
    print("=============================")

    reg = re.search(r"Registration Number[:：]?\s*(.+)", text, re.IGNORECASE)
    make = re.search(r"Make[:：]?\s*(.+)", text, re.IGNORECASE)
    model = re.search(r"Model[:：]?\s*(.+)", text, re.IGNORECASE)
    body = re.search(r"Body Type[:：]?\s*(.+)", text, re.IGNORECASE)

    registration = reg.group(1).strip() if reg else ''
    make_value = make.group(1).strip() if make else ''
    model_value = model.group(1).strip() if model else ''
    body_type = body.group(1).strip() if body else ''

    category, price = get_category_and_price(body_type)

    return registration, make_value, model_value, body_type, category, price
