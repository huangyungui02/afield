<script lang="ts">
	import { apiUrl } from '#lib/api.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import { loadMapSdk, type AMap, type AMapInstance } from './maps.js';
	let {
		label,
		class: className = '',
		options,
		configure
	}: {
		label: string;
		class?: string;
		options: ConstructorParameters<AMap['Map']>[1];
		configure: (
			sdk: AMap,
			map: AMapInstance
		) => {
			markers: Parameters<AMapInstance['add']>[0];
			onComplete?: () => void;
			cleanup?: () => void;
		};
	} = $props();
	let status = $state<'loading' | 'ready' | 'failed'>('loading');
	let attempt = $state(0);

	function mountMap(container: HTMLElement) {
		const mapOptions = options;
		const configureMap = configure;
		const serviceHost = new URL('/_AMapService', new URL(apiUrl(''), location.href)).href;
		let disposed = false;
		let instance: AMapInstance | undefined;
		let cleanup: (() => void) | undefined;
		status = 'loading';
		const timer = setTimeout(() => (status = 'failed'), 15_000);
		void loadMapSdk(serviceHost)
			.then((sdk) => {
				if (disposed) return;
				const map = new sdk.Map(container, mapOptions);
				instance = map;
				const configuration = configureMap(sdk, map);
				cleanup = configuration.cleanup;
				map.on('complete', () => {
					if (disposed) return;
					configuration.onComplete?.();
					clearTimeout(timer);
					status = 'ready';
				});
				map.add(configuration.markers);
			})
			.catch(() => {
				if (disposed) return;
				clearTimeout(timer);
				status = 'failed';
			});
		return () => {
			disposed = true;
			clearTimeout(timer);
			cleanup?.();
			instance?.destroy();
		};
	}
</script>

<div class={['relative min-h-0 overflow-hidden bg-muted', className]}>
	{#key attempt}
		<div class="size-full" aria-label={label} {@attach mountMap}></div>
	{/key}
	{#if status !== 'ready'}
		<div class="absolute inset-0 grid place-items-center bg-muted p-4">
			{#if status === 'failed'}
				<div class="flex flex-col items-center gap-3" role="status">
					<p>地图加载失败</p>
					<Button variant="outline" size="sm" onclick={() => (attempt += 1)}>重试地图</Button>
				</div>
			{:else}<p role="status">正在加载地图…</p>{/if}
		</div>
	{/if}
</div>
