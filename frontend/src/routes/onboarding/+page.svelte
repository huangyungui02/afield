<script lang="ts">
	import { goto } from '$app/navigation';
	import { asset, resolve } from '$app/paths';
	import { completePreferencesOnboarding } from '#lib/api.js';
	import { savePreferences, type PreferenceAnswers } from '#lib/preferences.js';
	import { Button } from '#lib/components/ui/button/index.js';
	import * as Field from '#lib/components/ui/field/index.js';
	import { Input } from '#lib/components/ui/input/index.js';

	const questions = [
		{ key: 'city', label: '你常住在哪座城市？', example: '比如杭州' },
		{ key: 'transport', label: '平时喜欢怎么出发？', example: '比如短途优先坐高铁' },
		{ key: 'accommodation', label: '旅途中想住什么样的地方？', example: '比如安静的小民宿' },
		{ key: 'interests', label: '旅行时，喜欢做些什么？', example: '比如在森林里徒步、去海边散步' },
		{ key: 'budget', label: '花费上有什么偏好？', example: '比如住宿每晚约 400 元' }
	] as const;
	let answers: PreferenceAnswers = $state({});
	let submitting = $state(false);
	let error = $state('');

	async function finish(responses: PreferenceAnswers) {
		if (submitting) return;
		submitting = true;
		error = '';
		try {
			await savePreferences({ answers: responses });
			await completePreferencesOnboarding();
			await goto(resolve('/'), { replace: true });
		} catch (cause) {
			error = cause instanceof Error ? cause.message : '无法保存旅行偏好，请重试';
		} finally {
			submitting = false;
		}
	}
</script>

<main
	class="flex min-h-dvh flex-col items-center px-6 pt-[max(1rem,env(safe-area-inset-top))] pb-[max(1rem,env(safe-area-inset-bottom))] sm:px-8"
>
	<section
		aria-labelledby="onboarding-title"
		class="my-auto flex w-full max-w-md flex-col gap-7 py-3 sm:py-8"
	>
		<header class="flex flex-col gap-3">
			<img src={asset('afield-icon.svg')} alt="" width="32" height="32" class="rounded-lg" />
			<h1 id="onboarding-title" class="font-serif text-3xl leading-tight text-primary sm:text-4xl">
				你的旅行偏好
			</h1>
			<p class="text-sm leading-relaxed text-muted-foreground">
				可以只答想回答的问题，以后也能随时修改。
			</p>
		</header>
		<form
			class="flex flex-col gap-5"
			onsubmit={(event) => {
				event.preventDefault();
				void finish(answers);
			}}
		>
			<Field.Group class="gap-6">
				{#each questions as { key, label, example } (key)}
					<Field.Field class="gap-0.5" data-disabled={submitting}>
						<Field.Label for={key} class="text-[0.9375rem]">{label}</Field.Label>
						<Input
							id={key}
							class="onboarding-answer h-11 px-0 placeholder:text-[0.8125rem] placeholder:text-muted-foreground/90"
							bind:value={answers[key]}
							placeholder={example}
							maxlength={500}
							disabled={submitting}
						/>
					</Field.Field>
				{/each}
			</Field.Group>
			{#if error}<p role="alert" class="text-sm text-destructive">{error}</p>{/if}
			<div class="flex flex-wrap items-center gap-2">
				<Button type="submit" class="h-11 rounded-full px-5" disabled={submitting}
					>保存并开始</Button
				>
				<Button
					variant="ghost"
					class="h-11 rounded-full px-4 text-muted-foreground"
					disabled={submitting}
					onclick={() => finish({})}>暂时跳过</Button
				>
			</div>
		</form>
	</section>
</main>

<style>
	form :global(.onboarding-answer) {
		appearance: none;
		border: 0;
		border-bottom: 1px solid color-mix(in oklab, var(--input) 70%, transparent);
		border-radius: 0;
		outline: none;
		box-shadow: none;
		background-color: transparent;
	}

	@media (forced-colors: active) {
		form :global(.onboarding-answer:focus) {
			outline: 1px solid Highlight;
			outline-offset: 3px;
		}
	}
</style>
