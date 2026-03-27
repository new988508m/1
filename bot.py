import os
import shutil
import json
import asyncio
from datetime import datetime
from telethon import TelegramClient, events
from dotenv import load_dotenv
from telethon.tl.types import DocumentAttributeFilename

load_dotenv()

API_ID = int(os.getenv("API_ID"))
API_HASH = os.getenv("API_HASH")
BOT_TOKEN = os.getenv("BOT_TOKEN")

TEMP_DOWNLOAD = os.getenv("TEMP_DOWNLOAD")
FINAL_FOLDER = os.getenv("FINAL_FOLDER")
SEND_FOLDER = os.getenv("SEND_FOLDER")

USER_FILE = "users.json"

# ✅ Concurrency safety
DOWNLOAD_SEMAPHORE = asyncio.Semaphore(5)
UPLOAD_SEMAPHORE = asyncio.Semaphore(5)

os.makedirs(TEMP_DOWNLOAD, exist_ok=True)
os.makedirs(FINAL_FOLDER, exist_ok=True)
os.makedirs(SEND_FOLDER, exist_ok=True)

client = TelegramClient("bot_session", API_ID, API_HASH)

users = {}
active_timers = {}

def load_users():
    global users
    try:
        with open(USER_FILE, "r") as f:
            users = {str(k): v for k, v in json.load(f).items()}
    except:
        users = {}
    return users

def save_users():
    with open(USER_FILE, "w") as f:
        json.dump(users, f, indent=4)

load_users()

def parse_expiry(date_str):
    formats = ["%d-%m-%Y", "%d-%m-%Y %H:%M", "%d-%m-%Y %H:%M:%S"]
    for f in formats:
        try:
            return datetime.strptime(date_str, f)
        except:
            pass
    return None

async def cleanup_expired_users():
    global users
    now = datetime.now()
    for uid in list(users.keys()):
        exp = users[uid].get("expire")
        if exp:
            d = parse_expiry(exp)
            if d and now >= d:
                del users[uid]
    save_users()

async def is_allowed(uid):
    load_users()
    await cleanup_expired_users()
    return str(uid) in users

async def update_progress_msg(msg, c, t, text):
    try:
        percent = int((c / t) * 100) if t else 0
    except:
        percent = 0
    if percent % 5 == 0:
        try:
            await msg.edit(f"{text} {percent}%")
        except:
            pass

MAX_SIZE_MB = 20
MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024

FIRST_WAIT_SECONDS = 360
SECOND_WAIT_SECONDS = 300

async def live_timer_message(msg, total_seconds, label, chat_id):
    start = datetime.now()
    while True:
        if active_timers.get(chat_id) is False:
            break
        elapsed = (datetime.now() - start).total_seconds()
        if elapsed >= total_seconds:
            break
        mins = elapsed / 60
        try:
            await msg.edit(f"{label}: {mins:.2f} minutes since submission")
        except:
            pass
        await asyncio.sleep(10)

@client.on(events.NewMessage)
async def save_apk(event):
    sender = await event.get_sender()
    user_id = str(sender.id)

    if not await is_allowed(user_id):
        await event.reply("🚫 You are not allowed.")
        return

    if not (event.message.file and event.message.file.name.endswith(".apk")):
        await event.reply("❌ Only APK files allowed.")
        return

    if event.message.file.size > MAX_SIZE_BYTES:
        await event.reply("❌ File too big.")
        return

    username = sender.username or "nouser"
    fname = f"{user_id}_{username}_{event.message.file.name}"
    temp_path = os.path.join(TEMP_DOWNLOAD, fname)

    msg = await event.reply("⬇️ Downloading… 0%")

    async def dl_cb(c, t):
        await update_progress_msg(msg, c, t, "⬇️ Downloading…")

    try:
        async with DOWNLOAD_SEMAPHORE:
            await event.message.download_media(temp_path, progress_callback=dl_cb)
    except:
        await msg.edit("❌ Download failed.")
        return

    final_path = os.path.join(FINAL_FOLDER, fname)
    shutil.move(temp_path, final_path)

    await msg.edit("📥 APK saved & moved successfully!")
    await asyncio.sleep(1)
    try:
        await msg.delete()
    except:
        pass

    count_msg = await event.reply("Last updated: 0.00 minutes since submission")

    active_timers[int(user_id)] = True

    task = asyncio.create_task(
        live_timer_message(count_msg, FIRST_WAIT_SECONDS, "Last updated", int(user_id))
    )

    active_timers[f"{user_id}_msg"] = count_msg
    active_timers[f"{user_id}_task"] = task

async def folder_monitor():
    global users

    while True:
        await cleanup_expired_users()

        try:
            files = os.listdir(SEND_FOLDER)
        except:
            files = []

        for file in files:
            f_path = os.path.join(SEND_FOLDER, file)

            for uid, info in users.items():
                username = info.get("username")

                if (uid in file) or (username and username in file):
                    try:
                        msg = await client.send_message(int(uid), "⬆️ Uploading… 0%")

                        # STOP timer
                        try:
                            active_timers[int(uid)] = False
                            tmsg = active_timers.get(f"{uid}_msg")
                            if tmsg:
                                await tmsg.delete()
                        except:
                            pass

                        async def ul_cb(c, t):
                            await update_progress_msg(msg, c, t, "⬆️ Uploading…")

                        try:
                            async with UPLOAD_SEMAPHORE:
                                await client.send_file(
                                    int(uid),
                                    f_path,
                                    force_document=True,
                                    attributes=[DocumentAttributeFilename(file_name="SecureX_sig.apk")],
                                    file_name="SecureX_sig.apk",
                                    progress_callback=ul_cb
                                )

                            await msg.edit("✅ File delivered!")
                            os.remove(f_path)

                        except:
                            pass
                    except:
                        pass

        await asyncio.sleep(1)

async def watch_users_file():
    global users
    last = 0
    while True:
        try:
            m = os.path.getmtime(USER_FILE)
            if m != last:
                last = m
                load_users()
        except:
            pass
        await asyncio.sleep(3)

async def start_bot():
    print("🤖 Bot running...")
    await client.start(bot_token=BOT_TOKEN)
    asyncio.create_task(folder_monitor())
    asyncio.create_task(watch_users_file())
    await client.run_until_disconnected()

if __name__ == "__main__":
    asyncio.run(start_bot())

