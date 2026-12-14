const path = require("node:path");
const fs = require("node:fs");
const crypto = require("node:crypto");
const { build } = require("esbuild");
const bench = path.resolve(__dirname, "../../..");
const { update_assets_json } = require(path.join(bench, "apps/frappe/esbuild/assets_json"));

async function build_filings() {
	const root = path.resolve(__dirname, "..");
	const output = "erpnext_thailand_localization/public/dist/island/vat_filings.js";
	await build({
		entryPoints: [
			path.join(root, "erpnext_thailand_localization/public/js/filings/filings.js"),
		],
		outfile: path.join(root, output),
		bundle: true,
		format: "esm",
		minify: true,
		metafile: false,
		define: { "process.env.NODE_ENV": '"production"' },
	});
	const hash = crypto
		.createHash("sha256")
		.update(fs.readFileSync(path.join(root, output)))
		.digest("hex")
		.slice(0, 12);
	const filename = `vat_filings.${hash}.js`;
	fs.renameSync(path.join(root, output), path.join(root, path.dirname(output), filename));
	await update_assets_json(path.join(bench, "sites/assets/assets.json"), (assets) => ({
		...assets,
		"erpnext_thailand_localization.vat_filings.island.js": `/assets/erpnext_thailand_localization/dist/island/${filename}`,
	}));
}

build_filings().catch((error) => {
	console.error(error);
	process.exitCode = 1;
});
