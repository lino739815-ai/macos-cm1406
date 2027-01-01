# Build du payload stage0 CM1406 (freestanding aarch64).
# Chaînes supportées : zig cc (python3 -m ziglang cc), aarch64-linux-gnu-gcc.
CC = python3 -m ziglang cc
TARGET ?= -target aarch64-linux-gnu -mcpu=neoverse_n1 -mno-outline-atomics -ffreestanding -fno-builtin -nostdlib -g -O2 -Wall -Wextra -Werror -fpic -fno-asynchronous-unwind-tables -fno-unwind-tables
# Si CC est un vrai gcc croisé, TARGET doit être vide sauf -mcpu :
#   make CC=aarch64-linux-gnu-gcc TARGET="-mcpu=neoverse_n1 ..."
CFLAGS = -Is. -std=c11 $(TARGET)
LDFLAGS = -nostdlib -Wl,-T,$(CURDIR)/linker.ld -Wl,--build-id=none

SRCS = start.S main.c uart.c fdt_min.c sha256.c display.c edp.c
OBJS = $(SRCS:.c=.o)
OBJS := $(patsubst start.S,start.o,$(OBJS))

all: stage0.bin stage0.elf

%.o: %.c
	$(CC) $(CFLAGS) -c $< -o $@

start.o: start.S
	$(CC) $(CFLAGS) -c $< -o $@

stage0.elf: $(OBJS)
	$(CC) $(CFLAGS) $(OBJS) -o $@ $(LDFLAGS)

# Image plate pour FIT/depthcharge : en-tête Linux arm64 ajouté par mkimage_header.py.
stage0.bin: stage0.elf mkimage_header.py
	python3 mkimage_header.py stage0.elf stage0.bin

clean:
	rm -f *.o stage0.elf stage0.bin

.PHONY: all clean
