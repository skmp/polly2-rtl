# PowerVR2 CORE timing: what a console shows, what it implies, what is still to measure

Written 2026-11-20 for polly2-rtl rtl/v1. This collects everything known about the timing and the pipeline
structure of the CLX2 CORE (ISP, TSP, tile buffers, write-out) that is observable from outside the chip.
Then it proposes a clocked structure for the RTL, and lists the console probes still needed to make that
structure cycle-accurate.

The rule for rtl/v1: **timing comes from mechanisms**: stage latches, queue occupancy, comparators, bypasses,
handshakes and microsequences with fixed step counts. It does not come from latency tables. Every number below
says which mechanism should produce it. Where the mechanism is not known, the entry says so (GAP), together
with the probe that would settle it (section 9).

Sources, all read-only:

- dreamcast-tests (`<root>/dreamcast-tests`): README.md, TODO.md, pvr-tests/PIPELINE_SHAPE.md,
  **pvr-tests/timemeas/REPORT.md** (the timing report) and pvr-tests/timemeas/tables.txt (raw tables, CPU counts
  of 5 ns), and the headers of the tests named below. Logs are in fit/timemeas_logs and fit/accbuf_logs.
- ta-tests/PIPELINE_SHAPE.md and README "ta-perf": the tile accelerator (TA), which is not the CORE but shares
  video memory with it.
- refsw3 (nulldc3 branch skmp/refsw3, refsw3/refcore): refsw_tile.cpp (SpanGen, SpanSort, offsKept,
  tspAlphaStuck, NextTileAccumulationBuffers), refsw_lists.cpp (PT chunks, keep Z, write-out), pvr_isp_edge.h,
  pvr_isp_depth.h, pvr_tsp_plane.h.
- `dreamster/polly2-rtl/polly2-data/dumps/rendertimes.txt`: whole-frame render times of 63 game dumps on a
  console (pvr-renderer).
- polly2-rtl-lite (the old r6b FPGA core) and its design notes. These are **hints only**: an FPGA design, not
  the console.
- VideoLogic patents US5596685 and US5729672 (Martin Ashton). These are **hints only**.

## 0. Tags and units

| tag | meaning |
|---|---|
| **[M]** | measured on a console; the test that shows it is named |
| **[I]** | inferred: the simplest mechanism that explains several [M] facts at once |
| **[G]** | guess: fits the data, but other structures would too |
| **[H]** | hint from polly2-rtl-lite or a patent: not evidence about the console |
| **GAP** | not measured. Section 9 has the probe for each |

- **clk**: a core clock, taken to be 10 ns (100 MHz). The CPU's cycle counter (PRFC0) counts 5 ns (200 MHz);
  timemeas divides by 2. The 100 MHz is the conventional figure. It is consistent with the measured fill rate of
  1.01 clk a pixel (2.02 counts) and with the TA's one parameter word every ~10.5 ns. No test measures it
  independently (GAP, low priority).
- **counts**: 5 ns CPU cycles, as in tables.txt.
- A tile is 32 x 32 pixels. Lines are 0..31 from the tile's top, columns 0..31 from its left.
- "Pitch" means a slope: the cost each added item brings in a stream. "Latency" means a one-off delay. Almost
  every console number here is a pitch. Latencies are hidden by queues and have hardly been measured (section 9,
  T1).


## 1. Chip facts: clock, memory, tile

| fact | value | source |
|---|---|---|
| core clock | 100 MHz (10 ns) | convention, consistent with [M] fill rate 1.01 clk/px |
| CPU clock, cycle counter | 200 MHz, 5 ns | timemeas main.c |
| tile | 32 x 32 px | every test |
| region array entry | 6 words (FPU_PARAM_CFG bit 21 set: 0x0027df77) | common/pvrsetup.h |
| video memory | 8 MB, two 32-bit halves ("chips" in pvrsetup.h): 32-bit area 0x000000-0x3fffff = half 0, 0x400000-0x7fffff = half 1; the 64-bit area interleaves both halves (texture address 0x400000 in the 64-bit area = 0x200000-0x3fffff of both) | common/pvrsetup.h |
| the core's video memory clients | region array, object lists, ISP and TSP parameters, framebuffer write-out (32-bit area); textures, VQ code books and indices (64-bit area); also the TA's writes, the display's reads and the CPU | — |
| registers that shape VRAM timing, as every test and game sets them | SDRAM_REFRESH 0x20, SDRAM_ARB_CFG 0x1f, SDRAM_CFG 0x15d1c951, FB_BURSTCTRL 0x00093f39, FPU_PARAM_CFG 0x0027df77, ISP_FEED_CFG 0x00800408 (translucent cache 512, PT chunk 0x40, discard on), SPAN_SORT_CFG 0x101 | pvrsetup.h; TODO A5: their fields are untimed (GAP) |
| tests' memory layout | framebuffer at 0 (half 0); TA parameters 0x400000-0x4fff00, background 0x4fff00, object lists and region array from 0x500000 (half 1); textures in the 64-bit area from 0x400000 | pvrsetup.h |

**[I] Widths of the VRAM paths, from timing.**
- Texture reads deliver **four 16-bit words a clock** [M timemeas align2]: 64 bits a clock, the width of both
  halves together.
- The framebuffer write-out and the display read look like **one 32-bit word a clock** into one half. The
  write-out fits `max(32.66, words_per_line + ~10.5)` clocks a tile line (section 3.11): 0888 1357/32 = 42.4 =
  32 + 10.4, 888 1105/32 = 34.5 = 24 + 10.5. The display stall is ~3 us a scan line [M timemeas], and 320 words
  (640 px at 16 bpp) take 3.2 us. [G] That the framebuffer sits in one 32-bit half is what makes it 32 bits wide.

**Arbitration [M].**
- The display has priority over the core: with the display on, render times jitter in steps of ~600 counts
  (3 us, ~300 clk), once per scan line (timemeas main.c: "the core waits while it does").
- The core starves the CPU: a render still running starves the CPU's accesses to video memory, and a bulk
  upload hangs the console (dumprender/main.c, pvr-renderer). The tests reset the core (SOFTRESET bits 1:0)
  before bulk VRAM transfers.
- The TA writing during a render: not measured (GAP).
- The arbiter's policy (SDRAM_ARB_CFG): not measured (GAP).


## 2. How the timing is observed, and where it shows in results

### 2.1 Instruments [M]

| instrument | what it reads | resolution | used by |
|---|---|---|---|
| **End-of-render bits**: SB_ISTNRM (0xa05f6900) bit 2 "TSP", bit 1 "ISP", bit 0 "video", polled with interrupts and display off, the CPU's PRFC0 read when a bit appears, STARTRENDER written right after t0 | time from STARTRENDER | poll loop 140 ns (14 clk) a turn. Best of 11 renders x 3 runs: slopes over 64-256 objects repeat to 0.1 clk, single differences to ~5 clk | timemeas, accbuf timing(), ta-perf |
| **Twins** | a scene against the same scene with its polygons behind the background (the ISP's work is the same) or with no objects (the TSP's work is the same); costs are differences | as above | timemeas |
| **Inside / outside** | a modifier volume closed INSIDE_LAST against OUTSIDE_LAST; the ISP's work is the same | as above | timemeas (PT: TSP work alone, agrees with the twins to 0.1 %) |
| **Palette clock** | every pixel is palette index 0 (8 bpp, ARGB8888 entries, decal, point) while the CPU rewrites PALETTE_RAM[0] with a counter, one write per ~25 counts (12 clk); a pixel's colour is when the TSP read the entry | ~5 px (the 8888 palette costs 2 clk/px); ~1 glitch pixel a scene reads a value 116-120 writes old | timemeas TM_ORDER, order.py |
| **Races in the picture** | a picture that depends on when two units meet (deterministic or not across runs) | qualitative | accbuf(_races), blendpos(_races), keepz_races, ptchunk*_races, texctl, spansortcfg |
| **Hangs / error bits** | render never ends (harness: 2 s timeout, SOFTRESET 2 then 0); SB_ISTERR bit 0 "ISP out of cache" | — | bumphang, accbuf, spansortcfg, scalermeas, ispcache |
| **Whole frames** | STARTRENDER to each end-of-render bit for game dumps (display in the game's mode, 1 pass) | ~1 us | rendertimes.txt |

Meaning of the bits:
- **The TSP's bit (bit 2) comes at the end of the last tile's write-out** [M timemeas: it moves with the
  framebuffer format and the clip].
- **The ISP's bit (bit 1) is not the end of the ISP's work in general.** [I] It is the moment the last run of
  the last tile is cut and accepted by the run queue (section 3.5). It comes after ~160 clk a background tile
  while the queue has room (tables.txt section 10: n = 1, 2, 4, 8 tiles: 729, 1061, 1705, 2989 counts). From
  16 tiles on it comes 19,980 clk before the TSP's bit.
- **The video bit (bit 0)**: whole frames show it **80-96 clk before** the TSP's bit (rendertimes.txt: tsp_us -
  video_us = 0.80 or 0.96 us on every scene). timemeas's poll code expects it after the TSP's bit (a comment,
  not a measurement). GAP (T15).

### 2.2 What of the timing shows in results (why rtl/v1 must be clocked)

Each of these is a picture difference or a hang that depends on when units run against each other. A model
without a clock cannot reproduce it:

1. **The order of shading carries state from pixel to pixel**, and that state is visible:
   - tspAlphaStuck: a blend-unit bug state that lasts until the tile ends [M blendsel, blendsel2];
   - offsKept: the last offset colour shaded, read by bump maps without the offset bit, across tiles, renders and
     SOFTRESET [M offspersist];
   - the palette or other registers rewritten during a render [M timemeas order].
   The order comes from the span sorter (deterministic, modelled in refsw3), but with SPAN_SORT_CFG bit 0 off it
   is "near raster order with timing-dependent early runs" [M spansortcfg, unmodelled].
2. **Secondary accumulation buffer against the write-out** [M accbuf, blendpos]:
   - a polygon that reads buffer 2 (SrcSelect) while the previous tile is being written out damages that tile's
     picture in the framebuffer, somewhere else on every run;
   - a polygon that writes buffer 2 (DstSelect) waits for the write-out.
3. **Empty keep-Z tiles against the write-out** [M accbuf, keepz_races]: wrong tiles written, extra time, or a
   hang (two in a row), depending on the ISP's lead.
4. **Punch-through chunk carry** [M ptchunkcarry_races]: whether the pixels resolved by one PT chunk take part in
   the next chunk's first-pass runs. It depends on where the ISP is against the TSP; it is deterministic run to
   run and varies by cell.
5. **Texture reads from the framebuffer being written** [M texctl_bank, earlier version]: a VQ index read that
   lands in the framebuffer of the same render gives what the write-out has put there yet. 376-864 px differed on
   3 pages.
6. **Hangs and stuck states**:
   - bumphang: the render stops at the 16th non-twiddled bilinear bump quad (8th in OP/PT); the count carries
     across renders;
   - SPAN_SORT_CFG 0x100 and 0x10001 hang the core until power-off;
   - two empty keep-Z tiles in a row (written out) hang the render;
   - changing SCALER_CTL between renders stalls the next render;
   - the strip buffer left the core stuck once;
   - a region array without KallistiOS's dummy first entry "sometimes hangs" (pvrsetup.h comment).
7. **End-of-render time** itself: the frame time games see (and the scanline at which the interrupt comes).


## 3. Console facts by stage

The stages as the tests see them: tile sequencer -> ISP (list walk, setup, rasterizer, depth/tag) -> cutter ->
run queue -> span sorter -> TSP setup -> run start -> pixel pipe (texture, shade, blend) -> two tile colour
buffers -> write-out (pack, dither, scaler, clip, strip buffer). PIPELINE_SHAPE.md draws it.

### 3.1 Render start, the region array, fixed per-tile costs, stage overlap

All [M timemeas], 0888 framebuffer unless said; one tile at (0,0) alone in the region array:

| what | clk | notes |
|---|---|---|
| one tile, background only, five empty lists, STARTRENDER -> TSP's bit | 2998-3005 (0888), 2695 (16 bit), 2755 (888) | |
| the same, no list pointers | 2859-2864 (0888) | |
| a pointer to an **empty** list adds | REPORT: OP 31, OP mod 30, TR 28, TR mod 20, PT 30; tables.txt 1 (another run, pointers added in that order): 28, 28, 31, 25, 28 | **[I]** the object-list block fetch: a VRAM read latency of ~20-30 clk, not hidden |
| **B**: the background polygon of one entry (32 runs of 32 px) | 1035 (2069 counts, 1.01/px) | shaded in **every** entry, also one that draws nothing and is not written out |
| Z clear + background setup | 142 | keep Z (entry bit 30) skips both: background costs a tile 1177 = 1035 + 142 |
| a tile with nothing to do | 335 + its write-out | keep Z, five empty lists: 1820; no list pointer: 1690 |
| write-out, measured by itself | 1355 (0888) | two entries, the first written out or not |
| an entry that draws nothing (KallistiOS's dummy) | 899 as KOS writes it; **17 with keep Z** (36 counts each of four) | |
| sum check | 335 + 142 + 1035 + 1355 = 2867 against 2859-2864 measured for a background tile with no list pointers | |
| a tile in which polygons are seen | 55-90 more than a background tile, **once** whatever their number | GAP: what it is |
| first entry's ISP work hidden | with one dummy entry in front, the first ~1000 clk of the tile's ISP work are free: 16 quads +20 instead of +460; 64 quads +1123 instead of +2087 | the ISP runs on entry k+1 while the TSP shades entry k |

**Overlap [M].** The stages of consecutive region array entries overlap, so in a render of many tiles a tile
costs about the largest of its ISP, TSP and write-out times:
- first n tiles of background after a dummy entry: 1363 clk a tile at 0888 (write-out bound) and 1041.5 at 16
  bits (TSP bound: B + ~7) (tables.txt 1);
- each further tile of background: 1042 (16 bit), 1096 (888), 1358 (0888).

**[I] Mechanism.** The ISP, the TSP and the write-out are decoupled by queues and by the two tile colour
buffers. The per-tile cost "about the largest" falls out of FIFO back-pressure; no rule computes it.

**GAP:** how the 335 clk divide between the region array fetch, the ISP's start, the TSP's start and the
handovers, and what the 55-90 are. T1 (3.1a) put event times on these; it did not split them into named parts.

### 3.1a T1 results: the CORE's events on an absolute clock (2026-11-20, partial)

Probe: dreamcast-tests pvr-tests/t1stamp_clock (not committed; analysis in agents/nulldc3/hunt/t1stamp). While the
core renders, the CPU writes the time since its STARTRENDER write (PMCTR0 >> 1, clk) into FOG_COL_RAM (stamped
primitives untextured, table fog mode 2, so a pixel's RGB is the register) or into PALETTE_RAM[0] (8 bpp index 0,
decal). A pixel's stored colour is then the latest stamp the TSP read for it. Every scene is also rendered without
stamps and the end-of-render bits polled as timemeas does (B lines). One tile at (0, 0), five empty list pointers,
no entry in front of it, 0888, unless said. Runs 2, 4, 5 x 4 stamped renders a scene (scenes 69-99: run 4 only);
values are means, the ranges in tables_runs245.txt are a few clk.

How far the clock can be trusted:
- [M] Calibration (T1_SET 1): with one stamp write at least every 24 counts, the first background pixel reads
  541-546 (one render 556) at every pace 24-48 and poll interval 2-16; written back to back the stamp's lag varies by up to 28
  counts (14 clk) along a line. Runs used pace 26 (a new stamp every ~12-14 clk), so a run's start is known to a
  stamp interval and a time is the start of a run of equal pixels.
- [I] Zero point: the stamps and STARTRENDER both leave the CPU from an empty write buffer, so their write latency
  is taken to cancel. Not checked independently: all absolute times below carry that assumption; differences
  between scenes do not.
- [M] The fog stamp does not slow the core: TSP bit 2995 unstamped against 2999 fog-stamped (within the poll
  quantum). **The palette stamp does**: with 565 entries the first pixel comes 72 clk later and a tile shades in
  1094 instead of 1049 (16 tiles at 565: pitch 1101-1191 instead of 1041); 8888 entries ~2.1 clk a pixel. The plan's
  assumption that 565 palette entries run at 1.01 clk a pixel is wrong; use the fog stamp.

**Solid results [M]** (end-of-render bits from the unstamped renders, so +- the 14-clk poll quantum):

| event | clk after STARTRENDER | notes |
|---|---|---|
| ISP's bit, reference tile (background, five empty lists) | 342 | 340-347 over all runs |
| first pixel (the background's line 0), reference tile | 545.3 | 96 renders: 536-556, mode 545 |
| last pixel, reference tile | 1594 | first -> last 1049 (see "tile shade" below) |
| TSP's bit, reference tile | 2999 | 1405 after the last pixel (write-out 1355 + ~50) |
| video bit | TSP + 37 | every one-tile scene, display off. With FB_X_CLIP 0..15: TSP + 13. Not seen in some renders of scenes top and kz_row16. Whole frames (2.1) show it 80-96 *before* the TSP's bit: not reconciled (T15) |
| no list pointers (L0): ISP bit / first pixel / last / TSP bit | 202 / 403 / 1452 / 2854 | |
| first pixel after the ISP's bit, one tile whose first shaded run is the background | 184-216 | every such scene, whatever the lists and objects |

**List pointers [M].** Each pointer to an empty list delays the ISP's bit and the first pixel alike, serially:

| pointers | 0 | 1 (OP / OM / TR / TM / PT) | 2 | 3 (TR TM PT / OP OM TR) | 4 | 5 |
|---|---|---|---|---|---|---|
| first pixel | 403 | 434 / 432 / 433 / 424 / 433 | 462 | 485 / 493 | 515 | 545 |
| ISP's bit | 202 | 231 / 231 / 230 / 226 / 229 | 257 | 281 / 292 | 309 | 342 |

About 30 clk a pointer (TR mod ~22), the same as timemeas's 20-31. Keep Z with no background: five pointers against
none move the ISP's bit 133 -> 277 and the TSP's bit 1685 -> 1829, again ~29 each. [I] One list-block fetch
each, not overlapped with the next (the 7.2 "list block fetch latency").

**Entries in front [M].** KallistiOS's dummy entry (empty lists, not written out): the first pixel moves +913 for
one, +1950 for two, +4024 for four, i.e. ~1037 for each after the first; the TSP's bit +900 / +1939 / +4013 (timemeas's
899 for the first). The ISP's bit moves only +17 / +34 / +195. Keep-Z entries with no list pointer: +17.5 / +71 /
+145 for 1 / 4 / 8 (~18 each; timemeas 17). [I] The dummy's cost is its background shading (B 1035) on the TSP
side; the ISP runs ahead through it.

**Tile shade and tile-to-tile [M].**
- Reference tile: first -> last pixel 1049 (96 renders: 1048-1059). Lines start every 32-34 clk (alternating;
  line 0 -> 1: 35).
- Tiles after the first in t4 / t16 (0888, 565, cover, clip; fog-stamped): 1034-1039. Tile 0 of t16_d (a dummy entry in front):
  1034. Tile 1 of t2_isp / t2_isp565 (64 never sprites in that tile): 1052 / 1059.
  **So the 1049 is not "the first tile of a render is 14 clk longer"**: tile 0 after a dummy entry shades in
  1034, and a later tile behind heavy ISP work takes longer. [I] A tile shades in ~1035 when its runs were cut
  ahead of the TSP, and ~14+ clk longer when the TSP had to wait on the cutter; not tested beyond these scenes.
- Last pixel of tile k -> first pixel of tile k+1: 6-7 clk at 565 (pitch 1041, TSP bound, as timemeas's 1042);
  ~300-340 at 0888 (pitch 1340-1381, write-out bound, as timemeas's 1358). Tile 0 -> 1 at 0888: 7 (the second
  colour buffer is free).
- A single 1x1 sprite in a keep-Z tile is shaded at 601-607 whatever its position (0,0), (31,0), (0,31), (16,16),
  (31,31); a 32x1 row at line 0, 16 or 31 starts at 607-610 and lasts 32. Over a background, a pixel at (31,31) is
  shaded in raster order (1653). [I] The TSP does not step through lines without runs.

**Objects [M].** Against the reference tile (first pixel 545, ISP bit 342):

| scene (all in the tile's first entry, no entry in front) | first pixel | ISP's bit |
|---|---|---|
| one never-passing 1x1 sprite (never1) / opaque list only (never1_Lop, against Lop 434 / 231) | +72 / +70 | +78 / +69 |
| one 32x32 sprite over the background (cover) / opaque list only (cover_Lop) | +95 / +96 | +102 / +102 |
| N never-passing sprites, N = 1 -> 64 | +17.0 each | +16.8 each |
| a translucent never-passing sprite (trnever1) | +70 | +89 |
| a translucent or PT sprite over lines 0-15 (tr_top, pt_top): the opaque background's first pixel | 1145 (+600) | +141 |

The first object of the tile costs ~70 (never passing) to ~95 (seen) before the first pixel, against ~17 for each
further one; this is the 55-90 of 3.1, now seen as a delay in front of the first pixel and the ISP's bit.
**What it is is not measured.** A cold-versus-warm explanation (first parameter fetch, a setup started from
nothing) is [I] only, and every scene above is also the render's first tile with no entry in front, so it is
confounded with first-tile start-up. In t4_cover tile 1 also starts 96 later than t4's, but tile 1's start is
pinned by tile 0's end, so that does not separate them. T1_SET 2 (a dummy entry, then 48 never sprites, with and
without a seen sprite; t2_isp with a sprite over tile 1) was built to separate them and has not run.

**The 335 split: not established.** The stamps give times for the ISP's bit (202), the first pixel (403) and the TSP's
bit (2854) of a tile with no list pointers, and the background's 1049 between the first and last pixel. A
decomposition of the 335 into region-array fetch, ISP start, TSP start and a ~156 clk "hand-over" was proposed from
these; the hand-over is only what is left after subtracting the other terms (a residual, not an event the stamps
show), so it is not used. The 335 / 142 split of 3.1 stays [M] as totals, its parts GAP.

**The probe wedged the console.** Two runs left it with the first PVR access of every later program never
returning until a power cycle (once on start right after a clean run, once in scene 95 kz_row00_Lop, which the run
before had passed). Suspects, not isolated: ~10^5 FOG_COL / PALETTE register writes a scene during the render,
region arrays without the dummy entry, keep-Z tiles. A re-run (T1_SET 2, the rest of T1) needs a safer design
first: fewer stamp writes (stamp only around the event of interest, or a coarser pace once calibrated), the dummy
entry in front where the scene allows, and one scene per program run so a wedge loses one scene.

### 3.2 ISP: list walk, setup, rasterizer

Method: objects behind the background polygon (background depth 1, objects 0.5, compare GREATER), or compare
NEVER, or passing and covered afterwards; 64 to 256 of them; TSP's bit against background only. All three give the
same numbers to 0.1 clk.

**Per object [M timemeas ISP, tables.txt 3], clk:**

| object | clk | | object | clk |
|---|---|---|---|---|
| triangle, any size up to 16 lines, any format, any place in the tile | **16.0** | | sprite 8x8 or 1x1 | **19.0** (18.9) |
| triangle of half a pixel | 16.0 | | sprite 32x32 | 32.0 |
| triangle culled by winding / by size (FPU_CULL_VAL) | 15.1 / 15.05 (30.2 / 30.1 counts) | | strip of 6 triangles | 102.0 |
| triangle not culled (control in that run) | 15.85 | | quad 32x32 (strip of 2) | 64.0 |
| quad 8x8 / 1x1 / 32x1, textured or with offset (strip of 2) | **34.0** | | quad 1x32 | 50.0 |
| modifier volume of 2 triangles 32 lines tall, each further one | 65 (first 42-147) | | | |

- **Strips** of k triangles: 16, 34, 53, 68, 87, 102 (k = 1..6). Per added triangle 18, 19, 15, 19, 15: after the
  first, alternately ~19 and 15 (average 17).
- **Size counts only past 16 lines**, +1 a line per triangle:
  - quad 32 wide by height: 34 up to 16 lines, then 36, 42, 50, 58, 64 at 17, 20, 24, 28, 32;
  - sprite 32 tall: 32.
  - **[I]** A setup stage of ~16 clk a triangle feeds a rasterizer that does **one 32-pixel tile line a clock**.
    The two overlap, so a triangle costs about max(setup, lines). The first 16 lines hide behind the next
    triangle's setup.
- **Anomaly: thin triangles** [M tables.txt 3]. A 1-wide quad by height: 34 up to 20 lines, then 39, 45, 50 at
  24, 28, 32 lines: ~25 per triangle at 32 lines where the 32-wide quad gives 32. Each triangle of a 1x32 quad has
  corners spanning all 32 rows but covers pixel centres on ~16 of them. **GAP:** the rule for the rows a triangle
  is stepped over. It is not simply the row range floor(ymin)..floor(ymax+0.5), which is the coverage rule
  [M covmeas]: early exit on uncovered rows? x-extent? (T2).
- **Depth result is invisible in time**: failing, never passing, or passing and writing all cost the same [M].
- **First objects**: totals for N = 1, 2, 4, 8, 16, 32, 64, 128, 256 triangles behind the background are 72, 100,
  126, 156, 288, 428, 946, 1988, 4010. The first object costs 70-100, the next few little, and from ~32 on the
  total is N x slope minus 80-90 (30-60 with three lists instead of five). [I] The first objects' work runs
  beside the tile's fixed part (the TSP's background and the list fetches).
- **FPU_PERP_VAL**: the ISP's cost of a "perpendicular" triangle is not measured (TODO D4, GAP).
- **DCalcCtrl** is not seen by the ISP [M timemeas dcalc twins, within +-8 clk].
- **ISP_FEED_CFG bit 0** changes nothing with 6-word region entries [M].

**[I] What the ISP must do per triangle per tile** (from refsw3's arithmetic, section 4). Edge constants and
slopes and the depth plane are per triangle, but the edges' and the depth's **tile-start values** are per tile:
- first = dx y0 - dy x0;
- start = ((a x0 + b y0) + c) x 1/det.
Both are cut to the tile's block format. So the ~16-clk setup is redone in every tile the triangle is listed
in. [G] One 24-bit soft-float multiply-add datapath used ~12 times in a fixed sequence per triangle fits the
budget (PIPELINE_SHAPE.md [2]).

**GAP:** the microsequence behind 16 / 15 (culled) / 19 (sprite) / 19-15 alternation in strips (T2). Some
candidates to test:
- culled = stops one step early;
- sprite = a 4th edge;
- odd strip triangles = a vertex reorder (the corners are taken (v1, v3, v2), PIPELINE_SHAPE.md [2]).

### 3.3 ISP: passes, modifier volumes, ISP caches

- **Opaque list: one pass.** A modifier volume costs ISP time only (65 a 2-triangle volume) [M]. The TSP shades
  the tile once, after the modifier volumes [M timemeas inside/outside: -11 to +12 clk over 72 scenes].
- **Punch-through: the pixels inside an opaque modifier volume get a second TSP pass** [M]: a PT quad over the tile
  costs 1056 more than its twin, the same quad opaque 168. A second pass over a block costs 81 + 1.0/px untextured,
  146 + 1.0/px textured; a pass that finds nothing still costs ~300 (outside minus no volume: 370-460 for PT
  polygons). Per seen PT triangle 58 clk; a 1-pixel PT run 7.3.
- **PT chunks** [M ptchunk, ptchunkq, ptchunkm, ptchunkcost, ptchunklag]. The PT list is peeled in chunks of
  ISP_FEED_CFG's chunk size in vertices. A primitive joins the chunk while (vertices before it) + its own <=
  size - 2. **Two counter lags**, both latch-timing signatures [I]:
  - the last vertex of a quad right before it is not counted yet;
  - a culled primitive takes no room, but the next primitive is checked with the culled one's 3 vertices still
    counted, then they are gone.
  [G] The chunk occupancy register is updated one primitive late: the fit check for primitive n reads a count
  that has not yet seen the late corrections from primitive n-1 (its 4th vertex, its cull verdict).
- **Translucent sort cache** [M ispcache]: SB_ISTERR bit 0 ("ISP out of cache") from L = size/8 full-tile layers
  (sizes 64-512; 32 and below act as 32). 8x8 triangles need twice as many layers. Never at L = 256 (an 8-bit
  count?). The picture is the sorted one anyway down to size 64. [G] Capacity is in units of ~4 per triangle
  (2 triangles a sprite), possibly 3 edges + depth. Its time against size: GAP (TODO D8).
- **Translucent layers** [M tables.txt 9]: per layer and pixel ~1.02 clk untextured (12 layers against 4, ISP
  pass included). A small layer costs 52 (1x1) / 100 (8x8 or 32x1) untextured, against 39 a seen triangle: ~13
  more a layer pass. [I] Each sorted layer is an ISP pass whose own cost hides behind the TSP's 1 px/clk once the
  layer is large.
- Pre-sorted translucent: drawn in list order, no crowded-line cost (section 3.8).

### 3.4 Cutting the tag buffer into runs

A **run** (span) is a maximal stretch of pixels of one primitive on one line of a tile, in one pass, with the same
modifier-volume state where the pass cuts at volumes [M uvspan, uvrun, volrun, optrun]. Runs are up to 32 px, not
cut at fixed columns. Which pass cuts at volume edges is refsw3 SpanGen's rule.

**Cost [M timemeas cut, run 40]: one clock a run, whatever its length.**

| one tile, extra runs (ALWAYS against NEVER twins) | more runs | lines | ISP's bit later by (clk) |
|---|---|---|---|
| 1 / 2 / 4 / 6 sprites 1x32 | 64 / 128 / 256 / 384 | 32 | 61 / 126 / 252 / 383 |
| 4 sprites 1x16 | 128 | 16 | 127 |
| 8 sprites 1x8 | 128 | 8 | 126 |
| 16 sprites 1x4 (a line of 32 one-pixel runs) | 124 | 4 | 126 |
| 16 sprites 1x8 | 248 | 8 | 252 |

- 0.95-1.02 clk a run in every placement. A line of 32 one-pixel runs costs 31 more than a line that is one run,
  so a whole line is one clock when it is one run. Cutters of 8 or 4 pixels a clock would give 112 / 96 instead of
  126.
- **[I]** The line's boundaries are found at once (31 neighbour compares of tag, volume bit and valid bit), and
  runs leave one a clock, in raster order (a priority encoder over the boundary mask).
- **The ISP's end-of-render bit waits for the last tile's cutting** (sprites in the last of two tiles: the bit
  moves 130 / 254 for 128 / 256 runs).
- **Overlap with the next tile** [M, rule GAP]. Cut runs in tile 1 against W never-passing 1x1 sprites (ISP work
  only, ~19 each) in each following tile; ISP's bit, ALWAYS minus NEVER:

| following tiles | W 0 | W 8 | W 16 | W 32 |
|---|---|---|---|---|
| 128 more runs, one tile after | 70 | 19 | 35 | -2 |
| 128 more runs, two tiles after | 70 | 1 | 0 | 6 |
| 256 more runs, one tile after | 245 | 182 | 175 | 2 |
| 256 more runs, two tiles after | 238 | 89 | -5 | 0 |

  Enough ISP work after the tile hides all of the cutting. It is not a free pair of tag buffers: a background-only
  next tile hides 58 of 128 and 11 of 256. [G] One tag buffer: the next tile's setup and depth-only work
  proceeds, while its first tag write (the background fill / Z clear) waits for the cutter. That does not explain
  58 against 11 (T4).
- **[I] Empty lines**: a background tile is 32 runs and cuts in ~32 clk (part of the ~160 clk a background tile
  the ISP takes). Whether a line with no valid pixel (a later pass) costs a clock: GAP.

### 3.5 ISP -> TSP buffering, and the ISP's lead

**[M timemeas ispq, run 35]** First n tiles of the screen, each with the content below. Lead = TSP's bit minus
ISP's bit at 64 tiles. Pace = clk a tile from 32 to 64 tiles. Runs left = (lead - last write-out) x runs a tile /
pace.

| a tile | primitives | runs | lead (clk) | lead (tiles) | pace | runs left when the ISP ends |
|---|---|---|---|---|---|---|
| background, 0888 | 0 | 32 | 19986 | 14.6 | 1366 | 436 |
| background, 565 | 0 | 32 | 15250 | 14.6 | 1041 | 437 |
| one sprite over the tile | 1 | 32 | 19916 | 14.6 | 1366 | 435 |
| 2 sprites 32x16 (rows) | 2 | 32 | 19894 | 14.6 | 1366 | 434 |
| 4 sprites 32x8 (rows) | 4 | 32 | 19874 | 14.5 | 1366 | 434 |
| 2 sprites 16x32 (columns) | 2 | 64 | 10800 | 7.9 | 1365 | 443 |
| 4 sprites 8x32 (columns) | 4 | 128 | 6288 | 4.6 | 1366 | 462 |
| 32 sprites 1x32 (columns) | 32 | 1024 | 4707 | 0.7 | 7205 | 476 |
| 32 sprites 32x1 (rows) | 32 | 32 | 2882 | 1.7 | 1736 | (28: not queue-bound) |

- **What is buffered between the ISP and the shading is runs**: ~430-480 runs whatever the tile holds. It is not
  time (the 565 framebuffer gives the same 14.6 tiles), not tiles (columns 8x32 lead 4.6 tiles), and not
  primitives (4 rows of 32x8 lead 14.5 tiles where 4 columns of 8x32 lead 4.6).
- **[I]** A run queue of ~512 entries of ~40 bits (parameter tag, line, x, length, volume bit) = ~2.5 KB. When it
  is full, the cutter stalls, and with it the ISP.
- **GAP:**
  - how the ~430-480 split between the run queue proper, the sorter's window of 96 (3.6) and the run-start queue
    (3.8);
  - why longer runs buffer slightly fewer (32 px: 436, 16: 443, 8: 462, 1: 476);
  - whether a run cut in two by a nearer polygon is two entries (in the sorter it is two [M order]);
  - whether a tile boundary takes an entry (T3).
- **The ISP's bit for seen polygons in one tile** (tables.txt 10, clk later than the twin): 1 quad 32x32 +30, 4
  quads 8x32 +209, 32 quads 1x32 +5104, 1024 quads 1x1 +23753. [I] The cutter is held by the full queue until the
  TSP drains it, so the ISP's bit = the last run accepted.
- **Unexplained: 32 rows of 32x1 a tile** [M timemeas rows, pfetch, runs 36-37]. They run at 1736 clk a tile (54.3
  a row) in many tiles: more than the ISP (~19 a sprite) or the TSP (40.7 a sprite in one tile) needs alone.
  - The ISP's bit is the pace, and it leads by only ~2870 clk (one tile's TSP + write-out).
  - Format increments a row: 565 +6.7 (TSP setup +9), 565 offset +9.7 (+25), DCalcCtrl 1 -1.2 (+5); quads 78 =
    2 x 39.
  - Never-passing primitives add ~16 each.
  - Ruled out:
    - a run-counting stage: never-passing primitives make no runs and still add their ISP cost;
    - one setup unit shared by the ISP and the TSP: DCalcCtrl and offset do not add in full;
    - a parameter fetch or VRAM traffic: 4 or 8 more words a primitive add ~0; a 565 framebuffer or no
      write-out add ~0.
  - **[G]** a per-primitive handshake between the ISP and the TSP that partly serialises the ISP's ~16 with the
    TSP's ~38 (54 ~ 16 + 38). The mechanism is not known; it matters for the many-small-primitive scenes (T3).

### 3.6 The span sorter: the order of shading

**[M timemeas order, runs 38-41, 23 scenes, ~17,000 runs; order.py `sort_runs`; modelled in refsw3 SpanSort]**

- **Rule.** The tile's runs enter a window of **96 runs** in raster order as soon as there is room. Repeatedly the
  oldest run in the window chooses the primitive. That primitive and all its runs in the window are shaded, oldest
  first, including runs that enter while it lasts (each run shaded makes room for the next).
  - Out-of-order runs by window size: 92: 395/861, 94: 235/495, 95: 129/246, **96: 6/20**, 97: 150/276, 98: 247/480,
    100: 385/704 (runs 38/39).
  - At 96 what is left is glitch pixels and the early drains.
- A run takes one place whatever its length (up to 24 px tested). A window of 96 pixels, or one place per 8 or 16
  px, all fail.
- No limit on distinct primitives below 96 (limits of 64 or 32 fail).
- **Freed places are reused at once**: a circular FIFO with holes gives 485-631 out of order at 96-320 places.
  [I] The window compacts (a shift structure or an age matrix), not a ring.
- A drained primitive comes back behind every primitive whose runs came in before its next one (that is the
  oldest-run rule). A fixed sweep order fails (scenes 15, 16).
- **Each tile on its own**: the next tile's first pixel comes after this tile's last. A primitive over two tiles is
  not drained across the boundary (run 41). [I] A tile barrier, or the tile in the compare.
- The background polygon is a primitive like the others.
- **The key** [M spansortcfg]: with offset sort (SPAN_SORT_CFG bit 8, as every game sets it) the compare is of the
  parameter offset alone (ISP_BACKGND_T bits 23..3, tag offset bits 2..0 masked), so a strip's triangles are one
  primitive. Without bit 8 it is the whole tag.
- **Sweeps.** With many primitives on every line the tile is shaded in diagonal batches (32 columns of 1x32:
  each column's lines 0-3 to 0-7, then column 0 again from line 4). Each visit is a drain and a setup of its own
  (~45 clk measured, about the textured setup's 48).
- **Early drains [M, not understood, deterministic].** Some whole drains are shaded before the 2 to 9 drains in
  front of them, holding the runs the rule gives them:
  - column 31 of 32 columns of 1x16 (scenes 11, 20, 21), not of 1x32 (scenes 3, 22);
  - the background and column 0 of 16 columns over the background (scene 18).
  [G] A second drain started ahead while the first is still in the setup or run-start stage. GAP (T5).
- **[I] Hardware.** A 96-entry store of runs (~40 bits each). The head entry's key is compared against every entry
  (96 x ~24-bit comparators). Matching entries leave in age order; empty places refill from the run queue at once.
  The rate at which the sorter emits runs and takes them in is not measured (GAP, T5). It is at least the
  run-start pitch (~4 clk a run).

**SPAN_SORT_CFG [M spansortcfg, README; TODO A1]:**
- **No setting changes a picture.** The runs and their first pixels are made before the sorter; it only orders
  them (218 pages and timemeas's 17 layouts, bit for bit).
- **Bit 0 off (0x000)**: near raster order, not exactly. Some runs are shaded early:
  - 32 one-pixel columns over 16 lines: each line's last run right after its x 15;
  - 16 blocks of 8x8: the right-hand block's runs on the next lines;
  - with one pixel of another primitive at (0, 16): the next line's x 21 right after x 23 on every odd line.

  This is deterministic (at most 3 of 1024 runs move between two runs), but it is a matter of clocks: that pixel
  at (0, 31) instead, or no such pixel, gives none. At the start of a tile the setups of the first runs are done
  ahead (up to ~22 runs shaded at once), fewer the more the ISP had to do. **Unmodelled: needs the clocked
  pipeline** (T5).
- **Time with bit 0 off**: up to 4.6x.
  - One tile of 32 one-pixel columns: 12,800 clk sorted against 52,700 not.
  - 16 blocks of 8x8: 6,500 against 8,200.
  - One primitive a pixel: 70,500 either way.

  A run whose primitive is not among the **16 the TSP keeps set up** costs a setup of 44 clk, 19 more the first
  time (a parameter fetch). One of those 16 costs ~12. Which of 17 stay is not least-recently-used (scene 13
  keeps 5 of 17 from line to line). With the sorter on, a first setup is ~64 clk and a later one ~32.
- **Bit 16** (TSP cache bypass, 0x10101): same order (8 out of order against the window), time within 2 %. Its
  pictures were not compared.
- **0x100 and 0x10001 hang the core** until power-off; dcload still loads programs, and the first PVR access never
  returns. 0x100 finished timemeas pages 0-9 and hung on page 10 (64 quads 4x4); 0x10001 finished order scenes
  0-21 and hung on scene 22. The trigger is GAP (each try costs a power cycle).

### 3.7 TSP setup and the store of set-up primitives

**Cost per seen triangle [M timemeas, 1024 polygons of 1x1, both twin and inside/outside methods]:**

| polygon | clk |
|---|---|
| untextured, flat or Gouraud | 39.0 |
| textured: every format, filter, mip or not, fog, palette, 8 texels a pixel | 48.0-48.1 |
| textured with an offset colour that is **not 0** | 64.1 |
| bump map | 49.1 |
| punch-through list (565) | 58.0 |
| translucent list, untextured or 565 | 39.0 |
| + DCalcCtrl 1 (any format, untextured too) | +5.00 +- 0.02 |
| every feature (565 Gouraud + offset + mip bilinear + fog table + DCalcCtrl 1) | 68 (allf, run 42) |
| mipmapping, bilinear, fog table, two volumes | +0 |
| a triangle straddling a volume edge (both parts seen) | set up twice: +68.9 (all features), +39 (untextured) (allfs, run 43) |

- **A triangle takes the larger of its setup and the time of its runs**, e.g. sprites over the tile (clk per
  sprite, untextured):

  | h \ w | 1 | 2 | 4 | 8 | 16 | 32 |
  |---|---|---|---|---|---|---|
  | 1 | 39.0 | 39.1 | 39.1 | 39.3 | 39.8 | 40.7 |
  | 2 | 39.1 | 39.2 | 39.3 | 39.9 | 40.7 | 69.4 |
  | 4 | 39.2 | 39.4 | 39.8 | 40.9 | 70.4 | 139.9 |
  | 8 | 74.7 | 44.5 | 44.6 | 69.6 | 139.9 | 277.8 |
  | 16 | 120.0 | 84.5 | 79.8 | 139.6 | 276.5 | 558.0 |
  | 32 | 226.7 | 157.1 | 150.6 | 272.3 | 554.5 | 1102.0 |

  Tall narrow sprites are bound by their runs (3.8). The quad and 565 versions are in tables.txt 7.
- **Offset colour of 0 costs nothing** [M vol2off, offs3]. All four offset planes are dropped together when every
  offset colour the triangle's shading uses is 0: the three corners for Gouraud, only the flat-shading corner for
  flat; all four bytes count. Then +16 a triangle and +2.1 a run disappear.
- **Planes** [M planes, uvmeas]: untextured 5 (1/w, A, R, G, B), textured 7 (+U/w, V/w), offset 11 (+offset
  A, R, G, B). Flat polygons are three equal corners, so they cost the same as Gouraud.
- **Latency never seen** [M dcalct]. In 64 tiles, each covered by one primitive, a tile pays neither the +5 nor
  even its 39: an untextured tile is 1024 x 1.01 + 7. The setup of a tile's first primitive is done while the tile
  before is still being shaded or written out. The setup runs ahead across primitives and tiles.
- **Look-ahead: ~11-12 new primitives** [M timemeas ahead, ahead2, table 23]. A busy block, then N one-pixel
  sprites on the next line marked with DCalcCtrl 1:

  | N | 16 | 18 | 20 | 22 | 24 | 26 | 28 | 30 | 32 | mean |
  |---|---|---|---|---|---|---|---|---|---|---|
  | set up ahead, block ~840 clk | 11.2 | 10.7 | 10.9 | 9.2 | 11.4 | 11.3 | 11.2 | 11.2 | 11.2 | 11.2 |
  | set up ahead, block ~420 clk | 9.6 | 10.0 | 11.1 | 9.5 | 11.7 | 11.8 | 11.5 | 11.3 | 10.4 | 11.1 |

  Twice the time to work ahead gives the same number, so it is a limit of **storage, not time**. The first 12-13
  sprites of a burst cost a few clk each, every one after that ~40.
  - Odd: a block over lines 0-23 (2500 clk) gives counts wandering between 10 and 23 and tile times jumping by
    up to 200; texels 8 apart give erratic times in multi-tile scenes (not understood).
- **Burst stalls** [M dcalcs]. Sprites of 8 lines that take longer than their setup still pay the +5 in full
  (2x8: 44.5 + 4.8) or in part (4x8: +1.5). Every sprite of a row of sprites needs its setup at the first line of
  that row; the store runs dry. "Larger of the two totals" is wrong; the position of the work in the tile matters.
  A clocked model gets this for free; a formula does not.
- **[I] One store of set-up primitives** serves both: ~11-12 ahead with the sorter on, "the TSP keeps 16" with it
  off (K 9-16 fit). [G] 16 entries, ~4 of them pinned by the primitive being shaded and by those whose runs are
  still queued after run start (3.8), which leaves ~12 for look-ahead. Replacement is not LRU (GAP, T6).
- **Crowded lines** [M timemeas, tables.txt 6]. A quad over the tile and K sprites of 1x32 over it; clk per further
  column per line, with its pixel:

  | columns | 1-12 | 13, 14 | 15, 16 | 17-20 | 21-24 | 25-28 | 29-32 |
  |---|---|---|---|---|---|---|---|
  | untextured | 4.0-4.9 | 5.4 | 5.9 | 6.6 | 8.7 | 11.1 | 10.4 |
  | 565 | 4.4-6.4 | 6.7 | 7.2 | 9.1 | 10.1 | 12.5 | 12.6 |
  | 565 offset | 6.7-8.5 | 9.3 | 10.9 | 11.5 | 13.2 | 16.1 | 16.5 |

  - It is the number of different triangles, not of runs: 17 sprites with 32 runs a line show none; the same 17
    as quads (33 triangles a line) do. 1x8 sprites pay ~+10 for DCalcCtrl (set up about twice).
  - Only in the opaque pass: translucent one-pixel runs with 32 triangles a line cost 4.5.
  - [I] The sorter's sweeps revisit more primitives than the store keeps, so they thrash. Pre-sorted translucent
    runs arrive grouped by polygon, so no sweeps. Not checked against the costs (T6).

### 3.8 Run start and the queue after it

- **The first value of a run** [M uvspan, uvmeas 23.6M readings]: per plane floor(C) + floor(A x0) + floor(B y)
  in screen coordinates, each product cut to the tile's grid on its own. That is a truncating multiplier plus an
  integer adder, 2 products a plane a run; every further pixel adds floor(A). Not cut at fixed columns.
- **Pitch** [M timemeas spanfmt, spanshad, vol2pitch; with nothing left to hide in]:

  | run start, sustained | untextured | 565 | 565 + offset |
  |---|---|---|---|
  | one triangle cut by cheap-shadow volumes | **3.9** | **4.2** | **6.3** |
  | one two-volume triangle cut by volumes | | 4.21 | 6.31 |
  | runs of different triangles | ~4.7 | ~6 | ~8 |
  | same triangle's two parts taking turns (inside/outside) | 4.1-4.5 | 4.1-4.5 | |

  - Flat = Gouraud to the clock; decal = modulate = modulate alpha (4.21). So the cost is not so many clk per
    plane used.
  - The texture's two planes add 0.3 in one context and 1.3 in another. The offset colour's 4 planes add +2.1
    (~2 planes a clock), and only when the offset colour is not 0.
  - A run of 8 or more pixels costs its pixels.
- **Shared arithmetic** [M timemeas share, runs 29-30]. On lines paced by run starts, a new triangle's setup takes
  13.7 clk (565, 7 planes) / 22.8 (offset, 11 planes) out of the run starts: ~2 clk a plane. The rest of the
  setup (34 / 41) runs alongside. Changing triangle costs ~1 clk a change.
  - **[I]** The setup's per-plane work and the run starts share one arithmetic unit. Its rate fits ~4 products a
    clock (a plane's setup ~9 products = 2.25 clk; a run start 2 products a plane).
  - The multiplier count cannot be told from timing (GAP).
- **Is part of a run start kept per line?** [M lineshare..lineshare5, runs 22-26]
  - A triangle's second run on a line costs less than another triangle's: 6-7 clk less with 2-3 runs between,
    5.6 / 4.2 with 4 / 6, 1.4-2.3 with 5, 7, 8.
  - A run added to a line costs 3-12 clk, **alternating with the count of runs on the line** (R's steps from M = 1
    to 8: 5.2, 9.6, 10.3, 10.0, 5.9, 11.7, 3.0), at both column parities.
  - Not a fixed C + B y kept per line and triangle. [G] A stage that takes a line's runs together over a window of
    a few runs (the sorter's drain granularity?) (T7).
- **The queue after run start** [M timemeas spanahead, spanburst, spanpos, spanq; runs 15-19].
  - A burst of run starts is hidden: ~45-70 runs, ~180-290 clk a tile, the same at lines 1, 8 and 20 (so made
    ahead across the tile boundary), and not shrinking when the runs queued before are 4x shorter.
  - [I] A queue of ~150-200 **pixels** of shading (~5-6 tile lines) between run start and the pixel pipe.
  - Its position relative to texturing is not known: the "after texturing" reading was withdrawn (spantex 1-3).
  - The step-wise costs (lines 26-27 ~188 each, 30-31 ~33) are uneven by line position and not the write-out's
    (GAP, T7).

### 3.9 Pixel pipe: fill rate, texture fetch, texture cache

**Per pixel [M timemeas; REPORT.md "Per pixel", several runs; tables.txt 2 and 17-19 hold one run in counts],
clk:**

| format | clk/px | first tile of a render, extra clk |
|---|---|---|
| untextured flat or Gouraud; offset; fog; translucent | 1.01 | 0 |
| 565, 1555, 4444, YUV422, bump, point sampled (twiddled or not), mip point, trilinear pass B | 1.01 | +80 to +110 |
| VQ 565 or YUV422 point (565 mip too) | 1.01 | +105 to +135 |
| palette 4/8 bpp, **16-bit entries**, point (also VQ) | 1.01 | |
| palette bilinear, 16-bit entries | 1.05 (8 bpp), 1.10 (4 bpp) | |
| 565 VQ bilinear | 1.01 | +455 |
| 565 / 1555 / 4444 bilinear (twiddled) | 1.11 | +70 to +80 |
| 565 mip bilinear, trilinear pass A | 1.37 | +55 to +65 |
| **palette with ARGB8888 entries** (PAL_RAM_CTRL 3), point or bilinear, VQ or not | **2.00** | +80 to +185 |
| **YUV422 bilinear** (twiddled, mip, VQ) | **2.00** | +115 (VQ +355) |
| **bilinear on a non-twiddled texture** (565 or YUV422) | **2.07** | +150 |
| 8 texels a pixel, not mipmapped (565, YUV, palette; 565 bilinear too) | 3.27 | +80 to +90 |
| 565 VQ, 8 texels a pixel | 3.58 | |
| YUV422 bilinear, 8 texels a pixel | 4.28 | |
| 565 mip, 8 texels a pixel; trilinear A at 6 texels a pixel | 2.14; 2.18 | +65; +35 |

**Footprint parity** [M timemeas align2, tables.txt 18-19], clk/px, texture stepped s texels a pixel in both
directions, the bilinear 2x2 footprint starting at an even or odd x (the row's parity changes nothing, <= 0.06):

| | s=1 | 2 even | 2 odd | 4 even | 4 odd |
|---|---|---|---|---|---|
| YUV422 bilinear | 2.00 | 2.01 | 2.01 | 2.13 | **3.14** |
| YUV422 point | 1.01 | 1.57 | 1.57 | 2.14 | 2.14 |
| 565 bilinear | 1.11 | 1.57 | 1.86 | 2.14 | 2.14 |
| palette 8 bpp bilinear, ARGB8888 | 2.00 | 2.00 | 2.00 | 2.14 | 2.14 |
| palette 8 bpp point, ARGB8888 | 2.00 | 2.00 | 2.00 | 2.14 | 2.13 |
| palette 8 bpp bilinear, RGB565 | 1.05 | 1.26-1.30 | 1.55-1.61 | 2.14 | 2.14 |
| palette 8 bpp point, RGB565 | 1.01 | 1.26 | 1.26 | 2.14 | 2.14 |

- **Fetch rule [I, fits all 13 numbers]:**
  - **four 16-bit words come in per clock**, and words that came in for the pixel before don't count again;
  - a bilinear YUV pixel takes one clock more after its words are in: 1 + 1 at an even x, 1 + 2 at an odd x that
    shares nothing with the pixel before;
  - a 32-bit texel passes a 16-bit path per filter tap in two steps: the 8888 palette pays exactly +1 a pixel,
    independent of the footprint;
  - a non-twiddled 2x2 footprint spans two memory rows (+1).
  - Ruled out: two converters for any two texels (the start would not matter); one converter per U/V pair (an odd
    start would cost 4); one 64-bit word of four texels a clock (the row's parity would matter).
- **Memory bound**: texels 4 or more apart cost 2.14 clk/px whatever the format. That is bound by the memory,
  and it hides the 8888 / YUV extra clock.
- **Texture cache** [M]:
  - The first tile of a render pays +35 to +455 clk, **every render**: the best of 11 renders of the same scene
    still pays it, though the same texels were read in the render before. [I] The texture cache is invalidated
    at STARTRENDER, or at least does not survive a render.
  - Texels far apart pay +2.25 clk/px every time.
  - Organisation (line size, ways, lines, miss latency): GAP (T8). SPAN_SORT_CFG bit 16 (TSP cache bypass) changes
    time by <= 2 %.
- **Palette RAM** is read per pixel (1024 x 32 bits). The CPU can rewrite it during a render and the TSP sees the
  new value within ~5 px (palette clock). [G] A CPU write port that does not stall the TSP, or stalls it briefly
  (the ~1 glitch pixel a scene).
- **Divider, blend, fog** cost nothing extra per pixel [M]: offset, fog, Gouraud, modulate all at 1.01.
- **Punch-through**: alpha-test failures make later passes (3.3); per pixel of a PT pass ~1.0.
- **SupSample, two-volume PT, bump with offset in OP/PT**: untimed (TODO D1, D2; GAP).

### 3.10 Tile colour buffers, the secondary buffer, keep Z

[M accbuf (9 pages, 3 runs), blendpos, blendsel, keepz, keepz_races; refsw3 NextTileAccumulationBuffers]

- **Exactly two 32x32 colour buffers.** A tile is shaded into one; the other is the **secondary accumulation
  buffer** of the TSP word's select bits (DstSelect writes it, SrcSelect reads it).
- **They swap when the TSP starts the next tile**, which is also **when the previous tile's write-out starts**. A
  tile that is not written out (entry bit 28) does not swap; the next tile is shaded into the same buffer.
- **A polygon that writes buffer 2 (DstSelect) waits until the previous tile's write-out is done.**
  - A whole tile of SEC WRITE costs **+1025** clk over ordinary pixels (0888 and 565 alike); a 4x32 column costs
    +150-190.
  - The bands being written out are never damaged (pages 6, 8: 58 cells, 2 runs).
  - [I] An interlock: the TSP's write into the other buffer stalls on "write-out busy".
- **A polygon that reads buffer 2 (SrcSelect) does not wait**, and the picture being written out is damaged:
  - accbuf page 7: 3-5 of its first lines get pixels of other lines; differs between runs; timing unchanged.
  - blendpos: three runs with the same input, 23,425 / 23,850 / 23,348 wrong pixels, 24,000-29,000 different
    between two runs. In a tile with content the damage starts between pixel 470 and 804 (usually row 16) and goes
    to the end of the tile; the wrong pixels hold other places of buffer 2. In an empty tile it is in every row.
  - [I] The write-out and the TSP's secondary read share one read port with no arbitration, so the write-out
    reads what the TSP addresses. The damage's start = the write-out's position when the reader began; its length
    = how long the reader reads.
  - [I] The run-to-run variation means the write-out's progress against the TSP is not fixed. Candidate
    sources: VRAM refresh, the display (off here), the CPU's polling.
- **Empty keep-Z tiles collide with the write-out** [M accbuf "T end", "T flush"].
  - A keep-Z tile that shades nothing ends at once and does not wait for the previous write-out.
  - Such a tile is not written out.
  - Two in a row (written out) hang the render until SOFTRESET.
  - One followed by other tiles costs ~2390 clk more, and a neighbour gets the other buffer's picture.
  - Held back with n unseen quads (~34 clk ISP each), keep Z tiles become harmless:

    | | 0888 (write-out 1355) | 565 (write-out 1045) |
    |---|---|---|
    | two empty tiles last: the render ends from | n = 36 (~1220 clk) | n = 32 (~1090) |
    | ... every picture right from | n = 56 (~1900) | |
    | one empty tile, then an ordinary tile: no extra time, right, from | n = 96 (not 64) | n = 64 (not 56) |
    | an empty tile, a second with n quads, then an ordinary one: the render ends from | n = 96 (not 64) | n = 64 (not 56) |

    The first threshold is one write-out's time, the others about two, all lower with the shorter write-out.
  - An empty keep-Z tile still takes its turn: the tiles after it alternate buffers as if it had been written out.
  - [I] A tile-done / write-out-start handshake that loses an event when "tile done" comes while the write-out is
    busy.
- **Deterministic but unmodelled** (refsw2/3 have no clock):
  - right after a written tile, the tile two before an empty keep-Z tile gets the picture of the tile between,
    the same every run (accbuf_races, keepz_races);
  - after a keep-Z entry that is not written out, its cell gets the next written tile's picture (keepz_races
    cell 10).
- **Modelled (refsw3)**: after an entry not written out, an empty keep-Z entry writes the buffer out at the place
  of the entry before it, with what that entry drew. Games use this: logo, mem, menu2, menu3, thps2_menu.
- **Keep Z timing** (tables.txt 16):
  - two entries of one tile, the second keep Z: the second shades only what it draws (all hidden: 2981 against
    2974 for the sprite alone);
  - a keep-Z tile covered by an opaque sprite gains 32;
  - an entry that draws nothing costs 17 with keep Z.

### 3.11 Write-out, scaler, clip, strip buffer

- **Cost a tile [M timemeas]: 1045 (0555/565/4444/1555), 1105 (888), 1357 (0888/8888)**, also when the clip
  removes every pixel.
  - Dither changes nothing.
  - Clip at 0888, one tile: all 2998, 16 of 32 lines left 2837, 16 columns / 16x16 / nothing 2686-2687 (= the
    16-bit time).
  - "What 32 bits add is per line written and only when a line is more than 64 bytes."
- **[I] Write-out model**: per tile line, `max(32 + ~0.66, W + ~10.4)` clk, where W = 32-bit words written on the
  line (16 bpp: 16, 888: 24, 8888: 32, 0 if clipped). That gives 1045 / 1105 / 1357 and the clip numbers within a
  few clocks. The tile buffer is read at 1 px a clock whatever the clip, and the VRAM write is one 32-bit word a
  clock plus ~10.4 clk of per-line overhead (row activate or burst setup). FB_BURSTCTRL's write burst field
  (0x00093f39; reading bits 19..16 as that field gives 9, a layout taken from the manual and not checked) is
  untested (GAP, T9).
- **Write-out against shading** [M spantex3]: the write-out costs ~370 clk a tile even at 16 bits (1474 written out
  against 1104 not), so a tile's write-out and the next tile's shading do not fully overlap. GAP: why (T9).
- **Scaler** [M scalermeas, scalertile, ycoeff; modelled in refsw3]:
  - It is a stream through the tiles in region array order. A tile with y = 0 restarts it, and other tiles
    continue it at their own x. [I] One line of vertical-filter state per framebuffer column.
  - Untimed (GAP).
  - **Hardware bug**: with the filter, the last row of the last tile has pixels 1..31 stuck at pixel 0's value.
    [I] The filter's output register does not advance while that row is written: its enable is the arrival of the
    next line, which never comes. An RTL with that enable structure reproduces it.
  - **Changing SCALER_CTL after a render** makes the next render write its first tile and stop, unless SOFTRESET
    (bit 1) comes first. [I] Scaler state survives renders and deadlocks a handshake when the factor changes under
    it.
- **Strip buffer** (FB_R_CTRL bit 22, size bits 21..16) [M sof2sweep; refsw3]: strips of 16 x size lines,
  alternately to FB_W_SOF1 and FB_W_SOF2; size 0 writes nothing. Untimed. Once it left the core stuck for later
  renders.

### 3.12 State that persists, counters, hangs

| state | rule | source |
|---|---|---|
| **bumphang counter** | non-twiddled (scan order) bump maps filtered bilinearly: the render stops in the tile holding the **16th such quad shaded (translucent) / 8th (opaque, PT)**. A quad counts once in every tile it covers; size, magnification, texels and light don't matter. **The count carries to the next render** (ten a render: the second stops at its sixth), SOFTRESET clears it. Twiddled and VQ bump maps, and point sampling, never stop | [M bumphang]; not modelled |
| offsKept | the last vertex's offset colour as sent, of the last primitive with the offset bit **the TSP shaded** (span-sorter order, not setup order); across tiles, renders and SOFTRESET; 0 after power-on | [M offspersist]; refsw3 offsKept |
| tspAlphaStuck | set by a SrcSel+DstSel ONE/SRC_A, ZERO polygon; every later polygon in the tile gets alpha 0 unless 255; cleared at the next tile | [M blendsel]; refsw3 |
| pre-sorted TR modifier glitch | a pre-sorted tile with an empty opaque list and a translucent modifier volume skipped its background (1000 clk less, blended with the previous render's buffer); history-dependent, set/clear rule unknown | [M timemeas tables.txt 14] GAP |
| texture cache | does not survive a render | [I] 3.9 |
| scaler stream | survives renders; a factor change stalls the next render | 3.11 |
| SOFTRESET (bits 1:0) | does not clear the register file (0 of 20 registers changed) | [M pvr-renderer] |

**[G] bumphang is a credit leak.** 16 and 8 look like a resource pool of 16 (e.g. outstanding-request credits of
the path non-twiddled bilinear bump reads take) that leaks one credit a quad, or two a quad in the passes where a
quad's two triangles are shaded apart. If so, the render slows before it stops (T18).

### 3.13 Whole frames

`rendertimes.txt` (pvr-renderer, 63 polly2-data dumps, the console in the game's own video mode so the display
is on, 1 pass, STARTRENDER to each bit):
- 3.6 ms (rez_intro) to 40.1 ms (sa_slow2); typical in-game 8-14 ms; mipmap times out;
- ISP's bit 13-276 us before the TSP's;
- the video bit 0.80 or 0.96 us before the TSP's.

These are whole-frame targets for a clocked model, with three caveats: the display was on (~3 us a line), the
older dump set was used, and there was one pass. Repeat display-off over all 786 dumps (T17).

### 3.14 Neighbours: TA, display, CPU

- **TA** [M ta-perf, ta-tests/PIPELINE_SHAPE.md]:
  - writes about one parameter word per PVR clock: a triangle in one tile 69 ns + 10.5 ns a word (226 ns
    packed);
  - per tile in a polygon's bounds: sprite 1.0 clk, quad strip 1.7, triangle 2.1;
  - end of list 0.8 us + 1.55 clk a tile;
  - input FIFO 8 x 32 bytes (SB_TFREM); object-list write queue of 32 words, drained to 16;
  - store queues 267 ns a block, DMA 54 ns.
  - The TA running against a render: not measured (GAP).
  - **cliptest**: without padding, each polygon is clipped by the user clip that follows it (the TA is still
    working on the last strip when the rectangle changes): a TA pipeline delay.
- **Display**: stalls the core ~3 us a scan line [M].
- **CPU**: register writes to PALETTE_RAM during a render ~12 clk each [M palette clock]. VRAM accesses are
  starved by a running render [M].
- **YUV converter** (TA side, TODO D5): throughput not measured.


## 4. Datapath clues in refsw3's arithmetic (what has to happen per clock)

refsw3 matches the console bit for bit. Several of its rules only make sense with a particular datapath shape:

1. **Edge unit, per edge per tile** (pvr_isp_edge.h; covmeas, hugepos):
   - Block floating point per edge per tile: the start at the tile's first sample as a 20-bit float; the two
     slopes as 20-bit floats cut to 21 bits under the larger one's exponent; a shared unit G = 2^(E-27),
     E = max(exp(larger slope) + 6, exp(start) + 1).
   - Then fixed-point stepping: per-pixel work is adds only.
   - **The decision uses neighbour pixels**: a zero pixel is inside iff the next pixel to its right is not
     negative; in column 31 the column step decides. A row whose value at column 0 is "zero" gets one answer for
     the whole row.
   - [I] A 32-wide row evaluation (all 32 values of the row present at once) is needed to look at x+1. That fits
     "one tile line a clock" (3.2).
   - Far edges: an edge whose start passes 2^128 with a column step >= 2^127 behaves as if its constant were
     +-2^132.06 [M faredge]: the register is wider than the float range. GAP: which case keeps 2^127.
2. **Depth unit** (pvr_isp_depth.h; zblock, ztile, zmeas, zword):
   - Block float per polygon per tile: start = ((a x0 + b y0) + c) x 1/det truncated to 20 bits under the start's
     exponent; slopes cut to 26 bits under it; stepped in fixed point with at least 26 + 29 + 1 bits plus sign
     (reach >= 29 binades).
   - **An overflowing slope steps +-2^127 a pixel in a register whose sign is at 2^131, wrapping every 32 steps,
     counted (sa i + sb j) from the tile's first pixel.** [I] The depth register is an accumulator that adds the
     x-slope per column and the y-slope per row (a DDA), with a fixed width: 5 bits above the step in this regime.
     The stored word is a function of the register alone (kWrap, WrapWord).
   - Stored: 19-bit mantissa above zero; below zero 16 bits, magnitude rounded up.
   - [I] The compare reads the stored word as a signed integer with a negative's fraction inverted: an integer
     comparator, 32 lanes.
3. **TSP plane evaluator** (pvr_tsp_plane.h; uvspan, uvmeas):
   - Evaluated once per run on one grid per tile (22 bits under E). first = floor(C) + floor(A x0) + floor(B y),
     then + floor(A) per pixel; normalised (leading-one count + shift) before the 16-bit cut.
   - [I] Per plane lane: one accumulator stepped per pixel; per run: two truncating products (shared unit, 3.8).
   - **SupSample** steps half pixels (2n + hx steps of A/2), and a point half a line down adds B/2 to C before the
     cut. [G] Up to 4 samples a pixel through the same lanes: up to 4x the pixel-pipe time (D1: GAP).
4. **Divider**: a 512-entry reciprocal table and a 16x16 multiplier per perspective attribute: U, V, 4 colour, 4
   offset (PIPELINE_SHAPE.md [5]). Fill rate is 1 px/clk with all of them, so they are parallel lanes, not
   time-shared.
5. **Mip level**: per polygon K (setup); per pixel w cut to 8 bits, w x w cut to 8, K x w^2 cut to 8: two 8-bit
   multipliers and a leading-one search per pixel. DCalcCtrl 1 adds 5 clk to setup (it evaluates the planes at
   the first vertex: [G] a pass of 3 planes through the shared unit).
6. **Blend**: two 8x9-bit multipliers per channel (8 a pixel), 1 px/clk, a read-modify-write of the tile buffer.
7. **SpanGen** (refsw_tile.cpp): runs cut in raster order, one a clock (3.4). **SpanSort**: the 96-window drain
   (3.6).
8. **PT chunk counter** (refsw_lists.cpp PtChunkTake): `fill - (prevQuad ? 1 : 0) + culledLag + nv > size - 2`.
   [I] Two late-arriving corrections to an occupancy counter (3.3).
9. **offsKept** is set when a primitive with the offset bit is **shaded**, not when it is set up (3.12). [I] It
   is a register in the pixel stage, loaded per primitive as its runs enter shading. A copy in the setup store
   would give "set up last", which the console contradicts (a reader shaded before its tile's setter reads the
   tile before's).


## 5. The VideoLogic patents: structure hints [H]

US5596685 (filed 1994) and its continuation-in-part US5729672 (filed 1995), Martin Ashton, VideoLogic. "Ray
tracing ... infinite surfaces": the ISP of the PowerVR family.

- **Precalculation unit**: multiplier 46 forms A x X0, multiplier 50 B x Y0, adder 48 adds C: "the depth value
  for the first surface at the first pixel" of a block. That is the per-tile start (a x0 + b y0) + c the console
  computes per polygon per tile (section 4.2): **two multipliers and an adder**, matching the order of the sums
  the console has, (a x0 + b y0) + c.
- **Cell array**: "A total of M cells are cascaded together and typically M will equal 32"; "each cell works on
  a single pixel and adjacent cells work on adjacent pixels"; each cell holds A and the running depth and adds A
  for the next pixel ("the depth calculation between horizontally adjacent pixels only requires a single
  addition"). Each cell also has depth/tag registers and a comparator. **One tile line of 32 per clock** is the
  console's rasterizer rate [M 3.2].
- **Time**: cycles = pixels x surfaces ("100 pixels by 10 surfaces which equals 1,000 cycles"); per row "the
  processing time will be equal to the number of planes in or associated with that tile". The console's "+1 clk
  per line per triangle past 16 lines" is the same law, with a triangle's 3 edges and depth as one "plane"
  evaluated in parallel, and setup overlapped.
- **Load balancing**: "rows from tiles with a smaller number of planes contained within them are interleaved with
  rows from tiles with a large number of planes"; two adjacent object lists loaded, tile start registers
  "swapped between as lines from the two different tiles are processed". [H] Possibly related to how the
  console's cutting overlaps the next tile's ISP work (3.4), not shown.
- **Decoupling**: FIFO 60 decouples the cells' output; an N-stage buffer 84 feeds the post-processing (texture
  and shading) unit 80. The console has a run queue there (3.5).
- **Multi-chip**: N ISPs on different output lines of one tile (not the CLX2).
- Instruction words are "typically 96 bits", cached on chip. The patents give no clock rates.


## 6. polly2-rtl-lite: design hints [H] (an FPGA design, not the console)

polly2-rtl-lite (r6b, polly2-core/rtl) is a layer-peeling core that fits a DE10-nano. Its structure is not the
console's:

- RAS_LANES = 8 raster lanes (not 32);
- per-pixel tag + invW peeling with TI_COPIES = 4 tag/invW tile images between the ISP and the TSP (not a run
  queue);
- a 64-entry plane cache keyed by the full tag;
- one shared 64-bit DDR channel with a 7-client priority arbiter.

What carries over:
- **Measured design facts** about decoupling, from the memory notes:
  - spanner_v2 streams plane setups through a ring (RING_N 1024, WINDOW 512, run-ahead <= 223 over 59 dumps);
  - its span ring (2048 slots) was full in 39/59 scenes;
  - raster chaining (no per-triangle drain) and a pipelined 1 px/clk video-out (2.00 -> 1.00 clk/px) were large
    wins.

  Lesson for rtl/v1: the console's queues (run queue ~512, sorter 96, setup store ~16, pixel queue ~150-200) are
  what make its stages overlap, and they must be sized as measured, not larger.
- **Pitfalls** that will recur in a clocked rtl/v1:
  - same-cycle done-against-accept races at drains (spanner streaming);
  - a stage consuming an input several cycles after issue while the source re-latches it (isp_raster_line's `tl`
    at stage 3);
  - occupancy counters read as signed integers (span ring high-water at -2048).
- **Instrumentation**: `+occlog` per-clock unit occupancy traces and the occview viewer (polly2-core/tools/occview)
  are a good pattern for rtl/v1, to compare per-unit busy time against the console's measured pitches.
- **Texture cache**: polly2-lite had to flush its texture/VQ caches on every render for coherency, as the console
  does [I 3.9].


## 7. Proposed pipeline for rtl/v1 (inferred)

This is a structure in which every measured number of section 3 falls out of a mechanism. Every queue depth and
step count is either measured (cited) or a free parameter marked GAP to be fixed by section 9's probes.

```
 STARTRENDER --> [A] TILE SEQUENCER: region array entry fetch (6 words), tile token, flags
                     | (invalidate texture cache; scaler stream state persists)
                     v
 [B] ISP FRONT: object list walker (block fetch ~20-31 clk/list) -> vertex fetch -> SETUP microsequence on one
     24-bit softfloat MAC datapath: tri 16, culled 15, sprite 19, strip 19/15 alternating; per tile (edge and
     depth tile-starts are per tile). 1-deep hand-off register to [C].
                     v
 [C] RASTERIZER: one tile row a clock for the current triangle: 32 lanes x (3 edge accumulators + depth DDA)
     -> 32 depth comparators (integer order) -> depth (8e+19m) / tag / volume-bit row write. Overlaps [B] of the
     next triangle. Z clear + background fill at tile start. Passes: OP, PT chunks (occupancy counter with 1-prim
     lag), TR sorted (sort cache) / pre-sorted.
                     v (tag buffer: single? GAP)
 [D] CUTTER: per row a 31-bit boundary mask (tag, valid, volume); priority encoder -> 1 run/clk, raster order.
     Stalls when [E] is full. ISP end-of-render bit = last run of last tile accepted.
                     v
 [E] RUN QUEUE: FIFO, ~430-480 runs in all to the shading (GAP split), entry ~40 bits
     {tag[23:0], tile/pass marker, y[4:0], x[4:0], len-1[4:0], vol}
                     v
 [F] SPAN SORTER: 96-entry compacting window; head key = oldest entry's (tag & ~7 if offset sort); 96 comparators;
     drain matching entries oldest first; refill free slots from [E] at once; tile barrier. (bit 0 off: bypass)
                     v  per drain: primitive key
 [G] TSP SETUP: lookup in SET-UP STORE (~16 entries; ~12 free for look-ahead; pinned while referenced; replacement
     GAP). Miss: parameter fetch (~19 clk first time) + setup sequence: non-plane part (34-41 clk) + plane part on
     SHARED UNIT (~2 clk/plane: 5/7/11 planes; offset planes dropped when all used offset colours are 0)
     + DCalcCtrl 5. Totals 39/48/64 (PT 58).
                     v
 [H] RUN START on the SHARED UNIT (~4 products/clk, arbitration with [G]'s plane part): per plane
     floor(C)+floor(A x0)+floor(B y); pitch 3.9/4.2/6.3 (+~1 on a triangle change)
                     v
 [I] PIXEL QUEUE ~150-200 px (position relative to texture: GAP)
                     v
 [J] PIXEL PIPE 1 px/clk with stall: plane accumulators -> normalise -> recip table x16x16 per attribute ->
     tex address/mip (2x 8-bit mul) -> TEXTURE CACHE (4 x 16-bit words/clk, reuse of previous pixel's words;
     32-bit texel = 2 steps; YUV bilinear +1; miss -> VRAM 64-bit) -> decode -> filter -> combine/fog ->
     blend (8 x 8x9 mul) RMW -> PT alpha test. offsKept / tspAlphaStuck registers live here.
                     v
 [K] TILE COLOUR BUFFERS: 2 x 1024 x 32 bit, ping-pong. Swap = TSP starts next written tile. Secondary
     read port SHARED with [L] (no arbitration: race); secondary write INTERLOCKED on [L] busy.
                     v
 [L] WRITE-OUT: read 1 px/clk (32.66 clk/line) -> pack/dither -> scaler (column line state) -> clip ->
     strip buffer -> VRAM 32-bit/clk + ~10.4 clk/line overhead. TSP end-of-render bit at the last tile's end.
     Display reads preempt (~3 us/line).
```

### 7.1 How the measured numbers fall out

| measured | mechanism in the proposal |
|---|---|
| tile cost ~ max(ISP, TSP, write-out) | [E], [F], [G], [I] and the two buffers [K] decouple the stages; back-pressure only |
| ISP 16/tri, +1 a line past 16 | [B] 16-step microsequence, [C] 1 row/clk, a 1-deep hand-off: per triangle max(16, rows) |
| ISP's bit 14.6 tiles early, ~436 runs left | [D] blocked by a full [E] (+ [F]); the bit fires on the last push |
| cut 1 clk a run | [D] priority encoder |
| order: 96 window, primitive drains, tile barrier | [F] |
| 39/48/64 per seen triangle; larger of setup and runs | [G] sequential per drain, overlapped with [H]/[J] of earlier drains via the store |
| look-ahead ~11-12, 16 kept with sorter off | [G] store of 16 with ~4 pinned |
| setup costs 2 clk/plane on run-start-paced lines | [G] plane part and [H] share one unit |
| run pitch 3.9/4.2/6.3; 4.7/6/8 across triangles | [H] per-run sequence + coefficient reload on a triangle change |
| ~45-70 runs / 150-200 px of bursts hidden | [I] |
| 1.01 clk/px; +1 for 8888 palette, YUV bilinear, non-twiddled bilinear; 2.14 memory bound | [J] texture cache port shape and VRAM rate |
| SEC WRITE +1025, SEC READ damages the write-out | [K] interlock on write, shared read port |
| empty keep-Z collisions and hang | [K]/[L] handshake: a "tile done" while [L] is busy is lost |
| write-out 1045/1105/1357, clip | [L] read 1 px/clk vs 32-bit writes + line overhead |
| crowded lines (>12 triangles) | [F] sweeps x [G] store thrash |
| PT chunk carry by ISP lead | [C]'s PT pass of chunk n+1 reads the resolved state as of when it runs, against the TSP's progress on chunk n |
| sort-off early runs | [F] bypassed: [G]'s look-ahead and [H]'s queue let a later run start before an earlier one finishes (T5) |
| bumphang | [J] a credit leak (G) |
| scaler last-row bug | [L] filter output register enabled by the next line's arrival |

### 7.2 Free parameters (fix them with section 9)

| parameter | current value | evidence | probe |
|---|---|---|---|
| ISP setup step counts by primitive kind | 16 / 15 / 19 / 19-15 | [M] | T2 |
| rows stepped per triangle (thin triangles) | GAP | [M] anomaly | T2 |
| setup-raster hand-off depth | 1 (G) | "first 16 lines hidden" | T2 |
| list block fetch latency | ~20-31; ~30 serial a pointer on the stamp clock (3.1a) | [M] | T1 (done for empty lists) |
| fixed tile costs 335 / 142 / 55-90 split | GAP (3.1a: event times only; 55-90 cause not measured) | [M] totals | T1 rest (T1_SET 2) |
| tag buffer count, cut/raster overlap rule | GAP | [M] 3.4 | T4 |
| run queue depth and entry rules | ~430-480 total | [M] | T3 |
| sorter emit/fill rate, early drains | GAP | [M] | T5 |
| set-up store size, pinning, replacement | ~16, ~12 ahead | [M] | T6 |
| parameter fetch cost (first setup) | ~19 | [M] sort-off | T6 |
| shared unit products/clk, arbitration priority | ~4 (G) | [M] share | T7 |
| pixel queue depth, unit (px or runs), position | ~150-200 px | [M] | T7 |
| texture cache line/ways/size, miss latency | GAP | [M] 2.14, +2.25 | T8 |
| write-out per-line overhead, burst, bank effects | ~10.4 / line (I) | [M] totals | T9, T10 |
| write-out start latency after swap | GAP | | T10 |
| tile handshake details | GAP | [M] T flush | T11 |
| display / TA / refresh arbitration | ~3 us a line | [M] | T14 |


## 8. Open questions (consolidated)

1. The ISP's per-triangle microsequence and the thin-triangle row rule (3.2).
2. What 32 rows of 32x1 a tile serialise on (1736 a tile; 3.5).
3. How cutting overlaps the next tile's ISP work (3.4).
4. The split of the ~430-480 buffered runs; whether cut runs and tile markers take entries (3.5).
5. The sorter's early drains and its emit rate; the order with the sorter off (3.6).
6. The set-up store: size, pinning, replacement; why crowded lines cost up to 2x in the opaque pass only (3.7).
7. The run-start alternation with the count of runs on a line; the pixel queue's position (3.8).
8. Texture cache organisation; the first-tile cost; 8-texels-apart erratic timing (3.9).
9. Write-out: line overhead vs bursts/banks; why ~370 a tile is not overlapped at 16 bits; start latency (3.11).
10. Tile-buffer handshakes: the exact event loss behind empty keep-Z; secondary-read collision timing and its
    run-to-run jitter (3.10).
11. PT chunk carry against the ISP's lead (2.2, 3.3).
12. bumphang: what leaks, and whether it slows before it stops (3.12).
13. SPAN_SORT_CFG 0x100 / 0x10001 hang triggers (3.6). Each try costs a power cycle.
14. End-of-render bits: video against TSP (2.1).
15. Untimed: SupSample, trilinear and bump in OP/PT, two-volume PT, FPU_PERP_VAL triangles, the scaler, strip
    buffer, translucent sort with many layers, the YUV converter, the TA during a render, SDRAM/burst registers,
    a second console.
16. The fixed 335 clk of an empty tile and the 55-90 of a tile with seen polygons (3.1).


## 9. Console timing probes still needed (prioritized)

All in dreamcast-tests style: pvrtest2.h / pvrsetup.h pages; `bash run2.sh <test> hw=<ip>`; registers forced
with `<test>+<reg>=<value>`. Timing scenes go in timemeas behind a `TM_*` define, with the timemeas method:
one tile or the first n tiles in KallistiOS order, interrupts and display off, SB_ISTNRM polled with PRFC0, best
of 11 x 3 runs, twins. Races go in `<test>_races`.

Each entry: question -> scene -> readout -> what it fixes. Priority is for building a cycle-accurate rtl/v1: the
instruments first, then the stages in pipeline order, weighted by how much end-of-render time they carry.

**T1 (first): an absolute palette clock, for latencies.** `TM_STAMP`. **Partially done 2026-11-20** (3.1a):
variant a) and the list / entry / object / position scenes ran as t1stamp_clock with a FOG_COL_RAM stamp (the 565
palette stamp slows the TSP); results in 3.1a. Open: T1_SET 2 (55-90 against first-tile start-up), b)-e), and a
safer design first: the probe wedged the console twice (3.1a).
- Question: every latency the queues hide (STARTRENDER to the first pixel; region-array and list fetch
  latencies; tile k's last pixel to tile k+1's first; ISP-to-TSP delay per tile; setup latency of a drain;
  SEC WRITE wait start and end).
- Scene: as TM_ORDER, but the CPU loop writes PALETTE_RAM[0] = the elapsed PRFC0 count >> 1 (clk) instead of a
  counter. Use RGB565 palette entries (PAL_RAM_CTRL 1) so the pixel pipe runs at its normal 1.01 clk/px; the
  stamp is then time >> 2 in 16 bits (4-clk units, wraps at 2.6 ms). Use ARGB8888 entries (24 bits) where speed
  does not matter. Framebuffer 0888, decal, point, ONE/ZERO, so the stored RGB is the stamp exactly (565 widened by
  bit replication: take the top 5/6/5 bits).
- Variants:
  - a) background only, 1 / 2 / 16 tiles;
  - b) T only stamp-textured among ordinary polygons (only the probe pixels read the palette, so the rest of the
    scene is not slowed);
  - c) each of order scenes 0-24;
  - d) accbuf's SEC WRITE tiles;
  - e) a tile after k dummy entries.
- Readout: framebuffer pixels = time each was shaded (+- the CPU write period, ~12 clk, plus a constant read-to-
  shade delay, calibrated by a single-pixel scene against the TSP's bit).
- Fixes: section 7.2's latencies; tile-start / tile-end events; the 335 / 142 / 55-90 split; whether pixels of a
  primitive start before its setup ends.

**T2: ISP setup microsequence and the rows rule.** `TM_ISPRAST`.
- Scene: the timemeas ISP method (N = 64, 128, 256 objects behind the background, compare GREATER). Families:
  - right triangles of height h = 1..32 and width w = 1, 2, 4, 8, 16, 32 in all four orientations;
  - slivers whose corners span rows they cover nowhere (row range against covered rows);
  - triangles starting at row 8 / 16 / 24;
  - triangles clipped by the tile at x (covering columns 0-3 only), and in a 4-tile render triangles spanning
    tiles (rows per tile);
  - kinds: strips of 1..8 (odd/even), triangle arrays, separate headers per triangle, sprites, culled by winding
    / by FPU_CULL_VAL (CullMode 1, 2, 3), degenerate (3 equal corners), FPU_PERP_VAL triangles (TODO D4: register
    1/128, 1.0, 2^20), NaN / inf corners, modifier volume triangles (inclusion, exclusion, the closing triangle),
    two-volume polygons, the shadow bit.
- Readout: TSP's bit differences; slopes per object.
- Fixes: [B] step counts per kind; [C] row rule (the 1-wide quad's 25 rows); the hand-off depth (does "16 lines
  hidden" hold for 2, 3 consecutive tall triangles?).

**T3: run queue depth and entry rules; the 32-rows anomaly.** `TM_ISPQ2`.
- Scene: 64 tiles at 565 (TSP-bound), ispq's method.
  - Background tiles with a nearer polygon splitting every line's run into 2, 3 or 4 pieces (do cut runs count
    once or per piece?).
  - Lines cut by volume edges.
  - Run lengths 1..32 at a fixed count of runs a tile (separate run-counted from pixel-counted buffering:
    runs_left = Q + P/len).
  - The same with SPAN_SORT_CFG 0x000 (does the 96 window count?).
  - Keep-Z tiles with no runs between (do tile markers take entries?).
- Rows: 32 primitives of 32x1, 16 of 32x2, 8 of 32x4 (transition), and with the ISP cost per primitive changed
  (triangles 16, sprites 19, strips 17) against the TSP cost (untextured, 565, offset, DCalcCtrl): fit pace =
  a ISP + b TSP. Also stamp-clock the rows (T1) to see what waits.
- Fixes: [E] depth and entry semantics; the per-primitive coupling in 3.5.

**T4: cut / next-tile overlap.** `TM_CUT2`.
- Scene: tile A with R = 128 / 256 extra runs; tile B after it, with: (i) W never-passing 1x1 sprites (setup and
  depth reads, no tag writes); (ii) W passing sprites covered later (tag writes); (iii) keep Z with no
  background; (iv) background only; W = 0..64 in steps of 4.
- Readout: the ISP's bit (ALWAYS minus NEVER twins).
- Fixes: tag buffer count and the overlap rule (row-level hand-off? clear waits? setup proceeds?).

**T5: sorter rates, early drains, sort-off order.** `TM_ORDER` + T1 stamps.
- Scenes: order scenes 11, 18, 20, 21 (early drains) and TM_SORTOFF scenes 32-42, stamped absolutely.
- Readout: each drain's start time against when its runs entered and when the drain before ended. A sorter-bound
  scene (one primitive, one-pixel runs, untextured) gives the sorter's own emit rate.
- Fixes: [F] rates; whether a drain can start while the previous drain's runs are still in [G]/[H] (early
  drains); the clocked mechanism of sort-off early runs.

**T6: the set-up store.** `TM_SETUPK2`.
- Scene: SPAN_SORT_CFG 0x000 (never 0x100 or 0x10001: they hang until power-off), so that the order is raster.
  Lines of one-pixel runs whose primitive sequence is designed against replacement policies:
  - period-P cycles (P = 8..20);
  - A, x1..xk, A patterns with reuse distance k = 1..20;
  - sequences that separate LRU / FIFO / random / pseudo-LRU / most-recently-filled (scene 13's "5 of 17 stay"
    is a known case);
  - with the sorter on: ahead2 with 0, 1, 2, 3 primitives kept busy (pinning).
- Readout: clk a line (hit ~12, miss ~44, first ~63).
- Fixes: [G] size, pinning, replacement, fetch cost; the crowded-lines curve (3.7).

**T7: shared unit and pixel queue.** `TM_SPAN2`.
- Shared unit: share-style lines in every format: untextured flat/Gouraud, textured, 16-bit UV, offset (0 and not
  0), two-volume, bump, SupSample. Setups injected per line.
- Pixel queue: spanahead bursts after lines of 1 / 2 / 4 / 8 / 32-pixel runs and after lines slowed in different
  ways (8 texels apart = texture-bound, 8888 palette = pixel-path-bound, SEC WRITE wait = buffer-bound): which
  slowness the queue hides.
- Also lineshare's alternation with M = 1..16.
- Fixes: [H] products/clk and arbitration; [I] depth, unit and position.

**T8: texture cache.** `TM_TEXC`.
- Scene: 64 tiles, one 565 point-sampled sprite each, texture coordinates chosen so that pixel i reads 64-bit word
  f(i). Patterns:
  - K distinct words cycling (K = 1..256);
  - strides S = 8, 16, 32, 64, 128, 256 B, 2 KB, 4 KB, 8 KB (line size: where the cost steps; associativity:
    aliasing at power-of-two strides; capacity: the K knee);
  - one isolated miss in a run of hits (miss latency);
  - bilinear versions;
  - the same texture rendered twice in one region array against two renders (flush at STARTRENDER?);
  - VQ code book vs index streams.
- Readout: clk/px.
- Fixes: the cache in [J] and the VRAM read latency (64-bit area).

**T9: write-out engine.** `TM_WO`.
- Scene: one tile and 64 tiles; every packmode; FB_X_CLIP leaving 1..32 px a line at 32 bpp and 16 bpp (the
  bytes-per-line threshold, overhead per line); FB_W_LINESTRIDE 640 against 32 (contiguous); FB_W_SOF1 in half 0
  against half 1 (0x000000 / 0x400000), with the parameters on the same or the other half; FB_BURSTCTRL wr_burst
  values (pictures compared too).
- Readout: TSP's bit.
- Fixes: [L]'s per-line overhead and bank effects, and whether framebuffer and parameter reads contend (pfetch's
  "VRAM traffic costs nothing" was with them on different halves).

**T10: a write-out clock through the secondary-buffer collision.** `accbuf_wo_races`.
- Scene: tile k ordinary at 0888 with every pixel unique (x, y coded). Tile k+1 holds one SrcSelect (SEC COPY)
  pixel or a 1x4 column, delayed by n unseen quads (n = 0..48, ~34 clk each).
- Readout: tile k's framebuffer cell. The damaged pixels show where the write-out was when the read happened, and
  what it read (buffer-2 contents at the TSP's address).
- 3 runs each, for the jitter.
- Fixes: [L] start latency after the swap, its rate per pixel and per line, and the [K] shared-port mechanism.

**T11: tile handshake.** Refine accbuf "T flush": n in steps of 1 around 30-40, 50-60, 56-100 at 565 and 0888;
plus T1 stamps on the tiles around an empty keep-Z tile (when the extra ~2390 clk are spent). Fixes: the lost
event in [K]/[L].

**T12: PT chunk carry against the ISP's lead.** `ptchunkcarry2_races`.
- Scene: ptchunkcarry_races's cells (k = 6, 7 fillers), each preceded in its own tile by m unseen quads
  (m = 0..40) or in the tile before (to set how far the ISP leads), plus T1 stamps.
- Readout: carry / no carry per cell.
- Fixes: what event the chunk-2 pass races against (the TSP finishing chunk 1's pass? its resolve write-back?).

**T13: passes.** `TM_PASS`.
- Per-pass costs: a PT pass that finds nothing (~300), PT chunks 1..4 a tile with empty and full passes,
  translucent sorted layers 1..64 at ISP_FEED_CFG sort cache sizes 512..32 (D8: does overflow cost time?),
  pre-sorted against sorted, the PT volume pass.
- Fixes: [C]'s pass sequencing, the sort cache's role in time.

**T14: VRAM contention.** `TM_VRAM`.
- Scene: timemeas scenes (texture-bound, write-out-bound, list-bound) with:
  - the display on at each FB_R_CTRL depth (stall a line; its correlation with SPG_STATUS);
  - the TA fed by DMA during the render (TA input after STARTRENDER: TA cost and render cost);
  - SDRAM_REFRESH, SDRAM_ARB_CFG swept (TODO A5, D7; check the pictures);
  - CPU single-word VRAM reads during a render. **Risk**: bulk accesses hang the console; keep to a few words,
    with a watchdog.
- Fixes: the arbiter model.

**T15: end-of-render bits.** Poll each bit in its own tight loop (three runs, one bit each), one tile and 64
tiles, every packmode, written out or not, scaler 0x400 / 0x401, strip buffer. Fixes: when bits 0 / 1 / 2 fire
relative to the write-out's last word (rendertimes: video 80-96 clk before the TSP's bit; timemeas comment says
after).

**T16: untimed features.** timemeas formats extended:
- SupSample (TODO D1): per pixel and per run, point / bilinear / mip / fog / offset;
- trilinear (two passes);
- bump in OP/PT;
- two-volume PT inside / outside;
- 16-bit UV;
- FPU_PERP_VAL triangles (D4);
- the YUV converter's throughput (D5, TA side).

Fixes: [J] lanes (is SupSample 4 samples through 1 lane = 4 clk/px?).

**T17: whole frames and hot tiles (TODO D6, C11).** pvr-renderer over all 786 polly2-data dumps with the display
off (as timemeas): STARTRENDER to each bit; then for the slowest tiles, one-entry region arrays per tile. The
busy dumps (garou_intro, garou_title, gunbird2_title, td6_menu) per tile. Fixes: the frame-level acceptance
targets (section 10).

**T18: bumphang's counter.** Time per tile of non-twiddled bilinear bump quads before the stop (does each leak
slow the next?), interleaved with other bilinear textures, with point-sampled bump maps between, a TA-only
SOFTRESET (bit 0) against a core reset (bit 1), and 1 / 2 triangles a quad. Fixes: what the 16 / 8 count is.

(The two SPAN_SORT_CFG hangs cost a power cycle each and need the user present. They are listed in TODO A1 and
left out here.)


## 10. Acceptance: what the clocked rtl/v1 must reproduce

1. **timemeas** (pvr-tests/timemeas/tables.txt sections 1-30, REPORT.md tables): every per-object, per-run,
   per-pixel and per-tile number. Compare the model's STARTRENDER-to-bit times scene by scene; the model has no poll
   loop, so compare the minimum against the console's minimum (+- the 14-clk poll quantum).
2. **ispq / rows / pfetch / cut**: the ISP's bit leads and paces.
3. **order**: order.py's out-of-order counts at the 96 window (6 / 20 in runs 38 / 39, the residue the early
   drains); the clocked model should also produce the early drains.
4. **spansortcfg** sort-off orders (timemeas_spansort0_order.log, sortoff logs): exact, once T5 explains them.
5. **Races**: accbuf_races, blendpos_races (statistically: damage start 470-804), keepz_races,
   ptchunkrun_races, ptchunkcarry_races: the deterministic cells exactly.
6. **accbuf "T" lines**: T end, T stall, T flush thresholds.
7. **rendertimes.txt** (and T17's display-off version): whole frames.
8. **Hangs**: bumphang's tile of stop and carry-over; two empty keep-Z tiles; SCALER_CTL change.


## 11. The timing harness (MT0, 2026-11-26): K, VR_ROW and the starting table

PLAN MT0; `make timing-harness`, `timing-harness-mutants`, `timing-fit`, `timing-report` (tb/mk/timing.mk,
tools/timing/). The timed scenes are dreamcast-tests pvr-tests/timemeas `main.c` built for the PC with `TM_EMIT`
(`make -C pvr-tests/timemeas emit`, dreamcast-tests `cab1e28`; PLAN 5 D7 option (a)): the console run's command stream,
each measured render preceded by `echo T <what> a b c d`. p2-offline replays it with the timing tap (`P2_TIMING=1`:
`p2: timing ...`, rtl/v1/p2_core.sv); `tools/timing/tm_log.py` writes the console's `T ... W ...` lines from the RTL's
clocks (counts = 2 x (clocks + K)); `tools/timing/gate_timing.py` compares with the least of
fit/timemeas_logs/timemeas_run*.log (analyze.py's combination). One render a scene (`TM_REPS` 1: the RTL is
deterministic; a scene's renders always run in one process, and P2_RENDERS skips the others, so an item's result does not
depend on where the stream is cut: the gate's scenes give the same clocks alone and inside the whole stream).

### 11.1 The timing configuration (tb/timing/k.txt), fitted once (PLAN 0 rule 6)

| value | fitted on | how | result |
|---|---|---|---|
| `VR_ROW` (the VRAM model's row change, `P2_VR_ROW`; ARCHITECTURE §3.2.1, §6) | `clip 0` against `clip 4`: the empty 0888 tile written out against the same tile with FB_X_CLIP leaving nothing, i.e. the write-out's per-line excess over the reader: console 311 clk | the least \|rtl - console\| over VR_ROW 4 .. 16 (make timing-fit: 127, 159, ..., 287, **319**, 351, ...) | **10** (error +8) |
| `K` (STARTRENDER to the core's clock 0 plus the event to the CPU) | `bgonly 0 0 0 0`, the empty 0888 tile (five empty lists, the background): console 5997 counts = 2998.5 clk (the least of the archived runs; REPORT's 2998-3005, PLAN's "3005") | K = round(2998.5 - 2673) - 7 (Python's round, half to even: 326), the reading's lateness taken as the middle of the poll's 0 .. 14 | **319** |

**MT1 (12.3):** K re-fitted on the same tile to **269** (the RTL's 2723 after the list-head scans), VR_ROW 10 again.

`VR_ROW` 10 is the timing runs' value only; the functional gates keep the model's 2 (their VRAM timing is swept anyway,
VR_LAT 1 / 4 / 8 / 16 and +vramvary). With it the RTL's write-out of a single tile takes 1340 / 1084 / 1022 clk at 0888 /
888 / 565 (console 1355 / 1105 / 1045, tim 3.11), after two MT0 changes in p2_wout_put (ARCHITECTURE §3.10 As built
(MT0): the 888 pixel across a word boundary in one clock; a 16-word write FIFO between the pixel side and C5).

### 11.2 The MT0 gate

| check (tb/timing/gate.txt) | console | RTL + K | residual / difference | |
|---|---|---|---|---|
| abs tsp bgonly 0 0 0 0 (the fit scene) | 2998.5 | 2673 + 319 | 6.5 (0 .. 14) | PASS |
| abs tsp wout 1 1 0 0 (565) | 2686.5 | 2356 + 319 | 11.5 | PASS |
| abs tsp wout 4 1 0 0 (888) | 2745.5 | 2417 + 319 | 9.5 | PASS |
| slope isp, cut k 0 - 3 (64 .. 384 more runs) | 1.004 clk a run | 1.000 | within 0.1 | PASS |
| diff isp cut k 0 .. 5 (seen against not seen) | 61 / 126 / 252 / 383 / 127 / 126 | 64 / 128 / 256 / 384 / 128 / 128 | within 5 | PASS |

Reported, not gated: cut k 6, 7 (a line of 32 one-pixel runs, 4 / 8 lines): console 126 / 252, RTL 134 / 258 (MT2's cut
tables); cut's TSP differences (console 170 / 1170 for k 0 / 3 against the RTL's 0 / 496: the TSP side of small runs,
MT5 / MT6). The mutant gate: the cutter +1 clk a run fails every cut check (slope 2.000, k 0: 128 against 61); the 888
pixel in two clocks and a 2-word write FIFO fail the wout checks.

### 11.3 The starting table (make timing-report, 2026-11-26; build/timing/report/table.txt)

6,381 scenes of the variants all, cut (order, setupk, sortoff: the palette clock, read by order.py, not in the T table);
44 have no console number (scenes added to main.c after the last full console run). The TSP's residual console - (rtl +
K), per kind: below 0 (the RTL slower) / in 0 .. 14 / above 14 (the RTL faster):

| result | scenes |
|---|---|
| in 0 .. 14 | 88 |
| RTL slower (residual < 0) | 5,601 |
| RTL faster (residual > 14) | 648 |

What stands out (the work list of MT1-MT7, with the units the PLAN gives them):
- **The front end before the first pixel** (MT1, T1): the RTL's first background pixel at 248 clk + K against the
  console's 545; the ISP's bit residual is -375 on every one-tile scene (RTL ISP bit 403 + 319 against 346.5): K, fitted
  on the TSP's bit, absorbs a front end that is ~300 clk short and a TSP side that is long elsewhere. The ISP's bit of the
  empty tile without list pointers: RTL 102 (console 208.5); each empty list pointer +31 (console 28-31): the per-pointer
  cost is right, the start is not.
- **Entries in front** (MT7): bgonly with 1 / 2 / 4 dummy entries -78 / -32 / -31; zk 1 (keep Z, five empty lists) -261.
- **Many tiles** (MT7, T9): `tiles 0 n` pitch 1474 clk a 0888 tile against 1358 (n = 32 .. 64: -2414 / -5855): with one
  open row a half the model thrashes between the write-out and the region array, both in half 0 (no SDRAM banks). The
  64-tile textured scenes (share, span*, lineshare*, rows, pfetch, vol2pitch: medians -55,000 to -100,000; spantex2
  -476,000) are 25 % too slow at VR_ROW 2 already (share 2 0 8 0: console 146,105, RTL 182,358 at VR_ROW 2, 238,250 at
  10): texture and parameter traffic against the write-out in the one-row model, and the TSP's per-run costs.
- **Per object** (MT1): the isp scenes, e.g. isp 1 1 0 64 / 256: residual -441 / -1167 (the per-object ISP costs grow with N).
- **TSP setup and runs** (MT4-MT6): tsp / tspH medians -1234 / -355; dcalc -1120; allf -1101; layerfmt -797.
- **Modifier volumes** (MT1): mv / mvb / mvp medians -430 .. -665, mvtr / mvtrv / mvpshape +50 .. +120 (the RTL faster).
- The palette clock end to end: 25 order scenes, every pixel given a value (order.py --fit runs on the RTL's log); the
  RTL's palette 8 bpp shades at ~1 clk a pixel against the console's ~2 (tim 3.1a: "the palette stamp slows the core").

### 11.4 The races lists (PLAN 1.5, 5 D5)

- `tb/timing/races_variable.txt` (tools/timing/races_var.py): 40 of accbuf's 128 timing lines vary by more than a poll
  quantum over fit/accbuf_logs runs 1-6, judged on each line's least (T end: min of t1 t2; T stall: t[0], the least of
  nine; T flush: its best of three): 24 of the 40 end lines, 10 of the 16 stall lines, 6 of the 72 flush lines (runs 3-6
  only; flush 0 0 0 / 40 / 96, 0 1 0 / 16, 2 0 48), by 29-89 counts. MT8's flush thresholds skip those six. The key is
  every number between the kind and "W" (flush has three: v fb n; round 1 of MT0 parsed two and dropped all 72 flush
  lines, and took t1 rather than the least for end, listing 41 of 56). No multi-run picture archive exists, so the picture cells
  are those the tests' descriptions call run-variable: accbuf_races pages 0 / 1 A-D, page 3 from cell 10, page 4 (101
  regions), and every blendpos_races region (1,536: the blendpos statistic, MT8).
- `tb/timing/races_expected.txt` (tools/timing/races_check.py --write, from the RTL's run under VR_ROW 10): 1,690
  deterministic cells the RTL misses: T11 7 (accbuf_races page 0 / 1 H and page 2, keepz_races cell 11), T12 1,683
  (ptchunkcarry_races 1,128, ptchunkrun_races 555): the RTL gives refsw3's picture there (accbuf 87 / 163, keepz 19 / 20,
  blendpos 1,469 / 1,536 regions equal to the console, as refsw3). Every other deterministic cell equals the console's
  (5,492 of 7,319 cells equal). docs/probes.txt has every probe's status.

## 12. MT1: the ISP's timing (2026-12-03)

PLAN MT1; `make timing T=isp` (tb/timing/gate.txt group `isp`), `make timing-fit T=isp` (MV_GAP), `make timing-mutants
T=isp` (tb/timing/mutants_isp.txt). Read with `+isptrace` (conventions 7.5): per object the accept into the setup, its
program's end, the hand-off and the raster's last row, and every C1 / C2 word, on the timing tap's clock.

### 12.1 What MT0's RTL did, and why

| object (tables.txt 3) | console | MT0 RTL | cause (from +isptrace) |
|---|---|---|---|
| triangle (arrays of 16) | 15.95 | 16.0 | the setup program (16) |
| quad = strip of two | 34.0 | 37.7 | the fetch: 8 reads outstanding against ~20 clk a read (VR_LAT 8, the row change between the object list and the parameters, both in half 1), and the walker's per-word refill changing the row twice an object |
| strip of three (a strip of two + a one-triangle array) | 53.0 | 70.6 | the same, worse: two objects |
| sprite 8x8 | 18.9 | 19.3 | QUAD 18 + the fetch |
| culled triangle | 15.05-15.1 | 15.16 | 15 + the fetch |
| list pointers OP / OM / TR / TM / PT | 28 / 28 / 31 / 25 / 28 | 31 / 31 / 34 / 0 / 5 | TR_MOD walked only in a translucent pass; the PT and TR walks after SHADE(OPAQUE), in the TSP's start; the END null item (~10 clk at the TSP's end) |
| each further volume (mvn) | 64.1-65.8 (pooled 64.6) | 64 | 32 rows a triangle, no clock for the closing one |

### 12.2 The mechanisms (ARCHITECTURE 3.4.1-3.4.5 As built (MT1))

1. **The walker reads a block** (`OLW_BURST` 8 = `OLW_AHEAD`): the read-ahead is refilled as 8 consecutive words once
   every word before is consumed [M 3.1a: "one list-block fetch each"]; the row changes once a block, not twice an object.
2. **16 parameter reads outstanding** (`PF_OUT` 16, `p2_mem` `RSP_N` 16) [M pfetch: "4 or 8 more words a primitive add ~0
   clk"]. With 1 and 2 an object costs what the setup and the raster take.
3. **The setup's input port** [G, T2]: three corners a clock in the vertex buffer's order; a quad's fourth corner in a
   second clock (sprite 18 + 1 = **19**); a strip's odd triangle, its first two corners swapped, one corner a clock (16 + 2:
   the strip of two **34**). M4's program lengths unchanged (`ISP_NM` 3, `ISP_NA` 3, `L_MUL` 1, `L_ADD` 2, `L_RCP` 2:
   TRI 16, QUAD 18, culled 15), i.e. the PLAN's "fit" of them is a check: 16 and, with the port, 19.
4. **`MV_GAP` = 1**: one clock after a closing triangle's last row (fitted, 12.3).
5. **The list heads before SHADE(OPAQUE)** [M 3.1a: each pointer delays the ISP's bit and the first pixel alike,
   serially]: ctl scans the translucent, translucent modifier and punch-through heads (ObjectListHasPrimitive, one VRAM
   read latency each); a list scanned empty is not read again; SHADE(OPAQUE) carries `last` when neither the
   punch-through nor the translucent list holds a primitive (no later pass can cut a run), so no END null item.

The strips are then 16, 34, 50, 68, 84, 102 against 16, 34, 53, 68, 87, 102: the TA writes a strip of k as strips of two
and, for odd k, one single-triangle array, and the console's lone array triangle after a strip pair costs **19** where
the RTL's costs 16 (in an array of 16 both cost 16). A per-object turnaround (fetch or hand-off) of ~19 would explain
it; T2. Reported.

### 12.3 The fits (PLAN 0 rule 6)

| value | fitted on | result |
|---|---|---|
| `MV_GAP` (p2_isp_raster) | mvn 0 2 1 0 - mvn 0 1 1 0, the second 2-triangle volume, inside: console 65 | MV_GAP 0 / 1 / 2 / 3 give 64 / 65 / 66 / 67: **1** (make timing-fit T=isp, which fails unless the RTL's value is the fit's) |
| `K` (re-fitted, PLAN 1.5: the fit scene's clocks changed) | bgonly 0 0 0 0: 2998.5 against the RTL's 2723 (MT0 2673: the two scans) | K = round(2998.5 - 2723) - 7 = **269** (MT0 319); VR_ROW 10 again (clip 0 - clip 4: 319 against 311). tb/timing/k.txt |
| `ISP_NM`, `ISP_NA`, `L_*` | the triangle 16, the culled 15, the sprite 19 | M4's values kept (checked); the sprite's 19 is the port's |

### 12.4 The MT1 gate (make timing T=isp)

71 checks PASS, 47 reported (build/gate/timing-isp/summary.txt). The per-object slopes, console against RTL (clk an
object, TSP's bit; the culled by the ISP's bit):

| object | behind / never / pass (console) | RTL |
|---|---|---|
| triangle 8x8, half-pixel triangle | 15.92-15.98 | 16.00 |
| quad 8x8 (strip of two), textured, offset, 1x1, 32x1 | 33.95-34.04 | 34.00 |
| quad 32x32 | 63.99-64.02 | 64.00 |
| sprite 8x8, 1x1 | 18.91-18.95 | 19.00 |
| sprite 32x32 | 31.99-32.05 | 32.00 |
| quad 32 wide by height 1..16 / 17 / 20 / 24 / 28 / 32 (one entry in front) | 33.96-34.04 / 35.97 / 42.01 / 49.97 / 57.98 / 64.05 | 34 / 36 / 42 / 50 / 58 / 64 |
| quad 1 wide, 1..16 lines | 33.92-34.04 | 34.00 |
| culled by winding / as small (prim 4 / 6, ISP's bit) | 15.09 / 15.06 | 15.00 |
| textured quad, offset quad (prim 2 / 3) | 34.00 / 33.97 | 34.00 |
| volumes: the 7-volume difference, four repeats (mean) / the 2-volume | 449 464 451 449 (453.25) / 131 126 125 127 (127.25) | 455 / 130 |
| list pointers (single differences) | 28 / 28 / 31 / 25 / 28 | 31 / 31 / 29 / 29 / 29 |

Reported, not gated:
- strips (T2): 16 / 34 / 53 / 68 / 87 / 102 against 16 / 34 / 50 / 68 / 84 / 102 (12.2);
- with one entry in front: sprites 18.81 / 18.73 and the control triangle 15.87 (ISP's bit) against 19 / 16; the same
  objects alone measure 18.91-18.95 and 15.93-15.98 (the ISP beside the TSP's busy front entry: MT2);
- thin quads (1 wide, 17 .. 32 lines; behind / never / pass 8): 34 / 34 / 39 / 45 / 50 against the RTL's 36 / 42 / 50 /
  58 / 64 (T2's rows rule);
- the first objects (T1): residual console - (rtl + K) +21 .. +35 for 1-2 objects, -110 .. -127 from 32 objects on
  (triangles, quads, sprites): the console hides ~120 clk of the ISP's work beside the tile's fixed part, in steps (between
  16 and 32 triangles or sprites, by 8 quads), not as a gradual overlap; the abs criterion is therefore not gated on
  object scenes (PLAN MT1: "first objects ... reported until a probe");
- the first volume (mvn 0 1 - bgonly: 145 against 110), a one-triangle volume (98 against 78);
- the ISP's bit on the reference tile: residual -330 (MT0 -375; `ev_isp` waits for ctl to finish the last entry,
  ARCHITECTURE 3.4.1 As built (MT1)).

### 12.5 The starting table after MT1 (make timing-report)

6,381 scenes (the same variants as 11.3; 44 without a console number), K 269. The TSP's residual console - (rtl + K):

| result | MT0 (K 319) | MT1 (K 269) |
|---|---|---|
| in 0 .. 14 | 88 | **130** |
| RTL slower (residual < 0) | 5,601 | 5,352 |
| RTL faster (residual > 14) | 648 | 855 |

Per kind, the ones MT1 moved (below 0 / in 0..14 / above 14, the median residual; build/timing/report/table.txt):

| kind | MT0 | MT1 |
|---|---|---|
| lists | 5 / 1 / 0, -32.5 | 0 / 5 / 1, +11.5 |
| strip | 12 / 0 / 0, -1161.5 | 10 / 0 / 2, -203.5 |
| isp | 64 / 0 / 0, -453.5 | 64 / 0 / 0, -208.5 (the first objects' overlap, T1; one entry in front) |
| prim | 14 / 0 / 0, -243.5 | 14 / 0 / 0, -196.5 |
| behind / never / pass | 142/17/23, 88/15/1, 91/5/8 (-104.5, -147.5, -143.5) | 135/19/28, 85/13/6, 86/8/10 (-88.5, -120.5, -123.5) |
| mvp / mvshape / mv / mvb | -429.5 / -106.5 / -614.5 / -665.5 | -94.5 / -9.0 / -445.5 / -490.5 |
| zk / start / tiles | -47.5 / -77.5 / -77.5 | -1.5 / -19.5 / -19.5 |
| tsp | 367 / 3 / 12, -1234.5 | 359 / 0 / 23, -823.5 |
| wout | 14 / 13 / 1, +4.5 | 0 / 15 / 13, +12.5 (the other formats and 8-tile scenes against the new K: MT7) |

The 64-tile textured scenes (share, span*, lineshare*, rows, pfetch, vol2pitch, spantex*, ahead2) are as at MT0 (medians
-60,000 .. -470,000: MT7, T9). The races lists (11.4) are unchanged: every expected miss still a miss, 5,492 of 7,319 cells
equal to the console (make timing-report's races step); races_variable.txt and races_expected.txt stand.

**The frame gates' VRAM-race list** (tb/frames/races_expected.txt, PLAN 5 D13): MT1's timing made texctl_bank+0e4=900's
race renders equal to refsw3 (r0, r1: 64 / 48 words before; r13: 80) in every configuration, rewritten from the accepted
runs (races_expected.py --write); the hazard-off mutant (tb/frames/mutants.txt) is caught through that list since (its
race renders leave it), tools/gate/frames_probe.sh `races`.


## 13. MT2: the cutter, the run queue, the ISP's lead (2026-12-05)

PLAN MT2; `make timing T=ispq` (tb/timing/gate.txt group `ispq`), `make timing-fit T=ispq` (RUNQ_N, PXQ_PIX), `make
timing-mutants T=ispq` (tb/timing/mutants_ispq.txt). Read with `+occlog`, `+isptrace` and the timing tap's at-ISP
snapshot (`lsort lrst lpxq lpx` with `runs` and `qisp`: where the runs still to shade sit when the ISP ends; rtl/v1/p2_core.sv).
The runs left are analyze.py's table 27 on both sides: lead = TSP's bit - ISP's bit at 64 tiles, pace = (TSP 64 - TSP 32)
/ 32, runs left = (lead - the last write-out) / pace x runs a tile (the write-out 1357 at 0888, 1045 at 565).

### 13.1 What MT1's RTL did, and why

| ispq row (0888 unless said) | console: lead / pace / runs left | MT1 RTL | cause |
|---|---|---|---|
| background | 19986 / 1366 / 436 | 2304 / 1479 / 21 | the region array's reads (C0, half 0) behind the write-out (C5, half 0, first in MT1's fixed order): at 0888 the write-out takes its half nearly every clock (a word a clock and a 10-clock row change a line), the sequencer got an entry in two tiles' write-outs (+isptrace: entries 2714 clk apart while a tile is written out, 378 while none is), and the ISP led by 1.6 tiles |
| background, 565 | 15250 / 1041 / 437 | 15032 / 1077 / 416 | the same, milder: a 565 tile's write-out leaves its half free half the time |
| one sprite; 2 / 4 sprite rows; 2 / 4 columns | 19916 .. 6288 | 3511 .. 3262 | as the background |
| any row, the ISP's bit | | the last run + ~155 clk | ev_isp waited for p2_isp_ctl to finish the last entry (MT1): the entry's punch-through pointer is to an empty list, and its punch-through phase (PT_INIT, PT_FINAL, the PT_MOD walk of the opaque modifier list behind the row barrier, an empty PT_MV SHADE) ran after the opaque shade's last run (the list pointers by the ISP's bit: 31 / 31 / 40 / 29 / **173** against the console's 27 / 29 / 28 / 27 / 28) |

### 13.2 The mechanisms (ARCHITECTURE 3.2, 3.5, 3.7.6 As built (MT2))

1. **The arbiter takes the region array's reads first** (`p2_mem`: C0 > C5 > C4 > C3 > C2 > C1) [G T14; M ispq: the ISP
   leads by 14.6 tiles of background at 0888 as at 565, so the write-out does not hold the sequencer's few reads, 5 or 6
   words a tile]. The other clients keep MT1's order (nothing measured moves them).
2. **The ISP's bit is the last run accepted**: `ev_isp` = the last entry's eoe item accepted by the run queue (ARCHITECTURE
   3.4.8 [I], 1.3), whatever ctl still runs of that entry. The render's end still waits for ctl: `ev_tsp` / `ev_vid` (p2_tbuf_ctl's)
   are held while p2_isp_ctl is busy (MT1's first try without the wait let the next STARTRENDER find ctl busy, 22 frames
   items); in every timed scene the TSP ends long after ctl, so no TSP clock moves (bgonly's 2723, so K stays 269:
   PLAN 1.5's rule needs no re-fit). The list pointers by the ISP's bit become 31 / 31 / 29 / 29 / 29 (gated, 13.4).
3. **The queues' sizes, fitted** (13.3): the run queue `RUNQ_N` 305 places (p2_pkg `P2_RUNQ_N`; 300 [G] before) and the
   pixel queue's credits `PXQ_PIX` 192 pixels (256 [I] before); `PXQ_RUNS` 48 (round 2: fitted, a tie over 24 .. 128). At the ISP's end on the background
   (the at-ISP snapshot, ispq 0 64) 441 runs are still to shade: the run queue 304 of 305, the sorter 97 (its window and
   the item it hands on), the store's SRQ and setup 34, the pixel queue 5 runs and P0 one (192 / 32 = 6 runs of credits);
   analyze.py's arithmetic on the clocks gives 434 (the RTL's last tile is shorter than its 1357, MT7). At 8 pixels a run
   (ispq 4): 304 / 97 / 34 and 23 + 1 in the pixel queue (192 / 8 = 24).

The cutter needed no change: one run a clock (a row read, 31 neighbour compares, a priority encoder; ARCHITECTURE 3.4.8),
every cut placement within 5 now that MT1's list-head scans and the setup's input port moved the twins (cut k 6, 7: 124 /
248 against 126 / 252; MT0's RTL gave 134 / 258).

### 13.3 The fit (PLAN 0 rule 6; make timing-fit T=ispq)

`RUNQ_N` x `PXQ_PIX` over 298 .. 312 x 128 .. 288 (step 32), p2-offline built per point from a copy of rtl/v1 (the
packages from the copy: `fit_variant.sh RUNQ_N=..,PXQ_PIX=..`), each point's runs left at the three fit rows against the
console's, the least sum of squares:

| point (gate.txt fitruns) | console | RTL at RUNQ_N 305, PXQ_PIX 192 | error |
|---|---|---|---|
| background, 32 pixels a run (ispq 0) | 436.4 | 434.1 | -2.3 |
| 2 columns of 16x32, 16 a run (ispq 8) | 442.6 | 438.4 | -4.3 |
| 4 columns of 8x32, 8 a run (ispq 4) | 462.2 | 462.0 | -0.2 |

Sum of squares 23.46, a tie with 307 / 160 (k0 -1.5, k8 -4.3, k4 -1.7), broken by the gate's rule (the lower RUNQ_N);
the next 303 / 224 and 309 / 128, 29.0; MT1's 300 / 256 with MT2's arbiter and ISP bit, 49.6 (make timing-fit T=ispq,
8 min 29 s; build/gate/timing-fit-ispq/summary.txt lists all 90 points).
The RTL's answer is not smooth in the sizes: at 16 pixels a run it jumps by ~16 runs (438.4 to 454.2) where RUNQ_N +
PXQ_PIX / 16 passes ~317 (the ISP's last tile then finishes its cut a row-barrier step earlier), so the 16-pixel point
cannot come closer than -4.3 or +11.6 with the others right (306 / 192: sum 136.45). **The fourth point** (32 columns of
1x32, 1 pixel a run, 476) is not fitted on: the RTL's TSP there is set-up and run-start bound (pace 9008 against 7205 clk
a tile; 11,841 setups for 2,048 sprites: the store's 16 entries against 32 primitives taking turns, MT4, T6; run start,
MT5, T7), the pixel queue after run start stays empty, and the point measures those units, not the queues (RTL 366
against 476, whatever PXQ_PIX or PXQ_RUNS; about +1.5 runs a place of RUNQ_N). Round 2 prints it with every point (gate.txt
`rfitruns`) and the sum over all four: that sum's least is at the grid's edge (RUNQ_N 312, 10,235; 305 / 192 12,112),
i.e. the planned four-point fit would trade the three queue-bound points for a set-up-bound one. **PXQ_RUNS** (round 2,
`make timing-fit T=ispq`'s second stage, at 305 / 192, 2026-12-06, 943 s for both stages):

| PXQ_RUNS | 8 | 16 | 24 | 32 | 48 | 64 | 128 |
|---|---|---|---|---|---|---|---|
| runs left at 8 pixels a run (462.2) | 450.8 | 456.8 | 462.0 | 462.0 | 462.0 | 462.0 | 462.0 |
| at 16 pixels a run (442.6) | 436.1 | 438.4 | 438.4 | 438.4 | 438.4 | 438.4 | 438.4 |
| sum of squares (3 points) | 177.18 | 52.85 | 23.46 | 23.46 | 23.46 | 23.46 | 23.46 |
| the 476 point | 366.2 | 366.2 | 366.2 | 366.2 | 366.2 | 366.2 | 366.2 |

The points pin PXQ_RUNS >= 24 (192 credits / 8 pixels a run); above it the sum is flat and the fit's rule keeps the RTL's
48. Its upper value needs the one-pixel point, i.e. MT4 / MT5's TSP pace; spanahead checks it (MT5 / MT6).

### 13.4 The MT2 gate (make timing T=ispq)

20 checks PASS, 32 reported (build/gate/timing-ispq/summary.txt; about 60 s; round 2 gated the fit's three points too,
within `RUNS`; round 3 reverted that, PLAN 0 rule 6, 13.8). Gated:
- **the cutter**: the slope over 64 .. 384 more runs 1.000 (console 1.004) and the eight placements' single differences
  64 / 128 / 256 / 384 / 128 / 128 / 124 / 248 against 61 / 126 / 252 / 383 / 127 / 126 / 126 / 252;
- **the ispq rows not in the fit**, runs left within 5 (the fit's worst residual, 4.3, rounded up; the tolerance PLAN 1.5
  records, decision D14, accepted by the owner 2026-12-08), each with its pace:

| row | console runs left / lead / pace | RTL |
|---|---|---|
| background, 565 | 436.7 / 15250 / 1041.0 | 440.6 / 15283 / 1034.0 |
| one sprite over the tile | 434.9 / 19916 / 1365.6 | 434.1 / 19996 / 1374.0 |
| 4 sprite rows 32x8 | 433.8 / 19874 / 1365.9 | 434.1 / 19996 / 1374.0 |
| 2 sprite rows 32x16 | 434.3 / 19894 / 1365.7 | 434.2 / 19996 / 1373.7 |

  The paces are the write-out's (MT7: the 0888 tile 8 clk slow, the 565 7 fast, VR_ROW's one-row model; tiles n, 11.3),
  which the runs left divide out; the leads follow them (+0.4 .. +0.6 %);
- **the ISP's bit of seen polygons** with long runs: 1 quad 32x32 +31 (console +30), 4 quads 8x32 +208 (+209);
- **the ISP's bit for each list pointer**: 31 / 31 / 29 / 29 / 29 against 27 / 29 / 28 / 27 / 28 (MT1's RTL: 31 / 31 / 40
  / 29 / 173).

Reported, not gated:
- the 32 rows of 32x1 a tile (T3): runs left 11.8 against 28.1, lead 2685 / 2882, pace 3598 / 1736 (the TSP's setup of
  32 primitives a tile, MT4);
- the cut overlap table (T4), ISP's bit ALWAYS - NEVER: the RTL hides none of the cutting behind the next tiles' ISP work
  (128 more runs, one tile after, W 0 / 8 / 16 / 32: 128 / 128 / 128 / 128 against 70 / 19 / 35 / -2; two tiles after
  128 / 150 / 154 / 176 against 70 / 1 / 0 / 6; 256 more runs 256 / 256 / 256 / 294 and 303 / 325 / 284 / 318 against
  245 / 182 / 175 / 2 and 238 / 89 / -5 / 0); with the cut tile last, 128 / 128 / 256 / 256 against 130 / 126 / 254 / 254
  (within 5). The RTL's one tag buffer holds the next tile's every row write until the cutter has passed the row (the row
  barrier); the console's next tile overlaps (T4: which barrier, 58 of 128 against 11 of 256);
- the ISP's bit of seen polygons with one-pixel runs: 32 quads 1x32 5002 against 5104, 1024 quads 1x1 22752 against 23753
  (the TSP's own differences 7234 / 38339 against 7224 / 38940): the bit is the TSP's time for the last ~430 runs of 32 /
  1024 primitives taking turns, its per-run and per-primitive costs (the store, MT4; run start, MT5), which PLAN 0 rule 6
  leaves ungated until they are fitted (PLAN MT2 had them gated);
- the spanahead bursts (analyze.py table 24, runs hidden ahead of the shading): the RTL's 64-tile textured scenes run at
  about twice the console's pace (2925 against 1472 clk a tile: texture line fills, 116,700 of 187,220 clocks of spanpos 1
  0 0 0, and VRAM rows; MT6 / MT7) and its run start is not yet the console's (MT5), so the hidden runs (RTL -92 .. 49
  against 20 .. 87) say nothing about the pixel queue yet (PLAN MT2 had them gated);
- the fourth fit point (13.3).

**Mutants** (make timing-mutants T=ispq, tb/timing/mutants_ispq.txt): 5 of 5 caught: the arbiter's MT1 order (C5 first),
MT1's ISP bit (the last eoe and ctl done), a run queue 16 places shorter, the pixel queue without its credits, the cutter
+1 clk a run (round 2's PXQ_PIX 128 and PXQ_RUNS 16 were caught only by the fit's gated points and are dropped in round 3).
**Not caught by the stage gate** (stated, PLAN 0 rule 6): PXQ_PIX 128 (-6.2 / -7.3 at 8 / 16 pixels a run, only the
fit's points see it), RUNQ_N one place off (304: -3.0 / -5.0 / -1.0; the runs rows at 32 pixels a run move ~0.7 a
place) and PXQ_RUNS anywhere in 24 .. 128: within the console's 5-run resolution; `make timing-fit T=ispq` pins them (it
fails unless the RTL's sizes are the fit's).

### 13.5 The starting table after MT2 (make timing-report, 2026-12-05)

6,381 scenes (as 11.3 / 12.5; 44 without a console number), K 269 (unchanged: 13.2). The TSP's residual console - (rtl + K):

| result | MT1 | MT2 |
|---|---|---|
| in 0 .. 14 | 130 | **130** |
| RTL slower (residual < 0) | 5,352 | 5,337 |
| RTL faster (residual > 14) | 855 | 870 |

The kinds MT2 moved (below 0 / in 0..14 / above 14, the median residual; build/timing/report/table.txt): ispq 30 / 1 / 5,
-736.5 -> 27 / 1 / 8, -228.5 (the 0888 rows' pace 1374 against 1366 now, not 1479); dcalct 64 / 0 / 0, -872.5 -> 56 / 0 /
8, -719.5; spanfmt 60 / 0 / 0 -> 56 / 0 / 4; the 64-tile textured kinds move by a few per cent either way (share -90612
-> -88094, spanburst -82607 -> -88947, lineshare* -2 .. -3 %: texture fills and VRAM rows against the write-out, MT6 /
MT7); every other kind as at MT1. The ISP's bit moved more than the TSP's: the reference tile's ISP residual is -175.5
(MT1 -330, MT0 -375; the ISP's bit no longer waits for the empty punch-through phase), the many-tile background (tiles 0
64) -503.5 / -513.5 by the ISP's / the TSP's bit.
The races lists (11.4) are unchanged: every expected miss is still a miss and 5,492 of 7,319 cells equal the console
(make timing-report's races step PASS); races_variable.txt and races_expected.txt stand, no probe's line left them.

### 13.6 The sampled full gates' calibration (MT1's verifier; conventions 7.8, PLAN 0 rule 10 "As of MT2")

MT1's one global factor (`#calib`: the measured / predicted wall of the items predicted from old entries) swung from run
to run (frames-full 1.547 -> 3.329 -> 0.625, isp-tile-full 0.329 -> 0.185 -> 0.367: the old entries were measured on
boxes from 1x to 3x as loaded, and a few long static estimates dominated it), and frames-full never drew ptchunkq or zword
(over 0.8 x the budget on stale entries). MT2's (tools/gate/sample_items.py Model, tools/gate/pq.py):
- **per group, from measured per-item cost**: every measurement of an item (the cost file, its run numbers, and its
  history `cost.txt.hist`, appended by each sampled run and kept by gate_begin), each run's speed fitted per group from the
  items measured in more than one run; an item never measured from the same case in another configuration (the case's own
  ratio from the quick gate's cost file: frames-full's vary / base runs 1x to 33x by case), else from its static estimate
  times its family's or group's median measured / estimate; such an item is drawn at random only while predicted at 0.1
  x the budget or less (they ran 2 to 5 times their prediction);
- **the deadline corrected as the queue goes**, per group (pq.py: the measured / predicted wall of the finished items);
- **every family touched**: a family whose cheapest item is predicted over 0.25 x the budget is covered by that item cut to
  its first R renders (a prefix is exactly the full run's first renders; R from an earlier run's measured prefix where
  there is one, never past it); the summary lists what each sample left out.

The MT2 runs (J 16; seed 60757 for all, frames-full again with 58348 after the first run's report step broke on a gate
script edited while it ran, frames-hw-full again with 18220 after the first's 1.8 h):

| gate | budget | predicted | actual (queue wall) | items run / planned | per group, item seconds measured / predicted | left out |
|---|---|---|---|---|---|---|
| isp-tile-full | 4000 | 3778 | 4293 | 514 / 2136 (1,622 random ones dropped by the deadline) | phase-halt 1.82, free-running 1.82 (the first run with a history: none had survived gate_begin) | every phase-halt family touched (ispcache cut to 12 of 18 renders, scalermeas to 78 of 104); 60.8 % of phase-halt's weight, 86.2 % of free-running's |
| sort-full | 900 | 850 | 864 | 1,620 / 1,620 | 0.98 .. 1.54 | every stream under one SPAN_SORT_CFG (--unit case); 62-75 % of each group's weight |
| tsp-run-full | 900 | 179 | 150 | 216 / 216 (whole) | 0.78 .. 1.17 | nothing |
| tsp-tile-full | 4000 | 3778 | 3388 | 588 / 588 | tile 1.00 | every family touched; 86.6 % of the tile items' weight |
| frames-full (58348) | 4000 | 3778 | 4917 | 337 / 416 | base 1.40, vary 2.20, lat1 5.17, lat16 3.37 | every family touched: ispcache 17 of 18 renders, ptchunkm 67 / 120, ptchunkq 180 / 200, scalermeas 36 / 104, scalertile 40 / 74, sof2sweep 81 / 104, volrun 21 / 24, zbadk 90 / 192, zword 145 / 256; the vary / lat configurations 98-99 % of their weight |
| frames-full (60757, report step broken) | 4000 | 3778 | 6184 | 388 / 671 | base 1.96, vary 1.82 | the pole: frames-vary scalertile, never measured, 1,962 s predicted, 6,184 s run |
| frames-hw-full (60757) | 4000 | 3778 | 6503 | 327 / 558 | test-base 3.07, png-base 3.52, set-base 5.38, test-vary 2.63 | the pole: test-vary depthgaps_detneg, 1,769 predicted, 6,503 run |
| frames-hw-full (18220) | 4000 | 3778 | 4518 | 343 / 386 (43 dropped) | test-base 1.17, png-base 1.39, set-base 1.25, vout-base 1.12, test-vary 2.80, png-vary 2.81 | every family touched but test-base scalermeas (its cheapest item 3480 s, then 4353: a page set compared whole, no render-range reduction for frames-hw items; listed, left to the exhaustive run); the vary configurations 95-100 % of their weight |

MT1's verifier for comparison (seed 74024): isp-tile-full 4314 s (predicted 3778), tsp-tile-full 4552 (3778), frames-full
1059 (3799: the global factor 3.33 had made it draw almost nothing), frames-hw-full 3469 (3778), sort-full 941 (850),
tsp-run-full 163. The first MT2 runs were slow against their predictions because their items' entries were measured by
runs no later run linked (the history did not exist yet); each run now adds its measurements to the history, and the
speeds of the older runs are fitted from the items measured again (frames-full's frames-base, before the rerun: run 4's
items had taken 0.37 times as long as run 5's, run 3's 1.12 times; such a factor is per group and per run, never global).

### 13.7 MT2 round 2 (the verifier's six points, 2026-12-06/07)

1. **frames-hw-full failed its sample step on every seed** (always_run.txt:45, test-vary depthgaps_zadd, named no item):
   gate_frames_hw.sh's pre-filter put every item whose raw last cost exceeded the budget on a too-long list, outside the
   sample, and depthgaps_zadd's last cost was 4,518 s. The pre-filter is gone: sample_items.py predicts every item with
   its per-group model, and a mandatory item (always-run or a family's) over 0.25 x the budget is **cut** where its group
   has a reducer. frames-hw's tests now have one (`--reduce test-base:hw`, `test-vary:hw`): frames_hw_run.sh's
   `FRAMES_HW_CUT=<R>` cuts the stream after its R-th check point (a page dump or a readback, in stream order),
   frames_hw_cmp.py compares the pages and readbacks before the cut (labels.txt keeps the pages written, the capture's
   readbacks up to the last in the cut, the archived crc lines' first lines) and prints "reduced: ..."; races_expected.py
   checks a reduced item against the list unless the whole item has listed race renders (then reported, not checked).
   Seed 26154: depthgaps_zadd ran its first 16 of 34 check points under +vramvary, every readback equal to refsw3's.
2. **The calibration's reference** is now the linked runs' **median** speed (per group), not the gate's latest run (one
   run 2.2 x slower than the others had doubled isp-tile-full's predictions). What this cannot remove is the box's own
   speed on the day: the round-2 regression ran on a box 1.5-2.6 x slower than the median run in the evening (make
   frames-hw 7,715 s against 3,006 s the day before; make frames 9,271 against 3,321) and about 2 x faster after 02:00
   (frames-full 0.44). The model now predicts a typical run; pq.py's per-group deadline correction (1.07 .. 2.47 in this
   run) absorbs the day's speed for the optional items, and the mandatory items set the floor (below).
3. **frames-hw-full coverage**: test-base scalermeas is touched (its first 18 of 43 check points), with ispcache 6 / 18,
   ptchunkm 84 / 120, ptchunkq 94 / 200, scalertile 22 / 34, zbadk 110 / 192, zstart 211 / 1,299, zword 211 / 6,599; every
   configuration is touched (a group the mandatory steps left empty gets one cheaper item: set-vary, png-vary and vout-vary
   ran 13 / 5 / 4 items, test-vary 6); while the mandatory items are predicted over 0.7 of the budget's CPU the dearest
   reducible ones are cut to one common cap (frames-full seed 36247: 31 base families cut by it, 11 over 0.25 x the budget).
4. **The departures** stay, now stated as **not accepted** (PLAN "MT2 As built"): PXQ_RUNS is fitted (second stage of
   `make timing-fit T=ispq`, 13.3) but the points pin only PXQ_RUNS >= 24; the 476 point is printed with every fit point and
   the sum over all four, whose least is at the grid's edge; the one-pixel seen-polygon bits and the spanahead bursts stay
   reported. They need the lead's or the owner's acceptance.
5. **The stage gate pins**: the fit's three points are gated too (23 checks); PXQ_PIX 128 and PXQ_RUNS 16 now fail `make
   timing T=ispq` (mutants 7 of 7); RUNQ_N one place off and PXQ_RUNS 24 .. 128 do not (below the 5-run tolerance, itself
   new and taken from the fit's worst residual), only `make timing-fit T=ispq` pins them; the surface is jagged (13.3).
6. gate.txt's comment gives the 1x32 pace as 9008 (the gate's measurement), not 9092.

**The sampled gates, seed 26154** (J 16; per group the item seconds measured / predicted; the predicted wall 3,778 s for
the 4,000 s budgets, 850 / 154 for sort-full / tsp-run-full):

| gate | queue wall | items run / drawn | measured / predicted, per group | left out |
|---|---|---|---|---|
| isp-tile-full | 4,283 | 445 / 2,431 (1,986 optional dropped by the deadline) | phase-halt 1.68, free-running 1.87 (the evening's slow box) | every phase-halt family touched (ispcache cut to 4 of 18 renders, scalermeas 36 of 104); 66.0 % of phase-halt's weight, 90.1 % of free-running's (148 of 297 families touched there) |
| sort-full | 813 | 1,913 / 1,913 | 0.96 .. 1.38 | every subset stream; 54-74 % of each group's weight |
| tsp-run-full | 186 | 216 / 216 (whole) | 1.02 .. 1.50 | nothing |
| tsp-tile-full | 5,120 | 355 / 549 (227 optional dropped) | tile 1.60 | every family touched; 85.2 % of the tile items' weight |
| frames-hw-full | 4,973 | 347 / 479 (132 optional dropped) | test-base 1.58, set-base 1.46, png-base 1.21, vout-base 1.17, test-vary 2.47, set-vary 2.73, png-vary 1.70 | every base family touched (8 tests reduced, above); the vary configurations 92.7-99.9 % of their weight, each touched; nothing listed as too heavy |
| frames-full | 1,866 | 515 / 515 | base 0.44, vary 0.63, lat1 0.80, lat4 0.86, lat16 1.15 (the night's fast box) | every family touched (46 reduced); every item PASS, but the race list failed: dump_20kdm2 lat4 r0 (below) |
| frames-full (rerun, seed 36247, after the list fix) | 3,593 | 619 / 619 | base 0.79, vary 1.54, lat1 1.59, lat4 2.10, lat16 1.42 | every family touched (42 reduced: ispcache 7 / 18 renders, ptchunkq 45 / 200, scalermeas 36 / 104, zword 65 / 256, ...); the race list PASS (14 race renders in 3 cases) |

The games chart (agents/sim-vs-hw, sim-vs-hw-r8-mt2.svg / .csv regenerated from this tree, not gated): median 1.689x, 3 of 63
within +-10 % (MT1 1.687x, 3; round 1 1.689x, 3: round 2 changed no RTL). The starting table (make timing-report, round 2):
unchanged from 13.5, 130 / 5,337 / 870; the races lists unchanged (5,492 of 7,319 cells).

**The race list**: frames-full's sample ran dump_20kdm2 under lat4 for the first time; its render r0 is a VRAM-race
render (16 words from 0x1bec40, 0 words differ), as it is under base (listed since MT0). MT1's RTL (8833885, built from a
copy) gives the same race render under lat1, lat4, lat16 and vary, so it is no MT2 change: the four lines are added to
tb/frames/races_expected.txt (frames dump_20kdm2 lat1 / lat16 / lat4 / vary r0 equal).

### 13.8 MT2 round 3 (the verifier's six points, 2026-12-07/08; no RTL change)

1. **The departures** (13.7 point 4) and 3. **the runs-left tolerance** are not decided by the implementer: PLAN §5
   **D14** states them for the owner with a proposal and alternatives, PLAN §1.5 carries the 5-run tolerance as
   *proposed*. For alternative (f) of D14: the gated rows' 64-tile scenes are 429 .. 513 clk outside the per-scene §1.5
   window at the TSP bit (ispq 1 / 2 / 6 / 7: +429, -513, -487, -481; the write-out's pace, MT7), so gating them only
   through the per-scene rule would fail them.
2. **PLAN 0 rule 6 restored**: gate_timing.py skips `fitruns` lines in the stage gate again (as MT1's `fitdiff`),
   timing_probe.sh no longer runs their scenes; `make timing T=ispq` 20 checks PASS, 32 reported. Round 2's mutants
   `pxq-pix-128` and `pxq-runs-16` were caught only through the gated fit points and are dropped (`make timing-mutants
   T=ispq` 5 of 5); PXQ_PIX, PXQ_RUNS and RUNQ_N one place off are pinned only by `make timing-fit T=ispq` (re-run:
   PASS, 923 s, RUNQ_N 305 / PXQ_PIX 192, PXQ_RUNS tied over 24 .. 128, 48 kept; the 476 point -109.9, all four 12,111.8).
4. **The calibration both ways**: the queue could only drop optional items, so a fast run ended far under its budget
   (the verifier: isp-tile-full 1,851 s, sort-full 358 s). Now sample_items.py lists an optional pool of `OVERDRAW` = 3 x
   the budget's CPU and pq.py starts it after every mandatory item (pqlib `tier`), in its random draw order (a first try,
   longest first among the optional items, spent isp-tile-full's budget on the largest draws: 32 of 297 free-running
   families touched, seed 89946), while the per-group corrected prediction ends within the deadline. The model's error
   per group and day stays (below: 0.52 .. 2.57 measured / predicted), a known limit that the queue now absorbs in both
   directions; the mandatory items (every family, always-run) set the floor on a slow box (tsp-tile-full 4,846 s: no
   optional item started at 1.58 x). The coverage's per-group lines now give the families the run touched; a reduced
   frames-hw item's id (`<test>/c0-<R-1>`) was counted as its own family there, fixed after the run (case_of strips the
   cut; the gate verdicts do not use it), and the coverage recomputed (agents/mt2/gates/r3/*-coverage-fixed.txt).
5. probes.txt T3's residuals now -2.3 / -4.3 / -0.2 (RTL - console, 13.3); ARCHITECTURE §6's mechanisms row gives
   PXQ_RUNS as fitted to a tie (only >= 24 pinned).
6. mutants.py refuses a whole-tree (`@dir rtl/v1 RTLV1`) mutant of a file a makefile names by its literal rtl/v1 path
   (tb/mk/*.mk: the packages, p2_hw_check.sv, p2_isp_entq.sv); the verifier's P2_RUNQ_N mutant of p2_pkg.sv now stops
   with an error instead of SURVIVED (conventions 7.7). Every existing mutant file still parses.

**The regression** (agents/mt2/gates/results_r3.txt, J 16, one gate at a time; no RTL change, so make frames, frames-hw
and frames-unit-mutants were not re-run: round 2 ran them on the same RTL): every other quick gate PASS (lint, scaffold,
fp, isp-edge, isp-depth, isp-setup, refglue-selftest, isp-tile-op, isp-tile, sort, tsp-setup, tsp-run, tsp-tile, wout,
timing-harness, `timing T=isp`, `timing T=ispq` 20 checks), timing-fit T=ispq PASS, timing-report PASS (the table
unchanged: 6,381 scenes, 130 in 0 .. 14, 5,337 below, 870 above; the races lists unchanged, 5,492 of 7,319 cells), every
other mutant gate PASS (timing-mutants T=isp 6 of 6, T=ispq 5 of 5). The sampled gates, seed 76943 (seed 89946's
isp-tile-full, PASS, was the longest-first try; its sort-full stopped by hand):

| gate | queue wall (budget) | items run / sampled (optional not started) | measured / predicted, per group | families touched by what ran |
|---|---|---|---|---|
| isp-tile-full | 4,074 (4,000) | 1,782 / 8,582 (6,800) | phase-halt 1.81, free-running 1.75 | phase-halt 297 / 297 (ispcache, scalermeas, zbadk, ptchunkq reduced); free-running 102 / 297 |
| sort-full | 913 (900) | 3,459 / 7,958 (4,499) | subset 1.96 .. 2.57, random 1.21 .. 1.38 | every stream under one configuration (1,685 mandatory, all PASS) |
| tsp-run-full | 189 (900) | 216 / 216 | 1.20 .. 2.14 | all (the gate is whole) |
| tsp-tile-full | 4,846 (4,000) | 331 / 3,146 (2,815) | tile 1.58, units 1.57 / 2.03 | tile 297 / 297; no optional item fitted (the mandatory floor) |
| frames-full | 4,106 (4,000) | 555 / 1,866 (1,311) | base 1.03, vary 1.52, lat1 2.42, lat4 2.45, lat16 2.27 | base 316 / 316 (ptchunkcarry, ptchunkrun cut by the mandatory share, ...); vary 38, lat1 54, lat4 47, lat16 41 of 316; race list PASS (15 race renders in 4 cases) |
| frames-hw-full | 4,009 (4,000) | 599 / 1,394 (795) | test-base 1.43, set-base 0.60, png-base 0.80, vout-base 0.82, test-vary 1.23, set-vary 1.33, png-vary ~0.97 | every base family (test-base 105 / 105, scalermeas, ispcache, ptchunkq, zword ... reduced); test-vary 11, set-vary 2, png-vary 84, vout-vary 3 of their families; race list PASS |

All PASS. The games chart (agents/sim-vs-hw, regenerated from this tree's p2-offline): byte-identical CSV to round 2,
median 1.689x, 3 of 63 within +-10 % (MT1 1.687x, 3). No console run.

## 14. MT3: the sorter's order (2026-12-10)

PLAN MT3; `make timing T=order` (tools/timing/gate_order.py on tb/timing/order.txt, through dreamcast-tests' order.py),
`make timing-mutants T=order` (tb/timing/mutants_order.txt). No fit (the PLAN row has none) and no RTL change: the order
mechanism is M8's p2_sort (ARCHITECTURE 3.6). The departure from the PLAN's gated number is decision **D15** (PLAN 5),
put to the owner.

### 14.1 What the RTL does, and what the console's 6 / 20 are

The RTL's shading order of every palette clock scene equals order.py's window model exactly (MT0's report already showed
it): 0 runs out of order at 96 on all 28 tiles of the 25 TM_ORDER scenes, and at every other window the model's own
count. The console's out-of-order runs at 96 (order.py --fit, the PLAN's "6 / 20 in runs 38 / 39") are two things the
window does not produce:

| scene (tile) | run 38: all / glitch / rest | run 39 | run 41 | RTL |
|---|---|---|---|---|
| 3 | 1 / 1 / 0 | 0 / 0 / 0 | 1 / 1 / 0 | 0 |
| 4, 7, 9, 12, 13, 14, 15, 19 (1), 22, 23 (1) | 0-1, all glitch | 0-1, all glitch | 0-1, all glitch | 0 |
| 17 | 1 / 1 / 0 | 2 / 2 / 0 | 0 / 0 / 0 | 0 |
| **11** | 3 / 1 / **2** | 2 / 0 / **2** | 3 / 1 / **2** | 0 |
| **18** | - | 5 / 0 / **5** | 6 / 1 / **5** | 0 |
| **20** | - | 3 / 1 / **2** | 3 / 1 / **2** | 0 |
| **21** | - | 2 / 0 / **2** | 3 / 1 / **2** | 0 |
| every other scene | 0 | 0 | 0 | 0 |
| **all** | **6** = 4 glitch + 2 rest | **20** = 9 + 11 | 19 = 8 + 11 | **0** |

- **Glitch pixels** (4 / 9 / 8): one pixel holds a palette value 116-120 writes too old (order.py's rule: 112-124 under
  both neighbours). Run to run they move (scene 17: 1 / 2 / 0); [I] they are the palette RAM's CPU write against the TSP's
  read, not an order. The RTL applies P2_TIMED_WRITES through the register port, one write a clock, never stale.
- **The early drains** ("rest", 2 / 11 / 11): deterministic, the same drains at the same places in every run:
  - scenes 11, 20 (32 columns of 1x16 over 32 of 1x16) and 21 (32 columns of 1x16 over one polygon): drain #63
    (primitive 31, lines 8-13) shaded between #57 and #58 (5 drains early), drain #95 (primitive 31, lines 14-15) between
    #84 and #85 (10 drains early);
  - scene 18 (16 columns of 1x32 at the even x over the background): the background's drain before primitive 0's at the
    tile's start, and #17 / #35 / #51 / #69 (primitive 0 lines 4-10, the background lines 14-22, primitive 0 lines 19-26,
    the background lines 30-31) each one or two drains early.

### 14.2 The early drains, from the archived logs (no console run)

What the archived logs show (gate_order.py's reported lines; agents/mt3/ the analysis):
1. **They are not the window's.** Scenes 11 / 20 / 21 and scenes 3 / 22 (32 columns of 1x32) give the sorter the same
   runs, from the same 32 sprites in the same list places, up to the first early drain: at drain #58 the window has taken
   runs up to line 13 only. Scenes 3 and 22 have no early drain in any run. Whatever moves drain #63 forward is not in
   the window's content, so no rule of the window (its size, compaction, the oldest run's choice, the emit condition: the
   window is full throughout) can give it.
2. **They vanish with the TSP cache bypassed** (SPAN_SORT_CFG 0x10101, timemeas_spansort10101_order.log): scenes 11, 18,
   20 and 21 are in the window's order (rest 0), and so is every scene but one stale pixel in scene 10 (115 / 126 writes,
   just outside the glitch rule). With 0x101 written explicitly and with 0x001 (offset sort off) they are there, the same
   (rest 11 in both; 0x101's log has one more, scene 22, a single run). The end of render moves by under 1 % (scene 11: 1,105 writes against 1,113).
3. **An early drain costs no setup.** Primitive 31's six runs of lines 8-13 in scene 11 read one palette value (214, run
   39); each drain around it spans 4-5 writes (48-60 clk: a setup, tim 3.7). Under the bypass the same drain comes in
   its place (232-234) and costs a setup like the others.
4. **The sorter off shows the same thing.** Scene 18 with SPAN_SORT_CFG 0 (timemeas_spansort0_order.log; the sorter emits
   in raster order): the background's runs are shaded before the column run in front of them in 479 of 512 places (15 of
   16 on every line). The background is one primitive that stays set up; the 16 columns and the background are 17
   primitives on every line against the store's 16 (tim 3.6 "Time with bit 0 off").

**Reading [I]:** a run whose primitive is already set up in the TSP's store starts ahead of older runs whose primitives
are still being set up, between the sorter's output and run start, and only with the TSP cache in use (bit 16 off). The
sorter's order is the window's; the TSP shades it with set-up hits overtaking misses. Not known (GAP): which primitives
stay set up (scene 11's column 31 survives 26 other setups: neither FIFO nor LRU replacement of 16 entries; T6), how far
a run may overtake (5 drains, 30 runs at #58; 10 drains, about 30 runs at #95: a queue of ~30 runs, the size of the RTL's
SRQ, 32?), and in which clock (T5's stamps). Those are the store's (MT4: `STORE_N`, replacement, T6) and run start's
(MT5); the RTL's SRQ (ARCHITECTURE 3.7.1) issues in order. Within a SHADE pass every pixel has one run, so the overtaking
changes no picture, as the console shows (no SPAN_SORT_CFG changes a picture, 3.6).

### 14.3 The MT3 gate (make timing T=order)

The palette clock variants (order, order-sort0 / 1 / 101 / 10101, setupk, setupk-sort0, sortoff, sortoff-sort0 / 1), each
live into p2-offline with the palette writes (tools/timing/tm_order_writes.py: one write every 12.24 clk), as the console's
log (tm_log.py), then gate_order.py on tb/timing/order.txt:
- **gated** (decision D15's proposal), on the 21 scenes without an early drain (0-10, 12-17, 19, 22-24; 24 tiles) against
  runs 38, 39 and 41: (a) the RTL's runs out of order at 96 equal the console's rest, i.e. the console's out-of-order runs
  less its glitch pixels (all 0); (b) the window fingerprint: at 92, 94, 95, 97, 98 and 100 the RTL's count equals the
  console's within the console's glitch pixels (a stale pixel moves a count by at most one; e.g. scene 3: 110 / 60 / 25 /
  31 / 54 / 74 on both sides);
- **reported**: the early drain scenes 11, 18, 20, 21 (the console's rest 2 / 5 / 2 / 2 a run, the RTL's 0, and which
  drains moved); the SPAN_SORT_CFG overrides' single runs (0x10101: rest 1, scene 10's stale pixel; 0x101: 12; 0x001: 11;
  TM_SETUPK 0x101: 1; TM_SORTOFF 0x101: 2 and 0x001: 1); the sorter off against raster order (window 1): the console
  596 / 8 / 18 runs out of raster order (order / setupk / sortoff scenes; scene 18 alone 481, the background passing the
  columns, 14.2 4.), the RTL 0 (raster, as refsw3); each scene's end of render, the console's against the RTL's (the RTL's
  8 bpp palette texel at ~1 clk a pixel against the console's ~2, tim 3.1a: MT6).

Result: **122 checks PASS** (61 per-tile comparisons x 2), 381 lines reported, about 18 s at J 16 (10 items of 2-9 s).
The PLAN's number as written ("6 / 20 at 96 once the early drains are understood") is not met: the RTL gives 0 / 0, the
glitch pixels are the palette's, and the early drains are the TSP's (14.2): **D15**.

**Mutants** (`make timing-mutants T=order`, the order probe through tools/timing/timing_probe.sh order): window 95 and 97,
the youngest-first drain, the circular FIFO with holes, emitting without the emit condition, the sorter bypassed whatever
SPAN_SORT_CFG says: **6 of 6 caught**. Offset sort's `& ~7` is not among them: the order scenes are sprites (one tag
each), so the gated scenes cannot tell it (the strips of TM_SORTOFF 39 / 40 can, single console runs, reported); make
sort-mutants catches it.

### 14.4 The emit condition and the sorter's rates

- **The emit condition is pinned by the order scenes.** ARCHITECTURE 3.6's [G] (a step only on a full window or once the
  oldest pass is closed) was chosen at M8 so that the order is SpanSort's whatever the cutter's pace. Without it (the
  mutant `no-emit-condition`, gate_order.py on the order variant) the RTL's sorter, fed one run a clock by the cutter and
  emptied into the SRQ's free places, chooses a tile's first drains on a window still filling: scene 3 178 runs out of
  order at 96 (the console 0 or 1), scene 15 110, scene 12 31, and every multi-primitive scene fails. So at a tile's start
  the console chooses its drains on a full window. Whether its sorter waits (the emit condition) or is held by the TSP
  behind it (a shorter queue after the sorter, the first setups) the palette clock cannot tell; T5's stamps can.
- **The rates are not pinned.** A sorter that takes a step every other clock (an exploratory mutant, agents/mt3) passes
  every gated check: every order scene is setup- or pixel-bound behind the sorter (in the sweeps a one-pixel run of a new
  primitive every ~45 clk). The RTL keeps one emit and one fill a clock [G]; T5's sorter-bound scene (one primitive,
  one-pixel runs, untextured, stamped) measures them.

### 14.5 The starting table, the races lists and the games chart after MT3

No RTL change, so nothing moves: `make timing-report` (755 s) gives a table byte-identical to MT2's (6,381 scenes: 130 in
0 .. 14, 5,337 slower, 870 faster, 44 without a console number), order.py --fit on the RTL's order run identical, the races
lists unchanged (1,637 run-variable cells, 1,690 expected misses: T11 7, T12 1,683; 5,492 of 7,319 cells equal to the
console). The games chart (agents/sim-vs-hw, sim-vs-hw-r8-mt3): CSV byte-identical to MT2's, median 1.689x, 3 of 63 within
+-10 %.

## Appendix A. Throughput and storage, in one place

| work | clk |
|---|---|
| ISP: triangle / strip (alternately 19, 15) / sprite / culled | 16 / 17 avg / 19 / 15 |
| ISP: line beyond 16, per triangle | 1 |
| ISP: list pointer present (empty list) | 20-31 |
| ISP: per background tile while unblocked | ~160 |
| ISP: modifier volume, 2 triangles 32 lines | 65 |
| cut: per run | 1 |
| tile: nothing to do / Z clear + background setup / background shading | 335 / 142 / 1035 |
| TSP setup per seen triangle: untextured / textured / +offset / PT / translucent | 39 / 48 / 64 / 58 / 39 |
| DCalcCtrl 1 per seen triangle | +5 |
| re-setup (sorter on) / without sorter / first (incl. fetch) | ~32 / 44 / ~63 |
| setup taken from run-start-paced lines | ~2 per plane (13.7 for 7, 22.8 for 11) |
| run start sustained: untextured / textured / offset | 3.9 / 4.2 / 6.3 |
| run of a different triangle | ~4.7 / 6 / 8 |
| pixel: most formats / twiddled bilinear / mip bilinear | 1.01 / 1.11 / 1.37 |
| pixel: 8888 palette, YUV bilinear / non-twiddled bilinear | 2.00 / 2.07 |
| pixel: texels 4+ apart (memory bound) / 8 texels a pixel | 2.14 / 3.27 |
| PT second pass over a block | 81 + 1.0/px (untextured), 146 + 1.0/px (textured) |
| empty pass | ~300 |
| SEC WRITE whole tile | +1025 |
| write-out: 16 / 24 / 32 bpp | 1045 / 1105 / 1357 |
| display, per scan line | ~300 (3 us) |

| storage | size | tag |
|---|---|---|
| depth buffer | 1024 x (8-bit exponent + 19-bit mantissa + sign) | [I] |
| tag buffer + stencil/volume bits | 1024 x (24-bit tag + a few bits); count GAP | [I] |
| ISP -> TSP run queue (with window and run-start queue) | ~430-480 runs x ~40 bits | [M] count, [I] width |
| span sorter window | 96 runs + 96 key comparators | [M] |
| set-up store | ~16 primitives (11 planes x A, B, C 16-bit floats + mip K + words) | [M] count, [G] content |
| pixel queue | ~150-200 px | [M] |
| reciprocal table | 512 entries | [M] |
| bump tables | 2 x 256 bytes | [M] |
| fog table / palette | 128 / 1024 entries | registers |
| tile colour buffers | 2 x 1024 x 32 bits | [M] |
| PT chunk counter | vertices, compare against size - 2, 1-primitive lag | [M] |
| translucent sort cache | ISP_FEED_CFG size (512), ~4 units a triangle | [G] |
| bumphang count | 16 / 8, persists across renders | [M] |
| scaler line state | one framebuffer line | [I] |
