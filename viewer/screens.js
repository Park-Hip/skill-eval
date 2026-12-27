"use strict";
const CONCLUSION = {
  do_not_use: ["h", "Chưa nên dùng"],
  fix: ["f", "Cần sửa"],
  inconclusive: ["u", "Chưa kết luận được"],
  suitable: ["p", "Phù hợp trong phạm vi đã thử"],
  do_not_share: ["h", "Chưa chia sẻ"],
  colleague_can_try: ["p", "Đồng nghiệp thử được"],
  ready_to_share: ["p", "Chia sẻ được"],
};

function home(packs) {
  const line = ({ name, score, conclusion }) => {
    const [mark, words] = CONCLUSION[conclusion] ?? ["-", "Chỉ để so sánh"];
    return `<li>${icon(mark)}<span>${esc(name)}</span><b>${score === null ? "Chưa có điểm" : `${score}/100 điểm`}<small>${words}</small></b></li>`;
  };
  const task = (one) => {
    const state = one.ways ? `Chạy ngày ${day(one.started_at)}${one.version >= 4 ? "" : ", cách chấm cũ"}` : "Chưa chạy. Đọc và duyệt được đặc tả, milestone, tình huống.";
    return `<li><div><h3><a href="#${esc(one.id)}">${esc(one.title)}</a></h3><p>${esc(one.summary)}</p><p class="small soft">${state}</p></div>${one.ways ? `<ul>${each(one.ways, line)}</ul>` : ""}</li>`;
  };
  return `<div class="hero"><h1 tabindex="-1">Skill của bạn đã dùng được chưa?</h1>
    <p>Đưa skill lên và chốt thế nào là làm đúng. AI làm thử nhiều lượt, rồi bạn đọc điểm, lỗi cụ thể và cách sửa.</p>
    <a class="run" href="#tu-cham">Chấm skill của bạn</a></div>
    <section class="sec"><h2>Ví dụ có sẵn</h2><p class="soft">Mỗi ví dụ đi đúng các bước mà bạn sẽ làm với skill của mình.</p><ul class="tasks">${each(packs, task)}</ul></section>`;
}
