//! Chargement du kernel macOS arm64 (image **mach-o**) en mémoire UEFI.
//!
//! Le kernel est lu depuis l'ESP par `payload.rs`, puis chargé en mémoire
//! via les boot services. Le point d'entrée est extrait du header mach-o
//! (load command `LC_MAIN` -> `entryoff`).

use uefi::prelude::*;
use uefi::boot::{self, AllocateType, MemoryType, PAGE_SIZE};

/// Une image kernel chargée en mémoire.
pub struct LoadedKernel {
    /// Addresse physique de base où l'image a été chargée.
    pub base: u64,
    /// Point d'entrée **absolu** du kernel (`base + entryoff`).
    pub entry: u64,
    /// Taille de l'image en octets.
    pub size: usize,
}

/// Magic mach-o 64-bit (little-endian).
const MH_MAGIC_64: u32 = 0xfeedfacf;

/// Load command `LC_MAIN` : contient `entryoff` (u64) + `stacksize` (u64).
const LC_MAIN: u32 = 0x8000_0028;

/// Taille du header mach-o 64-bit (8 x u32).
const MH_HEADER_64_SIZE: usize = 32;

/// Charge l'image kernel `image` en mémoire UEFI et retourne son point
/// d'entrée.
pub fn load(image: &[u8]) -> Result<LoadedKernel> {
    let entryoff = parse_entry_off(image)?;
    let size = image.len();

    // Alloue la mémoire page-alignée nécessaire.
    let pages = size.div_ceil(PAGE_SIZE);
    let base_nn = boot::allocate_pages(AllocateType::AnyPages, MemoryType::LOADER_DATA, pages)?;
    let base_ptr = base_nn.as_ptr();

    // SAFETY : `base_ptr` est une allocation UEFI valide de `pages * PAGE_SIZE`
    // octets (>= `size`), alignée sur page, donc suffisamment grande et
    // écritable pour `size` octets. `image` ne chevauche pas cette allocation.
    unsafe {
        core::ptr::copy_nonoverlapping(image.as_ptr(), base_ptr, size);
    }

    let base = base_ptr as u64;
    let entry = base + entryoff as u64;
    Ok(LoadedKernel { base, entry, size })
}

/// Parse le header mach-o 64-bit et retourne `entryoff` (de `LC_MAIN`).
///
/// Layout du header mach-o 64-bit :
/// - 0  : magic        (u32)
/// - 4  : cputype      (i32)
/// - 8  : cpusubtype   (i32)
/// - 12 : filetype     (u32)
/// - 16 : ncmds        (u32)
/// - 20 : sizeofcmds   (u32)
/// - 24 : flags        (u32)
/// - 28 : reserved     (u32)
///
/// Chaque load command commence par `cmd` (u32) + `cmdsize` (u32).
fn parse_entry_off(image: &[u8]) -> Result<u64> {
    if image.len() < MH_HEADER_64_SIZE {
        return Err(Status::INVALID_PARAMETER.into());
    }

    let magic = read_u32(image, 0)?;
    if magic != MH_MAGIC_64 {
        return Err(Status::INVALID_PARAMETER.into());
    }

    let ncmds = read_u32(image, 16)?;
    let mut off = MH_HEADER_64_SIZE;

    for _ in 0..ncmds {
        if off + 8 > image.len() {
            return Err(Status::INVALID_PARAMETER.into());
        }
        let cmd = read_u32(image, off)?;
        let cmdsize = read_u32(image, off + 4)? as usize;

        if cmd == LC_MAIN {
            // LC_MAIN : cmd(u32) + cmdsize(u32) + entryoff(u64) + stacksize(u64)
            if off + 16 > image.len() {
                return Err(Status::INVALID_PARAMETER.into());
            }
            return Ok(read_u64(image, off + 8)?);
        }

        if cmdsize < 8 || off + cmdsize > image.len() {
            return Err(Status::INVALID_PARAMETER.into());
        }
        off += cmdsize;
    }

    // Pas de LC_MAIN : le kernel n'expose pas de point d'entrée standard.
    Err(Status::INVALID_PARAMETER.into())
}

fn read_u32(b: &[u8], off: usize) -> Result<u32> {
    let end = off.checked_add(4).ok_or(Status::INVALID_PARAMETER)?;
    if end > b.len() {
        return Err(Status::INVALID_PARAMETER.into());
    }
    let mut arr = [0u8; 4];
    arr.copy_from_slice(&b[off..end]);
    Ok(u32::from_le_bytes(arr))
}

fn read_u64(b: &[u8], off: usize) -> Result<u64> {
    let end = off.checked_add(8).ok_or(Status::INVALID_PARAMETER)?;
    if end > b.len() {
        return Err(Status::INVALID_PARAMETER.into());
    }
    let mut arr = [0u8; 8];
    arr.copy_from_slice(&b[off..end]);
    Ok(u64::from_le_bytes(arr))
}
