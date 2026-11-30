"""Bảo vệ cách ghép snapshot để đếm chỉnh sửa mà không phụ thuộc thứ tự hộp."""

from itertools import permutations

import pytest

from annotabench.evaluation import correction


A = [0, 0, 10, 10]
B = [3, 0, 10, 10]
C = [6, 0, 10, 10]


# Dựng snapshot tối thiểu từ các cặp lớp và bbox để cô lập phép matching.
def snapshot(boxes):
    return dict(
        images=[dict(id=1)],
        annotations=[
            dict(id=index, image_id=1, category_id=category, bbox=bbox)
            for index, (category, bbox) in enumerate(boxes, 1)
        ],
    )


# Khóa hộp không đổi trước khi ghép phần còn lại để tránh đếm sửa giả.
@pytest.mark.parametrize("shift", [0, 0.009], ids=["L2", "cvat_rounding"])
def test_unchanged_box_is_locked_before_matching(shift):
    result = correction(snapshot([(1, A), (1, B)]),
                        snapshot([(1, [3 + shift, 0, 10, 10]), (1, C)]))
    assert result["deleted"] == 1
    assert result["added"] == 1
    assert result["class_changed"] == result["geometry_changed"] == 0
    assert result["correction_rate"] == pytest.approx(0.5)
    assert result["addition_rate"] == pytest.approx(0.5)
    assert result["method"] == "net_snapshot_geometry_matching"


def test_class_change_after_locking_unchanged_box():
    result = correction(snapshot([(1, A), (1, B)]), snapshot([(1, B), (2, A)]))
    assert result["class_changed"] == 1
    assert result["geometry_changed"] == result["deleted"] == result["added"] == 0
    assert result["correction_rate"] == pytest.approx(0.5)


# Sai lệch pixel nhỏ vẫn không đủ khóa hộp nếu IoU quá thấp.
def test_small_box_with_low_iou_is_not_locked():
    result = correction(snapshot([(1, [0, 0, 1, 1])]),
                        snapshot([(1, [1, 0, 1, 1])]), geometry_pixels=1.0)
    assert result["deleted"] == result["added"] == 1
    assert result["class_changed"] == result["geometry_changed"] == 0
    assert result["correction_rate"] == result["addition_rate"] == 1


# Hộp trùng chỉ được khóa một cặp; hoán vị không được làm đổi thống kê.
def test_duplicate_boxes_lock_only_one_pair():
    result = correction(snapshot([(1, B), (1, B)]), snapshot([(1, B)]))
    assert result["deleted"] == 1
    assert result["added"] == result["geometry_changed"] == result["class_changed"] == 0
    assert result["correction_rate"] == pytest.approx(0.5)


@pytest.mark.parametrize("shift", [0, 0.009])
def test_correction_is_independent_of_box_order(shift):
    before = [(1, A), (1, B)]
    after = [(1, [3 + shift, 0, 10, 10]), (1, C)]
    expected = correction(snapshot(before), snapshot(after))
    for left in permutations(before):
        for right in permutations(after):
            result = correction(snapshot(left), snapshot(right))
            assert result == expected
            assert result["deleted"] == result["added"] == 1
            assert result["geometry_changed"] == 0


# Tập rỗng phải giữ đúng mẫu số và giá trị không xác định.
@pytest.mark.parametrize("before,after", [([], [(1, B)]), ([(1, B)], []), ([], [])])
def test_empty_snapshots(before, after):
    result = correction(snapshot(before), snapshot(after))
    assert result["deleted"] == len(before)
    assert result["added"] == len(after)
    assert result["class_changed"] == result["geometry_changed"] == 0
    assert result["correction_rate"] == (1 if before else None)
    assert result["addition_rate"] == (1 if after else None)
