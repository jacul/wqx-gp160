#include "cpu6502.h"

/* Base cycle counts for every opcode (NMOS timing; page-cross penalties are added separately). */
static const uint8_t base_cycles[256] = {
/*        0 1 2 3 4 5 6 7 8 9 A B C D E F */
/* 0 */   7,6,2,8,3,3,5,5,3,2,2,2,4,4,6,6,
/* 1 */   2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/* 2 */   6,6,2,8,3,3,5,5,4,2,2,2,4,4,6,6,
/* 3 */   2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/* 4 */   6,6,2,8,3,3,5,5,3,2,2,2,3,4,6,6,
/* 5 */   2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/* 6 */   6,6,2,8,3,3,5,5,4,2,2,2,5,4,6,6,
/* 7 */   2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/* 8 */   2,6,2,6,3,3,3,3,2,2,2,2,4,4,4,4,
/* 9 */   2,6,2,6,4,4,4,4,2,5,2,5,5,5,5,5,
/* A */   2,6,2,6,3,3,3,3,2,2,2,2,4,4,4,4,
/* B */   2,5,2,5,4,4,4,4,2,4,2,4,4,4,4,4,
/* C */   2,6,2,8,3,3,5,5,2,2,2,2,4,4,6,6,
/* D */   2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
/* E */   2,6,2,8,3,3,5,5,2,2,2,2,4,4,6,6,
/* F */   2,5,2,8,4,4,6,6,2,4,2,7,4,4,7,7,
};

#define RD(a) cpu->read(cpu->ctx, (uint16_t)(a))
#define WR(a, v) cpu->write(cpu->ctx, (uint16_t)(a), (uint8_t)(v))

static inline uint8_t fetch(cpu6502 *cpu) { return RD(cpu->pc++); }
static inline uint16_t fetch16(cpu6502 *cpu) {
    uint16_t lo = fetch(cpu);
    return (uint16_t)(lo | (fetch(cpu) << 8));
}
static inline void push(cpu6502 *cpu, uint8_t v) { WR(0x100 | cpu->s, v); cpu->s--; }
static inline uint8_t pull(cpu6502 *cpu) { cpu->s++; return RD(0x100 | cpu->s); }

static inline void set_nz(cpu6502 *cpu, uint8_t v) {
    cpu->p = (uint8_t)((cpu->p & ~(CPU_FLAG_N | CPU_FLAG_Z)) | (v & CPU_FLAG_N) | (v ? 0 : CPU_FLAG_Z));
}

void cpu6502_init(cpu6502 *cpu, void *ctx, cpu6502_read_fn read, cpu6502_write_fn write) {
    *cpu = (cpu6502){0};
    cpu->ctx = ctx;
    cpu->read = read;
    cpu->write = write;
}

void cpu6502_reset(cpu6502 *cpu) {
    cpu->a = cpu->x = cpu->y = 0;
    cpu->s = 0xFD;
    cpu->p = CPU_FLAG_U | CPU_FLAG_I;
    cpu->nmi = 0;
    uint16_t lo = RD(0xFFFC);
    cpu->pc = (uint16_t)(lo | (RD(0xFFFD) << 8));
}

static int interrupt(cpu6502 *cpu, uint16_t vector, int brk) {
    push(cpu, (uint8_t)(cpu->pc >> 8));
    push(cpu, (uint8_t)cpu->pc);
    uint8_t flags = cpu->p | CPU_FLAG_U;
    flags = brk ? (flags | CPU_FLAG_B) : (flags & ~CPU_FLAG_B);
    push(cpu, flags);
    cpu->p |= CPU_FLAG_I;
    uint16_t lo = RD(vector);
    cpu->pc = (uint16_t)(lo | (RD(vector + 1) << 8));
    return 7;
}

static void adc(cpu6502 *cpu, uint8_t v) {
    unsigned c = cpu->p & CPU_FLAG_C;
    unsigned a = cpu->a;
    if (cpu->p & CPU_FLAG_D) {
        unsigned lo = (a & 0x0F) + (v & 0x0F) + c;
        if (lo > 9) lo += 6;
        unsigned t = (lo & 0x0F) + (a & 0xF0) + (v & 0xF0) + (lo > 0x0F ? 0x10 : 0);
        unsigned bin = a + v + c;
        cpu->p &= (uint8_t)~(CPU_FLAG_N | CPU_FLAG_V | CPU_FLAG_Z | CPU_FLAG_C);
        if ((bin & 0xFF) == 0) cpu->p |= CPU_FLAG_Z;
        if (t & 0x80) cpu->p |= CPU_FLAG_N;
        if ((a ^ t) & ~(a ^ v) & 0x80) cpu->p |= CPU_FLAG_V;
        if ((t & 0x1F0) > 0x90) t += 0x60;
        if ((t & 0xFF0) > 0xF0) cpu->p |= CPU_FLAG_C;
        cpu->a = (uint8_t)t;
    } else {
        unsigned t = a + v + c;
        cpu->p &= (uint8_t)~(CPU_FLAG_V | CPU_FLAG_C);
        if (t > 0xFF) cpu->p |= CPU_FLAG_C;
        if ((a ^ t) & (v ^ t) & 0x80) cpu->p |= CPU_FLAG_V;
        cpu->a = (uint8_t)t;
        set_nz(cpu, cpu->a);
    }
}

static void sbc(cpu6502 *cpu, uint8_t v) {
    unsigned borrow = (cpu->p & CPU_FLAG_C) ? 0 : 1;
    unsigned a = cpu->a;
    unsigned t = a - v - borrow;
    cpu->p &= (uint8_t)~(CPU_FLAG_V | CPU_FLAG_C);
    if (t < 0x100) cpu->p |= CPU_FLAG_C;
    if ((a ^ v) & (a ^ t) & 0x80) cpu->p |= CPU_FLAG_V;
    set_nz(cpu, (uint8_t)t);
    if (cpu->p & CPU_FLAG_D) {
        int lo = (int)(a & 0x0F) - (int)(v & 0x0F) - (int)borrow;
        int hi = (int)(a >> 4) - (int)(v >> 4);
        if (lo < 0) { lo -= 6; hi--; }
        if (hi < 0) hi -= 6;
        cpu->a = (uint8_t)(((hi << 4) | (lo & 0x0F)) & 0xFF);
    } else {
        cpu->a = (uint8_t)t;
    }
}

static inline void cmp(cpu6502 *cpu, uint8_t r, uint8_t v) {
    unsigned t = (unsigned)r - v;
    cpu->p = (uint8_t)((cpu->p & ~CPU_FLAG_C) | (r >= v ? CPU_FLAG_C : 0));
    set_nz(cpu, (uint8_t)t);
}

static inline uint8_t asl(cpu6502 *cpu, uint8_t v) {
    cpu->p = (uint8_t)((cpu->p & ~CPU_FLAG_C) | (v >> 7));
    v <<= 1; set_nz(cpu, v); return v;
}
static inline uint8_t lsr(cpu6502 *cpu, uint8_t v) {
    cpu->p = (uint8_t)((cpu->p & ~CPU_FLAG_C) | (v & 1));
    v >>= 1; set_nz(cpu, v); return v;
}
static inline uint8_t rol(cpu6502 *cpu, uint8_t v) {
    uint8_t c = cpu->p & CPU_FLAG_C;
    cpu->p = (uint8_t)((cpu->p & ~CPU_FLAG_C) | (v >> 7));
    v = (uint8_t)((v << 1) | c); set_nz(cpu, v); return v;
}
static inline uint8_t ror(cpu6502 *cpu, uint8_t v) {
    uint8_t c = cpu->p & CPU_FLAG_C;
    cpu->p = (uint8_t)((cpu->p & ~CPU_FLAG_C) | (v & 1));
    v = (uint8_t)((v >> 1) | (c << 7)); set_nz(cpu, v); return v;
}

/* Length in bytes of an undocumented opcode, derived from its addressing-mode column. */
static int undocumented_length(uint8_t op) {
    switch (op & 0x1F) {
    case 0x02: return (op == 0x82 || op == 0xC2 || op == 0xE2) ? 2 : 1; /* NOP #imm or JAM */
    case 0x12: return 1;                                             /* JAM */
    case 0x00: return 2;                                             /* 0x80 NOP #imm */
    case 0x03: case 0x04: case 0x07: case 0x09: case 0x0B:
    case 0x13: case 0x14: case 0x17: return 2;
    case 0x1A: return 1;
    case 0x0C: case 0x0F: case 0x1B: case 0x1C: case 0x1E: case 0x1F: return 3;
    default: return 1;
    }
}

int cpu6502_step(cpu6502 *cpu) {
    if (cpu->nmi) {
        cpu->nmi = 0;
        return interrupt(cpu, 0xFFFA, 0);
    }
    if (cpu->irq && !(cpu->p & CPU_FLAG_I))
        return interrupt(cpu, 0xFFFE, 0);

    uint8_t op = fetch(cpu);
    int cycles = base_cycles[op];
    uint16_t ea = 0;
    uint8_t v;

    /* Effective-address helpers. */
#define ZP()   (ea = fetch(cpu))
#define ZPX()  (ea = (uint8_t)(fetch(cpu) + cpu->x))
#define ZPY()  (ea = (uint8_t)(fetch(cpu) + cpu->y))
#define ABS()  (ea = fetch16(cpu))
#define ABX(pen) do { uint16_t b_ = fetch16(cpu); ea = (uint16_t)(b_ + cpu->x); if (pen && ((b_ ^ ea) & 0xFF00)) cycles++; } while (0)
#define ABY(pen) do { uint16_t b_ = fetch16(cpu); ea = (uint16_t)(b_ + cpu->y); if (pen && ((b_ ^ ea) & 0xFF00)) cycles++; } while (0)
#define IZX()  do { uint8_t z_ = (uint8_t)(fetch(cpu) + cpu->x); ea = (uint16_t)(RD(z_) | (RD((uint8_t)(z_ + 1)) << 8)); } while (0)
#define IZY(pen) do { uint8_t z_ = fetch(cpu); uint16_t b_ = (uint16_t)(RD(z_) | (RD((uint8_t)(z_ + 1)) << 8)); ea = (uint16_t)(b_ + cpu->y); if (pen && ((b_ ^ ea) & 0xFF00)) cycles++; } while (0)
#define BRANCH(cond) do { int8_t d_ = (int8_t)fetch(cpu); if (cond) { uint16_t t_ = (uint16_t)(cpu->pc + d_); cycles += 1 + (((cpu->pc ^ t_) & 0xFF00) ? 1 : 0); cpu->pc = t_; } } while (0)

    switch (op) {
    /* Loads */
    case 0xA9: cpu->a = fetch(cpu); set_nz(cpu, cpu->a); break;
    case 0xA5: ZP();     cpu->a = RD(ea); set_nz(cpu, cpu->a); break;
    case 0xB5: ZPX();    cpu->a = RD(ea); set_nz(cpu, cpu->a); break;
    case 0xAD: ABS();    cpu->a = RD(ea); set_nz(cpu, cpu->a); break;
    case 0xBD: ABX(1);   cpu->a = RD(ea); set_nz(cpu, cpu->a); break;
    case 0xB9: ABY(1);   cpu->a = RD(ea); set_nz(cpu, cpu->a); break;
    case 0xA1: IZX();    cpu->a = RD(ea); set_nz(cpu, cpu->a); break;
    case 0xB1: IZY(1);   cpu->a = RD(ea); set_nz(cpu, cpu->a); break;
    case 0xA2: cpu->x = fetch(cpu); set_nz(cpu, cpu->x); break;
    case 0xA6: ZP();     cpu->x = RD(ea); set_nz(cpu, cpu->x); break;
    case 0xB6: ZPY();    cpu->x = RD(ea); set_nz(cpu, cpu->x); break;
    case 0xAE: ABS();    cpu->x = RD(ea); set_nz(cpu, cpu->x); break;
    case 0xBE: ABY(1);   cpu->x = RD(ea); set_nz(cpu, cpu->x); break;
    case 0xA0: cpu->y = fetch(cpu); set_nz(cpu, cpu->y); break;
    case 0xA4: ZP();     cpu->y = RD(ea); set_nz(cpu, cpu->y); break;
    case 0xB4: ZPX();    cpu->y = RD(ea); set_nz(cpu, cpu->y); break;
    case 0xAC: ABS();    cpu->y = RD(ea); set_nz(cpu, cpu->y); break;
    case 0xBC: ABX(1);   cpu->y = RD(ea); set_nz(cpu, cpu->y); break;

    /* Stores */
    case 0x85: ZP();   WR(ea, cpu->a); break;
    case 0x95: ZPX();  WR(ea, cpu->a); break;
    case 0x8D: ABS();  WR(ea, cpu->a); break;
    case 0x9D: ABX(0); WR(ea, cpu->a); break;
    case 0x99: ABY(0); WR(ea, cpu->a); break;
    case 0x81: IZX();  WR(ea, cpu->a); break;
    case 0x91: IZY(0); WR(ea, cpu->a); break;
    case 0x86: ZP();   WR(ea, cpu->x); break;
    case 0x96: ZPY();  WR(ea, cpu->x); break;
    case 0x8E: ABS();  WR(ea, cpu->x); break;
    case 0x84: ZP();   WR(ea, cpu->y); break;
    case 0x94: ZPX();  WR(ea, cpu->y); break;
    case 0x8C: ABS();  WR(ea, cpu->y); break;

    /* Transfers and stack */
    case 0xAA: cpu->x = cpu->a; set_nz(cpu, cpu->x); break;
    case 0xA8: cpu->y = cpu->a; set_nz(cpu, cpu->y); break;
    case 0x8A: cpu->a = cpu->x; set_nz(cpu, cpu->a); break;
    case 0x98: cpu->a = cpu->y; set_nz(cpu, cpu->a); break;
    case 0xBA: cpu->x = cpu->s; set_nz(cpu, cpu->x); break;
    case 0x9A: cpu->s = cpu->x; break;
    case 0x48: push(cpu, cpu->a); break;
    case 0x08: push(cpu, cpu->p | CPU_FLAG_B | CPU_FLAG_U); break;
    case 0x68: cpu->a = pull(cpu); set_nz(cpu, cpu->a); break;
    case 0x28: cpu->p = (uint8_t)((pull(cpu) & ~CPU_FLAG_B) | CPU_FLAG_U); break;

    /* Logic */
#define LOGIC(OP) cpu->a = (uint8_t)(cpu->a OP RD(ea)); set_nz(cpu, cpu->a)
    case 0x29: cpu->a &= fetch(cpu); set_nz(cpu, cpu->a); break;
    case 0x25: ZP();   LOGIC(&); break;
    case 0x35: ZPX();  LOGIC(&); break;
    case 0x2D: ABS();  LOGIC(&); break;
    case 0x3D: ABX(1); LOGIC(&); break;
    case 0x39: ABY(1); LOGIC(&); break;
    case 0x21: IZX();  LOGIC(&); break;
    case 0x31: IZY(1); LOGIC(&); break;
    case 0x09: cpu->a |= fetch(cpu); set_nz(cpu, cpu->a); break;
    case 0x05: ZP();   LOGIC(|); break;
    case 0x15: ZPX();  LOGIC(|); break;
    case 0x0D: ABS();  LOGIC(|); break;
    case 0x1D: ABX(1); LOGIC(|); break;
    case 0x19: ABY(1); LOGIC(|); break;
    case 0x01: IZX();  LOGIC(|); break;
    case 0x11: IZY(1); LOGIC(|); break;
    case 0x49: cpu->a ^= fetch(cpu); set_nz(cpu, cpu->a); break;
    case 0x45: ZP();   LOGIC(^); break;
    case 0x55: ZPX();  LOGIC(^); break;
    case 0x4D: ABS();  LOGIC(^); break;
    case 0x5D: ABX(1); LOGIC(^); break;
    case 0x59: ABY(1); LOGIC(^); break;
    case 0x41: IZX();  LOGIC(^); break;
    case 0x51: IZY(1); LOGIC(^); break;
    case 0x24: ZP();  goto bit;
    case 0x2C: ABS(); goto bit;
    bit:
        v = RD(ea);
        cpu->p = (uint8_t)((cpu->p & ~(CPU_FLAG_N | CPU_FLAG_V | CPU_FLAG_Z)) | (v & (CPU_FLAG_N | CPU_FLAG_V)) | ((cpu->a & v) ? 0 : CPU_FLAG_Z));
        break;

    /* Arithmetic */
    case 0x69: adc(cpu, fetch(cpu)); break;
    case 0x65: ZP();   adc(cpu, RD(ea)); break;
    case 0x75: ZPX();  adc(cpu, RD(ea)); break;
    case 0x6D: ABS();  adc(cpu, RD(ea)); break;
    case 0x7D: ABX(1); adc(cpu, RD(ea)); break;
    case 0x79: ABY(1); adc(cpu, RD(ea)); break;
    case 0x61: IZX();  adc(cpu, RD(ea)); break;
    case 0x71: IZY(1); adc(cpu, RD(ea)); break;
    case 0xE9: sbc(cpu, fetch(cpu)); break;
    case 0xE5: ZP();   sbc(cpu, RD(ea)); break;
    case 0xF5: ZPX();  sbc(cpu, RD(ea)); break;
    case 0xED: ABS();  sbc(cpu, RD(ea)); break;
    case 0xFD: ABX(1); sbc(cpu, RD(ea)); break;
    case 0xF9: ABY(1); sbc(cpu, RD(ea)); break;
    case 0xE1: IZX();  sbc(cpu, RD(ea)); break;
    case 0xF1: IZY(1); sbc(cpu, RD(ea)); break;
    case 0xC9: cmp(cpu, cpu->a, fetch(cpu)); break;
    case 0xC5: ZP();   cmp(cpu, cpu->a, RD(ea)); break;
    case 0xD5: ZPX();  cmp(cpu, cpu->a, RD(ea)); break;
    case 0xCD: ABS();  cmp(cpu, cpu->a, RD(ea)); break;
    case 0xDD: ABX(1); cmp(cpu, cpu->a, RD(ea)); break;
    case 0xD9: ABY(1); cmp(cpu, cpu->a, RD(ea)); break;
    case 0xC1: IZX();  cmp(cpu, cpu->a, RD(ea)); break;
    case 0xD1: IZY(1); cmp(cpu, cpu->a, RD(ea)); break;
    case 0xE0: cmp(cpu, cpu->x, fetch(cpu)); break;
    case 0xE4: ZP();   cmp(cpu, cpu->x, RD(ea)); break;
    case 0xEC: ABS();  cmp(cpu, cpu->x, RD(ea)); break;
    case 0xC0: cmp(cpu, cpu->y, fetch(cpu)); break;
    case 0xC4: ZP();   cmp(cpu, cpu->y, RD(ea)); break;
    case 0xCC: ABS();  cmp(cpu, cpu->y, RD(ea)); break;

    /* Increments and decrements */
#define RMW(F) v = RD(ea); v = (F); WR(ea, v)
    case 0xE6: ZP();   RMW((uint8_t)(v + 1)); set_nz(cpu, v); break;
    case 0xF6: ZPX();  RMW((uint8_t)(v + 1)); set_nz(cpu, v); break;
    case 0xEE: ABS();  RMW((uint8_t)(v + 1)); set_nz(cpu, v); break;
    case 0xFE: ABX(0); RMW((uint8_t)(v + 1)); set_nz(cpu, v); break;
    case 0xC6: ZP();   RMW((uint8_t)(v - 1)); set_nz(cpu, v); break;
    case 0xD6: ZPX();  RMW((uint8_t)(v - 1)); set_nz(cpu, v); break;
    case 0xCE: ABS();  RMW((uint8_t)(v - 1)); set_nz(cpu, v); break;
    case 0xDE: ABX(0); RMW((uint8_t)(v - 1)); set_nz(cpu, v); break;
    case 0xE8: cpu->x++; set_nz(cpu, cpu->x); break;
    case 0xCA: cpu->x--; set_nz(cpu, cpu->x); break;
    case 0xC8: cpu->y++; set_nz(cpu, cpu->y); break;
    case 0x88: cpu->y--; set_nz(cpu, cpu->y); break;

    /* Shifts and rotates */
    case 0x0A: cpu->a = asl(cpu, cpu->a); break;
    case 0x06: ZP();   RMW(asl(cpu, v)); break;
    case 0x16: ZPX();  RMW(asl(cpu, v)); break;
    case 0x0E: ABS();  RMW(asl(cpu, v)); break;
    case 0x1E: ABX(0); RMW(asl(cpu, v)); break;
    case 0x4A: cpu->a = lsr(cpu, cpu->a); break;
    case 0x46: ZP();   RMW(lsr(cpu, v)); break;
    case 0x56: ZPX();  RMW(lsr(cpu, v)); break;
    case 0x4E: ABS();  RMW(lsr(cpu, v)); break;
    case 0x5E: ABX(0); RMW(lsr(cpu, v)); break;
    case 0x2A: cpu->a = rol(cpu, cpu->a); break;
    case 0x26: ZP();   RMW(rol(cpu, v)); break;
    case 0x36: ZPX();  RMW(rol(cpu, v)); break;
    case 0x2E: ABS();  RMW(rol(cpu, v)); break;
    case 0x3E: ABX(0); RMW(rol(cpu, v)); break;
    case 0x6A: cpu->a = ror(cpu, cpu->a); break;
    case 0x66: ZP();   RMW(ror(cpu, v)); break;
    case 0x76: ZPX();  RMW(ror(cpu, v)); break;
    case 0x6E: ABS();  RMW(ror(cpu, v)); break;
    case 0x7E: ABX(0); RMW(ror(cpu, v)); break;

    /* Jumps and calls */
    case 0x4C: cpu->pc = fetch16(cpu); break;
    case 0x6C: {
        uint16_t ptr = fetch16(cpu);
        /* NMOS bug: the high byte is fetched without carrying into the page. */
        uint16_t hi_addr = (uint16_t)((ptr & 0xFF00) | ((ptr + 1) & 0x00FF));
        cpu->pc = (uint16_t)(RD(ptr) | (RD(hi_addr) << 8));
        break;
    }
    case 0x20: {
        uint16_t t = fetch16(cpu);
        uint16_t ret = (uint16_t)(cpu->pc - 1);
        push(cpu, (uint8_t)(ret >> 8));
        push(cpu, (uint8_t)ret);
        cpu->pc = t;
        break;
    }
    case 0x60: {
        uint16_t lo = pull(cpu);
        cpu->pc = (uint16_t)((lo | (pull(cpu) << 8)) + 1);
        break;
    }
    case 0x40: {
        cpu->p = (uint8_t)((pull(cpu) & ~CPU_FLAG_B) | CPU_FLAG_U);
        uint16_t lo = pull(cpu);
        cpu->pc = (uint16_t)(lo | (pull(cpu) << 8));
        break;
    }
    case 0x00:
        cpu->pc++; /* BRK skips a signature byte; Wenquxing uses BRK nn mm as a system call */
        interrupt(cpu, 0xFFFE, 1);
        break;

    /* Branches */
    case 0x10: BRANCH(!(cpu->p & CPU_FLAG_N)); break;
    case 0x30: BRANCH(cpu->p & CPU_FLAG_N); break;
    case 0x50: BRANCH(!(cpu->p & CPU_FLAG_V)); break;
    case 0x70: BRANCH(cpu->p & CPU_FLAG_V); break;
    case 0x90: BRANCH(!(cpu->p & CPU_FLAG_C)); break;
    case 0xB0: BRANCH(cpu->p & CPU_FLAG_C); break;
    case 0xD0: BRANCH(!(cpu->p & CPU_FLAG_Z)); break;
    case 0xF0: BRANCH(cpu->p & CPU_FLAG_Z); break;

    /* Flags */
    case 0x18: cpu->p &= (uint8_t)~CPU_FLAG_C; break;
    case 0x38: cpu->p |= CPU_FLAG_C; break;
    case 0x58: cpu->p &= (uint8_t)~CPU_FLAG_I; break;
    case 0x78: cpu->p |= CPU_FLAG_I; break;
    case 0xB8: cpu->p &= (uint8_t)~CPU_FLAG_V; break;
    case 0xD8: cpu->p &= (uint8_t)~CPU_FLAG_D; break;
    case 0xF8: cpu->p |= CPU_FLAG_D; break;
    case 0xEA: break;

    default:
        /* Undocumented opcode: skip its operand bytes. */
        cpu->pc = (uint16_t)(cpu->pc + undocumented_length(op) - 1);
        break;
    }
    return cycles;
}
