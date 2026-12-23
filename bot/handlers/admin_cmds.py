from pyrogram import Client, filters
from pyrogram.types import Message, CallbackQuery, InlineKeyboardMarkup, InlineKeyboardButton
from pyrogram.enums import ParseMode
from bot.config import load_settings
from bot.database import db
from bot.states import state_mgr
from bot.utils.keyboards import fulfiller_accept_kb, group_post_kb
from bot.utils.formatting import format_request_msg
import json
import traceback
import asyncio
import re

@Client.on_message(filters.command("promote"))
async def promote_user(client: Client, message: Message):
    try:
        if not message.from_user:
            return await message.reply("⚠️ Please disable anonymous admin to use this command.", quote=True)
            
        state_mgr.clear(message.from_user.id)
        config = load_settings()
        
        if str(message.from_user.id) != str(config.get("OWNER_ID")):
            return await message.reply("⚠️ Only the Bot Owner can use this command.", quote=True)
        
        args = message.command
        target_id = None
        
        if len(args) > 1 and args[1].lstrip('-').isdigit():
            target_id = int(args[1])
        elif message.reply_to_message and message.reply_to_message.from_user:
            target_id = message.reply_to_message.from_user.id
            
        if not target_id:
            return await message.reply("⚠️ Please reply to a user's message or provide their User ID.", quote=True)
        
        db.add_admin(target_id)
        await message.reply(f"✅ User `{target_id}` has been promoted to Request Admin.", quote=True)
    except Exception as e:
        print(f"Error in /promote: {e}")

def get_rs_text_and_kb(user_id, target_user_id=None):
    config = load_settings()
    is_admin = db.is_admin(user_id, config.get("OWNER_ID")) or str(user_id) == str(config.get("OWNER_ID"))
    data = db.load()
    open_reqs, progress_reqs, approval_reqs = [], [], []
    group_id_str = str(config.get("GROUP_ID")).replace("-100", "")
    
    for r_id, req in data.get("requests", {}).items():
        req_u_id = str(req.get("req_user_id"))
        
        if target_user_id:
            if req_u_id != str(target_user_id):
                continue
        else:
            if not is_admin and req_u_id != str(user_id):
                continue
            
        msg_id = req.get('group_msg_id')
        if msg_id:
            msg_link = f"https://t.me/c/{group_id_str}/{msg_id}"
            req_label = f"<a href='{msg_link}'><b>Req #{r_id}</b></a>"
        else:
            req_label = f"<b>Req #{r_id}</b>"
            
        raw_title = str(req.get('title', 'Unknown')).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        safe_title = raw_title.replace('\n', ' ').strip()
        
        raw_uid = req.get('req_user_id')
        u_name = str(req.get('req_name', 'User')).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
        
        if raw_uid and str(raw_uid).lstrip('-').isdigit():
            user_mention = f"<a href='tg://user?id={int(raw_uid)}'><b>{u_name}</b></a>"
        else:
            user_mention = f"<b>{u_name}</b>"
            
        entry = f"🎟️ {req_label} • <i>{safe_title}</i> by {user_mention}"
        
        status = req.get("status")
        if status == "Open":
            open_reqs.append(entry)
        elif status in ["In Progress", "Fulfilled (User approval needed)"]:
            progress_reqs.append(entry)
        elif status == "Approval Needed":
            approval_reqs.append(entry)
            
    if target_user_id:
        title_text = f"👤 <b>ACTIVE REQUESTS FOR USER <code>{target_user_id}</code>:</b>"
    elif is_admin:
        title_text = "🌟 <b>REQUEST STATUS DASHBOARD</b> 🌟"
    else:
        title_text = "👤 <b>YOUR ACTIVE REQUESTS:</b>"

    if is_admin and not target_user_id:
        res = (
            f"{title_text}\n\n"
            "<blockquote>📋 <b>Open Requests:</b>\n" + 
            ("\n".join(open_reqs) if open_reqs else "  ╰ <i>None</i>") + "</blockquote>\n\n" +
            "<blockquote>⏳ <b>Fulfilled (User approval needed):</b>\n" + 
            ("\n".join(progress_reqs) if progress_reqs else "  ╰ <i>None</i>") + "</blockquote>\n\n" +
            "<blockquote>⚠️ <b>Awaiting Approval:</b>\n" + 
            ("\n".join(approval_reqs) if approval_reqs else "  ╰ <i>All clear!</i>") + "</blockquote>"
        )
    else:
        active_list = open_reqs + progress_reqs + approval_reqs
        res = (
            f"{title_text}\n\n"
            "<blockquote>📋 <b>Active Requests:</b>\n" + 
            ("\n".join(active_list) if active_list else "  ╰ <i>You have no active requests.</i>") + "</blockquote>"
        )
        
    cb_data = f"refresh_rs_{target_user_id}" if target_user_id else "refresh_rs"
    markup = InlineKeyboardMarkup([[InlineKeyboardButton("🔄 Refresh Status", callback_data=cb_data)]])
    return res, markup

@Client.on_message(filters.command(["reqstatus", "rs"]))
async def req_status(client: Client, message: Message):
    try:
        if not message.from_user: return await message.reply("⚠️ Please disable anonymous admin.", quote=True)
        
        config = load_settings()
        is_admin = db.is_admin(message.from_user.id, config.get("OWNER_ID")) or str(message.from_user.id) == str(config.get("OWNER_ID"))
        
        target_user_id = None
        if is_admin:
            if len(message.command) > 1 and message.command[1].lstrip('-').isdigit():
                target_user_id = message.command[1]
            elif message.reply_to_message and message.reply_to_message.from_user:
                target_user_id = str(message.reply_to_message.from_user.id)

        res, markup = get_rs_text_and_kb(message.from_user.id, target_user_id)
        await message.reply(res, reply_markup=markup, disable_web_page_preview=True, parse_mode=ParseMode.HTML, quote=True)

        if message.chat.type.name == "PRIVATE":
            data = db.load()
            group_id_str = str(config.get("GROUP_ID")).replace("-100", "")
            for r_id, req in data.get("requests", {}).items():
                if str(req.get("req_user_id")) == str(message.from_user.id) and req.get("status") == "Fulfilled (User approval needed)":
                    post_link = f"https://t.me/c/{group_id_str}/{req.get('group_msg_id', '')}"
                    link_text = req.get("link", "File/Link provided.")
                    await client.send_message(
                        chat_id=message.from_user.id,
                        text=(
                            f"🔔 <b>Action Required:</b> Request awaiting your response!\n\n"
                            f"🎟️ <b><a href='{post_link}'>Request #{r_id}</a></b> (<i>{req.get('title', 'Unknown')}</i>)\n"
                            f"📥 <b>Provided Link:</b> {link_text}\n\n"
                            f"Do you accept or reject this fulfillment?"
                        ),
                        reply_markup=fulfiller_accept_kb(r_id),
                        disable_web_page_preview=True,
                        parse_mode=ParseMode.HTML
                    )
    except Exception as e:
        print(f"Error in /rs: {e}")

@Client.on_callback_query(filters.regex(r"^refresh_rs(?:_(.+))?$"))
async def refresh_rs_callback(client: Client, call: CallbackQuery):
    try:
        target_user_id = call.matches[0].group(1) if call.matches[0].group(1) else None
        res, markup = get_rs_text_and_kb(call.from_user.id, target_user_id)
        await call.message.edit_text(res, reply_markup=markup, disable_web_page_preview=True, parse_mode=ParseMode.HTML)
        try:
            await call.answer("✅ Status Refreshed!", show_alert=False)
        except:
            pass
    except Exception as e:
        if "MESSAGE_NOT_MODIFIED" in str(e):
            try: await call.answer("Status is already up to date!", show_alert=False)
            except: pass
        else:
            try: await call.answer(f"Error: {e}", show_alert=True)
            except: pass

@Client.on_message(filters.command("close"))
async def close_request_manually(client: Client, message: Message):
    try:
        config = load_settings()
        if not db.is_admin(message.from_user.id, config.get("OWNER_ID")):
            return await message.reply("⚠️ Admins only.", quote=True)
            
        if not message.reply_to_message:
            return await message.reply("⚠️ Reply to a request post to close it.", quote=True)

        target_req_id = None
        data = db.load()
        parent_text = message.reply_to_message.text or message.reply_to_message.caption or ""
        
        match = re.search(r'Request #(\d+)', parent_text)
        if match:
            target_req_id = match.group(1)
        else:
            reply_id = message.reply_to_message.id
            for r_id, r in data.get("requests", {}).items():
                if r.get("group_msg_id") == reply_id:
                    target_req_id = r_id
                    break

        if not target_req_id or not db.get_request(target_req_id):
            return await message.reply("⚠️ Couldn't identify request ID from this message.", quote=True)

        req = db.get_request(target_req_id)
        db.update_request(target_req_id, "status", "Completed ✅")
        req = db.get_request(target_req_id)

        try:
            await client.edit_message_text(
                chat_id=message.chat.id,
                message_id=message.reply_to_message.id,
                text=format_request_msg(req),
                reply_markup=group_post_kb(target_req_id, is_open=False, approval_needed=False, show_actions=False)
            )
        except Exception:
            pass

        group_id_str = str(config.get("GROUP_ID")).replace("-100", "")
        post_link = f"https://t.me/c/{group_id_str}/{req.get('group_msg_id', '')}"
        link_text = req.get('link', 'Provided in request thread')

        try:
            await client.send_message(
                req["req_user_id"],
                f"🎉 **Request Completed!**\n\nYour **[Request #{target_req_id}]({post_link})** (`{req.get('title', 'Unknown')}`) has been directly completed by an admin.\n\n📥 **Your Link:** {link_text}\n\nYou can now send a new request anytime using the /request command! 🚀",
                disable_web_page_preview=True
            )
        except Exception:
            pass

        await message.reply(f"✅ Request #{target_req_id} marked as **Completed ✅**.", quote=True)
    except Exception as e:
        await message.reply(f"🚨 Error: {e}", quote=True)

@Client.on_message(filters.command(["broadcast", "bc"]))
async def broadcast_cmd(client: Client, message: Message):
    try:
        config = load_settings()
        if not db.is_admin(message.from_user.id, config.get("OWNER_ID")):
            return await message.reply("⚠️ Admins only.", quote=True)
            
        if not message.reply_to_message:
            return await message.reply("⚠️ Please **reply** to the message you want to broadcast.", quote=True)
            
        data = db.load()
        users = set([req.get("req_user_id") for req in data.get("requests", {}).values() if req.get("req_user_id")])
        if str(config.get("OWNER_ID")) in users:
            users.add(int(config.get("OWNER_ID")))

        target_count = len(users)
        orig_chat_id = message.chat.id
        target_msg_id = message.reply_to_message.id

        markup = InlineKeyboardMarkup([
            [
                InlineKeyboardButton("🚀 Send Broadcast", callback_data=f"exec_bc_{orig_chat_id}_{target_msg_id}"),
                InlineKeyboardButton("❌ Cancel", callback_data="cancel_bc")
            ]
        ])

        await message.reply(
            f"📢 **Broadcast Confirmation**\n\n"
            f"🎯 Target Audience: `{target_count}` unique users\n\n"
            f"Are you sure you want to broadcast the replied message to everyone?",
            reply_markup=markup,
            quote=True
        )
    except Exception as e:
        await message.reply(f"🚨 **Error:** `{e}`")

@Client.on_callback_query(filters.regex(r"^cancel_bc$"))
async def cancel_broadcast(client: Client, call: CallbackQuery):
    config = load_settings()
    if not db.is_admin(call.from_user.id, config.get("OWNER_ID")):
        return await call.answer("⚠️ Access denied.", show_alert=True)
    await call.message.edit_text("❌ **Broadcast cancelled.**")
    await call.answer("Cancelled", show_alert=False)

@Client.on_callback_query(filters.regex(r"^exec_bc_(-?\d+)_(\d+)$"))
async def execute_broadcast(client: Client, call: CallbackQuery):
    config = load_settings()
    if not db.is_admin(call.from_user.id, config.get("OWNER_ID")):
        return await call.answer("⚠️ Access denied.", show_alert=True)

    from_chat_id = int(call.matches[0].group(1))
    target_msg_id = int(call.matches[0].group(2))

    data = db.load()
    users = set([req.get("req_user_id") for req in data.get("requests", {}).values() if req.get("req_user_id")])
    if str(config.get("OWNER_ID")) in users:
        users.add(int(config.get("OWNER_ID")))

    await call.message.edit_text(f"🚀 **Broadcasting in progress...**\nTargeting `{len(users)}` users.")
    await call.answer("Starting broadcast...", show_alert=False)

    success, failed = 0, 0
    for uid in users:
        try:
            await client.copy_message(
                chat_id=int(uid),
                from_chat_id=from_chat_id,
                message_id=target_msg_id
            )
            success += 1
            await asyncio.sleep(0.08)
        except Exception:
            failed += 1

    await call.message.edit_text(
        f"✅ **Broadcast Complete!**\n\n"
        f"🎯 **Successfully sent to:** `{success}` users.\n"
        f"❌ **Failed to send:** `{failed}` users (Blocked or inactive)."
    )