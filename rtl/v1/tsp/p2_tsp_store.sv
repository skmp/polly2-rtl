// p2_tsp_store: the TSP's set-up store, its run queue (SRQ) and the look-ahead (PLAN M9; ARCHITECTURE 3.7.1; tim 3.7).
// A store entry's planes are a pure function of its key, the tag's parameter block and the render's registers (refsw3
// GetFpuEntry); WHICH runs are set-ups is not transparent since K-OWN (PLAN D20 (1); refsw3 041577bb KownLookup): a
// set-up writes or copies the offset colour register (p2_tsp_setup), so the kept / last-key decisions below are
// refsw3's exactly (kownStore, kownNext, kownLast).
//
//   the SRQ          the sorter's items (p2_rs_t with new_drain, p2_sort), P2_TSP_SRQ_N (32) deep [G], to run start
//                    (p2_tsp_rstart, M10; the testbench in M9). MT4 (PLAN D18 (a); ARCHITECTURE 3.7.1 As built (MT4)): the
//                    oldest passed run whose entries are set up leaves first, ahead of older runs still waiting for their
//                    setups (T6: hits overtake waiting misses), by at most P2_TSP_OT_REACH (15) runs waiting on
//                    transient set-ups (a waiting kept miss does not count [M D19 family 1 pos 3]), never past a
//                    null / eop / eoe item. Since D20 (1) the order changes no offset colour (K-OWN travels with the
//                    set-ups, p2_tsp_setup): only the stuck alpha (PLAN D18 (a))
//   the entries      MT4 after the D20 (1) second probe (PLAN D20 "As decided"; refsw3 041577bb KownLookup; dreamcast-tests
//                    timemeas REPORT.md "D20 (1), second probe", TM_D20B runs 84-100): which runs are set-ups decides
//                    pixels now (K-OWN), so the look-ups are refsw3's exactly, in the runs' queue order:
//                    KEPT: a primitive whose tag has no cache bypass bit (tag bit 28, the ISP/TSP word's bit 21 or
//                    ISP_BACKGND_T's: the TA sets it on every polygon whose tiles are one tile, so a primitive the TA made
//                    is kept iff a vertex reaches the next tile, x or y >= the tile's + 32.0 [M D20B K30, ERV 1278 / 1278
//                    reader lines]) and SPAN_SORT_CFG bit 16 clear (`cache_off`, the TSP cache bypassed: nothing kept
//                    [M D19 0x10101, D20B]). P2_TSP_STORE_N = 16 entries keyed by (tag[31:0], vsel), FIFO by fill: a miss
//                    fills the entry after the last one filled (`rep`), a hit does not refresh its entry, the background
//                    holds an entry like any other [M T6, D19 family 2, D20B v 0 / v 12: 16 FIFO 603 / 608 sort-off lines,
//                    128 / 128 at 0x101; 15 / 17 entries, LRU, NRU, a background with no entry miss lines]. The entry to
//                    fill may still be pinned by runs that have not left the pixel pipe: the miss waits until it is free
//                    (the order of the fills, and so every hit / miss, is the look-ups' alone).
//                    TRANSIENT: every other set-up. Found again only by the key looked up last in its volume (LTN 1: the
//                    run looked up just before it in that volume, any kind, kept and the background included, its own)
//                    [M D20B LTN 1 with kept keys: palettes L2 n1-3, L4 n1; LTN 2 refuted by scenes 95 / 143; the drains of
//                    D20 scenes 18 / 35], in its place while that lives; found again once its place was freed it is set
//                    up again as a refill (job rf: no K-OWN write, the copy its last set-up took) [M D19 d19s 1x8
//                    0x10101: the twin's background set up again]. P2_TSP_TIDS (16) keys may hold a transient place at
//                    once, from the look-up to their runs' last read (the waiting misses the issue passes: up to 15 [M T6,
//                    D19 family 1]); P2_TSP_TROWS (11) rows hold the words, a row bound to a place when p2_tsp_pfetch takes
//                    its job (the setups done ahead of the run shaded: ~11 [M REPORT table 23 11.2; D19 d19a b0 10.3-11.3]).
//                    InVolume, the volume a run's pixel uses: vmask[n] && tag.shadow && rm not PT_PASS0 / PT_PASSN
//                    (refsw_tile.cpp RenderParamTags, PixelFlush_tsp: InVolume ? Col[1] : Col[0], the second TSP / TCW / U
//                    / V with two volumes) [M allfs: a triangle straddling a volume edge is set up twice]; a run that
//                    needs both looks volume 0 up first (refsw3's choice). The words: a header (p2_tsp_hdr_t, with
//                    K-OWN's copy), K (p2_tsp_k_t) and P2_TSP_NPLANE planes (p2_tsp_plane_t) in four banks [die: region 5,
//                    four equal SRAMs; the header and K beside them, the wide and the narrow SRAM: ARCHITECTURE 3.12],
//                    KROWS + TROWS (28) rows
//   the look-ahead   a pointer walking the SRQ from its head: for each run the volumes its pixels need (one, or both for
//                    a run with mixed vmask and the shadow bit), one key a clock; a kept key found in its entry, or a
//                    transient key equal to its volume's last key whose place lives, is pinned again; else a kept key takes the entry `rep`
//                    once it is unpinned, a transient key a free transient place, and a setup job (p2_tsp_pfetch,
//                    p2_tsp_setup: jobs leave in look-up order, so K-OWN's register sees the set-ups in queue order); a key
//                    with no entry or place free waits
//   pins             a key's place is pinned (a count) from the look-ahead's reference until the run's last store read
//                    (`rel`: the pixel pipe's P10, M11; the testbench in M9) [G T6: pins to P10]; a transient place and
//                    its row are freed when its count is 0
//   across entries   kept entries and the last keys are kept across region array entries and tiles (refsw3 041577bb: the
//                    store is emptied at a render's start only; the tiles are [G], no probe crossed one); `flush` (a
//                    render's start: the parameters and the registers change) empties the store
// Read ports: one word a clock of an entry (0 the header, 1 K, 2 .. the planes), the data the clock after (synchronous
// RAMs; the M9 testbench's); and run start's row read (M10, p2_tsp_rstart's coefficient reload): row r of an entry, the
// planes 4r .. 4r + 3 from the four banks at once, with the header and K, the clock after [die: the four equal macros of
// region 5 read side by side, ARCHITECTURE 3.12; M tim 3.8: a reload on a store-index change costs ~1-2 clk, not 11].
// The row read has the banks' read ports when both ask in one clock.
module p2_tsp_store
  import p2_regs_pkg::*;
  import p2_pkg::*;
  import p2_tsp_pkg::*;
  import p2_tsp_prog_pkg::*;
(
  input  logic                          clk,
  input  logic                          rst,
  input  logic                          flush,          // empty the store (a render's start); only while it is idle
  input  logic                          cache_off,      // SPAN_SORT_CFG bit 16 (the TSP cache bypassed): no kept entries
  // the sorter's items, valid/ready
  input  logic                          in_v,
  output logic                          in_rdy,
  input  p2_rs_t                        in_item,
  input  logic                          in_nd,
  // the SRQ's head (run start), valid/ready: the item and the entries of the volumes it needs
  output logic                          out_v,
  input  logic                          out_rdy,
  output p2_rs_t                        out_item,
  output logic                          out_nd,
  output logic [1:0]                    out_need,       // [v]: some pixel of the run uses volume v
  output logic [1:0][P2_TSP_SIDX_BITS-1:0] out_idx,
  // the run's last store read: its pins go (in the order the runs left)
  input  logic                          rel_v,
  input  logic [1:0]                    rel_need,
  input  logic [1:0][P2_TSP_SIDX_BITS-1:0] rel_idx,
  // setup jobs (p2_tsp_pfetch), valid/ready
  output logic                          jb_v,
  input  logic                          jb_rdy,
  output p2_tsp_job_t                   jb,
  // the setup's writes (p2_tsp_setup)
  input  logic                          sh_v,
  input  logic [P2_TSP_SIDX_BITS-1:0]   sh_idx,
  input  p2_tsp_hdr_t                   sh_w,
  input  logic                          sp_v,
  input  logic [P2_TSP_SIDX_BITS-1:0]   sp_idx,
  input  logic [3:0]                    sp_plane,
  input  p2_tsp_plane_t                 sp_w,
  input  logic                          sk_v,
  input  logic [P2_TSP_SIDX_BITS-1:0]   sk_idx,
  input  p2_tsp_k_t                     sk_w,
  input  logic                          done,
  input  logic [P2_TSP_SIDX_BITS-1:0]   done_idx,
  // the read port
  input  logic                          rd_v,
  input  logic [P2_TSP_SIDX_BITS-1:0]   rd_idx,
  input  logic [3:0]                    rd_word,        // 0 header, 1 K, 2 + p plane p
  output p2_tsp_hdr_t                   rd_hdr,
  output p2_tsp_k_t                     rd_k,
  output p2_tsp_plane_t                 rd_plane,
  // run start's row read
  input  logic                          rw_v,
  input  logic [P2_TSP_SIDX_BITS-1:0]   rw_idx,
  input  logic [1:0]                    rw_row,         // planes 4 rw_row .. 4 rw_row + 3
  output p2_tsp_hdr_t                   rw_hdr,
  output p2_tsp_k_t                     rw_k,
  output p2_tsp_plane_t [3:0]           rw_plane,
  // statistics (reported, not gated: T6)
  output logic [5:0]                    t_srq,          // SRQ occupancy (saturating at 63)
  output logic [4:0]                    t_pinned,       // entries pinned
  output logic                          t_la_wait,      // the look-ahead waits for an entry or for room for a job
  output logic                          t_job,          // a setup job issued
  output logic                          t_hit           // a key found in the store
);
  localparam int N  = P2_TSP_STORE_N;     // kept keys (the FIFO's slots)
  localparam int K  = P2_TSP_KROWS;        // kept rows (places and rows 0 .. K - 1): N + 1
  localparam int KB = $clog2(K);
  localparam int NT = P2_TSP_TIDS;         // transient places (K .. K + NT - 1)
  localparam int NR = P2_TSP_TROWS;        // transient rows (K .. K + NR - 1)
  localparam int NP = K + NT;              // places
  localparam int NW = K + NR;              // rows of the RAMs
  localparam int IB = P2_TSP_SIDX_BITS;
  localparam int TB = $clog2(NT);
  localparam int RB = $clog2(NR);
  localparam int QN = P2_TSP_SRQ_N;
  localparam int QB = $clog2(QN);
  // pin counts: at most 2 a run, QN runs plus those after the SRQ (run start, the pixel queue's P2_PXQ_RUNS, the pipe)
  localparam int PB = $clog2(2 * (QN + P2_PXQ_RUNS + 16) + 1);
  // setup jobs waiting for p2_tsp_pfetch: one a place (never full)
  localparam int JOB_N = NP;

  // ---------------------------------------------------------------------------------------------- the SRQ
  // MT4: a compacting queue, place 0 the oldest item; places [0, q_la) the look-ahead has passed (their keys' places
  // known), q_la the look-ahead's item. The issue (P2_TSP_OVERTAKE) takes the oldest passed item whose entries are
  // ready, passing at most P2_TSP_OT_REACH (15) older items still waiting for transient setups (kept misses not counted), but never a boundary item (null,
  // eop or eoe: a pass's or an entry's last), which leaves only as the oldest and is never passed; the queue closes up
  // behind the item that leaves. q_idx holds the keys' places; the entry (row) is found at the issue.
  p2_rs_t [QN-1:0]            q_item;
  logic   [QN-1:0]            q_nd;
  logic   [QN-1:0][1:0]       q_need;
  logic   [QN-1:0][1:0][IB-1:0] q_idx;
  logic   [QB:0]              q_n, q_la;   // items in the SRQ; items the look-ahead has passed and not left
  logic                       push, pop, la_adv;
  assign in_rdy = q_n != (QB+1)'(QN);
  assign push   = in_v && in_rdy;

  // ---------------------------------------------------------------------------------------------- the places
  // kept: a slot (the FIFO's) holds a key, valid, and the kept row its set-up is in; a kept row: set up, its key (the
  // invariant's check); transient: taken, bound to a row, the row; a transient row: taken, set up, its place.
  // K = N + 1 kept rows for N keys [G]: a miss fills slot `rep` and evicts its key at once (the FIFO's order, refsw3's),
  // while that key's row may still be pinned by runs that have not left, the run looking up its second volume among
  // them (its first volume's hit on the evicted key: waiting for its own pin would never end); the new key's set-up goes
  // to a kept row no slot holds once no run pins it
  logic [N-1:0][31:0]   k_tag;
  logic [N-1:0]         k_vsel, e_valid;
  logic [N-1:0][KB-1:0] k_row;
  logic [K-1:0]         e_ready;
  logic [K-1:0][31:0]   kr_tag;
  logic [K-1:0]         kr_vsel;
  logic [NP-1:0][PB-1:0] e_pin;
  logic [$clog2(N)-1:0] rep;          // the slot the next miss fills (FIFO by fill: after the last one filled)
  logic [NT-1:0]        t_valid, t_bound;
  logic [NT-1:0][RB-1:0] t_row;
  logic [NT-1:0][31:0]  t_tag;        // the place's key (the last-key match; the invariant's check)
  logic [NT-1:0]        t_vsel;
  logic [NR-1:0]        r_busy, r_ready;
  logic [NR-1:0][TB-1:0] r_id;
  // the key looked up last in each volume (any kind): a transient key equal to it is found again in its place while
  // the place lives (LTN 1 [M D20B]; refsw3 041577bb kownLast; [M D19 d19a b 3: a sprite cut into 31 runs a line by
  // cheap-shadow sheets, its two volumes' runs alternating, is not set up again run by run]); the register does not
  // hold the place: once no run pins it the place is freed, and the key, found again, is set up again as a REFILL
  // (job rf: the planes again, the K-OWN copy the key's last set-up took, no register write: p2_tsp_setup), so
  // refsw3's copy (kownLast.copy) and the console's time [M D19 d19s 1x8 0x10101: a held place made the twin one
  // set-up short, 75.4 / 92.5 against 74.1 / 91.4 clk a sprite; refilled 74.7 / 91.9])
  logic [1:0]                    lt_v, lt_tr;
  logic [1:0][31:0]              lt_tag;
  logic [1:0][TB-1:0]            lt_id;

  // a place's entry (row) and whether it is set up
  function automatic logic [IB-1:0] f_row(input logic [IB-1:0] id);
    if (int'(id) < K) return id;
    return IB'(K) + IB'(t_row[TB'(int'(id) - K)]);
  endfunction
  function automatic logic f_rdy(input logic [IB-1:0] id);
    if (int'(id) < K) return e_ready[KB'(id)];
    return t_bound[TB'(int'(id) - K)] && r_ready[t_row[TB'(int'(id) - K)]];
  endfunction
  // a row's place (the releases come back as rows)
  function automatic logic [IB-1:0] f_id(input logic [IB-1:0] row);
    if (int'(row) < K) return row;
    return IB'(K) + IB'(r_id[RB'(int'(row) - K)]);
  endfunction

  // the look-ahead's item and the volumes it needs
  p2_rs_t     la_item;
  logic [1:0] la_need;
  logic       la_half;                // the first needed volume is done (an item that needs both)
  logic       la_have;
  assign la_have = q_la != q_n;
  assign la_item = q_item[q_la[QB-1:0]];
  always_comb begin
    logic [31:0] lm, inv;
    logic        vol_ok;
    // pixels n < len; InVolume = vmask[n] && shadow && rm not PT_PASS0 / PT_PASSN
    lm     = 32'hFFFF_FFFF >> (5'd31 - la_item.lenm1);
    vol_ok = la_item.tag.shadow && la_item.rm != P2_RM_PUNCHTHROUGH_PASS0 && la_item.rm != P2_RM_PUNCHTHROUGH_PASSN;
    inv    = vol_ok ? (la_item.vmask & lm) : 32'h0;
    la_need[1] = !la_item.null_ && inv != 32'h0;
    la_need[0] = !la_item.null_ && (inv != lm);
  end
  // the key looked up this clock: volume 0 first, then volume 1
  logic        lk_vsel, lk_v, lk_keep;
  logic [31:0] lk_tag;
  assign lk_vsel = !la_need[0] || la_half;
  assign lk_tag  = la_item.tag;
  // kept: the tag's cache bypass bit clear (the TA's single-tile bit) and SPAN_SORT_CFG bit 16 clear (the TSP cache
  // bypassed: every set-up transient, found only by the last key [M D19 0x10101: W set up again once a sorter window;
  // the hot columns of family 2 miss 0.7-1.8 a line more than with 0x101; D20B 0x10101])
  assign lk_keep = !la_item.tag.cache_bypass && !cache_off;
  assign lk_v    = la_have && !la_item.null_ && !flush;
  logic          hit;
  logic          lt_hit;
  logic [IB-1:0] hit_i;
  always_comb begin
    hit   = 1'b0;
    hit_i = '0;
    for (int i = 0; i < N; i++)
      if (e_valid[i] && k_tag[i] == lk_tag && k_vsel[i] == lk_vsel) begin
        hit   = 1'b1;
        hit_i = IB'(k_row[i]);
      end
  end
  // a transient key equal to its volume's last key (lt_key), found in its place while that lives (lt_hit) or else
  // set up again as a refill
  logic [TB-1:0] lt_hid;
  logic          lt_key;
  assign lt_key = lt_v[lk_vsel] && lt_tr[lk_vsel] && lt_tag[lk_vsel] == lk_tag;
  assign lt_hid = lt_id[lk_vsel];
  assign lt_hit = lt_key && t_valid[lt_hid] && t_tag[lt_hid] == lk_tag && t_vsel[lt_hid] == lk_vsel;
  // a miss fills slot `rep` (FIFO by fill [M D20B]); its set-up goes to the lowest kept row that no slot holds and no
  // run pins (the slot's old row included: it is free once its runs have left)
  logic          vic;
  logic [IB-1:0] vic_i;
  always_comb begin
    logic [K-1:0] held;
    held = '0;
    for (int i = 0; i < N; i++)
      if (e_valid[i]) held[k_row[i]] = 1'b1;
    if (e_valid[rep]) held[k_row[rep]] = 1'b0;      // the key the fill evicts
    vic   = 1'b0;
    vic_i = '0;
    for (int r = K - 1; r >= 0; r--)
      if (!held[r] && e_pin[r] == '0) begin vic = 1'b1; vic_i = IB'(r); end
  end
  // a transient place no run pins is freed (not the one this clock's look-up finds again: it pins it)
  logic [NT-1:0] t_free;
  always_comb
    for (int i = 0; i < NT; i++)
      t_free[i] = t_valid[i] && e_pin[K + i] == '0 && !(lk_v && !lk_keep && lt_hit && lt_hid == TB'(i));
  // a free transient place (the lowest) and a free row (the lowest)
  logic          tvic, rfree;
  logic [TB-1:0] tvic_i;
  logic [RB-1:0] rfree_i;
  always_comb begin
    tvic = 1'b0; tvic_i = '0;
    for (int i = NT - 1; i >= 0; i--)
      if (!t_valid[i]) begin tvic = 1'b1; tvic_i = TB'(i); end
    rfree = 1'b0; rfree_i = '0;
    for (int i = NR - 1; i >= 0; i--)
      if (!r_busy[i]) begin rfree = 1'b1; rfree_i = RB'(i); end
  end
  // the job queue: a job holds its key's place; a transient job is bound to a free row when p2_tsp_pfetch takes it
  // (it is offered only when a row is free)
  p2_tsp_job_t [JOB_N-1:0]      jq;
  logic [$clog2(JOB_N)-1:0]     jq_rp, jq_wp;
  localparam logic [$clog2(JOB_N)-1:0] JQ_LAST = ($clog2(JOB_N))'(JOB_N - 1);
  logic [$clog2(JOB_N+1)-1:0]   jq_n;
  logic                         jq_full, jq_push, jq_pop, jq_tr;
  logic [TB-1:0]                jq_tid;
  assign jq_full = jq_n == ($clog2(JOB_N+1))'(JOB_N);
  assign jq_tr   = int'(jq[jq_rp].sidx) >= K;
  assign jq_tid  = TB'(int'(jq[jq_rp].sidx) - K);
  assign jb_v    = jq_n != '0 && (!jq_tr || rfree);
  always_comb begin
    jb      = jq[jq_rp];
    if (jq_tr)
      jb.sidx = IB'(K) + IB'(rfree_i);
  end
  assign jq_pop  = jb_v && jb_rdy;

  // this clock's look-ahead step
  logic          lk_hit, lk_new, lk_new_k, lk_new_t, lk_wait, lk_done_key;
  logic [IB-1:0] lk_i;
  assign lk_hit      = lk_v && (lk_keep ? hit : lt_hit);
  assign lk_new_k    = lk_v && lk_keep && !hit && vic && !jq_full;
  assign lk_new_t    = lk_v && !lk_keep && !lt_hit && tvic && !jq_full;
  assign lk_new      = lk_new_k || lk_new_t;
  assign lk_wait     = lk_v && !lk_hit && !lk_new;
  assign lk_done_key = lk_hit || lk_new;
  assign lk_i        = lk_keep ? (hit ? hit_i : vic_i) : lt_hit ? IB'(K) + IB'(lt_hid) : IB'(K) + IB'(tvic_i);
  assign jq_push     = lk_new;
  p2_tsp_job_t   jq_new;
  always_comb begin
    jq_new      = '0;
    jq_new.tag  = p2_tag_t'(lk_tag);
    jq_new.vsel = lk_vsel;
    jq_new.sidx = lk_i;
    jq_new.rf   = !lk_keep && lt_key;           // a refill (lt_key without lt_hit: lk_new_t)
  end
  // the item is passed when its last needed key is done (a null item at once)
  assign la_adv = la_have && !flush &&
                  (la_item.null_ || (lk_done_key && (lk_vsel || !la_need[1])));

  // ---------------------------------------------------------------------------------------------- the issue
  // place s of the passed items: the oldest whose entries are ready; with P2_TSP_OVERTAKE an item waiting for a setup
  // is passed, a boundary item never (it is taken only as the oldest)
  logic          ot_sel;
  logic [QB-1:0] ot_s;
  always_comb begin
    logic stop;
    int   nw;                 // runs waiting on a not-kept set-up passed so far
    nw      = 0;
    ot_sel  = 1'b0;
    ot_s    = '0;
    stop    = 1'b0;
    for (int i = 0; i < QN; i++) begin
      logic bnd, rdy, wt;
      bnd = q_item[i].null_ || q_item[i].eop || q_item[i].eoe;
      rdy = (!q_need[i][0] || f_rdy(q_idx[i][0])) && (!q_need[i][1] || f_rdy(q_idx[i][1]));
      // waiting on a not-kept set-up (a transient place): only those count against the reach [M D19 family 1 pos 3:
      // a kept miss a line (the new one at x 31, ERV) waits too, and H / W pass 16.3 / 15.7 / 15.8 there, not 15]
      wt  = (q_need[i][0] && !f_rdy(q_idx[i][0]) && int'(q_idx[i][0]) >= K) ||
            (q_need[i][1] && !f_rdy(q_idx[i][1]) && int'(q_idx[i][1]) >= K);
      if (!stop && !ot_sel && (QB+1)'(i) < q_la) begin
        if (bnd) begin
          if (i == 0 && rdy) begin ot_sel = 1'b1; ot_s = QB'(i); end
          stop = 1'b1;
        end else if (rdy) begin
          ot_sel  = 1'b1;
          ot_s    = QB'(i);
        end else if (P2_TSP_OVERTAKE == 0 || (wt && nw >= P2_TSP_OT_REACH)) begin
          stop = 1'b1;
        end else if (wt) begin
          nw = nw + 1;
        end
      end
    end
  end
  logic [1:0][IB-1:0] out_id;
  assign out_v    = ot_sel;
  assign out_item = q_item[ot_s];
  assign out_nd   = q_nd[ot_s];
  assign out_need = q_need[ot_s];
  assign out_id   = q_idx[ot_s];
  assign out_idx  = {f_row(out_id[1]), f_row(out_id[0])};
  assign pop      = out_v && out_rdy;
  // the releases' places
  logic [1:0][IB-1:0] rel_id;
  assign rel_id = {f_id(rel_idx[1]), f_id(rel_idx[0])};

  always_ff @(posedge clk) begin
    if (rst) begin
      q_n     <= '0;
      q_la    <= '0;
      la_half <= 1'b0;
      e_valid <= '0;
      e_ready <= '0;
      e_pin   <= '0;
      rep     <= '0;
      t_valid <= '0;
      t_bound <= '0;
      r_busy  <= '0;
      r_ready <= '0;
      lt_v    <= '0;
      jq_rp   <= '0;
      jq_wp   <= '0;
      jq_n    <= '0;
    end else begin
      // the SRQ: the look-ahead's writes at its place, the item taken closed up behind, the new item at the end
      begin
        logic [QB-1:0] lp, wp;
        lp = QB'(q_la - (QB+1)'(pop && (QB+1)'(ot_s) < q_la));
        wp = QB'(q_n - (QB+1)'(pop));
        for (int i = 0; i < QN; i++) begin
          if (pop && i >= int'(ot_s) && i < QN - 1) begin
            q_item[i] <= q_item[i+1];
            q_nd[i]   <= q_nd[i+1];
            q_need[i] <= q_need[i+1];
            q_idx[i]  <= q_idx[i+1];
          end
        end
        if (lk_done_key)
          q_idx[lp][lk_vsel] <= lk_i;
        if (la_adv)
          q_need[lp] <= la_need;
        if (push) begin
          q_item[wp] <= in_item;
          q_nd[wp]   <= in_nd;
        end
      end
      q_n  <= q_n + (QB+1)'(push) - (QB+1)'(pop);
      q_la <= q_la + (QB+1)'(la_adv) - (QB+1)'(pop);
      // the look-ahead
      if (lk_new_k) begin
        k_tag[rep]           <= lk_tag;
        k_vsel[rep]          <= lk_vsel;
        e_valid[rep]         <= 1'b1;
        k_row[rep]           <= KB'(vic_i);
        e_ready[KB'(vic_i)]  <= 1'b0;
        kr_tag[KB'(vic_i)]   <= lk_tag;
        kr_vsel[KB'(vic_i)]  <= lk_vsel;
        rep                  <= rep + 1'b1;
      end
      if (lk_new_t) begin
        t_valid[tvic_i] <= 1'b1;
        t_bound[tvic_i] <= 1'b0;
        t_tag[tvic_i]   <= lk_tag;
        t_vsel[tvic_i]  <= lk_vsel;
      end
      if (lk_done_key) begin
        lt_v[lk_vsel]   <= 1'b1;
        lt_tr[lk_vsel]  <= int'(lk_i) >= K;
        lt_tag[lk_vsel] <= lk_tag;
        lt_id[lk_vsel]  <= TB'(int'(lk_i) - K);
      end
      if (la_adv)
        la_half <= 1'b0;
      else if (lk_done_key && !lk_vsel)
        la_half <= 1'b1;
      // a transient job taken by p2_tsp_pfetch: its row
      if (jq_pop && jq_tr) begin
        t_bound[jq_tid]  <= 1'b1;
        t_row[jq_tid]    <= rfree_i;
        r_busy[rfree_i]  <= 1'b1;
        r_ready[rfree_i] <= 1'b0;
        r_id[rfree_i]    <= jq_tid;
      end
      // the setup's end
      if (done) begin
        if (int'(done_idx) < K) e_ready[KB'(done_idx)] <= 1'b1;
        else                    r_ready[RB'(int'(done_idx) - K)] <= 1'b1;
      end
      // pins: + the look-ahead's key, - the runs' last reads
      for (int i = 0; i < NP; i++) begin
        logic [PB-1:0] inc, dec;
        inc = (lk_done_key && lk_i == IB'(i)) ? PB'(1) : PB'(0);
        dec = PB'(rel_v && rel_need[0] && rel_id[0] == IB'(i)) + PB'(rel_v && rel_need[1] && rel_id[1] == IB'(i));
        e_pin[i] <= e_pin[i] + inc - dec;
      end
      // a transient place no run pins and no last key holds is freed, with its row
      for (int i = 0; i < NT; i++)
        if (t_free[i]) begin
          t_valid[i]        <= 1'b0;
          t_bound[i]        <= 1'b0;
          if (t_bound[i]) begin
            r_busy[t_row[i]]  <= 1'b0;
            r_ready[t_row[i]] <= 1'b0;
          end
        end
      if (flush) begin
        e_valid <= '0;
        e_ready <= '0;
        t_valid <= '0;
        t_bound <= '0;
        r_busy  <= '0;
        r_ready <= '0;
        lt_v    <= '0;
        rep     <= '0;
      end
      // the jobs
      if (jq_push) begin
        jq[jq_wp] <= jq_new;
        // wrap at JOB_N (N + TIDS need not be a power of two: tids-8's 24 hung with a free-running pointer)
        jq_wp     <= (jq_wp == JQ_LAST) ? '0 : jq_wp + 1'b1;
      end
      if (jq_pop)
        jq_rp <= (jq_rp == JQ_LAST) ? '0 : jq_rp + 1'b1;
      jq_n <= jq_n + ($clog2(JOB_N+1))'(jq_push) - ($clog2(JOB_N+1))'(jq_pop);
    end
  end

  // ---------------------------------------------------------------------------------------------- the words
  // the header and K: one RAM each, a write port (the setup) and a read port
  p2_tsp_hdr_t [NW-1:0] m_hdr;
  p2_tsp_k_t   [NW-1:0] m_k;
  always_ff @(posedge clk) begin
    if (sh_v) m_hdr[sh_idx] <= sh_w;
    if (sk_v) m_k[sk_idx]   <= sk_w;
    if (rd_v) begin
      rd_hdr <= m_hdr[rd_idx];
      rd_k   <= m_k[rd_idx];
    end
    if (rw_v) begin
      rw_hdr <= m_hdr[rw_idx];
      rw_k   <= m_k[rw_idx];
    end
  end
  // the planes: four banks, plane p in bank p mod 4 at row (entry, p / 4); one plane written a clock, one read
  localparam int ROWS = 3;              // ceil(P2_TSP_NPLANE / 4)
  p2_tsp_plane_t [3:0]    bank_q;
  logic [1:0]             rd_bank;
  genvar b;
  generate
    for (b = 0; b < 4; b = b + 1) begin : g_bank
      p2_tsp_plane_t [NW*ROWS-1:0] mem;
      logic [3:0] rp;
      assign rp = rd_word - 4'd2;
      always_ff @(posedge clk) begin
        if (sp_v && sp_plane[1:0] == 2'(b))
          mem[sp_idx * ROWS + 32'(sp_plane[3:2])] <= sp_w;
        if (rw_v)
          bank_q[b] <= mem[rw_idx * ROWS + 32'(rw_row)];
        else if (rd_v && rd_word >= 4'd2 && rp[1:0] == 2'(b))
          bank_q[b] <= mem[rd_idx * ROWS + 32'(rp[3:2])];
      end
      assign rw_plane[b] = bank_q[b];
    end
  endgenerate
  always_ff @(posedge clk)
    if (rd_v) rd_bank <= 2'(rd_word - 4'd2);
  assign rd_plane = bank_q[rd_bank];

  // ---------------------------------------------------------------------------------------------- statistics
  always_comb begin
    logic [5:0] c;
    c = '0;
    for (int i = 0; i < K; i++)
      if (e_pin[i] != '0) c = c + 6'd1;
    for (int i = 0; i < NT; i++)
      if (t_valid[i] && e_pin[K + i] != '0) c = c + 6'd1;
    t_pinned = c > 6'd31 ? 5'd31 : 5'(c);      // kept rows and transient places pinned (saturating; a place the last-key
                                               // register holds unpinned is not counted: it lives until the next flush)
  end
  generate
    if (QN > 63) begin : g_srq_sat
      assign t_srq = q_n > (QB+1)'(63) ? 6'd63 : 6'(q_n);   // saturates at 63
    end else begin : g_srq
      assign t_srq = 6'(q_n);
    end
  endgenerate
  assign t_la_wait = lk_wait;
  assign t_job     = lk_new;
  assign t_hit     = lk_hit;
`ifndef SYNTHESIS
  // a run's release finds its place pinned (no count wraps)
  always_ff @(posedge clk)
    if (!rst && rel_v)
      for (int v = 0; v < 2; v++)
        if (rel_need[v] && e_pin[rel_id[v]] == '0)
          $error("p2_tsp_store: a release of entry %0d (place %0d, volume %0d), which no run pins", rel_idx[v], rel_id[v], v);
  // MT4: an issued run's entries hold its keys and are set up (the overtaking's invariant)
  always_ff @(posedge clk)
    if (!rst && pop && !out_item.null_)
      for (int v = 0; v < 2; v++)
        if (out_need[v]) begin
          if (int'(out_id[v]) < K) begin
            logic [KB-1:0] k;
            k = KB'(out_id[v]);
            if (!(e_ready[k] && kr_tag[k] == out_item.tag && kr_vsel[k] == v[0]))
              $error("p2_tsp_store: run tag %08x volume %0d issued with kept row %0d holding tag %08x vsel %0d ready %0d",
                     out_item.tag, v, k, kr_tag[k], kr_vsel[k], e_ready[k]);
          end else if (!(t_valid[TB'(int'(out_id[v]) - K)] && f_rdy(out_id[v]) && t_tag[TB'(int'(out_id[v]) - K)] == out_item.tag &&
                         t_vsel[TB'(int'(out_id[v]) - K)] == v[0]))
            $error("p2_tsp_store: run tag %08x volume %0d issued with transient place %0d (row %0d) holding tag %08x", out_item.tag,
                   v, out_id[v], out_idx[v], t_tag[TB'(int'(out_id[v]) - K)]);
        end
`endif
endmodule
