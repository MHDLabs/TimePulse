"""Temporary same-origin browser authentication endpoints."""

from __future__ import annotations

import base64
import hashlib
import logging
from urllib.parse import urlsplit

from aiohttp import web

from timepulse.auth_service import AuthenticationError, AuthenticationService
from timepulse.config import Settings

LOGGER = logging.getLogger(__name__)
COOKIE_NAME = "__Host-timepulse"


def _browser_state_after_code(auth_state: str) -> str:
    """Translate AuthenticationService states to the browser UI state vocabulary."""
    return "password" if auth_state == "password_required" else auth_state

AUTH_HTML = r'''<!doctype html>
<html lang="fa" dir="rtl">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="referrer" content="no-referrer"><title>ورود امن TimePulse</title>
<style>
:root{color-scheme:dark;background:#090b0d;color:#e8edf0;font-family:system-ui,sans-serif}
*{box-sizing:border-box}body{margin:0;min-height:100vh;display:grid;place-items:center;padding:20px}
main{width:min(100%,440px);background:#111619;border:1px solid #273238;border-radius:20px;padding:28px;box-shadow:0 20px 60px #0007}
h1{font-size:1.35rem;margin:0 0 8px}p{color:#aab7bd;line-height:1.9;margin:8px 0 20px}
label{display:block;margin:16px 0 8px;font-weight:600}input{width:100%;padding:14px;border:1px solid #3a484f;border-radius:12px;background:#0b1012;color:#fff;font-size:1.1rem}
button{width:100%;border:0;border-radius:12px;padding:14px;margin-top:16px;background:#49f58a;color:#06100a;font-weight:800;font-size:1rem;cursor:pointer}
button:disabled{opacity:.55;cursor:wait}.muted{font-size:.85rem;color:#84939a}.error{color:#ff8b8b}.success{color:#49f58a}.hidden{display:none}
</style></head>
<body><main>
<h1>⏰ ورود امن به TimePulse</h1>
<p id="intro">این صفحه فقط برای تکمیل ورود به حساب تلگرام استفاده می‌شود. کد ورود و رمز دومرحله‌ای را فقط در همین صفحه وارد کن.</p>
<div id="status" role="status" aria-live="polite">در حال بررسی لینک امن…</div>
<form id="code-form" class="hidden">
<label for="code">کد ورود تلگرام</label><input id="code" name="code" inputmode="numeric" autocomplete="one-time-code" maxlength="8" required>
<button type="submit">تأیید کد</button></form>
<form id="password-form" class="hidden">
<label for="password">رمز دومرحله‌ای تلگرام</label><input id="password" name="password" type="password" autocomplete="current-password" required>
<button type="submit">تأیید رمز</button></form>
<form id="resume-form" class="hidden"><button type="submit">ادامهٔ تأیید نهایی ورود</button></form>
<p class="muted">TimePulse هیچ‌وقت کد ورود یا رمز دومرحله‌ای را در چت تلگرام از تو نمی‌خواهد.</p>
</main>
<script>
const statusBox=document.getElementById('status');
const codeForm=document.getElementById('code-form');
const passwordForm=document.getElementById('password-form');
const resumeForm=document.getElementById('resume-form');
function show(message,kind=''){statusBox.textContent=message;statusBox.className=kind;}
function hideForms(){codeForm.classList.add('hidden');passwordForm.classList.add('hidden');resumeForm.classList.add('hidden');}
async function post(path,data={}){
 const response=await fetch(path,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const result=await response.json().catch(()=>({ok:false,message:'پاسخ سرور قابل‌خواندن نیست.'}));
 if(!response.ok||!result.ok)throw new Error(result.message||'درخواست انجام نشد.');
 return result;
}
function showState(state){
 hideForms();
 if(state==='code'){show('کد ورود را از تلگرام دریافت کن و در کادر زیر وارد کن.','success');codeForm.classList.remove('hidden');}
 else if(state==='password'){show('حساب تو رمز دومرحله‌ای دارد. رمز را فقط اینجا وارد کن.','success');passwordForm.classList.remove('hidden');}
 else if(state==='finishing'){show('ورود پذیرفته شده؛ برای تکمیل امن اتصال ادامه بده.','success');resumeForm.classList.remove('hidden');}
 else{show('لینک ورود نامعتبر یا منقضی شده است. از ربات یک لینک تازه بگیر.','error');}
}
(async()=>{
 const token=new URLSearchParams(location.hash.slice(1)).get('token');
 history.replaceState(null,'',location.pathname);
 try{if(token){await post('/api/auth/exchange',{token});}
  const state=await post('/api/auth/state');showState(state.state);}
 catch(error){show(error.message,'error');}
})();
codeForm.addEventListener('submit',async event=>{
 event.preventDefault();const button=codeForm.querySelector('button');const codeInput=document.getElementById('code');button.disabled=true;
 const code=codeInput.value;codeInput.value='';
 try{const result=await post('/api/auth/code',{code});
  if(result.state==='completed'){hideForms();show('حساب با موفقیت متصل شد. می‌توانی این صفحه را ببندی.','success');}
  else{showState(result.state);}}
 catch(error){show(error.message,'error');}finally{button.disabled=false;}
});
passwordForm.addEventListener('submit',async event=>{
 event.preventDefault();const button=passwordForm.querySelector('button');const passwordInput=document.getElementById('password');button.disabled=true;
 const password=passwordInput.value;passwordInput.value='';
 try{await post('/api/auth/password',{password});hideForms();show('حساب با موفقیت متصل شد. می‌توانی این صفحه را ببندی.','success');}
 catch(error){show(error.message,'error');}finally{button.disabled=false;}
});
resumeForm.addEventListener('submit',async event=>{
 event.preventDefault();const button=resumeForm.querySelector('button');button.disabled=true;
 try{await post('/api/auth/finalize');hideForms();show('حساب با موفقیت متصل شد. می‌توانی این صفحه را ببندی.','success');}
 catch(error){show(error.message,'error');}finally{button.disabled=false;}
});
</script></body></html>'''


class AuthWebServer:
    def __init__(self, settings: Settings, auth: AuthenticationService) -> None:
        self.settings = settings
        self.auth = auth
        self.runner: web.AppRunner | None = None
        self.site: web.TCPSite | None = None

    def create_app(self) -> web.Application:
        app = web.Application(client_max_size=4096, middlewares=[self._security_headers])
        app.router.add_get("/", self._health)
        app.router.add_get("/health", self._health)
        app.router.add_get("/auth", self._auth_page)
        app.router.add_post("/api/auth/exchange", self._exchange)
        app.router.add_post("/api/auth/state", self._state)
        app.router.add_post("/api/auth/code", self._submit_code)
        app.router.add_post("/api/auth/finalize", self._finalize)
        app.router.add_post("/api/auth/password", self._submit_password)
        return app

    @web.middleware
    async def _security_headers(self, request: web.Request, handler):
        try:
            response = await handler(request)
        except web.HTTPException as exc:
            response = exc
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        response.headers["Strict-Transport-Security"] = "max-age=31536000"
        response.headers["Cache-Control"] = "no-store, max-age=0"
        response.headers["Pragma"] = "no-cache"
        if request.path == "/auth":
            script = AUTH_HTML.split("<script>", 1)[1].split("</script>", 1)[0].encode("utf-8")
            script_hash = base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
            response.headers["Content-Security-Policy"] = (
                "default-src 'none'; "
                f"script-src 'sha256-{script_hash}'; "
                "style-src 'unsafe-inline'; connect-src 'self'; form-action 'self'; "
                "base-uri 'none'; object-src 'none'; frame-ancestors 'none'"
            )
        return response

    def _validate_public_request(self, request: web.Request, check_origin: bool = False) -> None:
        request_host = urlsplit(f"http://{request.host}").hostname
        if not request_host or request_host.lower() != self.settings.public_host:
            raise web.HTTPForbidden(text="Invalid host")
        # Bot-Hosting terminates HTTPS at its Edge and forwards this header to the app.
        if request.headers.get("X-Forwarded-Proto", "").lower() != "https":
            raise web.HTTPForbidden(text="HTTPS is required")
        if check_origin and request.headers.get("Origin", "").rstrip("/") != self.settings.public_base_url:
            raise web.HTTPForbidden(text="Invalid origin")

    async def _health(self, request: web.Request) -> web.Response:
        return web.json_response({"status": "ok", "service": "timepulse"})

    async def _auth_page(self, request: web.Request) -> web.Response:
        self._validate_public_request(request)
        return web.Response(text=AUTH_HTML, content_type="text/html", charset="utf-8")

    async def _read_json(self, request: web.Request) -> dict:
        self._validate_public_request(request, check_origin=True)
        if request.content_type != "application/json":
            raise web.HTTPUnsupportedMediaType(text="JSON required")
        try:
            data = await request.json()
        except Exception as exc:
            raise web.HTTPBadRequest(text="Invalid JSON") from exc
        if not isinstance(data, dict):
            raise web.HTTPBadRequest(text="Invalid JSON object")
        return data

    async def _exchange(self, request: web.Request) -> web.Response:
        data = await self._read_json(request)
        token = data.get("token")
        if not isinstance(token, str):
            raise web.HTTPBadRequest(text="Invalid token")
        browser_token = await self.auth.exchange_link(token)
        if not browser_token:
            return web.json_response(
                {"ok": False, "message": "لینک نامعتبر، مصرف‌شده یا منقضی شده است."}, status=400
            )
        response = web.json_response({"ok": True})
        response.set_cookie(
            COOKIE_NAME,
            browser_token,
            max_age=self.settings.auth_link_ttl,
            path="/",
            secure=True,
            httponly=True,
            samesite="Strict",
        )
        return response

    async def _browser_token(self, request: web.Request) -> str:
        self._validate_public_request(request, check_origin=True)
        token = request.cookies.get(COOKIE_NAME, "")
        if not token:
            raise web.HTTPUnauthorized(text="Authentication required")
        return token

    async def _state(self, request: web.Request) -> web.Response:
        await self._read_json(request)
        browser_token = await self._browser_token(request)
        state = await self.auth.browser_state(browser_token)
        if state is None:
            return web.json_response({"ok": False, "message": "درخواست ورود معتبر یا فعال نیست."}, status=401)
        return web.json_response({"ok": True, "state": state})

    async def _finalize(self, request: web.Request) -> web.Response:
        await self._read_json(request)
        browser_token = await self._browser_token(request)
        try:
            await self.auth.retry_finalize(browser_token)
        except AuthenticationError as exc:
            return web.json_response({"ok": False, "message": str(exc)}, status=400)
        response = web.json_response({"ok": True, "state": "completed"})
        response.del_cookie(
            COOKIE_NAME, path="/", secure=True, httponly=True, samesite="Strict"
        )
        return response

    async def _submit_code(self, request: web.Request) -> web.Response:
        data = await self._read_json(request)
        browser_token = await self._browser_token(request)
        code = data.get("code")
        if not isinstance(code, str):
            raise web.HTTPBadRequest(text="Invalid code")
        try:
            state, _ = await self.auth.submit_code(browser_token, code)
        except AuthenticationError as exc:
            return web.json_response({"ok": False, "message": str(exc)}, status=400)
        if state == "completed":
            response = web.json_response({"ok": True, "state": "completed"})
            response.del_cookie(
            COOKIE_NAME, path="/", secure=True, httponly=True, samesite="Strict"
        )
            return response
        return web.json_response({"ok": True, "state": _browser_state_after_code(state)})

    async def _submit_password(self, request: web.Request) -> web.Response:
        data = await self._read_json(request)
        browser_token = await self._browser_token(request)
        password = data.get("password")
        if not isinstance(password, str):
            raise web.HTTPBadRequest(text="Invalid password")
        try:
            await self.auth.submit_password(browser_token, password)
        except AuthenticationError as exc:
            return web.json_response({"ok": False, "message": str(exc)}, status=400)
        response = web.json_response({"ok": True, "state": "completed"})
        response.del_cookie(
            COOKIE_NAME, path="/", secure=True, httponly=True, samesite="Strict"
        )
        return response

    async def start(self) -> None:
        self.runner = web.AppRunner(self.create_app(), access_log=None)
        await self.runner.setup()
        self.site = web.TCPSite(self.runner, host="0.0.0.0", port=self.settings.server_port)
        await self.site.start()
        LOGGER.info("Temporary authentication HTTP server listening on port %s", self.settings.server_port)

    async def stop(self) -> None:
        if self.runner:
            await self.runner.cleanup()
            self.runner = None
            self.site = None
