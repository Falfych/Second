import os
import sys
import ssl
import time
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
        if not str(config[field]).strip():
            print(f"Ошибка: Параметр '{field}' пуст.")
            sys.exit(1)
    if config["mode"] not in [TEST_MODE, ONLINE_MODE]:
        print("Ошибка: Неверный режим (допустимы online или test).")
        sys.exit(1)


def parse_dependency_name(dep_str: str) -> str:
    cleaned = ""
    for char in dep_str:
        if char in [" ", "(", "[", "<", ">", "=", "!"]:
            break
        cleaned += char
    return cleaned


def fetch_online_deps(package_name: str, base_url: str) -> list:
    clean_url = base_url.rstrip("/")
    if "pypi.org" not in clean_url:
        clean_url = "https://pypi.org"
    pkg_lower = package_name.lower()
    url = f"{clean_url}/pypi/{pkg_lower}/json"

    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    try:
        time.sleep(0.1)
        headers = {"User-Agent": "Python-urllib/3.9"}
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10, context=ctx) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"Ошибка сети для {package_name}: {e}")
        return []

    reqs = data.get("info", {}).get("requires_dist") or []
    deps = []
    for req in reqs:
        if "extra ==" not in req:
            name = parse_dependency_name(req)
            if name and name not in deps:
                deps.append(name)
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
            pkg = pkg.strip()
            clean_str = raw_deps.replace(",", " ")
            deps = [d.strip() for d in clean_str.split() if d.strip()]
            repo[pkg] = deps
    return repo


def get_package_deps(pkg: str, config: dict, test_repo: dict) -> list:
    if config["mode"] == TEST_MODE:
        return test_repo.get(pkg, [])
    return fetch_online_deps(pkg, config["repo_path"])


def build_graph_bfs(start_pkg: str, config: dict, test_repo: dict):
    graph = {}
    cycles = []
    visited = {start_pkg}
    queue = deque([start_pkg])

    while queue:
        current = queue.popleft()
        if config["mode"] == ONLINE_MODE:
            print(f"Загрузка метаданных: {current}...")
        deps = get_package_deps(current, config, test_repo)
        graph[current] = deps
        for dep in deps:
            if dep not in visited:
                visited.add(dep)
                queue.append(dep)
            else:
                edge = f"{current} -> {dep}"
                if edge not in cycles:
                    cycles.append(edge)
    return graph, cycles


def print_graph_result(start_pkg: str, graph: dict, cycles: list):
    print(f"=== Граф зависимостей (BFS) для '{start_pkg}' ===")
    for pkg, deps in graph.items():
        deps_str = ", ".join(deps) if deps else "(нет)"
        print(f"  {pkg} -> {deps_str}")
    if cycles:
        print("\nОбнаружены повторные/циклические связи:")
        for cycle in cycles:
            print(f"  [!] {cycle}")
    print("==================================================\n")


def main():
    config_file = sys.argv[1] if len(sys.argv) > 1 else "config.json"
    config_data = load_config(config_file)
    validate_config(config_data)

    test_repo = {}
    if config_data["mode"] == TEST_MODE:
        test_repo = load_test_repo(config_data["repo_path"])

    start_pkg = config_data["package_name"]
    graph, cycles = build_graph_bfs(start_pkg, config_data, test_repo)
    print_graph_result(start_pkg, graph, cycles)


if __name__ == "__main__":
    main()
