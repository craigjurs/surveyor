"""The nine text checks on corpora with planted flaws (SPEC-06 4.5 and section 7)."""

from __future__ import annotations

import json
import re
import socket
import time
from importlib.util import find_spec
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

import surveyor
from surveyor.checks.text.diversity import merge_cells, topic_count
from surveyor.checks.text.finetune_format import chat_problems
from surveyor.checks.text.length import chunks
from surveyor.checks.text.validity import mixed_scripts
from surveyor.cli.main import app
from surveyor.core.errors import ConfigError, InputError
from surveyor.core.rng import child_generator
from surveyor.core.scoring import Verdict
from surveyor.core.severity import Severity
from surveyor.report.models import Report
from surveyor.testing import documents, synth
from tests.conftest import cli_runner

TEXT_CHECKS = {
    "text.validity",
    "text.length",
    "text.duplicates",
    "text.pii",
    "text.finetune_format",
    "text.rag_corpus",
    "text.contamination",
    "coverage.text_diversity",
    "coverage.text_queries",
}


def written(report: Report) -> str:
    """Everything a report puts on disk."""
    return report.to_json("r.json").read_text() + report.to_html("r.html").read_text()


def check(report: Report, check_id: str) -> Any:
    return next(r for r in report.results if r.check_id == check_id)


@pytest.fixture(scope="module")
def pairs() -> pd.DataFrame:
    return synth.make_corpus(600, topics=6, seed=1)


@pytest.fixture(scope="module")
def clean(pairs: pd.DataFrame) -> Report:
    return surveyor.survey(pairs, task="finetune")


# --- the survey as a whole ----------------------------------------------------------------


@pytest.mark.req("R-06.4")
def test_a_clean_corpus_is_ready(clean: Report) -> None:
    assert clean.overall.verdict is Verdict.GO
    scored = {r.check_id for r in clean.results if r.score is not None}
    assert scored == TEXT_CHECKS - {
        "text.rag_corpus",
        "text.contamination",
        "coverage.text_queries",
    }
    assert all(r.severity is Severity.PASS for r in clean.results if r.score is not None)
    assert clean.category_scores["text"].weight == pytest.approx(0.7)


@pytest.mark.req("R-06.4")
def test_table_checks_stay_out_of_a_text_survey(clean: Report) -> None:
    for result in clean.results:
        if result.check_id not in TEXT_CHECKS:
            assert result.severity is Severity.SKIPPED, result.check_id
    assert "rows of a table" in check(clean, "quality.duplicates").summary
    assert check(clean, "text.rag_corpus").summary.endswith("task 'finetune'")
    assert "eval_data" in check(clean, "text.contamination").summary
    assert "queries" in check(clean, "coverage.text_queries").summary


@pytest.mark.req("R-06.4")
def test_the_report_describes_the_corpus(clean: Report, pairs: pd.DataFrame) -> None:
    stats = clean.dataset.text_stats
    assert stats is not None and clean.schema_version == "1.6"
    assert (stats.n_records, stats.kinds, stats.embedder) == (600, {"pair": 600}, "lsa")
    assert stats.token_method in ("estimate", "tiktoken:cl100k_base")
    assert list(stats.token_quantiles) == ["p1", "p5", "p25", "p50", "p75", "p95", "p99"]
    assert stats.files_found is None and stats.files_not_read == {}
    assert clean.dataset.n_rows == 600
    again = surveyor.survey(pairs, task="finetune")
    assert again.dataset.fingerprint == clean.dataset.fingerprint
    changed = pairs.copy()
    changed.loc[0, "response"] = "Another answer altogether."
    assert (
        surveyor.survey(changed, task="finetune").dataset.fingerprint != clean.dataset.fingerprint
    )
    assert surveyor.survey(pairs).dataset.text_stats is None  # a table survey has none


@pytest.mark.req("R-06.4")
def test_a_text_survey_is_repeatable(clean: Report, pairs: pd.DataFrame) -> None:
    def steady(report: Report) -> list[Any]:
        return [(r.check_id, r.score, r.summary, r.evidence) for r in report.results]

    assert steady(surveyor.survey(pairs, task="finetune")) == steady(clean)


@pytest.mark.req("R-06.4")
def test_options_for_text_are_refused_for_tables_and_the_other_way_round(
    pairs: pd.DataFrame,
) -> None:
    table = pd.DataFrame({"a": range(50), "b": range(50)})
    with pytest.raises(InputError, match="text tasks"):
        surveyor.survey(table, queries=["a question"])
    with pytest.raises(InputError, match="tables"):
        surveyor.survey(pairs, task="rag", reference=table)
    with pytest.raises(ConfigError, match="embedder"):
        surveyor.survey(pairs, task="finetune", config={"genai": {"embedder": "word2vec"}})
    with pytest.raises(ConfigError):
        surveyor.survey(pairs, task="rag", config={"genai": {"chunk_overlap": 600}})


@pytest.mark.req("R-06.4")
def test_a_text_report_can_be_drawn_and_digested(clean: Report, tmp_path: Path) -> None:
    page = written(clean)
    assert "Spread of the text over topics" in page and "Records by number of tokens" in page
    digest = surveyor.digest("r.json")
    assert digest.verdict == "GO"


# --- text.validity ------------------------------------------------------------------------


@pytest.mark.req("R-06.4")
def test_validity_finds_empty_and_damaged_records() -> None:
    texts = list(synth.make_corpus(400, topics=4, seed=2, sentences=4)["response"])
    for i in range(0, 20):
        texts[i] = "   "
    for i in range(20, 40):
        texts[i] += " The cafÃ© served crÃ¨me brÃ»lÃ©e."
    texts[40] += " A lost character \ufffd here."
    texts[41] += " A bell \x07 rings."
    texts[42] = "<div><span><b><i>x</i></b></span></div><p>y</p>"
    result = check(surveyor.survey(texts, task="finetune"), "text.validity")
    assert result.score is not None and result.score <= 0.5
    assert result.evidence["by_problem"] == {
        "empty": 20,
        "replacement_character": 1,
        "mojibake": 20,
        "control_characters": 1,
        "markup_residue": 1,
    }
    assert result.evidence["bad_share"] == pytest.approx(43 / 400)
    assert result.evidence["example_indexes"][:3] == [0, 1, 2]
    assert any("encoding" in advice for advice in result.recommendations)


@pytest.mark.req("R-06.4")
def test_markup_is_expected_in_html_and_in_code(tmp_path: Path) -> None:
    body = "<ul><li>one</li><li>two</li></ul><p>text</p>" * 5
    (tmp_path / "page.xml").write_text(f"<root>{body}</root>")
    (tmp_path / "notes.txt").write_text(body)
    (tmp_path / "other.txt").write_text("An ordinary sentence without any markup in it at all.")
    result = check(surveyor.survey(tmp_path, task="rag"), "text.validity")
    assert result.evidence["by_problem"]["markup_residue"] == 1
    assert result.evidence["example_indexes"] == [0]  # notes.txt, and not page.xml


@pytest.mark.req("R-06.4")
def test_mixed_scripts_are_reported() -> None:
    assert mixed_scripts("This sentence turns into русский текст half way through.")
    assert not mixed_scripts("A plain sentence with a naïve café in it.")
    assert not mixed_scripts("Только русский текст в этой записи.")
    texts = ["Plain English text for the model to read today."] * 9 + [
        "Half English and half русский текст вот так."
    ]
    result = check(surveyor.survey(texts, task="finetune"), "text.validity")
    assert result.evidence["mixed_script_records"] == 1 and result.evidence["n_bad"] == 0


# --- text.length --------------------------------------------------------------------------


@pytest.mark.req("R-06.4")
def test_one_word_responses_are_flagged(pairs: pd.DataFrame, clean: Report) -> None:
    short = pairs.copy()
    short.loc[short.index[:120], "response"] = "Yes."
    result = check(surveyor.survey(short, task="finetune"), "text.length")
    assert result.evidence["too_short_share"] == pytest.approx(0.2)
    assert result.evidence["n_too_short"] == 120 and result.severity is not Severity.PASS
    assert result.score == pytest.approx(0.6)  # the 0.4 for short responses is lost
    assert check(clean, "text.length").score == 1.0


@pytest.mark.req("R-06.4")
def test_long_and_cut_off_records_are_flagged(pairs: pd.DataFrame) -> None:
    flawed = pairs.copy()
    flawed.loc[flawed.index[:60], "response"] = "word " * 6000
    cut = flawed.index[60:300]
    flawed.loc[cut, "response"] = flawed.loc[cut, "response"].str.slice(0, 300) + " and then the"
    evidence = check(surveyor.survey(flawed, task="finetune"), "text.length").evidence
    assert evidence["too_long_share"] == pytest.approx(0.1)
    assert evidence["truncation_share"] == pytest.approx(0.5)  # the long ones have no full stop
    assert evidence["long_above_tokens"] == 4096 and evidence["short_below_tokens"] == 5


@pytest.mark.req("R-06.4")
def test_documents_are_measured_in_chunks(tmp_path: Path) -> None:
    assert [chunks(t, 512, 64) for t in (0, 1, 512, 513, 960, 961)] == [0, 1, 1, 2, 2, 3]
    docs = synth.make_corpus(60, topics=3, seed=3, kind="document", sentences=40)
    docs.loc[docs.index[:6], "text"] = "Short note."
    result = check(surveyor.survey(docs, task="rag"), "text.length")
    evidence = result.evidence
    assert (
        evidence["too_short_share"] == pytest.approx(0.1) and evidence["short_below_tokens"] == 50
    )
    assert evidence["long_above_tokens"] is None and evidence["too_long_share"] == 0.0
    assert evidence["expected_chunks"] >= 60 and evidence["chunk_tokens"] == 512
    # Code does not end in a full stop, and is not judged for it.
    for i in range(10):
        (tmp_path / f"job{i}.py").write_text("def main():\n    value = 1\n" * 30)
    code = check(surveyor.survey(tmp_path, task="rag"), "text.length").evidence
    assert code["n_judged_for_truncation"] == 0 and code["truncation_share"] == 0.0


# --- text.duplicates ----------------------------------------------------------------------


@pytest.mark.req("R-06.4")
def test_near_copies_are_counted(pairs: pd.DataFrame, clean: Report) -> None:
    result = check(
        surveyor.survey(synth.with_near_dups(pairs, 0.2, edit_rate=0.05, seed=4), task="finetune"),
        "text.duplicates",
    )
    assert result.evidence["near_share"] == pytest.approx(0.2, abs=0.05)
    assert result.evidence["exact_share"] == 0.0 and result.score == 0.0
    groups = result.evidence["largest_groups"]
    assert groups and all(group["size"] >= 2 for group in groups)
    assert all(isinstance(i, int) for group in groups for i in group["member_indexes"])
    assert check(clean, "text.duplicates").evidence["n_groups"] == 0


@pytest.mark.req("R-06.4")
def test_exact_copies_are_counted(pairs: pd.DataFrame) -> None:
    copied = synth.with_near_dups(pairs, 0.1, edit_rate=0.0, seed=4)
    copied.loc[copied.index[0], "response"] = copied.loc[copied.index[0], "response"].upper()
    evidence = check(surveyor.survey(copied, task="finetune"), "text.duplicates").evidence
    assert evidence["exact_share"] == pytest.approx(0.1, abs=0.005)
    assert evidence["near_share"] == pytest.approx(0.0, abs=0.005)


@pytest.mark.req("R-06.4")
def test_one_prompt_with_two_different_answers_is_a_conflict(pairs: pd.DataFrame) -> None:
    conflicted = pairs.copy()
    conflicted.loc[conflicted.index[:10], "prompt"] = "What is the capital of the country?"
    agreeing = pairs.copy()
    agreeing.loc[agreeing.index[:2], "prompt"] = "What is the capital of the country?"
    agreeing.loc[agreeing.index[1], "response"] = agreeing.loc[agreeing.index[0], "response"]
    found = check(surveyor.survey(conflicted, task="finetune"), "text.duplicates").evidence
    assert found["conflicting_prompts"] >= 1 and found["conflicting_prompt_records"] >= 10
    none = check(surveyor.survey(agreeing, task="finetune"), "text.duplicates").evidence
    assert set(none["conflicting_prompt_indexes"]).isdisjoint({0, 1})


# --- text.pii -----------------------------------------------------------------------------


@pytest.mark.req("R-06.4")
def test_a_secret_blocks_a_finetune_survey(pairs: pd.DataFrame) -> None:
    leaked = synth.with_pii(pairs, 0.01, seed=6, types=["secret_key"])
    report = surveyor.survey(leaked, task="finetune")
    result = check(report, "text.pii")
    assert result.severity is Severity.FAIL and result.blocking
    assert report.overall.verdict is Verdict.NO_GO
    assert (
        result.evidence["n_secrets"] == 6 and result.evidence["findings_by_type"]["secret_key"] == 6
    )
    assert any("Withdraw" in advice for advice in result.recommendations)
    # A retrieval corpus fails the check too, without the block.
    rag = check(surveyor.survey(leaked, task="rag", text="response"), "text.pii")
    assert rag.severity is Severity.FAIL and not rag.blocking


@pytest.mark.req("R-06.4")
def test_personal_data_lowers_the_score_without_a_block(pairs: pd.DataFrame, clean: Report) -> None:
    planted = synth.with_pii(pairs, 0.03, seed=6, types=["email", "phone", "iban"])
    result = check(surveyor.survey(planted, task="finetune"), "text.pii")
    assert result.evidence["record_share"] == pytest.approx(0.03)
    assert result.evidence["findings_by_type"]["email"] == 6
    assert result.score == pytest.approx((0.05 - 0.03) / (0.05 - 0.001))
    assert not result.blocking and result.severity is not Severity.PASS
    assert len(result.evidence["record_indexes"]) == 18
    assert check(clean, "text.pii").score == 1.0
    assert check(clean, "text.pii").evidence["names_places_dates"]["looked_for"] is False


@pytest.mark.req("R-06.5")
@pytest.mark.parametrize("seed", range(5))
def test_no_planted_value_reaches_the_report(seed: int) -> None:
    rng = child_generator(seed, "planted")
    values = {kind: synth.fake_pii(kind, rng) for kind in synth.PII_TYPES}
    texts = list(synth.make_corpus(60, topics=3, seed=seed, sentences=5)["response"])
    for i, value in enumerate(values.values()):
        texts[i] += f" Please note {value} for later."
    report = surveyor.survey(texts, task="finetune", queries=["a question about the invoice"])
    page = written(report)
    squeezed = re.sub(r"\W", "", page)
    for kind, value in values.items():
        assert value not in page, kind
        core = re.sub(r"\W", "", value)
        # The middle of a value must not be there either. Of a short value the whole is looked
        # for: five digits in a row turn up by chance among the timings of a report.
        middle = core[2:-2]
        assert (middle if len(middle) >= 8 else core) not in squeezed, kind
    assert check(report, "text.pii").evidence["findings_by_type"] == dict.fromkeys(
        synth.PII_TYPES, 1
    )


@pytest.mark.req("R-06.5")
def test_no_sentence_of_a_record_reaches_the_report() -> None:
    docs = synth.with_boilerplate(
        synth.make_corpus(80, topics=4, seed=7, kind="document", sentences=6), 0.5, seed=1
    )
    report = surveyor.survey(docs, task="rag", queries=["the invoice and the refund"])
    page = written(report)
    for text in docs["text"]:
        body = text.split("\n\n")[0]
        for sentence in body.split(". ")[:3]:
            assert sentence not in page
    for title in docs["title"]:
        assert title not in page
    # The footer is a template and not content: its lines may be shown, cut at 80 characters.
    lines = check(report, "text.rag_corpus").evidence["boilerplate_lines"]
    assert sorted(lines) == sorted(line[:80] for line in synth.BOILERPLATE)


@pytest.mark.req("R-06.4")
def test_names_are_counted_when_presidio_has_a_model(
    pairs: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    counts = {"looked_for": True, "model": "fake", "n_records_read": 3, "counts": {"PERSON": 4}}
    monkeypatch.setattr("surveyor.checks.text.pii.names_places_dates", lambda texts: counts)
    result = check(surveyor.survey(pairs.head(50), task="finetune"), "text.pii")
    assert result.evidence["names_places_dates"] == counts and result.score == 1.0


# --- coverage.text_diversity --------------------------------------------------------------


@pytest.mark.req("R-06.4")
def test_ten_topics_score_higher_than_one() -> None:
    one = check(
        surveyor.survey(synth.make_corpus(800, topics=1, seed=1), task="finetune"),
        "coverage.text_diversity",
    )
    ten = check(
        surveyor.survey(synth.make_corpus(800, topics=10, seed=1), task="finetune"),
        "coverage.text_diversity",
    )
    assert one.evidence["n_topics"] == 1 and one.score == 0.0
    assert ten.evidence["n_topics"] == 10 and ten.score == 1.0
    assert ten.evidence["largest_topic_share"] == pytest.approx(0.1, abs=0.02)
    assert ten.evidence["topic_entropy"] > 0.98
    assert ten.evidence["n_cells"] == topic_count(800) == 20


@pytest.mark.req("R-06.4")
def test_a_lopsided_corpus_scores_between() -> None:
    big = synth.make_corpus(900, topics=1, seed=2)
    small = synth.make_corpus(1000, topics=10, seed=3)
    small = small[small["topic"] != "billing"].head(100)
    lopsided = pd.concat([big, small], ignore_index=True)
    result = check(surveyor.survey(lopsided, task="finetune"), "coverage.text_diversity")
    assert result.evidence["largest_topic_share"] == pytest.approx(0.9, abs=0.03)
    assert result.score is not None and result.score < 0.5
    assert any("largest topic" in advice for advice in result.recommendations)


@pytest.mark.req("R-06.4")
def test_topics_are_described_by_their_words() -> None:
    corpus = synth.make_corpus(600, topics=3, seed=1)
    result = check(surveyor.survey(corpus, task="finetune"), "coverage.text_diversity")
    topics = result.evidence["topics"]
    assert [t["topic"] for t in topics] == [1, 2, 3]
    vocabularies = [set(synth.TOPIC_WORDS[name]) for name in ("billing", "shipping", "login")]
    for topic in topics:
        words = {word for term in topic["top_terms"] for word in term.split()}
        assert max(len(words & vocabulary) for vocabulary in vocabularies) >= 4
    assert result.evidence["_figures"][0]["kind"] == "bar"


@pytest.mark.req("R-06.4")
def test_cells_that_point_the_same_way_are_one_topic() -> None:
    centres = np.array([[1.0, 0.0, 0.0], [0.9, 0.1, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    merged = merge_cells(centres)
    assert merged[0] == merged[1] and len(set(merged.tolist())) == 3
    assert merge_cells(centres[:1]).tolist() == [0]
    assert [topic_count(n) for n in (10, 50, 5000, 10**6)] == [5, 5, 50, 50]
    few = check(
        surveyor.survey(["one text", "two texts"], task="finetune"), "coverage.text_diversity"
    )
    assert few.severity is Severity.SKIPPED


# --- coverage.text_queries ----------------------------------------------------------------

PRESENT = [
    "How does the invoice relate to the refund?",
    "What should I know about the parcel and the courier?",
    "password and session timeout",
    "Why does the receipt matter for the tax?",
    "tracking a shipment through customs",
]
ABSENT = [
    "How does the keel relate to the anchor?",
    "granite and sediment erosion",
    "What should I know about the glacier and the fossil?",
    "How do I bake sourdough bread at home?",
]


@pytest.mark.req("R-06.4")
def test_questions_about_absent_topics_are_uncovered() -> None:
    corpus = synth.make_corpus(600, topics=3, seed=1)  # billing, shipping, login
    report = surveyor.survey(corpus, task="finetune", queries=PRESENT, topics=ABSENT)
    result = check(report, "coverage.text_queries")
    uncovered = {(item["kind"], item["text"]) for item in result.evidence["uncovered"]}
    assert uncovered == {("topic", text) for text in ABSENT}
    assert result.evidence["uncovered_share"] == pytest.approx(4 / 9)
    assert result.score == 0.0 and result.severity is Severity.FAIL
    assert (result.evidence["n_queries"], result.evidence["n_topics"]) == (5, 4)
    assert 4 <= result.evidence["reference_piece_words"] <= 20
    covered = check(
        surveyor.survey(corpus, task="finetune", queries=PRESENT), "coverage.text_queries"
    )
    assert covered.score == 1.0 and covered.evidence["uncovered"] == []


@pytest.mark.req("R-06.4")
def test_a_retrieval_survey_counts_the_sources_of_each_question() -> None:
    docs = synth.make_corpus(300, topics=3, seed=1, kind="document")
    asked = ["the invoice and the refund", "a parcel near the courier", "password and session"]
    result = check(surveyor.survey(docs, task="rag", queries=asked), "coverage.text_queries")
    assert result.score == 1.0 and result.evidence["support_depth_quantiles"]["p50"] >= 2
    assert result.evidence["single_source_probes"] == 0
    # The built-in embedder matches words. A question in words that no document uses is far
    # from every document, whatever it is about, and the advice says so.
    other = check(
        surveyor.survey(docs, task="rag", queries=["How might bills get reimbursed?"]),
        "coverage.text_queries",
    )
    assert other.score == 0.0 and any("matches words" in a for a in other.recommendations)
    finetune = check(
        surveyor.survey(synth.make_corpus(300, topics=3, seed=1), task="finetune", queries=PRESENT),
        "coverage.text_queries",
    )
    assert "support_depth_quantiles" not in finetune.evidence


# --- text.finetune_format -----------------------------------------------------------------


def turn(role: str, content: str = "Some words.") -> dict[str, str]:
    return {"role": role, "content": content}


@pytest.mark.req("R-06.4")
def test_the_order_of_roles_is_checked() -> None:
    assert chat_problems([turn("system"), turn("user"), turn("assistant")]) == set()
    assert (
        chat_problems([turn("user"), turn("assistant"), turn("user"), turn("assistant")]) == set()
    )
    assert chat_problems([turn("user"), turn("user"), turn("assistant")]) == {"invalid_roles"}
    assert chat_problems([turn("user")]) == {"invalid_roles"}
    assert chat_problems([turn("assistant"), turn("user")]) == {"invalid_roles"}
    assert chat_problems([turn("user"), turn("assistant", " ")]) == {"empty_messages"}
    assert chat_problems([turn("user"), turn("bot")]) == {"unknown_roles", "invalid_roles"}
    assert chat_problems([]) == {"invalid_roles"}


@pytest.mark.req("R-06.4")
def test_broken_chats_and_leftover_tokens_are_flagged() -> None:
    good = [turn("user", "How do I reset it?"), turn("assistant", "Hold the button for a while.")]
    chats: list[dict[str, Any]] = [{"messages": good} for _ in range(90)]
    chats += [{"messages": [turn("user"), turn("user")]} for _ in range(4)]
    chats += [{"messages": [*good[:1], turn("assistant", "Done.<|endoftext|>")]} for _ in range(3)]
    chats += [
        {"messages": [*good[:1], turn("assistant", "Dear {{ name }}, thanks.")]} for _ in range(3)
    ]
    result = check(surveyor.survey(chats, task="finetune"), "text.finetune_format")
    assert result.evidence["by_problem"]["invalid_roles"] == 4
    assert result.evidence["by_problem"]["special_tokens"] == 3
    assert result.evidence["by_problem"]["placeholders"] == 3
    assert result.evidence["bad_share"] == pytest.approx(0.1)
    assert result.score == pytest.approx(0.3)  # only the part for refusals is left
    assert result.evidence["example_indexes"][0] == 90


@pytest.mark.req("R-06.4")
def test_missing_halves_and_refusals_are_counted(pairs: pd.DataFrame, clean: Report) -> None:
    flawed = pairs.head(200).copy()
    flawed.loc[flawed.index[:10], "response"] = ""
    flawed.loc[flawed.index[10:14], "prompt"] = None
    refused = flawed.index[20:60]
    flawed.loc[refused, "response"] = "I'm sorry, but I can't help with that request."
    evidence = check(surveyor.survey(flawed, task="finetune"), "text.finetune_format").evidence
    assert evidence["by_problem"]["missing_response"] == 10
    assert evidence["by_problem"]["missing_prompt"] == 4
    assert evidence["refusal_share"] == pytest.approx(0.2)
    assert evidence["refusal_indexes"][0] == 20
    ratio = check(clean, "text.finetune_format").evidence["response_to_prompt_tokens"]
    assert ratio["p50"] > 5
    assert check(clean, "text.finetune_format").score == 1.0


# --- text.rag_corpus ----------------------------------------------------------------------


@pytest.fixture(scope="module")
def docs() -> pd.DataFrame:
    return synth.make_corpus(200, topics=4, seed=8, kind="document", sentences=20)


@pytest.mark.req("R-06.4")
def test_a_shared_footer_is_found(docs: pd.DataFrame) -> None:
    clean = check(surveyor.survey(docs, task="rag"), "text.rag_corpus")
    assert clean.score == 1.0 and clean.evidence["boilerplate_share"] == 0.0
    assert clean.evidence["metadata_completeness"] == 1.0 and clean.evidence["staleness"] == 0.0
    footed = check(
        surveyor.survey(synth.with_boilerplate(docs, 0.8, seed=1), task="rag"), "text.rag_corpus"
    )
    assert footed.evidence["n_boilerplate_lines"] == 3
    assert 0.1 < footed.evidence["boilerplate_share"] < 0.3
    assert footed.score is not None and footed.score < clean.score
    # A footer on a tenth of the documents is below the 30% that makes a line boilerplate.
    rare = check(
        surveyor.survey(synth.with_boilerplate(docs, 0.1, seed=1), task="rag"), "text.rag_corpus"
    )
    assert rare.evidence["n_boilerplate_lines"] == 0


@pytest.mark.req("R-06.4")
def test_missing_details_and_old_documents_lower_the_score(docs: pd.DataFrame) -> None:
    flawed = docs.copy()
    flawed.loc[flawed.index[:100], "title"] = None
    flawed.loc[flawed.index[100:160], "date"] = "2019-06-01"
    evidence = check(surveyor.survey(flawed, task="rag"), "text.rag_corpus").evidence
    assert evidence["metadata_completeness"] == pytest.approx(0.5)
    assert evidence["staleness"] == pytest.approx(0.3)
    assert evidence["oldest"] == "2019-06-01" and evidence["n_dated"] == 200
    undated = check(
        surveyor.survey(docs.drop(columns="date"), task="rag"), "text.rag_corpus"
    ).evidence
    assert "staleness" not in undated and undated["metadata_completeness"] == 0.0


@pytest.mark.req("R-06.4")
@pytest.mark.skipif(find_spec("pypdf") is None, reason="needs the extra genai")
def test_blank_pages_of_a_pdf_are_counted(tmp_path: Path) -> None:
    from pypdf import PdfWriter

    for i in range(6):
        writer = PdfWriter()
        for _ in range(4):
            writer.add_blank_page(width=200, height=200)
        with (tmp_path / f"scan{i}.pdf").open("wb") as handle:
            writer.write(handle)
        (tmp_path / f"note{i}.txt").write_text(
            f"Note {i} holds one sentence about the harbour and another about the tide today."
        )
    result = check(surveyor.survey(tmp_path, task="rag"), "text.rag_corpus")
    assert result.evidence["empty_page_share"] == 1.0 and result.evidence["n_pages"] == 24
    assert any("OCR" in advice for advice in result.recommendations)


@pytest.mark.req("R-06.4")
def test_slides_without_text_and_unread_files_count(tmp_path: Path) -> None:
    text = "A slide with a full sentence on it about the harbour, the tide and the pier."
    for i in range(10):
        documents.write_pptx(tmp_path / f"deck{i}.pptx", [f"{text} Deck {i}.", "", ""])
    readable = check(surveyor.survey(tmp_path, task="rag"), "text.rag_corpus")
    assert readable.evidence["empty_page_share"] == pytest.approx(2 / 3)
    assert readable.evidence["unread_share"] == 0.0
    for i in range(10):
        (tmp_path / f"old{i}.doc").write_bytes(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 64)
    half = check(surveyor.survey(tmp_path, task="rag"), "text.rag_corpus")
    assert half.evidence["files_not_read"] == {"legacy_office": 10}
    assert half.evidence["unread_share"] == pytest.approx(0.5)
    assert half.score == 0.0 and (readable.score or 0) > 0.0  # half unread: no verdict to give
    assert any(".docx" in advice for advice in half.recommendations)
    report = surveyor.survey(tmp_path, task="rag")
    stats = report.dataset.text_stats
    assert stats is not None and (stats.files_found, stats.files_read) == (20, 10)
    assert stats.files_not_read == {"legacy_office": 10}


# --- text.contamination -------------------------------------------------------------------


@pytest.mark.req("R-06.4")
def test_copies_in_the_test_set_are_counted(pairs: pd.DataFrame) -> None:
    fresh = synth.make_corpus(200, topics=6, seed=99)
    leaked = fresh.copy()
    leaked.iloc[:10] = pairs.iloc[:10].to_numpy()  # word for word
    near = synth.with_near_dups(pairs.head(40), 0.25, edit_rate=0.05, seed=1).tail(40)
    report = surveyor.survey(pairs, task="finetune", eval_data=leaked)
    result = check(report, "text.contamination")
    assert result.evidence["contaminated_share"] == pytest.approx(0.05)
    assert result.evidence["n_exact"] == 10 and result.evidence["eval_indexes"] == list(range(10))
    assert result.score == 0.0 and result.severity is not Severity.PASS

    twice = pd.concat([leaked.iloc[:20], near], ignore_index=True)
    worse = check(surveyor.survey(pairs, task="finetune", eval_data=twice), "text.contamination")
    assert worse.evidence["contaminated_share"] > 0.05 and worse.severity is Severity.FAIL
    assert not worse.blocking and worse.evidence["n_near"] >= 1

    none = check(surveyor.survey(pairs, task="finetune", eval_data=fresh), "text.contamination")
    assert none.score == 1.0 and none.evidence["n_contaminated"] == 0


# --- nothing leaves the machine, and it is fast enough ------------------------------------


@pytest.mark.req("R-06.1")
def test_no_check_opens_a_connection(
    pairs: pd.DataFrame, docs: pd.DataFrame, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("a text survey tried to open a network connection")

    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    finetune = surveyor.survey(
        synth.with_pii(pairs, 0.02, seed=1),
        task="finetune",
        queries=PRESENT,
        eval_data=pairs.head(5),
    )
    rag = surveyor.survey(docs, task="rag", topics=ABSENT)
    for report in (finetune, rag):
        assert not [r.check_id for r in report.results if r.severity is Severity.ERROR]


@pytest.mark.slow
@pytest.mark.req("R-06.6")
def test_a_hundred_thousand_records_take_less_than_ten_minutes() -> None:
    corpus = synth.make_corpus(100_000, topics=12, seed=1, sentences=17)  # about 300 tokens
    started = time.perf_counter()
    report = surveyor.survey(corpus, task="finetune", queries=PRESENT)
    assert time.perf_counter() - started < 600
    stats = report.dataset.text_stats
    assert stats is not None and 200 < stats.token_quantiles["p50"] < 400
    assert not [r.check_id for r in report.results if r.severity is Severity.ERROR]


# --- the command line ---------------------------------------------------------------------


def steady(report: dict[str, Any]) -> dict[str, Any]:
    body = {k: v for k, v in report.items() if k not in ("generated_at", "run_id")}
    body["results"] = [{**r, "runtime_s": 0.0} for r in body["results"]]
    return body


@pytest.mark.req("R-09.21")
def test_scan_and_survey_agree_on_text(pairs: pd.DataFrame, tmp_path: Path) -> None:
    named = pairs.head(150).rename(columns={"prompt": "q", "response": "a"})
    named.to_json(tmp_path / "pairs.jsonl", orient="records", lines=True)
    (tmp_path / "queries.txt").write_text("\n".join(PRESENT))
    (tmp_path / "topics.txt").write_text("\n".join(ABSENT))
    named.head(20).to_json(tmp_path / "eval.jsonl", orient="records", lines=True)
    options = ["--task", "finetune", "--prompt-field", "q", "--response-field", "a"]
    options += ["--queries", "queries.txt", "--topics", "topics.txt", "--eval", "eval.jsonl"]
    done = cli_runner().invoke(app, ["scan", "pairs.jsonl", *options, "--quiet", "--json"])
    assert done.exit_code == 0, done.output
    from_python = surveyor.survey(
        "pairs.jsonl",
        task="finetune",
        prompt="q",
        response="a",
        queries="queries.txt",
        topics="topics.txt",
        eval_data="eval.jsonl",
    )
    assert steady(json.loads(done.stdout)) == steady(from_python.model_dump(mode="json"))
    assert check(from_python, "text.contamination").evidence["contaminated_share"] == 1.0


@pytest.mark.req("R-09.21")
def test_scan_reads_a_folder(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    corpus = synth.make_corpus(30, topics=3, seed=2, kind="document")
    for i, row in corpus.iterrows():
        documents.write_docx(folder / f"note{i}.docx", row["text"].split(". "), title=row["title"])
    done = cli_runner().invoke(
        app, ["scan", str(folder), "--task", "rag", "--text-field", "text", "--quiet", "--json"]
    )
    assert done.exit_code == 0, done.output
    report = json.loads(done.stdout)
    assert report["dataset"]["text_stats"]["files_read"] == 30
    assert report == json.loads(json.dumps(report))
    from_python = surveyor.survey(folder, task="rag")
    assert steady(report)["results"] == steady(from_python.model_dump(mode="json"))["results"]


@pytest.mark.req("R-06.4")
def test_one_finding_is_named_in_the_singular() -> None:
    from surveyor.checks.text import pii as check

    assert check._counted(1, "phone") == "1 phone number"
    assert check._counted(1200, "url_credentials") == "1,200 addresses with a password in them"
    assert set(check._ONE) == set(check._WORDS)
