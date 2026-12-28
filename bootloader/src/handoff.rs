//! Handoff au kernel macOS arm64.
//!
//! Construit les arguments de boot et la device tree dans des pools UEFI,
//! appelle `ExitBootServices`, puis jump au point d'entrée du kernel.
//!
//! **Attention** : après `exit_boot_services`, aucun service de boot UEFI
//! n'est plus disponible. Toute l'initialisation nécessaire doit être faite
//! avant.

use uefi::prelude::*;
use uefi::boot::{self, MemoryType};

use crate::kernel::LoadedKernel;

/// Construit les arguments de boot macOS (string NUL-terminé en UCS-2) dans
/// un pool UEFI et retourne son **adresse physique**.
///
/// TODO(phase 4) : args de boot complets (chemin kexts, `cpus`, `-s`, etc.),
/// alignés sur les conventions de boot macOS arm64 (Apple / Pectin).
pub fn build_boot_args(kext_path: &str) -> Result<u64> {
    // Arguments ASCII -> UCS-2 (les octets ASCII valent leurs code units UCS-2).
    let s = alloc::format!("-s kext-path={kext_path}");
    let bytes = s.as_bytes();
    let size = (bytes.len() + 1) * 2; // UCS-2 + terminateur NUL

    let pool = boot::allocate_pool(MemoryType::LOADER_DATA, size)?;
    let ptr = pool.as_ptr();

    // SAFETY : `ptr` est un pool UEFI valide de `size` octets, écritable.
    unsafe {
        for (i, b) in bytes.iter().enumerate() {
            *(ptr.add(i * 2) as *mut u16) = u16::from(*b);
        }
        *(ptr.add(bytes.len() * 2) as *mut u16) = 0; // NUL
    }

    Ok(ptr as u64)
}

/// Construit la **device tree** (FDT) du CM1406 / MT8189.
///
/// TODO(phase 4) : device tree complet et valide pour le MT8189 (CPU, GPU
/// Mali-G57, stockage, écran, etc.). Le kernel macOS arm64 ne peut pas booter
/// sans une DT correcte.
///
/// En squelette (phase 3) : un buffer alloué contenant le magic FDT, pour
/// valider le plumbing jusqu'au jump.
pub fn build_device_tree() -> Result<u64> {
    const FDT_MAGIC: u32 = 0xD00D_EDDE;
    const SIZE: usize = 64;

    let pool = boot::allocate_pool(MemoryType::LOADER_DATA, SIZE)?;
    let ptr = pool.as_ptr();

    // SAFETY : `ptr` est un pool UEFI valide de `SIZE` octets, écritable.
    unsafe {
        *(ptr as *mut u32) = FDT_MAGIC.to_le();
    }

    Ok(ptr as u64)
}

/// Termine les boot services et jump au kernel. **Ne revient jamais.**
///
/// Protocole de handoff arm64 (squelette) :
/// - `x9` = point d'entrée du kernel (branch target)
/// - `x0` = arg0 (0)
/// - `x1` = adresse physique de la device tree
/// - `x2` = adresse physique des arguments de boot
///
/// TODO(phase 4) : protocole de boot macOS arm64 exact (registres, DT valide,
/// args complets), conforme à Apple / Pectin.
pub fn enter_kernel(kernel: &LoadedKernel, args_addr: u64, dt_addr: u64) -> ! {
    // 1. Quitte les boot services (récupère la carte mémoire).
    // SAFETY : on n'a plus de référence aux données de boot services après
    // cet appel ; on ne fait plus d'appel UEFI après le jump.
    let memmap = unsafe { boot::exit_boot_services(None) };
    // La carte mémoire est nécessaire au kernel : on la garde vivante
    // (on ne revient jamais, donc on ne la libère pas).
    core::mem::forget(memmap);

    // 2. Jump au kernel arm64.
    // SAFETY : on a déjà quitté les boot services ; le firmware ne reprend
    // plus le contrôle après ce jump (`options(noreturn)`).
    unsafe { jump(kernel.entry, 0, dt_addr, args_addr) }
}

/// Jump au point d'entrée `entry` avec les arguments en x0/x1/x2.
/// **Ne revient jamais.**
///
/// # Safety
/// N'appelle que après `ExitBootServices`. Le firmware ne reprend plus le
/// contrôle après cette instruction.
unsafe fn jump(entry: u64, arg0: u64, arg1: u64, arg2: u64) -> ! {
    core::arch::asm!(
        "br x9",
        in("x9") entry,
        in("x0") arg0,
        in("x1") arg1,
        in("x2") arg2,
        options(noreturn),
    );
}
