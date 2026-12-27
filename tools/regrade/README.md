# Thử chấm gộp

Trang nội bộ, không nằm trong trang được publish.
Trang chấm lại 108 câu trả lời trong `archive/vi-du-cach-cham-cu/` bằng bộ câu hỏi mới theo hai cách: mỗi câu hỏi một lần gọi, và mỗi nhóm một lần gọi.

## Cách chạy

Dựng thư mục trang: `uv run python tools/regrade/make.py <thư mục ra>`.
Đăng cả thư mục đó thành một trang riêng tư trên claude.ai, bật quyền gọi Claude (`sample`) cho trang, mở trang rồi bấm Chạy.
Trang chỉ chạy được ở nơi có Claude.
Lỡ dừng giữa chừng thì bấm Chạy lại, chỉ phần còn thiếu mới được hỏi.

## Đọc kết quả

`modes` so hai cách chấm với nhau.
`old_marks` so từng cách với dấu chấm cũ ở những câu đối chiếu được.
`agreement.met` cần khớp từ 95% và không còn cặp nào chưa so được.
`bans.met` cần không bên nào bắt được điều cấm mà bên kia bỏ sót.
`disagreements` liệt kê mọi chỗ lệch.

## Những gì trang này không cho biết

Đáp án có cấu trúc và ý phải có trong `draft-key.json` là bản nháp lấy nguyên văn từ đáp án viết sẵn, **cần người xác nhận**.
Các câu trả lời không có trace, nên nhóm `answer` thử được đủ, nhóm `policy` chỉ thử được khi không có trace và không có dữ liệu, còn nhóm `process` không thử được.
Bảng đối chiếu với dấu cũ chỉ là gần đúng.
Mỗi cách chạy một lần, nên chưa tách được sai khác do gộp với sai khác ngẫu nhiên của AI chấm.
Không có con số nào được công bố trước khi có người chạy thật.
Công tắc `GROUPED_GRADING` trong `viewer/tu-cham/v4-grade.js` vẫn tắt cho tới khi có kết quả chạy thật và chủ dự án đồng ý.
