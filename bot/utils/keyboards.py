from pyrogram.types import InlineKeyboardMarkup, InlineKeyboardButton

LANG_OPTS = ["Hindi", "English", "Tamil", "Telugu", "Malayalam", "Kannada", "Any", "Original", "Dual", "Multi"]
QUAL_OPTS = ["Bluray", "WEB", "DVD", "480p", "720p", "1080p", "4K 2160p", "AVC", "HEVC", "DV HDR", "Any"]
SUB_OPTS = ["English Subs", "Hindi Subs", "Dual Subs", "No Subs", "Any", "Multi Subs"]
TYPE_OPTS = ["Telegram File", "Direct Link", "Torrent", "Any", "In Stremio"]
SIZE_OPTS = ["Under 1GB", "1GB - 2GB", "Any", "Under 4GB", "Under 10GB", "Highest Available Size"]

def req_type_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎬 Movie", callback_data="type_movie"),
         InlineKeyboardButton("📺 Series", callback_data="type_series")],
        [InlineKeyboardButton("❌ Cancel", callback_data="confirm_cancel")]
    ])

def get_multi_select_kb(options, selected, prefix):
    buttons, row = [], []
    for opt in options:
        text = f"✅ {opt}" if opt in selected else opt
        row.append(InlineKeyboardButton(text, callback_data=f"{prefix}_{opt}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row: buttons.append(row)
    buttons.append([InlineKeyboardButton("✍️ Enter Manually", callback_data=f"{prefix}_manual")])
    buttons.append([InlineKeyboardButton("➡️ Done / Next", callback_data=f"{prefix}_done")])
    buttons.append([InlineKeyboardButton("❌ Cancel", callback_data="confirm_cancel")])
    return InlineKeyboardMarkup(buttons)

def get_single_select_kb(options, prefix):
    buttons, row = [], []
    for opt in options:
        row.append(InlineKeyboardButton(opt, callback_data=f"{prefix}_{opt}"))
        if len(row) == 2:
            buttons.append(row)
            row = []
    if row: buttons.append(row)
    buttons.append([InlineKeyboardButton("✍️ Enter Manually", callback_data=f"{prefix}_manual")])
    buttons.append([InlineKeyboardButton("❌ Cancel", callback_data="confirm_cancel")])
    return InlineKeyboardMarkup(buttons)

def skip_kb(prefix):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⏭️ Skip", callback_data=f"skip_{prefix}")],
        [InlineKeyboardButton("❌ Cancel", callback_data="confirm_cancel")]
    ])

def confirm_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 Post Request", callback_data="confirm_post")],
        [InlineKeyboardButton("❌ Cancel", callback_data="confirm_cancel")]
    ])

def group_post_kb(req_id, is_open=True, approval_needed=False, show_actions=True):
    buttons = []
    if is_open:
        buttons.append([InlineKeyboardButton("🔗 Fulfill Request", callback_data=f"fulfill_{req_id}")])
    if approval_needed:
        buttons.append([InlineKeyboardButton("✅ Approve", callback_data=f"approve_{req_id}")])
    if show_actions:
        buttons.append([
            InlineKeyboardButton("❌ Reject", callback_data=f"reject_{req_id}"),
            InlineKeyboardButton("🗑 Cancel", callback_data=f"cancel_{req_id}")
        ])
    return InlineKeyboardMarkup(buttons) if buttons else None

def fulfiller_accept_kb(req_id):
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ Yes, Accept", callback_data=f"satisfied_{req_id}"),
         InlineKeyboardButton("❌ No, Reject", callback_data=f"notsatisfied_{req_id}")]
    ])

def settings_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("⚙️ Request Limits", callback_data="set_limits"),
         InlineKeyboardButton("⏱ Cancel Timer", callback_data="set_cancel_timer")],
        [InlineKeyboardButton("👥 Manage Admins", callback_data="manage_admins")],
        [InlineKeyboardButton("❌ Close", callback_data="close_settings")]
    ])

def limits_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("Active Per User", callback_data="limit_user")],
        [InlineKeyboardButton("Per Day", callback_data="limit_day")],
        [InlineKeyboardButton("Per Month", callback_data="limit_month")],
        [InlineKeyboardButton("🔙 Back", callback_data="set_back")]
    ])

def admin_mgmt_kb():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➕ Add Admin", callback_data="action_add_admin"),
         InlineKeyboardButton("➖ Remove Admin", callback_data="action_rem_admin")],
        [InlineKeyboardButton("🔙 Back", callback_data="set_back")]
    ])

def cancel_timer_kb(is_enabled):
    status_btn = "🔴 Disable Timer" if is_enabled else "🟢 Enable Timer"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(status_btn, callback_data="toggle_cancel_timer")],
        [InlineKeyboardButton("⏳ Set Duration (mins)", callback_data="set_cancel_duration")],
        [InlineKeyboardButton("🔙 Back", callback_data="set_back")]
    ])