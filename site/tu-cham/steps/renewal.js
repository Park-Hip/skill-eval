import { adoptNewScoring, isLegacyEditing } from "../project.js";

export const renewal = ({ project }) =>
  isLegacyEditing(project)
    ? '<div class="renewal"><p><b class="legacy-scoring">Cách chấm cũ.</b> Cách mới chấm cả các bước AI đã làm, và chia điểm theo bốn nhóm.</p><button type="button" class="btn" data-act="renew">Chuyển sang cách chấm mới</button></div>'
    : "";

export async function renew(ctx) {
  const sure = await ctx.confirm({
    title: "Chuyển sang cách chấm mới?",
    text: "Đặc tả, milestone và tình huống được giữ. Bạn cần xem lại và duyệt lại bước 2 và bước 3, rồi chạy thật từ đầu. Các lần chạy cũ vẫn xem được. Không đổi ngược lại được.",
    yes: "Chuyển",
  });
  if (!sure) return;
  await ctx.change(null, adoptNewScoring);
  ctx.go("tu-cham-buoc-2");
}
