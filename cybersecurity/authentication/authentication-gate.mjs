const REQUIRED_CHECKS = Object.freeze([
  "primaryCredentialValid",
  "secondFactorValid",
  "challengeWithinValidity",
  "replayValid",
  "challengeStateValid",
]);

export function evaluateProposedMfaGate(checks) {
  if (!checks || typeof checks !== "object" || Array.isArray(checks)) {
    throw new Error("MFA gate checks must be an object");
  }
  const keys = Object.keys(checks);
  if (keys.length !== REQUIRED_CHECKS.length
      || REQUIRED_CHECKS.some((key) => !Object.hasOwn(checks, key))) {
    throw new Error(`MFA gate requires exactly: ${REQUIRED_CHECKS.join(", ")}`);
  }
  for (const key of REQUIRED_CHECKS) {
    if (typeof checks[key] !== "boolean") {
      throw new Error(`MFA gate check ${key} must be boolean`);
    }
  }

  return {
    model: "proposed-PFVRC",
    gatePass: REQUIRED_CHECKS.every((key) => checks[key]),
    checks: Object.fromEntries(REQUIRED_CHECKS.map((key) => [key, checks[key]])),
  };
}
