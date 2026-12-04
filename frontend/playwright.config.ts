import { defineConfig } from '@playwright/test';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const backendPort = process.env.TEST_API_PORT ?? '17933';
const frontendPort = process.env.TEST_WEB_PORT ?? '5179';
const backendUrl = `http://127.0.0.1:${backendPort}`;
const frontendUrl = `http://127.0.0.1:${frontendPort}`;

export default defineConfig({
	testDir: './tests',
	workers: 1,
	use: {
		baseURL: frontendUrl,
		browserName: 'chromium'
	},
	webServer: [
		{
			command: `.venv/bin/python -m uvicorn ui_backend:create_app --app-dir tests --factory --host 127.0.0.1 --port ${backendPort}`,
			cwd: '..',
			env: { UI_TEST_DATABASE: join(tmpdir(), `afield-ui-${process.pid}.db`) },
			url: `${backendUrl}/api/health`
		},
		{
			command: `pnpm dev --host 127.0.0.1 --port ${frontendPort}`,
			env: {
				AMAP_JSAPI_KEY: 'test-jsapi-key',
				AMAP_JSAPI_SECURITY_CODE: 'test-jsapi-security-code',
				API_PROXY_TARGET: backendUrl,
				VITE_API_BASE_URL: ''
			},
			url: frontendUrl
		}
	]
});
