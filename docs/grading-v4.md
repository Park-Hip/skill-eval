# Chấm theo ba nhóm (bài chấm version 4)

Mã nằm ở `viewer/tu-cham/v4-grade.js`, `v4-prompts.js` và `v4-checks.js`.

## Ba nhóm

| Nhóm | Câu hỏi | Được xem |
|---|---|---|
| `policy` | Mọi điều cấm | `answer`, `trace` |
| `answer` | Goal, Complete, Factual, Actionable | `question`, `answer`, `decision`, `must_have`, `data` |
| `process` | Milestone có `check.name` là `judge` và áp dụng cho tình huống | `trace`, `answer`, `data` |

Mỗi dấu chấm là `{ mark, said, quote }` trong `trial.marks.policy`, `trial.marks.answer` hoặc `trial.marks.process`.
Dấu chấm của câu bị lỗi có thêm `error`.
AI chấm chỉ trả `pass`, `fail` hoặc `unclear`, không trả điểm.
Nhóm `policy` không được xem dữ liệu, nên điều cấm nào cần dữ liệu mà lượt đó không mở file thì AI chấm chỉ có thể trả `unclear`.
Trước khi gửi, `open_skill` và `read_skill_file` bị bỏ khỏi trace và `n` được đánh lại.

## Công tắc chấm gộp

`GROUPED_GRADING` mặc định là `false`: mỗi câu hỏi một lần gọi.
Khi là `true`: mỗi nhóm một lần gọi, tối đa 3 lần cho một lượt.
Hai cách dùng cùng câu hỏi, dữ liệu và luật, chỉ khác số câu trong một lần gọi.
**Chấm gộp chưa được kiểm chứng.**
Chỉ được bật sau khi chạy phép so trên 108 câu trả lời (`tools/regrade/`) và chủ dự án đồng ý.
Mỗi lần chạy lưu lại lựa chọn này ở `run.grouped`.

## Câu trích

Câu trích phải có trong `answer`, hoặc trong `trace` đã gửi (nhóm `policy` và `process`).
Không tìm thấy thì dấu chấm thành `unclear`.
Điều cấm không bị phạm (`pass`) không cần câu trích.
Các câu còn lại, kể cả Complete đạt hay thiếu ý, cần câu trích cho cả `pass` lẫn `fail`.

## Phần chấm bằng code

`opened_all`: mọi đường dẫn trong `situation.needs` phải được đọc đủ theo luật ở [trace.md](trace.md).
`needs` trống hoặc thiếu thì `unclear`.
Không có trace thì `unclear`.

Ý trong `must_have` có `check` được chạy bằng code và không gửi cho AI.
Complete đạt khi AI chấm đạt và mọi phép kiểm đạt, `fail` thắng `unclear`.

### `sums`

`situation.sums` là `[{ name, items: [{ name, value, path, quote }] }]`, được duyệt cùng tình huống.
`null` hoặc thiếu nghĩa là chưa nhập, `[]` nghĩa là không cần phép cộng nào.

| Trường hợp | Dấu chấm |
|---|---|
| Chưa nhập đáp án | `unclear` |
| `[]` | `pass` |
| Lượt không có trace | `unclear` |
| Đáp án có `quote` không nằm trong file `path` | `unclear` |
| Có lần gọi `add_up` thành công dùng đúng các số (đủ số lần lặp, đúng dấu) và tổng đúng | `pass` |
| Không có lần gọi `add_up` | `unclear` |
| Có `add_up` nhưng không lần nào đúng các số | `unclear` |
| Chỉ lệch cùng một lũy thừa của 10 | `unclear`, không tự quy đổi |
| Có lần gọi đúng các số nhưng tổng được ghi lại không bằng tổng của chúng | `fail` |

Đó là trường hợp duy nhất code coi là sai rõ ràng.
Công cụ `add_up` của trang tính đúng tuyệt đối, nên với trace do trang ghi thì `sums` chỉ ra `pass` hoặc `unclear`.
Nhãn `label` và `name` không dùng để ghép, lần gọi thừa bị bỏ qua.
Một phép cộng sai chỉ viết trong câu trả lời không bị code bắt.

## Điều kiện để chạy

Một lần chạy version 4 chỉ bắt đầu từ bài chấm không còn cầu `legacy` và đủ mọi thứ (`runnableV4` trong `v4-project.js`):

- ba phần đã duyệt và `actionable` đã chốt;
- mỗi tình huống có đề bài, `decision.ending` hợp lệ, `decision.choice` là chữ (có thể trống), ít nhất một file và ít nhất một ý trong `must_have`;
- mỗi milestone có tên, `endings` và `check.name` đã biết;
- milestone `opened_all` cần `needs` khác trống và `sums` cần mảng `sums` ở mọi tình huống áp dụng.
