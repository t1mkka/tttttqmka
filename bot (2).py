import asyncio
import json
import os
from pathlib import Path

from aiogram import Bot, Dispatcher, Router
from aiogram.filters import Command, CommandObject
from aiogram.types import Message

# ====== НАСТРОЙКИ ======
# Токен и ID берутся ТОЛЬКО из переменных окружения хостинга, в коде их нет
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
OWNER_ID = int(os.getenv("OWNER_ID", "0"))
DATA_FILE = Path("data.json")

# Подпись, которая добавляется внизу каждого ответа /check
FOOTER = (
    "@fg_off - ХУЕСОС\n"
    "@sovratitel69 - БОСС\n"
    "СА СОСЕТ БАЗЕ РОМАШКОВА"
)
# =======================

router = Router()

DEFAULT_DATA = {
    "admins": [],  # id (строкой) или @username в нижнем регистре
    "notes": {
        "фролов": "долбаеб",
        "ромашков": "босс",
    },
}


def load() -> dict:
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text(encoding="utf-8"))
    save(DEFAULT_DATA)
    return json.loads(json.dumps(DEFAULT_DATA))


def save(data: dict) -> None:
    DATA_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_owner(msg: Message) -> bool:
    return msg.from_user is not None and msg.from_user.id == OWNER_ID


def is_admin(msg: Message) -> bool:
    if is_owner(msg):
        return True
    u = msg.from_user
    if u is None:
        return False
    admins = load()["admins"]
    if str(u.id) in admins:
        return True
    return bool(u.username) and f"@{u.username.lower()}" in admins


def norm(token: str) -> str:
    return token.strip().lower()


def target_keys(msg: Message, first_arg: str | None) -> tuple[list[str], str]:
    """Возвращает (список ключей для поиска, как показывать цель)."""
    if msg.reply_to_message and msg.reply_to_message.from_user:
        u = msg.reply_to_message.from_user
        keys = [str(u.id)]
        shown = f"@{u.username}" if u.username else u.full_name
        if u.username:
            keys.append(f"@{u.username.lower()}")
        return keys, shown
    if first_arg:
        k = norm(first_arg)
        keys = [k]
        if k.startswith("@"):
            # если бот уже видел этого юзера в чате, знаем его числовой ID
            uid = load().get("users", {}).get(k)
            if uid:
                keys.append(str(uid))
        return keys, first_arg
    return [], ""


def split_args(msg: Message, args: str | None, reply_mode_takes_all: bool):
    """Разбор аргументов: при reply вся строка — это текст, иначе первое слово — цель."""
    args = (args or "").strip()
    if msg.reply_to_message and msg.reply_to_message.from_user:
        return None, args
    parts = args.split(maxsplit=1)
    first = parts[0] if parts else None
    rest = parts[1] if len(parts) > 1 else ""
    return first, rest


async def track_users(handler, event: Message, data):
    """Запоминает связку @username -> ID для всех, кого бот видит в чате."""
    users = [event.from_user]
    if event.reply_to_message:
        users.append(event.reply_to_message.from_user)
    db = None
    for u in users:
        if u and u.username and not u.is_bot:
            key = f"@{u.username.lower()}"
            if db is None:
                db = load()
            if db.setdefault("users", {}).get(key) != u.id:
                db["users"][key] = u.id
                save(db)
    return await handler(event, data)


router.message.outer_middleware(track_users)


@router.message(Command("abb", "addadmin"))
async def cmd_abb(msg: Message, command: CommandObject):
    """Только владелец. /abb 123456789  или /abb @username  или ответом на сообщение."""
    if not is_owner(msg):
        return
    first, _ = split_args(msg, command.args, False)
    keys, shown = target_keys(msg, first)
    if not keys:
        await msg.reply("Использование: /abb <id или @username> (или ответом на сообщение)")
        return
    data = load()
    added = False
    for k in keys:
        if k not in data["admins"]:
            data["admins"].append(k)
            added = True
    save(data)
    await msg.reply(f"{shown} теперь админ бота." if added else f"{shown} уже админ.")


@router.message(Command("unabb", "deladmin"))
async def cmd_unabb(msg: Message, command: CommandObject):
    if not is_owner(msg):
        return
    first, _ = split_args(msg, command.args, False)
    keys, shown = target_keys(msg, first)
    if not keys:
        await msg.reply("Использование: /unabb <id или @username>")
        return
    data = load()
    data["admins"] = [a for a in data["admins"] if a not in keys]
    save(data)
    await msg.reply(f"{shown} больше не админ.")


@router.message(Command("add"))
async def cmd_add(msg: Message, command: CommandObject):
    """/add @user текст  — или ответом на сообщение: /add текст"""
    if not is_admin(msg):
        return
    first, text = split_args(msg, command.args, True)
    keys, shown = target_keys(msg, first)
    if not keys or not text:
        await msg.reply("Использование: /add @user текст  (или ответом: /add текст)")
        return
    data = load()
    for k in keys:
        data["notes"][k] = text
    save(data)
    await msg.reply(f"Записал: {shown} — {text}")


@router.message(Command("check"))
async def cmd_check(msg: Message, command: CommandObject):
    """/check @user — доступно всем."""
    first, _ = split_args(msg, command.args, False)
    keys, shown = target_keys(msg, first)
    if not keys:
        await msg.reply("Использование: /check @user (или ответом на сообщение)")
        return
    data = load()
    notes = data["notes"]
    text = next((notes[k] for k in keys if k in notes), None)

    if str(OWNER_ID) in keys:
        status = "владелец бота"
    elif any(k in data["admins"] for k in keys):
        status = "админ бота"
    else:
        status = None

    prefix = "Пользователь " if shown.startswith("@") else ""
    lines = []
    if text is not None:
        lines.append(f"{prefix}{shown} {text}")
    if status:
        lines.append(f"Пользователь {shown} — {status}")
    if not lines:
        lines.append(f"На {shown} ничего нет.")
    await msg.reply("\n".join(lines) + "\n\n" + FOOTER)


@router.message(Command("del"))
async def cmd_del(msg: Message, command: CommandObject):
    if not is_admin(msg):
        return
    first, _ = split_args(msg, command.args, False)
    keys, shown = target_keys(msg, first)
    data = load()
    removed = False
    for k in keys:
        if data["notes"].pop(k, None) is not None:
            removed = True
    save(data)
    await msg.reply("Удалил." if removed else "Нечего удалять.")


@router.message(Command("list"))
async def cmd_list(msg: Message):
    notes = load()["notes"]
    if not notes:
        await msg.reply("Пусто.")
        return
    lines = [f"{k} — {v}" for k, v in notes.items() if not k.isdigit()]
    await msg.reply("\n".join(lines) or "Пусто.")


@router.message(Command("myid"))
async def cmd_myid(msg: Message):
    if msg.from_user:
        await msg.reply(f"Твой ID: {msg.from_user.id}")


async def main():
    if not BOT_TOKEN:
        raise SystemExit("Не задана переменная окружения BOT_TOKEN")
    if OWNER_ID == 0:
        print("Задай OWNER_ID (твой Telegram ID). Узнать можно командой /myid у бота.")
    bot = Bot(BOT_TOKEN)
    dp = Dispatcher()
    dp.include_router(router)
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
