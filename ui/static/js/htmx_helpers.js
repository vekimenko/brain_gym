document.addEventListener('htmx:beforeRequest', function (event) {
  const button = event.target.querySelector('button');
  if (button) button.disabled = true;
});

function copyPreviousAnswer(button) {
  const card = button.closest('.attempt-card');
  const text = card.querySelector('.previous-answer-text');
  const textarea = document.querySelector('textarea[name="answer"]');
  if (!text || !textarea) return;
  textarea.value = text.textContent.trim();
  textarea.focus();
  textarea.setSelectionRange(textarea.value.length, textarea.value.length);
}

document.addEventListener('htmx:afterSwap', function (event) {
  window.scrollTo({ top: 0, behavior: 'smooth' });
});

document.addEventListener('htmx:afterRequest', function (event) {
  const button = event.target.querySelector('button');
  if (button) button.disabled = false;
});
