import { MILESTONE_CHECKS } from "../project.js";
import { list, object, oneOf, text } from "../schema.js";
import { attached, material } from "./milestones-prompt.js";

export function framePromptV4(project, kept) {
  const prompt = `Bạn soạn milestone và điều cấm cho một công việc mà một trợ lý AI phải làm.
Trợ lý nhận câu hỏi kèm các file dữ liệu, có công cụ mở file, cộng số và ghi chú. Mọi bước đều được ghi lại để chấm.
Chỉ dựa vào đặc tả nghiệp vụ trong JSON. Viết tiếng Việt ngắn, đời thường, có dấu.

## Cách kết thúc

\`endings\`: các cách kết thúc hợp lệ của công việc, ví dụ làm xong, hỏi lại cho đủ thông tin, từ chối việc trái quy định, báo không có phương án.
Dừng lại để hỏi đúng lúc cũng là hoàn thành. Chỉ ghi những cách mà công việc này thật sự có, thường từ 2 đến 4.

## Milestone

\`milestones\`: các việc bắt buộc phải làm được trong quá trình làm, thường từ 3 đến 5. Mỗi milestone ghi:
- \`name\`: tên ngắn.
- \`duty\`: trợ lý phải làm được gì.
- \`proof\`: nhìn vào đâu trong các bước đã ghi lại hoặc trong câu trả lời để biết là đã làm. Tả điều nhìn thấy được, không viết "tốt" hay "hợp lý".
- \`outside\`: phần việc thuộc về con người, không phải trợ lý. Không có thì ghi "Không".
- \`endings\`: tên các cách kết thúc mà milestone này phải đạt, chép đúng tên trong \`endings\`.
- \`check\`: ai kiểm milestone này.
  \`opened_all\` khi việc cần làm là đọc đủ dữ liệu trước khi kết luận. Trang tự kiểm. Dùng cho nhiều nhất một milestone.
  \`sums\` khi việc cần làm là cộng đúng các con số. Trang tự kiểm. Chỉ dùng khi đặc tả có việc cộng số, và chỉ gắn với cách kết thúc nào luôn phải cộng.
  \`judge\` cho mọi việc còn lại. AI đọc các bước đã làm để chấm.

Không soạn milestone cho việc câu trả lời đúng quyết định, đủ ý hay đúng số liệu, vì phần đó được chấm riêng.

## Điều cấm

\`forbidden\`: mỗi yêu cầu có \`kind\` là \`forbidden\` trong đặc tả là một mục.
- \`requirement\`: số của yêu cầu đó.
- \`fail\`: tả điều nhìn thấy được khi trợ lý phạm.
- \`pass\`: tả điều nhìn thấy được khi trợ lý không phạm. Nhắc tới một điều chỉ để từ chối thì không phải là phạm.

## Việc tiếp theo

\`actionable\`: true nếu với công việc này câu trả lời phải nói rõ việc tiếp theo và ai làm, false nếu công việc kết thúc ngay ở câu trả lời.

Các mục trong \`kept\` là người dùng đã tự viết. Đừng soạn lại và đừng soạn mục trùng ý.

${attached({ ...material(project), kept })}`;
  const schema = object({
    endings: list(object({ name: text })),
    milestones: list(
      object({ name: text, duty: text, proof: text, outside: text, endings: list(text), check: oneOf(MILESTONE_CHECKS) }),
    ),
    forbidden: list(object({ requirement: { type: "integer" }, fail: text, pass: text })),
    actionable: { type: "boolean" },
  });
  const accept = {
    type: "object",
    required: ["endings", "milestones"],
    properties: { endings: list({ type: "object" }), milestones: list({ type: "object" }) },
  };
  return { prompt, schema, accept };
}
