# Mỗi nghiệp vụ là một gói file, engine dùng chung

Ở v0.2, đáp án, luật chấm, tool giả lập và trang web đều viết riêng cho báo giá, nên muốn đánh giá skill của nghiệp vụ khác thì phải sửa engine.
Vì vậy từ v0.3 mọi thứ riêng của một nghiệp vụ nằm trong một thư mục ở `packs/`, và engine chỉ chạy, chấm và tổng hợp.
Tiêu chí được chấm bằng ba cách chung là `code`, `fact` và `judge`, còn gói nào cần tính toán riêng thì viết `checks.py` và chấm bằng `own`.

## Considered Options

- **Chép engine cho từng nghiệp vụ**: nhanh cho nghiệp vụ thứ hai, nhưng mỗi lỗi của bộ chấm phải sửa ở nhiều nơi, và hai kết quả không còn cùng một thước đo.
- **Mỗi gói là một module Python kế thừa lớp chung**: linh hoạt nhất, nhưng người viết skill phải biết lập trình mới viết được gói.
- **Chỉ có `judge` cho mọi tiêu chí bằng lời**: ít khái niệm hơn, nhưng judge không được làm điều cấm, nên một điều cấm bằng lời sẽ không có cách chấm nào.
- **Bắt báo giá chuyển hẳn sang ba cách chấm chung**: engine gọn hơn, nhưng kết quả đang lưu không còn chấm lại được để so.

## Consequences

`fact` chỉ hỏi LLM một câu trả lời có nói điều X hay không, và code kiểm câu gốc có thật, nên nó được dùng cho điều cấm.
Cái giá là mỗi tiêu chí `fact` và `judge` tốn một lần gọi model cho mỗi trial.

`checks.py` là code chạy trên máy người đánh giá, nên engine chỉ chạy `checks.py` của gói nằm trong repo.
Nhận gói từ người ngoài thì phải xem lại điểm này trước.

Kết quả v0.2 được giữ nguyên trên đĩa và chỉ được đổi sang dạng mới trong bộ nhớ khi đọc.
Bộ test chấm lại cả 72 trial đó để chắc việc tách engine không làm đổi kết quả nào.

Lệnh `pilot` và `probe` không còn.
Chạy thử (`try`) thay cho `pilot`, còn skill cố ý viết thiếu trở thành một cách chạy bình thường của gói, có nhãn và có dự đoán ghi trước.

Phần chạy thử và sửa case của báo giá trên trang web vẫn viết riêng cho gói đó, trong `viewer/bao-gia/`.
