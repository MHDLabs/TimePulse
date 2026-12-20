"""Telegram bot handlers. Business logic is delegated to application services."""

from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher, F, Router
from aiogram.filters import Command, CommandStart
from aiogram.types import (
    CallbackQuery,
    ErrorEvent,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    Message,
    ReplyKeyboardMarkup,
    ReplyKeyboardRemove,
)

from timepulse.auth_service import AuthenticationError, AuthenticationService
from timepulse.config import Settings
from timepulse.database import (
    Database,
    DatabaseError,
    MemberLimitReachedError,
    RegistrationClosedError,
)
from timepulse.scheduler import ServiceScheduler
from timepulse.telegram_client import TelegramClientManager

LOGGER = logging.getLogger(__name__)


def main_keyboard(
    connected: bool,
    service_enabled: bool,
    revocation_pending: bool = False,
    is_owner: bool = False,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if revocation_pending:
        rows.append([InlineKeyboardButton(text="🔄 تلاش مجدد برای لغو دسترسی", callback_data="disconnect")])
    elif not connected:
        rows.append([InlineKeyboardButton(text="🔐 اتصال حساب تلگرام", callback_data="connect")])
    else:
        rows.extend(
            [
                [InlineKeyboardButton(text="📊 وضعیت حساب و سرویس", callback_data="status")],
                [
                    InlineKeyboardButton(
                        text="⏸ توقف Last Name" if service_enabled else "▶️ فعال‌سازی Last Name",
                        callback_data="service:off" if service_enabled else "service:on",
                    )
                ],
                [InlineKeyboardButton(text="🚪 قطع اتصال حساب", callback_data="disconnect")],
            ]
        )
    if is_owner:
        rows.append([InlineKeyboardButton(text="👥 مدیریت کاربران", callback_data="admin:users:0")])
    rows.append([InlineKeyboardButton(text="ℹ️ راهنما", callback_data="help")])
    return InlineKeyboardMarkup(inline_keyboard=rows)



def admin_users_keyboard(
    users: list[dict],
    offset: int,
    total: int,
    registration_enabled: bool,
    page_size: int = 8,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for user in users:
        status = "فعال" if user["status"] == "active" else "تعلیق‌شده"
        role = "مالک" if user["role"] == "owner" else "عضو"
        rows.append(
            [
                InlineKeyboardButton(
                    text=f"{role} · {user['telegram_user_id']} · {status}",
                    callback_data=f"admin:user:{user['id']}",
                )
            ]
        )

    rows.append(
        [
            InlineKeyboardButton(
                text="🔒 بستن ثبت‌نام" if registration_enabled else "🔓 بازکردن ثبت‌نام",
                callback_data="admin:registration:toggle",
            )
        ]
    )
    navigation: list[InlineKeyboardButton] = []
    if offset > 0:
        navigation.append(
            InlineKeyboardButton(text="⬅️ قبلی", callback_data=f"admin:users:{max(0, offset-page_size)}")
        )
    if offset + page_size < total:
        navigation.append(
            InlineKeyboardButton(text="بعدی ➡️", callback_data=f"admin:users:{offset+page_size}")
        )
    if navigation:
        rows.append(navigation)
    rows.append([InlineKeyboardButton(text="↩️ بازگشت", callback_data="admin:close")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def admin_user_keyboard(user: dict) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if user["role"] == "member":
        if user["status"] == "active":
            rows.append(
                [
                    InlineKeyboardButton(
                        text="⛔ تعلیق کاربر",
                        callback_data=f"admin:status:{user['id']}:suspended",
                    )
                ]
            )
        elif user["status"] == "suspended":
            rows.append(
                [
                    InlineKeyboardButton(
                        text="✅ فعال‌سازی مجدد",
                        callback_data=f"admin:status:{user['id']}:active",
                    )
                ]
            )
    rows.append([InlineKeyboardButton(text="↩️ فهرست کاربران", callback_data="admin:users:0")])
    return InlineKeyboardMarkup(inline_keyboard=rows)


def contact_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="📱 اشتراک مخاطب شخصی", request_contact=True)]],
        resize_keyboard=True,
        one_time_keyboard=True,
        input_field_placeholder="مخاطب شمارهٔ خودت را ارسال کن",
    )


class TimePulseBot:
    def __init__(
        self,
        settings: Settings,
        database: Database,
        auth: AuthenticationService,
        clients: TelegramClientManager,
        scheduler: ServiceScheduler,
        bot: Bot | None = None,
    ) -> None:
        self.settings = settings
        self.database = database
        self.auth = auth
        self.clients = clients
        self.scheduler = scheduler
        self.bot = bot or Bot(settings.bot_token)
        self.dispatcher = Dispatcher()
        self.router = Router()
        self.dispatcher.include_router(self.router)
        self._register_handlers()

    async def _user_id(self, message_or_query, register: bool = False) -> int | None:
        """Resolve the sender's own private-chat profile, optionally registering /start."""
        message = getattr(message_or_query, "message", None) or message_or_query
        chat = getattr(message, "chat", None)
        actor = getattr(message_or_query, "from_user", None)
        if chat is None or chat.type != "private" or actor is None:
            return None
        try:
            user = await self.database.get_user_by_telegram_id(actor.id)
            if user is None and register:
                user_id = await self.database.get_or_create_user(
                    actor.id, self.settings.owner_telegram_id
                )
                return user_id
            return int(user["id"]) if user else None
        except (RegistrationClosedError, MemberLimitReachedError):
            raise
        except DatabaseError:
            LOGGER.warning("Rejected inactive or conflicting TimePulse user")
            return None

    async def _is_owner(self, user_id: int) -> bool:
        user = await self.database.get_user_by_id(user_id)
        return bool(user and user["role"] == "owner" and user["status"] == "active")

    async def _send_admin_users(self, message: Message, offset: int = 0, edit: bool = False) -> None:
        page_size = 8
        settings = await self.database.get_platform_settings()
        total = await self.database.count_members() + 1
        users = await self.database.list_managed_users(page_size, offset)
        limit = settings["max_members"]
        limit_text = str(limit) if limit is not None else "نامحدود"
        text = (
            "👥 مدیریت کاربران TimePulse\n\n"
            f"اعضای ثبت‌شده: {await self.database.count_members()} / {limit_text}\n"
            f"ثبت‌نام عمومی: {'باز' if settings['registration_enabled'] else 'بسته'}\n"
            "کاربر موردنظر را برای مشاهده جزئیات انتخاب کن.\n\n"
            "برای تغییر ظرفیت: /userlimit 25 یا /userlimit off"
        )
        markup = admin_users_keyboard(
            users,
            offset,
            total,
            settings["registration_enabled"],
            page_size,
        )
        if edit:
            await message.edit_text(text, reply_markup=markup)
        else:
            await message.answer(text, reply_markup=markup)

    async def _send_admin_user_detail(self, message: Message, target_user_id: int, edit: bool = False) -> None:
        user = await self.database.get_managed_user(target_user_id)
        if not user:
            if edit:
                await message.edit_text("کاربر پیدا نشد یا حذف شده است.")
            else:
                await message.answer("کاربر پیدا نشد یا حذف شده است.")
            return
        role = "مالک" if user["role"] == "owner" else "عضو"
        status = "فعال" if user["status"] == "active" else "تعلیق‌شده"
        account_status = user["account_status"] or "متصل نیست"
        if user["service_enabled"] is None:
            service_status = "ایجاد نشده"
        else:
            service_status = "فعال" if user["service_enabled"] else "متوقف"
        text = (
            "👤 جزئیات کاربر\n\n"
            f"شناسه داخلی: {user['id']}\n"
            f"Telegram ID: {user['telegram_user_id']}\n"
            f"نقش: {role}\n"
            f"وضعیت: {status}\n"
            f"وضعیت حساب متصل: {account_status}\n"
            f"سرویس Last Name: {service_status}\n"
            f"تاریخ ثبت‌نام (UTC): {user['created_at']}"
        )
        markup = admin_user_keyboard(user)
        if edit:
            await message.edit_text(text, reply_markup=markup)
        else:
            await message.answer(text, reply_markup=markup)

    async def _render_menu(self, user_id: int) -> tuple[InlineKeyboardMarkup, str]:
        account = await self.database.get_account(user_id)
        connected = bool(account and account["status"] == "active")
        service = await self.database.get_service_state(user_id) if connected else None
        enabled = bool(service and service["enabled"])
        revocation_pending = bool(account and account["status"] == "revocation_pending")
        text = (
            "⏰ TimePulse\n\n"
            "مدیریت سرویس‌های حساب تلگرام از اینجا انجام می‌شود.\n"
            "سرویس فعلی: هماهنگ‌سازی Last Name با ساعت تهران."
        )
        if revocation_pending:
            text += "\n\n⚠️ خروج از حساب تلگرام هنوز از سمت سرور تأیید نشده است. برای تلاش مجدد روی دکمهٔ لغو دسترسی بزن."
        is_owner = await self._is_owner(user_id)
        return main_keyboard(connected, enabled, revocation_pending, is_owner), text

    def _register_handlers(self) -> None:
        @self.router.error()
        async def handle_unexpected_error(event: ErrorEvent) -> bool:
            # Do not stringify the Telegram update: contact payloads can contain phone numbers.
            LOGGER.error("Unhandled Telegram update failed (%s)", type(event.exception).__name__)
            return True

        @self.router.message(CommandStart())
        async def start(message: Message) -> None:
            if message.chat.type != "private":
                await message.answer("برای حفظ امنیت، TimePulse را فقط در گفت‌وگوی خصوصی ربات استفاده کن.")
                return
            try:
                user_id = await self._user_id(message, register=True)
            except RegistrationClosedError as exc:
                await message.answer(f"🔒 {exc}")
                return
            except MemberLimitReachedError as exc:
                await message.answer(f"⛔ {exc}")
                return
            if user_id is None:
                await message.answer("⛔ حساب کاربری TimePulse فعال نیست. اگر فکر می‌کنی اشتباهی رخ داده، با مدیر ربات تماس بگیر.")
                return
            keyboard, text = await self._render_menu(user_id)
            account = await self.database.get_account(user_id)
            if account and account["status"] == "reauth_required":
                text += "\n\n⚠️ اتصال حساب نیاز به ورود مجدد دارد."
            await message.answer(text, reply_markup=keyboard)
            if not account or account["status"] == "revoked":
                await message.answer(
                    "برای اتصال، مخاطب شخصی خودت را با دکمهٔ زیر بفرست. شماره فقط برای همین عملیات ورود استفاده می‌شود.",
                    reply_markup=contact_keyboard(),
                )

        @self.router.message(Command("status"))
        async def status_command(message: Message) -> None:
            if message.chat.type != "private":
                await message.answer("وضعیت حساب فقط در گفت‌وگوی خصوصی قابل مشاهده است.")
                return
            user_id = await self._user_id(message)
            if user_id is None:
                return
            await self._send_status(message, user_id)

        @self.router.message(Command("cancel"))
        async def cancel(message: Message) -> None:
            if message.chat.type != "private":
                await message.answer("درخواست ورود فقط از گفت‌وگوی خصوصی قابل لغو است.")
                return
            user_id = await self._user_id(message)
            if user_id is not None:
                await self.auth.cancel_for_user(user_id)
                await message.answer("درخواست ورود موقت لغو شد.", reply_markup=ReplyKeyboardRemove())

        @self.router.message(F.contact)
        async def contact_received(message: Message) -> None:
            if message.chat.type != "private":
                await message.answer("اتصال حساب فقط در گفت‌وگوی خصوصی ربات انجام می‌شود.", reply_markup=ReplyKeyboardRemove())
                return
            user_id = await self._user_id(message)
            if user_id is None:
                await message.answer("⛔ دسترسی غیرمجاز.", reply_markup=ReplyKeyboardRemove())
                return
            contact = message.contact
            if contact is None:
                return
            try:
                challenge_id, link = await self.auth.begin_login(
                    user_id=user_id,
                    contact_user_id=contact.user_id,
                    phone=contact.phone_number,
                    chat_id=message.chat.id,
                )
            except AuthenticationError as exc:
                await message.answer(str(exc), reply_markup=ReplyKeyboardRemove())
                return
            except DatabaseError:
                await message.answer(
                    "حساب دیگری در حال اتصال است یا وضعیت اتصال قبلی باید بررسی شود.",
                    reply_markup=ReplyKeyboardRemove(),
                )
                return
            prompt = await message.answer(
                "🔐 لینک ورود امن آماده شد.\n\n"
                "کد ورود تلگرام و در صورت نیاز رمز دومرحله‌ای را فقط در صفحهٔ HTTPS بازشده وارد کن. "
                "تلگرام خودش کانال ارسال کد را انتخاب می‌کند؛ لزوماً پیامک نیست.\n\n"
                f"{link}",
                reply_markup=ReplyKeyboardRemove(),
                disable_web_page_preview=True,
            )
            await self.auth.register_prompt(challenge_id, message.chat.id, prompt.message_id)


        @self.router.message(Command("users"))
        async def users_command(message: Message) -> None:
            if message.chat.type != "private":
                await message.answer("مدیریت کاربران فقط در گفت‌وگوی خصوصی مالک قابل استفاده است.")
                return
            user_id = await self._user_id(message)
            if user_id is None or not await self._is_owner(user_id):
                await message.answer("⛔ این دستور فقط برای مالک ربات است.")
                return
            await self._send_admin_users(message)

        @self.router.message(Command("registration"))
        async def registration_command(message: Message) -> None:
            if message.chat.type != "private":
                await message.answer("این دستور فقط در گفت‌وگوی خصوصی مالک قابل استفاده است.")
                return
            user_id = await self._user_id(message)
            if user_id is None or not await self._is_owner(user_id):
                await message.answer("⛔ این دستور فقط برای مالک ربات است.")
                return
            parts = (message.text or "").split(maxsplit=1)
            if len(parts) == 2:
                choice = parts[1].strip().lower()
                if choice not in {"on", "off"}:
                    await message.answer("روش استفاده: /registration on یا /registration off")
                    return
                await self.database.set_registration_enabled(choice == "on")
            settings = await self.database.get_platform_settings()
            state = "باز" if settings["registration_enabled"] else "بسته"
            await message.answer(
                f"ثبت‌نام عمومی اکنون {state} است.\n"
                "تغییر وضعیت: /registration on یا /registration off"
            )

        @self.router.message(Command("userlimit"))
        async def userlimit_command(message: Message) -> None:
            if message.chat.type != "private":
                await message.answer("این دستور فقط در گفت‌وگوی خصوصی مالک قابل استفاده است.")
                return
            user_id = await self._user_id(message)
            if user_id is None or not await self._is_owner(user_id):
                await message.answer("⛔ این دستور فقط برای مالک ربات است.")
                return
            parts = (message.text or "").split(maxsplit=1)
            if len(parts) == 1:
                settings = await self.database.get_platform_settings()
                limit = settings["max_members"]
                await message.answer(
                    f"ظرفیت اعضا: {limit if limit is not None else 'نامحدود'}\n"
                    "روش استفاده: /userlimit 25 یا /userlimit off"
                )
                return
            raw_limit = parts[1].strip().lower()
            if raw_limit in {"off", "unlimited"}:
                limit = None
            else:
                try:
                    limit = int(raw_limit)
                    await self.database.set_member_limit(limit)
                except (ValueError, TypeError):
                    await message.answer("ظرفیت باید عددی بین ۱ تا ۱۰۰۰۰۰ یا off باشد.")
                    return
            if limit is None:
                await self.database.set_member_limit(None)
                await message.answer("✅ محدودیت تعداد اعضا برداشته شد.")
            else:
                await message.answer(f"✅ سقف اعضای ثبت‌نام‌شده روی {limit} تنظیم شد.")

        @self.router.callback_query(F.data.startswith("admin:users:"))
        async def admin_users_page(query: CallbackQuery) -> None:
            user_id = await self._user_id(query)
            if user_id is None or not await self._is_owner(user_id):
                await query.answer("دسترسی فقط برای مالک ربات مجاز است.", show_alert=True)
                return
            try:
                offset = int(query.data.rsplit(":", 1)[1])
                if offset < 0:
                    raise ValueError
            except (ValueError, AttributeError):
                await query.answer("صفحه معتبر نیست.", show_alert=True)
                return
            await self._send_admin_users(query.message, offset, edit=True)
            await query.answer()

        @self.router.callback_query(F.data.startswith("admin:user:"))
        async def admin_user_detail(query: CallbackQuery) -> None:
            user_id = await self._user_id(query)
            if user_id is None or not await self._is_owner(user_id):
                await query.answer("دسترسی فقط برای مالک ربات مجاز است.", show_alert=True)
                return
            try:
                target_id = int(query.data.rsplit(":", 1)[1])
            except (ValueError, AttributeError):
                await query.answer("شناسه کاربر معتبر نیست.", show_alert=True)
                return
            await self._send_admin_user_detail(query.message, target_id, edit=True)
            await query.answer()

        @self.router.callback_query(F.data.startswith("admin:status:"))
        async def admin_change_user_status(query: CallbackQuery) -> None:
            owner_id = await self._user_id(query)
            if owner_id is None or not await self._is_owner(owner_id):
                await query.answer("دسترسی فقط برای مالک ربات مجاز است.", show_alert=True)
                return
            try:
                _, _, raw_target, target_status = query.data.split(":")
                target_id = int(raw_target)
                if target_status not in {"active", "suspended"}:
                    raise ValueError
            except (ValueError, AttributeError):
                await query.answer("درخواست تغییر وضعیت معتبر نیست.", show_alert=True)
                return
            changed = await self.database.set_managed_user_status(target_id, target_status)
            if not changed:
                await query.answer("کاربر پیدا نشد یا امکان تغییر وضعیت مالک وجود ندارد.", show_alert=True)
                return
            if target_status == "suspended":
                try:
                    await self.auth.cancel_for_user(target_id)
                finally:
                    await self.clients.disconnect_user(target_id)
            self.scheduler.wake()
            await self._send_admin_user_detail(query.message, target_id, edit=True)
            await query.answer(
                "کاربر تعلیق شد و سرویس‌هایش متوقف شدند."
                if target_status == "suspended"
                else "دسترسی کاربر دوباره فعال شد؛ سرویس‌ها برای فعال‌سازی نیاز به اقدام خود کاربر دارند."
            )

        @self.router.callback_query(F.data == "admin:registration:toggle")
        async def admin_toggle_registration(query: CallbackQuery) -> None:
            owner_id = await self._user_id(query)
            if owner_id is None or not await self._is_owner(owner_id):
                await query.answer("دسترسی فقط برای مالک ربات مجاز است.", show_alert=True)
                return
            settings = await self.database.get_platform_settings()
            enabled = not settings["registration_enabled"]
            await self.database.set_registration_enabled(enabled)
            await self._send_admin_users(query.message, 0, edit=True)
            await query.answer("ثبت‌نام عمومی باز شد." if enabled else "ثبت‌نام عمومی بسته شد.")

        @self.router.callback_query(F.data == "admin:close")
        async def admin_close(query: CallbackQuery) -> None:
            owner_id = await self._user_id(query)
            if owner_id is None or not await self._is_owner(owner_id):
                await query.answer("دسترسی فقط برای مالک ربات مجاز است.", show_alert=True)
                return
            keyboard, text = await self._render_menu(owner_id)
            await query.message.edit_text(text, reply_markup=keyboard)
            await query.answer()

        @self.router.callback_query(F.data == "connect")
        async def connect_callback(query: CallbackQuery) -> None:
            if query.message is None or query.message.chat.type != "private":
                await query.answer("این عملیات فقط در گفت‌وگوی خصوصی انجام می‌شود.", show_alert=True)
                return
            user_id = await self._user_id(query)
            if user_id is None:
                await query.answer("دسترسی غیرمجاز", show_alert=True)
                return
            account = await self.database.get_account(user_id)
            if account and account["status"] == "active":
                await query.answer("حساب از قبل متصل است.", show_alert=True)
                return
            if account and account["status"] == "revocation_pending":
                await query.answer("ابتدا لغو دسترسی حساب قبلی را کامل کن.", show_alert=True)
                return
            await query.message.answer("مخاطب شخصی خودت را ارسال کن:", reply_markup=contact_keyboard())
            await query.answer()

        @self.router.callback_query(F.data == "status")
        async def status_callback(query: CallbackQuery) -> None:
            user_id = await self._user_id(query)
            if user_id is None:
                await query.answer("دسترسی غیرمجاز", show_alert=True)
                return
            await self._send_status(query.message, user_id)
            await query.answer()

        @self.router.callback_query(F.data.in_({"service:on", "service:off"}))
        async def service_toggle(query: CallbackQuery) -> None:
            user_id = await self._user_id(query)
            if user_id is None:
                await query.answer("دسترسی غیرمجاز", show_alert=True)
                return
            enabled = query.data == "service:on"
            account = await self.database.get_account(user_id)
            if not account or account["status"] != "active":
                await query.answer("ابتدا حساب تلگرام را متصل کن.", show_alert=True)
                return
            changed = await self.database.set_service_enabled(user_id, enabled)
            if not changed:
                await query.answer(
                    "رکورد سرویس پیدا نشد؛ ابتدا /start را بزن.", show_alert=True
                )
                return
            self.scheduler.wake()
            keyboard, text = await self._render_menu(user_id)
            try:
                await query.message.edit_text(text, reply_markup=keyboard)
            except Exception:
                await query.message.answer(text, reply_markup=keyboard)
            await query.answer("سرویس فعال شد." if enabled else "سرویس متوقف شد.")

        @self.router.callback_query(F.data == "disconnect")
        async def disconnect_callback(query: CallbackQuery) -> None:
            user_id = await self._user_id(query)
            if user_id is None:
                await query.answer("دسترسی غیرمجاز", show_alert=True)
                return
            account = await self.database.get_account(user_id)
            if not account:
                await query.answer("حساب متصلی وجود ندارد.", show_alert=True)
                return
            if account["status"] not in {"active", "revocation_pending"}:
                await query.answer(
                    "در وضعیت فعلی حسابی برای قطع اتصال وجود ندارد.", show_alert=True
                )
                return
            account_id = str(account["id"])
            if account["status"] == "revocation_pending" and not account.get("session_ciphertext"):
                confirm = InlineKeyboardMarkup(
                    inline_keyboard=[
                        [InlineKeyboardButton(
                            text="✅ سشن را از Devices تلگرام لغو کردم",
                            callback_data="revocation:confirm",
                        )]
                    ]
                )
                await query.message.answer(
                    "⚠️ سشن رمزنگاری‌شدهٔ قابل‌بازیابی در دسترس نیست و TimePulse نمی‌تواند خروج از راه دور را تأیید کند. "
                    "ابتدا در تلگرام وارد Settings → Devices شو و این نشست را دستی خاتمه بده. "
                    "فقط بعد از انجام واقعی این کار، دکمهٔ زیر را بزن. این دکمه فقط رکورد محلی را پاک می‌کند.",
                    reply_markup=confirm,
                )
                await query.answer()
                return
            try:
                await self.clients.logout(account_id)
                await self.database.mark_account_revoked(user_id, account_id)
                await query.message.answer("✅ سشن از سمت تلگرام خارج شد و اطلاعات رمزنگاری‌شدهٔ محلی پاک شد.")
                await query.answer("اتصال قطع شد.")
            except Exception as exc:
                await self.database.mark_revocation_pending(user_id, account_id)
                LOGGER.warning("Remote logout could not be confirmed (%s)", type(exc).__name__)
                # Keep the encrypted revocation handle: automatic retry continues,
                # and manual confirmation is offered only when no ciphertext exists.
                await query.message.answer(
                    "لغو دسترسی از سمت تلگرام هنوز تأیید نشده است. سرویس متوقف شده و "
                    "TimePulse به‌صورت خودکار دوباره تلاش می‌کند. اگر عجله داری، "
                    "این نشست را از Settings → Devices تلگرام دستی خاتمه بده و بعد "
                    "دوباره دکمهٔ قطع اتصال را بزن "
                    "تا وضعیت نهایی بررسی و رکورد محلی پاک شود."
                )
                await query.answer("لغو دسترسی تأیید نشد.", show_alert=True)

        @self.router.callback_query(F.data == "revocation:confirm")
        async def confirm_manual_revocation(query: CallbackQuery) -> None:
            user_id = await self._user_id(query)
            if user_id is None:
                await query.answer("دسترسی غیرمجاز", show_alert=True)
                return
            account = await self.database.get_account(user_id)
            if (
                not account
                or account["status"] != "revocation_pending"
                or account.get("session_ciphertext")
            ):
                await query.answer("وضعیت لغو دستی معتبر نیست.", show_alert=True)
                return
            account_id = str(account["id"])
            await self.clients.confirm_manual_revocation(user_id, account_id)
            await query.message.answer(
                "رکورد محلی TimePulse پاک شد. توجه: این تأیید فقط بر اساس اعلام تو انجام شد؛ "
                "لغو واقعی سشن باید قبلاً در Telegram Settings → Devices انجام شده باشد."
            )
            await query.answer("رکورد محلی پاک شد.")

        @self.router.callback_query(F.data == "help")
        async def help_callback(query: CallbackQuery) -> None:
            user_id = await self._user_id(query)
            if user_id is None:
                await query.answer("دسترسی غیرمجاز", show_alert=True)
                return
            await query.message.answer(
                "راهنمای سریع TimePulse\n\n"
                "/start  نمایش منوی اصلی\n"
                "/status  مشاهدهٔ وضعیت اتصال و سرویس\n"
                "/cancel  لغو درخواست ورود در حال انجام\n\n"
                "هر کاربر فقط حساب تلگرام خودش را می‌تواند متصل کند و اطلاعات و سرویس‌هایش از دیگران جداست. "
                "کد ورود و رمز دومرحله‌ای را هرگز در چت ارسال نکن.",
            )
            await query.answer()

    async def _send_status(self, message: Message, user_id: int) -> None:
        account = await self.database.get_account(user_id)
        if not account:
            await message.answer("هنوز حسابی متصل نشده است.")
            return
        service = await self.database.get_service_state(user_id)
        account_status = str(account["status"])
        enabled = bool(service and service["enabled"])
        last_success = service.get("last_success_at") if service else None
        lines = [
            "📊 وضعیت TimePulse",
            f"حساب: {account_status}",
            f"سرویس Last Name: {'فعال' if enabled else 'متوقف'}",
        ]
        if last_success:
            lines.append(f"آخرین اجرای موفق (UTC): {last_success}")
        if service and service.get("last_error_code"):
            lines.append(f"آخرین وضعیت خطا: {service['last_error_code']}")
        keyboard, _ = await self._render_menu(user_id)
        await message.answer("\n".join(lines), reply_markup=keyboard)

    async def start(self) -> None:
        await self.bot.delete_webhook(drop_pending_updates=True)
        await self.dispatcher.start_polling(
            self.bot,
            allowed_updates=self.dispatcher.resolve_used_update_types(),
            close_bot_session=False,
        )

    async def stop(self) -> None:
        try:
            await self.dispatcher.stop_polling()
        except RuntimeError:
            LOGGER.debug("Telegram polling was already stopped")
        finally:
            await self.bot.session.close()
