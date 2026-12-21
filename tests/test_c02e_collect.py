"""Bảo vệ xuất COCO ngoại tuyến, khóa bài nộp và hồi quy hình học F-03.

Offline COCO export, submission locks and F-03 geometry regressions."""

from copy import deepcopy
import io
import json
from urllib.parse import parse_qs, urlsplit
import zipfile

import pytest

from annotabench.automation import collect, experiment_binding, manifest_hash, task_plan
from annotabench.data import CLASSES, digest, file_hash, import_coco, read_json, validate, write_json
from annotabench.pipeline import evaluate_run


# Tạo manifest nhỏ có thứ tự ID khác thứ tự số để kiểm tra ánh xạ.
def reference_data():
    return dict(
        images=[dict(id=i, file_name=f"frame_{i}.jpg", width=100, height=80) for i in (7, 3)],
        categories=[dict(id=i, name=name) for i, name in enumerate(CLASSES, 1)],
        annotations=[dict(id=1, image_id=7, category_id=1, bbox=[10, 10, 20, 20])],
    )


# Đảo bảng và dùng ID phía máy chủ để buộc luồng import chuẩn hóa lại.
def coco_export(images):
    # Deliberately reverse both tables and use unrelated server-assigned IDs.
    categories = [dict(id=10 + i, name=name) for i, name in enumerate(CLASSES)]
    exported_images = [dict(im, id=101 + i) for i, im in enumerate(reversed(images))]
    annotations = [dict(id=900, image_id=im['id'], category_id=category['id'],
                        bbox=[category['id'], im['id'] - 100, 20, 20], iscrowd=0)
                   for im in exported_images for category in categories]
    return dict(images=exported_images, categories=categories[::-1], annotations=annotations)


# CVAT giả nghiêm ngặt: yêu cầu ngoài dự kiến phải thất bại tại chỗ.
class FakeCVAT:
    """Strict fake: unexpected requests fail instead of reaching any service."""

    url = 'https://cvat.example.test'

    def __init__(self, plan):
        self.exports = {i: coco_export(spec['images']) for i, spec in enumerate(plan, 1)}
        self.annotations = {i: dict(version=1, shapes=[dict(id=i)], tags=[], tracks=[])
                            for i in self.exports}
        self.completed = set(self.exports)
        self.calls = []
        self.waited = []
        self.downloaded = {}
        self.result_url = True
        self.members = ['annotations/instances_default.json']
        self.edit_on_download = None

    def list(self, path):
        parsed = urlsplit(path)
        assert parsed.path == '/api/jobs'
        query = parse_qs(parsed.query)
        assert query['page_size'] == ['100']
        task_id = int(query['task_id'][0])
        return [dict(id=task_id * 10, state='completed' if task_id in self.completed else 'new')]

    def request(self, method, path, *, raw=False):
        self.calls.append((method, path, raw))
        if path.startswith('/downloads/'):
            assert method == 'GET' and raw
            task_id = int(path.rsplit('/', 1)[1])
            content = io.BytesIO()
            with zipfile.ZipFile(content, 'w') as archive:
                archive.writestr('README.txt', 'synthetic offline COCO 1.0 fixture')
                for name in self.members:
                    archive.writestr(name, json.dumps(self.exports[task_id]))
            self.downloaded[task_id] = content.getvalue()
            if task_id == self.edit_on_download:
                self.annotations[task_id]['version'] += 1
            return content.getvalue()
        task_id = int(path.split('/')[3])
        if path.endswith('/annotations/'):
            assert method == 'GET' and not raw
            return deepcopy(self.annotations[task_id])
        assert method == 'POST' and not raw
        assert path == f'/api/tasks/{task_id}/dataset/export?format=COCO%201.0&save_images=false'
        return dict(rq_id=f'export-{task_id}')

    def wait(self, rq_id):
        assert rq_id.startswith('export-')
        self.waited.append(rq_id)
        return dict(result_url=f'/downloads/{rq_id.removeprefix("export-")}') if self.result_url else {}

    @property
    def export_calls(self):
        return [call for call in self.calls if call[0] == 'POST']


# Dựng kế hoạch và dữ liệu xuất cô lập cho các kịch bản khóa thu bài.
@pytest.fixture
def collection(tmp_path):
    reference = reference_data()
    assignment = dict(assignments=[dict(image_id=im['id'], file_name=im['file_name'],
                                        manual='A1', ai_assisted='A2') for im in reference['images']])
    plan = task_plan(reference, assignment, 'pilot')
    client = FakeCVAT(plan)
    prediction = deepcopy(reference)
    for annotation in prediction['annotations']:
        annotation['score'] = .8
    write_json(tmp_path / 'ai_prelabel.json', prediction)
    state = dict(tasks={s['key']: dict(id=i) for i, s in enumerate(plan, 1)},
                 binding=experiment_binding(reference, prediction, plan, client.url))
    return client, reference, plan, state, tmp_path / 'submissions'


# Thu ZIP, chụp sớm và khóa lặp lại phải giữ nguyên bài đã thu.
def test_collect_full_zip_and_early_snapshot_then_idempotent_lock(collection):
    client, reference, plan, _, output = collection
    client.completed.remove(2)
    assert collect(*collection)['status'] == 'waiting_for_human_submissions'
    snapshot_path = output / 'task_snapshots' / f"{plan[0]['key']}.annotations.json"
    early_bytes = snapshot_path.read_bytes()
    assert not client.export_calls
    client.completed.add(2)
    assert collect(*collection)['status'] == 'human_submissions_collected'
    assert snapshot_path.read_bytes() == early_bytes
    expected_files = {'manual.json', 'ai_assisted.json'}
    for task_id, spec in enumerate(plan, 1):
        expected_files.update({f"{spec['key']}.zip", f"{spec['key']}.json"})
        assert (output / f"{spec['key']}.zip").read_bytes() == client.downloaded[task_id]
        assert read_json(output / f"{spec['key']}.json") == client.exports[task_id]
        with zipfile.ZipFile(output / f"{spec['key']}.zip") as archive:
            assert json.loads(archive.read('annotations/instances_default.json')) == client.exports[task_id]
    assert client.waited == ['export-1', 'export-2']
    assert len(client.export_calls) == len(plan)
    for workflow in ('manual', 'ai_assisted'):
        normalized = validate(read_json(output / f'{workflow}.json'), reference)
        assert normalized['images'] == reference['images']
        assert {(a['image_id'], a['category_id']) for a in normalized['annotations']} == {
            (im['id'], category) for im in reference['images'] for category in range(1, len(CLASSES) + 1)}
        # Distinct geometry makes swapped filename/class mappings observable.
        exported = client.exports[1 if workflow == 'manual' else 2]
        names = {im['id']: im['file_name'] for im in exported['images']}
        classes = {c['id']: c['name'] for c in exported['categories']}
        reference_ids = {im['file_name']: im['id'] for im in reference['images']}
        assert {(a['image_id'], a['category_id'], tuple(a['bbox'])) for a in normalized['annotations']} == {
            (reference_ids[names[a['image_id']]], CLASSES.index(classes[a['category_id']]) + 1, tuple(a['bbox']))
            for a in exported['annotations']}
        ids = [a['id'] for a in normalized['annotations']]
        assert all(type(i) is int and i >= 1 for i in ids)
        assert len(ids) == len(set(ids)) == len(reference['images']) * len(CLASSES)
    lock = read_json(output / 'collection.json')
    assert lock['reference_sha256'] == digest(reference)
    assert lock['manifest_sha256'] == manifest_hash(reference)
    assert lock['annotation_snapshots'] == {s['key']: digest(client.annotations[i])
                                            for i, s in enumerate(plan, 1)}
    assert lock['file_hashes'] == {name: file_hash(output / name) for name in expected_files}
    assert 'task_snapshots' not in lock['file_hashes']
    originals = {p.name: p.read_bytes() for p in output.iterdir() if p.is_file()}
    calls = deepcopy(client.export_calls)
    assert collect(*collection)['status'] == 'human_submissions_collected'
    assert client.export_calls == calls
    assert {p.name: p.read_bytes() for p in output.iterdir() if p.is_file()} == originals


# Phát hiện sửa nhãn giữa lúc xuất và sau khóa, tránh chấp nhận bài thay đổi.
def test_edit_during_export_never_creates_lock(collection):
    collection[0].edit_on_download = 1
    with pytest.raises(ValueError, match='edited during export'):
        collect(*collection)
    assert not (collection[-1] / 'collection.json').exists()


def test_cvat_edit_after_lock_preserves_exports(collection):
    collect(*collection)
    originals = {p.name: p.read_bytes() for p in collection[-1].iterdir() if p.is_file()}
    collection[0].annotations[1]['version'] += 1
    with pytest.raises(ValueError, match='changed after submission lock'):
        collect(*collection)
    assert len(collection[0].export_calls) == 2
    assert {p.name: p.read_bytes() for p in collection[-1].iterdir() if p.is_file()} == originals


@pytest.mark.parametrize('name', ['manual.json', 'manual_A1.zip'])
def test_locked_artifact_tampering(collection, name):
    collect(*collection)
    path = collection[-1] / name
    path.write_bytes(path.read_bytes() + b' ')
    with pytest.raises(ValueError, match='Collected submission artifact changed'):
        collect(*collection)
    assert len(collection[0].export_calls) == 2


def test_manifest_change_after_lock(collection):
    collect(*collection)
    collection[3].pop('binding')  # Exercise the collection manifest gate independently.
    collection[1]['images'][0]['sha256'] = 'changed-image-checksum'
    with pytest.raises(ValueError, match='different manifest'):
        collect(*collection)


def test_experiment_binding_change_after_lock(collection):
    collect(*collection)
    collection[3]['binding']['server'] = 'https://other.example.test'
    with pytest.raises(ValueError, match='Collection experiment binding changed'):
        collect(*collection)


# Dữ liệu thu kiểu cũ chỉ hợp lệ khi khớp bản reference lưu trữ.
@pytest.mark.parametrize('archive_case', ['matching', 'missing', 'corrupt', 'different_manifest'])
def test_legacy_collection_requires_matching_reference_archive(collection, archive_case):
    collect(*collection)
    client, reference, _, state, output = collection
    path = output / 'collection.json'
    lock = read_json(path)
    del lock['manifest_sha256']
    write_json(path, lock)
    archive = output.parent / 'references' / f"{lock['reference_sha256']}.json"
    if archive_case != 'missing':
        archived = deepcopy(reference)
        if archive_case == 'corrupt':
            archived['annotations'] = []
        write_json(archive, archived)
    if archive_case == 'different_manifest':
        state.pop('binding')
        reference['images'][0]['file_name'] = 'changed.jpg'
    if archive_case == 'matching':
        assert collect(*collection)['status'] == 'human_submissions_collected'
    else:
        message = 'different manifest' if archive_case == 'different_manifest' else 'archived original reference'
        with pytest.raises(ValueError, match=message):
            collect(*collection)
    assert len(client.export_calls) == 2


def test_export_without_download_url(collection):
    collection[0].result_url = False
    with pytest.raises(RuntimeError, match='no download URL'):
        collect(*collection)
    assert not (collection[-1] / 'collection.json').exists()


# Kiểm tra cấu trúc gói xuất và bảo toàn đầy đủ ảnh của task.
@pytest.mark.parametrize('members', [[], ['annotations/instances_default.json', 'annotations/instances_other.json']])
def test_export_requires_exactly_one_coco_member(collection, members):
    collection[0].members = members
    with pytest.raises(ValueError, match='Expected one COCO annotations file'):
        collect(*collection)
    assert not (collection[-1] / 'collection.json').exists()


@pytest.mark.parametrize('change', ['rename', 'missing'])
def test_export_must_preserve_task_images(collection, change):
    exported = collection[0].exports[1]
    if change == 'rename':
        exported['images'][0]['file_name'] = 'renamed.jpg'
    else:
        exported['images'].pop()
    with pytest.raises(ValueError, match='changed filenames or lost images'):
        collect(*collection)
    assert not (collection[-1] / 'collection.json').exists()


# Ảnh không có bbox vẫn phải đi qua thu bài và đánh giá.
@pytest.mark.parametrize('empty_workflows', [('manual',), ('ai_assisted',), ('manual', 'ai_assisted')])
def test_zero_bbox_images_survive_collect_validate_and_evaluate(collection, empty_workflows, tmp_path):
    client, reference, plan, _, output = collection
    for i, spec in enumerate(plan, 1):
        if spec['workflow'] in empty_workflows:
            client.exports[i]['annotations'] = []
        else:
            # Keep one empty image even in the workflow with detections.
            first = client.exports[i]['images'][0]['id']
            client.exports[i]['annotations'] = [a for a in client.exports[i]['annotations'] if a['image_id'] == first]
    assert collect(*collection)['status'] == 'human_submissions_collected'
    predictions = {w: validate(read_json(output / f'{w}.json'), reference)
                   for w in ('manual', 'ai_assisted')}
    for workflow in empty_workflows:
        assert predictions[workflow]['annotations'] == []
    assert all(p['images'] == reference['images'] for p in predictions.values())
    predictions['ai_prelabel'] = read_json(output.parent / 'ai_prelabel.json')
    run = evaluate_run(reference, predictions, tmp_path / 'runs',
                       dict(data_kind='synthetic_fixture', tie_seeds=[17], bootstrap_samples=5))
    result = read_json(run / 'result.json')
    assert set(result['metrics']) == {'manual', 'ai_prelabel', 'ai_assisted'}
    for workflow in ('manual', 'ai_assisted'):
        assert read_json(run / f'{workflow}.json') == predictions[workflow]
        assert len(result['metrics'][workflow]['per_image']) == len(reference['images'])


# Đối chiếu import với validate ở biên ảnh, hình học lỗi và cờ crowd/ignore.
@pytest.mark.parametrize('bbox', [[0, 0, 100, 80], [90, 70, 10, 10], [90, 70, 10.0005, 10.0005]])
def test_f03_accepted_boundaries_survive_import_and_validate(bbox):
    reference = reference_data()
    exported = coco_export(reference['images'])
    exported['annotations'] = [dict(exported['annotations'][0], bbox=bbox)]
    normalized = import_coco(reference, [exported])
    assert validate(normalized, reference) is normalized
    assert normalized['annotations'][0]['bbox'] == bbox


@pytest.mark.parametrize('bbox', [
    [-.01, 0, 10, 10], [0, -.01, 10, 10], [90, 0, 10.009, 10], [0, 70, 10, 10.009],
    [0, 0, 0, 10], [0, 0, -1, 10], [0, 0, 10, 0], [0, 0, 10, -1],
    [float('nan'), 0, 10, 10], [0, float('inf'), 10, 10],
    [0, 0, float('inf'), 10], [0, 0, 10, float('nan')],
])
def test_f03_invalid_geometry_is_rejected_by_import_and_validate(bbox):
    reference = reference_data()
    exported = coco_export(reference['images'])
    exported['annotations'] = [dict(exported['annotations'][0], bbox=bbox)]
    with pytest.raises(ValueError, match='Non-finite coordinates|Invalid or out-of-bounds bbox'):
        import_coco(reference, [exported])
    invalid = deepcopy(reference)
    invalid['annotations'][0]['bbox'] = bbox
    with pytest.raises(ValueError, match='Non-finite coordinates|Invalid or out-of-bounds bbox'):
        validate(invalid, reference)


@pytest.mark.parametrize('flag', ['iscrowd', 'ignore'])
def test_crowd_and_ignore_are_rejected_by_import_and_validate(flag):
    reference = reference_data()
    exported = coco_export(reference['images'])
    exported['annotations'][0][flag] = 1
    with pytest.raises(ValueError, match='crowd/ignore'):
        import_coco(reference, [exported])
    invalid = deepcopy(reference)
    invalid['annotations'][0][flag] = 1
    with pytest.raises(ValueError, match='crowd/ignore'):
        validate(invalid, reference)


# Không cho manifest, taxonomy hoặc tên ảnh trùng làm sai ánh xạ export.
@pytest.mark.parametrize('change,message', [
    ('width', 'Image dimensions changed'), ('height', 'Image dimensions changed'),
    ('duplicate', 'Unexpected or duplicate export image'),
    ('extra', 'Unexpected or duplicate export image'), ('missing', 'Missing 1 completed images'),
    ('class', 'is not in list'),
])
def test_import_coco_rejects_manifest_and_taxonomy_drift(change, message):
    reference = reference_data()
    exported = coco_export(reference['images'])
    exported['annotations'] = []
    if change in ('width', 'height'):
        exported['images'][0][change] += 1
    elif change == 'duplicate':
        exported['images'].append(dict(exported['images'][0], id=999))
    elif change == 'extra':
        exported['images'].append(dict(id=999, file_name='extra.jpg', width=100, height=80))
    elif change == 'missing':
        exported['images'].pop()
    else:
        exported['categories'][0]['name'] = 'rider'
    with pytest.raises(ValueError, match=message):
        import_coco(reference, [exported])


def test_import_coco_rejects_duplicate_filename_across_exports():
    reference = reference_data()
    exported = coco_export(reference['images'])
    with pytest.raises(ValueError, match='Unexpected or duplicate export image'):
        import_coco(reference, [exported, deepcopy(exported)])
