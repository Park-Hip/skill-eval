import { MARGIN } from "./score.js";

export const lower = (text) => text.charAt(0).toLowerCase() + text.slice(1);
export const capital = (text) => text.charAt(0).toUpperCase() + text.slice(1);

export function signed(value) {
  let text = `${Math.round(Math.abs(value))}`;
  if (text === "0") {
    const tenth = Math.abs(value).toFixed(1);
    if (tenth === "0.0") return "0";
    text = tenth.replace(".", ",");
  }
  return `${value < 0 ? "−" : "+"}${text}`;
}

const turned = ({ n, mean, low, high, ahead, behind }) => ({ n, mean: -mean, low: -high, high: -low, ahead: behind, behind: ahead });

export function against(model, overall) {
  const { labels, report, left, right } = model;
  const { code, winner, by, gap, side } = overall;
  const other = (way) => (way === left ? right : left);
  const name = (way) => (way === "none" ? "không dùng skill" : labels.two ? labels.inside(way) : "có skill");
  const range = ({ low, high }) => `từ ${signed(low)} đến ${signed(high)}`;
  const split = ({ n, ahead, behind }) => {
    if (behind) return `cao hơn ở ${ahead}/${n} tình huống, thấp hơn ở ${behind}`;
    return ahead === n ? `cao hơn ở cả ${n}/${n} tình huống` : `cao hơn ở ${ahead}/${n} tình huống, không thấp hơn ở tình huống nào`;
  };
  if (code === "incomplete") return ["Chưa so được", "vì còn cách chạy chưa đủ lượt"];
  if (code === "neither") {
    return [labels.two ? "Không nên dùng skill nào" : "Cả hai đều phạm điều cấm", `vì cả ${name(left)} và ${name(right)} đều có lượt phạm điều cấm`];
  }
  if (code === "no_score") return ["Chưa so được", "vì chưa có điểm"];
  if (code === "too_few") return ["Chưa so được", "vì cần ít nhất 2 tình huống có điểm ở cả hai bên"];
  if (code === "unclear_gate") {
    return [
      "Chưa kết luận được",
      `vì ${name(other(side))} phạm điều cấm, còn ${name(side)} có ${report.ways[side].forbiddenUnclear} lượt AI chấm chưa rõ ở điều cấm nên chưa chắc là sạch`,
    ];
  }
  if (code === "equal") {
    return [
      `${capital(name(left))} và ${name(right)} tương đương`,
      `chênh lệch trung bình ${signed(gap.mean)} điểm, khoảng tin cậy 95% ${range(gap)}, nằm gọn trong ±${MARGIN} điểm`,
    ];
  }
  if (code === "unsure") {
    const [lead, view] = gap.mean < 0 ? [right, turned(gap)] : [left, gap];
    const lean = signed(view.mean) === "0" ? "" : ` nghiêng về ${name(lead)}`;
    return [
      `Chưa phân biệt được ${name(left)} với ${name(right)}`,
      `chênh lệch trung bình ${signed(view.mean)} điểm${lean} nhưng khoảng tin cậy 95% ${range(view)} còn chạm 0; ${name(lead)} ${split(view)}. Cần thêm tình huống mới phân biệt được`,
    ];
  }
  const loser = other(winner);
  const head = `${capital(name(winner))} tốt hơn ${name(loser)}`;
  if (code === "clean") {
    return [head, `vì ${name(loser)} phạm điều cấm ở ${report.ways[loser].broken} lượt, còn ${name(winner)} không phạm`];
  }
  const own = winner === left ? gap : turned(gap);
  return [
    head,
    `hơn khoảng ${by} điểm: ${name(winner)} ${split(own)}; khoảng tin cậy 95% của chênh lệch ${range(own)} điểm, không chạm 0`,
  ];
}
