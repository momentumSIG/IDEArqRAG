"""Dataset integration checks for the canonical evaluation questions."""

from data.eval_gold_labels import GOLD_LABELS, UNLABELLED_QUESTIONS, is_labelled
from data.eval_questions import EVAL_ITEMS, get_eval_items, get_metadata


def test_radius_questions_are_integrated():
    assert len(EVAL_ITEMS) == 34

    items = get_eval_items()
    assert items[32]["input"] == {
        "question": "Yacimientos en un radio de 30 km de la capital de Jaén.",
        "tipo": "compleja",
        "idioma": "es",
        "n_articulos": 1,
    }
    assert items[33]["input"] == {
        "question": "Yacimientos en un radio de 20 km del yacimiento de Ca Na Costa.",
        "tipo": "compleja",
        "idioma": "es",
        "n_articulos": 1,
    }
    assert "Marroquíes Bajos" in items[32]["expected_output"]["ground_truth"]
    assert "Ca Na Costa" in items[33]["expected_output"]["ground_truth"]

    assert 33 in GOLD_LABELS
    assert 34 in GOLD_LABELS
    assert len(GOLD_LABELS[33]["gold_docs"]) == 10
    assert len(GOLD_LABELS[34]["gold_docs"]) == 4
    assert GOLD_LABELS[33]["verified"] is True
    assert GOLD_LABELS[34]["verified"] is True
    assert is_labelled(33)
    assert is_labelled(34)
    assert 33 not in UNLABELLED_QUESTIONS
    assert 34 not in UNLABELLED_QUESTIONS


def test_dataset_metadata_counts_the_new_questions():
    meta = get_metadata()
    assert meta["total"] == 34
    assert meta["simples"] == 17
    assert meta["complejas"] == 17
    assert meta["por_idioma"]["es"] == 20
