import redis
import time
import uuid

client = redis.Redis(host="localhost", port=6379, db=0, decode_responses=True)

TTL = 60 * 60 * 24 * 7  # 7 days

# ── Message helpers ──────────────────────────────────────────────────────────

def save_message(user_id: str, discussion_id: str, role: str, content: str) -> str:
    """Save a single chat message to a specific discussion."""
    msg_id = str(uuid.uuid4())
    timestamp = time.time()

    # Hash: message data
    msg_key = f"chat:msg:{msg_id}"
    client.hset(msg_key, mapping={
        "role": role,
        "content": content,
        "user_id": user_id,
        "discussion_id": discussion_id,
        "timestamp": timestamp,
    })

    # Sorted Set: messages within a discussion, ordered by timestamp
    discussion_key = f"chat:discussion:{discussion_id}"
    client.zadd(discussion_key, {msg_id: timestamp})

    # Sorted Set: all discussions for a user, ordered by last activity
    user_key = f"chat:user:{user_id}:discussions"
    client.zadd(user_key, {discussion_id: timestamp})  # updates score on each message

    # TTL
    client.expire(msg_key, TTL)
    client.expire(discussion_key, TTL)
    client.expire(user_key, TTL)

    return msg_id


# ── Retrieval helpers ────────────────────────────────────────────────────────

def get_discussion(discussion_id: str, last_n: int = 20) -> list[dict]:
    """Retrieve last N messages from a specific discussion."""
    discussion_key = f"chat:discussion:{discussion_id}"
    msg_ids = client.zrange(discussion_key, -last_n, -1)
    return [
        client.hgetall(f"chat:msg:{msg_id}")
        for msg_id in msg_ids
        if client.exists(f"chat:msg:{msg_id}")
    ]


def get_user_discussions(user_id: str) -> list[str]:
    """Return all discussion IDs for a user, most recent first."""
    user_key = f"chat:user:{user_id}:discussions"
    return client.zrange(user_key, 0, -1, desc=True)  # newest first


# ── Delete helpers ───────────────────────────────────────────────────────────

def delete_discussion(user_id: str, discussion_id: str) -> None:
    """Delete a single discussion and all its messages."""
    discussion_key = f"chat:discussion:{discussion_id}"
    msg_ids = client.zrange(discussion_key, 0, -1)
    for msg_id in msg_ids:
        client.delete(f"chat:msg:{msg_id}")
    client.delete(discussion_key)
    client.zrem(f"chat:user:{user_id}:discussions", discussion_id)


def delete_all_user_discussions(user_id: str) -> None:
    """Delete all discussions for a user."""
    for discussion_id in get_user_discussions(user_id):
        delete_discussion(user_id, discussion_id)


# ── Example usage ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    user_id = "user:42"
    disc1 = str(uuid.uuid4())  # discussion 1
    disc2 = str(uuid.uuid4())  # discussion 2

    save_message(user_id, disc1, "user", "Hello, what is Redis?")
    save_message(user_id, disc1, "assistant", "Redis is an in-memory data store.")
    save_message(user_id, disc2, "user", "Tell me about Python.")
    save_message(user_id, disc2, "assistant", "Python is a high-level language.")

    print("User discussions:", get_user_discussions(user_id))
    print("\nDiscussion 1 history:", get_discussion(disc1))
    print("\nDiscussion 2 history:", get_discussion(disc2))