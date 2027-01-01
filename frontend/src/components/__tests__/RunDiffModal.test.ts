import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import { pickPairForPack, RevisionNotice, scoresDiffer } from "../RunDiffModal";

vi.mock("../../state/store", () => ({ useHudStore: vi.fn() }));

it("includes partial check differences even when both solutions failed", () => {
  expect(scoresDiffer({ outcome_diff: "both_fail", checks_delta: -2 })).toBe(true);
  expect(scoresDiffer({ outcome_diff: "both_fail", checks_delta: 0 })).toBe(false);
  expect(scoresDiffer({ outcome_diff: "only_a", checks_delta: 0 })).toBe(true);
});

it("prefers the same test revision, then a different model", () => {
  const run = { pack_id: "hard-72", is_active: false, executor_model: "m", pack_hash: "v2" };
  const runs = [
    { ...run, run_id: "latest" },
    { ...run, run_id: "older", pack_hash: "v1", executor_model: "other" },
    { ...run, run_id: "repeat" },
  ];
  expect(pickPairForPack(runs, run.pack_id)).toEqual(["latest", "repeat"]);
  runs.push({ ...run, run_id: "peer", executor_model: "other" });
  expect(pickPairForPack(runs, run.pack_id)).toEqual(["latest", "peer"]);
});

it("distinguishes changed tests from unavailable revision data", () => {
  const render = (matches: boolean | null) =>
    renderToStaticMarkup(React.createElement(RevisionNotice, { matches }));
  expect(render(true)).toBe("");
  expect(render(false)).toContain("Different pack revisions");
  expect(render(null)).toContain("Pack revision unknown");
});
