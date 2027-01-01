import { expect, it, vi } from "vitest";
import { scoresDiffer } from "../RunDiffModal";

vi.mock("../../state/store", () => ({ useHudStore: vi.fn() }));

it("includes partial check differences even when both solutions failed", () => {
  expect(scoresDiffer({ outcome_diff: "both_fail", checks_delta: -2 })).toBe(true);
  expect(scoresDiffer({ outcome_diff: "both_fail", checks_delta: 0 })).toBe(false);
  expect(scoresDiffer({ outcome_diff: "only_a", checks_delta: 0 })).toBe(true);
});
