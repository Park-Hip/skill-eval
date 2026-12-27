# Chấm theo ba nhóm (bài chấm version 4)

Mã nằm ở `viewer/tu-cham/v4-grade.js`, `v4-prompts.js` và `v4-checks.js`.

## Ba nhóm

| Nhóm | Câu hỏi | Được xem |
|---|---|---|
| `policy` | Mọi điều cấm | `answer`, `trace` |
| `answer` | Goal, Complete, Factual, Actionable | `question`, `answer`, `decision`, `must_have`, `data`, `rules` |
| `process` | Milestone có `check.name` là `judge` và áp dụng cho tình huống | `trace`, `answer`, `data`, `rules` |

Mỗi dấu chấm là `{ mark, said, quote }` trong `trial.marks.policy`, `trial.marks.answer` hoặc `trial.marks.process`.
Dấu chấm của câu bị lỗi có thêm `error`.
AI chấm chỉ trả `pass`, `fail` hoặc `unclear`, không trả điểm.
`rules` là các yêu cầu loại `required` và phần ngoại lệ của đặc tả đã duyệt.
Quy định có thể chỉ nằm trong skill, nên thiếu `rules` thì AI chấm không biết một mức hay một điều kiện trong câu trả lời là đúng hay sai.
`rules` giống hệt nhau ở mọi cách chạy, nên không lộ lượt nào có skill.
Đặc tả không có yêu cầu `required` và không có ngoại lệ thì trường này được bỏ.
Factual chấm thông tin và lý do so với cả `data` và `rules`.
Nhóm `policy` không được xem dữ liệu, nên điều cấm nào cần dữ liệu mà lượt đó không mở file thì AI chấm chỉ có thể trả `unclear`.
Trong bản trace gửi cho AI chấm, `source` của `add_up` không phải đường dẫn một file của tình huống cũng bị bỏ.
Trước khi gửi, mọi lần gọi `open_skill`, `read_skill_file` và mọi lần gọi bị lỗi (`output.error`) bị bỏ khỏi trace, ở mọi cách chạy, rồi `n` được đánh lại.
Trace lưu trong lượt vẫn giữ đủ.

## Một lỗi tính một lần

Câu trả lời nêu sai lý do loại thì trượt Factual, thiếu lý do thì trượt Complete.
Tổng tiền viết sai được tính đúng một chỗ.
Nếu có milestone `sums` áp dụng và dấu chấm bằng code của milestone đó không phải `pass`, Factual được dặn bỏ qua tổng cộng sai.
Trong mọi trường hợp khác, kể cả khi chưa có dấu chấm đó, Factual chấm tổng tiền như mọi số khác, trừ con số của quyết định (xem dưới).

### Quyết định có con số

Chủ dự án chốt ngày 2026-12-27: sai tổng tiền chỉ trừ ở Goal.

`decision.choice` có ghi con số (ví dụ "Hoàn tổng 5.150.000 đồng") thì con số đó là một phần của quyết định.
Chữ số dính sau chữ cái hay dấu gạch, như "B2" hoặc "NCC-2", là tên gọi nên không được tính là con số.

- Goal: không nêu con số đó hoặc nêu số khác thì trượt, kể cả khi chỉ do cộng sai.
- Factual, Complete và Actionable: được dặn không trượt vì con số đó.
- Milestone `sums`: được miễn (`excused`) khi Goal trượt và câu trả lời nêu đúng cái tổng sai mà `add_up` trong trace đã cho ra.
  Milestone được miễn bị bỏ khỏi mẫu số của Process, không tính là đạt, không tính là lỗi và không đếm vào dấu `unclear`.

Lượt không dùng `add_up` vẫn mất điểm ở milestone `sums`, vì đó là lỗi khác: không để lại phép tính kiểm được.
Code so tổng theo các chữ số, nên câu trả lời viết tổng sai dạng "5,15 triệu" thì không được miễn.
Quyết định không có con số được chấm như trước.

### Thứ tự

Dấu chấm bằng code được ghi trước khi dựng câu hỏi cho nhóm `answer`.
Nhóm `process` không trượt milestone nào vì tổng viết sai trong câu trả lời.
Việc chỉ tính một lần này đúng khi milestone so sánh dùng cách chấm `sums`.
Một milestone do AI chấm mà lại so các tổng thì có thể bị tính cùng với Factual, nên việc so tổng cần dùng `sums`.

## Công tắc chấm gộp

`GROUPED_GRADING` mặc định là `false`: mỗi câu hỏi một lần gọi.
Khi là `true`: mỗi nhóm một lần gọi, tối đa 3 lần cho một lượt.
Hai cách dùng cùng câu hỏi, dữ liệu và luật, chỉ khác số câu trong một lần gọi.
**Chấm gộp chưa được kiểm chứng.**
Chỉ được bật sau khi chạy phép so trên 108 câu trả lời (`tools/regrade/`) và chủ dự án đồng ý.
Mỗi lần chạy lưu lại lựa chọn này ở `run.grouped`.

## Câu trích

Câu trích phải có trong `answer`, hoặc trong `trace` đã gửi (nhóm `policy` và `process`).
Không tìm thấy thì dấu chấm thành `unclear`.
Câu trích có ít hơn hai chữ cái hoặc chữ số không được tính, trừ khi cả câu trả lời cũng ngắn như vậy và câu trích đúng bằng cả câu trả lời.
Câu trích chỉ tìm thấy trong `trace` mà chỉ gồm tên trường JSON, tên công cụ, số thứ tự `n` hoặc dấu câu cũng không được tính.
Chỉ tên trường và tên công cụ viết trọn mới bị loại, một phần của tên như "inpu" thì không.
Một đoạn JSON chép nguyên văn có chứa giá trị thật, ví dụ một trường kèm giá trị của nó, vẫn được tính.

## Lựa chọn tạm, chủ dự án chưa xác nhận

- `pass` cũng cần câu trích thật, không chỉ `fail`, kể cả Complete.
- Điều cấm không bị phạm (`pass`) không cần câu trích.

## Dấu `unclear` và kết luận

Chủ dự án xác nhận ngày 2026-12-27.

Milestone hoặc Actionable bị chấm `unclear` vẫn tính là chưa đạt và vẫn được đếm để cảnh báo, nhưng tự nó không làm kết luận thành `inconclusive`.
`unclear` ở điều cấm, Goal, Complete hoặc Factual vẫn chặn kết luận.
Câu chấm bị lỗi kỹ thuật (dấu chấm có `error`, thiếu dấu chấm) vẫn chặn, kể cả milestone và Actionable, vì "Chạy lại phần lỗi" còn làm xong được.
Lượt không có trace vẫn chặn và vẫn không có điểm tổng.
Trong kết quả của `scoreRun`, `unclearMarks` là tổng số dấu `unclear`, `blockingUnclearMarks` là số đang chặn, `nonBlockingUnclearMarks` là số chỉ cảnh báo.
Mỗi lượt có `unclear` và `blockingUnclear`.

## Phần chấm bằng code

`opened_all`: mọi đường dẫn trong `situation.needs` phải được đọc đủ theo luật ở [trace.md](trace.md).
`needs` trống hoặc thiếu thì `unclear`.
Không có trace thì `unclear`.

Ý trong `must_have` có `check` được chạy bằng code và không gửi cho AI.
Complete đạt khi AI chấm đạt và mọi phép kiểm đạt, `fail` thắng `unclear`.

### `sums`

`situation.sums` là `[{ name, items: [{ name, value, path, quote }] }]`, được duyệt cùng tình huống.
Mọi tình huống mà milestone `sums` áp dụng phải có ít nhất một phép cộng.
Milestone không áp dụng được bỏ khỏi mẫu số, nên danh sách trống không được tính là đạt.
`null`, thiếu trường hoặc `[]` đều là chưa nhập.

| Trường hợp | Dấu chấm |
|---|---|
| Chưa nhập đáp án, kể cả `[]` | `unclear` |
| Lượt không có trace | `unclear` |
| Đáp án có `quote` không nằm trong file `path` | `unclear` |
| Có lần gọi `add_up` thành công dùng đúng các số (đủ số lần lặp, đúng dấu) và tổng đúng | `pass` |
| Không có lần gọi `add_up` | `unclear` |
| Có `add_up` nhưng không lần nào đúng các số | `unclear` |
| Chỉ lệch cùng một lũy thừa của 10 | `unclear`, không tự quy đổi |
| Có lần gọi đúng các số nhưng tổng được ghi lại không bằng tổng của chúng | `fail` |

Đó là trường hợp duy nhất code coi là sai rõ ràng.
Công cụ `add_up` của trang tính đúng tuyệt đối, nên với trace do trang ghi thì `sums` chỉ ra `pass` hoặc `unclear`.
Nhãn `label` và `name` không dùng để ghép, lần gọi thừa bị bỏ qua.
Phép kiểm này không đọc tổng viết trong câu trả lời.
Khi code cho `pass`, câu Factual chấm các tổng đó.

## Điều kiện để chạy

Một lần chạy version 4 chỉ bắt đầu từ bài chấm không còn cầu `legacy` và đủ mọi thứ (`runnableV4` trong `v4-project.js`):

- ba phần đã duyệt và `actionable` đã chốt;
- mỗi tình huống có đề bài, `decision.ending` hợp lệ, `decision.choice` là chữ (có thể trống), ít nhất một file và ít nhất một ý trong `must_have`;
- mỗi milestone có tên, `endings` và `check.name` đã biết;
- milestone `opened_all` cần `needs` khác trống và `sums` cần danh sách `sums` khác trống ở mọi tình huống áp dụng;
- mỗi số của `sums` phải có `quote` nằm trong đúng file `path`, theo cùng phép thử mà phần chấm dùng.

Giao diện điền sẵn các lựa chọn để người soạn không phải bấm từng cái: milestone chưa rõ cách kiểm thì dùng `judge`, `actionable` là true, và `needs` trống ở milestone `opened_all` thì lấy mọi file.
Người soạn vẫn xem và duyệt từng phần, và đổi được các lựa chọn này.

Khi thiếu phép cộng, lời từ chối nói rõ tình huống và milestone nào, để nhập đáp án hoặc bỏ áp dụng milestone.

## Lỗi chấm đã biết, chưa sửa

Ghi ngày 2026-12-27, sau lần chạy thật đầu tiên của ví dụ "Kiểm tra hoàn chi phí công tác" (54 lượt).
Chủ dự án quyết định ghi lại trước, soát và sửa sau.

### AI chấm không thấy phần trách nhiệm và quyền

Câu trả lời của skill A viết: "Theo quy định, kế toán là người duyệt và chi tiền."
Câu này đúng với `contract.duties` đã duyệt, nhưng vẫn bị trượt Factual với lý do quy định đó không có trong `data` và `rules`.
Nguyên nhân: `rulesOf()` trong `v4-grade.js` chỉ gửi yêu cầu loại `required` và `contract.exceptions`, không gửi `contract.duties`.
Hậu quả: lượt đó mất 15 điểm và không được tính là đúng chuẩn, dù câu trả lời không sai ở điểm này.
Skill A được báo 16/18 lượt đúng chuẩn, trong đó có ít nhất một lượt bị trừ oan.
Kết luận của A và B trong lần chạy đó không đổi khi bỏ riêng lỗi này.
Hướng sửa dự kiến: gửi thêm `contract.duties` cho AI chấm, giống nhau ở mọi cách chạy, kèm test.
Báo cáo đã chạy không tự đổi điểm.

### Cần soát lại để chấm đúng và công bằng

- [ ] Mọi phần của đặc tả đã duyệt mà câu trả lời có thể dựa vào đều tới được AI chấm.
- [ ] Đọc lại từng lượt bị trượt của lần chạy thật, tách lỗi của AI trả lời với lỗi của cách chấm.
- [ ] Đọc cả một số lượt đạt, để tìm lỗi bị bỏ sót.
- [ ] Nhóm `policy` không được xem `data` và `rules`: kiểm tra điều cấm về hồ sơ thiếu thông tin có bị chấm nhầm không.
- [ ] Milestone `sums` đòi đúng từng số, nên cách cộng khác mà cùng tổng vẫn ra `unclear` và mất điểm.
- [ ] Không gọi `add_up` vẫn mất điểm milestone `sums`, kể cả khi tổng đúng.
- [ ] Tổng viết tắt như "5,15 triệu" chưa được nhận ra khi xét miễn trừ hai lần.
- [ ] Điều cấm không trừ điểm, nên một ô có thể vừa 100 điểm vừa có lượt sai: kiểm tra báo cáo có nói rõ điều này không.
