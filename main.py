import asyncio
import logging
import os
import time

# Python 3.14+ no longer auto-creates a main-thread event loop on get_event_loop(),
# which Pyrogram 2.x expects at import time.
try:
    asyncio.get_event_loop()
except RuntimeError:
    asyncio.set_event_loop(asyncio.new_event_loop())

from pyrogram import Client, idle
from pyrogram.types import BotCommand, BotCommandScopeDefault
from bot.config import load_settings
from bot.database import db
from bot.utils.formatting import format_request_msg
from bot.utils.keyboards import group_post_kb

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

config = load_settings()

app = Client(
    "movie_request_bot",
    api_id=config["API_ID"],
    api_hash=config["API_HASH"],
    bot_token=config["BOT_TOKEN"],
    in_memory=True,
    plugins=dict(root="bot/handlers")
)


async def _handle_http_client(reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
    """Minimal HTTP/1.1 health-check responder for Render Web Service port binding."""
    try:
        request_line = await asyncio.wait_for(reader.readline(), timeout=5.0)
        # Drain remaining headers so keep-alive / curl clients don't get reset errors.
        while True:
            line = await asyncio.wait_for(reader.readline(), timeout=5.0)
            if not line or line in (b"\r\n", b"\n"):
                break

        method = request_line.decode("utf-8", errors="ignore").split(" ", 1)[0].upper()
        body = b"Bot is running"
        headers = (
            "HTTP/1.1 200 OK\r\n"
            "Content-Type: text/plain; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n"
            "\r\n"
        ).encode("ascii")

        writer.write(headers)
        if method != "HEAD":
            writer.write(body)
        await writer.drain()
    except Exception:
        pass
    finally:
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass


async def start_health_server():
    """Bind to 0.0.0.0:$PORT so Render Web Service health checks pass."""
    port = int(os.environ.get("PORT", 10000))
    server = await asyncio.start_server(_handle_http_client, host="0.0.0.0", port=port)
    logger.info("Health-check web server listening on 0.0.0.0:%s", port)
    return server


async def auto_complete_unanswered_requests():
    """Checks every 10 minutes for requests awaiting user approval older than 72 hours."""
    while True:
        try:
            await asyncio.sleep(600)
            cfg = load_settings()
            data = db.load()
            now = time.time()
            cutoff = 72 * 3600

            for r_id, req in list(data.get("requests", {}).items()):
                if req.get("status") == "Fulfilled (User approval needed)":
                    fulfilled_time = req.get("fulfilled_time") or req.get("timestamp") or 0
                    if now - float(fulfilled_time) >= cutoff:
                        db.update_request(r_id, "status", "Completed ✅")
                        updated = db.get_request(r_id)

                        group_msg_id = updated.get("group_msg_id")
                        group_id = cfg.get("GROUP_ID")
                        if group_msg_id and group_id:
                            try:
                                await app.edit_message_text(
                                    chat_id=group_id,
                                    message_id=group_msg_id,
                                    text=format_request_msg(updated),
                                    reply_markup=group_post_kb(r_id, is_open=False, approval_needed=False, show_actions=False)
                                )
                            except Exception:
                                pass

                        u_id = updated.get("req_user_id")
                        if u_id:
                            group_id_str = str(group_id).replace("-100", "")
                            post_link = f"https://t.me/c/{group_id_str}/{group_msg_id}"
                            link_text = updated.get("link", "Link provided")
                            try:
                                await app.send_message(
                                    chat_id=u_id,
                                    text=(
                                        f"🎉 **Request Auto-Completed!**\n\n"
                                        f"Your **[Request #{r_id}]({post_link})** (`{updated.get('title', 'Unknown')}`) was automatically closed as completed after 72 hours.\n\n"
                                        f"📥 **Your Link:** {link_text}\n\n"
                                        f"You can now submit a new request anytime using /request! 🚀"
                                    ),
                                    disable_web_page_preview=True
                                )
                            except Exception:
                                pass
        except Exception as e:
            logger.error("[Auto-Complete Error]: %s", e)


async def main():
    web_server = await start_health_server()
    await app.start()

    try:
        commands = [
            BotCommand("request", "Submit a movie or series request"),
            BotCommand("rs", "Check active requests status"),
            BotCommand("close", "Close request immediately (Admins only)"),
            BotCommand("settings", "Bot configurations & limits (Owner only)"),
            BotCommand("promote", "Promote a user to admin (Owner only)"),
            BotCommand("broadcast", "Send message to all users (Admins only)")
        ]
        await app.set_bot_commands(commands, scope=BotCommandScopeDefault())
        logger.info("Bot commands menu registered with default scope!")
    except Exception as e:
        logger.warning("Failed to set bot commands: %s", e)

    logger.info("Bot started successfully!")
    auto_task = asyncio.create_task(auto_complete_unanswered_requests())
    try:
        await idle()
    finally:
        auto_task.cancel()
        web_server.close()
        await web_server.wait_closed()
        await app.stop()


if __name__ == "__main__":
    asyncio.get_event_loop().run_until_complete(main())
