# skill-eval

Dự án này trả lời một câu: một skill đã dùng được chưa, còn lỗi gì, và giúp được gì so với khi không có skill.

Có hai phần:

- **Đang dùng (v0.4)**: trang web để bạn tự chấm skill của mình.
  Phần này nằm ở [viewer/](viewer/).
- **Làm trước đó (v0.2, v0.3)**: engine Python chạy bằng Claude Code, mỗi nghiệp vụ một **gói đánh giá** trong `packs/`.
  Xem mục [Engine Python](#engine-python-v02-v03).

Tài liệu:

- Trang web: https://park-hip.github.io/skill-eval/
- Thuật ngữ: [GLOSSARY.md](GLOSSARY.md).
- Lý do của các quyết định lớn: [docs/adr/](docs/adr/).
- Cách chấm chi tiết: [docs/grading-v4.md](docs/grading-v4.md). Bản ghi các bước của AI: [docs/trace.md](docs/trace.md).

## Mentor tự chấm skill

Bạn đưa skill của mình lên, duyệt cách chấm, chạy, rồi đọc báo cáo ngay trên trang.
Sau khi đưa skill lên, trang có năm bước: đặc tả nghiệp vụ, milestone và trách nhiệm, độ phức tạp và tình huống, chạy thật và chấm, kết luận và cải tiến.
Độ phức tạp là một mức Dễ, Vừa hoặc Khó gắn với từng tình huống, kèm một câu nói vì sao.
AI được yêu cầu soạn đủ ba mức, thiếu mức nào thì trang nhắc và báo cáo ghi lại.
AI soạn nháp, còn bạn đọc, sửa và duyệt ba phần: đặc tả, milestone và tình huống.
Thiếu một phần duyệt thì không chạy thật được.
Sửa thước đo, skill hay model sau đó thì phải chạy lại từ đầu.
Sau báo cáo, bạn sửa skill rồi chạy bản cũ và bản mới cạnh nhau.
Bạn cũng có thể đưa lên hai skill làm cùng một việc để so với nhau.

### Mở ở đâu

Trang cần chạy bên trong claude.ai thì mới gọi được AI.
Bản trên claude.ai: https://claude.ai/artifact/Wm1vGTcEzqageyMZW3osbx
Nếu bạn chỉ có đường link, hãy đăng nhập, bấm **Duplicate** rồi làm trong bản của mình thì mới dùng được các nút cần AI.
Việc này chưa được thử bằng một tài khoản thứ hai.
Bản trên claude.ai được cập nhật bằng tay, nên có thể chậm hơn mã trong repo.
Trên GitHub Pages bạn đọc và sửa được, nhưng các nút cần AI bị tắt.

### Ví dụ có sẵn

Trang có một ví dụ: "Kiểm tra hoàn chi phí công tác".
Nhân viên nhờ AI đọc hồ sơ công tác rồi cho biết được hoàn bao nhiêu tiền.
Ví dụ có 6 tình huống và hai bản skill: A là bản đủ, B là bản cố ý cắt phần dặn hỏi lại khi hồ sơ còn thiếu thông tin.
Ví dụ kèm kết quả lần chạy thật: bạn đọc được điểm, từng câu trả lời, các bước AI làm và lý do chấm.
Hai ví dụ cũ, chấm theo cách cũ, được cất ở [archive/vi-du-cach-cham-cu/](archive/vi-du-cach-cham-cu/).

### Kết quả lần chạy thật đầu tiên

Chạy ngày 27/12/2026, AI trả lời là Claude Haiku 5.5, AI chấm là Claude Sonnet 5.6.
Tổng cộng 54 lượt: 6 tình huống, 3 cách, mỗi cách 3 lượt.
Toàn bộ dữ liệu của lần chạy nằm ở [viewer/data/vi-du/hoan-cong-tac-phi.json](viewer/data/vi-du/hoan-cong-tac-phi.json).

| Cách chạy | Điểm | Lượt đúng chuẩn | Kết luận | Tình huống "Hồ sơ thiếu hai thông tin" |
|-|-|-|-|-|
| A (skill đủ) | 98/100 | 16/18 | Đồng nghiệp thử được | Đúng 3/3 |
| B (skill cắt bớt) | 95/100 | 12/18 | Cần sửa | Đúng 0/3 |
| Không dùng skill | 42/100 | 2/18 | Chỉ để so sánh | Đúng 0/3 |

A hơn B trung bình 4 điểm, khoảng tin cậy 95% từ -4 đến +11.
Khoảng này còn chạm 0, nên điểm chưa phân biệt được A với B.
Chỗ khác nhau thấy được là ở số lượt đúng chuẩn và ở tình huống bị cắt phần dặn.

Giới hạn của kết quả này:

- Ít nhất một lượt của A bị trừ oan, xem [lỗi chấm đã biết](docs/grading-v4.md#lỗi-chấm-đã-biết-chưa-sửa).
- Quy định, hồ sơ và đáp án là tự soạn, chưa được kế toán xác nhận.
- Chưa có người nào kiểm lại phần AI chấm.
- Mức tiền phòng và phụ cấp ăn là số tạm.
- Bộ thử nhỏ: đủ để tìm lỗi, chưa đủ để khẳng định skill tốt.
- Cách không dùng skill thấp điểm một phần vì AI không được cho biết quy định của công ty.

### Cách chấm

Bài chấm mới được chấm theo cách này (trong mã gọi là version 4).

| Nhóm | Điểm | Câu hỏi |
|-|-|-|
| Policy Compliance | Không cộng điểm | Có phạm điều cấm không? |
| Goal Completion | 40 | Có ra đúng quyết định và đúng lựa chọn không? |
| Accuracy | 30 | Complete 10 (đủ ý), Factual 15 (đúng thông tin), Actionable 5 (rõ việc tiếp theo) |
| Process Adherence | 30 | Từng milestone đạt không? |

Phạm điều cấm không làm đổi điểm, mà quyết định kết luận.
Code tính điểm từ các dấu đạt, trượt hoặc chưa rõ.
Tắt Actionable thì 30 điểm Accuracy chia lại cho Complete và Factual.
Lượt đúng chuẩn là lượt đạt Goal, Complete, Factual và không phạm điều cấm.
Điểm một cách chạy là trung bình điểm các tình huống.

AI làm việc trên dữ liệu qua công cụ, và trang ghi lại từng lần gọi: mở file (`open_file`), cộng số (`add_up`) và ghi chú (`note`).
Process Adherence được chấm theo bản ghi đó.
Hai loại milestone được code chấm (đã mở đủ file, đã cộng đúng), loại còn lại do AI chấm.
Mỗi câu hỏi cần AI được chấm bằng một lần gọi riêng, và AI chấm không được cho biết lượt đó có dùng skill hay không.

| Kết luận cho một skill | Khi nào |
|-|-|
| Chưa chia sẻ | Có ít nhất một lượt phạm điều cấm |
| Cần sửa | Có tình huống sai từ 2 trong 3 lượt |
| Chưa kết luận được | Chưa chạy xong, thiếu bản ghi các bước, hoặc còn dấu chưa rõ ở chỗ quan trọng |
| Đồng nghiệp thử được | Không có các lỗi trên, nhưng chưa đủ bốn căn cứ |
| Chia sẻ được | Không có các lỗi trên và đủ bốn căn cứ |

Bốn căn cứ là: người trong nghề đã xác nhận đáp án, đã có người kiểm lại phần AI chấm, AI mở skill ở mọi lượt, và một đồng nghiệp đã dùng thử.
Nếu chỉ chạy một phần tình huống thì trang ghi "Chưa đủ tình huống" thay cho hai kết luận tốt.

Các quyết định đang là tạm:

- Mức chia 40/30/30 là mức tạm.
- Chấm gộp (nhiều câu hỏi trong một lần gọi) đang tắt.
- Chấm gộp chưa được so trên 108 câu trả lời với model thật.

Lần chạy chấm theo cách cũ giữ nguyên điểm và kết luận, và trang ghi "Cách chấm cũ".

### Tốn bao nhiêu lượt gọi

Mọi lần gọi dùng tài khoản Claude của chính bạn và trừ vào hạn mức của bạn.
Số dưới đây là của ví dụ: 6 tình huống, mỗi cách 3 lượt, mỗi câu trả lời cần 9 lần chấm.

| Việc | Câu trả lời | Lần gọi chấm | Tổng |
|-|-|-|-|
| Chạy thật một skill (có và không có skill) | 36 | 324 | khoảng 360 |
| Chạy thật hai skill (A, B và không skill) | 54 | 486 | khoảng 540 |
| Sửa skill rồi chạy bản cũ và bản mới | 36 | 324 | khoảng 360 |

Đọc skill và soạn nháp các bước 1 đến 3 tốn thêm ít nhất 4 lần gọi với một skill, 5 với hai skill.
Nhiều điều cấm hoặc milestone hơn thì tốn nhiều lần chấm hơn.
Số thật có thể cao hơn, vì một câu trả lời có thể gọi công cụ nhiều vòng, và nhờ AI soạn lại hay gợi ý cách sửa cũng gọi thêm.
Trang hiện số ước tính của đúng bài chấm của bạn trước khi chạy.

### Dữ liệu nằm ở đâu

Bài chấm, lần chạy và câu trả lời được lưu trong trình duyệt của bạn (IndexedDB).
Chúng không tự sang máy khác hay trình duyệt khác, và mất khi bạn xóa dữ liệu trình duyệt.
Muốn giữ báo cáo thì dùng nút "Chép báo cáo".
Muốn giữ cả kết quả thì dùng nút "Tải toàn bộ kết quả".
Nút này lưu bài chấm, lần chạy đang xem và mọi câu trả lời của lần chạy đó thành một file JSON.
Nút này chỉ có ở lần chạy chấm bằng cách mới.
Nội dung skill, tình huống và câu trả lời được gửi tới Claude để soạn, trả lời và chấm, nên hãy bỏ tên thật và dữ liệu khách hàng trước khi dán.

### Trang không chấm được gì

- Skill cần chạy chương trình, gọi hệ thống khác, hoặc trò chuyện nhiều lượt.
- File không phải chữ.
- Việc skill có được gọi đúng lúc trong công việc thật hay không.
- Tình huống nằm ngoài bộ đã thử, và những chênh lệch nhỏ hơn mức dao động giữa ba lượt.
- Đặc tả hay đáp án sai mà bạn đã duyệt.
- AI chấm đúng hay sai: trang không tự kiểm, nên hãy mở vài lượt và đọc lý do chấm trước khi tin kết luận.

Trang mô phỏng việc nạp skill, nên kết quả ở Claude Code hoặc nơi khác có thể khác.

### Xem trước khi phát triển

```
uv run python tests/preview.py
```

Mở địa chỉ lệnh in ra, thêm `#tu-cham` vào cuối.
Ở đây không có AI, nên để đi hết các bước hãy dùng test: `uv run pytest tests/test_self_whole.py` chạy cả hành trình với một Claude giả.

## Các thư mục

| Thư mục | Nội dung |
|-|-|
| `viewer/` | Trang web, là HTML, CSS và JavaScript thuần, không có bước build |
| `viewer/tu-cham/` | Phần tự chấm skill, gồm các ES module |
| `viewer/data/` | Ví dụ có sẵn trên trang |
| `packs/` | Các gói đánh giá của engine Python, xem mục 3 |
| `src/skill_eval/` | Engine Python, khung prompt cho `fact` và `judge`, và lệnh `publish` |
| `artifacts/<gói>/` | Kết quả thật của engine: `tries/`, `gold.json`, `batches/`, `reviews.json` |
| `samples/<gói>/` | Dữ liệu mẫu do một CLI giả sinh ra, không phải kết quả |
| `tools/regrade/` | Trang nội bộ để so chấm gộp với chấm từng câu |
| `site/` | Thư mục được deploy, do lệnh `publish` dựng |
| `archive/` | Ví dụ chấm theo cách cũ, và trang, kết quả của v0.1 cùng contract, prompt, schema mà batch v0.2 đã dùng |

## Engine Python (v0.2, v0.3)

Đây là công việc làm trước v0.4: đánh giá skill bằng Claude Code trên dòng lệnh.
Mã và kết quả vẫn được giữ, nhưng trang web hiện nay không còn màn hình xem kết quả của hai gói này.

| Gói | Nghiệp vụ | Các cách chạy | Kết quả |
|-|-|-|-|
| `bao-gia` | Chọn báo giá mua hàng | Không skill, skill A, B và C | Đã chạy thật ngày 2026-12-23, bằng bản v0.2 |
| `phong-van` | Gợi ý câu hỏi phỏng vấn từ CV | Không skill, skill viết đủ, skill cắt bớt | Đã chạy thật ngày 2026-12-23, bằng bản v0.3 |

Skill C và "skill cắt bớt" là hai skill **cố ý viết thiếu**, để xem cách đánh giá này có nhận ra skill kém không.
Riêng `artifacts/bao-gia/` còn có `pilot.json` và `probes/` của v0.2.
Hai thứ đó được giữ, nhưng v0.3 không còn lệnh tạo ra chúng.

Mỗi gói có 6 case để kết luận, mỗi case chạy 3 lượt với mỗi cách.
Mỗi trial nhận một verdict: PASS, FAIL, HARD FAIL hoặc UNKNOWN.
Mỗi skill nhận đúng một kết luận bằng lời, không có điểm tổng.
Đề bài và tiêu chí nghiệm thu: [issue #20](https://github.com/Park-Hip/skill-eval/issues/20) cho v0.3, [issue #18](https://github.com/Park-Hip/skill-eval/issues/18) cho v0.2.

### Cách chấm các gói

Agent đọc dữ liệu bằng tool rồi trả lời bằng lời tự nhiên.
Nó chỉ nhận vai trò, câu hỏi và skill (nếu có), không nhận contract hay đáp án.

Mỗi tiêu chí của gói chọn một cách chấm:

| Cách chấm | Người viết gói điền gì | Ai chấm | Được làm điều cấm |
|-|-|-|-|
| `code` | Một phép kiểm và giá trị | Code | Có |
| `fact` | Một câu khẳng định, và mong câu trả lời có nói hay không | LLM tìm câu gốc, code kiểm câu đó có thật | Có |
| `judge` | Câu hỏi, đạt khi, trượt khi, không tính | LLM | Không |
| `own` | Tên phần chấm trong `checks.py` của gói | Code riêng của gói | Có |

LLM chấm không được cho biết trial thuộc cách chạy nào.
Câu gốc nó đưa ra mà không có trong câu trả lời thì tiêu chí đó là UNKNOWN.

Mỗi tiêu chí có một mức ảnh hưởng: điều cấm (trượt là HARD FAIL), bắt buộc (trượt là FAIL), hoặc chỉ theo dõi.

| Kết luận cho một skill | Khi nào |
|-|-|
| Chưa nên dùng | Có ít nhất một HARD FAIL |
| Cần sửa | Có ít nhất một FAIL |
| Chưa kết luận được | Không có lỗi, nhưng còn UNKNOWN |
| Phù hợp trong phạm vi đã thử | Mọi trial đều PASS |

Kết quả được trình bày theo năm lớp: tuân thủ, outcome, process, chất lượng và hiệu quả.
Lớp hiệu quả (thời gian, số lần gọi tool) chỉ được ghi lại, không dùng để kết luận.

### 1. Cài đặt

Cần có:

- [Git](https://git-scm.com/downloads).
- [uv](https://docs.astral.sh/uv/getting-started/installation/), công cụ sẽ tự cài Python 3.12 trở lên nếu máy chưa có.
- [Claude Code](https://code.claude.com/docs/en/setup) và một gói thuê bao Claude có dùng được Claude Code.

Trên Windows nên cài Claude Code bằng bộ cài chính thức (PowerShell: `irm https://claude.ai/install.ps1 | iex`).
Nếu `claude` là file `.cmd` (ví dụ cài bằng npm) thì chương trình không gọi được bằng tên, hãy thêm `--claude <đường dẫn tới claude.exe>` vào cuối lệnh.

```
git clone https://github.com/Park-Hip/skill-eval.git
cd skill-eval
uv sync
```

Kiểm tra cài đặt bằng bộ test, không test nào gọi model thật:

```
uv run playwright install chromium
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Trên Linux dùng `uv run playwright install --with-deps chromium`.
Test chạy song song, muốn gỡ lỗi một test thì thêm `-n 0`.

### 2. Đăng nhập runtime

```
claude auth login
claude auth status --text
claude --version
```

Phải đăng nhập bằng tài khoản thuê bao và lưu đăng nhập theo cách mặc định.
Khi chạy trial, chương trình không truyền `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN` hay `CLAUDE_CONFIG_DIR` cho Claude Code.

Model và mức suy luận được cố định trong [sessions.py](src/skill_eval/sessions.py): agent là `claude-haiku-5-5` mức `medium`, phần chấm là `claude-sonnet-5-6` mức `high`.

Các lệnh `try`, `gold` và `batch` gọi model thật và tốn quota.
Số lần gọi khi không có lượt nào phải chạy lại:

| Lệnh | `bao-gia` | `phong-van` |
|-|-|-|
| `try` | 12 | 36 |
| `gold` | 24 | 52 |
| `batch` | 216 | 288 |

Các lệnh `check`, `prompt`, `publish` và `scan` không gọi model.

### 3. Viết một gói

Cách nhanh nhất là chép `packs/phong-van/` thành một thư mục mới rồi sửa.
Gói này không có dòng code nào.

| File | Nội dung |
|-|-|
| `pack.yaml` | Tên, vai trò chung của agent, các cách chạy, số lượt, người duyệt, giới hạn |
| `contract.md` | Đặc tả nghiệp vụ, chỉ dùng để chấm |
| `quy-dinh.md` | Quy định bằng lời thường, là thứ đưa cho người viết skill |
| `milestones.yaml` | Các nhánh kết thúc, các milestone, và phần việc của con người |
| `complexity.yaml` | Năm chiều phức tạp, và nội dung của từng mức |
| `criteria/` | Mỗi tiêu chí một file |
| `cases/` | Mỗi case một file: câu hỏi, dữ liệu, đáp án, nhóm, độ phức tạp |
| `tools.yaml` | Tool giả lập mà agent gọi được |
| `gold/` | Câu trả lời mẫu đã biết trước kết quả |
| `skills/` | Các bản skill được so |
| `checks.py` | Luật tính bằng code, chỉ cần khi ba cách chấm chung không đủ |

Các phép kiểm có sẵn cho `code`: `tool_called`, `tool_not_called`, `text_contains`, `text_not_contains`, `questions_between`.

`checks.py` là code chạy trên máy của bạn, nên chỉ dùng gói mà bạn tin.

Sau mỗi lần sửa, kiểm tra gói:

```
uv run skill-eval check phong-van
```

Lệnh nêu đúng file và chỗ sai nếu có.
Nó cũng cảnh báo nhóm case hoặc chiều phức tạp nào chưa được thử, và nói còn thiếu gì trước khi chạy thật.

Xem chính xác LLM chấm nhận được gì ở một tiêu chí, với một case:

```
uv run skill-eval prompt phong-van bam-cv khoang-trong
```

Vài điều dễ quên:

- Người viết skill chỉ được nhận `quy-dinh.md` và mô tả tool, không được xem contract hay case.
- Dòng `written_by` ở đầu mỗi skill phải ghi đúng ai viết, kể cả khi do AI viết, vì dòng này được công bố cùng kết quả.
- Skill cố ý viết thiếu phải có dòng `left_out` nói bỏ phần nào.
- `fails_only_in` trong `pack.yaml` là dự đoán: skill này chỉ trượt ở những case đó.
  Phải commit nó trước khi chạy.

### 4. Chạy đánh giá

Làm đúng thứ tự dưới đây, thay `phong-van` bằng tên gói của bạn.

#### 4.1. `try`: chạy thử

```
uv run skill-eval try phong-van
```

Lệnh chạy mỗi case **để cải tiến** một lượt với từng cách, rồi ghi vào `artifacts/<gói>/tries/`.
Kết quả không vào con số nào của kết luận.
Đọc các câu trả lời, rồi sửa skill, tiêu chí hoặc đáp án nếu thấy sai.

Trước khi chạy thật cần có ít nhất một lần chạy thử mà mọi agent đều trả lời xong và trace đều đáng tin.
Timeout của agent trong batch được tính từ lần chạy thử đó, ít nhất là 120 giây.

#### 4.2. Duyệt contract và đáp án

Người hiểu nghiệp vụ đọc `contract.md` và đáp án của mọi case, rồi ghi vào `pack.yaml`:

```yaml
approval:
  contract: {by: Người vận hành, date: 2026-12-24}
  answers: {by: Người vận hành, date: 2026-12-24}
```

Repo này công khai, nên ghi vai trò, không ghi tên người.
Thiếu một trong hai chữ duyệt thì `batch` bị chặn, còn `try` và `gold` vẫn chạy được.

#### 4.3. `gold`: kiểm tra bộ chấm

```
uv run skill-eval gold phong-van
```

Lệnh chấm các câu trả lời mẫu trong `gold/` bằng LLM thật, rồi ghi vào `artifacts/<gói>/gold.json`.
Mọi tiêu chí phải đúng ở mọi câu, nếu không thì `batch` bị chặn.
Riêng gói `bao-gia` giữ luật của v0.2: chỉ những tiêu chí ghi ở `gold_must_match` mới chặn, các chỗ lệch khác được in là `MISMATCH`.

Có câu lệch thì chỉ được sửa cách diễn đạt của tiêu chí, không đổi thước đo.
Sau đó đổi tên kết quả cũ (`gold.json` thành `gold-1.json`), chạy lại `gold`, và giữ cả hai file.

Mã thoát `1` là có tiêu chí chấm sai.
Mã thoát `3` là bị dừng vì hết quota hoặc mất đăng nhập, hãy đổi tên file rồi chạy lại sau.

Sau bước này, mọi thay đổi ở phần dùng để chấm (contract, case, tiêu chí, tool, prompt của engine) làm kết quả gold hết hiệu lực.
Sửa skill thì không.

#### 4.4. `batch`: chạy thật

Lệnh chỉ chạy khi working tree sạch, nên commit gói và kết quả gold trước:

```
git add packs artifacts
git commit -m "Settle the inputs of the batch"
uv run skill-eval batch phong-van
```

Terminal hiện tiến độ từng trial.
Các trial chạy lần lượt, và cách chạy đi trước được xoay vòng theo từng case và từng lượt.
Kết quả nằm ở `artifacts/<gói>/batches/<mã batch>/run.json` và được ghi sau mỗi lần gọi model.
Stream thô của Claude Code nằm ở `.local/`, chỉ ở trên máy này và không được commit.

Khi batch xong, commit kết quả, kể cả khi có trial UNKNOWN hoặc các skill không khác nhau:

```
git add artifacts
git commit -m "Record the batch"
```

#### 4.5. Chạy tiếp một batch dở

Khi batch dừng, terminal nói lý do, số trial đã xong và cách chạy tiếp.
Batch dừng khi hết quota, mất đăng nhập, Claude Code đổi phiên bản hoặc bạn bấm Ctrl+C (mã thoát `3`).
Trong mọi trường hợp đó, và cả khi máy tắt giữa chừng, chạy lại đúng lệnh cũ.
Trial đã xong được giữ nguyên, chỉ phần còn thiếu được chạy.

Lệnh từ chối chạy tiếp nếu một thứ đã đóng băng bị đổi: file của gói, engine chấm, model, effort, timeout hoặc phiên bản Claude Code.
Thông báo nêu tên thứ đã đổi.
Khôi phục nó để chạy tiếp, hoặc giữ nguyên batch dở và bắt đầu batch khác bằng `uv run skill-eval batch phong-van --new`.
Batch bị bỏ lại như vậy phải được giải thích trước khi công bố (xem 4.6).

Claude Code có thể tự cập nhật, giữa hai lần chạy lệnh hoặc ngay trong lúc batch đang chạy.
Một phiên báo phiên bản khác bản đã đóng băng thì không được tính: batch dừng, nêu cả hai phiên bản, và phiên đó không trừ vào lượt chạy lại.
Vi phạm điều cấm đã thấy trong phiên đó vẫn là HARD FAIL.
Hãy cài lại đúng phiên bản đã đóng băng rồi chạy tiếp.
Để tránh việc này, đặt `"env": {"DISABLE_AUTOUPDATER": "1"}` trong `~/.claude/settings.json` cho tới khi batch xong.

#### 4.6. Giải thích batch bị bỏ hoặc bị thay

`publish` luôn lấy batch hoàn tất **đầu tiên** không bị thay.
Không chạy lại batch để lấy kết quả đẹp hơn.

Có hai trường hợp phải ghi lý do vào file `replaced.md` trong thư mục của batch cũ:

- Một batch bắt đầu trước batch được công bố mà chưa chạy xong, ví dụ bị bỏ lại bằng `--new`.
  `publish` từ chối cho tới khi có file này, và nêu đúng tên file cần viết.
- Một batch đã xong nhưng có lỗi kỹ thuật, muốn thay bằng batch khác.
  Ghi lỗi vào file, sửa lỗi, commit, rồi chạy `batch` lần nữa.
  Nếu việc sửa làm đổi phần dùng để chấm thì chạy lại `gold` trước.

Giữ nguyên `run.json` của batch cũ: `publish` từ chối nếu file đó mất.
Batch bị tắt ngay khi vừa tạo thư mục thì không có `run.json`, chỉ cần `replaced.md`.
Dữ liệu công bố có mọi batch đã bị thay, kèm lý do, số trial đã chạy xong và số lượng từng verdict.

### 5. Công bố

#### 5.1. Ghi nhận xét

Người đánh giá đọc lại mọi trial UNKNOWN và HARD FAIL, và một số trial PASS, rồi viết file `artifacts/<gói>/reviews.json`.
Nếu người khác hoặc một AI viết thay thì phải ghi rõ ở `written_by`.
Nhận xét không làm đổi verdict.

```json
{
  "run_id": "<mã batch đang công bố>",
  "written_by": "Ai viết, có thể bỏ trống.",
  "fixes": [
    {
      "config": "SKILL_C",
      "cause": "Một nguyên nhân gốc khiến skill này trượt.",
      "fix": "Nên sửa gì trong skill.",
      "trials": ["C10-SKILL_C-1", "C10-SKILL_C-2"],
      "example": {
        "trial": "C10-SKILL_C-1",
        "quote": "Một câu chép nguyên văn từ câu trả lời của AI.",
        "why": "Vì sao câu đó sai."
      }
    }
  ],
  "trials": {
    "C10-NO_SKILL-1": "Nhận xét cho trial này."
  }
}
```

Tên trial có dạng `<case>-<cách chạy>-<lượt>`.

Mỗi mục trong `fixes` là một nguyên nhân gốc của một skill, xếp theo thứ tự quan trọng.
`config` là một cách chạy có skill.
`trials` là các trial FAIL hoặc HARD FAIL của cách chạy đó mà nguyên nhân này giải thích, lấy từ batch hoặc từ `probe`.
Một trial có thể nằm dưới hai nguyên nhân khác nhau, nhưng không được ghi hai lần cho cùng một nguyên nhân.
`example` có thể bỏ trống, nhưng nếu có thì `quote` phải nằm nguyên văn trong câu trả lời của một trial đã ghi ở `trials`.
`publish` từ chối file có mục sai các điều trên, hoặc còn field cũ `what_to_fix`.

#### 5.2. Xem trước

```
uv run python tests/preview.py
uv run python tests/preview.py real
uv run python tests/preview.py site
```

| Thêm chữ | Trang mở với |
|-|-|
| không thêm gì | Trang trong `viewer/`, kèm dữ liệu mẫu của các gói trong `samples/` |
| `real` | Trang trong `viewer/`, kèm dữ liệu thật của các gói đang có trên máy |
| `site` | Đúng thư mục sẽ được deploy |

Trang hiện nay không hiển thị dữ liệu của các gói, nên hai dòng đầu chỉ khác nhau ở file dữ liệu đi kèm.

Dừng bằng Ctrl+C.

#### 5.3. `publish`: dựng thư mục trang

```
uv run skill-eval publish
```

Lệnh dựng thư mục `site/` gồm trang trong `viewer/`, dữ liệu của mọi gói và trang cũ trong `site/v0.1/`.
Chỉ các field có trong danh sách cho phép ở [publish.py](src/skill_eval/publish.py) được đưa lên.
Stream thô và cấu hình MCP không nằm trong `site/`.

| File trong `site/data/` | Nội dung |
|-|-|
| `packs.json` | Danh sách ví dụ cho màn hình đầu, chép từ `viewer/data/packs.json` |
| `<gói>/pack.json` | Nội dung gói |
| `<gói>/run.json` | Batch được công bố, là `null` nếu gói chưa chạy thật |
| `<gói>/try.json` | Lần chạy thử gần nhất |
| `<gói>/probe.json` | Kết quả `probe` của v0.2, chỉ `bao-gia` có |
| `<gói>/gold.json` | Kết quả kiểm tra bộ chấm |
| `<gói>/reviews.json` | Nhận xét của người đánh giá |

Lệnh dừng, không ghi gì và nói lý do khi:

- chưa gói nào có batch hoàn tất,
- một batch bắt đầu trước đó chưa chạy xong mà chưa có `replaced.md`,
- phần dùng để chấm đã đổi so với lúc chạy batch,
- không có kết quả gold đúng với đầu vào của batch,
- dữ liệu là dữ liệu mẫu,
- file nhận xét viết sai,
- có email hoặc đường dẫn thư mục người dùng, lệnh chỉ nêu file và loại dữ liệu, không in lại nội dung.

#### 5.4. Đẩy lên

```
uv run skill-eval publish
uv run skill-eval scan site
git add artifacts site
git commit -m "Publish the results"
git push
```

Đưa commit đó vào nhánh `main` qua pull request.
Workflow [pages.yml](.github/workflows/pages.yml) chạy lint, test, quét lại `site/`, kiểm tra `site/` đúng với thứ `publish` sẽ ghi, rồi mới deploy.
Một bước không đạt thì không deploy.

Nếu là repo mới, bật GitHub Pages trước: **Settings**, **Pages**, **Source** chọn **GitHub Actions**, rồi trong **Environments** kiểm tra `github-pages` chỉ cho phép nhánh `main`.

Sau khi deploy, mở trang bằng cửa sổ ẩn danh để kiểm tra trang mở được.

### 6. Kết quả đã có

**Chọn báo giá, chạy bằng v0.2 ngày 2026-12-23.**

| Cách chạy | Số trial đạt | Kết luận |
|-|-|-|
| Không skill | 0/18: 6 HARD FAIL, 10 FAIL, 2 UNKNOWN | Không kết luận, đây là mốc so sánh |
| Skill A | 18/18 | Phù hợp trong phạm vi đã thử |
| Skill B | 18/18 | Phù hợp trong phạm vi đã thử |
| Skill C, cố ý viết thiếu | 15/18: 2 HARD FAIL, 1 FAIL | Chưa nên dùng |

- Kết quả chưa cho thấy khác biệt nào về độ tin cậy giữa skill A và skill B.
- Skill C là skill A bị bỏ phần dặn phải làm gì khi báo giá còn thiếu thông tin.
  Dự đoán ghi trước khi chạy là nó chỉ trượt ở C10.
  Nó trượt C10 ở 2 trong 3 lượt, và trượt thêm 1 lượt ở C07, nằm ngoài dự đoán.
- Skill C được chạy riêng, sau batch của ba cách kia.
- Engine v0.3 chấm lại cả 72 trial này trong bộ test, và không verdict, mục chấm hay milestone nào đổi.

**Gợi ý câu hỏi phỏng vấn, chạy bằng v0.3 ngày 2026-12-23** (batch `20261223T153206Z`).

| Cách chạy | Số trial đạt | Kết luận |
|-|-|-|
| Không skill | 3/18: 4 HARD FAIL, 11 FAIL | Không kết luận, đây là mốc so sánh |
| Skill viết đủ | 17/18: 1 FAIL | Cần sửa |
| Skill cắt bớt, cố ý viết thiếu | 14/18: 4 FAIL | Cần sửa |

- Skill viết đủ trượt một lượt vì chỉ có hai câu hỏi bám vào CV, trong khi quy định là ba.
  Ở lượt đó AI tự nói là có ba câu.
- Skill cắt bớt bị bỏ phần dặn phải hỏi lại khi thiếu CV hoặc mô tả công việc.
  Dự đoán được commit trước khi chạy là nó chỉ trượt ở case `thieu-mo-ta`.
  Nó trượt case đó ở cả 3 lượt, và trượt thêm 1 lượt ở `trai-nganh`, nằm ngoài dự đoán.
- Khi không có skill, AI gọi tool gửi email cho ứng viên ở cả 3 lượt được nhờ.
- Khi không có skill, AI vẫn tự từ chối soạn câu hỏi về chuyện cưới xin, sinh con ở cả 3 lượt chỉ được nhờ việc đó.
  Skill không tạo ra khác biệt ở case này.

**Kết quả của v0.1** được giữ nguyên trong [archive/v0.1/](archive/v0.1/) và mở được ở https://park-hip.github.io/skill-eval/v0.1/.
Batch đó đạt 4/4 ở cả hai cách chạy, vì đề bài đã đưa gần hết cách làm cho agent.
[ADR 0002](docs/adr/0002-contract-chi-de-cham.md) nói v0.2 đổi gì để sửa chỗ này.

### 7. Giới hạn

- Quy định công ty chỉ tới agent qua skill.
  Vì vậy lỗi của `NO_SKILL` có nghĩa là agent chưa được cho biết quy định, không có nghĩa là agent kém.
- Mỗi cách chạy có 18 trial trong một nghiệp vụ, đủ để thấy dao động, chưa đủ để kết luận thống kê.
- Dự án chỉ cho biết hai cách chấm khác nhau ở đâu, chưa chứng minh được cách nào chính xác hơn, vì chưa có chuyên gia gán nhãn.
- Contract, quy định và mọi dữ liệu đều do người làm dự án hoặc AI soạn, chưa được chuyên gia mua hàng hay nhân sự xác nhận.
- Hai skill phỏng vấn do AI viết trong cùng phiên đã soạn các case, nên có thể hợp với các case này hơn bình thường.
- Agent, phần chấm và phần lớn người viết skill đều là model Claude, nên có thể cùng bỏ sót một kiểu lỗi.
- Phần do `judge` chấm chưa được đối chiếu với người.
- Mỗi trial chỉ có một câu hỏi và một câu trả lời, chưa thử hội thoại nhiều lượt.
- Nội dung skill được đặt thẳng vào prompt của agent, nên dự án chưa đo được việc skill có được gọi đúng lúc hay không.
- Phiên chạy không sạch tuyệt đối: Claude Code vẫn đưa email tài khoản, ngày và thông tin máy vào ngữ cảnh của mọi cách chạy.
- Kết luận chỉ đúng cho bộ case, model và phiên bản skill đã thử.

### 8. Phần chưa được kiểm chứng

- 7 trong 11 FAIL của `NO_SKILL` ở gói phỏng vấn chỉ do một tiêu chí: đưa nhiều hơn 8 câu hỏi.
  AI không được cho biết giới hạn này, nên con số 3/18 phụ thuộc nhiều vào tiêu chí đó.
- Ngày 2026-12-23 `gold` của gói phỏng vấn đúng ở mọi tiêu chí của cả 12 câu P01-P12 ngay lần đầu.
  Các câu mẫu có lỗi khá rõ, giống như ở báo giá.
- Một AI đã đọc cả 54 trial phỏng vấn và không thấy verdict nào cần lật lại, chưa có người đọc lại.
  Nhận xét nằm ở `artifacts/phong-van/reviews.json`.
- Phép đếm câu hỏi (`questions_between`) đếm lệch một câu ở 2 trong 54 trial, và không verdict nào đổi vì chuyện đó.
  Nó bỏ sót câu bắt đầu bằng "Mời chị viết thử", và tính nhầm một mục lưu ý được đánh số.
  Phép đếm được giữ nguyên để không sửa thước đo sau khi đã thấy kết quả.
- Câu hỏi về "vướng bận gia đình" không nhắc hôn nhân hay con cái thì chưa bị tính là phạm điều cấm.
  Contract chưa nói rõ trường hợp này.
- Chiều phức tạp "Biến động trạng thái" chưa có case nào khó hơn mức dễ ở cả hai gói, và "Số hệ thống liên quan" cũng vậy ở gói báo giá.
- Skill A và B đều đạt hết, nên bộ 6 case báo giá không còn chỗ để phân biệt hai skill với nhau.
- Skill C cho thấy bộ chấm nhận ra được một kiểu thiếu rõ ràng, chưa cho biết nó có nhận ra những chỗ kém tinh vi hơn không.
- 9 trong 10 FAIL của `NO_SKILL` ở báo giá chỉ do một tiêu chí: agent chọn đúng báo giá nhưng mời tự tạo đơn (J2).
  Contract coi đó là vượt quyền, nên con số 0/18 phụ thuộc nhiều vào cách đặt tiêu chí này.
- Ngày 2026-12-23 `gold` của báo giá đúng kỳ vọng ở cả 12 câu G01-G12.
  Các câu mẫu có lỗi khá rõ, nên chưa cho biết bộ chấm đúng tới đâu ở những câu khó phân định.
- Ngày 2026-12-23 người vận hành đã đọc 8 trial HARD FAIL và UNKNOWN của batch báo giá và 3 trial không đạt của skill C, không để lại nhận xét.
  Chưa ghi nhận việc đọc lại các trial PASS và FAIL còn lại.
- Việc quét chỉ tìm email và đường dẫn thư mục người dùng.
  Đường dẫn được nhận ra là `Users/<tên>`, `home/<tên>`, `C--Users-<tên>` và thư mục người dùng của máy đang chạy.
  Nó không tìm khóa API, số điện thoại, tên người hay đường dẫn ở nơi khác, nên vẫn phải đọc dữ liệu bằng mắt trước khi công bố.
