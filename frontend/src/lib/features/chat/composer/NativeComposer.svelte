<script lang="ts">
	import { type PluginListenerHandle } from '@capacitor/core';
	import { onMount } from 'svelte';
	import { getNativeComposerSuppressed, getNativeOverlayOpen } from '#lib/native/shell.svelte.js';
	import { NativeComposer } from '#lib/native/composer.js';
	let {
		text = $bindable(''),
		nativeReady = $bindable(false),
		nativeFallback = $bindable(false),
		nativeHeight = $bindable(0),
		keyboardOffset = $bindable(0),
		form,
		busy,
		placeholder,
		visible,
		onsend,
		onstop
	}: {
		text: string;
		nativeReady: boolean;
		nativeFallback?: boolean;
		nativeHeight: number;
		keyboardOffset: number;
		form: HTMLFormElement | undefined;
		busy: boolean;
		placeholder: string;
		visible: boolean;
		onsend: (text: string) => void;
		onstop?: () => void;
	} = $props();
	const id = $props.id();
	const overlayOpen = getNativeOverlayOpen();
	const composerSuppressed = getNativeComposerSuppressed();

	let connected = $state(false);
	let nativeVisible = $derived(connected && visible && !overlayOpen() && !composerSuppressed());
	let revision = $state(0);
	let lastUpdate = '';
	let disposed = false;
	let frameRequest = 0;

	function fallback(cause: unknown) {
		if (disposed) return;
		console.warn('原生输入框不可用', cause);
		connected = false;
		nativeReady = false;
		nativeFallback = true;
		keyboardOffset = 0;
		void NativeComposer.hide({ id }).catch(() => {});
	}

	function syncNative() {
		if (!nativeVisible || !form || disposed) return;
		const { x, y, width, height } = form.getBoundingClientRect();
		if (!width || !height) return;
		const options = {
			id,
			text,
			revision,
			placeholder,
			busy,
			canStop: Boolean(onstop),
			frame: { x, y, width, height }
		};
		const serialized = JSON.stringify(options);
		if (serialized === lastUpdate) return;
		lastUpdate = serialized;
		void NativeComposer.update(options).then(() => {
			if (!disposed && connected) nativeReady = true;
		}, fallback);
	}

	export function scheduleGeometry() {
		if (!nativeVisible || frameRequest) return;
		frameRequest = requestAnimationFrame(() => {
			frameRequest = 0;
			syncNative();
		});
	}

	onMount(() => {
		const listeners: PluginListenerHandle[] = [];
		async function setup() {
			try {
				listeners.push(
					await NativeComposer.addListener('textChange', (event) => {
						if (disposed || event.id !== id || event.revision < revision) return;
						revision = event.revision;
						text = event.text;
					})
				);
				listeners.push(
					await NativeComposer.addListener('submit', (event) => {
						if (disposed || event.id !== id || event.revision < revision) return;
						revision = event.revision;
						if (busy || !nativeVisible) text = event.text;
						else onsend(event.text);
					})
				);
				listeners.push(
					await NativeComposer.addListener('stop', (event) => {
						if (!disposed && event.id === id && nativeVisible && busy) onstop?.();
					})
				);
				listeners.push(
					await NativeComposer.addListener('layout', (event) => {
						if (disposed || event.id !== id || !nativeVisible) return;
						nativeHeight = event.height;
						keyboardOffset = event.keyboardOffset;
					})
				);
				if (!disposed) connected = true;
			} catch (cause) {
				fallback(cause);
			} finally {
				if (disposed || !connected) for (const listener of listeners) void listener.remove();
			}
		}
		void setup();
		window.addEventListener('scroll', scheduleGeometry, true);
		window.addEventListener('resize', scheduleGeometry);
		const viewport = window.visualViewport;
		viewport?.addEventListener('resize', scheduleGeometry);
		viewport?.addEventListener('scroll', scheduleGeometry);
		return () => {
			disposed = true;
			cancelAnimationFrame(frameRequest);
			window.removeEventListener('scroll', scheduleGeometry, true);
			window.removeEventListener('resize', scheduleGeometry);
			viewport?.removeEventListener('resize', scheduleGeometry);
			viewport?.removeEventListener('scroll', scheduleGeometry);
			for (const listener of listeners) void listener.remove();
			void NativeComposer.hide({ id }).catch(() => {});
		};
	});

	$effect(() => {
		if (!connected) return;
		if (nativeVisible) syncNative();
		else if (lastUpdate) {
			lastUpdate = '';
			keyboardOffset = 0;
			void NativeComposer.hide({ id }).catch(fallback);
		}
	});
</script>
