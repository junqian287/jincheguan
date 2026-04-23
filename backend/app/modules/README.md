# Backend Modules

这是后端模块化重组后的主实现目录。

- `bootstrap/`：应用装配入口
- `shared/`：跨模块基础设施
- `modules/*`：按业务域组织的协作边界，包含 `api/`、`application/`、`contracts/`、`domain/`

旧的技术层目录已经移除。后续新增或修改业务逻辑，应优先从对应 `modules/*` 进入。
文件上传这类带认证的业务入口放在 `modules/files`；`shared/storage` 只保留底层对象存储能力。
