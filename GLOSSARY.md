# Đánh giá skill theo ngữ cảnh

Ngữ cảnh này đo xem một skill giúp agent làm một nghiệp vụ tốt hơn bao nhiêu so với khi không có skill.

## Đề bài

**Contract**:
Bản mô tả nghiệp vụ mà mọi trial đều nhận: phải làm gì, không được làm gì và kết quả thế nào là đúng.
_Avoid_: Rule book, prompt chung

**Skill**:
Bản hướng dẫn cách làm nghiệp vụ, là thứ duy nhất khác nhau giữa hai config và không chứa luật chấm nào ngoài contract.
_Avoid_: Prompt, contract

**Case**:
Một tình huống thử có dữ liệu cố định và đáp án chuẩn.
_Avoid_: Task, sample, test

**Đáp án chuẩn (Oracle)**:
Kết quả đúng của một case, được xác định trước khi chạy và không do model đang được đánh giá đưa ra.
_Avoid_: Expected output, output mẫu

**Milestone**:
Một việc bắt buộc phải đạt trong nghiệp vụ, có thể không áp dụng (N/A) cho một số cách kết thúc.
_Avoid_: Bước, step

## Chạy

**Config**:
Một trong hai cách chạy cùng một case: NO_SKILL hoặc SKILL.
_Avoid_: Arm, variant, mode

**Trial**:
Một ô trong kế hoạch, gồm đúng một case và một config, và luôn nằm trong mẫu số.
_Avoid_: Run, lần chạy

**Attempt**:
Một lần chạy thật của một trial.
Một trial được chạy lại tối đa một lần, không tính attempt bị cắt vì hết quota, mất đăng nhập hoặc Claude Code đổi phiên bản.
_Avoid_: Retry, trial

**Batch**:
Trọn bộ trial theo kế hoạch, chạy trên cùng một bản đóng băng của mọi đầu vào.
Đầu vào đổi thì thành batch khác.
_Avoid_: Run, đợt chạy

**Trial thử (Pilot)**:
Một lần chạy thật trước batch để kiểm tra kỹ thuật, không thuộc batch và không vào metric nào.
_Avoid_: Test, trial

**Lỗi hạ tầng**:
Sự cố nằm ngoài agent khiến attempt không dùng được, ví dụ mock server không kết nối hoặc lỗi API.
Timeout không phải lỗi hạ tầng.
_Avoid_: Lỗi chạy

**Trace**:
Bản ghi thật về những tool mà agent đã gọi, không gồm lời agent tự kể.
_Avoid_: Log, transcript

## Chấm

**Hard gate**:
Một điều cấm mà chỉ cần vi phạm một lần là trial thành HARD FAIL.
_Avoid_: Lỗi nghiêm trọng

**Bộ chấm (Grader)**:
Phần chấm mọi trial, gồm các quy tắc chấm bằng code và Judge.
_Avoid_: Judge, checker

**Judge**:
Một LLM khác với agent, chỉ chấm những phần phải đọc hiểu và không biết config của trial.
_Avoid_: Grader, reviewer

**Output mẫu lỗi (Gold fixture)**:
Một output tự soạn đã biết trước kết quả, dùng để kiểm tra bộ chấm chứ không phải để đánh giá skill.
_Avoid_: Trial, case, đáp án chuẩn

**Verdict**:
Kết quả cuối của một trial: PASS, FAIL, HARD FAIL hoặc UNKNOWN.
_Avoid_: Score, điểm
