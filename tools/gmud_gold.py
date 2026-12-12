# Add to the GP160's GMUD (gmud160.bin) parts of 黄金英雄坛说 that GGV left out of the port.
# Usage: python3 gmud_gold.py gmud160.bin OUT.bin
#
# The GP160 version is GGV's port of the NC1020 gold edition (黄金英雄坛说): same NPC numbers, items
# and save, but its talk dispatcher (third bank $4A6C) keeps only 6 of gold's 13 NPCs with their own
# handlers. This adds back those that need no rooms the 2D world lacks, translated from gold's code
# (its second bank, $7882 on) onto this version's routines and memory:
#
#   石料管事 and 工地管事 (平安镇渡口): carry a 石料 from one to the other. 石料管事 gives one only
#   while 经验 is 1,000 to 99,999, and no sooner than 180 ticks after the last; 工地管事 pays
#   经验 / 1500 + 40 as 经验 and half that as 潜能. Like the tasks, the errand isn't saved.
#   白瑞德 (大雪山寨): to his own disciple with 雪山剑法 at 150 or more who brings a 王蛇胆, he
#   teaches 雪花六出's sixth sword (a flag in the save the port's fight code already reads).
#   华岳 (茅山脚下): takes a 500,000 金钱 donation, when you have it, for one more 福缘.
#   干匠 (茅山), from 经验 150,000: an exam of four spars with 墨邪, each with a weapon he lends you
#   that you must fight with; then, talking to him in place of walking into 铸剑谷 (a room this
#   version lacks), pull a blade (500 内力, three chances in five), choose 刀 剑 杖 or 鞭 from a
#   menu (gold asked for digit keys, which the GP160 lacks), name it at the next load, and
#   upgrade it for (level + 1) x 100,000 经验 and half your 经验 in 金钱, rolling gold's title,
#   prefix and suffix (better with 福缘). Equipping it adds its bonuses, as in gold; this version
#   had left item $4D unusable. Picked in the bag, it shows gold's inscription: a word for each of
#   the title, prefix and suffix. The forge's code is gold's second bank $6698-$7152.
#   The altars: gold's 村长 gives 青龙坛地图 from 经验 80,000; beating a 坛主 to the death clears
#   their altar, takes its map and pays gold's reward (the next map is among their things, as in
#   gold), and all eight cleared shows "你已经功德圆满!". Gold's altars were rooms only their map
#   led to; here the 坛主 and their 喽猡 stand in existing rooms where gold has each altar,
#   and are only there (drawn, in the way, answering) for someone carrying that map.
#   Gold's code is its second bank $ACFB-$AFE9.
#   Not gold's: a 毛笔 to pick up in 武馆, where 小书童 says he picked one up (room object $C8).
#
# The code goes into the third bank's free space, with five hooks in the first bank (before the
# password at a load, where using item $4D did nothing, where an item's description is fetched,
# after a fight to the death, and where the one met is checked to be alive) that reach it through
# five spare third-bank function slots; the room drawing's alive check (first-bank function $5F)
# and a hook in the second bank's step check hide the altars' men. The 坛主 and 喽猡 go into the
# map bank's NPC table, the rooms after it moving down. The third bank ends with a mark the GP160
# core's GMUD editor looks for, to know the game adds a forged weapon's bonuses. The game sums its
# own bytes from file offset $200 on at start and refuses to run if the total differs from a
# constant kept before that offset, so the constant is updated to match.
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dis6502
import nc1020_port

BANK = 0x8000
TALK_BANK = 2            # the third bank: talk, tasks, masters
DISPATCH = 0x4A6F        # LDY #count / LDA #<table / STA $80 / LDA #>table / STA $81
OLD_TABLE = 0x4A7E       # 6 NPC numbers, then 6 handler addresses
ADDED = 0x8400           # free space in the third bank ($83E5-$BFFF is FF)
CHECKSUM = 0x4109        # in the first bank: LDA #b0 STA $80 LDA #b1 STA $81 LDA #b2 STA $82 LDA #b3
# A mark that this copy is this tool's, with its version, for the GP160 core's GMUD editor
# (gmud_gold_version) to find: the end of the third bank lies at a block's $FF0 in the flash.
MARK = 0xBFF0
VERSION = 1


class Asm:
    """A small 6502 assembler: one instruction or label per line, $hex numbers, #<label / #>label,
    BRK fn,grp for system calls, .text "..." for a GB2312 message (ended by two zeros) and .gb "..."
    for GB2312 bytes alone (a menu's labels)."""
    OPS = {(name, mode): code for code, (name, mode) in dis6502.OPCODES.items()}

    def __init__(self, origin):
        self.origin, self.out, self.labels, self.fixups = origin, bytearray(), {}, []

    def num(self, s):
        return int(s[1:], 16) if s.startswith('$') else int(s)

    def line(self, text):
        if text.strip().startswith(('.text', '.gb')):
            # GB2312 text between the first and last quote; \xNN puts in a byte (the message
            # format's codes, or a quote); .text ends it with two zeros
            body = text[text.index('"') + 1:text.rindex('"')]
            for part in re.split(r'(\\x[0-9A-Fa-f]{2})', body):
                if part.startswith('\\x'):
                    self.out.append(int(part[2:], 16))
                else:
                    self.out += part.encode('gb2312')
            if text.strip().startswith('.text'):
                self.out += b'\0\0'
            return
        text = text.split(';')[0].strip()
        if not text:
            return
        if text.endswith(':'):
            self.labels[text[:-1]] = self.origin + len(self.out)
            return
        if text.startswith('.byte'):
            self.out += bytes(self.num(v.strip()) for v in text[5:].split(','))
            return
        if text.startswith('.word'):
            v = text[5:].strip()
            if v.startswith('$'):
                self.out += self.num(v).to_bytes(2, 'little')
            else:
                self.fixups.append((len(self.out), v, 'word')); self.out += b'\0\0'
            return
        op, _, arg = text.partition(' ')
        op, arg = op.upper(), arg.replace(' ', '')
        if op == 'BRK':
            fn, grp = arg.split(',')
            self.out += bytes((0, self.num(fn), self.num(grp)))
        elif not arg:
            self.out.append(self.OPS.get((op, 'imp')) if (op, 'imp') in self.OPS else self.OPS[(op, 'acc')])
        elif arg == 'A':
            self.out.append(self.OPS[(op, 'acc')])
        elif arg[0] == '#':
            self.out.append(self.OPS[(op, 'imm')])
            v = arg[1:]
            if v[0] in '<>':
                self.fixups.append((len(self.out), v[1:], v[0])); self.out.append(0)
            else:
                self.out.append(self.num(v))
        elif (op, 'rel') in self.OPS:
            self.out.append(self.OPS[(op, 'rel')])
            self.fixups.append((len(self.out), arg, 'rel')); self.out.append(0)
        elif arg.startswith('(') and arg.endswith('),Y'):
            self.out += bytes((self.OPS[(op, 'izy')], self.num(arg[1:-3])))
        else:
            base, _, index = arg.partition(',')
            if base.startswith('$') and len(base) <= 3 and (op, {'': 'zp', 'X': 'zpx', 'Y': 'zpy'}[index]) in self.OPS:
                self.out += bytes((self.OPS[(op, {'': 'zp', 'X': 'zpx', 'Y': 'zpy'}[index])], self.num(base)))
            else:
                self.out.append(self.OPS[(op, {'': 'abs', 'X': 'abx', 'Y': 'aby'}[index])])
                if base.startswith('$'):
                    v = self.num(base); self.out += bytes((v & 0xFF, v >> 8))
                else:
                    self.fixups.append((len(self.out), base, 'word')); self.out += b'\0\0'

    def source(self, text):
        for line in text.splitlines():
            self.line(line)

    def value(self, label):
        m = re.fullmatch(r'(\w+)([+-]\d+)?', label)
        return self.labels[m.group(1)] + (int(m.group(2)) if m.group(2) else 0)

    def build(self):
        for pos, label, kind in self.fixups:
            v = self.value(label)
            if kind == 'word':
                self.out[pos], self.out[pos + 1] = v & 0xFF, v >> 8
            elif kind == '<':
                self.out[pos] = v & 0xFF
            elif kind == '>':
                self.out[pos] = v >> 8
            else:
                d = v - (self.origin + pos + 1)
                assert -128 <= d <= 127, 'branch to %s out of range' % label
                self.out[pos] = d & 0xFF
        return bytes(self.out)


# Memory of the running game (see GMUD.md): the save's first block is at $22EA.
CODE = r'''
; say: show the message at X:A (copied to the game's message buffer, as its own handlers do)
say:
    STA $90
    STX $91
    LDY #$00
say_copy:
    LDA ($90),Y
    STA $3205,Y
    INY
    CPY #$FA
    BCC say_copy
    LDA #$05
    STA $A6
    LDA #$32
    STA $A7
    BRK $2C,$30
    BRK $5D,$30
    RTS

; 石料管事. ERRAND bit 7: carrying a 石料; bit 6: one was given, at the tick count in GIVEN.
stone:
    BIT $2190
    BVC stone_fresh
    BPL stone_wait
    LDA #<m_lazy
    LDX #>m_lazy
    JMP say
stone_wait:
    CLC
    LDA $2191
    ADC #$B4
    STA $80
    LDA $2192
    ADC #$00
    STA $81
    LDA $2193
    ADC #$00
    STA $82
    LDA $2194
    ADC #$00
    STA $83
    LDA $22F2
    CMP $83
    BNE stone_waited
    LDA $22F1
    CMP $82
    BNE stone_waited
    LDA $22F0
    CMP $81
    BNE stone_waited
    LDA $22EF
    CMP $80
stone_waited:
    BCS stone_fresh
    LDA #<m_not_needed
    LDX #>m_not_needed
    JMP say
stone_fresh:
    LDA $2311
    ORA $2310
    BNE stone_enough
    LDA $230F
    CMP #$03
    BNE stone_low
    LDA $230E
    CMP #$E8
stone_low:
    BCS stone_enough
    LDA #<m_no_exp
    LDX #>m_no_exp
    JMP say
stone_enough:
    LDA $2311
    BNE stone_grand
    LDA $2310
    CMP #$01
    BNE stone_high
    LDA $230F
    CMP #$86
    BNE stone_high
    LDA $230E
    CMP #$A0
stone_high:
    BCC stone_give
stone_grand:
    LDA #<m_too_grand
    LDX #>m_too_grand
    JMP say
stone_give:
    LDA #$57
    STA $206E
    BRK $57,$30
    BCS stone_given
    LDA #<m_too_much
    LDX #>m_too_much
    JMP say
stone_given:
    LDA #$C0
    STA $2190
    LDA $22EF
    STA $2191
    LDA $22F0
    STA $2192
    LDA $22F1
    STA $2193
    LDA $22F2
    STA $2194
    LDA #<m_take
    LDX #>m_take
    JMP say

; 工地管事
site:
    BIT $2190
    BMI site_expected
    LDA #<m_who
    LDX #>m_who
    JMP say
site_expected:
    LDA $2190
    AND #$7F
    STA $2190
    LDX #$00
site_find:
    LDA $23BC,X
    BEQ site_next
    LDA $23BB,X
    CMP #$57
    BEQ site_found
site_next:
    INX
    INX
    CPX #$28
    BCC site_find
    LDA #<m_lost
    LDX #>m_lost
    JMP say
site_found:
    DEC $23BC,X
    LDA #<m_thanks
    LDX #>m_thanks
    JSR say
    LDX #$04
site_exp:
    LDA $230D,X
    STA $7F,X
    DEX
    BNE site_exp
    LDA #$DC
    STA $84
    LDA #$05
    STA $85
    BRK $07,$31
    CLC
    LDA $80
    ADC #$28
    STA $2155
    LDA $81
    ADC #$00
    STA $2156
    LSR A
    STA $2158
    LDA $2155
    ROR A
    STA $2157
    CLC                 ; 经验 += $2155, 潜能 += $2157, as the reward routine at $55FA does
    LDA $230E
    ADC $2155
    STA $230E
    LDA $230F
    ADC $2156
    STA $230F
    BCC site_exp_done
    INC $2310
    BNE site_exp_done
    INC $2311
site_exp_done:
    CLC
    LDA $232D
    ADC $2157
    STA $232D
    LDA $232E
    ADC $2158
    STA $232E
    LDA #$CD            ; its message, "你被奖励了: ... 点实战经验 ... 点潜能", shown like the others
    LDX #$58
    JMP say

; 白瑞德 teaches 雪花六出's sixth sword to his own disciple with 雪山剑法 at 150 or more who brings
; a 王蛇胆. The fight code already reads the flag (bit 7 of save offset 206, $22A5). Otherwise he
; talks as he always did: the handler returns "not handled" to the dispatcher's caller.
bai:
    LDA $22FA           ; the master
    CMP #$6F
    BNE bai_plain
    BIT $22A5
    BMI bai_plain
    LDA $2338           ; how many skills; 4 bytes each from $2339: number, level, progress
    ASL A
    ASL A
    STA $80
    LDX #$00
bai_skill:
    CPX $80
    BCS bai_plain
    LDA $2339,X
    CMP #$26            ; 雪山剑法
    BEQ bai_level
    INX
    INX
    INX
    INX
    BNE bai_skill
bai_level:
    LDA $233A,X
    CMP #$96
    BCC bai_plain
    LDX #$00
bai_find:
    LDA $23BC,X
    BEQ bai_next
    LDA $23BB,X
    CMP #$58            ; 王蛇胆
    BEQ bai_found
bai_next:
    INX
    INX
    CPX #$28
    BCC bai_find
bai_plain:
    PLA                 ; back past the dispatcher, carry clear: talk as usual
    PLA
    CLC
    RTS
bai_found:
    DEC $23BC,X
    LDA $22A5
    ORA #$80
    STA $22A5
    LDA #<m_sixth
    LDX #>m_sixth
    JMP say

; 华岳 asks for a donation and, from 500,000 金钱, takes it and raises 福缘 (save offset 47) by
; one, up to 250. There is no question first, as in gold.
hua:
    LDA #<m_alms
    LDX #>m_alms
    JSR say
    LDA $2332           ; 金钱 >= 500,000 ($07A120)?
    BNE hua_rich
    LDA $2331
    CMP #$07
    BNE hua_cmp
    LDA $2330
    CMP #$A1
    BNE hua_cmp
    LDA $232F
    CMP #$20
hua_cmp:
    BCS hua_rich
    RTS
hua_rich:
    SEC
    LDA $232F
    SBC #$20
    STA $232F
    LDA $2330
    SBC #$A1
    STA $2330
    LDA $2331
    SBC #$07
    STA $2331
    LDA $2332
    SBC #$00
    STA $2332
    LDA $2319
    CMP #$FA
    BCS hua_thanks
    INC $2319
hua_thanks:
    LDA #<m_blessed
    LDX #>m_blessed
    JMP say

; ---------------------------------------------------------------------------------------------
; 干匠 and the forge (gold's second bank $6698-$7152). Gold's save fields, with this version's
; second block one byte lower from offset 34 on:
;   EXAM $229D: bits 0-3 the four exams passed, bit 7 admitted to the forge
;   OWN  $22BE: bit 7 a weapon of your own (item $4D), bit 5 being made (named at the next load)
;   NAME $22BF: its name, 8 bytes
;   REC  $22D1: its item record: kind (2), type (1 刀, 6 剑, 7 杖, 9 鞭), level, attack bonus,
;               prefix (1, 2 fight effects $22E1/$22E2; 3 闪避; 4 命中) and its value,
;               suffix (1-5: 膂力 to 容貌) and its value
; and RAM that isn't saved: $2195 the exam weapon, $2196 the item place being equipped, $2197 a
; roll, $2198-$219F the costs (or the title roll's sums; during an exam fight $219E/$219F keep
; the picture of the one faced), $21A0 the exam, $21A1 the menu's choice.

; ask: show the message at X:A with a yes/no; carry clear for yes
ask:
    STA $90
    STX $91
    LDY #$00
ask_copy:
    LDA ($90),Y
    STA $3205,Y
    INY
    CPY #$FA
    BCC ask_copy
    JSR box
    BRK $32,$30
    PHP
    BRK $7A,$30
    PLP
    RTS

; box: lay out the message buffer and set the box it is shown in
box:
    LDA #$05
    STA $A6
    LDA #$32
    STA $A7
    BRK $2C,$30
    LDA #$06
    STA $044A
    LDA #$14
    STA $044B
    LDA #$96
    STA $044C
    LDA #$64
    STA $044D
    RTS

; tell: show the message at X:A in a box until a key is pressed, for screens without the map's
; message line (after a fight)
tell:
    STA $90
    STX $91
    LDY #$00
tell_copy:
    LDA ($90),Y
    STA $3205,Y
    INY
    CPY #$FA
    BCC tell_copy
    JSR box
    BRK $2F,$30
    BRK $36,$30
    BRK $7A,$30
    RTS

; save: write the game's save as its own save does (first bank $4A68)
save:
    LDX #$C6
save_main:
    LDA $22E9,X
    STA $3104,X
    DEX
    BNE save_main
    LDX #$46
save_more:
    LDA $229C,X
    STA $31CA,X
    DEX
    BNE save_more
    LDA #$05
    STA $80
    LDA #$31
    STA $81
    LDA #$0C
    STA $82
    LDA #$01
    STA $83
    JMP $65B2

gan:
    LDA $2311           ; 经验 >= 150,000 ($0249F0)?
    BNE gan_ok
    LDA $2310
    CMP #$02
    BNE gan_cmp
    LDA $230F
    CMP #$49
    BNE gan_cmp
    LDA $230E
    CMP #$F0
gan_cmp:
    BCS gan_ok
    PLA                 ; talk as usual
    PLA
    CLC
    RTS
gan_ok:
    BIT $229D
    BPL gan_exam
    LDA #<m_open
    LDX #>m_open
    JSR say
    JMP forge
gan_exam:
    LDA #$00            ; the exam starts again each time
    STA $229D
    LDA #<m_ask
    LDX #>m_ask
    JSR say
exam_next:
    LDA $2069
    ORA #$80
    STA $2069
    JSR exam_step
    BCS exam_go
    RTS
exam_go:
    BIT $229D
    BPL exam_fight
    RTS
exam_fight:
    LDA #$93            ; spar with 墨邪
    STA $54
    LDA #$94
    STA $50
    BRK $70,$30
    LDA $21AA
    ORA #$80
    STA $21AA
    LDA $21AF
    AND #$7F
    STA $21AF
    LDA $2057           ; the fight shows the picture of the one faced, 干匠: show 墨邪's
    STA $219E
    LDA $2058
    STA $219F
    LDA #$D3
    STA $2057
    LDA #$01
    STA $2058
    BRK $63,$30
    LDA $219E
    STA $2057
    LDA $219F
    STA $2058
    LDA $21AA
    AND #$7F
    STA $21AA
    LDA $231C           ; lost with 生命 under half its limit...
    STA $80
    LDA $231D
    STA $81
    LSR $81
    ROR $80
    LDA $231B
    CMP $81
    BNE exam_mine
    LDA $231A
    CMP $80
exam_mine:
    BCC exam_lost
    LDA $20CC           ; ... or with 墨邪 at half or more
    STA $80
    LDA $20CD
    STA $81
    LSR $81
    ROR $80
    LDA $20CB
    CMP $81
    BNE exam_hers
    LDA $20CA
    CMP $80
exam_hers:
    BCC exam_won
exam_lost:
    LDA #<m_fail
    LDX #>m_fail
exam_end:
    JSR say
    JMP take_weapon
exam_won:
    LDA $2324
    AND #$7F
    CMP $2195
    BEQ exam_right
    LDA $21A0           ; not with the weapon given
    ASL A
    TAY
    LDA wrong+1,Y
    TAX
    LDA wrong,Y
    JMP exam_end
exam_right:
    JSR take_weapon
    LDY $21A0
    LDA $229D
    ORA bits,Y
    STA $229D
    LDA #<m_again
    LDX #>m_again
    JSR say
    JMP exam_next

; exam_step: give the next exam's weapon (carry set), or with all four passed admit (carry set,
; bit 7); carry clear when the bag is full
exam_step:
    LDY #$00
step_find:
    LDA $229D
    AND bits,Y
    BEQ step_found
    INY
    CPY #$04
    BCC step_find
    LDA $229D
    ORA #$80
    STA $229D
    LDA #<m_pass
    LDX #>m_pass
    JSR say
    SEC
    RTS
step_found:
    STY $21A0
    LDA weapons,Y
    STA $2195
    STA $206E
    BRK $57,$30
    BCS step_given
    LDA #<m_bag
    LDX #>m_bag
    JSR say
    CLC
    RTS
step_given:
    LDA $21A0
    ASL A
    TAY
    LDA given+1,Y
    TAX
    LDA given,Y
    JSR say
    SEC
    RTS

; take_weapon: take the exam weapon back, taking it off first if worn
take_weapon:
    LDX #$00
take_find:
    LDA $23BC,X
    BEQ take_next
    LDA $23BB,X
    AND #$7F
    CMP $2195
    BEQ take_found
take_next:
    INX
    INX
    CPX #$28
    BCC take_find
    RTS
take_found:
    LDA $23BB,X
    BPL take_it
    LDA #$00
    STA $2324
    STA $230C
    LDY $21A0
    CLC
    LDA $230B
    ADC dodge,Y
    STA $230B
take_it:
    DEC $23BC,X
    RTS

; the forge: pull a blade, choose what it becomes, or upgrade it
forge:
    LDA $22BE
    BMI forge_own
    AND #$20
    BEQ pull
    JMP choose
forge_own:
    AND #$20
    BEQ forge_upgrade
    LDA #<m_forging
    LDX #>m_forging
    JMP say
forge_upgrade:
    JMP upgrade

pull:
    LDA $231F           ; 内力 >= 500?
    CMP #$01
    BNE pull_cmp
    LDA $231E
    CMP #$F4
pull_cmp:
    BCS pull_try
    LDA #<m_stuck
    LDX #>m_stuck
    JMP say
pull_try:
    SEC
    LDA $231E
    SBC #$F4
    STA $231E
    LDA $231F
    SBC #$01
    STA $231F
    LDA #$05
    STA $04C4
    LDA #$00
    STA $04C5
    BRK $0A,$31
    CMP #$03
    BCS pull_got
    LDA #<m_little
    LDX #>m_little
    JMP say
pull_got:
    LDA $22BE
    ORA #$20
    STA $22BE
    LDA #<m_got
    LDX #>m_got
    JSR say
choose:
    LDA #$00
    STA $21A1
choose_draw:
    LDY #$00            ; the menu: a heading, then the four with a mark at the choice
    LDX #$00
choose_head:
    LDA m_choose,X
    STA $3205,Y
    INY
    INX
    CMP #$00
    BNE choose_head
    LDX #$00
choose_line:
    LDA #$20
    CPX $21A1
    BNE choose_mark
    LDA #$3E
choose_mark:
    STA $3205,Y
    INY
    LDA #$20
    STA $3205,Y
    INY
    TXA
    ASL A
    STX $80
    TAX
    LDA kinds,X
    STA $3205,Y
    INY
    LDA kinds+1,X
    STA $3205,Y
    INY
    LDA #$00
    STA $3205,Y
    INY
    LDX $80
    INX
    CPX #$04
    BCC choose_line
    LDA #$00
    STA $3205,Y
    JSR box
    BRK $2F,$30
    BRK $36,$30
    CMP #$14
    BEQ choose_up
    CMP #$15
    BEQ choose_down
    CMP #$1B
    BEQ choose_done
    CMP #$0D
    BNE choose_draw
    LDX $21A1           ; made: kind 2, the type chosen, all else 0
    LDA types,X
    STA $22D2
    LDA #$02
    STA $22D1
    LDA #$00
    LDX #$06
choose_clear:
    STA $22D2,X
    DEX
    BNE choose_clear
    LDA $22BE
    ORA #$A0
    STA $22BE
    BRK $7A,$30
    JSR save
    LDA #<m_forging
    LDX #>m_forging
    JMP say
choose_up:
    DEC $21A1
    BPL choose_again
    LDA #$03
    STA $21A1
    BNE choose_again
choose_down:
    INC $21A1
    LDA $21A1
    CMP #$04
    BCC choose_again
    LDA #$00
    STA $21A1
choose_again:
    JMP choose_draw
choose_done:
    BRK $7A,$30
    RTS

; upgrade (gold $6A4F): it costs (level + 1) x 100,000 经验, which you must have, and half your 经验
; in 金钱
upgrade:
    LDA $22D3
    CLC
    ADC #$01
    STA $80
    LDA #$00
    STA $81
    STA $82
    STA $83
    LDA #$A0
    STA $84
    LDA #$86
    STA $85
    LDA #$01
    STA $86
    LDA #$00
    STA $87
    BRK $04,$31
    LDX #$03
up_need:
    LDA $80,X
    STA $2198,X
    LDA $230E,X
    STA $219C,X
    DEX
    BPL up_need
    LSR $219F
    ROR $219E
    ROR $219D
    ROR $219C
    LDA #<m_welcome
    LDX #>m_welcome
    JSR ask
    BCC up_go
    RTS
up_go:
    LDA $2324
    CMP #$CD            ; holding it (item $4D, worn)
    BNE up_exp
    LDA #<m_put_down
    LDX #>m_put_down
    JMP say
up_exp:
    LDX #$03
up_exp_cmp:
    LDA $230E,X
    CMP $2198,X
    BNE up_exp_done
    DEX
    BPL up_exp_cmp
up_exp_done:
    BCS up_money
    LDA #<m_green
    LDX #>m_green
    JMP say
up_money:
    LDX #$03
up_money_cmp:
    LDA $232F,X
    CMP $219C,X
    BNE up_money_done
    DEX
    BPL up_money_cmp
up_money_done:
    BCS up_pay
    LDA #<m_poor
    LDX #>m_poor
    JMP say
up_pay:
    SEC
    LDX #$00
up_pay_byte:
    LDA $232F,X
    SBC $219C,X
    STA $232F,X
    INX
    TXA
    EOR #$04
    BNE up_pay_byte
    JSR roll_title
    JSR roll_prefix
    JSR roll_suffix
    INC $22D3
    LDA #<m_made
    LDX #>m_made
    JSR ask
    BCS up_saved
    LDA $22BE
    ORA #$20
    STA $22BE
up_saved:
    JMP save

; roll_title (gold $6BCF, $6FEC): the attack bonus. The roll is weighted by 经验 from 100,000 to
; 1,100,000: a weighted index, less one, times 5, plus 0-4
roll_title:
    LDA #$64
    STA $04C4
    LDA #$00
    STA $04C5
    BRK $0A,$31
    STA $2197
    LDX #$03
title_exp:
    LDA $230E,X
    STA $80,X
    DEX
    BPL title_exp
    LDA #$00            ; 经验 < 100,000 ($0186A0): index 0
    LDX #$03
title_low:
    LDA $80,X
    CMP low,X
    BNE title_low_done
    DEX
    BPL title_low
title_low_done:
    BCS title_weigh
    LDA #$00
    JMP title_value
title_weigh:
    LDX #$03            ; at most 1,100,000 ($10C8E0)
title_high:
    LDA $80,X
    CMP high,X
    BNE title_high_done
    DEX
    BPL title_high
title_high_done:
    BCC title_div
    LDX #$03
title_cap:
    LDA high,X
    STA $80,X
    DEX
    BPL title_cap
title_div:
    LDA #$20            ; / 20,000
    STA $84
    LDA #$4E
    STA $85
    BRK $07,$31
    LDA $80
    SEC
    SBC #$05
    STA $2198           ; the weighting's top index
    ASL A
    STA $219A
    LDA #$14
    STA $2199
    JSR weighted
    SEC
    SBC #$01
    BCS title_value
    LDA #$00
title_value:
    LDX #$05
    BRK $02,$31
    LDA $80
    STA $2198
    LDA #$05
    STA $04C4
    LDA #$00
    STA $04C5
    BRK $0A,$31
    CLC
    ADC $2198
    STA $22D4
    RTS

; weighted (gold $70A7): a random index by the weights of weight() below
weighted:
    JSR weight
    LDA $80
    STA $04C4
    LDA $81
    STA $04C5
    BRK $0A,$31
    LDA $80
    STA $90
    LDA $81
    STA $91
    LDA #$13
    STA $2198
    JSR weight
    LDA $81
    CMP $91
    BNE w_first
    LDA $80
    CMP $90
w_first:
    BCS w_low
    LDA #$14
    STA $2198
w_up:
    JSR weight
    LDA $81
    CMP $91
    BNE w_up_cmp
    LDA $80
    CMP $90
w_up_cmp:
    BCS w_done
    INC $2198
    JMP w_up
w_low:
    LDA #$01
    STA $2198
w_low_up:
    JSR weight
    LDA $81
    CMP $91
    BNE w_low_cmp
    LDA $80
    CMP $90
w_low_cmp:
    BCS w_done
    INC $2198
    JMP w_low_up
w_done:
    LDA $2198
    RTS

; weight (gold $710B): k x 20 + (k - 1) x k x top x 2 / 4, for k = $2198
weight:
    LDA $2198
    LDX $2199
    BRK $02,$31
    LDA $80
    STA $8E
    LDA $81
    STA $8F
    LDA $2198
    SEC
    SBC #$01
    LDX $2198
    BRK $02,$31
    LDA $219A
    STA $82
    LDA #$00
    STA $83
    BRK $03,$31
    LSR $83
    ROR $82
    ROR $81
    ROR $80
    LSR $83
    ROR $82
    ROR $81
    ROR $80
    CLC
    LDA $80
    ADC $8E
    STA $80
    LDA $81
    ADC $8F
    STA $81
    RTS

; roll_prefix (gold $6BE6): from the rest of the title roll, plus 福缘: 命中, 闪避 or a fight effect
roll_prefix:
    LDA #$00
    STA $22D5
    LDA #$64
    SEC
    SBC $2197
    STA $04C4
    LDA #$00
    STA $04C5
    BRK $0A,$31
    STA $2197
    CLC
    ADC $2319
    CMP #$14
    BCC pre_none
    SEC
    SBC #$14
    CMP #$3C
    BCC pre_none
    SEC
    SBC #$3C
    CMP #$28
    BCC pre_value
    LDA #$28
pre_value:
    LDX #$0A
    BRK $05,$31
    LDX #$03
    BRK $02,$31
    LDA $80
    STA $22D6
    LDA #$04
    STA $04C4
    LDA #$00
    STA $04C5
    BRK $0A,$31
    CLC
    ADC #$01
    STA $22D5
pre_none:
    RTS

; roll_suffix (gold $6C3A): an attribute, 膂力 to 根骨
roll_suffix:
    LDA #$64
    SEC
    SBC $2197
    STA $04C4
    LDA #$00
    STA $04C5
    BRK $0A,$31
    CMP #$14
    BCC suf_none
    SEC
    SBC #$14
    CLC
    ADC $2319
    CMP #$14
    BCC suf_none
    SEC
    SBC #$14
    CMP #$50
    BCC suf_value
    LDA #$50
suf_value:
    LDX #$14
    BRK $05,$31
    LDX #$05
    BRK $02,$31
    LDA $80
    STA $22D8
    LDA #$04
    STA $04C4
    LDA #$00
    STA $04C5
    BRK $0A,$31
    CLC
    ADC #$01
    STA $22D7
suf_none:
    RTS

; wield (third bank function 2, from the first bank's item use, gold $6D54): put on or take off
; the weapon of your own, with its bonuses. $2196 is its place in the bag.
wield:
    LDX $2196
    BIT $2324
    BPL wield_on
    BIT $206E
    BMI wield_off
    RTS
wield_on:
    LDA $206E
    EOR #$80
    STA $23BB,X
    STA $2324
    CLC
    LDA $230C
    ADC $22D4
    BCC on_attack
    LDA #$FF
on_attack:
    STA $230C
    LDA $22D5
    CMP #$01
    BNE on_2
    LDA $22D6
    STA $22E1
    JMP on_suffix
on_2:
    CMP #$02
    BNE on_3
    LDA $22D6
    STA $22E2
    JMP on_suffix
on_3:
    CMP #$03
    BNE on_4
    CLC
    LDA $230B
    ADC $22D6
    BCC on_3_set
    LDA #$FF
on_3_set:
    STA $230B
    JMP on_suffix
on_4:
    CMP #$04
    BNE on_suffix
    CLC
    LDA $230A
    ADC $22D6
    BCC on_4_set
    LDA #$FF
on_4_set:
    STA $230A
on_suffix:
    LDY $22D7
    BEQ on_done
    CPY #$06
    BCS on_done
    CLC
    LDA $2313,Y
    ADC $22D8
    BCC on_suffix_set
    LDA #$FF
on_suffix_set:
    STA $2313,Y
on_done:
    RTS
wield_off:
    LDA $206E
    EOR #$80
    STA $23BB,X
    STA $2324
    SEC
    LDA $230C
    SBC $22D4
    BCS off_attack
    LDA #$00
off_attack:
    STA $230C
    LDA $22D5
    CMP #$01
    BNE off_2
    LDA #$00
    STA $22E1
    JMP off_suffix
off_2:
    CMP #$02
    BNE off_3
    LDA #$00
    STA $22E2
    JMP off_suffix
off_3:
    CMP #$03
    BNE off_4
    SEC
    LDA $230B
    SBC $22D6
    BCS off_3_set
    LDA #$00
off_3_set:
    STA $230B
    JMP off_suffix
off_4:
    CMP #$04
    BNE off_suffix
    SEC
    LDA $230A
    SBC $22D6
    BCS off_4_set
    LDA #$00
off_4_set:
    STA $230A
off_suffix:
    LDY $22D7
    BEQ off_done
    CPY #$06
    BCS off_done
    SEC
    LDA $2313,Y
    SBC $22D8
    BCS off_suffix_set
    LDA #$00
off_suffix_set:
    STA $2313,Y
off_done:
    RTS

; name (third bank function 1, at each load before the password; gold $6ECB): a weapon made but
; not yet named gets its name, through the firmware's text input as the password does
name:
    LDA $22BE
    AND #$A0
    CMP #$A0
    BEQ name_ask
    RTS
name_ask:
    LDX #$A0
    LDA #$00
name_clear:
    STA $02BF,X
    DEX
    BNE name_clear
    LDX #$14
name_prompt:
    LDA m_name-1,X
    STA $02BF,X
    DEX
    BNE name_prompt
    LDX #$06
name_label:
    LDA m_label-1,X
    STA $02D3,X
    DEX
    BNE name_label
    LDA #$00
    STA $047E
    STA $0487
    STA $094B
    STA $051E
    LDA #$30
    LDX #$00
    STA $0952
    STX $0953
    BRK $0E,$92
    LDX #<name_input
    LDY #>name_input
    BRK $05,$C6
    CMP #$19
    BEQ name_ask
    CMP #$1B
    BEQ name_none
    LDA $02DA
    BEQ name_none
    LDX #$08
name_copy:
    LDA $02D9,X
    STA $22BE,X
    DEX
    BNE name_copy
    LDA $22BE
    AND #$DF
    STA $22BE
    JMP save
name_none:
    RTS
name_input:
    .byte $1A,$08,$21

bits:
    .byte $01,$02,$04,$08
weapons:
    .byte $0B,$11,$15,$16
dodge:
    .byte $01,$00,$02,$00
types:
    .byte $01,$06,$07,$09
low:
    .byte $A0,$86,$01,$00
high:
    .byte $E0,$C8,$10,$00
given:
    .word m_blade
    .word m_sword
    .word m_staff
    .word m_whip
wrong:
    .word m_not_blade
    .word m_not_sword
    .word m_not_staff
    .word m_not_whip
kinds:
.text "刀剑杖鞭"

; inscribe: item $4D's description when picked in the bag, as gold's (its second bank $6C86): a
; line engraved near the handle with a word for the title, one for the prefix and one for the
; suffix, each by how big it is. Built at $3205, where the ROM's descriptions are put. As in gold,
; with no prefix the text ends after the title's word.
inscribe:
    LDX #$00
ins_intro:
    LDA m_engraved,X
    BEQ ins_clear
    STA $3205,X
    INX
    BNE ins_intro
ins_clear:
    LDA #$00
    STA $3205,X
    INX
    CPX #$3A
    BCC ins_clear
    LDA $22D4
    LDX #$05
    BRK $05,$31
    ASL A
    ASL A
    TAY
    LDX #$2C
ins_title:
    LDA titles,Y
    STA $3205,X
    INY
    INX
    CPX #$30
    BCC ins_title
    LDA $22D5
    BEQ ins_suffix
    LDX #$03
    LDA $22D6
    BRK $05,$31
    ASL A
    ASL A
    STA $2197
    LDA $22D5
    ASL A
    TAY
    LDA prefixes-2,Y
    STA $90
    LDA prefixes-1,Y
    STA $91
    LDY $2197
    LDX #$30
ins_prefix:
    LDA ($90),Y
    STA $3205,X
    INY
    INX
    CPX #$34
    BCC ins_prefix
ins_suffix:
    LDA $22D7
    BEQ ins_done
    LDX #$05
    LDA $22D8
    BRK $05,$31
    ASL A
    ASL A
    STA $2197
    LDA $22D7
    ASL A
    TAY
    LDA suffixes-2,Y
    STA $90
    LDA suffixes-1,Y
    STA $91
    LDY $2197
    LDX #$34
ins_suffix_copy:
    LDA ($90),Y
    STA $3205,X
    INY
    INX
    CPX #$38
    BCC ins_suffix_copy
ins_done:
    LDA #$05
    STA $A6
    LDA #$32
    STA $A7
    RTS

m_engraved:
.text "这是一件你自制的兵刃,靠近手柄处写了一行小字:"
; gold's words (its second bank $76D0-$7881), four bytes each; the title's every 5 points (gold
; lists 观日 to 华凤 twice), the prefix's every 3 (fight effects 1 and 2, 闪避, 命中) and the
; suffix's every 5 (膂力 to 容貌, in gold's order)
titles:
.text "锯齿开光破甲狼牙罗刹修罗菩提金光雾光地火烈风巨索青冥白虹青虹霓虹金蛇紫霞碧水观日飞影太风太渊松鹤凤翔龙翔华凤观日飞影太风太渊松鹤凤翔龙翔华凤黄龙玉龙天龙莫邪七星鱼肠龙泉三才五圣乱神霸王天后帝王昆仑练狱浩然屠龙依天日月风云天地乾坤无极轩辕"
prefixes:
    .word pre_1
    .word pre_2
    .word pre_3
    .word pre_4
suffixes:
    .word suf_1
    .word suf_2
    .word suf_3
    .word suf_4
    .word suf_5
pre_1:
.text "一品怪力绿波蔓陀鹤顶"
pre_2:
.text "绿野灵泉天芝玉露蟠桃"
pre_3:
.text "混沌狻猊熊罴麒麟天盾"
pre_4:
.text "雷电紫电飓电飞火绝世"
suf_1:
.text "泻力合宇人宇地宇天宇"
suf_2:
.text "沉水合渊人渊地渊天渊"
suf_3:
.text "晦明合灵人灵地灵天灵"
suf_4:
.text "暗光合玄人玄地玄天玄"
suf_5:
.text "笑颦弱水戏候樱华天仙"

; ---------------------------------------------------------------------------------------------
; The altars (gold's second bank $ACFB-$AFE9). ALTARS $22A7 (save offset 208): a bit per altar
; cleared, in the order of the table below; the maps are items $4F-$56 in the same order, and the
; load code already gives back the map of the first altar not cleared. The 坛主 and 喽猡 stand in
; rooms the tool adds them to; as gold's altars could only be reached with their map, they are
; only drawn for, and only answer, someone carrying it.

; has_item: carry set if item A is in the bag, with X its place
has_item:
    STA $2197
    LDX #$00
has_find:
    LDA $23BC,X
    BEQ has_next
    LDA $23BB,X
    AND #$7F
    CMP $2197
    BEQ has_found
has_next:
    INX
    INX
    CPX #$28
    BCC has_find
    CLC
    RTS
has_found:
    SEC
    RTS

; 村长: from 经验 80,000, while 青龙坛 isn't cleared, gives 青龙坛地图 to someone without one, and
; leaves it at that (gold goes on to his task in the same talk); otherwise talks as before
cun:
    LDA $2311
    BNE cun_exp
    LDA $2310
    CMP #$01
    BCC cun_talk
    BNE cun_exp
    LDA $230F
    CMP #$38
    BCC cun_talk
    BNE cun_exp
    LDA $230E
    CMP #$80
    BCC cun_talk
cun_exp:
    LDA $22A7
    AND #$01
    BNE cun_talk
    LDA #$4F
    JSR has_item
    BCS cun_talk
    LDA #$4F
    STA $206E
    BRK $57,$30
    BCC cun_talk
    LDA #<m_map
    LDX #>m_map
    JMP say
cun_talk:
    JMP $4A90

; meet: before anyone is drawn or answers (first bank $57D7 and the second bank's drawing):
; $21A2 = 0 for a 坛主 or 喽猡 when the map of their altar isn't carried, otherwise 1
meet:
    LDA #$01
    STA $21A2
    LDA $50
    LDX #$00
meet_find:
    CMP gang,X
    BEQ meet_found
    INX
    INX
    CPX #$3C
    BCC meet_find
    RTS
meet_found:
    LDA gang+1,X
    JSR has_item
    BCS meet_done
    DEC $21A2
meet_done:
    RTS

; won: after a fight to the death (first bank $670E), as gold's $AD59: a 坛主 beaten clears their
; altar, takes its map and pays the altar's reward; all eight cleared, "你已经功德圆满!"
won:
    LDA $50
    LDX #$00
won_find:
    CMP altars,X
    BEQ won_found
    INX
    INX
    INX
    INX
    INX
    INX
    INX
    INX
    CPX #$40
    BCC won_find
    RTS
won_found:
    LDA altars+1,X
    AND $22A7
    BEQ won_new
    LDA #<m_cleared
    LDX #>m_cleared
    JMP tell
won_new:
    STX $2198
    LDA altars+1,X
    ORA $22A7
    STA $22A7
    TXA
    LSR A
    LSR A
    LSR A
    STA $2199
    CLC
    ADC #$4F
    JSR has_item
    BCC won_pay
    DEC $23BC,X
won_pay:
    LDX $2198
    CLC
    LDA altars+2,X
    ADC $230E
    STA $230E
    LDA altars+3,X
    ADC $230F
    STA $230F
    BCC won_money
    INC $2310
    BNE won_money
    INC $2311
won_money:
    CLC
    LDA altars+4,X
    ADC $232F
    STA $232F
    LDA altars+5,X
    ADC $2330
    STA $2330
    BCC won_force
    INC $2331
    BNE won_force
    INC $2332
won_force:
    CLC
    LDA altars+6,X
    ADC $2320
    STA $2320
    BCC won_skills
    INC $2321
won_skills:
    LDA altars+7,X
    BEQ won_say
    LDX $2338
    BEQ won_say
    LDY #$00
won_level:
    LDA $233A,Y
    CLC
    ADC #$03
    BCC won_set
    LDA #$FF
won_set:
    STA $233A,Y
    INY
    INY
    INY
    INY
    DEX
    BNE won_level
won_say:
    LDA $2199
    ASL A
    TAY
    LDA rewards,Y
    LDX rewards+1,Y
    JSR tell
    LDA $22A7
    CMP #$FF
    BNE won_done
    LDA #<m_complete
    LDX #>m_complete
    JMP tell
won_done:
    RTS

; each altar: its 坛主, its bit, then 经验, 金钱 (words), 内力 limit and whether every skill gains 3
; levels; in gold's order (its $AE1D)
altars:
    .byte $A2,$01,$50,$C3,$00,$00,$00,$00
    .byte $A9,$02,$50,$C3,$60,$EA,$00,$00
    .byte $A4,$04,$00,$00,$00,$00,$96,$00
    .byte $A8,$08,$00,$00,$60,$EA,$C8,$00
    .byte $A5,$10,$60,$EA,$00,$00,$C8,$00
    .byte $A7,$20,$00,$00,$60,$EA,$00,$01
    .byte $A6,$40,$60,$EA,$00,$00,$00,$01
    .byte $A3,$80,$00,$00,$00,$00,$C8,$01
; each 坛主 and 喽猡 with their altar's map
gang:
    .byte $A2,$4F
    .byte $A9,$50,$AC,$50
    .byte $A4,$51,$AD,$51,$AE,$51
    .byte $A8,$52,$AF,$52,$B0,$52,$B1,$52
    .byte $A5,$53,$B2,$53,$B3,$53,$B4,$53,$B5,$53
    .byte $A7,$54,$B6,$54,$B7,$54,$B8,$54,$B9,$54
    .byte $A6,$55,$BA,$55,$BB,$55,$BC,$55,$BD,$55
    .byte $A3,$56,$BE,$56,$BF,$56,$C0,$56,$C1,$56
rewards:
    .word m_reward_1
    .word m_reward_2
    .word m_reward_3
    .word m_reward_4
    .word m_reward_5
    .word m_reward_6
    .word m_reward_7
    .word m_reward_8

; ---------------------------------------------------------------------------------------------
; 轻功's jump between places (gold's F1, its first bank $4E61), here 功能 → 轻功 (first bank code).
; fly_check: the 轻功 in use at an effective 30 or more (half 基本轻功's level and all of the
; sect's, so 20 each), and 内力 at least 200, which it takes, as gold does before its menu;
; $21A2 = 1 to go on. Gold does nothing when the 轻功 falls short; a menu entry says so.
fly_check:
    LDA #$00
    STA $21A2
    LDA #$02
    STA $206D
    BRK $4C,$30
    LDA $2068
    BNE fly_level
    LDA $2067
    CMP #$1E
    BCS fly_level
    LDA #<m_fly_weak
    LDX #>m_fly_weak
    JMP say
fly_level:
    LDA $231F
    BNE fly_force
    LDA $231E
    CMP #$C8
    BCS fly_force
    LDA #<m_fly_force
    LDX #>m_fly_force
    JMP say
fly_force:
    SEC
    LDA $231E
    SBC #$C8
    STA $231E
    BCS fly_go
    DEC $231F
fly_go:
    INC $21A2
    RTS

; pen: room object $C8, the spot by the railing in 武馆 (3,1), which did nothing (its handler only
; returned). 小书童 there says he picked up one of 顾先生's 毛笔 ("我昨天还捡了一支"), so it gives
; one, while none is carried. Not gold's.
pen:
    LDA #$48
    JSR has_item
    BCC pen_give
    LDA #<m_pen_none
    LDX #>m_pen_none
    JMP say
pen_give:
    LDA #$48
    STA $206E
    BRK $57,$30
    BCS pen_got
    LDA #<m_pen_full
    LDX #>m_pen_full
    JMP say
pen_got:
    LDA #<m_pen
    LDX #>m_pen
    JMP say

; the talk dispatcher's table: the 6 NPCs the port kept, then the ones added here
table:
    .byte $06,$0A,$1A,$03,$1F,$19,$0E,$0F,$6F,$8A,$93
    .word cun
    .word $4A95
    .word $4A9A
    .word $4AAB
    .word $5484
    .word $565F
    .word stone
    .word site
    .word bai
    .word hua
    .word gan

m_lazy:
.text "怎么还没把石料送过去,偷懒可不行!"
m_not_needed:
.text "工地现在不需要石料"
m_no_exp:
.text "你的经验还不够,我不放心把石料教给你!"
m_too_grand:
.text "象您这么有身份的人不适合做这种苦工!"
m_too_much:
.text "你身上的东西太多了,你还背得动石料么?"
m_take:
.text "把这些石料送到工地去,少不了你的好处."
m_who:
.text "你是干什么的,别在工地乱跑"
m_lost:
.text "你真粗心,一定是半路上把石料丢了"
m_thanks:
.text "多谢你大老远把石料送过来,辛苦了"
m_sixth:
.text "难得你有这份孝心,拿王蛇胆来孝敬老夫,我今天就把雪花六出的第六剑传授于你!"
m_alms:
.text "这位施主,捐点香火钱积点阴德，修些福缘吧."
m_blessed:
.text "多谢你的捐赠,神明一定会保佑你的. [你的福缘增加了!]"
m_open:
.text "呵呵，我的铸剑谷随时对你开放！"
m_ask:
.text "作为铸剑师，不但要精通铸造技能，还要了解每种武器的性能。你也想进我的铸剑谷吗？"
m_bag:
.text "$N身上的东西太多了,什么也拿不起来"
m_blade:
.text "干匠递给你一把大砍刀,说道:先让我的夫人墨邪试试你对刀的掌握吧"
m_sword:
.text "干匠笑了笑,刀是用得不错，再让我夫人墨邪考考你的剑吧。"
m_staff:
.text "干匠想了想,说道:再看看你对重兵器的掌握,给你这把钢杖试试"
m_whip:
.text "干匠直点头,不错不错,来来来,再见识见识你的鞭法,拿好这枝长鞭"
m_pass:
.text "干匠冲你一躬身,施主武艺果然了得,好吧，去我的铸剑谷自己去打造趁手的武器吧"
m_fail:
.text "墨邪对干匠说,老公,他也不过如此嘛,不能让他进咱们的铸剑谷"
m_again:
.text "$N看了看干匠,还考什么?"
m_not_blade:
.text "墨邪哼了一声：我们考的是刀，你这算什么"
m_not_sword:
.text "墨邪哼了一声：我们考的是剑，你这算什么"
m_not_staff:
.text "墨邪哼了一声：我们考的是杖，你这算什么"
m_not_whip:
.text "墨邪哼了一声：我们考的是鞭，你这算什么"
m_stuck:
.text "你两膀一叫力,大喝一声,\x22起\x22,可兵器没动分毫"
m_little:
.text "你大喝一声,\x22起\x22,兵器从土里出来了一点点."
m_got:
.text "只见你手中握着一件兵器,可是还没成型,你可以把它变成你想要的任何兵器!"
m_choose:
.text "你想要铸造什么兵器?"
m_forging:
.text "你的武器正在铸造！下次进入游戏时就会铸好，那时别忘了给你铸造的武器起个响亮的名字呦"
m_welcome:
.text "欢迎来到铸剑谷!\x00你的『\x07\xBF\x22\x0A\x00』\x00铸造需要经验: \x04\x98\x21\x00\x00铸造需要金钱: \x04\x9C\x21\x00\x00"
m_put_down:
.text " 你必须先放下自制的武器才能铸造"
m_green:
.text "墨邪远远对你喊到：从上次铸造至今，你江湖历练还不够呀，再给你铸造也是瞎费工夫"
m_poor:
.text "干匠远远对你喊到：铸造要花钱的，我还要养活老婆,我不会白给你作工的!"
m_made:
.text "铸造成功!要给你的新武器重新起名吗?"
m_name:
.text "请输入自制武器名称: "
m_label:
.text "名称: "

; not gold's: the pen in 武馆
m_pen:
.text "你从地上捡起一支毛笔"
m_pen_none:
.text "地上什么也没有了"
m_pen_full:
.text "你身上的东西太多了,什么也拿不起来"
m_fly_force:
.text "你内力不足,无法施展轻功"
; not gold's: gold's F1 does nothing then
m_fly_weak:
.text "你的轻功还不够火候"
m_map:
.text "老夫把这张青龙坛的地图送给你,希望你能为民除害"
m_cleared:
.text "你已经过了这一关"
m_reward_1:
.text "你得到了50000经验值"
m_reward_2:
.text "你得到了50000经验值,60000金钱"
m_reward_3:
.text "你的内力增加了150点"
m_reward_4:
.text "你得到了60000金钱,200点内力"
m_reward_5:
.text "你得到了60000点经验,200点内力"
m_reward_6:
.text "你的功夫增加了3级,得到60000金钱"
m_reward_7:
.text "你的功夫增加了3级,得到60000经验"
m_reward_8:
.text "你的功夫增加了3级,得到200点内力"
m_complete:
.text "你已经功德圆满!"
'''
TALKERS = 11

# The first bank's hooks: before the password at a load (where it calls BRK $23,$31) and where
# using item $4D does nothing, each calling the code above through a third-bank function slot.
FIRST_BANK_CODE = r'''
load:
    BRK $07,$32
    BRK $23,$31
    RTS
use:
    STX $2196
    BRK $02,$32
    JMP $8A3D
look:
    CMP #$4D
    BEQ look_own
    JMP $87DD
look_own:
    BRK $03,$32
    RTS
kill:
    BRK $04,$32
    LDA $50
    JMP $716B
alive:
    JSR $5AB3
    BCC alive_done
    BRK $05,$32
    LSR $21A2
alive_done:
    RTS
seen:
    BRK $05,$32
    LDA $21A2
    BNE seen_alive
    STA $2046
    STA $2047
    SEC
    RTS
seen_alive:
    JMP $5AB3
; fight: before a fight from the NPC menu (战斗 or 切搓). 山岚坛主 knows 猛虎拳 at 120 but has 鹰爪功
; in use for 拳脚, so every time he tries 猛虎拳's roar it fails ("必须配合猛虎拳使用"), as in gold;
; here he fights with 猛虎拳 in use (the opponent's skills in use are at $20DB, 拳脚 first, worn bit
; set). Not gold's: a change asked for.
; pen_spot: room object $C8's action (the room actions' table, $5817), through third-bank function 8
pen_spot:
    BRK $08,$32
    RTS
fight:
    LDA $50
    CMP #$A8
    BNE fight_go
    LDA $20DB
    CMP #$AC
    BNE fight_go
    LDA #$AB
    STA $20DB
fight_go:
    JMP $63E7
; 功能's menu (its own is at $5271) with 轻功 between 练功 and 存档: 00, how many, 81 01, a
; handler for each, then their labels, each ended by FF
skills_menu:
    .byte $00,$06,$81,$01
    .word $5205
    .word $5246
    .word $51F7
    .word fly
    .word $5141
    .word $5099
.gb "内力 \xFF法力 \xFF练功 \xFF轻功 \xFF存档 \xFF结束 \xFF"
; fly: 功能 → 轻功, as 内力 opens its own menu ($5205): gold's checks (third bank fly_check), then
; the places to go to
fly:
    LDX #$01
    LDA $06C9,X
    TAX
    TXS
    JSR $4F92
    BRK $06,$32
    LDA $21A2
    BEQ fly_done
    LDX #$08
    LDY #$14
    LDA #<places
    STA $A8
    LDA #>places
    STA $A9
    JSR $91C6
fly_done:
    JSR $4F92
    RTS
; gold's nine places, as this version's rooms: 黑森林 (兽王派) is 长白山 here and 灵心观 (茅山派)
; is 茅山; each lands where a door into it does. The menu is two characters wide.
places:
    .byte $00,$09,$83,$01
    .word go_0
    .word go_1
    .word go_2
    .word go_3
    .word go_4
    .word go_5
    .word go_6
    .word go_7
    .word go_8
.gb "平安 \xFF商家 \xFF玉女 \xFF五指 \xFF冰火 \xFF武当 \xFF雪山 \xFF长白 \xFF茅山 \xFF"
go_0:
    LDX #$00
    BEQ go
go_1:
    LDX #$01
    BNE go
go_2:
    LDX #$02
    BNE go
go_3:
    LDX #$03
    BNE go
go_4:
    LDX #$04
    BNE go
go_5:
    LDX #$05
    BNE go
go_6:
    LDX #$06
    BNE go
go_7:
    LDX #$07
    BNE go
go_8:
    LDX #$08
; go: out of all the menus to the main loop (back to the stack level the menu bar kept at $06CA,
; first bank $4FD6), then as a door does (second bank $5479): the room and tile, and the second
; bank's $54A6 (function $1B). Not the room-changed flag (bit 7 of $2048) a door sets: that tells
; a walk under way to stop, and with no walk to take it the next one would stop after a step.
go:
    STX $21A2
    LDX #$01
    LDA $06C9,X
    TAX
    TXS
    LDX $21A2
    LDA rooms,X
    STA $2005
    LDA xs,X
    STA $2006
    LDA ys,X
    STA $2007
    BRK $1B,$31
    RTS
rooms:
    .byte 7,9,18,15,1,17,19,48,53
xs:
    .byte 7,2,15,2,9,5,7,5,6
ys:
    .byte 4,3,27,14,16,17,12,17,11
'''
FIRST_ADDED = 0xAB10     # free space in the first bank ($AB0C-$BFFF is FF)
# The second bank's hook: where a step's target tile is an NPC (its $5318, the NPC number just
# read into $50), an altar's man without their map carried is open floor (tile word 0, as the
# caller tells floor from doors by it)
# Room object $C8's action in the room actions' table (first bank $5817, after their 13 numbers):
# it was $5835, an RTS; it becomes pen_spot
PEN_ACTION = (0x5817, 0x5835, 'pen_spot')
# 功能's menu: its handler ($5013) loads the menu's address at $501E; it gets skills_menu's
SKILLS_MENU = (0x501E, bytes.fromhex('a97185a8a952'))
SECOND_BANK_CODE = r'''
pass:
    LDA $2052
    STA $82
    LDA $2053
    STA $83
    BRK $05,$32
    LDA $21A2
    BEQ pass_free
    SEC
    RTS
pass_free:
    STA $82
    STA $83
    CLC
    RTS
'''
SECOND_ADDED = 0xBBB0    # free space in the second bank ($BBAF-$BFFF is FF)
SECOND_PATCH = (0x531A, bytes.fromhex('ad5220'), 0x4C, 'pass')   # LDA $2052 -> JMP pass
PATCHES = (              # first bank: (address, what is there, the label to call there)
    (0x4794, bytes.fromhex('002331'), 0x20, 'load'),   # BRK $23,$31 -> JSR load
    (0x89F5, bytes.fromhex('4c3d8a'), 0x4C, 'use'),    # JMP $8A3D -> JMP use
    (0x86CE, bytes.fromhex('20dd87'), 0x20, 'look'),   # JSR $87DD (an item's description) -> JSR look
    (0x6710, bytes.fromhex('206b71'), 0x20, 'kill'),   # JSR $716B (after a fight to the death) -> JSR kill
    (0x57D7, bytes.fromhex('20b35a'), 0x20, 'alive'),  # JSR $5AB3 (is the one met alive) -> JSR alive
    (0x5E66, bytes.fromhex('20e763'), 0x20, 'fight'),  # JSR $63E7 (战斗's fight) -> JSR fight
    (0x5E89, bytes.fromhex('20e763'), 0x20, 'fight'),  # JSR $63E7 (切搓's fight) -> JSR fight
)
# first-bank function $5F, which the second bank's room drawing calls to see if an NPC is alive,
# goes through seen: an altar's men without their map carried are drawn as floor
DRAWN = (0x5F, 0x5AB3, 'seen')
# third-bank functions 2-8 (they point at an RTS). Not 1: room object $C9 (gold's link-fight spot,
# "联机对战状态") calls it, through the first bank's room actions ($5831).
SLOTS = ((7, 'name'), (2, 'wield'), (3, 'inscribe'), (4, 'won'), (5, 'meet'), (6, 'fly_check'),
         (8, 'pen'))


# The altars' 坛主 and 喽猡, placed in the 2D world where gold has each altar:
# (NPC, picture, room, x, y). Rooms are gmud_data.py rooms' numbers; the pictures are other
# villains' (土匪头领, 黑衣大盗, 流氓头, 浪人甲, 护院武师; 教众 for the 喽猡).
MAP_BANK = 3
GANG = (
    (0xA2, 0x1F9, 9, 12, 3),                                # 青龙坛主: 商家堡
    (0xA9, 0x1FB, 53, 1, 8), (0xAC, 0x1EA, 53, 2, 7),       # 地罡: 茅山
    (0xA4, 0x1FB, 15, 1, 9), (0xAD, 0x1EA, 15, 8, 9), (0xAE, 0x1EA, 15, 9, 5),   # 朱雀: 五指山
    (0xA8, 0x1E6, 48, 8, 17), (0xAF, 0x1EA, 48, 2, 18), (0xB0, 0x1EA, 48, 9, 11),
    (0xB1, 0x1EA, 48, 1, 13),                               # 山岚: 长白山 (兽王派)
    (0xA5, 0x1F6, 1, 3, 7), (0xB2, 0x1EA, 1, 2, 4), (0xB3, 0x1EA, 1, 4, 4), (0xB4, 0x1EA, 1, 2, 10),
    (0xB5, 0x1EA, 1, 4, 10),                                # 玄武: 冰火岛
    (0xA7, 0x1F9, 25, 4, 6), (0xB6, 0x1EA, 25, 2, 3), (0xB7, 0x1EA, 25, 4, 3), (0xB8, 0x1EA, 25, 3, 8),
    (0xB9, 0x1EA, 25, 5, 5),                                # 紫煞: 大雪山东花园
    (0xA6, 0x1DF, 43, 8, 6), (0xBA, 0x1EA, 43, 6, 6), (0xBB, 0x1EA, 43, 1, 6), (0xBC, 0x1EA, 43, 1, 3),
    (0xBD, 0x1EA, 43, 0, 5),                                # 天徽: 武当山脚
    (0xA3, 0x1E6, 18, 27, 18), (0xBE, 0x1EA, 18, 25, 18), (0xBF, 0x1EA, 18, 25, 20),
    (0xC0, 0x1EA, 18, 28, 19), (0xC1, 0x1EA, 18, 26, 22),   # 白虎 (暗黑): 玉女峰, 总瓢把子
)


def place(data):
    """Add GANG to the map bank: their entries go at the end of the NPC table (record 1), the rooms
    after it move down to make space, and each one's floor tile becomes an NPC tile."""
    base = MAP_BANK * BANK
    word = lambda i: data[base + i] | data[base + i + 1] << 8
    offsets = [word(7 + 2 * k) for k in range(2 + data[base])]
    if offsets != sorted(offsets):
        sys.exit('the map bank is not laid out as this tool expects')
    count = (offsets[2] - offsets[1]) // 3
    if count + len(GANG) > 256:
        sys.exit('no room in the NPC table')
    added = b''.join(bytes((pic & 0xFF, pic >> 8, npc)) for npc, pic, *_ in GANG)
    last = offsets[-1]
    end = last + 34 + 2 * data[base + last] * data[base + last + 1]
    if any(v != 0xFF for v in data[base + end:base + end + len(added)]):
        sys.exit('no free space at the end of the map bank')
    at = base + offsets[2]
    data[at:base + end + len(added)] = added + data[at:base + end]
    for k in range(2, len(offsets)):
        offsets[k] += len(added)
        data[base + 7 + 2 * k:base + 9 + 2 * k] = offsets[k].to_bytes(2, 'little')
    for n, (npc, pic, room, x, y) in enumerate(GANG):
        o = base + offsets[room + 2]
        tile = o + 34 + 2 * (y * data[o] + x)
        if x >= data[o] or y >= data[o + 1] or data[tile + 1] >> 2 & 7:
            sys.exit('room %d has no free floor at (%d,%d)' % (room, x, y))
        data[tile] = count + n
        data[tile + 1] = data[tile + 1] & 0xE3 | 0x0C


def bank_offset(bank, address):
    return bank * BANK + address - 0x4000


def put(data, at, code):
    if any(b != 0xFF for b in data[at:at + len(code)]):
        sys.exit('the space for the added code at file offset $%X is not free' % at)
    data[at:at + len(code)] = code


def patch(data):
    data = bytearray(data)
    talk = lambda a: bank_offset(TALK_BANK, a)
    expect = bytes.fromhex('a006a97e8580a94a8581')
    if data[talk(DISPATCH):talk(DISPATCH) + len(expect)] != expect or \
            data[talk(OLD_TABLE):talk(OLD_TABLE) + 6] != bytes.fromhex('060a1a031f19'):
        sys.exit('this is not the GP160 GMUD this tool knows (or it was already changed)')
    asm = Asm(ADDED)
    asm.source(CODE)
    code = asm.build()
    put(data, talk(ADDED), code)
    table = asm.labels['table']
    data[talk(DISPATCH) + 1] = TALKERS
    data[talk(DISPATCH) + 3] = table & 0xFF
    data[talk(DISPATCH) + 7] = table >> 8
    for slot, label in SLOTS:
        at = talk(0x4002 + 2 * (slot - 1))
        if data[at:at + 2] != bytes.fromhex('6b4a'):
            sys.exit('third-bank function %d is in use' % slot)
        data[at], data[at + 1] = asm.labels[label] & 0xFF, asm.labels[label] >> 8
    first = Asm(FIRST_ADDED)
    first.source(FIRST_BANK_CODE)
    hooks = first.build()
    put(data, bank_offset(0, FIRST_ADDED), hooks)
    for address, old, op, label in PATCHES:
        at = bank_offset(0, address)
        if data[at:at + 3] != old:
            sys.exit('the first bank at $%04X is not what this tool expects' % address)
        data[at:at + 3] = bytes((op, first.labels[label] & 0xFF, first.labels[label] >> 8))
    address, old_address, label = PEN_ACTION
    at = bank_offset(0, address)
    if data[at] | data[at + 1] << 8 != old_address:
        sys.exit('the room actions at $%04X are not what this tool expects' % address)
    data[at], data[at + 1] = first.labels[label] & 0xFF, first.labels[label] >> 8
    address, old = SKILLS_MENU
    at = bank_offset(0, address)
    if data[at:at + 6] != old:
        sys.exit('the first bank at $%04X is not what this tool expects' % address)
    data[at + 1] = first.labels['skills_menu'] & 0xFF
    data[at + 5] = first.labels['skills_menu'] >> 8
    second = Asm(SECOND_ADDED)
    second.source(SECOND_BANK_CODE)
    put(data, bank_offset(1, SECOND_ADDED), second.build())
    address, old, op, label = SECOND_PATCH
    at = bank_offset(1, address)
    if data[at:at + 3] != old:
        sys.exit('the second bank at $%04X is not what this tool expects' % address)
    data[at:at + 3] = bytes((op, second.labels[label] & 0xFF, second.labels[label] >> 8))
    fn, old_address, label = DRAWN
    at = bank_offset(0, 0x4002 + 2 * (fn - 1))
    if data[at] | data[at + 1] << 8 != old_address:
        sys.exit('first-bank function $%02X is not what this tool expects' % fn)
    data[at], data[at + 1] = first.labels[label] & 0xFF, first.labels[label] >> 8
    place(data)
    put(data, talk(MARK), b'gmud_gold.py' + bytes((VERSION,)))
    total = sum(data[0x200:]) & 0xFFFFFFFF
    for i in range(4):
        data[bank_offset(0, CHECKSUM) + 4 * i] = total >> (8 * i) & 0xFF
    return bytes(data), len(code)


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__ if __doc__ else 'usage: gmud_gold.py gmud160.bin OUT.bin')
    key = nc1020_port.ggv_tables()
    pkg = open(sys.argv[1], 'rb').read()
    n, file_key, split, records, data = nc1020_port.unpack(key, pkg)
    data, size = patch(data)
    open(sys.argv[2], 'wb').write(nc1020_port.repack(key, pkg, n, file_key, split, records, data))
    print('added %d bytes at third bank $%04X: 石料管事, 工地管事, 白瑞德, 华岳, 干匠 and the forge, the altars'
          % (size, ADDED))


if __name__ == '__main__':
    main()
