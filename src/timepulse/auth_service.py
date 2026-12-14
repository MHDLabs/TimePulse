"""Short-lived Telegram login flows with one-time browser links."""

from __future__ import annotations

import asyncio
import logging
import re
import time
import unicodedata
from dataclasses import dataclass, field

from telethon import TelegramClient
from telethon.errors import (
    FloodWaitError,
    PasswordHashInvalidError,
    PhoneCodeEmptyError,
    PhoneCodeExpiredError,
    PhoneCodeInvalidError,
    PhoneNumberBannedError,
    PhoneNumberInvalidError,
    SessionPasswordNeededError,
)
from telethon.sessions import StringSession

from timepulse.config import Settings
from timepulse.database import Database
from timepulse.security import SessionCipher, new_token, token_hash
from timepulse.telegram_client import TelegramClientManager

LOGGER = logging.getLogger(__name__)


class AuthenticationError(RuntimeError):
    """Safe, user-displayable authentication error."""


@dataclass(slots=True)
class PendingLogin:
    challenge_id: str
    user_id: int
    account_id: str
    contact_user_id: int
    expected_telegram_user_id: int
    phone: str
    phone_code_hash: str
    client: TelegramClient
    expires_at: float
    stage: str = "code"
    recovery_stored: bool = False
    recovery_ciphertext: str | None = None
    auth_attempt_in_progress: bool = False
    chat_id: int | None = None
    message_id: int | None = None
    operation_lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class AuthenticationService:
    def __init__(
        self,
        settings: Settings,
        database: Database,
        cipher: SessionCipher,
        clients: TelegramClientManager,
        bot,
    ) -> None:
        self.settings = settings
        self.database = database
        self.cipher = cipher
        self.clients = clients
        self.bot = bot
        self._pending: dict[str, PendingLogin] = {}
        self._lock = asyncio.Lock()

    @staticmethod
    def normalize_phone(phone: str) -> str:
        """Normalize Telegram contact numbers to ASCII E.164 without logging the number.

        Telegram contact payloads may contain Unicode digits, non-breaking spaces,
        direction marks, or an international number without its leading plus sign.
        """
        if not isinstance(phone, str) or not phone:
            raise AuthenticationError(
                "شمارهٔ مخاطب قالب بین‌المللی معتبر ندارد. شماره باید با کد کشور و + شروع شود."
            )

        normalized = unicodedata.normalize("NFKC", phone)
        digits_and_plus: list[str] = []
        for char in normalized:
            category = unicodedata.category(char)
            if char.isdecimal():
                digits_and_plus.append(str(unicodedata.decimal(char)))
            elif char == "+":
                digits_and_plus.append(char)
            elif char.isspace() or category.startswith(("P", "Z")) or category == "Cf":
                # Strip ordinary separators and invisible Unicode formatting marks.
                continue
            else:
                raise AuthenticationError(
                    "شمارهٔ مخاطب قالب بین‌المللی معتبر ندارد. شماره باید با کد کشور و + شروع شود."
                )

        normalized = "".join(digits_and_plus)
        if normalized.startswith("00"):
            normalized = "+" + normalized[2:]
        elif not normalized.startswith("+"):
            # Some Telegram contact payloads omit the plus while retaining the country code.
            normalized = "+" + normalized

        if not re.fullmatch(r"\+[1-9][0-9]{6,14}", normalized):
            raise AuthenticationError(
                "شمارهٔ مخاطب قالب بین‌المللی معتبر ندارد. شماره باید با کد کشور و + شروع شود."
            )
        return normalized

    async def begin_login(
        self,
        user_id: int,
        contact_user_id: int | None,
        phone: str,
        chat_id: int,
    ) -> tuple[str, str]:
        user = await self.database.get_user_by_id(user_id)
        if not user or user["status"] != "active":
            raise AuthenticationError("کاربر TimePulse فعال نیست.")
        expected_telegram_user_id = int(user["telegram_user_id"])
        if contact_user_id is None or contact_user_id != expected_telegram_user_id:
            raise AuthenticationError("فقط مخاطب شخصیِ حساب تلگرام خودت پذیرفته می‌شود.")
        normalized_phone = self.normalize_phone(phone)
        account_id = await self.database.create_pending_account(user_id)
        token = new_token()
        challenge_id = ""
        try:
            client = TelegramClient(StringSession(), self.settings.api_id, self.settings.api_hash)
        except Exception as exc:
            await self.database.delete_pending_account(user_id, account_id)
            LOGGER.warning("Telegram client construction failed (%s)", type(exc).__name__)
            raise AuthenticationError(
                "درخواست کد ورود انجام نشد. اتصال و اطلاعات API را بررسی کن."
            ) from exc
        try:
            challenge_id, _ = await self.database.create_challenge(
                user_id, account_id, token_hash(token), self.settings.auth_link_ttl
            )
            await client.connect()
            sent_code = await client.send_code_request(normalized_phone)
            pending = PendingLogin(
                challenge_id=challenge_id,
                user_id=user_id,
                account_id=account_id,
                contact_user_id=contact_user_id,
                expected_telegram_user_id=expected_telegram_user_id,
                phone=normalized_phone,
                phone_code_hash=sent_code.phone_code_hash,
                client=client,
                expires_at=time.time() + self.settings.auth_link_ttl,
                chat_id=chat_id,
            )
            async with self._lock:
                self._pending[challenge_id] = pending
            link = f"{self.settings.public_base_url}/auth#token={token}"
            return challenge_id, link
        except asyncio.CancelledError:
            await asyncio.shield(self._discard(challenge_id, user_id, account_id, client))
            raise
        except (PhoneNumberInvalidError, PhoneNumberBannedError) as exc:
            await self._discard(challenge_id, user_id, account_id, client)
            raise AuthenticationError("تلگرام این شماره را برای ورود نپذیرفت.") from exc
        except FloodWaitError as exc:
            await self._discard(challenge_id, user_id, account_id, client)
            raise AuthenticationError(
                f"تلگرام موقتاً محدودیت ورود اعمال کرده است. حدود {exc.seconds} ثانیه بعد دوباره تلاش کن."
            ) from exc
        except Exception as exc:
            await self._discard(challenge_id, user_id, account_id, client)
            LOGGER.warning("Telegram login-code request failed (%s)", type(exc).__name__)
            raise AuthenticationError(
                "درخواست کد ورود انجام نشد. اتصال و اطلاعات API را بررسی کن."
            ) from exc

    async def register_prompt(self, challenge_id: str, chat_id: int, message_id: int) -> None:
        async with self._lock:
            pending = self._pending.get(challenge_id)
            if pending:
                pending.chat_id = chat_id
                pending.message_id = message_id

    async def exchange_link(self, token: str) -> str | None:
        if not token or len(token) > 256:
            return None
        browser_token = new_token()
        row = await self.database.redeem_challenge(token_hash(token), token_hash(browser_token))
        if not row:
            return None
        async with self._lock:
            pending = self._pending.get(str(row["id"]))
        if not pending or pending.expires_at <= time.time():
            await self.database.cancel_challenge(str(row["id"]), "expired")
            if pending:
                await self._discard_pending(pending, "expired")
            return None
        return browser_token

    async def submit_code(self, browser_token: str, code: str) -> tuple[str, str | None]:
        pending = await self._get_pending_for_browser(browser_token)
        if not pending:
            raise AuthenticationError("این لینک معتبر نیست یا زمان آن تمام شده است. از ربات لینک تازه بگیر.")
        clean_code = re.sub(r"\s", "", code)
        if not re.fullmatch(r"[0-9]{4,8}", clean_code):
            raise AuthenticationError("کد ورود باید فقط شامل ۴ تا ۸ رقم باشد.")
        try:
            async with pending.operation_lock:
                async with self._lock:
                    if self._pending.get(pending.challenge_id) is not pending:
                        raise AuthenticationError("درخواست ورود دیگر فعال نیست.")
                    already_authenticated = pending.stage == "finishing"
                    if not already_authenticated and pending.stage != "code":
                        raise AuthenticationError("این درخواست در انتظار رمز دومرحله‌ای است.")
                if already_authenticated:
                    await self._finish_login(pending)
                    return "completed", None
                try:
                    pending.auth_attempt_in_progress = True
                    await pending.client.sign_in(
                        phone=pending.phone,
                        code=clean_code,
                        phone_code_hash=pending.phone_code_hash,
                    )
                except SessionPasswordNeededError:
                    pending.auth_attempt_in_progress = False
                    pending.stage = "password"
                    return "password_required", None
                except (PhoneCodeInvalidError, PhoneCodeExpiredError, PhoneCodeEmptyError):
                    pending.auth_attempt_in_progress = False
                    await self._record_bad_attempt(pending)
                    raise AuthenticationError("کد ورود اشتباه یا منقضی شده است.")
                except FloodWaitError as exc:
                    pending.auth_attempt_in_progress = False
                    raise AuthenticationError(
                        f"تلگرام ورود را موقتاً محدود کرده است. حدود {exc.seconds} ثانیه صبر کن."
                    ) from exc
                except AuthenticationError:
                    raise
                except Exception as exc:
                    LOGGER.warning("Telegram code verification failed (%s)", type(exc).__name__)
                    await self._record_bad_attempt(pending)
                    raise AuthenticationError("تأیید کد ورود انجام نشد. دوباره بررسی کن.") from exc
                pending.stage = "finishing"
                await self._finish_login(pending)
                return "completed", None
        except AuthenticationError:
            raise

    async def submit_password(self, browser_token: str, password: str) -> str:
        pending = await self._get_pending_for_browser(browser_token)
        if not pending or pending.stage not in {"password", "finishing"}:
            raise AuthenticationError("درخواست معتبر برای رمز دومرحله‌ای پیدا نشد.")
        if not password or len(password) > 1024:
            raise AuthenticationError("رمز واردشده معتبر نیست.")
        async with pending.operation_lock:
            async with self._lock:
                if self._pending.get(pending.challenge_id) is not pending:
                    raise AuthenticationError("درخواست ورود دیگر فعال نیست.")
                if pending.stage not in {"password", "finishing"}:
                    raise AuthenticationError("درخواست ورود دیگر در مرحلهٔ رمز نیست.")
                already_authenticated = pending.stage == "finishing"
            if already_authenticated:
                await self._finish_login(pending)
                return "completed"
            try:
                pending.auth_attempt_in_progress = True
                await pending.client.sign_in(password=password)
            except PasswordHashInvalidError:
                pending.auth_attempt_in_progress = False
                await self._record_bad_attempt(pending)
                raise AuthenticationError("رمز دومرحله‌ای اشتباه است.")
            except FloodWaitError as exc:
                pending.auth_attempt_in_progress = False
                raise AuthenticationError(
                    f"تلگرام ورود را موقتاً محدود کرده است. حدود {exc.seconds} ثانیه صبر کن."
                ) from exc
            except AuthenticationError:
                raise
            except Exception as exc:
                LOGGER.warning("Telegram 2FA verification failed (%s)", type(exc).__name__)
                await self._record_bad_attempt(pending)
                raise AuthenticationError("تأیید رمز دومرحله‌ای انجام نشد.") from exc
            pending.stage = "finishing"
            await self._finish_login(pending)
            return "completed"

    async def browser_state(self, browser_token: str) -> str | None:
        """Return only the current UI step for an already exchanged browser cookie."""
        pending = await self._get_pending_for_browser(browser_token)
        if not pending:
            return None
        return pending.stage if pending.stage in {"code", "password", "finishing"} else None

    async def retry_finalize(self, browser_token: str) -> None:
        pending = await self._get_pending_for_browser(browser_token)
        if not pending or pending.stage != "finishing":
            raise AuthenticationError("درخواست ورود برای تکمیل نهایی فعال نیست.")
        async with pending.operation_lock:
            async with self._lock:
                if self._pending.get(pending.challenge_id) is not pending:
                    raise AuthenticationError("درخواست ورود دیگر فعال نیست.")
                if pending.stage != "finishing":
                    raise AuthenticationError("این درخواست دیگر در انتظار تکمیل نهایی نیست.")
            await self._finish_login(pending)

    async def _get_pending_for_browser(self, browser_token: str) -> PendingLogin | None:
        if not browser_token or len(browser_token) > 256:
            return None
        row = await self.database.get_challenge_by_browser_hash(token_hash(browser_token))
        if not row:
            return None
        async with self._lock:
            pending = self._pending.get(str(row["id"]))
        if pending and pending.expires_at > time.time():
            return pending
        return None

    async def _record_bad_attempt(self, pending: PendingLogin) -> None:
        count = await self.database.increment_challenge_attempt(
            pending.challenge_id, self.settings.auth_max_attempts
        )
        if count >= self.settings.auth_max_attempts:
            await self._discard_pending(pending, "failed")
            raise AuthenticationError("تعداد تلاش‌های ناموفق بیش از حد مجاز شد. از ربات لینک تازه بگیر.")

    async def _finish_login(self, pending: PendingLogin) -> None:
        # Persist a recoverable encrypted session before any further network operation.
        # The DB status remains revocation_pending until identity and final commit succeed.
        try:
            session_string = pending.client.session.save()
            ciphertext = self.cipher.encrypt(session_string, pending.user_id, pending.account_id)
            await self.database.store_auth_recovery_session(
                pending.user_id,
                pending.account_id,
                pending.expected_telegram_user_id,
                ciphertext,
                self.cipher.key_id,
            )
            pending.recovery_stored = True
            pending.recovery_ciphertext = ciphertext
        except Exception as exc:
            remote_logout_confirmed = await self._discard_pending(pending, "failed")
            LOGGER.error("Could not store an authenticated recovery session (%s)", type(exc).__name__)
            message = "ورود تلگرام انجام شد، اما ذخیره‌سازی امن سشن موقت شکست خورد."
            if not remote_logout_confirmed:
                message += " خروج از سمت تلگرام تأیید نشد؛ فوراً از Settings → Devices سشن تازه را لغو کن."
            raise AuthenticationError(message) from exc

        try:
            me = await pending.client.get_me()
        except Exception as exc:
            # Keep the encrypted recovery session and allow this browser flow to retry.
            LOGGER.warning("Authenticated Telegram identity lookup failed (%s)", type(exc).__name__)
            raise AuthenticationError(
                "ورود انجام شده، اما تأیید نهایی حساب موقتاً با مشکل شبکه روبه‌رو شد. همین فرم را دوباره ارسال کن."
            ) from exc

        if me is None or int(me.id) != pending.expected_telegram_user_id:
            remote_logout_confirmed = await self._discard_pending(pending, "failed")
            message = "حساب واردشده با هویت تلگرامی درخواست‌دهنده مطابقت ندارد. ورود رد شد."
            if not remote_logout_confirmed:
                message += " سشن برای لغو مجدد نگه داشته شد؛ در صورت نیاز از Settings → Devices آن را دستی لغو کن."
            raise AuthenticationError(message)

        # Promote exactly the envelope already persisted as the recovery session.
        ciphertext = pending.recovery_ciphertext
        if not ciphertext:
            raise AuthenticationError("سشن رمزنگاری‌شدهٔ بازیابی در دسترس نیست؛ ورود را دوباره آغاز کن.")
        try:
            await self.database.complete_authentication(
                pending.user_id,
                pending.account_id,
                pending.challenge_id,
                int(me.id),
                ciphertext,
                self.cipher.key_id,
            )
        except Exception as exc:
            remote_logout_confirmed = await self._discard_pending(pending, "failed")
            LOGGER.error("Could not finalize an authenticated Telegram session (%s)", type(exc).__name__)
            message = "ورود تلگرام انجام شد، اما نهایی‌سازی امن سشن شکست خورد؛ اتصال فعال نشد."
            if not remote_logout_confirmed:
                message += " سشن برای لغو مجدد نگه داشته شد؛ فوراً وضعیت Devices تلگرام را بررسی کن."
            raise AuthenticationError(message) from exc

        pending.stage = "completed"
        self.clients.add(pending.account_id, pending.client)
        async with self._lock:
            self._pending.pop(pending.challenge_id, None)
        if pending.chat_id is not None and pending.message_id is not None:
            try:
                await self.bot.delete_message(pending.chat_id, pending.message_id)
            except Exception:
                LOGGER.debug("Could not delete the consumed login-link message")
        if pending.chat_id is not None:
            try:
                await self.bot.send_message(
                    pending.chat_id,
                    "✅ حساب تلگرام با موفقیت متصل شد.\n\nحالا /start را بزن و سرویس Last Name را از منوی اصلی فعال کن.",
                )
            except Exception:
                LOGGER.warning("Could not send post-authentication confirmation")

    async def cancel_for_user(self, user_id: int) -> None:
        async with self._lock:
            pending_items = [item for item in self._pending.values() if item.user_id == user_id]
        for pending in pending_items:
            async with pending.operation_lock:
                async with self._lock:
                    still_active = self._pending.get(pending.challenge_id) is pending
                if still_active:
                    await self._discard_pending(pending, "cancelled")

    async def cleanup_expired(self) -> None:
        now = time.time()
        async with self._lock:
            expired = [p for p in self._pending.values() if p.expires_at <= now]
        for pending in expired:
            async with pending.operation_lock:
                async with self._lock:
                    still_active = self._pending.get(pending.challenge_id) is pending
                if still_active and pending.expires_at <= time.time():
                    await self._discard_pending(pending, "expired")

    async def shutdown(self) -> None:
        """Cancel in-memory login flows without abandoning a possibly authorized session."""
        async with self._lock:
            pending_items = list(self._pending.values())
        for pending in pending_items:
            try:
                async with pending.operation_lock:
                    async with self._lock:
                        still_active = self._pending.get(pending.challenge_id) is pending
                    if still_active:
                        await asyncio.shield(self._discard_pending(pending, "cancelled"))
            except Exception as exc:
                LOGGER.error(
                    "Could not safely close an interrupted login flow (%s)", type(exc).__name__
                )

    async def _discard(self, challenge_id: str, user_id: int, account_id: str, client: TelegramClient) -> None:
        try:
            if challenge_id:
                await self.database.cancel_challenge(challenge_id, "failed")
            await self.database.delete_pending_account(user_id, account_id)
        finally:
            await self.clients.close_temporary(client)

    async def _discard_pending(self, pending: PendingLogin, status: str) -> bool:
        """Dispose a flow and retain a recoverable encrypted session if sign-in may have succeeded."""
        if pending.stage == "completed":
            return True

        remote_logout_confirmed = True
        session_may_be_authorized = (
            pending.recovery_stored
            or pending.auth_attempt_in_progress
            or pending.stage == "finishing"
        )

        if session_may_be_authorized:
            try:
                authorized = await pending.client.is_user_authorized()
            except Exception as exc:
                authorized = None
                remote_logout_confirmed = False
                LOGGER.warning(
                    "Could not inspect authorization state during cleanup (%s)", type(exc).__name__
                )

            if authorized is True and not pending.recovery_stored:
                try:
                    session_string = pending.client.session.save()
                    ciphertext = self.cipher.encrypt(
                        session_string, pending.user_id, pending.account_id
                    )
                    await self.database.store_auth_recovery_session(
                        pending.user_id,
                        pending.account_id,
                        pending.expected_telegram_user_id,
                        ciphertext,
                        self.cipher.key_id,
                    )
                    pending.recovery_stored = True
                    pending.recovery_ciphertext = ciphertext
                except Exception as exc:
                    LOGGER.error(
                        "Could not persist a recovery session during cleanup (%s)", type(exc).__name__
                    )

            if authorized is True:
                try:
                    result = await pending.client.log_out()
                    remote_logout_confirmed = result is not False
                except Exception as exc:
                    remote_logout_confirmed = False
                    LOGGER.warning(
                        "Could not confirm remote logout for an interrupted session (%s)",
                        type(exc).__name__,
                    )
            elif authorized is False:
                remote_logout_confirmed = True

        async with self._lock:
            self._pending.pop(pending.challenge_id, None)
        try:
            await self.database.cancel_challenge(pending.challenge_id, status)
            if pending.recovery_stored:
                if remote_logout_confirmed:
                    await self.database.mark_account_revoked(pending.user_id, pending.account_id)
                else:
                    await self.database.mark_revocation_pending(pending.user_id, pending.account_id)
            elif session_may_be_authorized and not remote_logout_confirmed:
                # No encrypted recovery envelope could be saved. Keep the account blocked so
                # the owner can manually revoke the session in Telegram Settings → Devices.
                await self.database.mark_revocation_pending(pending.user_id, pending.account_id)
            else:
                await self.database.delete_pending_account(pending.user_id, pending.account_id)
        finally:
            await self.clients.close_temporary(pending.client)
            if pending.chat_id is not None and pending.message_id is not None:
                try:
                    await self.bot.delete_message(pending.chat_id, pending.message_id)
                except Exception:
                    pass
        return remote_logout_confirmed
