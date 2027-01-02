// Use a local Playwright install when available, or the documented npm global install.
const { execFileSync } = require("node:child_process");
const { join } = require("node:path");
let modulePath;
try {
  modulePath = require.resolve("playwright");
} catch {
  modulePath = join(execFileSync("npm", ["root", "-g"], {encoding:"utf8"}).trim(), "playwright");
}
const { chromium, devices } = require(modulePath);
exports.devices = devices;
exports.launch = () => chromium.launch({executablePath: process.env.CHROMIUM_PATH || undefined});
exports.previewPage = async (browser, origin, options) => {
  const context = await browser.newContext({...options, serviceWorkers: "block"});
  await context.route("**/*", route =>
    new URL(route.request().url()).origin === origin ? route.continue() : route.abort()
  );
  return context.newPage();
};
