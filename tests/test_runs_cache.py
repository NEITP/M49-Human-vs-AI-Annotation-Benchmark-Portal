"""Run cache invalidation and response security, using isolated synthetic data."""
import json
import os

import pytest
from fastapi.testclient import TestClient
import annotabench.api as api


@pytest.fixture
def run(tmp_path, monkeypatch):
    folder = tmp_path / ('a' * 64)
    folder.mkdir()
    image = dict(id=1, file_name='image.jpg', width=320, height=240)
    for name in ['reference'] + api.WORKFLOWS:
        (folder / f'{name}.json').write_text(json.dumps(dict(
            images=[image], categories=[dict(id=8, name='custom')],
            annotations=[dict(image_id=1, category_id=8, bbox=[0, 0, 5, 5])])), encoding='utf8')
    (folder / 'result.json').write_text('{"data_kind":"synthetic_fixture"}')
    (tmp_path / 'image.jpg').write_bytes(b'image')
    monkeypatch.setattr(api, 'ROOT', tmp_path)
    monkeypatch.setattr(api, 'IMAGES', tmp_path)
    monkeypatch.setattr(api, 'identity_for_request', lambda request: dict(role='A5'))
    return folder


def test_cached_reads_and_file_does_not_call_detail(run, monkeypatch):
    reads = []
    original = api.read_json
    monkeypatch.setattr(api, 'read_json', lambda path: (reads.append(path.name), original(path))[1])
    api.images(run.name)
    data = api.detail(run.name, 1)
    assert data['categories'] == [dict(id=8, name='custom')]
    api.detail(run.name, 1)
    assert reads.count('reference.json') == 1
    for workflow in api.WORKFLOWS:
        assert reads.count(workflow + '.json') == 1
    monkeypatch.setattr(api, 'detail', lambda *args: pytest.fail('image_file called detail'))
    assert api.image_file(run.name, 1).path.name == 'image.jpg'


@pytest.mark.parametrize('name', ['reference'] + api.WORKFLOWS)
@pytest.mark.parametrize('change', ['mtime', 'size'])
def test_cache_invalidates_every_source(run, name, change):
    api.detail(run.name, 1)
    path = run / (name + '.json')
    before = path.stat()
    data = json.loads(path.read_text())
    data['annotations'][0]['category_id'] = 9 if change == 'mtime' else 999
    path.write_text(json.dumps(data), encoding='utf8')
    os.utime(path, ns=(before.st_atime_ns, before.st_mtime_ns + 1000000 if change == 'mtime' else before.st_mtime_ns))
    assert api.detail(run.name, 1)['annotations'][name][0]['category_id'] == (9 if change == 'mtime' else 999)


def test_list_cache_and_invalidation(run, monkeypatch):
    reads = []
    original = api.read_json
    monkeypatch.setattr(api, 'read_json', lambda path: (reads.append(path.name), original(path))[1])
    assert api.list_runs() == api.list_runs()
    assert reads.count('result.json') == 1
    (run / 'result.json').write_text('{"data_kind":"real"}')
    assert api.list_runs()[0]['data_kind'] == 'real'


@pytest.mark.parametrize('suffix', ['', '/metrics', '/images', '/images/1', '/images/1/file', '/images/999', '/images/999/file'])
def test_routes_still_no_store(run, suffix):
    url = '/runs' if not suffix else '/runs/' + run.name + suffix
    response = TestClient(api.app).get(url)
    assert response.status_code == (404 if '999' in suffix else 200)
    assert response.headers['cache-control'] == 'no-store'


def test_viewer_uses_optimal_matching_in_crowded_frame(run):
    # Greedy would match x=3 with x=4 and strand the second prediction.
    from annotabench.evaluation import quality
    def dataset(xs):
        return dict(images=[dict(id=1)], annotations=[
            dict(id=i, image_id=1, category_id=1, bbox=[x, 0, 10, 10])
            for i, x in enumerate(xs, 1)])
    truth, predicted = dataset([3, 7]), dataset([4, 0])
    for name, data in [("reference", truth), ("manual", predicted)]:
        (run / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    pairs = api.detail(run.name, 1)["matches"]["manual"]
    assert pairs == [[0, 1], [1, 0]]
    assert len(pairs) == quality(truth, predicted)["overall"]["tp"]
