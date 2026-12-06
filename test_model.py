import time
from dotenv import load_dotenv
load_dotenv()

from google import genai

client = genai.Client()

for m in client.models.list():
    if "flash" in m.name:
        print(m.name)

MODEL = "gemini-3.5-flash-lite"
response = client.models.generate_content(model=MODEL, contents="Say hello in five words.")
print(response.text)