from pyrogram import Client, filters
from pyrogram.types import CallbackQuery, Message, ForceReply
from bot.config import load_settings
from bot.database import db
from bot.states import state_mgr
from bot.utils.formatting import format_request_msg
from bot.utils.keyboards import group_post_kb, fulfiller_accept_kb
import json
import re
import asyncio
import time

async def auto_delete(messages, delay=10):
    await asyncio.sleep(delay)
    for m in messages:
        try: await m.delete()
        except: pass

@Client.on_callback_query(filters.regex("^cancel_"))
async def handle_cancel(client: Client, call: CallbackQuery):
    req_id = call.data.split("_")[1]
    req = db.get_request(req_id)
    config = load_settings()
    
    is_admin = db.is_admin(call.from_user.id, config["OWNER_ID"])
    is_requester = (call.from_user.id == req["req_user_id"])
    
    if not (is_admin or is_requester):
        return await call.answer("⚠️ Only requester or admin can cancel.", show_alert=True)
        
    if is_requester and not is_admin:
        if config.get("CANCEL_TIMER_ENABLED", False):
            timer_mins = config.get("CANCEL_TIMER_MINS", 10)
            req_time = req.get("timestamp", 0)
            if time.time() - req_time > (timer_mins * 60):
                return await call.answer(f"⏳ Time limit ({timer_mins} mins) exceeded. Only admins can cancel this now.", show_alert=True)

    status = "Cancelled by Admin ❌" if (is_admin and not is_requester) else "Cancelled by User 🗑"
    db.update_request(req_id, "status", status)
    req["status"] = status
    
    try:
        await client.send_message(req["req_user_id"], f"⚠️ Your Request #{req_id} (`{req.get('title', 'Unknown')}`) was {status}.")
    except: pass
    
    await call.message.edit_text(format_request_msg(req))
    await call.answer(f"Request {status}")

@Client.on_callback_query(filters.regex("^reject_"))
async def handle_reject(client: Client, call: CallbackQuery):
    req_id = call.data.split("_")[1]
    if not db.is_admin(call.from_user.id, load_settings()["OWNER_ID"]):
        return await call.answer("⚠️ Admins only.", show_alert=True)
    
    await call.message.reply(
        f"Admin @{call.from_user.username or call.from_user.first_name}, reply to this message with the **reason for rejecting Request #{req_id}**\n**(Type 'cancel' to abort):**",
        reply_markup=ForceReply(selective=True)
    )
    await call.answer("Reply with reason.")

@Client.on_callback_query(filters.regex("^fulfill_"))
async def handle_fulfill(client: Client, call: CallbackQuery):
    req_id = call.data.split("_")[1]
    
    prompt_msg = await call.message.reply(
        f'''@{call.from_user.username or call.from_user.first_name} Reply to this message with the link or file for **Request #{req_id}**
**(Type 'cancel' to abort):**''',
        reply_markup=ForceReply(selective=True)
    )
    await call.answer("Reply with link.")

    async def timeout_abort():
        await asyncio.sleep(20)
        try:
            req = db.get_request(req_id)
            if req.get("status") == "Open":
                await prompt_msg.delete()
                abort_msg = await call.message.reply(f"⏳ **Fulfillment for Request #{req_id} automatically aborted due to 20-second timeout.**")
                await asyncio.sleep(5)
                await abort_msg.delete()
        except:
            pass

    asyncio.create_task(timeout_abort())

@Client.on_message(filters.group & filters.reply)
async def process_group_replies(client: Client, message: Message):
    config = load_settings()
    if message.chat.id != config.get("GROUP_ID"): return
    parent = message.reply_to_message.text or ""

    if "with the link or file for Request #" in parent:
        match = re.search(r'Request #(\d+)', parent)
        if not match: return
        req_id = match.group(1)
        
        if message.text and message.text.lower() == 'cancel':
            c = await message.reply("✅ Fulfillment cancelled.")
            asyncio.create_task(auto_delete([message.reply_to_message, message, c], 5))
            return
            
        req = db.get_request(req_id)
        if req["status"] != "Open": return await message.reply("⚠️ Request not open.")

        link_text = message.text if message.text else "File provided."
        db.update_request(req_id, "fulfiller_id", message.from_user.id)
        db.update_request(req_id, "fulfiller_name", message.from_user.first_name)
        db.update_request(req_id, "link", link_text)
        db.update_request(req_id, "status", "Fulfilled (User approval needed)")
        db.update_request(req_id, "fulfilled_time", time.time())
        req = db.get_request(req_id)
        
        group_id_str = str(config.get("GROUP_ID")).replace("-100", "")
        post_link = f"https://t.me/c/{group_id_str}/{req.get('group_msg_id', '')}"
        
        try:
            await client.send_message(
                req["req_user_id"],
                f"🎉 **Good News!** Link provided for **[Request #{req_id}]({post_link})** (`{req.get('title', 'Unknown')}`)!\n\n**Provided:** {link_text}\n\nAccept?",
                reply_markup=fulfiller_accept_kb(req_id),
                disable_web_page_preview=True
            )
        except: pass
        
        await client.edit_message_text(config["GROUP_ID"], req["group_msg_id"], format_request_msg(req), reply_markup=group_post_kb(req_id, is_open=False, show_actions=False))
        c = await message.reply("✅ Sent to requester for verification.")
        asyncio.create_task(auto_delete([message.reply_to_message, message, c], 10))

    elif "reason for rejecting Request #" in parent:
        if not db.is_admin(message.from_user.id, config["OWNER_ID"]): return
        match = re.search(r'Request #(\d+)', parent)
        if not match: return
        req_id = match.group(1)
        
        if message.text and message.text.lower() == 'cancel':
            c = await message.reply("✅ Rejection cancelled.")
            asyncio.create_task(auto_delete([message.reply_to_message, message, c], 5))
            return
            
        db.update_request(req_id, "status", "Rejected by Admin ❌")
        db.update_request(req_id, "reject_reason", message.text)
        req = db.get_request(req_id)
        
        try:
            await client.send_message(req["req_user_id"], f"❌ Request #{req_id} (`{req.get('title', 'Unknown')}`) **Rejected**.\n\n**Reason:** {message.text}")
        except: pass
        
        await client.edit_message_text(config["GROUP_ID"], req["group_msg_id"], format_request_msg(req))
        c = await message.reply(f"✅ Request #{req_id} rejected.")
        asyncio.create_task(auto_delete([message.reply_to_message, message, c], 10))

@Client.on_callback_query(filters.regex("^satisfied_"))
async def accept_link(client: Client, call: CallbackQuery):
    req_id = call.data.split("_")[1]
    
    db.update_request(req_id, "status", "Completed ✅")
    req = db.get_request(req_id)
    config = load_settings()
    
    group_id_str = str(config.get("GROUP_ID")).replace("-100", "")
    post_link = f"https://t.me/c/{group_id_str}/{req.get('group_msg_id', '')}"
    link_text = req.get('link', 'No link recorded')

    await client.edit_message_text(
        config["GROUP_ID"], 
        req["group_msg_id"], 
        format_request_msg(req), 
        reply_markup=group_post_kb(req_id, is_open=False, approval_needed=False, show_actions=False)
    )
    
    await call.message.edit_text(
        f"🎉 **Request Completed!**\n\nYour **[Request #{req_id}]({post_link})** (`{req.get('title', 'Unknown')}`) has been completed.\n\n📥 **Your Link:** {link_text}\n\nYou can now send a new request anytime using the /request command! 🚀",
        disable_web_page_preview=True
    )

@Client.on_callback_query(filters.regex("^notsatisfied_"))
async def reject_link(client: Client, call: CallbackQuery):
    req_id = call.data.split("_")[1]
    state_mgr.set_state(call.from_user.id, "REJECT_LINK_REASON")
    state_mgr.update_data(call.from_user.id, reject_req_id=req_id)
    await call.message.edit_text("⚠️ Type the reason for rejecting the link:\n**(Type 'cancel' to abort):**")

@Client.on_callback_query(filters.regex("^approve_"))
async def admin_approve(client: Client, call: CallbackQuery):
    req_id = call.data.split("_")[1]
    config = load_settings()
    
    if not db.is_admin(call.from_user.id, config["OWNER_ID"]): 
        return await call.answer("⚠️ Admins only.", show_alert=True)
        
    db.update_request(req_id, "status", "Completed ✅")
    req = db.get_request(req_id)
    
    await call.message.edit_text(format_request_msg(req))
    await call.answer("Approved & Completed.")
    
    group_id_str = str(config.get("GROUP_ID")).replace("-100", "")
    post_link = f"https://t.me/c/{group_id_str}/{req.get('group_msg_id', '')}"
    link_text = req.get('link', 'No link recorded')
    
    try:
        await client.send_message(
            req["req_user_id"],
            f"🎉 **Request Completed!**\n\nYour **[Request #{req_id}]({post_link})** (`{req.get('title', 'Unknown')}`) has been approved and completed.\n\n📥 **Your Link:** {link_text}\n\nYou can now send a new request anytime using the /request command! 🚀",
            disable_web_page_preview=True
        )
    except Exception:
        pass

@Client.on_message(filters.private & filters.text, group=3)
async def process_dm_reject_reason(client: Client, message: Message):
    if message.text.startswith('/'): return
    state = state_mgr.get_state(message.from_user.id)
    if state != "REJECT_LINK_REASON": return
    
    if message.text.lower() == 'cancel':
        state_mgr.clear(message.from_user.id)
        return await message.reply("✅ Rejection cancelled.")
        
    data = state_mgr.get_data(message.from_user.id)
    req_id = data.get("reject_req_id")
    if not req_id: return
    
    reason = message.text
    db.update_request(req_id, "reject_reason", reason)
    db.update_request(req_id, "status", "Open")
    db.update_request(req_id, "fulfiller_name", None)
    db.update_request(req_id, "fulfiller_id", None)
    db.update_request(req_id, "link", None)
    
    req = db.get_request(req_id)
    config = load_settings()
    
    await client.edit_message_text(
        chat_id=config["GROUP_ID"], 
        message_id=req["group_msg_id"],
        text=format_request_msg(req),
        reply_markup=group_post_kb(req_id, is_open=True, approval_needed=False)
    )
    
    await message.reply(f"✅ Reason noted. The request has been reverted to **Open** for others to try.")
    state_mgr.clear(message.from_user.id)