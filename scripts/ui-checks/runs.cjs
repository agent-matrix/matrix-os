// Governed runs page against a real pilot stack (scripts/pilot_stack.py) and a dashboard started with its pilot.env.
// node scripts/ui-checks/runs.cjs http://127.0.0.1:7861 <operator token> [screenshot folder]
const {chromium} = require('playwright');
(async () => {
  const [,, base, token, shots] = process.argv, b = await chromium.launch(); let bad = 0;
  const check = (ok, what) => { console.log((ok ? 'ok   ' : 'CHECK ') + what); if (!ok) bad++; };
  for (const [name, size] of [['desktop', {width: 1280, height: 860}], ['phone', {width: 390, height: 844}]]) {
    const p = await b.newPage({viewport: size, deviceScaleFactor: 2}), errors = [];
    p.on('pageerror', e => errors.push(e.message)); p.on('dialog', d => d.accept());
    await p.goto(base + '/#runs');
    if (await p.locator('#toggleToken').count() && !(await p.locator('#token').isVisible())) await p.getByRole('button', {name: /token/i}).first().click();
    await p.fill('#token', token); await p.keyboard.press('Enter');
    await p.getByRole('button', {name: 'Approve and run'}).waitFor({timeout: 10000});
    const before = await p.getByText(/^run_[0-9a-f]{8}$/).count();
    await p.getByRole('button', {name: 'Approve and run'}).click();
    await p.waitForFunction(n => [...document.querySelectorAll('b')].filter(e => /^run_[0-9a-f]{8}$/.test(e.textContent)).length > n, before, {timeout: 45000});
    check(await p.locator('.tag.ok', {hasText: 'Passed'}).count() > 0, name + ': the approved run passed');
    if (shots) await p.screenshot({path: `${shots}/runs-${name}.png`});
    await p.getByRole('button', {name: 'Accept', exact: true}).first().click();
    await p.getByText(/^Accepted by /).first().waitFor({timeout: 10000});
    check(true, name + ': the evidence was accepted');
    const approve = p.getByRole('button', {name: 'Approve patch'});
    if (await approve.count()) { if (shots) await p.screenshot({path: `${shots}/repair-${name}.png`, fullPage: true}); await approve.first().click(); await p.locator('.tag', {hasText: /^Approved$/}).first().waitFor({timeout: 10000}); check(true, name + ': the repair was approved'); }
    check(await p.evaluate(() => document.documentElement.scrollWidth <= innerWidth), name + ': no sideways scrolling');
    check(errors.length === 0, name + ': no page errors ' + errors.join('; '));
    await p.close();
  }
  await b.close(); process.exit(bad ? 1 : 0);
})().catch(e => { console.log('CRASH ' + e.message); process.exit(1); });
