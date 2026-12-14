# 集成品牌图标与 Logo 指南

本文说明如何为本集成添加品牌图标（icon）与 Logo，以及产品图片如何处理。

[English](branding.md)

## 原则：集成用 Chint 品牌，设备型号保持 DDSU666

- **集成品牌（图标 / Logo）= Chint。** 集成列表与集成页展示的是厂商品牌，Chint 公司 Logo
  比某一具体型号更合适。
- **设备型号 = DDSU666。** 设备页面的制造商为 **Chint**、型号为 **DDSU666**，已在
  [`entity.py`](../custom_components/chint_ddsu/entity.py) 的 `DeviceInfo` 中固定。
  这样"集成是 Chint、设备是 DDSU666"的层次最清晰。

## 方式一（推荐，Home Assistant 2026.3+）：集成自带品牌图片

从 Home Assistant **2026.3** 起，自定义集成可以**在集成目录内自带品牌图片**，无需再向单独的
仓库提交。在集成目录下新增一个 `brand/` 文件夹：

```text
custom_components/chint_ddsu/
├── __init__.py
├── manifest.json
└── brand/
    ├── icon.png
    └── logo.png
```

支持的文件名：

- `icon.png` / `dark_icon.png`
- `logo.png` / `dark_logo.png`
- `icon@2x.png` / `dark_icon@2x.png`
- `logo@2x.png` / `dark_logo@2x.png`

尺寸与格式要求：

| 文件       | 要求                                                                      |
| ---------- | ------------------------------------------------------------------------- |
| `icon.png` | 正方形 **256×256**（`@2x` 为 **512×512**）                                |
| `logo.png` | 保持 Logo 原始宽高比、建议横版；**短边 128–256**（`@2x` 256–512）         |
| 通用       | PNG 格式；裁掉多余留白 / 边框 / padding；浅色为默认，`dark_` 用于深色背景 |

本地品牌图片会**自动优先于** brands CDN，无需任何额外配置。Home Assistant 通过本地 API
代理提供：`/api/brands/integration/chint_ddsu/<image>`。

## 方式二（兼容 2026.3 之前的版本）：提交到 home-assistant/brands

若需要兼容 2026.3 之前的 Home Assistant，可向官方 brands 仓库提交，按集成 domain
`chint_ddsu` 建立目录与图片：<https://github.com/home-assistant/brands>。
本集成最低支持 2024.12.0，因此两种方式可以并存：自带 `brand/` 服务 2026.3+ 用户，brands
仓库兼容更老版本。

> 说明：本仓库的 CI 目前跳过了 HACS 的 brands 检查。加入自带品牌图片或提交 brands 之后，
> 可以重新评估是否恢复该检查。

## README 中的产品图片

- 建议把图片放在 `docs/images/` 下并以相对路径引用，例如：

  ```markdown
  ![Chint DDSU666](docs/images/ddsu666.jpg)
  ```

- 本集成作者使用的是"昆仑版"带背光 485 变体，外观与官方标准产品图可能不同；如需与自己的设备
  精确一致，建议使用**自己拍摄**的照片。
- 若不便随仓库分发图片，可改为链接到官方产品页（见
  [协议参考文档](ddsu666-protocol.zh-Hans.md) 的"参考资料"）。

## 资产与版权注意事项

- 图标 / Logo / 产品图必须**拥有使用权**。请使用 Chint 官方提供的品牌资源，
  不要提交来源不明或随意抓取的商标图片。
- 商标 Logo 用于"标识该集成所对接的产品"属于常见用法（Home Assistant 的 brands 生态即如此），
  但资产本身的合规性由提交者负责。

## 本仓库已包含的资产

- `custom_components/chint_ddsu/brand/icon.png`——Chint 方形图标（256×256），品牌蓝底 +
  CHINT 字标。
- `custom_components/chint_ddsu/brand/logo.png`——Chint 横版 Logo（331×250，短边在
  128–256 之间）。
- `docs/images/ddsu666.png`——DDSU666 产品图（Chint 官方标准版；本集成作者使用的是带背光
  RS485“昆仑版”，外观可能略有差异，如需完全一致请替换为自己设备的照片）。

以上均来自 Chint 官方品牌 / 产品资源。`dark_` 与 `@2x` 变体为可选项，暂未提供；由于浅色
图标 / Logo 自带蓝色底，在浅色与深色背景下均可良好显示。
