import os
import sys
import ssl
import json
import urllib.request
from collections import deque

REQUIRED_FIELDS = [
    "package_name",
    "repo_path",
    "mode",
    "output_image_path",
    "ascii_tree_path"
]

TEST_MODE = "test"
ONLINE_MODE = "online"


def load_config(config_path: str) -> dict:
    if not os.path.exists(config_path):
        print(f"Ошибка: Файл '{config_path}' не найден.")
        sys.exit(1)
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except json.JSONDecodeError as e:
        print(f"Ошибка: Невалидный JSON. Детали: {e}")
        sys.exit(1)


def validate_config(config: dict):
    for field in REQUIRED_FIELDS:
        if field not in config:
            print(f"Ошибка: Отсутствует параметр '{field}'")
            sys.exit(1)
        if field != "ascii_tree_path" and not str(config[field]).strip():
            print(f"Ошибка: Параметр '{field}' пуст.")
            sys.exit(1)
    if config["mode"] not in [TEST_MODE, ONLINE_MODE]:
        print("Ошибка: Неверный режим (допустимы online или test).")
        sys.exit(1)


def parse_dep_info(dep_str: str) -> tuple:
    base = dep_str.split(";")[0].strip()
    name = ""
    idx = 0
    for i, ch in enumerate(base):
        if ch in [" ", "(", "[", "<", ">", "=", "!", "~"]:
            break
        name += ch
        idx = i + 1
    ver = base[idx:].strip().strip("()")
    return name, (ver if ver else "*")


def fetch_online_deps(package_name: str, base_url: str) -> list:
    clean_url = base_url.rstrip("/")
    if "pypi.org" not in clean_url:
        clean_url = "https://pypi.org"
    url = f"{clean_url}/pypi/{package_name.lower()}/json"

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"Ошибка сети для {package_name}: {e}")
        return []

    reqs = data.get("info", {}).get("requires_dist") or []
    deps = []
    seen = set()
    for req in reqs:
        if "extra ==" not in req:
            name, ver = parse_dep_info(req)
            if name and name not in seen:
                seen.add(name)
                deps.append((name, ver))
    return deps


def load_test_repo(file_path: str) -> dict:
    if not os.path.exists(file_path):
        print(f"Ошибка: Тестовый файл '{file_path}' не найден.")
        sys.exit(1)
    repo = {}
    with open(file_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or ":" not in line:
                continue
            pkg, raw_deps = line.split(":", 1)
            clean_str = raw_deps.replace(",", " ")
            deps = [(d.strip(), "*") for d in clean_str.split() if d.strip()]
            repo[pkg.strip()] = deps
    return repo


def invert_test_repo(repo: dict) -> dict:
    inverted = {}
    for pkg, deps in repo.items():
        inverted.setdefault(pkg, [])
        for dep, ver in deps:
            inverted.setdefault(dep, [])
            if not any(d == pkg for d, _ in inverted[dep]):
                inverted[dep].append((pkg, ver))
    return inverted


def get_package_deps(pkg: str, config: dict, repo_data: dict) -> list:
    if config["mode"] == TEST_MODE:
        return repo_data.get(pkg, [])
    return fetch_online_deps(pkg, config["repo_path"])


def build_graph_bfs(start_pkg: str, config: dict, repo_data: dict) -> dict:
    graph = {}
    visited = {start_pkg}
    queue = deque([start_pkg])

    while queue:
        current = queue.popleft()
        if config["mode"] == ONLINE_MODE:
            print(f"Загрузка метаданных: {current}...")
        deps = get_package_deps(current, config, repo_data)
        graph[current] = deps
        for dep, _ in deps:
            if dep not in visited:
                visited.add(dep)
                queue.append(dep)
    return graph


def generate_plantuml(graph: dict) -> str:
    lines = ["@startuml", "skinparam monochrome true"]
    for pkg, deps in graph.items():
        safe_pkg = pkg.replace("-", "_")
        lines.append(f'rectangle "{pkg}" as {safe_pkg}')
        for dep, ver in deps:
            safe_dep = dep.replace("-", "_")
            lines.append(f'{safe_pkg} --> {safe_dep} : "{ver}"')
    lines.append("@enduml")
    return "\n".join(lines)


def compute_node_positions(start_pkg: str, graph: dict) -> dict:
    levels = {start_pkg: 0}
    queue = deque([start_pkg])
    while queue:
        curr = queue.popleft()
        for dep, _ in graph.get(curr, []):
            if dep not in levels:
                levels[dep] = levels[curr] + 1
                queue.append(dep)

    by_level = {}
    for pkg, lvl in levels.items():
        by_level.setdefault(lvl, []).append(pkg)

    positions = {}
    for lvl, pkgs in by_level.items():
        for idx, pkg in enumerate(pkgs):
            positions[pkg] = (40 + idx * 200, 40 + lvl * 150)
    return positions


def escape_xml(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def render_edges(graph: dict, pos: dict) -> list:
    lines = []
    for pkg, deps in graph.items():
        if pkg not in pos:
            continue
        x1, y1 = pos[pkg][0] + 80, pos[pkg][1] + 40
        for dep, ver in deps:
            if dep not in pos:
                continue
            x2, y2 = pos[dep][0] + 80, pos[dep][1]
            lines.append(
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                f'stroke="#444" stroke-width="1.5" '
                f'marker-end="url(#arrow)"/>'
            )
            lx = int(x1 + (x2 - x1) * 0.72)
            ly = int(y1 + (y2 - y1) * 0.72)
            w = max(len(ver) * 7 + 10, 32)
            lines.append(
                f'<rect x="{lx - w // 2}" y="{ly - 9}" width="{w}" '
                f'height="18" rx="4" fill="#fff" stroke="#ccc"/>'
            )
            safe_ver = escape_xml(ver)
            lines.append(
                f'<text x="{lx}" y="{ly + 4}" font-family="sans-serif" '
                f'font-size="11" text-anchor="middle" fill="#222">'
                f'{safe_ver}</text>'
            )
    return lines


def save_svg_graph(start_pkg: str, graph: dict, output_path: str):
    if not output_path.endswith(".svg"):
        output_path += ".svg"
    pos = compute_node_positions(start_pkg, graph)
    max_x = max((p[0] for p in pos.values()), default=200) + 210
    max_y = max((p[1] for p in pos.values()), default=100) + 90

    ns = "http://" + "www.w3.org" + "/2000/svg"
    svg = [
        f'<svg xmlns="{ns}" width="{max_x}" height="{max_y}">',
        '<defs><marker id="arrow" markerWidth="10" markerHeight="7" '
        'refX="9" refY="3.5" orient="auto">'
        '<polygon points="0 0, 10 3.5, 0 7" fill="#333"/></marker></defs>'
    ]
    svg.extend(render_edges(graph, pos))

    for pkg, (x, y) in pos.items():
        svg.append(
            f'<rect x="{x}" y="{y}" width="160" height="40" rx="6" '
            f'fill="#f8f9fa" stroke="#333" stroke-width="1.5"/>'
        )
        svg.append(
            f'<text x="{x + 80}" y="{y + 25}" font-family="sans-serif" '
            f'font-size="13" text-anchor="middle" fill="#111">{pkg}</text>'
        )

    svg.append("</svg>")
    with open(output_path, "w", encoding="utf-8") as f:
        f.write("\n".join(svg))
    print(f"Граф успешно сохранен в SVG: {output_path}")


def print_ascii_tree(pkg: str, graph: dict, prefix="", visited=None):
    if visited is None:
        visited = set()
        print(f"\n=== ASCII-дерево зависимостей для '{pkg}' ===")
        print(pkg)
    visited.add(pkg)
    deps = graph.get(pkg, [])
    for idx, (dep, ver) in enumerate(deps):
        is_last = idx == len(deps) - 1
        connector = "└── " if is_last else "├── "
        if dep in visited:
            print(f"{prefix}{connector}{dep} [{ver}] (цикл/повтор)")
        else:
            print(f"{prefix}{connector}{dep} [{ver}]")
            new_prefix = prefix + ("    " if is_last else "│   ")
            print_ascii_tree(dep, graph, new_prefix, visited.copy())


def main():
    config_file = sys.argv[1] if len(sys.argv) > 1 else "config.json"
    config_data = load_config(config_file)
    validate_config(config_data)

    is_reverse = bool(config_data.get("reverse", False))
    repo_data = {}
    if config_data["mode"] == TEST_MODE:
        raw_repo = load_test_repo(config_data["repo_path"])
        repo_data = invert_test_repo(raw_repo) if is_reverse else raw_repo

    start_pkg = config_data["package_name"]
    graph = build_graph_bfs(start_pkg, config_data, repo_data)

    puml_code = generate_plantuml(graph)
    print("\n=== Сгенерированный код PlantUML ===")
    print(puml_code)
    print("====================================\n")

    save_svg_graph(start_pkg, graph, config_data["output_image_path"])

    if str(config_data.get("ascii_tree_path", "")).strip():
        print_ascii_tree(start_pkg, graph)


if __name__ == "__main__":
    main()
