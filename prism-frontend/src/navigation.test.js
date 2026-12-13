import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

const source = (path) => readFileSync(new URL(path, import.meta.url), 'utf8');

test('a signed-in borrower can log out from the consent and upload pages', () => {
  for (const page of ['./pages/ConsentPage.jsx', './pages/UploadPage.jsx', './pages/ResultsPage.jsx']) {
    assert.match(source(page), /<Nav [^\n]*onLogout=/, page);
  }
});

test('the nav bar shows Logout whenever a page passes onLogout', () => {
  assert.match(source('./components/Nav.jsx'), /\{onLogout && \(/);
});
