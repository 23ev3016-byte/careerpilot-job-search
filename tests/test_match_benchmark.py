import json
import pytest
from scripts import match_benchmark as m
import semantic


def test_metrics_match_hand_calculation():
    got = m.metrics(['a', 'b', 'c', 'd'], {'a', 'c'})
    assert got['p@10'] == pytest.approx(.2)
    assert got['ap'] == pytest.approx((1 + 2 / 3) / 2)
    assert got['ndcg@10'] == pytest.approx((1 + .5) / (1 + 0.6309297535714575))


def test_bm25_and_fusion_order():
    profile = {'role': 'Data Analyst', 'skills': ['SQL', 'C++']}
    jobs = [{'title': 'Chef', 'description': 'Cook food'}, {'title': 'Data Analyst', 'description': 'SQL reports'}, {'title': 'Engineer', 'description': 'Write C++.'}]
    scores = semantic.bm25(profile, jobs)
    assert scores[0] == 0 and scores[1] > scores[2] > 0
    assert semantic.fuse([0, 1, 2], [1, 0, 2], [1, 2, 0]) == [1, 0, 2]


def files(tmp_path, labels, rankings):
    ids = list(rankings['rules'])
    (tmp_path / 'set.json').write_text(json.dumps({'ids': ids, 'rankings': rankings}))
    (tmp_path / 'labels.json').write_text(json.dumps(labels))
    return tmp_path / 'labels.json'


def test_score_separates_a_better_ranking_and_ignores_unsure(tmp_path, capsys):
    ids = [f'j{n:02}' for n in range(80)]
    labels = {i: 'yes' if n >= 60 else 'no' for n, i in enumerate(ids)} | {'j00': 'unsure', 'stranger': 'yes'}
    path = files(tmp_path, labels, {'rules': ids, 'reversed': ids[::-1], 'same': ids})
    result = m.score(tmp_path, path, rounds=200)
    assert '79 labels used, 20 relevant, 1 unsure' in capsys.readouterr().out
    assert result['reversed']['ap'] == pytest.approx(1) and result['reversed']['low'] > 0
    assert result['same']['low'] == result['same']['high'] == 0


def test_score_refuses_too_few_labels(tmp_path):
    ids = [f'j{n}' for n in range(20)]
    assert m.score(tmp_path, files(tmp_path, {i: 'yes' for i in ids}, {'rules': ids})) is None


def test_relevant_listings_that_are_not_shown_lower_average_precision():
    from scripts import match_benchmark as m
    assert m.metrics(['a'], {'a', 'b'})['ap'] == 0.5 and m.metrics(['a', 'b'], {'a', 'b'})['ap'] == 1
