'use strict';

const fs = require('fs');

const MARKER = '<!-- ha-tokyo-gas-coverage-comment -->';

function pct(hit, total) {
  return total > 0 ? `${((hit / total) * 100).toFixed(2)}%` : 'N/A';
}

function readPythonCoverage(filePath) {
  if (!fs.existsSync(filePath)) {
    return 'N/A';
  }
  const xml = fs.readFileSync(filePath, 'utf8');
  const covMatch = xml.match(/lines-covered="(\d+)"/);
  const validMatch = xml.match(/lines-valid="(\d+)"/);
  if (!covMatch || !validMatch) {
    return 'N/A';
  }
  const hit = Number(covMatch[1]);
  const total = Number(validMatch[1]);
  return `${pct(hit, total)} (${hit}/${total} lines)`;
}

function readLcovCoverage(filePath) {
  if (!fs.existsSync(filePath)) {
    return { lines: 'N/A', branches: 'N/A', functions: 'N/A' };
  }
  const lcov = fs.readFileSync(filePath, 'utf8');
  const sum = (key) => lcov
    .split('\n')
    .filter((line) => line.startsWith(`${key}:`))
    .reduce((acc, line) => acc + Number(line.slice(key.length + 1)), 0);
  const lh = sum('LH');
  const lf = sum('LF');
  const brh = sum('BRH');
  const brf = sum('BRF');
  const fnh = sum('FNH');
  const fnf = sum('FNF');
  return {
    lines: `${pct(lh, lf)} (${lh}/${lf})`,
    branches: `${pct(brh, brf)} (${brh}/${brf})`,
    functions: `${pct(fnh, fnf)} (${fnh}/${fnf})`,
  };
}

function readPythonTests(filePath) {
  if (!fs.existsSync(filePath)) {
    return 'N/A';
  }
  const xml = fs.readFileSync(filePath, 'utf8');
  const suiteMatch = xml.match(/<testsuite\b[^>]*>/);
  if (!suiteMatch) {
    return 'N/A';
  }
  const attr = (name) => {
    const match = suiteMatch[0].match(new RegExp(`\\b${name}="(\\d+)"`));
    return match ? Number(match[1]) : 0;
  };
  const total = attr('tests');
  const skipped = attr('skipped');
  const failed = attr('failures') + attr('errors');
  const passed = Math.max(0, total - skipped - failed);
  const cases = xml.match(/<testcase\b[^>]*>[\s\S]*?<\/testcase>|<testcase\b[^>]*\/>/g) || [];
  const haCases = cases.filter((entry) => entry.includes('test_integration_ha') && !entry.includes('test_packaging_'));
  const haPassed = haCases.filter((entry) => !/<(skipped|failure|error)\b/.test(entry)).length;
  const parts = [`${passed} passed`];
  if (failed > 0) parts.push(`${failed} failed`);
  if (skipped > 0) parts.push(`${skipped} skipped`);
  const summary = parts.join(', ');
  return haCases.length > 0 ? `${summary} (${haPassed}/${haCases.length} real-HA)` : summary;
}

module.exports = async ({ github, context, pythonResult, addonResult }) => {
  const { data: prs } = await github.rest.repos.listPullRequestsAssociatedWithCommit({
    owner: context.repo.owner,
    repo: context.repo.repo,
    commit_sha: context.sha,
  });
  const openPr = prs.find((pr) => pr.state === 'open');
  if (!openPr) {
    console.log(`No open PR associated with ${context.sha}; skipping comment.`);
    return;
  }

  const pyLines = readPythonCoverage('artifacts/python-coverage/coverage.xml');
  const pyTests = readPythonTests('artifacts/python-coverage/pytest-junit.xml');
  const ts = readLcovCoverage('artifacts/addon-coverage/lcov.info');
  const runUrl = `${context.serverUrl}/${context.repo.owner}/${context.repo.repo}/actions/runs/${context.runId}`;
  const shortSha = context.sha.slice(0, 7);

  const body = [
    MARKER,
    `### Test Coverage (\`${shortSha}\`)`,
    '',
    '| Stack | Status | Tests | Lines | Branches | Functions | Gate |',
    '| --- | --- | --- | --- | --- | --- | --- |',
    `| **Python (\`custom_components/tokyo_gas/\`)** | \`${pythonResult}\` | ${pyTests} | ${pyLines} | — | — | 80% |`,
    `| **Add-on (\`addon/\`)** | \`${addonResult}\` | — | ${ts.lines} | ${ts.branches} | ${ts.functions} | 80% |`,
    '',
    `[GitHub Actions run](${runUrl})`,
  ].join('\n');

  const comments = await github.paginate(github.rest.issues.listComments, {
    owner: context.repo.owner,
    repo: context.repo.repo,
    issue_number: openPr.number,
  });
  const existing = comments.find((comment) => comment.body && comment.body.includes(MARKER));
  if (existing) {
    await github.rest.issues.updateComment({
      owner: context.repo.owner,
      repo: context.repo.repo,
      comment_id: existing.id,
      body,
    });
  } else {
    await github.rest.issues.createComment({
      owner: context.repo.owner,
      repo: context.repo.repo,
      issue_number: openPr.number,
      body,
    });
  }
};
