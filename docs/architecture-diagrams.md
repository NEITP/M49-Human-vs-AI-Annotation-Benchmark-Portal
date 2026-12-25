# Sơ đồ kiến trúc & luồng nghiệp vụ · M49 AnnotaBench

Tài liệu tập hợp 5 sơ đồ Mermaid mô tả kiến trúc hệ thống, ranh giới bảo mật RBAC, vòng đời thí nghiệm, pipeline chẩn đoán lỗi và xác minh toàn vẹn SHA-256 ba lớp.

## 1. Kiến trúc tổng thể hệ thống

```mermaid
flowchart LR
    U["Người dùng (A1–A4 / A5)"] --> P["Portal FastAPI (annotabench.api)"]
    U --> G["CVAT Gateway (cvat_gateway.py)"]
    G --> C["CVAT Server + ClickHouse"]
    P --> S["Static UI Buildless (Hallmark Cobalt / Dusk)"]
    P --> A["Access & Session Store (RBAC + CSRF)"]
    P --> R["Run Store (artifacts/runs/<sha256>/)"]
    P --> D["Diagnostics & Comparison Engine"]
    P --> W["Automation State & Audits"]
    C -->|"Telemetry sync (A5)"| W
    N["Nuclio / YOLO11n Inference"] -->|"ai_prelabel.json"| R
    CLI["annotabench CLI"] -->|"prepare / evaluate / verify-run / report"| R
```

## 2. Ranh giới bảo mật Fail-Closed RBAC & chế độ chỉ đọc

```mermaid
flowchart TD
    REQ["HTTP Request"] --> MODE{"demo hoặc local-review (loopback direct)?"}
    MODE -->|"Có"| RO{"GET / HEAD / OPTIONS?"}
    RO -->|"Không"| E403A["403 Read-only mode"]
    RO -->|"Có"| BLOCKREF{"/admin/* hoặc /automation/reference*?"}
    BLOCKREF -->|"Có"| E403B["403 Disabled in read-only mode"]
    BLOCKREF -->|"Không"| DEMO_A5["Read-only A5 viewer (demo: chỉ synthetic_fixture)"]

    MODE -->|"Không"| PUB{"Route public (/health, /login*, /auth/login)?"}
    PUB -->|"Có"| OK["Xử lý request"]
    PUB -->|"Không"| SESS{"Cookie phiên hợp lệ?"}
    SESS -->|"Không"| E401["401 / Redirect /login.html"]
    SESS -->|"Có"| ROLE{"Vai trò == A5?"}
    ROLE -->|"Có"| CSRF{"Write request có X-M49-CSRF khớp?"}
    CSRF -->|"Không"| E403C["403 CSRF validation failed"]
    CSRF -->|"Có"| OK
    ROLE -->|"Không (A1–A4)"| ALLOW{"Trong participant allowlist?"}
    ALLOW -->|"Không"| E403D["403 A5 access required"]
    ALLOW -->|"Có"| OK
```

## 3. Vòng đời thí nghiệm Pilot → Audit → Final-Lock → Evaluate

```mermaid
stateDiagram-v2
    [*] --> Prepare: "prepare / prepare-kitti + assign"
    Prepare --> PilotActive: "Tạo task Pilot & gán A1–A4"
    PilotActive --> PilotEvaluated: "Đồng bộ ClickHouse + evaluate Pilot"
    PilotEvaluated --> Audited: "A5 human audit đúng reference SHA-256"
    Audited --> FinalLocked: "POST /automation/final-lock (đóng băng weights & manifest)"
    FinalLocked --> FinalActive: "Tạo task Final & thu bài A1–A4"
    FinalActive --> FinalEvaluated: "evaluate Final -> run_id SHA-256"
    FinalEvaluated --> Verified: "verify-run (VERIFIED) & export report.md"
    Verified --> [*]
```

## 4. Pipeline phân loại 5 hành động HITL & chẩn đoán lỗi 5×5

```mermaid
flowchart LR
    REF["reference.json (GT)"] --> M1["Match class-agnostic (IoU >= 0.50)"]
    PRE["ai_prelabel.json"] --> M1
    MAN["manual.json"] --> M2["Match same-class tối ưu"]
    ASS["ai_assisted.json"] --> M2
    REF --> M2
    M1 --> CM["Ma trận nhầm lẫn 5×5 + Top confusions"]
    M2 --> SC["Phân tích COCO Scale (small / medium / large)"]
    M2 --> HF["Xếp hạng khung hình khó nhất"]
    PRE --> HITL["correction_box_actions (accepted/resized/relabeled/added/deleted)"]
    ASS --> HITL
    CM --> UI["Dashboard & Markdown Report"]
    SC --> UI
    HF --> UI
    HITL --> UI
```

## 5. Xác minh toàn vẹn provenance SHA-256 ba lớp

```mermaid
sequenceDiagram
    participant U as "A5 / CLI (verify-run)"
    participant API as "Portal (/runs/{id}/verify)"
    participant V as "verify_run_integrity()"
    participant FS as "Run Dir (<sha256>/)"

    U->>API: "GET /runs/{run_id}/verify"
    API->>V: "Kiểm tra thư mục run"
    V->>FS: "Lớp 1: Đọc & parse 5 tệp JSON chuẩn"
    FS-->>V: "result, reference, manual, ai_prelabel, ai_assisted"
    V->>V: "Lớp 2: Băm lại SHA-256 canonical từng tệp so với provenance"
    V->>V: "Lớp 3: Băm lại provenance so với stored run_id & tên thư mục"
    alt "Cả 3 lớp đều khớp"
        V-->>API: "VERIFIED (verified: true, mismatches: [])"
        API-->>U: "200 OK · Badge xanh 'Provenance SHA-256 hợp lệ'"
    else "Phát hiện tệp thiếu hoặc sai hash"
        V-->>API: "MISMATCH (verified: false, mismatches: [...])"
        API-->>U: "200 OK · Badge đỏ 'Phát hiện sai lệch artifact' (CLI exit 1)"
    end
```
