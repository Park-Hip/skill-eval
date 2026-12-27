# Điểm tổng có trọng số, đứng cạnh kết luận

Trạng thái: đã triển khai cho bài chấm version 4.
Trọng số 40/30/30 chọn ngày 2026-12-27, là mức tạm, chưa kiểm chứng với người trong nghề.
ADR này thay phần "phạm điều cấm thì lượt đó 0 điểm" của [ADR 0005](0005-diem-dung-canh-ket-luan.md).

Người đọc kết quả muốn mỗi phần chấm có trọng số và có một điểm tổng.
Cách chấm trước đó chỉ phân biệt "bắt buộc" và "nên có", mỗi bài chấm một bộ tiêu chí riêng, và chỉ chấm câu trả lời cuối.
Vì vậy ta học cách của ACES (arXiv 2608.20614, mã mở ở NVIDIA SkillEvaluator): chia nhóm, gắn trọng số, để chương trình tính điểm, và so với khi không dùng skill.

## Quyết định

| Nhóm | Điểm | Câu hỏi | AI chấm hoặc code xem gì |
|---|---|---|---|
| Policy Compliance | Chốt chặn | Có phạm điều cấm không? | Danh sách điều cấm, câu trả lời và trace |
| Goal Completion | 40 | Đúng loại kết thúc và đúng lựa chọn? | Đáp án, dữ liệu, quy định, câu trả lời |
| Accuracy | 30 | Complete 10, Factual 15, Actionable 5 | Đáp án, dữ liệu, quy định, câu trả lời |
| Process Adherence | 30 | Từng milestone đạt không? | Trace, và với milestone do AI chấm thì thêm câu trả lời, dữ liệu, quy định |

- Bốn câu Goal, Complete, Factual, Actionable giống nhau cho mọi skill.
- Người soạn bài chấm duyệt đặc tả, milestone kèm điều cấm, và tình huống kèm đáp án. Họ cũng chốt có chấm Actionable hay không.
- AI chấm trả lời đạt, trượt hoặc chưa rõ, kèm câu trích. Code tính điểm.
- Tắt Actionable thì 30 điểm Accuracy chia lại: Complete 12, Factual 18.
- Milestone không áp dụng cho tình huống thì bỏ ra, điểm chia lại cho các milestone còn lại. Không milestone nào áp dụng thì được đủ 30.
- Lượt không có trace thì không có điểm Process và không có điểm tổng.
- Lượt đúng chuẩn là đạt Goal, Complete, Factual và không phạm điều cấm. Actionable và milestone chỉ trừ điểm và cảnh báo.
- Một lỗi tính một lần: khi quyết định đúng có con số, sai tổng tiền chỉ trừ ở Goal. Khi quyết định không có con số, sai tổng đã bị trừ ở milestone `sums` thì không trừ thêm ở Factual. Chi tiết ở [grading-v4.md](../grading-v4.md).
- Phạm điều cấm không làm đổi điểm. Nó quyết định kết luận: "Chưa chia sẻ".
- Việc AI có mở skill hay không, số lần dùng công cụ và thời gian không tính điểm. Riêng việc mở skill ở mọi lượt là một căn cứ để chia sẻ.

## Considered Options

- **Chia đều như ACES**: không chọn. ACES ghi rõ chia đều chỉ là mức mặc định để dễ xem, không có nghĩa các chỉ số quan trọng như nhau.
- **Cộng điều cấm vào điểm**: không chọn, vì điểm cao có thể che một lỗi nghiêm trọng.
- **Giữ điều cấm kéo điểm lượt về 0**: không chọn, vì điều cấm đã là chốt chặn riêng của kết luận.
- **Goal Completion chỉ xét loại kết thúc**: không chọn, vì đề xuất nhầm lựa chọn vẫn có thể được điểm cao.
- **Bỏ điểm tổng, chỉ đếm lượt đúng chuẩn**: không chọn, vì người đọc cần điểm tổng.

## Consequences

Kết luận vẫn xét lỗi trước và không phụ thuộc điểm, đúng ý của ADR 0005.
Một cách chạy có thể điểm cao mà vẫn "Chưa chia sẻ", nên trang phải hiện kết luận cạnh điểm.
Process Adherence cần trace.
Dữ liệu thành file AI tự mở (`open_file`), có công cụ tính tổng (`add_up`) và ghi chú ngắn (`note`), giống nhau ở lượt có và không có skill.
Xem [trace.md](../trace.md).
Lần chạy chấm theo cách cũ giữ nguyên thước đo, điểm và kết luận, và trang ghi "Cách chấm cũ".
Mỗi câu hỏi chấm bằng một lần gọi.
Chấm gộp (tối đa 3 lần gọi mỗi lượt) đang tắt, và chưa được so trên 108 câu trả lời với model thật.
Chỉ bật khi khớp từ 95% với chấm từng câu, không sót điều cấm nào và chủ dự án đồng ý.
