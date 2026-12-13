import { TelegramClient } from "@mtcute/node";
import { createInterface } from "node:readline/promises";
import { stdin, stdout } from "node:process";

const rl = createInterface({ input: stdin, output: stdout });

function askHidden(label) {
  return new Promise((resolve) => {
    stdout.write(label);
    stdin.setRawMode?.(true);
    let value = "";
    const onData = (chunk) => {
      const char = chunk.toString();
      if (char === "\r" || char === "\n") {
        stdin.off("data", onData);
        stdin.setRawMode?.(false);
        stdout.write("\n");
        resolve(value);
      } else if (char === "\u0003") {
        process.exit(130);
      } else if (char === "\u007f") {
        value = value.slice(0, -1);
      } else {
        value += char;
      }
    };
    stdin.on("data", onData);
  });
}

let client;
try {
  const apiIdText = process.env.API_ID || await rl.question("Telegram API ID: ");
  const apiHash = process.env.API_HASH || await rl.question("Telegram API Hash: ");
  const apiId = Number(apiIdText);

  if (!Number.isSafeInteger(apiId) || apiId <= 0 || !/^[a-f0-9]{32}$/i.test(apiHash)) {
    throw new Error("Invalid API_ID or API_HASH format.");
  }

  client = new TelegramClient({
    apiId,
    apiHash,
    storage: ":memory:",
    logLevel: 1
  });

  await client.start({
    phone: () => rl.question("Phone number (international format): "),
    code: () => askHidden("Telegram login code: "),
    password: () => askHidden("Telegram 2FA password (if enabled): ")
  });

  const session = await client.exportSession();
  console.log("\nLogin successful. Copy this session into Cloudflare Secret TELEGRAM_SESSION:");
  console.log("\n" + session + "\n");
  console.warn("SECURITY: This session grants access to your Telegram account. Never commit or share it.");
} catch (error) {
  console.error("Authentication failed:", error?.message ?? error);
  process.exitCode = 1;
} finally {
  await client?.disconnect().catch(() => {});
  rl.close();
}
