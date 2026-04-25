#!/usr/bin/env python3
from __future__ import annotations

import argparse
import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API_PREFIX = "/api/v1"
GENERATED_DIR = ROOT / "docs" / "generated"


def rel(path: Path) -> str:
    return path.relative_to(ROOT).as_posix()


def literal_str(node: ast.AST | None) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    return None


def contains_call(node: ast.AST, name: str) -> bool:
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            if isinstance(func, ast.Name) and func.id == name:
                return True
            if isinstance(func, ast.Attribute) and func.attr == name:
                return True
    return False


def call_keyword(call: ast.Call, name: str) -> ast.AST | None:
    for keyword in call.keywords:
        if keyword.arg == name:
            return keyword.value
    return None


def call_flag(call: ast.Call, name: str) -> bool | None:
    value = call_keyword(call, name)
    if isinstance(value, ast.Constant) and isinstance(value.value, bool):
        return value.value
    return None


def mapped_column_call(node: ast.AST) -> ast.Call | None:
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            if isinstance(func, ast.Name) and func.id == "mapped_column":
                return child
            if isinstance(func, ast.Attribute) and func.attr == "mapped_column":
                return child
    return None


def markdown_table(headers: list[str], rows: list[list[str]]) -> str:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for row in rows:
        cleaned = [cell.replace("\n", " ").replace("|", "\\|") for cell in row]
        lines.append("| " + " | ".join(cleaned) + " |")
    return "\n".join(lines)


def normalize_path(path: str) -> str:
    path = path.replace("//", "/")
    if len(path) > 1 and path.endswith("/"):
        path = path[:-1]
    return path or "/"


def generate_api_routes() -> str:
    rows: list[list[str]] = []
    for path in sorted((ROOT / "backend/app/modules").glob("*/api/*.py")):
        if path.name == "__init__.py":
            continue
        tree = ast.parse(path.read_text())
        router_prefix = ""
        tags = ""
        for node in ast.walk(tree):
            if not isinstance(node, ast.Assign) or not isinstance(node.value, ast.Call):
                continue
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id == "router":
                    prefix = call_keyword(node.value, "prefix")
                    router_prefix = literal_str(prefix) or ""
                    tag_node = call_keyword(node.value, "tags")
                    if isinstance(tag_node, ast.List):
                        tags = ", ".join(filter(None, (literal_str(item) for item in tag_node.elts)))

        for node in tree.body:
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in node.decorator_list:
                if not isinstance(decorator, ast.Call):
                    continue
                func = decorator.func
                if not isinstance(func, ast.Attribute) or func.attr.upper() not in {
                    "GET",
                    "POST",
                    "PUT",
                    "PATCH",
                    "DELETE",
                }:
                    continue
                route_path = literal_str(decorator.args[0]) if decorator.args else ""
                if route_path is None:
                    route_path = ""
                rows.append(
                    [
                        func.attr.upper(),
                        normalize_path(f"{API_PREFIX}{router_prefix}{route_path}"),
                        tags,
                        node.name,
                        rel(path),
                    ]
                )

    rows.sort(key=lambda row: (row[1], row[0], row[3]))
    return "\n".join(
        [
            "# API 路由清单",
            "",
            "由 FastAPI router decorator 自动生成。",
            "",
            markdown_table(["方法", "路径", "标签", "处理函数", "来源文件"], rows),
            "",
        ]
    )


def column_summary(value: ast.AST) -> str:
    call = mapped_column_call(value)
    if call is None:
        return ""
    parts: list[str] = []
    if call.args:
        parts.append(ast.unparse(call.args[0]))
    flag_labels = {
        "primary_key": "主键",
        "nullable": "可空",
        "unique": "唯一",
        "index": "索引",
    }
    for flag in ("primary_key", "nullable", "unique", "index"):
        flag_value = call_flag(call, flag)
        if flag_value is not None:
            parts.append(f"{flag_labels[flag]}={flag_value}")
    for child in ast.walk(call):
        if isinstance(child, ast.Call):
            func = child.func
            if (
                (isinstance(func, ast.Name) and func.id == "ForeignKey")
                or (isinstance(func, ast.Attribute) and func.attr == "ForeignKey")
            ) and child.args:
                target = literal_str(child.args[0])
                if target:
                    parts.append(f"外键={target}")
    return ", ".join(parts)


def generate_db_schema() -> str:
    rows: list[list[str]] = []
    roots = [ROOT / "backend/app/modules", ROOT / "backend/app/shared"]
    for root in roots:
        for path in sorted(root.rglob("*.py")):
            if path.name == "__init__.py":
                continue
            try:
                tree = ast.parse(path.read_text())
            except SyntaxError:
                continue
            for node in tree.body:
                if not isinstance(node, ast.ClassDef):
                    continue
                table_name = ""
                columns: list[str] = []
                for item in node.body:
                    if isinstance(item, ast.Assign):
                        for target in item.targets:
                            if isinstance(target, ast.Name) and target.id == "__tablename__":
                                table_name = literal_str(item.value) or ""
                    if isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                        summary = column_summary(item.value) if item.value else ""
                        if summary:
                            annotation = ast.unparse(item.annotation)
                            columns.append(f"`{item.target.id}` {annotation} ({summary})")
                if table_name:
                    rows.append([table_name, node.name, "<br>".join(columns), rel(path)])

    rows.sort(key=lambda row: row[0])
    return "\n".join(
        [
            "# 数据库结构摘要",
            "",
            "由带 `__tablename__` 的 SQLAlchemy ORM 类自动生成。",
            "",
            markdown_table(["表名", "ORM 类", "字段", "来源文件"], rows),
            "",
        ]
    )


def frontend_route_for(path: Path) -> tuple[str, str]:
    relative = path.relative_to(ROOT / "frontend/src/app")
    kind = "页面" if relative.name == "page.tsx" else "接口"
    parts = list(relative.parent.parts)
    visible = [part for part in parts if not (part.startswith("(") and part.endswith(")"))]
    route = "/" + "/".join(visible)
    return normalize_path(route), kind


def generate_frontend_routes() -> str:
    rows: list[list[str]] = []
    app_dir = ROOT / "frontend/src/app"
    for path in sorted(app_dir.rglob("*")):
        if path.name not in {"page.tsx", "route.ts"}:
            continue
        route, kind = frontend_route_for(path)
        rows.append([route, kind, rel(path)])

    rows.sort(key=lambda row: (row[0], row[1]))
    return "\n".join(
        [
            "# 前端路由清单",
            "",
            "由 Next.js App Router 文件树自动生成。",
            "",
            markdown_table(["路由", "类型", "来源文件"], rows),
            "",
        ]
    )


GENERATORS = {
    "api-routes.md": generate_api_routes,
    "db-schema.md": generate_db_schema,
    "frontend-routes.md": generate_frontend_routes,
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true", help="如果生成文档已过期则失败")
    args = parser.parse_args()

    stale: list[str] = []
    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    for filename, generator in GENERATORS.items():
        target = GENERATED_DIR / filename
        content = generator()
        if args.check:
            if not target.exists() or target.read_text() != content:
                stale.append(rel(target))
        else:
            target.write_text(content)

    if stale:
        print("生成文档已过期：")
        for path in stale:
            print(f"  - {path}")
        print("请运行：python3 scripts/generate_docs.py")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
