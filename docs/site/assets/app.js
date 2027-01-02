'use strict';

const $ = selector => document.querySelector(selector);
const en = document.documentElement.lang === 'en';
const nav = $('#navigation');
const menu = $('.menu');
function toggleNav(open) {
  menu.setAttribute('aria-expanded', String(open));
  nav.classList.toggle('show', open);
}
menu.addEventListener('click', () => toggleNav(!nav.classList.contains('show')));
document.addEventListener('click', event => {
  if (!menu.contains(event.target)) toggleNav(false);
});
document.addEventListener('keydown', event => {
  if (event.key === 'Escape' && nav.classList.contains('show')) {
    toggleNav(false);
    menu.focus();
  }
});

const tasks = [...document.querySelectorAll('[data-task]')];
function switchTask(task) {
  const list = document.getElementById(task);
  const preview = $('.preview img');
  preview.src = list.dataset.image;
  preview.height = Number(list.dataset.height);
  preview.alt = list.dataset.alt;
  $('[data-large]').href = list.dataset.image;
  for (const button of tasks) {
    const visible = task === button.dataset.task;
    document.getElementById(button.dataset.task).hidden = !visible;
    button.setAttribute('aria-pressed', String(visible));
  }
}
for (const button of tasks) {
  button.addEventListener('click', () => switchTask(button.dataset.task));
}
switchTask('pack');
document.documentElement.classList.add('interactive');

const demo = $('#demo');
const video = $('video');
const checksum = $('#checksum');
for (const link of document.querySelectorAll('[data-demo],[data-check]')) {
  link.addEventListener('click', event => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const modal = link.hasAttribute('data-demo') ? demo : checksum;
    if (!modal.showModal) return;
    event.preventDefault();
    modal.showModal();
    if (modal === demo) video.play().catch(() => {});
  });
}
for (const modal of [demo, checksum]) {
  modal.querySelector('[data-close]').addEventListener('click', () => modal.close());
  modal.addEventListener('click', event => {
    if (event.target !== modal) return;
    const r = modal.getBoundingClientRect();
    if (event.clientX < r.left || event.clientX > r.right ||
        event.clientY < r.top || event.clientY > r.bottom) modal.close();
  });
}
demo.addEventListener('close', () => { video.pause(); video.currentTime = 0; });
const statusText = checksum.querySelector('[role=status]');
checksum.addEventListener('close', () => { statusText.textContent = ''; });
$('[data-copy]').addEventListener('click', async () => {
  const code = $('.hash code');
  try {
    await navigator.clipboard.writeText(code.textContent);
    statusText.textContent = en ? 'SHA-256 copied' : '已复制 SHA-256';
  } catch {
    const range = document.createRange();
    range.selectNodeContents(code);
    getSelection().removeAllRanges();
    getSelection().addRange(range);
    statusText.textContent = en ? 'Select Copy or use Ctrl+C.' : '请选择复制或按 Ctrl+C。';
  }
});
