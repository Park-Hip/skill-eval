"use strict";
const selfGraded = () => /^#tu-cham(-|$)/i.test(location.hash);
const opensSample = (packs) => packs.some((one) => one.id === location.hash.slice(1).split("/")[0].toLowerCase());

async function readPacks() {
  const response = await fetch("data/packs.json");
  if (!response.ok) throw new Error(`data/packs.json: ${response.status}`);
  return response.json();
}

function drawHome(html) {
  document.body.className = "start";
  document.title = "Đánh giá skill";
  nameWork();
  $("nav").innerHTML = "";
  $("top").innerHTML = "";
  $("main").innerHTML = html;
}

async function boot() {
  let packs;
  try {
    packs = await readPacks();
  } catch (error) {
    if (selfGraded()) addEventListener("hashchange", () => selfGraded() || location.reload());
    else
      drawHome(
        `${head("Không tải được trang", "Trang không đọc được dữ liệu đi kèm. Tải lại trang, hoặc mở trang qua một máy chủ web thay vì mở thẳng file.")}<p class="err">${esc(error.message)}</p>`,
      );
    return;
  }
  // Trang chấm và các ví dụ do tu-cham/main.js vẽ.
  const show = () => {
    if (selfGraded() || opensSample(packs)) return false;
    drawHome(home(packs));
    return true;
  };
  show();
  addEventListener("hashchange", () => {
    if (!show()) return;
    scrollTo(0, 0);
    document.querySelector("h1")?.focus({ preventScroll: true });
  });
}
boot();
