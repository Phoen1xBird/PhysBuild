import lzma
import stat
import zlib
from collections.abc import Callable
from dataclasses import dataclass
from typing import BinaryIO
from zipfile import BadZipFile, LargeZipFile, ZipFile, ZipInfo


@dataclass(frozen=True, slots=True)
class Inspection:
    success: bool
    code: str
    details: str


InspectionRule = Callable[[str, BinaryIO, int], Inspection]


def has_content(entry: ZipInfo) -> bool:
    mode = stat.S_IFMT(entry.external_attr >> 16) if entry.create_system == 3 else 0
    return not entry.is_dir() and entry.file_size > 0 and mode in {0, stat.S_IFREG}


def inspect(filename: str, file: BinaryIO, size_bytes: int) -> Inspection:
    if size_bytes == 0:
        return Inspection(False, "EMPTY_FILE", "Файл пуст")
    if not filename.lower().endswith(".zip"):
        return Inspection(True, "NON_EMPTY_FILE", "Файл содержит данные")

    try:
        with ZipFile(file) as archive:
            for entry in archive.infolist():
                if has_content(entry):
                    with archive.open(entry) as member:
                        if member.read(1):
                            return Inspection(True, "NON_EMPTY_ARCHIVE", "В ZIP есть непустой файл")
    except (
        BadZipFile,
        LargeZipFile,
        EOFError,
        NotImplementedError,
        RuntimeError,
        zlib.error,
        lzma.LZMAError,
    ):
        return Inspection(False, "INVALID_ZIP", "ZIP или файл внутри архива не удалось прочитать")
    except OSError as error:
        if error.errno is not None:
            raise
        return Inspection(False, "INVALID_ZIP", "ZIP или файл внутри архива не удалось прочитать")
    return Inspection(False, "EMPTY_ARCHIVE", "В ZIP нет непустых обычных файлов")

