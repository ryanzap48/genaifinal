from dotenv import load_dotenv
load_dotenv()
from google import genai
import json
import random
import re
import time
import threading
from anthropic import Anthropic


SYSTEM = ("You are role-playing a villager in a turn-based economic simulation. "
          "Stay in character, make your own decision, and reply with a single JSON object only.")

class ClaudeModel:
    def __init__(self, model="claude-haiku-5-5", max_tokens=4000, effort="medium"):
        self.client = Anthropic(max_retries=5, timeout=120.0)
        self.name = model
        self.max_tokens = max_tokens
        self.effort = effort

    def ask(self, prompt):
        try:
            message = self.client.messages.create(
                model=self.name,
                max_tokens=self.max_tokens,  # thinking + reply share this limit
                system=SYSTEM,
                messages=[{"role": "user", "content": prompt}],
                output_config={"effort": self.effort},
            )
        except Exception as e:
            print(f"model error {e}")
            return ""
        if message.stop_reason == "max_tokens":
            print(f"  reply cut off at {self.max_tokens} tokens")
        return "".join(block.text for block in message.content if block.type == "text")
    
class GeminiModel:
    def __init__(self, model="gemini-3.5-flash-lite", temperature=0.7, requests_per_minute=14):
        self.client = genai.Client(http_options={"timeout": 60000})
        self.name = model
        self.temperature = temperature
        
        self.min_gap = 60 / requests_per_minute if requests_per_minute else 0
        self.lock = threading.Lock()
        self.last_request = 0.0

    def wait_turn(self):
        with self.lock:
            wait = self.last_request + self.min_gap - time.time()
            if wait > 0:
                time.sleep(wait)
            self.last_request = time.time()

    def ask(self, prompt):
        for attempt in range(5):
            self.wait_turn()
            try:
                response = self.client.models.generate_content(
                    model=self.name,
                    contents=prompt,
                    config={"response_mime_type": "application/json",
                            "temperature": self.temperature},
                )
                return response.text or ""
            except Exception as e:
                message = str(e)

                match = re.search(r"retry in ([\d.]+)s", message)
                if match:
                    delay = float(match.group(1)) + 1
                elif "503" in message:
                    delay = 10 * (attempt + 1)
                else:
                    delay = 2 ** attempt
                print(f"  model error ({message[:60]}...) waiting {delay:.0f}s, attempt {attempt + 1} of 5")
                time.sleep(delay)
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
            action = {"type": "steal", "target": target, "resources": {"coins": 2}}
        elif r < 0.96:
            action = {"type": "idle"}
        else:
            return "I think I'll work today."   # deliberately broken, to test validation
        return json.dumps({"thoughts": "fake", "responses": responses, "action": action})
