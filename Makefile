CC ?= cc
CFLAGS ?= -std=c11 -O2 -g -Wall -Wextra -Wno-unused-parameter
CPPFLAGS += -Icore

CORE_SRC = core/cpu6502.c core/gp160.c core/gp160_bin.c core/link.c core/gmud.c core/gmud_world.c core/gmud_auto.c
CORE_OBJ = $(CORE_SRC:%.c=build/%.o)

SDL_CFLAGS := $(shell pkg-config --cflags sdl2 2>/dev/null)
SDL_LIBS := $(shell pkg-config --libs sdl2 2>/dev/null)
ICONV_LIBS := $(if $(filter Darwin,$(shell uname -s)),-liconv,)

all: build/gp160-headless build/gp160 build/gp160-probe build/gmud-auto

build/%.o: %.c core/gp160.h core/cpu6502.h core/link.h core/gmud.h core/gmud_world.h core/gmud_auto.h core/ggv_tables.h
	@mkdir -p $(dir $@)
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

build/desktop/%.o: desktop/%.c core/gp160.h core/gmud_auto.h desktop/export.h desktop/gif.h desktop/png.h
	@mkdir -p $(dir $@)
	$(CC) $(CPPFLAGS) $(CFLAGS) -c $< -o $@

build/gp160-headless: $(CORE_OBJ) build/desktop/headless.o build/desktop/png.o build/desktop/export.o
	$(CC) $^ -lz $(ICONV_LIBS) -o $@

# GMUD playing itself, recorded: for trying out the player (core/gmud_auto.h).
build/gmud-auto: $(CORE_OBJ) build/desktop/autoplay.o build/desktop/gif.o build/desktop/png.o build/desktop/export.o
	$(CC) $^ -lz $(ICONV_LIBS) -o $@

build/desktop/sdl_main.o: desktop/sdl_main.c core/gp160.h
	@mkdir -p $(dir $@)
	$(CC) $(CPPFLAGS) $(CFLAGS) $(SDL_CFLAGS) -c $< -o $@

build/gp160: $(CORE_OBJ) build/desktop/sdl_main.o build/desktop/export.o
	$(CC) $^ $(SDL_LIBS) $(ICONV_LIBS) -o $@

# The scripted runner for tracing has the core built into it, to see its insides.
PROBE_OBJ = build/core/cpu6502.o build/core/gp160_bin.o build/core/link.o build/desktop/png.o build/desktop/export.o
build/gp160-probe: desktop/probe.c core/gp160.c core/gp160.h core/cpu6502.h core/link.h desktop/png.h desktop/export.h $(PROBE_OBJ)
	$(CC) $(CPPFLAGS) $(CFLAGS) desktop/probe.c $(PROBE_OBJ) -lz $(ICONV_LIBS) -o $@

# Tests that need the firmware image (not in the repository); they are skipped without it.
build/clock-test: tests/clock_test.c core/gp160.c core/gp160.h core/cpu6502.h core/link.h build/core/cpu6502.o build/core/gp160_bin.o build/core/link.o
	$(CC) $(CPPFLAGS) $(CFLAGS) tests/clock_test.c build/core/cpu6502.o build/core/gp160_bin.o build/core/link.o -o $@

# The GMUD save editor is tested against saves that tools/gmud_save.py made; no firmware needed.
build/gmud-test: tests/gmud_test.c core/gmud.h $(CORE_OBJ)
	$(CC) $(CPPFLAGS) $(CFLAGS) tests/gmud_test.c $(CORE_OBJ) -o $@

# What the core makes of a file to install: a package it scrambles itself, or a plain file.
build/install-test: tests/install_test.c core/gp160.h core/ggv_tables.h $(CORE_OBJ)
	$(CC) $(CPPFLAGS) $(CFLAGS) tests/install_test.c $(CORE_OBJ) -o $@

# Putting copied-out files back, on a GP160 started afresh (needs the firmware image).
build/restore-test: tests/restore_test.c core/gp160.h $(CORE_OBJ)
	$(CC) $(CPPFLAGS) $(CFLAGS) tests/restore_test.c $(CORE_OBJ) -o $@

test: build/clock-test build/gmud-test build/install-test build/restore-test
	build/gmud-test
	build/install-test
	build/restore-test firmware/gp160.obj
	build/clock-test firmware/gp160.obj

# The GP160's own LAVA interpreter (lava/PLAN.md), not part of all: it needs cc65's ca65 and ld65.
# Out comes build/lava/LAVA160.bin, to install.
LAVA_VM_OBJ = $(patsubst lava/vm/%.s,build/lava/%.o,$(wildcard lava/vm/*.s))

build/lava/%.o: lava/vm/%.s $(wildcard lava/vm/*.inc)
	@mkdir -p $(dir $@)
	ca65 -g -I lava/vm -o $@ $<

build/lava/lava160.prg: $(LAVA_VM_OBJ) lava/vm/lava160.cfg
	ld65 -C lava/vm/lava160.cfg -m build/lava/lava160.map -Ln build/lava/lava160.labels -o $@ $(LAVA_VM_OBJ)

build/lava/LAVA160.bin: build/lava/lava160.prg lava/vm_pack.py lava/lava_port.py tools/nc1020_port.py core/ggv_tables.h
	python3 lava/vm_pack.py $< $@

lava: build/lava/LAVA160.bin

build/lava/%.lav: lava/%.c lava/lavac.py
	@mkdir -p $(dir $@)
	python3 -I lava/lavac.py $< $@

build/lava/%.bin: build/lava/%.lav lava/lava_port.py tools/nc1020_port.py core/ggv_tables.h
	python3 -I lava/lava_port.py --pack $< $@

lava-tools: lava build/lava/lavac.lav build/lava/lavaedit.lav build/lava/lavac.bin build/lava/lavaedit.bin

clean:
	rm -rf build

.PHONY: all clean test lava lava-tools
