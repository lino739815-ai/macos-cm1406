//! Orchestration du handoff réel au kernel macOS arm64.
//!
//! Étapes :
//! 1. ouvrir le **filesystem UEFI** de l'image (ESP) ;
//! 2. lire le **kernel** (`cm1406-payload/kernel`) ;
//! 3. charger l'image **mach-o** en mémoire + récupérer le point d'entrée ;
//! 4. construire les **arguments de boot** et la **device tree** ;
//! 5. `ExitBootServices` + jump au kernel (ne revient jamais).

use uefi::prelude::*;
use uefi::fs::FileSystem;

use crate::handoff;
use crate::kernel;
use crate::mode::BootMode;

/// Description du payload à charger.
#[derive(Debug, Clone, Copy)]
pub struct Payload {
    /// Chemin du volume payload (ex. `cm1406-payload/`).
    pub path: &'static str,
    /// Mode de boot associé.
    pub mode: BootMode,
}

/// Localise le payload pour le mode donné.
///
/// TODO(phase 4) : découverte réelle du périphérique ESP (clé USB en install,
/// SSD interne en normal) via le device path. En squelette : chemin fixe sur
/// l'ESP de l'image courante (`get_image_file_system`).
pub fn locate(mode: &BootMode) -> Result<Payload> {
    let path = match mode {
        BootMode::Install => "cm1406-payload/", // clé USB
        BootMode::Normal => "cm1406-payload/",  // ESP interne (chemin identique)
    };
    Ok(Payload { path, mode: *mode })
}

/// Boote le kernel macOS arm64 depuis le payload.
///
/// Cette fonction ouvre le filesystem, charge le kernel et lance le handoff.
/// Elle **ne revient jamais** si le handoff réussit (le kernel prend la main).
pub fn boot(payload: &Payload) -> Result<Status> {
    log::info!("payload: {} (kernel + kexts)", payload.path);

    // 1. Ouvre le filesystem UEFI associé à l'image courante.
    let fs_proto = uefi::boot::get_image_file_system(uefi::boot::image_handle())?;
    let mut fs = FileSystem::new(fs_proto);

    // 2. Lire le kernel macOS arm64.
    //    Chemin UEFI : séparateur `\` (SimpleFileSystem utilise le backslash).
    let kernel_bytes = fs
        .read(cstr16!("cm1406-payload\\kernel"))
        .map_err(fs_err)?;
    log::info!("kernel chargé : {} octets", kernel_bytes.len());

    // 3. Charger l'image mach-o en mémoire + récupérer le point d'entrée.
    let loaded = kernel::load(&kernel_bytes)?;
    log::info!(
        "kernel en mémoire @ 0x{:x}, entry 0x{:x}",
        loaded.base,
        loaded.entry
    );

    // 4. Construire les arguments de boot + device tree.
    let args_addr = handoff::build_boot_args(payload.path)?;
    let dt_addr = handoff::build_device_tree()?;
    log::info!("args @ 0x{:x}, dt @ 0x{:x}", args_addr, dt_addr);

    // 5. Handoff (ExitBootServices + jump). Ne revient jamais : `enter_kernel`
    //    retourne `!` qui se coerce en `Result<Status>` (expression finale).
    handoff::enter_kernel(&loaded, args_addr, dt_addr)
}

/// Convertit une erreur filesystem en `uefi::Error`.
fn fs_err(_e: uefi::fs::Error) -> uefi::Error {
    Status::ABORTED.into()
}
