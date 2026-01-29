"""Webhook server for real-time forum ingestion."""
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
from ai.coco_flow import process_single_post
import logging
import hmac
import hashlib
from config import settings

logger = logging.getLogger(__name__)

app = FastAPI(title="FlawdBot Webhooks", version="0.1.0")


class DiscordWebhook(BaseModel):
    """Discord webhook payload."""
    type: int
    token: Optional[str] = None
    data: Optional[Dict[str, Any]] = None


class DiscordMessage(BaseModel):
    """Discord message structure."""
    id: str
    content: str
    author: Dict[str, Any]
    timestamp: str
    thread_id: Optional[str] = None


def verify_discord_webhook(payload: bytes, signature: str, secret: str) -> bool:
    """Verify Discord webhook signature."""
    if not secret:
        return True  # Skip verification if no secret configured

    expected_sig = "sha256=" + hmac.new(
        secret.encode(), payload, hashlib.sha256
    ).hexdigest()

    return hmac.compare_digest(expected_sig, signature)


async def handle_discord_message(message: DiscordMessage):
    """Process a Discord forum message."""
    try:
        post_data = {
            "thread_id": message.thread_id or message.id,
            "title": f"Thread {message.thread_id}",
            "content": message.content,
            "author": message.author.get("username", "unknown"),
            "created_at": message.timestamp,
            "recent_messages": "",
        }

        await process_single_post(post_data)
        logger.info(f"Processed Discord message {message.id}")

    except Exception as e:
        logger.error(f"Error processing Discord message: {e}")


@app.post("/webhooks/discord")
async def discord_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_signature_ed25519: Optional[str] = None,
):
    """
    Handle Discord webhooks.

    Discord sends webhook events for:
    - Message creation
    - Thread creation
    - Message updates
    """
    try:
        # Verify signature if configured
        if hasattr(settings, "discord_webhook_secret"):
            payload = await request.body()
            if not verify_discord_webhook(
                payload,
                x_signature_ed25519 or "",
                settings.discord_webhook_secret,
            ):
                raise HTTPException(status_code=401, detail="Invalid signature")

        data = await request.json()

        # Handle different event types
        event_type = data.get("type")

        if event_type == 1:  # PING
            return {"type": 1}

        elif event_type == 0:  # MESSAGE_CREATE
            message_data = data.get("d", {})

            # Only process forum messages
            if message_data.get("guild_id") and message_data.get("channel_id"):
                message = DiscordMessage(
                    id=message_data.get("id"),
                    content=message_data.get("content", ""),
                    author=message_data.get("author", {}),
                    timestamp=message_data.get("timestamp"),
                    thread_id=message_data.get("thread_id"),
                )

                background_tasks.add_task(handle_discord_message, message)

        return {"status": "accepted"}

    except Exception as e:
        logger.error(f"Error in Discord webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/webhooks/discourse")
async def discourse_webhook(request: Request, background_tasks: BackgroundTasks):
    """
    Handle Discourse webhooks.

    Discourse sends events for:
    - Post creation
    - Topic creation
    - Post updates
    """
    try:
        data = await request.json()

        event_type = data.get("event_type")

        if event_type in ["post_created", "post_edited"]:
            post = data.get("post", {})

            post_data = {
                "thread_id": str(post.get("topic_id", "")),
                "title": post.get("topic_title", ""),
                "content": post.get("cooked", ""),
                "author": post.get("username", "unknown"),
                "created_at": post.get("created_at", ""),
                "recent_messages": "",
            }

            background_tasks.add_task(process_single_post, post_data)
            logger.info(f"Processed Discourse post {post.get('id')}")

        return {"status": "accepted"}

    except Exception as e:
        logger.error(f"Error in Discourse webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/webhooks/generic")
async def generic_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
):
    """
    Generic webhook for other forum platforms.

    Expected JSON structure:
    {
        "thread_id": "string",
        "title": "string",
        "content": "string",
        "author": "string",
        "created_at": "ISO8601 string",
        "recent_messages": "string (optional)"
    }
    """
    try:
        data = await request.json()

        # Validate required fields
        required = ["thread_id", "content", "author"]
        missing = [f for f in required if f not in data]

        if missing:
            raise HTTPException(
                status_code=400,
                detail=f"Missing required fields: {', '.join(missing)}",
            )

        post_data = {
            "thread_id": data["thread_id"],
            "title": data.get("title", ""),
            "content": data["content"],
            "author": data["author"],
            "created_at": data.get("created_at", ""),
            "recent_messages": data.get("recent_messages", ""),
        }

        background_tasks.add_task(process_single_post, post_data)
        logger.info(f"Processed generic webhook for thread {data['thread_id']}")

        return {"status": "accepted"}

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error in generic webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/webhooks/health")
async def webhook_health():
    """Health check for webhook server."""
    return {"status": "healthy", "service": "webhooks"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
