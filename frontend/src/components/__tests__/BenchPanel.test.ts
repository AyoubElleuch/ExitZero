import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { BenchPanel } from "../BenchPanel";

const { state } = vi.hoisted(() => ({state: {
  selectedPack: "core-72", runsList: [], appConfig: null, benchData: {
    pack_id:"core-72", check_count:72, task_count:18,
    models:[{model:"custom::a", short_label:"Measured A", n_runs:1, median_checks_passed:72, median_checks_pct:100,
      median_tasks_verified:18, mean_cost_usd:0, median_wall_time_ms:180000, mean_first_pass_pct:83.3,
      median_tasks_per_min:6, median_stream_tps:null, median_aggregate_stream_tps:null, measured_calls:0,total_calls:20,
      median_recorded_run_output_tps:50, cohort_key:"known", comparable:true,
      comparison_config:{effort:"low",concurrency_cap:2,lane_count:18,max_output_tokens:4096}, task_pass_matrix:[], run_ids:[]}],
    configured_models:[
      {id:"custom::a",label:"Measured A",availability:"available",configured_runtime_effort:"off"},
      {id:"custom::b",label:"Offline B",availability:"offline"},
      {id:"custom::c",label:"Cancelled C",availability:"available",latest_run:{run_id:"run",status:"cancelled",checks_passed:36,check_count:72}},
      {id:"custom::d",label:"Diagnostic D",availability:"available",latest_run:{run_id:"diag",status:"diagnostic_only",checks_passed:72,check_count:72}},
      {id:"custom::e",label:"Unknown E",availability:"unknown"}],
  }
}}));
vi.mock("../../state/store", () => ({ useHudStore:(select:(value:unknown)=>unknown)=>select(state) }));
vi.mock("../ModelLogo", () => ({ ModelLogo:()=>null }));

describe("configured benchmark roster", () => {
  it("renders quality and measured coverage without scoring missing or cancelled rows", () => {
    const html = renderToStaticMarkup(React.createElement(BenchPanel));
    for (const label of ["Measured A","Offline B","Cancelled C","Diagnostic D","Unknown E"]) expect(html).toContain(label);
    for (const text of ["offline","cancelled","diagnostic_only","Not measured","not ranked","Requested low","83.3%","6.0 verified tasks/min","100.0%","Observed stream ≈—","0/20 measured"]) expect(html).toContain(text);
    expect(html).not.toContain("0/72");
  });
});
