# schemas — JSON Schema dùng chung

Lược đồ dữ liệu là "hợp đồng" giữa Web, Backend và Desktop.

```
schemas/
└─ tutor-script/              Lược đồ kịch bản hướng dẫn
   └─ v1/
      ├─ tutor-script.schema.json
      └─ examples/            Kịch bản mẫu hợp lệ (được test kiểm tra)
└─ authoring/                 Tài liệu soạn của trình soạn thủ công (biên dịch sang tutor-script v1)
   └─ v1/
      ├─ authoring.schema.json
      ├─ examples/            Tài liệu soạn mẫu: hoàn chỉnh và đang soạn dở
      └─ conformance/         compile.json: bộ ca biên dịch dùng chung; decompile/: kịch bản v1 mẫu cho test khứ hồi
```

Tài liệu soạn chỉ do Web và Backend dùng; Desktop chỉ đọc tutor-script. Thiết kế: [docs/thiet-ke/soan-thu-cong.md](../docs/thiet-ke/soan-thu-cong.md).

- Thay đổi làm hỏng kịch bản cũ thì **tạo phiên bản mới** (`v2/`), không sửa đè.
- Thay đổi lược đồ cần 1 người bên Backend **và** 1 người bên Desktop duyệt Pull Request.
- **Được xây dựng ở:** T3.2.
