"""Getting data into a DataFrame: files (SPEC-01 4.1) and other sources (SPEC-09 4.5)."""

from surveyor.io.files import SUPPORTED, FileData, load, read, unique_names
from surveyor.io.sources import DataSource, LoadedData, SourceInfo, TableInfo, resolve

__all__ = [
    "SUPPORTED",
    "DataSource",
    "FileData",
    "LoadedData",
    "SourceInfo",
    "TableInfo",
    "load",
    "read",
    "resolve",
    "unique_names",
]
