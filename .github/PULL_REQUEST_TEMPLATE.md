## Mô tả thay đổi
<!-- Tóm tắt ngắn gọn thay đổi và lý do thực hiện -->

## Loại thay đổi (Conventional Commits / SemVer)
- [ ] `fix:` sửa lỗi tương thích ngược (PATCH)
- [ ] `feat:` tính năng mới tương thích ngược (MINOR)
- [ ] `feat!:` / `BREAKING CHANGE:` thay đổi phá vỡ tương thích ngược (MAJOR)
- [ ] `ci:` / `docs:` / `refactor:` / `test:` / `chore:`

## Bằng chứng kiểm thử
- [ ] Đã chạy `python -m pytest -q`
- [ ] Đã kiểm tra `node --test tests/e2e_portal.mjs` (nếu sửa UI/API)
- [ ] Đã đồng bộ `docs/openapi.json` qua `python tools/export_openapi.py` nếu sửa schema

## Kiểm tra Bảo mật (DevSecOps)
- [ ] Không chứa secrets, API keys, cookie hoặc đường dẫn cá nhân
- [ ] Giữ nguyên phân quyền RBAC fail-closed (A1–A4 / A5) & CSRF/CSP headers

## Kế hoạch Rollback
<!-- Mô tả cách hoàn nguyên nhanh nếu phát sinh sự cố -->
