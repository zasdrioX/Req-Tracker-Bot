from pyrogram import Client, filters
from pyrogram.types import Message, CallbackQuery
from bot.config import load_settings
from bot.database import db
from bot.states import state_mgr
from bot.utils.keyboards import (req_type_kb, get_multi_select_kb, get_single_select_kb, 
                                 skip_kb, confirm_kb, group_post_kb, LANG_OPTS, QUAL_OPTS, SUB_OPTS, TYPE_OPTS, SIZE_OPTS)
from bot.utils.formatting import format_request_msg
from datetime import datetime
import json
import traceback
import re
import requests
import asyncio

def get_topic_id(message: Message):
    return getattr(message, 'message_thread_id', None) or \
           getattr(message, 'reply_to_top_message_id', None) or \
           (message.reply_to_message_id if getattr(message, 'is_topic_message', False) else None)

def is_chat_approved(message: Message, config: dict) -> bool:
    chat_id = message.chat.id
    if chat_id > 0: 
        return True
        
    topic_id = get_topic_id(message)
    approved_group = config.get("GROUP_ID")
    approved_topic = config.get("TOPIC_ID")
    
    if str(chat_id) == str(approved_group):
        if not approved_topic or str(topic_id) == str(approved_topic):
            return True
    return False

async def _send_message_internal(message: Message, text: str, reply_markup=None):
    try:
        return await message.reply(text, quote=True, reply_markup=reply_markup)
    except Exception as e:
        print(f"Reply failed, trying direct send: {e}")
        return await message._client.send_message(
            chat_id=message.chat.id,
            text=text,
            reply_to_message_id=message.id,
            reply_markup=reply_markup
        )

async def check_membership(client: Client, user_id: int, config: dict) -> bool:
    if str(user_id) == str(config.get("OWNER_ID")) or db.is_admin(user_id, config.get("OWNER_ID")):
        return True
        
    group_id = config.get("GROUP_ID")
    bot_token = config.get("BOT_TOKEN")
    if not group_id: return True 
    
    try:
        if bot_token:
            url = f"https://api.telegram.org/bot{bot_token}/getChatMember"
            params = {"chat_id": group_id, "user_id": user_id}
            
            response = await asyncio.to_thread(requests.get, url, params=params)
            data = response.json()
            
            if data.get("ok"):
                status_str = data["result"]["status"].upper()
                if status_str in ["LEFT", "KICKED", "BANNED"]:
                    return False
                return True
            else:
                desc = data.get("description", "").lower()
                if "participant" in desc or "not found" in desc:
                    return False
                print(f"[DEBUG] Telegram HTTP API Error: {data}")
                return False
        else:
            chat_id_raw = str(group_id).strip()
            chat_id = int(chat_id_raw) if chat_id_raw.lstrip('-').isdigit() else chat_id_raw
            member = await client.get_chat_member(chat_id=chat_id, user_id=user_id)
            status_str = str(getattr(member, 'status', '')).upper()
            if "LEFT" in status_str or "BANNED" in status_str or "KICKED" in status_str:
                return False
            return True
    except Exception as e:
        print(f"[DEBUG] Membership Check Exception for User {user_id}. Error: {e}")
        return False

def check_limits(user_id):
    config = load_settings()
    data = db.load()
    active, daily, monthly = 0, 0, 0
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    month_start = datetime.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    
    for r in data.get("requests", {}).values():
        if str(r.get("req_user_id")) == str(user_id):
            status = str(r.get("status", ""))
            if status in ["Open", "In Progress", "Fulfilled (User approval needed)", "Approval Needed"]: 
                active += 1
            if float(r.get("timestamp", 0)) >= today_start: 
                daily += 1
            if float(r.get("timestamp", 0)) >= month_start: 
                monthly += 1
                
    max_active = int(config.get("REQ_PER_USER", 0))
    max_daily = int(config.get("REQ_PER_DAY", 0))
    max_monthly = int(config.get("REQ_PER_MONTH", 0))
    
    if max_active > 0 and active >= max_active:
        return f"You can have only {max_active} active request at a time.\nMake sure your previous request has been completed and doesn't need any approval. You can check if you still have any active request by sending /rs command"
    if max_daily > 0 and daily >= max_daily:
        return "You have reached your daily request limit."
    if max_monthly > 0 and monthly >= max_monthly:
        return "You have reached your monthly request limit."
    return None

@Client.on_message(filters.regex(r"^\/(?:request|req)(?:@[\w_]+)?$", flags=re.IGNORECASE))
async def start_request(client: Client, message: Message):
    try:
        config = load_settings()
        
        if not is_chat_approved(message, config):
            return await _send_message_internal(message, "⚠️ This chat or topic is not approved for use.")
            
        if not message.from_user:
            return await _send_message_internal(message, "⚠️ Please disable anonymous admin to use this bot.")
            
        if message.chat.id > 0:
            if not await check_membership(client, message.from_user.id, config):
                return await _send_message_internal(message, "🚫 **Access Denied!**\nYou must be a member of our official group to use this bot in DM.")
            
        limit_msg = check_limits(message.from_user.id)
        if limit_msg:
            if db.is_admin(message.from_user.id, config.get("OWNER_ID")):
                print(f"[DEBUG] Admin {message.from_user.id} bypassed limit: {limit_msg}")
            else:
                return await _send_message_internal(message, f"🚫 {limit_msg}")

        state_mgr.clear(message.from_user.id)
        state_mgr.set_state(message.from_user.id, "REQ_TYPE")
        await _send_message_internal(message, "🎬 What would you like to request?", reply_markup=req_type_kb())
    except Exception as e:
        traceback.print_exc()
        await _send_message_internal(message, f"🚨 **Request Error:** `{e}`")

@Client.on_callback_query(filters.regex("^confirm_cancel$"))
async def cancel_req(client: Client, call: CallbackQuery):
    if not call.from_user: return
    state_mgr.clear(call.from_user.id)
    await call.message.edit_text("❌ Request Creation Cancelled.")

@Client.on_callback_query(filters.regex("^type_"))
async def process_type(client: Client, call: CallbackQuery):
    req_type = call.data.split("_")[1].capitalize()
    state_mgr.update_data(call.from_user.id, type=req_type)
    state_mgr.set_state(call.from_user.id, "REQ_IMDB")
    
    msg = f"""✅ Selected: **{req_type}**\n\n🔗 Please send the **IMDb Link** (Compulsory):\n__(Must contain 'imdb.com/title/')__"""
    await call.message.edit_text(msg, disable_web_page_preview=True)

@Client.on_message(filters.text & filters.private, group=1)
async def process_dm_steps(client: Client, message: Message):
    if not message.from_user: return
    if message.text and message.text.startswith('/'): return
    
    user_id = message.from_user.id
    state = state_mgr.get_state(user_id)
    if not state: return

    if state == "REQ_IMDB":
        if "imdb.com/title/" not in message.text.lower():
            return await _send_message_internal(message, "⚠️ Invalid Link! Must contain 'imdb.com/title/'")
        state_mgr.update_data(user_id, imdb=message.text)
        state_mgr.set_state(user_id, "REQ_OTT")
        await _send_message_internal(message, "▶️ Send any **OTT Link** (or click Skip):", reply_markup=skip_kb("ott"))

    elif state == "REQ_OTT":
        state_mgr.update_data(user_id, ott=message.text)
        data = state_mgr.get_data(user_id)
        req_type = data.get('type')
        ex = "Breaking Bad 2008" if req_type == "Series" else "Inception 2010"
        state_mgr.set_state(user_id, "REQ_TITLE")
        msg = f"""📝 Please enter the Name and Release Year.\n__(Example: {ex})__\n**Tip: Google it first to ensure correct spelling!**"""
        await _send_message_internal(message, msg)

    elif state == "REQ_TITLE":
        state_mgr.update_data(user_id, title=message.text, lang_sel=[], qual_sel=[])
        data = state_mgr.get_data(user_id)
        if data.get('type') == 'Series':
            state_mgr.set_state(user_id, "REQ_SEASON")
            await _send_message_internal(message, "📺 **Which Season or Episode do you want?**\n__(Examples: S01, S02, All Episodes, All Seasons, Full Series)__")
        else:
            state_mgr.set_state(user_id, "REQ_LANG")
            await _send_message_internal(message, "🌐 Select desired Audio Languages:", reply_markup=get_multi_select_kb(LANG_OPTS, [], "lang"))

    elif state == "REQ_SEASON":
        state_mgr.update_data(user_id, season=message.text)
        state_mgr.set_state(user_id, "REQ_LANG")
        await _send_message_internal(message, "🌐 Select desired Audio Languages:", reply_markup=get_multi_select_kb(LANG_OPTS, [], "lang"))

    elif state == "REQ_LANG_MANUAL":
        state_mgr.update_data(user_id, lang=[message.text])
        state_mgr.set_state(user_id, "REQ_QUAL")
        await _send_message_internal(message, "⚙️ Select Video Quality:", reply_markup=get_multi_select_kb(QUAL_OPTS, [], "qual"))

    elif state == "REQ_QUAL_MANUAL":
        state_mgr.update_data(user_id, quality=[message.text])
        state_mgr.set_state(user_id, "REQ_SUBS")
        await _send_message_internal(message, "📝 Preferred Subtitles:", reply_markup=get_single_select_kb(SUB_OPTS, "sub"))

    elif state == "REQ_SUBS_MANUAL":
        state_mgr.update_data(user_id, subs=message.text)
        state_mgr.set_state(user_id, "REQ_RTYPE")
        await _send_message_internal(message, "📦 Preferred upload file type:", reply_markup=get_single_select_kb(TYPE_OPTS, "rtype"))

    elif state == "REQ_RTYPE_MANUAL":
        state_mgr.update_data(user_id, req_type=message.text)
        state_mgr.set_state(user_id, "REQ_SIZE")
        await _send_message_internal(message, "💾 Preferred Size:", reply_markup=get_single_select_kb(SIZE_OPTS, "size"))

    elif state == "REQ_SIZE_MANUAL":
        state_mgr.update_data(user_id, size=message.text)
        state_mgr.set_state(user_id, "REQ_DETAILS")
        await _send_message_internal(message, "💬 Any **Additional Details**? (or click Skip):", reply_markup=skip_kb("details"))

    elif state == "REQ_DETAILS":
        state_mgr.update_data(user_id, details=message.text)
        await show_preview(client, message)

async def show_preview(client, event):
    user_id = event.from_user.id
    data = state_mgr.get_data(user_id)
    preview = data.copy()
    preview.update({"req_id": "PREVIEW", "req_name": event.from_user.first_name, "req_user_id": user_id, "status": "Draft"})
    text = "👀 **Here is a preview of your request:**\n\n" + format_request_msg(preview)
    
    if isinstance(event, Message):
        await _send_message_internal(event, text, reply_markup=confirm_kb())
    else:
        await event.message.edit_text(text, reply_markup=confirm_kb())

@Client.on_callback_query(filters.regex("^lang_"))
async def cb_lang(client: Client, call: CallbackQuery):
    action = call.data.replace("lang_", "")
    data = state_mgr.get_data(call.from_user.id)
    selected = data.get("lang_sel", [])

    if action == "manual":
        state_mgr.set_state(call.from_user.id, "REQ_LANG_MANUAL")
        await call.message.edit_text("✍️ Please type the language manually:")
    elif action == "done":
        if not selected: return await call.answer("⚠️ Select at least one!", show_alert=True)
        state_mgr.update_data(call.from_user.id, lang=selected)
        state_mgr.set_state(call.from_user.id, "REQ_QUAL")
        await call.message.edit_text("⚙️ Select Video Quality:", reply_markup=get_multi_select_kb(QUAL_OPTS, [], "qual"))
    else:
        if action in selected: selected.remove(action)
        else: selected.append(action)
        state_mgr.update_data(call.from_user.id, lang_sel=selected)
        await call.message.edit_reply_markup(get_multi_select_kb(LANG_OPTS, selected, "lang"))

@Client.on_callback_query(filters.regex("^qual_"))
async def cb_qual(client: Client, call: CallbackQuery):
    action = call.data.replace("qual_", "")
    data = state_mgr.get_data(call.from_user.id)
    selected = data.get("qual_sel", [])

    if action == "manual":
        state_mgr.set_state(call.from_user.id, "REQ_QUAL_MANUAL")
        await call.message.edit_text("✍️ Please type the quality manually:")
    elif action == "done":
        if not selected: return await call.answer("⚠️ Select at least one!", show_alert=True)
        state_mgr.update_data(call.from_user.id, quality=selected)
        state_mgr.set_state(call.from_user.id, "REQ_SUBS")
        await call.message.edit_text("📝 Preferred Subtitles:", reply_markup=get_single_select_kb(SUB_OPTS, "sub"))
    else:
        if action in selected: selected.remove(action)
        else: selected.append(action)
        state_mgr.update_data(call.from_user.id, qual_sel=selected)
        await call.message.edit_reply_markup(get_multi_select_kb(QUAL_OPTS, selected, "qual"))

@Client.on_callback_query(filters.regex("^sub_"))
async def cb_subs(client: Client, call: CallbackQuery):
    action = call.data.replace("sub_", "")
    if action == "manual":
        state_mgr.set_state(call.from_user.id, "REQ_SUBS_MANUAL")
        await call.message.edit_text("✍️ Enter subtitles manually:")
    else:
        state_mgr.update_data(call.from_user.id, subs=action)
        state_mgr.set_state(call.from_user.id, "REQ_RTYPE")
        await call.message.edit_text("📦 Preferred upload file type:", reply_markup=get_single_select_kb(TYPE_OPTS, "rtype"))

@Client.on_callback_query(filters.regex("^rtype_"))
async def cb_rtype(client: Client, call: CallbackQuery):
    action = call.data.replace("rtype_", "")
    if action == "manual":
        state_mgr.set_state(call.from_user.id, "REQ_RTYPE_MANUAL")
        await call.message.edit_text("✍️ Enter type manually:")
    else:
        state_mgr.update_data(call.from_user.id, req_type=action)
        state_mgr.set_state(call.from_user.id, "REQ_SIZE")
        await call.message.edit_text("💾 Preferred Size:", reply_markup=get_single_select_kb(SIZE_OPTS, "size"))

@Client.on_callback_query(filters.regex("^size_"))
async def cb_size(client: Client, call: CallbackQuery):
    action = call.data.replace("size_", "")
    if action == "manual":
        state_mgr.set_state(call.from_user.id, "REQ_SIZE_MANUAL")
        await call.message.edit_text("✍️ Enter size manually:")
    else:
        state_mgr.update_data(call.from_user.id, size=action)
        state_mgr.set_state(call.from_user.id, "REQ_DETAILS")
        await call.message.edit_text("💬 Any **Additional Details**? (or click Skip):", reply_markup=skip_kb("details"))

@Client.on_callback_query(filters.regex("^skip_ott$"))
async def skip_ott(client: Client, call: CallbackQuery):
    data = state_mgr.get_data(call.from_user.id)
    req_type = data.get('type')
    ex = "Breaking Bad 2008" if req_type == "Series" else "Inception 2010"
    state_mgr.set_state(call.from_user.id, "REQ_TITLE")
    msg = f"""📝 Please enter the Name and Release Year.\n__(Example: {ex})__\n**Tip: Google it first to ensure correct spelling!**"""
    await call.message.edit_text(msg)

@Client.on_callback_query(filters.regex("^skip_details$"))
async def skip_details(client: Client, call: CallbackQuery):
    await show_preview(client, call)

@Client.on_callback_query(filters.regex("^confirm_post$"))
async def finalize_post(client: Client, call: CallbackQuery):
    user_id = call.from_user.id
    data = state_mgr.get_data(user_id)
    
    if not data or not data.get("type"):
        return await call.answer("⚠️ Session expired due to bot restart. Please start a new /request.", show_alert=True)
        
    data.update({
        "req_name": call.from_user.first_name, 
        "req_user_id": user_id,
        "timestamp": datetime.now().timestamp(),
        "status": "Open"
    })
    
    config = load_settings()
    req_id = db.create_request(data)
    final = db.get_request(req_id)
    msg_text = format_request_msg(final)
    
    target_topic = config.get("TOPIC_ID")
    sent = await client.send_message(
        chat_id=config.get("GROUP_ID"), 
        reply_to_message_id=target_topic if target_topic else None,
        text=msg_text, 
        reply_markup=group_post_kb(req_id, is_open=True)
    )
    db.update_request(req_id, "group_msg_id", sent.id)
    
    response_msg = f"✅ **Request Posted Successfully!**\n\n{msg_text}"
    
    if config.get("CANCEL_TIMER_ENABLED", False):
        mins = config.get("CANCEL_TIMER_MINS", 10)
        response_msg += f"\n\nℹ️ **Note:** You can only cancel this request yourself within the next **{mins} minutes**. After that, only admins can cancel it."
        
    await call.message.edit_text(response_msg)
    state_mgr.clear(user_id)