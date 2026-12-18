// Small local examples. Never request microphone or screen access.
const movie = document.querySelector('#film');
const video = movie.querySelector('video');
document.querySelector('.poster').addEventListener('click', event => {
  if (!movie.showModal || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
  event.preventDefault();
  movie.showModal();
  video.play().catch(() => { /* Native controls remain available. */ });
});
movie.addEventListener('close', () => video.pause());
movie.addEventListener('click', e => {
  if (e.target === movie) {
    const box = movie.getBoundingClientRect();
    if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) movie.close();
  }
});

const panel = document.querySelector('.practice');
const result = document.querySelector('#result');
const count = document.querySelector('#count');
const review = document.querySelector('#review');
const choices = document.querySelectorAll('[data-request]');
const send = document.querySelector('[data-request="review"]');
let stars = 0;
let receipts = 0;

function practice(command) {
  panel.dataset.state = command;
  review.hidden = command !== 'review';
  for (const item of choices) item.setAttribute('aria-pressed', item.dataset.request === command);
  switch (command) {
    case 'guide':
      result.textContent = 'Guide highlights the button without pressing it.';
      break;
    case 'press':
      stars++;
      result.textContent = 'Background pressed Add star. Your mouse stayed put.';
      break;
    case 'review':
      result.textContent = 'Waiting for you. This example can only make a practice receipt.';
      document.querySelector('#decline').focus({preventScroll:true});
      break;
    case 'accept':
      result.textContent = 'Practice receipt #' + (++receipts) + ' for ' + count.textContent + '. No message was sent.';
      send.focus({preventScroll:true});
      break;
    case 'decline':
      result.textContent = 'You declined. No receipt was made.';
      send.focus({preventScroll:true});
      break;
    case 'reset':
      stars = receipts = 0;
      result.textContent = 'Reset. Pick a command to begin.';
      break;
  }
  count.textContent = stars + (stars === 1 ? ' star' : ' stars');
}
for (const item of choices) item.addEventListener('click', () => practice(item.dataset.request));
for (const id of ['accept', 'decline', 'reset']) {
  document.getElementById(id).addEventListener('click', () => practice(id));
}
