<script lang="ts">
	import { MediaQuery } from 'svelte/reactivity';
	import ExploreList from '#lib/features/conversations/ExploreList.svelte';
	import NewJourney from '#lib/features/conversations/NewJourney.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	const desktop = new MediaQuery('(min-width: 768px)');
</script>

{#if desktop.current}
	<NewJourney />
{:else}
	<ExploreList conversations={data.conversations} />
{/if}
