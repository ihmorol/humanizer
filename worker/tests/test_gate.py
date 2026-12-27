"""The deterministic gate: fused text against the original and the copies (G6.1, G6.2, G6.4).
All text here is synthetic business prose (G2.2)."""
import random

import pytest

from worker import gate, meaning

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
    assert [(e.rule, e.detail) for e in report.errors] == [("name", "Northwind is missing"), ("new_name", "S2: Contoso")]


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
    assert [e["rule"] for e in data["errors"]] == ["name", "new_name"]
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


# Plan 6: what the first gate let through. Each fused text is also its own copy, so only the
# meaning checks can refuse it: StealthWriter makes these mistakes in its copies.
def errors(original, fused, copies=()):
    report = gate.check([original], [fused], [{"text": t, "sentences": []} for t in (fused, *copies)], [])
    return [(e.rule, e.detail) for e in report.errors]


def warnings(original, fused):
    report = gate.check([original], [fused], [{"text": fused, "sentences": []}], [])
    return [w.rule for w in report.warnings]


@pytest.mark.parametrize("before, after", [
    ("$5 million", "$5 billion"), ("$5M", "$5B"), ("$5M", "$5"), ("5 lakh taka", "5 crore taka"),
    ("5 lakh taka", "5 million taka"), ("two hundred staff", "two thousand staff"), ("$2.5 million", "$2.5"),
    ("a million units", "a billion units"), ("5,00,000 taka", "50,000 taka"),
])
def test_a_changed_size_is_an_error(before, after):
    found = errors(f"We set aside {before} for the year.", f"We put {after} aside for the year.")
    assert {rule for rule, _ in found} == {"number"}, found


@pytest.mark.parametrize("before, after", [
    ("$5 million", "$5M"), ("$5M", "$5,000,000"), ("$5m", "five million dollars"), ("5 lakh taka", "500,000 taka"),
    ("5 lakh taka", "5,00,000 taka"), ("Tk 2 crore", "20 million taka"), ("BDT 500", "৳500"),
    ("two hundred and fifty staff", "250 staff"), ("a hundred units", "100 units"), ("a dozen shops", "12 shops"),
    ("one million dollars", "$1 million"), ("$1.20 billion", "$1.2bn"), ("10K users", "10,000 users"),
])
def test_the_same_amount_written_another_way_passes(before, after):
    assert errors(f"We set aside {before} for the year.", f"We put {after} aside for the year.") == []


@pytest.mark.parametrize("before, after, lost", [
    ("12%", "12", "%"), ("12 percent", "12", "%"), ("$500", "৳500", "$"), ("$500", "500", "$"), ("BDT 500", "$500", "৳"),
    ("500 dollars", "500 euros", "$"), ("17 days", "17 weeks", "day"), ("a 14-week plan", "a 14-month plan", "week"),
    ("38 hours", "38 minutes", "hour"), ("20 km", "20 miles", "km"), ("6 pm", "6 am", "pm"), ("3 percentage points", "3%", "point"),
    ("1,200 square feet", "1,200 square metres", "sq foot"),
])
def test_a_changed_or_lost_unit_is_an_error(before, after, lost):
    found = errors(f"The plan names {before} for this part.", f"This part of the plan names {after}.")
    assert [rule for rule, _ in found] == ["unit"], found
    assert lost in found[0][1]


@pytest.mark.parametrize("before, after", [
    ("12%", "12 per cent"), ("$500", "500 USD"), ("17 days", "17 full days"), ("14 weeks", "a 14-week stretch"),
    ("38 hrs", "38 hours"), ("20 km", "20 kilometres"), ("eight hours", "8 hours"), ("1,200 sq ft", "1,200 square feet"),
    ("between $18.9 million and $19.6 million", "between $18.9 and $19.6 million"),
    ("from 17 days to 9 days", "from 17 to 9 days"), ("30%, 40% and 30%", "30, 40 and 30%"),
    ("between $18.9 and $19.6 million", "from $18.9 million to 19.6 million"), ("6:00 PM", "6:00 pm"),
])
def test_the_same_unit_written_another_way_passes(before, after):
    assert errors(f"The plan names {before} for this part.", f"This part of the plan names {after}.") == []


def test_one_of_two_equal_numbers_may_not_lose_its_unit():
    found = errors("Pay 30% now, 40% in May and 30% in June.", "Pay 30% now, 40% in May and then 30 in June.")
    assert found == [("unit", "30 lost its %")]


def test_a_year_has_no_unit():
    assert errors("The 2026 year-end audit went well.", "The year-end audit of 2026 went well.") == []


def test_a_lost_minus_sign_is_an_error():
    assert errors("Growth came to -5% in the north.", "In the north, growth came to 5%.") == [
        ("number", "-5 is missing"), ("number", "5 is new")]


def test_a_lost_leading_zero_is_an_error():
    assert [r for r, _ in errors("Call 01712 for help.", "For help, call 1712.")] == ["number", "number"]


@pytest.mark.parametrize("original, fused, lost", [
    ("The deal was signed by Rahim Uddin in Dhaka.", "The deal was signed by the manager in Dhaka.", "Rahim"),
    ("The report covers sales in Khulna.", "The report covers sales in the region.", "Khulna"),
    ("We ship on Monday.", "We ship at the start of the week.", "Monday"),
    ("The team uses SAP for invoices.", "The team uses software for invoices.", "SAP"),
    ("The office opens in May.", "The office may open soon.", "May"),
    ("The plan came from Zoë Müller.", "The plan came from the director.", "Müller"),
])
def test_a_dropped_name_is_an_error(original, fused, lost):
    found = errors(original, fused)
    assert ("name", f"{lost} is missing") in found and {r for r, _ in found} == {"name"}, found


def test_a_dropped_first_name_at_the_start_of_a_sentence_is_an_error():
    found = errors("Farzana Alim will lead the work.", "Alim will lead the work.")
    assert found == [("name", "Farzana is missing")]


def test_a_dropped_one_word_name_at_the_start_is_found_through_the_copies():
    # Any first word has a capital. A copy that uses it inside a sentence shows it is a name.
    original, fused = "Northwind signed the deal in May.", "The partner signed the deal in May."
    assert errors(original, fused, ["In May, the deal was signed by Northwind."]) == [("name", "Northwind is missing")]


def test_an_ordinary_first_word_may_go():
    copies = ["In May, revenue went up again."]
    assert errors("Revenue grew again in May.", "Sales grew again in May.", copies) == []
    assert errors("Please note: Payment is due in May.", "Please note that you must pay in May.") == []


def test_an_invented_name_at_the_start_is_found_through_the_copies():
    found = errors("The partner signed the deal in May.", "Contoso signed the deal in May.", ["In May, Contoso signed."])
    assert found == [("new_name", "S1: Contoso")]


def test_a_name_may_be_written_in_small_letters_and_said_once():
    original = "The Company grew in May. The Company also hired in May."
    assert errors(original, "The company grew in May and also hired people.") == []


@pytest.mark.parametrize("before, after", [
    ("Costs fell 12% in May.", "Costs rose 12% in May."),
    ("Sales grew by 5% to $2 million.", "Sales dropped by 5% to $2 million."),
    ("Delivery time decreased from 38 hours to 31 hours.", "Delivery time increased from 38 hours to 31 hours."),
    ("Costs were down 12% in May.", "Costs were up 12% in May."),
    ("We saw a 12% drop in costs.", "We saw a 12% rise in costs."),
])
def test_a_turned_direction_is_an_error(before, after):
    found = errors(before, after)
    assert found and {r for r, _ in found} == {"direction"}, found


@pytest.mark.parametrize("before, after", [
    ("Costs fell 12% in May.", "In May, costs came down by 12%."),
    ("Costs fell 12% while revenue rose 5%.", "Revenue was up 5%, and there was a 12% cut in costs."),
    ("The aim is to reduce the cycle from 17 days to 9 days and raise quality.", "The aim is to cut the cycle from 17 to 9 days and have better quality."),
    ("Payment takes up to 30 days.", "Payment is made within 30 days."),
    ("Costs fell 12%, which raised margins.", "A 12% cut in costs lifted margins."),
])
def test_the_same_direction_in_other_words_passes(before, after):
    assert errors(before, after) == []


def test_a_turned_direction_without_a_number_is_a_warning():
    assert errors("Demand fell in the north.", "Demand rose in the north.") == []
    assert warnings("Demand fell in the north.", "Demand rose in the north.") == ["direction"]


@pytest.mark.parametrize("before, after", [
    ("The board did not approve the plan.", "The board approved the plan."),
    ("The supplier has no stock.", "The supplier has stock."),
    ("The board approved the plan.", "The board did not approve the plan."),
    ("We can't ship in May.", "We can ship in May."),
])
def test_a_lost_or_new_not_is_a_warning(before, after):
    assert warnings(before, after) == ["negation"]


@pytest.mark.parametrize("before, after", [
    ("The board did not approve the plan.", "The board rejected the plan."),
    ("The supplier did not finish on time.", "The supplier failed to finish on time."),
    ("Please do not hesitate to call.", "Feel free to call."),
    ("Send it no later than 20 April.", "Send it by 20 April."),
    ("Not only did we save time, we also saved money.", "We saved time and also money."),
])
def test_the_same_negation_in_other_words_gives_no_warning(before, after):
    assert warnings(before, after) == []


# Three honest rewrites of the parity fixtures, in the manner of a StealthWriter copy. A gate
# that is too strict would cost the customer a humanized text, so these must pass as they are.
REWRITES = {
    "email": """Thank you for meeting with our team on Tuesday, 9 March 2027. I am writing to sum up the main points we talked about on the Halden Street office relocation and to confirm the next steps we agreed on.

We agreed that the move will happen over the weekend of 24 and 25 April 2027. There is room for 86 employees in the new office on the fourth floor, 18 more than in the current one. The lease will begin on 12 April, as the landlord has confirmed, so the facilities team will have 12 days to finish the network installation.

These actions need to be done before the move. First, by 19 March, Priyanka Sen will send all department heads the final floor plan. Second, the access control system and the 24 meeting room screens will be tested by the IT team by 16 April. Third, every department should give its packing list back to the facilities team by 20 April at the latest.

Please note that the approved relocation budget is $72,000, and $26,500 of it has already gone to the moving company and the network installation. Marcus Oyelaran must approve any extra request above $1,000 before an order is placed. We would also like to remind you all that nobody can enter the current office after 6:00 PM on 23 April.

It would help me if you could look over these points and tell me by Friday, 12 March if anything needs to be corrected. If you have questions about the schedule or the budget, feel free to contact me directly.""",
    "proposal": """Meghbari Consulting is happy to send this proposal to Oriel Garments Ltd. for the redesign of its procurement process. The aim of the project is to cut the average purchase order cycle from 17 to 9 days and to let the finance team see all committed spend. The proposed work will take 14 weeks and will start on 1 February 2027.

We will deliver the work in three phases. In the first phase, which takes four weeks, our team will talk to 25 staff members, go through 600 past purchase orders and write down how approvals work today. The second phase takes six weeks. In it we design the new workflow, choose a procurement platform and get the vendor master data ready. The last phase gives four weeks of training, testing and support.

As project director, Farzana Alim will lead the engagement, with support from process analyst Tomas Reuter. Both consultants have done similar work in the textile sector. We will ask Oriel Garments Ltd. to name a project sponsor and to free two procurement officers for at least eight hours each week.

The total professional fee is $64,500, not including VAT and travel expenses. You pay in three instalments: 30% when you sign, 40% when the second phase is complete and 30% on final acceptance. We charge travel expenses at cost, and they will not go over $3,800 unless you approve it in writing first.

This proposal assumes that the current accounting system stays in place and that old data can be exported in CSV format. Any change to the agreed scope will go through a written change request. The proposal stays valid for 45 days from the date of issue, and either side may end the agreement with a written notice of 30 days.""",
    "quarterly-report": """Tarafin Logistics ended the third quarter of 2026 with $18.4 million in revenue, which is 11.2% higher than in the same period last year. Most of this growth came from the cold chain division, which brought in $6.9 million and now makes up 37.5% of total revenue. The road freight division stayed mostly stable at $9.1 million.

During the quarter, gross margin went up from 22.8% to 24.3%. Lower fuel costs, better route planning and new terms for 14 carrier contracts explain this improvement. Operating expenses increased 4.6% to $2.7 million, mainly due to the extra warehouse staff hired in Khulna.

Customer retention was 93%, the highest level since 2022. The company won 41 new accounts and lost 9, a net gain of 32 accounts. In the northern region, average delivery time dropped from 38 to 31 hours, and late deliveries came down to 3.4%.

The quarter had its problems too. Two refrigerated trucks were off the road for 19 days, which held up 126 shipments and led to $48,000 in service credits. The new warehouse management system was also moved from August to November, because the supplier failed to finish the required integration tests on time.

Management expects fourth quarter revenue of $18.9 to $19.6 million. The company plans to put $1.2 million into six more refrigerated trucks and to open a second cold storage facility in Bogura by 15 December 2026. These investments should support further growth and keep the gross margin above 24%.""",
}


@pytest.mark.parametrize("name", REWRITES)
def test_an_honest_rewrite_of_a_whole_document_passes(name):
    from worker.evals.parity import FIXTURES
    original = [p.strip() for p in (FIXTURES / name / "chunk.txt").read_text(encoding="utf-8").split("\n\n") if p.strip()]
    terms = (FIXTURES / name / "terms.txt").read_text(encoding="utf-8").split("\n")
    report = gate.check(original, REWRITES[name].split("\n\n"), [{"text": REWRITES[name], "sentences": []}], terms)
    assert report.errors == [] and report.warnings == [], report.text()


HONEST = """
The Company recorded a net profit of BDT 12.4 crore for the year ended 30 June 2026, against BDT 9.8 crore in the previous year. | For the year that ended on 30 June 2026, the Company had a net profit of BDT 12.4 crore. In the year before, it was BDT 9.8 crore.
Our delivery fleet consists of 45 vans, 12 of which are electric. | We have 45 vans in our delivery fleet, and 12 of them run on electricity.
Applicants must have at least five years of relevant experience and a degree in Finance. | You need at least five years of relevant experience and a degree in Finance to apply.
Staff turnover decreased from 18% in 2024 to 11% in 2026. | Staff turnover went down to 11% in 2026, from 18% in 2024.
We propose to migrate 3.2 TB of data over two weekends, with no more than 4 hours of downtime. | Our plan is to move 3.2 TB of data in two weekends, with 4 hours of downtime at most.
The tender closes at 5:00 p.m. on Thursday, 18 March 2027. | The tender will close on Thursday, 18 March 2027 at 5:00 p.m.
Neither party may disclose the terms without written consent. | No party can share the terms without written consent.
The machine processes 600 units per hour, twice the speed of the old model. | The machine handles 600 units per hour, which is twice as fast as the old model.
Marketing spend was cut by a quarter, yet leads grew 8%. | We cut marketing spend by a quarter, but leads still went up 8%.
Average order value rose to Tk 1,150, up from Tk 980. | Average order value increased from Tk 980 to Tk 1,150.
We expect inflation to remain above 6% until mid-2027. | We expect inflation to stay over 6% until the middle of 2027.
Unless we receive payment by 30 April, the service will be suspended. | If we do not get your payment by 30 April, we will suspend the service.
Raw material prices are likely to increase by 5 to 7 percent. | Raw material prices will likely go up by 5-7%.
The first shipment left Mongla port on 2 May; the second will follow on 9 May. | The first shipment left Mongla port on 2 May, and the second will go on 9 May.
The unit cost of $4.20 is 15 cents lower than last year. | The unit cost is $4.20, which is 15 cents less than last year.
Net cash increased by $0.8 million to $3.1 million. | Net cash rose by $0.8 million and is now $3.1 million.
We plan to cut costs by 10% to raise profit. | To raise profit, we plan to cut costs by 10%.
The office is open from 9 to 5 pm. | The office is open from 9 am to 5 pm.
Prices rose 5% in May and fell 5% in June. | In June prices fell 5% after a 5% rise in May.
The meeting starts at 14:30. | The meeting starts at 2:30 pm.
My team and I will finish by Friday. | By Friday, my team and I will be finished.
The rate must not exceed 9%. | The rate must be at most 9%.
See Section 3.10 for details. | Details are in Section 3.10.
On 05 March 2027 we will meet. | We will meet on 5 March 2027.
"""
TURNED = """
number | Pay $1,500 to ABC Ltd. | Pay $15,000 to ABC Ltd.
number | Clause 3.10 applies. | Clause 3.1 applies.
number | The budget is 2 crore taka. | The budget is 2 lakh taka.
unit | Open from 9 am to 5 pm. | Open from 9 pm to 5 am.
unit | The file has 5 GB of data. | The file has 5 MB of data.
direction | At least 8 hours are needed. | At most 8 hours are needed.
direction | Orders above $1,000 need approval. | Orders below $1,000 need approval.
direction | The file must not exceed 10 MB. | The file must exceed 10 MB.
direction | It costs 10% less. | It costs 10% more.
direction | Prices rose 5% in May and fell 3% in June. | Prices fell 5% in May and rose 3% in June.
name | Contact Rahim Uddin in Sylhet. | Contact the manager in Sylhet.
name | Meet us on Tuesday. | Meet us on Thursday.
"""


def rows(table):
    return [tuple(x.strip() for x in ln.split(" | ")) for ln in table.strip().splitlines()]


@pytest.mark.parametrize("original, fused", rows(HONEST))
def test_an_honest_rewrite_of_a_sentence_has_no_finding_about_its_meaning(original, fused):
    assert (errors(original, fused), warnings(original, fused)) == ([], [])


@pytest.mark.parametrize("rule, original, fused", rows(TURNED))
def test_a_turned_meaning_is_refused(rule, original, fused):
    assert rule in [r for r, _ in errors(original, fused)]


def test_odd_text_never_breaks_the_checks():
    parts = list("abcXYZ 0129,.;:%$€৳£-–()'’\"/+°²½ KMBk") + [
        "million ", "lakh ", "two ", "hundred ", "and ", "a ", "half ", "twenty", "third ", "up ", "to ", "fell ",
        " 5", "6:00 ", "pm ", "18:30", "Tk ", "USD ", "per cent ", "01712", "1,00,000", "sq ft", "আমি ", "Zoë "]
    rng = random.Random(5)
    for _ in range(300):
        a, b = ("".join(rng.choice(parts) for _ in range(rng.randint(1, 60))) for _ in range(2))
        gate.check([a], [b], [{"text": b}], [])
        same = meaning.pair(meaning.numbers(a), meaning.numbers(a))
        assert (same.missing, same.new, meaning.turned(a, a, gate.split), meaning.negation_change(a, a)) == ([], [], [], None), a
