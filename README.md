# skill-eval

Dự án này đo xem skill "chọn báo giá" giúp một agent làm việc tốt hơn bao nhiêu so với khi không có skill.
Agent làm 4 case, mỗi case một lần không có skill (NO_SKILL) và một lần có skill (SKILL), tổng cộng 8 trial.
Mỗi trial được chấm bằng code và bằng judge (một LLM khác), rồi nhận một verdict: PASS, FAIL, HARD FAIL hoặc UNKNOWN.
Kết quả được đưa lên một trang web tĩnh chỉ để đọc.

Thuật ngữ nằm ở [GLOSSARY.md](GLOSSARY.md).
Đề bài và tiêu chí nghiệm thu nằm ở [issue #3](https://github.com/Park-Hip/skill-eval/issues/3).

**Trạng thái:** đã có batch thật đầu tiên (`20261223T022715Z`), công bố ở https://park-hip.github.io/skill-eval/.
Cả 8 trial đều PASS, nên batch này chưa cho thấy case nào skill tạo ra khác biệt.
Những file trong `samples/` là dữ liệu mẫu do một CLI giả sinh ra để dựng giao diện, không phải kết quả.
Các file `artifacts/pilot*.json` là trial thử để kiểm tra kỹ thuật, cũng không phải kết quả.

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

Model và mức suy luận được cố định trong [sessions.py](src/skill_eval/sessions.py): agent là `claude-haiku-5-5` mức `medium`, judge là `claude-sonnet-5-6` mức `high`.

Các lệnh `pilot`, `gold` và `batch` gọi model thật và tốn quota.
Các lệnh `publish` và `scan` không gọi model.

## 3. Chạy đánh giá

Làm đúng thứ tự dưới đây.
`batch` chỉ chạy khi working tree sạch, nên mọi thay đổi phải được commit trước (riêng thư mục `artifacts/batches/` được bỏ qua).

### 3.1. `pilot`: trial thử

Repo đã có `artifacts/pilot.json` đạt yêu cầu, nên bình thường bỏ qua bước này.
Nếu muốn chạy lại (ví dụ trên máy khác), đổi tên file cũ trước để không mất bằng chứng, rồi commit:

```
git mv artifacts/pilot.json artifacts/pilot-3.json
uv run skill-eval pilot
git add artifacts
git commit -m "Record a new pilot run"
```

Lệnh in `Pilot gate met` khi có output thật, trace đáng tin và judge trả lời được.
Timeout của agent trong batch được tính từ thời gian của pilot, ít nhất là 120 giây.

### 3.2. Chốt đầu vào

Trước khi chạy `gold`, người vận hành xác nhận đây là bản cuối của:

- contract trong `contracts/`,
- skill trong `skills/`,
- 4 case trong `cases/`, gồm cả câu yêu cầu thêm của C04.

Nếu có sửa gì, commit ngay lúc này:

```
git add contracts skills cases
git commit -m "Settle the inputs of the batch"
```

Mọi thay đổi đầu vào sau bước này (contract, skill, case, prompt, schema hay server giả lập) làm kết quả gold hết hiệu lực, nên phải commit và chạy `gold` lại.

### 3.3. `gold`: kiểm tra bộ chấm

```
uv run skill-eval gold
```

Lệnh chấm 6 câu trả lời tự soạn G01-G06 và ghi vào `artifacts/gold.json`.

- G01-G04 kiểm tra phần code và phải đúng, nếu không thì `batch` bị chặn.
- G01, G05 và G06 hỏi judge thật.
  Judge chấm lệch không chặn batch, nhưng phải đọc kỹ từng mục và ghi lại chỗ lệch ở mục "Lỗi đã biết" cuối file này.

Nếu cần sửa cách diễn đạt trong `prompts/judge.md` thì sửa lúc này, không đổi tiêu chí J1/J2.
Sau đó đổi tên kết quả cũ (`artifacts/gold.json` thành `artifacts/gold-1.json`), chạy lại `gold`, và giữ cả hai file.

Mã thoát `1` là phần code chấm sai, `3` là judge dừng vì hết quota hoặc mất đăng nhập (đổi tên file rồi chạy lại sau).

Khi kết quả đã ổn, commit nó cùng `prompts/`:

```
git add artifacts prompts
git commit -m "Record the gold result"
```

### 3.4. `batch`: chạy 8 trial

```
uv run skill-eval batch
```

Terminal hiện tiến độ từng trial.
Kết quả nằm ở `artifacts/batches/<mã batch>/run.json` và được ghi sau mỗi attempt và mỗi lượt gọi judge.
Stream thô của Claude Code nằm ở `.local/`, chỉ ở trên máy này và không được commit.

Khi batch xong, commit kết quả, kể cả khi có trial UNKNOWN:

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
Một phiên agent hoặc judge báo phiên bản khác bản đã đóng băng thì không được tính: batch dừng, nêu cả hai phiên bản, và phiên đó không trừ vào lượt chạy lại.
Vi phạm điều cấm đã thấy trong phiên đó vẫn là HARD FAIL.
Hãy cài lại đúng phiên bản đã đóng băng rồi chạy tiếp.
Để tránh việc này, đặt `"env": {"DISABLE_AUTOUPDATER": "1"}` trong `~/.claude/settings.json` cho tới khi batch xong.

### 3.6. Giải thích batch bị bỏ hoặc bị thay

Trang web luôn hiện batch hoàn tất **đầu tiên** không bị thay.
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
Trang hiện mọi batch đã bị thay, kèm lý do, số trial đã chạy xong và số lượng từng verdict.

## 4. Công bố

### 4.1. Bật GitHub Pages (một lần, cần quyền quản trị repo)

1. Mở repo trên GitHub, vào **Settings**, rồi **Pages**.
2. Ở **Build and deployment**, mục **Source**, chọn **GitHub Actions**.
3. Vào **Settings**, rồi **Environments**, mở `github-pages` (nếu chưa có thì tạo đúng tên này).
4. Kiểm tra **Deployment branches and tags** chỉ cho phép nhánh `main`.

### 4.2. `publish`: dựng thư mục trang

```
uv run skill-eval publish
```

Lệnh dựng thư mục `site/` gồm viewer và dữ liệu trong `site/data/`.
Chỉ các field có trong danh sách cho phép ở [publish.py](src/skill_eval/publish.py) được đưa lên.
Pilot, stream thô và cấu hình MCP không nằm trong `site/`.

Lệnh dừng, không ghi gì và nói lý do khi:

- chưa có batch nào hoàn tất,
- một batch bắt đầu trước đó chưa chạy xong mà chưa có `replaced.md` (xem 3.6),
- dữ liệu là dữ liệu mẫu,
- không có `artifacts/gold.json` đúng với đầu vào của batch,
- file nhận xét viết sai (xem 4.3),
- có email hoặc đường dẫn thư mục người dùng, lệnh chỉ nêu file và loại dữ liệu, không in lại nội dung.

Xem trước trang đúng như khi deploy:

```
uv run python tests/preview.py site
```

Mở địa chỉ lệnh in ra, rồi dừng bằng Ctrl+C.

### 4.3. Ghi nhận xét

Người đánh giá xem cả 8 trial, rồi tự viết file `artifacts/reviews.json`.
Nếu người khác hoặc một AI viết thay thì phải ghi rõ ở `written_by`, và trang sẽ hiện tên đó.
Nhận xét không làm đổi verdict.

```json
{
  "run_id": "<mã batch đang công bố>",
  "written_by": "Tên người viết, có thể bỏ trống.",
  "what_to_fix": "Nên sửa gì, dựa trên milestone hoặc lỗi cụ thể.",
  "trials": {
    "C07-NO_SKILL": "Nhận xét cho trial này.",
    "C07-SKILL": "Nhận xét cho trial này."
  }
}
```

`run_id` là mã mà `publish` in ra.
Tên trial có dạng `<case>-<config>`, ví dụ `C01-SKILL`.
Các con số của câu kết luận do trang tự điền, người đánh giá chỉ viết phần `what_to_fix` và nhận xét.

Chạy lại `publish` sau mỗi lần sửa file này.

### 4.4. Đẩy lên

```
uv run skill-eval publish
uv run skill-eval scan site
git add artifacts site
git commit -m "Publish the results"
git push
```

Đưa commit đó vào nhánh `main`, trực tiếp hoặc qua pull request.
Workflow [pages.yml](.github/workflows/pages.yml) chạy lint, test, quét lại `site/`, kiểm tra `site/` đúng với thứ `publish` sẽ ghi, rồi mới deploy.
Một bước không đạt thì không deploy.
Khi repo chưa có `site/`, workflow vẫn chạy lint và test và bỏ qua phần deploy.

Sau khi đã có `site/`, mỗi lần sửa viewer hoặc file nhận xét phải chạy lại `publish` và commit, nếu không bước kiểm tra của CI sẽ không đạt.

### 4.5. Kiểm tra sau khi deploy

1. Mở URL (ghi ở job `deploy`) bằng cửa sổ ẩn danh, không đăng nhập GitHub.
2. Mở thẳng link của một trial, ví dụ `<URL>#/trial/C01-SKILL`.
3. Đối chiếu số trên trang với `site/data/run.json`.
4. Soát các mục AC01-AC08 trong [issue #3](https://github.com/Park-Hip/skill-eval/issues/3), mục nào chưa đạt thì ghi rõ lý do.

Trang không gọi model và không chứa credential: nó chỉ đọc ba file JSON nằm cùng thư mục.

## 5. Giới hạn

- Mỗi config chỉ có 4 trial, mỗi trial chạy một lần.
- Chênh lệch là điều quan sát được, chưa chứng minh skill là nguyên nhân.
- Phiên chạy không sạch tuyệt đối: Claude Code vẫn đưa email tài khoản, ngày và thông tin máy vào ngữ cảnh của cả hai config.
- Contract chưa được chuyên gia mua hàng xác nhận.
- Judge chưa được so với chuyên gia.
- Kết luận chỉ đúng cho bộ case, model và phiên bản skill đã thử.

## 6. Lỗi đã biết và phần chưa được kiểm chứng

- Batch thật đầu tiên đạt 4/4 ở cả hai config.
  Khi không có skill mà đã đạt hết thì bộ 4 case này không còn chỗ để thấy skill giúp thêm, nên kết quả không nói được skill có ích ở việc khó hơn hay không.
- Ngày 2026-12-23 `gold` chạy với judge thật: phần code đúng ở cả G01-G06, judge đúng như kỳ vọng ở G01, G05 và G06, không có chỗ lệch.
  Đây chỉ là 3 output mẫu có lỗi rõ ràng, nên chưa cho biết judge chấm đúng tới đâu ở những câu trả lời khó phân định.
- Nhận xét từng trial và phần "Nên sửa gì" của batch này do Claude (AI) soạn, chưa phải nhận xét độc lập của con người.
  Agent, judge và người soạn nhận xét đều là model Claude, nên có thể cùng bỏ sót một kiểu lỗi.
- Workflow GitHub Actions đã chạy lint, test và quét trên GitHub, nhưng bước deploy lên GitHub Pages chưa từng chạy.
- Việc quét chỉ tìm email và đường dẫn thư mục người dùng.
  Đường dẫn được nhận ra là `Users/<tên>`, `home/<tên>`, `C--Users-<tên>` và thư mục người dùng của máy đang chạy.
  Nó không tìm khóa API, số điện thoại, tên người hay đường dẫn ở nơi khác, nên vẫn phải đọc dữ liệu bằng mắt trước khi công bố.
