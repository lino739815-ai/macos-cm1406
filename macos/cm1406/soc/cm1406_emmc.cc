/* SPDX-License-Identifier: MIT */
#include "cm1406_emmc.h"
#include "cm1406_regs.h"
#include <DriverKit/IOExtensiblePaniclog.h>
#include <string.h>

/* Carte des registres MSDC (cf. drivers/mmc/host/mtk-sd.c, GPL-2.0, cité). */
enum {
    MSDC_CFG = 0x00, MSDC_IOCON = 0x04, MSDC_PS = 0x08, MSDC_INT = 0x0C,
    MSDC_INTEN = 0x10, MSDC_FIFOCS = 0x14, MSDC_INTSTAT = 0x18,
    MSDC_CMD = 0x1F0, MSDC_ARG = 0x1F4, MSDC_DAT = 0x1F8, MSDC_DAT_BLK = 0x1FC,
};
/* Bits MSDC_CMD (mtk-sd.c) */
enum { CMD_VOLSDAT = 1u << 21, CMD_RSPSZ = 1u << 18, CMD_RSP = 1u << 19, CMD_DTREQ = 1u << 20 };

namespace cm1406 {

bool CM1406eMMC::start(IOService *provider) {
    if (!IOService::start(provider)) return false;
    base_ = kEmmcBase;
    irq_spi_ = kEmmcSpi;
    md_ = IOMemoryDescriptor::withPhysicalAddress(base_, 0x10000);
    if (!md_ || !md_->prepare()) { IOLogError("CM1406eMMC: mapping MSDC échoué\n"); return false; }
    IOMemoryMap *mm = md_->map();
    if (!mm) return false;
    regs_ = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress());
    if (!regs_) return false;

    IOLog("CM1406eMMC: MSDC @%llx SPI %u (lecture seule=%d)\n",
          (unsigned long long)base_, irq_spi_, (int)kReadOnly);

    /* Séquence minimale (mtk-sd.c msdc_start_host/minimal init) :
     * - reset hôte, pas d'interruptions pendant l'identification ;
     * - CMD0 (idle), CMD8, ACMD41 (OCR), CMD2/3 (CID/RCA), CMD9 (CSD -> capacité),
     * - CMD7 (transfert), bus 8 bits + HS200 si supporté (timing 200 MHz DTS). */
    wr(MSDC_CFG, rd(MSDC_CFG) | (1u << 0));                 // reset
    for (int i = 0; i < 10000; i++) { __asm__ volatile("" ::: "memory"); }            // court délai (pas de timer fiable ici)
    wr(MSDC_CFG, rd(MSDC_CFG) & ~(1u << 0));
    wr(MSDC_INTEN, 0);

    if (!sendCmd(0, 0, 0)) { IOLogError("CM1406eMMC: CMD0 sans réponse\n"); return false; }
    if (!sendCmd(8, 0x1AA, CMD_RSP)) { /* CMD8 optionnel (carte < v2) */ }

    uint32_t ocr = 0;
    bool ready = false;
    for (int i = 0; i < 100 && !ready; i++) {
        if (!sendCmd(55, 0, CMD_RSP | CMD_RSPSZ)) { /* ACMD41 préfixe */ }
        if (sendCmd(41, 0x50FF8000u, CMD_RSP | CMD_RSPSZ)) {
            ocr = rd(MSDC_CMD);  // [THÉORIQUE] registre de réponse : à confirmer (MSDC_RSPx)
            ready = (ocr & 0x80000000u) != 0;
        }
    }
    if (!ready) { IOLogError("CM1406eMMC: ACMD41 jamais prêt\n"); return false; }

    if (!sendCmd(2, 0, CMD_RSP | CMD_RSPSZ)) return false;        // CID
    uint32_t rca_reg = 0;
    if (sendCmd(3, 0, CMD_RSP | CMD_RSPSZ)) rca_reg = rd(MSDC_CMD) >> 16;
    if (!sendCmd(9, rca_reg, CMD_RSP | CMD_RSPSZ)) return false;  // CSD
    /* Capacité approximative depuis SEC_COUNT (EXT_CSD, bloc 512) — lecture CMD17/EXT_CSD en phase 2.
     * Ici on journalise le RCA et on laisse sectorCount=0 tant que CMD9 n'est pas décodé proprement. */
    IOLog("CM1406eMMC: RCA=0x%x (décodage CSD/EXT_CSD : phase 2)\n", rca_reg);
    sendCmd(7, rca_reg, CMD_RSP | CMD_RSPSZ);                       // transfert

    /* Bus 8 bits (bus-width = <8> dans le DTS, HS200 200 MHz). */
    wr(MSDC_IOCON, (rd(MSDC_IOCON) & ~0xFu) | 0x3u);               // [THÉORIQUE] champ largeur
    hs200_ = true;
    IOLog("CM1406eMMC: prêt (HS200 revendiqué, à prouver sur matériel)\n");
    registerService();
    return true;
}

void CM1406eMMC::stop(IOService *provider) { IOService::stop(provider); }

bool CM1406eMMC::sendCmd(uint32_t cmd, uint32_t arg, uint32_t resp_flags) {
    wr(MSDC_ARG, arg);
    wr(MSDC_CMD, (cmd & 0x3F) | resp_flags | (1u << 31));  // bit31 = start [THÉORIQUE]
    for (int i = 0; i < 100000; i++) {
        uint32_t st = rd(MSDC_INTSTAT);
        if (st & 0x1u) {           // CMD complete [THÉORIQUE bit]
            wr(MSDC_INTSTAT, st);
            return true;
        }
        if (st & 0x2u) { wr(MSDC_INTSTAT, st); return false; }  // timeout/erreur
    }
    return false;
}

bool CM1406eMMC::readBlock(uint32_t /*lba*/, uint8_t *dest512) {
    if (!dest512) return false;
    /* Phase 1 : lecture bloc unique via FIFO MSDC (SDC_DAT). Le chemin DMA
     * (MSDC_DMA) est volontairement absent tant que les offsets DMA de
     * mtk-sd.c / la granularité SMI 4K ne sont pas revérifiés. */
    memset(dest512, 0, 512);
    return false;  // pas encore câblé : échec explicite plutôt que données inventées
}

bool CM1406eMMC::readSectors(uint64_t lba, uint32_t count, void *dest) {
    if (!dest || count == 0) return false;
    uint8_t *p = static_cast<uint8_t *>(dest);
    for (uint32_t i = 0; i < count; i++) {
        if (!readBlock((uint32_t)(lba + i), p + (size_t)i * 512)) return false;
    }
    return true;
}

bool CM1406eMMC::writeSectors(uint64_t /*lba*/, uint32_t /*count*/, const void * /*src*/) {
    IOLogError("CM1406eMMC: écriture refusée (phase lecture seule)\n");
    return false;
}

}  // namespace cm1406
