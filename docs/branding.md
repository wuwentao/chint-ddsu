# Integration branding: icon and logo guide

This document explains how to add the integration's brand icon and logo, and how
to handle product images.

[简体中文](branding.zh-Hans.md)

## Principle: Chint brand for the integration, DDSU666 for the device model

- **Integration brand (icon / logo) = Chint.** The integration list and the
  integration page show the vendor brand, so the Chint company logo fits better
  there than any single model.
- **Device model = DDSU666.** The device page shows manufacturer **Chint** and
  model **DDSU666**, fixed in the `DeviceInfo` in
  [`entity.py`](../custom_components/chint_ddsu/entity.py). This keeps the
  hierarchy clear: the integration is Chint, the device is DDSU666.

## Option 1 (recommended, Home Assistant 2026.3+): ship brand images in-repo

Starting with Home Assistant **2026.3**, a custom integration can **ship its own
brand images inside the integration directory** — no separate-repository
submission required. Add a `brand/` folder under the integration directory:

```text
custom_components/chint_ddsu/
├── __init__.py
├── manifest.json
└── brand/
    ├── icon.png
    └── logo.png
```

Supported filenames:

- `icon.png` / `dark_icon.png`
- `logo.png` / `dark_logo.png`
- `icon@2x.png` / `dark_icon@2x.png`
- `logo@2x.png` / `dark_logo@2x.png`

Size and format requirements:

| File       | Requirement                                                                                            |
| ---------- | ------------------------------------------------------------------------------------------------------ |
| `icon.png` | Square **256×256** (**512×512** for `@2x`)                                                             |
| `logo.png` | Keep the logo aspect ratio, prefer landscape; **shortest side 128–256** (256–512 for `@2x`)            |
| General    | PNG; trimmed of empty space / borders / padding; light is the default, `dark_` is for dark backgrounds |

Local brand images **automatically take priority** over the brands CDN, with no
extra configuration. Home Assistant serves them through a local API proxy:
`/api/brands/integration/chint_ddsu/<image>`.

## Option 2 (compatibility with pre-2026.3): submit to home-assistant/brands

To support Home Assistant older than 2026.3, submit to the official brands
repository under the integration domain `chint_ddsu`:
<https://github.com/home-assistant/brands>. This integration's minimum is
2024.12.0, so both can coexist: the in-repo `brand/` serves 2026.3+ users and the
brands repository covers older releases.

> Note: this repository's CI currently skips the HACS brands check. After adding
> in-repo brand images or submitting to brands, reconsider re-enabling it.

## Product images in the README

- Prefer placing images under `docs/images/` and referencing them relatively, e.g.:

  ```markdown
  ![Chint DDSU666](docs/images/ddsu666.jpg)
  ```

- The author's unit is the backlit RS485 "Kunlun" variant, whose appearance may
  differ from the official standard product photo; for an exact match, use a photo
  **you took** of your own device.
- If shipping an image with the repository is not desirable, link to the official
  product page instead (see "References" in the
  [protocol reference](ddsu666-protocol.md)).

## Asset and copyright notes

- Icons / logos / product photos must be **licensed for use**. Use Chint's
  official brand assets; do not commit images of unknown origin or scraped
  trademarks.
- Using a trademark logo to identify the product an integration talks to is a
  common pattern (the Home Assistant brands ecosystem works this way), but the
  submitter is responsible for the asset's licensing.

## Assets in this repository

- `custom_components/chint_ddsu/brand/icon.png` — Chint square icon (256×256), the
  CHINT wordmark on the brand blue.
- `custom_components/chint_ddsu/brand/logo.png` — Chint landscape logo (331×250,
  shortest side within 128–256).
- `docs/images/ddsu666.png` — DDSU666 product photo (Chint's standard variant; the
  author's unit is the backlit RS485 "Kunlun" variant, so appearance may differ —
  replace it with a photo of your own device for an exact match).

All three derive from Chint's official brand / product assets. The `dark_` and
`@2x` variants are optional and not shipped yet; the light icon/logo already read
well on both light and dark backgrounds because they carry their own blue field.
