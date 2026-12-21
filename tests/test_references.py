"""Bảo vệ revision tham chiếu, audit theo hash và khả năng giữ nguyên bài người."""

from copy import deepcopy
from pathlib import Path
from fastapi.testclient import TestClient
import pytest
from annotabench.data import digest, read_json, write_json
from annotabench.references import manifest_hash, revise_reference
from annotabench.automation import task_plan, migrate_state, synchronize, collect
from test_automation import sample, FakeCVAT


# Revision nhãn giữ task và snapshot AI nhưng phải yêu cầu audit đúng hash mới.
def test_reference_revision_preserves_tasks_and_ai_and_requires_new_audit(tmp_path, monkeypatch):
    import annotabench.api as api
    monkeypatch.setattr(api, "AUTOMATION", tmp_path / "automation")
    folder = api.AUTOMATION / "pilot"
    ref, assignment = sample()
    current = tmp_path / "data/pilot.reference.json"
    write_json(current, ref)
    plan = task_plan(ref, assignment, "pilot")
    spec = plan[0]
    client = FakeCVAT(spec)
    state_path = folder / "state.json"
    state = synchronize(client, ref, ref, [spec], state_path, tmp_path)
    http = TestClient(api.app)
    payload = dict(confirmed=True, reviewer="A5", notes="Fixture audit", reference_sha256=digest(ref))
    assert http.post("/automation/audit/pilot", json=payload).status_code == 200
    original_audit = read_json(folder / "reference_audit.json")
    assert http.post("/automation/audit/pilot", json=payload).status_code == 409
    revised = deepcopy(ref)
    revised["annotations"] = [dict(id=1,image_id=1,category_id=1,bbox=[10,10,20,20])]
    candidate = tmp_path / "candidate.json"
    write_json(candidate, revised)
    revise_reference(current, candidate, folder, "A5", "Add missed box")
    assert read_json(folder / "references" / f"{digest(ref)}.json") == ref
    assert task_plan(revised, assignment, "pilot") == plan
    synchronize(client, revised, ref, [spec], state_path, tmp_path)
    assert read_json(state_path)["tasks"] == state["tasks"]
    assert not client.writes
    assert http.post("/automation/audit/pilot", json=payload).status_code == 409
    assert http.get("/automation/status").json()["pilot"]["audit_current"] is False
    assert http.post("/automation/audit/pilot", json=dict(payload,reference_sha256=digest(revised))).status_code == 200
    assert read_json(folder / "references" / f"{digest(ref)}.audit.json") == original_audit


# Di trú trạng thái cũ phải giữ tên task và bản sao lưu.
def test_legacy_migration_keeps_task_name_and_backup(tmp_path):
    ref, assignment = sample()
    spec = task_plan(ref, assignment, "pilot")[0]
    state = dict(binding=dict(reference=digest(ref),prelabel=digest(ref),server=FakeCVAT.url),tasks={spec["key"]:dict(id=7)})
    path = tmp_path / "state.json"
    old = deepcopy(state)
    migrated = migrate_state(state, ref, ref, [spec], FakeCVAT.url, path)
    assert read_json(str(path)+".legacy.json") == old
    legacy_name = spec["name"].replace(spec["name"].split("-")[2],digest(ref)[:10])
    client = FakeCVAT(dict(spec,name=legacy_name))
    synchronize(client,ref,ref,[spec],path,tmp_path)
    assert migrated["tasks"][spec["key"]]["id"] == 7
    assert read_json(path)["tasks"][spec["key"]]["name"] == legacy_name
    changed = deepcopy(ref); changed["images"][0]["width"] = 101
    with pytest.raises(ValueError,match="Manifest"):
        synchronize(client,changed,ref,[spec],path,tmp_path)


# Đổi tập ảnh không được xem như revision nhãn cùng thí nghiệm.
def test_revision_rejects_changed_manifest(tmp_path):
    ref, _ = sample()
    write_json(tmp_path/"current.json",ref)
    changed=deepcopy(ref);changed["images"][0]["sha256"]="changed"
    write_json(tmp_path/"candidate.json",changed)
    with pytest.raises(ValueError,match="images"):
        revise_reference(tmp_path/"current.json",tmp_path/"candidate.json",tmp_path,"A5","change")
    assert read_json(tmp_path/"current.json")==ref


# Cache thu bài được giữ qua revision, còn dữ liệu bị sửa phải bị phát hiện.
def test_cached_collection_survives_reference_revision_but_rejects_tampering(tmp_path):
    ref, assignment=sample();plan=task_plan(ref,assignment,"pilot")[:1]
    spec=plan[0]
    class Complete(FakeCVAT):
        def list(self,path): return [dict(id=8,state="completed")]
    client=Complete(spec)
    output=tmp_path/"submissions";output.mkdir()
    write_json(output/"manual.json",ref)
    from annotabench.data import file_hash
    write_json(output/"collection.json",dict(manifest_sha256=manifest_hash(ref),reference_sha256=digest(ref),annotation_snapshots={spec['key']:digest(client.annotations)},file_hashes={"manual.json":file_hash(output/"manual.json")}))
    revised=deepcopy(ref);revised['annotations']=[dict(id=1,image_id=1,category_id=1,bbox=[10,10,20,20])]
    assert collect(client,revised,plan,dict(tasks={spec['key']:dict(id=7)}),output)['status']=='human_submissions_collected'
    write_json(output/"manual.json",revised)
    with pytest.raises(ValueError,match="artifact changed"):
        collect(client,revised,plan,dict(tasks={spec['key']:dict(id=7)}),output)


# Quay lại phiên bản cũ phải dùng audit của phiên bản và ghi lịch sử kích hoạt.
def test_audited_revert_uses_version_audit_and_records_each_activation(tmp_path):
    from annotabench.references import current_audit
    ref,_=sample();new=deepcopy(ref)
    new['annotations']=[dict(id=1,image_id=1,category_id=1,bbox=[1,1,10,10])]
    current=tmp_path/'current.json';candidate=tmp_path/'candidate.json'
    write_json(current,ref)
    for version in (ref,new):
        write_json(tmp_path/'references'/f'{digest(version)}.audit.json',dict(confirmed=True,reviewer='A5',reference_sha256=digest(version)))
    for version in (new,ref,new,ref):
        write_json(candidate,version)
        revise_reference(current,candidate,tmp_path,'A5','Revert fixture')
        assert current_audit(tmp_path,read_json(current))['reference_sha256']==digest(version)
    assert len(list((tmp_path/'references/revisions').glob('*.json')))==4


# Khóa Final đòi reference hiện hành đã audit và đã được dùng đánh giá.
def test_final_lock_requires_current_audited_evaluated_reference(tmp_path,monkeypatch):
    import annotabench.api as api
    monkeypatch.setattr(api,'AUTOMATION',tmp_path/'artifacts/automation')
    monkeypatch.setattr(api,'ROOT',tmp_path/'artifacts/runs')
    monkeypatch.chdir(tmp_path)
    ref,_=sample();new=deepcopy(ref)
    new['annotations']=[dict(id=1,image_id=1,category_id=1,bbox=[1,1,10,10])]
    run='a'*64
    write_json(api.AUTOMATION/'pilot/status.json',dict(status='evaluated',run='artifacts/runs/'+run))
    write_json(tmp_path/'artifacts/data/pilot.reference.json',new)
    result=api.ROOT/run/'result.json'
    write_json(result,dict(provenance=dict(reference=digest(ref))))
    client=TestClient(api.app);payload=dict(confirmed=True,reviewer='A5')
    assert client.post('/automation/final-lock',json=payload).status_code==409
    write_json(api.AUTOMATION/'pilot/references'/f'{digest(new)}.audit.json',dict(confirmed=True,reviewer='A5',reference_sha256=digest(new)))
    assert client.post('/automation/final-lock',json=payload).status_code==409
    write_json(result,dict(provenance=dict(reference=digest(new))))
    Path('weights.pt').write_bytes(b'fixture')
    write_json('configs/automation.json',dict(inference={},weights='weights.pt'))
    write_json('configs/benchmark.json', dict(data_kind='synthetic_fixture'))
    write_json('artifacts/data/final.reference.json', ref)
    write_json('artifacts/data/assignments.json', sample()[1])
    Path('docs').mkdir()
    Path('docs/annotation-guide.md').write_text('Guide', encoding='utf-8')
    assert client.post('/automation/final-lock',json=payload).status_code==200


# Binding kiểu cũ phải đối chiếu được reference gốc đã lưu trữ.
def test_legacy_collection_with_binding_requires_archived_original(tmp_path):
    from annotabench.references import archive_reference
    from annotabench.automation import experiment_binding
    ref,assignment=sample();plan=task_plan(ref,assignment,'pilot')[:1];spec=plan[0]
    class Complete(FakeCVAT):
        def list(self,path):return [dict(id=8,state='completed')]
    client=Complete(spec);output=tmp_path/'submissions';output.mkdir()
    write_json(tmp_path/'ai_prelabel.json',ref)
    write_json(output/'collection.json',dict(reference_sha256=digest(ref),annotation_snapshots={spec['key']:digest(client.annotations)},file_hashes={}))
    state=dict(binding=experiment_binding(ref,ref,plan,client.url),tasks={spec['key']:dict(id=7)})
    with pytest.raises(ValueError,match='archived original'):
        collect(client,ref,plan,state,output)
    archive_reference(tmp_path,ref)
    assert collect(client,ref,plan,state,output)['status']=='human_submissions_collected'
    state['binding']['assignment_sha256']='changed'
    with pytest.raises(ValueError,match='binding changed'):
        collect(client,ref,plan,state,output)
