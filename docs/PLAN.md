# polly2-rtl plan: build order, gates, testbenches, console probes

Role: architect. Revision 2, 2026-11-20, revised in answer to the review of revision 1 (Appendix A). The companion
of [ARCHITECTURE.md](ARCHITECTURE.md), which defines the units this plan builds. The repository rules are
[conventions.md](conventions.md). Unit names, formats, free parameters and the D1-D11 decisions are the
architecture's.

Pins: refsw3 = nulldc3 `skmp/refsw3` @ `041577bb` (refcore clean; K-OWN, PLAN D20 (1); `4f3efe15` before MT4's integration); dreamcast-tests @ `a932980`. M0 and M1 were
built and gated at `708fb8cd`; M1's range wrappers (H10: `p2_fp_rng_add`'s TSP zero rule and MIP flavour,
`p2_fp_rng_recip`'s determinant of 2^126 or more and zero determinant) and `tb/fp/ref_copies.h` were brought to
`4f3efe15` with M2 (`make fp`, `make scaffold` pass there). The specs' edge and depth sections are at `4f3efe15`,
num §4 / H10 too, and since M9 the TSP sections (ARCHITECTURE §0.1b); where they disagree, refsw3 is the reference for
every gate.

## 0. Rules for every milestone

1. **One implementation round each.** A milestone delivers:
   - its RTL files;
   - its testbench (a new one: a new feature gets its own testbench and make target, conv §6.1);
   - its gate;
   - its mutants (conv §7.7).
2. **The gate is a script.** It ends with `<gate>: PASS` or `<gate>: FAIL`, the exit code matching. It writes
   `build/gate/<gate>/summary.txt` with the revision header of conv §2: nulldc3 HEAD, refsw3 dirty hash,
   dreamcast-tests revision, and the runtime-switch check (§1.1). "Done" means the script says PASS. Prose does not
   count.
3. **Quick and full.** The quick gate runs in under a minute and is what agents iterate on. The full gate (`-full`)
   runs once at the end of the milestone (conv §7.8). Its work runs on one queue (rule 8). A gate that takes
   minutes runs under `flock /tmp/polly2-rtl-gate.lock`.
4. **Pass criteria.**
   - **0 mismatches** against refsw3 in every compared field.
   - Archived console sets: equal to the console wherever refsw3 is. **`refsw3-known` is computed at gate time**
     (§1.4), never kept by hand: a region where the recorded refsw3 differs from the console fails only if the RTL
     also differs from refsw3 there.
   - **VRAM-race renders** (ARCHITECTURE §3.2.1) are compared and reported in their own class, never counted as a
     pass or a fail.
5. **Mutants.** The control run must pass and every listed mutant must fail (`make <unit>-mutants`). A milestone
   without mutants is not done.
6. **Nothing is gated on an unmeasured timing rule.** A parameter that is still GAP (ARCHITECTURE §6) is reported,
   not gated, until its probe comes back. A parameter **fitted** on a number does not gate that number. Each fit
   happens once, in the milestone named in ARCHITECTURE §6, and is recorded in `docs/timing.md`.
7. **refsw3 moves.** When a nulldc3 commit touches refcore, the next gate run re-runs `make fp`, the M2 / M3 quick
   gates and `check_ref_copies`, and updates ARCHITECTURE §0.1 if a spec falls behind.
8. **Gates keep the cores busy** (2026-11-21; M7's quick gate had used ~4.5 of 32 cores: 12 static slices, one of them
   holding ispcache). Every gate, quick, full and mutants, and the captures:
   1. **One shared work queue**, not static slices: a free worker takes the next item (`tools/gate/pq.py`, through
      `lib.sh`'s `gate_queue` / `gate_item`; `mutants.py` and `capture_prerender.sh` have their own queue). The
      merged-verdict contract stays: a failing item never stops the others, the merged report decides, PASS iff every
      item passes. An item whose result could depend on the load must fail rather than shrink: every stage's exit
      status is checked (the captures: a test's PC build gives up a readback after 20 s, and a capture whose stream
      program exits non-zero fails, is tried once more alone, and never counts as complete).
   2. **Longest first**, by the cost recorded in the gate's last run (`build/gate/<gate>/cost.txt`: wall and CPU
      seconds per item; `build/pre/<case>/secs` for the captures), else a static estimate.
   3. **Heavy work is split** so that no single item sets the wall time: a case per item, a free-running case per run
      of whole segments when its cost asks for it (`tools/gate/tile_items.py`, §1.3), a lockstep unit testbench per slice
      (`--shard k/N`). A testbench may gain a selector for that (`--renders`); its comparison does not change. An
      item's result must not depend on what ran before it in the process or on J: generators are seeded per case (and
      segment), never per shard or process; where an item boundary may fall is fixed by the testbench (a segment), not
      by the cost or J, so the stimulus a case gets does not depend on the cut. Where a testbench's counts depend on the slicing (a lockstep's idle clocks
      drawn from one generator per process, the checks of the vector files each process loads), the gate keeps the
      recorded slicing for the quick run or reports the slicing-independent number beside the raw one.
   4. **One job budget**: J = `P2_J`, default nproc - 4 but no more than the physical cores (`tools/gate/jobs.sh`: on
      the 16-core, 32-thread box N copies of one testbench item past 16 at once run slower in total, 22 s each at 24 against
      6-8 s at 12-16), for the test items; a mutant build of `make -jB` holds B
      slots of the same J, its probe runs one slot each. The gates' own variables (`FP_J`, `ISP_EDGE_J`,
      `ISP_TILE_J`, `REFGLUE_J`, `*_SHARDS`, `*_FULL_SHARDS`, `*_MUT_NJOBS`) override; each script's header lists its
      own. No Verilator `--threads` (useless at this size, shrike4). **Poles**: where the wall time is set by one
      item that cannot be cut (the quick isp-tile gate's ispcache: 715 s free-running alone, 1294 s beside 15 others;
      its phase-halt run 196 s alone, 814 s beside 15), more workers beside it only slow it; the queue then holds slots
      back so that the other work ends about when the pole does (`tools/gate/pqlib.py`; `P2_POLE=0` turns it off).
      The utilisation of such a gate is low by design; its wall is near the pole's own time.
   5. **Every summary reports its time line**: wall, the summed CPU time, the utilisation CPU / wall / J and the
      slowest item (`lib.sh` `gate_end`), so an imbalance shows.

   A new milestone's gate follows this; a change to the gate infrastructure gives identical counts and verdicts on
   every gate before and after (agents/gates/, 2026-11-21).
9. **The HOLLY die shot** informs unit grouping, module boundaries and RAM sizes, as a tie-breaker: where the console's
   measurements and refsw3 leave a choice, the design takes the one the die's blocks and RAM macros suggest, and says
   so. Console measurements and refsw3 win over it. ARCHITECTURE §3.12 records where the units built so far agree with
   the die and where they depart from it.
10. **Sampled full gates** (the owner, from M9 on). Every quick gate and every mutant gate runs in full each
   milestone. An exhaustive gate (`isp-tile-full`, `sort-full`, any other `-full`) runs as a seeded SAMPLE
   (`make <gate>-full SAMPLE=<seed>`, `tools/gate/sample_items.py` on the gate's own items through pqlib's queue): a
   fresh seed logged in the summary; every case at least once (all phase-halt items, in full; every run stream under
   one SPAN_SORT_CFG), a random subset of the rest (free-running segments, the other configurations, random blocks);
   every item exercising the milestone's own modules in full (`--whole`); the permanent always-run list
   `tools/gate/always_run.txt` (anything that ever failed; a line naming no item fails the sample, and a sort-full
   stream's line comes with the isp-tile-full item that writes the stream); a budget of about 1-1.5 h wall at J 16 over
   the sampled gates (`SAMPLE_BUDGET`, the queue's wall: isp-tile-full 4000 s, sort-full 900 s). The random draws are
   optional items: the queue starts one only while its predicted end is within the budget (`pq.py --deadline`), so a
   slow run drops some instead of overrunning; the mandatory items (whole, always-run, every case) always run, and a
   "sample: WARNING" line says when they alone are predicted over the budget (see D12). Predictions come from the
   gate's cost file, else the static estimates times `SAMPLE_EST_SCALE` (calibrated on every cost file kept, see
   sample_items.py). The coverage, planned and run (items and weight %, per group, the dropped draws counted), is in the
   summary. The exhaustive runs happen once, after the last milestone.
   **The budget, as of MT1** (the owner: MT0's sampled tsp-tile-full and frames-full took ~3.4 h each against 1-1.5 h): each
   sampled gate's wall lands near its own budget at J 16 (`SAMPLE_BUDGET`: 4000 s isp-tile-full, tsp-tile-full,
   frames-full, frames-hw-full; 900 s sort-full, tsp-run-full), sized from the measured cost of each item (the cost file
   every run writes; MT0's verifier ran without them, so every prediction was a static estimate). "Every case" becomes
   **every case family** (`sample_items.py --unit family`: a test's stem, a dump's game, the scenegen seeds; one of its
   cheaper items at random) in isp-tile-full (phase-halt), tsp-tile-full, frames-full and frames-hw-full; sort-full keeps
   every stream (`--unit case`, within its budget). A family whose cheapest item alone is predicted over 0.8 x the budget
   is listed and left to the exhaustive run (frames-full: ispcache, ptchunkq, scalermeas, zword; isp-tile-full: ispcache, scalermeas; MT1); predictions from entries older than the last run and from static estimates are scaled by the gate's calibration,
   the measured / predicted wall of such items in its last run (`#calib` in the cost file). The summary
   gives the predicted wall and, after the queue, the actual. conventions 7.8.
   **As of MT2** (the owner: the one global factor swung, frames-full 1.547 -> 3.329 -> 0.625, isp-tile-full 0.329 -> 0.185 ->
   0.367, and ptchunkq and zword were never drawn): the calibration is **per group and family from measured per-item cost**
   (`sample_items.py` Model): every measurement of an item (the cost file and its history `<cost>.hist`, which every sampled
   run appends) with each run's speed fitted per group from the items measured in more than one run (the reference: the
   linked runs' median speed, MT2 round 2; with the latest run as the anchor one slow run doubled every prediction), an item never measured predicted from the same case in another configuration times the case's own
   ratio of the two (the quick gate's cost file), else by its static estimate times its family's (else its group's)
   median measured / estimate; no global factor. `pq.py` corrects the deadline's predictions per group as the run goes (the measured
   / predicted wall of the group's finished items). A family whose cheapest item is predicted over 0.25 x the budget is
   **covered by a reduced item** (`--reduce`): that item cut to its first R renders (isp-tile-full's phase-halt: the
   testbench's `--renders`; frames-full: frames_run.sh's `FRAMES_RENDERS`), a prefix being exactly the full run's first
   renders; a family of a group with no such cut (frames-hw-full: a page set compared whole) is taken whole up to the
   budget, past it listed and left to the exhaustive run; the summary says what each sample left out (the reduced items'
   later renders and the family's other items; per group the items and weight not drawn and the families not touched).
   **Round 2** (MT2's verifier): frames-hw-full's tests are reduced too, their stream cut after the R-th check point (a page
   dump or a readback: `--reduce test-*:hw`, frames_hw_run.sh `FRAMES_HW_CUT`), and the gate's pre-filter on the raw last
   cost is gone (it had put the always-run test-vary depthgaps_zadd out of the gate: the sample step failed on every seed);
   a mandatory item (always-run or a family's) over 0.25 x the budget is cut where its group has a reducer, never dropped;
   while the mandatory items are predicted over 0.7 of the budget's CPU the dearest reducible ones are cut to one common
   cap, and every group left empty gets one cheaper item (every configuration touched: frames-hw-full's set-vary, png-vary
   and vout-vary had run none). Only frames-hw's sets (a reader over a whole page set) have no reducer.
   **Round 3** (MT2's verifier: measured / predicted still 0.35 .. 2.4 by group and day, and a fast run ended at half its
   budget because the queue only dropped draws): the optional draws are a pool of 3 x the budget's CPU, started after every
   mandatory item in their random draw order, so pq.py's per-group corrected deadline fills the budget on a fast box as it trims it on a slow one;
   the model's per-day error stays (a known limit) and the queue absorbs it both ways (conventions 7.8).

## 1. Testbench architecture

### 1.1 Linking refsw3 (conv §7.3)

| level | how | used by |
|---|---|---|
| **L1** headers | `-std=c++17 -I$(REFCORE)`: `pvr_softfp.h`, `pvr_bits.h`, `pvr_isp_edge.h`, `pvr_isp_depth.h`, `pvr_tsp_plane.h` | M1-M4, M9, M10 |
| **L2** glue | `tb/ref/refcore_glue.cpp` `#include`s `refsw_tile.cpp` and `tb/ref/refcore_glue_lists.cpp` `#include`s `refsw_lists.cpp` (two translation units, as in refsw3-offline: both `.cpp` files include refcore's `TexUtils.h`, which has no include guard; M5), compiled into `build/ref/lib/` with refsw3-offline's FLAGS / INC / DEF (parsed from `$(NULLDC3)/refsw3-offline/build.sh`) plus `-DRenderCORE=RenderCORE_sw`; linked with `pvr_mem.cpp`, `TexCache.cpp`, `threading.cpp`, `-lpthread -lz`; environment in `tb/ref/refcore_env.cpp`; the background key (tb/fp's copy `fp-bgkey`, which cannot see `pvr_regs.h`'s macros) in `tb/ref/refcore_bgkey.cpp`; the API in `tb/ref/p2ref.h` | M5-M12 |
| **L3** process | `refsw3-offline` on the same command stream | M2, M3 (triangle extraction), M12, M13, refsw3-known |
| copies | rules that are local lambdas, statics or template bodies no wrapper reaches, copied **verbatim** into `tb/ref/ref_copies.h` between anchor markers. `tools/check_ref_copies.sh` re-extracts and diffs them on every gate run, and fails on drift (num §7.1) | M1-M12 |

**The copies** (each with its anchor, its source function and the milestone that first needs it):

| copy | source | milestone |
|---|---|---|
| the setup part of `RasterizeTriangle`: Winding / EdgeWinding / cull, the four `EdgeTile::Setup`, RowRange, **the row-31 shift**, `SetFirstRow` | tile.cpp | M2 |
| `CulledBySize`, `CulledByFacing` (static) | tile.cpp | M2 |
| the background key block of `RenderCORE` (`bgZ`) | lists.cpp | M1 |
| `PtChunkTake` and the PT loop of `RenderCORE` | lists.cpp | M7 |
| the `RenderParamTags` loop | tile.cpp | M5 |
| MipSelect's K part (as built: all of it, from the determinant to K8: `tsp-mip-num`, `tsp-mip-k` in the L1 header `tb/tsp_setup/ref_copies_tsp.h`, M9) | plane.h | M9 |
| the `PixelFlush_tsp` lambdas `bumpLight`, `shade`, `mipChoose`, `fade`, and the SupSample block | tile.cpp | M10, M11 |
| the `put` / scaler lambdas of `RenderCORE` | lists.cpp | M5, M12 |

As built (M5, `tb/ref/ref_copies.h`): `core-pt-take`, `core-pt-loop`, `core-rpt` (the whole RenderParamTags body),
`tsp-mip-k`, `tsp-lambdas` and `tsp-super` (with `tsp-head`, `tsp-texture`, `tsp-tail` and `tsp-dispatch`: the whole of
PixelFlush_tsp in pieces), `core-put` (with `core-prev`, `core-writeout`, `core-endframe`: RenderCORE's frame around
the entries) and `core-perp`; the M1 / M2 rows were already in `tb/fp/ref_copies.h` (`fp-bgkey`, `fp-cull`) and
`tb/isp_edge/ref_copies_edge.h`. The self-test runs every copy on every pixel it shades; M9 moved `tsp-mip-k` to
`tb/tsp_setup/ref_copies_tsp.h` beside `tsp-mip-num` (the K part from the determinant on), where M9's graph check and
testbench run them. M10's copy is `tsp-mip-choose` (PixelFlush_tsp's mipChoose lambda alone) in
`tb/tsp_run/ref_copies_run.h`: a lambda local to PixelFlush_tsp, it is included inside `p2ref::mip_choose` in the glue's
translation unit (TcwRaster, MipSelect in scope, PixelFlush_tsp's names bound as there), which the TSP run testbench calls
on every point. M11's copies are `tsp-bump-light`, `tsp-shade`, `tsp-fade` (PixelFlush_tsp's bumpLight, shade and fade
lambdas) and `tsp-super-avg` (the SupSample block's average loop) in `tb/tsp_tile/ref_copies_tile.h`, included the same
way inside `p2ref::bump_light_copy`, `shade_copy`, `fade_copy` and `super_avg_copy` (one P2REF_TILE_* macro each, on an
entry made of the volume's words), which the unit sections of make tsp-tile call on random inputs.

**Runtime switches are pinned** (`tools/check_ref_switches.sh`, run by every gate, result in the summary):
- the environment has `MIP_K` and `MIP_ARITH` unset or `0` (plane.h reads both with `getenv`);
- the glue and refsw3-offline are compiled without `-DFOG_VARIANT`, or with `0` (tile.cpp);
- the `*HW` structs are the ones `p2_hw_pkg` was generated from (`hw-pkg-check`).

**The p2ref API.** These are non-static wrappers in the glue's translation units. Because each includes its `.cpp`
file, every static is in scope. As built (M5; `tb/ref/p2ref.h` is the reference, the sketch below is the plan's): the
punch-through calls are refcore's own steps (`pt_initial`, `pt_begin(chunk size)`, `pt_chunks`, `pt_chunk_start(c)`,
`pt_pass_start(p)`, `pt_final`; `pt_phase_copy` runs the verbatim PT loop); `begin_entry` is RenderCORE's
`ClearFpuCache` and `tilePixelsShaded = 0`; `render_param_tags(rm)` shades through the verbatim copies of
RenderParamTags' body and PixelFlush_tsp (`render_param_tags_core` is refcore's), with a hook a TSP testbench replaces
(`set_pixel_hook`); spans are `SpanRec` (refcore's `Span` is a type local to refsw_tile.cpp); `reset_core` returns every
state that outlives a render to a new process's; `set_isp_pixel` writes a pixel's state (the liveness self-test).

```
namespace p2ref {
  // environment and render
  void     load_state(const char* dir);            // vram.bin (32-bit-area order, mapped through pvr_map32) + pvr_regs.bin
  void     begin_render();                         // what RenderCORE does before its loop (perpVal, rendlog)
  uint32_t read_entry(uint32_t base, RegionArrayEntry* e);
  // ISP phases: the calls RenderCORE makes, one by one
  void clear_buffers(uint32_t bgtag, ZType bgkey);   void clear_status();
  void walk(RenderMode rm, uint32_t list_addr, int left, int top);      // RenderObjectList
  bool list_has_prim(uint32_t list_addr);  void set_opinpt(bool);
  void pt_begin(int chunk_size); void pt_chunk_start(int chunk); void pt_pass_start(int pass); int pt_chunks();
  void pt_initial(); void pt_next_chunk(); void pt_final();
  void save_depth(); void restore_depth(); void peel(ZType k);
  bool more(); void clear_more();
  // SHADE
  int  span_gen(RenderMode rm, Span* out);                 int span_sort(const Span*, int n, uint16_t* order);
  void render_param_tags(RenderMode rm, int left, int top);
  uint32_t tile_pixels_shaded();
  // state taps (depths as StoredDepth: the RTL compares .k; tags as all 32 bits)
  IspPix   isp_pixel(int idx);         // depthA/B/C, tagA/B, stencil, valid, rendered, opTag, refTagC, resPass, resTag, resDepth, everRendered, savedDepth
  uint32_t color(int buffer, int idx); Color offs_kept(); bool alpha_stuck();
  // TSP pieces (non-static already, or wrapped)
  const FpuEntry& fpu_entry(int left, int top, RenderMode rm, uint32_t tag);   // GetFpuEntry
  bool pixel_flush_tsp(bool atest, const FpuEntry&, PixPos, int idx, const Fp& invW, bool inVol, uint32_t tag);
  Color texture_filter(TSP, TCW, const Fp& u, const Fp& v, int level);         // through the dispatch tables
  Color combiner(...); Color bump(Color t, Color o); Color fog(...); bool blend(...);
  void next_tile_buffers();
}
```

As built in M10 (tb/ref/p2ref.h): `interpolate_base(entry, p, W, InVolume, useAlpha)` and `interpolate_offs(entry, p, W,
InVolume)` (refcore's InterpolateBase / InterpolateOffs with pp_CheapShadows from FPU_SHAD_SCALE, as the dispatch chooses
it), `mip_choose(entry, InVolume, q, finer, &level, &dTri)` (the copy above).

**The glue self-test** (`make refglue-selftest`, M5) proves that the glue is refsw3:
- `tb/ref/phase_driver.cpp` walks a render through the p2ref calls, in RenderCORE's order, with a hook at every phase
  boundary (`tb/common/isp_live.h`'s phases).
- It runs the write-out through the `put` / scaler copies in `ref_copies.h` (`p2ref::copy::RenderFrame`: RenderCORE's
  frame from verbatim copies, the entries' phases the driver's).
- Its video memory after each render must equal refsw3-offline's on the frames subset, every word. Every tile-level
  testbench below relies on this. The same comparison runs RenderCORE_sw (the build's control), the driver with the
  verbatim PT loop, and the driver with every dead field scrambled at every boundary (the liveness masks' proof).

### 1.2 Unit testbenches (conv §7.2)

- `tb/<unit>/<unit>_tb_top.sv` is a flat-port wrapper.
- `tb/<unit>/<unit>_tb.cpp` drives one clock at a time and compares every valid output with the reference fed the
  same input, at the unit's declared latency.
- Sections, in this order:
  1. **Directed console facts.** The cases the pinning tests measured, with the console's values as literals,
     independent of refsw3.
  2. **Archived console sets**, read in place from dreamcast-tests by C++ readers (`tools/gate/npz.h`: zlib + the
     `.npy` header; the `.cases.json` with a small JSON reader). Counts are enumerated at gate time and written to
     the summary; the numbers below are those at `b54c934`:

     | set | count | used by |
     |---|---|---|
     | `fit/covmeas_data/*.npz` + `.cases.json` | **115** (96 of them also as `.cov`; 19 only as npz / json, e.g. clattice34modvol, clean34modvol, csliver35zprobe, the `*32strip`, `*33sprite`, caxis31) | M2 (coverage), M3 (the `zprobe` sets) |
     | `fit/zmeas_data/*` | 13 | M3 |
     | `fit/uvmeas_data/*` | 36 | M10 |
     | `fit/mipmeas_data/*` | 10 | M9 (K), M10 (level) |
     | `fit/mipk_data/*.observed.txt` | 4 | M9 |
     | `fit/wmeas_data`, `cmeas_data`, `uvspan_data`, `uvrun_data` | 4, 3, 4, 1 | M10 |

     M10 reads them through `tb/tsp_run/tsp_sets.h` (npz.h, which gained the `<u4` dtype of the sets' `tzbits`):
     uvmeas 24,681,778 readings, wmeas 2,320,996, cmeas 2,340,000 (three sets of 780,000 pixels, a pixel's colour one reading), uvspan
     1,634,195, uvrun 1,170,000, mipmeas 12,504,237.
  3. **Random and edge vectors against the reference.** The vector classes of num §7.2.
  4. **A random stream with random gaps and back-pressure.** No value may change.
- Values are compared as tuples: `neg`, `bad`, `mant`, and `exp` when `mant != 0` (num §1.3). Never as `double`.
  Depths are compared as the 64-bit key.
- The arguments every unit testbench takes: `--seed`, `--n`, `--shard`, `--only`, `--vec`, `--set`, `--trace`.
- **Triangles from console pages.** Many edge and depth tests (faredge_*, hugepos_*, edge2_*, depthgaps_*, zovf_*, nantr_*,
  perpmean_*, zword, depth2_*, trsort_*) are whole pages. `tools/gate/tria_extract.sh <test>` runs refsw3-offline with its render log on
  the test's PC stream. It turns every `TRIA` line (the corners exactly, `%a`) with its `TILE` into a unit vector
  file, `build/vec/<test>.tri`, so M2 / M3 test the edge and depth units on exactly the console's primitives. The
  comparison with the console's pictures happens at frame level (M13).

### 1.3 Tile-level lockstep testbenches (M5-M11)

These sit between unit and frame. They are the main bring-up tool for the ISP and the TSP.

**Inputs.**
- **Pre-render captures.** `tools/gate/capture_prerender.sh <case>` writes `build/pre/<case>/r<k>/{vram.bin.gz,
  pvr_regs.bin}` for each render k, and refsw3-offline's video memory after it, `r<k>/post/vram.bin.gz` (gzipped: a
  game frame is 3 MB that way, not 16; `p2ref::load_state` reads both forms), the first `--max` renders; the max is
  recorded in `build/pre/<case>/max` and a case is captured again when another max would capture other renders (M8).
  Sources:
  - a dreamcast-tests page: its PC stream, with `save` inserted before and after each render trigger (readbacks
    answered by refsw3-offline, as in run2.sh `off`);
  - a polly2-data dump (`dump:<scene>`): `pvrdmp <file>`, or for legacy dumps `regs ...; vram ...`, then the render;
  - a scenegen seed (`gen:<seed>`).
- **Generated scenes.** `tb/gen/scenegen.cpp` is C++ on the refcore headers. It writes region arrays, object lists and
  parameter blocks straight into `emu_vram`, with seeded mixes of:
  - strips with masks, triangle and quad arrays, links;
  - modifier volumes (inside, outside, chains, **culled and bad-corner closing triangles**);
  - PT lists at chunk sizes **0, 1, 2**, 0x20-0x40 and 0x3FF, with culled primitives;
  - **the same parameter block in the OP and the PT list, and ISP_BACKGND_T pointing at a PT block** (PT_MV runs
    with mixed `rendered`);
  - **ISP_BACKGND_T with bits 31:29 set, and 0xFFFFFFFF**;
  - pre-sorted and autosorted translucent lists with ties, and autosort lists longer than the translucent cache;
  - keep-Z chains, no-writeout entries, empty keep-Z entries spaced far apart;
  - edge-case corners: ±0, denormals, 2^127, ±inf, NaN, slivers, points, far corners (steps of 2^123 and more, first
    row 28..31, 32·sx near 2^131 and 2^132: the gen3 class of agents/nulldc3/hunt/faredge; column steps below zero
    at multiples of 2^124..2^127, the edge2 class), points and tiny triangles with the top corner in row 31.
- **Subsets** (conv §7.8), in `tb/tile/subset_*.txt`: about 30 dumps across games and features, one or two pages per
  dreamcast-tests class, and 200 scenegen seeds. The full set is every dump, every page, and 5000 seeds.

**Liveness masks** (`tb/common/isp_live.h`). A field of `IspPix` is compared only where refsw3's value is live, so
the RTL's storage sharing and its per-phase rules are not reported as differences. The table below is the plan's; the
masks as built (M5) are narrower for depthB / tagB in the translucent sort (live after PEEL only), `rendered` (to
PT_MOD) and wider for resTag / resDepth (pixels with `rendered` or `everRendered`: PT_FINAL takes the key an earlier
chunk resolved), and the self-test's scramble mode proves them sound (`tb/ref/mutants_live.txt` has this table's
resTag row as a mutant):

| field | live |
|---|---|
| depthA, tagA, stencil, valid | always |
| depthB, tagB | PT phases (PT_INIT to PT_FINAL) and TR autosort (from the first PEEL) |
| depthC, refTagC, opTag, everRendered, `resPass` (as `rcur` / `rlp`) | PT phases |
| rendered | from PT_INIT to the entry's end |
| resTag, resDepth | PT phases, pixels with `rendered` only |
| savedDepth | TR autosort, from SAVE to RESTORE |

**ISP tile testbench** (`tb/isp_tile`, M6-M7). The DUT is the ISP. It has two modes.
- **Phase-halt mode.** `p2_isp_ctl` has a simulation-only phase halt: it stops at each phase boundary and the
  testbench resumes it. The testbench walks the region array itself and feeds entries.
  - For every entry it runs the p2ref phase on the reference, then lets the RTL run the same phase. At every phase
    boundary it compares the live fields of all 1024 pixels through the debug read port.
  - SHADE passes: the RTL's cut runs must equal `p2ref::span_gen(rm)` run for run, including `vmask` and `pmask`
    (from the state), `rm`, the epoch, `eop` and `eoe`.
  - PT feedback: the testbench calls `p2ref::render_param_tags(PT)`, derives each pixel's outcome (run-only / fail /
    pass) from the reference state before and after, and feeds `p2_fb_t` messages to the RTL in the RTL's run order,
    then PASS_DONE.
  - `shaded_any` must equal `tile_pixels_shaded() != 0`.
- **Free-running mode** (no halt). Entries run back to back, as in `p2_core`. The testbench pops the run stream with
  random back-pressure (stall probability and burst length per seed), and answers PT passes from the reference
  outcomes after a random delay. Compared:
  - every run item in order, against the reference's `span_gen` of the same pass. The cutter reads each row only once,
    and a barrier error makes it read a row the next epoch has overwritten, so a barrier bug shows here;
  - the entry records in `p2_entq`;
  - the live fields of all pixels at the render's end.

  This is the mode that exercises the row barrier, the cutter running beside the next epoch's raster and sweeps, and
  pcache's replays.

  **As built (M6, `tb/isp_tile`).** The phase-halt mode runs inside the M5 phase driver: `isp_tile_ref.cpp` (compiled
  with refsw3-offline's flags beside the L2 glue) wraps `p2drv::render` and `p2ref::isp_pixel`, so the Verilated side
  (`isp_tile_tb.cpp`) never includes libswirl. At the driver's Z hook the testbench feeds the entry the driver read to
  `p2_isp_ctl` and runs the RTL to its halt; at OP and OP_MOD to the next one; at each it compares the live fields
  through `p2_isp_buf`'s debug row port and checks that the RTL halted in the same phase; at OP_SHADE the RTL must end the
  entry. Phases M6 does not have run on the reference only; **resync**: before a keep-Z entry that follows an entry
  with such a phase (and before a case's first keep-Z entry), the testbench writes the reference's state at the end of
  the entry before into the RTL's buffers through the debug port (counted in the report). A CLEAR entry needs none: it
  writes every field M6 compares. Otherwise the state carries from entry to entry and render to render. A phase that
  takes more than `--phase-limit` clocks fails. `--vramvary S` (or `+vramvary=S`) varies the VRAM model.

  **As built (M7, the same testbench).** Every phase runs and is compared; there are no resyncs any more (the case's
  first render starts with the reference's whole state written into the RTL's buffers, every field, through the debug
  port). At each boundary the fields `tb/common/isp_live.h` calls live are compared (resPass as the RTL's `rcur` / `rlp`
  against `resPass == PtPass` / `PtPass - 1`). The testbench is the TSP: it pops the run stream with a random stall
  chance and burst length per case. The reference's runs are refsw3's `SpanGen` of the pass (`p2ref::span_gen`) with
  the masks from the state before the SHADE (the PT pass's from the PT_WALK boundary); **the pre-sorted passes**, which
  refsw3 shades inside its walk, come from refsw3's own render log (`rendlog` pointed at a memory stream from the
  boundary before TR_PS: RenderParamTags' PASS / SPAN lines, put back in raster order). **The PT outcome** of a pixel:
  run-only if it was `rendered` before the SHADE, pass if it is after, fail otherwise; the testbench sends them as
  `p2_fb_t` messages as the runs come, then PASS_DONE. The eoe is checked where ctl's rule puts it (the SHADE it knows
  to be the entry's last, else END's null item), the entry records as p2_entq gives them (popped when their eoe item
  has been), and at END the PT chunk, pass and SHADE and the sort pass counts against the hooks'. `--op-only` keeps
  M6's scope (Z, OP, OP_MOD compared): `make isp-tile-op` runs it so.

  **Free-running mode (`--mode free`).** The reference renders first (through the same phase driver, the hooks
  recording each entry's non-empty passes with their runs, masks and PT outcomes, its record and counts); then the RTL
  runs with no halt, the entries fed as fast as ctl takes them, and the stream is checked as it comes: each run against
  the next expected one, `eop` on each pass's last run, one eoe per entry (on its last pass's last run or as a null item
  after it), the epoch; the PT passes are answered from the recorded outcomes after a random delay. At the render's end
  the live fields of all pixels (depthA, tagA, stencil, valid) are compared.

  **As built (gates on one queue, PLAN 0 rule 8, 2026-11-21).** The gates run a case per work item (`--shard i/N`, N
  the list's cases), so the generators are seeded from the case's index in the list: phase-halt's back-pressure (as
  before) and now its VRAM model's variation too (it had run on from case to case in a shard); a reset also clears the
  TSP side's stall and feedback counters. In free-running mode a case runs in **segments of 8 renders**: within a
  segment the RTL carries its own state from render to render (as before); at a segment's first render (8, 16, ...)
  the RTL is reset, the reference's whole state written in (as for a case's first render), and the back-pressure's and
  the VRAM model's generators restart from the case and the segment (segment 0's are the case's, as before). A
  segment's numbers, clocks included, then do not depend on what ran before it in the process, and `--renders A-B` (A a
  segment's first render) runs a case's segments A .. B alone (the renders before on the reference only), so a costly
  case of the full gate is cut into several items wherever the cost asks, with identical results. Every case of the
  quick gates has at most 8 renders: one segment, its state carried throughout, as M7's testbench ran it.

**TSP tile testbench** (`tb/tsp_tile`, M9-M11).
- The DUT is the TSP side: store, pfetch, setup, ALU, run start, pixel queue, pixel pipe, texture, and the tile
  buffers. The write-out is excluded.
- For each SHADE pass of each entry the testbench takes the reference's runs, `span_gen` + `span_sort`, converted to
  `p2_rs_t` with flags. It feeds them to the RTL.
- The reference shades the same pass pixel by pixel through the verbatim copy of `RenderParamTags`'s loop, which
  calls `p2ref::pixel_flush_tsp` (`ref_copies.h`, drift-checked).
- Compared:
  - every tile-buffer word after every pass (debug mode: after every pixel, the word at `idx`);
  - the PT outcome per pixel;
  - `offsKept` and `alpha_stuck` at each pass end.

**As built (M11, `tb/tsp_tile`; make tsp-tile).** The DUT is `p2_tsp_tile_tb_top`: M9's store, fetch, setup and ALU, M10's
run start and pixel queue, the pipe `p2_tsp_pp` (P0-P11) and `p2_tbuf`, p2_mem with the VRAM model. The reference
(`tsp_tile_ref.cpp`) renders each render of a capture through the M5 phase driver first, recording through two hooks the
glue gained (`p2ref::set_pass_hook` around every `render_param_tags`, and M5's pixel hook): every entry (its tile, which
store is buffer 1 at its start), every SHADE pass's runs in TSP order (`span_gen` + `span_sort` of the state before it,
vmask / pmask from that state), every pixel (index, run-only, the alpha test, the write: buffer and word, or none) and
after each pass offsKept, tspAlphaStuck and a hash of both buffers. **The pre-sorted passes** reach the hook because the
testbench links its own lists half of the glue, `tb/tsp_tile/refcore_glue_lists_rpt.cpp`, which routes refsw_lists.cpp's
RenderParamTags calls (the walk's, after every pre-sorted triangle) to `p2ref::render_param_tags`, i.e. through the
verbatim copies of the loop and PixelFlush_tsp that the frames self-test proves (§1.1). Then the RTL runs the render's
items: each pass's runs as `p2_rs_t` (eop on a pass's last run; eoe on the entry's last item or on a null item after it, at
random), the entries' records, the registers (PALETTE_RAM, FOG_TABLE through their write ports), random gaps, random
feedback back-pressure, random holds of the pipe, random secondary-port reads (each checked against the testbench's
model of buffer 2). Checked in the RTL's order: every pixel leaving P10 (index, run-only, the alpha test, its write or
none), every feedback message, after every pass every word of both buffers (the testbench's shadow of the RTL's buffers,
kept from the write tap, against the reference's hash), the stuck alpha (as the pass's eop point leaves P10), offsKept (as
it leaves P7), and at every render's end every word read back through p2_tbuf's debug port and offsKept. The buffers swap
where refsw3's do (between entries, with the pipe idle: M12's controller does it from then on). A case's first render
starts from the reference's buffers and offsKept (loaded through the debug ports); state carries from render to render;
the generators are seeded per case and render (so `--renders A-B` cuts a case anywhere, the renders before on the
reference alone). **VRAM-race**: a render whose C4 reads touch a 64-bit word its write-out changed (refsw3 texturing from
the framebuffer as written so far, the RTL from the render's start) has its differences counted in their own class.

### 1.4 Frame testbench: `p2-offline` (conv §7.4)

- refsw3-offline's sources, minus `refsw_lists.cpp` and `refsw_tile.cpp`, plus `tb/frame/p2_rendercore.cpp` and the
  Verilated `p2_core`.
- One persistent core per process: tile buffers and `offsKept` carry across renders.
- The VRAM model serves the core from `emu_vram` (§1.6).
- Timing line on stderr: `p2: render <n> isp <clk> tsp <clk> video <clk> vramrace <words>`; with `P2_TIMING=1` (MT0) a
  `p2: timing ...` line before it (the per-unit clocks and counts, p2_core's `+p2timing` tap).
- Hung render: `p2: render <n> did not end` after `P2_CLK_LIMIT`.
- dreamcast-tests' scripts run unchanged:
  `NULLDC3=<polly2-rtl>/tools OFFLINE_TOOL=p2-offline OFFLINE=<polly2-rtl>/build/p2-offline PVR_TESTS=<polly2-rtl>/build/pvr_tests`
  (conv §7.4.1).
- **Dual mode** (`make p2-offline-dual`) also links the L2 glue. It renders on a copy with `RenderCORE_sw` first, and
  reports the first differing word with its tile and pixel.
- **refsw3-known, computed** (`tools/gate/refsw3_known.sh`, run when the recorded nulldc3 revision changes). It runs
  refsw3-offline at the recorded revision over every console archive the hw gate reads, with `compare2.py <test> ref
  off`, `archive_check.sh` and the frame comparisons. The result is `build/gate/refsw3_known.txt`: per test, page and
  region, where refsw3 differs from the console, stamped with the revision. The hw gate refuses a stale file.
  (faredge was 1,330 / 1,340 before `6784ea3d` and is exact now; a hand-kept list would have been wrong the same
  day.)
- **Comparisons.**

  | gate | how |
  |---|---|
  | `gate_frames_off.sh` | `save` after every render; all 8 MB of video memory, word by word, against refsw3-offline (conv §7.4.2); VRAM-race renders reported separately |
  | `gate_frames_hw.sh` | `compare2.py <test> ref off`, `archive_check.sh`, `framepng.py raw` against `<scene>.hw.png`, `vram_out_<scene>.bin`, and `fit/zdump_data` through a depth tap (the key converted to refsw3's `bits` by `tb/common/zkey.h`) (conv §7.4.3). **Every directory of `fit/hw` is enumerated at gate time** (219 at `b54c934`, `*_races` excluded) |
  | `tools/gate/rendlog_diff.py` | aligns `+rendlog` against refcore's `log` on TILE / PASS / SPAN / PIXELS (conv §7.4.4) |

  As built (M13): `gate_frames_hw.sh` enumerates 237 `fit/hw` directories at `a932980` (`*_races` excluded), 185
  archived sets (every set of a test with a reader; uvrun has none), 786 `hw.png`, 63 `vram_out` and the two zdumps;
  `archive_check.sh`'s steps are run, not the script (its `model/build.sh` builds inside dreamcast-tests), conventions
  7.4.3 As built. refsw3-known has the sections tests, sets and dumps; the hw gate runs `refsw3_known.sh` itself when the
  file is not of the current revisions (computed at gate time). A test that searches by readbacks (36 fit/hw tests)
  also has every readback's answer compared with refsw3-offline's (conventions 7.4.3 "Readbacks", M13 round 2): the
  stream after a readback is what the PC program computed from refsw3's answer, so its pages are the RTL's only where
  the RTL answers alike.

### 1.5 Cycle testbench (MT0-MT9)

- **The timing gate** (conv §7.6.2), for a timed scene:
  `0 <= console_least_counts / 2 - (rtl_tsp + K) <= 14`.
  - `K` is fitted **once**, on the empty one-tile scene (2695 clk at 16 bpp, 3005 at 0888), and recorded in
    `docs/timing.md`.
  - Slopes (N = 64..256 objects) within 0.1 clk an object. Single differences within 5 clk.
  - **Approved by the owner 2026-12-08 (MT2, decision D14):** the runs still to shade when the ISP ends (analyze.py table 27,
    `runs` rows of tb/timing/gate.txt; `RUNS` in tools/timing/gate_timing.py) within **5 runs**. Neither tolerance above
    applies to a run count; 5 is the ispq fit's own worst residual (4.3 runs, docs/timing.md 13.3) rounded up, i.e. the
    resolution the fitted sizes reach on the console's numbers, not the console's repeatability (5 clk of lead is ~0.15
    runs at 1041 clk a tile). The MT2 gate's runs rows pass only with it (the 565 background row at 3.9 runs).
- **Timed scenes.** The timemeas scenes exist only in the console build (GAP conv G2). Option (a): ask the
  dreamcast-tests owner for a PC emission (D7). Option (b), the fallback: `tools/timing/tm_emit.cpp`, our own emitter
  against `common/pvrtest2.h`, kept small and checked scene by scene against `pvr-tests/timemeas/main.c`.
- **Timed register writes** (conv G11), for TM_ORDER (the palette clock). `P2_TIMED_WRITES=<file>` holds
  clock / register / value lines, which p2-offline applies while it clocks the render.
- **Races: two lists, kept apart.**
  - `tb/timing/races_variable.txt`: cells that vary **from run to run** on the console, built by
    `tools/timing/races_var.py` from multi-run logs (`fit/accbuf_logs` runs 1-6, and the multi-run logs requested in
    §4). These cells are never compared.
  - `tb/timing/races_expected.txt`: **deterministic** cells the RTL is expected to miss **because a mechanism is not
    yet fitted**, each line keyed by its probe, e.g. `T12 ptchunkcarry_races page* kind k=0..5 all`,
    `T12 ptchunkcarry_races kind k=6,7 first-row and after-empty cells`, `T11 accbuf_races ...`. `docs/probes.txt`
    records each probe's status. The gate fails if a probe is marked landed and its lines are still there, or if a
    listed cell starts to pass (the list is stale).
  - Every other cell of a `*_races` test must equal the console page (`compare2.py <test>_races ref off`).
- **The blendpos statistic** (MT8, scriptable). For every tile of `fit/hw/blendpos_races` that the console damaged,
  `d_t` = the first pixel (row-major index 0..1023) that differs from refsw3's picture. That gives the console sample
  C (one archived run; more runs if §4's request is met). The RTL sample R is the same over three runs with
  `+vramvary` seeds 1, 2, 3. PASS iff:
  - the median of R is within 64 px of the median of C;
  - every `d_t` of R lies in `[min C - 64, max C + 64]`;
  - the fraction of damaged tiles in R is within 10 points of C's.
- **`+occlog`** per-unit occupancy traces (conv §7.5) localize a timing mismatch.
- **`model/timing`** (optional, MT0): a C++ clocked model of ARCHITECTURE §5, validated against REPORT.md. It is a
  debugging reference for `gate_cycle.sh` and never decides an RTL mechanism (conv §4.7).
- **As built (MT0, 2026-11-26; timing.md §11).**
  - The timed scenes: dreamcast-tests timemeas `main.c` `TM_EMIT` (D7 (a)), `make -C pvr-tests/timemeas emit`: one PC
    program a variant (all, cut, order, setupk, sortoff, and the SPAN_SORT_CFG overrides); `tools/timing/tm_item.sh` runs
    renders of one through p2-offline (`P2_RENDERS` skips the others; items cut at scene boundaries by
    `tools/timing/tm_items.py`), `tm_log.py` writes the console's log format, `gate_timing.py` checks and tabulates.
  - The fits: the plan's 3005 / 2695 / 2755 are REPORT's rounding; the archived least is 2998.5 / 2686.5 / 2745.5. K = 319
    fitted on the 0888 tile; and, since the write-out's format dependence needs a per-line row cost (ARCHITECTURE §3.2.1
    had `VR_ROW` "fitted later"), `VR_ROW` = 10 fitted once on `clip 0 - clip 4` (the 0888 write-out's excess over its
    reader, 311 clk), before K. Both in `tb/timing/k.txt`; the timing runs only (`P2_VR_ROW`), the functional gates keep 2.
    The 16-bit and 888 tiles are then checks, not fits (residuals 11.5 and 9.5).
  - The gate also checks the cutter (one clock a run: the slope over 64 .. 384 runs and cut k 0 - 5's single
    differences), which is what the planted mutant fails; cut k 6, 7 are reported (MT2).
  - The race lists: `races_variable.txt` from fit/accbuf_logs (timing lines; no multi-run pictures are archived, so the
    picture cells are the ones the tests' descriptions call run-variable: accbuf_races, blendpos_races);
    `races_expected.txt` from the RTL's run (T11 7 cells, T12 1,683); `tools/timing/races_check.py` (static in
    timing-harness, against an RTL run in timing-report).
  - `P2_TIMED_WRITES` (tb/frame/p2_rendercore.cpp): `<clock> <register offset> <value>` lines, `@<render>` sections, one
    write a clock through the register port; the palette clock from `tools/timing/tm_order_writes.py` (one write every
    12.24 clk, the console's mean rate). `+occlog` (27 tracks: every module p2_core instantiates, the queues RUNQ / PXQ / TILEQ / ENTQ with `F` lines) and
    `+p2timing` in p2_core (conventions 7.5).
  - Not built: `model/timing` (optional).
- **MT1** (2026-12-03): K re-fitted on the same empty tile after MT1's list-head scans moved it (**269**; VR_ROW 10 again),
  every MT0 check re-run (timing-harness PASS); the stage gates `make timing T=<stage>`, `make timing-fit T=<stage>`,
  `make timing-mutants T=<stage>` (conventions 7.6.2); MT1's in docs/timing.md 12.

### 1.6 The VRAM model (ARCHITECTURE §3.2.1)

- Two halves, latency `VR_LAT`, row cost `VR_ROW`, optional refresh and display stalls.
- Requests take effect at grant: writes commit, reads sample.
- **The hazard detector** marks a render VRAM-race when a word written by C5 is also read by C0-C4 in the same
  render. The `p2:` line reports it. Every gate puts such renders in their own class.
- `+vramvary=<seed>` (random latency) is run on every functional gate. It must give identical values on every render
  not marked VRAM-race; only the clocks may differ.
- `VR_LAT` sweeps (1, 4, 8, 16) on the frames subset from M12 on, with the same rule. (As built: M12 ran 8, 1 and 16; M13 added
  4: make frames' configurations are base (8), vary, lat1, lat4, lat16. frames-hw runs base and +vramvary: the sweep is
  make frames'.)

## 2. Milestones

| id | title | depends | gate (quick) |
|---|---|---|---|
| M0 | scaffolding | — | `make scaffold` |
| M1 | numerics primitives (M1a / M1b / M1c) | M0 | `make fp` |
| M2 | ISP edge path (with the swamp and the big-edge walk) | M1 | `make isp-edge` |
| M3 | ISP depth path (`4f3efe15`: the sample point, the zero rule everywhere, the 2^126 determinant) | M1 | `make isp-depth` |
| M4 | ISP setup sequencer (generated programs) and row stepper | M2, M3 | `make isp-setup` |
| M5 | tile-harness infrastructure (glue, copies, captures, scenegen, refsw3-known) | M0 | `make refglue-selftest` |
| M6 | ISP tile: list walk, fetch, opaque, modifier volumes | M4, M5 | `make isp-tile-op` |
| M7 | ISP tile: OpInPt, punch-through, translucent, cutter, primitive cache | M6 | `make isp-tile` |
| M8 | run queue and span sorter | M7 | `make sort` |
| M9 | TSP fetch, set-up store, plane setup, mip K | M1, M5 | `make tsp-setup` |
| M10 | run start and pixel values (planes, divide, colour, mip level) | M9 | `make tsp-run` |
| M11 | pixel pipe: texture, shading, fog, SupSample, blend | M10 | `make tsp-tile` |
| M12 | tile buffers, write-out, sequencer, `p2_core`, `p2-offline`; frames subset | M7, M8, M11 | `make frames` |
| M13 | all frames, console archives | M12 | `make frames-hw` |
| MT0 | timing harness | M12 | `make timing-harness` |
| MT1 | ISP timing | MT0 | `make timing T=isp` |
| MT2 | cutter, run queue, ISP lead | MT1 | `make timing T=ispq` |
| MT3 | sorter order | MT2 | `make timing T=order` |
| MT4 | TSP setup and store | MT2 | `make timing T=setup` |
| MT5 | run start, shared ALU, pixel queue | MT4 | `make timing T=span` |
| MT6 | pixel pipe and texture | MT5 | `make timing T=pixel` |
| MT7 | tile buffers, write-out, tile overlap | MT6 | `make timing T=tile` |
| MT8 | races | MT7 | `make timing T=races` |
| MT9 | whole frames and hangs | MT8 | `make timing-full` |
| MQ | synthesis testing projects (after M12, beside the timing work) | M12 | `make quartus-lint` |

### M0. Scaffolding

**Deliverables.**
- The top `Makefile` with `tb/mk/*.mk` fragments, path variables (conv §2) and VFLAGS (conv §6.1).
- `tools/gen/gen_hw_pkg.cpp`: C++ on the refcore `*HW` structs, printing `rtl/v1/pkg/p2_hw_pkg.sv`, including
  EdgeHW `blockMax` and `walkExp`.
  - Also: elaboration checks that fail if a mode switch (`range`, `startOnSlopes`, `macOrder`, ...) leaves its
    hardware value.
- `tools/gen/gen_regs.py`, giving `p2_regs_pkg.sv` (from polly2-rtl-lite's `gen_pvr_regs.py`, reuse §4.2).
- `p2_pkg.sv` with the types of ARCHITECTURE §2 (32-bit tags, `p2_zkey_t`, `p2_rs_t` with flags).
- `p2_zword_pkg.sv` with its function signatures only.
- `tb/common/p2tb.h` (`Fails`, arguments, shards), `tb/common/zkey.h` (key to refsw3 `bits`).
- `tools/check_ref_copies.sh`, `tools/check_ref_switches.sh`.
- `make lint` on an empty `p2_core` shell.

**Gate.** `make scaffold` runs:
- `hw-pkg-check` (regenerate and `cmp`);
- `regs-pkg-check`;
- `lint` (`-Wall`, 0 warnings);
- `check_ref_copies` (an empty list is fine), `check_ref_switches`.

It prints `scaffold: PASS`.

**Mutants.** None. M0 holds no mechanism.

### M1. Numerics primitives

The whole of num §6 and §7, in three rounds, with H7a and H14 taken from refsw3 `708fb8cd` (ARCHITECTURE §0.1,
§3.11). RTL is in `rtl/v1/lib/fp/`, one module per primitive (num §7.1), tested against L1 and verbatim copies.

| round | primitives | gate |
|---|---|---|
| M1a | H1 lzc, H2 cut, H3 cut_below, H4 inputs, H5 mul, H6 add (24/25, 24/53), H8 recip24, H9 cmp, H10 range wrappers (edge, **depth at `708fb8cd`** with the zero rule and the per-operation limits, TSP, mip) | `make fp-a` |
| M1b | **H7a `fp_swamp`**, H7b tsp_half_line, H7c mip_minor_sub, H11 floors, H12a value norm, H12b depth block, **H14 `p2_zword_pkg`**: `key32`, `bits`, `between`, `from_fp`, `big`, `neg`, `flat`, `saturated`, `regdepth`, `bgkey` | `make fp-b` |
| M1c | H13 divider (ROM generated from the header string and the formula by `tools/gen/gen_recip_rom.cpp`), H15 colour round; ROMs: SIN / COS (tsp App. B), dither | `make fp-c` |

**Gate.**
- `make fp`: every primitive in quick mode, 0 mismatches, under 60 s in total.
- `make fp-full` once per round: the exhaustive sweeps of num §7.3, and for the new pieces:
  - `key32` and `bgkey` over all 2^32 words;
  - `regdepth` over all 2^30 register values;
  - `neg(E, M)` over E in -122..128 and M in [-2^23, 0);
  - `from_fp` / `big` on every 19-bit mantissa at every exponent;
  - recip over 2^23 x 3 x 2; `recip_mant` over all 32768; `from_bits` / `from_single` over 2^32.
- Every reference `exp` must be asserted to fit 10 bits (G11). Every unreachable clamp is asserted never to act (A4).
- The representation contract (num §1.3) is checked on every output tuple.

**Mutants (at least one a case class).**

| primitive | mutants |
|---|---|
| H6 | reach 25 to 24; drop with borrow; cancellation to -0; both-zero sign OR |
| H7a | swamp at `>= 2^127`; the swamp value finite (2^128, so it no longer drops a finite operand); saturation to 2^128 |
| H7b | the 62-bit truncation off |
| H8 | a rounding reciprocal |
| H10 depth | the zero rule off; the zero rule at 1.5 x 2^-126 inclusive; a zero sum keeping -0 |
| H12a | the -128 floor off; truncation toward zero |
| H13 | one `c` digit flipped; the 17-bit floor to 16 |
| H14 | `neg` rounding toward zero instead of down; the window's bottom with a carry (no 0x7fffe0); `between` offsets swapped above / below the window; `big` as `saturated`; `regdepth` without the wrap; `bgkey`'s E floor of 6 removed |
| H15 | half-up to truncate |

### M2. ISP edge path

**Status (2026-11-20): done.** `rtl/v1/isp/` (p2_isp_edge_setup, _det, _line, _cross, _block,
p2_isp_rowrange, p2_isp_edge_raster, _row and the p2_isp_fadd / fmul / fsw wrappers), `tb/isp_edge/` (lockstep with
refsw3 `4f3efe15`; directed literals including the console pages of faredge_*, hugepos_a, edge2_* compared pixel by
pixel), `tools/gate/gate_isp_edge.sh`, `tria_extract.sh`, `tria_conv.cpp`; `make isp-edge`, `isp-edge-full` and
`isp-edge-mutants` pass, as do `make scaffold` and `make fp` after the M1 range wrappers' move to `4f3efe15` (Pins).
Results in `agents/m2r2/`.

**Deliverables.** The edge datapath of `p2_isp_setup` as a fixed-latency unit (the sequencer comes in M4), at refsw3
`4f3efe15` semantics (isp §7-8, ARCHITECTURE §0.1b, §2.4, §3.4.4 steps 1-5, §3.4.5):
- bad corners; the swamped determinant (`EdgeWinding`, no zero rule: isp §6.2); CulledBySize / CulledByFacing on it;
- per edge per tile `c`, `dx`, `dy`, `dxP`, `dyP`, `first`, `start` with the swamp and the 2^127 saturation, `s20`,
  `sx`, `sy`, `ep`, `es`, E with the cap at 129, `unit` (`ep - 21`, or `E - 27 = 102` for a big edge), `d`; blocking
  to `p2_edge_t`: the steps cut toward zero onto 2^unit, `t0` floored with its half-unit bit or, for a big edge, cut
  toward zero; `far32` for a big edge;
- RowRange with the row-31 shift for every polygon (not MODIFIER);
- the 32-lane, 34-bit edge evaluator of `p2_isp_raster` with the per-edge row stage and the walk (one grid, `H = 2^30`
  and `Z = 2^7` half units; the end against ZERO; the far value), the inside mask per row;
- `p2_hw_pkg` at `4f3efe15`: `make hw-pkg-check` fails there today ("pvrisp::EdgeHW has member cutUnitBits, which
  this generator does not list"; the same for `DepthHW::zeroRuleCoords`, `zeroRuleEdges`). `tools/gen/gen_hw_pkg.cpp`
  lists `cutUnitBits` (WIDTH) and the two DepthHW members (MODE, each with its `p2_hw_check.sv` check: the RTL has
  only the value 1); the package regenerated; `make scaffold` passes again.

**Gate** `make isp-edge`.
1. **Directed facts**: the covmeas rules; hugepos (2^118..2^124 pixel counts); the faredge_*, hugepos_* and edge2_*
   rules as edge.h cites them: cmax's 2^128 products, k132's cancelling RV tiles, m131's -2^131 not pushed and
   +2^131 pushed, ecap's cap at 129 and its R = -2^131 ends (pages 7, 9); edge2_walk pages 3-5 (the 2^102 grid, the
   start toward zero, the end against ZERO), pages 0-2 and edge2_end pages 0-4 (the far value with sx < 0: R + 2^131
   for -2^126, -2^127, -1.5 2^127, R alone near -2^127 and for +2^127), edge2_mult (odd multiples of 2^125, 2^124:
   R alone); the row-31 shift of faredge_walk pages 0-3, edge2_walk page 6 and edge2_row31 (points and tiny
   triangles, no big edge).
2. **All 115 covmeas sets**: per-pixel coverage equal to the console's record.
3. **The console pages' own triangles** (§1.2 `tria_extract`): every primitive of `fit/hw/faredge*`,
   `fit/hw/hugepos*` and `fit/hw/edge2_*` (8 + 19 + 4 tests), per tile, against the copied setup and
   `EdgeTile::Inside`. 0 differences from refsw3; refsw3 has no console residual left on these sets at `4f3efe15`
   (hugepos_rules 3,600 / 3,600, hugepos_v5 2,400 / 2,400), and refsw3-known stays computed at M13.
4. **Random**: 2M edges quick, 400M full, against the copies and edge.h. Classes: pixel-grid corners, ulp-perturbed,
   huge, denormal, slivers, points, both windings, both HALF_OFFSET values, first row 28..31 for **every** class
   (tiny triangles and points included), and **the far class**: steps of 2^123 and more, `32 sx` within a few units
   of 2^131 and 2^132, both signs, products at exactly 2^128; column steps below zero at and near multiples of 2^126,
   2^125, 2^124 (saturated differences included); starts within a few units of 2^102 of zero, both signs (the cut
   toward zero); rows where R reaches -2^131 exactly and `R + far32` lands on ZERO.
5. **The width claims**, asserted: the `d >= 30` constant rule; the 31-bit ordinary accumulator; on every big edge
   `d = 27`, `unit = 102`, refsw3's `f0`, `fx`, `fy`, `z`, `h` equal to `t0`, `tx`, `ty`, `zero2`, 2^30;
   `|t0|, |tx|, |ty| < 2^27`; the 34-bit lanes and walk accumulator (every value the walk or the lanes use below
   2^33); `far32` in [0, 2^30]. Any value outside fails. (`agents/spec-sync-edge/widths4f3.cpp` is the model check:
   2^32.31 at most on 300,000 edges.)

**Mutants.**
- zeroShift 21 to 20 or 22; the tie threshold;
- the next-pixel tie rule to self;
- column 31 by the pixel's own sign;
- the row-zero rule off;
- reach 25 to 24;
- `d >= 30` to `d >= 31`;
- the row range without `+1/2`;
- cull equal not culled;
- **the plain determinant in the cull**; the plain determinant for the edge sign;
- the swamp off in the start's products (the old saturation after the sum);
- blockMax 129 to 130;
- **a big edge's grid**: `cutUnitBits` 27 to 26 or 28; `708fb8cd`'s two grids (`ep - 21` for the rows, `ep - 27` for
  the walk); a big edge's start floored (with and without the half-unit bit);
- **no wrap**; **no push**; **32·sx kept whole** (no `mod 2^131`); **the end against 0** (not ZERO); **0 counted as
  above**; **the walk counted from row 0** (not `jf`);
- **the far value with sx < 0**: R alone for the multiples of 2^126 (`708fb8cd`); R + 2^131 for every multiple of
  2^125 (or 2^124); R + 32 sx; R + sx;
- **no row-31 shift**; **the row-31 shift only with a big edge** (`6784ea3d`);
- dx / dy at 2^128 stepping as the swamp value instead of 2^127.

### M3. ISP depth path

**Status (2026-11-20): done.** `rtl/v1/isp/` (p2_isp_depth_plane, _tile, _setup, _lane, _raster
and the p2_isp_zadd / zmul wrappers; `p2_pkg::p2_ztile_t` at its 4f3efe15 form, `nsh` signed, `fbw`), `tb/isp_depth/`
(lockstep with refsw3 `4f3efe15`, the plane through the verbatim copy `ref_copies_depth.h`), `tools/gate/gate_isp_depth.sh`;
`tria_conv` writes the depth records `build/vec/<test>.trz` beside the `.tri`, and `tria_extract` answers a test's
readbacks itself (zeros) and renders a repeated scene once (zword, zexfil's probes: thousands of renders otherwise).
Notes from the run: refsw3's REG start reaches `|r0| < 2^26` (a finite `first0` up to 2^128), not 2^25; the 13 `.zme`
files hold 89,765 brackets (export_z.py leaves out the 36 quad-diagonal pixels of the 89,801); NegWord's fallback word does
reach covered pixels of random planes (650 of 79.3M fallback pixels in the full run, none on the console pages),
unlike widths4f3d's 0: still equal to refsw3, reported, not gated. Results in `agents/m3/`.

**Deliverables.** The depth datapath at refsw3 **`4f3efe15`** semantics (isp §6.3, §9; num §4, §5.2, H10, H12b,
H14; ARCHITECTURE §0.1b, §2.4 `p2_ztile_t`, §3.4.4 steps 6-7, §3.4.5 depth lanes), as a fixed-latency unit (the
sequencer comes in M4):
- ranged plane setup (`a`, `b`, `c`, `det`, Perpendicular) with the depth flavour of H10, **the zero rule in every
  addition**: the coordinate differences (refsw3 `subC`), the edges `x_j y_k - x_k y_j` and the determinant's sums
  (`addE`) as well as `a`, `b`, `c`, the start and the mean (`add`); the depth unit's own `e` and `det`, not the
  edge unit's (isp §6.2, §9.2);
- per tile: the regimes CONST / REG / BLOCK in refsw3's order (isp §9.3), with **CONST key 0 for a determinant of
  2^126 or more** (`top(det) - 1 >= 126`, exactly 2^126 included; `4f3efe15`) as for an infinite one; `inv0`, and
  `first0` **at the tile's first sample point**, `(left, top) + HALF_OFFSET[0] / 2` (`0de9776b`); the forced start,
  the mean with the infinite-corner rule, `under()`, `pair`, `gexp`, `E`, `S`, `DX`, `DY`, `nsh` (5 signed) and `fbw`;
  REG's `r0`, `sa`, `sb`, `fa`, `fb` from that start;
- the 32 depth lanes of `p2_isp_raster`: the 30-bit `t = S + 2i DX + 2j DY` (no half step: the start is at the sample
  point), `from_fp` / `big` / `neg` (a left shift for `nsh < 0`) / the fallback word, REG `regdepth`;
- the console pages' primitives with their depths: `tools/gate/tria_conv.cpp` keeps each corner's `z` (the render
  log's TRIA line has x, y, z, u, v a corner, `%a`; refsw_lists.cpp L143) in a depth record beside M2's `TriRec`
  (a new magic or a version field; M2's `.tri` readers unchanged), with HALF_OFFSET as M2 already records it;
- `tb/isp_depth/` (lockstep with refsw3 `4f3efe15`: `DepthTileT<DepthHW>::Setup(x, y, z, left, top, hw, centers)`
  and `At(i, j, centers)` with the **same** `centers`, `StoredDepth`; `tb/fp/ref_copies.h`'s depth lambdas, already at
  `4f3efe15` since M2), `tools/gate/gate_isp_depth.sh`, `tb/mk/isp_depth.mk`: `make isp-depth`, `isp-depth-full`,
  `isp-depth-mutants`, as M2's. `p2_hw_pkg` needs no change: M2 added `DepthHW::zeroRuleCoords`, `zeroRuleEdges`
  (MODE, `p2_hw_check.sv`: the RTL implements 1).

**Gate** `make isp-depth`.
1. **Directed**: zword's 32 register words and depthgaps_mm's order; nantr_* starts; zovf_* (lim, c, ps, creg, wrap,
   ab, sum, far, slope, sat*, neg*); depthgaps_* (zadd, field1, negconv, neggrid, bigpos, bigord, bigslope, bigpair,
   dzinf, detneg, rstart, rcut, infstart, edges, tinyramp, flt); perpmean_word (16,384 words) and perpmean_neg*;
   and the `0de9776b` / `4f3efe15` facts as depth.h cites them:
   - depth2_halfc: in tile (0, 0) at the corner zword's TL +inf triangle starts at +1 step (`m = 1 - (i + j)`) and
     zovf_creg's C0 at -1 step; nantr_fin2's and tiles (2, 0) .. (8, 0) the same as at the centre; depth2_halfo's 8
     ordinary triangles at HALF_OFFSET 6 (the corner's words at all 40 probed pixels);
   - depth2_zcoord, depth2_zedge: products of a zero difference / edge with 2^126 and +-inf depths (0, not an
     infinity), the words at every pixel;
   - depth2_cneg: F = -(8192 + 1/2), -(8192 + 3/4), -(256 + 1/4), -(2^18 + 1/2) units of 2^102 a row toward zero at the
     44 targets, the controls +(8192 + 1/2), -(127 + 1/2);
   - depth2_denorm (denormal depths on the 2^-145 grid, ordered by value), depth2_biggrid (Big cut to 19 bits),
     depth2_regmix and depth2_regbelow (REG's words and values between steps against blocks above / below their
     window and Big: the key order of every pair);
   - trsort_recip: determinants of exactly f 2^126, f = 0.5, 0.75, 1 - 2^-24 an ordinary depth of 1; f = 1, 1 + 2^-23,
     1.25, 1.5, 2, 3, 4 - 2^-22, and 4 (infinite) key 0; both windings; corners of 1, 0.5, 0.25; page 10's 2^128 from
     corners of 2^116; trsort_recipovf's corner depths inf 1 1, 1 2^127 1, 2^120 x3, -inf 1 1 at f = 1 (key 0) and
     1 - 2^-24 (the overflow regimes).
2. **All 13 zmeas sets** (89,801 brackets, 0 missed) and the covmeas `zprobe` sets.
3. **The console pages' own triangles** (§1.2 `tria_extract`, with the depth record) of every depthgaps_*, zovf_*,
   nantr_*, perpmean_*, zword, zbad*, zspec, zsign, bg* test, and of `fit/hw/depth2_*` (9 tests: biggrid 30 pages,
   cneg 6, denorm 6, halfc 42, halfo 8, regbelow 12, regmix 12, zcoord 80, zedge 65) and `fit/hw/trsort_*` (5 tests:
   auto, garb, recip, single 16 pages each, recipovf 8; trsort_single is a TSP page, but its hugepos triangles reach
   determinants of 2^126 and more and infinite ones): every covered pixel's key against `DepthTileT::At` and
   `StoredDepth`, at each render's HALF_OFFSET[0] (depth2_halfc, _halfo and others render at the corner). refsw3 is
   exact on all of them at `4f3efe15` (dreamcast-tests README "r8 round 1"); refsw3-known stays computed at M13.
4. **Random**: 1M planes quick, 100M full, against `DepthTileT::Setup` / `At` and `StoredDepth`, every regime
   represented, HALF_OFFSET[0] 0 or 1 at random, with the classes of depthgaps (negative starts, starts of exactly 0,
   slopes 2^50 and more times the start, products at 2^128, operands near 2^-126) and three more:
   - **near 2^126**: right triangles of legs about 2^63 whose determinant is within a few units of 2^126, exactly
     2^126 included, both windings, any tile; infinite determinants (corners from 2^64);
   - **zcoord / zedge**: tile (0, 0), coordinates among +-0, +-(1 .. 1.5) 2^-126, +-1 and small integers, depths of
     2^126, 2^127, +-inf, 1, -2^127. The zero-rule mutants need it: in `agents/spec-sync-depth/widths4f3d.cpp`
     neither changes a key on ordinary random planes (0 of about 37,500), while in this class `zeroRuleCoords` 0
     changes 1,988 and `zeroRuleEdges` 0 1,115 of 30,000 planes;
   - **at the corner**: the classes above at HALF_OFFSET[0] = 0, REG included (the start where an infinite slope's
     term is `x0 = 0`).
5. **Assertions on every pixel**: `|t| < 2^29` (2^28.45 in widths4f3d, both sample points); `nsh` in -14..14 where
   there is a start, `fbw` only where the start was cut to zero (its pixels reported with whether they are covered:
   none in widths4f3d); refsw3 never takes the float form (`block == false` with a valid plane); A2: the RTL's exact
   value equals refsw3's 64-bit truncation; the key round-trips through `zkey.h`; the reference is always asked with
   `startCenters == centers` (refsw3's `h` is 0, as in RasterizeTriangle).

**Mutants.**
- tileBits 26 to 25;
- startOnSlopes off;
- pairBits 21 to 20;
- `OneThird` as 0xAAAAAA;
- **the sample point swapped**: the start at the centre with HALF_OFFSET[0] = 0 and at the corner with 1;
  **`708fb8cd`'s corner model**: the start at the centre stepped back half a pixel (`h = -1`). widths4f3d: the
  other sample point changes 18,495 of about 37,500 random planes;
- **the zero rule off in the coordinate differences** (`zeroRuleCoords` 0); **off in the edges and the
  determinant** (`zeroRuleEdges` 0); and, as before, off everywhere, at 1.5 x 2^-126 inclusive, a zero sum keeping
  -0. The expected values for the first two come from refsw3 itself,
  `DepthTileT<DepthConfig>` with the switch at 0;
- **the determinant limit**: a determinant of 2^126 or more keeps its reciprocal (`708fb8cd`; `Recip` taken, the
  plane stepped); exactly 2^126 kept (the limit at `> 2^126`, i.e. the reciprocal 2^-126 kept: trsort_recip's f = 1);
  the limit at 2^127; an infinite determinant not 0 (its first corner's word);
- the ranged and unranged chains swapped at `first`;
- E not clamped at 128; E not clamped at -122;
- the forced start not stepped (revision 1's ovf 1: 0 at the first pixel, a word elsewhere);
- REG without the finite slope's steps (`fa = fb = 0`);
- REG's negative start rounded down instead of toward zero; `r0` without the cut to 20 bits; a finite slope below
  zero rounded down (depth2_cneg);
- the mean's infinite corners as z1's word (revision 1);
- `big` cut to 18 or 20 bits (depth2_biggrid); denormal depths as one word (depth2_denorm).

### M4. ISP setup sequencer and row stepper

**Status (2026-11-20): done.** `tools/gen/gen_setup_prog.cpp` (graphs, graph check, list
scheduler, emitters) -> `rtl/v1/pkg/p2_isp_prog_pkg.sv` (GENERATED; `make isp-prog`, `isp-prog-check`, `isp-prog-sweep`);
`rtl/v1/isp/p2_isp_alu.sv`, `p2_isp_setup.sv`, `p2_isp_raster.sv`; `p2_pkg::p2_asm_t`; `tb/isp_setup/` (testbench,
`ref_copies_setup.h`, `mutants.txt`, `mutants_gen.txt`), `tools/gate/gate_isp_setup.sh`, `tb/mk/isp_setup.mk`. Results
in `agents/m4/`. How it differs from the text below (which predates M2 / M3's module split):
- M2 / M3's fixed-latency units stay (their gates and testbenches); the logic after the arithmetic was moved, verbatim,
  into modules M4 shares with them: `p2_isp_edge_steps` (from `p2_isp_edge_line`), `p2_isp_edge_fin` (from
  `p2_isp_edge_block`), `p2_isp_rowclip` (from `p2_isp_edge_setup`), `p2_isp_depth_fin` (from `p2_isp_depth_tile`).
  `tb/isp_edge/mutants.txt` and `tb/isp_depth/mutants.txt` point at the new files (row31-big-only reads the clip's
  `big_any` hook, corner-708fb8cd-h the depth fin's `half` hook); `make isp-edge-mutants`, `isp-depth-mutants` re-run.
- The graph's outputs are the values the hand-off step reads (ARCHITECTURE 3.4.4 "As built"); the graph check compares
  them with verbatim copies of refsw3's code (`tb/isp_setup/ref_copies_setup.h`, drift-checked) and EdgeWinding, not the
  descriptor (the descriptor is item 2's).
- **Item 4's TRI 16 / QUAD 19 cannot both come out of the scheduler with the real datapaths.** At `ISP_NM` 3, `ISP_NA` 3,
  `L_MUL` 1, `L_ADD` 2, `L_RCP` 2: TRI 16, culled 15, QUAD **18**, MODIFIER 16; no set of the sweep gives 16 / 19 (the
  nearest 16 / 18 and 16 / 17). Not padded; reported, not gated (the parameters are fitted on the triangle: rule 6); the
  sprite's third clock joins GAP T2. The gate checks the RTL's periods against the scheduler's lengths.
- The console pages' records (`build/vec`) hold no MODIFIER triangles and no quad corner 4: MODIFIER, kill and quads are
  covered by the directed and random sections only.

**Deliverables.**
- `tools/gen/gen_setup_prog.cpp`: the operation graphs (TRI, QUAD, MODIFIER TRI), the graph check, the list scheduler,
  the generated microprogram package (ARCHITECTURE §3.4.4).
- `p2_isp_setup` as the microprogrammed unit on `p2_isp_alu`, the 1-deep hand-off, `kill` descriptors.
- `p2_isp_raster` stepping rows `jf..jl` (0..31 for MODIFIER and `kill`) one a clock.
- Input is the `asm` stream; output is per-row `(in_mask, zk[32])`.

**Gate** `make isp-setup`.
1. **The graph check**: each graph, evaluated with pvr_softfp, equals the M2 / M3 references on 1M random and all
   directed primitives.
2. **Function**: every `p2_rdesc_t` field, and every row's mask and keys, equal to the composition of the M2 / M3
   references, on 500k random primitives quick (5M full), in random tiles.
3. **Program consistency**: the RTL's issue trace equals the generated schedule, op for op.
4. **Cycle, unit level** [M tim §3.2]:
   - with the parameters in ARCHITECTURE §6, the scheduler gives TRI 16 and QUAD 19; a culled or bad primitive
     skips the hand-off (15);
   - back-to-back primitives cost `max(len, rows)` each, by the testbench's clock counter;
   - MODIFIER triangles and `kill` descriptors cost 32.

   The strip alternation (19 / 15) is GAP T2: reported, not gated.

**Mutants.**
- hand-off depth 2;
- a culled triangle handed over;
- a culled closing triangle **not** handed over;
- the row counter from 0 instead of `jf`;
- a MODIFIER triangle given the row range;
- the shared product used for the depth unit (ranged) path;
- one graph edge removed (the graph check must fail).

### M5. Tile-harness infrastructure

**Status (2026-11-21): done (72ad5e2).** `make refglue-selftest` (tools/gate/gate_refglue.sh,
`tb/mk/refglue.mk`); results and scratch in `agents/m5/`. As built, where the text below no longer matches the tree:
- **The glue is two translation units** (`tb/ref/refcore_glue.cpp` with refsw_tile.cpp, `refcore_glue_lists.cpp` with
  refsw_lists.cpp) plus the L1 `refcore_bgkey.cpp`: both `.cpp` files include refcore's `TexUtils.h`, which has no
  include guard, and tb/fp's `fp-bgkey` copy reads a name `pvr_regs.h` defines as a macro (§1.1, conv §7.3). The API is
  `tb/ref/p2ref.h` (§1.1 "As built").
- **The phase driver** (`tb/ref/phase_driver.cpp`) runs inside `p2ref::copy::RenderFrame`, RenderCORE's frame made of
  verbatim copies (the write-out's `put` / scaler, the region array walk, each entry's write-out); every SHADE pass goes
  through the copies of RenderParamTags' body and PixelFlush_tsp, so the self-test proves those copies too. A hook at
  every phase boundary (`tb/common/isp_live.h`'s 19 phases) is where M6+ compare, halt and feed.
- **The self-test has four modes**, each every word of video memory after every render against refsw3-offline's
  (`tb/ref/refglue_selftest.cpp`): `drv` (the driver), `core` (RenderCORE_sw: the build's control), `ptcopy` (the
  verbatim PT loop), `scramble` (every field `isp_live.h` calls dead randomized at every boundary: the liveness masks'
  proof; §1.3 "As built" lists where they differ from the table).
- **Captures** are gzipped and carry refsw3-offline's video memory after each render (`r<k>/post/`); dumps are
  `dump:<scene>`, seeds `gen:<seed>` (§1.3). `tria_extract.sh` takes the same `dump:` / `gen:` cases into
  `build/vec/frames/` (a folder of its own: the M2-M4 testbenches read every record of `build/vec`).
- **The tile subset** (`tb/tile/subset_tests.txt`, `subset_dumps.txt`, `subset_seeds.txt`): 69 tests at most 8 renders
  each, 33 dumps, 200 seeds; 695 renders. Generated translucent primitives keep their depth planes in range: a fragment
  whose stored depth is above the largest finite float is above the autosort's empty reference every other pass, and
  refsw3's sort then never ends (scenegen.cpp says how).
- **refsw3-known** (`tools/gate/refsw3_known.sh`) runs dreamcast-tests' run2.sh `off` and compare2.py unchanged on
  `build/refsw3-offline`; the README's scores are `tb/ref/readme_scores.txt`. archive_check.sh is not run (its readers
  build inside dreamcast-tests).
- **Mutants**: `tb/ref/mutants.txt` (the phase driver's order, "PT final before PT_MOD" read as the pair swapped:
  PT_MOD's walk before PT_FINAL) and `tb/ref/mutants_live.txt` (unsound masks, among them §1.3's own resTag row), all
  caught.

**Deliverables.**
- `tb/ref/refcore_glue.cpp`, `refcore_env.cpp`, the p2ref API (§1.1).
- `tb/ref/phase_driver.cpp`.
- `ref_copies.h` with every copy of §1.1's table.
- `tools/gate/capture_prerender.sh`, `tools/gate/tria_extract.sh`, `tools/gate/refsw3_known.sh`.
- `tb/gen/scenegen.cpp` with the classes of §1.3.
- `tb/tile/subset_*.txt`, `tb/common/isp_live.h`.

This closes conv G10 (the glue compiled for the first time).

**Gate** `make refglue-selftest`:
- the phase driver's video memory equals refsw3-offline's `save` after every render, on the frames subset, every
  word;
- scenegen's 200 seeds render through both without a mismatch;
- `check_ref_copies` and `check_ref_switches` are clean;
- `refsw3_known.sh` reproduces the dreamcast-tests README's per-test scores at the recorded revision (faredge
  1,340 / 1,340; hugepos_rules 3,600 / 3,600 and hugepos_v5 2,400 / 2,400 at `4f3efe15`, 3,590 and 2,399 at
  `708fb8cd`).

**Mutants.** Phase-driver order swaps (OP_MOD before OP; PT final before PT_MOD) must be caught by the self-test.
As built: those two (the second as PT_MOD's walk moved before PT_FINAL), OpInPt set after the opaque SHADE, the
translucent volumes after the SHADE, TR_PS without its status clear, no RESTORE; and six unsound liveness masks.

### M6. ISP tile: list walk, fetch, opaque, modifier volumes

**Status (2026-11-21): done.** `make isp-tile-op` (tools/gate/gate_isp_tile_op.sh,
`tb/mk/isp_tile.mk`); results and scratch in `agents/m6/`. RTL: `rtl/v1/isp/p2_isp_ctl.sv` (Z, OP, OP_MOD, the phase
halt), `p2_isp_olw.sv`, `p2_isp_pfetch.sv`, `p2_isp_buf.sv`, `p2_isp_pix.sv`, `rtl/v1/mem/p2_mem.sv`; `p2_pkg`'s
`p2_isp_obj_t`, `p2_sweep_t`; `idle` outputs on M4's `p2_isp_setup` and `p2_isp_raster`. Testbench `tb/isp_tile/`
(PLAN 1.3 "As built"), the VRAM model `tb/common/vram_model.h`, mutants `tb/isp_tile/mutants.txt` (24) and
`mutants_mem.txt` (3, p2_mem; the credit limit and the priority order left out as equivalent while C1 and C2 only
read). How it differs from the text below (ARCHITECTURE 3.2, 3.4.1-3.4.3, 3.4.6, 3.4.7 "As
built (M6)"):
- `p2_isp_buf` holds M6's fields only (depthA and tagA with both read copies, stencil, valid) and the CLEAR / CLRSTATUS
  sweeps; the other fields, sweeps and the row barrier come with M7.
- `p2_mem` has a response ready per client and keeps the clients' response buffers; olw's read-ahead waits there.
- The bypass has two sources (R2 and R3), because of the registered RAM read. scenegen's ROWS class got pairs that hit
  both (a tall primitive, then one starting on its last row or the row above; the R2 case needs corner sampling and an
  integer top). Without them the bypass mutants survived: in the dumps only 3 tiles reach it, all R3 cases at the row-31
  shift. MODVOL got a volume triangle on an opaque triangle's corners (`modvol-ge` survived without it). Both changes
  draw no extra random numbers for seeds without those classes. The M5 captures of the seeds were redone.
- p2_mem's per-client order (`order-by-arrival`) survived too. The pages and dumps read both halves, but a client
  almost never has reads outstanding on both at once. So scenegen puts every other object's parameter blocks in the other
  half (absolute 0x400100 .. 0x440000), and some list links go there as well (0x440000 ..). The VRAM model's
  `+vramvary` now also stalls a half for up to 63 clocks, one clock in 64 (as refresh or display reads would).
- scenegen's list links to the other half (above) had left `listNext` at the list's start, so the next tile's list
  overwrote the crossing list's first block and its link: tiles drew other tiles' lists and most cross-half links were
  never walked. `writeList` now moves `listNext` past the half-0 part (the link word and its gap); over seeds 1-200 no
  two lists share a word and 102 cross-half links are walked. The seeds' M5 captures were redone again.
- Three mechanisms had no input (the round-2 verifier's extra mutants). scenegen draws two more things from a second
  generator (`Rng::of(seed, 1)`, so that the first generator's scenes stay as they were): opaque primitives with depths
  below zero (all corners or some: planes across 0) at DepthMode 1 or 6, and, with STRIPS, type-110 list words (another
  object's word with bits 31:29 = 110, which refsw3 skips: isp 15 #15). Mutants `depthmode1-unsigned`,
  `depthmode6-unsigned` (`$unsigned` compares; `r1_zk[i] < dA[i]` alone is still signed, as an element of a packed
  array of the signed `p2_zkey_t`, IEEE 1800-2017 7.4.1, so the verifier's version was equivalent; bgneg catches the
  real one too) and `type110-as-quads`, all caught. The third, the stencil's bypass from R2, cannot be reached: only
  MODIFIER rows write the stencil, and a MODIFIER triangle steps all 32 rows, so two volume rows of one row number are
  at least 32 clocks apart. The bypass is gone from `p2_isp_pix`; the testbench's `t_mrow` tap fails a run where such
  rows come one clock apart (0 over every input). `modvol-own-rows` (a volume triangle on its own rows) is caught.
- The Makefile reads `tb/mk/refglue.mk` before the other fragments: `isp_tile.mk`'s prerequisites name
  `$(REFGLUE_OBJS)` and `$(REFGLUE_REFDEPS)`, which make expands as it reads the rule, so in name order they were
  empty (a clean build failed; the testbench objects were not rebuilt on a refcore change).
- TAG_BELOW and 29-bit tags have no compare in M6 (KeyAbove is M7's). Their mutants change the stored word (a 0xFFFFFFFF
  background tag kept as a flag; tagA in 29 bits) and are caught by scenegen BGTAG.
- Inputs: `tb/tile/subset_isp_op.txt` (39 pages: the classes above plus the edge and depth pages of the tile subset), the
  tile subset's 33 dumps, seeds 1-200; 520 renders, 88,513 entries, 189,194 phases compared. Not compared: phases M6
  does not have. Keep-Z entries after one are resynced (2,375).
- Clocks (reported, not gated; VR_LAT 8, VR_ROW 2): an entry with only its Z costs 35 clk (CLEAR / CLRSTATUS 32 + 3
  transitions). An empty opaque list adds 22, inside the measured 20-31 (tim 3.1). Over the subset: mean 249 clk an
  entry, max 42,245 (xtreme_intro), the dumps' mean 877. With `--vramvary 7` the mean is 838 (max 155,589) and the values are the same.
  No VRAM-race render: nothing writes in M6.

**Deliverables.**
- `p2_isp_olw`, `p2_isp_pfetch`, `p2_isp_buf` (storage and ports of ARCHITECTURE §3.4.7), `p2_isp_pix` (OPAQUE,
  MODIFIER rules, the folded summary).
- `p2_isp_ctl` phases Z (CLEAR / CLRSTATUS, `bgkey`), OP, OP_MOD.
- `p2_mem` clients C1 and C2, with the VRAM model.

**Gate** `make isp-tile-op` (§1.3, phase-halt mode):
- After Z, OP and OP_MOD of every entry of the tile subset: depthA, tagA, stencil and valid of all 1024 pixels equal
  the reference.
- Also run with `+vramvary`.
- Inputs: the subset dumps, pages from covmeas, depth, modvol, volrun, keepz, bgspec / bgneg, depthgaps_bg*, huge,
  zovf / nantr, and scenegen (including culled and bad closers, and the 32-bit background tags).

**Mutants.**
- the odd-strip swap off;
- `twoVol` ignoring intensity;
- `PARAM_BASE` unmasked on the ISP side;
- link `end_of_list` ignored;
- DepthMode 3 as 1;
- modvol `>=`;
- SUMMARY OR / AND swapped;
- the summary applied to untouched pixels;
- **the summary only for rasterized closers** (A2);
- the summary applied before the closer's own parity update;
- the row-bypass off (a fragment-order error on back-to-back same-row primitives: scenegen has a class for it);
- tags compared on 29 bits;
- TAG_BELOW kept as a separate flag (a 0xFFFFFFFF background tag then ties differently).

### M7. ISP tile: OpInPt, punch-through, translucent, cutter, primitive cache

**Status (2026-11-21): done.** `make isp-tile` (tools/gate/gate_isp_tile.sh,
`tb/mk/isp_tile.mk`), `make isp-tile-mutants`, `make isp-tile-full`; results and scratch in `agents/m7/`. RTL in
`rtl/v1/isp/`: `p2_isp_ctl.sv` (every phase), `p2_isp_ctl_tg.sv`, `p2_isp_ptc.sv`, `p2_isp_pcache.sv`, `p2_isp_cut.sv`,
`p2_isp_fb.sv`, `p2_isp_entq.sv` (p2_entq), `p2_isp_lram.sv` (one wide field), `p2_isp_buf.sv` (every field and sweep,
the barrier at its sweeps), `p2_isp_pix.sv` (PT and AUTOSORT rules, `more`, the barrier at R0), `p2_isp_olw.sv`
(scan); `p2_isp_setup.sv` got `pc_desc`; `p2_pkg`'s `p2_sweep_t` has every sweep. ARCHITECTURE 3.4.1-3.4.11 "As built
(M7)" say how the tree differs from the text; in short:
- **PT chunks continue the walk**: ptc holds the next chunk's first descriptor in setup's hand-off (olw, pfetch, setup
  wait by back-pressure) and passes nothing between walks; pass 0 of the next chunk moves its current chunk. A chunk
  of more than `PCACHE_N` = 256 descriptors puts ptc in **full-walk mode** (every later walk from the list's start,
  the counter restarted, non-members dropped).
- **scenegen got three classes the M7 mechanisms needed**, drawn from a third generator (`Rng::of(seed, 2)`) after
  everything else is written, so that no other scene moves (checked when PTLONG was added: the 190 other seeds' 215
  renders were byte for byte the same video memory and registers; PTROW and TWINS draw only from the same generator,
  after it; the 35 seeds that drew one were captured again):
  - PTLONG (seeds 3, 67, 70, 87, 125, 127, 138, 146, 172, 184 of 1-200): 272-336 small PT triangles in tile (0, 0) at
    chunk size 0x3ff. Nothing in the pages or dumps reaches full-walk mode;
  - PTROW (16 seeds): PT triangles on rows 8-10 and 10-12 in turn with corner sampling, replayed one a clock: the
    `valid` bypass of p2_isp_pix from R2 (`valid-bypass-r2-off` survived without it: RowRange's last row has pixels
    only with corner sampling, so a replayed row of one row number one clock after the last one is rare);
  - TWINS (12 seeds): one translucent block listed twice, once with the shadow bit (intensity mode): equal keys, equal
    sort bits, tags that differ in bit 27, so a sort pass's choice depends on the replay's order (`pcache-reverse`
    survived without it: KeyAbove's order is total for distinct fragments, so a replay's order is invisible
    otherwise).
- **TR_PRESORT** shades one descriptor at a time (ctl blocks the hand-off until its rows are written and its SHADE is
  issued); a culled or bad primitive has no descriptor and no SHADE. **The epoch counts the passes that emitted a run.**
- **The entry's end**: `last` on the SHADE ctl knows to be the last (OP_SHADE with no PT / TR, PT_MV_SHADE with no TR,
  the sort pass with `more` = 0), else END's null eoe item.
- **Every phase halt waits for the cutter** (the phase's runs out). The sweeps have two stages: 33 clocks each (CLEAR
  and CLRSTATUS too; 32 in M6).
- **The testbench** (PLAN 1.3 "As built (M7)") compares every phase and every SHADE's runs; the pre-sorted passes come
  from refsw3's render log (it shades them inside its walk); the free-running mode replays a recorded reference render.
  M6's gate runs it with `--op-only`; M6's mutants file had three fragments the M7 text moved (same mutants).
- `tools/gate/mutants.py`: a probe written `!name` marks a mutant that must pass (PLAN M7's per-tile barrier).
- Inputs (quick): M6's pages, `tb/tile/subset_isp_tile.txt` (the M7 pages above), the tile subset's dumps and
  `tb/tile/subset_isp_tile_dumps.txt` (the PT / translucent dumps it lacked), seeds 1-200 (chunk sizes 0, 1, 2, 0x20-0x40,
  0x3ff; SHARED's PT_MV runs with mixed `rendered`; PTLONG). ptchunkcarry_races is not an input: its carrying cells are
  T12's (P2_PTCARRY = 0).
- **Gate** (quick, 12 shards; 625 renders: 52 pages at most 8 renders each, 40 dumps, seeds 1-200; 121,318 entries):
  phase-halt 1,185,869 phase boundaries compared (1024 pixels each), 184,598 SHADE passes and 8,100,965 runs checked,
  110,121 null eoe items, 11,273,547 feedback messages, 351,329 descriptors replayed by pcache, ptc full-walk 626,852 clk,
  holding the next chunk 5,059,093 clk; free-running (`--vramvary 7`, random back-pressure) the same stream, records,
  counts and the end-of-render state of every render, 254,215 raster rows held by the row barrier. 0 failures. 270 s
  and 848 s (ispcache's last render alone takes ~440 s free-running: 301 entries of up to 256 sorted layers walked again
  every pass after the cache overflows), so the quick gate takes ~19 minutes, not PLAN 0 rule 3's minute; the mutants
  are their own target (`make isp-tile-mutants`).
- **Clocks** (reported, not gated; VR_LAT 8, VR_ROW 2): phase-halt mean 1,246 clk an entry (accept to end, halts
  excluded), max 1,075,479 (ispcache); free-running with `--vramvary 7` 3,289 clk an entry over a render (entries
  overlap: the next entry's Z sweep starts behind the last SHADE, held only by the row barrier), the longest entry
  4,749,115 from its accept to its end.
- **Mutants** (`tb/isp_tile/mutants_m7.txt`, probes `tile` = phase-halt and `free` = free-running on
  `tb/isp_tile/mutant_cases_m7.txt`, stopping at the first failure): PLAN M7's 17, the 16 bugs caught and the
  per-tile barrier passing as it must (`!free`); and six of the structure (`valid-bypass-r2-off`, `ptc-gate-open-between-walks`,
  `cut-eop-from-flops`, `fb-anyfail-pass-done-only`, `sweep-barrier-off`, `raster-barrier-off`), caught. The row barrier
  mutants are caught only in free-running mode (phase-halt waits for the cutter at every halt).
  `make isp-tile-mutants`: 23 of 23 (904 s, 4 at a time).
- The other gates pass on this tree: `make scaffold`, `fp`, `isp-edge`, `isp-depth`, `isp-setup`, `refglue-selftest`
  and `isp-tile-op` (M6's 24 + 3 mutants caught on the M7 testbench, its probes now stopping at the first failure).
- **Full gate** (`make isp-tile-full`, once, 9,582 s): every fit/hw test (its first 256 renders; ta-probe and ta-tests
  never render and are no input), 855 dumps, seeds 1-5000: 15,501 renders, 2,331,437 entries. Phase-halt (3,277 s)
  20,467,351 phase boundaries, 3,311,895 SHADE passes, 131,848,921 runs, 33,575,803 feedback messages, 6,694,774 replayed
  descriptors; free-running with `--vramvary 7` (6,287 s) the same stream, 4,265,575 rows held by the barrier. 0
  failures. Clocks: phase-halt mean 774 an entry (max 1,072,009); free-running 1,738 an entry over a render (max
  4,741,905 one entry).
- **Full gate again (2026-11-23, M8's capture fix)**: that run had used the quick gates' 8-render captures of 48 fit/hw
  tests (capture_prerender.sh did not check `--max`; M8 status). With each test's first 256 renders: 18,386 renders,
  3,125,873 entries; phase-halt 27,137,146 phase boundaries, 4,343,983 SHADE passes, 165,883,262 runs, 2,931,313 null eoe
  items, 73,867,702 feedback messages, 7,189,837 replayed descriptors; free-running (`--vramvary 7`) the same stream,
  6,145,921 rows held by the barrier. 0 failures. Clocks: phase-halt mean 763 an entry (max 4,240,627); free-running
  1,756 an entry over a render (max 18,876,166 one entry). 30,783 s wall at J 16 (89 %), its pole ispcache's renders
  8-15 free-running (11,343 s: ispcache has 18 renders, not 8).

**Deliverables.**
- `p2_isp_ctl` complete (with `p2_isp_ctl_tg` as a pass-through, `P2_PTCARRY = 0`).
- `p2_isp_ptc` (signed threshold), `p2_isp_pcache`.
- `p2_isp_pix` PT / PRESORT / AUTOSORT rules.
- `p2_isp_buf` sweeps (PT_INIT, PT_CHUNK, PASS_START, PT_FINAL, PEEL, SAVE, RESTORE) and the row barrier.
- `p2_isp_fb`.
- `p2_isp_cut` (runs, `vmask`, `pmask`, epoch, flags, `null` items, entry records, side effects, `shaded_any`).

**Gate** `make isp-tile`, per §1.3:
1. Phase-halt mode: the live ISP state at every phase boundary; every SHADE's runs against `span_gen`, with `vmask`,
   `pmask`, epoch and flags; `shaded_any`; the PT pass and chunk counts against the reference's.
2. **Free-running mode**: the run stream, the entry records and the final state, under random back-pressure, on
   the tile subset and 200 scenegen seeds (quick), 5000 (full).
3. Inputs add ptchunk, ptchunkq, ptchunkm, ptchunkcost, ptchunklag, ptlayers, ptruns, optrun, optcull, uvrun, trtie,
   sort, keepz, ispcache, dumprules pages, the dumps with PT and translucent lists (shenmue_intro*, jgr_*, f1wgp_*,
   thps2_*), scenegen with chunk sizes **0, 1, 2** and 0x3FF, and PT_MV runs with mixed `rendered`.

**Mutants.**
- the quad lag off;
- the culled lag off;
- `chunk size - 2` to `- 1`;
- **the threshold compared unsigned** (fails on chunk sizes 0 and 1);
- `rlp` never cleared (a pixel resolved in pass p also in p+2);
- PT_FINAL taking depthC for resolved pixels;
- AUTOSORT `more` not set on a displaced best;
- `savedDepth` not written;
- OpInPt from "draws" instead of "holds";
- the run break on volume edges in PRESORT;
- `pmask` off in PT passes; **`pmask` as one bit per run in PT_MV** (revision 1's `rflag`);
- **the row barrier off** (fails in free-running mode);
- the barrier per tile instead of per row (must still pass the function: it is a timing choice. The mutant checks
  that the testbench sees no difference, so that T4 alone can decide it);
- pcache replaying in reverse order; pcache not resetting at the next chunk; a TR replay after an overflow (instead
  of a walk) that drops the overflowed primitives.

### M8. Run queue and span sorter

**Status (2026-11-22): done**. `make sort` (tools/gate/gate_sort.sh, `tb/mk/sort.mk`), `make
sort-mutants`, `make sort-full`; scratch in `agents/m8/`. RTL in `rtl/v1/sort/`: `p2_runq.sv` (one RAM of `RUNQ_N` 300,
its read register the output), `p2_sort.sv` (the 96-place compacting window, the epoch key, the emit condition, the
flags' re-attachment, null items, bypass); `p2_entq` is M7's `rtl/v1/isp/p2_isp_entq.sv`, hooked up in the testbench
top `tb/sort/p2_sort_tb_top.sv` as in p2_core (pushed with the eoe item into the run queue, popped when it leaves the
sorter). ARCHITECTURE 3.5 / 3.6 "As built (M8)" give the choices; 3.12 the die agreement. Where the tree differs from
the text below:
- **The subset's run streams** are M7's: the ISP tile testbench in free-running mode writes every item p2_isp_cut
  emitted, after checking it against refsw3, with each eoe item's entry record and each render's SPAN_SORT_CFG
  (`--dump-runs`, `tb/common/runstream.h`; build/sort/rs/<case>.r0-<n-1>.rs.gz). `make isp-tile` writes them, and `make
  sort` makes the ones older than the ISP tile testbench or their capture (a work item a case; ispcache alone ~1,200 s,
  the pole); `make isp-tile-full` writes the full set's into build/sort/rs-full for `make sort-full`.
- **The reference** is refsw3's SpanSort itself (`p2ref::span_sort` through `tb/sort/sort_ref.cpp`, SPAN_SORT_CFG written
  into the register block) on each pass of the stream (eop to eop); the expected stream is those passes in order with
  the null items where they came. Passes run back to back with no barrier; only where the ISP tile testbench had reset
  the RTL (a free-running segment's start, where p2_isp_cut's epoch restarts) the testbench waits for the sorter to empty.
- **SPAN_SORT_CFG** is the run's (0x101, 0x001, 0x000), not the render's register; each stream runs under all three.
- **Back-pressure** classes, per render (subset) or stream (random): none; random gaps on both sides; a slow cutter (the
  input offered one clock in three, held in bursts); a slow TSP (stalls of up to 24 clocks).
- **Random streams** as listed below, in blocks of 1,000 (a work item a block; epoch from a random start, carried and
  wrapping across the block's streams); runs per row and the rows' density are drawn towards small numbers (~370 items
  a stream) so that 100k fit the quick gate.
- **Gate** (quick, J 16: 1,601 s when every stream is made, the streams 1,207 s of it; 344 s when they are there): every
  check passes under each SPAN_SORT_CFG. Subset: 292 streams, 625 renders, 121,318 entries, 184,598 passes, 8,100,965
  runs and 110,121 null items (M7's counts, every one), 8,638,904 checks a configuration. Random: 100,000 streams,
  418,360 entries, 816,404 passes, 36,418,697 runs and 174,665 null items, 38,246,586 checks a configuration.
- **Clocks** (reported, not gated; T5): items a clock under back-pressure 5.72 / 6.18 / 5.77 (subset, 0x101 / 0x001 /
  0x000) and 5.44 / 5.53 / 5.24 (random); drains on the subset 356,982 (22.7 runs a drain) at 0x101, 447,275 (18.1) at
  0x001; the drains ending with a clock of no emit 172,384 and 262,677; the run queue full (300) in both classes.
- **Mutants** (`tb/sort/mutants.txt`, probes `subset` = 4 game dumps' streams, `random` = 4,000 random streams, both at
  0x101): PLAN M8's 8 (window 95 and 97 on the subset: of the 292 streams 59 fail at 95 and 58 at 97, all game dumps but
  depth2_denorm; the circular FIFO with holes; the youngest-first drain; the key without `& ~7`; the epoch out of the
  key; emitting without the emit condition, which fails in the slow-cutter class; eop / eoe left where they came in)
  and 2 of the structure (the closed state forgotten when the eop item leaves early; the run queue reading over its
  output register): `make sort-mutants` 10 of 10 (69 s).
- **new_drain** (the sorter's output to the TSP's look-ahead, ARCHITECTURE 3.6) was checked by nothing; since M9
  `tb/sort/sort_tb.cpp` checks it on every item with the sorter on (1 exactly on a pass's first item and where the key,
  the tag & ~7 with offset sort, differs from the item before it in the pass; 0 on a null item), and the mutant
  `new-drain-every-item` (new_drain on every item) is caught: `make sort-mutants` 11 of 11.
- **Full gate** (`make sort-full`, once, 1,801 s): the 7,401 run streams `make isp-tile-full` wrote (18,386 renders,
  3,125,873 entries, 4,343,983 passes, 165,883,262 runs, 2,931,313 null items; 179,425,106 checks a configuration) and
  1,000,000 random streams (8,142,709 passes, 363,720,964 runs; 381,944,185 checks a configuration), under 0x101, 0x001
  and 0x000: 0 failures. Items a clock 5.86 / 5.80 / 5.86 (streams), 5.48 / 5.58 / 5.24 (random).
- **The captures' --max** (owner's decision, 2026-11-22): capture_prerender.sh records the max a case was captured with
  (build/pre/<case>/max) and captures again unless that is the max asked for or the case's stream ended before both
  (captures from before: max = their renders when 8 or more). The full gates no longer reuse the quick gates' 8-render
  captures; the quick gates in turn capture again after a full one (their inputs stay their first 8 renders).

**Deliverables.** `p2_runq`, `p2_sort` (epoch key, emit condition, flag re-attachment, bypass), `p2_entq`.

**Gate** `make sort`:
- The sorter's output order equals `span_sort` **per pass**, on:
  - every entry of the tile subset (M7's captured run streams, passes back to back with no barrier);
  - 100k random run streams (random tag pools sized 1..200, runs per row 1..32, 1..20 passes per stream, empty
    passes, `null` items);
  - with SPAN_SORT_CFG 0x101, 0x001 and 0x000.
- With random back-pressure on both sides, and a slow-cutter class (the input starves the window).
- `eop` / `eoe` on exactly the last item of each pass and entry to leave; no item of pass e+1 before the last of
  pass e.

**Mutants.**
- window 95 and 97 (both must fail on the subset; tim §3.6 shows 129-276 runs out of order);
- a circular FIFO instead of compaction;
- the youngest-first drain;
- the key without `& ~7` under bit 8;
- **the epoch left out of the key** (passes mix);
- **emitting without the emit condition** (fails in the slow-cutter class);
- `eop` left on the item that came in last.

### M9. TSP fetch, set-up store, plane setup, mip K

**Status (2026-11-23): done (not committed: the owner's).** `make tsp-setup` (tools/gate/gate_tsp_setup.sh,
`tb/mk/tsp_setup.mk`), `make tsp-setup-mutants`; scratch in `agents/m9/`. RTL in `rtl/v1/tsp/`: `p2_tsp_store.sv`,
`p2_tsp_pfetch.sv`, `p2_tsp_setup.sv`, `p2_tsp_alu.sv`; `rtl/v1/pkg/p2_tsp_pkg.sv` (the TSP's formats) and
`p2_tsp_prog_pkg.sv` (GENERATED by `tools/gen/gen_tsp_prog.cpp`: `make tsp-prog`, `tsp-prog-check`, `tsp-prog-sweep`,
`tsp-setup-graph`). The testbench `tb/tsp_setup/` (the DUT the store with fetch, setup and ALU behind it, p2_mem with the
VRAM model; the reference `tsp_setup_ref.cpp` on p2ref::fpu_entry; the cases `tsp_cases.h`, shared with the graph check;
the K copies `ref_copies_tsp.h`). ARCHITECTURE 3.7.1-3.7.4 "As built (M9)" give the choices, 3.12 the die agreement.
Where the tree differs from the text below:
- **Item 2 compares the live words**: a class sets up only the planes a pixel of the entry reads (untextured: the 1/w
  plane and the colours; U, V when textured; the offset planes when Texture && Offset && not a bump map); refsw3's
  others are made of words the fetch never decoded (decode_pvr_vertex leaves them) and no pixel reads them.
- **Item 4's table at `4f3efe15`**: since `2bee80f2` every sum that is zero is +0, so a dropped plane's A, B, C are
  zeros of the determinant's sign (flat: A = B = +0, C of the mean's sign); ARCHITECTURE 3.7.3's AND rule was the rule
  before tsp2_zadd. The A3 class, the graph check and the testbench prove the new table; the mutant "the flat branch's
  C sign from the AND rule" is caught.
- **Item 5**: the mipk sets' observations (fit/mipk_data) are read as the console's K8 against MIP_K 1's (kfit's base;
  mipk5's in its reached mode against cases.txt's steps); the RTL's K8 is the console's wherever refsw3's is, and
  refsw3's everywhere (PLAN 0 rule 4). mipmeas's 10 sets: K8 against refsw3, which is the console's on them
  (dreamcast-tests README); their pixel readings are M10's.
- **Item 7**: refsw3 defines MipSelect with Sdet 0 since `2bee80f2` (D4 closed): those primitives are counted and
  compared, not skipped.
- **The program lengths** at ARCHITECTURE 6's parameters (UNTEX 20, TEX 26, TEX_O 39, +5 for K, +1 for DCalcCtrl 1) do
  not reach the measured 39 / 48 / 64 / +5 with any parameter set of the sweep (nearest: 2 multipliers, 2 adders,
  37 / 50 / 76): reported, not gated (rule 6); MT4.
- **The setup class and the program length of every job** are checked (the program consistency check: the issue clocks
  against the generated length, the class against the one the cases give; the class is not checked where a block's
  vertices overlap, skip shorter than the fields).

**Gate** (quick, J 16; build/gate/tsp-setup/summary.txt): 22.1 s wall, CPU 249.7 s with the testbench built (the
queue 17.6 s, CPU 244.5 s; 2026-11-23, agents/m9/gates/q2); a run that builds it adds about 50 s wall (70.9 s / 982 s
CPU, and 141 s / 1,150 s with a 51.7 s build step and a 76 s queue on a busier box):
- graph check: 1,000,000 random jobs (seed 1), 2,800 of A3, 1,272 named, 59,400 console-set triangles: 1,063,472
  evaluations, 0 failures (every class: UNTEX 208,083 .. TEX_D_M1 25,594).
- named (item 3): 1,272 cases, 49,102 checks; a3 (item 4): 2,800 cases (4,008 TEX_D jobs, 494 TEX_O), 189,918 checks;
  console (item 5): cmeas c1 / cwext1 / cwsum1 7,200 triangles, mipk / mipk2 / mipk3 / mipk5 9,600 cells (9,191 observed:
  the RTL the console's on 9,028, refsw3's on the same 9,028; mipk 2,394 / 2,400, mipk2 2,400 / 2,400, mipk3 2,243 /
  2,400, mipk5 1,991 / 1,991), mipmeas 10 sets 42,600 triangles; 79,705 K checked; 2,457,555 checks; random (item 6):
  1,000,000 primitives, 1,457,463 setup jobs (every class), 848,261 K (166,002 with Sdet 0, item 7), 47,948,886 checks.
  0 failures. Clocks (reported): 47.8 a job, 39.0 from a job's accept to its last store write, at most 14 entries
  pinned.
- Mutants (`make tsp-setup-mutants`, 23.1 s wall, CPU 66.3 s; earlier runs 38.8 s and 28.7 s): PLAN M9's 8 (the 1/w constant's order and the attribute product on the
  graph check; zeroReach 3 on cmeas cwsum1; 0x95F612 + 1 on the mipk sets; bias 0 not 4; dropped planes as +0; the
  flat C sign from the AND rule; the drop predicate on the sent colours, by the class check) and 9 of the structure and
  the graphs (perpendicular not flat, the intensity entry's alpha scaled, the store key without the volume, the head
  before its entries are ready, replacement ignoring pins, no odd swap, the ISP's masked PARAM_BASE, the determinant
  without e2, a numerator's operands swapped): 17 of 17 caught.
- **Every earlier gate** (2026-11-23, J 16, agents/m9/gates/q2, m2, full2): scaffold, lint, fp, isp-edge, isp-depth,
  isp-setup, refglue-selftest, isp-tile-op, isp-tile, sort PASS; every mutant gate in full (fp 92, isp-edge 36,
  isp-depth 29, isp-setup 16, refglue 12, isp-tile-op 27, isp-tile 23, sort 11 of 11 with new_drain's, tsp-setup 17:
  every one caught) PASS. **Sampled full gates** (rule 10, seed 383029441, on a clean tree: no cost file, build/sort/
  rs-full empty; 66 min together, 3,366 s + 614 s): `isp-tile-full` every one of the 6,084 phase-halt items in full
  (18,386 renders, 66,820,640 checks, 0 failures; queue 3,255 s wall, 47,409 CPU s; the pole scalermeas 1,698 s) and the
  12 always-run free-running items (47 renders, 0 failures), 6,097 of 13,486 items, 24.0 % of the predicted weight;
  the mandatory items alone were predicted over `SAMPLE_BUDGET` (65,058 CPU s at the static estimates' 0.3 (now 0.25), measured
  48,922: phase-halt 0.22), so no random free-running segment was drawn (the sample's WARNING line; D12); `sort-full`
  on the 12 streams that run wrote (the 4 always-run window-95 / 97 streams among them: "4 matches of 4 lines"), each
  under at least one SPAN_SORT_CFG, and 450 of 3,000 random blocks: 468 of 3,037 items, 15.1 % of the weight, 0
  failures, 614 s wall (`SAMPLE_BUDGET` 900, predicted 765 s; no draw dropped at the deadline). With this run's cost
  file the next isp-tile-full sample draws about 119 free-running segments beside the mandatory items (seed 12345:
  6,216 items, predicted 3,400 s).

**Deliverables.**
- `p2_tsp_pfetch` (C3).
- `p2_tsp_setup`: planes for `(tag, vsel)`, the mean, intensity, dropped offset planes (the branch table of
  ARCHITECTURE §3.7.3), mip K; the generated programs.
- `p2_tsp_alu`.
- `p2_tsp_store` (keys on 32-bit tags, look-ahead, pins).

**Gate** `make tsp-setup`:
1. The graph check for every TSP class (as M4).
2. Every store entry field against `p2ref::fpu_entry` (IPs3 planes of the selected volume: the `soft` A, B, C,
   fallbacks, words). K8 against the copy of MipSelect's K part.
3. Directed: slivers_detzero, slivers_dzzero (the `withZero` rule), perpmean_uv, perpmean_ovf, modvol intensity
   (0x80 halves, 0xFF one level).
4. **The dropped-offset class** (A3): all-zero offsets x {det 0, perpendicular, det infinite, `|det| > 2^126`,
   ordinary} x {1/w terms of every sign, zero, infinite} x {Gouraud, flat} x {intensity off, on, with non-zero
   colours that scale to 0}. Every coefficient's sign equals refsw3's, and the RTL's no-multiply path equals the
   full computation.
5. **Console K sets**: `fit/mipk_data` (4) and `fit/mipmeas_data` (10), the K-dependent readings.
6. Random 1M primitives quick: every input class, flat and Gouraud, two volumes, intensity, DCalcCtrl 0 / 1.
7. Mipmapped primitives with `Sdet == 0` are counted and skipped until D4 is decided.

**Mutants.**
- the 1/w constant sum order `(t0 + t1) + t2`;
- the attribute product `(a_i w_i) d`;
- zeroReach 2 to 3 (this must fail on cmeas cwsum1-style vectors);
- 0x95F612 changed by one;
- bias 0 not read as 4;
- dropped offset planes stored as +0;
- **the flat branch's C sign from the AND rule** (instead of the mean's sign);
- the drop predicate on the sent colours instead of the scaled ones.

### M10. Run start and pixel values

**Status (2026-11-23): done (not committed: the owner's).** `make tsp-run` (tools/gate/gate_tsp_run.sh, `tb/mk/tsp_run.mk`),
`make tsp-run-mutants`, `make tsp-run-full [SAMPLE=<seed>]`; scratch in `agents/m10/`. RTL in `rtl/v1/tsp/`:
`p2_tsp_rstart.sv`, `p2_pxq.sv`, `p2_pp_issue.sv`, `p2_pp_plane.sv`, `p2_pp_div.sv`, `p2_pp_col.sv`, `p2_pp_mip.sv`; the
formats in `p2_tsp_pkg` (`p2_tsp_pev_t`, `p2_tsp_rdesc_t`, `p2_pp_ctl_t`, the run-start product `p2_tsp_rsp_t`); M9's
units gained run start's ports (p2_tsp_alu / p2_tsp_setup: the products on the shared multipliers; p2_tsp_store: the row
read), with M9's gate and mutants unchanged. The testbench `tb/tsp_run/` (the DUT M9's store, fetch, setup and ALU with
p2_mem and the VRAM model, then run start, the pixel queue and P0-P3; the reference `tsp_run_ref.cpp` on p2ref; the
console sets `tsp_sets.h`; the mipChoose copy `ref_copies_run.h`). ARCHITECTURE 3.7.1 / 3.7.4-3.7.7 "As built (M10)" give
the choices, 3.12 the die agreement. Where the tree differs from the text below:
- **The pipe ends at P3 in M10**: the pins go and the pass drain ends when a point leaves P3 (P10 from M11). The tile of
  an entry comes to run start from the entries' records (`er_*`; p2_entq's in M12).
- **The console sets' readings** are compared through each reading's decoder applied to the TSP's numbers at the pixel
  (`tsp_sets.h`): uv the texel of uvmeas's 1024-wide number texture (dreamcast-tests model/tspprobe's `texel()`), w the
  green of wmeas's fog readout (refcore's FogUnit through p2ref::fog), c the colour, mip the level's colour times the
  trilinear pass's coefficient (mipmeas/main.c's texture, ExpandToARGB8888, PixelFlush_tsp's fade). A reading's run is
  the triangle's first covered pixel on the line in the tile (refsw3's edge setup), cut after uvspan's opaque bands and
  uvrun's band columns in kinds 1, 2, 4, 5 (README "uvspan"; uvrun/main.c); with these refsw3 itself is the console's on
  every reading of every set (agents/m10/score.cpp first, then every gate run: "refsw3 the console's on" all). The
  uvmeas sets hold **24,681,778** readings at 36 sets (the 23.6M of this plan were the 29 sets of tspprobe's count);
  mipmeas **12,504,237** (rgb 24 x 24, corner 6 x 6, tip 2 x 2 of every cell, the pixels a triangle covers).
- **The full gate is cheap** (all 24.7M uvmeas readings in ~41 s wall at J 16), so `tsp-run-full` runs every item; with
  SAMPLE=<seed> it goes through sample_items.py with every group `--whole` (all M10's own), the seed and the coverage in
  its summary; `tools/gate/always_run.txt` names its mutant-probe sets.

**Gate** (quick, J 16; build/gate/tsp-run/summary.txt; 2026-11-23, agents/m10/gates): see the numbers at the end of this
section.

**Deliverables.**
- `p2_tsp_rstart` (`seen`, grid, the base / step / `hyd` integers).
- `p2_pxq` (run entries and pixel credits).
- `p2_pp_issue` (`pmask` decode), `p2_pp_plane`, `p2_pp_div`, `p2_pp_col`, `p2_pp_mip`.

**Gate** `make tsp-run`:
- Per pixel: W, every attribute value, quotient, colour, level and `k` against `PlaneT::Value`, `Divide`,
  `ColorRounded`, `MipSelect` (L1) and the `mipChoose` copy. On:
  - random runs (2M pixels quick);
  - all 36 uvmeas sets and the wmeas, cmeas, uvspan and uvrun sets: every reading equal to the console's (23.6M
    uvmeas readings in the full run);
  - the 10 mipmeas sets: every level reading;
  - SupSample points (supsample-style vectors, H7b classes).

**Mutants.**
- gridBits 22 to 21;
- F(-0) = 0;
- a fixed-drop normalizer;
- the -1-unit value as 0;
- the negative-denominator rule off;
- 2^-128 for a zero denominator to 2^-127;
- the mip `ww` clamp off;
- SupSample not one level finer;
- mipChoose's pass-B +1 off.

**Gate results (2026-11-23, J 16, agents/m10/gates).** `make tsp-run` PASS, 24.7 s wall, CPU 326 s (queue 22.3 s, 90 %
utilisation; a build adds ~45 s): random 2,000,184 pixels (4,992,741 points, 3,990,076 SupSample; 2,657,056 mipmapped, 1,521,320
with the offset planes), 96,248,779 checks; super 500,305 SupSample pixels, 38,592,133 checks, the half lines by num H7b's
classes over both: 1,377,968 planes, 83,249 carrying, 257,051 beyond the 90 window, 47,481 truncated at 62 bits, 657,840
with C' < 0; console 463,795,124 checks: every reading of uvspan (1,634,195), uvrun (1,170,000), wmeas (2,320,996), cmeas
(2,340,000) and mipmeas (12,504,237), uvmeas every 8th run (3,085,384), each the console's, refsw3 the console's on every
one; 0 failures. `make tsp-run-full SAMPLE=2162423843`: every item (216), every uvmeas reading, 24,681,778 of 24,681,778
the console's; 37.3 s wall, CPU 529 s. Clocks (reported): run start 4.00 / 5.00 / 7.00 clk a
run within one triangle and 8.08 / 9.10 / 12.10 across two, against the measured 3.9 / 4.2 / 6.3 and ~4.7 / 6 / 8 (MT5,
ARCHITECTURE 3.7.5); 1.56 clk a pixel on the console sets with P3 held a third of the clocks.
`make tsp-run-mutants` PASS (53 s): the 9 of this list (five in rtl/v1/tsp; the normalizer's two and the divider's two in
tb/tsp_run/mutants_fp.txt) and 12 of the structure (the halves' 2^-1, step2 as step, hyd 0, the cache key without the
tile, ex from the tile's top, row 2 never read, B' times x0h, only the pixel's volume stepping, InVolume in the PT
passes, the SupSample points swapped, UseAlpha, dz) caught: 21 of 21; the pass drain off and the credits off pass, as
they must (timing mechanisms). **Every earlier gate** (agents/m10/gates/all.log): scaffold, lint, fp, isp-edge, isp-depth,
isp-setup, refglue-selftest, isp-tile-op, isp-tile, sort, tsp-setup PASS; every mutant gate in full PASS (fp 92, isp-edge 36,
isp-depth 29, isp-setup 16, refglue 12, isp-tile-op 27, isp-tile 23, sort 11, tsp-setup 17: every one caught). **Sampled
full gates** (rule 10, seed 820779215): `isp-tile-full` PASS, 3,159 s wall (CPU 42,776 s, 85 %): every one of the 6,084
phase-halt items (18,386 renders, 66,820,640 checks) and 654 of 7,401 free-running segments (12 always-run, 642 drawn;
1,579 renders), 6,739 of 13,486 items, 17.6 % of the weight, 0 failures, no draw dropped at the deadline; `sort-full`
PASS, 201 s wall: 1,452 of 5,317 items (every stream under one SPAN_SORT_CFG, the 4 always-run streams, random blocks),
16.3 % of the weight, 0 failures.

### M11. Pixel pipe: texture, shading, fog, SupSample, blend

**Status (2026-11-24): done (not committed: the owner's).** `make tsp-tile` (tools/gate/gate_tsp_tile.sh, `tb/mk/tsp_tile.mk`),
`make tsp-tile-mutants`, `make tsp-tile-full [SAMPLE=<seed>]`; scratch in `agents/m11/`. RTL: `rtl/v1/tex/` (`p2_tex_coord`,
`p2_tex_addr`, `p2_tex_cache`, `p2_tex_pal`, `p2_tex_decode`, `p2_tex_filter`), `rtl/v1/tsp/` (`p2_pp_shade`, `p2_pp_fog`,
`p2_pp_ss`, `p2_pp_blend`, and `p2_tsp_pp`: the whole pipe P0-P11), `rtl/v1/tbuf/p2_tbuf.sv`; the formats in `p2_tsp_pkg`
(`p2_pp_pt_t`, `p2_tex_req_t`, the PixelFmt and cache constants). M10's testbench top now has the whole pipe (its points
still read at P3: `o_take`; the pins and the drain at P10), with M10's gate and mutants unchanged (one fragment updated:
the drain's). Testbenches `tb/tsp_tile/`: the TSP tile testbench (`p2_tsp_tile_tb_top`, `tsp_tile_tb.cpp`, the reference
`tsp_tile_ref.cpp` with the glue's lists half `refcore_glue_lists_rpt.cpp`, §1.3 As built (M11)) and the unit sections
(`p2_tsp_unit_tb_top`, `tsp_unit_tb.cpp`, `tsp_unit_ref.cpp`); the copies `ref_copies_tile.h` (§1.1); the glue gained
`set_pass_hook`, `tile_buffer_sel`, `set_color`, `set_offs_kept` and the copies' wrappers. ARCHITECTURE 3.7.7, 3.8, 3.9
"As built (M11)" give the choices, 3.12 the die agreement. Where the tree differs from the text below:
- **The pass drain is not taken after a TR_PRESORT pass.** With a drain after every pass (P0 waits for the eop point to
  leave P10), pre-sorted primitives (a pass each) could never meet in the blend, and the P10 forward mutant could not
  fail anywhere; ARCHITECTURE 3.7.7's hazard ("TR_PRESORT puts primitive k's last pixel and k+1's first pixel at the same
  place, one clock apart") assumes they go back to back. So they do, the forward carrying the blended value; every other
  pass is drained at P10. Timing only (the drain-off mutant passes the values).
- **The P10 forward's case among the inputs**: no console page of M11's list and no dump of the tile subset has a
  pre-sorted primitive whose first pixel is the one before's last (agents/m11/mutscan: the mutant without the forward
  passes all of them); scenegen seed 180 has one, and the mutant's probe is that seed (always-run in tsp-tile-full). The
  unit section's repeated pixels catch it too.
- **The tile buffers swap** where refsw3's write-out swaps them (between entries), pulsed by the testbench with the pipe
  idle, until M12's controller.
- **offsKept is zero at power-on** (`rst`; refsw3's static starts at 0) and loaded by the testbench from a capture's state
  (`ok_we`); never cleared otherwise.
- **The texture path's choices** (placeholder organisation [G T8]): the cache gathers a point's taps into registers (four
  read ports, one fill at a time); TEXT_CONTROL[17]'s byte swap is applied at the cache's output (the VQ index bytes are
  read before it); the palette RAM has four asynchronous read ports. The bumphang counter (MT9, D6) is not built.

**Gate results (2026-11-24, J 16, agents/m11/gates).** `make tsp-tile` PASS, 590.6 s wall, CPU 8,482 s, 90 %
utilisation (the pole texctl_bankmip 457 s: VQ bank pages, scattered texels); inputs: the tile subset (tb/tile/subset_tests,
subset_dumps, subset_seeds) and M11's console pages (tb/tsp_tile/subset_tsp_tile.txt: texfmt, sample, mip, mipbil, texctl*,
texfar*, coordfix, yuvbil, bump*, env, alphatest, fog, tspw, supsample*, ss*, trimin, trifade, blend, blendsel*,
offspersist), at most 8 renders each: 93 pages, 33 dumps, 200 seeds, 326 cases, 822 renders.
- tile (--vramvary 7): 326 cases, 177,556 entries, 450,665 SHADE passes (229,509 pre-sorted), 14,797,090 items (89,905
  null), 258,771,056 pixels, 253,972,223 tile-buffer writes, 10,425,939 feedback messages, 174,664 swaps, 61,504,332
  secondary-port reads; 1,222,867,964 checks, 0 failures: every pixel's write, every feedback message, both buffers after
  every pass, the stuck alpha and offsKept at every pass end, every word at every render's end. VRAM-race renders: 0.
- unit-tex: 2,000,000 random texture points against p2ref::texture_filter, 0 failures; unit-shade: 1,000,000 random pixels
  (SupSample's four points among them), 8,636,154 checks (P7 against the shade / bumpLight copies, P8 fade(fog), P9 the
  average copy, P10 stuck, alpha test, BlendingUnit's write, the feedback), 0 failures; lint-tsp-tile PASS.
- Clocks (reported, not gated: MT6, T8): 632,307,985, 2.444 a pixel; texture stalls 237,185,627 clk (1,534,637 line fills:
  ~140 clk a fill under --vramvary's random latency, ~18 without), feedback block 5,196,880, the testbench's holds
  10,939,305, the pass drain 3,406,787. Untextured pages 1.03 clk a pixel (blend); SupSample and VQ-bank pages 4-10.
- `make tsp-tile-mutants` PASS (193.5 s): PLAN M11's list, all caught: the 10 of rtl/v1/tsp (the blend's 255, stuck alpha
  never set, offsKept loaded at P0 instead of P7, the fog index without +1, fade before fog, SupSample's sum >> 2, the
  run-only write, the P10 forward off (on seed 180's back-to-back pre-sorted primitives), DstSelect's dst from buffer 1,
  PT_MV alpha-testing every pixel) and the 5 of rtl/v1/tex (bilinear as one sum, YUV by memory order, the VQ bank XOR
  after +2048, the byte swap on index bytes, the 1x1 YUV level not as 565); of the structure 9 in tsp (bump light
  interpolated, offsKept by any texture, decal alpha, the bump quadrant, vertex fog without Offset, fog of a negative
  1/w, anyfail counting run-only pixels, stuck not cleared at eoe, PT_ALPHA_REF's low byte), 11 in tex (twiddle u / v,
  strided flip, the half texel at the level's size, clamp below 0, declared V, the cache tag's top bit, no flush,
  palette 8's bank, the strided widening, IgnoreTexA, the bump weight) and 4 in tbuf (the write-out's read into P10's
  register, the write-out winning the secondary port, no swap, writes not through sel): 39 caught of 39; the timing one
  (the pass drain off) passes, as it must.
- **tsp-run with the longer pipe** PASS (88.4 s): every M10 count unchanged (random 96,248,779 checks, super 38,592,133,
  console 463,795,124: every reading of every set the console's where refsw3's is), run start's pitch as in M10;
  `tsp-run-mutants` 21 caught, the 2 timing ones passing. `make tsp-run-full SAMPLE=3315927` PASS (162 s): every item,
  24,681,778 uvmeas readings of 24,681,778.
- **Every earlier gate** (agents/m11/gates/all.txt): scaffold, lint, fp, isp-edge, isp-depth, isp-setup, refglue-selftest,
  isp-tile-op, isp-tile, sort, tsp-setup PASS; every mutant gate in full PASS with M10's counts (fp 92, isp-edge 36,
  isp-depth 29, isp-setup 16, refglue 12, isp-tile-op 27, isp-tile 23 (its per-tile barrier one passing, as it must), sort 11, tsp-setup 17).
- **Sampled full gates** (rule 10): `isp-tile-full SAMPLE=2704611883` PASS, 5,730 s wall (CPU 83,958 s, 92 %; the pole
  ispcache 2,757 s): every one of the 6,084 phase-halt items (18,386 renders, 66,820,640 checks) and 20 free-running items
  (12 always-run; 92 drawn ones not started at the deadline), 0 failures; `sort-full SAMPLE=918274465` PASS, 498 s: 868
  of 3,940 items, 15.9 % of the weight, 0 failures. `tsp-tile-full SAMPLE=1559023471` PASS, 4,218 s wall (CPU 60,490 s, 90 %; the
  pole ssrare/r8-15 556 s; the captures at up to 256 renders first): every case once (one of its items at random: 231
  pages, 855 dumps, 5,000 seeds, 6,084 cases), the always-run items and the unit sections whole: 6,117 of 7,434 items,
  64.5 % of the predicted weight, 8,019 renders, 1,101,743,803 pixels, 7,121,268,683 checks, 0 failures; 4 VRAM-race
  renders (scenegen seeds 1156, 1295, 2013, 3079: texture reads of words their write-out changed), 0 differences there. The
  mandatory items alone were predicted over SAMPLE_BUDGET (no cost file: static estimates; the sample's WARNING line,
  D12), so no optional item was drawn; the next sample has this run's cost file. Clocks 4.03 a pixel.



**Deliverables.**
- `p2_tex_coord`, `p2_tex_addr`, `p2_tex_cache` (C4; placeholder organisation, ARCHITECTURE §6), `p2_tex_decode`,
  `p2_tex_filter`.
- `p2_pp_shade` (with `offsKept`), `p2_pp_fog`, `p2_pp_ss`, `p2_pp_blend` (stuck alpha, alpha test, blend, forward,
  feedback, the pass drain).
- The tile-buffer RAMs of `p2_tbuf` and the secondary port (not yet the controller).

**Gate** `make tsp-tile` (§1.3):
- Every tile-buffer word after every pass of the tile subset.
- The PT outcomes; `offsKept` and stuck alpha at each pass end.
- Inputs add texfmt, sample, mip, mipbil, texctl*, texfar*, coordfix, yuvbil, bump*, env, alphatest, fog, tspw,
  supsample*, ss*, trimin, trifade, blend, blendsel*, offspersist and the dumps.
- Unit sections for `p2_tex_filter` and `p2_pp_shade` against `p2ref::texture_filter` / `combiner` / `bump` / `fog`
  / `blend` and the `bumpLight`, `shade`, `fade` and SupSample copies, on random inputs.

**Mutants.**
- bilinear as one sum of four;
- YUV paired by memory order;
- the VQ bank XOR after the +2048;
- byte swap applied to index bytes;
- the 1x1 YUV level not as 565;
- the blend 255 not counted as 256;
- stuck alpha never set;
- `offsKept` loaded at setup time instead of at P7;
- the fog index without `+1`;
- fade before fog;
- SupSample sum >> 2;
- the run-only write not suppressed;
- **the P10 forward off** (fails on TR_PRESORT back-to-back same-pixel primitives);
- DstSelect's `dst` read from buffer 1;
- PT_MV alpha-testing every pixel of a run.

### M12. Tile buffers, write-out, sequencer, `p2_core`, `p2-offline`

**Status (2026-11-24): done (not committed: the owner's).** `make wout`, `make wout-mutants` (tools/gate/gate_wout.sh,
`tb/mk/wout.mk`), `make frames`, `make frames-mutants` (tools/gate/gate_frames_off.sh, `tb/mk/frames.mk`), `make p2-offline`,
`make p2-offline-dual`, `tools/p2-offline/build.sh`; scratch in `agents/m12/`. RTL: `rtl/v1/regs/p2_regs.sv`,
`rtl/v1/seq/p2_seq.sv`, `rtl/v1/tbuf/p2_tbuf_ctl.sv` and `p2_tbuf_hs.sv`, `rtl/v1/wout/p2_wout.sv` and `p2_wout_put.sv`,
`rtl/v1/p2_core.sv` (every unit; `tb/mk/core_units.mk` lists them); p2_pp_blend / p2_tsp_pp gained the P10 hold and the
buffer-2 interlock, p2_tbuf's debug port is simulation only. Testbenches: `tb/wout/` (`p2_wout_tb_top`, `wout_tb.cpp`,
the reference `wout_ref.cpp` on RenderCORE's frame from the copies core-put / core-prev / core-writeout / core-endframe),
`tb/frame/p2_rendercore.cpp` (p2-offline, the dual mode). ARCHITECTURE 1.3, 2.3, 3.1-3.3, 3.9, 3.10 "As built (M12)" give
the choices, 3.12 the die agreement. Where the tree differs from the text below:
- **The tile queue** (ARCHITECTURE 2.3 As built (M12)): run start needs an entry's tile before its first item, `p2_entq`'s
  record comes with the eoe item; a second queue of ENT_N tiles, pushed when the cutter takes the entry's first command.
- **The action's point**: the eoe point in P10 and the pending action hold P0 - P9 (a bubble in P10), so the next entry's
  first buffer read comes after the swap; every action waits for the write-out (`P2_HS` 0); one or two clocks a tile
  (MT7's to fit).
- **The TSP tile testbench** (make tsp-tile) has the controller and the write-out in place of its swaps (§1.3 As built
  (M11): the testbench now pushes each entry's record into p2_entq with its eoe item and mirrors the controller's swaps);
  it also checks every write-out read of buffer 2 and every word of video memory after each render against refsw3's.
- **The frame gate runs refsw3-offline's own stream** (conventions 7.4.2 As built): capture_prerender.sh keeps it
  (CAP_STREAM=1) and p2-offline replays it, because a test's PC build gives up a readback after 20 s.
- **The race class's input**: no console page of the subset and no seed has a VRAM-race render that differs; the gate's
  is `texctl_bank+0e4=900` (every TEXT_CONTROL write 0x900: bank 9 puts texture A's VQ index bytes in the framebuffer tile
  the region array wrote just before; capture_prerender.sh builds `<test>+<reg>=<value>` with REG_OVERRIDE as run2.sh
  does): its two renders differ from refsw3 in 64 and 48 words under every configuration, in their own class; the
  hazard-detector-off mutant's probe.
- **soft_rst** is decoded but wired to nothing (GAP F11); the register read-back is a RAM of all 2048 words [A].

**Gate results (2026-11-24, J 16, agents/m12/gates).**
- `make wout` PASS (34.5 s; CPU 382 s): 8,000 random frames under `--vramvary 7` and 2,000 without, every word of video
  memory after every frame, the buffers and the swaps at the end: 10,000 frames, 203,253 entries, 160,091 write-outs,
  80,498,705 VRAM writes, 20,971,550,000 checks, 0 failures; every pack mode (1,428-1,429 frames each), factor 0x400 1,404,
  a stream 7,911 (0x401, 0x800, 0x6532, 0x80, 0x3FF, 0x200, 0x1000, random), 0 685; hscale 3,378, render to texture 1,272,
  strips 1,688, clip 3,295, dither 4,960, unaligned bases 1,051; lint-wout PASS.
- `make wout-mutants` PASS (49 s): 16 of 16 in rtl/v1/wout (PLAN's a dither entry, the row counter at 11 bits, the stuck
  row off, strip parity swapped; hscale not halved, the field start without the filter, endStream's last-line row, the
  filter's lead, the line above the first, the filter's sum, the blend weights, the stuck pixel, the clip's max, the
  writer merging across halves, 888 by the physical order, the reader taking P10's word), 5 of 5 in rtl/v1/tbuf (PLAN's
  emptyAfterNoWrite at its own tile and a swap after a no-writeout entry; emptyKeepZ without prevWrittenOut,
  prevWrittenOut by an empty keep-Z, a WRITE not waiting for the write-out).
- `make frames` PASS, 2,713 s wall (CPU 41,722 s, 96 %; the pole ispcache under +vramvary 1,620 s): tb/frames/subset_tests.txt
  (99 pages, at most 8 renders each: the tile subset's tests, M11's TSP pages, scalermeas, sof2sweep, sof2field, fb555,
  scaler, texctl_bank+0e4=900), subset_dumps.txt (33), subset_seeds.txt (1-200 and M11's four race seeds): 336 cases, 865
  renders, each in four configurations (VR_LAT 8; +vramvary 7; VR_LAT 1; VR_LAT 16). In every configuration 850 renders
  equal to refsw3-offline's in every word of video memory, 0 differ; 15 VRAM-race renders (the four seeds, the race
  case's two, and others whose reads touch a word the write-out writes), 2 of them different (texctl_bank+0e4=900 r0, r1:
  64 and 48 words, in every configuration), in their own class; 1,814,036,480 words compared a configuration. lint-core and
  the dual mode (p2-offline-dual on f1wgp_driver: "p2-dual: render 0: equal") PASS. (`cliptest` dropped from the subset:
  KallistiOS only, no PC build.)
- `make frames-mutants` PASS (305 s): the hazard detector off (texctl_bank+0e4=900 under +vramvary), the background not
  shaded with keep Z off (rtl/v1/isp, keepz), emptyAfterNoWrite at its own tile (keepz), a swap after a no-writeout entry
  and the hold off (accbuf): 5 of 5 caught.
- **The earlier gates with the controller in** (agents/m12/gates/all.txt): `make tsp-tile` PASS, 798 s wall (CPU 12,221 s,
  96 %; the pole texctl_bankmip 324 s): 326 cases, 822 renders, 258,771,056 pixels, 174,664 swaps (the controller's), 178,759,680
  write-out reads, 5,114,688,467 checks (now with every word of video memory after every render), 0 failures, 0 VRAM-race
  renders; clocks 8.52 a pixel (the write-out's C5 traffic and the hold in; reported, not gated). `tsp-tile-mutants` 40 of 40
  caught (M11's tbuf ones on the real write-out's reads). tsp-run PASS with M10's counts, its mutants 23 caught, the timing
  ones passing; scaffold, lint (with lint-wout, lint-core on p2_core), fp, isp-edge, isp-depth, isp-setup, refglue-selftest,
  isp-tile-op, isp-tile, sort, tsp-setup PASS and every mutant gate in full PASS with M11's counts.
- **Sampled full gates** (rule 10; M12 has no -full gate of its own: frames-full is M13's): `tsp-run-full SAMPLE=2154751099`
  PASS (62 s: every item, 24,681,778 uvmeas readings of 24,681,778); `isp-tile-full SAMPLE=3446901960` PASS, 1,946 s wall
  (CPU 29,442 s, 95 %; the pole ispcache r0-7 free-running 962 s): every one of the 6,084 phase-halt items (18,386 renders,
  66,820,640 checks) and 169 of 7,401 free-running items (12 always-run, 157 drawn), 0 failures; `sort-full SAMPLE=1482503106`
  PASS, 220 s: 850 of 3,508 items, 20.5 % of the weight, 0 failures; `tsp-tile-full SAMPLE=759787260` PASS, 3,213 s wall
  (CPU 48,884 s, 95 %; the pole sscolor r0-15 361 s), now with the controller, the write-out and the video memory check:
  every case once (6,084 items), the always-run items and the unit sections whole, 6,117 of 7,410 items, 23.2 % of the
  weight, 8,188 renders, 1,169,308,902 pixels, 736,162 swaps, 23,317,969,442 checks, 0 failures; 4 VRAM-race renders (the
  seeds of M11), 0 differences there. The mandatory items alone were predicted over SAMPLE_BUDGET (1,800 s), so no
  optional item was drawn (the sample's WARNING line, D12, as in M11).
- Clocks (reported, not gated: MT7, MT9; ev_tsp from STARTRENDER at VR_LAT 8, no variation): the 865 renders 456,216,808
  clocks; the 33 dumps 0.41-4.66 M clocks a frame, median 1.40 M (4-47 ms at 100 MHz; ISP 1-3 % ahead of the TSP's end);
  a test page of 300 tiles about 0.4 M (1.4 k a tile: the write-out's 1,045-1,357 plus the hold). Under +vramvary the
  same renders take 5.7 times the clocks (2,624,731,378), at VR_LAT 1 / 16 0.97 / 1.06 times. Simulation: ~180 k clk/s
  for the whole core (clang -O3, no PGO).


**Deliverables.**
- The `p2_tbuf` controller: actions on `eoe`, the shared secondary port, the DstSelect interlock, `p2_tbuf_hs`
  (refsw3-equivalent until T11).
- `p2_wout` (line FIFO, scaler, clip, strip buffer, pack, dither, C5).
- `p2_seq`, `p2_regs`, the rest of `p2_mem`.
- `p2_core`, `tb/frame/p2_rendercore.cpp`, `tools/p2-offline/build.sh`, the dual mode.
- The VRAM model's hazard detector.

**Gate.**
- `make wout`: the write-out against the `put` / scaler copies. Random tile streams, every packmode, dither, clip,
  strip sizes, scaler factors 0x400 / 0x401 / 0x800 / 0x6532, Y_COEFF values, hscale, render to texture.
- `make frames` = `gate_frames_off.sh --subset`: every word of video memory after every render equal to
  refsw3-offline's, on `tb/frames/subset_tests.txt` and `subset_dumps.txt`, VRAM-race renders in their own class.
  Also run under `+vramvary` and at `VR_LAT` 1 and 16.

**Mutants.**
- a dither entry changed;
- the scaler row counter at 11 bits;
- the stuck row off;
- strip parity swapped;
- emptyAfterNoWrite writing at its own tile;
- a swap after a no-writeout entry;
- the background not shaded with keep Z off;
- the hazard detector off (a texctl_bank-style scene with a VQ index in the framebuffer must then fail under
  `+vramvary`, which shows that the race class is real).

### M13. All frames, console archives

**Status (2026-11-26): done; verified from a clean build (every gate above reproduced, the sampled -full gates on fresh seeds).** `make frames-hw` / `frames-hw-full`
(tools/gate/gate_frames_hw.sh, `tb/mk/frames_hw.mk`), `make frames-full` and `make frames-unit-mutants`
(tools/gate/gate_frames_off.sh `--full`, `--unit-mutants`), `make refsw3-known`, `make ztap-cmp`; scratch and gate logs in
`agents/m13/`. New: tools/gate/capture_hwstream.sh (a run's whole stream, refsw3-offline's pages beside it),
frames_hw_run.sh / frames_hw_cmp.py (one archive item and its verdict), ztap_cmp.cpp (the depth tap's keys in refsw3's
bits, tb/common/zkey.h), frames_mprobe.sh and frames_unit_mutants.py (the M6-M12 lists on one control), the subsets
`tb/frames_hw/subset_*.txt`, `tb/frames/mutants_seq.txt`, `unit_mutant_lists.txt`, `unit_mutant_reasons.txt`. RTL: the
simulation-only depth tap in `rtl/v1/p2_core.sv` (`+ztap`, conventions 7.5), p2_regs' ID / REVISION constants (M12's
open item, ARCHITECTURE 3.1 As built (M13)); the Makefile's `RTLV1` (every unit folder's default under it, so that one
copy of rtl/v1 is one mutant control). Where the tree differs from the text below:
- **refsw3-known has three sections** (tests, sets, dumps: §1.4 As built (M13)); at `4f3efe15` / `a932980` refsw3 is the
  console's in all of them (237 tests, 185 sets, 786 frames, 63 vram_out), so every comparison of this milestone is
  "equal to the console". A partial run (make refglue-selftest's README tests) writes `refsw3_known.partial.txt`: it had
  overwritten the gate's file once (the hw gate then recomputed it, 480 s).
- **The archived sets** are judged by archive_check.sh's steps, not the script (conventions 7.4.3 As built).
- **frames-hw's subset** is make frames' 77 console pages with a fit/hw archive whose whole stream refsw3-offline renders
  in 5 s or less, one set of each measuring test (8), make frames' dumps with a `hw.png` (11) or a `vram_out` (22), both
  zdumps; base and +vramvary (the VR_LAT sweep is make frames').
- **frames-full** takes every git-tracked pvrtest2 / pvrio test run2.sh accepts but dumprender (253; ta-perf, ta-probe,
  ta-tests and yuvconv render nothing), fit/hw's override variants, make frames' race case, and every dump (855: the
  .pvrdmp and the legacy ones), their first 256 renders (FRAMES_FULL_MAX).
- **The sampled -full gates' mandatory items exceed the budget here too** (D12): frames-full's every case once in base
  alone is 58,556 CPU s (13,008 renders), frames-hw-full's 224 tests, 185 sets, 849 dumps and 2 zdumps in base 68,140
  predicted (the cost file's); no optional configuration was drawn. The fit/hw tests whose base item alone is predicted
  over the budget (13 in the final sample: the readback searches, 1,100-6,600 renders at about 4 s a render) are listed
  in the summary and left to the exhaustive run (`FRAMES_HW_MAX_ITEM`). The first frames-hw-full sample's estimates (30
  times refsw3-offline's seconds) were too low for the readback searches (about 4 s a render: depth2_cneg's 2,096
  renders 7,200 s), so it ran ten of them and depth2_cneg hit the item timeout of 7,200 s (p2-offline killed, its pages
  incomplete: the one failing item, not a difference; every other item of that run passed). The estimate is now at
  least 4 s a render, the cost file holds the measured seconds, the item timeout is FRAMES_HW_TIMEOUT (86,400 s), and the
  sample was run again with a fresh seed (below): the items predicted over the budget alone, depth2_cneg among them,
  are left to the exhaustive run.
- **One folder per item**: frames_hw_run.sh gave a scene's vout and z items one run folder (`<root>/<scene>`); the first
  frames-hw run happened to run them apart, the second (ordered by the cost file) ran them together, the vout item cleared
  the folder the z item's tap was writing, and both z items failed (no `ztap.txt`). Tests keep `<root>/<run>`
  (compare2.py's PVR_TESTS layout), the other kinds use `<root>/<kind>/<name>`; frames-hw and frames-hw-full were run
  again.
- **The M6-M12 mutants through the frame subset** (make frames-unit-mutants): 141 of 165 caught; the 24 others only by
  their unit gates, each with its reason in `tb/frames/unit_mutant_reasons.txt` (9 change only state, order or timing
  that never reaches video memory; 15 change values only on inputs the subset lacks). Five are outside p2_core's build
  (tools/gen's four generator mutants, the frame testbench's hazard-detector mutant). The survivors' cost made the gate
  13,986 s (a survivor runs every case: 5,346 CPU s).

**Round 2 (2026-11-25, the verifier's second review; agents/m13/gates/r3).**
- **Readbacks were not compared (blocking).** 36 fit/hw tests search by reading video memory back (depth2_*,
  depthgaps_*, nantr_*, perpmean_*, zovf_*, zword, zstart, zexfil, probes_zs25z); the PC program computes the stream
  after each readback, and pages such as depth2_cneg rows 470 / 471 or depthgaps_zadd page 0, from the answer. The
  capture kept only the last answer and the replay deleted the RTL's answers unchecked, so those regions were refsw3's
  numbers whatever the RTL did. Now capture_hwstream.sh numbers every readback (`rb.<k>.bin`) and keeps refsw3-offline's
  answers' md5 (`readbacks.txt`), frames_hw_run.sh numbers the replay's, and frames_hw_cmp.py compares each (a check
  each, a failure each that differs, the race class after a VRAM-race render), reported per kind and configuration
  (conventions 7.4.3 "Readbacks"). make frames-hw's subset gains the two shortest searches (depthgaps_zadd 24
  readbacks, depthgaps_detneg 58), always_run.txt depthgaps_zadd under +vramvary. Checked by hand: a reference answer
  altered in the capture fails the item ("readback 5 ... differs", 1 failure). frames-full compares every word of video
  memory after each of the first 256 renders, so it covers a search's answers only that far: the readbacks of the 18
  searches left out of the sample (below) are checked only by frames-hw-full's exhaustive run.
- **ztap_cmp's mismatch counted as a tool failure**: frames_hw_cmp.py reads its last line first (a tampered tap: "22 of 34
  depths", 12 failures); a tool failure only without that line.
- **The left-out list was cut at 1,500 characters**: the summary now names every item, per kind.
- **Coverage**: make frames' subset gains fbpack with every page 565 + dither and 4444 + dither (REG_OVERRIDE of
  FB_W_CTRL and FB_W_LINESTRIDE: its dither pages 13-16 are past the 8-render cap); tb/frames/mutants_wout.txt (dither
  entry, dither off, rows as x) caught there. tools/gate/ztap_selftest.sh (make ztap-cmp-check, a step of both hw
  gates) taps a tile twice: the verifier's first-entry-wins mutant of ztap_cmp fails it.
- **The left-out tests depend on the cost file**: the sample leaves out the base items predicted over the budget alone,
  from build/gate/frames-hw-full/cost.txt where it has them, else from the static estimate (4 s a render, 30 times
  refsw3-offline's seconds). The round-2 sample left out 18 tests in base (not round 1's 13: the perpmean_* searches
  had no measured cost): depth2_cneg, depthgaps_bigpos / bigslope / nanprod / rstart, nantr_fin2 / word / wreg,
  perpmean_bg / negedge / negslope / negstore, zovf_creg / neg / neg2 / word, zstart, zword; on a clean tree the
  static estimate decides.
- Results: `make frames-hw` PASS, 2,911 s wall (CPU 42,153 s, 90 %; the pole depthgaps_detneg under +vramvary 2,348 s):
  79 tests (79,673 regions, all the console's), readbacks 82 of 82 refsw3-offline's in 2 tests, 8 sets, 11 hw.png, 22
  vram_out, 2 zdumps, base and +vramvary, 0 failures. `make frames-mutants` PASS (360 s): 11 of 11 caught (the three
  dither mutants new). `make frames` PASS, 3,346 s wall (CPU 48,454 s, 90 %; the pole ispcache under +vramvary 1,638 s):
  338 cases, 881 renders, in each of base / vary / VR_LAT 1 / 4 / 16 866 equal, 0 differ, 15 VRAM-race (texctl_bank+0e4=900
  r0 64 and r1 48 words, the rest 0). `make frames-hw-full SAMPLE=3744104271` PASS, 5,220 s wall (CPU 72,635 s, 87 %; the
  pole depthgaps_search under +vramvary 4,855 s, an always-run line since narrowed to depthgaps_zadd): in base 219 of
  237 tests (340,214 regions, all the console's; readbacks 9,212 of 9,212 refsw3-offline's in the 18 searches that
  fit), all 185 sets, 786 hw.png, 63 vram_out, both zdumps; under +vramvary accbuf, depthgaps_zadd, depthgaps_search
  (140 readbacks) and the zdumps; 0 failures, 0 race items. RTL unchanged since round 1, so the unit gates' round-1
  results below stand. make frames-unit-mutants was not run again in full (13,986 s): its 24 survivors were run on the
  two cases the subset gained (agents/m13/um3: tools/gate/mutants.py --only, the control passing): 0 of 24 caught, so
  the report (141 of 165 caught by frames, the 24 with their reasons) stands.

**Gate results (2026-11-24 / 25, J 16, agents/m13/gates).**
- `make frames` PASS, 3,214 s wall (CPU 47,688 s, 93 %; the pole ispcache under +vramvary 1,619 s): 336 cases, 865
  renders, each in five configurations (VR_LAT 8; +vramvary 7; VR_LAT 1, 4, 16): in every one 850 equal to
  refsw3-offline in every word of video memory, 0 differ; 15 VRAM-race renders, listed with their counts (gen_10,
  gen_85, gen_1156, gen_1295, gen_2013, gen_3079 r0, texctl r7, texctl_bank+0e4=900 r0-r7: 0 words differ but
  texctl_bank+0e4=900 r0 64 and r1 48, in every configuration); 1,814,036,480 words compared a configuration, now the
  queue's per-group check counts (M12 note 3).
- `make frames-mutants` PASS (286 s): 8 of 8 caught, M12's five and M13's three sequencer mutants (a 5-word entry read as
  6 on seed 18; pre_sort per entry for 5-word entries on seed 78; pre_sort from ISP_FEED_CFG for 6-word entries on seed
  28). A fourth (a 5-word entry's punch-through list from another word) reaches no seed of 1-200 and was dropped; the
  first probe tried for the first, seed 6, hid it in the race class (D13).
- `make frames-hw` PASS, 2,665 s wall (CPU 38,635 s, 91 %; the pole texfmt under +vramvary 1,977 s; the final run, after
  the folder fix and the per-group counts; the first, 3,139 s, had the same results): 77 fit/hw tests (79,562 regions,
  150,908,928 pixels a configuration, all the console's), 8 sets
  (15,214,681 readings), 11 hw.png frames (3,379,840 pixels), 22 vram_out (46,137,344 words), the 2 zdumps (36 depths:
  the depth tap equal to the console's read-out everywhere); 0 refsw3-known regions, 0 race pages, 0 input-stale; in
  base and +vramvary; the queue's per-group check counts are the real ones (as M12 note 3 for make frames).
- `make frames-unit-mutants` PASS (reported: 141 of 165 caught, above), 13,986 s.
- Every earlier quick gate and mutant gate in full PASS: scaffold, lint, refglue-selftest, refglue-mutants (12 of 12), fp,
  fp-mutants (92), isp-edge, isp-edge-mutants (36), isp-depth, isp-depth-mutants (29), isp-setup, isp-setup-mutants (16),
  isp-tile-op, isp-tile-op-mutants (27), isp-tile, isp-tile-mutants (23), sort, sort-mutants (11), tsp-setup,
  tsp-setup-mutants (17), tsp-run, tsp-run-mutants (23), tsp-tile, tsp-tile-mutants (40), wout, wout-mutants (21).
- Sampled full gates (rule 10, fresh seeds): `isp-tile-full SAMPLE=198813313` PASS, 2,800 s wall (CPU 40,369 s, 90 %):
  every one of the 6,084 phase-halt items (66,820,640 checks) and 1,017 of 7,401 free-running items (12 always-run,
  1,005 drawn), 25.2 % of the weight, 0 failures; `sort-full SAMPLE=3845980285` PASS, 203 s: 1,869 of 6,622 items, 15.8 %
  of the weight; `tsp-run-full SAMPLE=2096531798` PASS, 64 s: every item; `tsp-tile-full SAMPLE=4051064810` PASS, 3,180 s
  (the unit sections whole, every case once: 6,117 of 7,434 items, 36.8 % of the weight, 8,026 renders, 1,100,075,612
  pixels, 22,058,586,195 checks, 0 failures; 4 VRAM-race renders, 0 differences there; the mandatory items alone over its
  1,800 s budget: the D12 WARNING); `frames-full SAMPLE=417147093` PASS, 6,312 s wall (CPU 68,204 s, 68 %; the pole
  ispcache under +vramvary, all 18 renders, 4,880 s, an always-run line since dropped): every one of the 1,108 cases in
  base (13,008 renders: 12,994 equal, 0 differ, 14 VRAM-race of which 3 differ: texctl_bank+0e4=900 r0 64, r1 48, r13
  80 words; 27,279,753,216 words compared), the always-run items under +vramvary and VR_LAT 4;
  `frames-hw-full SAMPLE=1650643084` PASS, 4,669 s wall (CPU 67,707 s, 91 %; the pole depth2_halfo 3,775 s): in base 224
  of the 237 fit/hw tests (340,275 regions, 562,111,488 pixels, all the console's; 32,971 renders), all 185 archived sets
  (495,262,334 readings), all 786 hw.png frames (231,063,040 pixels), all 63 vram_out (132,120,576 words), both zdumps;
  the always-run items under +vramvary; 0 refsw3-known regions, 0 race pages, 0 input-stale. The 13 tests left out
  (predicted over the budget alone: depth2_cneg, depthgaps_bigpos / bigslope / nanprod / rstart, zovf_creg / neg / neg2,
  nantr_fin2 / word / wreg, zovf_word, zword) wait for the exhaustive run; the first sample (seed 2274194907, 7,830 s)
  ran seven of them to a pass (depthgaps_bigpos, bigslope, nanprod, rstart, zovf_creg, neg, neg2) and depth2_cneg to its
  item timeout (above). **Correction (round 2):** that run did not check any readback (below), so its 224 tests were
  console-compared only where no readback steered the stream; the round-2 sample replaces it.
- Clocks and frame times (reported, not gated: MT7, MT9; ev_tsp from STARTRENDER, VR_LAT 8): make frames' 865 renders
  456,216,808 clocks (VR_LAT 1 / 4 / 16: 0.97 / 0.98 / 1.06 times, +vramvary 5.75 times); frames-full's 855 dumps 1.34 G
  clocks, 0.06-36.0 M a frame (omikron_kayl2 the longest), median 1.28 M, mean 1.57 M: 13 ms a frame at 100 MHz (0.6-360
  ms); frames-full's 13,008 renders 5.37 G. Simulation: about 93 k clk/s a process with 16 at once (1.34 G dump clocks in
  14,318 process-seconds).

**Gate.**
- `make frames-hw` (subset), then once at the end:
  - `make frames-full`: every pvrtest2 page and all 786 dumps against refsw3-offline;
  - `make frames-hw-full`: every `fit/hw` test enumerated at gate time (219 at `b54c934`, `*_races` excluded), the
    archived sets, 786 `hw.png`, 63 `vram_out`, `zdump_data` through the depth tap.
- Pass: refsw3-equal everywhere refsw3 is console-equal, by the computed `refsw3_known.txt`; refsw3-known regions
  not worse.
- The `*_races` tests are left to MT8.

**Mutants.** Re-run the M6-M12 mutant lists through `frames` (the subset), to show the frame gate catches them too.

### MT0. Timing harness

**Deliverables.**
- The timed-scene source (D7: the owner's PC emission, or `tm_emit.cpp`).
- The `p2:` timing lines.
- `gate_timing.sh` with the formula of §1.5, and the K fit.
- `races_variable.txt`, `races_expected.txt`, `docs/probes.txt`.
- `P2_TIMED_WRITES`.
- `+occlog` on every unit.
- Optionally `model/timing`.

**As built (2026-11-26).** `make timing-harness` PASS (about 20 s), `make timing-harness-mutants` PASS (3 of 3),
`make timing-fit` (VR_ROW 10, K 319), `make timing-report` (the starting table, timing.md §11.3). The RTL changes beyond
the taps: p2_wout_put's 888 straddle in one clock and its 16-word write FIFO (ARCHITECTURE §3.10 As built (MT0); the die check in §3.12 "MT0"), which
the gate needs (the format dependence); the functional gates are bit-identical. §1.5 As built has the rest.
Round 4 (2026-11-27, the verifier's round 3): `races_var.py` keys a timing line by every number between its kind and
"W" (the 72 `T flush v fb n` lines were dropped before) and judges each line's least (end: min of t1 t2): 40 of the
128 lines vary (timing.md §11.4); `+occlog` gains PTC, IBUF, TILEQ, ENTQ, REGS (27 tracks, conventions 7.5); the
write FIFO's die check is in ARCHITECTURE §3.12 "MT0". The RTL change is simulation only (`` `ifndef SYNTHESIS ``):
lint, timing-harness (32.6 s), timing-harness-mutants (3 of 3, 80 s), timing-report (761 s, the same table) and
frames-mutants (3 of 3, 566 s) PASS; the round-3 runs of every other gate stand.

**Gate** `make timing-harness`:
- `K` fitted on the empty 0888 tile (3005).
- The empty 16-bit tile (2695) and the 888 tile (2755) checked against the same `K` within 0-14. That checks the
  write-out's format dependence (tim §3.1).
- A planted mutant (+1 clk a run in the cutter) must make the gate fail on the `cut` scenes.

### MT1-MT9. Cycle agreement, stage by stage

Each milestone gates the REPORT.md / `tables.txt` numbers of its stage with the §1.5 tolerances. Where a number is
used to fit a parameter, it is listed under "fits" and not gated. Where the mechanism is GAP, the number is
"reported" until its probe returns.

| id | fits (once) | gated | reported until a probe | probes |
|---|---|---|---|---|
| MT1 | `ISP_NM`, `ISP_NA`, `L_*` (checked to give 16 / 19 already at M4); `MV_GAP` on the 2-triangle volume 65 | ISP per object: 16, 15.05-15.1 culled, 19 sprite, 32 sprite 32x32, 34 quad (strip of 2), the quad-by-height table, modifier volume 65 for each further volume once `MV_GAP` is fitted on the first; list pointer 20-31 | strips 16 / 34 / 53 / 68 / 87 / 102 (T2); thin triangles (T2); first objects 72..4010 (T1); FPU_PERP_VAL and big-edge costs (T2) | T2, T1 |
| MT2 | `RUNQ_N`, `PXQ_PIX`, `PXQ_RUNS` on the four ispq points 436 / 443 / 462 / 476 (ARCHITECTURE §3.5) | cut 1 clk a run (cut tables); the ispq rows **not** used in the fit: background 565 (437 runs left, lead 15250), one sprite (435, 19916), 2 and 4 sprite rows (434, 19894 / 19874), each with its pace; the ISP bit of seen polygons (+30, +209, +5104, +23753); spanahead bursts 45-70 runs, 180-290 clk | **the 32x1-rows case** (lead 2882, pace 1736: T3); the cut overlap table (58 of 128, 11 of 256: T4) | T3, T4 |
| MT3 | — | order.py on the 23 TM_ORDER scenes: out-of-order counts 6 / 20 at window 96 (runs 38 / 39) once the early drains are understood | the early drains; sort-off orders (T5) | T5, T1 |
| MT4 | `ALU_NM`, `ALU_NA`, `L_*` (TSP) if the scheduler needs a choice | setup 39 / 48 / 64 / 49 / +5.00; the sprite table (h x w); look-ahead 11.2; the dcalcs burst stalls | **PT 58** (no structural cause, GAP); sort-off 44 / +19 / 12 and the crowded-lines table (T6) | T6 |
| MT5 | — | run start 3.9 / 4.2 / 6.3; 4.7 / 6 / 8; share 13.7 / 22.8; **D22's 42 cells** (PLAN 5 D22 (a), tools/timing/gate_d19.py's `D22` set, reported in MT4): the sorted 4x4 / 2x8 / 4x8 sprite cells untextured and 565 at 0x101 and 0x10101 (39.8 / 44.7 / 44.3, 565 49.6 / 55.8 / 56.5 clk a sprite), the 2x8 cells' DCalcCtrl addition (+4.42, 565 +4.45), the sort-off 4x4 / 4x8 cells (132.0 / 234.4, 565 162.7 / 289.1; within 5 %), the eight cheap-shadow cuts of 4x4 / 2x8 / 4x8 / 1x8 (+22.1 / +31.8 / +57.5 / -7.9, 565 +31.0 / +42.2 / +78.0 / -7.9; within 2.0), the look-ahead with a block in use (d19a b 2 0x101 8.8-9.6, 0x10101 3.0-3.3; b 3 0x101 0.96-8.60, 0x10101 0.03-0.94; within 1.0) | lineshare (T7); mixed-`vmask` runs (T19) | T7, T19 |
| MT6 | **`D_PP` on B = 1035** | the per-pixel table (1.01 .. 4.28); align2 parities; first-tile extras; 2.14 memory bound; the small translucent layer 52 / 61 (1x1), from `D_PP` and pcache replays | 8x8 / 32x1 layers 100 / 114-119 (T13); cache organisation (T8) | T8, T13 |
| MT7 | `WO_FIFO` only if T10 / T15 have returned (`VR_ROW` was fitted at MT0 on clip 0 - clip 4, so the 0888 write-out's 1357 is not gated again) | write-out 1045 / 1105, clip; per-tile overlap 1042 / 1096 / 1358 and 1363 / 1041.5; SEC WRITE +1025; keep-Z costs 17 / 32 / 2981 | **Z clear 142, empty tile 335, the 55-90 of a tile with polygons** (T1, T13); ~370 clk not overlapped at 16 bpp (T9) | T1, T9, T10, T13 |
| MT8 | — | deterministic cells of accbuf_races, keepz_races, ptchunkrun_races, ptchunkcarry_races outside `races_expected.txt`; the blendpos statistic (§1.5); accbuf T end / T stall / T flush thresholds (n = 36 / 32, 56, 96 / 64) within the test's step | the cells in `races_expected.txt` (T11, T12) | T10, T11, T12, T20 |
| MT9 | — | T17's display-off frames once T17 exists; hangs (behind D6): bumphang's stop tile and carry-over, two empty keep-Z tiles, the SCALER_CTL change | rendertimes.txt (display on; tolerance after G4) | T15, T17, T18 |

### MT1 As built (2026-12-03; docs/timing.md 12)

**Gate** `make timing T=isp` (tools/timing/gate_timing.sh --stage isp; tb/timing/gate.txt group `isp`): 71 checks PASS, 47
reported. Gated (PLAN 1.5 tolerances): the per-object slopes of the TSP's bit over 64 / 128 / 256 objects of behind /
never / pass (the tile alone) for the triangle (16), quads (34: strip of two, 8x8, textured, offset, 1x1, 32x1), the
quad 32x32 (64), the sprites 8x8 / 1x1 (19) and 32x32 (32), the half-pixel triangle (16); the quad-by-height table over
64 / 256 (32 wide: 34 .. 64; 1 wide up to 16 lines: 34; ten places of an 8x8 quad); the textured quads of `prim`; the
culled triangles by the ISP's bit (15.09 / 15.06, RTL 15.0); `MV_GAP` fitted on mvn 0 2 - mvn 0 1 (65) and every further
volume (`mdiff`: the 7- and 2-volume differences, mean of the four repeats, within 5); the five list pointers (single
differences 31 / 31 / 29 / 29 / 29 against 28 / 28 / 31 / 25 / 28). Reported (`r` lines): strips 1-6 (T2: 16, 34, **50**,
68, **84**, 102 against 16, 34, 53, 68, 87, 102), the sprites and the control triangle with an entry in front (18.8 / 18.7
/ 15.87 by the ISP's bit against 19 / 16: the same objects alone measure 18.9 / 15.95; MT2's ISP lead), the thin quads
(1 wide past 16 lines, 8: T2), the first objects (abs residuals +20 .. +35 for 1-2 objects, -110 .. -127 from 32 on: the
console hides ~120 clk of ISP work beside the tile's fixed part, T1), the first volume, a one-triangle volume, the ISP
bit's absolute time (-330, MT0 -375). The abs criterion is not gated on the object scenes for that reason: the first
objects' overlap is T1's (PLAN MT1 row "reported until a probe").
**Fits.** `ISP_NM`, `ISP_NA`, `L_*` checked, not changed (M4's TRI 16 / QUAD 18 / culled 15); `MV_GAP` 1 (`make timing-fit
T=isp`); K re-fitted once on the same empty tile (the scans moved it: K = round(2998.5 - 2723) - 7 = **269**, VR_ROW 10
unchanged; PLAN 1.5's rule) and every MT0 check re-run (`make timing-harness`: the 565 / 888 tiles, the cutter: PASS).
**Mechanisms** (ARCHITECTURE 3.4.1-3.4.5 As built (MT1)): the walker's block read (`OLW_BURST` 8); 16 parameter reads
outstanding (`PF_OUT`, `RSP_N`); the setup's input port (three corners a clock in vertex-buffer order: a quad's fourth
+1, a strip's odd triangle +2); `MV_GAP` after a closing triangle; the heads of the translucent / translucent modifier /
punch-through lists scanned before SHADE(OPAQUE), a list scanned empty not read again, SHADE(OPAQUE) the entry's last when
no later list holds a primitive (with it, in `p2_core`: the tile queue's record at an entry's first command, and
`ev_isp` only once ctl has finished the last entry; a first try without them failed 22 frames items). Functionally the same (every gate's values; the isp_tile testbench's phase-halt eoe
expectation follows the new `last`, the isp_setup testbench's cycle model the corner loads and `MV_GAP`).
**Mutants** `make timing-mutants T=isp` (tb/timing/mutants_isp.txt): 6 of 6 caught (each mechanism taken away).
**Also (the owner):** progress counters in every queue and mutant gate (conventions 7.8, `build/gate/<gate>/progress.txt`);
the sampled gates' budget (rule 10 above); `+isptrace` (conventions 7.5). No console run (T1 / T2 open; the archived
numbers sufficed for the gated values).
**The rest of the regression** (agents' run, 2026-12-03/04): every quick gate and every mutant gate PASS (frames-unit-mutants
141 of 165 through the frame subset, as MT0); the frame gates' pinned VRAM-race list rewritten (texctl_bank+0e4=900's race
renders now equal refsw3, timing.md 12.5; frames' first run failed only on that list, the rerun PASS) and the frames-mutants
race probe checking it (hazard-off caught). The sampled gates (wall at J 16 against the 4000 / 900 s budgets): seed 95266
with MT0's cost files (recorded on a loaded box): isp-tile-full 1007 s (predicted 3908), tsp-tile-full 2134 s (3778),
frames-full 1132 s (3965; failed on the race list only), frames-hw-full 3140 s (3778), sort-full 168 s, tsp-run-full 61 s;
with the calibration (seed 73021): isp-tile-full 3078 items, 2244 s (3778), tsp-tile-full 1390 items, 3195 s (3778);
frames-full: seed 73021 ran frames-vary scalermeas (a static estimate, its family over the budget) into the 7200 s item
timeout (76 renders equal, then the timeout: FAIL), so a family left to the exhaustive run is left out of the random draws
too; seed 84887: 499 items, 5220 s (3778: the uncalibrated frames-vary ptchunklag, 1500 predicted, set the wall), PASS.
The starting table (timing.md 12.5): 130 scenes in 0 .. 14 (MT0 88), 5,352 slower (5,601), 855 faster (648). The games
chart (agents/sim-vs-hw, not gated): median 1.687x (MT0 1.70x), 3 of 63 within +-10 % (MT0 3).

### MT2 As built (2026-12-05; docs/timing.md 13)

**Gate** `make timing T=ispq` (tools/timing/gate_timing.sh --stage ispq; tb/timing/gate.txt group `ispq`): 20 checks
PASS, 32 reported (about 60 s; round 3: the fit's three points no longer gated, rule 6). Gated (PLAN 1.5 tolerances; the
runs left within 5 runs, `RUNS`: the tolerance §1.5 records, decision D14 accepted by the owner 2026-12-08, taken from the fit's own worst residual, 4.3,
rounded up):
the cutter, one clock a run (the slope over 64 .. 384 runs, 1.000 against 1.004, and all eight placements of the cut tables
within 5, k 6 and 7 included: 124 / 248 against 126 / 252); the ispq rows not in the fit, each with its pace: background
565 440.6 runs left against 436.7 (lead 15283 / 15250), one sprite 434.1 / 434.9 (19996 / 19916), 4 and 2 sprite rows
434.1 / 433.8 and 434.2 / 434.3; (round 2 gated the fit's three points themselves, 434.1 / 438.4 / 462.0 against 436.4 /
442.6 / 462.2; round 3 reverted that: rule 6) the ISP's bit of seen polygons with long runs, 1 quad 32x32 +31 (+30), 4 quads 8x32 +208 (+209); and (new) the
ISP's bit for each list pointer, 31 / 31 / 29 / 29 / 29 against 27 / 29 / 28 / 27 / 28.
**How tightly the gate pins the fitted sizes** (round 2, the verifier; round 3: with the fit's points ungated again
(rule 6) `make timing T=ispq` no longer catches PXQ_PIX 128 or PXQ_RUNS 16 (round 2's mutants `pxq-pix-128`, `pxq-runs-16`
are dropped); every fitted size is pinned by `make timing-fit T=ispq` alone, which fails unless the RTL's sizes are the
fit's; the text below is round 2's): every gated runs row but the fit's 16- and 8-pixel
points is 32 pixels a run, where the sizes move the runs left by about 0.7 a place of RUNQ_N and not at all by PXQ_PIX or
PXQ_RUNS; with the fit's points gated, PXQ_PIX 128 (8 / 16 pixels a run -6.2 / -7.3) and PXQ_RUNS 16 (-5.4) fail `make
timing T=ispq` (mutants `pxq-pix-128`, `pxq-runs-16`), but RUNQ_N 304 (-3.0 / -5.0 / -1.0) and 306 at PXQ_PIX 160 stay
within 5: a size one place off is below the console's resolution here and only `make timing-fit T=ispq` (which fails
unless the RTL's sizes are the fit's) pins it. The fit's surface is jagged, not smooth: 305 / 192 scores 23.5 but 306 / 192
136.5, because at 16 pixels a run the runs left jump by 16 (438.4 -> 454.2) where RUNQ_N + PXQ_PIX / 16 passes ~317 (the
ISP's last tile finishing its cut a row-barrier step earlier); docs/timing.md 13.3.
**Departures from the row above** (the tree wins; PLAN 0 rule 6) -- **accepted by the owner 2026-12-08**:
decision **D14** (§5), (a)-(d) with the runs-left tolerance; the 476 point, PXQ_RUNS's upper value, the one-pixel
seen-polygon bits and spanahead move to the first TSP-free milestone (MT4's store, MT5's run start):
(1) the fit runs on three of the four ispq points: the fourth (32 columns of 1x32, one pixel a run, 476) is set-up and
run-start bound in the RTL (pace 9008 against 7205; the store's 16 entries for 32 primitives taking turns, MT4 / T6; run
start, MT5), its runs left are 366 whatever PXQ_RUNS (8 .. 128) and whatever PXQ_PIX, and with it in the least squares
the fit runs to the grid's edge (RUNQ_N 312, sum 10,235 against the three points' 23.5 at 305 / 192); `make timing-fit
T=ispq` prints it (gate.txt `rfitruns`) and the sum over all four for every point. (2) `PXQ_RUNS` is now fitted (round 2:
at the fitted RUNQ_N / PXQ_PIX over 8 .. 128 on the same points), but the points pin only a lower bound: 8 / 16 give sums
177.2 / 52.9 (at 8 pixels a run 192 / 8 = 24 runs fill the credits), 24 .. 128 all 23.46; the tie keeps the RTL's 48
(the fit's rule); its upper value needs the 476 point (MT4 / MT5). (3) The ISP's bit of seen polygons with one-pixel runs
(32 quads 1x32 +5104, 1024 quads 1x1 +23753; RTL 5002 / 22752) and the spanahead bursts are **reported**, not gated: the
first is the TSP's time for its last ~430 one-pixel runs (its per-run and per-primitive costs, MT4 / MT5: the TSP's own
difference on 1024 quads 1x1 is 38339 against 38940), the second needs the console's pixel pace on the 64-tile textured
scenes (the RTL's is about twice it: texture fills and VRAM rows, MT6 / MT7) and its run start (MT5). Reported until a
probe, as planned: the 32x1 rows (T3: runs left 11.8 against 28.1, pace 3598 against 1736) and the cut overlap table (T4:
the RTL hides no cutting behind the next tiles, 128 / 150 / 154 / 176 where the console's are 70 / 1 / 0 / 6).
**Fits** (`make timing-fit T=ispq`, once; round 2: 943 s, PASS): `RUNQ_N` x `PXQ_PIX` over 298 .. 312 x 128 .. 288, least
squares on the runs left at 32 / 16 / 8 pixels a run: **RUNQ_N 305, PXQ_PIX 192** (434.1 / 438.4 / 462.0 against 436.4 /
442.6 / 462.2, sum of squares 23.46, a tie with 307 / 160 broken by the lower RUNQ_N; 300 / 256 gave 49.6); then
**PXQ_RUNS 48** (tied 24 .. 128, above). K stays 269 (bgonly's TSP clock is unchanged, 2723; PLAN 1.5's rule asks no
re-fit), VR_ROW 10.
**Mechanisms** (ARCHITECTURE 3.2, 3.5, 3.7.6, 1.3 As built (MT2)): the arbiter takes the region array's reads first (C0 >
C5 > ... > C1: with MT1's C5 first the 0888 write-out held the sequencer, and the ISP led by 1.6 tiles instead of 14.6);
the ISP's bit is the last entry's eoe accepted (ARCHITECTURE 3.4.8 [I]; MT1's "and ctl done" put the last entry's empty
punch-through phase before it: 173 clk for a punch-through pointer against the console's 28), the render's end (ev_tsp,
ev_vid) still waiting for ctl; the fitted sizes. The cutter needed no change. A timing-tap snapshot at the ISP's end
(`lsort lrst lpxq lpx`) shows where the runs sit (background: run queue 304, sorter 97, SRQ and setup 34, pixel queue 6).
**Mutants** `make timing-mutants T=ispq` (tb/timing/mutants_ispq.txt, the whole tree as the folder: `p2_core.sv` is read from
`$(RTLV1)` since MT2): 5 of 5 caught (C5 first, MT1's ISP bit, a run queue 16 shorter, the pixel queue without credits,
the cutter +1 clk a run; round 2's PXQ_PIX 128 and PXQ_RUNS 16 were caught only through the gated fit points and are
dropped in round 3).
**Also (MT1's verifier, the owner):** the sampled `-full` gates' calibration per group and family from measured per-item
cost, the heavy families covered by a reduced item, what each sample leaves out reported (rule 10 "As of MT2",
conventions 7.8).
**The rest of the regression** (agents/mt2/gates/results.txt, 2026-12-05/06, J 16, one gate at a time): every quick
gate PASS (frames 3321 s with its pinned VRAM-race list unchanged, frames-hw 3006 s, lint, scaffold, fp, isp-edge,
isp-depth, isp-setup, refglue-selftest, isp-tile-op, isp-tile, sort, tsp-setup, tsp-run, tsp-tile, wout, timing-harness,
`timing T=isp` 71 checks, `timing T=ispq`), `make timing-fit T=ispq` PASS (90 points, 8 min 29 s), timing-report PASS (the
races lists unchanged), every mutant gate PASS (frames-unit-mutants 141 of 165 through the frame subset, as MT1;
`timing-mutants T=isp` 6 of 6, `T=ispq` 5 of 5). The sampled `-full` gates (seed 60757; docs/timing.md 13.6 has each one's
predicted and actual wall, per group, and what it left out): isp-tile-full PASS (4293 s queue wall), sort-full PASS (864),
tsp-run-full PASS (150), tsp-tile-full PASS (3388), frames-full: every item PASS but the gate's report step broke (its
script was edited while it ran), rerun with seed 58348 PASS (4917 s, the pinned race list checked); frames-hw-full PASS
(6503 s: a random item predicted at 1,769 s ran 6,503), rerun with seed 18220 PASS (4518 s; test-base scalermeas, 3480 s and a page set compared whole, listed and left to the exhaustive run).
The starting table (docs/timing.md 13.5): 130 scenes in 0 .. 14 (MT1 130), 5,337 slower (5,352), 870 faster (855). The
games chart (agents/sim-vs-hw, not gated): median 1.689x (MT1 1.687x), 3 of 63 within +-10 % (MT1 3). No console run:
the archived ispq, cut, seen-polygon, list and spanahead numbers sufficed for the fit and the gated values (T3 and T4
stay open).
**Round 2** (the verifier's six points; docs/timing.md 13.7; agents/mt2/gates/results_r2.txt, 2026-12-06/07, J 16): `make
timing T=ispq` 23 checks PASS, `timing-mutants T=ispq` 7 of 7, `timing-fit T=ispq` PASS (943 s: RUNQ_N 305, PXQ_PIX 192,
PXQ_RUNS 48 on a tie over 24 .. 128), `timing T=isp`, `timing-mutants T=isp`, timing-harness and its mutants,
timing-report (the table and the races lists unchanged), frames-hw 7,715 s and frames 9,271 s PASS (a box 2.5 x slower
that evening); the sampled -full gates on seed 26154: isp-tile-full 4,283 s queue wall, sort-full 813, tsp-run-full
186, tsp-tile-full 5,120, frames-hw-full 4,973 (every family and every configuration touched; depthgaps_zadd reduced to
16 of 34 check points), all PASS; frames-full: every item PASS but the race list (dump_20kdm2 lat4 r0, never sampled
before; MT1's RTL gives the same race render under lat1 / lat4 / lat16 / vary, so the four lines were added to
tb/frames/races_expected.txt), rerun on seed 36247 PASS (3,593 s). The games chart 1.689x, 3 of 63. The only RTL edit in
round 2 is a comment (p2_tsp_pkg.sv's PXQ_RUNS line), made after the gates. No console run.
**Round 3** (the verifier's six points; docs/timing.md 13.8; agents/mt2/gates/results_r3.txt; no RTL change): (1) the
departures and (3) the runs-left tolerance are put to the owner as **D14** (§5) and §1.5's proposed entry; they are not
decided here. (2) Rule 6 restored: the fit's points are skipped by the stage gate again (gate_timing.py, timing_probe.sh),
`make timing T=ispq` 20 checks, the mutants 5 of 5 (round 2's two size mutants dropped: only the fit pins the sizes).
(4) The sampled gates' wall now follows the budget both ways: the optional items start after every mandatory one (pqlib
tier), in their random draw order (longest first, a first try, touched 32 of 297 free-running families), and sample_items.py lists an optional pool of 3 x the budget's CPU (`OVERDRAW`), so a fast run keeps starting them
until pq.py's per-group corrected deadline; the coverage gives per group the families touched by what ran. The per-group
model still mispredicts the day's speed (0.35 .. 2.4, the verifier's run): a known limit, which the queue now absorbs in
both directions. (5) probes.txt T3's residuals and ARCHITECTURE §6's PXQ_RUNS cell made consistent with timing.md 13.3.
(6) mutants.py refuses a whole-tree (`RTLV1`) mutant of a file the build names by its literal rtl/v1 path (the packages,
p2_hw_check.sv, p2_isp_entq.sv), which built unchanged and showed only as SURVIVED (conventions 7.7).
Regression (no RTL change; make frames, frames-hw and frames-unit-mutants not re-run, round 2 ran them on the same RTL):
every other quick and mutant gate PASS, timing-fit T=ispq PASS (923 s, the same sizes), timing-report PASS (table and races
lists unchanged: 130 / 5,337 / 870; 5,492 of 7,319 cells); the sampled gates on seed 76943 all PASS, queue walls 4,074 /
913 / 189 / 4,846 / 4,106 / 4,009 s (isp-tile-full, sort-full, tsp-run-full, tsp-tile-full, frames-full, frames-hw-full; a
slow box, 1.0 .. 2.6 x the model), every family of every mandatory group touched; the games chart byte-identical to round
2 (1.689x, 3 of 63). No console run.

### MT3 As built (2026-12-10; docs/timing.md 14) -- D15 accepted by the owner 2026-12-10

**Gate** `make timing T=order` (tools/timing/gate_timing.sh --stage order; tools/timing/gate_order.py on
tb/timing/order.txt, through dreamcast-tests' order.py): the palette clock variants (order and its SPAN_SORT_CFG overrides
0 / 1 / 101 / 10101, setupk, setupk-sort0, sortoff, sortoff-sort0 / 1) live into p2-offline with the palette writes, as
the console's log; **122 checks PASS, 381 reported** (about 18 s). Gated, as D15 proposes: on the 21 TM_ORDER scenes
without an early drain (24 tiles) against runs 38, 39 and 41, the RTL's runs out of order at 96 equal the console's rest
(its out-of-order runs less its glitch pixels: 0 everywhere) and at 92 / 94 / 95 / 97 / 98 / 100 the RTL's count is the
console's within the console's glitch pixels. Reported: the early-drain scenes 11, 18, 20, 21 (console rest 2 / 5 / 2 / 2
in every run, RTL 0); the overrides' single runs; the sorter off against raster order (console 596 / 8 / 18 out of raster
order in the order / setupk / sortoff scenes, the RTL 0 as refsw3); each scene's end of render.
**Departure from the row above** (**D15**, §5, accepted by the owner 2026-12-10): the row gates "6 / 20 at 96 (runs 38 / 39) once the early
drains are understood". The RTL gives 0 / 0; the console's 6 / 20 are 4 / 9 glitch pixels (one pixel 116-120 palette writes
stale: the palette RAM's CPU write against the TSP's read, run-variable) and 2 / 11 runs of early drains. The early drains
are not the window's (docs/timing.md 14.2): scenes 11 / 20 / 21 and 3 / 22 put the same runs in the window up to the first
one and 3 / 22 have none; they vanish with the TSP cache bypassed (0x10101); an early drain costs no setup; with the sorter
off scene 18's background passes the column runs in front of it 479 times in 512. Reading [I]: runs whose primitive is
set up in the TSP's store start ahead of runs whose primitive is still being set up, after the sorter: MT4's store (which
primitives stay set up, T6) and MT5's run start (how far a run overtakes), with T5's stamps.
**Mechanisms**: none new; M8's p2_sort is the window model exactly (96 places, compacting, the oldest run's primitive, the
offset key). The order scenes pin **the emit condition** (ARCHITECTURE 3.6 [G], M8): without it the first drains of a tile
are chosen on a window the cutter is still filling (scene 3 178 out of order); its rates (one emit, one fill a clock [G])
are not pinned (a sorter at half rate passes: every order scene is setup-bound behind it): T5.
**Mutants** `make timing-mutants T=order` (tb/timing/mutants_order.txt): 6 of 6 caught (window 95, 97, youngest-first,
circular FIFO, no emit condition, sorter bypassed).
**No fit**, K 269 and VR_ROW 10 unchanged (no clock of bgonly moves). **No RTL change** (git diff rtl/ empty): the functional
gates' results are MT2 round 3's on the same RTL. **No console run** (the archived order, override and sort-off logs
sufficed to place the early drains outside the sorter; a stamped T5 run would time them but not model them without T6).
The regression (agents/mt3/gates/results.txt): lint, timing T=order and its mutants, timing-harness and its mutants,
timing T=isp / T=ispq and their mutants, sort, sort-mutants, timing-report (the starting table and the races lists
unchanged, docs/timing.md 14.5), timing-fit T=ispq (663 s, the same sizes): all PASS; the order and isp gates rerun on
the final scripts, PASS. The sampled -full gates and the frame gates were not rerun (no RTL change; MT2 round 3's stand).
The games chart (agents/sim-vs-hw, sim-vs-hw-r8-mt3): byte-identical to MT2's, median 1.689x, 3 of 63 within +-10 %.

### MT4 As built (2026-12-11, gates 2026-12-12/13; docs/timing.md 16, 18) -- reworked on D19 (c), the probe's pins; D21 (a) built 2026-12-13 (docs/timing.md 20); D20 (1) and D22 (a) integrated 2026-12-14 (docs/timing.md 21)

**After D20 (1) and D22 (a) (2026-12-14; docs/timing.md 21; supersedes the lines below where they differ).** refsw3
moved to 041577bb (K-OWN: one last-offset-colour register written at the set-ups of Texture && Offset primitives in queue
order, a reader's set-up storing its copy; kept iff the tag's cache-bypass bit and SPAN_SORT_CFG bit 16 are clear (ERV),
16 keys FIFO by fill, not-kept found again only as its volume's last key (LTN 1)). The RTL: `kown_reg` in p2_tsp_setup,
`hdr.kown` the set-up's copy, p2_pp_shade reading it; the store's keep the cache-bypass bit, strict FIFO over 16 key slots
with 17 kept rows (the 17th a deadlock guard [G]), the last key per volume (a refill, no register write and the key's last
copy, once its place was freed), the overtaking's reach over not-kept waits only, 11 transient rows; E-BOTTOM's plumbing,
LTN 2 and `P2_TSP_OT_ORDER` removed. `make timing T=setup` gates K-OWN's readers against the console in every
configuration (tools/timing/gate_kown.py: D19 family 4, TM_D20, TM_D20B; refsw3-offline's run of the same emission picks
the pixels gated on 32 bits or alpha; D20 (2)'s stuck-alpha onset reported). D22 (a): the 42 cells stay reported by name
(gate_d19.py's `D22` set), gated in MT5. Gates (2026-12-14/16, agents/mt4h/gates/results.txt, J 16): every quick gate PASS (`make timing T=setup` 937 checks: gate.txt 61, T6 37, D19 254, K-OWN 585; tsp-tile and frames with tb/frames/order_expected.txt regenerated: gen_149 out, gen_113 vary r0 in, stuck alpha); every mutant gate PASS (frames-unit-mutants 140 of 165 by the frame subset, the rest by their units; the setup stage's 22 of 22 (kown-untex dropped as equivalent: the TA sets Offset only with Texture; kown-any-tex moved to the tile list, where offspersist catches it; tsp-setup's victim-pinned fragment brought to the reworked store)); frames-hw PASS (refsw3-known at 041577bb: 0 differ); fits unchanged (K 249, VR_ROW 10); sampled -full gates PASS: isp-tile-full seed 60575 (6292 of 13198 items, 37.4 % of the weight, wall 4259 s; the first run, seed 32279, ran its items and failed only its sample step: tools/gate/always_run.txt's r0-7 lines named no item once the cost history ran trtie whole as r0-15, now r0-[0-9]+), sort-full after it seed 10579 (14765 of 18232, 75.9 %, 975 s), tsp-run-full 37507 (216 of 216, 286 s), tsp-tile-full 56279 (2123 of 7341, 30.1 %, 6989 s), frames-full 23837 (1685 of 5542, 14.4 %, 5160 s), frames-hw-full 92687 (1220 of 2546, 5.3 %, 5295 s).


**After D21 (a) (2026-12-13; docs/timing.md 20; supersedes the lines below where they differ).** The setup's share of the
shared ALU from share2 [M] (not fitted, rule 6): a plane slot holds the shared multipliers only for its measured part
(untextured's five planes 13 clocks of their 20, U / V 1 each, the offset colour's four 9; DCalcCtrl 1's step 1 of its 5;
share2's column paced by untextured run starts: 12.9 / 14.3 / 23.1), **against run start** (`alu_own`: run start's
products wait; share2 is what a setup takes out of a line paced by run starts), the rest of the slot on the setup's own
path; the sequence is the class's fixed length in every clock and the program (the values) issues every clock. The fits
re-checked unchanged (19 / 1 / 1 / 5; VR_ROW 10, K 249). `make timing T=setup` gates (ii) the sprite table, (iii) the dcalcs
bursts and the block look-ahead cells as D17 (a) lists them (tools/timing/gate_d19.py sprite / dcalcs / ahead block):
**352 checks PASS** (gate.txt 61, T6 37, D19 254); met: every 1x1 / 1x4 / 1x8 cell untextured and 565 at 0x101 / 0x10101 /
sort off with their DCalcCtrl additions, the 2x8 cells sort off, DCalcCtrl 1 on 4x4 / 4x8, the 1x4 cuts; **outside tolerance,
put to the owner as D22** (42 checks, reported by name, never FAIL): the sorted 4x4 / 2x8 / 4x8 cells (untextured 2x8 50.5
against 44.7, 4x8 51.5 against 44.3; before D21 (a) 57.7 / 56.6), the 2x8 cells' DCalcCtrl addition (+1.06 against
+4.42: hidden behind the runs), the sort-off 4x4 / 4x8 cells (8-11 % over), the cuts of 4x4 / 2x8 / 4x8 / 1x8, and every
block look-ahead cell (b 2: 11.2-11.7 against 8.8-9.6 at 0x101, 11.3 against 3.0-3.3 at 0x10101; b 3: 22.6-23.6 against
0.03-8.9). The hits' pace stays reported (39.4 / 78.0 / 144.1 against 71.1 / 106.5 / 193.0 clk a line). Mutants: four
more in tb/timing/mutants_setup.txt (share-not-held, share-whole-slot, dcalc-share-0, prog-held); the probe runs the d19s
cells. Games chart (sim-vs-hw-r8-mt4, regenerated): median 1.706x, 3 of 63 within +-10 %, total 1.735x; against T17's
display-off times 1.799x, 2 of 62 (61 scenes move by -0.31 .. +0.26 %). Regression after the last RTL change (agents/mt4/d21/gates/results.txt):
every quick gate and every mutant gate PASS (frames-unit-mutants 165, timing-mutants T=setup 20 of 20); frames' only change
is D18 (a)'s gen_149 stuck-alpha counts (57 -> 42 / 40 / 40, tb/frames/order_expected.txt rewritten); fits unchanged;
starting table 125 in 0..14 (127 before), races lists unchanged.

**Gate** `make timing T=setup` (tools/timing/gate_timing.sh --stage setup; tb/timing/gate.txt group `setup`,
tools/timing/gate_setup.py, tools/timing/gate_d19.py): **310 checks PASS** (gate.txt 61, T6 37, D19 212: the bypass's passed counts at 0x10101 gated, 65), 405 reported
(docs/timing.md 16.4, 18.2). Gated, as D17 (a) lists them: offset 64 (the plane's 4 = ceil(13 / `ALU_NM`), not fitted) in
five variants and with DCalcCtrl 1, the offset planes' 16 over textured, offsets dropped 48, every textured variant
without a plane of its own +0, mip +0, sprites = quads, DCalcCtrl +5 on every class, translucent sorted per pixel =
opaque + 1 (+5); T6's store: 16 a line all hit, 17 .. 25 all miss, the miss costs 48 / 64 / 53 / 48, the re-miss, kept
across region array entries; and, from D19 (c) (PLAN 5 "Decided" D19): **(i) the look-ahead** on one-line bursts (d19a
0x101, the median over the gated cells: 11.21 against 10.90; table 23's 11.2), **(iv) T6's hot / cold** (new ones after
H(y + 1) / W(y) min(k, 15) against the console's k / 14.1-15.0; H and W never miss) and D19's family 1 (H / W anywhere),
E-BOTTOM (15 / 15), the 16 kept entries (family 2), survival (family 3), the extents (family 5), and the order's pixels
the probe covers (the stuck alpha against the console in every configuration; the kept offset colour's readers against
the console with the cache bypassed and against refsw3 sort off / 0x101), and SPAN_SORT_CFG bit 16 (the cache bypassed:
no re-used primitive's hit passes a waiting miss, families 1, 2, 3, 5 at 0x10101, 0 on both sides). **Not met, put to the owner as D21** (the
previous round's move of them to MT5 under D19 "As decided" withdrawn): (ii) the sprite table beyond 1x1 (sorted 4x4 /
2x8 / 4x8 42.2 / 57.7 / 56.6 against 39.8 / 44.7 / 44.3; cuts +40.4 / +41.4 / +74.2 against +22.1 / +31.8 / +57.5), (iii)
the dcalcs bursts (DCalcCtrl +5.47 / +5.00 on 2x8 / 4x8 against +4.42 / +1.56), the look-ahead cells with a block in use
(b 2 0x10101 3.0-3.6 against 11.3-11.7). Reported as D17 (a) lists them: translucent pre-sorted (an ISP mechanism), punch
through (PT 58), share2, the crowded lines (the hits' pace: RTL 144.1 clk a line at q 15 against 193.0), the fitted
numbers in other scenes, the sorted rows' re-use counters (a property of the order: docs/timing.md 17.7).
**Fits** (`make timing-fit T=setup`, once): `P2_TSP_SEQ_BASE` 19, `SEQ_TEX` 1, `SEQ_BUMP` 1, `SEQ_DCALC` 5 on T7's 39 / 48 /
49 / +5 (re-checked 2026-12-13 after the verifier: the same four, 248 s); `timing-fit T=ispq` re-checked (RUNQ_N 305, PXQ_PIX 192, PXQ_RUNS 48: unchanged, 1465 s); `timing-fit` re-checked (VR_ROW 10, K 249: tb/timing/k.txt byte-identical). **K** 249 (re-fitted in MT4's
first build by PLAN 1.5's rule: the background's 39-clock setup moved the empty tile; the rework does not move it).
**Mechanisms** (ARCHITECTURE 3.7.1-3.7.3 As built (MT4)): the setup's plane sequence (base, a slot of 4 clocks a plane on
the shared multipliers held by run start, the textured / bump / DCalcCtrl steps); the TSP fetch with two primitives in
assembly; **the store reworked on D19 (c)**: **kept** entries (16) only for a run whose primitive reaches the tile's
bottom edge (a corner at y >= 32: p2_isp_setup's `bot`, a bit beside tagA written with the tag, the cutter's run `keep`),
FIFO among unpinned ones; every other set-up **transient**: found again only by one of the last two keys of its volume,
holding one of 16 places from its look-up to its runs' last read and one of 12 rows from its fetch; SPAN_SORT_CFG bit 16
(the TSP cache bypassed): no kept entries; the overtaking (the oldest passed run whose entries are ready, at most 15
waiting runs passed, never a boundary item), **after MT4's verifier** with the order class (`P2_TSP_OT_ORDER`: a run that
reads or loads offsKept never passes a waiting run, so those keep refsw3's order: the console's K-OWN is a rule neither
has, D20 (1); a stop-gap [G]); the store's RAMs 28 entries (16 + 12).
**Mutants** `make timing-mutants T=setup` (tb/timing/mutants_setup.txt): **16 of 16 caught** (2026-12-13, wall 4,015 s) (the plane slot of 3, the base one clock
short, offsets of 0 kept, DCalcCtrl's step for textured only, MipSelect's K on the sequence, one primitive in assembly; 15
kept entries, the kept entries emptied at every entry; every run kept, none kept, kept by the row range, 8 transient
rows, 8 transient places, no last-key sharing; **new**: bit 16 ignored (bypass-ignored), the order class off
(ot-order-off)); the mutant probe (tools/timing/timing_probe.sh setup) now runs D19 family 4 in all three configurations
and families 1, 2, 3, 5 at 0x10101 (bypass-ignored survived the first run, 15 of 16: with the order class the readers
no longer see bit 16; the passed counts at 0x10101, gated since, catch it: 65 of 65 failed).
Not pinned by any gated check (reported, the verifier's point 6): the second last-key register a volume (LTN 2, [I] from
the games chart; 1 passes every gated check) and the replacement among live kept entries (FIFO; LRU passes too).
**Departures from the row**: (ii), (iii) and the block look-ahead cells, not met: **D21** (decided 2026-12-13: (a), built), then what (a) leaves outside tolerance: **D22** (status blocked). **D20** (PLAN 5)
carries the probe's pixel differences against refsw3 (K-OWN, the stuck alpha's extent sort off) for refsw3 on nulldc3; the
RTL stays refsw3 4f3efe15's outside D18 (a)'s order cells (now stuck alpha only).
**D14 / D15** (docs/timing.md 18.4): not made TSP-free: the 476 point has 32 kept full-height primitives a line (twice
the kept entries: every run a miss), runs left 374.7 against 476.1, the seen one-pixel polygons' bits +5,603 / +23,169
against +5,104 / +23,753, spanahead as before; nothing re-fitted, `timing-fit T=ispq` re-checked; the early drains 0 / 1 / 0 /
0 against 2 / 5 / 2 / 2 (reported, MT5).
**Functional** (PLAN D18 (a); docs/timing.md 16.7, 18.3): the order changes pixels only through tspAlphaStuck now (the
offsKept runs keep refsw3's order); tb/frames/order_expected.txt re-written: 1 tsp-tile case and 5 frames renders, all
scenegen seed 149's stuck alpha (was 14 cases and 30 renders); against the console: the stuck alpha equal in every
configuration (refsw3 differs sort off: D20 (2)), the readers equal to the console with the cache bypassed and to refsw3
sort off / 0x101 (the console's K-OWN: D20 (1)).
**The regression** (docs/timing.md 18.6; agents/mt4/gates/results3.txt): every quick gate, every mutant gate
(frames-unit-mutants included: 141 of 165 caught by the frame subset, 24 only by their unit gates), the fits re-checked
(nothing moved, K 249), timing-report (starting table counts unchanged, races lists unchanged) and the sampled -full gates
(isp-tile-full 121211, sort-full 121212, tsp-run-full 121213, tsp-tile-full 121214, frames-full 121215, frames-hw-full
121216): PASS. frames failed on one timeout only (ispcache vary, ISP-bound, 7,200 s under the full queue); re-run alone,
8 of 8 renders equal. Games chart sim-vs-hw-r8-mt4: median 1.706x, 3 of 63 within +-10 %; against T17's display-off
times 1.796x.

### MQ. Synthesis testing projects (the user runs Quartus)

Per-unit `quartus/timing/<unit>/` harnesses (lib/fp, the ISP lanes, the ISP buffer, the sorter, the pixel pipe stages)
and the whole-core `quartus/testing/polly2-rtl/`. Gate: `make quartus-lint` clean. The user's fit reports are read
for RAM inference (conv §10). In particular, `p2_isp_buf`'s RAMs must come out with exactly the ports of
ARCHITECTURE §3.4.7 (one write port, the stated read copies). A field inferred into logic, or with more ports than
the simulation model, is a defect. These reports are not a functional gate.

## 3. Console probes to design

All of them follow the dreamcast-tests rules (conv §9; tim §9 for the method), and are requested from the
dreamcast-tests owner through `OPEN_ITEMS.md`. Never run from here. Ordered by what they unblock.

### 3.1 Timing probes (tim §9, with what each fixes in ARCHITECTURE §6)

| probe | question | unblocks |
|---|---|---|
| **T1** `TM_STAMP` absolute palette clock (**partially done 2026-11-20**: tim §3.1a; fog-RAM stamp; T1_SET 2 and b-e open, need a safer design: the probe wedged the console) | every hidden latency: STARTRENDER to the first pixel, list and parameter fetch latency, tile k's last pixel to k+1's first, the 335 / 142 / 55-90 split, setup latency | `VR_LAT`, `SEQ_AHEAD`, `OLW_AHEAD`; MT1-MT7 |
| **T2** `TM_ISPRAST` | the setup program per kind (strips 19 / 15, perpendicular, modifier triangles of every size, two-volume), the rows rule for thin triangles, hand-off depth; **big edges** (steps of 2^123 and more: any cost?); **a culled closing triangle** (32 or 15?); **the 65th clock of a volume** | `ISP_*`, the row-skip rule, `MV_GAP`; MT1 |
| **T3** `TM_ISPQ2` | whether cut runs, flags and tile boundaries take entries (the fit says no); `ENT_N`; the 32-rows-of-32x1 pace | MT2 |
| **T4** `TM_CUT2` | how cutting overlaps the next tile's ISP work (58 of 128 vs 11 of 256) | the row barrier form; MT2 |
| **T5** `TM_ORDER` + stamps | sorter emit / fill rates; the emit condition; early drains; the sort-off order. **MT3 (2026-12-10, archived logs):** the early drains vanish with the TSP cache bypassed (0x10101) and cost no setup: set-up hits overtaking misses after the sorter [I] (docs/timing.md 14.2); stamp scenes 11 / 18 / 20 / 21 with and without bit 16, beside T6 | sorter rates and condition; the overtaking's reach; MT3, MT4 / MT5 (D15) |
| **T6** `TM_SETUPK2` (sort off: 0x000 only, never 0x100 / 0x10001) | store size, pinning, replacement, `STORE_KEEP` across entries, fetch cost, crowded lines; PT's 58 | `STORE_N`, replacement; MT4 |
| **T7** `TM_SPAN2` | ALU products a clock and arbitration; pixel queue depth, unit and position; lineshare | `ALU_NM`, `PXQ_*`; MT5 |
| **T8** `TM_TEXC` | texture cache line, ways, size, miss latency, flush at STARTRENDER; whether a texture read sees a framebuffer word written earlier in the render (coherence) | cache; MT6 |
| **T9** `TM_WO` | write-out per-line overhead against bursts, stride, half; why ~370 clk are not overlapped; contention with parameter and texture reads | `VR_ROW`, half contention; MT7 |
| **T10** `accbuf_wo_races` | the write-out's start latency, rate and **the reader's lead over the writer** (`WO_FIFO`), through the secondary-read collision; whether a SrcSelect && DstSelect pixel waits | `WO_FIFO`, the shared-port mechanism; MT7, MT8 |
| **T11** accbuf T flush refined + stamps | the lost event behind empty keep-Z | `p2_tbuf_hs`; MT8 |
| **T12** `ptchunkcarry2_races` + stamps | which of K1 (early chunk exit) and K2 (the chunk sweep keeps the last pass's resolves) the carry is. Scene: A and k fillers in chunk c, B in chunk c+1, with 0..N heavy or empty tiles before the cell to set the ISP's lead. Stamp A's last-pass pixels and B's first run with the palette clock (T1). K1 predicts carry iff B's run starts before A's feedback, so more carry the further the TSP lags; K2 predicts a dependence on the sweep's trigger. ptchunkcarry_races' k = 6, 7 cells (carry in the first tile row and after empty tiles) are the first discriminator | `P2_PTCARRY`; MT8 |
| **T13** `TM_PASS` | per-pass costs (an empty PT pass ~300, sweeps); **the primitive cache in time**: TR replay against re-walk (layers of 1x1 / 8x8 / 32x1, 4..64 layers, against the translucent cache size, including overflow), PT chunk passes ≥ 1 (descriptor replay, vertex replay with setup, or re-walk), TR_MOD per pass | sweep costs, `PCACHE_N`, what pcache stores; MT1, MT6, MT7 |
| **T14** `TM_VRAM` | display / TA / refresh / SDRAM_ARB_CFG contention (careful: bulk CPU access hangs) | arbiter priority; MT9 |
| **T15** end-of-render bits | video vs ISP vs TSP bit order and timing; `ev_vid` against the write-out reader | `ev_vid`, `WO_FIFO`; MT9 |
| **T16** untimed features | SupSample (4 clk a pixel?), trilinear, bump in OP / PT, two-volume PT, 16-bit UV, perpendicular triangles | SupSample points a clock; MT6 |
| **T17** pvr-renderer over 786 dumps, display off | whole-frame acceptance | MT9 |
| **T18** bumphang counter | what leaks, and whether it slows first | bumphang structure; MT9 |
| **T19** mixed-volume runs | a pre-sorted (or OpInPt opaque) textured polygon with the shadow bit, crossing an opaque volume edge inside one run: one setup or two, and the run-start cost | the store key and the mixed-`vmask` run start (ARCHITECTURE §3.7.1, §3.7.5); MT4, MT5 |
| **T20** PT pass turnaround | stamp clock (T1) on a PT pass that fails on one pixel: time from the pass's last shaded pixel to the next pass's first run, against the number of tiles queued ahead (0..14 background tiles before). The default predicts the ISP waits for the whole run stream to drain at every PT pass | the PASS_DONE wait (ARCHITECTURE §3.4.1); MT8 with T12 |
| **T21** (new) pre-sorted TR-modifier background skip | renders in sequence, varying the previous render's content and whether the previous tile or render had a translucent modifier list; a pre-sorted tile with an empty OP list and a TR_MOD list; readout: is the background shaded (picture, and ~1000 clk of time) | `p2_isp_ctl_tg`; tim §3.12 |

### 3.2 Functional probes (GAPs the RTL reproduces from refsw3's choice; any of them may change refsw3 first)

| probe | GAP (spec / refsw3) | scene sketch |
|---|---|---|
| F1 | num D1: mipmapped triangle with `Sdet == 0` (refsw3 SIGFPE) | covmeas degen triangles with a mipmapped texture whose levels are flat colours (mipdump's method) |
| F2 | num A1 / H7b: SupSample half-line with `B = -0` | ssrare-like page: planes flat in y on negative-determinant triangles, both signs of C, C from 2^-80 to 2^10 |
| F3 | num G1: mip DCalcCtrl 1 adder reach 53 vs 25 | first-vertex sums with operands 25-52 binades apart |
| ~~F4~~ | closed: faredge's open regions, resolved by refsw3 `6784ea3d` (1,340 / 1,340) | — |
| ~~F5~~ | closed: zovf's 2^128 cells, resolved by `708fb8cd` (zovf 1,080 / 1,080) | — |
| ~~F6~~ | closed: negative depths outside the top binade, tiny sizes, denormals: the depthgaps patch landed as `708fb8cd` | — |
| F7 | isp §15 #17: keep Z keeps the stencil | a volume in entry 1, keep Z entry 2 with a shadowed polygon and no volume |
| F8 | isp §15 #18: OP_MOD with neither OP nor PT list | an entry with only OP_MOD and TR |
| F9 | isp §15 #16: VolumeMode 3..7; "outside" summary on untouched pixels | modvol variants |
| F10 | isp §15 #19: a quad at a chunk boundary (4 or 3), a culled quad right after a drawn quad, a bad-corner primitive in the count | ptchunkq / ptchunklag variants |
| F11 | conv G8: SOFTRESET and power-on contents of the tile buffers and the buffer select | render, SOFTRESET, keep-Z tile that shows the buffer |
| F12 | tsp §22 #9: `offsKept` with an all-zero setter (planes dropped) | offspersist variant |
| F13 | isp §15 #14, tsp §22 #1: PARAM_BASE not 1 MB aligned | a PARAM_BASE with bit 19 set |
| ~~F14~~ | closed: isp §15 #7, an infinite determinant gives depth 0, and so does one of 2^126 or more (trsort_recip page 10, trsort_auto, trsort_recip, _recipovf; refsw3 `4f3efe15`). Det 0 with an infinite corner depth is closed (depthgaps_dzinf) | — |
| F15 | tsp §22 #11: stuck alpha with textures, autosort, other clearing events (TODO C8) | blendsel variants |
| F16 | tsp §22 #12-14: SupSample in PT_MV, translucent modifier volumes, two-volume textured, render to texture 1555 / 4444 (TODO C6, C7, C10) | as TODO |
| ~~F17~~ | closed: edge.h's open points (row 31 for an ordinary polygon, the walk's unit, the end rule with `sx < 0`, the hugepos_rules page 11 and hugepos_v5 residuals), measured by edge2_walk, _end, _mult, _row31 and resolved by refsw3 `1040c4aa`. Left: why row 31 (no probe designed) | — |
| ~~F18~~ | closed but for one point: `0de9776b` measured the REG / Big order among other planes' depths (depth2_regmix, _regbelow), the zero rule in the coordinate differences, edges and determinant (depth2_zcoord, _zedge) and the off-grid negative REG slope (depth2_cneg); isp §9.5, §15 #6, #26. Left: a slope of 2^128 or more after the division (isp §15 #6, #11) | a determinant below 1 with finite a, b: zovf_creg variants |

## 4. Requests to other owners (record in `OPEN_ITEMS.md`)

| to | request | needed by |
|---|---|---|
| ~~dreamcast-tests~~ | ~~PC emission of the timemeas timed scenes~~ done by MT0 (D7: timemeas `TM_EMIT`, dreamcast-tests `cab1e28`) | MT0 |
| dreamcast-tests | multi-run race logs for every `*_races` test as data, at least 3 runs (blendpos_races has 1) | MT8 |
| dreamcast-tests | T1-T21, F1-F3, F7-F18 above | MT1-MT9, refsw3 GAPs |
| polly2-rtl spec readers | re-transcribe isp §7-9, §15, num §3 (EdgeHW), H7a, H14, §4 (depth flavour), §8 (A1 edge site, A3, G3-G6, G12) to refsw3 `708fb8cd` (ARCHITECTURE §0.1): done; the edge sections to `4f3efe15` (§0.1b): done; the depth sections to `4f3efe15` (`0de9776b`, `4f3efe15`): done; the TSP sections to `4f3efe15` (`2bee80f2`, `4f3efe15`): done (M9, tsp header, §4.1, §4.3, §4.4, §8.1, §8.2, §9.1, §22) | M9 |
| nulldc3 | a hex depth field (the key, or the word and offset) in the render log (conv G6) | M13 depth diffs |
| nulldc3 | ~~a defined value for MipSelect with `Sdet == 0` (D4)~~: done by `2bee80f2` (dzForce, measured: tsp2_mipdz, tsp2_mipdz2) | M9 |
| nulldc3 | GetFpuEntry's cache (refsw_tile.cpp `fpuCache`) starts each region array entry with every tag 0 (ClearFpuCache's memset), so a tag of 0x00000000 right after it finds slot 0's zeroed entry and is never set up (an all-zero entry: no words, no planes). The console has no such cache; the RTL sets the tag up like any other. Unreachable in practice (skip is at least 1 in every TA list and in all 6,085 captured background tags), but a frame with such a tag would differ from refsw3: a valid bit or an impossible initial tag in the cache (found by M9's random class) | M12 |
| nulldc3 | SB_ISTERR bit 0 in refsw3, if D11 says the RTL models it | MT9 |

## 5. Decisions only the owner can make

| id | decision | proposal |
|---|---|---|
| D1 | Is the TA in scope (conv G7)? p2-offline keeps refsw3-ta in C++, so TA input during a render is never exercised | out of scope for rtl/v1 |
| D2 | Display and SPG stalls in scope (conv G9)? | VRAM-model option only, off for timemeas, on for rendertimes |
| D3 | ~~The FLOAT depth regime~~ | **closed**: unreachable in refsw3 `708fb8cd` (startOnSlopes 1); the RTL has no float regime and asserts it |
| D4 | ~~num §8 DEFECT D1: MipSelect divides by zero for `Sdet == 0`~~ | **closed** by refsw3 `2bee80f2`: measured (tsp2_mipdz, tsp2_mipdz2), a length of all ones and the last level (dzForce); the RTL follows (M9: K8 and dz compared on every such primitive) |
| D5 | Races policy: gate only the deterministic cells? Model run-to-run sources (refresh)? | deterministic cells only, with `races_expected.txt` keyed by probe; refresh as a VRAM-model option |
| D6 | Hangs: reproduce bumphang, the SPAN_SORT_CFG 0x100 / 0x10001 hangs, two empty keep-Z tiles, the SCALER_CTL stall? | yes where a mechanism is stated (bumphang counter, `p2_tbuf_hs`, scaler stall), behind `P2_HANGS=1`; not the 0x100 / 0x10001 hangs (no mechanism, each try costs a power cycle) |
| D7 | timemeas scenes: the owner's PC emission, or our own emitter | **decided** below: the PC emission, built by us in dreamcast-tests |
| D8 | Render log hex depth field (conv G6) | yes |
| D9 | ~~When the depthgaps patch lands~~ | **closed**: landed as `708fb8cd`; the stored depth is the 64-bit key behind `p2_zword_pkg` |
| D10 | Module prefix `p2_`, unit folder names, frame subsets | as conventions.md and ARCHITECTURE §1.1 |
| D11 (new) | SB_ISTERR bit 0 ("ISP out of cache"): a CPU-visible register bit with a measured rule [M ispcache], which refsw3 does not model | model it in `p2_isp_pcache` behind `P2_ISTERR=1`, and ask nulldc3 to add it to refsw3 so that rule 1 (no rule refsw3 lacks) holds; off by default meanwhile |
| D12 (new, M9) | Sampled full gates (rule 10): "all phase-halt items" and "1-1.5 h" do not leave room for the "random subset of free-running segments". The 6,084 phase-halt items in full cost 47,409 CPU s (3,255 s queue wall at J 16, 2026-11-23; 49,681 in M7's exhaustive run, 90,611 in M8's on a busier box), so a 4,000 s isp-tile-full budget draws about 119 of 7,401 free-running segments (1.9 % of their weight) beside the 12 always-run ones, and none on a clean tree | as built: every phase-halt item in full, the random draws whatever the budget leaves (the gates' default). Alternatives: (a) `SAMPLE_PH_RENDERS=8`, each phase-halt case's first 8 renders where it has more (130 cases; a third to a half of the phase-halt weight freed for free-running draws; phase-halt carries the RTL's state, so a case cannot be cut elsewhere); (b) a larger `SAMPLE_BUDGET` (each further hour at J 16 is about 55,000 CPU s; the free-running items in full cost 124,000 CPU s in M7's exhaustive run, 339,000 in M8's) |
| D13 (new, M13; M12's verifier) | The VRAM-race class (§0 rule 4, §1.6) lets a render the hazard detector flags differ by any amount without failing. M13's sequencer mutant "a 5-word entry read as 6" passes scenegen seed 6 that way (the misread region array reads 20 framebuffer words; 8,041 words differ, all in the race class) and fails seed 18. In the tree the gates now list every race render with its difference count per configuration (frames, frames-full, frames-hw); frames-hw's readback check (M13 round 2) puts a readback after a VRAM-race render in the same class, counted per item and per configuration | as built: the class is reported, never a pass or a fail (the rule unchanged). Options: (a) a pinned expected-race list (`tb/frames/races_expected.txt`: case, render, configuration, the difference count or "equal"), failing when a render enters or leaves the list or its count changes; (b) failing when the number of race renders or of differing race renders of a configuration changes from the last accepted run (cheaper, weaker: a mutant that only changes the amount passes) |

| D14 (MT2; MT2's verifier, round 2; **decided by the owner 2026-12-08: accept (a)-(d)**, the proposal) | MT2 departs from its row in §2, which the owner approved: (a) the fit runs on **three** of the four ispq points: the fourth (32 columns of 1x32, one pixel a run, 476) is, in the RTL, set-up and run-start bound (pace 9008 against 7205 clk a tile; MT4's store, MT5's run start), its runs left are 366 whatever PXQ_RUNS or PXQ_PIX, and with it in the least squares the fit runs to the grid's edge (RUNQ_N 312, sum 10,235); (b) **PXQ_RUNS is not determined**: the three points pin only PXQ_RUNS >= 24 (24 .. 128 tie at 23.46), the RTL keeps 48 on the tie; (c) row items **reported instead of gated**: the ISP bit of seen polygons with one-pixel runs (+5104 / +23753; RTL 5002 / 22752: the TSP's per-run and per-primitive costs, MT4 / MT5) and the spanahead bursts (45-70 runs; RTL -92 .. 49: the RTL's textured pace and run start, MT5-MT7); with (a) and (c), §6's over-fitting check ("3 parameters for 4 points, checked on the 4 other ispq rows and on spanahead") is reduced to the 4 other rows; (d) the runs-left tolerance of 5 runs (§1.5, proposed), which the gated ispq rows need. The verifier confirmed the technical reasons and the numbers (round 2) but cannot accept a change to the approved criteria | accept (a)-(d) for MT2, with the 476 point, PXQ_RUNS's upper value, the one-pixel seen-polygon bits and spanahead **moved to the first milestone whose stage makes them TSP-free** (MT5 for the run start; MT4's store first), where the fit of PXQ_RUNS is re-checked (not re-fitted unless rule 6's "once" is waived). Alternatives: (e) keep MT2 open until MT4 / MT5 land, the row as approved; (f) accept (a)-(c) but gate the runs rows only through the per-scene §1.5 rule (they then fail: the gated rows' 64-tile scenes are 429 .. 513 clk outside the per-scene window at the TSP bit (ispq 1, 2, 6, 7: +429, -513, -487, -481), the write-out's pace, MT7; docs/timing.md 13.8) |

| D15 (MT3; put to the owner 2026-12-10; **decided by the owner 2026-12-10: accept (a)-(d)**, the proposal) | MT3's row gates "order.py on the 23 TM_ORDER scenes: the out-of-order counts 6 / 20 at window 96 (runs 38 / 39) once the early drains are understood". The RTL's order is the window model's exactly (0 / 0). The console's 6 / 20 are (i) 4 / 9 **glitch pixels** (a pixel 116-120 palette writes stale; they move from run to run: [I] the palette RAM's CPU write against the TSP's read, not an order) and (ii) 2 / 11 runs of **early drains** (scenes 11, 18, 20, 21: 2 / 5 / 2 / 2 in every run, deterministic). The archived logs place (ii) outside the sorter (docs/timing.md 14.2): the same window content without them in scenes 3 / 22; none with the TSP cache bypassed (0x10101); no setup cost in an early drain; with the sorter off the background passing the column runs in front of it (479 of 512). [I] set-up hits overtaking misses between the sorter and run start, which needs the store's replacement (T6, MT4) and run start's issue rule (MT5) | accept for MT3: (a) the gate as built: on the 21 scenes without an early drain (24 tiles, runs 38 / 39 / 41) the RTL's out-of-order runs at 96 equal the console's less its glitch pixels (0), and the counts at 92 .. 100 agree within the glitch pixels; (b) glitch pixels excluded (not an order; order.py's own rule); (c) the early drains **reported**, moved to MT4 / MT5 with T5 (stamps) and T6 (the store's replacement), where they become gated once the overtaking is modelled; (d) the emit condition recorded as pinned by the order scenes, the sorter's rates still [G] until T5. Alternatives: (e) keep MT3 open and run T5 now (stamped order scenes 11 / 18 / 20 / 21, with and without bit 16; console time, and T1's stamp design wedged the console twice, so a safer design first): it would time the early drains, not model them without T6; (f) build the overtaking now in the TSP (a set-up hit issued from the SRQ ahead of an older miss), with an unmeasured reach and the RTL's FIFO replacement, which cannot keep scene 11's column 31 through 26 other setups: a mechanism fitted to nothing (rule 6); (g) gate as (a) and also gate the order variant under 0x10101 (the console's order is the window's on every scene with the TSP cache bypassed, one stale pixel aside; a single run) |

| D16 (MT4; put to the owner 2026-12-10; **decided by the owner 2026-12-10: (b)**, T7 and T6 on the console first, then MT4 on the structure they pin) | MT4's row fits only `ALU_NM`, `ALU_NA`, `L_*` "if the scheduler needs a choice" and gates setup 39 / 48 / 64 / 49 / +5.00, the sprite table, look-ahead 11.2 and the dcalcs burst stalls. The planned mechanism cannot give the gated setup numbers: (i) the program lengths of refsw3's own operation graph (`PlaneT::Setup`, MipSelect's K part; gen_tsp_prog) scheduled on every set of 12,288 (`ALU_NM` 1-6, `ALU_NA` 1-4, `L_MUL` 1-8, `L_ADD` 1-8, `L_RCP` 1-16; agents/mt4/sweep_wide.txt) never give the measured differences (textured - untextured 9, offset - textured 16: 0 sets) nor mipmapping +0 (0 sets: the K part adds 6 to 18), and the nearest (3 / 2 / 7 / 2: 40 / 48 / 62) puts mip at +18; a plane-at-a-time variant of the scheduler (agents/mt4/gen_exp.cpp) gives 6 clk a plane, not 4; DCalcCtrl 1's +5 on untextured and unmipmapped polygons has no operation in refsw3's graph at all; (ii) the console's numbers are linear in the planes (about 19-20 + 4 a plane; tim 3.7) with ~2 a plane on the shared unit (tim 3.8), mip +0, DCalc +5 on every class, and translucent textured triangles at 39, not 48 (REPORT "Translucent and punch through"): a textured program of 48 cannot be the cause of the opaque 48 alone. (iii) In the MT3 RTL the TSP is fetch-bound (p2_tsp_pfetch busy 97 % of the 1x1-quad scene, the setup 52 %): 38.5 / 48.4 / 51.6 / 51.4 against 39 / 48 / 64 / 49, DCalc +0, the look-ahead unmeasurable (it is read through DCalc's +5). Every other gated MT4 number (sprite table, look-ahead, bursts) is read through the setup lengths, so MT4 cannot proceed on a mechanism without a decision | (a) **proposal**: a plane-sequenced setup unit [G]: the 1/w part, then one attribute plane after another on the shared multipliers (one plane's products a slot of ceil(13 / `ALU_NM`) clocks), a textured step, MipSelect's K on its own multiplier and adder beside it (mip +0 [M]), and with DCalcCtrl 1 a first-vertex pass of the 1/w, U and V planes for every class (REPORT's own reading); its free sizes fitted once on untextured / textured / offset (39 / 48 / 64 become fits, rule 6: reported, not gated), and gated: bump 49, offset planes dropped 48, mip +0, DCalc +5.00, the sprite table, look-ahead 11.2 (store size and pins, `STORE_N` fitted only if needed), the dcalcs bursts; T=setup built on that. (b) First run T7 (`TM_SPAN2`, share-style lines per format: the plane part's clocks) and T6 (`TM_SETUPK2`, sort off 0x000) on the console, then MT4 with the structure they pin. (c) Keep refsw3's graph and the list scheduler with the nearest fitted set and gate with a wider tolerance (not recommended: mip +18 against +0, DCalc +0 against +5) |

| D17 (MT4, after T6 / T7; put to the owner 2026-12-10; **owner 2026-12-10: (b) first** (T7b, dreamcast-tests c658aa9), **then (a) with (a2)**: «bit exact me to hardware theloume na eimaste. an vrethei kati mi bit exact me to hw, prepei na diorthothei kai to refsw3») | T6 / T7 (dreamcast-tests 5337eee; docs/timing.md 15) pin part of MT4's structure: MipSelect's K beside the shared unit (mip +0), a store of 16 entries all or nothing, a store miss costing the class's opaque number (T6's sort-off 48 / 64 / 53 are T7's 48 / 64 / +5 again), hits issued ahead of up to 15 waiting misses, entries kept across region array entries. They do **not** place the class-dependent part of a miss, and the row's gated numbers cannot be gated on a mechanism: (i) the opaque costs are linear in the planes, 39 = 19 + 4 x 5, 48 = 19 + 4 x 7 + 1, 64 = 19 + 4 x 11 + 1, bump 48 + 1, DCalcCtrl + 5 (docs/timing.md 15.4), but the same triangles cost 40.0-40.4 translucent for every class (DCalcCtrl +0) and on the shared unit a plane takes 0.7-3.5 clk (share2), not 4; no refsw3 operation and no measured unit gives the base 19, the textured +1, the bump +1 or DCalcCtrl's +5 (3.5 of its 5 off the shared unit, none of it translucent). A structure that reproduces them within the slope tolerance (0.1 clk an object) has those four as sizes fitted on 39 / 48 / 49 / +5 themselves (rule 6: then reported, not gated); only offset 64 (the plane's 4 = ceil(13 / `ALU_NM` 4), not fitted), the offset planes dropped (48) and mip +0 remain predictions. (ii) The overtaking (D15's early drains) changes the TSP's order of runs, which offsKept, tspAlphaStuck and the palette clock observe (docs/timing.md 2.2 item 1); refsw3 shades in the sorter's order, so modelling it can change pixels against refsw3 (the milestone requires bit-identical functional results) unless refsw3 adopts it or the RTL keeps the order wherever such state can see it. (iii) The MT3 RTL on the T6 / T7 scenes (no change; agents/mt4/t67/rtl): opaque 38.45 / 48.35 / 51.56 / bump 51.36, DCalcCtrl +0; translucent 62-79 (console 40); share2 92-130 clk a setup (console 5-24: the RTL does not set a miss up ahead among run starts); T6 already 16 all or nothing (FIFO), a miss 41.6 (console 48), no overtaking (H and W miss from k 15: +145 clk a line) | (a) **proposal**: MT4 as (1) the store as T6 pins it (16 entries, kept across entries, a set-up hit issued ahead of up to 15 waiting misses, each waiting miss holding an entry), with the order rule of (ii) decided as (a1) the overtaking only where no order-dependent state can see it (refsw3's order kept elsewhere; the early drains of scenes 11 / 18 / 20 / 21 then gated where it applies) or (a2) asking nulldc3 to add the overtaking to refsw3 first; (2) the miss path's per-class part as a plane-sequenced step [G] beside the shared unit, its base / textured / bump / DCalcCtrl sizes fitted once on T7's opaque 39 / 48 / 49 / +5 (those four reported, not gated); gated: offset 64, offsets dropped 48, mip / 16-bit UV / SupSample / vertex fog / decal +0, sprites = quads, T6's miss costs and store tables (the 16 / 17 lines, hot / cold 15 / 24 misses a line), the sprite table, look-ahead 11.2, the dcalcs bursts; reported: translucent and punch through per class (PT 58 and its +6 / +10 / +10), share2, the crowded lines (hits 7 / 11.5-14: run start, MT5). (b) One more console run first, to place the class part: T7's planes scenes with the TSP cache bypassed (SPAN_SORT_CFG 0x10101, run without trouble in the archived order runs) and translucent sprites with the ISP slowed (whether the translucent 40 / 46.4 / 55.7 are TSP-bound), then MT4 as (a) on what it shows. (c) Gate 39 / 48 / 64 / 49 / +5 with the sizes fitted on T6's sort-off misses (48 / 64 / 53: the same quantity in other scenes; rule 6 in letter only, and 39 has no T6 counterpart): not recommended |
| D18 (MT4, after D17 (a2); put to the owner 2026-12-10; **decided by the owner 2026-12-10: (a) now, (b) after MT5**) | D17 (a2) asked for the store's overtaking in refsw3 first. It cannot be an order-only rule: TM_ORDER scenes 3 and 11 give the sorter the same drains #0-#72, yet the console shades drain #63 five drains early only in scene 11 (slower, 64 objects); the best clock-free rule (setup-bound limit, LRU / FIFO, run caps none..48) is worse than refsw3's sorter order on most archived logs (run46 sorted 228 -> 395 out-of-order runs; setupk_0 7 -> 85; agents/mt4/overtake/ot.py, sweep.txt). A correct definition needs setup completion times (MT4), run arrival (ISP, cutter, sorter rates: T5), hit occupancy and the issue rule (MT5), and the replacement among unpinned entries | (a) **now**: refsw3 keeps the sorter's order as the exact functional reference; polly2-rtl models the overtaking clocked (MT4's store, MT5's issue rule); its pixels may differ from refsw3 only through order-dependent state (offsKept, tspAlphaStuck, palette writes during a render), and those cells are listed (like races_expected.txt) and checked against the console instead; (b) **after MT5**: the pinned clocked TSP front end (or an order trace from it) is ported back into refsw3, so refsw3 too is bit-exact to the console (owner: «bit exact me to hardware theloume na eimaste ... prepei na diorthothei kai to refsw3»); refsw3 then stops being timing-free. Rejected: (c) the clock-free rule in refsw3 now (worse than today) |
| D19 (MT4; put to the owner 2026-12-10; **decided by the owner 2026-12-11: (c)**, «probe stin konsola»: the console probe first, then MT4 on what it pins) | MT4 as built (docs/timing.md 16; PLAN "MT4 As built"): the plane-sequenced setup (D17 (a)), the parameter fetch with two primitives in assembly, and the store's overtaking clocked (D18 (a): the oldest passed run whose entries are ready issued first, passing at most 15 waiting runs (T6), never past a pass's or an entry's last item; a waiting miss holds an entry; the job queue one a store entry). `make timing T=setup` passes everything below that the setup and the store decide: **gated and met** (61 + 23 checks): offset 64 (63.13 against 63.05-63.07 a seen triangle, the twin's B apart), the offset planes' 16 over textured (16.006 / 16.002), offsets dropped 48 (+0.009 / +0.006), decal / decal alpha / modulate alpha / 16-bit UV / SupSample / palette +0, mip +0 (dcalc slopes 512 .. 1024: 48.01 / 47.92 against 47.99 / 47.97), sprites = quads, DCalcCtrl +5 on every class (5.00 / 4.99 against 5.00-5.01), translucent sorted per pixel = opaque + 1 (1.031 against 0.98-1.01), T6's store (16 a line all hit, 17 .. 25 all miss at 48.0 a primitive, a miss 48.01 / 64.00 / 52.99 / 48.01 against 48.02 / 63.99 / 53.00 / 48.03, the re-miss 47.98 / 47.96, the store kept across two region array entries); the four sizes fitted once on 39 / 48 / 49 / +5 (`make timing-fit T=setup`: 19 / 1 / 1 / 5). **Not met, for reasons outside MT4's stage**, so not gated (the departure from D17 (a2) / D18 (a)'s gated list): (i) **look-ahead 11.2**: the RTL sets up 15 sprites ahead (its 16 entries less the block's), and T6 pins the store at 16 all usable (17 a line all miss, no entry lost to pins or the background), so the console's ~11 is not the store's: [I] T6's per-line structure of ~11 entries (hits cost 7 with up to ~7 primitives a line, 11.5-14 with 9-16; lineshare), run start's (MT5); (ii) **the sprite table**: 1x1 within 0.09 a sprite, the cells with more runs or pixels a sprite 0.16-1.4 slower (1x4 40.5 against 39.2, 4x4 42.2 against 39.9): run start's pitch across triangles (RTL 8 / 9, console 4.7 / 6, ARCHITECTURE 3.7.5) and the pixel rate (MT5, MT6); (iii) **the dcalcs bursts**: whether DCalcCtrl's +5 hides behind a row of sprites' runs follows run start's pace (untextured 2x8 54.3 + 5.0 against 44.5 + 4.7, 4x8 56.6 + 5.0 against 44.4 + 1.5): MT5; (iv) **T6's overtaking reach and hot / cold**: the RTL overtakes ~k / 2 of k new sprites (console exactly k up to 13, 14-15 from 14) and lets H and W miss from k 15 (console never); a clocked sweep of store variants (agents/mt4/sim: the look-ahead blocking, skipping or matching a window of 16-32 runs at once; FIFO / LRU; allocation at look-up or at the setup's end) finds none that gives T6's period tables (17 a line all miss) and its hot / cold tables together: the replacement among unpinned entries and the issue rule are open (docs/timing.md 15.2 "Open", D18), and depend on run start's issue rule (MT5). The order of runs it makes changes no functional result in any gate (docs/timing.md 16.7) and keeps MT3's gated order (122 checks: the reach of 15 is what keeps it; without it TM_ORDER scene 14 is overtaken once) | (a) **proposal**: accept MT4 with the gated list above, and move (i)-(iv) to MT5 as reported (run start's per-line structure and issue rule, with T5's stamps), the overtaking kept as built (it is D18 (a)'s clocked store; the sort-off order scenes go from 0 to 469 of the console's 596 runs out of raster order, the early drains 1 of 11). Alternatives: (b) keep MT4 open and build MT5's run start first, then gate (i)-(iv) in one milestone; (c) a console probe first (the ahead scenes with the TSP cache bypassed and with run-start-paced lines, and T6's hot / cold with H / W at other places) to place the 11 entries and the replacement; (d) MT4 without the overtaking (P2_TSP_OVERTAKE 0, M9-MT3's in-order issue): every gated item above still passes (none sees the order), T6's hot / cold overtaking 0 |
| D20 (MT4 after D19 (c); 2026-12-11; refsw3 changes; **(1) decided by the owner: K-OWN in refsw3 first, built as refsw3 041577bb and in the RTL 2026-12-14, "As decided" below; (2) stays D18 (b)**) | The D19 (c) probe found pixels where the console differs from refsw3 4f3efe15, which only a refsw3 change on nulldc3 `skmp/refsw3` (and a move of the pin) can fix; workflows never edit nulldc3, so the RTL stays bit-identical to refsw3 4f3efe15 there for now (docs/timing.md 17.5, 17.7, 18.3): **(1) K-OWN, the kept offset colour.** Family 4 (H a setter column or not, k new one-pixel setters a line, W a reader of the kept offset colour over the rest): sort off and with SPAN_SORT_CFG 0x101 the console's W reads **line 0's last setter on all 29 lines** (fine and coarse codes agree, 29 / 29, k 4 / 8 / 14 / 20), whatever the order; with the TSP cache bypassed (0x10101) it reads refsw3's sorter order exactly (the setter before each of W's re-setups, once a sorter window). So W's offset colour is the **TSP cache's copy**, taken when W's kept set-up is first used and kept while the entry lives; refsw3 (offsKept, `PixelFlush_tsp`) and the RTL (`p2_pp_shade`) read the colour in pixel order. The overtaking is not what the console contradicts there (under K-OWN W's colour does not depend on the order). MT4's first rework read them in its own clocked order, equal to neither (sort off one line's setter a line; 0x101 3-21 of 29 lines equal to the console): after MT4's verifier (2026-12-12) the runs that read or load offsKept never overtake (`P2_TSP_OT_ORDER`, a stop-gap [G]), so the RTL's readers are refsw3's (gated against refsw3 in `make timing T=setup`, 28 scenes x 29 lines), and tb/frames/order_expected.txt keeps only stuck-alpha cells. **(2) The stuck alpha's extent sort off.** Family 4 v 3 / 9: the console's W alpha turns 0 from line 18 (14 zero lines), refsw3's from 16 (16); the RTL's clocked order (MT4 after D19 (c)) gives the console's 18 / 14 exactly (gated in `make timing T=setup`); sorted all three read 24 / 8. This is D18 (b)'s case: refsw3 needs the clocked order. | **proposal**: (1) fix refsw3 on nulldc3 `skmp/refsw3`: a cached (kept) set-up carries the offset colour its first run read, used by its later runs instead of offsKept, re-taken when the primitive is set up again (the cache bypassed, SPAN_SORT_CFG bit 16: every set-up is new, as now); then move polly2-rtl's pin, give the RTL's kept entries the same word (MT5, with run start) and drop `P2_TSP_OT_ORDER`; (2) as D18 (b): the pinned clocked TSP front end's order ported to refsw3 after MT5; until then the stuck-alpha scenes are gated against the console in `make timing T=setup` (tools/timing/gate_d19.py) and the RTL's other order cells stay in tb/frames/order_expected.txt. Alternatives: (a) model K-OWN in the RTL now, ahead of refsw3 (its offsKept-class cells then differ from refsw3 4f3efe15 on purpose, listed like D18 (a)'s; `P2_TSP_OT_ORDER` then dropped); (b) leave (1) as now until MT5 (the RTL's readers sort off / 0x101 stay refsw3's, differing from the console's K-OWN); (c) a console probe first to pin K-OWN's capture point (W's set-up, its first run, or its first pixel) with W's first run moved against the setters |
| D21 (MT4 after D19 (c); MT4's verifier 2026-12-12; **decided by the owner 2026-12-13: (a)**, built: docs/timing.md 20, "As decided" below; its leftovers: D22) | D19 (c) was "probe, then MT4 on what it pins", not (a) "move to MT5". The probe pins the gated items below as console numbers and does not place them outside MT4's stage (docs/timing.md 17.2: SP-pitch, the cells taking run start's pace, is refuted as stated; the RTL's DCalcCtrl growth under cuts has the console's shape), but the RTL does not meet them, and the round before this one moved them to MT5 under D19 "As decided" without an owner decision (withdrawn here). RTL against the console (`make timing T=setup`, reported lines; docs/timing.md 18.2): **(ii) the sprite table beyond 1x1**, sorted (0x101): 1x1 39.1 / 48.1 a sprite (console 39.0 / 48.1, met); untextured 4x4 / 2x8 / 4x8 42.2 / 57.7 / 56.6 against 39.8 / 44.7 / 44.3; the eight cheap-shadow cuts +40.4 / +41.4 / +74.2 against +22.1 / +31.8 / +57.5; sort off every multi-line cell thrashes on both sides (1x4 156.3 / 153.0, 4x4 142.8 / 132.0, 2x8 253.4 / 246.7, 4x8 252.5 / 234.4). **(iii) the dcalcs bursts**: DCalcCtrl 1 adds +5.47 / +5.00 on 2x8 / 4x8 against +4.42 / +1.56 (the console hides part of the +5 behind the cells' runs; the RTL does not). **The look-ahead cells with a block in use** (part of (i); gated (i) is met on the one-line bursts, 11.21 against 10.90): b 2 (eight block primitives in use) 0x10101 console 3.0-3.6, RTL 11.3-11.7; b 3 (the cut block) console 0.05-8.9, RTL 1.6-25. **The hits' pace** (T6, q kept primitives a line, all hits; reported in D17 (a) as the crowded lines, read here because the cells depend on it): the RTL is faster, 39.4 / 78.0 / 144.1 clk a line at q 4 / 8 / 15 against 71.1 / 106.5 / 193.0 (the console ~12 clk a hit run on a crowded line, lineshare; the RTL ~9). Where the RTL's excess comes from [I] (docs/timing.md 15.1, ARCHITECTURE 3.7.4-3.7.5; not separated by a gated check): the TSP's setup and run start contending for the **shared ALU**, and run start's own **pitch**. The cells with more runs a sprite are the slow ones (1x1 met, 1x4 40.5 / 39.2, 4x4 +2.4, 2x8 / 4x8 +13 / +12, 1x8 81.1 / 74.7), and the RTL's DCalcCtrl adds its full +5 whatever the runs. The RTL's setup holds the shared multipliers for all 4 clocks of each plane slot (D17 (a): offset 64 = 4 a plane, gated and met) and run start goes first (`hold`, [G]); run start's products take 3 / 4 / 6 clocks a run (5 / 7 / 11 planes, two a clock) and a coefficient reload on every primitive change does not overlap them (pitch 4.00 / 5.00 / 7.00 within a triangle against 3.9 / 4.2 / 6.3; 8.08 / 9.10 / 12.10 across against ~4.7 / 6 / 8; ARCHITECTURE 3.7.5 "left for MT5"). On a crowded line of hits the console's run start is slower than the RTL's (above), so it is not one pitch number either. The console's share2 (docs/timing.md 15.1) shows a setup taking only 12.9 / 14.3 / 23.1 clocks out of an untextured-paced line (base 5-13, U / V ~0.7-1.6 a plane, offset ~2.5-3.5 a plane), not the 20 / 28 / 44 the RTL's plane slots hold, and run start's pitch is measured (tim 3.8) but is run start's own (MT5, not approved). So the cells sit in **both** stages: how much of a plane slot the setup holds on the shared unit is MT4's (setup), how many ALU clocks a run start takes and whether its reload overlaps is MT5's (run start). Neither is in D17 (a)'s list: share2 is D17 (a)'s "reported", and the four fitted sizes are the only fits it allows. | **proposal** (a): MT4 models the setup's share of the shared ALU from share2 [M] (a plane slot holds the shared multipliers only for its measured part, the rest of its 4 clocks on the setup's own path; share2 becomes a model input instead of a reported check; nothing fitted on the gated cells, PLAN 0 rule 6), then gates (ii), (iii) and the block look-ahead cells in `make timing T=setup` as D17 (a) lists them; whatever is then still outside tolerance is run start's per-run cost and is put to the owner again with the numbers (not moved silently); the hits' pace stays reported (D17 (a): the crowded lines, MT5). Alternatives: (b) accept MT4 as built with (ii), (iii) and the block look-ahead cells **reported** and gated in MT5 (run start; MT5 not approved yet), share2's setup share modelled there (the previous round's text, now as an owner decision); (c) keep MT4 open and approve MT5's run start (pitch, reload overlap, its ALU share) to be built inside MT4, gating everything in one milestone; (d) a console probe first that separates the two shares (the D19 sprite cells on lines paced by one-pixel run starts of another class, share2-style, and with DCalcCtrl), then (a) or (c) on what it shows |
| D22 (MT4 after D21 (a); 2026-12-13; **decided by the owner 2026-12-14: (a)**, "As decided" below) | D21 (a) is built (docs/timing.md 20): the setup's plane slots hold the shared multipliers against run start only for share2's measured part (untextured 13 of 20 clocks, U / V 1 each, offset 9, DCalcCtrl 1 of 5; not fitted), and `make timing T=setup` gates (ii) the sprite table, (iii) the dcalcs bursts and the block look-ahead cells: 42 of the 84 new checks met (every 1x1 / 1x4 / 1x8 cell in every configuration with its DCalcCtrl addition, the 2x8 cells sort off, DCalcCtrl on 4x4 / 4x8, the 1x4 cuts), **42 outside tolerance** (console / RTL, clk a sprite; 0x101, 0x10101 alike within 1-3): sorted untextured 4x4 / 2x8 / 4x8 39.8 / 41.2, 44.7 / 50.5, 44.3 / 51.5; 565 49.6 / 51.4, 55.8 / 61.4, 56.5 / 65.7 (before D21 (a) 42.2 / 57.7 / 56.6 and 54.8 / 74.5 / 73.1); the 2x8 cells' DCalcCtrl addition +4.42 / +1.06 (565 +4.45 / +0.89); sort off 4x4 / 4x8 132.0 / 142.6, 234.4 / 253.5 (565 162.7 / 176.7, 289.1 / 313.2: 8-11 %, tolerance 5 %); the eight cuts of 4x4 / 2x8 / 4x8 / 1x8 +22.1 / +29.8, +31.8 / +37.0, +57.5 / +71.6, -7.9 / -4.3 (565 +31.0 / +39.8, +42.2 / +47.6, +78.0 / +95.3, -7.9 / -4.2; tolerance 2.0); the look-ahead with a block in use, b 2 0x101 8.8-9.6 / 11.2-11.7, 0x10101 3.0-3.3 / 11.3, b 3 0x101 0.96 / 2.27 / 4.88 / 8.60 against 22.6-23.6, 0x10101 0.03-0.94 against 22.8-23.6. **Where they sit** (the RTL's occupancy, +occlog [M]; the console's side [I]): the sorted 2x8 / 4x8 cells and the cuts are run-start bound in the RTL (untextured 2x8: run start busy 48.9 clk a sprite, the setup 43.3: 8 runs at 4.7 clk with the reloads plus the setup's 13 held clocks), which also hides DCalcCtrl's +5; with run start at the console's 3.9 a run they would be setup-bound at ~44 / 49, the console's reading. b 3's bursts hide behind the cut block, run-start paced and slower in the RTL. Both are run start's per-run cost (pitch, reload overlap, ARCHITECTURE 3.7.5: MT5, not approved). b 2 is the store's: the console's ~3 ahead with the cache bypassed reads as each of the eight block primitives holding one of the 12 transient rows while in use; the RTL's rows are held only from fetch to the runs' last read; no gated check pins a rule for it. 4x4 (setup-bound on both sides, 1.4-1.8 over) is not separated. A variant whose shared parts hold nothing (share2 then not a hold at all) meets the sorted 2x8 cells (45.3 / 44.5 against 44.7 / 43.5) and untextured 4x8 (44.0) but not untextured 4x8's DCalcCtrl (+5.0 against +1.56) nor 565 4x8 (65.7): the leftover is the size of run start's excess, not a different share | **proposal** (a): accept MT4 with these 42 cells **reported** (gate_d19.py's `D22` set, printed by name) and gate them in MT5 with run start's per-run cost (its pitch, the reload's overlap with the products, its ALU share) and the transient rows' occupancy by in-use primitives (b 2); the rest of MT4 as built. Alternatives: (b) keep MT4 open and approve run start's per-run cost (the MT5 part above) inside MT4, then gate the 42 there; (c) a console probe first that separates run start's per-run cost from the setup's share (the d19s cells with runs of one class alternating and with one primitive a line, share2-style) and pins b 2's row rule (the block primitives' rows with the cache bypassed: b 2 with 1 / 2 / 4 / 8 block primitives), then (a) or (b) on it; (d) drop the hold (the variant above): not recommended, it contradicts share2, D21 (a)'s input |

**Decided (2026-11-26, delegated by the owner on 2026-11-25: "decide as you see fit; the console is available").**
These answers replace the proposals in the table where they differ.
- **D1:** the TA is out of scope for the CORE milestones (M0-M13, MT0-MT9, MQ and the exhaustive run). The owner has
  made the TA **the follow-up track once the CORE is done**. Keep the CORE's interfaces clean for it: the TA list input,
  and p2-offline's refsw3-ta seam.
- **D2:** as proposed. Display and SPG stalls are a VRAM-model option, off for timemeas and on for rendertimes.
- **D5:** as proposed. Only deterministic cells are gated, through `tb/timing/races_expected.txt` keyed by probe. Refresh
  is a VRAM-model option.
- **D6:** as proposed. Hangs with a stated mechanism are reproduced behind `P2_HANGS=1`; the SPAN_SORT_CFG 0x100 /
  0x10001 hangs are not.
- **D7:** option (a), the PC emission, **built by this project in dreamcast-tests**. timemeas `main.c` is compiled for the
  PC, and each scene is preceded by `echo T <scene>`. Commit it in dreamcast-tests, which is ours (commit regularly,
  push only when asked). It replaces both the §4 request and the `tm_emit.cpp` fallback.
- **D8:** yes. **D10:** as conventions.md. **D12:** as built.
- **D11:** model SB_ISTERR bit 0 in `p2_isp_pcache` behind `P2_ISTERR=1`. Add the same rule to refsw3 on nulldc3 branch
  `skmp/refsw3`, so that rule 1 holds.
- **D13:** option (a). `tb/frames/races_expected.txt` is pinned, with case, render, configuration and the difference
  count or "equal". The gate fails when a render enters or leaves the list, or its count changes. As built (MT0):
  `tools/gate/races_expected.py`, a step of make frames / frames-full (gate `frames`) and frames-hw / frames-hw-full
  (gate `frames-hw`, an item's race renders and its race-class differences); only the cases that ran are checked; built
  with `--write` from the accepted runs; a selftest (a changed count, a dropped and an extra line must fail).
- **D19 (c), As decided (owner 2026-12-11, «probe stin konsola»; the probe 2026-12-11, dreamcast-tests db7aae8 and the cross-check's corrections 4350e0a, docs/timing.md 17; MT4 reworked on it, docs/timing.md 18).** Taken from the probe only where the independent cross-check confirmed it (agents/mt4v/d19x). **Inside MT4's stage, gated** in `make timing T=setup` (tools/timing/gate_d19.py, gate_setup.py): (i) the look-ahead on one-line bursts: 12 transient rows give ~11 set-ups ahead (d19a 0x101 median 11.21 against 10.90; table 23's 11.2); (iv) the overtaking and hot / cold: 16 transient places (waiting misses) and the kept entries (16, only for a primitive reaching the tile's bottom edge, a corner at y >= 32: E-BOTTOM 15 / 15) give T6's min(k, ~15) with H and W never missing, D19 family 1 (H / W anywhere), family 2's 16 kept entries, survival, the extents; the cache bypass (SPAN_SORT_CFG bit 16: no kept entries); and the order's pixels the probe covers (D18 (a)): the stuck alpha against the console in every configuration (sort off the clocked order gives the console's 18 / 14, refsw3 16 / 16), the kept offset colour's readers with the cache bypassed against the console (= refsw3), and sort off / 0x101 against refsw3 4f3efe15 (the console's K-OWN is a rule neither has: the RTL keeps refsw3's order for the runs that read or load offsKept, `P2_TSP_OT_ORDER`, until D20 (1)). Evidence for each mechanism and the rules refuted on the way (the final visibility of row 31, RowRange's last row, the pixels of row 31 (offspersist), one last-key register for both volumes): docs/timing.md 18.1. **Pinned by the probe, inside MT4's gated list, and not met by the RTL**: (ii) the sprite table beyond 1x1, (iii) the dcalcs bursts, the look-ahead cells with a block in use, the hits' pace: **D21** (an owner decision; the previous round's move of them to MT5 under this heading is withdrawn). Not pinned by the console: the replacement among live kept entries (FIFO kept: every policy gives n of n once ~15 of 16 are pinned at each eviction, the cross-check's model) and the second last-key register a volume (LTN 2, [I] from the games chart: no gated check separates 1 and 2); both reported.
- **D21 (a), As decided (owner 2026-12-13; built the same day, docs/timing.md 20).** The setup's share of the shared ALU
  is share2's measured part [M] (the column paced by untextured run starts: untextured's five planes 13 clocks, U / V 1
  each, the offset colour's four 9, DCalcCtrl 1 of its 5), held against run start (`alu_own`: run start's products wait),
  the rest of each plane slot on the setup's own path; nothing fitted (the four sizes re-checked: 19 / 1 / 1 / 5). (ii),
  (iii) and the block look-ahead cells are gated in `make timing T=setup` (gate_d19.py sprite / dcalcs / ahead block): 42
  met; the 42 outside tolerance are **D22**, reported by name until the owner decides. The hits' pace stays reported.
- **D20 (1), As decided (the owner: K-OWN in refsw3 first; the second probe 2026-12-14, dreamcast-tests f1b3d40, runs
  84-100, docs/timing.md 19, 21; refsw3 nulldc3 `skmp/refsw3` 041577bb, independently reviewed; the RTL 2026-12-14).**
  K-OWN: **one last-offset-colour register**, written at the **set-up** of a primitive with Texture && Offset (its
  `Ofs[vsel].fallback`, all four channels), in the runs' queue order; a reader (no Texture && Offset: a bump map's light,
  vertex fog's alpha) takes the register's value **at its own set-up**, kept with the set-up and used by its pixels. Which
  runs are set-ups is the TSP's store's: **kept** = the tag's cache-bypass bit clear (tag bit 28, ISP word bit 21, the
  TA's single-tile bit: kept iff a vertex reaches the tile's x + 32 or y + 32, the probe's ERV) and SPAN_SORT_CFG bit 16
  clear; **16 kept entries, FIFO by fill** (a hit refreshes nothing),
  kept across region array entries and tiles, emptied at a render's start, the background taking one like any kept
  primitive; not kept: a set-up unless its key is **its volume's last key (LTN 1)**, which every look-up updates; a run
  needing both volumes looks vol 0 up first. The pin moved from 4f3efe15 to **041577bb** everywhere it is named
  (ARCHITECTURE header, rtl / tb / tools headers; the history of 4f3efe15's own rule stays). The RTL (ARCHITECTURE 3.7.1):
  p2_tsp_store keyed and replaced as above (16 key slots over 17 kept rows: the 17th a deadlock guard [G], not a timing),
  p2_tsp_setup's register `kown_reg` written at a setter's accept, the header's `kown` copy, p2_pp_shade reading it;
  `P2_TSP_OT_ORDER`, LTN 2 and E-BOTTOM's `bot` plumbing dropped. Gated against the console in every configuration in
  `make timing T=setup` (tools/timing/gate_kown.py on D19's palette clock families, D20 and D20B; gate_d19.py's family 4
  readers in all three configurations). **D20 (2)** (the stuck alpha's onset sort off) stays D18 (b): refsw3 differs
  from the console there (D19 scenes 63 / 83, D20 scene 12), the RTL's clocked order is the console's (gated against the
  console; listed as reported against refsw3).
- **D22 (a), As decided (owner 2026-12-14, (a)).** MT4 is accepted with D22's 42 cells **reported** (gate_d19.py's `D22`
  set, printed by name, never FAIL): the sorted 4x4 / 2x8 / 4x8 sprite cells (untextured and 565, 0x101 and 0x10101), the
  2x8 cells' DCalcCtrl addition, the sort-off 4x4 / 4x8 cells, the eight cheap-shadow cuts of 4x4 / 2x8 / 4x8 / 1x8, and
  the look-ahead cells with a block in use (b 2, b 3; 0x101 and 0x10101). They are gated in **MT5** with run start's
  per-run cost (its pitch, the reload's overlap with the products, its ALU share) and the transient rows' occupancy by
  in-use primitives (b 2): the MT5 row of §2's MT table lists them.
- **Console:** from MT0 on, the MT milestones may run their own console probes (T1-T21; §3 said "never run from here").
  - Use only dreamcast-tests `run2.sh hw=` (or `hwrun.sh`), under `/tmp/pvr_tests/console.lock`.
  - Never run two console jobs at once, and never use `dc-tool-ip -r`.
  - Archive every result in dreamcast-tests like the existing `fit/hw` tests.

## 6. Risks

| risk | mitigation |
|---|---|
| refsw3 changes under the gates (it changed twice in the hours this plan was revised) | every summary records the nulldc3 HEAD and dirty hash (conv §2). `check_ref_copies` catches drift in the copies. `p2_hw_pkg` regenerates. §0 rule 7. refsw3-known is computed, never kept by hand |
| the L2 glue does not build or link as nm suggested (conv G10) | M5 is first in the tile track, its self-test proves it, and M1-M4 do not depend on it |
| tile-level lockstep hides an order bug that only frames show (stuck alpha, `offsKept` across tiles) | M12's frame gate and dual mode. `offsKept` is compared at every pass end in M11. The free-running ISP mode (M7) covers the barrier |
| a race mechanism guessed wrong shifts deterministic cells | every race mechanism is one sub-block with a switch to refsw3's behaviour; MT8 gates only after its probe; `races_expected.txt` keeps the misses visible |
| a timing fit with too many free parameters | parameters are fixed in pipeline order (MT1 to MT9). Each is fitted once, on the data that isolates it, and never re-tuned per scene. The ispq fit has 3 parameters for 4 points, checked on the 4 other ispq rows and on spanahead. **As built MT2 (D14 accepted 2026-12-08):** 2 parameters fitted on 3 points (PXQ_RUNS only bounded below), checked on the 4 other ispq rows; the 4th point and spanahead reported until MT4 / MT5 |
| the primitive cache's content is guessed wrong (descriptors against vertices) | functionally invisible; one module; T13 decides; replays can be switched to walks |
| simulation speed of whole frames (32-lane ISP, 1 px/clk TSP, ~10-40 M clocks a frame) | clang -O3 -march=native, then PGO trained once (conv §6.2); shard frames across processes; subsets while iterating |
| the 64-bit depth key and the replicated ISP RAMs are large for synthesis | correctness first; MQ reports the RAM count; ARCHITECTURE §8 item 12 |

## Appendix A. Revision 2: answers to the plan part of the review (C1-C5; A and B in ARCHITECTURE Appendix A)

| objection | answer | where |
|---|---|---|
| A1 (plan part) | faredge's 2^132 and the refsw3-known faredge strips dropped; F4 closed; the faredge_* / hugepos_* sets through `tria_extract`; the far random class; the seven mutants | M2, §1.2, §3.2 |
| C1 115 covmeas sets | npz / json readers; all 115 gated | §1.2, M2 |
| C2 mipmeas / mipk unread; unreachable lambdas; runtime switches | mipk_data in M9, mipmeas_data in M9 and M10; `bumpLight`, `shade`, `mipChoose`, `fade`, the SupSample block in `ref_copies.h`; `check_ref_switches.sh` pins MIP_K, MIP_ARITH and FOG_VARIANT | §1.1, M9, M10, M11 |
| C3 the barrier untested before frames; missing mutants | free-running mode with back-pressure; barrier-off and summary mutants; P10 forward off | §1.3, M6, M7, M11 |
| C4 IspPix comparisons against shared storage | per-field liveness masks | §1.3 |
| C5 bookkeeping | `races_variable.txt` and `races_expected.txt` (keyed by probe, must empty); refsw3-known computed at gate time; `fit/hw` enumerated at gate time; the blendpos statistic defined | §1.4, §1.5, M13, MT8 |
| B11 (plan part) | MT2's 32x1 rows and MT7's 142 / 335 / 55-90 moved to "reported until a probe"; probes attributed as ARCHITECTURE does (T3; T1, T13) | MT2, MT7 |
