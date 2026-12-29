#!/usr/bin/env node
/**
 * Ratchet gate for frontend specs that assert (almost) nothing (#5682).
 *
 * The Python side has had scripts/check_weak_assertions.py since #5154; the frontend had no
 * equivalent and no linter, so weak specs regrew unchecked. Two defects, one baseline each:
 *
 *   zero    a test body with no assertion at all: no expect(...) / expect.<x>, no assert*(…),
 *           and no @ts-expect-error (a type-level spec's assertion is that tsc rejects the line),
 *           no call to a helper whose name starts with check, verify, expect or assert.
 *   weak    a test whose EVERY assertion is a presence check that passes for almost any value:
 *           toBeDefined, toBeTruthy, not.toBeNull, not.toBeUndefined. (A test that also asserts
 *           something specific is fine.)
 *   conditional  a test with an assertion inside an `if` that has no `else` (#6659): when the
 *           condition is false the behaviour the test is named for is never checked, and the
 *           other two rules still see an expect() and pass it. Query with getBy* and assert
 *           unconditionally instead.
 *
 * Offenders are listed as `path::test title`, never as a count, so strengthening one test and
 * weakening another cannot net out. The baseline may shrink, never grow.
 *
 * Usage:
 *   node scripts/check-weak-tests.mjs            verify
 *   node scripts/check-weak-tests.mjs --update   rewrite the baseline (only ever to shrink it)
 *   node scripts/check-weak-tests.mjs --list     print every current offender
 */

import { readFileSync, readdirSync, statSync, writeFileSync } from 'node:fs';
import { dirname, join, relative } from 'node:path';
import { fileURLToPath } from 'node:url';
import { parse } from '@babel/parser';

const ROOT = join(dirname(fileURLToPath(import.meta.url)), '..');
const SRC = join(ROOT, 'src');
const BASELINE_PATH = join(ROOT, 'weak-tests-baseline.json');

const WEAK_MATCHERS = new Set(['toBeDefined', 'toBeTruthy']);
const WEAK_NEGATED_MATCHERS = new Set(['toBeNull', 'toBeUndefined']);
const TEST_CALLEES = new Set(['it', 'test']);
const ASSERTING_HELPER = /^(assert|check|verify|expect)/i;

function* testFiles(dir) {
  for (const name of readdirSync(dir)) {
    const path = join(dir, name);
    if (statSync(path).isDirectory()) {
      if (name !== 'node_modules') yield* testFiles(path);
    } else if (/\.(test|spec)\.tsx?$/.test(name)) {
      yield path;
    }
  }
}

// Get source text from node positions.
function sourceText(source, node) {
  return source.slice(node.start, node.end);
}

function isCallExpression(node) {
  return node.type === 'CallExpression';
}

function isTaggedTemplateExpression(node) {
  return node.type === 'TaggedTemplateExpression';
}

function isPropertyAccessExpression(node) {
  return node.type === 'MemberExpression' && !node.computed;
}

function isIdentifier(node) {
  return node.type === 'Identifier';
}

function isStringLiteralLike(node) {
  return node.type === 'StringLiteral';
}

function isTemplateExpression(node) {
  return node.type === 'TemplateLiteral';
}

function isArrowFunction(node) {
  return node.type === 'ArrowFunctionExpression';
}

function isFunctionExpression(node) {
  return node.type === 'FunctionExpression';
}

function isIfStatement(node) {
  return node.type === 'IfStatement';
}

function isFunctionLike(node) {
  return (
    node.type === 'FunctionDeclaration' ||
    node.type === 'FunctionExpression' ||
    node.type === 'ArrowFunctionExpression'
  );
}

/** Visit every direct child AST node of `node`. */
function forEachChild(node, visit) {
  for (const key of Object.keys(node)) {
    if (
      key === 'start' ||
      key === 'end' ||
      key === 'loc' ||
      key === 'leadingComments' ||
      key === 'trailingComments' ||
      key === 'innerComments'
    ) {
      continue;
    }
    const value = node[key];
    if (Array.isArray(value)) {
      for (const item of value) {
        if (item && typeof item.type === 'string') visit(item);
      }
    } else if (value && typeof value.type === 'string') {
      visit(value);
    }
  }
}

/** Vitest test calls, including table-driven and tagged-template .each forms. */
function asTestCall(node, source) {
  if (!isCallExpression(node)) return null;
  let callee = node.callee;
  if (isCallExpression(callee) || isTaggedTemplateExpression(callee)) {
    const each = isCallExpression(callee) ? callee.callee : callee.tag;
    if (!isPropertyAccessExpression(each) || each.property.name !== 'each') return null;
    callee = each.object;
  }
  while (isPropertyAccessExpression(callee)) {
    if (!['skip', 'only', 'concurrent'].includes(callee.property.name)) return null;
    callee = callee.object;
  }
  if (!isIdentifier(callee) || !TEST_CALLEES.has(callee.name)) return null;
  const [title, body] = node.arguments;
  if (!title || !(isStringLiteralLike(title) || isTemplateExpression(title))) return null;
  if (!body || !(isArrowFunction(body) || isFunctionExpression(body))) return null;
  return { title: sourceText(source, title).slice(1, -1), body };
}

/** The matcher chain of an `expect(...)` call: [`not`, `toBeNull`] for expect(x).not.toBeNull(). */
function matcherChain(call, source) {
  const chain = [];
  let node = call.callee;
  while (isPropertyAccessExpression(node)) {
    chain.unshift(node.property.name);
    node = node.object;
  }
  return isCallExpression(node) && sourceText(source, node.callee) === 'expect'
    ? chain
    : null;
}

function classify(body, source) {
  let assertions = 0;
  let strong = 0;
  let conditional = false;
  // Depth of `if` statements without an `else` enclosing the current node.
  let unguardedIfDepth = 0;
  const visit = (node) => {
    if (isIfStatement(node) && !node.alternate) {
      visit(node.test);
      unguardedIfDepth += 1;
      visit(node.consequent);
      unguardedIfDepth -= 1;
      return;
    }
    if (isFunctionLike(node) && node !== body) {
      // A nested callback (waitFor, act, a helper) starts its own control flow.
      const saved = unguardedIfDepth;
      unguardedIfDepth = 0;
      forEachChild(node, (child) => visit(child));
      unguardedIfDepth = saved;
      return;
    }
    if (isCallExpression(node)) {
      const chain = matcherChain(node, source);
      if (chain) {
        assertions += 1;
        if (unguardedIfDepth > 0) conditional = true;
        const negated = chain[0] === 'not';
        const matcher = chain[chain.length - 1];
        const weak = negated ? WEAK_NEGATED_MATCHERS.has(matcher) : WEAK_MATCHERS.has(matcher);
        if (!weak) strong += 1;
      } else if (sourceText(source, node.callee) === 'expect') {
        // the inner expect(x) of a matcher chain; the chain itself is counted above
      } else {
        const calleeText = sourceText(source, node.callee);
        const lastSegment = calleeText.split('.').pop() ?? '';
        if (/^expect\./.test(calleeText) || ASSERTING_HELPER.test(lastSegment)) {
          assertions += 1;
          strong += 1;
        }
      }
    }
    forEachChild(node, (child) => visit(child));
  };
  visit(body.body);
  if (assertions === 0 && sourceText(source, body).includes('@ts-expect-error')) return null;
  if (assertions === 0) return 'zero';
  if (strong === 0) return 'weak';
  return conditional ? 'conditional' : null;
}

export function scan(srcDir = SRC, base = ROOT) {
  const offenders = { zero: [], weak: [], conditional: [] };
  for (const file of testFiles(srcDir)) {
    const source = readFileSync(file, 'utf8');
    const ast = parse(source, {
      sourceType: 'module',
      plugins: ['typescript', 'jsx'],
    });
    const rel = relative(base, file);
    const visit = (node) => {
      const test = asTestCall(node, source);
      if (test) {
        const kind = classify(test.body, source);
        if (kind) offenders[kind].push(`${rel}::${test.title}`);
      }
      forEachChild(node, (child) => visit(child));
    };
    visit(ast);
  }
  for (const key of Object.keys(offenders)) offenders[key].sort();
  return offenders;
}

function main() {
  const mode = process.argv[2];
  const current = scan();
  if (mode === '--list') {
    for (const [kind, ids] of Object.entries(current)) ids.forEach((id) => console.log(`${kind}\t${id}`));
    return 0;
  }
  if (mode === '--update') {
    writeFileSync(BASELINE_PATH, `${JSON.stringify(current, null, 2)}\n`);
    console.log(
      `Baseline updated: ${current.zero.length} zero-assertion, ${current.weak.length} weak-only, ` +
        `${current.conditional.length} conditional.`,
    );
    return 0;
  }
  const baseline = JSON.parse(readFileSync(BASELINE_PATH, 'utf8'));
  let failed = false;
  for (const kind of Object.keys(current)) {
    const allowed = new Set(baseline[kind] ?? []);
    const fresh = current[kind].filter((id) => !allowed.has(id));
    const fixed = (baseline[kind] ?? []).filter((id) => !current[kind].includes(id));
    if (fresh.length) {
      failed = true;
      const label = { zero: 'zero-assertion', weak: 'weak-only', conditional: 'conditional-assertion' }[kind];
      console.error(`✖ ${fresh.length} new ${label} test(s):`);
      fresh.forEach((id) => console.error(`    ${id}`));
    }
    if (fixed.length) {
      console.log(`+ ${fixed.length} ${kind} test(s) now fixed or removed; shrink the baseline: pnpm run test:weak:update`);
    }
  }
  if (failed) {
    console.error('A test must assert something specific. Strengthen it; the baseline may only shrink.');
    return 1;
  }
  console.log(
    `OK: no new weak tests (baseline: ${baseline.zero.length} zero, ${baseline.weak.length} weak-only, ` +
      `${(baseline.conditional ?? []).length} conditional).`,
  );
  return 0;
}

if (process.argv[1] === fileURLToPath(import.meta.url)) process.exit(main());
