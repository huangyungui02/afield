<script lang="ts">
	import { ArrowUp, Square, LoaderCircle } from '@lucide/svelte';
	import { Capacitor, type PluginListenerHandle } from '@capacitor/core';
	import { onMount } from 'svelte';
	import { MediaQuery } from 'svelte/reactivity';
	import { Button } from '#lib/components/ui/button/index.js';
	import { Textarea } from '#lib/components/ui/textarea/index.js';
	import { cn } from '#lib/utils.js';
	import { getNativeOverlayOpen } from '#lib/native-shell.svelte.js';
	import { NativeComposer } from './native-composer.js';
	let {
		busy,
		text = $bindable(''),
		placeholder = '写下关于这次旅行的任何想法…',
		visible = true,
		class: className,
		onsend,
		onstop
	}: {
		busy: boolean;
		text?: string;
		placeholder?: string;
		visible?: boolean;
		class?: string;
		onsend: (text: string) => void | Promise<void>;
		onstop?: () => void;
	} = $props();
	const id = $props.id();
	const overlayOpen = getNativeOverlayOpen();
	const desktop = new MediaQuery('(min-width: 768px)');
	let connected = $state(false);
	let nativeReady = $state(false);
	let nativeVisible = $derived(connected && !desktop.current && visible && !overlayOpen());
	let nativeHeight = $state(0);
	let keyboardOffset = $state(0);
	let revision = $state(0);
	let form = $state<HTMLFormElement>();
	let parent = $state<HTMLElement>();
	let measuredHeight = $state(0);
	let lastUpdate = '';
	let disposed = false;
	let frameRequest = 0;
	let canSend = $derived(Boolean(text.trim()));

	function sendText(value: string) {
		const input = value.trim();
		if (!input || busy) return;
		text = '';
		void onsend(input);
	}

	function submit(event: SubmitEvent) {
		event.preventDefault();
		sendText(text);
	}

	function fallback(cause: unknown) {
		if (disposed) return;
		console.warn('原生输入框不可用', cause);
		connected = false;
		nativeReady = false;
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

	function scheduleGeometry() {
		if (!nativeVisible || frameRequest) return;
		frameRequest = requestAnimationFrame(() => {
			frameRequest = 0;
			syncNative();
		});
	}

	onMount(() => {
		if (Capacitor.getPlatform() !== 'ios' || !Capacitor.isPluginAvailable('NativeComposer')) return;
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
						else sendText(event.text);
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

	$effect(() => {
		parent?.style.setProperty('--composer-height', `${measuredHeight + keyboardOffset}px`);
	});
</script>

<div
	class={cn(
		'pointer-events-none absolute inset-x-0 bottom-0 z-10 px-4 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))] sm:px-8 sm:pb-6',
		className
	)}
	{@attach (node) => {
		const container = node.parentElement!;
		parent = container;
		const observer = new ResizeObserver(() => {
			measuredHeight = node.getBoundingClientRect().height;
			scheduleGeometry();
		});
		observer.observe(node);
		observer.observe(container);
		return () => {
			observer.disconnect();
			container.style.removeProperty('--composer-height');
		};
	}}
>
	<form
		bind:this={form}
		onsubmit={submit}
		class={cn(
			'liquid-glass pointer-events-auto mx-auto flex max-w-(--content-width) items-center gap-2 rounded-[2rem] p-2 pl-5 transition-[border-color,box-shadow] focus-within:border-ring',
			nativeReady && !desktop.current && 'invisible'
		)}
		style:height={nativeReady && !desktop.current && nativeHeight ? `${nativeHeight}px` : undefined}
	>
		<Textarea
			aria-label="旅行需求"
			{placeholder}
			rows={1}
			bind:value={text}
			onkeydown={(event) => {
				if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
					event.preventDefault();
					event.currentTarget.form?.requestSubmit();
				}
			}}
			class="max-h-32 min-h-9 flex-1 resize-none border-0 bg-transparent py-2 leading-5 shadow-none focus-visible:border-transparent focus-visible:ring-0"
		/>
		{#if busy && onstop}
			<Button
				type="button"
				size="icon"
				class="size-9 shrink-0 self-end rounded-full"
				variant="ghost"
				onclick={onstop}
				aria-label="停止"><Square /></Button
			>
		{:else}
			<Button
				type="submit"
				size="icon"
				class="size-9 shrink-0 self-end rounded-full"
				disabled={!canSend || busy}
				aria-label="发送"
			>
				{#if busy}<LoaderCircle class="animate-spin" />{:else}<ArrowUp />{/if}
			</Button>
		{/if}
	</form>
</div>
