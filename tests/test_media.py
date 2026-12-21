"""Media cache tests: URL decoding, cache naming, downloading with a stub opener.

No network access is used: ``download`` accepts an injectable ``opener``.
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from familytree_studio.core.document import GedcomDocument  # noqa: E402
from familytree_studio.core.media import (  # noqa: E402
    MediaItem,
    cache_path,
    decode_media_url,
    download,
    index_local_photos,
    is_remote,
    local_media_dirs,
    person_photos,
    thumb_path,
)

MYHERITAGE_URL = (
    "https://sites-cf.mhcache.com/e/1/az1zaXRlc192MSZzPWJkMmMwMTQ5NWZlMzRjYTM1NDNkZjI4N2E0ZGMw"
    "MDYzYzc0NDMyNDUyYzYzNzcxOTc5MDMzOTdhY2QxMGE0NGEmZT0xNzM2Njc5NjAw/006/664/5911/photo_A.jpg"
)


class UrlTests(unittest.TestCase):
    def test_plain_url(self) -> None:
        self.assertEqual(decode_media_url(MYHERITAGE_URL), MYHERITAGE_URL)
        self.assertTrue(is_remote(MYHERITAGE_URL))

    def test_percent_encoded_with_label(self) -> None:
        value = "Website+Personal: https%3A%2F%2Fexample.com%2Fprofile%2F12345"
        self.assertEqual(decode_media_url(value), "https://example.com/profile/12345")

    def test_plain_path_is_not_remote(self) -> None:
        path = r"C:\Photos\grandpa.jpg"
        self.assertEqual(decode_media_url(path), path)
        self.assertFalse(is_remote(path))

    def test_empty(self) -> None:
        self.assertEqual(decode_media_url(""), "")
        self.assertFalse(is_remote(""))


class CachePathTests(unittest.TestCase):
    def test_extension_from_form(self) -> None:
        item = MediaItem("@I1@", MYHERITAGE_URL, form="JPG")
        path = cache_path(Path("cache"), item)
        self.assertEqual(path.suffix, ".jpg")
        self.assertEqual(len(path.stem), 16)

    def test_extension_from_url_when_form_missing(self) -> None:
        item = MediaItem("@I1@", "https://example.com/a/b/photo.png")
        self.assertEqual(cache_path(Path("cache"), item).suffix, ".png")

    def test_stable_between_calls(self) -> None:
        first = cache_path("cache", MediaItem("@I1@", MYHERITAGE_URL, "jpg"))
        second = cache_path("cache", MediaItem("@I2@", MYHERITAGE_URL, "jpg"))
        self.assertEqual(first.name, second.name)


class LocalIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="fts-local-"))

    def tearDown(self) -> None:
        for path in sorted(self.tmp.rglob("*"), reverse=True):
            path.unlink() if path.is_file() else path.rmdir()
        self.tmp.rmdir()

    def test_index_maps_photo_ids(self) -> None:
        (self.tmp / "P123456_800_1038.jpg").write_bytes(b"x")
        (self.tmp / "100044_960_1280.jpg").write_bytes(b"x")
        (self.tmp / "P100086_AUX_256_256.jpg").write_bytes(b"x")
        (self.tmp / "notes.txt").write_text("ignore me", encoding="utf-8")

        index = index_local_photos([self.tmp])

        self.assertEqual(set(index), {"123456", "100044", "100086"})
        self.assertEqual(index["123456"].name, "P123456_800_1038.jpg")
        self.assertEqual(index["100044"].suffix, ".jpg")

    def test_missing_folder_is_ignored(self) -> None:
        self.assertEqual(index_local_photos([self.tmp / "nope"]), {})

    def test_local_media_dirs_from_env(self) -> None:
        first = str(self.tmp)
        second = str(self.tmp / "sub")
        os.environ["FTS_MEDIA_DIRS"] = f"{first};{second}"
        try:
            self.assertEqual(local_media_dirs(), [Path(first), Path(second)])
        finally:
            os.environ.pop("FTS_MEDIA_DIRS", None)


class DownloadTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="fts-media-"))
        self.item = MediaItem("@I1@", MYHERITAGE_URL, form="jpg")

    def tearDown(self) -> None:
        for path in sorted(self.tmp.rglob("*"), reverse=True):
            if path.is_file():
                path.unlink()
            else:
                path.rmdir()
        self.tmp.rmdir()

    def test_download_then_cached(self) -> None:
        calls = []

        def opener(url: str, timeout: float) -> bytes:
            calls.append((url, timeout))
            return b"\xff\xd8\xff\xe0fake-jpeg"

        first = download(self.item, self.tmp, opener=opener)
        self.assertEqual(first.status, "downloaded")
        self.assertTrue(first.path.is_file())
        self.assertEqual(first.path.read_bytes()[:2], b"\xff\xd8")

        second = download(self.item, self.tmp, opener=opener)
        self.assertEqual(second.status, "cached")
        self.assertEqual(len(calls), 1)

    def test_failure_is_reported(self) -> None:
        def opener(url: str, timeout: float) -> bytes:
            raise OSError("network down")

        result = download(self.item, self.tmp, opener=opener)
        self.assertEqual(result.status, "failed")
        self.assertIsNone(result.path)
        self.assertIn("network down", result.detail)

    def test_empty_response_is_failure(self) -> None:
        result = download(self.item, self.tmp, opener=lambda url, timeout: b"")
        self.assertEqual(result.status, "failed")

    def test_local_missing_file_is_skipped(self) -> None:
        item = MediaItem("@I2@", str(self.tmp / "nope.jpg"), form="jpg")
        result = download(item, self.tmp, opener=lambda url, timeout: b"x")
        self.assertEqual(result.status, "skipped")


PHOTOS_GEDCOM = """0 HEAD
1 CHAR UTF-8
0 @I1@ INDI
1 NAME Иван /Тестов/
1 OBJE
2 FORM jpg
2 FILE https://example.com/media/photo_A.jpg
2 _PHOTO_RIN MH:P123456
1 OBJE
2 FORM png
2 FILE {local}
2 TITL Свадьба
1 OBJE
2 FORM jpg
2 FILE https://example.com/media/photo_C.jpg
0 TRLR
"""


class PersonPhotosTests(unittest.TestCase):
    """`person_photos` lists every OBJE and resolves local files (no network)."""

    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="fts-photos-"))
        self.cache = self.tmp / "cache"
        self.cache.mkdir()
        self.folder = self.tmp / "folder"
        self.folder.mkdir()
        self.local_file = self.tmp / "direct.png"
        self.local_file.write_bytes(b"\x89PNG\r\n\x1a\nfake")
        self.doc = GedcomDocument.from_text(PHOTOS_GEDCOM.format(local=self.local_file))
        self.index = index_local_photos([self.folder])

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_lists_every_object_in_gedcom_order(self) -> None:
        photos = person_photos(self.doc, "@I1@", self.cache, self.index)

        self.assertEqual(len(photos), 3)
        self.assertEqual(photos[0].caption, "photo_A.jpg")
        self.assertEqual(photos[1].caption, "Свадьба")
        self.assertEqual(photos[2].caption, "photo_C.jpg")

        self.assertIsNone(photos[0].path)
        self.assertTrue(photos[0].remote)
        self.assertFalse(photos[0].available)
        self.assertEqual(photos[1].path, self.local_file)
        self.assertTrue(photos[1].available)

    def test_folder_photo_resolved_by_myheritage_id(self) -> None:
        folder_file = self.folder / "P123456_800_1038.jpg"
        folder_file.write_bytes(b"jpeg")
        index = index_local_photos([self.folder])

        photos = person_photos(self.doc, "@I1@", self.cache, index)

        self.assertEqual(photos[0].path, folder_file)
        self.assertTrue(photos[0].available)
        self.assertTrue(photos[0].remote)
        self.assertIsNone(photos[2].path)

    def test_download_cache_wins_over_photo_folder(self) -> None:
        folder_file = self.folder / "P123456_800_1038.jpg"
        folder_file.write_bytes(b"jpeg")
        index = index_local_photos([self.folder])
        item = MediaItem("@I1@", "https://example.com/media/photo_A.jpg", form="jpg")
        cached = cache_path(self.cache, item)
        cached.write_bytes(b"jpeg-from-cache")

        photos = person_photos(self.doc, "@I1@", self.cache, index)

        self.assertEqual(photos[0].path, cached)
        self.assertTrue(photos[0].available)

    def test_person_without_media_is_empty(self) -> None:
        self.assertEqual(person_photos(self.doc, "@I2@", self.cache, self.index), [])
        self.assertEqual(person_photos(self.doc, "@I404@", self.cache, self.index), [])

    def test_thumb_path_matches_first_resolved_photo(self) -> None:
        folder_file = self.folder / "P123456_800_1038.jpg"
        folder_file.write_bytes(b"jpeg")
        index = index_local_photos([self.folder])

        photos = person_photos(self.doc, "@I1@", self.cache, index)

        self.assertEqual(thumb_path(self.doc, "@I1@", self.cache, index), photos[0].path)


if __name__ == "__main__":
    unittest.main()
