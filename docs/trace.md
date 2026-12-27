# Trace của một lượt chạy (bài chấm version 4)

`trial.trace` là danh sách `{ n, tool, input, output, ms }` theo thứ tự gọi, `n` bắt đầu từ 1.
Không có trường `trace` hoặc `trace: null` nghĩa là không được ghi lại.
`trace: []` nghĩa là đã ghi và AI không gọi công cụ nào.
`input` và `output` là đúng những gì công cụ nhận và trả lại, `ms` là thời gian chạy công cụ.
Gọi lỗi có `output.error`.

## Biết một file đã được đọc đủ hay chưa

Kết quả công cụ bị nền tảng giới hạn ở 32 KB, nên nội dung dài được chia thành nhiều phần.
Áp dụng cho `open_file`, `open_skill` và `read_skill_file`.

Chỉ xét các lần gọi cùng công cụ, cùng `input.path` (với `open_skill` thì không có `path`) và không có `output.error`.
File đã được đọc đủ khi:

- có một kết quả không có `output.parts`, khi đó `output.content` là toàn bộ nội dung;
- hoặc các giá trị `output.part` phủ hết từ 1 đến `output.parts`.

Ghép `output.content` theo thứ tự `output.part` sẽ được đúng nội dung gốc.
Với `open_skill`, ghép `output.files` theo cùng thứ tự sẽ được danh sách file của skill.
Một phần được đọc nhiều lần thì chỉ tính một lần.

## `add_up`

`output.total` là số khi tổng đúng tuyệt đối viết được bằng một số.
Ngược lại `output.total` là chuỗi chữ số của tổng đúng, ví dụ `"10000000000000001"`.
Phép cộng tính trên các số trang nhận được, đã lưu nguyên trong `input.items`.

## Trước khi đưa cho AI chấm

Bỏ các lần gọi `open_skill` và `read_skill_file`, rồi đánh lại `n`, vì chỗ trống trong `n` cho biết lượt đó có dùng skill.
