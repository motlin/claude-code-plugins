import {defineConfig} from "astro/config";

export default defineConfig(
	{
		output: "static",
		// node_modules is a symlink to the shared runtime, so the default cache
		// there would be wiped and rewritten by every concurrent build.
		cacheDir: "./cache",
		build:
		{
			inlineStylesheets: "always",
		},
		devToolbar:
		{
			enabled: false,
		},
	},
);
