"""Bảo vệ snapshot AI đầy đủ cho AP và snapshot seed theo ngưỡng vận hành.

Synthetic coverage for immutable full and operating prelabel snapshots."""
from copy import deepcopy
import csv
import sys

import pytest

import annotabench.automation as automation
import annotabench.pipeline as pipeline
from annotabench.data import WORKFLOWS, digest, file_hash, read_json, write_json
from test_automation import FakeCVAT, sample
from test_c02f_final_lock import workspace
from test_c02e_collect import FakeCVAT as ExportCVAT


# Dựng hai mức confidence để phân biệt bộ đầy đủ với bộ seed đã lọc.
@pytest.fixture
def snapshots():
    reference, assignment = sample()
    reference['annotations'] = [dict(id=1, image_id=1, category_id=1, bbox=[10, 10, 20, 20])]
    full = deepcopy(reference)
    full['info'] = dict(source='synthetic')
    full['annotations'] = [dict(reference['annotations'][0], id=7, score=.3),
                           dict(id=9, image_id=2, category_id=1, bbox=[40, 40, 20, 20], score=.1)]
    return reference, full, assignment


# Lọc phải tạo bản sao độc lập và giữ ảnh kể cả khi không còn hộp.
def test_filter_copy_and_empty_images(snapshots):
    reference, full, _ = snapshots
    original = deepcopy(full)
    filtered = pipeline.filter_predictions(full, reference, .3)
    assert filtered['annotations'] == [dict(full['annotations'][0], id=1)]
    assert filtered['images'] == full['images']
    assert filtered['categories'] == full['categories']
    assert filtered['info'] == dict(source='synthetic', filtered_min_conf=.3)
    filtered['images'][0]['file_name'] = 'changed.jpg'
    filtered['annotations'][0]['bbox'][0] = 0
    filtered['info']['source'] = 'changed'
    assert full == original
    assert [a['id'] for a in pipeline.filter_predictions(full, reference, .05)['annotations']] == [1, 2]
    assert len(pipeline.filter_predictions(full, reference, .9)['images']) == 2


@pytest.mark.parametrize('value', [True, False, 0, -.1, 1.5, float('nan'), float('inf'), '0.3', None])
def test_filter_invalid_threshold(snapshots, value):
    with pytest.raises(ValueError):
        pipeline.filter_predictions(snapshots[1], snapshots[0], value)


# Validate cả trước và sau lọc để không che giấu dữ liệu lỗi.
def test_filter_validates_input_and_output(snapshots, monkeypatch):
    reference, full, _ = snapshots
    calls = []
    original = pipeline.validate
    def checked(*args, **kwargs):
        calls.append(kwargs)
        return original(*args, **kwargs)
    monkeypatch.setattr(pipeline, 'validate', checked)
    pipeline.filter_predictions(full, reference, 1)
    assert calls == [dict(require_scores=True), dict(require_scores=True)]
    del full['annotations'][0]['score']
    with pytest.raises(ValueError):
        pipeline.filter_predictions(full, reference, .3)


# Đối chiếu miền giá trị của ngưỡng seed với ngưỡng suy luận.
@pytest.mark.parametrize('settings,expected', [({}, None), ({'cvat_seed_conf': None}, None),
    ({'conf': .05, 'cvat_seed_conf': .05}, .05), ({'conf': .05, 'cvat_seed_conf': .3}, .3),
    ({'cvat_seed_conf': 1}, 1.)])
def test_seed_conf_valid(settings, expected):
    assert automation.validate_seed_conf(settings) == expected


@pytest.mark.parametrize('value', [.01, 0, -.1, 1.5, True, False, float('nan'), float('inf'), '0.3'])
def test_seed_conf_invalid(value):
    with pytest.raises(ValueError):
        automation.validate_seed_conf(dict(conf=.05, cvat_seed_conf=value))


# Chỉ suy luận một lần rồi lọc seed, giữ cache đầy đủ không thay đổi.
def test_infer_once_filters_settings_and_preserves_cache(tmp_path, snapshots, monkeypatch):
    reference, full, _ = snapshots
    weights = tmp_path / 'weights.pt'
    weights.write_bytes(b'fixture')
    output = tmp_path / 'ai_prelabel.json'
    settings = dict(conf=.05, nms_iou=.7, imgsz=640, device='cpu', seed=17, cvat_seed_conf=.3)
    calls = []
    def infer(ref, images, model, destination, conf, nms_iou, imgsz, device, seed):
        calls.append(conf)
        write_json(destination, full)
        write_json(destination + '.metadata.json', dict(manifest_sha256=digest(ref['images']),
            predictions_sha256=digest(full), model_sha256=file_hash(model),
            config=dict(conf=conf, iou=nms_iou, imgsz=imgsz, device=device, seed=seed)))
    monkeypatch.setattr(pipeline, 'infer', infer)
    assert automation.infer_once(reference, settings, output, tmp_path, weights) == full
    assert automation.infer_once(reference, settings, output, tmp_path, weights) == full
    assert calls == [.05]
    with pytest.raises(ValueError):
        automation.infer_once(reference, dict(settings, cvat_seed_conf=.01), output, tmp_path, weights)


# Đồng bộ và thu bài phải ràng buộc đúng snapshot seed đã sử dụng.
@pytest.mark.parametrize('settings', [{}, {'cvat_seed_conf': None}, {'conf': .05, 'cvat_seed_conf': .3}])
def test_sync_collect_binding(tmp_path, snapshots, settings):
    reference, full, assignment = snapshots
    seed = automation.seed_prelabel(reference, full, settings)
    dual = settings.get('cvat_seed_conf') is not None
    if not dual:
        assert seed is full
    spec = next(s for s in automation.task_plan(reference, assignment, 'pilot') if s['key'] == 'ai_assisted_A2')
    plan = [spec]
    client = FakeCVAT(spec)
    state = automation.synchronize(client, reference, seed, plan, tmp_path / 'state.json', tmp_path)
    write_json(tmp_path / 'ai_prelabel.json', full)
    if dual:
        write_json(tmp_path / 'ai_prelabel_seed.json', seed)
    assert state['binding'] == dict(manifest_sha256=automation.manifest_hash(reference),
        assignment_sha256=digest([{k: spec[k] for k in ('key', 'workflow', 'annotator', 'images', 'block')}]),
        prelabel=digest(seed), server=client.url)
    assert len(client.writes[0]['shapes']) == 1
    assert automation.collect(client, reference, plan, state, tmp_path / 'submissions')['status'].startswith('waiting')
    explicit = tmp_path / 'explicit.json'
    write_json(explicit, seed)
    automation.collect(client, reference, plan, state, tmp_path / 'submissions', prelabel_path=explicit)
    if dual:
        write_json(tmp_path / 'ai_prelabel_seed.json', full)
        with pytest.raises(ValueError, match='binding changed'):
            automation.collect(client, reference, plan, state, tmp_path / 'submissions')


# Tách AP đầy đủ khỏi chỉ số vận hành và giữ tương thích chế độ một ngưỡng.
def test_evaluate_full_ap_operating_and_legacy_identity(tmp_path, snapshots):
    reference, full, _ = snapshots
    reference = deepcopy(reference)
    reference['annotations'].append({k: v for k, v in dict(full['annotations'][1], id=2).items() if k != 'score'})
    seed = pipeline.filter_predictions(full, reference, .3)
    predictions = dict(manual=reference, ai_assisted=seed, ai_prelabel=full)
    config = dict(data_kind='synthetic_fixture', tie_seeds=[17], bootstrap_samples=2)
    legacy = read_json(pipeline.evaluate_run(reference, predictions, tmp_path, config) / 'result.json')
    result = read_json(pipeline.evaluate_run(reference, predictions, tmp_path, config, prelabel_seed=seed) / 'result.json')
    assert 'prelabel_seed' not in legacy['provenance']
    assert legacy['ai_prelabel_operating'] is None
    assert legacy['correction']['initial_boxes'] == 2
    assert 'baseline' not in legacy['correction']
    assert result['provenance']['prelabel_seed'] == digest(seed)
    assert result['metrics']['ai_prelabel'] == legacy['metrics']['ai_prelabel']
    assert result['metrics']['ai_prelabel']['coco_ap']['map_50_95'] > pipeline.coco_ap(reference, seed)['map_50_95']
    assert result['ai_prelabel_operating'] == pipeline.quality(reference, seed)
    assert result['correction']['baseline'] == 'cvat_seed_snapshot'
    assert result['correction']['initial_boxes'] == 1
    assert result['correction']['deleted'] == 0
    invalid = deepcopy(seed)
    del invalid['annotations'][0]['score']
    with pytest.raises(ValueError):
        pipeline.evaluate_run(reference, predictions, tmp_path, config, prelabel_seed=invalid)


@pytest.mark.parametrize('value', [.01, 0, 1.1, True, 'invalid'])
def test_final_lock_rejects_invalid_seed(workspace, value):
    base, reference, client = workspace
    path = base / 'configs/automation.json'
    config = read_json(path)
    config['inference']['cvat_seed_conf'] = value
    write_json(path, config)
    response = client.post('/automation/final-lock', json=dict(confirmed=True, reviewer='A5'))
    assert response.status_code == 422
    assert 'cvat_seed_conf' in response.json()['detail']
    with pytest.raises(ValueError, match='cvat_seed_conf'):
        automation.verify_final_lock(base / 'missing.json', config, reference, base / 'artifacts/data/assignments.json')


# Khóa Final phải đóng băng cả cấu hình ngưỡng seed.
def test_final_lock_freezes_seed(workspace):
    base, reference, client = workspace
    path = base / 'configs/automation.json'
    config = read_json(path)
    config['inference']['cvat_seed_conf'] = .3
    write_json(path, config)
    assert client.post('/automation/final-lock', json=dict(confirmed=True, reviewer='A5')).status_code == 200
    config['weights'] = str(base / config['weights'])
    args = (base / 'artifacts/automation/final-lock.json', config, reference,
            base / 'artifacts/data/assignments.json', base / 'configs/benchmark.json', base / 'docs/annotation-guide.md')
    automation.verify_final_lock(*args)
    config['inference']['cvat_seed_conf'] = .4
    with pytest.raises(ValueError, match='inference'):
        automation.verify_final_lock(*args)


def test_cli_evaluate_seed(tmp_path, snapshots, monkeypatch):
    from annotabench import cli
    reference, full, _ = snapshots
    seed = pipeline.filter_predictions(full, reference, .3)
    argv = ['annotabench', 'evaluate', '--output', str(tmp_path / 'runs')]
    for flag, value in [('reference', reference), ('manual', reference), ('ai-assisted', seed),
                        ('ai-prelabel', full), ('prelabel-seed', seed),
                        ('config', dict(data_kind='synthetic_fixture', tie_seeds=[17], bootstrap_samples=2))]:
        path = tmp_path / (flag + '.json')
        write_json(path, value)
        argv.extend(['--' + flag, str(path)])
    monkeypatch.setattr(sys, 'argv', argv)
    cli.main()
    result = read_json(next((tmp_path / 'runs').glob('*/result.json')))
    assert result['ai_prelabel_operating'] == pipeline.quality(reference, seed)
    assert result['correction']['baseline'] == 'cvat_seed_snapshot'


# Kiểm tra luồng Final xuyên suốt với hai snapshot có vai trò riêng.
@pytest.mark.parametrize('mode', ['absent', 'null', 'dual'])
def test_main_final_infers_once_seeds_collects_and_evaluates(workspace, snapshots, monkeypatch, mode):
    """Run the real orchestration and evaluator against offline model/CVAT fakes."""
    base, reference, http = workspace
    _, full, assignment = snapshots
    config_path = base / 'configs/automation.json'
    settings = dict(conf=.05, nms_iou=.7, imgsz=640, device='cpu', seed=17)
    if mode != 'absent':
        settings['cvat_seed_conf'] = .3 if mode == 'dual' else None
    write_json(config_path, dict(weights='weights.pt', inference=settings))
    assert http.post('/automation/final-lock', json=dict(confirmed=True, reviewer='A5')).status_code == 200
    plan = automation.task_plan(reference, assignment, 'final')
    seed = automation.seed_prelabel(reference, full, settings)

    class OfflineCVAT(ExportCVAT):
        def __init__(self):
            super().__init__(plan)
            self.completed.clear()
            self.writes = []
            self.tasks = {i: dict(id=i, name=s['name'], size=len(s['images'])) for i, s in enumerate(plan, 1)}
            self.annotations = {i: dict(version=0, shapes=[], tags=[], tracks=[]) for i in self.tasks}
            for i, spec in enumerate(plan, 1):
                prediction = seed if spec['workflow'] == 'ai_assisted' else reference
                self.exports[i] = dict(images=deepcopy(spec['images']), categories=deepcopy(reference['categories']),
                    annotations=[deepcopy(a) for a in prediction['annotations'] if a['image_id'] in {im['id'] for im in spec['images']}])

        def list(self, path):
            if path.startswith('/api/tasks?'):
                return list(self.tasks.values())
            if path.startswith('/api/labels?'):
                return reference['categories']
            return super().list(path)

        def request(self, method, path, data=None, **kwargs):
            if path == '/api/users/self':
                return dict(username='fixture')
            if path.startswith('/api/tasks/'):
                task_id = int(path.split('/')[3])
                if path.endswith('/data/meta'):
                    return dict(frames=[dict(name=im['file_name']) for im in plan[task_id - 1]['images']])
                if method == 'PUT':
                    assert path.endswith('/annotations/')
                    self.writes.append(deepcopy(data))
                    self.annotations[task_id] = deepcopy(data)
                    return data
                if path == f'/api/tasks/{task_id}':
                    return self.tasks[task_id]
            return super().request(method, path, **kwargs)

    client = OfflineCVAT()
    monkeypatch.setattr(automation, 'CVAT', lambda *args: client)
    inference_calls = []
    def infer(ref, images, weights, output, conf, nms_iou, imgsz, device, seed):
        inference_calls.append(conf)
        write_json(output, full)
        write_json(output + '.metadata.json', dict(manifest_sha256=digest(ref['images']),
            predictions_sha256=digest(full), model_sha256=file_hash(weights), inference_seconds=.01,
            config=dict(conf=conf, iou=nms_iou, imgsz=imgsz, device=device, seed=seed)))
    monkeypatch.setattr(pipeline, 'infer', infer)
    monkeypatch.chdir(base)
    monkeypatch.setattr(sys, 'argv', ['automation', '--split', 'final', '--step', 'all'])
    automation.main()
    folder = base / 'artifacts/automation/final'
    assert inference_calls == [.05]
    assert read_json(folder / 'ai_prelabel.json') == full
    assert (folder / 'ai_prelabel_seed.json').exists() == (mode == 'dual')
    assert sum(len(write['shapes']) for write in client.writes) == len(seed['annotations'])
    state = read_json(folder / 'state.json')
    assert state['binding'] == automation.experiment_binding(reference, seed, plan, client.url)
    if mode != 'dual':
        # Legacy state migration still uses precisely the old full-snapshot binding.
        legacy = dict(tasks={}, binding=dict(reference=digest(reference), prelabel=digest(full), server=client.url))
        migrated = automation.migrate_state(legacy, reference, full, plan, client.url, folder / 'legacy-state.json')
        assert migrated['binding'] == state['binding']
    write_json(folder / 'reference_audit.json', dict(confirmed=True, reviewer='fixture_A5', reference_sha256=digest(reference)))
    with (folder / 'timings.csv').open('w', newline='', encoding='utf-8') as target:
        writer = csv.DictWriter(target, ['session_id', 'annotator', 'workflow', 'block', 'active_seconds', 'wall_seconds'])
        writer.writeheader()
        writer.writerows(dict(session_id=str(i), annotator=s['annotator'], workflow=s['workflow'], block=s['block'],
                              active_seconds=2, wall_seconds=3) for i, s in enumerate(plan))
    client.completed.update(client.tasks)
    automation.main()
    assert inference_calls == [.05]  # Second all-step uses immutable low-threshold cache.
    assert len(client.writes) == 2  # No reseeding over human submissions.
    status = read_json(folder / 'status.json')
    assert status['status'] == 'evaluated'
    result = read_json(base / status['run'] / 'result.json')
    assert result['metrics']['ai_prelabel']['coco_ap'] == pipeline.coco_ap(reference, full, seed=17)
    assert result['correction']['initial_boxes'] == len(seed['annotations'])
    assert result['correction']['deleted'] == 0
    if mode == 'dual':
        assert read_json(folder / 'ai_prelabel_seed.json') == seed
        assert result['ai_prelabel_operating'] == pipeline.quality(reference, seed)
        assert result['provenance']['config']['cvat_seed_conf'] == .3
        assert result['correction']['baseline'] == 'cvat_seed_snapshot'
        write_json(folder / 'ai_prelabel_seed.json', full)
        with pytest.raises(ValueError, match='binding changed'):
            automation.collect(client, reference, plan, state, folder / 'submissions')
        with pytest.raises(ValueError, match='Seeded prelabel snapshot changed; create a new experiment'):
            automation.main()
        assert read_json(folder / 'status.json') == status
        assert read_json(folder / 'ai_prelabel_seed.json') == full  # no regeneration after evaluation
    else:
        assert result['ai_prelabel_operating'] is None
        assert 'prelabel_seed' not in result['provenance']
        assert 'cvat_seed_conf' not in result['provenance']['config']
