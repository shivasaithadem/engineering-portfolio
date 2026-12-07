const searchToggle = document.querySelector(".search-toggle");
const searchDialog = document.querySelector("#project-search");
const projectQuery = document.querySelector("#project-query");
const searchStatus = document.querySelector("#search-status");
const searchResults = [...searchDialog.querySelectorAll("li")];

searchToggle.hidden = false;
searchToggle.addEventListener("click", () => searchDialog.showModal());

projectQuery.addEventListener("input", () => {
  const words = projectQuery.value.toLowerCase().trim().split(/\s+/);
  let hasMatches = false;

  for (const result of searchResults) {
    const title = result.textContent.toLowerCase();
    result.hidden = !words.every(word => title.includes(word));
    if (!result.hidden) hasMatches = true;
  }

  searchStatus.hidden = hasMatches;
});
