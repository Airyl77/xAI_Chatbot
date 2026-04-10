import os
import uuid

from xai_sdk import Client
from xai_sdk.chat import user, system, assistant
from dotenv import load_dotenv
from pprint import pprint
from rich.console import Console
from rich.live import Live
from rich.markdown import Markdown
import dbsync

load_dotenv()
user_id = "user:Test"

console = Console()
console.width = 120

MAX_RAW_TURNS = 30

with open("system_prompt.txt", "r") as f:
    SYSTEM_PROMPT = f.read()

with open("static_first.txt", "r") as f:
    static_first_message = f.read()

client = Client(
    api_key=os.getenv("XAI_API_KEY"),
    management_api_key=os.getenv("XAI_MANAGEMENT_API_KEY"),
    timeout=3600,
)

def create_summary_prompt(messages_to_summarize: list[dict], existing_summary = "") -> str:
    new_chunk = ""
    # f"{msg['role'].upper()}: {msg['content'][:300]}..."  # truncate for brevity
    for msg in messages_to_summarize:
        role = msg['role'].upper()
        if role in ('USER', 'ASSISTANT'):
            new_chunk += f"\n{role}: {msg['content']}"  # not truncated

    return f"""Here is the existing summary of the roleplay session so far (may be empty for the first summarization):

<existing_summary>
{existing_summary}
</existing_summary>

Here is the new conversation chunk to incorporate:

<new_chunk>
{new_chunk}
</new_chunk>

Please update the existing summary by merging in any new information from the conversation chunk.
- Add new facts, events, characters, and dynamics
- Update existing entries if something has changed
- Remove entries that are no longer relevant
- Keep the same output format as the existing summary
- Do not include any preamble or explanation, output only the updated summary"""

def generate_summary(messages_to_summarize: list[dict], previous_summary = "") -> str:
    prompt = create_summary_prompt(messages_to_summarize, previous_summary)

    response = client.chat.create(model="grok-4-1-fast-non-reasoning",
                                  store_messages=False,
                                  max_tokens=8000,
                                  )
    response.append(system("""You are a concise summarization assistant for a roleplay session.
Your job is to extract and compress key information from conversation history into a structured summary.

Rules:
- Be factual and objective, do not editorialize
- Use bullet points, not prose
- Be as concise as possible — every token counts
- Never invent or infer facts not explicitly stated in the conversation
- Preserve exact names, places, and any specific details mentioned
- Do not summarize the last user/assistant exchange — that will be kept verbatim

Output format:
## Characters
- <name>: <brief description, role, notable traits>

## Location & Setting
- <current location and any relevant world details>

## Key Events
- <what happened, in chronological order>

## Relationship Dynamics
- <how characters relate to each other, trust levels, tensions>

## Important Facts
- <anything established that must be remembered: agreements, secrets, rules, items>"""))
    response.append(user(prompt))

    summary_text = response.sample().content
    # Optional: wrap it nicely
    return f"{summary_text}"

def load_latest_discussion(user_id: str):
    last_discussion_id = dbsync.get_user_discussions(user_id)[0]
    chat = client.chat.create(model="grok-4-1-fast-reasoning",
                              store_messages=False,
                              temperature=0.9,
                              top_p=0.9,
                              max_tokens=1500)
    # chat.append(system(SYSTEM_PROMPT))
    # chat.append(assistant(static_first_message))
    # chat.append(user("start"))

    messages = dbsync.get_discussion(last_discussion_id, -1)
    if messages[0]['role'] == 'system':
        chat.append(system(messages[0]['content']))
        chat = generate_history_summary(chat, messages[1:])
    else:
        chat = generate_history_summary(chat, messages)

    return chat, last_discussion_id


def create_new_discussion(user_id: str):
    chat = client.chat.create(model="grok-4-1-fast-reasoning",
                              store_messages=False,
                              temperature=0.9,
                              top_p=0.9,
                              max_tokens=1500)
    chat.append(system(SYSTEM_PROMPT))
    chat.append(assistant(static_first_message))
    chat.append(user(""))
    # chat.append(assistant(response.content))
    # or chat.complete() / .stream() etc.
    discussion_id = str(uuid.uuid4())
    dbsync.save_message(user_id, discussion_id, "system", SYSTEM_PROMPT)
    dbsync.save_message(user_id, discussion_id, "assistant", static_first_message)
    response = chat.sample()  # or chat.complete() / .stream() etc.

    console.print("Liz:", response.content)
    console.print("usage:", response.usage.prompt_tokens, response.usage.cached_prompt_text_tokens,
                  response.usage.completion_tokens)
    dbsync.save_message(user_id, discussion_id, "assistant", response.content)
    chat.append(response)

    return chat, discussion_id  # discussion 1

def recreate_discussion(discussion_id: str, old_chat, prev_summary = ""):
    new_chat = client.chat.create(model="grok-4-1-fast-reasoning",
                              store_messages=False,
                              temperature=0.9,
                              top_p=0.9,
                              max_tokens=1500)
    new_chat.append(system(SYSTEM_PROMPT))
    if prev_summary == "":
        summary = generate_summary(dbsync.get_discussion(discussion_id, -1))
    else:
        summary = generate_summary(dbsync.get_discussion(discussion_id), prev_summary)
    new_chat.append(user(f"[Session context — do not reply to this, just use it as background]\n\n{summary}"))
    new_chat.append(assistant('[Understood. I have the session context.]'))
    for msg in old_chat.messages[-10:]:
        new_chat.append(msg)

    return new_chat, summary  # discussion 1

def generate_history_summary(chatlink, messages_list: list[dict]):
    history_summary = ""
    while len(messages_list) > MAX_RAW_TURNS:
        messages_to_summarize = messages_list[:MAX_RAW_TURNS]
        messages_list = messages_list[MAX_RAW_TURNS:]
        history_summary = generate_summary(messages_to_summarize, history_summary)

    for msg in messages_list:
        if msg['role'] == 'system':
            chatlink.append(system(msg['content']))
        elif msg['role'] == 'assistant':
            chatlink.append(assistant(msg['content']))
        elif msg['role'] == 'user':
            chatlink.append(user(msg['content']))

    console.print(history_summary)
    console.print()

    return chatlink

# SYSTEM_PROMPT = "You are the wealthy wife of a millionare, which suddenly got asked on the street"

chat, disc1 = load_latest_discussion(user_id)

summary = ""

while True:
    user_input = input("You: ")
    if user_input.strip().lower() in ("exit", "quit", "stop simulation"):
        break
    elif user_input.strip().lower() in ("state"):
        console.print(summary)
        console.print()
    else:
        chat.append(user(user_input))
        dbsync.save_message(user_id, disc1, "user", user_input)

        # response = chat.stream()  # or chat.complete() / .stream() etc.

        buffer = ""
        final_response = None

        with Live("", console=console, refresh_per_second=4, vertical_overflow="visible") as live:
            buffer += "[bold magenta]Liz:[/bold magenta] "
            live.update(buffer)
            for final_response, chunk in chat.stream():
                if chunk.content:
                    buffer += chunk.content
                    live.update(buffer)

        console.print()  # newline after streaming is done

        # Now you can append the full assistant response to continue the conversation
        if final_response is not None:
            chat.append(final_response)
            dbsync.save_message(user_id, disc1, "assistant", final_response.content)
            console.print("usage:", final_response.usage.prompt_tokens, final_response.usage.cached_prompt_text_tokens,
                              final_response.usage.completion_tokens)
            console.print()
            if len(chat.messages) > MAX_RAW_TURNS:
                chat, summary = recreate_discussion(disc1, chat, summary)

    # console.print("Liz:", Markdown(response.content))
    # console.print("usage:", response.usage.prompt_tokens, response.usage.cached_prompt_text_tokens, response.usage.completion_tokens)
    # chat.append(response)
    # print(len(chat.messages))

