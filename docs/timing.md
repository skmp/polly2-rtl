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
- (2026-12-10: T6 / T7 results in section 15; several [I] below are refuted or refined there.)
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

## 15. T7 and T6 on the console (2026-12-10, PLAN D16 (b), before MT4)

Run in dreamcast-tests (5337eee; pvr-tests/timemeas `-DTM_SPAN2`, `-DTM_SETUPK2`; logs timemeas_run44 (T7), run45
(T6, SPAN_SORT_CFG 0x000), run46 (T6, 0x101); tables_t6t7.txt; timemeas REPORT.md "The setup unit and the store").
Every scene was run through refsw3-offline first (make emit); T6's geometry checked against t6.py's tags. Three console
runs, one at a time under the lock, none hung.

### 15.1 T7: what a one-pixel triangle costs, and what of it the run starts share [M]

- 1024 one-pixel triangles, clocks a seen triangle (DCalcCtrl 0 / 1):

  | | opaque | translucent | punch through |
  |---|---|---|---|
  | untextured | 39.0 / 44.0 | 40.0 / 40.0 | 45.0 / 49.7 |
  | 565 (modulate = decal = decal alpha = modulate alpha; 16-bit UV, SupSample, pal8 the same) | 48.1 / 53.1 | 40.1 / 40.1 | 58.0 / 63.3 (SupSample 59.4) |
  | 565 offset (vertex fog the same) | 64.1 / 69.1 | 40.4 / 42.6 | 74.2 / 79.3 |
  | bump | 49.1 / 54.1 | 40.1 / 40.1 | 59.4 / 64.3 |
  | 565 mipmapped bilinear | 48.1 / 53.1 | 40.1 / 40.1 | 59.5 / 64.4 |
  | sprites untextured / 565 / offset | 39.0 / 48.1 / 64.1 (+5) | 39.6 / 46.4 / 55.7 | 42.4 / 53.7 / 69.8 |

- **Refuted**: (i) planes dropped by the shading instruction (decal costs what modulate costs everywhere); (ii) "the
  opaque 39 / 48 / 64 / 49 are the lengths of one setup sequence every primitive runs" (D16 (a)'s premise): the same
  textured and offset triangles cost 40.1 / 40.4 translucent, and DCalcCtrl 1's +5 vanishes there (+2.2 with an offset
  colour only); a textured setup fits in <= 40 clk, an offset one with DCalcCtrl in ~42.6. What opaque and punch
  through add per class (+8 textured, +24 offset over translucent quads; punch through +6 / +10 / +10 more, its own
  +1.5 for mip and +1.3 for SupSample) is on another part of the path [I: the store / issue side, which translucent
  runs do not go through the same way: they arrive grouped by polygon].
  **Withdrawn by 15.5 (T7b)**: (ii) is not refuted. The translucent lists here are pre-sorted, where the ISP is the
  slower side; sorted per pixel the same triangles cost 40 / 49 / 65, +5 with DCalcCtrl.
- **share2** (a setup a line on lines paced by one-pixel run starts; clocks it takes out of the line, by pacing
  untextured / 565 / 565 offset): untextured 12.9 / 10.3 / 5.3; 565 14.3 / 13.6 / 7.8; offset 23.1 / 24.0 / 21.8; bump
  14.5 / 16.9 / 16.8; mip = 565 in every column; DCalcCtrl 1 adds 1.0-2.6 (offset on offset-paced lines: -4.4).
  - Mip's K part runs beside the shared arithmetic [M] (D16 (a)'s "MipSelect's K beside" confirmed).
  - DCalcCtrl's +5 is mostly not on the shared arithmetic (1-2.5 of it) [M]: D16 (a)'s "first-vertex pass of the
    1/w, U and V planes on the shared multipliers" refuted as the whole +5.
  - Per plane on the shared unit: offset's four ~2.5-3.5 each, U and V ~0.7-1.6 each, the base part 5-13 depending on
    the pacing run start: not one uniform "~2 a plane" (tim 3.8's [I] refined).

### 15.2 T6: the store, run by run (palette clock) [M]

- **Size 16, all or nothing** (sort off): q + 1 primitives on every line: <= 16 all hit, 17 / 18 / 19 / 21 / 25 all
  miss (193.0 clk a line at 16, 816.7 at 17). `STORE_N` 16 with no entry lost to pins or the background in this shape.
- **A miss costs the class's opaque number**: 48.0 a primitive (decal or modulate), 64.0 offset, 53.0 DCalcCtrl 1,
  48.0 quads; a re-miss 48.8-49.0. tim 3.7 / the README's "44, 19 more the first time" is withdrawn: the 19 is the time
  before the tile's first pixel (19,954 clk for 1024 sprites; the ISP's), spread over the primitives.
- **Hits cost ~7 a one-pixel run with up to ~7 primitives a line, ~11.5-14 with 9-16** (sort off, every run a hit), so
  the crowded-lines cost (3.7) is not store thrash ([I] there refuted); [I] a per-line structure of ~11 entries (the
  look-ahead's 11.2, lineshare 3.8).
- **Hits overtake waiting misses, by up to 15 runs**: H (column at x 0) and W (sprite over the right) on every line
  with k new one-pixel sprites between: W(y) and H(y + 1) are shaded before the last min(k, 15) new sprites of line y
  (k exactly up to 13, 14-14.6 for H and 15 for W from k 14). So H and W never miss even with 24 new primitives a line
  (a line = 24 x 48 + ~0); LRU / FIFO / CLOCK without overtaking would miss them from k 15 (17 / 26 misses a line at k
  15 / 24, console 15 / 24). This is D15's "set-up hits overtaking misses after the sorter" measured with the sorter
  off; its reach is the store less one: each waiting miss holds an entry [I].
- **Kept across region array entries** [M consistent]: the second of two tiles (two entries) with the same 4 / 8 / 12
  columns starts with a line costing a steady line (170.5 against 158), not 12 setups; a setup done ahead across the
  boundary with equal keys would look the same, so `STORE_KEEP` is consistent, not proven.
- **Punch through with the sorter off is shaded in two 16-column halves** (x 0-15 of every line, then 16-31): 32 PT
  columns are 16 a half-line and all hit (20,145 clk against 52,714 opaque). 1024 PT sprites 91,747 against 70,558 (~+20
  a primitive, sorted the same): PT's 58 has its +10 on the per-primitive path, not in the store.
- Open: pinning (the slow-W scenes 90-93 did not slow, so the queue did not deepen); the replacement among unpinned
  entries beyond what the overtaking hides; every fourth line of the sort-off scenes has pairs of runs one write slower /
  faster in turn (not understood); sorted (0x101) period scenes cost 3-6 a column and line up to 18 a line, 9.2 / 7.3 at
  20 / 24.

### 15.3 What MT4 can take from it

- The per-class opaque costs (39 / 48 / 64 / 49, +5) are the cost of a store miss (T6: the same in a sort-off miss).
  ~~not of a setup sequence alone (T7 translucent)~~: 15.5 shows they are the TSP's per-primitive setup in every list
  (translucent sorted per pixel 40 / 49 / 65 / +5); the pre-sorted translucent 40 is the ISP's.
- On the shared arithmetic: mip 0, DCalcCtrl ~1-2.5, U / V ~1.5-3, offset ~10-14 over textured.
- The store: 16 entries, a miss ~48, hits issued ahead of up to 15 waiting misses, kept across entries (consistent);
  hits are not free (7 / 12-14 by primitives a line).

### 15.4 MT4's second attempt: the MT3 RTL on T6 / T7, and why MT4 stops at D17 (2026-12-10)

The MT3 RTL (no change) on the T6 / T7 emission (dreamcast-tests `make emit`: span2, setupk2, setupk2-sort0; p2-offline
with the timing tap, VR_ROW 10, the palette clock for T6; span2.py / t6.py on the logs; agents/mt4/t67/rtl):

| | console | MT3 RTL |
|---|---|---|
| opaque 1x1 triangle untextured / 565 / offset / bump (DCalcCtrl 0) | 39.04 / 48.07 / 64.07 / 49.08 | 38.45 / 48.35 / 51.56 / 51.36 |
| DCalcCtrl 1 adds (opaque) | +5.00 | +0.00 |
| translucent quads, every class | 40.0-40.4 | 62.0-79.3 |
| punch through untextured / 565 / offset | 45.0 / 58.0 / 74.2 | 47.3 / 58.3 / 63.3 |
| share2, a setup taken out of an untextured-paced line (untextured / 565 / offset) | 12.9 / 14.3 / 23.1 | 98.2 / 106.7 / 129.7 |
| T6 period lines, 16 a line / 17 a line (sort off, clk a line) | 193.0 / 816.7 | 149.3 / 705.6 |
| T6 a miss, palette sprites / offset / DCalcCtrl 1 | 48.0 / 64.0 / 53.0 | 41.6 / 47.6 / 41.6 |
| T6 hot / cold, new ones of line y shaded after H(y + 1) at k 15 / 24 | 14.1 / 14.6 (no H miss) | 0 / 0 (+145 clk a line at k 15: H, W miss) |

- The RTL's store is already 16 all or nothing (FIFO replacement: the period lines jump at 17, as on the console); it
  issues in order, so nothing overtakes and H and W miss from k 15.
- The opaque costs are linear in the planes with three class steps: 39 = 19 + 4 x 5, 48 = 19 + 4 x 7 + 1, 64 = 19 + 4
  x 11 + 1, bump = 48 + 1, DCalcCtrl + 5. The plane's 4 is ceil(13 / `ALU_NM`) at the RTL's 4 multipliers; the base 19,
  the textured +1, the bump +1 and DCalcCtrl's +5 have no operation in refsw3's graph and no measured unit (translucent:
  40 for every class, DCalcCtrl +0; share2: 0.7-3.5 a plane and 1-2.5 of DCalcCtrl's 5 on the shared unit). A mechanism
  that gives them to the slope tolerance (0.1 clk an object) carries them as sizes fitted on 39 / 48 / 49 / +5, which
  rule 6 then takes out of the gate.
- The overtaking reorders runs after the sorter; the order is visible (2.2 item 1: offsKept, tspAlphaStuck, the palette
  clock) and refsw3 does not reorder, so it cannot be modelled bit-identically without a rule for where it applies.
- Both are put to the owner as PLAN D17; no RTL change, no gate, no console run in this attempt.

### 15.5 T7b: the per-class cost is the TSP's setup in every list; pre-sorted translucent is ISP-bound [M] (2026-12-10, PLAN D17 (b))

dreamcast-tests c658aa9 (pvr-tests/timemeas `-DTM_T7B`, log timemeas_run47_t7b, table 29 of tables_t6t7.txt, t7b.py,
REPORT.md "T7b"); one console run of 1 min 17 s, 1152 scenes, no hang; every scene through refsw3-offline first
(make emit, tm-t7b). Scratch: agents/mt4/t67b.

- **planes2** (T7's planes with SPAN_SORT_CFG 0x10101, and with every polygon's CacheBypass bit under 0x101): every
  number of T7's planes within 0.1 clk (opaque 39.0 / 48.0 / 64.0 / bump 49.0 / mip 48.0, +5.0; translucent 40.0-40.4;
  punch through 45 / 58 / 74; sprites alike). **Refuted**: the class cost or DCalcCtrl's +5 on the TSP cache / parameter
  fetch path.
- **trk, translucent sorted per pixel** (region entry pre-sort bit 0; every render reports ISP out of cache, the
  pictures and n 256 / 1024 agree): quads and sprites 40.0 / 49.1 / 65.1 a seen triangle, +5.0 with DCalcCtrl:
  opaque + 1.0 for every class. The ISP bit falls where opaque's does (60,462 / 65,898 / 75,312 against 60,478 /
  65,914 / 75,330): the pass is done before the TSP runs, as in opaque. **Refuted**: "the per-class part is where
  translucent runs do not pay it" (15.1 (ii) withdrawn, 15.3 corrected). The class cost and the +5 are a per-primitive
  TSP cost that every list pays when the TSP runs alone.
- **trk, translucent pre-sorted** (as T7 and every other timemeas scene): the ISP bit is 38.9 clk a seen quad (37.0 a
  seen sprite) after the twin's for every class (76,594 untextured = 565 = offset); K quads that never pass (34.00 each
  on the ISP, nothing on the TSP) after each seen primitive leave opaque unchanged (the TSP waits for the ISP's pass)
  but take the TSP's excess off pre-sorted: offset quads 40.4 -> 40.1, with DCalcCtrl 42.6 -> 40.1; sprites 39.6 /
  46.4 / 55.8 -> 38.0 for every class and DCalcCtrl. So pre-sorted a seen primitive costs the ISP ~40 (quad) / 38
  (sprite) clk beyond its compare, and the TSP's setup runs beside it, showing only above it: T7's flat 40 is
  ISP-bound. The TSP's own cycle a pre-sorted sprite, read off the K 0 sprites (19 + 38 + excess): 58.6 / 65.4 / 74.8
  (DCalcCtrl 59.5 / 69.7 / 76.2), more than the 40 / 49 / 65 the TSP takes alone [I: a per-primitive hand-over on the
  pre-sorted path].
- **Where the class cost lives**: in the TSP's per-primitive setup (store miss) sequence, the same in opaque, punch
  through and translucent; not the cache, not an opaque-only store / issue step. With share2 (15.1): of it, U / V,
  offset's planes and ~1-2.5 of DCalcCtrl's 5 use the arithmetic run starts share; mip's K and most of DCalcCtrl's +5
  do not (a step beside or serial to the shared unit). Translucent sorted per pixel adds a flat +1 to every class
  (a blend-path step [I]); punch through's +6 / +10 / +10 stay its own.
- **For D17 (a)**: D16 (a)'s premise (one setup sequence, its length by class) holds again. The base 19, textured
  +1, bump +1 and DCalcCtrl +5 still have no operation in refsw3's graph, so they remain sizes fitted on 39 / 48 / 49
  / +5 (rule 6: reported); offset 64 (4 a plane), offsets dropped 48 and mip +0 remain predictions, and the fit now
  also predicts, unfitted: translucent sorted per pixel = opaque + 1 for every class with +5 (one more constant, or a
  blend-path step), T6's miss costs, and, once the pre-sorted ISP's ~38-40 a seen primitive is modelled (an ISP
  mechanism, MT1 / MT2 side), the pre-sorted flat 40 for quads, the sprites' 39.6 / 46.4 / 55.8 and the K quads'
  38.0 / 40.0. The overtaking order question ((a1) / (a2)) is untouched: T7b does not involve the store's issue order.
- MT3 RTL not run on T7b (translucent quads 62-79 against 40 in 15.4 now read as: the RTL has no pre-sorted ISP cost
  and no overlap; sorted per pixel the console's 40 / 49 / 65 are the targets).

## 16. MT4: the TSP's setup sequence and its store (2026-12-10)

PLAN MT4 on the structure T6 / T7 / T7b pin (decisions D16 (b), D17 (a) with (a2), D18 (a)); `make timing T=setup`,
`make timing-fit T=setup`, `make timing-mutants T=setup` (tb/timing/gate.txt group `setup`, tools/timing/gate_setup.py,
tb/timing/mutants_setup.txt). What the gated list asks and the setup and the store cannot give is decision **D19** (PLAN
5), put to the owner. Scratch: agents/mt4 (r/: the runs; sim/: the store variants; gates/: the regression).

### 16.1 What the MT3 RTL did

- **Fetch-bound**: p2_tsp_pfetch took one job at a time and paid the response latency twice a primitive (the ISP word,
  then the last vertex word): 97 % busy on 1x1 quads, 38.5 / 48.4 / 51.6 a seen triangle untextured / textured / offset
  (console 39.0 / 48.1 / 64.1), the offsets-dropped and bump triangles (24 words) 51.5 (48.1 / 49.1); the setup program
  itself (20 .. 45 steps) was never the limit, DCalcCtrl +0.
- **In order**: the SRQ issued its head only, with 2 setup jobs queued at most: no overtaking (T6's hot / cold: 0 of k new
  sprites shaded after H(y + 1), H and W missing from k 15).

### 16.2 The mechanisms (ARCHITECTURE 3.7.1-3.7.3 As built (MT4))

1. **The plane sequence** (p2_tsp_setup): base `SEQ_BASE` clocks, then one slot of ceil(13 / `ALU_NM`) = 4 clocks a plane
   the class sets up (5 / 7 / 11; held by run start's use of the ALU), then the textured, bump-map and DCalcCtrl 1 steps;
   the microprogram (the values) inside it. 39 = 19 + 4 x 5, 48 = 19 + 4 x 7 + 1, 64 = 19 + 4 x 11 + 1, bump 48 + 1,
   DCalcCtrl + 5; the offset planes dropped take no slot (48); MipSelect's K only in the program (mip +0).
2. **Two primitives in assembly** (p2_tsp_pfetch): the next job's words are asked for while the last one's come back.
3. **The store's issue** (p2_tsp_store): a compacting SRQ (32 runs, unchanged); the oldest passed run whose entries are
   ready leaves first, passing at most `OT_REACH` 15 older runs waiting for their setups (T6's "up to 15"), never past a
   null / eop / eoe item; a waiting miss holds an entry and the job queue holds one job a store entry; FIFO replacement
   kept. The reach is pinned by MT3's gate: without it TM_ORDER scene 14 (8 columns and a sprite; a column's drain is ~28
   runs) has its sprite set up only after column 7's drain, and column 0's second drain, a hit, overtakes the sprite's 30
   waiting runs (one run out of order where runs 38 / 39 / 41 have none: 5 of `make timing T=order`'s checks fail, with an
   SRQ of 32, 40, 48 or 56). An SRQ of 64 or 96 kept the order too but moved MT2's gated runs left by +32 (the ISP's last
   runs leave the run queue 32 places earlier: 472.6 against 436.7), so MT4 keeps the SRQ and limits the reach
   (agents/mt4/r/order*).

### 16.3 The fits (make timing-fit T=setup, once; PLAN 0 rule 6)

The four sizes with no refsw3 operation, one after another, each on its own T7 scene (planes, run 44: (scene - twin) /
1024 a seen triangle, the B constant the same on both sides), the least |error| over the grid, p2-offline built from a
copy of rtl/v1 for every point (725 s at J 6):

| size | grid | fitted on | console | RTL at the fit | error |
|---|---|---|---|---|---|
| `SEQ_BASE` | 16 .. 22 | untextured quads (39) | 38.030 | 38.115 | +0.085 |
| `SEQ_TEX` | 0 .. 3 | 565 quads (48) | 47.062 | 47.125 | +0.062 |
| `SEQ_BUMP` | 0 .. 3 | bump quads (49) | 48.072 | 48.136 | +0.063 |
| `SEQ_DCALC` | 3 .. 7 | untextured DCalcCtrl 1 - 0 (+5) | 4.992 | 5.000 | +0.008 |

**19 / 1 / 1 / 5**, the values the RTL has (the gate fails otherwise). The plane slot is not fitted: 4 = ceil(13 /
`ALU_NM` 4), the multiplier count M9 chose; offset 64 checks it. **K is re-fitted** (PLAN 1.5's rule: a mechanism moved the
empty tile): the background's setup (39 clk now, fetch-bound ~20 before) is on the empty tile's path, bgonly's TSP bit
2723 -> 2742, so `make timing-fit` gives K = round(2998.5 - 2742) - 7 = **249** (269 before), VR_ROW 10 again (error +8, as
MT0); the 0888 / 565 / 888 tiles then 7.5 / 12.5 / 10.5 inside 0 .. 14 (timing-harness). (`make timing-fit` had been broken since
MT1 added a second fitdiff line to gate.txt: its VR_ROW step now reads group vrrow only, its K step group fit.)

### 16.4 The MT4 gate (make timing T=setup)

The scenes the group names from the `all` (dcalc), `span2` (T7 planes) and `t7b` (trk) emissions, and T6's palette clock
scenes live (setupk2 with SPAN_SORT_CFG 0 and 0x101), on one queue; then gate_timing.py (new kinds: `per`, a per-object
cost (A - B) / N from one N, within 0.1 clk an object; `fitper`, a fit's point, reported; keys may be signed sums
A - B - C + D) and gate_setup.py (T6, the RTL's palette clock at the writes' own period, 12.2408 clk, not counts /
writes, which counts the clocks before the first write: +0.4 % on scene 7). **61 + 23 checks PASS**, 42 + 81 reported:

| gated | console | RTL |
|---|---|---|
| offset quads (modulate, decal, vertex fog, mipmapped, 16-bit UV), DCalcCtrl 0 / 1 | 63.05-63.07 / 68.06-68.08 | 63.13 / 68.13 |
| offset over textured (the four offset planes) | 16.002 | 16.006 |
| offset colours 0 (planes dropped) / over textured | 47.07 / 0.006 | 47.13 / 0.009 |
| textured without a plane (decal, decal alpha, modulate alpha, 16-bit UV, SupSample, pal8), 0 / 1 | 47.06-47.08 / 52.05-52.08 | 47.12-47.13 / 52.12-52.13 |
| DCalcCtrl 1 - 0: 565, offset, bump, offsets dropped | 5.004 / 5.012 / 4.998 / 4.998 | 5.000 / 5.000 / 4.992 / 4.997 |
| bump DCalcCtrl 1 | 53.07 | 53.13 |
| sprites: untextured, 565, decal, offset (0 / 1), and each less its quad | 38.03 .. 68.07; -0.009 .. 0.015 | 38.12 .. 68.13; -0.006 .. 0.000 |
| mipmapped point / bilinear / trilinear A, slope 512 .. 1024 seen triangles, DCalcCtrl 0 / 1 | 47.99 / 47.97 / 47.98; 52.98 / 53.00 / 52.98 | 48.01 / 47.92 / 47.92; 52.99 / 52.97 / 52.97 |
| translucent sorted per pixel less opaque, quads and sprites, 3 classes, 0 / 1 | 0.977 .. 1.010 | 1.031 |
| T6: misses a line with 5 .. 16 a line | 0.00 .. 0.07 | 0.00 |
| T6: 17 .. 25 a line, clocks a primitive (every run a miss) | 48.01-48.04 | 48.00-48.02 |
| T6: a further missing column (slope over q 16 .. 24) | 47.96 | 47.98 |
| T6: a miss, palette sprites / modulate / offset / DCalcCtrl 1 / quads | 48.02 / 48.01 / 63.99 / 53.00 / 48.03 | 48.01 / 48.01 / 64.00 / 52.99 / 48.01 |
| T6: the second of two tiles' first line, less a steady one (two entries: kept) | +4 .. +15 | +46 / +18 / -19 (< 96) |

Reported (not gated): the fitted numbers in other scenes (dcalc's untextured / 565 slopes, 38.99 / 47.99 against 38.98 /
47.98); T7's mipmapped planes of one N (47.29 / 47.19 against 47.06 / 47.07: the RTL's TSP waits 84 clk once at the
render's start for the first mipmapped bilinear texture fill, MT6; the slopes above have no such constant); translucent
pre-sorted (the ISP's ~38-40 a seen primitive, T7b: an ISP mechanism; RTL 26-80); punch through (PT 58: 59.4 a seen
triangle against 57.0); T6's hot / cold (16.5), the hit costs (16 a line: 149 against 193 clk a line, run start, MT5) and
every scene's render clocks sort off and 0x101.

Departures (D19, PLAN 5), each with its number:
- **look-ahead 11.2** (analyze.py table 23, the ahead scenes): RTL 15 (the 16 entries less the block's) for every N from
  16; T6 pins the store at 16 usable, so the 11 is [I] a per-line structure of run start's (MT5);
- **the sprite table** (table 7): 1x1 39.13 a sprite (39.04), more runs or pixels a sprite 0.16-1.4 slower (run start's
  pitch across triangles, ARCHITECTURE 3.7.5, and the pixel rate: MT5, MT6);
- **the dcalcs bursts** (table 21): DCalcCtrl's +5 paid in full on 2x8 / 4x8 (console +4.7 / +1.5), the sprites' base 54
  / 57 against 44.5 / 44.4 (run start: MT5);
- **T6's overtaking** (16.5).

### 16.5 The overtaking against T6 (reported)

gate_setup.py's hotcold lines (sort off; H at x 0, k new one-pixel sprites, W over the rest of every line): new sprites of
line y shaded after H(y + 1) / W(y), console against RTL: k 4: 4.0 / 4.0 against 3.1 / 3.0; k 8: 8 / 8 against 4.1 / 3.9;
k 14: 13.9 / 14.0 against 7.3 / 6.7; k 15 .. 24: 14.1-14.6 / 15.0 against 0 / 0, and from k 15 the RTL's H and W miss
(misses a line 16 .. 25 against 14.3 .. 22.6). The RTL's look-ahead is in order and a waiting miss holds an entry, so the
look-ahead stops at the 16th pinned entry and the runs behind it (W(y), H(y + 1)) are not seen; from k 15 FIFO (or LRU)
evicts H and W while they are unpinned between their lines. A clocked model of the store (agents/mt4/sim/hc*.py; it gives
the RTL's numbers exactly in its first form) with the variants (the look-ahead blocking, skipping an unallocatable miss,
or matching every run of a window of 16 .. 32 against the store at once; allocation at look-up or at the setup's end;
FIFO / LRU) gives either T6's period tables (17 a line all miss) or its hot / cold tables up to k 14 (window 32: exactly
k), never both, and none keeps H and W from k 16. The console's rule keeps them through 24 single-use primitives a line in
16 entries while every one of 17 cyclic primitives misses: not a recency rule of these entries alone (T6 15.2 "Open"; D18:
it needs run start's issue rule, MT5, and T5's stamps). The sort-off order scenes (gate_order.py's reported lines) go from
0 to 469 runs out of raster order (console 596); the early drains of scenes 11 / 18 / 20 / 21: RTL 0 / 1 / 0 / 0 (console
2 / 5 / 2 / 2): reported, as D15 put them; MT5.

### 16.6 D14 and D15's items

- **D14** (MT2's departures moved to "the first milestone whose stage makes them TSP-free"): MT4 does not make them
  TSP-free, so nothing is re-fitted and PXQ_RUNS's upper value stays open (MT5): the 476 point (32 columns of 1x32, one
  pixel a run) has runs left 374.7 (MT2 366) against 476.1 and a pace of 10,241 clk a tile (MT2 9,008) against 7,205: 32
  primitives a line against the store's 16, every run a miss of 48 clk and a run start (the console's ~7 clk a run there
  is T6's hit and run start, MT5); the ISP's bit of seen one-pixel polygons +5,603 / +23,169 (MT3 5,002 / 22,752) against
  +5,104 / +23,753; the spanahead bursts (runs hidden 4-47 / -93 .. -15 against 20-87) unchanged: run start's pace (MT5,
  MT6). `make timing-fit T=ispq` re-checks MT2's three-point fit (16.8).
- **D15** (the early drains, moved to MT4 / MT5): with the overtaking modelled, TM_ORDER scenes 11 / 18 / 20 / 21 give
  RTL 0 / 1 / 0 / 0 runs out of order against the console's 2 / 5 / 2 / 2 (reported, gate_order.py's early lines), and the
  sort-off scenes 469 / 2 / 1 against 596 / 8 / 18 out of raster order (MT3's RTL: 0 / 0 / 0). Gating them needs the
  console's issue rule (16.5) and T5's stamps: MT5.

### 16.7 What the overtaking does to pixels (PLAN D18 (a))

A SHADE pass's runs are pixel-disjoint and the issue never passes a pass's or an entry's last item, so the overtaking
changes a pixel only through the state the TSP carries in its order (refsw3 refsw_tile.cpp, PixelFlush_tsp): offsKept,
read by a bump map without the offset bit (its light) and by vertex fog with the offset bit on an untextured polygon
(FogUnit takes offs.a, offs being offsKept there), and tspAlphaStuck (a pixel with SrcSelect, DstSelect, DstInstr 0 and
SrcInstr 1 or 4 forces every later pixel's alpha in its tile); and through what a later blend reads of such a pixel. The
testbenches follow the RTL's order:
- tsp-setup / tsp-run: each issued run is matched to the oldest equal item it may pass (tsp-run taps the issue in its top:
  t_iss_*); 115,857 / 37,626 runs issued ahead of an older one in the quick gates, every value equal.
- tsp-tile: a pixel is matched to its pass's expectation of the same index; a difference counts in the order class when
  the pixel reads offsKept or the tile's stuck alpha in a reordered pass (or after the RTL's offsKept diverged), or blends
  over a word such a difference left, and a pass end's state (tspAlphaStuck, offsKept, the buffers' hash) when only such
  pixels differ; every other difference fails. Quick gate: 5,304,037 pixels shaded out of refsw3's order, **1,247 pixel
  differences, 147 pass ends and 173 buffer words the order explains, in 7 of 326 cases** (dump_jgr_tree_shadows: two
  pass ends' offsKept, no pixel; scenegen seeds 59, 109, 118, 180, 183, 197: random bump maps, vertex fog with the offset
  bit, stuck-alpha blend modes), 0 failures. With `P2_TSP_OVERTAKE` 0 those cases pass outright (gen_109, gen_180 checked).
  Developing the class found the reader rule refsw3's comment leaves out (vertex fog with the offset bit, untextured).
- The cells are pinned in **tb/frames/order_expected.txt** (tools/gate/order_expected.py, a step of make tsp-tile, with a
  selftest; as races_expected.txt): a case that enters or leaves, or whose counts change, fails. Console evidence: the
  scenegen seeds have none; dump_jgr_tree_shadows has no pixel difference.
- make frames (p2-offline against refsw3-offline, whole renders): the same scenegen seeds and no other case differ: 59,
  118, 197 in all five configurations, 109 and 183 under +vramvary (17 renders, 4-273 words); every test page and dump of
  the subset equal. With `P2_TSP_OVERTAKE` 0 every one of them is equal (agents/mt4/r/ot0frames), so the order alone makes
  them differ, and tsp-tile classifies the same seeds pixel by pixel. They are pinned in the same list (frames lines);
  tools/gate/frames_cmp.py puts a listed render, and the renders after it in its case, in their own class, and
  order_expected.py --gate frames fails a render that enters or leaves the list or whose count changes. frames-hw (the
  console's archived pages and readbacks): 16.8.

### 16.8 The regression, the starting table, the races lists and the games chart (agents/mt4/gates/results.txt)

On the final RTL (SRQ 32, `OT_REACH` 15, K 249), one gate at a time under the gate lock, J 16 (2026-12-10/11):
- **Quick gates PASS**: lint, scaffold, fp, isp-edge, isp-depth, isp-setup, refglue-selftest, isp-tile-op, isp-tile, sort,
  tsp-setup, tsp-run, tsp-tile (1,631 s; 16.7), wout, timing-harness (K 249: the 0888 / 565 / 888 tiles 7.5 / 12.5 / 10.5),
  `timing T=isp`, `T=ispq` (20 checks; the runs left 440.6 / 434.1 / 434.1 / 434.2 as MT2's), `T=order` (122 checks), `T=setup` (61 + 23), frames-hw
  (7,726 s: every console archive equal wherever refsw3 is: 237 tests, 185 sets, 786 hw.png frames, 63 vram_out; no
  order-class cell among them). make frames: the 17 scenegen renders of 16.7 differed (the list did not exist yet); rerun
  with tb/frames/order_expected.txt: **PASS** (6,077 s; 881 renders a configuration, 0 differ outside the race and order
  classes, order-expected 17 of 17 listed renders reproduced), and tsp-tile again with its order-expected step: PASS
  (2,163 s; 7 of 7).
- **Mutant gates PASS**: timing-mutants T=setup 8 of 8 (store-15 first as a 15-entry store, which hung on the dcalc
  scenes: job pointers of a non-power-of-two queue; redefined as entry 15 never taken: caught, 380 s), T=order 6 of 6,
  T=isp, T=ispq, timing-harness-mutants, tsp-setup-mutants (head-before-ready and pfetch-no-swap re-pointed at the new
  code), tsp-run-mutants, tsp-tile-mutants, sort-mutants, frames-mutants, fp, isp-edge, isp-depth, isp-setup, refglue,
  isp-tile-op, isp-tile, wout. frames-unit-mutants (~4 h) not rerun.
- **Fits**: `timing-fit T=setup` PASS (19 / 1 / 1 / 5), `timing-fit T=ispq` PASS (re-check, not re-fit: RUNQ_N 305, PXQ_PIX
  192, sum 23.46; PXQ_RUNS 48 tied over 24 .. 128 as in MT2), `timing-fit` (MT0: VR_ROW 10, K 249).
- **The sampled -full gates** were not run: the milestone ends in D19 (PLAN 5), so they run once on the version the owner
  accepts (rule 10).
- **The starting table** (make timing-report, 1,344 s; build/timing/report/table.txt): 6,381 scenes, **128 in 0 .. 14** (MT3
  130), **5,523 slower** (5,337), **686 faster** (870), 44 without a console number: the RTL's TSP was faster than the
  console's on many small-primitive scenes (offset 51.6 against 64, the fetch-bound textured classes) and now sets up at
  the console's lengths, while run start, the pixel pipe and the write-out (MT5-MT7) stay slower; K 249 moves every
  residual by +20. order.py --fit on the RTL's order run as MT3's.
- **The races lists** unchanged: 1,637 run-variable cells, 1,690 expected misses (T11 7, T12 1,683); 5,492 of 7,319 cells
  equal to the console.
- **The games chart** (agents/sim-vs-hw, sim-vs-hw-r8-mt4): 63 scenes, median **1.689x** (MT3 1.689x), **3** within +-10 % (MT3
  3), total 1.706x (1.707x), min 0.800 max 2.331; against T17's display-off times (62 scenes) median 1.731x, 2 within
  +-10 % (MT3 the same). Whole frames are bound by run start, the pixel pipe and memory (MT5-MT7), not the setup.
- **No console run**: T6 / T7 / T7b's archived logs (runs 44-47) sufficed for the fits and the gated values; the
  order-class cells are synthetic (scenegen) or picture-equal (dump_jgr_tree_shadows), with no console archive to check.

## 17. D19 (c) on the console: part 1, part 2, part 3: the extent rule, the store size, the sorted rows (2026-12-11) [M]

PLAN D19 (c): the probe (dreamcast-tests pvr-tests/timemeas `TM_D19`, d19.py; predictions written before the run in
agents/mt4/d19/predictions_rev3_head.txt and predictions_rev2_head.txt) on the console, after a clean refsw3-offline
check (840 T + 456 O renders, every one ending; d19.py --check 99 scenes, 0 bad; SPAN_SORT_CFG only 0 / 0x101 /
0x10101). Logs dreamcast-tests fit/timemeas_logs/timemeas_run48_d19_part1.log (part 1, complete, 54 s) and
timemeas_run49_d19_part2_incomplete.log; tables pvr-tests/timemeas/tables_d19.txt; REPORT.md "D19 (c)".

**Part 2, first try (run49), stopped two seconds in** while printing scene 24's rows: the owner had restarted the
console by mistake at that moment (not a hang). After the power cycle part 2 was run again in slices (main.c `D19_CFG`,
`D19_SI0` / `D19_SI1`; the slices emit exactly part 2's stream: identical D / O / R lines through refsw3-offline):
run50-53 = all of SPAN_SORT_CFG 0 (complete, 8-13 s each); run54 = 0x101 ids 1000-1083 **stopped** printing scene
1016's rows (ids 1000-1015 read); run55 (0x101 ids 1084-1117) was uploaded and never started. Console work stopped
there (the console needs a power cycle). **After the owner's power cycle** the rest ran in small slices, one at a
time, each log checked before the next upload: run56 (liveness, cfg 0 ids 0-5 again, 9 s), run57 (part 3, ids 118-150,
9 s), run58-65 (0x101 ids 1016-1117, 12-13 ids a run, 8 s each), run66-74 (0x10101 ids 2000-2117, 13-14 ids a run,
7-10 s each); all 19 complete, no stop. Every id of part 2 and part 3 is measured. Results in 17.5-17.7; REPORT.md
"D19 (c)"; tables pvr-tests/timemeas/tables_d19.txt (log 1 = runs 50-54 + 57-74, read as one log; a summary of
table H by SPAN_SORT_CFG at its end).

### 17.1 (i) The look-ahead (d19a; sprites ahead = N - (DCalcCtrl 1 - 0) / 5, mean N >= 16)

| cell | 0x101 | 0x10101 | sort off | NA + B / NA + BS (SRQ <= 32) | MT4 RTL |
|---|---|---|---|---|---|
| 1x1 bursts (b0 u0-u2, b1 u0) | 10.3-11.3 | 8.9-11.5 | 13.3 (u0) | 11-12 | 9.7-15.7 |
| b2 u0 (64 block runs) | 6.6 (sd 5.1) | 3.6 | | 3.6 | 12.9 |
| b3 u0-u3 (248 runs) | 0.6 / 2.2 / 4.9 / 8.9 | 0.05 / 1.0 / 0.1 / 0.03 | | 0 | 20-24 |
| b0 u4 (1x2) | 9.6 | 9.4 | -13.1 | -8 / -13 | 15.1 |
| b0 u6 (1x2, two line pairs) | 9.4 (N 20 8.3) | 8.6 (N 20 7.3) | -12.4 | 10.0 / 5.6 (N 20 20 / 11) | 15.2 |

- **Placed**: about 11 single-line primitives set up ahead in every sorted configuration, with or without the TSP
  cache (the MT4 RTL's 15 is 4 too many; sort off 13.3). With the cache bypassed the run window behaves as SRQ <= 32
  runs (b2 3.6, b3 0, exactly the prediction).
- **Refuted**: "the limit is storage only, so the cache changes nothing": with the cache on, b2 and the cut block's
  later bursts read 2-9 sprites higher than bypassed. And the store knee for multi-line bursts (u4 at N 16, u6 at
  N 32): sorted, 1x2 bursts never thrash (N 32 still 8-9); sort off they thrash from N 10-12 in u4 and u6 alike.
- **Open**: NA + B against NA + BS. Sort-off u4's -13.1 is NA + BS's number, but u6 fits neither (sorted N 20 7-8
  against 20 / 11; sort off no knee shift). What the sorter changes for 1x2 bursts is a sorter / run-start question
  (MT5), not the store's.

### 17.2 (ii) / (iii) The sprite table and the DCalcCtrl bursts (d19s)

- SP-burst (a per-sprite setup burst; cuts add nothing) **refuted**: 8 cheap-shadow cuts add +22.1 / +31.8 / +57.5
  (untextured 4x4 / 2x8 / 4x8; 565 +31.0 / +42.2 / +78.0) a sprite, not 0.
- SP-pitch (the cell becomes run start's pace) **refuted as stated**: its cuts are +27.6 / +22.2 / +88.8, and its "the
  +5 hides behind the runs" fails: DCalcCtrl adds +9.9 / +11.8 / +6.0 under cuts (no cuts +4.9 / +4.4 / +1.6). The MT4
  RTL's growth (+8.8 / +10.0 / +7.3) is the console's shape; its cells are too slow without cuts (42.2 / 54.3 / 56.6
  against 39.8 / 44.7 / 44.3) and its cut costs too high on 4x4 / 2x8 (+40.4 / +44.8).
- 0x10101 is within 1-3 clocks of 0x101. Sort off every multi-line sprite thrashes: 1x4 153.0, 1x8 305.9 (RTL 156.3 /
  312.5), and also 4x4 132.0, 2x8 246.7, 4x8 234.4 a sprite where the RTL reads 42.0 / 72.8 / 64.3.

### 17.3 (iv) Hot / cold with H and W elsewhere (family 1, ids 0-23, sort off)

No re-use misses (-0.10 .. +0.08 a line; pos 3, H at x 0 with the new ones last, 0.16-0.23) at k 8-24, per 1 / 2 / 4,
H anywhere on the line; H and W are shaded before 14-15 waiting first-use runs at every k (the live NA predictions: 0
and ~15). The MT4 RTL reads 1.1-2.1 misses a line and passes 0-6 on the same scenes: its every-primitive store and
~k / 2 overtaking are refuted here as on T6 (16.5).

### 17.4 What MT4 can take now, and what is still missing

Usable: look-ahead ~11 (not 15) for one-line primitives, independent of the cache; overtaking up to ~15 waiting
first-use runs with H / W anywhere on the line; the sprite cells' times, cut costs and DCalcCtrl growth (the measured
numbers for MT4's gated sprite table and dcalcs bursts, (ii) / (iii); the RTL does not meet them: PLAN D21); from part 2 (17.5): the store keeps a multi-line primitive only when it
reaches the tile's last line (everything that ends inside the tile misses on every line), survival over 55 setups,
and K-OWN for the kept offset colour. From part 3 (17.6): E-BOTTOM exactly (kept iff the primitive reaches line 31,
any start or height), 16 kept entries, one-line primitives take none, a cyclic re-use of n > 16 misses n of n. From
the sorted rows (17.7): the cost of bypassing the cache by tile time (0x10101 - 0x101: -0.07 .. +1.63 a line); the K-OWN
pixels are the cache's: with the cache bypassed the console reads exactly as refsw3. (The sorted rows' "no re-use misses
at 0x101" is a property of the order, not store evidence: 17.7.) Still open: the replacement policy among live
kept entries (every candidate predicts n of n once ~11 set-ups ahead are pinned), and the exact issue rule beyond the
overtaking.

### 17.5 Part 2 sort off (runs 50-53) against the hypotheses

| hypothesis / question | console | MT4 RTL | status |
|---|---|---|---|
| NA (multi-line primitives kept across their lines) | 1x2 misses on both lines (re-use k / 2 exactly, k 8-24); 1x4 every line (6.00 / 8.73 of 8 / 9); 1x16 on lines 0-15 every line (13.6-16.1 a line), on 16-31 hit (3.3-4.5, the runs' bound); full height never (0.00-0.06) | keeps them all (0.00) | **refuted as stated**: kept only when the primitive reaches line 31 (E-BOTTOM, pinned by part 3: 15 / 15) |
| the bounding box sets the extent | 1x1 with the box into the next line: 0.00 / -0.23 | 2.1 | refuted (pixels, not the box) |
| family 6, 12 store hypotheses (lru / fifo / slru / plru / nru / rand x na / nafree) | r = 1.00 (k / 2) + 0.13 on all 34 scenes (residual <= 0.15); probe - matched -0.09 .. +0.16; spread (max - min of 4) median 0.05, max 0.39 | r = k / 2 + 1.6 / 2.1 | **all refuted** at d <= +24 (short 0.72-1.17); the */nafree fit only at d +46.4 .. +48.8 = the 1x2's second line misses. Replacement among live entries: not placed by family 6 (no 1x2 lives past its first line); part 3 family 2: 17.6 |
| review 3 P1 (a k >= 8 step read as a policy) | one straight line k 2-12, probe = matched | | does not arise |
| review 3 P2 / P3 (lru / plru, fifo / nru, fifo / rand; the policy under freeing) | | | moot for these scenes; part 3 family 2 (17.6) cannot separate them either: still open |
| family 2, several hot ones (h 4 / 8, k 4-20) | 0.00-0.06; pass 14-15 | 2.6-9.1 misses a line | kept full-height entries: consistent |
| family 3, survival (M back after 7-55 setups) | HIT in all 18 scenes | 0.8 a line | consistent with kept-until-the-tile-ends |
| family 4 pixels, K-SHADE (refsw3) / K-SETUP / K-OWN | W shows line 0's last setter on every line (fine -2 / -3 / -4 / +3 cycling, coarse raw 02 = line 0, 29 / 29 lines, k 4-20, H a setter or not) | +0 / -1 by line pair | **K-OWN decided**; K-SHADE and K-SETUP refuted. refsw3 reads +0:k-1 (the same line): a pixel difference refsw3 must model (D18) |
| stuck alpha (v 3 / v 9) | W 0 from line 18, H(17) 0x80, 14 zero lines | W 0 from 16, W(16) 0 | refsw3: from 16, H(17) 0, 16 lines: a second refsw3 difference |
| 0x101 / 0x10101, all 118 scenes | 17.7 | 17.7 | reported (no prediction) |

### 17.6 Part 3 (run57, sort off, ids 118-150)

Offline-checked before the run (refsw3-offline: 33 O renders, "T end", empty stderr; d19.py --check of the
own-colour build 33 / 33; SPAN_SORT_CFG 0 / 0x101 only). It replaced the review's family 6 part 3, whose questions
part 2 had made moot; it did not go through a design review.

| question | console | status |
|---|---|---|
| family 7: which extents are kept (12 columns 1 x h from line y0, W over the rest; table E, kept = 1 every column re-used without a miss, 0 none) | (y0, h) = (0,32) (1,31) (2,30) (16,16) (24,8) (28,4) (12,20) (8,24), all ending on line 31: kept 0.90-1.16; (0,31) (0,30) (0,16) (8,16) (16,15) (23,8) (0,24), ending on 30 or above: -0.04 .. +0.03 | **E-BOTTOM decided** (15 / 15): kept iff the primitive reaches the tile's last line; a rule by height (1x4 from 28 kept, 1x31 from 0 not) or by start refuted |
| family 2, h 12-28 full-height hot columns + W (h + 1 kept primitives), k 0 new 1x1s a line | h 12 / 14 / 15: 0.00; h 16 / 17 / 18 / 20 / 24 / 28: 17.01 / 17.94 / 18.95 / 21.00 / 25.02 / 29.00 misses a line (= h + 1: every one, every line) | **16 kept entries** (h 15 + W fit, one more thrashes all); T6's "16 all hit, 17 all miss" confirmed up to 29 |
| the same with k 2 new 1x1s a line | 0.00 up to h 15, then 17.02 / 18.03 / 19.02 / 21.01 / 25.02 / 29.01 | one-line primitives take no kept entry (they do not reach line 31) |
| the victim among live kept entries | n of n misses for a cyclic re-use of n = 17-29 | without look-ahead: LRU / FIFO / NRU (clock) give n of n, random 1.9 / 3.7 / 5.9 / 8.9 / 15.3 / 21.4 and tree PLRU 15.4 / 17.8 (n 17 / 18): both would be refuted. With ~11 set-ups ahead pinned (agents/mt4/d19 store_model.py, fam6_search.py ROB_QUICK, 12 settings, rand over 4 seeds) **all six policies predict n of n exactly**: **not decided** (model-relative); the review's undecided pairs (lru / plru, fifo / nru, fifo / rand) stay undecided (the cross-check's pinned-window model, agents/mt4v/d19x pin.py, n 17: 11 ahead and none behind random 5.5 a line, MRU 3.4; 11 ahead + 3 behind random 11.5; 11 ahead + 4 behind, or 15 ahead, every policy 17: so n of n refutes random, MRU and tree PLRU unless ~15 of the 16 are pinned at every eviction, e.g. until shaded, the condition the RTL's pins to P10 supply) |

### 17.7 The sorted rows (0x101: run54 ids 1000-1015 + run58-65; 0x10101: run66-74)

No prediction was made for these (review P4: no model simulates the sorter); read against the MT4 RTL, which clocks
0x101 and 0x10101 identically. Re-use misses a line from the counter (model-relative when sorted):

| scenes | 0x101 console | 0x10101 console (cache bypassed) | MT4 RTL (both) |
|---|---|---|---|
| family 1, hot / cold elsewhere (0-25) | -0.77 .. +0.33 | 0.22-0.51 (1.07 once, id 2009) | 0.29-0.66 |
| family 2, several hot ones h 4 / 8 (26-35) | -0.09 .. +0.21 | h 4: 0.58-0.98; h 8: 0.68 / 0.93 / 0.98 / 1.44 / 1.83 at k 4 / 7 / 8 / 12 / 16 | 0.82-2.21 |
| family 3, survival (36-53) | 0.21-0.31 | 0.33-0.43 | 0.31-0.34 |
| family 5, 1x2 / bbox+1 / 1x4 / 1x16 columns (67-82) | -0.82 .. +0.15; columns 0.00 | 0.00-0.50; columns 0.00 | 0.00-0.66 |
| family 6 (84-117) | -0.02 .. +0.18 | 0.37-0.58 | 0.64-0.66 (probes) |

- 0x101: the counter reads no misses on what thrashes sort off (1x2, 1x4, 1x16 on lines 0-15), but that is **a
  property of the order, not of the store** (the independent cross-check, agents/mt4v/d19x): sorted, the sorter shades a
  multi-line primitive in a few vertical visits (visits sort off / 0x101 / 0x10101: 1x2 2 / 1 / 1, 1x4 4 / 1 / 1, 1x16
  16 / 2 / 2, full columns and W 29-33 / 3-9 / 3-9), so there is almost no line-to-line re-use to miss; the counter
  counts first-use runs in raster order and is not meaningful there (its negative values, and 1.07 on scene 2009, are
  artefacts). The order-free measure is tile time: sort off - 0x101 3.6-13.4 misses a line on the thrash scenes (family
  6: k / 2 + 0.0-0.3), what the sorted order removes.
- 0x10101 - 0x101 by tile time: -0.07 .. +1.63 a line (family 2 h 8: 0.62 rising to 1.63 with k): the cost of bypassing
  the cache. The MT4 RTL (16) sat near the 0x10101 column, i.e. it clocked 0x101 as if the cache were bypassed.
- **Pixels (table P, family 4): at 0x10101 the console equals refsw3 (and the RTL) exactly**: W is re-set up
  periodically (k 4: setters of lines 0 / 23; k 8: 0 / 12 / 24; k 14: 0 / 7 / 14 / 21 / 28; k 20: 0 / 5 / 10 / 15 /
  20 / 25 / 30, the cross-check's decode (the probe's first listing lacked 28 and 0 / 25 / 30); k times the period is 92 /
  96 / 98 / 100 set-ups: once per sorter window of 96; fine and coarse codes agree 29 / 29). **At 0x101 the console reads K-OWN** (line 0's setter on all 29 lines, as sort
  off), refsw3 the periodic pattern. So the kept offset colour is the TSP cache's copy of W's set-up; refsw3 behaves as
  if the cache were bypassed. For D18 / the owner's rule: refsw3 must keep a cached primitive's set-up (offset colour)
  while the cache is on (0x101 and sort off), and re-set up as now when it is bypassed.
- Stuck alpha (v 3 / v 9): 0x101 and 0x10101 both read W alpha 0 from line 24, 8 zero lines, H(17) / W(16) 0x80, the
  same as refsw3 there; only sort off differs (console from 18 / 14 zeros, refsw3 16 / 16).

## 18. MT4 on what D19 (c) pinned: the kept and the transient set-ups (2026-12-11)

PLAN D19 (c) "As decided": MT4 taken up again on the probe's conclusions that the independent cross-check confirmed
(17; agents/mt4v/d19x): E-BOTTOM, 16 kept entries, one-line primitives take none, the cache bypass's pixels and re-setups,
the stuck alpha, and the caveats (E-BOTTOM by the line, not by W; the replacement among live kept entries tied once
~15 of the 16 are pinned at an eviction). Scratch: agents/mt4/d19 (rtl4 .. rtl6, b3: the RTL's runs of the probe),
agents/mt4/t6n, agents/mt4/gates (results2.txt).

### 18.1 What changed against MT4 as built (16), and why

| part | MT4 as built (16) | now | the probe's numbers that decide it |
|---|---|---|---|
| which set-ups the store keeps | every one (16 entries, FIFO among unpinned) | **kept** entries (16) only for a run whose primitive reaches the tile's bottom edge; every other set-up **transient** | family 7 (E-BOTTOM 15 / 15: kept iff the column reaches line 31, any start or height); family 2 (h + W: 0.00 up to 16, h + 1 from 17, with k 2 new ones a line the same: one-line primitives take none); family 1 (H / W anywhere: 0 re-use misses, RTL before 1.1-2.1) |
| the rule for kept | - | a corner of the primitive at or below the tile's bottom edge (its bottom-most corner's floor(y) past row 31, p2_isp_setup's `bot` from RowRange's corners), carried with the rows (p2_isp_raster `row_bot`) into a bit beside tagA (p2_isp_buf `k_bot`) and to the run (p2_isp_cut `keep`) | family 7: 1x31 from row 0 (its corner at y 31) not kept, 1x4 from 28 (corner at 32) kept: not RowRange's last row (31 for both: the half-row rule), read 1.26 for the 1x31; family 1 per 2 / per 4 (H overdrawn on odd lines, row 31 included, by one-pixel sprites sent later) kept on the console (0.01-0.02 a line): not the final visibility of row 31, which read 0.61 / 0.37 with H passing 0.0 instead of 13.7-14.6; **offspersist** (fit/hw, console = refsw3): a 32x32 quad's upper triangle (last pixel row 30, a corner at (0, 32)) is kept with its strip: a rule by the pixels of row 31 set it up again every line and the reader overtook it (347,924 of 3,993,600 checks differing, refsw3 equal there) |
| a transient set-up found again | - | only by one of the **last two keys of its volume** looked up (`lt`, two registers a volume) | sort off a 1x2's second line, a 1x16's next line miss every time (families 5 / 6; the nearest such re-use has three or more other keys between); sorted (0x101) the counter reads no misses, but the sorter shades a multi-line primitive in 1-9 vertical visits (the cross-check), so that is the order's doing, not store evidence; d19a b 3 (a sprite cut into 31 runs a line by cheap-shadow sheets, its volumes alternating): one register for both volumes set every run up again, 13,810 clk a tile against the console's 2,097; a register a volume 3,481. The depth 2 is [I]: under offset sort the sorter drains a strip's triangles together, two alternating line by line (a quad's two); with one register a volume each of them was set up again at every run, and the games chart went from 1.689x to 1.863x (sonic_title 1.21x -> 1.88x, menu 1.24x -> 1.59x: whole-frame console times); two give 1.706x (sonic_title 1.21x). No gated check separates 1 and 2 |
| waiting misses | each held one of the 16 entries | each holds one of **16 transient places** (`P2_TSP_TIDS`) from its look-up to its runs' last read; a kept miss a kept entry as before | T6 hot / cold: k new ones shaded after H(y + 1) / W(y) = k up to 14, 14.1-14.6 / 15.0 from 15 (RTL before ~k / 2, and H / W missed from k 15); family 1: H / W passed 13.7-15.8 (16 = the reach of 15 + the run shaded; OT_REACH unchanged) |
| set-ups done ahead | as many as entries free (15) | **12 transient rows** (`P2_TSP_TROWS`) hold the words; a row is bound to a place when p2_tsp_pfetch takes its job | d19a 0x101 b 0-1 u 0-2 (N >= 16): the median 10.90 sprites ahead (REPORT table 23: 11.2; "about 11 or 12 set-up primitives ahead", "more than about 12 different triangles on a line"). 12 is REPORT's stated depth, not fitted on the gated cells (PLAN 0 rule 6): the gate checks it (RTL 11.21) |
| SPAN_SORT_CFG bit 16 (the TSP cache bypassed) | not modelled (0x10101 clocked as 0x101) | **no kept entries** (every set-up transient) | 0x10101: W set up again once a sorter window (k x period 92-100 set-ups), its readers' pixels refsw3's sorter order exactly (table P); family 2 h 8 0.7-1.8 misses a line more than 0x101 |
| replacement among unpinned kept entries | FIFO | FIFO (unchanged) | part 3's n of n (n 17-29) is given by every policy once ~15 of the 16 are pinned at each eviction (the cross-check's pinned-window model); the RTL's pins last to P10 |
| the overtaking | the oldest ready passed run, at most `OT_REACH` 15 waiting runs passed, never a boundary item | unchanged; after MT4's verifier a run that reads or loads offsKept never passes a waiting run (`P2_TSP_OT_ORDER`, a stop-gap [G]) | T6 / D19 hot / cold (above); the order class: D19 family 4's readers sort off / 0x101 read K-OWN on the console, which no order gives: the RTL keeps refsw3's (18.3, D20 (1)) |
| the job queue | one a store entry (16) | one a place (32: never full); its pointers wrap at the queue's length (2026-12-12: the tids-8 mutant's 24 places hung p2-offline with free-running 5-bit pointers; the same logic at 32) | - |

The store's RAMs grow from 16 to 28 entries (16 kept + 12 transient rows; the die: ARCHITECTURE 3.12 MT4 rework). The
kept / transient split needs no table of its own in refsw3's sense: refsw3's fpuCache (32, direct-mapped by the
parameter offset, cleared at every region array entry) is a functional cache only and has neither.

### 18.2 The gate (make timing T=setup)

The group's scenes and T6's as before (16.4), and now the D19 probe's: d19t (a stream: the look-ahead d19a and the sprite
cells d19s) and d19o (live, the palette clock, one item a SPAN_SORT_CFG), checked by tools/timing/gate_d19.py against the
console's archived logs (runs 48, 50-54, 57-74) through dreamcast-tests' d19.py (the same geometry, runs and counters on
both sides). **310 checks PASS** (gate.txt 61, T6 37, D19 212: after MT4's verifier the kept offset colour's readers sort
off / 0x101 against refsw3, 28 more, and the bypass's passed counts at 0x10101, 65 more), 405 reported (42 + 67 + 296); 6-25 min at J 16 (2026-12-13, with the bypass check: wall 1,446 s, CPU 21,586 s, utilisation 93 %).

| gated item (PLAN MT4 / D19) | console | RTL now | RTL before (16) |
|---|---|---|---|
| (i) look-ahead: d19a 0x101, blocks b 0 / 1, bursts u 0-2, N >= 16, median of 30 cells | 10.90 | 11.21 | ~15 |
| (iv) T6 hot / cold, new ones shaded after H(y + 1) / W(y), k 1-14 | 1.0-13.9 / 1.0-14.0 | k / k | ~k / 2 |
| (iv) the same, k 15-24 | 14.1-14.6 / 15.0 | 15.0 / 15.0 | 0 / 0 |
| (iv) T6 hot / cold: misses a line (H and W never) | <= k | k (+0.00-0.03) | 16-25 from k 15 |
| (iv) D19 family 1 (H / W anywhere, per 1 / 2 / 4): re-use misses a line; H / W passed | -0.07-0.13; 13.7-15.8 | 0.11-0.20; 14.9-15.0 | 0.36-2.12; 0-6 |
| E-BOTTOM (family 7, 15 scenes): kept | 15 / 15 as E-BOTTOM | 15 / 15 the same side (kept 1.26-1.37 / -0.02-0.00 against 0.90-1.16 / -0.04-0.03) | every column kept |
| 16 kept entries (family 2, h 4-28, k 0 / 2-20): re-use misses a line | 0.00-0.06; 17.01-29.01 | 0.00-0.68; 17.15-29.16 | 2.6-9.1 (h 4 / 8) |
| survival (family 3, M back after 7-55 set-ups) | -0.01-0.09 | 0.17-0.18 | 0.8 |
| extent (family 5: 1x2, bbox + 1, 1x16, 1x4) | 0.00-12.01 | 0.20-12.22 (each within 0.6) | 0.00-14.13 (the columns all kept) |
| T6 period tables, miss costs, re-miss, kept across entries (16.4) | as 16.4 | as 16.4 (16 a line 0.00, 17-25 48.00-48.02 a primitive) | the same |
| the order's pixels: the stuck alpha (v 3 / 9) sort off / 0x101 / 0x10101 | from line 18 (14 zero lines) / 24 (8) / 24 (8) | the same, all six | 16 (16) sort off (refsw3's) |
| the order's pixels: family 4's readers with the cache bypassed (0x10101, 14 scenes x 29 lines) | refsw3's sorter order | 29 / 29 lines each | 29 / 29 (no overtaking was in-order there by chance: none of its hits overtook) |
| SPAN_SORT_CFG bit 16: the re-used primitives' passed counts with the cache bypassed (0x10101, families 1, 2, 3, 5: 65 scenes) | 0.0-1.0 (no hit overtakes a miss) | 0.0 on all (within 1.5) | 0x10101 clocked as 0x101 (9.8-14.0) |
| the order's pixels: family 4's readers sort off / 0x101 (28 scenes x 29 lines), against refsw3 4f3efe15 (the console's K-OWN: D20 (1)) | K-OWN (line 0's setter) | refsw3's, 29 / 29 lines each (`P2_TSP_OT_ORDER`) | its own clocked order (equal to neither; reported) |

(Every number above is the final rule's, a corner at the bottom edge; the first rework read the pixels of row 31 and gave
the same D19 / T6 numbers, but failed offspersist: 18.5.)

Tolerances: re-use misses 0.75 a line for families 1 / 2 (d19.py's counter reads a line longer than its runs' bound as
misses: the RTL's set-ups wait ~3.7 clk for every hit's run start on the shared ALU, +0.6 at h 8: run start, MT5), 0.5 /
0.6 for families 3 / 5, H / W passed 1.5, the look-ahead 1.0 (the RTL's 565 block is about four times slower than the
console's, its texture path, MT6, so single cells move by several sprites between successive N: the median, not the
mean). E-BOTTOM is gated as the side of 0.5 (the kept value itself is the hits' pace: run start, MT5).

Reported, and **not met** (PLAN D21, for the owner: the probe pins them and does not place them outside MT4's stage;
the round before this one moved them to MT5 without a decision): (ii) **the sprite table** (d19s): 1x1 39.1 / 48.1 a sprite (console 39.0 / 48.1); sort off every multi-line
sprite now thrashes as on the console (untextured 1x4 156.3, 4x4 142.8, 2x8 253.4, 4x8 252.5 against 153.0, 132.0,
246.7, 234.4; before 156 / 42 / 73 / 64); sorted the cells with more runs are still slower (4x4 / 2x8 / 4x8 42.2 / 57.7 /
56.6 against 39.8 / 44.7 / 44.3) and the cheap-shadow cuts cost more (+40.4 / +41.4 / +74.2 against +22.1 / +31.8 /
+57.5) [I: the setup's and run start's shares of the shared ALU, run start's pitch: D21]. (iii) **the dcalcs bursts**:
DCalcCtrl 1 adds +5.47 / +5.00 on 2x8 / 4x8 against +4.42 / +1.56: the +5 does not hide behind the runs while run start
holds the ALU the setup needs [I, D21]. The look-ahead's other cells: b 2 (eight block primitives in use on line 23) 0x10101 3.0-3.6
on the console, RTL 11.3-11.7 (the RTL holds one row for the block, the console about eight: the sorter / run-start
question 17.1 left open; D21); b 3 (the cut block, run-start paced) console 0.05-8.9, RTL 1.6-25 (the RTL's cut block is
~1,400 clk a tile slower, so the burst's set-ups hide behind it; D21); sort off (cfg 2) u 4 / u 6 (1x2
bursts) thrash on both sides (-13 / -10 against -4.4, the RTL's cells noisy by its texture path). The hits' pace (T6, q
hits a line: the RTL 144.1 clk a line at q 15 against the console's 193.0, faster; D17 (a)'s crowded lines, reported). The sorted rows of every family (0x101 / 0x10101): 0x101 re-use 0.17-0.45
against -0.82-0.33, line clocks within 0-25 clk; the bypass's re-setups (0x10101) 0.2-1.8 a line on both sides.

### 18.3 The order's pixels against the console (PLAN D18 (a); D20)

The probe's pixel scenes are the only console evidence on the order-dependent cells (tb/frames/order_expected.txt's
cells are scenegen seeds, 16.7). Against them (after MT4's verifier, 2026-12-12; 18.6):
- **the stuck alpha** (family 4 v 3 / 9: a pixel with SrcSelect, DstSelect, DstInstr 0 and SrcInstr 1 / 4 on line 16
  forces every later pixel's alpha): sort off the console's W turns 0 from line 18 (14 zero lines), refsw3's from 16; the
  RTL shades in the console's order and reads **18 / 14 exactly** (the overtaking passes the setter's run with H(17)
  and W(16..17), as the console does). Sorted (0x101 / 0x10101) all three read 24 / 8. Gated against the console
  (gate_d19.py pixels, every configuration). The RTL differs from refsw3 here only through the order (PLAN D18 (a)), and
  refsw3 has to take the clocked order to match (D18 (b), PLAN D20 (2)). The remaining order cells of
  tb/frames/order_expected.txt (scenegen seed 149: tsp-tile 185 pixels, frames 57-104 words a configuration) are this
  kind only (a variant that also held the stuck-alpha setter in order left 30 of 185, all stuck alpha: a run that passes
  the waiting setter, or that it passes, changes later pixels' alpha).
- **the kept offset colour's readers** (family 4 v 0 / 1 / 5 / 7 / 8): with the cache bypassed (0x10101) the console
  reads refsw3's sorter order, and so does the RTL (29 / 29 lines in all 14 scenes; gated against the console). Since
  the order class (below) a reader never overtakes, so the readers no longer show whether bit 16 is honoured: with it
  ignored (mutant bypass-ignored) they stayed equal and the mutant survived timing-mutants T=setup (2026-12-13, 15 of
  16). What shows bit 16 is the overtaking itself: with the cache bypassed no re-used primitive hits, so none passes a
  waiting miss, and the console's passed counts are 0 (families 1, 2, 3, 5 at 0x10101; 10-14 at 0x101). gate_d19.py
  gates them (65 checks, within 1.5; the RTL 0.0 on all, the console 0.0-1.0) and the probe runs those scenes: the
  mutant fails all 65 (passed 9.8-14.0). Sort off and 0x101 the console reads **K-OWN**, line 0's setter on all 29 lines, the TSP
  cache's copy of W's set-up: no shading order gives it. MT4's first rework read them in its own clocked order (sort off
  one line's setter a line, k 8 "-1:0" on 29 / 29; 0x101 3-21 of 29 lines equal to the console), equal to neither refsw3
  nor the console: the verifier's point 2. Now a run that reads or loads offsKept never overtakes (`P2_TSP_OT_ORDER`,
  ARCHITECTURE 3.7.1 "Order class"), so those runs keep the sorter's order and the RTL's readers are refsw3's on every
  line of all 28 scenes (gated against refsw3 4f3efe15: tb/timing/d19_refsw3_readers.txt, written from refsw3-offline's
  run of the same emission). The console's K-OWN stays a refsw3 difference: PLAN D20 (1) (refsw3 first, then the RTL
  with the pin, and the class dropped).

### 18.4 D14 and D15's items

- **D14** (to the first milestone whose stage makes them TSP-free): the rework leaves them where 16.6 put them. The 476
  point (32 columns of 1x32, one pixel a run) has 32 full-height primitives a line, all kept and twice the 16 kept entries,
  so every run is still a miss of 48 clk: runs left 374.7 (MT4 as built 374.7) against 476.1, pace 10,241 clk a tile
  against 7,205; the ISP's bit of seen one-pixel polygons +5,603 / +23,169 against +5,104 / +23,753 (unchanged); the
  spanahead bursts as before (run start's pace). Not TSP-free: nothing re-fitted, PXQ_RUNS's upper value open (MT5);
  `make timing-fit T=ispq` re-checked MT2's three-point fit (18.5: RUNQ_N 305, PXQ_PIX 192, PXQ_RUNS 48 tied as before).
- **D15** (the early drains, TM_ORDER scenes 11 / 18 / 20 / 21): RTL 0 / 1 / 0 / 0 runs against the console's 2 / 5 / 2 /
  2 (MT4 as built the same): the drains are not of the store's making in the RTL's model (the columns of scenes 11 / 20 /
  21 reach the tile's bottom, kept; the overtaking passes only waiting misses). Reported, as before; MT5 (run start's issue
  rule, T5's stamps). The sort-off order scenes: 475 / 2 / 1 runs out of raster order (MT4 as built 469 / 2 / 1; console
  596 / 8 / 18).

### 18.5 The regression (agents/mt4/gates/results2.txt)

(The round before the verifier; superseded by 18.6's regression on the current RTL: the order class changed the
offset-textured runs' order, frames-unit-mutants had not run, and the quick gates were not re-run after 2026-12-12's
changes.) On the reworked RTL (K 249), one gate at a time, J 16 (2026-12-11/12):
- **The order lists** (phases A1-A3): the first rework (kept by the pixels of row 31, one last key for both volumes) failed
  tsp-tile (the per-volume register shared a place re-taken by the other volume's key: an assertion in 6 cases) and
  frames-hw (**offspersist**, console = refsw3: the reader overtook a strip set up again every line, 347,924 of 3,993,600
  checks); the rule became a corner at the bottom edge with the place's key checked; one last key a volume then set strips
  up again at every run (games chart 1.863x, sonic_title 1.88x), so two. tb/frames/order_expected.txt re-written (14
  tsp-tile cases, 30 frames renders).
- **Quick gates PASS** (phase B): lint, scaffold, fp, isp-edge, isp-depth, isp-setup, refglue-selftest, isp-tile-op,
  isp-tile, sort, tsp-setup, tsp-run, tsp-tile (778 s), wout, timing-harness, `timing T=isp`, `T=ispq`, `T=order`,
  `T=setup` (217 checks), frames-hw (3,786 s; every console archive equal wherever refsw3 is), frames (6,570 s; 0 differ
  outside the race and order classes).
- **Two fixes on 2026-12-12**, found by the mutant gates: (1) the store's job queue pointers wrapped at 32 while the queue
  is N + TIDS long: the tids-8 mutant (24) hung p2-offline on the dcalc scenes (the stop at 13 / 14 of the interrupted
  run); the pointers now wrap at the queue's length, the same logic at the built 32 (lint, tsp-setup, tsp-run and `timing
  T=setup` re-run: PASS, 217 checks, 818 s); (2) tsp-setup-mutants failed on fragments the rework had left stale
  (head-before-ready gone, victim-pinned survived: the testbench's runs reached line 31 one time in 32, so the kept entries
  never filled); head-before-ready re-pointed at `f_rdy`, half the testbench's runs on line 31 (console set 10,604 store
  hits, was 3,483), and the testbench's issue match compares rm too (two runs alike but for rm: the overtaking's match had
  taken the wrong one, a testbench fault): tsp-setup PASS, 12 of 12 caught.
- **Mutant gates PASS** (phase C): timing-mutants T=setup **14 of 14** (758 s), T=order, T=isp, T=ispq,
  timing-harness-mutants, tsp-setup-mutants (above), tsp-run-mutants, tsp-tile-mutants, sort-mutants, frames-mutants, fp,
  isp-edge, isp-depth, isp-setup, refglue, isp-tile-op, isp-tile, wout. frames-unit-mutants (~4 h) not rerun.
- **Fits re-checked** (phase D): `timing-fit T=setup` 19 / 1 / 1 / 5 (errors 0.085 / 0.062 / 0.063 / 0.008 a primitive);
  `timing-fit T=ispq` RUNQ_N 305, PXQ_PIX 192 (sum 23.46), PXQ_RUNS 48 tied over 24 .. 128 (D14: not TSP-free, 18.4);
  `timing-fit` VR_ROW 10, K 249 (tb/timing/k.txt unchanged).
- **The starting table** (make timing-report, 2,117 s; build/timing/report/table.txt): 6,381 scenes, **127 in 0 .. 14** (MT4
  as built 128, MT3 130), 5,528 slower (5,523), 682 faster (686), 44 without a console number. order.py --fit on the RTL's
  order run: all 1069 / 600 / 279 / 1 / 319 / 569 / 834.
- **The races lists** unchanged: 1,637 run-variable cells, 1,690 expected misses (T11 7, T12 1,683), 39 probes; 5,492 of
  7,319 cells equal to the console (PASS).
- **The sampled -full gates** (phase E, once, isp-tile-full first): isp-tile-full seed 121201 PASS (5,318 s: phase-halt 885
  items, every one of 297 families; free-running 723), sort-full 121202 PASS (916 s, 2,037 of 5,170 items), tsp-run-full
  121203 PASS (218 s, all 216 items: every console reading the RTL's), tsp-tile-full 121204 PASS (5,451 s, 298 tile items,
  297 of 297 families; the order class: 10 cases, 201 pixel differences all in scenegen seed 180 (listed), 94 pass ends'
  offsKept in eight game dumps with no pixel or memory word differing), frames-full 121205 PASS (5,162 s, 522 items: 0
  renders differ, order-expected 0, races-expected 14 of 14), frames-hw-full 121206 PASS (5,150 s, 399 items: png-base 208 game frames, test-base 112 with regions console = RTL 192,010 of 192,010, vout 26, z 2; 0 failures).
- **The games chart** (agents/sim-vs-hw, sim-vs-hw-r8-mt4; the as built chart moved to asbuilt/): 63 scenes, median
  **1.706x** (MT4 as built 1.689x, MT3 1.689x), **3** within +-10 % (rez_intro, logo, psy2_boot: MT3's three), total 1.734x,
  min 0.794 max 2.417; against T17's display-off times (62 scenes) median 1.798x, 2 within +-10 % (as built 1.731x, 2).
  The rise is transient set-ups (primitives that end inside their tile are set up again at their next use apart from the
  last two keys of their volume: menu, menu2, doa2_kasumi, looney_* +6-13 % TSP clocks), which whole-frame times cannot place;
  whole frames stay run-start, pixel and memory bound (MT5-MT7).
- **Console**: no run in this round (the probe's archived runs 48, 50-54, 56-74 decide every gated D19 number).

### 18.6 After MT4's verifier (2026-12-12 evening; agents/mt4/gates/results3.txt)

The verifier rejected the round (18.1-18.5) on six points; what changed:
1. **(ii), (iii), the block look-ahead cells** had been moved to MT5 under D19 "As decided" without an owner decision. The
   move is withdrawn; they are a new decision, **PLAN D21** (proposal and alternatives, status blocked): the probe pins
   them (17.2, 17.4: SP-pitch refuted, the RTL's DCalcCtrl growth the console's shape), the RTL misses them (18.2), and
   the cause [I] sits between the setup's share of the shared ALU (MT4's; share2 is D17 (a)'s "reported") and run start's
   per-run cost (MT5's). The hits' pace (D17 (a)'s crowded lines, reported) is the other way round from the last text:
   the RTL is faster (144.1 against 193.0 clk a line at q 15).
2. **The kept offset colour's readers** sort off / 0x101 were in the RTL's own clocked order, equal to neither refsw3 nor
   the console's K-OWN. Now a run that reads or loads offsKept never passes a waiting run (`P2_TSP_OT_ORDER`; a header bit a
   store row; ARCHITECTURE 3.7.1 "Order class"): those runs keep the sorter's order, the readers are refsw3's on every line
   (28 scenes x 29 lines, gated against refsw3: tb/timing/d19_refsw3_readers.txt from refsw3-offline 4f3efe15's run of the
   same emission), the console's K-OWN stays D20 (1). Every other gated number is unchanged (the 28 new checks
   added); the stuck alpha still the console's. tb/frames/order_expected.txt: 1 tsp-tile case and 5 frames renders left,
   all scenegen seed 149's stuck alpha (14 cases and 30 renders before: every offsKept cell gone).
3. **The regression** is re-run in full on this RTL (below), frames-unit-mutants included.
4. **The mutant probe** (tools/timing/timing_probe.sh setup) now also runs D19 family 4 with SPAN_SORT_CFG 0x101 and 0x10101
   (the readers, the stuck alpha) and families 1, 2, 3, 5 with 0x10101; two mutants added: bypass-ignored (bit 16 ignored)
   and ot-order-off (the class off). With the class in, the readers alone did not catch bypass-ignored (it survived the
   first run, 15 of 16); the gated passed counts at 0x10101 (18.2, 18.3: 65 checks, 212 D19 checks in all) do: alone
   280 s, 65 of 65 failed, the control 212 PASS (agents/mt4/mutchk/bypass_keep.log).
5. **Comments and docs**: `keep`'s rule in p2_pkg.sv, p2_tsp_store.sv and p2_tsp_pkg.sv (a corner at or below y = 32, not
   the pixels of row 31), the unit testbenches' stand-in for it (tsp-setup, tsp-tile), gate_d19.py's docstring (bit 16
   modelled and gated), 18.3 (why the bypassed readers match, and the mutant that shows it), 17.4 / 17.7 and dreamcast-tests
   REPORT / tables_d19 (4350e0a: the setter lists at 0x10101, once per sorter window of 96; "0x101 no re-use misses" a
   property of the order, not store evidence), 17.6 (the cross-check's pinned-window model of the replacement).
6. Reported, not pinned (the verifier's point 6): the second last-key register a volume (LTN 2, [I] from the games chart)
   and the replacement among live kept entries (FIFO): no gated check separates either from its alternative.

**The regression** (agents/mt4/gates/chain3.sh, chain3b.sh; results3.txt, logs r3_*.log; J 16, one gate at a time,
2026-12-12 20:08 to 2026-12-13 21:05). Quick gates: lint, scaffold, fp, isp-edge, isp-depth, isp-setup,
refglue-selftest, isp-tile-op, isp-tile, sort, tsp-setup, tsp-run, tsp-tile (order-expected re-written first: 13 cases
left the list), wout, timing-harness, timing T=isp / T=ispq / T=order / T=setup, frames-hw (237 tests, 185 sets, 786
hw.png frames, 63 vram_out: 0 differ; wall 8,175 s, CPU 119,365 s): **PASS**. frames: every case equal in all five
configurations (338 cases, 881 renders a configuration, 0 differ, VRAM-race 15 in their own class; order-expected 5
cases, races-expected 75 race renders, both PASS), but the gate FAILED on one timeout: ispcache vary (P2_VRAMVARY=7)
hit FRAMES_TIMEOUT 7,200 s at render 7 of 8 under the full queue (wall 16,462 s, CPU 249,951 s). Re-run alone with
FRAMES_TIMEOUT=43200 (agents/mt4/gates/rerun/ispcache_vary.log): 7,335 s, 8 renders, 8 equal, **PASS**. The case is
ISP-bound (isp within 0.2 % of tsp in every render; render 7 93.0 M clocks with the VRAM varied), and this round changed
no ISP RTL. Mutant gates: timing-mutants T=order / isp / ispq, timing-harness-, tsp-setup-, tsp-run-, tsp-tile-, sort-,
frames-, fp-, isp-edge-, isp-depth-, isp-setup-, refglue-, isp-tile-op-, isp-tile-, wout-mutants: **PASS**;
**frames-unit-mutants** (never run in MT4's earlier rounds): **PASS**, 141 of 165 caught by the frame subset, 24 only by
their unit gates (each with its reason in tb/frames/unit_mutant_reasons.txt), wall 27,818 s, CPU 351,991 s;
timing-mutants T=setup: 15 of 16 at first, **bypass-ignored survived** (with the order class the readers no longer see
bit 16). Fixed by the bypass check (18.2, 18.3), then (chain3b) timing T=setup again **PASS** (310 checks: 61 + 37 + 212; wall 1,446 s) and timing-mutants T=setup **PASS, 16 of 16 caught** (wall 4,015 s, CPU 89,609 s). Fits (re-checked, nothing re-fitted): timing-fit
T=setup SEQ_BASE 19 / TEX 1 / BUMP 1 / DCALC 5 (248 s), T=ispq RUNQ_N 305 / PXQ_PIX 192 / PXQ_RUNS 48 (1,465 s),
timing-fit VR_ROW 10 / K 249 (tb/timing/k.txt byte-identical): **PASS**. timing-report: **PASS**. In the starting table
every kind's counts are unchanged (77 kinds); five medians move a little, all offset / texture-heavy kinds (allfs -1136.5
-> -1229.5, tsp -649.0 -> -662.5, spanshad -98409 -> -99529, offs2 -54154.5 -> -54176.5, spanfmt -82310.5 -> -82319.5).
The races lists are unchanged: 1637 run-variable cells, 1690 expected misses, 5492 of 7319 cells equal to the console.
**Sampled -full gates** (fresh seeds, isp-tile-full first): isp-tile-full 121211 **PASS** (phase-halt 2,890 items,
free-running 3,154, every family touched by phase-halt, 0 failures; wall 5,421 s, CPU 84,815 s); sort-full 121212
**PASS** (wall 936 s, CPU 14,311 s); tsp-run-full 121213 **PASS** (65 s); tsp-tile-full 121214 **PASS** (298 items,
10.1 G checks, 0 failures, order-expected 0 cases (the previous round's 10 gone); wall 6,345 s, CPU 101,098 s);
frames-full 121215 **PASS** (base 327 cases, 1794 renders, 0 differ; order-expected 0 of 2160; races-expected 14 race
renders; wall 5,846 s, CPU 94,222 s); frames-hw-full 121216 **PASS** (refsw3-known 237 tests 0 differ; 0 failures in
every class; wall 5,662 s, CPU 83,807 s).
**The games chart** (agents/sim-vs-hw, sim-vs-hw-r8-mt4.svg / .csv, replacing "MT4 final", kept as sim-vs-hw-r8-mt4r):
63 scenes, median RTL / console **1.706x** (MT4 final 1.706x, MT3 1.689x), 3 of 63 within +-10 % (rez_intro, logo,
psy2_boot), 61 slower, total 1.735x, min 0.794 max 2.418; 45 scenes' TSP clocks move, by at most 0.54 % (the
offset-textured runs no longer pass waiting misses). Against T17's display-off times (62 scenes with both): median
**1.796x** (MT4 final 1.798x), 2 within +-10 % (rez_intro, psy2_boot).

## 19. D20 (1) on the console: when the kept offset colour is taken (2026-12-13)

This is PLAN D20 (1)'s probe, the first half of the owner's «Probe kai meta refsw3». Sources: dreamcast-tests ae9c1f9
(pvr-tests/timemeas main.c `TM_D20`, d20.py, tables_d20.txt, REPORT.md "D20 (1)"), logs
fit/timemeas_logs/timemeas_run75..83. The scratch (round 1-3 reviews, synth.py, predictions, identities) is in
agents/mt4/d20.

### 19.1 What ran

- 21 scenes x SPAN_SORT_CFG 0 / 0x101 / 0x10101, 62 renders.
- Eight slices, run76-run83, after a known-good one-scene check (run75, a D19 0x10101 scene of run74's).
- Every slice was checked offline first: its exact console stream went through refsw3-offline, ending at "T end" with
  empty stderr, and SPAN_SORT_CFG was written only as 0 / 0x101 / 0x10101.
- Then they ran one at a time, about 9 s each, and each log was checked before the next upload. All were complete.
- v 6 (the CacheBypass bit on a bump sprite) ran last, in two slices of its own, and never with 0x10101.

Review round 3's changes, made before the run:

- The B1 hypotheses capture over a band, R's set-up [lo, its first run].
- The B2 hypotheses capture at R's first run, +-1 step undecided.
- ks_evidence is labelled against those two.
- Scene 20 (v 8 p 3) splits A1 from A2 with no timing. KS(y) is queued after s(y), 17 misses back, and two misses
  before R(y).
- A synth.py bug is fixed: a hit queued after R(y) tied with R's first run.

### 19.2 What it pins

| Question | Evidence (console) | Verdict |
|---|---|---|
| A: where the last offset colour is written | scene 20, cfg 0: the clock shows s(y) < KS(y) < R's set-up on 31 / 31 lines and R(y) = s(y): A1 32 / 32, every A2 2 / 32; 13 / 19: KS(y) a step or more before R's set-up on 30 lines ('2'), A2 2 / 32; 0x101 1013 / 1019 / 1020: the 6 lines with that order agree | **A1**: written at a setter's SET-UP, a kept setter's hit writes nothing; A2 refuted |
| B: when the reader takes it | v 9, 12 scenes: the clock gives L = 2-7 set-ups ahead of R's first run (sort off 5 / 7 / 4 / 6, 0x101 4 / 5 / 2 / 6, 0x10101 4 / 4 / 2 / 6); R = s_0 in all 12 | **B1**: at the reader's SET-UP; first run (B2) and first pixel (= B2: a run is shaded whole) refuted (A1B2 / KT1 0 of 12) |
| A1 against A3 (written when a miss is shaded) | v 9 with L >= 2: A3B1 0 of 12 | A3B1 refuted; A3B2 gives A1B1's pixels in every scene (not split, the same pixels) |
| one latch for all readers (ONE) | 9 / 1009 / 10 / 1010: two readers keep their own | refuted |
| STICKY (first capture kept across set-ups) | 8 (eviction, h 16): 1 / 32; 1008 10; every 0x10101 scene | refuted |
| the CacheBypass bit (cbp) | 11 / 1011: W with the bit reads 0:6 on all lines, as without it | the bit does not change the kept colour |
| lt1 / LTN 1 against 2 | scene 4 against 6: equal line periods (62 / 62 clk), but scene 4's W (ends on line 30) is kept (K30 below), so the pair says nothing on the lookup | **open** |

Table K: A1B1 1604, K30 1681, A1B2 1529, A2B2 1496, A2B1 1437, KT1 1499, KT2 1466, A3B1 1545, STICKY 1490, ONE 1534,
lt1 1574, allk 1227, cbp 1555, REF (refsw3 4f3efe15) 1149, all of 1705 reader lines.

### 19.3 Two store findings (not the capture rule; for MT4's store)

- **K30.** A reader of 24 x 31 / 31 x 31 that ends on line 30 (v 2, v 3 p 0) behaves as kept.
  - Pixels: line 0's setter on all 31 lines, sort off and 0x101.
  - Line period: scene 3 449 clk against the kept-W scene 1's 453. Scene 5 is 123 clk = 2 setters x 64, with no
    49-clock bump set-up.
  - The 1x1 setters on line 30 stay unkept: kept, they would evict W on line 31 in scenes 7 / 20, which the console
    does not.
  - E-BOTTOM (kept iff y + h >= 32, §18.1) does not cover this reader. With K30 (the reader's boundary at 31), A1B1
    fits every line of every scene but v 0. The boundary between D19's 1x16 on lines 0-15 (missing every line) and
    this reader is not pinned.
- **v 0's periodic re-setup (open).** W covers x 1..24 on all 32 lines and is kept, with the 7 setters to its right.
  - Sort off it is set up again on lines 15 and 30. The line's setters start 49 clk late, and W shows 14:6, then 29:6:
    A1B1's capture at a re-setup.
  - A ~1230 clk gap follows each re-setup (line period 1685 against ~450). Lines 16-18 repeat the tile start's ramp
    (12 / 37 / 160 clk, as lines 1-3).
  - At 0x101 it happens once, on line 25.
  - v 1 (setters to W's left) has a ~1000 clk gap on line 9 with no re-setup.
  - No store model here has a trigger for it.

### 19.4 The stuck alpha (D20's cross-check point)

- Sort off W's alpha is 0 from line 19. That is the overtaking model's line (the queue order gives 16).
- At 0x101 / 0x10101 it is 0 from line 28: W's first queued run after the trigger X (#171 -> #263), which starts visit
  208 of 230.
- W's kept colour stays 0:6, taken at its set-up.
- So the stuck alpha is a live per-run flag in the clocked order (D20 (2) / D18 (b)), and the kept offset colour is a
  separate value taken at the set-up. This reconciles "line 0's colour, stuck from line 24".

### 19.5 The rule for refsw3 (D20 (1)'s second half) and the RTL

- One last-offset-colour register (one volume probed) is written by the SET-UP of each primitive with the offset bit.
  The order is the order the store sets primitives up, which is the queue order of the misses (the sorter's order
  with SPAN_SORT_CFG bit 0). A run that hits a kept setter writes nothing.
- A reader (a bump map without the offset bit, today's offsKept reader) copies the register at each of its own
  set-ups and uses that copy on all its runs until it is set up again.
- A set-up is a first use in the tile, a transient re-setup (not one of the last two keys, §18.1), a re-setup after
  an eviction from the 16 kept entries, and every use with the cache bypassed (bit 16).
- No clock is needed for the colour itself. refsw3 needs the store's miss / hit decisions in queue order: 16 kept,
  FIFO, E-BOTTOM with K30's reader case, the last-two-keys lookup.
- The stuck alpha stays D20 (2).
- For the RTL: the setter's set-up writes the register, and the reader's set-up stores its copy in the entry (kept or
  transient). `P2_TSP_OT_ORDER` can go once refsw3 has the rule and the pin moves.
- Open for the owner: K30's boundary, v 0's periodic re-setup and LTN 1 / 2. None of the three changes the capture
  rule.

## 20. MT4 after D21 (a): the setup's share of the shared ALU (2026-12-13)

PLAN D21 (a) (owner 2026-12-13): model the setup's share of the shared ALU from share2 [M] (nothing fitted on the gated
cells, PLAN 0 rule 6), then gate (ii) the sprite table beyond 1x1, (iii) the dcalcs bursts and the look-ahead cells with a
block in use in `make timing T=setup`; what stays outside tolerance goes back to the owner (PLAN D22). refsw3 stays at
4f3efe15 and `P2_TSP_OT_ORDER` stays (D20 (1) runs in parallel). Scratch: agents/mt4/d21 (var.sh private builds, run.sh,
tabs.py / cmp.py tables, occ1.sh / occiv.py / stalls.py occupancy, gates/).

### 20.1 What changed, and why

| part | MT4 before (18) | now | evidence |
|---|---|---|---|
| a plane slot's use of the shared multipliers | all 4 clocks, counted only in clocks run start leaves the ALU (run start first, `hold`) | the slot's **measured part** on the shared multipliers (`p2_tsp_sh_plane`: untextured's five planes 3 3 3 2 2 = 13, U / V 1 1, the offset colour's four 2 2 2 3 = 9), the rest of the 4 clocks on the setup's own path | share2 (15.1), the column paced by untextured run starts: 12.9 / 14.3 / 23.1 for untextured / 565 / offset setups (13 / 15 / 24 now); not fitted |
| DCalcCtrl 1's step | 5 clocks, own path | 1 on the shared multipliers (`P2_TSP_SH_DCALC`), 4 own | share2: DCalcCtrl 1 adds 1.0 / 1.4 to untextured / 565 setups (offset +4.8, -4.4: not modelled) |
| who waits | the setup's slot waits for run start (`hold`, [G]) | the shared part **holds the multipliers against run start** (`alu_own`: p2_tsp_rstart's products wait), so the sequence is the class's fixed length in every clock | share2 is what a setup takes **out of a line paced by run starts**: a hold of the run starts' unit for its measured part, not a filler of their free clocks |
| the program (the values) | a step waited on `hold` | a step every clock (the setup's own issue; run start's products are their own 16 x 13 array, ARCHITECTURE 3.7.4) | the program fits inside the sequence for every class (20 .. 45 steps against 39 .. 69); a held program made the job end late (mutant prog-held) |

Three readings of "holds the multipliers for its measured part" were clocked on the sprite cells (d19s, the RTL through
agents/mt4/d21/run.sh; untextured 2x8 at 0x101, console 44.7 / +4.42 with DCalcCtrl): run start first and the part
preempted, as before: 56.7 / +5.47 (MT4 before 57.7); run start first at the part's start, then the part not preempted:
53.1 / +5.41; **the part held against run start (built)**: 50.5 / +1.06. The built one is the only reading under which
share2 is a hold count. (A fourth, "the part held by no one", is D22's alternative (d): it is not a share at all.)

### 20.2 The gate (make timing T=setup) and what is outside tolerance

New in tools/timing/gate_d19.py (D21 (a)): **sprite** (d19s, d19.py table S: clocks a sprite, untextured and 565, 1x1 /
1x4 / 4x4 / 2x8 / 4x8 / 1x8; 0x101 and 0x10101 within 1.0, sort off within 5 %, the eight cheap-shadow cuts against 1x1's
within 2.0), **dcalcs** (DCalcCtrl 1's addition a sprite in the same cells, sorted, within 1.0) and **ahead block** (d19a
b 2 / b 3, bursts u 0-3, 0x101 and 0x10101, the median over N >= 16 within 1.0). Of 84 new checks 42 pass and 42 are
outside tolerance: those are **PLAN D22** (gate_d19.py's `D22` set: printed "reported (D22: outside the tolerance, for the
owner)", never silently; a D22 key back within tolerance is printed as such). The gate: **PASS, 352 checks** (gate.txt
61, T6 37, D19 254: the 212 before + 42 new), 350 D19 lines reported (42 of them D22); wall 360 s, CPU 4,635 s, J 16,
utilisation 80 %, slowest d19 t173-215 282 s.

Gated and met (console / RTL, clk a sprite; DCalcCtrl 1's addition):

| cell | 0x101 | 0x10101 | sort off |
|---|---|---|---|
| untextured 1x1 | 39.0 / 39.1, +4.99 / +5.00 | 39.0 / 39.0 | 39.0 / 39.1 |
| untextured 1x4 | 39.2 / 39.6, +4.94 / +5.00 | 38.9 / 39.2, +5.06 / +4.98 | 153.0 / 156.3 |
| untextured 1x8 (set up twice: transient) | 74.7 / 75.4, +9.41 / +9.53 | 74.1 / 74.7, +9.41 / +9.49 | 305.9 / 312.5 |
| untextured 2x8 sort off | | | 246.7 / 254.7 |
| 565 1x1 / 1x4 / 1x8 | 48.1 / 48.1, 48.4 / 48.6, 92.1 / 92.5 (DCalcCtrl within 0.15) | 48.0 / 48.0, 48.1 / 48.2, 91.4 / 91.9 | 48.1 / 48.1, 188.3 / 192.3, 376.7 / 384.5 |
| 565 2x8 sort off | | | 303.6 / 312.0 |
| DCalcCtrl 1 on 4x4 / 4x8 (untextured; 565) | +4.94 / +5.00, +1.56 / +0.94; +5.22 / +4.50, +0.72 / +0.31 | +4.73 / +4.92, +1.47 / +0.78; +5.05 / +4.42, +0.59 / +0.16 | |
| the cuts, 1x4 (untextured / 565) | -3.3 / -1.9, -3.3 / -1.6 | | |

Outside tolerance (D22), console / RTL now (RTL before D21 (a) in brackets):

| cell | 0x101 | 0x10101 | sort off |
|---|---|---|---|
| untextured 4x4 | 39.8 / 41.2 (42.2) | 38.5 / 39.9 (40.9) | 132.0 / 142.6 (142.8) |
| untextured 2x8 | 44.7 / 50.5 (57.7); DCalcCtrl +4.42 / +1.06 (+5.47) | 43.5 / 49.4 (57.2); +5.22 / +1.02 | (met) |
| untextured 4x8 | 44.3 / 51.5 (56.6) | 41.6 / 48.8 (53.8) | 234.4 / 253.5 (252.5) |
| 565 4x4 | 49.6 / 51.4 (54.8) | 48.4 / 50.1 (53.5) | 162.7 / 176.7 (177.1) |
| 565 2x8 | 55.8 / 61.4 (74.5); DCalcCtrl +4.45 / +0.89 (+5.47) | 54.1 / 60.4 (74.2); +5.55 / +0.86 | (met) |
| 565 4x8 | 56.5 / 65.7 (73.1) | 53.5 / 63.0 (70.4) | 289.1 / 313.2 (311.9) |
| the cuts, untextured 4x4 / 2x8 / 4x8 / 1x8 | +22.1 / +29.8 (+40.4), +31.8 / +37.0 (+41.4), +57.5 / +71.6 (+74.2), -7.9 / -4.3 (-5.5) | | |
| the cuts, 565 4x4 / 2x8 / 4x8 / 1x8 | +31.0 / +39.8 (+55.6), +42.2 / +47.6 (+53.3), +78.0 / +95.3 (+105.2), -7.9 / -4.2 (-6.2) | | |
| look-ahead b 2 u 0 / 1 / 2 (eight block primitives in use) | 8.79 / 11.72, 9.62 / 11.19, 8.86 / 11.58 | 3.02 / 11.33, 2.97 / 11.30, 3.28 / 11.33 | |
| look-ahead b 3 u 0 / 1 / 2 / 3 (the cut block, run-start paced) | 0.96 / 23.62, 2.27 / 23.44, 4.88 / 23.62, 8.60 / 22.59 | 0.05 / 23.62, 0.94 / 23.63, 0.09 / 23.62, 0.03 / 22.79 | |

Where the rest sits [M on the RTL's occupancy, +occlog; I for the console]: the sorted 2x8 / 4x8 cells are now
**run-start bound** in the RTL (untextured 2x8 at 0x101: run start busy 48.9 clk a sprite, the setup 43.3; 8 runs a sprite,
4.7 clk a run with the reloads against 4.00 within a triangle and the console's 3.9, plus the setup's 13 held clocks: 8 x
4.7 + 13 = 50.6), which also hides DCalcCtrl's +5 behind the runs (+1.06: only its shared clock shows). On the console
the same cells read setup-bound (DCalcCtrl +4.4 shows), which they would be here with run start's console pitch (8 x 3.9
+ 13 = 44.2 against a 39 / 44 setup). That is run start's per-run cost (pitch, reload overlap: ARCHITECTURE 3.7.5, MT5).
The cuts (12-24 runs a sprite) are the same mechanism, more runs. 4x4 (4 runs a sprite) is setup-bound in the RTL
(setup busy 39.6 clk a sprite, run start 25) and still 1.4-1.8 over: not separated. The b 3 bursts sit behind the cut block,
which is run-start paced and slower in the RTL (its 31 runs a line), so all their set-ups are made ahead and DCalcCtrl's
+5 never shows (estimator 22.6-23.6 against 0.05-8.9): run start again. b 2 is the store's: with the cache bypassed
(0x10101) the console reads ~3 ahead (as if each of the eight block primitives held one of the 12 transient rows while in
use), the RTL ~11 (its transient set-ups hold a row only from their fetch to their runs' last read); at 0x101 ~9 against
~11.5. No gated check pins a row rule for in-use primitives.

share2 itself on the RTL (reported; a model input now): 94.2 / 114.5 / 131.6 clk a setup out of an untextured-paced line,
the same before and after this change. The RTL's share2 lines are not TSP-setup bound: the injected sprite's run waits for
its parameter fetch and set-up behind the ISP's work on the line (run start idle ~77 clk a line with the fetch blocked on
memory, the cutter and sorter empty: agents/mt4/d21/stalls.py on share2 0 0 2 320). That is the ISP's and the memory's
(MT1 / MT2 / MT7), not this stage; the console's v 2 line is 119.8 against v 1's 110.7.

The fits re-checked after the change (`make timing-fit T=setup`, 152 s): SEQ_BASE 19, SEQ_TEX 1, SEQ_BUMP 1, SEQ_DCALC 5,
the same errors (0.085 / 0.062 / 0.063 / 0.008); `make timing-fit` VR_ROW 10, K 249 (tb/timing/k.txt unchanged: bgonly's
2742 does not move). Every gated number of 16.4 / 18.2 is unchanged in kind (gate.txt 61 and T6 37 PASS; the look-ahead
(i) median 11.14 against 10.90, was 11.21). The hits' pace (reported, D17 (a)'s crowded lines): 39.4 / 78.0 / 144.1 clk a
line at q 4 / 8 / 15 against 71.1 / 106.5 / 193.0 (unchanged: hits need no setup).

**Mutants** added to tb/timing/mutants_setup.txt (each screened on the d19s cells: it fails gated sprite / dcalcs checks
the built RTL passes): share-not-held (the shared parts do not hold run start: untextured 4x8's DCalcCtrl +5.0 against
+1.56), share-whole-slot (the whole slot on the shared unit: the 1x8 cells and their DCalcCtrl), dcalc-share-0 (DCalcCtrl
1's step all on the own path: untextured 4x8's DCalcCtrl), prog-held (the program held by run start: the 565 1x8 cells).
The mutant probe (tools/timing/timing_probe.sh setup) now runs every d19s cell too; it already ran family 4 at 0x101 /
0x10101 and families 1, 2, 3, 5 at 0x10101 (the bypass checks).

### 20.3 The regression, the starting table, the races lists and the games chart

After the last RTL change, one gate at a time, J 16 (agents/mt4/d21/gates/results.txt, logs r_<gate>.log); the sampled
-full gates are left to the integration step. Every quick gate PASS: lint, scaffold, fp, isp-edge, isp-depth, isp-setup,
refglue-selftest, isp-tile-op, isp-tile, sort, tsp-setup, tsp-run, tsp-tile, wout, timing-harness, `timing T=isp / ispq /
order / setup` (setup: 61 + 37 + 254 checks, 333 s wall, CPU 4,411 s, 83 %, slowest d19 t173-215 261 s), frames-hw (6,569 s
wall, CPU 95,057 s, 90 %, slowest test-vary depthgaps_detneg 5,540 s; races-expected PASS). `make frames` (10,449 s wall, CPU
157,229 s, 94 %, slowest frames-vary ispcache 4,340 s): every render of base / vary / lat1 / lat4 / lat16 equal or in its
listed class (the 15 VRAM-race renders 0 words), but tb/frames/order_expected.txt's counts for gen_149 (tspAlphaStuck, the
stuck alpha D18 (a) lists: its pixels follow the clocked order) moved with the new clocks: base 57 -> 42, lat1 / lat4
57 -> 40 (lat16 59, vary 104 unchanged; tsp-tile's per-pixel classes for the seed unchanged, 185); the list rewritten with
`order_expected.py --write` from that run and the check re-run on its logs: PASS. Every mutant gate PASS: timing-mutants T=
order / isp / ispq, timing-harness-, tsp-setup-, tsp-run-, tsp-tile-, sort-, frames-, fp-, isp-edge-, isp-depth-, isp-setup-,
refglue-, isp-tile-op-, isp-tile-, wout-mutants, frames-unit-mutants (165 mutants, 41,372 s wall, CPU 593,727 s, 90 %,
slowest tsp_tile.pass-drain-off 3,692 s), and timing-mutants T=setup: **20 of 20 caught** (the four new ones included;
5,407 s wall, CPU 124,525 s, slowest keep-none 3,237 s; dcalc-share-0 edits p2_tsp_setup.sv's accept, since the harness
cannot mutate the package). The fits re-checked: timing-fit T=setup
(19 / 1 / 1 / 5), T=ispq (RUNQ_N 305, PXQ_PIX 192), timing-fit (VR_ROW 10, K 249): all PASS, tb/timing/k.txt unchanged.

`make timing-report` (2,644 s wall, CPU 37,353 s, 88 %): the starting table, K 249, 6381 scenes: 5527 below 0, **125** in
0..14, 685 above, 44 without a console number (before D21 (a): 5528 / 127 / 682); the races lists: 1637 run-variable cells,
1690 expected misses, 40 probes, 5492 of 7319 cells equal to the console (unchanged).

The games chart (agents/sim-vs-hw/sim-vs-hw-r8-mt4.svg / .csv regenerated from bin-mt4d21, logs-mt4d21; the build before it
kept as sim-vs-hw-r8-mt4v3): 63 scenes, median RTL / console **1.706x** (MT4 before 1.706x, MT3 1.689x), **3** within
+-10 % (MT3 3), 61 slower, total 1.735x, min 0.794 max 2.415; against T17's display-off times (62 scenes) median 1.799x, 2
within +-10 %. 61 scenes move, by -0.31 % (menu2) .. +0.26 % (taxi3): whole frames are run-start, pixel and memory bound.

## 21. MT4 after D20 (1): K-OWN, refsw3 041577bb, the store that decides set-ups (2026-12-14)

PLAN D20 (1) "As decided": K-OWN in refsw3 first (nulldc3 `skmp/refsw3` 041577bb, independently reviewed), then the
RTL; the pin moved from 4f3efe15 to 041577bb. The rule comes from two console probes: TM_D20 (runs 75-83, section 19:
the capture point) and TM_D20B (dreamcast-tests f1b3d40, runs 84-100: which runs are set-ups; independently
cross-checked, agents/mt4v). D22 (a) decided the same day: the 42 cells stay reported, gated in MT5. Scratch:
agents/mt4h (exp/: the variant builds below; gates/).

### 21.1 The rule (refsw3 041577bb refsw_tile.cpp kownReg / kownStore / kownNext / kownLast / KownLookup)

- **The register.** One last-offset-colour register, written at the SET-UP of an ISP Texture && Offset primitive with
  its `Ofs[vsel].fallback`, all four channels [M D20B W565, BOW, FULL 27 / 27, 31 / 31, 32 / 32; NUNT: an untextured
  primitive with the offset bit does not write]; a reader (no Texture && Offset: a bump map's light, vertex fog's alpha)
  takes the register's value at its own set-up [M D20 v 9: 2-7 set-ups ahead in all 12 scenes; first run / first
  pixel refuted] and its pixels use that copy (`kownRead`); a reader's own set-up writes nothing (A1B1).
- **Which runs are set-ups** (KownLookup, once a run, vol 0 first when a run needs both):
  - **kept** iff the tag's cache-bypass bit is clear (tag bit 28 = ISP word bit 21, the TA's single-tile bit: a vertex
    at or past the tile's x + 32.0 or y + 32.0, **ERV** [M D20B: readers 1278 / 1278 lines; ER 1218, ERR31 1113,
    EB (E-BOTTOM) 1164; an edge at x 31.75 is not kept, so the vertex, not pixel coverage]) and SPAN_SORT_CFG bit 16
    clear;
  - kept keys (tag, vsel): **16, FIFO by fill** in the runs' queue order, a hit refreshing nothing [M D20B v 0's periodic
    re-setup: 603 / 608 lines sort off, 128 / 128 at 0x101; ER15 437, ER17 449, LRU 427, NRU 581]; kept across region
    array entries and tiles, emptied at a render's start (`KownRenderStart`); the background takes one;
  - not kept: a set-up unless the key looked up just before it in its volume was its own (**LTN 1**, every look-up,
    kept or not, updating it) [M D20B readers 12 / 12 scenes, the deciding cells 95 / 143; palettes L2 n1-3, L4 n1;
    LTN 2, MT4's [I], refuted].
- Whole rule (ERV / LTN 1 / 16 FIFO): 2643 of 2648 reader lines on the console; the 5 off are scene 75's (edge 2: W
  set up again on line 28, no tested policy gives 28; open, not gated).

### 21.2 The RTL (ARCHITECTURE 3.7.1)

| part | MT4 before (18, 20) | now | evidence |
|---|---|---|---|
| the readers' offset colour | `offsKept`, one register in p2_pp_shade loaded in pixel order; `P2_TSP_OT_ORDER` kept refsw3's order for its runs | `kown_reg` in p2_tsp_setup written at a setter's accept; the set-up's header copy `hdr.kown` (32 bits); p2_pp_shade reads the run's copy | D20 / D20B above; set-ups are accepted in look-up order, which is the runs' queue order |
| kept | E-BOTTOM: a corner at y >= 32 (p2_isp_setup `bot` carried to the cutter's run `keep`) | the tag's cache-bypass bit (the TA's), no ISP plumbing | ERV [M D20B] |
| replacement | FIFO among unpinned entries | strict FIFO by fill over 16 key slots; the fill takes a free one of 17 kept rows (the 17th a deadlock guard [G]: a two-volume run's vol 0 hit pins the row its vol 1 miss would evict) | [M D20B]; refsw3 has no pins |
| not kept | found again by the last two keys of its volume while its place lived (LTN 2) | the last key of its volume (LTN 1) in its place while that lives; once its place was freed a **refill**: the planes set up again (the time), no register write, the copy the key's last set-up took (`kl_copy`, one a volume, in p2_tsp_setup: refsw3 `kownLast.copy`) | [M D20B]; [M D19 d19s 1x8 0x10101, below]; bit-exact to refsw3 |
| the overtaking's reach | 15 waiting runs | 15 runs waiting on **not-kept** set-ups; a waiting kept miss does not count | [M D19 family 1 pos 3: H / W pass 16.3 / 15.7 / 15.8, the RTL exactly with this rule; before 15.0 (E-BOTTOM: the new one at x 31 was not kept)] |
| transient rows | 12 | **11** | d19a 0x101 11.2 (table 23): D19 (c) took 12 with the block holding one; under ERV the 32-wide block is kept, so the ~11 ahead are 11 rows (12 gave 12.24 ahead) |

Variants clocked on the failing cells (agents/mt4h/exp, private builds; D19 family 1 ids 13-15, d19a 0x101 b 0 / 1 u 0,
d19s 1x8 at 0x10101):

| variant | H / W passed (pos 3, k 8 / 12 / 15) | ahead b 0 / b 1 u 0 | 1x8 0x10101 untextured / 565 |
|---|---|---|---|
| console | 16.3 / 15.7 / 15.8 | 11.24 / 9.71 | 74.1 / 91.4 |
| MT4 after D21 (a) (E-BOTTOM, LTN 2) | 15.0 / 15.0 / 15.0 | 11.24 / 11.18 | 74.7 / 91.9 |
| K-OWN, first integration (ERV, LTN 1 with the hold, reach on all runs, 12 rows) | 13.7 / 13.9 / 14.0 | 12.24 / 12.20 | 75.4 / 92.5 |
| the same without the hold | 13.7 / 13.9 / 14.0 | 12.24 / 12.20 | 74.7 / 91.9 |
| reach on not-kept waits only | 16.3 / 15.7 / 15.8 | 12.24 / 12.20 | |
| two more kept rows | 13.7 / 13.9 / 14.0 | 12.24 / 12.20 | |
| reach on not-kept waits, 11 rows, the place held (the first integration's hold) | 16.3 / 15.7 / 15.8 | 11.25 / 11.18 | 75.4 / 92.5 |
| the same, the held place taken by its volume's next miss | 16.3 / 15.7 / 15.8 | 11.25 / 11.18 | 75.4 / 92.5 |
| **built**: reach on not-kept waits, 11 rows, the refill | 16.3 / 15.7 / 15.8 | 11.25 / 11.18 | 74.7 / 91.9 |

The 1x8 cells are (scene - twin + 1035) / 128; the twin is the background alone (the sprites behind it), whose runs
re-use one not-kept key. With the place held the twin set the background up once, the console's difference says twice
(+88 clk, 0.7 a sprite at 128 sprites; the cells with fewer sprites hide it in their tolerance). The console's D20 / D20B
pixels are the same with and without the hold (gate_kown 174 / 174 both), so the hold's only witness was refsw3's copy;
the refill gives both. ahead b 1 u 0 (11.18 against 9.71) is a reported cell; the gated median over the 30 cells is
11.17 against 10.90.

### 21.3 The gate (make timing T=setup)

New in the setup stage: **K-OWN** (tools/timing/gate_kown.py; ARCHITECTURE 3.7.1). TM_D20 and TM_D20B run live through
p2-offline (palette writes timed, as the D19 items), and their emissions plus D19's sort-off families through
refsw3-offline 041577bb (tools/timing/kown_ref.sh). Per scene and pixel against the console's log (dreamcast-tests
fit/timemeas_logs): where refsw3 equals the console on 32 bits the RTL is gated on 32 bits, where it equals on alpha only
the RTL's alpha is gated, else the pixel is reported (PLAN D20 (2): the stuck alpha's onset sort off, D18 (b)); the clock
pixels are skipped. gate_d19.py's family 4 readers are now gated against the console in every SPAN_SORT_CFG (the
refsw3-readers list and `--write-ref` are gone). Result (2026-12-15): **PASS, 937 checks** (gate.txt 61, 42 reported;
T6 37; D19 254, 322 reported, 42 of them D22 (a); K-OWN 585: D19 411 scenes, D20 63, D20B 111; pixels gated 102,402 on
32 bits and 370,496 on alpha; 3 scenes reported, D20 (2): the RTL equals the console on all their 168 pixels); the
look-ahead median 11.17 against 10.90; the starting table 218 scenes, 192 below 0, 26 above (as D21's). Wall 1350 s, CPU
19,316 s, J 16, utilisation 89 %, slowest d19 t130-172 1166 s. The stage's mutants (tb/timing/mutants_setup.txt, 22):
store-15, keep-all, keep-none, no-last-key, bypass-ignored, kown-no-copy, fifo-hit-advance, trows-12, reach-counts-kept
and the earlier ones: 22 of 22 caught (1691 s wall). kown-any-tex is the tile testbench's (offspersist catches it, the setup probe does
not); kown-untex is equivalent (the TA sets the Offset bit only with Texture: refta `h.offs = tex && offsBit`). A refill whose register changed in between (another
volume's setter) is reached by no capture, seed or probe scene (a scan of the 1,115 named captures: no refill at all), so
its two mutants live in no list (tb/tsp_tile/mutants.txt "Not here").

### 21.4 Whole frames (reported)

The games chart (agents/sim-vs-hw sim-vs-hw-r8-mt4.svg / .csv, 63 scenes): median RTL / console **1.706x** (D21 1.706x),
3 within +-10 %, total 1.736x; against T17's display-off times median 1.805x (1.799x), 2 within +-10 %. sonic_title rises
1.207x -> 1.563x ([I] LTN 1: its strips' not-kept triangles set up again run by run, which LTN 2 hid), menu / menu2 /
daytona_front fall 4.5-7.9 % (kept by ERV where E-BOTTOM was transient). Whole frames are run-start, pixel and memory bound
(MT5-MT7) and not gated.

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
| TSP setup per seen triangle: untextured / textured / +offset / PT / translucent (sorted per pixel: +1; pre-sorted: ISP-bound ~40) | 39 / 48 / 64 / 58 / 40 / 49 / 65 |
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
