# Mentor tự chấm trong trình duyệt bằng tài khoản của họ

Ở v0.3, chỉ người viết được gói và chạy được Claude Code mới đánh giá được một skill.
Người có skill phải nhờ người khác, nên chưa ai biết họ có tự chấm và hiểu được kết quả không.
Vì vậy từ v0.4 mọi việc chạy trong trang web mở trên claude.ai, và trang gọi Claude bằng tài khoản của mentor.
Không cần Claude Code, API key hay máy chủ.

## Considered Options

- **Qua Claude Code của mentor**: dùng lại được engine Python và đúng cách nạp skill thật, nhưng mentor phải cài đặt, gõ lệnh và chuyển file qua lại.
- **Máy chủ riêng có API key**: chạy nền được và giữ dữ liệu chung, nhưng có người phải trả tiền, giữ khóa và nhận skill của người khác về máy mình.
- **Trang web gọi Claude bằng tài khoản của mentor**: mở link là làm được, và skill không rời khỏi trình duyệt ngoài việc được gửi tới Claude.

## Consequences

Phải giữ tab mở trong lúc chạy.
Đóng tab thì dừng, và mở lại mới chạy tiếp được.

Dữ liệu nằm trong IndexedDB của một trình duyệt.
Đổi máy, đổi trình duyệt hoặc xóa dữ liệu duyệt web là mất bài chấm, và không ai khác xem được.

Trang chỉ mô phỏng cách Claude nạp skill, nên kết quả trong Claude Code hoặc nơi khác có thể khác.
Lượt chạy trừ vào gói Claude của mentor và chịu giới hạn của nền tảng.

Engine Python không đổi.
Luật chấm bằng code được viết lại bằng JavaScript, nên hai bên phải được giữ khớp bằng test.
