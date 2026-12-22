import { SvelteMap, SvelteSet } from 'svelte/reactivity';
import { api, ApiError, type SelectionMap } from '#lib/api.js';

type AdoptionResponse = { adopted_item_ids: string[] };

export class RecommendationSelections {
	private readonly conversationId: string;
	private readonly selected = new SvelteMap<string, string[]>();
	private readonly pending = new SvelteSet<string>();
	private readonly errors = new SvelteMap<string, string>();

	constructor(conversationId: string, initial: SelectionMap = {}) {
		this.conversationId = conversationId;
		this.applySnapshot(initial);
	}

	applySnapshot(snapshot: SelectionMap, replaceAll = false) {
		if (replaceAll) {
			for (const callId of this.selected.keys()) {
				if (!this.pending.has(callId) && !(callId in snapshot)) {
					this.selected.delete(callId);
				}
			}
		}
		for (const [callId, itemIds] of Object.entries(snapshot)) {
			if (!this.pending.has(callId)) {
				this.selected.set(callId, [...itemIds]);
			}
		}
	}

	isSelected(toolCallId: string, itemId: string): boolean {
		return this.selected.get(toolCallId)?.includes(itemId) ?? false;
	}

	activeItemId(toolCallId: string): string | undefined {
		return this.selected.get(toolCallId)?.[0];
	}

	isPending(toolCallId: string): boolean {
		return this.pending.has(toolCallId);
	}

	errorOf(toolCallId: string): string | undefined {
		return this.errors.get(toolCallId);
	}

	async setAdopted(toolCallId: string, itemId: string, adopted: boolean): Promise<boolean> {
		if (this.pending.has(toolCallId)) return false;
		this.pending.add(toolCallId);
		this.errors.delete(toolCallId);
		try {
			const result = await api<AdoptionResponse>(
				`/conversations/${encodeURIComponent(this.conversationId)}/recommendations/${encodeURIComponent(toolCallId)}/items/${encodeURIComponent(itemId)}/adoption`,
				{
					method: 'PUT',
					headers: { 'Content-Type': 'application/json' },
					body: JSON.stringify({ adopted })
				}
			);
			this.selected.set(toolCallId, [...result.adopted_item_ids]);
			return true;
		} catch (cause) {
			this.errors.set(
				toolCallId,
				cause instanceof ApiError && cause.status === 409 ? cause.message : '未能保存，请重试'
			);
			return false;
		} finally {
			this.pending.delete(toolCallId);
		}
	}
}
