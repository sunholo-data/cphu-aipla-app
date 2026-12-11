"""1.1.171 M4 — readability and reply-length metrics tests."""

from __future__ import annotations

from analytics.readability import lix, pooled_lix, reply_metrics


def test_reply_metrics_handles_danish_decimals_abbreviations_and_latex() -> None:
    text = (
        "Godt observeret! Tyngdeaccelerationen er f.eks. 9.82 m/s² ved Jordens overflade.\n\n"
        "$$E = m \\cdot g \\cdot h$$\n\n"
        "Hvad sker der med energien, hvis $h$ fordobles?"
    )
    m = reply_metrics(text, language="da")
    # 3 prose sentences + 1 display equation = 4 sentences.
    assert m.display_equations == 1
    assert m.sentences == 4
    assert m.questions == 1
    assert m.ends_with_question is True
    # "9.82" is not counted as a word; "Tyngdeaccelerationen" and "fordobles" are long (> 6 letters).
    assert m.long_words >= 4
    assert m.words > 10


def test_reply_metrics_counts_list_items_and_strips_markdown() -> None:
    text = (
        "Prøv disse to trin:\n"
        "- Skift **spændingen** til 4 V.\n"
        "- Aflæs [strømstyrken](https://example.com) på måleren.\n"
        "Hvad måler I?"
    )
    m = reply_metrics(text)
    assert m.list_items == 2
    assert m.questions == 1
    assert m.ends_with_question is True


def test_lix_returns_none_below_threshold_and_scores_pooled_replies() -> None:
    short = "Hvad sker der, når I skruer op for frekvensen?"
    assert lix(short) is None

    # Pooling several short replies reaches >= 40 words and yields a numeric LIX.
    replies = [
        "I har målt spændingen ved fem forskellige temperaturer i simulationen. Hvad ser I som mønster i grafen?",
        "Prøv at sammenligne hældningen før og efter faseovergangen. Hvorfor flader kurven ud under smeltningen?",
        "Tænk over hvilken energiform der ændrer sig, når temperaturen står stille under opvarmningen. Hvad tror I?",
        "Hvis I fordobler effekten på varmelegemet, ændrer smeltepunktet sig så eller kun tiden?",
    ]
    score = pooled_lix(replies)
    assert score is not None
    assert 20.0 <= score <= 70.0
