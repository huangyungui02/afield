<script lang="ts">
	import { X } from '@lucide/svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import { NativeSheet } from '#lib/native/sheet.js';

	let { open, onclose }: { open: boolean; onclose: () => void } = $props();
	const id = $props.id();
	let grabber = $state<HTMLSpanElement>();
	let close = $state<HTMLButtonElement | null>(null);
	let panel = $state<HTMLElement>();
	let expanded = $state(false);
	let projected = $state(false);
	let dragging = $state(false);
	let startY = 0;
	let startHeight = 0;
	let pointer: number | undefined;
	let revision = 0;
	let frame = 0;
	let failed = false;

	function hideControls() {
		revision += 1;
		cancelAnimationFrame(frame);
		projected = false;
		void NativeSheet.hide({ id }).catch(() => {});
	}

	function projectControls() {
		if (!open || dragging || failed || !panel || !grabber || !close) return;
		const current = ++revision;
		cancelAnimationFrame(frame);
		frame = requestAnimationFrame(async () => {
			// Wait until the browser has finished the sheet's opening or snapping animation.
			await Promise.allSettled(panel?.getAnimations().map((animation) => animation.finished) ?? []);
			if (current !== revision || !open || dragging || !grabber || !close) return;
			try {
				await NativeSheet.show({
					id,
					grabber: grabber.getBoundingClientRect().toJSON(),
					close: close.getBoundingClientRect().toJSON()
				});
				if (current === revision) projected = true;
			} catch (cause) {
				failed = true;
				console.warn('原生 Sheet 控件不可用', cause);
				hideControls();
			}
		});
	}

	function attach(element: HTMLElement) {
		const container = element.closest<HTMLElement>('[data-slot="sheet-content"]');
		panel = container ?? undefined;
		window.addEventListener('resize', resize);
		return () => {
			window.removeEventListener('resize', resize);
			container?.style.removeProperty('height');
			container?.style.removeProperty('transition');
			hideControls();
		};
	}

	function resize() {
		if (dragging) return;
		hideControls();
		projectControls();
	}

	$effect(() => {
		if (open && panel && grabber && close) projectControls();
		else hideControls();
	});

	function snap(value: boolean) {
		if (!panel) return;
		hideControls();
		expanded = value;
		panel.style.height = value ? 'calc(100dvh - env(safe-area-inset-top) - 12px)' : '55dvh';
		projectControls();
	}

	function start(event: PointerEvent) {
		if (!panel || pointer !== undefined || event.button !== 0) return;
		pointer = event.pointerId;
		startY = event.clientY;
		startHeight = panel.getBoundingClientRect().height;
		(event.currentTarget as HTMLElement).setPointerCapture(pointer);
	}

	function move(event: PointerEvent) {
		if (!panel || pointer !== event.pointerId) return;
		const delta = event.clientY - startY;
		if (!dragging && Math.abs(delta) < 6) return;
		if (!dragging) {
			dragging = true;
			hideControls();
			panel.style.transition = 'none';
		}
		panel.style.height = `${Math.max(120, startHeight - delta)}px`;
	}

	function finish(event: PointerEvent) {
		if (!panel || pointer !== event.pointerId) return;
		pointer = undefined;
		const delta = event.clientY - startY;
		const moved = dragging;
		dragging = false;
		panel.style.transition = '';
		if (event.type === 'pointercancel' || event.type === 'lostpointercapture') snap(expanded);
		else if (moved && !expanded && delta > 96) onclose();
		else if (moved) snap(delta < -36 || (expanded && delta < 36));
		else snap(!expanded);
	}
</script>

<div {@attach attach} class="relative h-7 shrink-0">
	<button
		type="button"
		aria-expanded={expanded}
		aria-label={expanded ? '收起行程清单' : '展开行程清单'}
		class="mx-auto flex h-7 w-24 touch-none items-center justify-center"
		onpointerdown={start}
		onpointermove={move}
		onpointerup={finish}
		onpointercancel={finish}
		onlostpointercapture={finish}
		onclick={(event) => {
			if (event.detail === 0) snap(!expanded);
		}}
	>
		<span
			bind:this={grabber}
			class={['h-1 w-9 rounded-full bg-muted-foreground/35', projected && 'opacity-0']}
		></span>
	</button>
	<Button
		bind:ref={close}
		variant="ghost"
		size="icon"
		class={['absolute top-5 right-4 size-9 rounded-full', !projected && 'liquid-glass']}
		aria-label="关闭行程清单"
		onclick={onclose}
	>
		<X class={projected ? 'opacity-0' : undefined} />
	</Button>
</div>
