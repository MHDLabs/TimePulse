import test from "node:test";
import assert from "node:assert/strict";
import { createAuthDiagnostic } from "../src/auth-diagnostics.js";

test("auth diagnostics retain useful error details without exposing login secrets", () => {
  const phone = "+15551234567";
  const apiHash = "0123456789abcdef0123456789abcdef";
  const session = "mtcute-private-session-value";

  const diagnostic = createAuthDiagnostic("send_code", {
    name: "MtRpcError",
    code: 401,
    errorMessage: "API_HASH_INVALID",
    message: "Request failed for " + phone + " using hash " + apiHash + " and session " + session,
    cause: {
      name: "NetworkError",
      message: "WebSocket connection failed for " + phone
    },
    stack: "sensitive stack data"
  }, [phone, apiHash, session]);

  assert.equal(diagnostic.event, "telegram_auth_failure");
  assert.equal(diagnostic.stage, "send_code");
  assert.equal(diagnostic.error_name, "MtRpcError");
  assert.equal(diagnostic.error_code, "401");
  assert.equal(diagnostic.telegram_error, "API_HASH_INVALID");
  assert.equal(diagnostic.cause_name, "NetworkError");

  const serialized = JSON.stringify(diagnostic);
  assert.doesNotMatch(serialized, /15551234567/);
  assert.doesNotMatch(serialized, /0123456789abcdef0123456789abcdef/i);
  assert.doesNotMatch(serialized, /mtcute-private-session-value/);
  assert.doesNotMatch(serialized, /sensitive stack data/);
  assert.match(serialized, /WebSocket connection failed/);
});

test("auth diagnostic messages are bounded and sanitize embedded phone numbers", () => {
  const diagnostic = createAuthDiagnostic("send_code", {
    name: "Error",
    message: "Connection failed for +989123456789. " + "x".repeat(500)
  });

  assert.match(diagnostic.message, /\[redacted-number\]/);
  assert.ok(diagnostic.message.length <= 240);
});
