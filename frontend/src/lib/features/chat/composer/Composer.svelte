<script lang="ts">
	import { iosPluginAvailable } from '#lib/native/platform.js';
	import { MediaQuery } from 'svelte/reactivity';
	import { cn } from '#lib/utils.js';
	import NativeComposer from './NativeComposer.svelte';
	import WebComposer from './WebComposer.svelte';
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

	const desktop = new MediaQuery('(min-width: 768px)');
	const supported = iosPluginAvailable('NativeComposer');
	let nativeReady = $state(false);
	let nativeFallback = $state(false);
	let nativeHeight = $state(0);
	let keyboardOffset = $state(0);
	let form = $state<HTMLFormElement>();
	let native = $state<NativeComposer>();
	let parent = $state<HTMLElement>();
	let measuredHeight = $state(0);
	function sendText(value: string) {
		const input = value.trim();
		if (!input || busy) return;
		text = '';
		void onsend(input);
	}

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
			native?.scheduleGeometry();
		});
		observer.observe(node);
		observer.observe(container);
		return () => {
			observer.disconnect();
			container.style.removeProperty('--composer-height');
		};
	}}
>
	<WebComposer
		bind:form
		bind:text
		{busy}
		{placeholder}
		nativeReady={(nativeReady || (supported && !nativeFallback)) && !desktop.current}
		{nativeHeight}
		onsend={sendText}
		{onstop}
	/>
	{#if supported}
		<NativeComposer
			bind:this={native}
			bind:text
			bind:nativeReady
			bind:nativeFallback
			bind:nativeHeight
			bind:keyboardOffset
			{form}
			{busy}
			{placeholder}
			visible={visible && !desktop.current}
			onsend={sendText}
			{onstop}
		/>
	{/if}
</div>
