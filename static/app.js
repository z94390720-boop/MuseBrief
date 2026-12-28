/* 简报页本地实时搜索（纯本地过滤，无任何网络请求） */
(function () {
  var input = document.getElementById("brief-search");
  if (!input) return;
  input.addEventListener("input", function () {
    var q = input.value.trim().toLowerCase();
    var sections = document.querySelectorAll(".sec-card");
    sections.forEach(function (sec) {
      var entries = sec.querySelectorAll(".entry");
      if (!q) {
        entries.forEach(function (el) { el.classList.remove("hidden"); });
        sec.classList.remove("hidden");
        return;
      }
      var visible = 0;
      entries.forEach(function (el) {
        var hit = el.textContent.toLowerCase().indexOf(q) !== -1;
        el.classList.toggle("hidden", !hit);
        if (hit) visible += 1;
      });
      var factsHit = false;
      var facts = sec.querySelector(".facts");
      if (facts && facts.textContent.toLowerCase().indexOf(q) !== -1) {
        factsHit = true;
      }
      sec.classList.toggle("hidden", visible === 0 && !factsHit);
    });
  });
})();
