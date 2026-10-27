import { createHmac, timingSafeEqual } from "node:crypto";

const ALGORITHMS = new Set(["sha1", "sha256", "sha512"]);
const MAX_UINT64 = (1n << 64n) - 1n;

function resolveOptions(options = {}) {
  if (!options || typeof options !== "object" || Array.isArray(options)) {
    throw new Error("TOTP options must be an object");
  }
  const allowedKeys = new Set(["algorithm", "digits", "period", "t0"]);
  if (Object.keys(options).some((key) => !allowedKeys.has(key))) {
    throw new Error("Unknown TOTP option");
  }

  const resolved = {
    algorithm: options.algorithm ?? "sha1",
    digits: options.digits ?? 6,
    period: options.period ?? 30,
    t0: options.t0 ?? 0,
  };
  if (!ALGORITHMS.has(resolved.algorithm)) {
    throw new Error("TOTP algorithm must be sha1, sha256, or sha512");
  }
  if (![6, 8].includes(resolved.digits)) {
    throw new Error("TOTP digits must be 6 or 8");
  }
  if (!Number.isSafeInteger(resolved.period) || resolved.period < 1 || resolved.period > 300) {
    throw new Error("TOTP period must be an integer from 1 to 300 seconds");
  }
  if (!Number.isSafeInteger(resolved.t0) || resolved.t0 < 0) {
    throw new Error("TOTP t0 must be a non-negative safe integer");
  }
  return resolved;
}

function resolveSecret(secret) {
  if (!(secret instanceof Uint8Array) || secret.byteLength === 0) {
    throw new Error("TOTP secret must be a non-empty byte array");
  }
  return Buffer.from(secret);
}

function counterAt(unixTimeSeconds, { period, t0 }) {
  if (!Number.isSafeInteger(unixTimeSeconds) || unixTimeSeconds < t0) {
    throw new Error("TOTP time must be a safe integer at or after t0");
  }
  const counter = (BigInt(unixTimeSeconds) - BigInt(t0)) / BigInt(period);
  if (counter < 0n || counter > MAX_UINT64) {
    throw new Error("TOTP counter is outside the unsigned 64-bit range");
  }
  return counter;
}

function codeAtCounter(secret, counter, { algorithm, digits }) {
  const message = Buffer.alloc(8);
  message.writeBigUInt64BE(counter);
  const digest = createHmac(algorithm, secret).update(message).digest();
  const offset = digest[digest.length - 1] & 0x0f;
  const binary = digest.readUInt32BE(offset) & 0x7fffffff;
  return String(binary % (10 ** digits)).padStart(digits, "0");
}

export function generateTotp(secretInput, unixTimeSeconds, options = {}) {
  const secret = resolveSecret(secretInput);
  const resolved = resolveOptions(options);
  return codeAtCounter(secret, counterAt(unixTimeSeconds, resolved), resolved);
}

export class TotpReplayGuard {
  #secret;
  #options;
  #lastAcceptedCounter = -1n;

  constructor(secret, options = {}) {
    this.#secret = resolveSecret(secret);
    this.#options = resolveOptions(options);
  }

  verify(code, unixTimeSeconds, verificationOptions = {}) {
    if (!verificationOptions || typeof verificationOptions !== "object"
        || Array.isArray(verificationOptions)
        || Object.keys(verificationOptions).some((key) => key !== "window")) {
      throw new Error("TOTP verification options must contain only window");
    }
    const { window = 0 } = verificationOptions;
    if (!Number.isInteger(window) || window < 0 || window > 2) {
      throw new Error("TOTP verification window must be an integer from 0 to 2");
    }
    if (typeof code !== "string"
        || !new RegExp(`^\\d{${this.#options.digits}}$`).test(code)) {
      return { status: "INVALID", accepted: false, matchedCounter: null };
    }

    const currentCounter = counterAt(unixTimeSeconds, this.#options);
    const matchingCounters = [];
    const submitted = Buffer.from(code, "ascii");
    const lower = currentCounter > BigInt(window)
      ? currentCounter - BigInt(window)
      : 0n;
    const proposedUpper = currentCounter + BigInt(window);
    const upper = proposedUpper > MAX_UINT64 ? MAX_UINT64 : proposedUpper;

    for (let counter = lower; counter <= upper; counter += 1n) {
      const expected = Buffer.from(
        codeAtCounter(this.#secret, counter, this.#options),
        "ascii",
      );
      if (timingSafeEqual(expected, submitted)) matchingCounters.push(counter);
    }

    const unusedCounters = matchingCounters
      .filter((counter) => counter > this.#lastAcceptedCounter)
      .sort((a, b) => {
        const distanceA = a > currentCounter ? a - currentCounter : currentCounter - a;
        const distanceB = b > currentCounter ? b - currentCounter : currentCounter - b;
        return distanceA < distanceB
          ? -1
          : distanceA > distanceB
            ? 1
            : a < b
              ? -1
              : a > b
                ? 1
                : 0;
      });
    if (!unusedCounters.length) {
      return {
        status: matchingCounters.length ? "REPLAY" : "INVALID",
        accepted: false,
        matchedCounter: null,
      };
    }

    const matchedCounter = unusedCounters[0];
    this.#lastAcceptedCounter = matchedCounter;
    return {
      status: "ACCEPTED",
      accepted: true,
      matchedCounter: Number(matchedCounter),
    };
  }
}
