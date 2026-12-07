const filters = document.querySelectorAll("[data-filter]");
const projects = document.querySelectorAll("[data-category]");

for (const filter of filters) {
  filter.addEventListener("click", () => {
    const category = filter.dataset.filter;
    for (const option of filters) {
      option.setAttribute("aria-pressed", String(option === filter));
    }
    for (const project of projects) {
      project.hidden = category !== "all" && project.dataset.category !== category;
    }
    document.querySelector("#project-count").textContent =
      `${Array.from(projects).filter(project => !project.hidden).length} projects shown`;
  });
}
