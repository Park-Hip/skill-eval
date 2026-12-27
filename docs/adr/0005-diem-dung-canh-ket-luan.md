# Điểm đứng cạnh kết luận và không làm đổi kết luận

Trạng thái: còn hiệu lực, trừ phần "phạm điều cấm thì lượt đó 0 điểm".
Phần đó đã được [ADR 0007](0007-diem-tong-co-trong-so.md) thay cho bài chấm version 4.
Lần chạy chấm theo cách cũ vẫn giữ điểm và kết luận như đã chấm.

v0.3 không có điểm tổng, vì một con số dễ che mất một lần phạm điều cấm.
Mentor của v0.4 cần biết skill tốt hơn bao nhiêu sau khi sửa, và hai skill thì skill nào hơn.
Bốn kết luận không trả lời được hai câu đó.
Vì vậy v0.4 có điểm từ 0 đến 100, luôn đứng cạnh kết luận và kèm tình huống thấp nhất.

## Considered Options

- **Chỉ có kết luận như v0.3**: không ai đọc nhầm một trung bình đẹp, nhưng hai skill cùng "Cần sửa" thì không phân biệt được.
- **Kết luận suy ra từ điểm, theo một ngưỡng**: dễ hiểu, nhưng skill phạm điều cấm ít lần vẫn có thể qua ngưỡng.
- **Điểm đứng cạnh kết luận**: so được hai bên mà luật kết luận vẫn giữ nguyên.

## Consequences

Điểm không bao giờ làm đổi kết luận.
Lượt phạm điều cấm là 0 điểm, và skill đó vẫn là "Chưa nên dùng" dù điểm chung cao.

Code tính điểm từ các mức đã chấm.
AI không bao giờ tự nghĩ ra một con số.

Ba lượt mỗi tình huống chỉ thấy được chênh lệch lớn, và chưa có mốc chênh bao nhiêu điểm mới tính là khác.

v0.3 vẫn không có điểm, và kết quả đã lưu của v0.2 và v0.3 không đổi.
