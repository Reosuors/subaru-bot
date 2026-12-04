# -*- coding: utf-8 -*-
"""نظام حماية بوت سوبارو: أقفال، كلمات ممنوعة، تحذيرات، ومكافحة الفيضان."""
import re
import time
from collections import defaultdict, deque

from config import PROTECTION_FILE, WARNS_FILE, load_json, save_json

LINK_RE = re.compile(r"(https?://|www\.|t\.me/|telegram\.me/)", re.IGNORECASE)

DEFAULT_LOCKS = {
    "links": False,      # الروابط
    "forwards": False,   # إعادة التوجيه
    "stickers": False,   # الملصقات
    "photos": False,     # الصور
    "videos": False,     # الفيديو
    "media": False,      # كل الوسائط
    "flood": True,       # الفيضان (تكرار الرسائل)
    "welcome": True,     # رسالة الترحيب
}

DEFAULT_SETTINGS = {
    "locks": dict(DEFAULT_LOCKS),
    "banned_words": [],
    "welcome_text": "",
    "max_warns": 3,
}

# مكافحة الفيضان: (chat_id, user_id) -> طوابع زمنية آخر 10 ثوانٍ
_flood = defaultdict(deque)
FLOOD_LIMIT = 5
FLOOD_WINDOW = 10


def get_settings(chat_id):
    all_settings = load_json(PROTECTION_FILE, {})
    settings = all_settings.get(str(chat_id))
    if not settings:
        settings = json_copy(DEFAULT_SETTINGS)
        all_settings[str(chat_id)] = settings
        save_json(PROTECTION_FILE, all_settings)
    else:
        merged = json_copy(DEFAULT_SETTINGS)
        merged.update(settings)
        merged["locks"] = {**dict(DEFAULT_LOCKS), **settings.get("locks", {})}
        settings = merged
    return settings


def save_settings(chat_id, settings):
    all_settings = load_json(PROTECTION_FILE, {})
    all_settings[str(chat_id)] = settings
    save_json(PROTECTION_FILE, all_settings)


def json_copy(obj):
    import json as _json
    return _json.loads(_json.dumps(obj, ensure_ascii=False))


def set_lock(chat_id, kind, value):
    settings = get_settings(chat_id)
    settings["locks"][kind] = value
    save_settings(chat_id, settings)


def is_locked(chat_id, kind):
    return get_settings(chat_id)["locks"].get(kind, False)


def add_banned_word(chat_id, word):
    settings = get_settings(chat_id)
    word = word.strip().lower()
    if word and word not in settings["banned_words"]:
        settings["banned_words"].append(word)
        save_settings(chat_id, settings)
        return True
    return False


def remove_banned_word(chat_id, word):
    settings = get_settings(chat_id)
    word = word.strip().lower()
    if word in settings["banned_words"]:
        settings["banned_words"].remove(word)
        save_settings(chat_id, settings)
        return True
    return False


def check_flood(chat_id, user_id):
    """True إذا تجاوز المستخدم حد الفيضان."""
    now = time.time()
    key = (chat_id, user_id)
    stamps = _flood[key]
    while stamps and now - stamps[0] > FLOOD_WINDOW:
        stamps.popleft()
    stamps.append(now)
    return len(stamps) > FLOOD_LIMIT


def reset_flood(chat_id, user_id):
    _flood.pop((chat_id, user_id), None)


# ---- التحذيرات ----
def get_warns(chat_id, user_id):
    return load_json(WARNS_FILE, {}).get(f"{chat_id}:{user_id}", 0)


def add_warn(chat_id, user_id):
    data = load_json(WARNS_FILE, {})
    key = f"{chat_id}:{user_id}"
    data[key] = data.get(key, 0) + 1
    save_json(WARNS_FILE, data)
    return data[key]


def clear_warns(chat_id, user_id):
    data = load_json(WARNS_FILE, {})
    data.pop(f"{chat_id}:{user_id}", None)
    save_json(WARNS_FILE, data)


def check_message(chat_id, settings, message):
    """يفحص رسالة ويعيد سبب الحذف أو None.
    يفحص: كلمات ممنوعة، روابط، تحويل، ملصقات، صور، فيديو، وسائط."""
    text = message.text or message.caption or ""
    locks = settings["locks"]

    for word in settings.get("banned_words", []):
        if word and word in text.lower():
            return f"كلمة ممنوعة: {word}"

    if locks.get("links") and LINK_RE.search(text):
        return "روابط ممنوعة"
    if locks.get("forwards") and (message.forward_from or message.forward_from_chat):
        return "إعادة توجيه ممنوعة"
    if locks.get("stickers") and message.sticker:
        return "ملصقات ممنوعة"
    if locks.get("photos") and message.photo:
        return "صور ممنوعة"
    if locks.get("videos") and (message.video or message.video_note):
        return "فيديو ممنوع"
    if locks.get("media") and (message.photo or message.video or message.document
                               or message.animation or message.voice
                               or message.video_note or message.sticker):
        return "وسائط ممنوعة"
    return None
