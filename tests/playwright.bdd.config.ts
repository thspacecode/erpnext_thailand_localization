import { defineConfig } from "@playwright/test";
import { defineBddConfig } from "playwright-bdd";
import uiConfig from "./ui/playwright.config";

const testDir = defineBddConfig({
	features: "business_scenarios/features/**/*.feature",
	steps: ["business_scenarios/fixtures.ts", "business_scenarios/steps/**/*.steps.ts"],
	outputDir: ".features-gen",
	tags: process.env.BDD_TAGS || "not @manual",
});

export default defineConfig({
	...uiConfig,
	testDir,
	testIgnore: [],
	outputDir: "ui/test-results",
	reporter: [["list"], ["html", { outputFolder: "ui/playwright-report", open: "never" }]],
	fullyParallel: false,
	workers: 1,
	retries: 0,
	projects: [
		{
			name: "setup",
			testDir: "ui",
			testMatch: /auth\.setup\.ts/,
		},
		{
			name: "bdd-chromium",
			use: uiConfig.projects?.find((project) => project.name === "chromium")?.use,
			dependencies: ["setup"],
		},
	],
});
