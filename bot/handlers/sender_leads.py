from aiogram import Bot, F, Router
from aiogram.types import Message, CallbackQuery
from aiogram.filters import Command, CommandStart
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from leadsearching.parser import ParserManager
from leadsearching.exceptions import (
    AddChatError,
    InvalidChatFormatError,
    ChatAlreadyExistsError,
    ChatNotFoundError,
    ChatFloodWaitError
)


leads_router = Router()

class AddChat(StatesGroup):
    waiting_for_chat = State()

@leads_router.message(CommandStart())
async def cmd_start(message: Message):
    text = (
        "👋 <b>Telegram Lead Generator Bot</b>\n\n"
        "Бот отслеживает новые сообщения в выбранных Telegram-чатах, "
        "фильтрует заявки по ключевым словам и сразу присылает лиды сюда.\n\n"
        "📌 <b>Доступные команды:</b>\n"
        "• /start_parser — запустить мониторинг чатов\n"
        "• /stop_parser — остановить мониторинг\n"
        "• /status — проверить состояние парсера и активные чаты\n"
        "• /add_chat — задать или обновить список отслеживаемых чатов\n"
        "• /clear_chats — задать или обновить список отслеживаемых чатов\n\n"
        "🛡 Повторные сообщения от одного пользователя автоматически фильтруются в течение 6 часов."
    )

    await message.answer(text=text, parse_mode="HTML")

@leads_router.message(Command("start_parser"))
async def cmd_start_parser(message: Message, manager: ParserManager):
    if not manager.start_monitor():
        return await message.answer("Мониторинг уже активно фильтрует сообщения в чатах 🟡")

    await message.answer("Мониторинг чатов успешно запущен 🟢")    

@leads_router.message(Command("stop_parser"))
async def cmd_stop_parser(message: Message, manager: ParserManager):
    if not manager.stop_monitor():
        return await message.answer("Мониторинг не был запущен 🔴")

    await message.answer("Мониторинг успешно остановлен 🔴")

@leads_router.message(Command("status"))
async def cmd_status(message: Message, manager: ParserManager):
    status = "<b>Работает 🟢</b>" if manager.is_running else "<b>НЕ работает 🔴</b>"
    chats_line = [str(chat) for chat in manager.chats]

    chats = "\n".join(chats_line)
    await message.answer(
            text=f"📊Статус мониторинга чатов: {status}\nОтслеживаемых чатов: <b>{len(manager.chats)}</b>\n\nСписок ID чатов :\n\n{chats}", parse_mode="HTML"
        )
@leads_router.message(Command("add_chat"))
async def add_chat(message: Message, state: FSMContext):
    await message.answer("👥 Введите чат в формате @username или ID(-100..) в котором вы состоите: ")
    await state.set_state(AddChat.waiting_for_chat)

# Считываем отправленный чат
@leads_router.message(AddChat.waiting_for_chat)
async def add_chat_fsm(message: Message, manager: ParserManager, state: FSMContext):
    message_text = (message.text or "").lower().strip()

    if not message_text:
        return await message.answer("❌ Пожалуйста, введите @username или ID(-100..) канала")
    
    try:
        await manager.add_chat(message_text)

    except InvalidChatFormatError:
        return await message.answer(
            "❌ Неверный формат. Укажите @username или ID канала (-100..)"
        ) 
    except ChatAlreadyExistsError:
        await state.clear()
        return await message.answer(
            "Данный чат уже активно отслеживается 🟡"
        )
        
    except ChatNotFoundError:
        return await message.answer("Введённый канал невалиден или недоступен 🔴")
    
    except ChatFloodWaitError as exc:
        await state.clear()
        return await message.answer(
            f"Количество запросов превышено, подождите {exc.retry_after} сек."
        )
        
    await state.clear()
    await message.answer(f"Канал <b>{message_text}</b> успешно добавлен ✅", parse_mode="HTML")

@leads_router.message(Command("clear_chats"))
async def cmd_clear_chats(message: Message, manager: ParserManager):
    is_cleared = manager.clear_chats()

    if not is_cleared:
       return await message.answer("❌ Список чатов и так пуст")

    await message.answer("✅ Список отслеживаемых чатов успешно отчищен!")

    