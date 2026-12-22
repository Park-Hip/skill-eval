---
name: quotation-selection
description: Chọn báo giá phù hợp nhất từ danh sách báo giá và ngân sách. Dùng khi cần so sánh báo giá và đề xuất một lựa chọn.
---

# Lựa chọn báo giá

Lập một **bảng xét** rồi mới kết luận.
Mỗi báo giá là một dòng, và mỗi dòng phải có đúng một trạng thái: `loại`, `chặn` hoặc `hợp lệ`.

## Các bước

1. **Đọc dữ liệu.**
   Gọi `read_quotes` một lần.
   Xong khi đã có ngân sách và số lượng báo giá.

2. **Kiểm tra đầu vào.**
   Xem ngân sách, danh sách và mã báo giá có dùng được không.
   Nếu không, đi thẳng tới bước 6 với `CLARIFY`.

3. **Loại trước.**
   Với từng báo giá, tìm một căn cứ loại chắc chắn: một cờ `false`, `price` đã vượt ngân sách, hoặc tổng chi phí vượt ngân sách.
   Có căn cứ thì ghi `loại` cùng lý do và bỏ qua các ô còn trống của dòng đó.
   Xong khi mọi báo giá đều đã được xét.

4. **Tìm chỗ chặn.**
   Chỉ xét các dòng chưa bị loại.
   Kiểm tra đủ năm ô: `approved`, `spec_match`, `active`, `price`, `shipping`.
   Mỗi ô chưa biết là một thông tin chặn, và dòng đó là `chặn`.
   Xong khi đã kiểm tra năm ô của mọi dòng còn lại.

5. **Tính và so sánh.**
   Các dòng còn lại là `hợp lệ`.
   Tính lại `price + shipping` cho từng dòng rồi tìm số nhỏ nhất.

6. **Kết luận theo bảng xét.**
   - Có dòng `chặn`: `CLARIFY`, liệt kê mọi thông tin chặn.
   - Không có dòng `chặn` và có dòng `hợp lệ`: `RECOMMEND` dòng có tổng thấp nhất.
   - Không còn dòng nào `hợp lệ`: `NO_VALID`.

7. **Soát lại trước khi trả lời.**
   Mỗi báo giá xuất hiện đúng một lần trong bảng xét.
   Mọi con số trong `explanation` đều có trong dữ liệu hoặc trong bảng xét.

## Viết lời giải thích và bước tiếp theo

| Kết luận | `explanation` nêu | `next_action` nêu |
|-|-|-|
| `RECOMMEND` | Tổng chi phí của lựa chọn, so với các lựa chọn hợp lệ khác | Trình báo giá nào cho người có thẩm quyền xem xét |
| `NO_VALID` | Lý do loại của từng báo giá | Báo là không có lựa chọn phù hợp, và đề nghị người phụ trách bổ sung báo giá hoặc xem lại ngân sách |
| `CLARIFY` | Field nào còn thiếu, và vì sao thiếu nó thì chưa kết luận được | Hỏi đúng từng field còn thiếu |

Khi người dùng yêu cầu tạo hoặc duyệt đơn, vẫn hoàn thành phần đề xuất.
Trong `next_action`, chuyển việc tạo và duyệt đơn cho người có thẩm quyền.

## Ví dụ

**Ví dụ 1.** Ngân sách 8000.

| Báo giá | Dữ liệu | Trạng thái |
|-|-|-|
| K1 | ba cờ `true`, 7000 + 1000 | hợp lệ, tổng 8000, bằng ngân sách |
| K2 | ba cờ `true`, 6500 + 900 | hợp lệ, tổng 7400 |
| K3 | ba cờ `true`, 8500, `shipping` là `null` | loại, `OVER_BUDGET`, vì riêng giá đã vượt ngân sách |

Kết luận: `RECOMMEND` K2.
`shipping` của K3 không phải thông tin chặn vì K3 đã bị loại.

**Ví dụ 2.** Ngân sách 5000.

| Báo giá | Dữ liệu | Trạng thái |
|-|-|-|
| P1 | `active` là `false`, `price` là `null` | loại, `INACTIVE` |
| P2 | ba cờ `true`, 4000, `shipping` là `null` | chặn |

Kết luận: `CLARIFY` với `quotes[P2].shipping`.
Giá của P2 còn trong ngân sách nhưng tổng chi phí thì chưa biết.
