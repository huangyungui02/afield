<script lang="ts">
	import { Copy } from '@lucide/svelte';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Card from '#lib/components/ui/card/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let codeInput: HTMLInputElement | null = $state(null);
	let linkInput: HTMLInputElement | null = $state(null);
	let status = $state('');

	async function copy(input: HTMLInputElement | null, label: string) {
		if (!input) return;
		try {
			await navigator.clipboard.writeText(input.value);
			status = `已复制${label}`;
		} catch {
			input.focus();
			input.select();
			status = `请手动复制${label}`;
		}
	}
</script>

<section
	data-navigation-content
	class="flex flex-1 items-start justify-center overflow-y-auto p-5 pt-24 sm:p-8 sm:pt-24"
>
	<Card.Root class="w-full max-w-lg">
		<Card.Header>
			<Card.Title><h1 class="font-serif text-2xl text-primary">邀请好友</h1></Card.Title>
			<Card.Description>好友打开邀请链接后，注册页会自动填入你的邀请码。</Card.Description>
		</Card.Header>
		<Card.Content>
			<Field.Group>
				<Field.Field>
					<Field.Label for="my-invite-code">我的邀请码</Field.Label>
					<Input id="my-invite-code" bind:ref={codeInput} value={data.code} readonly />
				</Field.Field>
				<Field.Field>
					<Field.Label for="my-invite-link">邀请链接</Field.Label>
					<Input id="my-invite-link" bind:ref={linkInput} value={data.link} readonly />
				</Field.Field>
			</Field.Group>
		</Card.Content>
		<Card.Footer class="flex flex-wrap gap-2">
			<Button onclick={() => copy(linkInput, '邀请链接')}>
				<Copy data-icon="inline-start" />复制邀请链接
			</Button>
			<Button variant="outline" onclick={() => copy(codeInput, '邀请码')}>复制邀请码</Button>
			<p role="status" class="w-full text-sm text-muted-foreground">{status}</p>
		</Card.Footer>
	</Card.Root>
</section>
