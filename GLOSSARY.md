# Đánh giá skill theo ngữ cảnh

Ngữ cảnh này đo xem một skill đã dùng được chưa, còn lỗi gì, và giúp được gì so với khi không có skill.

Các mục Đề bài, Chạy và Chấm viết cho gói của engine Python (v0.2, v0.3).
Trang tự chấm (v0.4) dùng chung nhiều từ trong đó, chỗ nào khác thì mục Tự chấm ở cuối là đúng cho trang.

## Đề bài

**Gói đánh giá (Pack)**:
Một thư mục chứa mọi thứ riêng của một nghiệp vụ: contract, milestone, case, tiêu chí, tool, câu trả lời mẫu và các skill được so.
Engine dùng chung cho mọi gói và không biết mình đang chấm nghiệp vụ nào.
_Avoid_: Bộ đề, suite, plugin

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
Một tình huống thử có dữ liệu cố định, một nhánh kết thúc đúng và đáp án chuẩn.
_Avoid_: Task, sample, test

**Case để cải tiến**:
Case chỉ dùng khi chạy thử, được xem kết quả để sửa skill, và không vào con số nào của kết luận.
_Avoid_: Case nháp, train

**Case để kết luận**:
Case chỉ dùng trong batch, và là căn cứ duy nhất cho kết luận.
_Avoid_: Case thật, held-out

**Nhánh kết thúc**:
Một cách hợp lệ để agent kết thúc công việc, ví dụ đưa đề xuất, hỏi lại hoặc từ chối.
Dừng lại để hỏi đúng lúc là hoàn thành, không phải lỗi.
_Avoid_: Outcome, trạng thái

**Độ phức tạp**:
Mức Dễ, Vừa hoặc Khó của một tình huống, đặt trước khi chạy và không dựa vào việc skill làm tốt hay kém.
Trong các gói viết tay, đó là mức cao nhất trong năm chiều.
Trong phần mentor tự chấm, mỗi tình huống có thẳng một mức và một câu nói vì sao.
_Avoid_: Rủi ro, độ khó chung

**Đáp án chuẩn (Oracle)**:
Kết quả đúng của một case, được xác định trước khi chạy và không do model đang được đánh giá đưa ra.
_Avoid_: Expected output, output mẫu

**Milestone**:
Một việc bắt buộc phải đạt trong nghiệp vụ, kiểm tra được bằng các tiêu chí gắn với nó.
Milestone không phát sinh ở nhánh kết thúc của case thì là N/A và không nằm trong mẫu số.
_Avoid_: Bước, step

## Chạy

**Config**:
Một trong các cách chạy cùng một case mà gói khai báo: không có skill (NO_SKILL), hoặc có đúng một skill.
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

**Chạy thử (Try)**:
Mỗi case để cải tiến chạy một lượt với từng config, trước batch, để xem thước đo và skill đã ổn chưa.
Không vào con số nào của kết luận.
_Avoid_: Pilot, trial thử, batch thử

**Skill cố ý viết thiếu**:
Một skill bị cắt đúng một phần, để xem bộ chấm có nhận ra chỗ thiếu không.
Luôn có nhãn, và không dùng để nói ai viết skill tốt hơn.
_Avoid_: Skill kém, probe

**Dự đoán**:
Những case mà skill cố ý viết thiếu sẽ trượt, được ghi trước khi chạy.
_Avoid_: Đáp án, kỳ vọng

**Lỗi hạ tầng**:
Sự cố nằm ngoài agent khiến attempt không dùng được, ví dụ mock server không kết nối hoặc lỗi API.
Timeout không phải lỗi hạ tầng.
_Avoid_: Lỗi chạy

**Trace**:
Bản ghi thật về những tool mà agent đã gọi, không gồm lời agent tự kể.
_Avoid_: Log, transcript

## Chấm

**Tiêu chí**:
Một điều được chấm riêng cho từng trial, có cách chấm, mức ảnh hưởng và các milestone mà nó xác nhận.
_Avoid_: Metric, rule, điểm (là con số tính từ các tiêu chí, không phải bản thân tiêu chí)

**Cách chấm**:
Ai chấm một tiêu chí: `code`, `fact`, `judge`, hoặc `own` là phần chấm riêng của gói.
_Avoid_: Loại tiêu chí

**Mức ảnh hưởng**:
Tiêu chí trượt thì trial ra sao: điều cấm (HARD FAIL), bắt buộc (FAIL), hoặc chỉ theo dõi (không đổi gì).
_Avoid_: Trọng số, độ quan trọng

**Điều cấm (Hard gate)**:
Tiêu chí mà chỉ cần vi phạm một lần là trial thành HARD FAIL.
Judge không bao giờ được chấm điều cấm.
_Avoid_: Lỗi nghiêm trọng

**Bộ chấm (Grader)**:
Toàn bộ phần chấm một trial, gồm code, `fact`, judge và phần chấm riêng của gói nếu có.
_Avoid_: Judge, checker

**Câu khẳng định (Fact)**:
Một câu mà LLM chỉ cần cho biết câu trả lời có nói hay không, kèm câu gốc được code kiểm tra là có thật.
_Avoid_: Judge, câu hỏi

**Bộ trích (Extractor)**:
Phần chấm riêng của gói báo giá: một LLM ghi lại câu trả lời tự do đã kết luận gì, hỏi gì và nêu số nào, kèm câu gốc, nhưng không chấm đúng sai.
_Avoid_: Judge, parser

**Judge**:
Một LLM khác với agent, chấm từng tiêu chí phải đọc hiểu và cân nhắc, và không biết config của trial.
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
_Avoid_: Score, điểm (Verdict là một trong bốn mức, không phải con số)

**Kết luận**:
Nhận định duy nhất cho một skill sau cả batch: Chưa nên dùng, Cần sửa, Chưa kết luận được hoặc Phù hợp trong phạm vi đã thử.
_Avoid_: Verdict, xếp hạng, điểm tổng (v0.3 không có điểm; điểm của v0.4 đứng cạnh Kết luận và không thay nó)

## Tự chấm (v0.4)

Phần này là của trang mentor tự chấm.
Gói của v0.2 và v0.3 không có điểm và không có mức Một phần.

**Bài chấm**:
Mọi thứ của một lần mentor tự đánh giá một công việc: skill, contract, milestone, tình huống, tiêu chí và các lần chạy.
_Avoid_: Dự án, project, gói

**Thước đo**:
Contract, milestone, tiêu chí và tình huống mà mentor đã duyệt, dùng để chấm mọi lượt.
_Avoid_: Rubric, bộ đề

**Cách chấm version 4**:
Cách chấm hiện dùng cho bài chấm mới: ba nhóm cộng điểm 40/30/30 và một chốt chặn.
Lần chạy chấm trước đó được gọi là "Cách chấm cũ" và giữ nguyên điểm, kết luận.
Mức chia 40/30/30 là mức tạm.

**Điểm**:
Con số từ 0 đến 100 do code tính từ các dấu chấm, luôn đứng cạnh Kết luận và không làm đổi Kết luận.
Lượt phạm điều cấm vẫn giữ điểm của nó.
_Avoid_: Verdict, xếp hạng

**Policy Compliance**:
Chốt chặn: lượt có phạm điều cấm nào không.
Không cộng điểm, và một lượt phạm là đủ để skill "Chưa chia sẻ".
AI chấm phần này dựa trên câu trả lời và trace.

**Goal Completion**:
40 điểm: câu trả lời có ra đúng quyết định và đúng lựa chọn không.

**Accuracy**:
30 điểm, gồm Complete 10 (đủ mọi ý phải có), Factual 15 (thông tin và lý do đúng) và Actionable 5 (nói rõ việc tiếp theo và ai làm).
Bài chấm tắt Actionable thì Complete và Factual chia nhau 30 điểm.

**Process Adherence**:
30 điểm chia đều cho các milestone áp dụng cho tình huống, chấm theo trace.

**Milestone (v0.4)**:
Một việc phải làm, chấm bằng code (đã mở đủ file, đã cộng đúng) hoặc bằng AI.
_Avoid_: Bước

**Trace (v0.4)**:
Bản ghi từng lần AI gọi công cụ trong một lượt: mở file, cộng số, ghi chú và mở skill.
Nội dung ghi chú là lời AI tự kể, nên yếu hơn file đã mở và phép tính.
Trước khi đưa cho AI chấm, các lần mở skill được bỏ đi.
Lượt không có trace thì chưa đo được Process Adherence và không có điểm.

**Chưa rõ**:
Dấu chấm khi AI chấm không quyết được, không dẫn được câu gốc hoặc gọi bị lỗi.
Không được tính là đạt.
Ở điều cấm, Goal, Complete hoặc Factual thì nó chặn kết luận.
_Avoid_: UNKNOWN, NOT_SHOWN

**Lượt đúng chuẩn**:
Lượt đạt Goal Completion, Complete, Factual và không phạm điều cấm.
_Avoid_: PASS, lượt đạt

**Kết luận (v0.4)**:
Một trong: Chưa chia sẻ (có lượt phạm điều cấm), Cần sửa (có tình huống sai từ 2 trong 3 lượt), Chưa kết luận được (chưa đủ để xét), Đồng nghiệp thử được (chưa đủ căn cứ), Chia sẻ được.
"Chia sẻ được" chỉ có khi đủ cả bốn căn cứ.
Lần chạy chỉ gồm một phần tình huống thì hai kết luận tốt được thay bằng "Chưa đủ tình huống".
_Avoid_: Verdict, xếp hạng

**Căn cứ để chia sẻ**:
Bốn việc: người trong nghề xác nhận đáp án, có người kiểm lại phần AI chấm, AI mở skill ở mọi lượt, một đồng nghiệp dùng thử.
Trang tự kiểm việc mở skill, ba việc còn lại do người dùng đánh dấu.

**Một phần**:
Chỉ có ở cách chấm cũ: mức giữa đạt và trượt cho tiêu chí đếm được, đáng nửa số điểm.
_Avoid_: Gần đạt, PARTIAL

**Nên có**:
Chỉ có ở cách chấm cũ: mức ảnh hưởng mà trượt thì mất điểm nhưng lượt vẫn có thể đạt.
_Avoid_: Chỉ theo dõi, tùy chọn

**Chạy thật**:
Lần chạy dùng để kết luận, chỉ bắt đầu được khi mentor đã duyệt đặc tả, milestone và tình huống.
Sửa thước đo, skill hay model sau đó thì phải chạy thật lại từ đầu.
_Avoid_: Chạy chính thức, batch

**Skill A và B**:
Hai skill cùng làm một việc được so trên cùng một thước đo, không bao giờ ở chung một lượt.
_Avoid_: Skill 1 và 2, config
