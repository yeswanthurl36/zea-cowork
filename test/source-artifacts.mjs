import assert from 'node:assert/strict';
import { extractSourceArtifacts, safeArtifactPath } from '../src/lib/utils/sourceArtifacts.ts';

const fence = String.fromCharCode(96).repeat(3);
const block = (language, code) => [fence + language, code, fence].join('\n');
const files = extractSourceArtifacts([
	block('tsx filename=app/page.tsx', 'export default function Page() {}'),
	block('python', 'print("hello")'),
	block('rust', 'fn main() {}'),
	block('json filename=package.json', '{}'),
	block('unknown-language', 'example'),
	block('bash filename=../escape.sh', 'echo ok'),
	fence + 'java\nunfinished'
].join('\n\n'));
assert.deepEqual(files.map(f => f.filename), ['app/page.tsx', 'source-2.py', 'source-3.rs', 'package.json', 'source-5.txt', 'source-6.sh']);
assert.equal(files[0].content, 'export default function Page() {}');
assert.equal(safeArtifactPath('app/[id]/page.tsx'), 'app/[id]/page.tsx');
assert.equal(safeArtifactPath('C:/file'), undefined);
assert.equal(safeArtifactPath('../file'), undefined);
assert.equal(safeArtifactPath('NUL.txt'), undefined);
const raw = "'use client';\nimport { useState } from 'react';\nexport default function Cart() { return <div>Cart</div>; }";
assert.equal(extractSourceArtifacts(raw)[0].language, 'tsx');
assert.equal(extractSourceArtifacts(raw)[0].content, raw);
assert.equal(extractSourceArtifacts('Here is a React component example.').length, 0);
console.log('Source artifact tests passed');
