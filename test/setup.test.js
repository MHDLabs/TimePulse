import test from "node:test";
import assert from "node:assert/strict";
import { getSetupState, renderSetupPage } from "../src/setup-page.js";

const validApi = {
  API_ID: "123456",
  API_HASH: "0123456789abcdef0123456789abcdef"
};

test("shows exact missing API secret names", () => {
  assert.deepEqual(getSetupState({}), {
    status: "missing",
    missing: ["API_ID", "API_HASH"]
  });

  assert.deepEqual(getSetupState({ API_ID: "123456" }), {
    status: "missing",
    missing: ["API_HASH"]
  });
});

test("rejects malformed API credentials", () => {
  assert.deepEqual(getSetupState({
    API_ID: "not-a-number",
    API_HASH: "short"
  }), {
    status: "invalid",
    invalid: ["API_ID", "API_HASH"]
  });
});

test("requests a session only after both API secrets have valid formats", () => {
  assert.deepEqual(getSetupState(validApi), { status: "needs-session" });
});

test("recognizes a configured session", () => {
  assert.deepEqual(getSetupState({
    ...validApi,
    TELEGRAM_SESSION: "mtcute-session-placeholder"
  }), { status: "configured" });
});

test("missing-secret page includes official Telegram portal and copy controls", () => {
  const page = renderSetupPage(getSetupState({}));
  assert.match(page, /https:\/\/my\.telegram\.org\/apps/);
  assert.match(page, /data-copy="API_ID"/);
  assert.match(page, /data-copy="API_HASH"/);
  assert.match(page, /Settings → Variables and Secrets/);
});

test("login page contains phone, code, and two-step password forms", () => {
  const page = renderSetupPage({ status: "needs-session" });
  assert.match(page, /id="phone"/);
  assert.match(page, /id="code"/);
  assert.match(page, /id="password"/);
  assert.match(page, /data-copy="TELEGRAM_SESSION"/);
  assert.ok(page.includes("/auth"));
});

test("healthy page is minimal and does not render login inputs", () => {
  const page = renderSetupPage({ status: "active" });
  assert.match(page, /TIMEPULSE \/ HEALTHY/);
  assert.match(page, /همه‌چیز آماده است/);
  assert.doesNotMatch(page, /id="phone"/);
  assert.doesNotMatch(page, /id="password"/);
});

test("shows the missing WebAssembly resource setup instructions", () => {
  const page = renderSetupPage({ status: "wasm-missing" });
  assert.match(page, /MTCUTE_WASM/);
  assert.match(page, /mtcute-simd\\.wasm/);
  assert.match(page, /Resources/);
});
