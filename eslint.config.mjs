import html from 'eslint-plugin-html';
import globals from 'globals';
import tsParser from '@typescript-eslint/parser';
import reactHooks from 'eslint-plugin-react-hooks';

const browserRules = {
  'no-undef': 'error',
  'no-const-assign': 'error',
  'no-dupe-keys': 'error',
  'no-unreachable': 'error',
};

export default [
  { ignores: ['assets/vendor/piano-worklet.js'] },
  { files: ['assets/js/piano-processor.mjs'], languageOptions: { sourceType:'module', globals: {AudioWorkletProcessor:'readonly',registerProcessor:'readonly',sampleRate:'readonly',currentTime:'readonly'} }, rules:browserRules },
  {
    files: ['index.html', 'assets/**/*.js'],
    plugins: { html },
    languageOptions: { sourceType: 'script', globals: { ...globals.browser, ScoreLayoutEngine: 'readonly' } },
    rules: browserRules,
  },
  {
    files: ['frontend/src/**/*.{js,jsx,ts,tsx}', 'desktop/src/**/*.{js,jsx,ts,tsx}'],
    languageOptions: { parser: tsParser, globals: globals.browser, parserOptions: { ecmaFeatures: { jsx: true } } },
    plugins: { 'react-hooks': reactHooks },
    rules: {
      'no-const-assign': 'error',
      'no-unreachable': 'error',
      'react-hooks/rules-of-hooks': 'error',
    },
  },
];
