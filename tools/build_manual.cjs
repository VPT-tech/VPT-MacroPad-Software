// Збирає інструкцію користувача двома мовами: docs/manual/manual.html -> assets/manual.pdf (українська)
// і docs/manual/manual_en.html -> assets/manual_en.pdf (англійська).
//
// Два проходи через Chromium (Playwright):
//   1) PDF з невидимими позначками @@id@@ на початку кожного розділу — за ними (pdftotext)
//      визначаються сторінки розділів;
//   2) остаточний PDF: номери сторінок у змісті, закладки (outline), нумерація внизу сторінок.
// Якщо pdftotext (poppler) немає — зміст буде без номерів сторінок, посилання працюють.
//
// Запуск з кореня репозиторію:   node tools/build_manual.cjs
const { chromium } = require('playwright');
const { execFileSync } = require('node:child_process');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');

const ROOT = path.resolve(__dirname, '..');
const MANUALS = [
  { src: 'manual.html', out: 'manual.pdf', title: 'Інструкція користувача' },
  { src: 'manual_en.html', out: 'manual_en.pdf', title: 'User manual' },
];

const footer = (title) => `
  <div style="width:100%; font-family: 'Liberation Sans', Arial, sans-serif; font-size:7.5pt; color:#8a949e;
              padding: 0 15mm; display:flex; justify-content:space-between;">
    <span>VPT | Pad · ${title}</span>
    <span><span class="pageNumber"></span> / <span class="totalPages"></span></span>
  </div>`;

const pdfOptions = (file, title) => ({
  path: file,
  format: 'A4',
  printBackground: true,
  preferCSSPageSize: true,
  displayHeaderFooter: true,
  headerTemplate: '<span></span>',
  footerTemplate: footer(title),
  outline: true,
  tagged: true,
});

function sectionPages(pdfFile) {
  try {
    const count = Number(/Pages:\s+(\d+)/.exec(execFileSync('pdfinfo', [pdfFile], { encoding: 'utf8' }))[1]);
    const pages = {};
    for (let i = 1; i <= count; i++) {
      const text = execFileSync('pdftotext', ['-f', String(i), '-l', String(i), '-enc', 'UTF-8', pdfFile, '-'],
        { encoding: 'utf8' });
      for (const m of text.matchAll(/@@([\w-]+)@@/g)) {
        if (!(m[1] in pages)) pages[m[1]] = i;
      }
    }
    return pages;
  } catch (e) {
    console.warn('pdftotext/pdfinfo недоступні — зміст буде без номерів сторінок:', e.message);
    return {};
  }
}

async function build(browser, { src, out, title }) {
  const OUT = path.join(ROOT, 'assets', out);
  const page = await browser.newPage();
  await page.goto('file://' + path.join(ROOT, 'docs', 'manual', src));
  await page.evaluate(() => document.fonts.ready);
  await page.waitForFunction(() => [...document.images].every((i) => i.complete && i.naturalWidth > 0));

  const tmp = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'vpt-manual-')), 'pass1.pdf');
  await page.pdf(pdfOptions(tmp, title));
  const pages = sectionPages(tmp);

  const missing = await page.evaluate((pages) => {
    const miss = [];
    for (const el of document.querySelectorAll('.toc .pg')) {
      const id = el.dataset.for;
      if (pages[id]) el.textContent = String(pages[id]);
      else miss.push(id);
    }
    document.body.classList.add('final');
    return miss;
  }, pages);
  if (Object.keys(pages).length && missing.length) console.warn('не знайдено сторінок для:', missing.join(', '));

  await page.pdf(pdfOptions(OUT, title));
  const size = fs.statSync(OUT).size;
  console.log(`${path.relative(ROOT, OUT)}: ${(size / 1024 / 1024).toFixed(1)} МБ, розділів з номерами: ${Object.keys(pages).length}`);
}

(async () => {
  const browser = await chromium.launch();
  try {
    await Promise.all(MANUALS.map((m) => build(browser, m)));
  } finally {
    await browser.close();
  }
})();
