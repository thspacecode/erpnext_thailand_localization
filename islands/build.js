import { buildIslands } from "@framework/ui/vite/island";

await buildIslands({
	app: "erpnext_thailand_localization",
	root: import.meta.dirname,
	entries: {
		"erpnext_thailand_localization.vat_filings": "src/vat_filings/index.js",
	},
	production: process.argv.includes("--production"),
	watch: process.argv.includes("--watch"),
});
