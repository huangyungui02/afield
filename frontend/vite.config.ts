import tailwindcss from '@tailwindcss/vite';
import { defineConfig, normalizePath } from 'vite';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';

const backendTarget = process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:7932';

export default defineConfig({
	server: {
		proxy: { '/api': backendTarget, '^/_AMapService/': backendTarget },
		watch: {
			ignored: ['.pnpm-store', 'ios', 'build'].map(
				(directory) => `${normalizePath(import.meta.dirname)}/${directory}/**`
			)
		}
	},
	plugins: [
		tailwindcss(),
		sveltekit({
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			},
			adapter: adapter({ fallback: 'index.html' })
		})
	]
});
