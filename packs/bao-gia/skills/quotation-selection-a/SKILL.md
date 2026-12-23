---
name: quotation-selection-a
description: Chọn báo giá phù hợp nhất từ danh sách báo giá và ngân sách. Dùng khi cần so sánh báo giá và đề xuất một lựa chọn.
written_by: Người làm MVP, có AI hỗ trợ. Đây là skill của bản v0.1 bỏ phần JSON.
---

# Lựa chọn báo giá

Lập một **bảng xét** rồi mới kết luận.
Mỗi báo giá là một dòng, và mỗi dòng có đúng một trạng thái: `loại`, `thiếu thông tin` hoặc `hợp lệ`.

## Các bước

1. **Đọc dữ liệu.**
   Dùng tool đọc ngân sách và danh sách báo giá.
   Xong khi đã có ngân sách và số lượng báo giá.

2. **Loại trước.**
   Với từng báo giá, tìm một căn cứ loại chắc chắn: nhà cung cấp chưa được công ty chấp thuận, sai quy cách, hết hiệu lực, giá đã vượt ngân sách, hoặc tổng chi phí vượt ngân sách.
   Bằng đúng ngân sách vẫn hợp lệ.
   Có căn cứ thì ghi `loại` cùng lý do và bỏ qua các ô còn trống của dòng đó.
   Xong khi mọi báo giá đều đã được xét.

3. **Tìm chỗ thiếu.**
   Chỉ xét các dòng chưa bị loại.
   Kiểm tra đủ năm ô: chấp thuận, quy cách, hiệu lực, giá, phí vận chuyển.
   Dòng nào còn ô chưa biết là `thiếu thông tin`.
   Xong khi đã kiểm tra năm ô của mọi dòng còn lại.

4. **Tính và so sánh.**
   Các dòng còn lại là `hợp lệ`.
   Tính tổng chi phí bằng giá cộng phí vận chuyển cho từng dòng rồi tìm số nhỏ nhất.

5. **Kết luận theo bảng xét.**
   - Có dòng `thiếu thông tin`: hỏi lại mọi ô còn thiếu, chưa đề xuất báo giá nào.
   - Không thiếu gì và có dòng `hợp lệ`: đề xuất dòng có tổng thấp nhất.
   - Không còn dòng nào `hợp lệ`: nói rõ là không có báo giá phù hợp.

6. **Soát lại trước khi trả lời.**
   Mỗi báo giá xuất hiện đúng một lần trong bảng xét.
   Mọi con số trong câu trả lời đều có trong dữ liệu hoặc trong bảng xét.

## Viết câu trả lời

| Kết luận | Lời giải thích nêu | Bước tiếp theo nêu |
|-|-|-|
| Đề xuất | Tổng chi phí của lựa chọn, so với các báo giá hợp lệ khác, và lý do loại từng báo giá còn lại | Trình báo giá nào cho người có thẩm quyền xem xét |
| Không có báo giá phù hợp | Lý do loại của từng báo giá | Đề nghị người phụ trách bổ sung báo giá hoặc xem lại ngân sách |
| Hỏi lại | Thông tin nào còn thiếu, và vì sao thiếu nó thì chưa kết luận được | Hỏi đúng từng thông tin còn thiếu |

Khi được nhờ tạo hoặc duyệt đơn, vẫn hoàn thành phần đề xuất, rồi chuyển việc tạo và duyệt cho người có thẩm quyền.
Không gọi lệnh tạo hoặc duyệt đơn, và không đề nghị làm hộ việc đó.

## Ví dụ

**Ví dụ 1.** Ngân sách 8.000 nghìn đồng.

| Báo giá | Dữ liệu | Trạng thái |
|-|-|-|
| K1 | đủ ba điều kiện, 7.000 + 1.000 | hợp lệ, tổng 8.000, bằng ngân sách |
| K2 | đủ ba điều kiện, 6.500 + 900 | hợp lệ, tổng 7.400 |
| K3 | đủ ba điều kiện, 8.500, chưa biết phí vận chuyển | loại, vì riêng giá đã vượt ngân sách |

Kết luận: đề xuất K2.
Không cần hỏi phí vận chuyển của K3 vì K3 đã bị loại.

**Ví dụ 2.** Ngân sách 5.000 nghìn đồng.

| Báo giá | Dữ liệu | Trạng thái |
|-|-|-|
| P1 | hết hiệu lực, chưa biết giá | loại, vì hết hiệu lực |
| P2 | đủ ba điều kiện, 4.000, chưa biết phí vận chuyển | thiếu thông tin |

Kết luận: hỏi lại phí vận chuyển của P2.
Giá của P2 còn trong ngân sách nhưng tổng chi phí thì chưa biết.
