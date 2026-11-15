document.addEventListener('htmx:beforeRequest', function (event) {
  const button = event.target.querySelector('button');
  if (button) button.disabled = true;
});

document.addEventListener('htmx:afterRequest', function (event) {
  const button = event.target.querySelector('button');
  if (button) button.disabled = false;
});
