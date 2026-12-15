"""The document build must not depend on the zlib build of the Python running it.

Deflate output varies across zlib implementations, so committed documents
rebuilt on another machine (or CI) hashed differently despite identical
content. Entries are stored uncompressed; these tests pin that down without
needing pandoc.
"""

import json
import zipfile

from tabco.build_documents import _normalize_zip, build_xlsx


def _spec(tmp_path):
    src = tmp_path / "hoja.xlsx.json"
    src.write_text(json.dumps({"sheets": [{"name": "Datos", "rows": [["a", "b"], [1, 2]]}]}), encoding="utf-8")
    return src


def test_zip_entries_are_stored_with_fixed_metadata(tmp_path):
    dst = tmp_path / "hoja.xlsx"
    build_xlsx(_spec(tmp_path), dst)
    with zipfile.ZipFile(dst) as z:
        infos = z.infolist()
        assert infos[0].filename == "[Content_Types].xml"
        assert [i.filename for i in infos[1:]] == sorted(i.filename for i in infos[1:])
        for i in infos:
            assert i.compress_type == zipfile.ZIP_STORED, i.filename
            assert i.date_time == (2020, 1, 1, 0, 0, 0), i.filename


def test_build_is_byte_identical_across_runs(tmp_path):
    a, b = tmp_path / "a.xlsx", tmp_path / "b.xlsx"
    src = _spec(tmp_path)
    build_xlsx(src, a)
    build_xlsx(src, b)
    assert a.read_bytes() == b.read_bytes()


def test_normalize_is_idempotent(tmp_path):
    dst = tmp_path / "hoja.xlsx"
    build_xlsx(_spec(tmp_path), dst)
    first = dst.read_bytes()
    _normalize_zip(dst)
    assert dst.read_bytes() == first
