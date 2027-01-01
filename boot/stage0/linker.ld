/* Lien du payload stage0 CM1406.
 * DRAM MT8189 : base physique 0x40000000 (memory@40000000 du DTS).
 * Image arm64 type Linux : text_offset 0x80000 -> entrée à 0x40080000.
 * depthcharge charge l'image FIT à son adresse de chargement puis saute
 * à l'entry offset du header. Le bundle XNU (kernelcache+ADT+boot_args)
 * est collé par tools après __cm1406_image_end (voir boot/fit/mkpayload.py).
 */
ENTRY(_start)
SECTIONS {
  . = 0x40080000;
  .text : { *(.text.entry) *(.text .text.*) }
  .rodata : { *(.rodata .rodata.*) }
  .data : { *(.data .data.*) }
  .bss : { *(.bss .bss.*) *(COMMON) }
  __cm1406_image_end = .;
}
