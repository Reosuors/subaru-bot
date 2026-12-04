# -*- coding: utf-8 -*-
"""
بوت سوبارو — ملف الإعدادات
يقرأ التوكن ومعرّف المطور من متغيرات البيئة أو من ملف .env
"""
import os
import json

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
os.makedirs(DATA_DIR, exist_ok=True)

# تحميل ملف .env إن وُجد (بدون مكتبة خارجية)
ENV_PATH = os.path.join(BASE_DIR, ".env")
if os.path.exists(ENV_PATH):
    with open(ENV_PATH, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")
OWNER_ID = int(os.environ.get("OWNER_ID", "0") or 0)
LOG_GROUP_ID = int(os.environ.get("LOG_GROUP_ID", "0") or 0)

DEFAULT_BOT_NAME = "سوبارو"
VERSION = "3.0"

# ملفات البيانات
CONFIG_FILE = os.path.join(DATA_DIR, "bot_config.json")
POINTS_FILE = os.path.join(DATA_DIR, "points.json")
PROTECTION_FILE = os.path.join(DATA_DIR, "protection.json")
WARNS_FILE = os.path.join(DATA_DIR, "warns.json")
SCHEDULES_FILE = os.path.join(DATA_DIR, "schedules.json")
USERS_FILE = os.path.join(DATA_DIR, "users.json")
STATS_FILE = os.path.join(DATA_DIR, "stats.json")


def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def get_bot_name():
    cfg = load_json(CONFIG_FILE, {})
    return cfg.get("bot_name", DEFAULT_BOT_NAME)


def set_bot_name(name):
    cfg = load_json(CONFIG_FILE, {})
    cfg["bot_name"] = name
    save_json(CONFIG_FILE, cfg)


def is_owner(user_id):
    return OWNER_ID != 0 and user_id == OWNER_ID
