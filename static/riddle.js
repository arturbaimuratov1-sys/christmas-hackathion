const guessForm = document.querySelector("[data-guess]");
if (guessForm) {
  guessForm.hidden = false;
  const normalize = value => value.toLocaleLowerCase("ru").replaceAll("ё","е").replace(/[^\p{L}\p{N}]+/gu," ").trim();
  guessForm.addEventListener("submit", event => {
    event.preventDefault();
    const answer = document.querySelector("[data-solution]").textContent;
    const matches = normalize(guessForm.elements.guess.value) === normalize(answer);
    guessForm.querySelector("[role=status]").textContent = matches
      ? guessForm.dataset.correct
      : guessForm.dataset.retry;
  });
}
