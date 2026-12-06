"""The board opens a document by sha from the main store or from a corpus's own root (the council store on the second
disks, support/docstore/landing.py CORPUS_ROOTS)."""
import hashlib
import os

from products.board import document
from support.docstore import landing


def test_the_board_opens_a_council_document_from_its_root(tmp_path, monkeypatch):
    main, council = tmp_path / "main", tmp_path / "councils"
    main.mkdir()
    council.mkdir()
    monkeypatch.delenv("QV4_DOCS", raising=False)
    monkeypatch.setattr(landing, "ROOT", str(main))
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {"council-meetings": (str(council),)})
    data = b"%PDF council"
    sha = hashlib.sha256(data).hexdigest()
    p = landing.path_for(sha, str(council))
    os.makedirs(os.path.dirname(p))
    with open(p, "wb") as f:
        f.write(data)
    assert document.path_in_store(sha) == os.path.realpath(p)
    assert document.path_in_store(sha, str(main)) == ""           # a named store is that store alone
    assert document.path_in_store("0" * 64) == ""
