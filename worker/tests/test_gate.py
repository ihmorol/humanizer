"""The deterministic gate: fused text against the original and the copies (G6.1, G6.2, G6.4).
All text here is synthetic business prose (G2.2)."""
import pytest

from worker import gate

ORIGINAL = ["Revenue grew 12% to $5M in the third quarter. The board approved the service-level "
            "agreement with Northwind for two years."]
COPY_TEXT = ("Revenue rose 12% to $5M in the third quarter. The board signed off on the service-level "
             "agreement with Northwind for two years.")
COPY = {
    "text": COPY_TEXT,
    "sentences": [
        {"shown": "Revenue rose 12% to $5M in the third quarter.",
         "original": "Revenue grew 12% to $5M in the third quarter.", "color": "green",
         "alternatives": ["Sales went up 12% to $5M in the third quarter."]},
        {"shown": "The board signed off on the service-level agreement with Northwind for two years.",
         "original": "The board approved the service-level agreement with Northwind for two years.",
         "color": "green", "alternatives": []},
    ],
}
TERMS = ["service-level agreement"]


def rules(findings):
    return [f.rule for f in findings]


def test_a_fusion_copied_from_the_copies_passes():
    report = gate.check(ORIGINAL, [COPY_TEXT], [COPY], TERMS)
    assert report.ok, report.errors
    assert report.warnings == []


def test_a_fusion_that_uses_an_alternative_passes():
    fused = ["Sales went up 12% to $5M in the third quarter. The board signed off on the service-level "
             "agreement with Northwind for two years."]
    assert gate.check(ORIGINAL, fused, [COPY], TERMS).ok


def test_a_lost_number_is_an_error():
    for lost in ("12%", "$5M"):
        fused = [COPY_TEXT.replace(lost + " ", "")]
        report = gate.check(ORIGINAL, fused, [COPY], TERMS)
        assert rules(report.errors) == ["number"], (lost, report.errors)
        assert report.errors[0].para == 0
        assert lost.strip("$%M") in report.errors[0].detail


def test_a_new_number_is_an_error():
    fused = [COPY_TEXT.replace("for two years", "for three years")]
    report = gate.check(ORIGINAL, fused, [COPY], TERMS)
    assert "number" in rules(report.errors)


def test_number_words_and_digits_count_as_the_same_number():
    fused = [COPY_TEXT.replace("for two years", "for 2 years")]
    assert "number" not in rules(gate.check(ORIGINAL, fused, [COPY], TERMS).errors)


def test_thousands_separators_do_not_count_as_a_change():
    original = ["We shipped 5,000 units to 1,250 stores."]
    copy = {"text": "We sent 5000 units to 1250 stores.", "sentences": []}
    report = gate.check(original, ["We sent 5000 units to 1250 stores."], [copy], [])
    assert report.ok, report.errors


def test_a_missing_freeze_term_is_an_error():
    fused = [COPY_TEXT.replace("service-level agreement", "support deal")]
    copy = {"text": fused[0], "sentences": []}
    report = gate.check(ORIGINAL, fused, [copy], TERMS)
    assert rules(report.errors) == ["term"]
    assert "service-level agreement" in report.errors[0].detail


def test_a_freeze_term_not_in_the_paragraph_is_not_required():
    report = gate.check(ORIGINAL, [COPY_TEXT], [COPY], TERMS + ["net promoter score"])
    assert report.ok, report.errors


def test_spaced_dash_en_dash_em_dash_and_semicolon_are_errors():
    first, second = COPY["sentences"][0]["shown"], COPY["sentences"][1]["shown"]
    cases = {
        "dash": [first.replace("in the third", "- in the third"),
                 first.replace("in the third", "– in the third"),
                 first.replace("in the third", "—in the third")],
        "semicolon": [first.replace(" in the third", "; in the third")],
    }
    for rule, variants in cases.items():
        for text in variants:
            report = gate.check(ORIGINAL, [f"{text} {second}"], [COPY], TERMS)
            assert rules(report.errors) == [rule], (text, report.errors)
            assert "S1" in report.errors[0].detail


def test_a_hyphen_inside_a_word_passes():
    # "service-level" is in every text above; a year-end hyphen is fine too.
    original = ["The year-end audit found no issues."]
    copy = {"text": "The year-end audit found no problems.", "sentences": []}
    assert gate.check(original, ["The year-end audit found no problems."], [copy], []).ok


def test_a_name_in_neither_original_nor_copies_is_an_error():
    fused = [COPY_TEXT.replace("Northwind", "Contoso")]
    report = gate.check(ORIGINAL, fused, [COPY], TERMS)
    assert rules(report.errors) == ["new_name"]
    assert "Contoso" in report.errors[0].detail


def test_an_acronym_in_neither_original_nor_copies_is_an_error():
    fused = [COPY_TEXT.replace("The board", "The CFO")]
    report = gate.check(ORIGINAL, fused, [COPY], TERMS)
    assert "new_name" in rules(report.errors)


def test_a_sentence_the_engine_wrote_is_an_error():
    fused = [COPY["sentences"][0]["shown"] + " Our partners at Northwind praised the service-level "
             "agreement and the two strong years ahead."]
    report = gate.check(ORIGINAL, fused, [COPY], TERMS)
    assert rules(report.errors) == ["source"]
    assert "S2" in report.errors[0].detail


TWO_WORD_FIX = [COPY_TEXT.replace("signed off on", "signed")]  # two words dropped


def test_a_two_word_fix_passes():
    assert gate.check(ORIGINAL, TWO_WORD_FIX, [COPY], TERMS).ok


def test_a_four_word_change_is_an_error():
    fused = [COPY_TEXT.replace("signed off on", "formally said yes to")]
    report = gate.check(ORIGINAL, fused, [COPY], TERMS)
    assert rules(report.errors) == ["source"]


def test_the_edit_limit_can_be_set():
    assert not gate.check(ORIGINAL, TWO_WORD_FIX, [COPY], TERMS, max_edit_words=1).ok


def test_a_glued_copy_sentence_still_counts_as_a_source():
    copy = {"text": "Revenue rose 12% to $5M in the third quarter.The board signed off on the "
                    "service-level agreement with Northwind for two years.", "sentences": []}
    assert gate.check(ORIGINAL, [COPY_TEXT], [copy], TERMS).ok


def test_an_unchanged_original_paragraph_passes_with_a_warning():
    report = gate.check(ORIGINAL, list(ORIGINAL), [COPY], TERMS)
    assert report.ok
    assert rules(report.warnings) == ["not_humanized"]
    assert report.warnings[0].para == 0


def test_an_original_sentence_kept_as_is_passes_with_a_warning():
    fused = ["Revenue grew 12% to $5M in the third quarter. " + COPY["sentences"][1]["shown"]]
    copy = {"text": COPY["sentences"][1]["shown"], "sentences": []}
    report = gate.check(ORIGINAL, fused, [copy], TERMS)
    assert report.ok, report.errors
    assert rules(report.warnings) == ["not_humanized"]
    assert "S1" in report.warnings[0].detail


def test_a_wrong_paragraph_count_is_a_contract_error():
    report = gate.check(ORIGINAL, [COPY_TEXT, "Extra."], [COPY], TERMS)
    assert rules(report.errors) == ["contract"]


def test_findings_are_checked_per_paragraph():
    original = ["Costs fell 4% in May.", "Margins rose 3% in June."]
    copy = {"text": "Costs dropped 4% in May.\nMargins went up 3% in June.", "sentences": []}
    fused = ["Costs dropped 4% in May.", "Margins went up in June."]
    report = gate.check(original, fused, [copy], [])
    assert [(f.para, f.rule) for f in report.errors] == [(1, "number")]


def test_report_round_trips_to_json_and_text():
    fused = [COPY_TEXT.replace("Northwind", "Contoso")]
    report = gate.check(ORIGINAL, fused, [COPY], TERMS)
    data = report.to_dict()
    assert data["ok"] is False
    assert data["errors"][0]["rule"] == "new_name"
    assert "paragraph 1" in report.text() and "new_name" in report.text()


# Review fixes.
def test_a_name_in_a_copy_but_not_in_the_original_is_an_error():
    # StealthWriter invents names too (rules.md rule 5, G6.1): a copy is no proof.
    text = COPY_TEXT.replace("with Northwind", "with Northwind and Contoso")
    report = gate.check(ORIGINAL, [text], [{"text": text, "sentences": []}], TERMS)
    assert rules(report.errors) == ["new_name"]
    assert "Contoso" in report.errors[0].detail


SHORT_ORIGINAL = ["Costs fell 4% in May. Margins held."]
SHORT_COPY = {"text": "Costs dropped 4% in May. Margins stayed flat.", "sentences": []}


def test_a_short_invented_sentence_is_an_error():
    # Within 3 edits of "Margins stayed flat." but shares none of its words.
    report = gate.check(SHORT_ORIGINAL, ["Costs dropped 4% in May. Prices rose."], [SHORT_COPY], [])
    assert rules(report.errors) == ["source"]
    assert "S2" in report.errors[0].detail


def test_a_one_word_fix_of_a_short_sentence_passes():
    assert gate.check(SHORT_ORIGINAL, ["Costs dropped 4% in May. Margins stayed level."], [SHORT_COPY], []).ok


@pytest.mark.parametrize("before, after", [
    ("fifteen", "15"), ("20", "twenty"), ("forty", "40"), ("twenty-five", "25"), ("ninety nine", "99"),
    ("third", "3rd"), ("third", "Q3"), ("eighteenth", "18th"), ("twenty-first", "21st"),
])
def test_number_words_to_twenty_tens_and_ordinals_match_digits(before, after):
    original = [f"Sales grew in the {before} period."]
    fused = f"Sales went up in the {after} period."
    report = gate.check(original, [fused], [{"text": fused, "sentences": []}], [])
    assert "number" not in rules(report.errors), report.errors


@pytest.mark.parametrize("text", ["one of our clients", "the first client", "a second client"])
def test_one_first_and_second_are_not_counted(text):
    original = [f"We met {text} in May."]
    fused = "We met a client in May."
    assert gate.check(original, [fused], [{"text": fused, "sentences": []}], []).ok


def test_a_changed_number_word_is_still_an_error():
    original = ["We hired fifteen people."]
    fused = "We took on sixteen people."
    report = gate.check(original, [fused], [{"text": fused, "sentences": []}], [])
    assert rules(report.errors) == ["number", "number"]


def test_a_kept_original_sentence_passes_the_punctuation_checks_as_not_humanized():
    # The same rule as a kept paragraph: an original sentence is NOT HUMANIZED, not an error.
    original = ["Costs fell 4% in May; margins held. Revenue rose 2% in June."]
    copy = {"text": "Costs dropped 4% in May while margins held. Revenue went up 2% in June.", "sentences": []}
    fused = ["Costs fell 4% in May; margins held. Revenue went up 2% in June."]
    report = gate.check(original, fused, [copy], [])
    assert report.ok, report.errors
    assert [(w.rule, w.detail) for w in report.warnings] == [("not_humanized", "S1 is the original sentence")]
