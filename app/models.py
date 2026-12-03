"""Các model Pydantic validate JSON mà AI trả về.

Mọi JSON từ AI đều phải khớp các model này thì pipeline mới nhận — sai
định dạng thì bước gọi JSON (pipeline/jsoncall.py) tự yêu cầu AI sửa và
gọi lại, tối đa 3 lần.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Premise(BaseModel):
    """Bước 1 — premise của truyện."""
    logline: str = Field(description="Câu giới thiệu truyện, 1-2 câu, gây tò mò")
    chu_de: str = Field(description="Chủ đề chính của truyện")
    giong_van: str = Field(description="Giọng văn: vd trầm lắng, hài hước, căng thẳng")
    ngoi_ke: str = Field(description="Ngôi kể: vd ngôi thứ ba, ngôi thứ nhất")
    tom_tat: str = Field(description="Tóm tắt premise 2-3 câu, chưa tiết lộ kết truyện")


class ChapterOutlineItem(BaseModel):
    """Một chương trong outline."""
    so_chuong: int
    tieu_de: str
    muc_tieu: str = Field(description="Chương này cần đạt được điều gì cho truyện")
    xung_dot: str = Field(description="Xung đột chính của chương")
    dien_bien: list[str] = Field(description="3-5 diễn biến chính, mỗi cái một dòng")
    ket_chuong: str = Field(description="Cách kết chương: mở ra điều gì, trừ chương cuối")


class Outline(BaseModel):
    """Bước 3 — outline toàn truyện."""
    tong_so_chuong: int
    chapters: list[ChapterOutlineItem]


class Beat(BaseModel):
    """Một cảnh trong beat sheet."""
    so_canh: int
    tieu_de: str
    muc_tieu: str = Field(description="Cảnh này cần đạt được điều gì")
    dien_bien: str = Field(description="Diễn biến chính của cảnh, 2-4 câu")
    nhan_vat: list[str] = Field(default_factory=list)


class BeatSheet(BaseModel):
    """Bước 4 — beat sheet của một chương."""
    chuong: int
    tieu_de_chuong: str
    canh: list[Beat] = Field(min_length=5, max_length=10)


class Character(BaseModel):
    """Một nhân vật trong Story Bible."""
    ten: str
    vai_tro: str = Field(description="vd: nhân vật chính, phản diện, bạn thân")
    tinh_cach: str = Field(description="Tính cách nổi bật, 1-2 câu")
    muc_tieu: str = Field(description="Nhân vật này muốn gì trong truyện")
    cach_noi: str = Field(description="Cách nói chuyện riêng: từ ngữ hay dùng, giọng điệu")
    ghi_chu: str = Field(default="", description="Chi tiết khác cần nhớ")


class Bible(BaseModel):
    """Bước 2 — Story Bible: nhân vật, bối cảnh, quy tắc thế giới."""
    nhan_vat: list[Character] = Field(min_length=1)
    boi_canh: str = Field(description="Bối cảnh chính: thời gian, địa điểm, không khí")
    quy_tac_the_gioi: list[str] = Field(
        default_factory=list,
        description="Quy tắc thế giới không được phá vỡ (vd: phép thuật có giới hạn gì)")
    phong_cach_ke: str = Field(
        default="", description="Phong cách kể bổ sung ngoài giọng văn trong premise")
    quy_uoc_hoi_thoai: str = Field(
        default="",
        description="Quy ước hội thoại: cách xưng hô giữa các nhân vật, "
                    "từ ngữ kiêng kỵ, cách gọi các phe")
    bo_cuc_khong_gian: str = Field(
        default="",
        description="Bố cục không gian: khoảng cách giữa các địa điểm "
                    "chính (vd: làng tới hang cáo mất một ngày đường)")
    cach_goi_cac_phe: str = Field(
        default="",
        description="Cách gọi các phe/nhóm trong truyện (vd: phe làng gọi "
                    "là 'dân làng', phe cáo gọi là 'bầy cáo')")


class TrangThaiNhanVat(BaseModel):
    ten: str
    trang_thai: str = Field(description="Nhân vật đang ở đâu, tâm trạng/mục tiêu hiện tại")


class TinhTiet(BaseModel):
    noi_dung: str
    trang_thai: str = Field(
        description="da_gieo (đã gieo, chưa giải quyết) | da_giai_quyet")


class ChapterSummary(BaseModel):
    """Bước 6 — tóm tắt bộ nhớ sau mỗi chương."""
    chuong: int
    tom_tat: str = Field(description="Tóm tắt chương 3-5 câu")
    su_kien_chinh: list[str] = Field(default_factory=list)
    trang_thai_nhan_vat: list[TrangThaiNhanVat] = Field(default_factory=list)
    tinh_tiet: list[TinhTiet] = Field(
        default_factory=list,
        description="Tình tiết đã gieo/gải quyết, GỘP với các chương trước")
    trang_thai_cuoi_chuong: str = Field(
        default="",
        description="Trạng thái cuối chương: vị trí, thương tích, trang "
                    "phục/trang bị của từng nhân vật, ai bị bắt/chết/còn "
                    "sống — chương sau viết tiếp phải giữ đúng")
    mau_thuan_phat_hien: list[str] = Field(
        default_factory=list,
        description="Các chi tiết trong chương này trái với chương trước "
                    "(vd: chương trước nói sợ nước, chương này lại bơi)")


class MauThuan(BaseModel):
    """Một mâu thuẫn phát hiện khi đối chiếu (bước đối chiếu).

    Hai trường chi tiết giữ nguyên tên cũ để báo cáo cũ vẫn đọc được:
    "chi_tiet_outline" là chi tiết thứ nhất — outline (loai
    outline_bible), một chi tiết trong bible (bible_noi_bo), hoặc
    premise (bible_premise); "chi_tiet_bible" luôn là chi tiết trong
    bible trái với nó."""
    loai: Literal["outline_bible", "bible_noi_bo",
                  "bible_premise"] = Field(
        default="outline_bible",
        description="outline_bible: outline trái bible; bible_noi_bo: "
                    "hai chi tiết trong bible trái nhau; bible_premise: "
                    "bible trái premise")
    chi_tiet_outline: str = Field(description="Chi tiết thứ nhất")
    chi_tiet_bible: str = Field(
        description="Chi tiết trong bible trái với chi tiết thứ nhất")
    mo_ta: str = Field(
        description="Hai chi tiết mâu thuẫn nhau như thế nào")


class CrossCheckReport(BaseModel):
    """Đối chiếu outline với bible ngay sau khi tạo bible."""
    mau_thuan: list[MauThuan] = Field(default_factory=list)


class EditIssue(BaseModel):
    loai: str = Field(description="mau_thuan | lap_tu | lech_giong | khac")
    mo_ta: str = Field(description="Mô tả vấn đề cụ thể")
    vi_tri: str = Field(default="", description="Đoạn văn/câu gặp vấn đề")


class EditReport(BaseModel):
    """Bước 7 — báo cáo biên tập một chương."""
    van_de: list[EditIssue] = Field(default_factory=list)
    ban_sua: str = Field(description="Toàn bộ chương sau khi sửa (giữ nguyên nếu không có vấn đề)")
    tom_tat_sua: str = Field(default="", description="Đã sửa những gì, 1-2 câu")
