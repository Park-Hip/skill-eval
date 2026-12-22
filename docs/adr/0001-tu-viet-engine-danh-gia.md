# Tự viết engine đánh giá nhỏ thay vì dùng framework có sẵn

MVP v0.1 chạy agent bằng Claude Code CLI với subscription và cần bộ luật verdict riêng: HARD FAIL không bị judge ghi đè, UNKNOWN nằm trong mẫu số, milestone có thể N/A.
Không framework nào đã khảo sát có sẵn đủ bộ luật này, nên phần khó nhất vẫn phải tự viết dù chọn framework nào.
Vì vậy ta tự viết một engine Python nhỏ cho 8 trial và chỉ mượn pattern từ các framework.

## Considered Options

- **Inspect AI**: đường tích hợp Claude Code có sẵn đi qua bridge riêng nên không dùng được subscription, và trial không chấm được bị loại khỏi mẫu số.
- **benchflow (runner của SkillsBench)**: cần sandbox, phần `skill_eval` cần API key cho judge và tính lỗi hạ tầng thành 0 điểm.
- **`claude plugin eval`**: không cho viết grader bằng code và tính lỗi API thành 0 điểm.
- **Promptfoo**: phương án dự phòng, vì cho viết grader bằng code và theo tài liệu thì dùng được đăng nhập Claude Code.

Bằng chứng chi tiết nằm ở [nghiên cứu kiến trúc](../research/skill-eval-architecture-study.md).

## Consequences

Runner phải trả về dữ liệu trial độc lập với grader và viewer, để sau này đổi sang framework khác mà không phải viết lại luật chấm.
Nên xem lại quyết định này khi có API key và cần nhiều provider, khi cần hàng trăm trial, hoặc khi agent phải chạy code không tin cậy.
