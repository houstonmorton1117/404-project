// Side menu for the shop pages that don't load storefront.js (All Categories, New Drops,
// Hot). Same behaviour as the menu in storefront.js. - Obi Achebe 12/11/26
(function () {
  const menuBtn = document.querySelector(".menu-btn");
  const navPane = document.getElementById("navPane");
  const navOverlay = document.getElementById("navOverlay");

  if (!menuBtn || !navPane || !navOverlay) return;

  menuBtn.addEventListener("click", () => {
    navPane.classList.toggle("active");
    navOverlay.classList.toggle("active");
  });

  navOverlay.addEventListener("click", () => {
    navPane.classList.remove("active");
    navOverlay.classList.remove("active");
  });
})();
