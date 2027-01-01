/* Lien du payload stage0 CM1406 — base 0, position-indépendant (-fpic).
 *
 * depthcharge copie l'Image arm64 dans un slot KASLR (pas d'adresse fixe) :
 * le code doit donc être PIC. Le stub _start (start.S) corrige les
 * pointeurs absolus de .got et .data.rel.ro du delta runtime avant le C.
 * Le bundle XNU (kernelcache+ADT+boot_args) est collé par mkpayload.py
 * après __cm1406_image_end (voir boot/fit/mkpayload.py).
 */
ENTRY(_start)
SECTIONS {
  . = 0;
  .text : { *(.text.entry) *(.text .text.*) }
  .rodata : { *(.rodata .rodata.*) }
  .got : { __got_start = .; *(.got) *(.got.plt) __got_end = .; }
  .data.rel.ro : { __relro_start = .; *(.data.rel.ro .data.rel.ro.*) __relro_end = .; }
  .data : { *(.data .data.*) }
  .bss : { *(.bss .bss.*) *(COMMON) }
  __cm1406_image_end = .;
  /DISCARD/ : { *(.eh_frame) *(.comment) *(.note*) }
}
