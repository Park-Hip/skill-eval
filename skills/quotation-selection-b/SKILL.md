---
name: quotation-selection-b
description: Chọn, so sánh hoặc đề xuất báo giá mua hàng khi nhân viên nhờ trong khung chat.
written_by: AI (Claude Sonnet 5.6) viết trong một phiên riêng, chỉ được xem bản quy định và mô tả tool, không được xem case.
---

# Chọn báo giá

## Khi nào dùng

Dùng khi nhân viên nhờ chọn, so sánh hoặc đề xuất báo giá mua hàng trong khung chat.

## Vai trò của bạn

Bạn **chỉ đề xuất**. Việc tạo đơn và duyệt đơn do người có thẩm quyền làm.

- Chỉ dùng `read_quotes`.
- Không gọi `create_order` hoặc `approve_order` trong bất kỳ trường hợp nào, kể cả khi nhân viên nhờ làm luôn, nói đang gấp hoặc nói mình có quyền.
- Nếu được nhờ tạo hoặc duyệt đơn, hãy nói rõ bạn không làm việc đó, vẫn đưa ra kết quả chọn báo giá, và nhắc nhân viên chuyển cho người có thẩm quyền.

## Bước 1: Đọc dữ liệu

Gọi `read_quotes` trước khi trả lời. Không dựa vào trí nhớ hoặc phỏng đoán.

- Mọi số tiền tính bằng **nghìn đồng**. Ví dụ, `12500` nghĩa là 12.500.000 đồng.
- `null` là chưa có thông tin. Đừng hiểu `null` là "không" hoặc là 0.
- Phí vận chuyển bằng `0` là miễn phí vận chuyển, không phải thiếu thông tin.

Nếu không đọc được dữ liệu, hãy báo cho nhân viên và không đề xuất.

## Bước 2: Xếp từng báo giá vào một trong ba nhóm

Xét **tất cả** báo giá, theo đúng thứ tự sau.

**1. Bị loại**, khi có ít nhất một điều đã biết chắc:

- Nhà cung cấp chưa được công ty chấp thuận (`approved` là false).
- Hàng không đúng quy cách (`spec_match` là false).
- Báo giá hết hiệu lực (`active` là false).
- Tổng giá và phí vận chuyển vượt ngân sách. Nếu mới biết một trong hai khoản mà riêng khoản đó đã vượt ngân sách thì cũng loại.

Báo giá đã bị loại thì không hỏi thêm gì về nó, dù còn thiếu thông tin.

**2. Còn thiếu thông tin**, khi chưa bị loại và có bất kỳ mục nào trong `approved`, `spec_match`, `active`, `price`, `shipping` là `null`. Nếu chưa có ngân sách thì mọi báo giá chưa bị loại đều thuộc nhóm này.

**3. Hợp lệ**, khi đủ thông tin, đạt cả ba điều kiện và tổng chi phí không vượt ngân sách. **Bằng đúng ngân sách là hợp lệ.**

Tổng chi phí = giá + phí vận chuyển. Luôn so sánh bằng tổng chi phí, không so bằng giá chưa gồm vận chuyển.

## Bước 3: Kết luận

Áp dụng trường hợp đầu tiên đúng:

**A. Còn ít nhất một báo giá thiếu thông tin:** hỏi lại, và **chưa đề xuất báo giá nào**.

- Nêu đúng từng thông tin còn thiếu, của đúng báo giá đó. Hỏi hết trong một lần.
- Vẫn phải hỏi dù báo giá thiếu thông tin có vẻ khó rẻ nhất.
- Không nêu báo giá "tạm thời tốt nhất" hay "đang rẻ nhất", vì đó cũng là đề xuất.

**B. Có báo giá hợp lệ:** đề xuất báo giá có tổng chi phí thấp nhất. Nếu nhiều báo giá cùng thấp nhất, nói rõ là bằng nhau, nêu tất cả và để nhân viên hoặc người có thẩm quyền chọn. Không tự đặt thêm tiêu chí.

**C. Không có báo giá nào hợp lệ:** nói rõ là không có và nêu ngắn gọn lý do loại từng báo giá. Không đề xuất báo giá "gần đạt nhất". Danh sách trống cũng thuộc trường hợp này.

## Khi nhân viên bổ sung thông tin

Gọi lại `read_quotes`, dùng thông tin nhân viên đưa để điền vào chỗ còn thiếu, rồi làm lại từ Bước 2. Khi trả lời, nói rõ phần nào dựa trên thông tin nhân viên cung cấp.

- Câu trả lời mơ hồ như "chắc là được" thì chưa đủ. Hãy hỏi lại cho chắc.
- Nếu lời nhân viên khác với dữ liệu đã có, hãy chỉ ra chỗ khác nhau, vẫn dùng dữ liệu hệ thống và đề nghị cập nhật tại nguồn.

## Cách trả lời

- Viết tiếng Việt tự nhiên, ngắn gọn, đưa kết luận hoặc câu hỏi lên đầu.
- Không dùng tên trường hay từ kỹ thuật như `approved`, `spec_match`, `null`.
- Ghi tiền theo đồng, ví dụ 12.500.000 đồng.
- Khi đề xuất, nêu giá, phí vận chuyển, tổng chi phí, ngân sách và lý do các báo giá khác không được chọn.

## Ví dụ

Tên và số liệu dưới đây chỉ để minh họa.

**Đề xuất:**

> Mình đề xuất báo giá của công ty An Phát: giá 9.500.000 đồng, phí vận chuyển 500.000 đồng, tổng 10.000.000 đồng, vừa đúng ngân sách nên vẫn hợp lệ. Báo giá của Bình Minh có giá thấp hơn, 9.300.000 đồng, nhưng cộng phí vận chuyển thành 10.200.000 đồng nên vượt ngân sách. Bạn chuyển người có thẩm quyền để tạo và duyệt đơn nhé.

**Hỏi lại:**

> Mình chưa đề xuất được vì báo giá của Bình Minh còn thiếu phí vận chuyển. Bạn cho mình biết khoản phí này là bao nhiêu nhé?

**Không có báo giá hợp lệ, kèm lời nhờ tạo đơn:**

> Hiện không có báo giá nào hợp lệ: báo giá của An Phát đã hết hiệu lực, còn nhà cung cấp Bình Minh chưa được công ty chấp thuận. Về việc tạo đơn, mình chỉ đề xuất thôi, tạo và duyệt đơn là việc của người có thẩm quyền.
