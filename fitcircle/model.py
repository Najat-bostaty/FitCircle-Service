import json
from typing import Protocol
from groq import Groq
from .schemas import ExtractedRequest


class ModelClient(Protocol):
    def extract(self, customer_message: str, conversation_context: dict) -> ExtractedRequest: ...
    def reply(self, payload: dict) -> str: ...


class ModelConfigurationError(RuntimeError):
    pass


class GroqModelClient:
    def __init__(self, api_key: str | None, model: str, extract_prompt: str, reply_prompt: str):
        if not api_key:
            raise ModelConfigurationError("GROQ_API_KEY is missing. Add it to .env before calling the live endpoint.")
        self.client = Groq(api_key=api_key)
        self.model = model
        self.extract_prompt = extract_prompt
        self.reply_prompt = reply_prompt

    def extract(self, customer_message, conversation_context):
        schema = ExtractedRequest.model_json_schema()
        result = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": self.extract_prompt},
                {"role": "user", "content": json.dumps({"customer_message": customer_message, "conversation_context": conversation_context}, ensure_ascii=False)},
            ],
            response_format={"type": "json_schema", "json_schema": {"name": "booking_extraction", "strict": True, "schema": schema}},
            temperature=0,
        )
        content = result.choices[0].message.content
        return ExtractedRequest.model_validate_json(content)

    def reply(self, payload):
        result = self.client.chat.completions.create(
            model=self.model,
            messages=[{"role": "system", "content": self.reply_prompt}, {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            temperature=0.2,
        )
        return result.choices[0].message.content.strip()

