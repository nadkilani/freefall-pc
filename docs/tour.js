// Video modal (with reel / raw Windows recording switcher) + local interactive practice sandbox.
// Never requests microphone or screen access.
const movie = document.querySelector('#film');
if (movie) {
  const video = movie.querySelector('video');
  const track = video.querySelector('track');
  const note = document.querySelector('#video-note');
  const tabs = movie.querySelectorAll('[data-clip]');
  const clips = {
    reel: {
      src: 'assets/jump-master-demo.mp4',
      vtt: 'assets/jump-master-demo.vtt',
      note: 'Jump Master v0.5.13 Flight Deck overview: Live voice, floating companion bar, and parallel Desks.'
    },
    raw: {
      src: 'assets/voice-office.mp4',
      vtt: 'assets/voice-office.vtt',
      note: 'Unedited Windows recording (v0.5.6): four spoken commands running live in Excel and Word with original timings.'
    }
  };

  function selectClip(key, autoplay) {
    const clip = clips[key] || clips.reel;
    video.pause();
    video.src = clip.src;
    if (track) track.src = clip.vtt;
    if (note) note.textContent = clip.note;
    for (const tab of tabs) tab.setAttribute('aria-selected', tab.dataset.clip === key);
    if (autoplay) video.play().catch(() => {});
  }

  for (const trigger of document.querySelectorAll('[data-open-clip]')) {
    trigger.addEventListener('click', event => {
      if (!movie.showModal || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
      event.preventDefault();
      selectClip(trigger.dataset.openClip, true);
      movie.showModal();
    });
  }
  for (const tab of tabs) {
    tab.addEventListener('click', () => selectClip(tab.dataset.clip, true));
  }
  movie.addEventListener('close', () => video.pause());
  movie.addEventListener('click', e => {
    if (e.target === movie) {
      const box = movie.getBoundingClientRect();
      if (e.clientX < box.left || e.clientX > box.right || e.clientY < box.top || e.clientY > box.bottom) movie.close();
    }
  });
}

const panel = document.querySelector('.practice');
if (panel) {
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
        result.textContent = 'Guide highlights Add star on screen without clicking it.';
        break;
      case 'press':
        stars++;
        result.textContent = 'Background clicked Add star directly. Your mouse never moved.';
        break;
      case 'review':
        result.textContent = 'Paused for approval before a sensitive action. Choose Allow once or Decline.';
        document.querySelector('#decline').focus({ preventScroll: true });
        break;
      case 'accept':
        result.textContent = 'Approved once — practice receipt #' + (++receipts) + ' created for ' + count.textContent + '.';
        send.focus({ preventScroll: true });
        break;
      case 'decline':
        result.textContent = 'Declined — no action ran.';
        send.focus({ preventScroll: true });
        break;
      case 'reset':
        stars = receipts = 0;
        result.textContent = 'Reset. Pick a mode to see how Jump Master acts.';
        break;
    }
    count.textContent = stars + (stars === 1 ? ' star' : ' stars');
  }
  for (const item of choices) item.addEventListener('click', () => practice(item.dataset.request));
  for (const id of ['accept', 'decline', 'reset']) {
    const el = document.getElementById(id);
    if (el) el.addEventListener('click', () => practice(id));
  }
}
