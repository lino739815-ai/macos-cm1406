//! cm1406-xboot — UEFI loader for macOS (arm64) on the Acer Chromebook CM1406.
//!
//! Cible : MediaTek MT8189 (ARM64) -> cible Rust `aarch64-unknown-uefi`.
//! Inspiré de `anathema-xboot` (UEFI loader Rust) et du modèle `pectin`
//! (macOS arm64 sur matériel non-Apple). On s'appuie sur le **bootloader UEFI
//! déjà présent** sur le Chromebook : ce fichier est une **application UEFI**
//! (`cm1406-xboot.efi`) que le UEFI démarre depuis l'ESP.
//!
//! Phase 3 : handoff **réel** au kernel macOS arm64 (lecture du kernel via le
//! filesystem UEFI, chargement mach-o, args de boot + device tree,
//! `ExitBootServices` + jump).

#![no_main]
#![no_std]

extern crate alloc;

use uefi::prelude::*;

mod handoff;
mod kernel;
mod mode;
mod payload;

/// Point d'entrée UEFI généré par le macro `#[entry]` (`uefi-macros`).
/// Le firmware UEFI appelle cette fonction au démarrage de l'application.
#[entry]
fn main() -> Status {
    // Initialisation obligatoire du crate `uefi` : configure le logger,
    // l'allocateur global (boot-services) et enregistre la table système.
    uefi::helpers::init().unwrap();

    // --- Banner -----------------------------------------------------------
    log::info!("cm1406-xboot :: UEFI loader (CM1406 / MediaTek MT8189, arm64)");
    log::info!("firmware : {:?} rev {}", uefi::system::firmware_vendor(), uefi::system::firmware_revision());
    log::info!("uefi rev : {:?}", uefi::system::uefi_revision());

    // --- Mode de boot -----------------------------------------------------
    // `install` = on est sur la clé USB et on doit installer sur le SSD interne.
    // `normal`  = on boote macOS déjà installé (ESP interne).
    let boot_mode = mode::detect().unwrap_or(mode::BootMode::Normal);
    log::info!("boot mode: {boot_mode:?}");

    // --- Localisation du payload -------------------------------------------
    // Le payload = kernel macOS arm64 + collection de kexts + args de boot,
    // empilé sur l'ESP (clé USB en install, SSD interne en normal).
    let payload = match payload::locate(&boot_mode) {
        Ok(p) => p,
        Err(e) => {
            log::error!("payload introuvable : {e:?}");
            return Status::ABORTED;
        }
    };
    log::info!("payload: {} (kernel + kexts)", payload.path);

    // --- Handoff réel au kernel --------------------------------------------
    // Ouvre le filesystem UEFI, lit le kernel arm64, charge l'image mach-o,
    // construit args + device tree, puis ExitBootServices + jump.
    // Cette fonction ne revient jamais si le handoff réussit.
    match payload::boot(&payload) {
        Ok(s) => s,
        Err(e) => {
            log::error!("boot failed : {e:?}");
            Status::ABORTED
        }
    }
}
