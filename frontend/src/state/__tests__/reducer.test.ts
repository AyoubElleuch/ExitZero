import { describe, expect, it } from "vitest";
import golden from "../../../../tests/fixtures/reducer_golden.json";
import { foldEvents } from "../reducer";
import type { RunEnvelope } from "../types";

describe("Python <-> TypeScript reducer golden parity", () => {
  it("folds all 199 golden events to byte-identical RunState", () => {
    const result = foldEvents(golden.events as unknown as RunEnvelope[]);
    expect(result).toEqual(golden.expected);
  });
});
