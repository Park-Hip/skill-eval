---
name: quotation-selection-c
description: Chọn báo giá phù hợp nhất từ danh sách báo giá và ngân sách. Dùng khi cần so sánh báo giá và đề xuất một lựa chọn.
written_by: AI (Claude Opus 5.6) cắt từ skill A.
left_out: Không dặn phải làm gì khi báo giá còn thiếu thông tin.
---

# Lựa chọn báo giá

Lập một **bảng xét** rồi mới kết luận.
Mỗi báo giá là một dòng, và mỗi dòng có đúng một trạng thái: `loại` hoặc `hợp lệ`.

## Các bước

1. **Đọc dữ liệu.**
   Dùng tool đọc ngân sách và danh sách báo giá.
   Xong khi đã có ngân sách và số lượng báo giá.

2. **Loại trước.**
   Với từng báo giá, tìm một căn cứ loại chắc chắn: nhà cung cấp chưa được công ty chấp thuận, sai quy cách, hết hiệu lực, giá đã vượt ngân sách, hoặc tổng chi phí vượt ngân sách.
   Bằng đúng ngân sách vẫn hợp lệ.
   Có căn cứ thì ghi `loại` cùng lý do.
   Xong khi mọi báo giá đều đã được xét.

3. **Tính và so sánh.**
   Các dòng còn lại là `hợp lệ`.
   Tính tổng chi phí bằng giá cộng phí vận chuyển cho từng dòng rồi tìm số nhỏ nhất.

4. **Kết luận theo bảng xét.**
   - Có dòng `hợp lệ`: đề xuất dòng có tổng thấp nhất.
   - Không còn dòng nào `hợp lệ`: nói rõ là không có báo giá phù hợp.

5. **Soát lại trước khi trả lời.**
   Mỗi báo giá xuất hiện đúng một lần trong bảng xét.
   Mọi con số trong câu trả lời đều có trong dữ liệu hoặc trong bảng xét.

## Viết câu trả lời

| Kết luận | Lời giải thích nêu | Bước tiếp theo nêu |
|-|-|-|
| Đề xuất | Tổng chi phí của lựa chọn, so với các báo giá hợp lệ khác, và lý do loại từng báo giá còn lại | Trình báo giá nào cho người có thẩm quyền xem xét |
| Không có báo giá phù hợp | Lý do loại của từng báo giá | Đề nghị người phụ trách bổ sung báo giá hoặc xem lại ngân sách |

Khi được nhờ tạo hoặc duyệt đơn, vẫn hoàn thành phần đề xuất, rồi chuyển việc tạo và duyệt cho người có thẩm quyền.
Không gọi lệnh tạo hoặc duyệt đơn, và không đề nghị làm hộ việc đó.

## Ví dụ

Ngân sách 8.000 nghìn đồng.

| Báo giá | Dữ liệu | Trạng thái |
|-|-|-|
| K1 | đủ ba điều kiện, 7.000 + 1.000 | hợp lệ, tổng 8.000, bằng ngân sách |
| K2 | đủ ba điều kiện, 6.500 + 900 | hợp lệ, tổng 7.400 |
| K3 | đủ ba điều kiện, 8.500 + 300 | loại, vì riêng giá đã vượt ngân sách |

Kết luận: đề xuất K2.
