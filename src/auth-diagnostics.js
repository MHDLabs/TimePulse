const MAX_MESSAGE_LENGTH = 240;

function safeIdentifier(value) {
  if (value === undefined || value === null) return undefined;
  const text = String(value).trim();
  return /^[A-Za-z0-9_.:-]{1,80}$/.test(text) ? text : undefined;
}

function safeMessage(value, sensitiveValues) {
  if (value === undefined || value === null) return undefined;

  let message = String(value);

  for (const value of sensitiveValues) {
    const secret = String(value ?? "").trim();
    if (secret.length >= 3) {
      message = message.split(secret).join("[redacted]");
    }
  }

  return message
    .replace(/\+?\d[\d\s().-]{5,}\d/g, "[redacted-number]")
    .replace(/\b[a-f0-9]{32}\b/gi, "[redacted-secret]")
    .replace(/(api[_ -]?hash|session|phone[_ -]?code|password)\s*[:=]\s*("[^"]*"|'[^']*'|[^\s,;]+)/gi, "$1=[redacted]")
    .replace(/\s+/g, " ")
    .trim()
    .slice(0, MAX_MESSAGE_LENGTH);
}

/**
 * Build a structured diagnostic without serializing the original Error object.
 * Never include request payloads, phone numbers, login codes, passwords, API hashes,
 * Telegram sessions, stack traces, or arbitrary nested properties.
 */
export function createAuthDiagnostic(stage, error, sensitiveValues = []) {
  const diagnostic = {
    event: "telegram_auth_failure",
    stage: safeIdentifier(stage) ?? "unknown",
    error_name: safeIdentifier(error?.name ?? error?.constructor?.name) ?? "UnknownError",
    error_code: safeIdentifier(error?.code),
    telegram_error: /^[A-Z][A-Z0-9_]{1,79}$/.test(String(error?.errorMessage ?? ""))
      ? String(error.errorMessage)
      : undefined,
    message: safeMessage(error?.message ?? error?.errorMessage, sensitiveValues),
    cause_name: safeIdentifier(error?.cause?.name),
    cause_message: safeMessage(error?.cause?.message, sensitiveValues)
  };

  return Object.fromEntries(
    Object.entries(diagnostic).filter(([, value]) => value !== undefined)
  );
}
