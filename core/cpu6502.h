/*
 * NMOS 6502 interpreter.
 *
 * The SoC in the GP160 behaves like an original NMOS 6502: decimal mode is
 * supported and the 65C02-only opcodes are not. Undocumented opcodes are
 * executed as NOPs of the correct length, which is what Wenquxing software
 * expects in practice.
 */
#ifndef CPU6502_H
#define CPU6502_H

#include <stdint.h>

enum {
    CPU_FLAG_C = 0x01,
    CPU_FLAG_Z = 0x02,
    CPU_FLAG_I = 0x04,
    CPU_FLAG_D = 0x08,
    CPU_FLAG_B = 0x10,
    CPU_FLAG_U = 0x20,
    CPU_FLAG_V = 0x40,
    CPU_FLAG_N = 0x80,
};

typedef uint8_t (*cpu6502_read_fn)(void *ctx, uint16_t addr);
typedef void (*cpu6502_write_fn)(void *ctx, uint16_t addr, uint8_t value);

typedef struct cpu6502 {
    uint16_t pc;
    uint8_t a, x, y, s, p;

    /* Interrupt inputs. irq is level-sensitive; nmi is latched on request. */
    uint8_t irq;
    uint8_t nmi;

    void *ctx;
    cpu6502_read_fn read;
    cpu6502_write_fn write;
} cpu6502;

void cpu6502_init(cpu6502 *cpu, void *ctx, cpu6502_read_fn read, cpu6502_write_fn write);
/* Load PC from the reset vector and put the registers in their power-on state. */
void cpu6502_reset(cpu6502 *cpu);
/* Service a pending interrupt if any, then execute one instruction. Returns cycles used. */
int cpu6502_step(cpu6502 *cpu);

#endif
