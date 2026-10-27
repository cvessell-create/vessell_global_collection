import {
  randomBytes,
  scryptSync,
  timingSafeEqual,
} from "node:crypto";
import { evaluateProposedMfaGate } from "./authentication-gate.mjs";
import { TotpReplayGuard } from "./totp.mjs";

const CHALLENGE_TTL_MS = 120_000;
const SESSION_TTL_MS = 300_000;
const MAX_ACTIVE_RECORDS = 10_000;
const SCRYPT_OPTIONS = Object.freeze({
  N: 2 ** 14,
  r: 8,
  p: 1,
  maxmem: 64 * 1024 * 1024,
});
const DUMMY_SALT = randomBytes(16);
const DUMMY_HASH = scryptSync("non-account-dummy-password", DUMMY_SALT, 32, SCRYPT_OPTIONS);

function validateNow(now) {
  if (!Number.isSafeInteger(now) || now < 0
      || now > Number.MAX_SAFE_INTEGER - SESSION_TTL_MS) {
    throw new Error("now must be a safe non-negative millisecond timestamp");
  }
  return now;
}

function validIdentifier(value) {
  return typeof value === "string" && /^[0-9a-f]{64}$/.test(value);
}

function passwordBytes(password) {
  if (typeof password !== "string" || password.length < 1 || password.length > 128) {
    throw new Error("Synthetic password must contain 1..128 characters");
  }
  return Buffer.from(password, "utf8");
}

function passwordHash(password, salt) {
  return scryptSync(password, salt, 32, SCRYPT_OPTIONS);
}

function safeEqual(left, right) {
  return left.length === right.length && timingSafeEqual(left, right);
}

export class VessellAuthOrchestrator {
  #users = new Map();
  #challenges = new Map();
  #sessions = new Map();

  registerSyntheticUser(username, password, totpSecret) {
    if (typeof username !== "string" || username.length < 1 || username.length > 128) {
      throw new Error("Synthetic username must contain 1..128 characters");
    }
    const passwordInput = passwordBytes(password);
    if (!(totpSecret instanceof Uint8Array) || totpSecret.byteLength === 0) {
      throw new Error("Synthetic TOTP secret must be a non-empty byte array");
    }
    if (this.#users.has(username)) {
      throw new Error("Synthetic user already exists");
    }

    const salt = randomBytes(16);
    this.#users.set(username, {
      salt,
      passwordHash: passwordHash(passwordInput, salt),
      totp: new TotpReplayGuard(totpSecret),
    });
  }

  beginLogin(username, password, now = Date.now()) {
    validateNow(now);
    const passwordInput = passwordBytes(password);
    if (typeof username !== "string" || username.length < 1 || username.length > 128) {
      return { status: "DENIED" };
    }

    this.#removeExpired(now);
    const user = this.#users.get(username);
    const salt = user?.salt ?? DUMMY_SALT;
    const expected = user?.passwordHash ?? DUMMY_HASH;
    const candidateHash = passwordHash(passwordInput, salt);
    const validPassword = safeEqual(candidateHash, expected);
    if (!user || !validPassword) return { status: "DENIED" };
    if (this.#challenges.size >= MAX_ACTIVE_RECORDS) {
      return { status: "CAPACITY_LIMIT" };
    }

    const challengeId = randomBytes(32).toString("hex");
    this.#challenges.set(challengeId, {
      username,
      createdAt: now,
      expiresAt: now + CHALLENGE_TTL_MS,
    });
    return { status: "MFA_REQUIRED", challengeId };
  }

  completeLogin(challengeId, code, now = Date.now()) {
    validateNow(now);
    if (!validIdentifier(challengeId)) return { status: "DENIED" };
    const challenge = this.#challenges.get(challengeId);
    if (!challenge) return { status: "DENIED" };

    this.#challenges.delete(challengeId);
    const withinValidity = now >= challenge.createdAt && now <= challenge.expiresAt;
    if (!withinValidity) return { status: "DENIED" };

    const user = this.#users.get(challenge.username);
    if (!user) return { status: "DENIED" };
    const factor = user.totp.verify(code, Math.floor(now / 1000), { window: 1 });
    const gate = evaluateProposedMfaGate({
      primaryCredentialValid: true,
      secondFactorValid: factor.accepted,
      challengeWithinValidity: withinValidity,
      replayAndBindingValid: factor.accepted && factor.matchedCounter !== null,
    });
    if (!gate.gatePass) return { status: "DENIED" };
    if (this.#sessions.size >= MAX_ACTIVE_RECORDS) {
      return { status: "CAPACITY_LIMIT" };
    }

    const sessionToken = randomBytes(32).toString("hex");
    this.#sessions.set(sessionToken, {
      username: challenge.username,
      createdAt: now,
      expiresAt: now + SESSION_TTL_MS,
    });
    return { status: "AUTHENTICATED", sessionToken, gate };
  }

  verifySession(sessionToken, now = Date.now()) {
    validateNow(now);
    if (!validIdentifier(sessionToken)) return false;
    const session = this.#sessions.get(sessionToken);
    if (!session) return false;
    if (now < session.createdAt || now > session.expiresAt) {
      this.#sessions.delete(sessionToken);
      return false;
    }
    return true;
  }

  logout(sessionToken) {
    if (!validIdentifier(sessionToken)) return false;
    return this.#sessions.delete(sessionToken);
  }

  #removeExpired(now) {
    for (const [id, challenge] of this.#challenges) {
      if (now > challenge.expiresAt) this.#challenges.delete(id);
    }
    for (const [token, session] of this.#sessions) {
      if (now > session.expiresAt) this.#sessions.delete(token);
    }
  }
}
