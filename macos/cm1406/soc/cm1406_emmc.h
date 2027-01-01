/* SPDX-License-Identifier: MIT */
/* CM1406eMMC — pilote MSDC (eMMC interne mmc0, SD mmc1) pour MT8189.
 *
 * Registres MSDC : offsets dérivés de drivers/mmc/host/mtk-sd.c (noyau
 * ChromeOS, GPL-2.0 — CITÉS, jamais copiés ici). [THÉORIQUE] tant que la
 * table n'a pas été revérifiée ligne à ligne contre mtk-sd.c.
 * Règles du dépôt : ce pilote est lecture seule par défaut ; l'installeur
 * n'écrit jamais sur l'eMMC interne (voir installer/stage2).
 */
#pragma once
#include <DriverKit/IOService.h>
#include <DriverKit/IOMemoryDescriptor.h>

namespace cm1406 {

class CM1406eMMC : public IOService {
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;

    /* API bloc (lecture seule en phase 1) */
    bool readSectors(uint64_t lba, uint32_t count, void *dest);
    bool writeSectors(uint64_t lba, uint32_t count, const void *src);  // refusé tant que kReadOnly

    uint64_t sectorCount() const { return capacity_sectors_; }
    bool isReadOnly() const { return read_only_; }

    static constexpr bool kReadOnly = true;  // phase 1 : aucune écriture eMMC

private:
    volatile uint32_t *regs_ = nullptr;
    IOMemoryDescriptor *md_ = nullptr;
    uint64_t base_ = 0;
    uint32_t irq_spi_ = 0;
    uint64_t capacity_sectors_ = 0;
    bool read_only_ = kReadOnly;
    bool hs200_ = false;

    uint32_t rd(uint32_t off) const { return regs_[off / 4]; }
    void wr(uint32_t off, uint32_t v) { regs_[off / 4] = v; }
    bool sendCmd(uint32_t cmd, uint32_t arg, uint32_t resp_flags);
    bool readBlock(uint32_t lba, uint8_t *dest512);
};

}  // namespace cm1406
