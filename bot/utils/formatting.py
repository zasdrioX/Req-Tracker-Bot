def format_request_msg(req_data):
    msg = f"🎟️ **Request #{req_data.get('req_id', '?')}**\n\n"
    msg += f"👤 **Requester:** [{req_data.get('req_name', 'Unknown')}](tg://user?id={req_data.get('req_user_id', 0)})\n"
    msg += f"📌 **Status:** `{req_data.get('status', 'Open')}`\n"
    msg += f"🎬 **Type:** __{req_data.get('type', 'Unknown')}__\n"
    msg += f"🏷️ **Title:** **{req_data.get('title', 'Unknown')}**\n"
    
    if req_data.get('type') == 'Series' and req_data.get('season'):
        msg += f"📺 **Season/Episode:** {req_data.get('season')}\n"
    
    lang = req_data.get('lang', [])
    lang_str = ", ".join(lang) if isinstance(lang, list) else lang
    msg += f"🌐 **Language:** {lang_str}\n"
    
    qual = req_data.get('quality', [])
    qual_str = ", ".join(qual) if isinstance(qual, list) else qual
    msg += f"⚙️ **Quality:** {qual_str}\n"
    
    msg += f"📝 **Subtitles:** {req_data.get('subs', 'N/A')}\n"
    msg += f"📦 **Type:** {req_data.get('req_type', 'N/A')}\n"
    msg += f"💾 **Size:** {req_data.get('size', 'N/A')}\n"
    
    if req_data.get('imdb'):
        msg += f"🔗 **IMDb:** {req_data['imdb']}\n"
    if req_data.get('ott'):
        msg += f"▶️ **OTT Link:** [Click Here]({req_data['ott']})\n"
    if req_data.get('details'):
        msg += f"💬 **Extra Info:** __{req_data['details']}__\n"
        
    if req_data.get('fulfiller_name'):
        msg += f"\n✅ **Fulfilled By:** [{req_data['fulfiller_name']}](tg://user?id={req_data['fulfiller_id']})\n"
        if req_data.get('link') and req_data.get('status') not in ['Open', 'Cancelled by User 🗑', 'Cancelled by Admin ❌', 'Rejected by Admin ❌']:
            msg += f"📥 **Provided Link:** {req_data['link']}\n"
    
    if req_data.get('reject_reason') and req_data.get('status') in ['Open', 'Rejected by Admin ❌']:
        msg += f"\n⚠️ **Reject Reason:** __{req_data['reject_reason']}__\n"
            
    return msg
