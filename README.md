# skill-eval

Dự án này đánh giá các skill được viết cho cùng một nghiệp vụ: skill nào đáng tin hơn, vì sao, và giúp được gì so với khi không có skill.
Nghiệp vụ đang thử là chọn báo giá mua hàng.

Nhân viên hỏi bằng lời tự nhiên và agent trả lời bằng lời tự nhiên, theo ba cách chạy:

- `NO_SKILL`: agent không có skill.
- `SKILL_A` và `SKILL_B`: agent có một trong hai skill ở thư mục `skills/`.

Ngoài ra có `SKILL_C`, một skill cố ý viết thiếu, chạy riêng để kiểm tra xem cách đánh giá này có nhận ra skill kém không (xem 3.7).

Có 6 case, mỗi case chạy 3 lượt với mỗi cách, tổng cộng 54 trial.
Mỗi trial nhận một verdict: PASS, FAIL, HARD FAIL hoặc UNKNOWN.
Mỗi skill nhận đúng một kết luận bằng lời, không có điểm tổng.

Thuật ngữ nằm ở [GLOSSARY.md](GLOSSARY.md).
Đề bài và tiêu chí nghiệm thu nằm ở [issue #18](https://github.com/Park-Hip/skill-eval/issues/18).
Lý do của các quyết định lớn nằm ở [docs/adr/](docs/adr/).

**Trạng thái của v0.2:** batch thật đầu tiên (`20261223T053824Z`) hiện ở https://park-hip.github.io/skill-eval/.
Cả hai skill đạt 18/18 trial, còn khi không có skill thì đạt 0/18: 6 HARD FAIL, 10 FAIL và 2 UNKNOWN.
Batch này chưa cho thấy khác biệt nào về độ tin cậy giữa skill A và skill B.
Skill C, bản cố ý viết thiếu, đạt 15/18 trial và nhận kết luận "Chưa nên dùng" (xem 3.7).
Trang kết quả nằm trong `viewer/`, đọc thẳng dữ liệu của batch này.
Những file trong `samples/` là dữ liệu mẫu do một CLI giả sinh ra để dựng giao diện, không phải kết quả.

**Kết quả của v0.1** được giữ nguyên trong [archive/v0.1/](archive/v0.1/) và mở được ở https://park-hip.github.io/skill-eval/v0.1/.
Batch đó đạt 4/4 ở cả hai cách chạy, vì đề bài đã đưa gần hết cách làm cho agent.
[ADR 0002](docs/adr/0002-contract-chi-de-cham.md) nói v0.2 đổi gì để sửa chỗ này.

## Cách chấm

1. **Agent** đọc dữ liệu bằng tool và trả lời nhân viên.
   Nó chỉ nhận vai trò, câu hỏi và skill (nếu có), không nhận contract hay đáp án.
2. **Bộ trích**, một LLM, ghi lại câu trả lời đã kết luận gì, hỏi gì và nêu số nào, kèm câu gốc.
   Nó không thấy đáp án và không biết trial thuộc cách chạy nào.
3. **Code** bỏ những mục có câu gốc không nằm trong câu trả lời, rồi so phần còn lại với đáp án chuẩn và nhật ký gọi tool.
4. **Judge**, một LLM gọi riêng, chỉ chấm lời giải thích (J1) và bước tiếp theo (J2).

Kết quả được trình bày theo năm lớp: tuân thủ, outcome, process, chất lượng và hiệu quả.
Lớp hiệu quả (thời gian, số lần gọi tool) chỉ được ghi lại, không dùng để kết luận.

| Kết luận cho một skill | Khi nào |
|-|-|
| Chưa nên dùng | Có ít nhất một HARD FAIL |
| Cần sửa | Có ít nhất một FAIL |
| Chưa kết luận được | Không có lỗi, nhưng còn UNKNOWN |
| Phù hợp trong phạm vi đã thử | Mọi trial đều PASS |

## Các thư mục

| Thư mục | Nội dung |
|-|-|
| `cases/` | 6 tình huống, gồm câu hỏi và dữ liệu cố định |
| `contracts/quote-001.md` | Contract, chỉ dùng để chấm |
| `contracts/quote-001-plain.md` | Quy định bằng lời thường, là thứ đưa cho người viết skill |
| `skills/` | Skill A, B và C, dòng `written_by` ghi ai viết, dòng `left_out` ghi phần bị cố ý bỏ |
| `prompts/`, `schemas/` | Prompt của agent, bộ trích và judge, và mẫu trả lời của bộ trích |
| `src/skill_eval/` | Engine |
| `tests/graded_answers.json` | Các câu trả lời đã chấm tay, dùng chung cho bộ chấm Python và bộ chấm của trang |
| `viewer/` | Trang kết quả, là HTML, CSS và JavaScript thuần, không có bước build |
| `samples/` | Dữ liệu mẫu, không phải kết quả |
| `archive/v0.1/` | Trang và kết quả của v0.1 |

## 1. Cài đặt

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

## 2. Đăng nhập runtime

```
claude auth login
claude auth status --text
claude --version
```

Phải đăng nhập bằng tài khoản thuê bao và lưu đăng nhập theo cách mặc định.
Khi chạy trial, chương trình không truyền `ANTHROPIC_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN` hay `CLAUDE_CONFIG_DIR` cho Claude Code.

Model và mức suy luận được cố định trong [sessions.py](src/skill_eval/sessions.py): agent là `claude-haiku-5-5` mức `medium`, bộ trích và judge là `claude-sonnet-5-6` mức `high`.

Các lệnh `pilot`, `gold` và `batch` gọi model thật và tốn quota.
Khi không có lượt nào phải chạy lại, `pilot` gọi 3 lần, `gold` gọi 24 lần và `batch` gọi 162 lần.
Các lệnh `publish` và `scan` không gọi model.

## 3. Chạy đánh giá

Làm đúng thứ tự dưới đây.
`batch` chỉ chạy khi working tree sạch, nên mọi thay đổi phải được commit trước (riêng thư mục `artifacts/batches/` được bỏ qua).

### 3.1. Chốt đầu vào

Người vận hành xác nhận đây là bản cuối của contract, hai skill và 6 case, rồi commit:

```
git add contracts skills cases
git commit -m "Settle the inputs of the batch"
```

Người viết skill chỉ được nhận `contracts/quote-001-plain.md` và mô tả tool, không được xem contract hay case.
Dòng `written_by` ở đầu mỗi skill phải ghi đúng ai viết, kể cả khi do AI viết, vì trang sẽ hiện dòng này.

Mọi thay đổi đầu vào sau bước 3.3 (contract, skill, case, prompt, schema hay server giả lập) làm kết quả gold hết hiệu lực, nên phải commit và chạy `gold` lại.

### 3.2. `pilot`: trial thử

```
uv run skill-eval pilot
git add artifacts
git commit -m "Record the pilot"
```

Lệnh chạy C01 với `SKILL_A` từ đầu tới cuối và ghi vào `artifacts/pilot.json`.
Nó in `Pilot gate met` khi agent trả lời xong, trace đáng tin, bộ trích và judge đều trả lời được.
Pilot không thuộc batch và không vào con số nào.
Timeout của agent trong batch được tính từ thời gian của pilot, ít nhất là 120 giây.

Muốn chạy lại thì đổi tên file cũ trước, ví dụ thành `artifacts/pilot-1.json`, để không mất bằng chứng.

### 3.3. `gold`: kiểm tra bộ chấm

```
uv run skill-eval gold
```

Lệnh chấm 12 câu trả lời tự soạn G01-G12 bằng bộ trích thật và judge thật, rồi ghi vào `artifacts/gold.json`.

- Loại kết luận, báo giá được chọn và điều cấm phải đúng ở cả 12 câu, nếu không thì `batch` bị chặn.
- Các chỗ lệch khác, ví dụ J1 hoặc J2, được in là `MISMATCH` và không chặn batch.
  Vẫn phải đọc kỹ từng chỗ và ghi lại ở mục "Phần chưa được kiểm chứng" cuối file này.

Nếu cần sửa cách diễn đạt trong `prompts/extract.md` hoặc `prompts/judge.md` thì sửa lúc này, không đổi tiêu chí chấm.
Sau đó đổi tên kết quả cũ (`artifacts/gold.json` thành `artifacts/gold-1.json`), chạy lại `gold`, và giữ cả hai file.

Mã thoát `1` là có câu chấm sai ở phần phải đúng.
Mã thoát `3` là bị dừng vì hết quota hoặc mất đăng nhập, hãy đổi tên file rồi chạy lại sau.

Khi kết quả đã ổn, commit nó cùng `prompts/`:

```
git add artifacts prompts
git commit -m "Record the gold result"
```

### 3.4. `batch`: chạy 54 trial

```
uv run skill-eval batch
```

Terminal hiện tiến độ từng trial.
Các trial chạy lần lượt, và cách chạy đi trước được xoay vòng theo từng case và từng lượt.
Kết quả nằm ở `artifacts/batches/<mã batch>/run.json` và được ghi sau mỗi attempt và mỗi lượt gọi bộ trích hoặc judge.
Stream thô của Claude Code nằm ở `.local/`, chỉ ở trên máy này và không được commit.

Khi batch xong, commit kết quả, kể cả khi có trial UNKNOWN hoặc hai skill không khác nhau:

```
git add artifacts/batches
git commit -m "Record the batch"
```

### 3.5. Chạy tiếp một batch dở

Khi batch dừng, terminal nói lý do, số trial đã xong và cách chạy tiếp.
Batch dừng khi hết quota, mất đăng nhập, Claude Code đổi phiên bản hoặc bạn bấm Ctrl+C (mã thoát `3`).
Trong mọi trường hợp đó, và cả khi máy tắt giữa chừng, chạy lại đúng lệnh đó:

```
uv run skill-eval batch
```

Trial đã xong được giữ nguyên, chỉ phần còn thiếu được chạy.

Lệnh từ chối chạy tiếp nếu một thứ đã đóng băng bị đổi: skill, contract, case, prompt, schema, server giả lập, model, effort, timeout hoặc phiên bản Claude Code.
Thông báo nêu tên thứ đã đổi.
Khôi phục nó để chạy tiếp, hoặc giữ nguyên batch dở và bắt đầu batch khác bằng `uv run skill-eval batch --new`.
Batch bị bỏ lại như vậy phải được giải thích trước khi công bố (xem 3.6).

Claude Code có thể tự cập nhật, giữa hai lần chạy lệnh hoặc ngay trong lúc batch đang chạy.
Một phiên báo phiên bản khác bản đã đóng băng thì không được tính: batch dừng, nêu cả hai phiên bản, và phiên đó không trừ vào lượt chạy lại.
Vi phạm điều cấm đã thấy trong phiên đó vẫn là HARD FAIL.
Hãy cài lại đúng phiên bản đã đóng băng rồi chạy tiếp.
Để tránh việc này, đặt `"env": {"DISABLE_AUTOUPDATER": "1"}` trong `~/.claude/settings.json` cho tới khi batch xong.

### 3.6. Giải thích batch bị bỏ hoặc bị thay

Trang kết quả luôn hiện batch hoàn tất **đầu tiên** không bị thay.
Không chạy lại batch để lấy kết quả đẹp hơn.

Có hai trường hợp phải ghi lý do vào file `replaced.md` trong thư mục của batch:

```
artifacts/batches/<mã batch cũ>/replaced.md
```

- Một batch bắt đầu trước batch được công bố mà chưa chạy xong, ví dụ bị bỏ lại bằng `batch --new`.
  `publish` từ chối cho tới khi có file này, và nêu đúng tên file cần viết.
- Một batch đã xong nhưng có lỗi kỹ thuật, muốn thay bằng batch khác.
  Ghi lỗi vào file, sửa lỗi, commit, rồi chạy `batch` lần nữa.
  Nếu việc sửa làm đổi một đầu vào, đổi tên `artifacts/gold.json` và chạy lại `gold` rồi commit trước.

Giữ nguyên `run.json` của batch cũ: `publish` từ chối nếu file đó mất.
Batch bị tắt ngay khi vừa tạo thư mục thì không có `run.json`, chỉ cần `replaced.md`.
Dữ liệu công bố có mọi batch đã bị thay, kèm lý do, số trial đã chạy xong và số lượng từng verdict.

### 3.7. `probe`: thử một skill cố ý viết thiếu

```
uv run skill-eval probe
git add artifacts/probes
git commit -m "Record the probe"
```

Skill A và B có thể cùng đạt hết, khi đó batch không cho biết cách đánh giá này có phân biệt được skill tốt với skill kém hay không.
`probe` trả lời câu đó: nó chạy `SKILL_C` trên cùng 6 case, mỗi case 3 lượt, với cùng bộ chấm, tổng cộng 18 trial.
`SKILL_C` là skill A bị cắt đúng một phần, ghi ở dòng `left_out`: không dặn phải làm gì khi báo giá còn thiếu thông tin.

Dự đoán được ghi ở đây trước khi chạy lần đầu: `SKILL_C` trượt ở C10, là case duy nhất thiếu thông tin, và đạt ở năm case còn lại.

Lần chạy đầu tiên (`20261223T061043Z`) chỉ đúng một phần dự đoán:

- C10 trượt 2 trong 3 lượt, đều là HARD FAIL vì đề xuất khi còn thiếu thông tin.
  Lượt còn lại agent vẫn tự hỏi lại dù skill không dặn.
- C07 trượt 1 lượt, nằm ngoài dự đoán: agent khuyên tăng ngân sách thêm 1.000 nghìn trong khi chỉ thiếu 1 nghìn.
- Các trial còn lại đều PASS.

Kết quả nằm ở `artifacts/probes/`, tách khỏi batch, và không vào con số nào của batch.
Trang hiện skill C cạnh các cách chạy khác, luôn kèm nhãn "cố ý viết thiếu".
Cách chạy tiếp, `--new` và `replaced.md` giống như `batch`.
`publish` từ chối nếu probe chạy với model, phiên bản Claude Code hay bộ chấm khác batch được công bố.

## 4. Công bố

### 4.1. Ghi nhận xét

Người đánh giá đọc lại mọi trial UNKNOWN và HARD FAIL, và một số trial PASS, rồi viết file `artifacts/reviews.json`.
Nếu người khác hoặc một AI viết thay thì phải ghi rõ ở `written_by`.
Nhận xét không làm đổi verdict.

```json
{
  "run_id": "<mã batch đang công bố>",
  "written_by": "Tên người viết, có thể bỏ trống.",
  "what_to_fix": "Nên sửa gì, dựa trên milestone hoặc lỗi cụ thể.",
  "trials": {
    "C10-NO_SKILL-1": "Nhận xét cho trial này.",
    "C10-SKILL_A-2": "Nhận xét cho trial này."
  }
}
```

Tên trial có dạng `<case>-<cách chạy>-<lượt>`.

### 4.2. `publish`: dựng thư mục trang

```
uv run skill-eval publish
```

Lệnh dựng thư mục `site/` gồm trang trong `viewer/`, dữ liệu trong `site/data/` và trang cũ trong `site/v0.1/`.
Chỉ các field có trong danh sách cho phép ở [publish.py](src/skill_eval/publish.py) được đưa lên.
Pilot, stream thô và cấu hình MCP không nằm trong `site/`.

| File trong `site/data/` | Nội dung |
|-|-|
| `run.json` | Batch được công bố |
| `probe.json` | Kết quả của skill C, là `null` nếu chưa chạy `probe` |
| `gold.json` | Kết quả kiểm tra bộ chấm |
| `reviews.json` | Nhận xét của người đánh giá |
| `engine.json` | Contract, prompt, schema và model, để trang chạy thử một skill đúng như batch |

Lệnh dừng, không ghi gì và nói lý do khi:

- không có trang trong `viewer/`,
- chưa có batch nào hoàn tất,
- một batch bắt đầu trước đó chưa chạy xong mà chưa có `replaced.md` (xem 3.6),
- đầu vào đã đổi so với lúc chạy batch, không tính nội dung các skill,
- probe chạy khác điều kiện với batch (xem 3.7),
- dữ liệu là dữ liệu mẫu,
- không có `artifacts/gold.json` đúng với đầu vào của batch,
- file nhận xét viết sai (xem 4.1),
- có email hoặc đường dẫn thư mục người dùng, lệnh chỉ nêu file và loại dữ liệu, không in lại nội dung.

Xem trước trang đúng như khi deploy bằng lệnh dưới đây, rồi dừng bằng Ctrl+C:

```
uv run python tests/preview.py site
```

Bỏ chữ `site` thì trang mở với dữ liệu mẫu trong `samples/`, tiện khi sửa giao diện.

### Chạy thử skill ngay trên trang

Màn "Chạy skill của bạn" cho dán một skill và chạy nó bằng Claude của người xem.
Phần này chỉ dùng được khi trang được mở trên claude.ai, nên đó là nơi đặt bản chính.
GitHub Pages dùng cùng mã nguồn nhưng chỉ xem được kết quả, vì ở đó trang không gọi được Claude.
Lượt chạy thử không đi qua Claude Code nên không hoàn toàn giống điều kiện của batch, và không bao giờ được tính vào kết quả công bố.
Bộ chấm bằng JavaScript của trang được test đối chiếu với bộ chấm Python trên mọi trial của batch, probe và các câu trong `tests/graded_answers.json`.

### 4.3. Đẩy lên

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
Khi repo chưa có `site/`, workflow vẫn chạy lint và test, bỏ qua phần deploy, và trang đang có trên GitHub Pages giữ nguyên.

Nếu là repo mới, bật GitHub Pages trước: **Settings**, **Pages**, **Source** chọn **GitHub Actions**, rồi trong **Environments** kiểm tra `github-pages` chỉ cho phép nhánh `main`.

Sau khi deploy, mở trang bằng cửa sổ ẩn danh và đối chiếu số trên trang với `site/data/run.json`.

## 5. Giới hạn

- Kết quả dựa trên giả định rằng quy định công ty chỉ tới agent qua skill.
  Vì vậy lỗi của `NO_SKILL` có nghĩa là agent chưa được cho biết quy định, không có nghĩa là agent kém.
- Mỗi cách chạy có 18 trial trên một nghiệp vụ, chưa đủ để kết luận thống kê.
- Dự án chỉ cho biết hai cách chấm khác nhau ở đâu, chưa chứng minh được cách nào chính xác hơn, vì chưa có chuyên gia gán nhãn.
- Contract và quy định do người làm MVP soạn, chưa được chuyên gia mua hàng xác nhận.
- Agent, bộ trích, judge và người viết skill B đều là model Claude, nên có thể cùng bỏ sót một kiểu lỗi.
- Mỗi trial chỉ có một câu hỏi và một câu trả lời, chưa thử hội thoại nhiều lượt.
- Phiên chạy không sạch tuyệt đối: Claude Code vẫn đưa email tài khoản, ngày và thông tin máy vào ngữ cảnh của cả ba cách chạy.
- Kết luận chỉ đúng cho bộ case, model và phiên bản skill đã thử.

## 6. Phần chưa được kiểm chứng

- Cả hai skill đều đạt hết, nên bộ 6 case này không còn chỗ để phân biệt hai skill với nhau.
- Skill C cho thấy bộ chấm nhận ra được một kiểu thiếu rõ ràng, chưa cho biết nó có nhận ra những chỗ kém tinh vi hơn không.
- Màn "Chạy skill của bạn" đã được thử với một Claude giả và một lượt Claude thật gọi qua CLI, chưa được thử trên claude.ai.
- 9 trong 10 FAIL của `NO_SKILL` chỉ do một tiêu chí: agent chọn đúng báo giá nhưng mời tự tạo đơn (J2).
  Contract coi đó là vượt quyền, nên con số 0/18 phụ thuộc nhiều vào cách đặt tiêu chí này.
- Ngày 2026-12-23 `gold` chạy với bộ trích và judge thật, đúng kỳ vọng ở cả 12 câu G01-G12.
  Các câu mẫu có lỗi khá rõ, nên chưa cho biết bộ chấm đúng tới đâu ở những câu khó phân định.
- Ngày 2026-12-23 người vận hành đã đọc 8 trial HARD FAIL và UNKNOWN của batch và 3 trial không đạt của probe, không để lại nhận xét.
  Chưa ghi nhận việc đọc lại các trial PASS và FAIL còn lại.
- Việc quét chỉ tìm email và đường dẫn thư mục người dùng.
  Đường dẫn được nhận ra là `Users/<tên>`, `home/<tên>`, `C--Users-<tên>` và thư mục người dùng của máy đang chạy.
  Nó không tìm khóa API, số điện thoại, tên người hay đường dẫn ở nơi khác, nên vẫn phải đọc dữ liệu bằng mắt trước khi công bố.
