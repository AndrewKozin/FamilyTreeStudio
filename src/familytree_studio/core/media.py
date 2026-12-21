"""Media (photos) discovery and local cache.

MyHeritage stores media as remote URLs inside ``OBJE/FILE``:

    1 OBJE
    2 FORM jpg
    2 FILE https://sites-cf.mhcache.com/e/1/.../photo_A.jpg

Some exporters percent-encode the value and prepend a label
(``Website+Personal: https%3A%2F%2F...``), so :func:`decode_media_url` cleans it
up for downloading, while the GEDCOM text itself is never modified.
"""

from __future__ import annotations

import hashlib
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

__all__ = [
    "MediaItem",
    "PersonPhoto",
    "DownloadResult",
    "collect_media",
    "decode_media_url",
    "cache_path",
    "default_cache_dir",
    "local_media_dirs",
    "index_local_photos",
    "photo_id",
    "media_urls_for_person",
    "person_photos",
    "thumb_path",
    "download",
    "download_all",
    "is_remote",
]

_PHOTO_ID = re.compile(r"(\d{5,})")
_PHOTO_FILENAME = re.compile(r"^P?(\d{5,})[_\-. ]")
PHOTO_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}

_EXTENSIONS = {
    "jpg": ".jpg",
    "jpeg": ".jpg",
    "png": ".png",
    "gif": ".gif",
    "bmp": ".bmp",
    "webp": ".webp",
    "tif": ".tif",
    "tiff": ".tif",
    "pdf": ".pdf",
}
_USER_AGENT = "FamilyTreeStudio/0.2 (+local GEDCOM viewer)"


@dataclass(frozen=True, slots=True)
class MediaItem:
    owner_ref: str
    file_value: str
    form: str = ""
    title: str = ""

    @property
    def url(self) -> str:
        return decode_media_url(self.file_value)

    @property
    def remote(self) -> bool:
        return is_remote(self.url)


@dataclass(frozen=True, slots=True)
class PersonPhoto:
    """One ``OBJE`` of a person with the local file it resolved to, if any.

    ``path`` is ``None`` when the photo exists only as a remote URL (MyHeritage
    network is blocked) or when the local folder is not connected yet. Such an
    entry is still listed by the gallery as an offline placeholder.
    """

    owner_ref: str
    file_value: str
    title: str = ""
    form: str = ""
    path: Path | None = None

    @property
    def url(self) -> str:
        return decode_media_url(self.file_value)

    @property
    def remote(self) -> bool:
        return is_remote(self.url)

    @property
    def available(self) -> bool:
        return self.path is not None and self.path.is_file()

    @property
    def caption(self) -> str:
        """``TITL`` when present, otherwise the file name from ``FILE``."""
        if self.title.strip():
            return self.title.strip()
        path = urllib.parse.urlparse(self.url).path
        name = urllib.parse.unquote(path.rsplit("/", 1)[-1])
        return name or urllib.parse.unquote(self.file_value).strip()


@dataclass(frozen=True, slots=True)
class DownloadResult:
    item: MediaItem
    path: Path | None = None
    status: str = "skipped"  # downloaded | cached | skipped | failed
    detail: str = ""


def is_remote(url: str) -> bool:
    return url.lower().startswith(("http://", "https://"))


def default_cache_dir() -> Path:
    """``%LOCALAPPDATA%\\FamilyTreeStudio\\media`` (переопределяется ``FTS_MEDIA_CACHE``)."""
    override = os.environ.get("FTS_MEDIA_CACHE")
    if override:
        return Path(override)
    base = (
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("XDG_CACHE_HOME")
        or str(Path.home() / ".cache")
    )
    return Path(base) / "FamilyTreeStudio" / "media"


def media_urls_for_person(document, ref: str) -> list[str]:  # noqa: ANN001
    """All ``OBJE/FILE`` values of one person (already decoded)."""
    record = document.record(ref)
    if record is None:
        return []
    urls: list[str] = []
    for obj in document.subs(record, "OBJE"):
        file_line = document.sub(obj, "FILE")
        if file_line is None:
            continue
        url = decode_media_url(file_line.payload)
        if url:
            urls.append(url)
    return urls


def local_media_dirs() -> list[Path]:
    """Папки с фото из переменной окружения ``FTS_MEDIA_DIRS`` (через ``;``)."""
    raw = os.environ.get("FTS_MEDIA_DIRS", "")
    return [Path(part.strip()) for part in raw.split(";") if part.strip()]


def _object_photo_id(document, obj) -> str | None:  # noqa: ANN001
    rin = document.sub_value(obj, "_PHOTO_RIN")
    match = _PHOTO_ID.search(rin)
    if match:
        return match.group(1)

    file_line = document.sub(obj, "FILE")
    if file_line is None:
        return None
    url = decode_media_url(file_line.payload)
    basename = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
    match = _PHOTO_ID.match(basename)
    return match.group(1) if match else None


def photo_id(document, ref: str) -> str | None:  # noqa: ANN001
    """MyHeritage photo id первой фотографии: из ``_PHOTO_RIN`` или имени файла URL."""
    record = document.record(ref)
    if record is None:
        return None
    for obj in document.subs(record, "OBJE"):
        found = _object_photo_id(document, obj)
        if found:
            return found
    return None


def index_local_photos(dirs: list[Path | str] | None = None) -> dict[str, Path]:
    """Индекс ``photo_id -> путь`` по папкам с фото (имена вида ``P123456_800_1038.jpg``)."""
    index: dict[str, Path] = {}
    for directory in dirs or ():
        path = Path(directory)
        if not path.is_dir():
            continue
        for file in path.iterdir():
            if not file.is_file() or file.suffix.lower() not in PHOTO_SUFFIXES:
                continue
            match = _PHOTO_FILENAME.match(file.name)
            if match:
                index.setdefault(match.group(1), file)
    return index


def _media_item(document, ref: str, obj) -> MediaItem | None:  # noqa: ANN001
    """Build a :class:`MediaItem` for one ``OBJE`` (``None`` when it has no ``FILE``)."""
    file_line = document.sub(obj, "FILE")
    if file_line is None or not file_line.payload.strip():
        return None
    return MediaItem(
        owner_ref=ref,
        file_value=file_line.payload,
        form=document.sub_value(obj, "FORM"),
        title=document.sub_value(obj, "TITL"),
    )


def _resolve_photo(
    document,  # noqa: ANN001
    ref: str,
    obj,  # noqa: ANN001
    cache: Path,
    local_index: dict[str, Path],
) -> Path | None:
    """Cache → local path from ``FILE`` → photo folder matched by MyHeritage id."""
    item = _media_item(document, ref, obj)
    if item is not None:
        cached = cache_path(cache, item)
        if cached.is_file() and cached.stat().st_size > 0:
            return cached

        if not item.remote:
            local = Path(item.url)
            if local.is_file():
                return local

    photo_id_value = _object_photo_id(document, obj)
    if photo_id_value and photo_id_value in local_index:
        return local_index[photo_id_value]
    return None


def person_photos(
    document,  # noqa: ANN001
    ref: str,
    cache_dir: Path | str | None = None,
    local_index: dict[str, Path] | None = None,
) -> list[PersonPhoto]:
    """Every photo of one person, in GEDCOM order, resolved to a local file.

    Entries whose file is not available offline stay in the list with
    ``path=None`` so the gallery can show a placeholder instead of hiding it.
    """
    cache = Path(cache_dir) if cache_dir else default_cache_dir()
    record = document.record(ref)
    if record is None:
        return []

    if local_index is None:
        local_index = index_local_photos(local_media_dirs())

    photos: list[PersonPhoto] = []
    for obj in document.subs(record, "OBJE"):
        item = _media_item(document, ref, obj)
        photos.append(
            PersonPhoto(
                owner_ref=ref,
                file_value=item.file_value if item is not None else "",
                title=item.title if item is not None else document.sub_value(obj, "TITL"),
                form=item.form if item is not None else document.sub_value(obj, "FORM"),
                path=_resolve_photo(document, ref, obj, cache, local_index),
            )
        )
    return photos


def thumb_path(
    document,  # noqa: ANN001
    ref: str,
    cache_dir: Path | str | None = None,
    local_index: dict[str, Path] | None = None,
) -> Path | None:
    """Первое доступное фото персоны: кэш → локальный файл из GEDCOM → папка с фото."""
    cache = Path(cache_dir) if cache_dir else default_cache_dir()
    record = document.record(ref)
    if record is None:
        return None

    if local_index is None:
        local_index = index_local_photos(local_media_dirs())

    for obj in document.subs(record, "OBJE"):
        resolved = _resolve_photo(document, ref, obj, cache, local_index)
        if resolved is not None:
            return resolved

    return None


def decode_media_url(value: str) -> str:
    """Turn a MyHeritage-style ``FILE`` payload into a plain URL or path."""
    text = (value or "").strip()
    if not text:
        return ""
    if "%" in text:
        text = urllib.parse.unquote(text)
    lowered = text.lower()
    for marker in ("http://", "https://", "file://"):
        index = lowered.find(marker)
        if index > 0:
            return text[index:].strip()
    return text


def collect_media(document, only_persons: bool = True) -> list[MediaItem]:  # noqa: ANN001
    """Walk ``OBJE`` structures and return every referenced file."""
    items: list[MediaItem] = []
    for record_ref, record in document.records.items():
        if only_persons and record.payload != "INDI":
            continue
        for obj in document.subs(record, "OBJE"):
            file_line = document.sub(obj, "FILE")
            if file_line is None or not file_line.payload.strip():
                continue
            items.append(
                MediaItem(
                    owner_ref=record_ref,
                    file_value=file_line.payload.strip(),
                    form=document.sub_value(obj, "FORM"),
                    title=document.sub_value(obj, "TITL"),
                )
            )
    return items


def cache_path(cache_dir: Path | str, item: MediaItem) -> Path:
    """Stable file name: ``<sha1[:16]>`` plus a sensible extension."""
    digest = hashlib.sha1(item.url.encode("utf-8")).hexdigest()[:16]
    extension = _EXTENSIONS.get(item.form.strip().lower(), "")
    if not extension:
        suffix = Path(urllib.parse.urlparse(item.url).path).suffix
        extension = suffix if suffix and len(suffix) <= 6 else ".bin"
    return Path(cache_dir) / f"{digest}{extension}"


def _http_fetch(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": _USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - explicit http(s)
        return response.read()


def download(
    item: MediaItem,
    cache_dir: Path | str,
    timeout: float = 20.0,
    opener=None,  # noqa: ANN001 - injectable for tests
) -> DownloadResult:
    """Download one media file into the cache (idempotent)."""
    if not item.remote:
        local = Path(item.url)
        if local.is_file():
            return DownloadResult(item, local, "cached")
        return DownloadResult(item, None, "skipped", "не URL и файл не найден")

    target = cache_path(cache_dir, item)
    if target.is_file() and target.stat().st_size > 0:
        return DownloadResult(item, target, "cached")

    fetch = opener or _http_fetch
    try:
        payload = fetch(item.url, timeout)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        return DownloadResult(item, None, "failed", str(exc))
    if not payload:
        return DownloadResult(item, None, "failed", "пустой ответ")

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(target.suffix + ".part")
    temporary.write_bytes(payload)
    temporary.replace(target)
    return DownloadResult(item, target, "downloaded")


def download_all(
    document,  # noqa: ANN001
    cache_dir: Path | str,
    limit: int = 0,
    timeout: float = 20.0,
    opener=None,  # noqa: ANN001
) -> list[DownloadResult]:
    """Download every remote media item; ``limit=0`` means no limit."""
    results: list[DownloadResult] = []
    seen: set[str] = set()
    downloaded = 0
    for item in collect_media(document):
        if not item.remote or item.url in seen:
            continue
        seen.add(item.url)
        result = download(item, cache_dir, timeout=timeout, opener=opener)
        results.append(result)
        if result.status == "downloaded":
            downloaded += 1
            if limit and downloaded >= limit:
                break
    return results
