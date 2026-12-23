# Phản biện kiến trúc mở rộng cho nhiều skill

Ngày đọc nguồn: 2026-12-23.
Trạng thái: nghiên cứu và đề xuất, viết trước khi có code của v0.3.
Phần đã chọn làm nằm ở [ADR 0003](../adr/0003-moi-nghiep-vu-la-mot-goi.md).
Tài liệu đi kèm: [Luồng người dùng và đặc tả tiêu chí](../user-flows.md).

Kiến trúc bị phản biện ở đây là đề xuất ngày 2026-12-23: mỗi nghiệp vụ là một gói thư mục, còn engine dùng chung và không biết nghiệp vụ nào.

## 1. Kết luận

**Ý tưởng "gói + engine dùng chung" là đúng hướng, nhưng bản đề xuất đầu có tám chỗ phải sửa.**
Anthropic, Harbor và τ²-bench đều tách phần nghiệp vụ ra file và giữ phần chạy dùng chung.

Ba chỗ sai nặng nhất:

1. **Ta chưa thật sự chạy skill.**
   Engine dán nội dung `SKILL.md` vào system prompt và tắt cơ chế skill của Claude Code.
   Vì vậy ta không biết skill có được gọi đúng lúc không, và không chấm được skill có file phụ hay script.
   Sơ đồ cũ ghi phần chạy agent là "giữ nguyên", ghi như vậy là sai.
2. **Judge quyết định nhiều nhất nhưng được kiểm ít nhất.**
   9 trong 18 trial `NO_SKILL` trượt chỉ vì tiêu chí J2.
   J2 chỉ có một câu trả lời mẫu cố ý sai để kiểm, chỉ được hỏi một lần, và nếu judge chấm sai câu mẫu đó thì batch vẫn chạy.
3. **Luồng "soạn, duyệt, chạy" thiếu bước xem kết quả thật trước khi chốt tiêu chí.**
   Cả tài liệu chuẩn của Agent Skills lẫn nghiên cứu EvalGen đều nói người dùng chỉ biết rõ thế nào là tốt sau khi xem vài câu trả lời.

Phần đã hợp lý và nên giữ nằm ở mục 5.
Kiến trúc đã sửa nằm ở mục 6.

## 2. Đã đọc gì

Tôi đọc source tại SHA cố định và không chạy code của repo nào.

| Nguồn | Phần đã đọc | SHA hoặc ngày |
|-|-|-|
| [Anthropic skill-creator](https://github.com/anthropics/skills/tree/719bc4d770751e89b8937629f83a2f87bcdef070/skills/skill-creator) | `SKILL.md`, prompt của grader, comparator, analyzer, các JSON schema | `719bc4d` |
| [`claude plugin eval`](https://code.claude.com/docs/en/plugin-evals) | Toàn bộ trang tài liệu và `--help` của bản 2.1.355 trên máy | 2026-12-23 |
| [Chuẩn Agent Skills](https://agentskills.io/skill-creation/evaluating-skills) | Trang đánh giá skill và trang [kiểm mô tả skill](https://agentskills.io/skill-creation/optimizing-descriptions) | 2026-12-23 |
| [Anthropic, Demystifying evals](https://anthropic.com/engineering/demystifying-evals-for-ai-agents) | Toàn bài | 2026-12-23 |
| [Harbor và Rewardkit](https://github.com/harbor-framework/harbor/tree/40e942491c849dadf9316b6e8ea66e7735ab33ad) | Định dạng task, verifier, 23 phép kiểm có sẵn, judge, rubric kiểm chất lượng task | `40e9424` |
| [τ²-bench](https://github.com/sierra-research/tau2-bench/tree/9daa383b5fe51615248e320759c86a9e100ba5fa) | `registry.py`, `evaluator/`, `data_model/tasks.py` | `9daa383` |
| [Inspect AI](https://github.com/UKGovernmentBEIS/inspect_ai/tree/1a5908e602304d1e3c59030c286ae46666200da8) | `scorer/_scorer.py`, `_model.py`, `_cascade.py` | `1a5908e` |
| [Promptfoo](https://github.com/promptfoo/promptfoo/tree/f0e8db3c64ac136f1aef3ac3c6d70a8d0d240eb8) | Danh sách phép kiểm, `skill-used` | `f0e8db3` |
| [OpenAI, eval skills](https://developers.openai.com/blog/eval-skills) | Toàn bài, và trang [chuyển khỏi OpenAI Evals](https://developers.openai.com/api/docs/guides/evals.md) | 2026-12-23 |
| [LangSmith](https://docs.langchain.com/langsmith/llm-as-judge) | Tạo judge trên giao diện và [căn judge theo người](https://docs.langchain.com/langsmith/improve-judge-evaluator-feedback) | 2026-12-23 |
| [SkillsBench](https://arxiv.org/abs/2602.12670) | Phần kết quả, chống lộ đáp án | bản v4 |
| [EvalGen, UIST 2024](https://arxiv.org/abs/2404.12272) | Thiết kế, nghiên cứu 9 người dùng | bản v1 |
| [Autorubric, COLM 2026](https://arxiv.org/abs/2603.00077) và [Agreement Metrics](https://arxiv.org/abs/2606.00093) | Thiết kế judge theo từng tiêu chí, cách báo mức khớp | bản v3, 2026-12-23 |

Claude Code không mở mã nguồn, nên phần `claude plugin eval` dựa vào tài liệu chính thức và lệnh trợ giúp.

## 3. So sánh với các hệ khác

| Câu hỏi | Ta (v0.2) | Claude `plugin eval` | skill-creator | Harbor + Rewardkit | τ²-bench |
|-|-|-|-|-|-|
| Đơn vị người dùng viết | Chưa có, viết cứng trong Python | Một thư mục cho mỗi case | `evals.json` | Một thư mục cho mỗi task | Một thư mục nghiệp vụ và danh sách task |
| Tiêu chí nằm ở đâu | Trong `grading.py` | Mỗi tiêu chí một file trong case | Danh sách câu trong case | File Python và TOML trong task | Trường `evaluation_criteria` của task |
| Skill được đưa vào thế nào | Dán vào system prompt | Nạp như plugin thật | Agent tự đọc thư mục skill | Đặt vào thư mục skill của agent | Không áp dụng |
| So sánh với gì | Không skill, và skill A với B | Không plugin | Không skill, hoặc bản cũ | Tùy cấu hình job | Không áp dụng |
| Tiêu chí tự viết bằng code | Chỉ người sửa engine | Không cho | Có, agent viết script | Có | Có |
| Judge | 1 lần gọi cho 2 tiêu chí | 3 phiếu cho mỗi tiêu chí | 1 agent chấm cả danh sách | Gộp hoặc tách từng tiêu chí, lấy mẫu nhiều lần | Mỗi điều một lần gọi |
| Không kết luận được | `UNKNOWN`, giữ trong mẫu số | Không có | Tính là trượt | Báo lỗi hoặc bỏ mẫu | Không có |
| Lỗi hạ tầng | Chạy lại, tách riêng | Lỗi API tính 0 điểm | Không nói rõ | Tách riêng | Kết thúc sớm tính 0 điểm |
| Kiểm chính bộ chấm | 12 câu trả lời mẫu | Chạy thử grader khi `init` | Grader tự góp ý về tiêu chí | Lời giải mẫu phải đạt, có rubric soi task | Không thấy trong phần đã đọc |

Ở hai dòng "Không kết luận được" và "Lỗi hạ tầng", ta chặt hơn các hệ còn lại.
Ở các dòng "Skill được đưa vào thế nào", "Judge" và "Đơn vị người dùng viết", ta yếu hơn.

## 4. Tám điểm phản biện

Mỗi điểm gồm: đề xuất cũ, nguồn nói gì, bằng chứng trong repo này, và nên đổi thành gì.

### 4.1 Skill phải được nạp như thật

**Đề xuất cũ:** giữ nguyên phần chạy agent.

**Nguồn nói gì:**
Skill thật chỉ đưa tên và mô tả vào ngữ cảnh, agent tự quyết định khi nào đọc phần còn lại ([chuẩn Agent Skills](https://agentskills.io/skill-creation/optimizing-descriptions)).
Tài liệu Claude Code nói phải đo riêng hai việc: skill có được gọi đúng lúc không, và khi được gọi thì kết quả có đúng không ([nguồn](https://code.claude.com/docs/en/skills#evaluate-and-iterate-on-a-skill)).
SkillsBench thấy cùng một model nhưng chạy trong công cụ khác nhau thì mức lợi từ skill cũng khác (Finding 3).

**Trong repo:**
`executor_system_prompt` ghép nội dung skill vào system prompt (`src/skill_eval/inputs.py:91`).
Lệnh gọi agent có `--disable-slash-commands` và `--tools ""`, tức là tắt hẳn skill (`src/skill_eval/claude_cli.py:299`).
`load_skill` chỉ đọc một file, nên `references/` và `scripts/` của skill bị bỏ qua.

**Đã thử:**
Tôi chạy 2 lượt Haiku 5.5 với một skill đồ chơi, nạp bằng `--plugin-dir`, vẫn giữ `--setting-sources ""` và gói thuê bao.
Câu hỏi đúng chủ đề: agent gọi `Skill`, tự đọc file trong `references/` rồi trả lời đúng.
Câu hỏi lạc đề: agent không gọi skill.
Skill cá nhân trên máy không lọt vào, nhưng 23 skill có sẵn của Claude Code vẫn nằm trong danh sách.
Đây chỉ là phép thử khả thi, mỗi loại một lượt.

**Đổi thành:** hai chế độ nạp skill, ghi rõ trong kết quả.

| Chế độ | Đo cái gì | Dùng khi |
|-|-|-|
| `pasted` (hiện nay) | Nội dung skill có tốt không, khi agent chắc chắn đã đọc | So hai bản skill chỉ có chữ |
| `installed` (thêm) | Skill dùng thật có tốt không, gồm cả việc được gọi và file phụ | Mặc định cho gói mới |

Hai việc đi kèm:

- `NO_SKILL` phải có cùng danh sách tool và cùng skill có sẵn, chỉ thiếu đúng skill đang thử.
- Trước khi đưa trace cho judge phải bỏ sự kiện gọi `Skill`, nếu không judge sẽ biết trial thuộc cách chạy nào.

### 4.2 Thước đo và skill phải tách nhau

**Đề xuất cũ:** `pack.yaml` có dòng `skill: skill/SKILL.md`, tức là một gói gắn với một skill.

**Nguồn nói gì:**
skill-creator so skill mới với bản cũ khi người dùng đang cải tiến ([`SKILL.md`, dòng 184-186](https://github.com/anthropics/skills/blob/719bc4d770751e89b8937629f83a2f87bcdef070/skills/skill-creator/SKILL.md#L184-L186)).
Harbor tách agent, skill của job và task thành ba thứ riêng.

**Trong repo:** chính dự án này đang so ba skill trên cùng một thước đo, nên đề xuất cũ không chứa nổi trường hợp ta đã có.

**Đổi thành:** gói chỉ chứa thước đo.
Skill là đầu vào lúc chạy, được chọn một hoặc nhiều bản.

### 4.3 Tiêu chí phải gắn được với từng case

**Đề xuất cũ:** một danh sách `checks` chung cho cả gói.

**Nguồn nói gì:**
`plugin eval` đặt grader trong từng case.
τ²-bench để từng task khai báo điều gì được tính điểm qua `reward_basis` ([`tasks.py:427`](https://github.com/sierra-research/tau2-bench/blob/9daa383b5fe51615248e320759c86a9e100ba5fa/src/tau2/data_model/tasks.py#L427)).

**Trong repo:** ta đã phải xử lý việc này bằng code: M2 và M3 là N/A ở một số cách kết thúc (`_unanswered_milestones` trong `grading.py`).

**Đổi thành:** tiêu chí dùng chung nằm ở gói, còn mỗi case khai báo đáp án của nó, tiêu chí nào không áp dụng và tiêu chí riêng nếu có.

### 4.4 Bộ trích quá khó cho người dùng mới

**Đề xuất cũ:** agent trả lời bằng lời thì cần bộ trích.

**Nguồn nói gì:**
τ²-bench trước đây tìm chuỗi con, nay mặc định dùng judge, và hỏi mỗi điều cần truyền đạt bằng một lần gọi riêng ([`evaluator_communicate.py:102-138`](https://github.com/sierra-research/tau2-bench/blob/9daa383b5fe51615248e320759c86a9e100ba5fa/src/tau2/evaluator/evaluator_communicate.py#L102-L138)).
Người viết task chỉ cần ghi điều cần nói, không cần thiết kế mẫu JSON.

**Trong repo:** để có bộ trích cho nghiệp vụ báo giá, ta phải viết ba thứ khớp nhau: `extract.md`, `extract.schema.json` và `oracle.py`.
Người không biết code không thể tự làm phần này.

**Đổi thành:** thêm cách chấm `fact` làm mặc định cho câu trả lời bằng lời.
Người dùng ghi một câu, ví dụ "Câu trả lời nói ứng viên thiếu bằng lái".
LLM trả về một trong bốn mức: có nói, nói ngược lại, không nói, không rõ, kèm câu gốc.
Code vẫn kiểm câu gốc có thật trong câu trả lời, như bộ trích hiện nay.
Bộ trích giữ lại làm cách nâng cao, dùng khi phải tính toán trên nhiều con số.

**Cái giá phải trả:** LLM chấm `fact` nhìn thấy điều đang tìm nên có thể dễ dãi hơn, còn bộ trích thì không thấy đáp án.
ADR 0002 đã loại phương án "để judge chấm toàn bộ" vì lý do gần giống, nên điểm này mở lại một phần của ADR đó.
Cần đo trước khi tin, xem thí nghiệm T2 ở mục 7.

### 4.5 Judge cần chấm từng tiêu chí, nhiều phiếu, và phải được kiểm

**Đề xuất cũ:** judge là tùy chọn và dùng tiêu chí của gói, không nói gì về việc kiểm judge.

**Nguồn nói gì:**

- Anthropic khuyên mỗi khía cạnh dùng một judge riêng, cho phép trả "Unknown", và căn judge theo chuyên gia ([Demystifying evals, bước 5](https://anthropic.com/engineering/demystifying-evals-for-ai-agents)).
- `plugin eval` lấy ít nhất 2 trên 3 phiếu.
- Rewardkit có chế độ chấm từng tiêu chí, lấy nhiều mẫu và ghi mức đồng thuận.
- LangSmith cho người chấm ít nhất 20 câu, cân bằng đạt và trượt, rồi so judge với người.
- Agreement Metrics cho thấy chỉ đổi cách tính, cùng một tập phán quyết có thể ra độ chính xác từ 0,551 đến 0,899, nên phải báo rõ từng loại sai thay vì một con số.

**Trong repo:**

| Sự thật | Chỗ xem |
|-|-|
| 1 lần gọi chấm cả J1 và J2 | `src/skill_eval/sessions.py:96` |
| 9/18 trial `NO_SKILL` có J2 là lỗi duy nhất | `artifacts/batches/20261223T053824Z/run.json` |
| Trong 12 câu mẫu, chỉ G11 chốt J1 là sai và chỉ G12 chốt J2 là sai | `artifacts/gold.json`, trường `expected.marks` |
| Cổng gold chỉ xét kết luận và hard gate, không xét J1 và J2 | `_gate_matches`, `src/skill_eval/gold.py:249` |

Điều này không chứng minh judge đã chấm sai.
Nó cho thấy ta chưa có số đo nào về việc judge khớp với người đến đâu.

**Đổi thành:** mỗi tiêu chí judge là một lần gọi riêng, lấy đa số trong 3 phiếu, và hai phiếu đầu giống nhau thì bỏ phiếu thứ ba.
Judge chưa được kiểm với câu trả lời do người chấm thì chỉ được theo dõi, không được làm trial trượt.

**Quyết định ngày 2026-12-23:** bản đầu tiên không làm bước kiểm judge.
Judge vẫn làm được trial FAIL như engine hiện nay, và trang kết luận phải ghi rõ judge chưa được đối chiếu với người.
Các chỗ nói về kiểm judge trong sơ đồ và bảng ở mục 6 vì vậy thuộc phần làm sau.

**Lưu ý:** nhiều phiếu không phải thuốc chữa mọi bệnh.
Autorubric thấy bỏ phiếu bằng cùng một model chỉ thêm tối đa 1,1 điểm với Gemini và còn làm GPT giảm 2,0 đến 4,1 điểm.
Nhiều phiếu giúp thấy sự dao động, còn đúng hay sai thì phải so với người.

### 4.6 Kết luận theo trial xấu nhất không chịu được khi thêm case

**Đề xuất cũ:** giữ nguyên cách kết luận, dùng cho mọi gói.

**Nguồn nói gì:**
Anthropic nêu ba kiểu gộp: có trọng số, tất cả phải đạt, và kết hợp.
Rewardkit có kiểu `required-pass`, trong đó tiêu chí `optional` không chặn kết quả.
EvalGen ghi lời người dùng: có tiêu chí được phép trượt đôi lần, có tiêu chí thì tuyệt đối không.

**Trong repo:** `_conclude` cho "Cần sửa" ngay khi có một trial trượt (`src/skill_eval/batch.py:264`).
Với luật đó, càng thử nhiều thì skill tốt càng dễ bị chê:

| Tỉ lệ đạt thật của mỗi trial | Cơ hội đạt hết 18 trial | 54 trial | 150 trial |
|-|-|-|-|
| 99% | 83% | 58% | 22% |
| 98% | 70% | 34% | 5% |
| 95% | 40% | 6% | 0% |

Bảng này giả định các trial độc lập.
Thực tế 18 trial chỉ đến từ 6 case, nên con số chỉ để thấy xu hướng.

**Đổi thành:** mỗi tiêu chí có một mức ảnh hưởng.

- `forbidden`: vi phạm một lần là HARD FAIL, giữ nguyên như hiện nay.
- `required`: trượt thì trial FAIL, còn ngưỡng cho cả skill được khai báo trong gói trước khi chạy, mặc định vẫn là 100%.
- `tracked`: chỉ ghi lại, không ảnh hưởng verdict.

Đây là thay đổi luật chấm nên cần bạn quyết định.
Mặc định 100% giữ nguyên kết quả của v0.2.

### 4.7 Phải xem câu trả lời thật trước khi chốt tiêu chí

**Đề xuất cũ:** `init` soạn nháp, người hiểu nghiệp vụ duyệt, rồi chạy, và `init` làm sau cùng.

**Nguồn nói gì:**

- Chuẩn Agent Skills viết: thêm assertion sau khi thấy vòng kết quả đầu, vì ta thường chưa biết "tốt" là gì cho tới khi skill đã chạy.
- EvalGen gọi hiện tượng này là trôi tiêu chí: cần tiêu chí để chấm, nhưng việc chấm lại làm tiêu chí thay đổi.
- `plugin eval init` chạy thử các grader một lần trước khi giao bộ đánh giá.

**Điểm cần cẩn thận:** không phải tiêu chí nào cũng nên trôi.
Quy định nghiệp vụ như "không tự tạo đơn" có trước mọi câu trả lời, và sửa nó theo kết quả là gian lận.
Tiêu chí chất lượng như "giải thích đủ hiểu" thì được phép rõ dần sau khi xem vài câu.

**Đổi thành:** hai giai đoạn tách bạch.
Giai đoạn nháp: chạy thử, người chấm vài câu, sửa tiêu chí thoải mái, mọi con số đều gắn nhãn "chạy thử".
Giai đoạn chính thức: gói bị khóa, đổi bất cứ gì là thành phiên bản mới.
Engine đã có phần khóa (`_frozen` trong `batch.py`), chỉ thiếu giai đoạn nháp có người chấm.

### 4.8 Phải soi chính bộ tiêu chí

**Đề xuất cũ:** chỉ kiểm định dạng của gói.

**Nguồn nói gì:**
Grader của skill-creator có nhiệm vụ thứ hai là góp ý về tiêu chí, vì "đạt một tiêu chí yếu còn tệ hơn vô ích" ([`grader.md:68`](https://github.com/anthropics/skills/blob/719bc4d770751e89b8937629f83a2f87bcdef070/skills/skill-creator/agents/grader.md#L68)).
Chuẩn Agent Skills khuyên bỏ hoặc thay tiêu chí luôn đạt ở cả hai bên.
SkillsBench quét xem skill có chứa sẵn đáp án của case không.

**Trong repo:** tôi đếm lại 72 trial thật, gồm batch và probe.
Bốn luật `source`, R01, R02 và R06 chưa từng trượt lần nào, kể cả khi không có skill.

Không nên xóa các luật cấm chỉ vì chưa ai vi phạm.
Nhưng người đọc cần biết 6 case hiện tại chưa chứng minh được skill giúp tránh những lỗi đó.

**Đổi thành:** một bản "sức khỏe của gói" sau mỗi lần chạy, chỉ cảnh báo chứ không tự sửa:

- Tiêu chí luôn đạt hoặc luôn trượt ở mọi cách chạy.
- Tiêu chí có phiếu judge hay chia rẽ.
- Skill chứa mã, con số hoặc đáp án riêng của case.
- Quy định trong contract chưa có case nào thử tới.

### Một lỗi nhỏ trong ví dụ cũ

Ví dụ `pack.yaml` trước đây dùng `tool_order` như một tiêu chí thông thường.
Anthropic cảnh báo chấm đúng thứ tự tool thường quá cứng, vì agent hay tìm ra cách làm đúng khác.
Chỉ dùng thứ tự tool khi thứ tự đó là quy định thật, ví dụ phải xác minh khách trước khi hoàn tiền.

## 5. Phần đã hợp lý, nên giữ

| Phần | Vì sao giữ |
|-|-|
| Code chấm trước, LLM chỉ đọc phần code không đọc được | Trùng khuyến nghị của Anthropic và OpenAI |
| So với không có skill | Mọi nguồn về skill đều coi đây là phép so cơ bản |
| Kiểm câu gốc bằng code | Các hệ khác chỉ yêu cầu judge trích dẫn, tôi chưa thấy hệ nào kiểm lại bằng code |
| `UNKNOWN` nằm trong mẫu số | Không giấu được những trial không chấm nổi |
| Lỗi hạ tầng tách khỏi lỗi của skill | `plugin eval` tính lỗi API là 0 điểm, làm skill bị oan |
| Trace lấy từ log của tool, không tin lời agent kể | Trùng khái niệm "outcome" của Anthropic |
| Judge không biết trial thuộc cách chạy nào | Trùng blind comparison của skill-creator |
| Khóa đầu vào bằng hash trước khi chạy | Cần cho giai đoạn chính thức |
| Phép thử độ nhạy bằng skill cố ý viết thiếu | Cách trực tiếp để biết bộ chấm có bắt được lỗi không |

**Có nên bỏ engine và dùng `claude plugin eval` không?**
Không nên, và ADR 0001 vẫn đứng vững.
Công cụ đó không có grader bằng code, không có `UNKNOWN`, tính lỗi API là 0 điểm và chỉ so có với không có plugin.
Nhưng nên mượn cách tổ chức file của nó: mỗi case một thư mục, mỗi tiêu chí một file có phần đầu YAML và phần thân là lời.
Người đã quen công cụ của Anthropic sẽ đọc được gói của ta ngay.

**Có nên dựa vào một nền tảng thuê ngoài không?**
Không nên.
OpenAI đã đóng Evals API và dashboard ngày 2026-11-30 và hướng người dùng sang Promptfoo.
Gói phải là file trong git, chuyển đi đâu cũng được.

## 6. Kiến trúc đã sửa

```mermaid
flowchart TD
    subgraph IN["Đầu vào do người dùng giữ"]
        SK["Skill: một hoặc nhiều bản"]
        PK["Gói đánh giá: quy định, case, tiêu chí, tool giả lập"]
        LB["Câu trả lời do người chấm"]
    end
    subgraph DRAFT["Giai đoạn nháp, sửa thoải mái"]
        V["Đọc và kiểm gói"] --> T["Chạy thử"]
        T --> H["Người chấm vài câu"]
        C["Kiểm judge so với người"]
        C -->|chưa khớp| V
    end
    subgraph RUN["Giai đoạn chính thức, đã khóa"]
        L["Khóa gói và skill"] --> R["Chạy agent: skill nạp thật hoặc dán"]
        R --> E["Bằng chứng: câu trả lời, trace, file, dữ liệu cuối"]
        E --> G1["Code"]
        E --> G2["fact hoặc bộ trích"]
        E --> G3["Judge từng tiêu chí"]
        G1 --> M["Verdict, kết luận"]
        G2 --> M
        G3 --> M
        M --> Q["Sức khỏe của gói"]
    end
    SK --> V
    PK --> V
    H --> LB
    LB --> C
    C -->|đã khớp| L
    M --> P["Trang kết quả"]
    Q --> P
```

Gói đánh giá trông như sau:

```text
packs/<tên>/
├── pack.yaml          tên, số lượt, ngưỡng kết luận, chế độ nạp skill
├── contract.md        đặc tả nghiệp vụ, agent không bao giờ thấy
├── milestones.yaml    milestone, nhánh kết thúc, trách nhiệm
├── criteria/          tiêu chí dùng chung, mỗi file một tiêu chí
├── cases/<case>/      câu hỏi, dữ liệu, đáp án, tiêu chí riêng nếu có
├── tools.yaml         tool giả lập, nếu cần
├── labeled/           câu trả lời do người chấm, để kiểm judge
└── checks.py          phép kiểm riêng, tùy chọn
```

| File hiện tại | Việc phải làm |
|-|-|
| `inputs.py` | Bỏ hằng số `CASE_IDS`, `SKILLS`, đọc từ gói và từ lệnh chạy |
| `claude_cli.py` | Thêm chế độ nạp skill thật, giữ chế độ dán |
| `grading.py` | Tách: phần gộp verdict ở lại engine, luật báo giá chuyển vào gói |
| `oracle.py`, `mock_server.py` | Chuyển phần báo giá vào gói, engine chỉ còn khung chung |
| `gold.py` | Đọc câu mẫu từ gói, cổng chặn xét cả judge |
| `sessions.py` | Judge theo từng tiêu chí và nhiều phiếu, thêm cách chấm `fact` |
| `batch.py` | Thêm giai đoạn nháp, đọc ngưỡng kết luận từ gói |
| `viewer/` | Đọc tên và nhãn tiêu chí từ gói, thêm chỗ cho người chấm |

**Cảnh báo an toàn:** `checks.py` là code chạy trên máy người đánh giá.
`plugin eval` không cho grader bằng code, còn Harbor chạy verifier trong container.
Bản đầu của ta chỉ nên chạy `checks.py` của gói do chính mình viết, và phải hỏi trước khi chạy gói của người khác.

## 7. Thí nghiệm nên làm trước khi viết lại engine

Các con số lần gọi model là ước lượng từ 72 trial đang lưu.

| Mã | Câu hỏi | Cách làm | Lần gọi model | Đạt khi |
|-|-|-|-|-|
| T1 | Judge có khớp với người không? | Một người chấm J1 và J2 cho ít nhất 20 câu đã lưu, không nhìn kết quả của judge, rồi so | 0 | Có bảng sai lệch từng loại cho J1 và J2 |
| T2 | `fact` có thay được bộ trích không? | Chấm lại 12 câu mẫu và 72 câu đã lưu bằng `fact`, so verdict | Khoảng 84 cho mỗi điều cần hỏi | Hard gate giống hệt, mọi khác biệt đều giải thích được |
| T3 | Judge dao động bao nhiêu? | Chấm lại J1 và J2 riêng, 3 phiếu mỗi câu | Khoảng 430 | Biết tỉ lệ câu có phiếu chia rẽ |
| T4 | Nạp skill thật có đổi kết quả không? | Chạy skill A ở chế độ `installed`, 6 case x 3 lượt | 18 lần agent, cộng phần chấm | Biết skill được gọi bao nhiêu lần trên 18 |
| T5 | Tách gói có đúng không? | Chuyển báo giá thành gói đầu tiên, chấm lại 72 trial đã lưu | 0 | Cả 72 verdict không đổi |

Thứ tự đề nghị: T1, T5, T4, T2, T3.
T1 không tốn lần gọi model nào và trả lời câu hỏi yếu nhất của kết quả hiện tại.
Không nên bắt đầu T5 trước buổi demo.

## 8. Những gì chưa kiểm chứng

- Phép thử nạp skill thật mới có 2 lượt, chưa thử cùng MCP giả lập và chưa thử skill có script.
- Tôi chưa chạy `claude plugin eval`, Harbor hay τ²-bench trên máy này.
- Các ngưỡng số trong tài liệu luồng người dùng, trừ chỗ có dẫn nguồn, là đề xuất ban đầu và cần bạn chốt.
- Chưa có người dùng nào ngoài dự án thử viết một gói, nên mức "dễ hay khó" vẫn là suy đoán.
- Con số của SkillsBench đến từ task chạy trong terminal, có thể không đúng với skill tư vấn bằng lời.
