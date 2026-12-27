"""What the text checks stand on: loaders, tokens, embedder, MinHash, detectors (SPEC-06 4)."""

from __future__ import annotations

import json
import subprocess
import sys
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from surveyor.config import SurveyConfig
from surveyor.core.errors import ConfigError, ErrorCode, InputError
from surveyor.core.rng import child_generator
from surveyor.core.task import TaskSpec, TaskType
from surveyor.testing import documents, synth
from surveyor.text import minhash, pii, tokens
from surveyor.text.embed import Embedder, LsaEmbedder, make_embedder
from surveyor.text.loaders import load_corpus, read_lines, records_from_frame, strip_html
from surveyor.text.office import OfficeError, read_office

FINETUNE = TaskSpec(type=TaskType.FINETUNE)
RAG = TaskSpec(type=TaskType.RAG)
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def load(data: Any, task: TaskSpec = FINETUNE, **more: Any) -> Any:
    return load_corpus(data, task, SurveyConfig(**more.pop("config", {})), **more)


# --- loaders ------------------------------------------------------------------------------


@pytest.mark.req("R-06.2")
def test_a_list_of_texts_becomes_text_records() -> None:
    loaded = load(["first text", "second text"])
    assert [r.kind for r in loaded.corpus.records] == ["text", "text"]
    assert [r.index for r in loaded.corpus.records] == [0, 1]
    assert loaded.corpus.texts == ["first text", "second text"]
    assert list(loaded.frame["kind"]) == ["text", "text"] and len(loaded.frame) == 2


@pytest.mark.req("R-06.2")
@pytest.mark.parametrize(
    ("asked", "answered"),
    [("prompt", "response"), ("instruction", "output"), ("question", "answer")],
)
def test_pairs_are_found_under_their_usual_names(asked: str, answered: str) -> None:
    frame = pd.DataFrame(
        {asked: ["Why?", "How?"], answered: ["Because.", "Like this."], "tag": [1, 2]}
    )
    record = load(frame).corpus.records[0]
    assert (record.kind, record.prompt, record.response) == ("pair", "Why?", "Because.")
    assert record.text == "Why?\n\nBecause." and record.answer == "Because."
    assert record.metadata == {"tag": 1}


@pytest.mark.req("R-06.2")
def test_named_fields_win_over_the_usual_names() -> None:
    frame = pd.DataFrame({"q": ["Why?"], "a": ["Because."], "text": ["other"]})
    task = TaskSpec(type=TaskType.FINETUNE, prompt="q", response="a")
    assert load(frame, task).corpus.records[0].kind == "pair"
    assert load(frame, TaskSpec(type=TaskType.FINETUNE, text=["a"])).corpus.texts == ["Because."]


@pytest.mark.req("R-06.2")
def test_chats_keep_their_messages() -> None:
    chat = [{"role": "user", "content": "Hello"}, {"role": "assistant", "content": "Good day."}]
    record = load([{"messages": chat}]).corpus.records[0]
    assert record.kind == "chat" and record.messages == tuple(chat)
    assert record.text == "user: Hello\nassistant: Good day." and record.answer == "Good day."


@pytest.mark.req("R-06.2")
def test_a_file_of_records_is_read(tmp_path: Path) -> None:
    rows = [{"prompt": f"Question {i}?", "response": f"Answer {i}."} for i in range(3)]
    (tmp_path / "pairs.jsonl").write_text("\n".join(json.dumps(row) for row in rows))
    pd.DataFrame(rows).to_csv(tmp_path / "pairs.csv", index=False)
    for name in ("pairs.jsonl", "pairs.csv"):
        loaded = load(tmp_path / name)
        assert loaded.corpus.kind_counts() == {"pair": 3}
        assert loaded.corpus.files is None and loaded.info.source_ref.endswith(name)


@pytest.mark.req("R-06.2")
def test_a_frame_without_text_says_what_it_looked_for() -> None:
    with pytest.raises(InputError) as caught:
        load(pd.DataFrame({"a": [1], "b": [2]}))
    assert caught.value.code is ErrorCode.COLUMN_NOT_FOUND
    assert "prompt" in str(caught.value.hint) and "text" in str(caught.value.hint)


@pytest.mark.req("R-06.2")
def test_an_empty_source_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(InputError):
        load([])
    with pytest.raises(InputError):
        load(tmp_path, RAG)  # a folder without files
    with pytest.raises(InputError) as caught:
        load(tmp_path / "missing", RAG)
    assert caught.value.code is ErrorCode.INPUT_NOT_FOUND


def make_folder(root: Path) -> None:
    (root / "sub").mkdir()
    (root / "plain.txt").write_text("A plain text file about parcels.")
    (root / "sub" / "guide.md").write_text("# Delivery guide\n\nHow a courier brings a parcel.")
    (root / "page.html").write_text(
        "<html><head><title>Refunds</title><style>p{color:red}</style>"
        "<script>var hidden = 1;</script></head><body><p>How a refund &amp; a credit work.</p>"
        "</body></html>"
    )
    documents.write_docx(
        root / "memo.docx",
        ["First paragraph of the memo.", "Second paragraph."],
        table=[["item", "price"], ["bolt", "two"]],
        title="The memo",
        modified="2026-03-01T10:00:00Z",
    )
    documents.write_pptx(
        root / "deck.pptx", ["Opening slide", "", "Closing slide"], notes={0: "Say this slowly."}
    )
    documents.write_xlsx(
        root / "book.xlsx", {"Prices": [["item", "price"], ["bolt", 1.5]], "Empty": []}
    )
    (root / "job.py").write_text("def main():\n    return 1\n")
    (root / "settings.yaml").write_text("name: demo\nretries: 3\n")
    cells = [
        {"cell_type": "markdown", "source": ["# Notebook title\n", "Some notes."]},
        {"cell_type": "code", "source": "print('hello')", "outputs": [{"text": "SECRET OUTPUT"}]},
    ]
    (root / "work.ipynb").write_text(json.dumps({"cells": cells}))
    (root / "old.doc").write_bytes(OLE + b"\0" * 64)
    (root / "locked.docx").write_bytes(OLE + b"\0" * 64)
    (root / "broken.xlsx").write_bytes(b"PK\x03\x04 this is not a zip file")
    (root / "photo.png").write_bytes(b"\x89PNG\r\n\x1a\n" + b"\0" * 32)
    (root / "thing.xyz").write_text("what is this")
    (root / "binary.txt").write_bytes(b"abc\0\0\0def")
    (root / ".hidden.txt").write_text("not counted")


@pytest.mark.req("R-06.2")
def test_a_folder_is_read_file_by_file(tmp_path: Path) -> None:
    make_folder(tmp_path)
    loaded = load(tmp_path, RAG)
    by_name = {r.source: r for r in loaded.corpus.records}
    names = ["plain.txt", "sub/guide.md", "page.html", "memo.docx", "deck.pptx", "book.xlsx"]
    assert sorted(by_name) == sorted([*names, "job.py", "settings.yaml", "work.ipynb"])
    assert all(r.kind == "document" for r in by_name.values())
    assert [r.index for r in loaded.corpus.records] == list(range(9))

    assert by_name["sub/guide.md"].metadata["title"] == "Delivery guide"
    page = by_name["page.html"]
    assert page.text == "How a refund & a credit work." and page.html
    assert page.metadata["title"] == "Refunds"

    memo = by_name["memo.docx"]
    assert memo.text.splitlines() == [
        "First paragraph of the memo.",
        "Second paragraph.",
        "item\tprice",
        "bolt\ttwo",
    ]
    assert memo.metadata["title"] == "The memo"
    assert memo.metadata["modified"].startswith("2026-03-01")

    deck = by_name["deck.pptx"]
    assert deck.pages == ("Opening slide\nSay this slowly.", "", "Closing slide")
    book = by_name["book.xlsx"]
    assert book.pages == ("Prices\nitem\tprice\nbolt\t1.5", "") and book.form != "plain"
    assert by_name["job.py"].form != "plain" and by_name["settings.yaml"].form != "plain"
    assert by_name["deck.pptx"].form != "plain" and by_name["memo.docx"].form == "plain"
    notebook = by_name["work.ipynb"].text
    assert "Some notes." in notebook and "print('hello')" in notebook
    assert "SECRET OUTPUT" not in notebook

    counts = loaded.corpus.files
    assert counts is not None and (counts.found, counts.read) == (15, 9)
    assert counts.not_read == {
        "legacy_office": 1,
        "protected": 1,
        "damaged": 2,
        "image": 1,
        "unknown_type": 1,
    }
    assert counts.unread_share == pytest.approx(6 / 15)
    assert {"kind", "source", "title", "modified", "type"} <= set(loaded.frame.columns)


@pytest.mark.req("R-06.2")
def test_the_list_of_extensions_can_be_changed(tmp_path: Path) -> None:
    make_folder(tmp_path)
    only = load(tmp_path, RAG, config={"genai": {"extensions": [".md", ".txt"]}})
    assert sorted(r.source for r in only.corpus.records) == ["plain.txt", "sub/guide.md"]
    more = load(tmp_path, RAG, config={"genai": {"extra_text_extensions": [".xyz"]}})
    assert "thing.xyz" in {r.source for r in more.corpus.records}


@pytest.mark.req("R-06.2")
def test_one_document_is_a_corpus_of_one(tmp_path: Path) -> None:
    documents.write_docx(tmp_path / "memo.docx", ["Only paragraph."])
    loaded = load(tmp_path / "memo.docx", RAG)
    assert loaded.corpus.texts == ["Only paragraph."]


@pytest.mark.req("R-06.2")
@pytest.mark.skipif(find_spec("pypdf") is None, reason="needs the extra genai")
def test_a_pdf_gives_its_pages(tmp_path: Path) -> None:
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(3):
        writer.add_blank_page(width=200, height=200)
    writer.add_metadata({"/Title": "Scanned report", "/ModDate": "D:20240105120000"})
    with (tmp_path / "scan.pdf").open("wb") as handle:
        writer.write(handle)
    record = load(tmp_path, RAG).corpus.records[0]
    assert record.pages == ("", "", "")
    assert record.metadata["title"] == "Scanned report"
    assert record.metadata["modified"].startswith("2024-01-05")


@pytest.mark.req("R-06.2")
def test_a_pdf_without_the_reader_is_counted_and_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "a.pdf").write_bytes(b"%PDF-1.4")
    (tmp_path / "b.txt").write_text("Some text.")
    monkeypatch.setattr("surveyor.text.loaders.find_spec", lambda name: None)
    counts = load(tmp_path, RAG).corpus.files
    assert counts is not None and counts.not_read == {"missing_extra": 1}


@pytest.mark.req("R-06.2")
def test_office_files_are_read_without_running_anything(tmp_path: Path) -> None:
    path = documents.write_xlsx(tmp_path / "big.xlsx", {"S": [[i, i + 1] for i in range(100)]})
    cut = read_office(path, max_cells=50)
    assert cut.cut and len(cut.pages[0].splitlines()) <= 27
    with pytest.raises(OfficeError) as caught:
        read_office(path, max_unpacked_mb=0)
    assert caught.value.reason == "too_large"
    evil = tmp_path / "evil.docx"
    import zipfile

    with zipfile.ZipFile(evil, "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<?xml version="1.0"?><!DOCTYPE d [<!ENTITY x "boom">]><d>&x;</d>',
        )
    with pytest.raises(OfficeError) as caught:
        read_office(evil)
    assert caught.value.reason == "damaged"


@pytest.mark.req("R-06.2")
def test_html_is_reduced_to_its_text() -> None:
    page = "<title>A page</title><p>One<br>two</p><script>x()</script><div>three &lt; four</div>"
    assert strip_html(page) == ("One\ntwo\nthree < four", "A page")


@pytest.mark.req("R-06.2")
def test_questions_come_from_a_list_or_a_file(tmp_path: Path) -> None:
    (tmp_path / "q.txt").write_text("first question\n\n  second question  \n")
    (tmp_path / "q.json").write_text('["a", "b"]')
    assert read_lines(tmp_path / "q.txt", "queries") == ["first question", "second question"]
    assert read_lines(tmp_path / "q.json", "queries") == ["a", "b"]
    assert read_lines(["x", " "], "queries") == ["x"]
    assert read_lines(None, "queries") == []
    with pytest.raises(InputError):
        read_lines(tmp_path / "none.txt", "queries")
    loaded = load(["some text"], queries=["q"], topics=tmp_path / "q.txt", eval_data=["held out"])
    assert loaded.corpus.queries == ["q"] and len(loaded.corpus.topics) == 2
    assert [r.text for r in loaded.corpus.eval_records or []] == ["held out"]


# --- tokens -------------------------------------------------------------------------------


@pytest.mark.req("R-06.2")
def test_tokens_are_estimated_without_a_vocabulary(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tokens, "encoding_is_local", lambda: False)
    counted, method = tokens.count_tokens(["one two three four five six seven eight nine ten", ""])
    assert method == tokens.ESTIMATE
    assert counted.tolist() == [13, 0]  # ten words at 1.3 tokens a word
    assert tokens.estimate("x" * 400) == 100  # one long word: a token for every 4 characters


@pytest.mark.req("R-06.1")
def test_tiktoken_is_used_only_when_its_vocabulary_is_on_the_machine(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TIKTOKEN_CACHE_DIR", str(tmp_path))
    assert not tokens.encoding_is_local()


# --- embedder -----------------------------------------------------------------------------


@pytest.mark.req("R-06.3")
def test_the_lsa_embedder_gives_unit_rows_and_is_repeatable() -> None:
    corpus = synth.make_corpus(300, topics=3, seed=1)
    texts = list(corpus["response"])
    first, second = LsaEmbedder(seed=0), LsaEmbedder(seed=0)
    first.fit(texts)
    second.fit(texts)
    points = first.embed(texts)
    assert isinstance(first, Embedder) and first.name == "lsa"
    assert points.shape[0] == 300 and points.shape[1] <= 256
    assert np.allclose(np.linalg.norm(points, axis=1), 1.0)
    assert np.array_equal(points, second.embed(texts))
    # Records of one topic sit closer together than records of two topics.
    topic = corpus["topic"].to_numpy()
    sims = points @ points.T
    same = topic[:, None] == topic[None, :]
    assert sims[same].mean() > sims[~same].mean() + 0.1


@pytest.mark.req("R-06.3")
def test_the_embedder_survives_a_handful_of_texts() -> None:
    for texts in (["one"], ["same words", "same words"], ["", ""], ["alpha beta", "gamma delta"]):
        embedder = LsaEmbedder()
        embedder.fit(texts)
        assert embedder.embed(texts).shape[0] == len(texts)


@pytest.mark.req("R-06.3")
def test_words_the_corpus_never_uses_count_against_a_question() -> None:
    embedder = LsaEmbedder()
    embedder.fit(list(synth.make_corpus(200, topics=2, seed=1)["response"]))
    known, mixed, unknown = embedder.known_share(
        ["the invoice and the refund", "the invoice and the zeppelin", "zeppelin xylophone"]
    )
    assert known == pytest.approx(1.0) and unknown == 0.0
    assert 0.2 < mixed < 0.9


@pytest.mark.req("R-06.3")
def test_embedders_are_chosen_by_name(monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(make_embedder("lsa", 0), LsaEmbedder)
    with pytest.raises(ConfigError):
        make_embedder("word2vec", 0)
    monkeypatch.setattr("surveyor.text.embed.find_spec", lambda name: None)
    with pytest.raises(ConfigError) as caught:
        make_embedder("sentence-transformers:all-MiniLM-L6-v2", 0)
    assert caught.value.code is ErrorCode.MISSING_EXTRA


# --- MinHash ------------------------------------------------------------------------------

BASE = (
    "The quick brown fox jumps over the lazy dog and then runs across the wide green field "
    "until it reaches the old stone wall near the river where the tall reeds grow in summer "
    "and the herons stand quite still in the shallow water waiting for a careless fish"
)


@pytest.mark.req("R-06.4")
def test_near_copies_agree_and_strangers_do_not() -> None:
    near = BASE.replace("lazy dog", "sleepy cat")
    other = " ".join(reversed(BASE.split()))
    sig, empty = minhash.signatures(
        [BASE, near, other, "  ", BASE.upper() + "!"], child_generator(0, "t")
    )
    assert empty.tolist() == [False, False, False, True, False]
    assert minhash.agreement(sig[0], sig[1]) > 0.7
    assert minhash.agreement(sig[0], sig[2]) < 0.1
    assert minhash.agreement(sig[0], sig[4]) == 1.0  # case and punctuation don't count
    clusters = minhash.cluster(sig, empty, 0.7)
    assert clusters.label[0] == clusters.label[1] == clusters.label[4] != clusters.label[2]
    assert clusters.extra.tolist() == [False, True, False, False, True]
    assert list(clusters.groups().values()) == [[0, 1, 4]]
    found = minhash.matches(sig[:1], empty[:1], sig, empty, 0.7)
    assert found.tolist() == [True, True, False, False, True]


@pytest.mark.req("R-06.4")
def test_a_short_text_is_compared_as_a_whole() -> None:
    sig, empty = minhash.signatures(["Yes.", "yes", "No."], child_generator(0, "t"))
    assert not empty.any()
    assert minhash.agreement(sig[0], sig[1]) == 1.0 and minhash.agreement(sig[0], sig[2]) == 0.0


@pytest.mark.req("R-06.4")
def test_minhash_is_the_same_in_another_process() -> None:
    """Python salts ``hash()`` of text anew in each process. The signatures must not use it."""
    code = (
        "import sys, hashlib\n"
        "from surveyor.core.rng import child_generator\n"
        "from surveyor.text import minhash\n"
        "sig, _ = minhash.signatures([sys.argv[1]], child_generator(0, 't'))\n"
        "print(hashlib.sha256(sig.tobytes()).hexdigest())\n"
    )
    digests = set()
    for salt in ("1", "2"):
        done = subprocess.run(
            [sys.executable, "-c", code, BASE],
            capture_output=True,
            text=True,
            check=True,
            env={"PYTHONHASHSEED": salt, "PYTHONPATH": str(Path(__file__).parents[2] / "src")},
        )
        digests.add(done.stdout.strip())
    assert len(digests) == 1 and len(digests.pop()) == 64


# --- personal data and secrets ------------------------------------------------------------


@pytest.mark.req("R-06.4")
@pytest.mark.parametrize("kind", synth.PII_TYPES)
def test_each_detector_finds_what_was_planted(kind: str) -> None:
    rng = child_generator(3, "pii")
    found = 0
    for _ in range(200):
        value = synth.fake_pii(kind, rng)
        text = f"The first note of the day. Please see {value} for the rest. Thank you."
        kinds = [finding.kind for finding in pii.find(text)]
        found += kinds == [kind]
    assert found >= 190  # 95%


@pytest.mark.req("R-06.4")
def test_a_clean_corpus_raises_few_false_alarms() -> None:
    corpus = synth.make_corpus(10_000, topics=10, seed=5, sentences=6)
    flagged = sum(any(True for _ in pii.find(text)) for text in corpus["response"])
    assert flagged / len(corpus) < 0.005


@pytest.mark.req("R-06.4")
@pytest.mark.parametrize(
    "text",
    [
        "Version 1.2.3.4 of the tool was released at 12:30:45 on 2024-05-06.",
        "Order 1234567890123456 was shipped.",  # 16 digits that fail the check digit
        "The card 4111 1111 1111 1112 is a typo.",
        "See src/surveyor/checks/quality/a_very_long_module_name_for_a_check.py for details.",
        "commit 3f2a9c4b5d6e7f8091a2b3c4d5e6f708192a3b4c fixes it",
        "The reference 000-12-3456 and 666-12-3456 are not valid numbers.",
        "Call extension 12345 or room 555-0100.",
        "GB00ABCD12345678901234 is not an account: its check digits are wrong.",
    ],
)
def test_lookalikes_are_not_counted(text: str) -> None:
    assert [finding.kind for finding in pii.find(text)] == []


@pytest.mark.req("R-06.5")
def test_a_masked_finding_shows_its_shape_and_not_its_content() -> None:
    assert pii.mask("jane.doe@example.com") == "j**e.d*e@e*****e.c*m"
    masked = pii.mask("4539 1488 0343 6467")
    assert masked.startswith("4") and masked.endswith("7") and masked.count("*") >= 15
    assert pii.mask("abc") == "***"
    ip = pii.mask("203.0.113.47")
    assert ip.endswith("47") and "203" not in ip and "113" not in ip


@pytest.mark.req("R-06.4")
def test_a_key_without_a_digit_is_found_in_text_without_digits() -> None:
    """A fifth of a percent of all texts are skipped as holding nothing to find. A key made of
    capitals only, in a text with no digit, must not be one of them."""
    for key in ("AKIA" + "QWERTYUIOPASDFGH", "ghp_" + "abcdefghijklmnopqrstuvwxyzABCDEFGHIJ"):
        found = [f.kind for f in pii.find(f"The pipeline used {key} for the nightly run.")]
        assert found == ["secret_key"], key
    assert list(pii.find("Ask Sandra about the taxi to the museum.")) == []


@pytest.mark.req("R-06.2")
def test_a_passage_next_to_the_instruction_is_part_of_the_prompt() -> None:
    frame = pd.DataFrame(
        {
            "instruction": ["Summarise the passage.", "Summarise the passage.", "Name a colour."],
            "context": ["The harbour opened in 1890.", "The mill closed in 1950.", None],
            "response": ["It opened in 1890.", "It closed in 1950.", "Blue."],
            "category": ["a", "a", "b"],
        }
    )
    records = records_from_frame(frame, FINETUNE)
    assert records[0].prompt == "Summarise the passage.\n\nThe harbour opened in 1890."
    assert records[2].prompt == "Name a colour." and records[0].metadata == {"category": "a"}
    assert records[0].prompt != records[1].prompt  # two tasks, not one prompt with two answers
    by_name = TaskSpec(type=TaskType.FINETUNE, prompt="instruction", response="response")
    named = records_from_frame(frame, by_name)
    assert named[0].prompt == "Summarise the passage." and "context" in named[0].metadata
