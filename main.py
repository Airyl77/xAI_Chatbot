import os
import uuid
from xai_sdk import Client
from xai_sdk.chat import user, system, assistant
from dotenv import load_dotenv
from pprint import pprint
from rich.console import Console
from rich.markdown import Markdown
import dbsync

load_dotenv()
user_id = "user:Test"
disc1 = str(uuid.uuid4())  # discussion 1
console = Console()

# SYSTEM_PROMPT = "You are the wealthy wife of a millionare, which suddenly got asked on the street"

with open("system_prompt.txt", "r") as f:
    SYSTEM_PROMPT = f.read()

client = Client(
    api_key=os.getenv("XAI_API_KEY"),
    management_api_key=os.getenv("XAI_MANAGEMENT_API_KEY"),
    timeout=3600,
)

chat = client.chat.create(model="grok-4-1-fast-reasoning", store_messages=False)
chat.append(system(SYSTEM_PROMPT))
dbsync.save_message(user_id, disc1, "system", SYSTEM_PROMPT)
response = chat.sample()  # or chat.complete() / .stream() etc.
console.print("Dolly:", Markdown(response.content))
dbsync.save_message(user_id, disc1, "assistant", response.content)
chat.append(assistant(response.content))

while True:
    user_input = input("You: ")
    if user_input.strip().lower() in {"exit", "quit", "stop simulation"}:
        break

    chat.append(user(user_input))
    dbsync.save_message(user_id, disc1, "user", user_input)

    response = chat.sample()  # or chat.complete() / .stream() etc.
    console.print("Dolly:", Markdown(response.content))
    dbsync.save_message(user_id, disc1, "assistant", response.content)
    chat.append(assistant(response.content))
