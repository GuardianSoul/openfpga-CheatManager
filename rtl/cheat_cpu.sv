// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Cheat Manager contributors
// The utility core without its APF shell (docs/how-it-works.md): a SERV RISC-V CPU, 256 KiB RAM that APF reads and
// writes too, APF target commands (read, getfile, openfile, write), the buttons and a picture of 267 x 240 points.
//
// CPU map: 0x00000000 RAM (APF: bridge 0x20000000), 0x00040000 16 KiB more for the CPU alone
//          0x80000000 W command (0 read, 1 getfile, 2 openfile, 3 write); R {in menu 6, file picked 5, all slots ready 4,
//                     command running 3, last error 2:0}
//          0x80000004 W slot; R buttons that are down    0x80000008 W file offset; R the picked slot
//          0x8000000C W RAM address; R the picked file's size
//          0x80000010 W length; R frames                0x80000014 W forget the pick; R the size of the file in the slot
//          0x80000018 W the line with the pill 3:0, 15 = none, and whether it starts a quarter in 4      0x8000001C W grey texts: a bit a line 15:0, and whether the page is a list of small lines 16, the message is on red 17 or blue 18, there is one 19, and the pill is dark grey with white letters 20
//          0x80000020 R the first button press that waits: 31 there is one, 15:0 the buttons; W 0 it is done, 1 forget them all
//          0x80000024 W the switches of the lines, two bits each: 0 none, 1 a ring, 3 a disc
//          0x80000028, 2C W where a small line's points are, four bits each from line 1 and from line 8     0x80000030 W the scroll bar: its first row 7:0 and its length 15:8     0x80000034 W what is yellow: in the bottom line from point 8:0 to 17:9, and small line 1 in 18, 2 in 19
//          0xC0000000 W the points, 9 words a row, the leftmost in bit 31: 240 rows of the picture, 16 of a small line that isn't shown yet, 28 of the message
// What 18 to 34 say is seen from the next picture on after a write to 18, all of it at once; until then bit 7 of the first word is set.
`default_nettype none
module cheat_cpu #(parameter FIRMWARE="cheat_fw") (
    input wire clk, reset,
    input wire bridge_wr, bridge_rd,
    input wire [31:0] bridge_addr, bridge_wr_data,
    output wire [31:0] bridge_rd_data,       // the word at the address of the bridge_rd before (as psx_cue_mount)
    input wire allcomplete, in_menu,
    input wire slot_update, input wire [15:0] slot_update_id, input wire [31:0] slot_update_size, slot_size,
    output reg d_read=0, d_getfile=0, d_openfile=0, d_write=0,
    output reg [15:0] d_id=0, output reg [31:0] d_offset=0, output wire [31:0] d_bridge, output reg [31:0] d_length=0,
    output wire [31:0] param_struct,
    input wire d_done, input wire [2:0] d_error,
    input wire [31:0] keys,
    input wire video_clk, video_reset,
    output reg [23:0] rgb=0, output reg de=0, hs=0, vs=0
);
    // ---- CPU
    wire [31:0] ib_adr, db_adr, db_dat, rdt; wire [3:0] db_sel; wire ib_cyc, db_we, db_cyc;
    reg ack=0;
    serv_rf_top #(.RESET_PC(32'd0), .WITH_CSR(0), .W(4), .RESET_STRATEGY("MINI")) cpu (
        .clk(clk), .i_rst(reset), .i_timer_irq(1'b0),
        .o_ibus_adr(ib_adr), .o_ibus_cyc(ib_cyc), .i_ibus_rdt(rdt), .i_ibus_ack(ack && ib_cyc),
        .o_dbus_adr(db_adr), .o_dbus_dat(db_dat), .o_dbus_sel(db_sel), .o_dbus_we(db_we), .o_dbus_cyc(db_cyc),
        .i_dbus_rdt(rdt), .i_dbus_ack(ack && db_cyc),
        .o_ext_rs1(), .o_ext_rs2(), .o_ext_funct3(), .i_ext_rd(32'd0), .i_ext_ready(1'b0), .o_mdu_valid());
    wire [31:0] adr=db_cyc ? db_adr : ib_adr;
    wire go=(ib_cyc || db_cyc) && !ack;
    always @(posedge clk) ack<=!reset && go;
    wire io_wr=go && db_cyc && db_we && adr[31:30]==2'b10;

    // ---- RAM: port A the CPU, port B APF. APF samples a read's data before it pulses bridge_rd and reads one word ahead.
    reg [15:0] b_rd_addr=0; reg rd_1=0;
    always @(posedge clk) begin rd_1<=bridge_rd; if (bridge_rd && !rd_1) b_rd_addr<=bridge_addr[17:2]; end
    wire b_we=bridge_wr && bridge_addr[31:18]==14'h0800;
    wire [31:0] a_q;
    genvar k;
    generate for (k=0;k<4;k=k+1) begin : lane
        cheat_ram #(.HEX({FIRMWARE, k==0 ? "0.hex" : k==1 ? "1.hex" : k==2 ? "2.hex" : "3.hex"})) ram (.clk(clk),
            .a_addr(adr[17:2]), .a_we(go && db_cyc && db_we && !adr[31] && !adr[18] && db_sel[k]), .a_d(db_dat[8*k+:8]), .a_q(a_q[8*k+:8]),
            .b_addr(bridge_wr ? bridge_addr[17:2] : b_rd_addr), .b_we(b_we), .b_d(bridge_wr_data[8*k+:8]), .b_q(bridge_rd_data[8*k+:8]));
    end endgenerate
    wire [31:0] h_q; reg high=0; always @(posedge clk) high<=adr[18];
    generate for (k=0;k<4;k=k+1) begin : upper
        cheat_high ram (.clk(clk), .addr(adr[13:2]), .we(go && db_cyc && db_we && !adr[31] && adr[18] && db_sel[k]), .d(db_dat[8*k+:8]), .q(h_q[8*k+:8]));
    end endgenerate

    // ---- registers and APF commands: the request holds until its done has fallen and risen
    reg [17:0] ram_at=0; reg [1:0] state=0; reg [2:0] err=0;
    reg [4:0] pill=15, pill_v=15; reg [20:0] grey=0, grey_v=0; reg [19:0] tint=0, tint_v=0; reg [29:0] switches=0, switches_v=0; reg [55:0] map=0, map_v=0; reg [15:0] bar=0, bar_v=0; reg look=0;      // the program's, and what is seen
    reg picked=0; reg [15:0] pick_id=0; reg [31:0] pick_size=0;
    assign d_bridge={14'h0800,ram_at}, param_struct=d_bridge;
    (* async_reg="true" *) reg [2:0] vs_s=0; reg [31:0] frames=0;
    always @(posedge clk) begin vs_s<={vs_s[1:0],vs}; if (vs_s[1] && !vs_s[2]) frames<=frames+1; end
    always @(posedge clk) begin
        if (vs_s[1] && !vs_s[2] && look) begin look<=0; {pill_v,grey_v,switches_v,map_v,bar_v,tint_v}<={pill,grey,switches,map,bar,tint}; end      // behind the picture's last row
        if (io_wr) case (adr[5:2])
            0: begin state<=1; {d_write,d_openfile,d_getfile,d_read}<=4'd1<<db_dat[1:0]; end
            1: d_id<=db_dat[15:0];
            2: d_offset<=db_dat;
            3: ram_at<=db_dat[17:0];
            4: d_length<=db_dat;
            5: picked<=0;
            6: begin pill<=db_dat[4:0]; look<=1; end
            7: grey<=db_dat[20:0];
            9: switches<=db_dat[29:0];
            10: map[27:0]<=db_dat[27:0];
            11: map[55:28]<=db_dat[27:0];
            12: bar<=db_dat[15:0];
            13: tint<=db_dat[19:0];
            default: ;
        endcase
        if (state==1 && !d_done) state<=2;
        if (state==2 && d_done) begin state<=0; err<=d_error; {d_write,d_openfile,d_getfile,d_read}<=0; end
        if (slot_update) begin picked<=1; pick_id<=slot_update_id; pick_size<=slot_update_size; end
        if (reset) begin state<=0; {d_write,d_openfile,d_getfile,d_read}<=0; picked<=0; end
    end
    // Every press once, in order, whatever the program is doing: a button that goes down is kept here until the program has seen it.
    // It counts at once, but not again before it has been up for some 20 ms: the contact of a button flickers, also when it is let go, and by then another page can be there.
    wire [9:0] key={keys[15:14],keys[7:0]}; reg [9:0] key_1=10'h3FF; reg [17:0] up_clk=0; reg [2:0] up_for[0:9]; integer b; reg [9:0] press[0:15]; reg [4:0] press_in=0, press_out=0;
    wire [9:0] down=key & ~key_1; wire waits=press_in!=press_out, full=press_in==(press_out^5'd16);
    always @(posedge clk) begin
        up_clk<=up_clk+1'b1;
        for (b=0; b<10; b=b+1)
            if (key[b]) begin key_1[b]<=1'b1; up_for[b]<=0; end
            else if (up_clk==0) begin if (up_for[b]==3'd5) key_1[b]<=1'b0; else up_for[b]<=up_for[b]+1'b1; end
        if (|down && !full) begin press[press_in[3:0]]<=down; press_in<=press_in+1'b1; end
        if (io_wr && adr[5:2]==8) begin if (db_dat[0]) press_out<=press_in; else if (waits) press_out<=press_out+1'b1; end
        if (reset) begin press_in<=0; press_out<=0; key_1<=10'h3FF; end
    end
    reg [31:0] io_q=0; reg io_sel=0;
    always @(posedge clk) begin
        io_sel<=adr[31];
        case (adr[5:2])
            0: io_q<={24'd0,look,in_menu,picked,allcomplete,state!=0,err};
            1: io_q<={16'd0,key_1[9:8],6'd0,key_1[7:0]};       // without the flicker: a button that is held stays held
            2: io_q<={16'd0,pick_id};
            3: io_q<=pick_size;
            5: io_q<=slot_size;
            8: io_q<={waits,15'd0,press[press_out[3:0]][9:8],6'd0,press[press_out[3:0]][7:0]};
            default: io_q<=frames;
        endcase
    end
    assign rdt=io_sel ? io_q : high ? h_q : a_q;

    // ---- picture: 800 x 720 at 40.5 MHz, half the Pocket's screen each way, three pixels a point. Black; nine lines of 28 points
    // from row 2, of which 26 are used. The chosen line is a white pill with round ends, points 4-262, or from 53 as in the Pocket's own menus, its letters black.
    (* ramstyle="M10K, no_rw_check" *) reg [31:0] points[0:2559];
    integer i; initial for (i=0;i<2560;i=i+1) points[i]=0;
    always @(posedge clk) if (go && db_cyc && db_we && adr[31:30]==2'b11) points[adr[13:2]]<=db_dat;
    reg [9:0] x=0, y=0; reg [1:0] xs=0, ys=0; reg [8:0] px=0; reg [7:0] py=0; reg [11:0] row_at=0;        // xs, ys: the pixel in its point
    reg [3:0] small_line=0; reg [4:0] small_in=24;
    reg [3:0] band=15; reg [4:0] in=26;                                                 // the line and the row in it
    wire last_x=x==899, last_y=y==749;
    always @(posedge video_clk) begin
        if (video_reset) begin x<=0; y<=0; xs<=0; ys<=0; px<=0; py<=0; row_at<=0; band<=15; in<=26; small_line<=0; small_in<=5'd24; end
        else if (!last_x) begin x<=x+1'b1; xs<=xs==2 ? 2'd0 : xs+1'b1; if (xs==2) px<=px+1'b1; end
        else begin
            x<=0; xs<=0; px<=0; y<=last_y ? 10'd0 : y+1'b1; ys<=last_y || ys==2 ? 2'd0 : ys+1'b1;
            if (last_y) begin py<=0; row_at<=0; band<=15; in<=26; small_line<=0; small_in<=5'd24; end
            else if (ys==2) begin small_in<=small_in==13 ? 5'd0 : small_in+1'b1; if (small_in==13 && small_line!=15) small_line<=small_line+1'b1; py<=py+1'b1; row_at<=next_at; in<=in==27 ? 5'd0 : in+1'b1; if (in==27) band<=band+1'b1; end
        end
    end
    // Where the next row's points are: a message has its own, and a small line has them where the program says, so that a list moves without being drawn again.
    wire [7:0] next_y=py+1'b1; wire [3:0] at=map_v[{small_line[3:0],2'b00}+:4]; wire note=grey_v[19] && next_y>=198 && next_y<226;
    wire [11:0] next_at=note ? (next_y==198 ? 12'd2304 : row_at+4'd9) : next_y==226 ? 12'd2034 : list && small_in==13 && small_line<14 ? (at==15 ? 12'd2160 : 12'd72+({at,7'd0}-{at,1'b0}))
        : list && small_in==13 && small_line==14 ? 12'd1962 : row_at+4'd9;
    // Which line this is. A list has small ones of 14 points: number 1 from row 22, up to 14, and over that the title.
    wire list=grey_v[16]; wire [3:0] line=list ? small_line : band; wire [2:0] mid_small=small_in<7 ? small_in[2:0] : 4'd13-small_in[3:0];
    // The colour behind a message, red for something that went wrong: rows 197-223, with round corners.
    wire box=|grey_v[18:17] && (band==6 && in==27 || band==7 && in<26);
    wire [2:0] corner=band==6 ? 3'd4 : in==0 ? 3'd3 : in==1 ? 3'd2 : in==2 || in==22 ? 3'd1 : in>22 ? in[2:0]-3'd5 : 3'd0;
    // how far the pill's round ends go in on each row
    reg [3:0] inset; wire [4:0] mid=in<13 ? in : 5'd25-in;
    always @* if (list) case (mid_small) 0: inset=4'd4; 1: inset=4'd3; 2: inset=4'd2; 3: inset=4'd1; default: inset=0; endcase
        else case (mid) 0: inset=4'd9; 1: inset=4'd7; 2: inset=4'd5; 3: inset=4'd4; 4: inset=4'd3; 5,6: inset=4'd2; 7,8: inset=4'd1; default: inset=0; endcase
    // The switch on a small line, a circle of 10 x 10 points, 251 to 260 and row 2 to 11 of its line, in the middle of it. in_x, in_y: how far from its nearest side.
    wire [8:0] sx=px-9'd251; wire [3:0] sy=small_in[3:0]-4'd2, in_x=sx[3:0]<5 ? sx[3:0] : 4'd9-sx[3:0], in_y=sy<5 ? sy : 4'd9-sy; wire [4:0] both=in_x+in_y;
    wire in_switch=list && line!=0 && line!=15 && sy<10 && px>=251 && px<261;
    wire [1:0] switch_here=line==15 ? 2'd0 : switches_v[{line,1'b0}+:2];
    reg [31:0] word=0; reg [4:0] bit1=0; reg on_bar=0, on_pill=0, on_red=0, red2=0, dim1=0, dot=0, dim2=0, field=0, yellow1=0, yellow2=0; reg [2:0] c1=0, c2=0;
    reg [1:0] part=0, kind=0; wire lit=word[bit1] | kind[0] & part[1] & (kind[1] | part[0]);      // a point of the text, or of the switch
    always @(posedge video_clk) begin
        word<=points[row_at+px[8:5]]; part<={both>=3, both==3 | in_x==0 | in_y==0}; kind<=in_switch ? switch_here : 2'd0; on_bar<=px>=265 && px<267 && py>=bar_v[7:0] && py<{1'b0,bar_v[7:0]}+bar_v[15:8]; bit1<=~px[4:0]; on_pill<=line==pill_v[3:0] && (list ? line!=15 : in<26) && px>=(pill_v[4] ? 6'd53 : 6'd4)+inset && px<263-inset;
        on_red<=box && px>=9'd4+corner && px<9'd263-corner; red2<=on_red;
        dim1<=band<9 && px<264 && grey_v[line];   // the scroll bar is never grey
        c1<={x<800 && y<720, x>=828 && x<868, y>=725 && y<728};
        dot<=lit^(on_pill && !grey_v[20])^on_bar; field<=on_pill && grey_v[20]; yellow2<=yellow1 && !on_pill;
        yellow1<=py>=226 ? px>=tint_v[8:0] && px<tint_v[17:9] : list && (line==1 && tint_v[18] || line==2 && tint_v[19]); dim2<=dim1 && lit; c2<=c1;
        {de,hs,vs}<=c2; rgb<=!c2[2] ? 24'd0 : dim2 ? 24'h808080 : dot ? (yellow2 ? 24'hFFCC00 : 24'hFFFFFF) : field ? 24'h404040 : red2 ? (grey_v[18] ? 24'h0050C0 : 24'hC00000) : 24'd0;
    end
endmodule

module cheat_ram #(parameter HEX="cheat_fw0.hex") (
    input wire clk, input wire [15:0] a_addr, b_addr, input wire a_we, b_we, input wire [7:0] a_d, b_d,
    output reg [7:0] a_q=0, b_q=0
);
    // the firmware leaves a buffer alone while APF uses it, so no port reads a byte the other writes
    (* ramstyle="M10K, no_rw_check" *) reg [7:0] mem[0:65535];
    initial $readmemh(HEX, mem);
    always @(posedge clk) begin if (a_we) mem[a_addr]<=a_d; a_q<=mem[a_addr]; end
    always @(posedge clk) begin if (b_we) mem[b_addr]<=b_d; b_q<=mem[b_addr]; end
endmodule

module cheat_high (input wire clk, input wire [11:0] addr, input wire we, input wire [7:0] d, output reg [7:0] q=0);
    (* ramstyle="M10K, no_rw_check" *) reg [7:0] mem[0:4095];
    integer i; initial for (i=0;i<4096;i=i+1) mem[i]=0;
    always @(posedge clk) begin if (we) mem[addr]<=d; q<=mem[addr]; end
endmodule
`default_nettype wire
