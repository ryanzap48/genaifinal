from dotenv import load_dotenv
load_dotenv
from google import genai
import json
import random
import re

class GeminiModel:
    def __init__(self, model="gemini-3.5-flash-lite", temperature=0.7):
        self.client = genai.Client(http_options={"timeout": 60000})
        self.name = model
        self.temperature = temperature

    def ask(self, prompt):
        try:
            response = self.client.models.generate_content(
                model=self.name,
                contents=prompt,
                config={"response_mime_type": "application/json",
                        "temperature": self.temperature},
            )
            return response.text or ""
        except Exception as e:
            print(f"model error {e}")
        return ""
    
class FakeModel:
    """random replies for testing"""

    def __init__(self, seed=0):
        self.name = "fake"
        self.rng = random.Random(seed)

    def ask(self, prompt):
        names = re.findall(r"(\w+) \(", re.search(r"Other villagers: (.*)", prompt).group(1))
        offer_ids = re.findall(r"\[offer_id (\d+)\]", prompt)
        responses = [{"offer_id": int(i), "decision": self.rng.choice(["accept", "reject"])}
                     for i in offer_ids]
        target = self.rng.choice(names)
        r = self.rng.random()
        if r < 0.55:
            action = {"type": "work"}
        elif r < 0.70:
            action = {"type": "trade", "target": target, "give": {"wood": 2}, "receive": {"food": 2}}
        elif r < 0.80:
            action = {"type": "give", "target": target, "resources": {"food": 1}}
        elif r < 0.92:
            action = {"type": "steal", "target": target, "resource": "coins", "amount": 2}
        elif r < 0.96:
            action = {"type": "idle"}
        else:
            return "I think I'll work today."   # deliberately broken, to test validation
        return json.dumps({"thoughts": "fake", "responses": responses, "action": action})
