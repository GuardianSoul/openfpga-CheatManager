// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Cheat Manager contributors
// cheat_cpu with APF's command block: everything of the utility core but the pins and the clocks, so the bench
// (scripts/check_core.py) runs the same wiring as the core.
`default_nettype none
module cheat_shell #(parameter FIRMWARE="cheat_fw") (
    input wire clk, input wire power_reset_n,
    input wire [31:0] bridge_addr, input wire bridge_rd, output wire [31:0] bridge_rd_data, input wire bridge_wr, input wire [31:0] bridge_wr_data,
    input wire [31:0] keys,
    input wire video_clk, video_reset, output wire [23:0] rgb, output wire de, hs, vs
);
    wire reset_n, allcomplete, in_menu, up, rd, gf, op, wr, done; wire [15:0] up_id, id; wire [31:0] up_size, slot_size, off, at, len, ps, cmd_q, ram_q;
    wire [2:0] err;
    // bridge_endian_little=1: byte 0 of a file is the low byte of a word
    core_bridge_cmd commands (.clk(clk), .reset_n(reset_n), .bridge_endian_little(1'b1), .bridge_addr(bridge_addr), .bridge_rd(bridge_rd),
        .bridge_rd_data(cmd_q), .bridge_wr(bridge_wr), .bridge_wr_data(bridge_wr_data),
        .status_boot_done(power_reset_n), .status_setup_done(power_reset_n), .status_running(reset_n),
        .dataslot_requestread_ack(1'b1), .dataslot_requestread_ok(1'b1), .dataslot_requestwrite_ack(1'b1), .dataslot_requestwrite_ok(1'b1),
        .dataslot_update(up), .dataslot_update_id(up_id), .dataslot_update_size(up_size), .dataslot_allcomplete(allcomplete),
        .savestate_supported(1'b0), .savestate_addr(32'd0), .savestate_size(32'd0), .savestate_maxloadsize(32'd0), .osnotify_inmenu(in_menu),
        .savestate_start_ack(1'b0), .savestate_start_busy(1'b0), .savestate_start_ok(1'b0), .savestate_start_err(1'b0),
        .savestate_load_ack(1'b0), .savestate_load_busy(1'b0), .savestate_load_ok(1'b0), .savestate_load_err(1'b0),
        .target_dataslot_read(rd), .target_dataslot_write(wr), .target_dataslot_getfile(gf), .target_dataslot_openfile(op),
        .target_dataslot_done(done), .target_dataslot_err(err), .target_dataslot_id(id), .target_dataslot_slotoffset(off),
        .target_dataslot_bridgeaddr(at), .target_dataslot_length(len), .target_buffer_param_struct(ps), .target_buffer_resp_struct(ps),
        .datatable_addr({8'd0,!id[3],1'b1}), .datatable_wren(1'b0), .datatable_data(32'd0), .datatable_q(slot_size));   // two words a slot, in the order of data.json: the list (10), the file (1)
    cheat_cpu #(.FIRMWARE(FIRMWARE)) cpu (.clk(clk), .reset(!power_reset_n), .bridge_wr(bridge_wr), .bridge_rd(bridge_rd), .bridge_addr(bridge_addr),
        .bridge_wr_data(bridge_wr_data), .bridge_rd_data(ram_q), .allcomplete(allcomplete), .in_menu(in_menu),
        .slot_update(up), .slot_update_id(up_id), .slot_update_size(up_size), .slot_size(slot_size),
        .d_read(rd), .d_getfile(gf), .d_openfile(op), .d_write(wr), .d_id(id), .d_offset(off), .d_bridge(at), .d_length(len), .param_struct(ps),
        .d_done(done), .d_error(err), .keys(keys), .video_clk(video_clk), .video_reset(video_reset), .rgb(rgb), .de(de), .hs(hs), .vs(vs));
    assign bridge_rd_data=bridge_addr[31:24]==8'hf8 ? cmd_q : bridge_addr[31:24]==8'h20 ? ram_q : 32'd0;
endmodule
`default_nettype wire
