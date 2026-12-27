# Optional native Go / TypeScript packs

`go-24` and `typescript-24` each contain six self-contained engineering tasks
with four independent checks per task. They benchmark behavioral correctness,
error handling and deterministic edge cases, not real project knowledge.
Go uses the standard library only; TypeScript is compiled in strict mode with
no added dependencies and graded by Node's native test runner.

## Trusted worker prerequisites

Native execution is **disabled by default**. It is not a fallback to the
existing Python process-group sandbox. Configure a non-root dedicated Linux
worker with functioning Bubblewrap user/PID/network namespaces (including
`--disable-userns` and bounded tmpfs support), `prlimit`, trusted OS runtime
libraries, and the following pinned versions:
- Go 1.26.8, set `EXITZERO_GO_ROOT` to its root (default `/usr/lib/go-1.26`);
- Node v22.22.1, set `EXITZERO_NODE` to its executable (default `/usr/bin/node`);
- TypeScript 5.9.3, set `EXITZERO_TYPESCRIPT_ROOT` to the unpacked compiler
  distribution containing `lib/tsc.js`. Its tarball integrity is pinned in the
  existing frontend package-lock.json.

The worker operator is a trust boundary: these environment paths select code
that will run inside the sandbox. Never accept toolchain paths from a model,
pack, or unauthenticated API caller; provision operator-owned, immutable
directories and trusted binaries rather than user-writable shared paths.
Use distribution-verified binaries/installations, and verify TypeScript against
the lockfile integrity when provisioning. The benchmark never downloads
toolchains or dependencies at runtime. Toolchains must stay immutable during
qualification and model runs. Then set:

```sh
export EXITZERO_NATIVE_RUNNER=bwrap
export EXITZERO_GO_ROOT=/usr/lib/go-1.26
export EXITZERO_NODE=/usr/bin/node
export EXITZERO_TYPESCRIPT_ROOT=/path/to/verified/typescript
python -m backend.cli verify-pack go-24
python -m backend.cli verify-pack typescript-24
python -m pytest -q tests/test_native.py
```

All commands require zero model requests. The opt-in suite checks all native
references and negative controls, actual namespace isolation (synthetic host
file, environment, and network), and fake-LLM generation plus clean-room
re-verification through the same engine used for ordinary runs.

## Safety and limitations

Native code runs only in an explicitly unshared user/PID/network namespace;
the inner process cannot create further user namespaces. No host HOME or /etc,
Docker socket, host service network, or inherited provider credentials are
mounted. Toolchains, system runtime files and test inputs are read-only;
only required /usr/bin, /usr/lib, library locations and selected runtime data
are exposed, not the entire /usr or /usr/local.
compiler output/cache and runtime scratch are bounded tmpfs. Code/process output
is capped, and timeout/cancellation terminate the isolated process tree.
The tmpfs budgets (1 GiB work and 256 MiB temporary files), per-process
CPU/file/process/descriptor limits and attempt deadline constrain resources,
but do not constitute a hard aggregate memory or process cgroup ceiling.
Use a dedicated worker with aggregate limits and conservative concurrency.
Version checks and namespace establishment must succeed before model spend.
Go disables toolchain/module network resolution and cgo.

Do not weaken container security, add privileges, share the host socket, or
disable protections to run nested Bubblewrap. If a target doesn't support
these namespaces, run native packs on a compatible isolated Linux worker
instead. Windows/macOS and unavailable worker/toolchain configurations fail
closed for native packs; Python remains supported as previously.

Tests are hidden from prompts, not a fully adversarial grading boundary against
a solution deliberately cheating inside the test process. Native guard logic
bounds source input; it is not the Python AST safety checker. Exact, unique
expected test outcomes and runner exit consistency are required, and missing,
duplicate, unexpected, truncated or timed-out result records do not pass.

Historical WAL event names `pytest_finished`, `pytest_exit_code`, and
`ast_guard_passed` remain protocol fields for backwards compatibility;
for native tasks they carry language-specific runner outcomes and input guard
status, not a claim that pytest or Python AST executed. Native manifests record
the verified runtime versions, and native pack hashes include their pinned
runtime contract. Python prompts/hash/run schema remain unchanged.

Native task timeout is at least the pack's specified minimum to include cold
compilation. Cross-language wall times are not equivalent; compare each model
against other models using the same pack hash, runtime versions and concurrency.
