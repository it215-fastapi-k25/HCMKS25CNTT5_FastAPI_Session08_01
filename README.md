# Báo Cáo Phân Tích: API Quản Lý Tiến Độ Giao Hàng Của Đối Tác (Logistics)

**Sinh viên:** Thinh
**Lớp:** HNKS25CNTT1
**Môn học:** Web Backend Development (FastAPI)

---

## 1. Tóm tắt bài toán

Xây dựng API quản lý:
- **Carriers** (đối tác vận chuyển): CRUD đầy đủ + tìm kiếm/lọc kết hợp.
- **Shipments** (chuyến giao hàng): Khởi tạo chuyến hàng với 4 lớp kiểm tra nghiệp vụ (business rules) để tránh các lỗi vận hành thủ công đã nêu trong đề bài (gán nhầm đối tác đang ngưng hoạt động, vượt tải trọng, trùng lịch xe).

---

## 2. Sơ đồ luồng xử lý (ASCII Flow Diagram)

### 2.1. Luồng `POST /shipments` — trọng tâm của bài toán

```
                        ┌─────────────────────────────┐
                        │  Client gửi POST /shipments  │
                        │  {carrier_id, total_weight,  │
                        │   dispatch_date, shift, ...} │
                        └───────────────┬───────────────┘
                                        │
                        ┌───────────────▼───────────────┐
                        │ Pydantic validate kiểu dữ liệu │
                        │ total_weight > 0 ? shift hợp lệ?│
                        └───────────────┬───────────────┘
                              Không hợp lệ │ Hợp lệ
                        ┌────────────────┴────────────────┐
                        ▼                                  ▼
                  422 Unprocessable            ┌─────────────────────────┐
                  Entity (tự động)              │ (1) carrier_id tồn tại? │
                                                 └───────────┬─────────────┘
                                                    Không │      │ Có
                                          ┌───────────────┘      └───────────────┐
                                          ▼                                      ▼
                                404 Carrier not found          ┌──────────────────────────┐
                                                                │ (2) carrier.status ==     │
                                                                │     ACTIVE ?              │
                                                                └───────────┬────────────────┘
                                                                   Không │      │ Có
                                                        ┌──────────────────┘      └──────────────┐
                                                        ▼                                          ▼
                                          400 Carrier không ACTIVE              ┌──────────────────────────┐
                                                                                 │ (3) total_weight <=      │
                                                                                 │     max_weight_capacity? │
                                                                                 └───────────┬────────────────┘
                                                                                    Không │      │ Có
                                                                        ┌──────────────────┘      └──────────────┐
                                                                        ▼                                          ▼
                                                          400 Vượt tải trọng tối đa           ┌──────────────────────────┐
                                                                                               │ (4) Trùng (carrier_id,    │
                                                                                               │  dispatch_date, shift)?   │
                                                                                               └───────────┬────────────────┘
                                                                                                  Có │      │ Không
                                                                                      ┌──────────────┘      └──────────────┐
                                                                                      ▼                                     ▼
                                                                        409 Conflict - trùng lịch          201 Created - lưu shipment
```

### 2.2. Luồng lọc `GET /carriers` (kết hợp nhiều query param)

```
GET /carriers?keyword=Giao&status=ACTIVE&min_weight=4000
        │
        ▼
  carriers (toàn bộ danh sách)
        │
        ├── keyword? ──▶ lọc code/name chứa "giao" (không phân biệt hoa/thường)
        │
        ├── status? ───▶ lọc status == "ACTIVE" (khớp chính xác)
        │
        └── min_weight? ▶ lọc max_weight_capacity >= 4000
        │
        ▼
  Trả về danh sách đã lọc (AND logic - áp dụng tuần tự từng điều kiện)
```

---

## 3. Bảng đối chiếu quy tắc nghiệp vụ → Implementation

| # | Quy tắc trong đề bài | Nơi xử lý trong code | Mã lỗi trả về |
|---|---|---|---|
| 1 | `code` carrier phải duy nhất | `code_da_ton_tai()` gọi trong `POST /carriers` và `PUT /carriers/{id}` | `400 Bad Request` |
| 2 | `name` không rỗng, tối thiểu 3 ký tự | `Field(min_length=3)` + `field_validator` trong `CarrierCreate`/`CarrierUpdate` | `422 Unprocessable Entity` |
| 3 | `max_weight_capacity` là số nguyên > 0 | `Field(..., gt=0)` trong Pydantic model | `422 Unprocessable Entity` |
| 4 | `status` chỉ nhận ACTIVE/INACTIVE/SUSPENDED | `CarrierStatus(str, Enum)` | `422 Unprocessable Entity` |
| 5 | Không tìm thấy carrier theo id | `tim_carrier_theo_id()` trả `None` → raise HTTPException | `404 "Carrier not found"` |
| 6 | `carrier_id` trong shipment phải tồn tại | Kiểm tra (1) trong `khoi_tao_shipment()` | `404 "Carrier not found"` |
| 7 | Carrier phải đang `ACTIVE` mới được nhận chuyến | Kiểm tra (2) | `400 Bad Request` |
| 8 | `total_weight` > 0 | `Field(..., gt=0)` trong `ShipmentCreate` | `422 Unprocessable Entity` |
| 9 | `total_weight` không vượt `max_weight_capacity` | Kiểm tra (3) | `400 Bad Request` |
| 10 | Không trùng `(carrier_id, dispatch_date, shift)` | Kiểm tra (4) - dùng `any()` duyệt `shipments` | `409 Conflict` |
| 11 | `shift` chỉ nhận MORNING/AFTERNOON/NIGHT | `ShiftEnum(str, Enum)` | `422 Unprocessable Entity` |

---

## 4. Bảng trước/sau (Before vs After) — vấn đề vận hành thủ công vs API tự động

| Vấn đề vận hành thủ công (trước) | Cách API giải quyết (sau) |
|---|---|
| Gán chuyến hàng cho đối tác đang SUSPENDED do nhân viên không kiểm tra kỹ | `POST /shipments` tự động chặn bằng kiểm tra (2), trả lỗi `400` rõ ràng kèm trạng thái hiện tại |
| Tổng tải trọng vượt năng lực đối tác nhưng vẫn được xác nhận | Kiểm tra (3) so sánh `total_weight` với `max_weight_capacity`, chặn ngay tại tầng API trước khi lưu dữ liệu |
| Tìm kiếm thủ công đối tác rảnh + đủ tải trọng mất thời gian (dò file Excel) | `GET /carriers?status=ACTIVE&min_weight=...` trả kết quả tức thời, có thể kết hợp thêm `keyword` |
| Xe bị điều phối trùng 2 chuyến cùng ngày, cùng ca do ghi chép rời rạc | Kiểm tra (4) duyệt toàn bộ `shipments` hiện có, chặn trùng `(carrier_id, dispatch_date, shift)` bằng lỗi `409 Conflict` |

---

## 5. Danh sách Endpoint

| Method | Endpoint | Chức năng | Status Code thành công |
|---|---|---|---|
| POST | `/carriers` | Thêm đối tác vận chuyển mới | 201 |
| GET | `/carriers` | Danh sách đối tác (hỗ trợ `keyword`, `status`, `min_weight`) | 200 |
| GET | `/carriers/{carrier_id}` | Chi tiết một đối tác | 200 |
| PUT | `/carriers/{carrier_id}` | Cập nhật đối tác | 200 |
| DELETE | `/carriers/{carrier_id}` | Xóa đối tác | 200 |
| POST | `/shipments` | Khởi tạo chuyến giao hàng mới (4 lớp kiểm tra) | 201 |
| GET | `/shipments` | Toàn bộ danh sách chuyến giao hàng | 200 |

---

## 6. Kết quả kiểm thử (test bằng `TestClient`)

Đã chạy thử toàn bộ 15 kịch bản, tất cả đều cho kết quả đúng như thiết kế:

- ✅ Lọc kết hợp `keyword=Giao&status=ACTIVE&min_weight=4000` → chỉ trả về GHN.
- ✅ Thêm carrier với `code` trùng → `400`.
- ✅ Cập nhật/Xóa carrier hoạt động bình thường.
- ✅ Carrier không tồn tại → `404 "Carrier not found"` (áp dụng cho cả `/carriers/{id}` và `/shipments`).
- ✅ Gán chuyến cho carrier `SUSPENDED` (VTP) → `400`.
- ✅ Chuyến hàng vượt tải trọng tối đa → `400`.
- ✅ Chuyến hàng hợp lệ → `201`, được thêm vào danh sách.
- ✅ Trùng `(carrier_id, dispatch_date, shift)` với dữ liệu mẫu sẵn có → `409`.
- ✅ `name` < 3 ký tự, `total_weight` <= 0 → `422` (Pydantic tự động validate).

---

## 7. Ghi chú kỹ thuật

- Thứ tự kiểm tra trong `POST /shipments` được thiết kế **dừng sớm (fail-fast)**: kiểm tra tồn tại trước, rồi mới đến trạng thái, tải trọng, và cuối cùng là trùng lịch — giúp thông báo lỗi luôn chính xác với nguyên nhân đầu tiên gặp phải thay vì gộp chung nhiều lỗi.
- `code_da_ton_tai()` có tham số `bo_qua_id` để tái sử dụng logic kiểm tra unique cho cả `POST` (thêm mới) và `PUT` (cập nhật, không tự đụng chính bản ghi đang sửa).
- Dùng `Enum(str, Enum)` cho `status` và `shift` để FastAPI tự động validate giá trị hợp lệ và hiển thị dropdown gợi ý trên Swagger UI (`/docs`).