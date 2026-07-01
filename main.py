from enum import Enum
from typing import List, Optional

from fastapi import FastAPI, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator

app = FastAPI(
    title="Logistics Partner Delivery Tracking API",
    description="API quản lý đối tác vận chuyển và tiến độ giao hàng",
    version="1.0.0",
)


# ==========================================================
# 1. ENUM - Các giá trị chuẩn hoá (tránh nhập sai chính tả)
# ==========================================================

class CarrierStatus(str, Enum):
    """Trạng thái hoạt động của đối tác vận chuyển."""
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    SUSPENDED = "SUSPENDED"


class ShiftEnum(str, Enum):
    """Ca làm việc / ca xuất bến của chuyến hàng."""
    MORNING = "MORNING"
    AFTERNOON = "AFTERNOON"
    NIGHT = "NIGHT"


# ==========================================================
# 2. PYDANTIC MODELS - Định nghĩa dữ liệu đầu vào/đầu ra
# ==========================================================

class CarrierCreate(BaseModel):
    """Dữ liệu đầu vào khi thêm mới đối tác vận chuyển (POST /carriers)."""
    code: str = Field(..., min_length=1, description="Mã đối tác, không được trùng")
    name: str = Field(..., min_length=3, description="Tên đối tác, tối thiểu 3 ký tự")
    max_weight_capacity: int = Field(..., gt=0, description="Tải trọng tối đa (kg), > 0")
    status: CarrierStatus = Field(..., description="Trạng thái: ACTIVE/INACTIVE/SUSPENDED")

    @field_validator("name")
    @classmethod
    def name_khong_duoc_rong(cls, v: str) -> str:
        # Loại bỏ khoảng trắng thừa 2 đầu, kiểm tra lại độ dài sau khi strip
        v = v.strip()
        if len(v) < 3:
            raise ValueError("name phải có độ dài tối thiểu 3 ký tự")
        return v


class CarrierUpdate(BaseModel):
    """Dữ liệu đầu vào khi cập nhật đối tác (PUT /carriers/{carrier_id}).
    Cho phép cập nhật toàn bộ các trường (giữ đơn giản như PUT chuẩn)."""
    code: str = Field(..., min_length=1)
    name: str = Field(..., min_length=3)
    max_weight_capacity: int = Field(..., gt=0)
    status: CarrierStatus

    @field_validator("name")
    @classmethod
    def name_khong_duoc_rong(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("name phải có độ dài tối thiểu 3 ký tự")
        return v


class Carrier(CarrierCreate):
    """Model trả về cho client, có thêm id."""
    id: int


class ShipmentCreate(BaseModel):
    """Dữ liệu đầu vào khi khởi tạo chuyến giao hàng (POST /shipments)."""
    carrier_id: int = Field(..., description="ID đối tác vận chuyển đảm nhận chuyến hàng")
    order_reference: str = Field(..., min_length=1, description="Mã đơn hàng tham chiếu")
    total_weight: int = Field(..., gt=0, description="Tổng khối lượng chuyến hàng (kg), > 0")
    dispatch_date: str = Field(..., description="Ngày xuất bến, định dạng YYYY-MM-DD")
    shift: ShiftEnum = Field(..., description="Ca làm việc: MORNING/AFTERNOON/NIGHT")


class Shipment(ShipmentCreate):
    """Model trả về cho client, có thêm id."""
    id: int


carriers: List[dict] = [
    {"id": 1, "code": "GHN", "name": "Giao Hang Nhanh", "max_weight_capacity": 5000, "status": "ACTIVE"},
    {"id": 2, "code": "GHTK", "name": "Giao Hang Tiet Kiem", "max_weight_capacity": 3000, "status": "ACTIVE"},
    {"id": 3, "code": "VTP", "name": "Viettel Post", "max_weight_capacity": 10000, "status": "SUSPENDED"},
]

shipments: List[dict] = [
    {
        "id": 1,
        "carrier_id": 1,
        "order_reference": "ORD-2026-001",
        "total_weight": 4200,
        "dispatch_date": "2026-07-01",
        "shift": "MORNING",
    }
]

# Biến đếm id tiếp theo, tránh việc tính max(id)+1 khi danh sách rỗng
_next_carrier_id = 4
_next_shipment_id = 2


# ==========================================================
# 4. HÀM TIỆN ÍCH (helper functions)
# ==========================================================

def tim_carrier_theo_id(carrier_id: int) -> Optional[dict]:
    """Tìm carrier trong danh sách theo id, trả về None nếu không có."""
    for c in carriers:
        if c["id"] == carrier_id:
            return c
    return None


def tim_shipment_theo_id(shipment_id: int) -> Optional[dict]:
    for s in shipments:
        if s["id"] == shipment_id:
            return s
    return None


def code_da_ton_tai(code: str, bo_qua_id: Optional[int] = None) -> bool:
    """Kiểm tra code đã tồn tại chưa (không phân biệt hoa/thường).
    bo_qua_id: dùng khi update, để không tự so trùng với chính bản ghi đang sửa."""
    for c in carriers:
        if bo_qua_id is not None and c["id"] == bo_qua_id:
            continue
        if c["code"].lower() == code.lower():
            return True
    return False

#====================== Carriers ======================
@app.post("/carriers", response_model=Carrier, status_code=status.HTTP_201_CREATED, tags=["Carriers"])
def them_carrier(payload: CarrierCreate):
    """Thêm đối tác vận chuyển mới.
    Quy tắc: code phải duy nhất (không phân biệt hoa/thường)."""
    global _next_carrier_id

    if code_da_ton_tai(payload.code):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Code '{payload.code}' đã tồn tại, vui lòng chọn code khác",
        )

    new_carrier = payload.model_dump()
    new_carrier["id"] = _next_carrier_id
    _next_carrier_id += 1

    carriers.append(new_carrier)
    return new_carrier


@app.get("/carriers", response_model=List[Carrier], tags=["Carriers"])
def lay_danh_sach_carrier(
    keyword: Optional[str] = Query(None, description="Tìm theo code hoặc name, không phân biệt hoa/thường"),
    status_filter: Optional[CarrierStatus] = Query(None, alias="status", description="Lọc chính xác theo trạng thái"),
    min_weight: Optional[int] = Query(None, ge=0, description="Lọc carrier có max_weight_capacity >= giá trị này"),
):
    """Lấy danh sách đối tác vận chuyển, hỗ trợ kết hợp nhiều bộ lọc cùng lúc
    (AND logic): keyword + status + min_weight."""
    ket_qua = carriers

    if keyword:
        keyword_lower = keyword.lower()
        ket_qua = [
            c for c in ket_qua
            if keyword_lower in c["code"].lower() or keyword_lower in c["name"].lower()
        ]

    if status_filter:
        ket_qua = [c for c in ket_qua if c["status"] == status_filter.value]

    if min_weight is not None:
        ket_qua = [c for c in ket_qua if c["max_weight_capacity"] >= min_weight]

    return ket_qua


@app.get("/carriers/{carrier_id}", response_model=Carrier, tags=["Carriers"])
def lay_chi_tiet_carrier(carrier_id: int):
    """Lấy chi tiết một đối tác vận chuyển theo id."""
    carrier = tim_carrier_theo_id(carrier_id)
    if carrier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found")
    return carrier


@app.put("/carriers/{carrier_id}", response_model=Carrier, tags=["Carriers"])
def cap_nhat_carrier(carrier_id: int, payload: CarrierUpdate):
    """Cập nhật thông tin đối tác vận chuyển.
    Quy tắc: code (sau khi update) vẫn phải duy nhất trong toàn hệ thống."""
    carrier = tim_carrier_theo_id(carrier_id)
    if carrier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found")

    if code_da_ton_tai(payload.code, bo_qua_id=carrier_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Code '{payload.code}' đã tồn tại, vui lòng chọn code khác",
        )

    carrier["code"] = payload.code
    carrier["name"] = payload.name
    carrier["max_weight_capacity"] = payload.max_weight_capacity
    carrier["status"] = payload.status.value

    return carrier


@app.delete("/carriers/{carrier_id}", status_code=status.HTTP_200_OK, tags=["Carriers"])
def xoa_carrier(carrier_id: int):
    """Xóa đối tác vận chuyển theo id."""
    carrier = tim_carrier_theo_id(carrier_id)
    if carrier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found")

    carriers.remove(carrier)
    return {"message": f"Carrier {carrier_id} đã được xóa thành công"}


# ==========================================================
# 6. API - SHIPMENTS (Chuyến giao hàng)
# ==========================================================

@app.post("/shipments", response_model=Shipment, status_code=status.HTTP_201_CREATED, tags=["Shipments"])
def khoi_tao_shipment(payload: ShipmentCreate):
    """Khởi tạo chuyến giao hàng mới.

    Thứ tự kiểm tra nghiệp vụ (business rules), dừng ngay tại điều kiện đầu tiên bị vi phạm:
      1. carrier_id phải tồn tại               -> 404
      2. carrier phải đang ACTIVE               -> 400
      3. total_weight phải <= max_weight_capacity của carrier -> 400
         (total_weight > 0 đã được Pydantic đảm bảo qua Field(gt=0))
      4. Không được trùng (carrier_id, dispatch_date, shift) với chuyến đã có -> 409
    """
    global _next_shipment_id

    # (1) Kiểm tra carrier tồn tại
    carrier = tim_carrier_theo_id(payload.carrier_id)
    if carrier is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Carrier not found")

    # (2) Carrier phải đang hoạt động (ACTIVE)
    if carrier["status"] != CarrierStatus.ACTIVE.value:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Carrier '{carrier['code']}' hiện không ở trạng thái ACTIVE (đang: {carrier['status']})",
        )

    # (3) Khối lượng chuyến hàng không được vượt tải trọng tối đa
    if payload.total_weight > carrier["max_weight_capacity"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"total_weight ({payload.total_weight}kg) vượt quá tải trọng tối đa "
                f"của carrier ({carrier['max_weight_capacity']}kg)"
            ),
        )

    # (4) Không cho phép trùng lịch: cùng carrier + cùng ngày + cùng ca
    da_trung_lich = any(
        s["carrier_id"] == payload.carrier_id
        and s["dispatch_date"] == payload.dispatch_date
        and s["shift"] == payload.shift.value
        for s in shipments
    )
    if da_trung_lich:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Carrier '{carrier['code']}' đã có chuyến hàng vào ngày {payload.dispatch_date} "
                f"ca {payload.shift.value}"
            ),
        )

    new_shipment = payload.model_dump()
    new_shipment["shift"] = payload.shift.value
    new_shipment["id"] = _next_shipment_id
    _next_shipment_id += 1

    shipments.append(new_shipment)
    return new_shipment


@app.get("/shipments", response_model=List[Shipment], tags=["Shipments"])
def lay_danh_sach_shipment():
    """Xem toàn bộ danh sách các chuyến giao hàng."""
    return shipments
