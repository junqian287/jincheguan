# ComeBike 图谱

这组图是代码和业务理解用的工程图，不是汇报型 PPT。图源码使用 Mermaid，生成物放在同目录。

## 图清单

- `01-system-overview.mmd` / `01-system-overview.svg` / `01-system-overview.png`：系统总览图
- `02-module-boundaries.mmd` / `02-module-boundaries.svg` / `02-module-boundaries.png`：业务模块边界图
- `03-business-panorama.mmd` / `03-business-panorama.svg` / `03-business-panorama.png`：核心业务全景图
- `04-stock-flow.mmd` / `04-stock-flow.svg` / `04-stock-flow.png`：入库/出库库存流转图
- `05-core-er.mmd` / `05-core-er.svg` / `05-core-er.png`：核心 ER 图

## 生成图片

```bash
npx -y @mermaid-js/mermaid-cli -i docs/diagrams/01-system-overview.mmd -o docs/diagrams/01-system-overview.svg
```

同理可生成其他 `.mmd` 文件的 `.svg` 或 `.png`。

生成高清 PNG：

```bash
npx -y @mermaid-js/mermaid-cli -i docs/diagrams/01-system-overview.mmd -o docs/diagrams/01-system-overview.png -b white -s 3
```

## Canva

当前 Canva 自动生成更容易变成汇报型版式。更稳的方式是先使用这里的 `.svg` 或高清 `.png`，在 Canva 中通过 Upload 导入，再排版到白板或演示页里。
