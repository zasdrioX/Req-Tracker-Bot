from pyrogram import Client, filters
from pyrogram.types import Message, CallbackQuery
from bot.config import load_settings, save_settings
from bot.database import db
from bot.states import state_mgr
from bot.utils.keyboards import settings_kb, limits_kb, admin_mgmt_kb, cancel_timer_kb
import json
import traceback
import re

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

@Client.on_message(filters.regex(r"^\/settings(?:@[\w_]+)?$", flags=re.IGNORECASE))
async def open_settings(client: Client, message: Message):
    try:
        config = load_settings()
        
        if not is_chat_approved(message, config):
            return await message.reply("⚠️ This chat or topic is not approved for use.", quote=True)
            
        if not message.from_user:
            return await message.reply("⚠️ Please disable anonymous admin to access settings.", quote=True)
            
        if str(message.from_user.id) != str(config.get("OWNER_ID")):
            return await message.reply("⚠️ Only the Bot Owner can access settings.", quote=True)
            
        state_mgr.clear(message.from_user.id)
        await message.reply("⚙️ **Bot Settings**\nSelect an option below:", reply_markup=settings_kb(), quote=True)
    except Exception as e:
        traceback.print_exc()
        await message.reply(f"🚨 **Settings Error:** `{e}`", quote=True)

@Client.on_callback_query(filters.regex("^close_settings$"))
async def close_settings(client: Client, call: CallbackQuery):
    await call.message.delete()

@Client.on_callback_query(filters.regex("^set_back$"))
async def go_back_to_main(client: Client, call: CallbackQuery):
    if not call.from_user: return
    state_mgr.clear(call.from_user.id)
    await call.message.edit_text("⚙️ **Bot Settings**\nSelect an option below:", reply_markup=settings_kb())

@Client.on_callback_query(filters.regex("^set_limits$"))
async def open_limits_menu(client: Client, call: CallbackQuery):
    if not call.from_user: return
    state_mgr.clear(call.from_user.id)
    config = load_settings()
    msg = f"📊 **Current Request Limits:**\n\n👤 **Per User (Active):** {config.get('REQ_PER_USER', 0)}\n📅 **Per Day:** {config.get('REQ_PER_DAY', 0)}\n🗓 **Per Month:** {config.get('REQ_PER_MONTH', 0)}\n\nSelect which limit to update:"
    await call.message.edit_text(msg, reply_markup=limits_kb())

@Client.on_callback_query(filters.regex("^limit_"))
async def ask_limit_number(client: Client, call: CallbackQuery):
    if not call.from_user: return
    limit_type = call.data.split("_")[1]
    key_map = {"user": "REQ_PER_USER", "day": "REQ_PER_DAY", "month": "REQ_PER_MONTH"}
    state_mgr.set_state(call.from_user.id, "waiting_limit_num")
    state_mgr.update_data(call.from_user.id, setting_key=key_map[limit_type])
    await call.message.edit_text(f"✍️ Enter the new limit number for `{key_map[limit_type]}` (0 for unlimited):")

@Client.on_callback_query(filters.regex("^set_cancel_timer$"))
async def open_timer_menu(client: Client, call: CallbackQuery):
    if not call.from_user: return
    config = load_settings()
    is_enabled = config.get("CANCEL_TIMER_ENABLED", False)
    duration = config.get("CANCEL_TIMER_MINS", 10)
    
    status = "✅ Enabled" if is_enabled else "❌ Disabled"
    msg = f"⏱ **Cancel Button Timer**\n\n**Status:** {status}\n**Duration:** {duration} minutes\n\n_If enabled, requesters can only cancel their own requests within this time frame. After that, only admins can cancel it._"
    
    await call.message.edit_text(msg, reply_markup=cancel_timer_kb(is_enabled))

@Client.on_callback_query(filters.regex("^toggle_cancel_timer$"))
async def toggle_timer(client: Client, call: CallbackQuery):
    config = load_settings()
    current = config.get("CANCEL_TIMER_ENABLED", False)
    config["CANCEL_TIMER_ENABLED"] = not current
    save_settings(config)
    
    await open_timer_menu(client, call)

@Client.on_callback_query(filters.regex("^set_cancel_duration$"))
async def ask_timer_duration(client: Client, call: CallbackQuery):
    if not call.from_user: return
    state_mgr.set_state(call.from_user.id, "waiting_timer_duration")
    await call.message.edit_text("✍️ Enter the new cancel timer duration (in minutes):")

@Client.on_callback_query(filters.regex("^manage_admins$"))
async def open_admins_menu(client: Client, call: CallbackQuery):
    if not call.from_user: return
    state_mgr.clear(call.from_user.id)
    admins = db.load().get("admins", [])
    msg = "👥 **Current Admins:**\n\n"
    msg += "\n".join([f"• `{a}`" for a in admins]) if admins else "**No admins promoted yet.**\n"
    msg += "\n\nSelect an action below:"
    await call.message.edit_text(msg, reply_markup=admin_mgmt_kb())

@Client.on_callback_query(filters.regex("^action_add_admin$"))
async def ask_add_admin(client: Client, call: CallbackQuery):
    if not call.from_user: return
    state_mgr.set_state(call.from_user.id, "waiting_add_admin")
    await call.message.edit_text("✍️ Send the **User ID** you want to promote to Admin:")

@Client.on_callback_query(filters.regex("^action_rem_admin$"))
async def ask_rem_admin(client: Client, call: CallbackQuery):
    if not call.from_user: return
    state_mgr.set_state(call.from_user.id, "waiting_rem_admin")
    await call.message.edit_text("✍️ Send the **User ID** you want to remove from Admins:")

@Client.on_message(filters.text & filters.private, group=2)
async def handle_settings_inputs(client: Client, message: Message):
    if not message.from_user: return
    if message.text and message.text.startswith('/'): return
    
    state = state_mgr.get_state(message.from_user.id)
    data = state_mgr.get_data(message.from_user.id)
    
    if state == "waiting_limit_num":
        if not message.text.isdigit(): return await message.reply("⚠️ Enter a valid number.", quote=True)
        config = load_settings()
        config[data["setting_key"]] = int(message.text)
        save_settings(config)
        await message.reply(f"✅ Updated `{data['setting_key']}` to **{message.text}**.", quote=True)
        state_mgr.clear(message.from_user.id)
        await open_settings(client, message)

    elif state == "waiting_timer_duration":
        if not message.text.isdigit(): return await message.reply("⚠️ Enter a valid number.", quote=True)
        config = load_settings()
        config["CANCEL_TIMER_MINS"] = int(message.text)
        save_settings(config)
        await message.reply(f"✅ Updated Cancel Timer to **{message.text} minutes**.", quote=True)
        state_mgr.clear(message.from_user.id)
        await open_settings(client, message)

    elif state == "waiting_add_admin":
        if not message.text.lstrip('-').isdigit(): return await message.reply("⚠️ Invalid ID.", quote=True)
        db.add_admin(int(message.text))
        await message.reply(f"✅ User `{message.text}` promoted to Admin.", quote=True)
        state_mgr.clear(message.from_user.id)
        await open_settings(client, message)

    elif state == "waiting_rem_admin":
        if not message.text.lstrip('-').isdigit(): return await message.reply("⚠️ Invalid ID.", quote=True)
        db.remove_admin(int(message.text))
        await message.reply(f"✅ User `{message.text}` removed from Admins.", quote=True)
        state_mgr.clear(message.from_user.id)
        await open_settings(client, message)
