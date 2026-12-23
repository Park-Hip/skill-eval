# Đánh giá skill theo ngữ cảnh

Ngữ cảnh này đo xem trong các skill viết cho cùng một nghiệp vụ, skill nào đáng tin hơn, vì sao, và giúp được gì so với khi không có skill.

## Đề bài

**Contract**:
Thước đo để chấm một nghiệp vụ: phải làm gì, không được làm gì và kết quả thế nào là đúng.
Contract không bao giờ được đưa cho agent.
_Avoid_: Rule book, prompt chung, quy định

**Quy định**:
Bản quy định nghiệp vụ bằng lời thường mà mọi người viết skill cùng nhận, không có mã quy tắc và không có case.
_Avoid_: Contract, policy

**Skill**:
Bản hướng dẫn cách làm nghiệp vụ, là thứ duy nhất khác nhau giữa các config và là đường duy nhất đưa quy định tới agent.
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
Một trong ba cách chạy cùng một case: NO_SKILL, SKILL_A hoặc SKILL_B.
Với người đọc không chuyên thì gọi là "cách chạy".
_Avoid_: Arm, variant, mode

**Trial**:
Một ô trong kế hoạch, gồm đúng một case, một config và một lượt, và luôn nằm trong mẫu số.
_Avoid_: Run, lần chạy

**Lượt**:
Số thứ tự lặp lại của cùng một case và config, dùng để thấy kết quả có ổn định không.
_Avoid_: Attempt, vòng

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

**Phép thử độ nhạy (Probe)**:
Một bộ trial chạy riêng trên một skill cố ý viết thiếu (SKILL_C), để xem bộ chấm có nhận ra chỗ thiếu không.
Kết quả của nó không vào con số nào của batch.
_Avoid_: Batch, pilot, gold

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
Phần chấm mọi trial, gồm Bộ trích, các quy tắc chấm bằng code và Judge.
_Avoid_: Judge, checker

**Bộ trích (Extractor)**:
Một LLM ghi lại câu trả lời tự do đã kết luận gì, hỏi gì và nêu số nào, kèm câu gốc, nhưng không chấm đúng sai.
_Avoid_: Judge, parser

**Judge**:
Một LLM khác với agent, chỉ chấm những phần phải đọc hiểu và không biết config của trial.
_Avoid_: Grader, reviewer

**Chưa đủ bằng chứng (NOT_SHOWN)**:
Mức của một milestone khi câu trả lời không sai nhưng không cho thấy việc đó đã được làm.
Mức này không tính là đạt và không làm trial mất PASS.
_Avoid_: UNKNOWN, FAIL

**Câu trả lời mẫu (Gold fixture)**:
Một câu trả lời tự soạn đã biết trước kết quả, dùng để kiểm tra bộ chấm chứ không phải để đánh giá skill.
_Avoid_: Trial, case, đáp án chuẩn

**Verdict**:
Kết quả cuối của một trial: PASS, FAIL, HARD FAIL hoặc UNKNOWN.
_Avoid_: Score, điểm

**Kết luận**:
Nhận định duy nhất cho một skill sau cả batch: Chưa nên dùng, Cần sửa, Chưa kết luận được hoặc Phù hợp trong phạm vi đã thử.
_Avoid_: Verdict, xếp hạng, điểm tổng
