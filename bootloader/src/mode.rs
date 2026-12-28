//! Détection du mode de boot.
//!
//! Deux modes :
//! - [`BootMode::Install`] : la clé USB est bootée -> on doit installer macOS
//!   sur le SSD interne.
//! - [`BootMode::Normal`] : le SSD interne est booté -> on démarre macOS
//!   déjà installé.
//!
//! Le mode est stocké dans une **variable UEFI** nommée `cm1406.mode`.
//! En phase 2 (squelette) on retourne `Normal` par défaut ; la lecture réelle
//! de la variable est marquée `TODO`.

/// Mode de boot du loader.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum BootMode {
    /// Installer macOS sur le SSD interne.
    Install,
    /// Démarrer macOS déjà installé.
    Normal,
}

/// Nom de la variable UEFI qui stocke le mode.
pub const MODE_VAR: &str = "cm1406.mode";

/// Détecte le mode de boot.
///
/// TODO(phase 3) : lire la variable UEFI `cm1406.mode` via
/// `uefi::runtime::get_variable` (GUID `gEfiAuthenticatedVariableGuid`).
/// Retourner `Install` si elle vaut `"install"`, sinon `Normal`.
///
/// En squelette : on retourne `Normal` pour que le loader boote proprement
/// en QEMU sans variable définie.
pub fn detect() -> core::result::Result<BootMode, uefi::Error> {
    // TODO(phase 3) : implémenter la lecture de la variable UEFI.
    Ok(BootMode::Normal)
}
