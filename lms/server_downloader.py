"""Скачивание и установка серверов Minecraft разных типов."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import urllib.request
from dataclasses import dataclass, field
from typing import Callable, Optional

MOJANG_MANIFEST = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
FABRIC_META = "https://meta.fabricmc.net/v2/versions"
FORGE_MAVEN = "https://maven.minecraftforge.net/net/minecraftforge/forge"
NEOFORGE_MAVEN = "https://maven.neoforged.net/releases/net/neoforged/neoforge"


@dataclass
class ServerType:
    id: str
    name: str
    description: str
    needs_java: bool = True
    supports_snapshots: bool = False


SERVER_TYPES = [
    ServerType("vanilla", "Vanilla", "Официальный сервер Mojang"),
    ServerType("fabric", "Fabric", "Лёгкий модлоадер, быстрые обновления"),
    ServerType("forge", "Forge", "Классический модлоадер, много модов"),
    ServerType("neoforge", "NeoForge", "Форк Forge, современные версии"),
]


def _fetch_json(url: str, timeout: int = 15) -> dict | list:
    req = urllib.request.Request(url, headers={"User-Agent": "LMS-Controller/0.4"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _download(url: str, dest: str,
              progress: Optional[Callable[[int, int], None]] = None):
    req = urllib.request.Request(url, headers={"User-Agent": "LMS-Controller/0.4"})
    with urllib.request.urlopen(req, timeout=30) as r:
        total = int(r.headers.get("Content-Length", 0))
        done = 0
        with open(dest, "wb") as f:
            while True:
                chunk = r.read(65536)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)


# ---------- Vanilla ----------

def get_vanilla_versions(include_snapshots: bool = False) -> list[dict]:
    data = _fetch_json(MOJANG_MANIFEST)
    versions = []
    for v in data.get("versions", []):
        if not include_snapshots and v.get("type") != "release":
            continue
        versions.append({
            "id": v["id"],
            "type": v["type"],
            "url": v["url"],
            "release_time": v.get("releaseTime", ""),
        })
    return versions


def install_vanilla(mc_version: str, dest: str,
                    progress: Optional[Callable[[str], None]] = None) -> str:
    if progress:
        progress(f"Получение метаданных для {mc_version}…")
    manifest = _fetch_json(MOJANG_MANIFEST)
    target = next((v for v in manifest["versions"] if v["id"] == mc_version), None)
    if not target:
        raise ValueError(f"Версия {mc_version} не найдена")
    detail = _fetch_json(target["url"])
    server_info = detail.get("downloads", {}).get("server")
    if not server_info:
        raise ValueError(f"Для {mc_version} нет server.jar")
    os.makedirs(dest, exist_ok=True)
    jar_path = os.path.join(dest, "server.jar")
    if progress:
        progress(f"Скачивание server.jar ({mc_version})…")
    _download(server_info["url"], jar_path)
    # создаём run.bat / run.sh
    _write_run_script(dest, ["java", "-Xmx2G", "-Xms1G", "-jar", "server.jar", "nogui"])
    return jar_path


# ---------- Fabric ----------

def get_fabric_versions() -> list[dict]:
    game_versions = _fetch_json(f"{FABRIC_META}/game")
    # только стабильные релизы
    return [{"id": v["version"], "stable": v.get("stable", False)}
            for v in game_versions if v.get("stable")]


def install_fabric(mc_version: str, dest: str,
                   progress: Optional[Callable[[str], None]] = None) -> str:
    if progress:
        progress(f"Получение загрузчика Fabric для {mc_version}…")
    loader_versions = _fetch_json(f"{FABRIC_META}/loader/{mc_version}")
    if not loader_versions:
        raise ValueError(f"Нет загрузчиков Fabric для {mc_version}")
    loader = loader_versions[0]["loader"]["version"]

    installer_url = "https://maven.fabricmc.net/net/fabricmc/fabric-installer/1.0.1/fabric-installer-1.0.1.jar"
    installer_path = os.path.join(dest, "_fabric-installer.jar")
    os.makedirs(dest, exist_ok=True)
    if progress:
        progress("Скачивание Fabric installer…")
    _download(installer_url, installer_path)

    if progress:
        progress("Установка Fabric сервера…")
    java = _find_java()
    cmd = [java, "-jar", installer_path, "server",
           "-mcversion", mc_version, "-loader", loader,
           "-downloadMinecraft", "-dir", dest]
    result = subprocess.run(cmd, cwd=dest, capture_output=True,
                            text=True, timeout=300)
    if result.returncode != 0:
        raise RuntimeError(f"Fabric installer: {result.stderr or result.stdout}")
    try:
        os.remove(installer_path)
    except OSError:
        pass
    _write_run_script(dest, ["java", "-Xmx2G", "-jar", "fabric-server-launch.jar", "nogui"])
    return os.path.join(dest, "fabric-server-launch.jar")


# ---------- Forge / NeoForge ----------

def get_forge_versions() -> list[dict]:
    """Возвращает список MC-версий, для которых есть Forge."""
    # Forge Maven не даёт списка — парсим HTML или используем известный список
    # Упрощённо: берём vanilla-версии и проверяем наличие installer'а
    # Для скорости возвращаем стабильные версии с известных зеркал
    # В реальном проекте лучше кэшировать.
    try:
        # Пробуем получить через promotions_slim.json
        data = _fetch_json("https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json")
        result = []
        for mc_ver, forge_ver in data.get("promos", {}).items():
            if forge_ver == "latest" or forge_ver == "recommended":
                continue
            if "-" in mc_ver:
                mc_ver = mc_ver.split("-")[0]
            result.append({"id": mc_ver, "forge": forge_ver})
        # уникальные MC-версии
        seen = set()
        out = []
        for r in result:
            if r["id"] in seen:
                continue
            seen.add(r["id"])
            out.append(r)
        return out
    except Exception:
        # fallback: популярные версии
        return [{"id": v, "forge": ""} for v in
                ["1.21.4", "1.21.1", "1.20.6", "1.20.4", "1.20.1",
                 "1.19.4", "1.19.2", "1.18.2", "1.16.5", "1.12.2"]]


def get_neoforge_versions() -> list[dict]:
    try:
        data = _fetch_json("https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml")
        # XML — упрощённо вернём известные
    except Exception:
        pass
    return [{"id": v, "neoforge": ""} for v in
            ["1.21.4", "1.21.1", "1.20.6", "1.20.4", "1.20.2"]]


def install_forge(mc_version: str, dest: str, neoforge: bool = False,
                  progress: Optional[Callable[[str], None]] = None) -> str:
    os.makedirs(dest, exist_ok=True)

    if neoforge:
        # NeoForge: https://maven.neoforged.net/releases/net/neoforged/neoforge/{ver}/neoforge-{ver}-installer.jar
        # Версия NeoForge соответствует MC: 1.21.1 → 21.1.x
        if progress:
            progress(f"Получение версии NeoForge для {mc_version}…")
        meta = _fetch_json("https://maven.neoforged.net/releases/net/neoforged/neoforge/maven-metadata.xml") \
            if False else None
        # Упрощённо: используем известное соответствие
        nf_version = _neoforge_version_for(mc_version)
        installer_url = f"{NEOFORGE_MAVEN}/{nf_version}/neoforge-{nf_version}-installer.jar"
        installer_name = f"neoforge-{nf_version}-installer.jar"
    else:
        if progress:
            progress(f"Получение версии Forge для {mc_version}…")
        promos = _fetch_json("https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json")
        forge_version = None
        for k, v in promos.get("promos", {}).items():
            if k.startswith(mc_version + "-"):
                if k.endswith("-recommended"):
                    forge_version = v
                    break
                if not forge_version:
                    forge_version = v
        if not forge_version:
            forge_version = "latest"
        installer_url = f"{FORGE_MAVEN}/{mc_version}-{forge_version}/forge-{mc_version}-{forge_version}-installer.jar"
        installer_name = f"forge-{mc_version}-{forge_version}-installer.jar"

    installer_path = os.path.join(dest, installer_name)
    if progress:
        progress(f"Скачивание {installer_name}…")
    _download(installer_url, installer_path)

    if progress:
        progress("Запуск установщика (это может занять несколько минут)…")
    java = _find_java()
    cmd = [java, "-jar", installer_path, "--installServer"]
    result = subprocess.run(cmd, cwd=dest, capture_output=True,
                            text=True, timeout=600)
    if result.returncode != 0:
        raise RuntimeError(f"Installer: {result.stderr[-500:] or result.stdout[-500:]}")

    try:
        os.remove(installer_path)
    except OSError:
        pass

    # Ищем run.bat / run.sh, созданный установщиком
    run_bat = os.path.join(dest, "run.bat")
    run_sh = os.path.join(dest, "run.sh")
    if not os.path.exists(run_bat) and not os.path.exists(run_sh):
        _write_run_script(dest, ["java", "-Xmx2G", "-jar", "server.jar", "nogui"])
    return dest


def _neoforge_version_for(mc_version: str) -> str:
    # NeoForge 1.21.1 → 21.1.x, 1.20.4 → 20.4.x
    mapping = {
        "1.21.4": "21.4.0-beta",
        "1.21.1": "21.1.80",
        "1.20.6": "20.6.119",
        "1.20.4": "20.4.237",
        "1.20.2": "20.2.88",
    }
    return mapping.get(mc_version, "21.1.80")


# ---------- helpers ----------

def _find_java() -> str:
    java_home = os.environ.get("JAVA_HOME")
    if java_home:
        candidate = os.path.join(java_home, "bin", "java.exe" if os.name == "nt" else "java")
        if os.path.isfile(candidate):
            return candidate
    found = shutil.which("java")
    if found:
        return found
    raise RuntimeError("Java не найдена. Установите JDK и добавьте в PATH.")


def _write_run_script(dest: str, cmd: list[str]):
    if os.name == "nt":
        path = os.path.join(dest, "run.bat")
        with open(path, "w", encoding="utf-8") as f:
            f.write("@echo off\n")
            f.write(" ".join(cmd) + "\n")
            f.write("pause\n")
    else:
        path = os.path.join(dest, "run.sh")
        with open(path, "w", encoding="utf-8") as f:
            f.write("#!/bin/bash\n")
            f.write(" ".join(cmd) + "\n")
        os.chmod(path, 0o755)