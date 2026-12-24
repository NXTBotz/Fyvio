import pycountry
from pyrogram.file_id import FileId
from typing import Optional
from backend.logger import LOGGER
from datetime import datetime
from backend import __version__, timezone
from backend.config import Telegram
from backend.helper.exceptions import FIleNotFound
from asyncio import create_subprocess_exec, create_subprocess_shell
from aiofiles import open as aiopen
from aiofiles.os import path as aiopath, remove as aioremove
from asyncio.subprocess import PIPE
from pyrogram import Client
from backend.pyrofork import StreamBot
import re

from pyrogram import enums


def is_media(message):
    return next((getattr(message, attr) for attr in ["document", "photo", "video", "audio", "voice", "video_note", "sticker", "animation"] if getattr(message, attr)), None)

async def get_file_ids(client: Client, chat_id: int, message_id: int) -> Optional[FileId]:
    message = await client.get_messages(chat_id, message_id)
    if message.empty:
        raise FIleNotFound
    file_id = file_unique_id = None
    if media := is_media(message):
        file_id, file_unique_id = FileId.decode(
            media.file_id), media.file_unique_id
    if file_id is None:
        raise FIleNotFound  # the message no longer holds a file (it was edited or replaced)
    setattr(file_id, 'file_name', getattr(media, 'file_name', ''))
    setattr(file_id, 'file_size', getattr(media, 'file_size', 0))
    setattr(file_id, 'mime_type', getattr(media, 'mime_type', ''))
    setattr(file_id, 'unique_id', file_unique_id)
    return file_id

def get_readable_file_size(size_in_bytes):
    size_in_bytes = int(size_in_bytes) if str(size_in_bytes).isdigit() else 0
    if not size_in_bytes:
        return '0B'
    index, SIZE_UNITS = 0, ['B', 'KB', 'MB', 'GB', 'TB', 'PB']

    while size_in_bytes >= 1024 and index < len(SIZE_UNITS) - 1:
        size_in_bytes /= 1024
        index += 1
    return f'{size_in_bytes:.2f}{SIZE_UNITS[index]}' if index > 0 else f'{size_in_bytes:.2f}B'


def clean_filename(filename):
    pattern = r'_@[A-Za-z]+_|@[A-Za-z]+_|[\[\]\s@]*@[^.\s\[\]]+[\]\[\s@]*'
    cleaned_filename = re.sub(pattern, '', filename)
    cleaned_filename = re.sub(r'(?<=\W)(org|AMZN|DDP|DD|NF|AAC|TVDL|5\.1|2\.1|2\.0|7\.0|7\.1|5\.0|~|\b\w+kbps\b)(?=\W)', '', cleaned_filename, flags=re.IGNORECASE)
    cleaned_filename = re.sub(r'\s+', ' ', cleaned_filename).strip().replace(' .', '.')
    return cleaned_filename



def get_readable_time(seconds: int) -> str:
    count = 0
    readable_time = ""
    time_list = []
    time_suffix_list = ["s", "m", "h", " days"]
    while count < 4:
        count += 1
        if count < 3:
            remainder, result = divmod(seconds, 60)
        else:
            remainder, result = divmod(seconds, 24)
        if seconds == 0 and remainder == 0:
            break
        time_list.append(int(result))
        seconds = int(remainder)
    for x in range(len(time_list)):
        time_list[x] = str(time_list[x]) + time_suffix_list[x]
    if len(time_list) == 4:
        readable_time += time_list.pop() + ", "
    time_list.reverse()
    readable_time += ": ".join(time_list)
    return readable_time



def extract_tmdb_ref(url):
    """('movie' | 'tv', '603') from a TMDB link such as https://www.themoviedb.org/tv/1396, else None."""
    tmdb_match = re.search(r'/(movie|tv)/(\d+)', url)
    return (tmdb_match.group(1), tmdb_match.group(2)) if tmdb_match else None


def extract_tmdb_id(url):
    """The TMDB id in a TMDB link, else None."""
    ref = extract_tmdb_ref(url)
    return ref[1] if ref else None

def remove_urls(text):
    url_pattern = r'\b(?:https?|ftp):\/\/[^\s/$.?#].[^\s]*'
    text_without_urls = re.sub(url_pattern, '', text)
    cleaned_text = re.sub(r'\s+', ' ', text_without_urls).strip()
    return cleaned_text



def normalize_languages(language):
    """
    Normalize the language input(s) to a list of ISO 639-1 codes using pycountry.
    """
    if not language:
        return []

    if isinstance(language, str):
        language = [language]

    normalized_languages = []
    for lang in language:
        try:
            lang_code = pycountry.languages.get(name=lang).alpha_2
            if lang_code:
                normalized_languages.append(lang_code)
        except AttributeError:
            print(f"Language '{lang}' not found or does not have an ISO 639-1 code.")

    return normalized_languages


async def cmd_exec(cmd, shell=False):
    if shell:
        proc = await create_subprocess_shell(cmd, stdout=PIPE, stderr=PIPE)
    else:
        proc = await create_subprocess_exec(*cmd, stdout=PIPE, stderr=PIPE)
    stdout, stderr = await proc.communicate()
    stdout = stdout.decode(errors='ignore').strip()
    stderr = stderr.decode(errors='ignore').strip()
    return stdout, stderr, proc.returncode



async def restart_notification():
    chat_id, msg_id = 0, 0

    try:
        # Check if the restart message file exists
        if await aiopath.exists(".restartmsg"):
            async with aiopen(".restartmsg", "r") as f:
                # Read the chat ID and message ID from the file
                data = await f.readlines()
                chat_id, msg_id = map(int, data)

            try:
                restarted = datetime.now(timezone)
                text = (
                    "<blockquote>♻️ Restart Successfully...! \n\n"
                    f"Date: {restarted.strftime('%d/%m/%y')}\nTime: {restarted.strftime('%I:%M:%S %p')}\n"
                    f"TimeZone: {timezone.zone}\n\nVersion: {__version__}"
                )
                # UPSTREAM_REPO is optional: only show it when it is set.
                repo = [part for part in Telegram.UPSTREAM_REPO.split('/') if part]
                if len(repo) >= 2:
                    text += f"\nRepo: https://github.com/{repo[-2]}/{repo[-1]}\nBranch: {Telegram.UPSTREAM_BRANCH}"
                text += "</blockquote>"
                await StreamBot.edit_message_text(
                    chat_id=chat_id,
                    message_id=msg_id,
                    text=text,
                    parse_mode=enums.ParseMode.HTML
            )

            except Exception as e:
                LOGGER.error(f"Failed to edit restart message: {e}")

            # Remove the restart message file
            await aioremove(".restartmsg")

    except Exception as e:
        LOGGER.error(f"Error in restart_notification: {e}")