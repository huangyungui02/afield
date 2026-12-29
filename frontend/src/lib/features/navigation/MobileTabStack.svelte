<script lang="ts">
	import { Capacitor } from '@capacitor/core';
	import type { Snippet } from 'svelte';
	import { untrack } from 'svelte';
	// Register the custom element before Svelte creates the outlet in WebKit.
	import '@capgo/capacitor-transitions';
	import type { CapRouterOutlet } from '@capgo/capacitor-transitions';
	import type { Conversation } from '#lib/api.js';
	import ExploreList from '#lib/features/conversations/ExploreList.svelte';
	import MeMenu from '#lib/features/me/MeMenu.svelte';
	import type { ShellTabId } from '#lib/native/shell.svelte.js';

	let {
		conversations,
		activeTab,
		isTabRoot,
		isDetail,
		transitioning = $bindable(false),
		children
	}: {
		conversations: Conversation[];
		activeTab: ShellTabId;
		isTabRoot: boolean;
		isDetail: boolean;
		transitioning?: boolean;
		children: Snippet;
	} = $props();

	const motion =
		Capacitor.isNativePlatform() && !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
	const baseSwipeGesture = motion && Capacitor.getPlatform() === 'ios' ? 'auto' : 'false';
	let swipeGesture = $derived(isDetail ? 'false' : baseSwipeGesture);

	let outlet: CapRouterOutlet | undefined;
	let showingChild = $state(untrack(() => !isTabRoot));
	let animating = $state(false);
	let swiping = $state(false);
	let popping = false;
	let settleToken = 0;
	let edgePointer: { id: number; startX: number; startY: number } | null = null;

	$effect(() => {
		transitioning = animating || swiping;
	});

	function waitFrames(count: number): Promise<void> {
		return new Promise((resolve) => {
			let remaining = count;
			const step = () => {
				if (--remaining <= 0) resolve();
				else requestAnimationFrame(step);
			};
			requestAnimationFrame(step);
		});
	}

	async function waitAnimationsSettled(token: number) {
		await waitFrames(2);
		if (token !== settleToken || !outlet) return;
		const running = outlet
			.getAnimations({ subtree: true })
			.filter((animation) => animation.playState === 'running');
		if (running.length > 0) {
			await Promise.race([
				Promise.allSettled(running.map((animation) => animation.finished)),
				new Promise<void>((resolve) => setTimeout(resolve, 600))
			]);
		}
	}

	export async function popChild() {
		if (popping || !showingChild) return;
		popping = true;
		if (motion) animating = true;
		try {
			if (motion && outlet) {
				await outlet.pop();
			}
		} finally {
			showingChild = false;
			animating = false;
			swiping = false;
			popping = false;
		}
	}

	function handlePointerDown(event: PointerEvent) {
		if (!showingChild || isDetail || swipeGesture !== 'auto' || !outlet || !event.isPrimary) return;
		const rect = outlet.getBoundingClientRect();
		if (event.clientX - rect.left <= 50) {
			edgePointer = { id: event.pointerId, startX: event.clientX, startY: event.clientY };
		}
	}

	function handlePointerMove(event: PointerEvent) {
		if (!edgePointer || event.pointerId !== edgePointer.id) return;
		const dx = event.clientX - edgePointer.startX;
		const dy = Math.abs(event.clientY - edgePointer.startY);
		if (!swiping && dy > 12 && dy > Math.abs(dx)) {
			edgePointer = null;
			return;
		}
		if (!swiping && dx > 10 && dx > dy) {
			swiping = true;
		}
	}

	function handlePointerEnd(event: PointerEvent) {
		if (!edgePointer || event.pointerId !== edgePointer.id) return;
		edgePointer = null;
		if (!swiping) return;
		const token = ++settleToken;
		void waitAnimationsSettled(token).then(() => {
			if (token === settleToken) swiping = false;
		});
	}

	$effect(() => {
		if (!isTabRoot) {
			if (!untrack(() => showingChild)) {
				if (motion) {
					animating = true;
					const token = ++settleToken;
					outlet?.setNavigation('forward', 'forward');
					showingChild = true;
					void waitAnimationsSettled(token).then(() => {
						if (token === settleToken) animating = false;
					});
				} else {
					outlet?.setNavigation('forward', 'none');
					showingChild = true;
				}
			}
		} else if (untrack(() => showingChild) && !popping) {
			// A committed edge swipe or browser back has already left the child page.
			void outlet?.pop({ duration: 0 }).then(() => {
				if (isTabRoot) {
					showingChild = false;
					animating = false;
					swiping = false;
				}
			});
		}
	});
</script>

<cap-router-outlet
	{@attach (node: CapRouterOutlet) => {
		outlet = node;
		node.addEventListener('pointerdown', handlePointerDown, true);
		node.addEventListener('pointermove', handlePointerMove, true);
		node.addEventListener('pointerup', handlePointerEnd, true);
		node.addEventListener('pointercancel', handlePointerEnd, true);
		return () => {
			node.removeEventListener('pointerdown', handlePointerDown, true);
			node.removeEventListener('pointermove', handlePointerMove, true);
			node.removeEventListener('pointerup', handlePointerEnd, true);
			node.removeEventListener('pointercancel', handlePointerEnd, true);
			outlet = undefined;
		};
	}}
	class="relative block h-full w-full overflow-hidden"
	platform="auto"
	swipe-gesture={swipeGesture}
>
	<div
		class="root-page isolate flex h-full min-h-0 flex-col bg-background"
		inert={showingChild}
		aria-hidden={showingChild}
	>
		{#if activeTab === 'me'}
			<MeMenu />
		{:else}
			<ExploreList {conversations} />
		{/if}
	</div>
	{#if showingChild}
		<div
			data-stack-child
			class="absolute inset-0 isolate flex h-full min-h-0 flex-col bg-background"
		>
			{@render children()}
		</div>
	{/if}
</cap-router-outlet>

<style>
	.root-page {
		/* Keep the root tab page laid out beneath pushed child routes for swipe-back. */
		position: absolute !important;
		inset: 0;
		display: flex !important;
	}

	cap-router-outlet[swipe-gesture='auto'] [data-stack-child],
	cap-router-outlet[swipe-gesture='auto'] :global([data-stack-child] .overflow-y-auto) {
		touch-action: pan-y pinch-zoom;
	}
</style>
