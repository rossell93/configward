'use strict';
const fs = require('node:fs');
const path = require('node:path');
const extension = path.resolve(__dirname, '..');
const root = path.dirname(extension);
fs.copyFileSync(path.join(root, 'docs', 'checker.js'), path.join(extension, 'checker.cjs'));
fs.copyFileSync(path.join(root, 'LICENSE'), path.join(extension, 'LICENSE'));
