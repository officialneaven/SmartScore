import assert from 'node:assert/strict';
import test from 'node:test';
import { ESLint } from 'eslint';

const eslint = new ESLint();

test('inline workstation scripts reject undeclared drag and render variables', async () => {
  const [result] = await eslint.lintText(
    '<html><script>function render(){ page.querySelectorAll("span"); return scale; }</script></html>',
    { filePath: 'index.html' },
  );
  assert.equal(result.errorCount, 2);
  assert.ok(result.messages.every(message => message.ruleId === 'no-undef'));
});

test('declared layout engine is accepted by inline script lint', async () => {
  const [result] = await eslint.lintText(
    '<html><script>function render(){ return ScoreLayoutEngine.SYSTEM_TOP; }</script></html>',
    { filePath: 'index.html' },
  );
  assert.equal(result.errorCount, 0);
});

test('React hooks cannot run conditionally', async () => {
  const [result] = await eslint.lintText(
    'import {useState} from "react"; function Editor({open}:{open:boolean}){if(open){useState(0)}return null}',
    { filePath: 'frontend/src/lint-probe.tsx' },
  );
  assert.ok(result.messages.some(message => message.ruleId === 'react-hooks/rules-of-hooks'));
});
