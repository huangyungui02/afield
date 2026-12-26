import { isToolUIPart, type UIMessage } from 'ai';

export type Question = { prompt: string; answer_label?: string | null; options: string[] };

export function questionCard(part: UIMessage['parts'][number]) {
	if (
		!isToolUIPart(part) ||
		part.type !== 'tool-ask_question' ||
		part.state !== 'output-available' ||
		// Skipped output tools can also have an output, but only the winner has this receipt.
		part.output !== 'Final result processed.'
	)
		return;
	const { questions } = part.input as { questions: Question[] };
	return { id: part.toolCallId, questions };
}
