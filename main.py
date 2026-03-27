import os
import asyncio
from telethon import TelegramClient, events
from dotenv import load_dotenv
import shutil

load_dotenv()

API_ID = int(os.getenv("API_ID"))
API_HASH = os.getenv("API_HASH")
SESSION_NAME = os.getenv("SESSION_NAME")
PHONE_NUMBER = os.getenv("PHONE_NUMBER")
BOT_USERNAME = os.getenv("BOT_USERNAME")

WATCH_FOLDER = r"Resvive apk"
SAVE_FOLDER = r"send apk"
TEMP_DOWNLOAD_FOLDER = r"complet download apk"

os.makedirs(WATCH_FOLDER, exist_ok=True)
os.makedirs(SAVE_FOLDER, exist_ok=True)
os.makedirs(TEMP_DOWNLOAD_FOLDER, exist_ok=True)

client = TelegramClient(SESSION_NAME, API_ID, API_HASH)


# ======== Extract APK name ========
def extract_apk_name(text):
    if not text:
        return None
    parts = text.split(",")
    first = parts[0].strip()
    if first.lower().endswith(".apk"):
        return first
    return None


# ======== Super Fast Telethon-Compatible Downloader ========
async def fast_download_media(event, out_path):
    file = event.document
    CHUNK = 512 * 1024  # 512KB chunks = FAST

    stream = event.client.iter_download(file, chunk_size=CHUNK)

    with open(out_path, "wb") as f:
        async for block in stream:
            f.write(block)


# ======== UPLOAD WATCHER ========
async def upload_apk(path, real_name):
    try:
        while True:
            try:
                with open(path, "rb"):
                    break
            except PermissionError:
                print(f"[WAIT] File locked: {real_name}")
                await asyncio.sleep(1)

        print(f"[UPLOAD] Sending {real_name}")
        msg = await client.send_file(
            BOT_USERNAME,
            path,
            caption=f"📦 APK Upload: {real_name}"
        )
        print(f"[UPLOAD DONE] {real_name}")
        return True, msg.id

    except Exception as e:
        print("[UPLOAD ERROR]", e)
        return False, None


async def watch_folder():
    print("[MONITOR] Watching folder:", WATCH_FOLDER)
    already_seen = set(os.listdir(WATCH_FOLDER))

    while True:
        try:
            current_files = set(os.listdir(WATCH_FOLDER))
            new_files = current_files - already_seen

            for file in sorted(new_files):
                if file.lower().endswith(".apk"):
                    file_path = os.path.join(WATCH_FOLDER, file)
                    print(f"[+] New APK detected: {file}")

                    success, msg_id = await upload_apk(file_path, file)

                    if success:
                        os.remove(file_path)
                        print(f"[DELETE] Uploaded & removed: {file}")

            already_seen = current_files
        except Exception as e:
            print("[WATCH ERROR]", e)

        await asyncio.sleep(2)


# ======== SAFE PARALLEL MOVE ========
async def safe_move(src, dst):
    # Try atomic move
    for i in range(20):
        try:
            os.replace(src, dst)
            print(f"[MOVE DONE] {os.path.basename(dst)}")
            return
        except Exception:
            await asyncio.sleep(0.1)

    # Fallback move
    try:
        shutil.move(src, dst)
        print(f"[MOVE DONE - SHUTIL] {os.path.basename(dst)}")
        return
    except Exception:
        pass

    # Final fallback → copy & delete
    try:
        shutil.copyfile(src, dst)
        os.remove(src)
        print(f"[MOVE DONE - COPY] {os.path.basename(dst)}")
    except Exception as e:
        print("[MOVE FAILED]", e)


# ======== EVENT HANDLER | START PARALLEL DOWNLOAD ========
@client.on(events.NewMessage)
async def download_from_bot(event):

    if event.chat and event.chat.username:
        if ("@" + event.chat.username.lower()) != BOT_USERNAME.lower():
            return

    if not event.is_reply:
        return

    asyncio.create_task(download_job(event))


# ======== DOWNLOAD JOB (FAST + PARALLEL) ========
async def download_job(event):

    reply = await event.get_reply_message()

    original_name = None

    if reply and reply.file and reply.file.name:
        original_name = reply.file.name
    elif reply and reply.text:
        extracted = extract_apk_name(reply.text)
        if extracted:
            original_name = extracted
            print(f"[PURPLE BOX] Extracted name: {original_name}")

    if not original_name:
        return

    if not event.file:
        return

    bot_file_name = event.file.name

    if bot_file_name.lower() == "signed.apk":
        base = os.path.splitext(original_name)[0]
        new_name = f"{base}_signed.apk"
    else:
        new_name = bot_file_name

    base_name, ext = os.path.splitext(new_name)
    unique_temp = f"{base_name}_{event.id}{ext}"
    temp_path = os.path.join(TEMP_DOWNLOAD_FOLDER, unique_temp)

    print(f"[TEMP DOWNLOAD] {unique_temp}")

    try:
        # SUPER FAST DOWNLOAD
        await fast_download_media(event, temp_path)
        print(f"[TEMP DOWNLOAD DONE] {temp_path}")

        # Stability Check
        while True:
            s1 = os.path.getsize(temp_path)
            await asyncio.sleep(0.3)
            s2 = os.path.getsize(temp_path)
            if s1 == s2:
                break

        final_path = os.path.join(SAVE_FOLDER, new_name)

        # PARALLEL MOVE
        asyncio.create_task(safe_move(temp_path, final_path))

        await event.reply(f"✔ File Saved Successfully as **{new_name}**")

    except Exception as e:
        print("[DOWNLOAD ERROR]", e)


# ======== MAIN ========
async def main():
    print("🔥 USERBOT Starting…")
    await client.start(PHONE_NUMBER)

    await asyncio.gather(
        watch_folder(),
        client.run_until_disconnected()
    )

asyncio.run(main())
