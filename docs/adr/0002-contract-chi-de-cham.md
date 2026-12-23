# Contract chỉ để chấm, agent trả lời tự do

Ở v0.1, contract nằm trong system prompt của cả hai config và agent phải trả lời theo một mẫu JSON.
Batch đầu tiên đạt 4/4 ở cả hai bên, vì contract và mẫu JSON đã chứa gần hết cách làm.
Mẫu JSON cũng không giống nhân viên dùng skill trong khung chat.
Vì vậy từ v0.2 contract chỉ dùng để chấm, agent hỏi đáp bằng lời tự nhiên, và một LLM gọi là bộ trích ghi lại nội dung câu trả lời để code so với đáp án chuẩn.

## Considered Options

- **Giữ contract trong prompt của mọi config**: công bằng về thông tin, nhưng không còn chỗ cho skill thể hiện đóng góp.
- **Đưa quy định thành tài liệu mà mọi config đều tra được**: hợp lý khi công ty thật sự có tài liệu đó, nhưng hiện chưa biết có hay không.
  Trong lần thăm dò 12 lượt, agent tra được tài liệu thì làm đúng hết, nên phép so sánh nhiều khả năng lại không có chênh lệch.
- **Giữ mẫu JSON cho agent**: chấm dễ, nhưng các ô của mẫu gợi ý cách làm bài.
- **Để judge chấm toàn bộ câu trả lời tự do**: đơn giản hơn, nhưng điều cấm và số liệu không còn được code kiểm tra.

## Consequences

Chênh lệch so với NO_SKILL được đọc là "skill mang quy định công ty tới cho agent", không phải "agent không có skill thì kém".
So sánh chính là giữa hai skill được viết từ cùng một bản quy định.
Bộ trích có thể hiểu sai câu trả lời, nên mỗi mục phải kèm câu gốc được code kiểm tra, và bộ chấm phải đúng trên các mẫu tự soạn trước khi chạy batch.
Cần xem lại quyết định này khi biết công ty có tài liệu quy định mà agent tra được.
