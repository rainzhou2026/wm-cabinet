const lb = document.getElementById('lb');
const img = document.getElementById('lb-img');
document.querySelectorAll('.shot img').forEach(el => {
  el.addEventListener('click', () => {
    img.src = el.src;
    lb.classList.add('open');
  });
});
lb.addEventListener('click', () => lb.classList.remove('open'));
document.addEventListener('keydown', e => {
  if (e.key === 'Escape') lb.classList.remove('open');
});
