"""Файловые операции (list/rename/delete/copy/archive/extract)."""
from __future__ import annotations

import os
import shutil
import zipfile


class FileManager:
    @staticmethod
    def list_dir(path: str, filter_text: str = "") -> list:
        flt = filter_text.strip().lower()
        try:
            items = []
            for name in os.listdir(path):
                if flt and flt not in name.lower():
                    continue
                full = os.path.join(path, name)
                try:
                    st = os.stat(full)
                except OSError:
                    continue
                is_dir = os.path.isdir(full)
                items.append((name, is_dir, full, st))
            items.sort(key=lambda x: (not x[1], x[0].lower()))
            return items
        except Exception as e:
            raise OSError(f"Ошибка чтения: {e}")

    @staticmethod
    def rename(path: str, new_name: str) -> str:
        new_path = os.path.join(os.path.dirname(path), new_name)
        os.rename(path, new_path)
        return new_path

    @staticmethod
    def delete(path: str):
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)

    @staticmethod
    def copy(src: str, dst_dir: str) -> str:
        dst = os.path.join(dst_dir, os.path.basename(src))
        shutil.copy2(src, dst)
        return dst

    @staticmethod
    def archive(path: str, dest_zip: str) -> str:
        if os.path.isdir(path):
            base = dest_zip[:-4] if dest_zip.endswith(".zip") else dest_zip
            return shutil.make_archive(base, "zip", path)
        with zipfile.ZipFile(dest_zip, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(path, os.path.basename(path))
        return dest_zip

    @staticmethod
    def extract(archive_path: str, dest_dir: str):
        with zipfile.ZipFile(archive_path) as z:
            z.extractall(dest_dir)