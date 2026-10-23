const letter = (c) => /^[A-Za-z]$/.test(c);
const symbol = (c) => /^[!-/:-@[-`{-~]$/.test(c);

export function ascii(value, label = "input") {
  if (typeof value !== "string" || /[^\x00-\x7f]/.test(value)) throw new Error(`${label} must be ASCII; Unicode is not silently normalized`);
  return value;
}

export function validatePolicy(policy) {
  if (!policy || typeof policy !== "object" || Array.isArray(policy)
      || Object.keys(policy).some((key) => !["case", "symbols"].includes(key))) throw new Error("Policy requires case/symbols masks");
  for (const [name, validTarget] of [
    ["case", (v) => v === 0 || v === 1],
    ["symbols", (v) => typeof v === "string" && v.length === 1 && symbol(v)],
  ]) {
    const mask = policy[name] ?? {};
    if (typeof mask !== "object" || mask === null || Array.isArray(mask)) throw new Error(`Invalid ${name} mask`);
    for (const [key, value] of Object.entries(mask)) {
      if (!/^[1-9]\d*$/.test(key) || !Number.isSafeInteger(Number(key))
          || Number(key) > 128 || !validTarget(value)) {
        throw new Error(`Invalid ${name} mask entry at 1-based position ${key}`);
      }
    }
  }
  for (const position of Object.keys(policy.case ?? {})) {
    if (Object.hasOwn(policy.symbols ?? {}, position)) throw new Error("Letter and symbol masks must be disjoint");
  }
}

export function validateMasks(input, policy) {
  ascii(input);
  validatePolicy(policy);
  if (!applicable(input, policy)) throw new Error("Mask targets a missing character or wrong character class");
}

export function transform(input, policy) {
  validateMasks(input, policy);
  const result = input.split("");
  for (const [position, state] of Object.entries(policy.case ?? {})) {
    const i = Number(position) - 1;
    result[i] = state === 1 ? input[i].toUpperCase() : input[i].toLowerCase();
  }
  for (const [position, target] of Object.entries(policy.symbols ?? {})) result[Number(position) - 1] = target;
  return result.join("");
}

export function measure(input, policy) {
  const output = transform(input, policy);
  const mismatches = [...input].reduce((count, c, i) => count + Number(c !== output[i]), 0);
  return { output, mismatches, gate: mismatches === 0 ? "PASS" : "FAIL", compliantOutput: transform(output, policy) === output };
}

export function caseGate(currentBit, targetBit) {
  if (![0, 1].includes(currentBit) || ![0, 1].includes(targetBit)) throw new Error("Case bits must be 0 or 1");
  return 1 - (currentBit ^ targetBit);
}

export function applicable(input, policy) {
  for (const name of ["case", "symbols"]) {
    const mask = policy[name] ?? {};
    for (const position of Object.keys(mask)) {
      const c = input[Number(position) - 1];
      if (!c || !(name === "case" ? letter(c) : symbol(c))) return false;
    }
  }
  return true;
}
