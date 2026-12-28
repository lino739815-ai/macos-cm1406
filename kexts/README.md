# kexts/

Collection de **kexts / drivers** pour le **CM1406**, inspirée de la collection
de Pectin pour l'intégration matérielle sur matériel non-Apple.

## Rôle

Fournir l'intégration matérielle nécessaire à macOS sur le CM1406 :

- **ACPI / plateforme** : descriptions spécifiques ;
- **graphisme** : écran intégré (panel, backlight) ;
- **entrée** : clavier, pavé tactile ;
- **stockage** : SSD interne, eMMC, USB ;
- **réseau** : Wi-Fi, Ethernet ;
- **audio** : sortie interne ;
- **batterie / énergie**.

## État

**À venir.** La structure et le pipeline de build sont définis dans
[`../docs/PIPELINE.md`](../docs/PIPELINE.md) et
[`../docs/HARDWARE.md`](../docs/HARDWARE.md).

## Build (prévu)

```
python tools/build_kexts.py
```

Produit : une **collection** empaquetée, copiée dans le payload de la clé USB.

Voir [`../ARCHITECTURE.md`](../ARCHITECTURE.md).
