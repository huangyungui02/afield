import tailwindcss from '@tailwindcss/vite';
import { resolve } from 'node:path';
import { defineConfig, loadEnv, normalizePath, type ProxyOptions } from 'vite';
import adapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';

const backendTarget = process.env.API_PROXY_TARGET ?? 'http://127.0.0.1:7932';
const amapPrefix = '/_AMapService';
const envDir = resolve(import.meta.dirname, '..');

function amapProxy(key: string, mode: string): ProxyOptions {
	const { AMAP_JSAPI_SECURITY_CODE } = loadEnv(mode, envDir, 'AMAP_JSAPI_SECURITY_CODE');
	const securityCode = AMAP_JSAPI_SECURITY_CODE?.trim() ?? '';
	const target = 'https://restapi.amap.com';
	return {
		target,
		changeOrigin: true,
		proxyTimeout: 8000,
		bypass(request, response) {
			if (!response) return false;
			if (request.method !== 'GET') {
				response.writeHead(405, { Allow: 'GET' }).end();
				return request.url;
			}
			const url = new URL(request.url ?? '', target);
			if (
				!key ||
				!securityCode ||
				!url.searchParams.getAll('key').includes(key) ||
				!url.pathname.startsWith(`${amapPrefix}/`) ||
				url.pathname.length === amapPrefix.length + 1
			)
				return false;

			for (const name of Object.keys(request.headers)) {
				if (name !== 'origin' && name !== 'referer') delete request.headers[name];
			}
		},
		rewrite: (url) => url.slice(amapPrefix.length),
		configure(proxy) {
			proxy.on('proxyReq', (request) => {
				// Add credentials after Vite has logged the incoming request URL.
				const url = new URL(`${target}${request.path}`);
				for (const name of new Set(url.searchParams.keys())) {
					if (['key', 'jscode'].includes(name.toLowerCase())) url.searchParams.delete(name);
				}
				url.searchParams.set('key', key);
				url.searchParams.set('jscode', securityCode);
				request.path = url.pathname + url.search;
			});
			proxy.on('proxyRes', (upstream, _request, response) => {
				if ((upstream.statusCode ?? 502) >= 300) {
					upstream.resume();
					response.writeHead(502).end();
					return;
				}
				delete upstream.headers['set-cookie'];
				delete upstream.headers['access-control-allow-origin'];
			});
		}
	};
}

export default defineConfig(({ command, isPreview, mode }) => {
	const key = loadEnv(mode, envDir, 'AMAP_JSAPI_KEY').AMAP_JSAPI_KEY?.trim() ?? '';
	return {
		define: {
			'import.meta.env.VITE_AMAP_JSAPI_KEY': JSON.stringify(key)
		},
		server: {
			allowedHosts: ['.local'],
			proxy: {
				'/api': backendTarget,
				...(command === 'serve' &&
					!isPreview && { '^/_AMapService(?:/|[?]|$)': amapProxy(key, mode) })
			},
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
	};
});
