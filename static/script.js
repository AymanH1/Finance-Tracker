const btn = document.getElementById("settings");
const menu = document.querySelector(".menu");

btn.addEventListener("click", (e) => {
  e.stopPropagation();
  menu.classList.toggle("show");
});

document.addEventListener("click", () => {
  menu.classList.remove("show");
});


