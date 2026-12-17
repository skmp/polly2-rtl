# polly2-rtl conventions: layout, naming, build, testbenches, gates

How this repository is built, tested and organised. Engineers should be able to start a unit, its testbench and its
gate from this document alone. The conventions come from what worked in the sister projects: shrike4-rtl (SH7091),
caique-rtl (AICA), wren7-rtl (ARM7DI) and polly2-rtl-lite (the old r6b core). What to take from those projects, and
what not to take, is in [reuse.md](reuse.md). The per-unit specifications are in `docs/spec/`.

State: written 2026-11-20 against nulldc3 `skmp/refsw3` at `2d08a440` (refsw3 clean) and dreamcast-tests at `f7cb4e5`.
Statements marked **[verified]** were checked on those trees. Statements marked **GAP** are not known yet and are
collected in section 13.

---

## 1. Sources of truth and who owns what

| what | where | owner | polly2-rtl's use |
|---|---|---|---|
| Functional rules (every bit of every value) | nulldc3 `refsw3/refcore` (refsw3-core: ISP, TSP, write-out) and `refsw3/refta` (refsw3-ta) | nulldc3 | linked or included **unchanged** into testbenches (section 7.3). Read only. |
| The pinning console tests and their archived console outputs | dreamcast-tests: `pvr-tests/<test>`, `ta-tests/<test>`, `fit/hw/<test>`, `fit/<test>_data`, `fit/*_logs` | dreamcast-tests | inputs and expected outputs of the frame and timing gates (sections 7.4-7.6). Read only. |
| Game frames | polly2-data in the dreamster checkout: `dreamster/polly2-rtl/polly2-data/dumps` (`<scene>.pvrdmp` + `<scene>.hw.png`; older `pvr_regs_<scene>.bin` + `vram_<scene>.bin` + `vram_out_<scene>.bin`; `rendertimes.txt`) | dreamster | frame and timing gate inputs. Read only. |
| Timing | console timing probes (dreamcast-tests `timemeas`, `accbuf`, `*_races`, `ptchunk*`, `spansortcfg`; polly2-data `rendertimes.txt`) and the structure that explains them (dreamcast-tests `pvr-tests/PIPELINE_SHAPE.md`, `pvr-tests/timemeas/REPORT.md`) | dreamcast-tests | cycle gate (section 7.6). refsw3 has no clock. |
| The RTL, its testbenches, gates, timing model and these docs | polly2-rtl | polly2-rtl | everything in this repo |

Rules that follow from this table:

- **The RTL never contains a functional rule that refsw3 does not have.** Suppose the RTL and refsw3 disagree, and the
  RTL is right against an archived console output. Then the finding is a refsw3 gap. It goes to the nulldc3 /
  dreamcast-tests owners as a request: a console test in dreamcast-tests first, then the refsw3 change. Record it in
  `OPEN_ITEMS.md` (section 11). Do not code around it in polly2-rtl, and do not edit nulldc3 or dreamcast-tests from
  here.
- **Timing is the exception.** refsw3 has no clock, so timing rules come from the console timing probes. The RTL must
  produce them through its structure: stage latches, comparators, occupancy, queue depths, hand-overs. Latency
  tables are not allowed (section 4.7).
- A console test belongs in dreamcast-tests, where it can run on a console and in refsw3-offline. polly2-rtl keeps no
  console programs of its own (section 9).

---

## 2. Checkout layout and path variables

The projects are siblings in one folder. dreamcast-tests' scripts already assume this (`run2.sh`: `NULLDC3=${NULLDC3:-$HERE/../nulldc3}`).

```
<root>/polly2-rtl         this repository
<root>/nulldc3            branch skmp/refsw3: refsw3/refcore, refsw3/refta, refsw3-offline, libswirl
<root>/dreamcast-tests    console tests, archives, run2.sh / regress.sh / compare2.py ...
<root>/dreamster          polly2-rtl/polly2-data/dumps (the game frames)
<root>/shrike4-rtl        (only for its dc-tool-ip build, which run2.sh uses for console runs)
```

The top Makefile defines each path once. Scripts derive the same paths from their own location
(`HERE=$(cd "$(dirname "$0")" && pwd)`). Each path can be overridden from the environment:

```make
CWD         := $(shell pwd)
NULLDC3     ?= $(abspath $(CWD)/../nulldc3)
REFCORE     ?= $(NULLDC3)/refsw3/refcore          # pvr_softfp.h, pvr_isp_edge.h, pvr_isp_depth.h, pvr_tsp_plane.h, ...
REFTA       ?= $(NULLDC3)/refsw3/refta
DCTESTS     ?= $(abspath $(CWD)/../dreamcast-tests)
POLLY2_DUMPS ?= $(abspath $(CWD)/../dreamster/polly2-rtl/polly2-data/dumps)
```

No file in this repository may contain an absolute home path, a host name, or a console IP address. That includes
scripts, docs, logs and reports that are meant to be committed. The console address is always given by the caller
(`hw=<ip>`). Before a commit, grep the staged files for `/home/`, the user name, `192.168.` and `claude-`. This is the
rule shrike4-rtl was cleaned to on 2026-10-05.

**Record the reference's revision with every gate result.** refsw3 changes often, and frequently in an uncommitted
working tree. Every gate summary therefore starts with:

```
nulldc3 <git -C $NULLDC3 rev-parse --short HEAD> refsw3-dirty <git -C $NULLDC3 status --porcelain refsw3 refsw3-offline | md5sum | cut -c1-8 or "clean">
dreamcast-tests <rev> ; polly2-rtl <rev or "untracked">
```

---

## 3. Repository layout

```
polly2-rtl/
  Makefile                top level: tool and path variables, VFLAGS, `-include tb/mk/*.mk`. Unit owners do not edit it.
  OPEN_ITEMS.md           open questions with tags, and what would close each one (section 11)
  rtl/v1/
    README.md             the pipeline, and how each measured cost comes out of it (shrike4 rtl/v1/README.md style)
    ARCH.md               files, owners, conventions, the contract (ports, latency, handshakes) of every unit
    p2_core.sv            the top: the CORE (region array to framebuffer) on one VRAM port and one register port
    pkg/                  p2_pkg.sv (shared types), p2_hw_pkg.sv (GENERATED: widths from refcore), p2_regs_pkg.sv (GENERATED: registers, parameter words)
    lib/                  p2_ram.sv (the one RAM primitive), p2_fifo.sv, p2_sfp_pkg.sv (the pvr_softfp.h operations), small shared blocks
    regs/                 register file, FOG_TABLE, PALETTE_RAM
    mem/                  the core's VRAM port: 64-bit word interface, client arbitration
    seq/                  [1] tile sequencer: region array entries, the background polygon
    isp/                  [2] object list walker, parameter fetch, ISP setup, rasterizer, depth / tag buffers, passes, modifier volumes, run cutting
    sort/                 [2b] span sorter (the 96-run window)
    tsp/                  [3] TSP setup, [4] run start, [5] the pixel pipe (plane values, divide, colour, fog, blend)
    tex/                  texture address, fetch, decode (twiddle, VQ, palette, YUV), filter, mip level
    tbuf/                 [6] the two tile (accumulation) buffers
    wout/                 [7] write-out: pack, dither, clip, scaler
  tb/
    mk/<unit>.mk          one make fragment per unit / gate
    common/               p2tb.h (Fails, --shard, --seed, binary vector I/O), vram_model.h (the VRAM image and port model)
    ref/                  refcore_env.cpp, refcore_glue.cpp (section 7.3)
    <unit>/               <unit>_tb_top.sv (flat-port wrapper), <unit>_tb.cpp (driver + lockstep), gen_<unit>.cpp (C++ vectors on refcore), mutants.txt
    frame/                p2_rendercore.cpp (RenderCORE() for p2-offline), p2_frame_top.sv
  tools/
    p2-offline/build.sh   builds the frame-level testbench as a drop-in for refsw3-offline (section 7.4)
    gate/                 the gate scripts (section 8) and verify_all.sh
    gen/                  gen_hw_pkg.cpp, gen_regs.py, their up-to-date checks
    hw/                   README only: console runs go through dreamcast-tests (section 9)
    occview/              the occupancy trace viewer (adapted from polly2-rtl-lite)
  model/
    HANDOVER.md           entry point for a new agent: status, rules, environment, work packages with acceptance tests
    timing/               the clocked C++ timing model / proxy (section 7.6.3)
  quartus/testing/polly2-rtl/   whole-core synthesis harness (section 10)
  quartus/timing/<unit>/        per-unit synthesis / Fmax harnesses (mkproj.sh, lint.sh)
  vivado/testing/polly2-rtl/    when wanted (create_project.tcl, parses the qip fileset)
  docs/                   spec/<unit>.md (the bit-level specification), conventions.md, reuse.md, timing.md
  agents/<role>/          agents' scratch and reports; never build outputs
  build/                  every build output, host executables included (git-ignored)
```

Where things go:

- `build/` holds build outputs only. That includes every compiled host program: put it at
  `build/<same path as its source>`, never next to its source and never in `agents/`.
- `agents/<role>/` holds reports, scratch, converted manuals, verification scratch and workflow results. Never
  `/tmp`: it is wiped on reboot, and prompts that pointed there were lost. A lock file in `/tmp` is fine.
- Generated SystemVerilog that synthesis needs (`p2_hw_pkg.sv`, `p2_regs_pkg.sv`) is checked in, carries a
  `GENERATED: do not edit` header, and has an up-to-date check (section 5).
- `.gitignore` should cover: `build/`, `obj_dir/`, `*.o`, `*.vcd`, `*.fst`, `__pycache__/`, `agents/*/scratch/`,
  the Quartus outputs (`db/ incremental_db/ output_files/ *.qws *.rpt`) and the generated Vivado project files.
  These are the shrike4 and caique lists.

---

## 4. RTL conventions

### 4.1 Language subset

The RTL must pass three tools: Verilator 5.014 (installed), the owner's Quartus 17.0 Standard, and Vivado (the
K26 testing projects). Write:

- SystemVerilog with `logic`, packages for types, constants and pure functions, `always_ff` / `always_comb`, and
  packed structs for words that have fields. One module per file; the file name is the module name (Verilator
  `DECLFILENAME`; polly2-rtl-lite needed an `RTL_EXTRA` list for files that broke this).
- **No default port values.** Every port is connected (Verilator 5.014).
- **Declare a name before its first use, including in port lists.** Vivado makes a name used before its declaration
  into an implicit 1-bit net, silently inside a generate block. polly2-rtl-lite had about 25 of these.
- Simulation-only code (traces, plusargs, `$error` checks, `final` statistics) goes inside `` `ifndef SYNTHESIS ``.
  The Quartus projects define `SYNTHESIS=1`.
- No `$bitstoreal` / `$realtobits` / `real` in the RTL. The RTL is real logic. Testbenches may use host floating point
  only to *print* values, never to compute an expected value: the hardware is not IEEE (section 7.3).

### 4.2 Constructs Quartus 17.0 rejects, and the rewrites

These were met in caique and shrike4 on 2026-11-01. Verilator lint passes all of them, so check new RTL for them
before handing over a Quartus project.

| construct Quartus 17.0 rejects | error | write instead |
|---|---|---|
| `wire my_t x = e;` (typed wire with initialiser) | 10149 / 10170 (parses the type name as the net name) | `my_t x; assign x = e;` |
| unary minus before a cast, `-int'(x)` | 10170 "expecting (" | `0 - int'(x)` (plain `int'(x)` and binary operators before casts are fine) |
| `for (genvar g = 0; ...)` without `generate` | 10170 near `for` | `genvar g; generate for (g = 0; g < N; g = g + 1) begin : name ... end endgenerate` |
| elaboration `$error` inside a generate `if` | elaboration error | wrap the check in `` `ifndef SYNTHESIS `` |
| assignment pattern whose member key names a variable in scope, `'{s16: s16}` | 10734 "s16 is not a constant" | set the fields on a block-local temporary |
| struct-typed parameter passed into a flat `logic [W-1:0]` parameter | 10828 (counts members, not bits) | declare the localparam as `logic [$bits(t)-1:0]`; cast back with `t'(P)` where the struct is needed |

RAM inference fails silently in Quartus 17.0. The failure shows up only as area: check the map report's RAM summary.

- **Lane writes are not inferred.** `if (we[l]) mem[a][l*W +: W] <= d;` with 8- or 16-bit lanes becomes flip-flops
  (caique u_creg alone was 32.8 K registers). Use one array per lane, each with its own write enable.
- **`initial for (...) mem[i] = INIT;` contents are not loaded into M10K.** Bits with INIT = 1 move to flip-flops.
  Store `data ^ INIT`, so that the RAM's power-up zeros read back as INIT (caique `aica_ram`).
- Proven fine in Quartus 17: importing a package in the module header, named patterns, `int'()` and `typedef_t'()`
  casts, `function automatic void` with inout arguments, block-local declarations inside `always` blocks,
  `$bits(type)` widths.

### 4.3 Verilator traps

- **`?:` with an unsigned operand makes the whole expression unsigned.** An arithmetic shift `>>>` inside it then
  silently becomes a logical shift. Use `if`/`else`, or cast every operand with `$signed()`. (shrike4 fpu_vec.)
- **Widths wrap silently.** An example from shrike4: a 23-bit `m + 2^18` wrapped at the last FSRRA half-node. Size
  every sum explicitly, one bit wider than its widest operand. Do not rely on context-determined widths.
  `-Wno-WIDTH` is allowed only in a unit's `.vlt` waiver file, with the reason written there.
- Verilator 5.014 cannot elaborate a pattern under a cast (`t'('{...})`). Use a typed localparam.
- **`$test$plusargs` matches prefixes.** `+nochain` also matches a test for `"nochain_x"`. No plusarg name may be a
  prefix of another (polly2-rtl-lite `peel_core.sv`).
- Testbench C++ never reaches into `dut->rootp->...__DOT__...`. Those names change with every Verilator version and
  every refactor. Taps are explicit testbench ports (under `ifndef SYNTHESIS` when they are not real outputs) or DPI-C
  calls.

### 4.4 Clock, reset, X

- **One clock**, `clk`: the CORE clock, 100 MHz on the console (10 ns; dreamcast-tests `timemeas`, REPORT.md: "clocks
  of the core (100 MHz, 10 ns)"). Anything slower is a clock enable, not a clock. This is the shrike4 rule (Bclk and
  Pclk are enables of Iclk).
- `rst` is synchronous and active high.
- **State that the console keeps across renders is not cleared by the start of a render.** The tile buffers keep
  their pictures across tiles and across renders. In accbuf, keep-Z tiles show the stripes of the tiles two, four and
  six before them, and page 4's cell 6 shows page 3's cell 6. Only what
  the console clears may be cleared: at power-on, at SOFTRESET (which bits clear what is a GAP), and at the points
  `docs/spec` names.
- **X policy.** Every register that can reach an output is reset, or is written before it is read, and the spec says
  which. Normal runs use `--x-assign fast --x-initial fast`. A periodic check rebuilds with
  `--x-assign unique --x-initial unique` and runs with `+verilator+rand+reset+2 +verilator+seed+<n>` over a few seeds.
  Its results must be identical to the normal run. caique found a registered-read RAM that had no data in the first
  frame after power-up this way.

### 4.5 Naming

- **Prefix every module and package with `p2_`** (`p2_isp_setup`, `p2_sfp_pkg`). shrike4's modules are `v1_*`, caique's
  `aica_*`, wren7's `wren7_*`, polly2-rtl-lite's are unprefixed. A whole-Dreamcast Quartus project will contain
  several of these cores, so names must not collide.
- **Name a unit after its stage in PIPELINE_SHAPE.md** ([1] tile sequencer ... [7] write-out). `docs/spec/` is
  authoritative for unit boundaries.
- **Pipeline registers carry their stage**: `s<n>_<what>`, or the stage's name, e.g. `rs_tag`.
- **Handshakes** are `<if>_v` / `<if>_rdy`. A fixed-latency strobe interface states its latency in ARCH.md.
- **Hardware number formats are named by their widths from `p2_hw_pkg`.** Write `logic [P2_ISP_EDGE_SUM_BITS-1:0]`,
  never a bare `[23:0]`.
- **Fields are named as refsw3 / nulldc3 name them**: `PCW`, `ISP_TSP`, `TSP`, `TCW`, `RegionArrayEntryControl`,
  `ListPointer`, `ObjectListEntry`, and register names as in `libswirl/hw/pvr/pvr_regs.h`. dreamcast-tests uses the
  same names, so a field can be searched across all three repositories.
- **Do not rename an existing net, even when its name has become wrong.** Correct the comment, and state that the
  name is historical. The owner tracks designs across bitstreams, waveforms and branches. Renames also inflate
  diffs that are supposed to be about timing only.

### 4.6 Every rule cites its sources

Every functional rule in the RTL has a comment that names two things: the refsw3 function or `*HW` constant it
implements, and the console test that pins it. Example:

```systemverilog
// a depth below zero is stored with 16 mantissa bits, rounded up in size (refcore pvr_isp_depth.h
// StoredDepth::Store, DepthHW::storedNegBits; dreamcast-tests pvr-tests/perpmean_bg)
```

### 4.7 Timing comes from structure, never from tables

This is the owner's rule for shrike4 rtl/v1, and it applies here because "cycle timing is part of the result".

- Every stall and every latency must follow from the structure:
  - where a value is produced, and where it is consumed;
  - queue depths (for example the span sorter's 96-run window, the run queue);
  - which unit is occupied, and for how long;
  - the hand-over points between stages (for example the tile-buffer swap, and the write-out start "when the TSP
    starts on the next tile").
- No per-primitive cost ROM, countdown table or "wait N clocks" constant may decide when something proceeds.
- Next to each such mechanism (comparator, queue, occupancy counter), a comment names the measured number it
  produces and the probe that measured it. Example: `// one run a clock whatever its length (timemeas cut: 0.95-1.02 a run)`.
- A table-driven timing proxy may exist as a *reference to compare against* (section 7.6.3), as shrike4's
  `rtl/timing-proxy` does. It is never the template, and no RTL file includes it.

### 4.8 Lint

- `make lint` runs `verilator --lint-only -Wall` on `p2_core` and every unit top. Every warning fails.
- Waivers are per file, each with its reason, in `rtl/v1/p2_lint.vlt` or `tb/<unit>/<unit>_lint.vlt`. Model them on
  shrike4 `tb/v1_soc_lint.vlt`.
- `make quartus-lint` lints the Quartus project's fileset, in qip order, with `+define+SYNTHESIS=1` (section 10).

---

## 5. Generated files

| file | generator | source | check |
|---|---|---|---|
| `rtl/v1/pkg/p2_hw_pkg.sv` | `tools/gen/gen_hw_pkg.cpp`: C++ that `#include`s the refcore headers and prints one localparam per member of `pvrisp::EdgeHW`, `pvrisp::DepthHW`, `pvrtsp::PlaneHW` and any further `*HW` struct. Example: `localparam int P2_ISP_DEPTH_STORED_BITS = 19;` | refcore `*HW` structs (`static constexpr pvrfp::C<N>`) | `make hw-pkg-check`: regenerate into `build/gen/` and `cmp` against the checked-in file |
| `rtl/v1/pkg/p2_regs_pkg.sv` | `tools/gen/gen_regs.py`: text munging, adapted from polly2-rtl-lite `tools/gen_pvr_regs.py`. C bitfields become SV packed structs, MSB first; register offsets become localparams | nulldc3 `libswirl/hw/pvr/pvr_regs.h`, refcore `core_structs.h`, `refsw_lists_regtypes.h` | `make regs-pkg-check` |
| `rtl/v1/lib/fp/p2_fp_recip_rom.sv` | `tools/gen/gen_recip_rom.cpp`: reads the 512 c digits from the text of `RecipTable`'s string, computes `t` and `n` by the formula, checks both against the compiled `pvrtsp::RecipTable`, prints a case ROM of `{t - 65536, n}` | refcore `pvr_tsp_plane.h` `RecipTable` (num H13) | `make roms-check` (the fp-c and fp gates run it) |
| `rtl/v1/lib/rom/p2_rom_bm_sin.sv`, `p2_rom_bm_cos.sv`, `p2_rom_dither.sv` | `tools/gen/gen_table_roms.cpp`: reads the brace list after each table's declaration (decimal entries only, the exact count) and prints a case ROM | refcore `refsw_tile.cpp` `BM_HW_SIN`, `BM_HW_COS`; `refsw_lists.cpp` `ditherAdd` (tsp 12, 17.3, appendix B) | `make roms-check` |
| `rtl/v1/pkg/p2_isp_prog_pkg.sv` | `tools/gen/gen_setup_prog.cpp`: the ISP setup's operation graphs (TRI, QUAD, MODIFIER TRI) on pvr_softfp, list-scheduled onto `p2_isp_alu`; prints the microprogram ROM (a case function per class and step), the register indices and the lengths; also the testbench's copy of the schedule (`build/gen/p2_isp_prog.h`) and a readable report (PLAN M4) | refcore `pvr_isp_edge.h`, `pvr_isp_depth.h` (the graph check against `tb/isp_setup/ref_copies_setup.h`); the parameters of ARCHITECTURE 6 | `make isp-prog-check` (the isp-setup gate runs it) |

- The widths in `p2_hw_pkg.sv` are refsw3's measured precisions. The RTL takes widths from this package and nowhere
  else.
- Some `*HW` members are mode switches with more than one value (for example `DepthHW::range`, `startOnSlopes`,
  `PlaneHW::macOrder`). The RTL implements the hardware value only, with an elaboration check under
  `` `ifndef SYNTHESIS `` that fails if the value changes. A refsw3 change then breaks the RTL build instead of
  diverging silently.
- **Hardware arithmetic is never written in Python.** This is the owner's rule from the PVR work (2026-11-16: "write the
  model/probes also in C++"; no Python-to-C++ bridge). Generators and vector makers that need a value are C++ on the
  refcore headers. Python may slice text, emit tables and write reports.
- `tools/gate/verify_all.sh` runs both checks (section 8).

---

## 6. Build

### 6.1 The top Makefile and the fragments

This is shrike4's arrangement. The top Makefile holds only the shared variables and `-include tb/mk/*.mk`. Each
unit's targets live in its own fragment. Fragments may use `$(VERILATOR)`, `$(VFLAGS)`, `$(BUILD)`, `$(CWD)`,
`$(NJOBS)`, `$(NULLDC3)`, `$(REFCORE)`, `$(DCTESTS)` and `$(POLLY2_DUMPS)`. Do not edit the top Makefile to add a unit.

```make
VERILATOR ?= verilator
NJOBS     ?= $(shell nproc 2>/dev/null || echo 4)
BUILD      = build
VFLAGS     = -Wno-DECLFILENAME -Wno-UNUSEDSIGNAL -Wno-UNUSEDPARAM -j $(NJOBS) --x-assign fast --x-initial fast
# simulation speed (shrike4 2026-09-26, agents/reports/verilator-perf.md): clang -O3 -march=native
P2_CC      = -MAKEFLAGS OPT_FAST=-O3 -MAKEFLAGS CXX=clang++ -MAKEFLAGS LINK=clang++ -CFLAGS "-O3 -march=native -std=c++17"
```

Target names. `<unit>` is the folder name, e.g. `isp-setup`, `sort`, `wout`:

| target | what |
|---|---|
| `make <unit>` | build and run the unit's quick gate. Under a minute. The last line is `<unit>: PASS` or `<unit>: FAIL`, with the exit code to match |
| `make <unit>-build` | the Verilator build only: `build/obj_<unit>/tb` |
| `make <unit>-full` | every vector and every archived console set (may be long, section 7.8) |
| `make <unit>-mutants` | every planted bug of the unit must be caught (section 7.7) |
| `make <unit>-vcd` | the traced build (`--trace-fst`), into `build/obj_<unit>_vcd` |
| `make units` / `make lint` / `make quartus-lint` / `make hw-pkg-check` / `make regs-pkg-check` | aggregates |
| `make p2-offline` | the frame-level testbench (section 7.4) |
| `make frames` / `frames-full` / `frames-hw` / `frames-hw-full` / `timing` / `timing-full` | the gates (section 8) |

**A new feature gets its own testbench and its own target.** Do not extend an existing testbench to cover it. This is
the owner's instruction, given while working on polly2.

### 6.2 Simulation speed: what is known

- **Compiler.** clang -O3 -march=native, plus PGO for the long-running testbenches. On shrike4 this gave 2.2x on the
  chip testbench and 1.8x on the core harness, with byte-identical results.
- **PGO.** Train the profile **once**, from the default RTL, into `build/pgo/<tb>.profdata`. Every later build reuses
  it: a stale profile only loses speed, never correctness. Retraining on every rebuild was tried on shrike4 and
  rejected (23 minutes). Provide `make <tb>-pgo` to retrain, which deletes the object directory: a new profile only
  reaches objects compiled after it. Switches: `<TB>_PGO=0`, `<TB>_CLANG=0`. Copy the `V1_TB_VERILATE` define and
  the `$(V1_TB_PROF)` rule from shrike4 `tb/mk/v1.mk`. Add PGO only once a testbench is slow; unit testbenches do
  not need it.
- **No `--threads`.** On shrike4, 4 threads were refused (UNOPTTHREADS) and 2-3 threads gave 1.33-1.38x for 2-3x the
  CPU. On polly2-rtl-lite threads were slower. Parallelise across processes instead: shards and cases with
  `xargs -P`.
- **Huge modules.** Use `--output-split 40000 --output-split-cfuncs 2000`, as polly2-rtl-lite did for `peel_core`.
- **Stack.** Verilated settle functions can have frames of several MB, which overflow the default 8 MB stack.
  Whether they do changes as RTL edits move the split boundaries. Every testbench `main()` raises `RLIMIT_STACK` to
  the hard limit first (polly2-rtl-lite 2026-08-19).
- **g++ trap.** At -O2 / -O3 with -march=native, g++ emitted aligned AVX loads (`vmovdqa`) on misaligned members of
  Verilated classes. The result was a SIGSEGV with `si_addr == 0`. If g++ is used, add `-fno-tree-vectorize
  -fno-tree-slp-vectorize`. A flag-only change does not rebuild existing `.o` files: delete the object directory.
- **Machine etiquette.** The box has 32 cores and 62 GB. One workflow runs at a time. Agents run `make NJOBS=8`, and at
  most about 8 simulator processes at once. A gate that blocks the machine for minutes is serialised with
  `flock /tmp/polly2-rtl-gate.lock make <gate>` (shrike4 used `/tmp/shrike4-makev1.lock`).

---

## 7. Testbench architecture

### 7.1 The four gates

| gate | the DUT | reference | inputs | compared |
|---|---|---|---|---|
| **unit lockstep** | one unit (flat-port wrapper) | refcore functions and classes, called from the C++ testbench in the same process. Where an archived console set exists, the console's own readings as well | C++ generators on refcore; dreamcast-tests' exported console sets (`fit/covmeas_data/*.cov`, `fit/uvmeas_data/*.uvm`, `fit/zmeas_data/*.zme`) | every output word, every valid cycle |
| **frame vs refsw3-offline** | `p2_core` inside `p2-offline` | `refsw3-offline` on the same command stream | dreamcast-tests tests (their PC builds' command streams); polly2-data dumps | all 8 MB of video memory after every render; the dumped pages |
| **frame vs console** | `p2_core` inside `p2-offline` | archived console outputs | as above | `fit/hw/<test>` pages (compare2.py `ref`), `fit/<test>_data` sets (archive_check.sh), `<scene>.hw.png`, `vram_out_<scene>.bin`, `fit/zdump_data` |
| **cycle vs console timing** | `p2_core` inside `p2-offline` | console timing probes | timemeas scenes (GAP: section 7.6), `*_races` tests, polly2-data `rendertimes.txt` | clocks from STARTRENDER to each end-of-render event; pictures of the races tests |

Two references are not gates but debugging aids: the clocked timing model (section 7.6.3) and the refcore render log
(section 7.4.4).

### 7.2 A unit testbench

This is the shape of shrike4 `tb/v1_rtc_tb.*` and wren7 `tb/core_tb.cpp`:

- **`tb/<unit>/<unit>_tb_top.sv`** is a flat-port wrapper around the unit. The C++ side drives plain ports; the wrapper
  packs them into the unit's structs. Hardware-shaped memories (VRAM, tile buffers) are answered over DPI-C or by
  explicit ports from a C++ model. Never use hierarchical `rootp` access.
- **`tb/<unit>/<unit>_tb.cpp`** drives the unit one clock at a time. Every clock in which the unit presents a result
  is compared with the reference fed the same input. The reference is refcore (section 7.3), wrapped by a small C++
  "unit model" that holds the unit's state where refcore's state is global. Failures are counted with a `Fails`
  helper, as in shrike4 `tb/v1_clk_tbutil.h`:
  - it shows the first 25 failures in a section;
  - it prints `<unit>: <n> checks, <m> failures` and then `<unit>: PASS` or `<unit>: FAIL`;
  - its exit code is 0 on PASS and 1 on FAIL.
- **Arguments common to every unit testbench:** `--seed S` (printed at start), `--n N`, `--shard k/N`, `--only
  <section>`, `--vec <file>`, `--set <console set file>`, `--trace` (per-clock lines for one case).
- **Sections, in order:**
  1. **Directed console facts.** These are the cases a pinning test measured, with the console's value written into
     the testbench as a literal, independently of refcore. They catch a reference and an RTL that agree on a wrong
     value.
  2. **Archived console sets**, read from dreamcast-tests in place.
  3. **Random and edge vectors against refcore.** Every input class: zeros of both signs, infinities, NaNs, the 2^127
     and 2^-126 limits, and slivers.
  4. **A random stream with random back-pressure and gaps.** The unit's handshakes under stalls must not change any
     value.
- **Values are compared bit for bit, never as `double`.** A refcore `pvrfp::Fp` is compared in a canonical form:
  `neg`, `bad`, the exponent of the leading one (`top()`), and the mantissa left-aligned to the format's width. The
  RTL's packed formats are defined in `docs/spec/numerics*.md`. dreamcast-tests' `model/gen_common.h` helpers
  (`gen::IspDepth`, `gen::TspAttr`, ...) return `double`s: use them for placing cases, not as the reference.

### 7.3 Linking refcore into a testbench

refcore is used unchanged, from `$(REFCORE)`, at one of three levels. The symbol lists below were checked with `nm` on
`nulldc3/refsw3-offline/obj/*.o` (built 2026-11-19 from the clean tree) **[verified]**.

**L1: header only.** `pvr_softfp.h`, `pvr_bits.h`, `pvr_isp_edge.h`, `pvr_isp_depth.h` and `pvr_tsp_plane.h` include
nothing but the standard library. dreamcast-tests' probes use them exactly like this: `g++ -O2 -std=c++17 -I
$REFSW`. A unit testbench adds `-CFLAGS "-std=c++17 -I$(REFCORE)"` and calls `pvrfp::Fp`, `pvrisp::EdgeTile`,
`pvrisp::DepthTile`, `pvrtsp::Plane`, `pvrtsp::Divide`, `pvrtsp::ColorRounded`, ... directly. This covers ISP
setup, edges, depth, TSP planes and the divide.

**L2: the glue translation unit.** Everything else in refcore is `static` / `ALWAYS_INLINE` inside `refsw_tile.cpp`
or `refsw_lists.cpp`, reads the globals `pvr_regs` / `emu_vram`, and needs libswirl headers. Examples:
`TextureFetch`, `DecodeTextel`, `TexOffsetGen`, `TextureFilter`, `ColorCombiner`, `BumpMapper`, `BlendingUnit`,
`BlendMul`, `LookupFogTable`, `FogUnit`, `SpanGen`, `SpanSort`, `KeyAbove`, `PixelFlush_isp`,
`ReadRegionArrayEntry`, `RenderObjectList`.

- `tb/ref/refcore_glue.cpp` `#include`s `refsw_lists.cpp` and `refsw_tile.cpp`. It adds non-static wrappers in
  `namespace p2ref` (for example `p2ref::TextureFilter(...)`) that call the static functions.
- It is compiled **once per build** into `build/ref/refcore_glue.o`, with refsw3-offline's own flags, so that the
  numbers are the same as refsw3-offline's:
  ```
  FLAGS = -fno-operator-names -fpermissive -fno-strict-aliasing -msse4 -O2 -g -DNDEBUG -std=c++20 -w
  INC   = -I$(NULLDC3) -I$(NULLDC3)/libswirl -I$(NULLDC3)/libswirl/deps -I$(NULLDC3)/libswirl/khronos -I$(NULLDC3)/refsw3
  DEF   = -DBUILD_COMPILER=0x30000002 -DCMAKE_BUILD -DDEF_CONSOLE -DFEAT_AREC=0x40000001 -DFEAT_SHREC=0x40000002
          -DHOST_CPU=0x20000004 -DHOST_OS=0x10000002 -DTARGET_NO_OPENMP -DTARGET_NO_WEBUI -DREFSW_OFFLINE
          -DRenderCORE=RenderCORE_sw
  ```
  Take these from `$(NULLDC3)/refsw3-offline/build.sh`. Either parse its `FLAGS=` / `INC=` / `DEF=` lines with `sed`
  at make time, or copy them with a check target that diffs them. They must not drift. `-DRenderCORE=RenderCORE_sw`
  renames refcore's entry point, so that the glue can share a binary with `p2-offline`'s `RenderCORE`.
- Link it together with the rest of refsw3-offline's object set, built with the same flags:
  `$(NULLDC3)/libswirl/hw/pvr/pvr_mem.cpp`, `libswirl/rend/TexCache.cpp` and `libswirl/oslib/posix/threading.cpp`,
  plus `-lpthread -lz`. Verilator 5.014 accepts `.o` / `.a` files on its command line and passes them to the link
  **[verified]**.
- The environment refcore needs from its host (in refsw3-offline these come from `main.cpp`) is provided by
  `tb/ref/refcore_env.cpp`:
  - `u8 pvr_regs[pvr_RegSize]` (the 8 KB register block);
  - `u8* refcore::emu_vram` (video memory in the 64-bit physical layout, below);
  - `f32 f16(u16)`;
  - `void refsw3_offline_read(unsigned)` (refsw3-offline uses it to flag fog-table and palette entries that were
    read but never written);
  - `int msgboxf(const wchar*, unsigned, ...)`;
  - `void os_DebugBreak()`.

  This list is complete for `refsw_lists.o` and `refsw_tile.o` against that object set, apart from libc / libstdc++
  **[verified]**.
- A unit testbench sets the registers it depends on in `pvr_regs` before each call (fog table, palette, TEXT_CONTROL,
  ...), exactly as the RTL unit sees them on its register inputs.
- As built (M5, closing the glue half of G10): two translation units, `tb/ref/refcore_glue.cpp` (refsw_tile.cpp) and
  `tb/ref/refcore_glue_lists.cpp` (refsw_lists.cpp), because both `.cpp` files include refcore's `TexUtils.h`, which
  has no include guard (and so the two inline exactly as refsw3-offline's two objects). The environment above was
  complete, plus `pal_needs_update` / `fog_needs_update` (TexCache.cpp's). tb/fp's `fp-bgkey` copy cannot be compiled
  beside `pvr_regs.h` (its macro `ISP_BACKGND_D` is the name the copy reads), so it is a third, L1 object,
  `tb/ref/refcore_bgkey.cpp`. `make refglue-selftest` proves the build: RenderCORE_sw equal to refsw3-offline after
  every render of the tile subset.

**L3: process level.** The frame gates run `refsw3-offline` as a separate program on the same command stream
(section 7.4). Nothing is linked.

**Video memory layout.** `refcore::emu_vram` and refsw3-offline's `vram` hold video memory in the **64-bit physical
order**: the two 4 MB banks are interleaved every 32 bits. A 32-bit-area address `a` lives at byte

```
pvr_map32(a) = (a & 3) | ((a & 0x3FFFFC) << 1) | (((a >> 22) & 1) << 2)        (8 MB: VRAM_MASK 0x7FFFFF)
```

(`libswirl/hw/pvr/pvr_mem.cpp`; the closed form was checked against the function for every address,
`agents/conventions/map32_check.cpp` **[verified]**). So the 64-bit word `w` at bytes `8w .. 8w+7` is
`{bank 1 word, bank 0 word}`. `tb/common/vram_model.h` aliases that buffer as `uint64_t[1 << 20]` and serves the
core's 64-bit port from it directly. The files `vram.bin`, `vram_<scene>.bin` and the first gzip member of a
`.pvrdmp` are in 32-bit-area order: map them with `pvr_map32` when loading. Better, let refsw3-offline's own loaders
do it (section 7.4).

### 7.4 The frame-level testbench: `p2-offline`

**What it is.** `p2-offline` is refsw3-offline with its `RenderCORE()` replaced by the RTL. It is built from
refsw3-offline's own sources, unchanged:

- `refsw3-offline/main.cpp`, `refsw3/refta/refta.cpp`, `libswirl/hw/pvr/pvr_mem.cpp`, `libswirl/rend/TexCache.cpp`,
  `libswirl/oslib/posix/threading.cpp`, compiled with refsw3-offline's flags (section 7.3);
- **minus** `refsw_lists.cpp` and `refsw_tile.cpp`;
- **plus** `tb/frame/p2_rendercore.cpp` and the Verilated `p2_core`.

The only symbols the rest of refsw3-offline takes from refcore are `refcore::RenderCORE()`, `refcore::rendlog` and
`refcore::rendlog_tiles` **[verified, nm]**. `p2_rendercore.cpp` defines those three.

As a result, `p2-offline` takes refsw3-offline's whole command language with refsw3-offline's own semantics:

- `reset`, `reg`, `w32` / `w64`, `fill32`, `ta` (through refsw3-ta, in C++: the TA is not RTL), `render`, `wait`,
  `dump32`, `regdump`, `tahash`, `tastate`, `scan32`, `png`, `log`, `regs`, `vram`, `pvrdmp`, `save`, `echo`;
- `--lax`, the unwritten-register check, and `--dump <folder | file.pvrdmp>`.

**`RenderCORE()` in `p2_rendercore.cpp`:**

1. **Keep one Verilated `p2_core` instance for the whole process.** Do not reset it between renders: the tile buffers'
   contents carry over on the console (section 4.4). Map refsw3-offline's `reset` and `SOFTRESET` onto the core's
   reset, in the form `docs/spec` gives.
2. **Load the registers.** Present all 8 KB of `pvr_regs` to the core's register port (FOG_TABLE 0x200 and PALETTE_RAM
   0x1000 included), in the order and form the register unit's contract says.
3. **Start the render** by writing STARTRENDER. Clock the core until all three end-of-render events have fired (bits
   0-2 of SB_ISTNRM: video, ISP, TSP), or until a clock limit is hit. The VRAM port is served from `emu_vram` by
   `tb/common/vram_model.h`. Its timing is a GAP (section 13).
4. **Print the timing line** to stderr. run2.sh keeps it in `off.log`:
   `p2: render <n> isp <clocks> tsp <clocks> video <clocks>`, each from STARTRENDER. It feeds the timing gate.
5. **Hung renders.** If the render never ends, print `p2: render <n> did not end` and return. refsw3-offline then
   sets the events as usual. On the console, `pvrio.h` resets the core after 2 s.
6. **Optional, P2_SAVE_EACH=<dir>:** write `<dir>/r<n>/vram.bin` and `pvr_regs.bin` after each render (the `save`
   format).

**Dual mode** (`make p2-offline-dual`) links the L2 glue as well. Each render then runs refcore's `RenderCORE_sw` on
a copy of video memory first, by pointing `refcore::emu_vram` at the copy, and the RTL second. The two are compared
in process, and the first differing word is reported with its tile and pixel. This is the fastest way to localise a
frame difference.

#### 7.4.1 Running dreamcast-tests' scripts on the RTL

These scripts are not modified; their environment variables are enough **[verified on the scripts' sources]**:

- `run2.sh` builds `bash $NULLDC3/$OFFLINE_TOOL/build.sh $OFFLINE` and pipes the test's PC build into
  `$OFFLINE/$OFFLINE_TOOL -`.
- `regress.sh`, `archive_check.sh`, `compare2.py` and `compare_archive.py` read `$PVR_TESTS`.
- `polly2dumps.py` reads `NULLDC3`, `OFFLINE_TOOL` and `OFFLINE`.

So `tools/p2-offline/build.sh <outdir>` builds `<outdir>/p2-offline` (through `make -C <polly2-rtl> p2-offline`). It
finds nulldc3 from its own location (`$(dirname "$0")/../../../nulldc3`), **not** from `$NULLDC3`, which points at
`polly2-rtl/tools` in these runs:

```sh
export NULLDC3=<polly2-rtl>/tools OFFLINE_TOOL=p2-offline OFFLINE=<polly2-rtl>/build/p2-offline \
       PVR_TESTS=<polly2-rtl>/build/pvr_tests JOBS=8
bash ../dreamcast-tests/run2.sh covmeas@lattice8 fbpack off      # -> build/pvr_tests/<test>/page<n>.off.raw
python3 ../dreamcast-tests/compare2.py fbpack ref off            # the RTL against the console's archive (fit/hw)
bash ../dreamcast-tests/archive_check.sh uvmeas <set>            # an archived measuring set, the RTL's readings
```

- `PVR_TESTS` must point into `polly2-rtl/build/`, so that RTL pages never mix with refsw3-offline's pages in
  `/tmp/pvr_tests`.
- `polly2dumps.py` writes to a fixed `/tmp/pvr_tests/polly2dumps`. It must not run at the same time as a refsw3 run
  of the same script.
- `dumprender.sh`, `hwdumps.sh` and `zdumps.sh` use fixed `/tmp/pvr_tests/dumprender` folders. Do not use them for the
  RTL; the gate scripts of section 8 do the same work in `build/`.
- `regress.sh` with no arguments runs every archived test and then `archive_check.sh all`. That is far too much for
  the RTL: the gates name their subsets (section 7.8).

#### 7.4.2 Frame vs refsw3-offline: the comparison

For a dreamcast-tests test, the gate script:

1. Builds the test's PC program once, exactly as run2.sh does:
   `gcc -O1 -Wall -Wno-unused-function -I$DCTESTS/common <defs> -o pc main.c`. It keeps one command stream per
   renderer: `pc <dir>/<tool> > <dir>/<tool>/stream.txt`. Run the program once per renderer, because the stream
   names its `dump32` files inside the folder it was given (`pvrio_folder`).
2. Inserts `save <dir>/<tool>/r<k>` after every render trigger: lines `render` and `reg STARTRENDER <v>`. (pvrio.h
   prints register writes by name.)
3. Feeds each stream to its renderer: `refsw3-offline -` and `p2-offline -`.
4. Compares `vram.bin` per render, all 8 MB, word by word.
5. Reports the first differing word as a 32-bit-area address. When it falls inside the render's framebuffer
   (`FB_W_SOF1`, `FB_W_LINESTRIDE`, `FB_X_CLIP` / `FB_Y_CLIP`, the pack mode's bytes per pixel), it also reports
   (x, y) and the tile. Then it compares the `page<n>.off.raw` dumps of the two runs.

For a polly2-data dump, both tools run `pvrdmp <file>; render; save <dir>`. Legacy dumps use
`regs pvr_regs_<s>.bin; vram vram_<s>.bin; render; save <dir>`.

**Pass criterion:** every word of video memory equal, for every render, in every case of the subset.

As built (M12, tools/gate/gate_frames_off.sh): the test's PC build runs once, into refsw3-offline, through
capture_prerender.sh with CAP_STREAM=1, which keeps the stream it sent (readback answers included) as
build/pre/<case>/stream.txt; p2-offline then runs that stream (tools/gate/frames_run.sh: the saves moved into its run
folder), because a PC build gives up a readback after 20 s (pvrio.h) and a p2-offline render can take longer. If the RTL
differs at a render, the stream after it is still refsw3's, which only matters for a render that already failed.
tools/gate/frames_cmp.py compares; `<test>+<reg>=<value>` cases are built with REG_OVERRIDE as run2.sh does. M13: the configurations are VR_LAT 8, +vramvary 7, VR_LAT 1, 4 and 16 (PLAN 1.6's sweep); every
VRAM-race render is listed with its difference count per configuration (PLAN 5 D13); each case's checks (words
compared) and failures (words that differ outside the race class) are the queue's per-group counts. `make frames-full`
runs the same on every page and dump (`--full`, a seeded sample with SAMPLE).

#### 7.4.3 Frame vs console archives

| archive | how many (2026-11-20) | comparison |
|---|---|---|
| `fit/hw/<test>/page<n>.hw.raw.gz` + `hw.crc` | 137 tests, plus 5 `*_races` | `compare2.py <test> ref off`, region by region over `labels.txt`. regress.sh additionally requires the run's `off.crc` to equal the archived `hw.crc`: the same register writes, memory and TA input |
| `fit/<test>_data/<set>.{npz,cases.json}` (zmeas: `.cases.json` + `.meas.json`) | covmeas 115 sets, uvmeas 36, zmeas 13, mipmeas 10, uvspan 4, wmeas 4, cmeas 3, uvrun 1 | `archive_check.sh <test> <set>` (the test's `read.py` / `read.cpp`, then `compare_archive.py`) |
| `<scene>.pvrdmp` + `<scene>.hw.png` | 786 frames, all **equal to refsw3-offline in every pixel** (`<root>/agents/nulldc3/rescore/scores.txt`, made by `rescore.py` there: 786 of 786 scenes with 0 pixels different) | `framepng.py raw <scene>.hw.png` gives the console's framebuffer bytes. Compare with `dump32 <FB_W_SOF1 & 0xfffffc> <stride*lines/4> <file>` after the render. The `rescore.py` logic |
| `vram_out_<scene>.bin` | 63 legacy scenes | all of video memory after the render (`polly2dumps.py` logic) |
| `fit/zdump_data/<scene>.zme` / `.txt` | sa2_ingame, shenmue_intro | the depth buffer read out on the console, per pixel (needs a depth tap: `p2-offline` writes the tile depth words at the ISP's last pass) |

Because refsw3 equals the console on all 786 frames, a frame that differs from refsw3-offline also differs from the
console. The console gate is still run on its own, for the archives that refsw3 does not reproduce. Those are listed
per test in the dreamcast-tests README (for example `modvol` 187/192 before 2026-11-19, the `faredge` strips,
`zovf`'s 2^128 cells, `detinf`). The gate prints them separately as `refsw3-known` and does not fail on them unless
the RTL is *worse* than refsw3 there.

**As built (M13, `tools/gate/gate_frames_hw.sh`).** Every archive kind is one work item on the shared queue
(`tools/gate/frames_hw_run.sh`, judged by `tools/gate/frames_hw_cmp.py`):
- `fit/hw/<test>`: the whole command stream refsw3-offline was given (`tools/gate/capture_hwstream.sh`: the test's PC
  build exactly as run2.sh's worker makes it, `tee`d into `build/hwstream/<run>/stream.txt`, no render cap) replayed on
  p2-offline into `build/frames-hw/<config>/<run>/`, then `compare2.py <run> ref off -a` unchanged (PVR_TESTS = that
  folder's parent). A region that differs fails unless refsw3-known has it differing in at least as many pixels. A page
  dumped after a VRAM-race render (the stream gives the renders before each page) is reported in the race class.
  `off.crc` against `hw.crc` is reported (input-stale), not gated, as in refsw3-known.
- **Readbacks** (M13 round 2: 36 fit/hw tests search by reading video memory back, `pvrio_read32`: depth2_*,
  depthgaps_*, nantr_*, perpmean_*, zovf_*, zword, zstart, zexfil, probes_zs25z). The PC program computes what it sends
  next, and so the pages it compares (depth2_cneg rows 470 / 471: the last probe the depth is above; depthgaps_zadd page 0:
  the stored depths read out), from the answers it got. The captured stream is the one refsw3-offline's answers drove,
  so its pages are the RTL's only if the RTL answers every readback as refsw3-offline did. capture_hwstream.sh numbers
  each readback on the way to refsw3-offline (`dump32 <addr> <n> <folder>/readback.bin`, which the next one overwrites,
  is also dumped to `rb.<k>.bin`) and keeps each answer's md5 in `build/hwstream/<run>/readbacks.txt`; frames_hw_run.sh
  numbers the replay's readbacks the same way, and frames_hw_cmp.py compares the RTL's k-th answer with refsw3-offline's
  k-th: one check each, a failure each that differs, the race class for a readback after a VRAM-race render. The
  console's own answers are not archived (the console ran its own search), so a readback is compared with
  refsw3-offline, and the pages through it with the console, where refsw3 is the console's (refsw3-known). Before this
  (the first M13 round) the replay deleted the RTL's answers unchecked and only the last answer survived the capture.
- Archived sets (`<test>@<set>`): the same replay; the tables come from regen.py's two ways (a gen.cpp generator is built
  into `build/hwstream/.tools`, not in dreamcast-tests; zmeas's read.cpp too), then the test's reader and
  `compare_archive.py <test> <set> off <folder>`: each measured quantity's DIFFER count no more than refsw3-known's.
  `archive_check.sh` itself is not called: its `model/build.sh` builds the readers inside dreamcast-tests.
- `<scene>.hw.png`: `pvrdmp; render; save`, the frame dumprender.sh dumps (FB_W_SOF1 & 0xfffffc, FB_W_LINESTRIDE x 8
  bytes a line, FB_Y_CLIP's lines) against `framepng.py`'s `to_raw` of the PNG, pixel by pixel (rescore.py's logic).
- `vram_out_<scene>.bin`: `--lax regs; vram; render; save`, all of video memory word by word and the framebuffer
  (polly2dumps.py's `framebuffer`).
- `fit/zdump_data/<scene>.txt`: the dump rendered with `+ztap` (section 7.5); every pixel the console read out against
  the RTL's key in refsw3's bits. The `.zme` files (depthprobe records of the triangles) are not read: the `.txt` holds
  the console's depths. ztap_cmp keeps a tile's last tapped entry (its depth buffer after the render); the two zdumps
  never tap a tile twice, so `tools/gate/ztap_selftest.sh` (`make ztap-cmp-check`, a step of both hw gates) checks that
  rule on synthetic taps (a tile tapped twice, an untapped tile, a key that is no stored depth). frames_hw_cmp.py reads
  ztap_cmp's last line (`<n> of <N> depths`) first: a differing depth is counted as a failure, a tool failure is only a
  run without that line.
Each item has its own folder: a test's is `build/frames-hw/<config>/<run>` (compare2.py's PVR_TESTS layout), the other
kinds' `build/frames-hw/<config>/<kind>/<name>` (a scene's vout and z items run side by side).
refsw3-known (`tools/gate/refsw3_known.sh`, section "tests", "sets", "dumps") covers all four archive kinds; the gate runs
it when the file's header is not the current nulldc3 / refsw3-dirty / dreamcast-tests revision. At `4f3efe15` /
`a932980`, and again at `041577bb` (K-OWN; recomputed 2026-12-15), refsw3 is the console's on all of them (237 tests,
185 sets, 786 frames, 63 vram_out).

#### 7.4.4 The render log: first-difference tokens

refcore's `log <file> [x,y ...]` writes a token stream:
- the frame: `BGTAG`; per tile, `TILE`, `ZCLEAR` / `ZKEEP`;
- the passes: `OPAQ`, `OPAQ_MOD`, `PT`, `PT_CHUNK`, `PT_N`, `TR_PS`, `TR_AS`, `TR_AS_N`, `PASS`;
- per span: `SPAN y x len tag rm`;
- per depth test: `ISP index rm mode depth tag`, `ZFAIL`, `RENDERED`;
- per primitive: `TRIA` / `TRIC` / `STRIP` / `TARR` / `QARR`, `OBJECT`;
- `PIXELS` (the tile's written words).

`p2_core` has a simulation-only tap that writes the same tokens with the same fields, behind `+rendlog=<file>`
(and the `log` command in `p2-offline`). `tools/gate/rendlog_diff.py` aligns the two streams on `TILE` / `PASS` /
`SPAN` / `PIXELS` and prints the first divergence. refcore prints depths with `%f` and corner values with `%a` / `%f`.
Compare those fields within the RTL's own exactness, or use the `PIXELS` and depth readouts. GAP: an exact hex depth
field would need a nulldc3 change, which is the owner's decision.

### 7.5 Debug taps

Taps are simulation only, inside `` `ifndef SYNTHESIS ``, and enabled by plusargs whose names are not prefixes of each
other:

- **`+occlog[=file]`** is the per-clock occupancy trace in polly2-rtl-lite's `POLLY2OCC 1` format:
  - one line `@<cycle> <hex> [v<i>=<n>...]` whenever any unit's 2-bit state (0 waiting for input, 1 busy, 2 blocked
    on output) or a value channel changes;
  - `T` / `X` interval-event tracks for episodes, which are written on the episode's closing edge, so the file is not
    in start order;
  - viewed with `tools/occview` (adapted from polly2-rtl-lite `polly2-core/tools/occview`).

  The occupancy trace is how a timing mismatch is located (section 7.6).

  As built (MT0, `rtl/v1/p2_core.sv`): one trace for the whole core, from p2_core's wires (the units' handshakes and idle /
  busy outputs, listed in the block's header): 27 units (SEQ CTL OLW IPF ISU PCACHE RAST PIX IFB CUT RUNQ SORT STORE TPF TSU
  RSTART PXQ PP TBUF WOUT MEM TEXSTALL PTC IBUF TILEQ ENTQ REGS: every module p2_core instantiates, p2_tbuf and p2_tbuf_ctl sharing TBUF, TEXSTALL
  the pixel pipe's texture stall, p2_hw_check only an elaboration check; p2_isp_buf and
  p2_regs have no output handshake, so their state is 0 / 1 only, IBUF's row barrier showing as PIX / CUT waiting),
  11 values (ISP tile, run queue places, pixel queue pixels and runs, write-out tile, entries, tile queue and entry
  queue records, register writes), `F` lines for the four queues (RUNQ, PXQ, TILEQ, ENTQ), `R` / `D` at each render's `start` and end, event track 0 `TEX$FILL`.
  p2-offline passes it with `P2_PLUSARGS=+occlog=<file>`.
- **`+p2timing`** (MT0, `rtl/v1/p2_core.sv`; p2-offline's `P2_TIMING=1`): one line a render on stderr, `p2: timing isp <c>
  tsp <c> vid <c> ...`, the per-unit clocks and counts the MT milestones read (the block's header lists them), just before
  p2-offline's `p2: render` line.
- **`+isptrace=file`** (MT1, `rtl/v1/p2_core.sv`): the ISP front end's events, a line each, `<clock> <event> ...` on the
  timing tap's clock (STARTRENDER 0): `E` entry taken, `W` walk (address, rm, scan), `O` object out of p2_isp_olw (kind),
  `q1` / `r1`, `q2` / `r2` a C1 / C2 word granted / answered, `A` a primitive into p2_isp_setup (quad, rm), `S` its
  program's end (culled, desc), `H` / `P` a set-up / replayed descriptor to the raster, `L` the raster's last row, `C` a
  run-stream command (rm, end), `I` / `T` the ISP's / TSP's end bit. p2-offline passes it with
  `P2_PLUSARGS=+isptrace=<file>`; the per-object periods of MT1 were read from it.
- **`+rendlog=file`** (section 7.4.4).
- **`+ztap=file`** (M13, `rtl/v1/p2_core.sv`): the depth tap of section 7.4.3. Each entry's tile depths as the ISP leaves
  them (when p2_isp_ctl's `ent_done` pulses: the entry's sweeps, walks and pass feedback complete, the next entry's CLEAR
  not started), a line `ZTAP <tilex> <tiley>` and 32 lines of 32 keys (hex, `p2_zkey_t`), from a shadow of
  p2_isp_buf's depthA write port: it reads none of the buffer's ports and changes no clock. `build/tools/ztap_cmp`
  (`tools/gate/ztap_cmp.cpp`) turns a key into refsw3's `bits` with `tb/common/zkey.h`. p2-offline passes it through
  `P2_PLUSARGS=+ztap=<file>`.
- **`+fbdump[=file]`**: every framebuffer write with its address, as in polly2-rtl-lite `peel_core.sv`.
- Per-unit taps named `+<unit>trace`.

### 7.6 Cycle level: the console timing probes

#### 7.6.1 What exists, and how it was measured

- **`pvr-tests/timemeas`.** REPORT.md and `tables.txt` hold the results; `fit/timemeas_logs/` holds 64 files (`timemeas_run*.log` and per-topic logs);
  `analyze.py` turns the logs into the tables.
  - Method: one tile in the region array, interrupts and display off, and the TSP's end-of-render bit timed from the
    STARTRENDER write with the CPU's cycle counter (5 ns, so 2 counts are one core clock).
  - A poll turn takes 140 ns, so a reading is late by 0 to 14 clocks. Each scene was rendered 11 times in each of
    three runs, and the least is taken.
  - Slopes over 64-256 objects repeat to 0.1 clock; single differences repeat to about 5 clocks.
  - **The timed scenes exist only in the console build** (`#ifdef _arch_dreamcast`; "A PC run draws the pages and
    measures nothing"). GAP: section 7.6.2.
- **`*_races` tests** (accbuf_races, blendpos_races, keepz_races, ptchunkrun_races, ptchunkcarry_races; archived in
  `fit/hw/<test>`). These are pictures that depend on when units run against each other. Some cells are the same in
  every console run; others differ from run to run.
- **`accbuf`** (lines `T end` / `T flush` / `T stall`, console only), **`ptchunkcost`**, **`ptchunklag`**,
  **`optcull`**, **`spansortcfg`**, **`ispcache`**, and timemeas `TM_ORDER` (the "palette clock": each pixel's
  shading time, read from the picture while the CPU rewrites palette entry 0).
- **polly2-data `rendertimes.txt`.** About 65 legacy scenes on a console: STARTRENDER to the last end-of-render
  interrupt, plus the ISP, TSP and video events, in µs. The values are multiples of 0.08 µs (8 clocks). The
  measurement conditions (display on or off, poll loop) are a GAP.

#### 7.6.2 The timing gate

- **Absolute time.** For a timed scene, `p2-offline`'s `tsp` clocks must satisfy
  `0 <= console_least_counts / 2 - (rtl_tsp_clocks + K) <= 14`.
  - `K` is the latency from the CPU's STARTRENDER write to the core's first clock, plus the time from the interrupt to
    the CPU. It is fitted **once**, on the empty one-tile scene (2695 clocks with a 16-bit framebuffer, 3005 with
    0888). Record its value with its derivation in `docs/timing.md`. It is never adjusted per scene.
- **Differences.** Slope scenes (N objects, N = 64..256) must match to within 0.1 clock per object. Single
  differences must match to within 5 clocks, the measurement's repeatability.
- **Races.** In every cell that is deterministic on the console, the RTL's picture equals the archived console
  page: `compare2.py <test>_races ref off`. Cells that vary from run to run are excluded through a per-test list in
  `tb/timing/races_variable.txt`. The list is built from the archived multi-run logs (for example
  `fit/accbuf_logs` runs 4-6). GAP: that list does not exist as data yet.
- **Game frames.** `rendertimes.txt`, with a tolerance to be fixed once its method is known (GAP).
- **The timemeas scenes (As built MT0, option (a), PLAN 5 D7).** dreamcast-tests pvr-tests/timemeas `main.c` built with
  `TM_EMIT` for the PC (`make -C pvr-tests/timemeas emit`: one program a variant, all / cut / order / setupk / sortoff and
  the SPAN_SORT_CFG overrides) prints the console run's command stream, each measured render preceded by `echo T <what>
  a b c d` (palette clock renders by `echo O ...`, their pixels read back and echoed as `R` lines). p2-offline replays
  it; `tools/timing/tm_log.py` makes the console's `T ... W ...` lines from its clocks (counts = 2 x (clocks + K)), which
  analyze.py and order.py read unchanged. The gate: `make timing-harness` (`tools/timing/gate_timing.sh`, PLAN MT0).
- **The stage gates (As built MT1).** `make timing T=<stage>` (gate `timing-<stage>`): the checks of `tb/timing/gate.txt`'s
  group `<stage>` on the scenes they name (abs, diff, slope as above; `mdiff`: the mean of repeats of one difference,
  within 5; a slope point may be a scene's own value; `r<kind>` lines are reported, not gated: a mechanism still GAP,
  PLAN 0 rule 6). `make timing-fit T=<stage>`: the stage's fits, once (isp: `MV_GAP`, p2-offline built per value from
  copies of rtl/v1, `tools/timing/fit_variant.sh`; it fails unless the RTL's value is the fit's). `make timing-mutants
  T=<stage>`: `tb/timing/mutants_<stage>.txt` through `tools/timing/timing_probe.sh <stage>`. MT1's gate, its fit and its
  mutants: docs/timing.md 12. MT2 (`T=ispq`, docs/timing.md 13): a group's scenes come from the stream that has them (the
  all emission, else the cut one); the kinds `runs` (analyze.py table 27's runs left at the ISP's end from two scenes,
  within `RUNS` 5), `fitruns` (a fit's point; never gated by the stage gate, PLAN 0 rule 6: MT2 round 2 gated it, round 3 reverted that), `rfitruns` (a planned fit
  point that is reported: printed with the sum over every point, never fitted on) and `rhidden` (table 24's runs hidden ahead of the shading, reported); `make
  timing-fit T=ispq` fits `RUNQ_N` x `PXQ_PIX` on a grid, then `PXQ_RUNS` at that point (a tie keeps the RTL's) (`fit_variant.sh NAME=value,...`: MV_GAP, RUNQ_N, PXQ_PIX,
  PXQ_RUNS, the packages read from the copy); the probe `timing_probe.sh <group>` serves any stage; `p2_core.sv` is read
  from `$(RTLV1)` (tb/mk/core.mk), so a copy of the tree (a mutant, a fit) can change it.
  MT3 (`T=order`, docs/timing.md 14): not a gate.txt group; the palette clock variants (tb/timing/order.txt names them) run live
  with the palette writes and `tools/timing/gate_order.py` judges the shading order through dreamcast-tests' order.py (gated:
  the window's order on the scenes without an early drain, against runs 38 / 39 / 41; reported: the early drains, the
  SPAN_SORT_CFG overrides, the sorter off); `timing_probe.sh order` is its mutant probe.
  MT4 (`T=setup`, docs/timing.md 16): group `setup`'s scenes come from the all, span2 (T7) and t7b (T7b) emissions; the
  kinds `per` (a per-object cost (A - B) / N from one N, within 0.1 clk an object), `fitper` (a fit's point, reported) and
  `rper`; keys may be signed sums (`A - B - C + D`); T6's palette clock variants (setupk2 sort 0 / 0x101) run live and
  `tools/timing/gate_setup.py` judges the store through dreamcast-tests' t6.py (the RTL's clock a write is the palette
  writes' own period); `make timing-fit T=setup` fits the setup sequence's four sizes one after another (`fit_variant.sh`
  SEQ_BASE, SEQ_TEX, SEQ_BUMP, SEQ_DCALC); `timing_probe.sh setup` runs both.
  MT4 after D21 (a) (docs/timing.md 20): tools/timing/gate_d19.py also gates D19 part 1's sprite table (d19s: `sprite`,
  `dcalcs`, the cuts) and the look-ahead cells with a block in use (`ahead block`); a check outside its tolerance whose key
  is in gate_d19.py's `D22` set prints "(D22 (a): outside the tolerance, reported, gated in MT5): reported" instead of
  FAIL (the owner's D22 (a), 2026-12-14), so the departure stays visible by name and never moves silently; `timing_probe.sh setup` runs every
  d19s cell.
  MT4 after D20 (1) (docs/timing.md 21; D22 (a) decided 2026-12-14: the `D22` set stays reported, gated in MT5):
  tools/timing/gate_kown.py gates K-OWN's readers against the console's archived logs in every configuration (TM_D19's
  palette clock families d19o, TM_D20 runs 76-84, TM_D20B runs 85-100), every readback pixel: refsw3-offline (the pinned
  refcore, tools/timing/kown_ref.sh into build/timing/streams/kown-ref-<emission>.log) on the same emission says which
  pixels refsw3 has as the console has them; those are gated (32 bits where refsw3 matches on 32, the alpha where it
  matches on alpha only, TM_D19's RGB carrying the clock), the rest reported with the RTL's value against both (D20 (2)).
  A split live run's log holds its skipped scenes as "# ... no render" (tm_log.py): gate_kown.py takes a key's clocked
  occurrence. gate_d19.py's family 4 readers are gated against the console in all three configurations (no refsw3 list).
  The text below is the plan as it was.
- **How to obtain the timemeas scenes (GAP, closed by MT0).** The scenes are console-only code, so the RTL cannot replay them
  unchanged. Two options:
  - **(a) preferred.** Ask the dreamcast-tests owner for a PC emission of the timed scenes. Each scene would be
    preceded by `echo T <scene>`, and `p2-offline` answers with `T <scene> <least> <middle>` lines in the console
    log's format, in counts (2 per clock, plus `2K`). `pvr-tests/timemeas/analyze.py` then runs unchanged on the RTL's
    log.
  - **(b)** polly2-rtl writes its own C++ emitter of the scenes against `common/pvrtest2.h`. This is a copy that can
    drift; use it only if (a) is refused.

#### 7.6.3 The clocked reference model

A clocked model gives the debugging reference that refsw3 cannot give. It is the counterpart of caique's
`model/cycle-model` (co-simulated clock by clock by `tb/gate_cycle.sh`) and of shrike4's `rtl/timing-proxy`.

- `model/timing/` holds a C++ model of PIPELINE_SHAPE.md's stages, with queue depths and per-stage costs taken from
  REPORT.md. It is validated against `fit/timemeas_logs` first. It prints per-unit events (tile start and end per
  stage, run and drain events of the span sorter, write-out start and end) with clock stamps, in the format the RTL's
  `+occlog` event tracks use.
- `tools/gate/gate_cycle.sh [-j N] [case ...]` runs model and RTL on the same cases and compares the event streams.
  Its output is caique's: one line per case, a summary in `build/gate/cycle.txt`, exit 0 if every case is clean.
- Once the RTL is validated, the RTL itself becomes the reference. The model never decides an RTL mechanism
  (section 4.7).

### 7.7 Every test must be able to fail: mutants

This is the shrike4, wren7 and caique rule: every mechanism has a planted bug that its test catches.

- `tb/<unit>/mutants.txt` lists the mutants, one per line, in the form
  `<id> | <file> | <exact original fragment> | <mutated fragment> | <probe args> | <what it breaks>`.
- `tools/gate/mutants.py` (after shrike4 `tb/v1_mutants.py`) works as follows:
  - it copies the unit's files into `build/mut/<unit>/<id>/`;
  - it refuses a fragment that does not occur **exactly once**, so a mutant can never silently be the original;
  - it rebuilds with the copy, by overriding the fragment's source-list variable, and runs the probe;
  - only files the build reads **through that variable** can be mutated: a file a makefile names by its literal
    `rtl/v1/...` path (core.mk's `P2_PKG_SRC` packages and `p2_hw_check.sv`, tsp_setup.mk's `TSP_PKG`, the entry queue
    `p2_isp_entq.sv`) is built from rtl/v1 whatever the copy holds, so such a mutant would build unchanged and only show
    as SURVIVED. MT2 round 3: `mutants.py` refuses a whole-tree (`@dir rtl/v1 RTLV1`) mutant of such a file (it scans
    tb/mk/*.mk for literal rtl/v1 paths); edit the value where the build reads it, or give the file its own `@dir`
    variable (as `ZW_DIR` does for p2_zword_pkg.sv). The fit scripts (tools/timing/fit_variant.sh) copy the packages
    themselves and are not affected;
  - the unmodified build must pass every probe first (the control);
  - it exits 1 if the control fails or any mutant survives.
- Leave out equivalent mutants, with a note. Judge coverage by mutants, not by run counts. wren7's random-instruction
  soup looked thorough by count and still missed mechanisms until mutants showed it.

### 7.8 Run time, subsets, sharding, reports

- **The subsample rule** (the owner's, 2026-09-23, repeated for caique): any gate over about 5 minutes runs as a
  subset while iterating, and as the full run once, at the end of a deliverable.
  - Each gate has two targets: `<gate>` is the subset and `<gate>-full` is everything.
  - The subset is defined in a file under `tb/<gate>/subset_*.txt`, with every class represented. It is never "the
    first N".
  - Agents gate on the subset. They never run `-full` unless told to.
  - From M9 on (the owner): each milestone runs the exhaustive `-full` gates as a seeded **sample**,
    `make <gate>-full SAMPLE=<seed>` (`tools/gate/sample_items.py`, `tools/gate/always_run.txt`; PLAN 0 rule 10), and
    the exhaustive runs once, after the last milestone.
  - **The budget** (the owner, MT1): a sampled gate's wall lands near its `SAMPLE_BUDGET` at J 16 (4000 s for
    isp-tile-full, tsp-tile-full, frames-full, frames-hw-full; 900 s sort-full, tsp-run-full). The sample is sized from the
    measured cost of each item (the gate's `build/gate/<gate>/cost.txt`, written by every run): mandatory are the
    `--whole` groups, the always-run items, and **every case family once** (`sample_items.py --unit family`: a family is a
    test's stem, a dump's game, the scenegen seeds; one of its cheaper items drawn at random); the rest are drawn at
    random while the predicted CPU stays within budget x J x 0.85, never an item predicted over 0.8 x the budget alone,
    and `pq.py --deadline` starts a drawn item only while its predicted end is within the budget. The cost file's fifth
    column is the run that measured each item; entries older than the last run and static estimates are scaled by the
    gate's calibration (`#calib`, the measured / predicted wall of such items in the last run, written by the coverage
    step), so a file from another milestone or a busier box does not leave the run far under its budget. A family whose cheapest
    item alone is predicted over 0.8 x the budget is listed and left to the exhaustive run, with its items in every
    group. The summary gives the sample
    (items, weight, families) and its predicted wall, and after the queue the actual wall (`sample: wall predicted ...,
    actual ...`). sort-full keeps every stream case (`--unit case`; it fits its budget).
  - **The calibration** (the owner, MT2; replaces the `#calib` factor above, which swung from run to run): per group and
    family from measured per-item cost. `sample_items.py`'s Model takes every measurement of an item, the cost file's
    entries (the fifth column numbers the run) and its history `build/gate/<gate>/cost.txt.hist` (each sampled run's
    measured items, appended by the coverage step), fits each run's speed per group from the items measured in more than
    one run (the reference: the linked runs' median speed, MT2 round 2; the latest run as the anchor let one slow run
    double every prediction) and predicts an item by its own cost at that speed; an item never
    measured by the same case in another configuration times the case's own ratio of the two (from the quick gate's cost
    file, `--also`: frames-full reads make frames', frames-hw-full make frames-hw'; vary / base runs 1x to 33x by case),
    else the groups' median ratio, else its static estimate times its family's median measured / estimate in the group (3
    or more measured), else its group's. The history survives `gate_begin` (tools/gate/lib.sh). `pq.py` corrects the deadline per group as the queue goes (`<gate>: deadline correction ...`).
    MT2 round 3 (the verifier: measured / predicted still ran 0.35 .. 2.4 by group and day, and a fast run ended at half
    its budget because the queue could only drop draws): the optional items start after every mandatory one (pqlib's
    `tier`; in their random draw order, not longest first: that had spent the budget on the largest draws, 32 of 297 free-running families touched) and `sample_items.py` lists an optional pool of `OVERDRAW` (3) x the budget's
    CPU, so the corrected deadline decides in both directions how many run; the sample's "predicted wall" counts the
    mandatory items and the draws within the budget's own prediction, the coverage's `sample: ran <group>` lines give
    what ran, the families it touched and those it did not. The sample
    and coverage lines print the model per group (the static factor, the runs' speeds) and per group the item seconds
    predicted against measured.
  - **Heavy families** (MT2): a family of an `--every` group whose cheapest item is predicted over 0.25 x the budget is
    covered by that item cut to its first R renders (R from an earlier run's measured prefix a render where there is one:
    a case's renders do not cost alike) (`--reduce <group>:tb|frames`: isp-tile-full's phase-halt cases through
    the testbench's `--renders`, frames-full's base cases through `FRAMES_RENDERS=<R>` of frames_run.sh / frames_cmp.py),
    never dropped; `sample: reduced ...` says which renders and items it leaves out, and `sample: left out ...` per group
    the items, the weight and the families not touched. MT2 round 2: frames-hw-full's tests are reduced too
    (`--reduce test-base:hw`, `test-vary:hw`: frames_hw_run.sh's `FRAMES_HW_CUT=<R>` cuts the stream after its R-th check
    point, a page dump or a readback, and frames_hw_cmp.py compares the pages and readbacks before it; a reduced item's
    VRAM-race renders are checked against tb/frames/races_expected.txt unless the whole item has listed ones, then
    reported as not checked); the gate's pre-filter on the raw last cost is gone. A set (a reader over a whole page set)
    has no reducer: taken whole up to the budget, past it listed and left to the exhaustive run. A mandatory item
    (always-run or a family's) over 0.25 x the budget is cut where its group has a reducer; while the mandatory items are
    predicted over 0.7 of the budget's CPU the dearest reducible ones are cut to one common cap; every group left empty
    gets one cheaper item at random (every configuration touched). An item never measured is drawn at random only while
    predicted at 0.1 x the budget or less (such predictions ran 2 to 5 times short).
- **Progress** (the owner, MT1). Every queue and every mutant gate reports as it goes: `tools/gate/pqlib.py`'s `Progress`
  prints `mutant i/N <unit>.<id> elapsed <s> eta <s>` as each mutant's verdict is decided (`mutants.py`: every mutant
  gate, frames-unit-mutants and timing-harness-mutants included) and `item i/N <group> <id> elapsed <s> eta <s>` as each
  queue item ends (`pq.py`: every gate's queue, the sampled `-full` gates' shards included), to the step's log and to the
  gate's own output (descriptor 3, `P2_PROGRESS_FD`, opened by `lib.sh` `gate_begin`); and keeps one line,
  `build/gate/<gate>/progress.txt`, overwritten atomically (a rename): the step, i / N, the last finished, the running
  ones, elapsed, the ETA (the remaining predicted seconds x slots at the finished ones' rate) and the failures (queues) or
  the mutants caught so far.
- Your own verification runs stay well under a minute. Say how long a run takes when it is more than a few seconds.
- **Sharding.** Every testbench that loops over cases takes `--shard k/N`. The gates put the slices or the cases (a
  case alone is `--shard i/N` with N the list's cases) on one work queue of `P2_J` workers, longest first
  (`tools/gate/pq.py`, PLAN 0 rule 8), each item writing its own log. A merged report decides the result, so a
  failing item does not stop the others (shrike4 `V1_RUN_SHARDS`).
- **Reports.** Every gate writes `build/gate/<gate>/summary.txt`: the revision header of section 2, one line per case,
  and a last line `<gate>: PASS` or `<gate>: FAIL`. Its exit code matches.

---

## 8. The gate scripts to have

All gate scripts live in `tools/gate/`. They are `bash`, find the repository from `$(dirname "$0")`, take `-j N`
and case names, and write to `build/gate/`. Times are estimates, to be replaced by measured ones.

| script / target | runs | pass |
|---|---|---|
| `make units` -> `gate_units.sh [unit ...]` | every unit's quick lockstep (`make <unit>`), then `make lint`, `hw-pkg-check` and `regs-pkg-check`. A few minutes | every unit PASS, lint clean, generated packages up to date |
| `make units-mutants` | every `<unit>-mutants` | the control passes, no mutant survives |
| `make frames` -> `gate_frames_off.sh --subset` | frame vs refsw3-offline (7.4.2) on `tb/frames/subset_tests.txt` (one or two pages per test class) and `subset_dumps.txt` (about 30 polly2-data frames across games and features) | every word of video memory equal after every render |
| `make frames-full` -> `gate_frames_off.sh --full` | every pvrtest2.h test (git-tracked, run2.sh's rule, but dumprender), fit/hw's register-override variants, every polly2-data dump (`.pvrdmp` and legacy), the first 256 renders; `SAMPLE=<seed>`: a seeded sample (PLAN 0 rule 10). Hours | as above |
| `make frames-hw` -> `gate_frames_hw.sh --subset` | frame vs console archives (7.4.3) on `tb/frames_hw/subset_*.txt`: make frames' console pages with a fit/hw archive whose whole stream is short, one set per measuring test, make frames' dumps with a `hw.png` or a `vram_out`, both zdumps, the two shortest readback searches (depthgaps_zadd, depthgaps_detneg); base and +vramvary | every compared region / pixel / reading equal, except where the computed `refsw3-known` differs (not worse there); every readback's answer equal to refsw3-offline's (7.4.3); VRAM-race pages and readbacks in their own class |
| `make frames-hw-full` -> `gate_frames_hw.sh --full` | every `fit/hw` directory at gate time (237 at `a932980`, `*_races` excluded), all 185 archived sets with a reader, all 786 `hw.png` frames, all 63 `vram_out` scenes, `fit/zdump_data`; `SAMPLE=<seed>`: a seeded sample (an item predicted over the budget by itself, a readback search of thousands of renders, is listed and left to the exhaustive run: `FRAMES_HW_MAX_ITEM`; an item may run `FRAMES_HW_TIMEOUT`, 86,400 s). Only this gate's exhaustive run checks the readbacks of those searches: frames-full stops at 256 renders | as above |
| `make frames-unit-mutants` -> `gate_frames_off.sh --unit-mutants` | M13: the M6-M12 mutant lists through make frames' subset (base) | reported: which the frame gate catches, which only their unit gate; the control passes |
| `make timing` -> `gate_timing.sh --subset` | the cycle gate (7.6.2) on the timemeas scenes that can be replayed, the deterministic cells of the `*_races` tests and a few `rendertimes.txt` scenes | as 7.6.2 |
| `make timing-full` | every timed scene and every races cell | as 7.6.2 |
| `gate_cycle.sh` | RTL against the clocked model (7.6.3) | identical event streams |
| `make xcheck` | `--x-initial unique` builds with 4 seeds on the unit subsets and `frames` | identical to the normal build |
| `tools/gate/verify_all.sh` | re-measures every headline number that `rtl/v1/README.md` and `model/HANDOVER.md` state: units, frames subset, frames-hw subset, timing subset, generated-file checks. Tens of minutes | prints each section's verdict and ends `verify_all: OK` or `SOMETHING FAILED` (shrike4 `model/verify_all.sh`) |

The rule from shrike4's HANDOVER applies to every document here: **never trust prose over a number you can re-run.**
A headline number in a doc names the command that produces it.

---

## 9. Console runs

- polly2-rtl does not run the console itself, and keeps no console runner of its own (`tools/hw/` holds a README
  only). Console runs are dreamcast-tests runs: `bash run2.sh <test> hw=<ip>`, then `archive_hw.sh <test>` by the
  dreamcast-tests owner. run2.sh takes `/tmp/pvr_tests/console.lock`, so no two runs ever overlap.
- A question that needs the console becomes an entry in `OPEN_ITEMS.md` (section 11) and a request to the
  dreamcast-tests owner. It says what is measured, which cells, what each outcome would mean for the RTL, and whether
  it is risky (may hang the console).
- Rules learned on the console. Whoever writes the console program must follow them:
  - every wait on the hardware is bounded;
  - a list type is sent only once per page;
  - `run2.sh <test> off` and `run2.sh <test> hw=...` are separate commands, each with its own timeout;
  - a console that stops starting programs needs a manual restart by the user, never a remote reset loop;
  - no two console runs at once.

---

## 10. Synthesis testing projects

The user runs Quartus. Agents prepare the projects and run `make quartus-lint` only. The goal is synthesizable
style plus area and Fmax information. Nothing here has to fit the DE10: polly2-rtl is not cut down to fit, which is
what polly2-rtl-lite is for.

- **Per-unit harnesses, `quartus/timing/<unit>/`.**
  - `mkproj.sh <unit> "<description>" <files...>` writes `<unit>.qpf`, `.qsf`, `.sdc` and `<unit>.files.qip`
    (packages first, then the files, then the hand-written `<unit>_timing.sv`). Copy it from shrike4
    `quartus/timing/mkproj.sh`.
  - Device: Cyclone V 5CSEBA6U23I7. Quartus 17.0.0 Standard. `VERILOG_MACRO "SYNTHESIS=1"`.
  - SDC: one `clk` at 10 ns. Read the real Fmax from the STA Fmax summary.
  - The harness pattern comes from polly2-rtl-lite `quartus/timming_tests` and shrike4:
    - an input register bank that the HPS writes (`wr_en`, `wr_addr`, `wr_data`) drives every input, so the fitter
      cannot fold logic away against constants;
    - every output is captured raw into registers, then XOR-folded into one `digest` pin one clock later, so the fold
      tree is never in a measured path.
  - `lint.sh <unit>...` lints each harness fileset in qip order with `SYNTHESIS` defined.
- **Whole-core harness, `quartus/testing/polly2-rtl/`.** `polly2_rtl_test.sv`, `.qpf` / `.qsf` / `.sdc` /
  `.files.qip`, after shrike4 `quartus/testing/shrike4-rtl` and caique `quartus/testing/caique-rtl`. `make
  quartus-lint` runs from the project directory, so the qip's relative paths resolve as Quartus resolves them:
  ```
  cd quartus/testing/polly2-rtl && verilator --lint-only -Wall ... +define+SYNTHESIS=1 --top-module polly2_rtl_test \
    $(sed -n 's/^set_global_assignment -name SYSTEMVERILOG_FILE //p' polly2-rtl.files.qip)
  ```
- **On the first fit, check RAM inference.** Every buffer must map to M10K / MLAB, not registers (section 4.2).
  caique's first fit had 61 K registers until `aica_ram` was rewritten.
- **Vivado (K26).** `vivado/testing/polly2-rtl/create_project.tcl` parses the same qip fileset, as caique and
  polly2-rtl-lite do. Before a Vivado hand-over, run a declare-before-use check (polly2-rtl-lite
  `agents/scratch/decl_order_check.py` is the existing tool).

---

## 11. Documents and records

| document | holds | style source |
|---|---|---|
| `docs/spec/<unit>.md` | the unit's bit-level rules: formats as widths, rounding direction, operand order, registers, the pinning test per rule, GAPs | written by the spec work |
| `rtl/v1/README.md` | the pipeline, and how each measured cost arises from it, with the measurement and the comparator side by side | shrike4 `rtl/v1/README.md` |
| `rtl/v1/ARCH.md` | files, owners, conventions, each unit's contract (ports, latency, handshake, what it guarantees) | shrike4 `rtl/v1/ARCH.md` |
| `docs/timing.md` | the timing model in numbers: `K`, stage costs, queue depths, each with its probe | timemeas REPORT.md |
| `model/HANDOVER.md` | entry point for a new agent: status table, the ground rules, the environment, work packages with acceptance tests, and how to re-measure (`verify_all.sh`) | shrike4 `model/HANDOVER.md`, caique `model/HANDOVER.md` |
| `OPEN_ITEMS.md` | each open question: what is open, what would close it (console / risky / not measurable), and its tag | shrike4 `OPEN_ITEMS.md` |
| `agents/<role>/` | reports with CONFIRMED / REFUTED / INCONCLUSIVE per claim (caique's swarm rule) | |

Every claim carries a tag. **[M]** measured: a console reading shows it, with the test named. **[I]** inferred: the
simplest structure that explains several measurements. **[G]** guess. **[P]** plausible, not measured. **GAP** not
known. These are PIPELINE_SHAPE.md's tags plus shrike4's.

When a result retracts an earlier statement, mark the old statement **in place** (`[RETRACTED <date>: ...]`). Two
contradictory confident claims must never both stand.

A module header comment must not be trusted over the module body. polly2-rtl-lite's headers were good but several
were provably stale. When a header is wrong, fix it in the same change.

---

## 12. Commits

- Commit only when the owner asks, on a branch named `skmp/<descriptive name>`, in small logical commits.
- Do not commit host details (section 2), built programs, dumps over 1 MB, other projects' sources, or
  `agents/*/scratch`.
- The polly2-data dumps and the dreamcast-tests archives stay where they are. polly2-rtl refers to them by path and
  copies nothing.

---

## 13. GAPs

| # | what is not known | what it blocks | what would close it |
|---|---|---|---|
| G1 | **VRAM timing**: the SDRAM's latency, banks, page and refresh behaviour, and contention with the TA, the CPU and the display reads, as the core sees it | cycle accuracy of texture fetch, parameter fetch and write-out (`vram_model.h` has no measured timing) | console probes (dreamcast-tests TODO D7 "SDRAM and burst settings"); shrike4 `tools/hw/vram-contention` measured the CPU side only |
| G2 | ~~**timemeas scenes are console-only code**~~ **closed (MT0)**: main.c `TM_EMIT` (7.6.2 As built) | the absolute and difference timing gate (7.6.2) | a PC emission of the scenes in dreamcast-tests (7.6.2 option a) |
| G3 | **`K`**: the latency from the STARTRENDER write to the core, and from the event to the CPU, separately from the 0-14 clock poll latency | absolute timing comparisons | fit once on the empty one-tile scene; a console probe that varies the poll loop |
| G4 | **`rendertimes.txt` method**: display on or off, poll granularity, which tool (dreamster pvr-renderer; its source is not in this checkout) | the game-frame timing gate | the pvr-renderer source, or a re-measurement with timemeas's method |
| G5 | **run-to-run variability per cell** of the `*_races` tests, as data (MT0: `tb/timing/races_variable.txt` from the accbuf timing logs and the tests' own descriptions; no multi-run pictures are archived) | the races gate | build `races_variable.txt` from the archived multi-run logs; more console runs where there is only one |
| G6 | refcore's render log prints depths as `%f` | exact depth diffs in `rendlog_diff.py` | a hex field in refcore (nulldc3 owner), or depth readouts |
| G7 | **TA in scope?** `p2-offline` keeps refsw3-ta in C++. TA input arriving during a render (multi-buffered frames) is not exercised: the offline render is synchronous | TA and core overlap timing | the owner's decision on a TA RTL; ta-tests (`compare_dumps.py`) would then be its gate |
| G8 | **What SOFTRESET clears** in the core (tile buffers, the accumulation-buffer swap state, the caches), and what the power-on contents are | the reset contract of 4.4 and the `reset` command mapping in `p2-offline` | a console probe: render, SOFTRESET, then a keep-Z tile that shows the buffer |
| G9 | Display / SPG stalls of the core (about 3 µs per line read; timemeas turns the display off) | timing of renders with the display on (the game frames) | out of the CORE's scope unless the owner says otherwise; then a probe with the display on |
| G10 | ~~The L2 glue (7.3) and `p2-offline`'s link are checked at the symbol level only, not yet compiled~~ **The glue half is closed by M5** (`make refglue-selftest`: compiled and linked, and its phase driver equal to refsw3-offline after every render of the tile subset); `p2-offline`'s link is still symbol-level only | `p2-offline` | its bring-up (M12) |
| G11 | ~~`TM_ORDER` needs timed CPU register writes~~ **closed (MT0)**: p2-offline `P2_TIMED_WRITES=<file>` (tb/frame/p2_rendercore.cpp), the palette clock from `tools/timing/tm_order_writes.py` | the span sorter's order gate (2b) at the clock level | a `p2-offline` option of our own (env `P2_TIMED_WRITES=<file>`: clock / register / value lists); the console scenes as in G2 |
