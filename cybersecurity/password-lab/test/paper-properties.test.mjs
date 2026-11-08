import assert from "node:assert/strict";
import test from "node:test";
import { measure, transform } from "../formulas.mjs";

const examples = [
  {
    name: "original paper example",
    input: "Alp0$N@tL1ght",
    expected: "Alp0%N#tl1ght",
    policy: { case: { 9: 0 }, symbols: { 5: "%", 7: "#" } },
    changedPositions: [5, 7, 9],
  },
  {
    name: "second synthetic example",
    input: "cedar!Bridge8",
    expected: "Cedar@Bridge8",
    policy: { case: { 1: 1 }, symbols: { 6: "@" } },
    changedPositions: [1, 6],
  },
];

for (const example of examples) {
  test(`${example.name}: policy, preservation, and idempotence`, () => {
    const result = measure(example.input, example.policy);

    assert.equal(result.output, example.expected);
    assert.equal(result.gate, "FAIL");
    assert.equal(result.mismatches, example.changedPositions.length);
    assert.equal(result.compliantOutput, true);
    assert.equal(result.output.length, example.input.length);
    assert.equal(transform(result.output, example.policy), result.output);

    const changedPositions = [...example.input]
      .flatMap((character, index) =>
        character === result.output[index] ? [] : [index + 1],
      );
    assert.deepEqual(changedPositions, example.changedPositions);
  });
}
