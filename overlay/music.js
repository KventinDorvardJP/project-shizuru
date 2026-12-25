const card = document.querySelector('aside');
const art = document.querySelector('#art');
const labels = document.querySelector('#labels');
const title = document.querySelector('#title');
const album = document.querySelector('#album');
const marker = document.querySelector('#marker').getContext('2d');
let pending, decodeTimer;

function draw() {
  if (!pending || !pending.ready || innerWidth !== pending.width || innerHeight !== pending.height) return;
  const { token, music, image } = pending;
  pending = null;
  art.hidden = !image;
  if (image) {
    art.width = art.height = artSize();
    const context = art.getContext('2d');
    context.imageSmoothingQuality = 'high';
    const side = Math.min(image.width, image.height);
    context.drawImage(image, (image.width - side) / 2, (image.height - side) / 2, side, side, 0, 0, art.width, art.height);
    image.close();
  }
  title.textContent = music.title;
  album.textContent = music.album || '';
  title.style.fontSize = album.style.fontSize = '';
  card.hidden = false;
  // Keep both labels readable. Shrink only on overflow and retain the
  // two-line ellipsis for exceptionally long unbreakable labels.
  for (const element of [title, album]) {
    const minimum = (element === title ? 18 : 14) - (innerWidth === 400 ? 2 : 0);
    const size = parseFloat(getComputedStyle(element).fontSize);
    for (let n = size; n > minimum &&
      (element.scrollHeight > element.clientHeight + 1 || labels.offsetHeight > artSize()); n--) {
      element.style.fontSize = (n - 1) + 'px';
    }
  }
  marker.fillStyle = '#' + token.toString(16).padStart(6, '0');
  marker.fillRect(0, 0, 1, 1);
}

function artSize() { return innerWidth === 400 ? 92 : 108; }

window.addEventListener('resize', draw);
window.shizuru.onScene(async scene => {
  clearTimeout(decodeTimer);
  pending?.image?.close();
  pending = scene;
  card.hidden = true;
  marker.clearRect(0, 0, 1, 1);
  if (!scene) return;
  function ready() {
    if (pending !== scene || scene.ready) return;
    clearTimeout(decodeTimer);
    scene.ready = true;
    draw();
  }
  const remaining = scene.music.artUntil - Date.now();
  if (scene.music.art && remaining > 0) {
    // Storage and decode share one budget. Never let a stalled decoder
    // withhold the labels or replace text already submitted for this token.
    decodeTimer = setTimeout(ready, remaining);
    try {
      const image = await createImageBitmap(new Blob([scene.music.art]));
      if (pending !== scene || scene.ready || Date.now() >= scene.music.artUntil) image.close();
      else scene.image = image;
    } catch { /* Corrupt image. The verified labels remain useful. */ }
  }
  ready();
});
