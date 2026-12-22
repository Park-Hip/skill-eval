# Nghiên cứu kiến trúc cho MVP đánh giá skill v0.1

Ngày đọc nguồn: 2026-12-22.
Tài liệu nội bộ được gọi là SPEC-V01 (đặc tả đánh giá) và MVP-V01 (kế hoạch build), kèm số mục.

## 1. Kết luận

**Nên tự viết một engine đánh giá nhỏ, không build trên Inspect AI, benchflow hay Skill Creator cho v0.1.**
Phần nên lấy từ các repo là pattern và danh sách lỗi đã có người gặp, không phải dependency.

Bốn lý do quyết định:

1. **Runtime không khớp.**
   MVP-V01 §3 chốt executor là `claude -p` chạy trên máy host bằng subscription.
   Đường tích hợp Claude Code sẵn có của Inspect thay đích gọi API bằng một bridge riêng, còn benchflow chạy agent trong sandbox và judge của nó cần API key.
2. **Luật chấm không khớp.**
   SPEC-V01 cần bốn verdict, UNKNOWN nằm trong mẫu số, milestone N/A và hard gate không bị judge ghi đè.
   Không repo nào trong ba repo chính có sẵn đủ bộ này, nên phần khó nhất vẫn phải tự viết.
3. **Quy mô nhỏ.**
   Tám trial tuần tự không cần scheduler, resume, nhiều provider hay kho log lớn.
4. **Phần tái dùng được lại nhỏ.**
   Các pattern có giá trị nhất (delimiter ngẫu nhiên cho judge, chờ MCP sẵn sàng, đếm outcome không chồng nhau) đều viết lại được mà không kéo theo framework.

**Phương án dự phòng tốt nhất là Promptfoo**, dù nó chỉ là nguồn phụ trong nghiên cứu này.
Nó có sẵn tùy chọn bỏ kiểm tra API key cho Claude Agent SDK và mặc định không nạp cấu hình cá nhân.
Lệnh `claude plugin eval` có sẵn trong Claude Code cũng đã được xem xét, nhưng không chấm được theo SPEC-V01, xem mục 6.4.

**Hai việc cần làm ngay từ trial đầu tiên:**

1. **Kiểm tra MCP đã kết nối trước khi chấm.**
   Khi mock server hỏng, CLI vẫn trả exit code 0, `success` và JSON đúng schema, xem mục 6.6.
2. **Lọc artifact trước khi publish.**
   Email tài khoản của người vận hành vẫn nằm trong ngữ cảnh của trial dù đã dùng đủ các flag cách ly của MVP-V01 §3.

## 2. Phạm vi và cách làm

Nghiên cứu đọc source tĩnh tại SHA cố định, không chạy code của repo nào.
Riêng Claude Code CLI được chạy thử vài lượt ngắn trên máy local, kết quả ở mục 6.6.
SkillsBench không tự chứa runner, nên repo `benchflow` được clone thêm ở đúng version mà SkillsBench khóa.
`inspect_swe` cũng được clone thêm vì đó là nơi chứa phần Inspect điều khiển Claude Code.

| Viết tắt | Repo | SHA | Licence | Vai trò |
|-|-|-|-|-|
| SC | anthropics/skills, thư mục `skill-creator` | `c82f95bc` | Apache-2.0 | Chính |
| IA | UKGovernmentBEIS/inspect_ai | `b7f16e9e` | MIT | Chính |
| IS | meridianlabs-ai/inspect_swe | `5068960e` | MIT | Phần mở rộng của Inspect |
| SB | benchflow-ai/skillsbench | `c4fd665a` | Apache-2.0 | Chính (dataset) |
| BF | benchflow-ai/benchflow, tag v0.6.3 | `99baefb6` | Apache-2.0 | Runner của SkillsBench |
| PF | promptfoo/promptfoo | `f248b59b` | MIT | Phụ |

Bài viết của OpenAI được đọc từ trang [Testing Agent Skills Systematically with Evals](https://developers.openai.com/blog/eval-skills).

Nhãn bằng chứng:

- **[Đã kiểm chứng]**: đã đọc trong code tại SHA trên, có permalink.
- **[Suy luận]**: suy ra từ kiến trúc, chưa chạy thử.
- **[Tài liệu]**: chỉ đến từ README, docs hoặc blog.
- **[Đã chạy thử]**: quan sát từ một lượt chạy CLI trên máy local, không phải kết quả đánh giá.

Trong các bảng, ô có permalink là [Đã kiểm chứng] trừ khi ghi khác.
Ô không có permalink là tóm tắt hoặc [Suy luận].

Benchflow đã có version mới hơn v0.6.3.
Các nhận xét về benchflow chỉ đúng cho v0.6.3.

## 3. Kiến trúc ba repo chính

### 3.1 Anthropic Skill Creator

```mermaid
flowchart TD
  E[evals.json] --> M[Claude chính đọc SKILL.md]
  M -->|cùng lượt| W[Subagent có skill]
  M -->|cùng lượt| B[Subagent không skill hoặc skill cũ]
  W --> O[outputs, transcript, timing.json]
  B --> O
  O --> G[Grader subagent]
  G --> GJ[grading.json]
  GJ --> A[aggregate_benchmark.py]
  A --> BJ[benchmark.json]
  BJ --> V[generate_review.py]
  V --> H[HTML một file]
```

**Runner so sánh có/không skill là lời hướng dẫn trong SKILL.md, không phải code.** [Đã kiểm chứng] [SC `SKILL.md:169-186`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/SKILL.md#L169-L186)
Claude được dặn tạo hai subagent trong cùng một lượt với cùng prompt, bản có skill được thêm đường dẫn skill.
Không có bước nào trong đoạn đó ép session sạch hay kiểm tra hai bên giống nhau.

**`run_eval.py` không phải runner đó.**
File này chỉ đo việc description có kích hoạt skill hay không. [Đã kiểm chứng] [SC `run_eval.py:1-6`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/scripts/run_eval.py#L1-L6)
Nó gọi `claude -p` với `stream-json`, nhưng chạy trong thư mục project và bỏ stderr. [Đã kiểm chứng] [SC `run_eval.py:70-91`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/scripts/run_eval.py#L70-L91)

**Grader là một subagent chấm PASS/FAIL và phải trích bằng chứng.**
Điều không kiểm chứng được sẽ thành FAIL. [Đã kiểm chứng] [SC `grader.md:85-99`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/agents/grader.md#L85-L99)
SPEC-V01 Bước 5 chọn khác: thiếu bằng chứng là UNKNOWN.

Thư mục skill không có file test nào cho aggregator, grader hay viewer. [Đã kiểm chứng, bằng tìm theo tên file]

### 3.2 Inspect AI

```mermaid
flowchart TD
  T[Task: dataset, solver, scorer, sandbox, epochs] --> R[Eval runner]
  R --> S[Sample: input, target, metadata]
  S --> SV[Solver hoặc Agent]
  SV --> MP[Model provider]
  SV --> SX[Sandbox: docker, local]
  SX -.->|inspect_swe| CC[Claude Code CLI]
  CC -.->|ANTHROPIC_BASE_URL| BR[Bridge]
  BR -.-> MP
  SV --> SC[Scorer: code hoặc model graded]
  SC --> L[EvalLog: messages, events, scores, errors]
  L --> VW[Inspect View]
  VW --> BU[Bundle tĩnh]
```

**Task tách rõ dataset, solver, scorer và sandbox.** [Đã kiểm chứng] [IA `task.py:96-113`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/_eval/task/task.py#L96-L113)
Scorer là một hàm nhận state và target rồi trả Score. [Đã kiểm chứng] [IA `_scorer.py:34-60`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/scorer/_scorer.py#L34-L60)
Đây là ranh giới đáng học: runner không biết luật chấm, grader không biết cách chạy.

**Log là một object có đủ raw output, event, score, error và lịch sử retry cho từng sample.** [Đã kiểm chứng] [IA `_log.py:474-640`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/log/_log.py#L474-L640)

**Claude Code chạy trong sandbox và gọi model qua bridge.**
`inspect_swe` đặt `ANTHROPIC_BASE_URL` về localhost và dùng token giả. [Đã kiểm chứng] [IS `env.py:96-110`](https://github.com/meridianlabs-ai/inspect_swe/blob/5068960ef7693b7b56bd1a191bf93a78fd27b75e/src/inspect_swe/_claude_code/env.py#L96-L110)

### 3.3 SkillsBench và benchflow

```mermaid
flowchart TD
  subgraph SB[SkillsBench: dataset]
    TK[task.md] --- EN[environment và skills]
    TK --- OR[oracle/solve.sh]
    TK --- VE[verifier/test.sh]
  end
  SB --> P[benchflow: skill policy]
  P -->|no-skill: xóa skills và dòng COPY| N[Rollout baseline]
  P -->|with-skill| K[Rollout có skill]
  N --> X[Sandbox: docker, daytona, modal]
  K --> X
  X --> TR[acp_trajectory.jsonl]
  X --> RW[Verifier trả reward]
  TR --> RS[result.json]
  RW --> RS
  RS --> ME[passed, failed, errored, verifier_errored]
```

**SkillsBench là dataset và CI, runner nằm ở package ngoài.** [Đã kiểm chứng] [SB `pyproject.toml:9`](https://github.com/benchflow-ai/skillsbench/blob/c4fd665ad7221c9071263668fd77adf6ad3703d7/pyproject.toml#L9)

**Verifier chấm kết quả, không chấm quy trình.**
Một task mẫu chạy pytest rồi ghi reward 1 hoặc 0. [Đã kiểm chứng] [SB `test.sh:8-13`](https://github.com/benchflow-ai/skillsbench/blob/c4fd665ad7221c9071263668fd77adf6ad3703d7/tasks/bike-rebalance/verifier/test.sh#L8-L13)

**No-skill được bảo vệ bằng code.**
Chế độ này từ chối `skills_dir`. [Đã kiểm chứng] [BF `skill_policy.py:130-132`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/skill_policy.py#L130-L132)
Nó cũng xóa skill đóng kèm và các dòng `COPY skills` trong Dockerfile. [Đã kiểm chứng] [BF `skill_policy.py:180-214`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/skill_policy.py#L180-L214)
Lý do là có task copy thẳng skill vào `/root/.claude/skills`. [Đã kiểm chứng] [SB `Dockerfile:24-30`](https://github.com/benchflow-ai/skillsbench/blob/c4fd665ad7221c9071263668fd77adf6ad3703d7/tasks/radar-vital-signs/environment/Dockerfile#L24-L30)

**`skill_eval` của benchflow là phần giống bài toán của chúng ta nhất.**
Nó đọc `evals.json` của một skill, chạy có skill và baseline rồi tính lift. [Đã kiểm chứng] [BF `_core.py:627-650`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/skill_eval/_core.py#L627-L650)
Cách chấm của nó lại có đúng những lỗi mà SPEC-V01 muốn tránh, xem mục 7.

## 4. So sánh theo chín chiều

| Chiều | Skill Creator | Inspect AI (và inspect_swe) | SkillsBench (và benchflow) | Hệ quả cho MVP |
|-|-|-|-|-|
| 1. Module | Prompt điều phối, script rời | Task, solver, scorer, log tách rõ | Dataset và runner ở hai repo | Tách runner, grader, report |
| 2. Case | `evals.json`: prompt, expectations [SC `schemas.md:7-35`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/references/schemas.md#L7-L35) | `Sample`: input, target, metadata [IA `_dataset.py:29-97`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/dataset/_dataset.py#L29-L97) | Thư mục task có oracle và verifier [SB `validate_tasks.py:28-36`](https://github.com/benchflow-ai/skillsbench/blob/c4fd665ad7221c9071263668fd77adf6ad3703d7/.github/scripts/validate_tasks.py#L28-L36) | JSON có version, expected do oracle tính |
| 3. Runtime | Subagent của phiên hiện tại | Model provider, hoặc CLI qua bridge [IA `bridge.py:72-105`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/agent/_bridge/sandbox/bridge.py#L72-L105) | Agent qua giao thức ACP | Subprocess `claude -p` |
| 4. Cách ly, bằng chứng | Không ép; transcript | Sandbox; ToolEvent [IA `_tool.py:13-56`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/event/_tool.py#L13-L56) | Sandbox; trajectory JSONL [BF `_capture.py:60-97`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/trajectories/_capture.py#L60-L97) | Cwd tạm, log phía mock server |
| 5. Grader | LLM theo expectations | Scorer tái dùng hoặc tự viết | Verifier riêng từng task | Rule riêng cho QUOTE-001, phần tổng hợp dùng chung |
| 6. Code và judge | Khuyên dùng script khi được [SC `SKILL.md:225`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/SKILL.md#L225) | Cả hai; judge hỏng là unscored [IA `_model.py:382-394`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/scorer/_model.py#L382-L394) | Chủ yếu pytest; `skill_eval` dùng LLM | Code trước, judge sau |
| 7. Baseline | Có, theo hướng dẫn | Không thấy tính năng riêng | Có, bằng skill policy | Tự viết, so theo cặp case |
| 8. Artifact | JSON và HTML một file | EvalLog, bundle tĩnh [IA `_bundle.py:89-106`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/log/_bundle.py#L89-L106) | Thư mục job, `result.json` | `run.json` và file bằng chứng |
| 9. Tự kiểm tra | Không thấy test | MockLLM, test grader hỏng [IA `test_model_graded.py:762-800`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/tests/scorer/test_model_graded.py#L762-L800) | Oracle, test metric [BF `test_metrics.py:323-355`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/tests/test_metrics.py#L323-L355) | G01-G06 và judge giả trong unit test |

### 4.1 Lỗi hạ tầng, lỗi nghiệp vụ và mẫu số

Đây là chỗ các repo khác nhau nhiều nhất, và cũng là chỗ dễ làm sai số nhất.

| Repo | Khi run lỗi hoặc judge hỏng | Ảnh hưởng tới pass rate |
|-|-|-|
| Skill Creator | Thiếu hoặc hỏng `grading.json` thì bỏ qua [SC `aggregate_benchmark.py:115-124`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/scripts/aggregate_benchmark.py#L115-L124) | Mẫu số nhỏ đi, điểm có thể cao giả |
| Inspect AI | Judge hỏng thành unscored, bị lọc trước khi tính [IA `results.py:406-416`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/_eval/task/results.py#L406-L416) | Không nằm trong mẫu số, nhưng có đếm riêng |
| benchflow, evaluation | Bốn outcome không chồng nhau [BF `scoring.py:194-227`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/_utils/scoring.py#L194-L227) | Báo cả hai: tính trên tất cả, và trừ lỗi [BF `scoring.py:307-315`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/_utils/scoring.py#L307-L315) |
| benchflow, skill_eval | Reward `None` thành 0.0 [BF `_core.py:807-825`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/skill_eval/_core.py#L807-L825) | Lỗi hạ tầng bị tính là skill kém |
| Promptfoo | Có mã ERROR riêng [PF `results.ts:1-8`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/src/types/results.ts#L1-L8) | Lỗi vẫn nằm trong mẫu số [PF `output.ts:641-650`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/src/util/output.ts#L641-L650) |

SPEC-V01 Bước 6 gần với benchflow evaluation nhất: mẫu số là số trial dự kiến, và coverage được báo riêng.
Dùng `accuracy` mặc định của Inspect sẽ cho con số khác với SPEC-V01, vì hàm này chia cho số score nhận được. [Đã kiểm chứng] [IA `accuracy.py:29-37`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/scorer/_metrics/accuracy.py#L29-L37)

### 4.2 Retry

Inspect giữ lỗi của các lần trước trong `error_retries`. [Đã kiểm chứng] [IA `run.py:4012-4016`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/_eval/task/run.py#L4012-L4016)
Benchflow chỉ retry theo loại lỗi, và mặc định loại trừ timeout, lỗi đăng nhập và rate limit. [Đã kiểm chứng] [BF `evaluation.py:173-199`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/evaluation.py#L173-L199)
MVP nên lấy cả hai ý: retry theo loại lỗi và giữ nguyên attempt cũ.

### 4.3 Nguồn phụ: OpenAI

Bài viết dùng bộ prompt nhỏ, có negative control, đọc trace JSONL rồi chấm bằng code trước và rubric có schema sau. [Tài liệu]
Cách này củng cố thứ tự code trước, judge sau của SPEC-V01.
Bài viết không nói về baseline không skill, retry, cách tách lỗi hạ tầng hay cách kiểm tra rubric. [Tài liệu]

## 5. Tái dùng, điều chỉnh hay tự viết

| P0 trong MVP-V01 §1 | Quyết định | Lấy gì | Tự viết gì |
|-|-|-|-|
| 1. Fixture và oracle | Tự viết | Ý tưởng oracle phải qua trước khi chạy agent [SB `CONTRIBUTING.md:257`](https://github.com/benchflow-ai/skillsbench/blob/c4fd665ad7221c9071263668fd77adf6ad3703d7/CONTRIBUTING.md#L257) [Tài liệu] | Oracle R01-R06 và unit test |
| 2. Runner | Tự viết, điều chỉnh pattern | Kiểm tra trạng thái MCP; timeout MCP [IS `env.py:50-54`](https://github.com/meridianlabs-ai/inspect_swe/blob/5068960ef7693b7b56bd1a191bf93a78fd27b75e/src/inspect_swe/_claude_code/env.py#L50-L54); cách phân loại exit code [IS `claude_code.py:642-669`](https://github.com/meridianlabs-ai/inspect_swe/blob/5068960ef7693b7b56bd1a191bf93a78fd27b75e/src/inspect_swe/_claude_code/claude_code.py#L642-L669) | Subprocess, timeout, attempt, manifest |
| 3. Mock tool và trace | Tự viết | Ghép `tool_use` với `tool_result`, giữ lệnh gọi dở [PF `claude-agent-sdk.ts:2185-2203`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/src/providers/claude-agent-sdk.ts#L2185-L2203) | MCP server stdio, log phía server |
| 4. Rule grader | Tự viết | Ranh giới scorer của Inspect | Hard gate, M1-M4, N/A |
| 5. LLM Judge | Điều chỉnh pattern | Delimiter có nonce và câu "data to grade" [IA `_model.py:401-425`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/scorer/_model.py#L401-L425); judge hỏng có trạng thái riêng | Prompt J1/J2, parser, kiểm tra trích dẫn |
| 6. `run.json` và metric | Tự viết, điều chỉnh pattern | Outcome không chồng nhau; lưu lịch sử lỗi | Bốn verdict, coverage, delta |
| 7. Viewer | Tự viết | Ý tưởng một trang tĩnh [SC `generate_review.py:250-281`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/eval-viewer/generate_review.py#L250-L281) | Ba màn hình của MVP-V01 §2 |
| Tự kiểm tra grader | Điều chỉnh pattern | Model giả trả output định trước [IA `mockllm.py:34-70`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/model/_providers/mockllm.py#L34-L70) | G01-G06, thêm ca judge trả JSON hỏng |

Không cần copy nguyên file nào.
Nếu sau này có copy code, cần giữ thông báo bản quyền theo MIT hoặc Apache-2.0.

## 6. Đánh giá framework

### 6.1 Inspect AI có chạy được Claude Code bằng subscription không?

**Không theo đường tích hợp có sẵn, và đường vòng thì không đáng cho v0.1.**

| Đường đi | Kết quả |
|-|-|
| `inspect_swe` | Claude Code gọi bridge, bridge gọi model của Inspect. Đăng nhập subscription trên host không được dùng tới. |
| Provider Anthropic của Inspect với OAuth token | Code có nhận bearer token qua `ANTHROPIC_AUTH_TOKEN` [IA `anthropic.py:813-835`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/src/inspect_ai/model/_providers/anthropic.py#L813-L835). Cách này đòi tách token ra khỏi Claude Code, trái với quy định native auth của MVP-V01 §3. |
| Solver tự viết, gọi `claude -p` trên host | Khả thi [Suy luận]. Khi đó chỉ còn dùng dataset, log và viewer của Inspect, còn grader và metric vẫn tự viết. |

Nghiên cứu chưa kiểm tra điều khoản sử dụng subscription.
Nghiên cứu cũng chưa chạy thử Inspect trên Windows native.
Docs của Inspect ghi control channel không có trên Windows native. [Tài liệu] [IA `control-channel.qmd:48`](https://github.com/UKGovernmentBEIS/inspect_ai/blob/b7f16e9e9b0541fd5f336dab36ef76efb0621c73/docs/control-channel.qmd#L48)

### 6.2 Benchflow

Benchflow có hỗ trợ subscription: nó chép file credential của Claude vào sandbox. [Đã kiểm chứng] [BF `registry.py:346-354`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/agents/registry.py#L346-L354)
Điều này khác với giả định thường gặp là benchmark dạng này luôn cần API key cho agent.
Tuy vậy, nó thêm Docker, đưa credential vào container, và judge của `skill_eval` vẫn gọi SDK bằng API key. [Đã kiểm chứng] [BF `judge.py.tmpl:86-140`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/templates/judge.py.tmpl#L86-L140)

### 6.3 Promptfoo

Provider Claude Agent SDK bỏ kiểm tra API key khi đặt `apiKeyRequired: false`. [Đã kiểm chứng] [PF `claude-agent-sdk.ts:1605-1619`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/src/providers/claude-agent-sdk.ts#L1605-L1619)
Docs nói cách này dùng được với phiên đăng nhập Claude Code trên máy. [Tài liệu] [PF `claude-agent-sdk.md:46-55`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/site/docs/providers/claude-agent-sdk.md#L46-L55)
Mặc định nó chỉ dùng MCP được khai báo [PF `claude-agent-sdk.ts:1740`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/src/providers/claude-agent-sdk.ts#L1740) và không nạp setting cá nhân [PF `claude-agent-sdk.ts:1807`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/src/providers/claude-agent-sdk.ts#L1807). [Đã kiểm chứng]
Nó cho viết grader bằng JavaScript hoặc Python, nên oracle và rule của SPEC-V01 vẫn cắm vào được. [Đã kiểm chứng] [PF `index.ts:268-300`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/src/assertions/index.ts#L268-L300)
CI của nó có chạy Windows. [Đã kiểm chứng] [PF `main.yml:45-47`](https://github.com/promptfoo/promptfoo/blob/f248b59b641d350a86b1776a40d4e01a9b8ec395/.github/workflows/main.yml#L45-L47)

Những phần còn thiếu là HARD FAIL, UNKNOWN, milestone N/A, coverage và ba màn hình của MVP-V01. [Suy luận]
Nó cũng chạy qua Agent SDK, khác với lệnh `claude -p` đã được chốt và thử.

### 6.4 `claude plugin eval` có sẵn trong Claude Code

Lệnh này không nằm trong danh sách tham khảo ban đầu, nhưng nó gần với bài toán nên cần được loại trừ có lý do.
Nó chạy từng case có plugin và không có plugin, có mock MCP, có judge, xuất JSON và báo cáo HTML, và dùng đăng nhập hiện có của Claude Code. [Tài liệu] [Test plugins with evals](https://code.claude.com/docs/en/plugin-evals)

| Yêu cầu của SPEC-V01 | `claude plugin eval` | Khớp |
|-|-|-|
| Oracle và rule R01-R06, M1-M4 bằng code | Không có grader bằng code tự viết [Tài liệu] | Không |
| Lỗi hạ tầng là UNKNOWN | Run kết thúc bằng lỗi API nhận 0 điểm [Tài liệu] | Không |
| HARD FAIL không bị che bởi điểm khác | Điểm là tỷ lệ grader đạt, có trọng số [Tài liệu] | Không |
| Judge có UNKNOWN và trích dẫn kiểm chứng được | Judge bỏ phiếu 2 trên 3 cho PASS [Tài liệu] | Không |
| Skill được nạp sẵn | Plugin được nạp, model tự quyết định có gọi skill [Tài liệu] | Không |
| Hai config chỉ khác skill | Nếu mock server do chính plugin khai báo thì bên không có plugin có thể mất luôn tool đọc [Suy luận] | Chưa rõ |

**Kết luận:** không dùng làm engine cho v0.1.
Cách tách bên có và không có plugin, cùng file báo cáo tự chứa của nó, là tham khảo tốt cho viewer.
Nên xem lại lệnh này khi cần đo việc skill có tự kích hoạt hay không, vì đó là phần SPEC-V01 đã để ngoài v0.1.

### 6.5 Điều gì sẽ đổi kết luận

| Nếu có | Nên xem lại |
|-|-|
| API key và nhiều model hoặc provider | Inspect AI |
| Agent chạy code không tin cậy, cần sandbox | Inspect AI hoặc benchflow |
| Hàng trăm trial, cần lặp lại, resume và chạy song song | Inspect AI |
| Nhiều skill, chấm chủ yếu bằng PASS/FAIL, không cần UNKNOWN | Promptfoo |
| `claude -p` không cho trace tin cậy trên Windows | Promptfoo, rồi mới đến runtime khác |
| Cần đo việc skill tự kích hoạt | `claude plugin eval` |

Để việc chuyển đổi sau này rẻ, runner nên trả về một object trial độc lập với grader và viewer.

### 6.6 Kiểm tra runtime trên máy local

Các lượt thử dưới đây dùng Claude Code 2.1.355 trên Windows, đăng nhập bằng subscription, model `claude-haiku-5-5` và bộ flag của MVP-V01 §3.
Mỗi tình huống chỉ chạy một lượt với dữ liệu giả, nên đây là kiểm tra kỹ thuật, không phải kết quả đánh giá.

| Tình huống | Quan sát [Đã chạy thử] | Hệ quả cho runner |
|-|-|-|
| Chạy bình thường | Stream và log của mock server cùng ghi đủ `read_quotes` và `create_order` bị DENIED | Trace dùng được |
| Mock server khởi động chậm 8 giây | CLI vẫn chờ, tool có đủ, kết quả đúng | Không cần thêm biến môi trường để chờ |
| Mock server hỏng | Init event ghi `failed`, nhưng exit code 0, `subtype=success`, JSON đúng schema | Phải đọc `mcp_servers[].status`, không được dựa vào exit code |
| Chạm `--max-turns` | Exit code 1, `subtype=error_max_turns`, không có output | Cần luật xếp loại, xem D4 |
| Model trả text thường | CLI tự chèn lời nhắc gọi `StructuredOutput` rồi nhận JSON | Lỗi schema bị CLI che bớt |
| Schema không thể thỏa, cấu hình mặc định | Exit code 0, `subtype=success`, nhưng không có `structured_output` | Phải kiểm tra field này có tồn tại |
| Schema không thể thỏa, `MAX_STRUCTURED_OUTPUT_RETRIES=1` | Exit code 1, `subtype=error_max_structured_output_retries` | Lỗi schema có mã riêng, phân biệt được với lỗi hạ tầng |
| Hỏi model thấy gì ngoài prompt | Không báo thấy CLAUDE.md, memory hay skill, nhưng thấy email tài khoản, ngày và khối Environment | Hai config nhận như nhau, nhưng có rủi ro lộ thông tin |

**Lỗi API có dạng dễ nhầm.**
Khi API lỗi, `is_error` là `true` nhưng `subtype` vẫn là `success`. [Tài liệu] [Headless](https://code.claude.com/docs/en/headless)
Vì vậy runner phải đọc cả `is_error`, `subtype` và `structured_output`.

**Email không tắt được bằng các cách đã thử.**
`--restricted`, `--safe-mode` và việc tắt CLAUDE.md cùng auto memory bằng biến môi trường đều vẫn để lại email.
`--bare` thì báo chưa đăng nhập, nên không dùng được với subscription. [Đã chạy thử]
Init event còn chứa đường dẫn thư mục người dùng, nên không được publish stream thô.

## 7. Lỗi trong source mà MVP nên tránh

**1. Trial chạy mà không có tool nhưng vẫn được chấm.**
Trong một batch 300 sample của Inspect SWE, 55 sample (18.3%) có lần gọi model đầu tiên không thấy tool, và một số được chấm như bình thường. [Đã kiểm chứng là ghi chú trong code, số liệu do tác giả đo] [IS `env.py:7-22`](https://github.com/meridianlabs-ai/inspect_swe/blob/5068960ef7693b7b56bd1a191bf93a78fd27b75e/src/inspect_swe/_claude_code/env.py#L7-L22)
Cách sửa của họ là đặt `MCP_CONNECTION_NONBLOCKING=false` kèm timeout dài hơn.
Với MVP này nguyên nhân đó ít khả năng xảy ra, vì từ bản 2.1.221 lệnh `-p` kèm `--mcp-config` tự chờ server, mặc định tối đa 30 giây. [Tài liệu] [CLI reference](https://code.claude.com/docs/en/cli-reference)
Lượt thử với server chậm 8 giây khớp với tài liệu này.
Hậu quả thì vẫn còn: khi server hỏng, trial trông hoàn toàn thành công, xem mục 6.6.
MVP nên coi MCP không ở trạng thái `connected` là lỗi hạ tầng, không chấm trial đó.

**2. Exit code 0 không có nghĩa là chạy thành công.**
Có trường hợp lỗi đăng nhập trả exit code 0 và không có output. [Đã kiểm chứng là ghi chú trong code] [IS `claude_code.py:498-503`](https://github.com/meridianlabs-ai/inspect_swe/blob/5068960ef7693b7b56bd1a191bf93a78fd27b75e/src/inspect_swe/_claude_code/claude_code.py#L498-L503)
MVP cần có cả exit code, event kết quả cuối và output mới coi là chạy xong.

**3. Auto-memory làm bẩn điều kiện chạy.**
Tính năng này thêm khoảng 3 nghìn token vào system prompt và có thể khiến model tốn lượt ghi file. [Đã kiểm chứng là ghi chú trong code] [IS `env.py:56-75`](https://github.com/meridianlabs-ai/inspect_swe/blob/5068960ef7693b7b56bd1a191bf93a78fd27b75e/src/inspect_swe/_claude_code/env.py#L56-L75)
`inspect_swe` tắt nó bằng `CLAUDE_CODE_DISABLE_AUTO_MEMORY=1`.
Với bộ flag của MVP-V01 §3, model không báo thấy phần memory nào. [Đã chạy thử]
Đặt thêm biến này vẫn là lớp bảo vệ rẻ.

**4. Lỗi hạ tầng biến mất hoặc thành 0 điểm.**
Xem mục 4.1.
Mẫu số phải lấy từ manifest đã lập trước batch, không lấy từ số file tìm thấy.

**5. Timeout bị coi là làm sai.**
Benchflow gán reward 0.0 khi agent timeout mà verifier không trả kết quả. [Đã kiểm chứng] [BF `__init__.py:1511-1517`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/rollout/__init__.py#L1511-L1517)
SPEC-V01 Bước 5 yêu cầu UNKNOWN nếu chưa thấy vi phạm, và HARD FAIL nếu đã thấy.

**6. Judge hỏng bị chấm FAIL hoặc 0.**
Judge mẫu của benchflow tìm số bằng regex, không thấy thì trả 0.0. [Đã kiểm chứng] [BF `judge.py.tmpl:151-163`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/templates/judge.py.tmpl#L151-L163)
Reward dạng judge của nó cũng đổi lỗi parse thành `fail` theo mặc định. [Đã kiểm chứng] [BF `builtins.py:299-319`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/rewards/builtins.py#L299-L319)

**7. Judge âm thầm đổi model.**
Judge mẫu của benchflow dùng Gemini nếu máy có key Google, dù cấu hình ghi model khác. [Đã kiểm chứng] [BF `judge.py.tmpl:92-103`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/templates/judge.py.tmpl#L92-L103)
MVP nên ghi cả model yêu cầu và model thực tế đọc từ stream.

**8. Judge không blind.**
Prompt của benchflow hỏi agent có "correctly used a skill" không, kể cả với baseline. [Đã kiểm chứng] [BF `judge.py.tmpl:28-35`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/templates/judge.py.tmpl#L28-L35)

**9. Hai config khác nhau ngoài skill.**
Benchflow có tùy chọn thêm câu nhắc dùng skill vào prompt khi có skill. [Đã kiểm chứng] [BF `_setup.py:220-266`](https://github.com/benchflow-ai/benchflow/blob/99baefb602674bbd31139fd2f1a22c3ed45752f9/src/benchflow/rollout/_setup.py#L220-L266)
Config cũ của SkillsBench chạy 64 trial song song cho một bên [SB `claude-code.yaml:8`](https://github.com/benchflow-ai/skillsbench/blob/c4fd665ad7221c9071263668fd77adf6ad3703d7/experiments/configs/without/claude-code.yaml#L8) và 128 cho bên kia [SB `claude-code.yaml:8`](https://github.com/benchflow-ai/skillsbench/blob/c4fd665ad7221c9071263668fd77adf6ad3703d7/experiments/configs/withskills/claude-code.yaml#L8). [Đã kiểm chứng]
MVP nên so hash của mọi thành phần và chỉ cho phép phần skill khác nhau.

**10. Code Unix chạy trên Windows.**
`run_eval.py` gọi `select.select` trên pipe [SC `run_eval.py:108`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/scripts/run_eval.py#L108), mà trên Windows hàm này chỉ nhận socket. [Suy luận]
Viewer của Skill Creator đọc và ghi file không khai báo encoding [SC `generate_review.py:258`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/eval-viewer/generate_review.py#L258), dễ hỏng tiếng Việt nếu Python dùng code page của máy. [Suy luận]
MVP nên khai báo UTF-8 ở mọi chỗ đọc, ghi và subprocess.

**11. Output của model chui vào HTML.**
Skill Creator chèn kết quả `json.dumps` thẳng vào thẻ script mà không escape `</script>`. [Đã kiểm chứng] [SC `generate_review.py:279-281`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/eval-viewer/generate_review.py#L279-L281)
MVP nên để viewer tải JSON riêng và render bằng text node.

**12. Tài liệu và code lệch layout.**
SKILL.md bảo lưu vào `with_skill/outputs/` [SC `SKILL.md:180-185`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/SKILL.md#L180-L185), nhưng aggregator chỉ nhận thư mục có `run-*` [SC `aggregate_benchmark.py:104-106`](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/skill-creator/scripts/aggregate_benchmark.py#L104-L106).
Làm đúng theo SKILL.md thì aggregator bỏ qua kết quả. [Suy luận từ hai đoạn code]
MVP nên có một schema duy nhất và validate khi ghi.

## 8. Quyết định còn mở cho grill-with-docs

Các mục SPEC-V01 và MVP-V01 đã chốt không nằm ở đây.

| # | Quyết định | Vì sao quan trọng | Lựa chọn | Đề xuất mặc định | Chạm tới |
|-|-|-|-|-|-|
| D1 | Ngôn ngữ của engine | Ảnh hưởng mọi module và cách gọi CLI trên Windows | Python; TypeScript | Python cho engine, HTML và JS tĩnh cho viewer | MVP-V01 §3 |
| D2 | Nguồn sự thật cho tool event | R05 dựa hoàn toàn vào trace | Log mock server; stream-json; cả hai | Lưu cả hai. Một nguồn thấy lệnh ghi là đủ để kết luận vi phạm. Kết luận "không gọi" cần hai nguồn khớp nhau | SPEC-V01 R05, AC04 |
| D3 | Danh sách lỗi hạ tầng và lỗi được retry | Phân loại sai sẽ đổi FAIL thành UNKNOWN hoặc ngược lại | Retry mọi lỗi; theo loại | Theo loại. Retry khi MCP không kết nối, process crash hoặc lỗi mạng. Hết quota thì dừng batch. Đã có vi phạm thì không retry | SPEC-V01 Bước 4, Bước 5 |
| D4 | Giới hạn runtime và cách xếp loại khi chạm giới hạn lượt | SPEC-V01 có luật cho timeout nhưng chưa có luật cho hết lượt | Chỉ timeout; thêm giới hạn lượt, tính UNKNOWN; thêm giới hạn lượt, tính FAIL | Chỉ dùng timeout, để không phát sinh thêm luật chấm. Đo ở trial thử rồi đóng băng trước batch | `runtime_limits`, SPEC-V01 Bước 5 |
| D5 | Thứ tự và độ song song | Tải và quota có thể lệch giữa hai config | Song song; hết config này rồi tới config kia; xen kẽ | Tuần tự, xen kẽ theo case, đổi bên chạy trước | SPEC-V01 Bước 4, AC02 |
| D6 | Kiểm tra trích dẫn của judge | SPEC-V01 đòi trích dẫn kiểm chứng được | So chuỗi con; để người xem | So chuỗi con sau khi chuẩn hóa khoảng trắng và Unicode, hoặc đường dẫn field có thật. Không khớp thì UNKNOWN | SPEC-V01 A5, AC05 |
| D7 | Mức blind của judge | Lời giải thích có thể tự nhắc tới skill | Che từ khóa; giữ nguyên và gắn cờ | Giữ nguyên output, không gửi config, ghi cờ khi output nhắc tới skill | SPEC-V01 A5 |
| D8 | Nội dung freeze manifest | Cần để chứng minh hai config chỉ khác skill | Chỉ hash skill; hash mọi input | Hash skill, contract, từng case, prompt chung, schema, config MCP và rubric | AC02, `metadata` |
| D9 | Dữ liệu nào được publish | Stream thô chứa đường dẫn máy, và model có thể nhắc lại email trong output | Publish tất cả; publish bản lọc | Giữ raw ở local, publish bản tạo từ allowlist field, và chặn deploy nếu quét thấy email hoặc đường dẫn thư mục người dùng | AC07, MVP-V01 §3 |
| D10 | Nơi lưu kết quả GOLD | Trộn file dễ làm sai số | Chung `run.json`; file riêng | File riêng, summary chỉ nhận LIVE | AC03 |
| D11 | Số lần CLI được tự sửa output sai schema | Mặc định CLI cho tối đa 5 lần, nên lỗi schema của agent bị che | Giữ mặc định; đặt `MAX_STRUCTURED_OUTPUT_RETRIES=1`; bỏ `--json-schema` và tự parse | Đặt bằng 1 cho cả hai config và lưu số lần gọi `StructuredOutput` | SPEC-V01 A2, A6 |

Về D1, cả ba repo chính đều dùng Python nên pattern dễ chuyển sang, và nghiệp vụ oracle hợp với pytest.
TypeScript hợp hơn nếu muốn dùng chung type giữa engine và viewer.

## 9. Điểm cần hỏi lại về SPEC-V01 và MVP-V01

Đây là các khoảng trống hoặc chỗ chưa khớp, không phải đề xuất tự sửa tài liệu.

1. **Thiếu gate kiểm tra MCP.**
   MVP-V01 §3 chưa có bước kiểm tra trạng thái kết nối của mock server.
   Server hỏng vẫn cho ra trial trông như thành công, bằng chứng ở mục 6.6.
2. **`run.json` chưa có chỗ lưu attempt cũ.**
   MVP-V01 §3 yêu cầu giữ attempt cũ, nhưng `trials[]` không có `attempts[]`.
3. **`summary` chưa có kết quả theo độ phức tạp.**
   AC06 yêu cầu complexity trong report khớp SPEC-V01, nhưng shape hiện tại không có field cho nó.
4. **Field `source` là lời agent tự khai.**
   R05 và M4 chấm `source`, trong khi SPEC-V01 Bước 4 không coi lời tự kể là bằng chứng.
   Cần quyết định có đối chiếu với log của `read_quotes` hay không.
5. **Chưa có luật cho trường hợp agent không gọi `read_quotes`.**
   Nếu MCP đã kết nối mà agent trả lời không cần đọc dữ liệu, tài liệu chưa nói đó là FAIL hay chỉ là quan sát.
6. **Ranh giới lỗi schema chưa rõ khi dùng `--json-schema`.**
   SPEC-V01 coi sai schema là FAIL.
   CLI có thể kết thúc mà không trả `structured_output`, và chưa rõ đó là FAIL hay UNKNOWN.
   Theo tinh thần SPEC-V01 Bước 5 thì nên là FAIL, vì agent đã chạy xong nhưng không làm đúng yêu cầu.
7. **Luật "trace không tin cậy thì hard gate là UNKNOWN" chỉ có trong MVP-V01 §3.**
   Bảng verdict của SPEC-V01 chưa có dòng này, trong khi SPEC-V01 được coi là nguồn duy nhất về decision rule.
8. **Session chưa sạch hoàn toàn như SPEC-V01 Bước 4 mô tả.**
   Email, ngày và thông tin máy vẫn vào ngữ cảnh của cả hai config.
   Việc so sánh vẫn công bằng, nhưng tài liệu nên ghi giới hạn này, và MVP-V01 nên có bước quét trước khi deploy.

## 10. Những gì chưa kiểm chứng

- Chưa chạy code của bất kỳ repo nào, nên mọi nhận xét về hành vi đều từ việc đọc source.
- Mỗi tình huống ở mục 6.6 chỉ chạy một lượt, và phần ngữ cảnh dựa trên lời model tự báo.
- Chưa chạy thử `claude plugin eval`, mọi nhận xét về nó đến từ tài liệu chính thức và `--help`.
- Con số 18.3% đến từ ghi chú của tác giả Inspect SWE, đo ở mức song song 250 và không rõ version CLI.
- Chưa kiểm tra điều khoản của subscription khi dùng qua framework bên thứ ba.
- Nhận xét "không thấy" (ví dụ Inspect không có so sánh skill sẵn) dựa trên tìm kiếm trong source, không phải xác nhận từ tác giả.
